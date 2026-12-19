"""Face detection (YuNet) and 128-d embeddings (SFace), both from OpenCV."""

from dataclasses import dataclass

import cv2
import numpy as np

from canuseeme_core.config import FacesConfig
from canuseeme_core.perception.matching import normalize


@dataclass
class FaceDetection:
    box: tuple[int, int, int, int]  # x, y, width, height
    embedding: np.ndarray


class FaceAnalyzer:
    def __init__(self, config: FacesConfig):
        self._detector = cv2.FaceDetectorYN.create(config.detector_path, "", (320, 320), config.detection_score)
        self._recognizer = cv2.FaceRecognizerSF.create(config.recognizer_path, "")

    def analyze(self, frame: np.ndarray) -> list[FaceDetection]:
        height, width = frame.shape[:2]
        self._detector.setInputSize((width, height))
        _, detections = self._detector.detect(frame)
        if detections is None:
            return []
        faces = []
        for row in detections:
            aligned = self._recognizer.alignCrop(frame, row)
            embedding = normalize(self._recognizer.feature(aligned).flatten().astype(np.float32))
            x, y, w, h = (int(v) for v in row[:4])
            faces.append(FaceDetection((x, y, w, h), embedding))
        return faces
