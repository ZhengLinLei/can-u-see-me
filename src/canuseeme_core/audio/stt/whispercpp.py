"""whisper.cpp through pywhispercpp. Accurate, multilingual; ~200 MB RAM with `base`.

options: any whisper.cpp parameter accepted by pywhispercpp's Model (e.g. no_context: true).
stt.prompt becomes initial_prompt unless options sets one.
"""

import numpy as np

from canuseeme_core.audio.stt.base import SpeechToText
from canuseeme_core.config import SttConfig


class WhisperCppSTT(SpeechToText):
    def __init__(self, config: SttConfig):
        from pywhispercpp.model import Model

        options = dict(config.options)
        if config.prompt and config.prompt != "auto":
            options.setdefault("initial_prompt", config.prompt)
        self._model = Model(
            config.model_path,
            language=config.language,
            n_threads=config.threads,
            print_progress=False,
            print_realtime=False,
            **options,
        )

    def transcribe(self, audio: np.ndarray, sample_rate: int) -> str:
        segments = self._model.transcribe(audio.astype(np.float32))
        return " ".join(segment.text.strip() for segment in segments).strip()
