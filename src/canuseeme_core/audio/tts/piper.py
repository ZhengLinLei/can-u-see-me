"""Piper neural TTS (piper-tts >= 1.3). ~100 MB RAM with a `medium` voice."""

import numpy as np
import sounddevice as sd

from canuseeme_core.audio.tts.base import TextToSpeech


class PiperTTS(TextToSpeech):
    def __init__(self, tts, audio):
        super().__init__(tts, audio)
        from piper import PiperVoice

        self._voice = PiperVoice.load(tts.voice_path)

    def speak(self, text: str) -> None:
        if not text.strip():
            return
        chunks = list(self._voice.synthesize(text))
        if not chunks:
            return
        audio = np.concatenate([chunk.audio_int16_array for chunk in chunks])
        sd.play(audio, samplerate=chunks[0].sample_rate, device=self.audio_config.output_device)
        sd.wait()
