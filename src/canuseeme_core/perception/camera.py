import cv2
import numpy as np

from canuseeme_core.config import CameraConfig


class Camera:
    def __init__(self, config: CameraConfig):
        self._config = config
        self._capture: cv2.VideoCapture | None = None

    def open(self) -> None:
        self._capture = cv2.VideoCapture(self._config.index)
        self._capture.set(cv2.CAP_PROP_FRAME_WIDTH, self._config.width)
        self._capture.set(cv2.CAP_PROP_FRAME_HEIGHT, self._config.height)
        self._capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # always the latest frame
        if not self._capture.isOpened():
            raise RuntimeError(f"cannot open camera {self._config.index}")

    def read(self) -> np.ndarray | None:
        if self._capture is None:
            return None
        ok, frame = self._capture.read()
        return frame if ok else None

    def release(self) -> None:
        if self._capture is not None:
            self._capture.release()
            self._capture = None
