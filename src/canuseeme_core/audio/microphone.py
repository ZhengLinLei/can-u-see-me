"""Captures mono float32 audio frames from the microphone."""

import queue
import threading
from collections.abc import Iterator

import numpy as np
import sounddevice as sd

from canuseeme_core.config import AudioConfig


class Microphone:
    def __init__(self, config: AudioConfig):
        self._config = config
        self._queue: queue.Queue[np.ndarray] = queue.Queue(maxsize=200)  # ~6 s of audio
        self._stream: sd.InputStream | None = None

    def start(self) -> None:
        self._stream = sd.InputStream(
            samplerate=self._config.sample_rate,
            channels=1,
            dtype="float32",
            blocksize=self._config.frame_size,
            device=self._config.input_device,
            callback=self._on_audio,
        )
        self._stream.start()

    def stop(self) -> None:
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None

    def frames(self, halt: threading.Event) -> Iterator[np.ndarray]:
        """Yields frames of `frame_size` samples until `halt` is set."""
        while not halt.is_set():
            try:
                yield self._queue.get(timeout=0.2)
            except queue.Empty:
                continue

    def _on_audio(self, indata: np.ndarray, frames: int, time_info, status) -> None:
        # Runs on the audio thread: copy and hand off, nothing else.
        try:
            self._queue.put_nowait(indata[:, 0].copy())
        except queue.Full:
            pass  # the consumer is busy; dropping audio beats growing memory
