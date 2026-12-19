"""Object detection with any YOLOv8/YOLO11 ONNX export, through OpenCV dnn."""

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from canuseeme_core.config import ObjectsConfig

NMS_IOU = 0.45

COCO_LABELS = [
    "person", "bicycle", "car", "motorcycle", "airplane", "bus", "train", "truck", "boat",
    "traffic light", "fire hydrant", "stop sign", "parking meter", "bench", "bird", "cat",
    "dog", "horse", "sheep", "cow", "elephant", "bear", "zebra", "giraffe", "backpack",
    "umbrella", "handbag", "tie", "suitcase", "frisbee", "skis", "snowboard", "sports ball",
    "kite", "baseball bat", "baseball glove", "skateboard", "surfboard", "tennis racket",
    "bottle", "wine glass", "cup", "fork", "knife", "spoon", "bowl", "banana", "apple",
    "sandwich", "orange", "broccoli", "carrot", "hot dog", "pizza", "donut", "cake", "chair",
    "couch", "potted plant", "bed", "dining table", "toilet", "tv", "laptop", "mouse",
    "remote", "keyboard", "cell phone", "microwave", "oven", "toaster", "sink",
    "refrigerator", "book", "clock", "vase", "scissors", "teddy bear", "hair drier",
    "toothbrush",
]  # fmt: skip


@dataclass
class Detection:
    label: str
    confidence: float
    box: tuple[float, float, float, float]  # x, y, width, height in frame pixels


class ObjectDetector:
    def __init__(self, config: ObjectsConfig):
        self._net = cv2.dnn.readNetFromONNX(config.model_path)
        self._score = config.score
        self._size = config.input_size
        self._labels = (
            Path(config.labels_path).read_text(encoding="utf-8").splitlines() if config.labels_path else COCO_LABELS
        )

    def detect(self, frame: np.ndarray) -> list[Detection]:
        height, width = frame.shape[:2]
        blob = cv2.dnn.blobFromImage(frame, 1 / 255.0, (self._size, self._size), swapRB=True, crop=False)
        self._net.setInput(blob)
        # (1, 4 + classes, candidates) -> (candidates, 4 + classes)
        predictions = self._net.forward()[0].T

        class_scores = predictions[:, 4:]
        class_ids = np.argmax(class_scores, axis=1)
        confidences = class_scores[np.arange(len(class_ids)), class_ids]
        keep = confidences >= self._score
        if not np.any(keep):
            return []

        sx, sy = width / self._size, height / self._size
        boxes = [
            [float((cx - w / 2) * sx), float((cy - h / 2) * sy), float(w * sx), float(h * sy)]
            for cx, cy, w, h in predictions[keep, :4]
        ]
        scores = confidences[keep].astype(float).tolist()
        kept_ids = class_ids[keep]
        indices = np.array(cv2.dnn.NMSBoxes(boxes, scores, self._score, NMS_IOU)).flatten()
        return [Detection(self._labels[int(kept_ids[i])], scores[i], tuple(boxes[i])) for i in indices]
