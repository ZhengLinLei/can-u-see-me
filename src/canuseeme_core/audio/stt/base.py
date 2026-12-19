from abc import ABC, abstractmethod

import numpy as np


class SpeechToText(ABC):
    @abstractmethod
    def transcribe(self, audio: np.ndarray, sample_rate: int) -> str:
        """audio: mono float32 in [-1, 1]. Returns the text ("" if nothing understood)."""
