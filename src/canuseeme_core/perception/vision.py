"""Background thread: camera -> faces + objects -> world model.

Each observation gets a bearing (from its position in the image) and a
distance estimate (from its size and a known real height). If a lidar is
available, the world model replaces that estimate with the measured range.
"""

import logging
import threading
import time
from collections import defaultdict, deque

import numpy as np

from canuseeme_core.config import VisionConfig
from canuseeme_core.memory.store import MemoryStore
from canuseeme_core.perception.camera import Camera
from canuseeme_core.perception.faces import FaceAnalyzer, FaceDetection
from canuseeme_core.perception.geometry import bearing_deg, distance_from_height
from canuseeme_core.perception.matching import match_embedding
from canuseeme_core.perception.objects import Detection, ObjectDetector
from canuseeme_core.world.model import WorldModel
from canuseeme_core.world.types import ObjectObservation, PersonObservation

log = logging.getLogger(__name__)

LAST_SEEN_UPDATE_S = 60  # avoid writing to SQLite on every frame


class VisionWorker:
    def __init__(self, config: VisionConfig, world: WorldModel, memory: MemoryStore):
        self._config = config
        self._world = world
        self._memory = memory
        self._faces = FaceAnalyzer(config.faces) if config.faces.enabled else None
        self._objects = ObjectDetector(config.objects) if config.objects.enabled else None

        self._lock = threading.Lock()
        self._halt = threading.Event()
        self._thread: threading.Thread | None = None
        # Embeddings of the single unknown face in view, used when they say their name.
        self._unknown_samples: deque[np.ndarray] = deque(maxlen=config.faces.enroll_samples)
        self._last_touched: dict[int, float] = {}
        self._known_ids: list[int] = []
        self._known_matrix = np.zeros((0, 128), dtype=np.float32)
        self._names: dict[int, str] = {}
        self.reload_known_faces()

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="vision", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._halt.set()
        if self._thread is not None:
            self._thread.join(timeout=5)

    def reload_known_faces(self) -> None:
        ids, matrix = self._memory.load_face_embeddings()
        names = {person.id: person.name for person in self._memory.list_people()}
        with self._lock:
            self._known_ids, self._known_matrix, self._names = ids, matrix, names

    def enroll_unknown(self, name: str) -> int | None:
        """Saves the unknown face currently in view under `name`.

        If that name already exists the samples are added to that person
        (e.g. they were not recognized because of the lighting).
        Returns the person id, or None if there were not enough samples.
        """
        with self._lock:
            samples = list(self._unknown_samples)
        if len(samples) < self._config.faces.min_enroll_samples:
            return None
        existing = self._memory.find_person_by_name(name)
        person_id = existing.id if existing else self._memory.create_person(name)
        for embedding in samples:
            self._memory.add_face_embedding(person_id, embedding)
        with self._lock:
            self._unknown_samples.clear()
        self.reload_known_faces()
        log.info("enrolled %s (id=%s) with %d samples", name, person_id, len(samples))
        return person_id

    def _run(self) -> None:
        camera = Camera(self._config.camera)
        period = 1.0 / self._config.fps
        objects: list[ObjectObservation] = []
        last_objects_at = 0.0
        try:
            camera.open()
            while not self._halt.is_set():
                started = time.monotonic()
                frame = camera.read()
                if frame is None:
                    self._halt.wait(0.5)
                    continue
                now = time.time()
                people = self._people(frame, now) if self._faces else []
                fresh_objects = self._objects and started - last_objects_at >= self._config.objects.interval_s
                if fresh_objects:
                    objects = self._observe_objects(frame, now)
                    last_objects_at = started
                self._world.update_vision(people, objects if fresh_objects else [], now)
                self._halt.wait(max(0.0, period - (time.monotonic() - started)))
        except Exception:
            log.exception("vision thread crashed")
        finally:
            camera.release()

    def _people(self, frame: np.ndarray, now: float) -> list[PersonObservation]:
        assert self._faces is not None
        faces = self._faces.analyze(frame)
        with self._lock:
            ids, matrix, names = self._known_ids, self._known_matrix, self._names

        best: dict[int, tuple[float, FaceDetection]] = {}
        unknown: list[FaceDetection] = []
        for face in faces:
            person_id, score = match_embedding(face.embedding, matrix, ids, self._config.faces.match_threshold)
            if person_id is None:
                unknown.append(face)
            elif person_id not in best or score > best[person_id][0]:
                best[person_id] = (score, face)

        with self._lock:
            # Only collect samples when exactly one unknown face is visible,
            # so they all belong to the same person.
            if len(unknown) == 1:
                self._unknown_samples.append(unknown[0].embedding)
            else:
                self._unknown_samples.clear()

        people = []
        for person_id, (score, face) in best.items():
            self._touch(person_id)
            name = names.get(person_id, f"person_{person_id}")
            people.append(self._person(face, frame, now, name, person_id, name, score))
        for index, face in enumerate(sorted(unknown, key=lambda f: -f.box[2] * f.box[3]), start=1):
            people.append(self._person(face, frame, now, f"unknown_{index}", None, None, 0.0))
        return people

    def _person(self, face, frame, now, id_, person_id, name, score) -> PersonObservation:
        cam = self._config.camera
        x, y, w, h = face.box
        height, width = frame.shape[:2]
        distance = distance_from_height(h, height, cam.vfov_deg, self._config.faces.face_height_m)
        return PersonObservation(
            id=id_,
            person_id=person_id,
            name=name,
            score=score,
            bearing_deg=bearing_deg(x + w / 2, width, cam.hfov_deg),
            distance_m=distance,
            distance_source="camera" if distance is not None else "none",
            timestamp=now,
        )

    def _observe_objects(self, frame: np.ndarray, now: float) -> list[ObjectObservation]:
        assert self._objects is not None
        cam = self._config.camera
        heights = self._config.objects.known_heights_m
        height, width = frame.shape[:2]

        grouped: dict[str, list[Detection]] = defaultdict(list)
        for detection in self._objects.detect(frame):
            grouped[detection.label].append(detection)

        observations = []
        for label, detections in grouped.items():
            detections.sort(key=lambda d: -d.box[2] * d.box[3])  # biggest (closest) first
            for index, detection in enumerate(detections, start=1):
                x, y, w, h = detection.box
                distance = (
                    distance_from_height(h, height, cam.vfov_deg, heights[label]) if label in heights else None
                )
                observations.append(
                    ObjectObservation(
                        id=f"{label.replace(' ', '_')}_{index}",
                        label=label,
                        confidence=detection.confidence,
                        bearing_deg=bearing_deg(x + w / 2, width, cam.hfov_deg),
                        distance_m=distance,
                        distance_source="camera" if distance is not None else "none",
                        timestamp=now,
                    )
                )
        return observations

    def _touch(self, person_id: int) -> None:
        now = time.monotonic()
        if now - self._last_touched.get(person_id, 0.0) >= LAST_SEEN_UPDATE_S:
            self._memory.touch_last_seen(person_id)
            self._last_touched[person_id] = now
