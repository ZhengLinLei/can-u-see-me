"""Thread-safe latest view of the world.

Writers: vision thread, robot adapter (sensors). Readers: brain, executor, safety.
"""

import dataclasses
import threading
import time
from collections import defaultdict
from collections.abc import Callable, Iterable

from canuseeme_core.config import SensorsConfig, VisionConfig
from canuseeme_core.world.types import (
    LidarScan,
    ObjectObservation,
    Observation,
    PersonObservation,
    ProximityReading,
    WorldSnapshot,
)


class WorldModel:
    def __init__(self, vision: VisionConfig, sensors: SensorsConfig, clock: Callable[[], float] = time.time):
        self._vision = vision
        self._sensors = sensors
        self._clock = clock
        self._lock = threading.Lock()
        self._people: tuple[PersonObservation, ...] = ()
        self._people_at = 0.0
        # Objects are kept per label for `object_ttl_s`, so a detection that
        # flickers for a frame or two does not disappear from the LLM's view.
        self._objects: dict[str, tuple[tuple[ObjectObservation, ...], float]] = {}
        self._lidar: LidarScan | None = None
        self._proximity: dict[str, ProximityReading] = {}

    def update_vision(
        self, people: Iterable[PersonObservation], objects: Iterable[ObjectObservation], timestamp: float
    ) -> None:
        grouped: dict[str, list[ObjectObservation]] = defaultdict(list)
        for obj in objects:
            grouped[obj.label].append(obj)
        with self._lock:
            self._people, self._people_at = tuple(people), timestamp
            for label, items in grouped.items():
                self._objects[label] = (tuple(items), timestamp)

    def update_lidar(self, scan: LidarScan) -> None:
        with self._lock:
            self._lidar = scan

    def update_proximity(self, reading: ProximityReading) -> None:
        with self._lock:
            self._proximity[reading.name] = reading

    def snapshot(self) -> WorldSnapshot:
        now = self._clock()
        ttl = self._vision.object_ttl_s
        with self._lock:
            people = self._people if now - self._people_at <= ttl else ()
            objects = tuple(o for items, at in self._objects.values() if now - at <= ttl for o in items)
            lidar = self._lidar if self._lidar and now - self._lidar.timestamp <= self._sensors.lidar_stale_s else None
            proximity = tuple(
                r for r in self._proximity.values() if now - r.timestamp <= self._sensors.proximity_stale_s
            )

        if lidar is not None and self._sensors.fuse_lidar_distance:
            people = tuple(self._fuse(p, lidar) for p in people)
            objects = tuple(self._fuse(o, lidar) for o in objects)
        return WorldSnapshot(timestamp=now, people=people, objects=objects, lidar=lidar, proximity=proximity)

    def _fuse(self, observation: Observation, lidar: LidarScan) -> Observation:
        """Replaces the camera distance estimate with the lidar range in that direction.

        Assumes camera and lidar point the same way (set the lidar yaw offset
        in the robot adapter otherwise).
        """
        distance = lidar.min_range(observation.bearing_deg, self._sensors.lidar_fusion_half_width_deg)
        if distance is None:
            return observation
        return dataclasses.replace(observation, distance_m=distance, distance_source="lidar")
