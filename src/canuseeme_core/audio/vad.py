"""Silero VAD (ONNX, no torch) that groups microphone frames into utterances."""

from collections import deque
from collections.abc import Iterable, Iterator

import numpy as np
import onnxruntime as ort

from canuseeme_core.config import AudioConfig, VadConfig


class VoiceActivityDetector:
    # Silero v5 expects the last 64 samples of the previous frame prepended (16 kHz).
    CONTEXT_SIZE = 64

    def __init__(self, vad_config: VadConfig, audio_config: AudioConfig):
        self._config = vad_config
        self._sample_rate = audio_config.sample_rate
        self._frame_ms = audio_config.frame_size / audio_config.sample_rate * 1000

        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        self._session = ort.InferenceSession(
            vad_config.model_path, sess_options=options, providers=["CPUExecutionProvider"]
        )
        self.reset()

    def reset(self) -> None:
        self._state = np.zeros((2, 1, 128), dtype=np.float32)
        self._context = np.zeros(self.CONTEXT_SIZE, dtype=np.float32)

    def speech_probability(self, frame: np.ndarray) -> float:
        x = np.concatenate([self._context, frame]).astype(np.float32).reshape(1, -1)
        output, self._state = self._session.run(
            None, {"input": x, "state": self._state, "sr": np.array(self._sample_rate, dtype=np.int64)}
        )
        self._context = frame[-self.CONTEXT_SIZE :]
        return float(output[0][0])

    def utterances(self, frames: Iterable[np.ndarray]) -> Iterator[np.ndarray | None]:
        """Yields one audio array per spoken utterance.

        Yields None once after `idle_timeout_s` without speech, so the caller
        can close the conversation.
        """
        cfg = self._config
        pre_roll: deque[np.ndarray] = deque(maxlen=max(1, int(cfg.pre_roll_ms / self._frame_ms)))
        speech: list[np.ndarray] = []
        speech_ms = silence_ms = idle_ms = 0.0
        idle_reported = False

        for frame in frames:
            is_speech = self.speech_probability(frame) >= cfg.threshold

            if not speech:
                if is_speech:
                    speech = [*pre_roll, frame]
                    speech_ms, silence_ms = self._frame_ms, 0.0
                    continue
                pre_roll.append(frame)
                idle_ms += self._frame_ms
                if idle_ms >= cfg.idle_timeout_s * 1000 and not idle_reported:
                    idle_reported = True
                    yield None
                continue

            speech.append(frame)
            if is_speech:
                speech_ms += self._frame_ms
                silence_ms = 0.0
            else:
                silence_ms += self._frame_ms

            too_long = len(speech) * self._frame_ms >= cfg.max_utterance_s * 1000
            if silence_ms >= cfg.min_silence_ms or too_long:
                if speech_ms >= cfg.min_speech_ms:
                    yield np.concatenate(speech)
                    idle_ms, idle_reported = 0.0, False
                speech = []
                pre_roll.clear()
