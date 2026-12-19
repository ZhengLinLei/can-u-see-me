import logging
from abc import ABC, abstractmethod

from canuseeme_core.config import AudioConfig, TtsConfig

log = logging.getLogger(__name__)


class TextToSpeech(ABC):
    def __init__(self, tts: TtsConfig, audio: AudioConfig):
        self.tts_config = tts
        self.audio_config = audio

    @abstractmethod
    def speak(self, text: str) -> None:
        """Synthesizes and plays `text`. Blocks until playback ends."""


class SilentTTS(TextToSpeech):
    """Logs instead of speaking (development without speakers)."""

    def speak(self, text: str) -> None:
        log.info("say: %s", text)
