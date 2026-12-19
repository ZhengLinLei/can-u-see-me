"""Vosk (Kaldi). Very light (~50 MB model, ~150 MB RAM), good for fixed commands.

options:
  grammar: [avanza, gira, izquierda, ...]   # optional: restrict vocabulary -> fewer errors
"""

import json

import numpy as np

from canuseeme_core.audio.stt.base import SpeechToText
from canuseeme_core.config import SttConfig


class VoskSTT(SpeechToText):
    def __init__(self, config: SttConfig):
        from vosk import KaldiRecognizer, Model, SetLogLevel

        SetLogLevel(-1)
        self._model = Model(config.model_path)
        self._recognizer_cls = KaldiRecognizer
        grammar = config.options.get("grammar")
        self._grammar = json.dumps([*grammar, "[unk]"]) if grammar else None

    def transcribe(self, audio: np.ndarray, sample_rate: int) -> str:
        args = (self._model, float(sample_rate)) + ((self._grammar,) if self._grammar else ())
        recognizer = self._recognizer_cls(*args)
        recognizer.AcceptWaveform((np.clip(audio, -1.0, 1.0) * 32767).astype(np.int16).tobytes())
        text = json.loads(recognizer.FinalResult()).get("text", "")
        return text.replace("[unk]", "").strip()
