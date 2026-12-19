"""Text-to-speech backends. Pick one with tts.backend in the config.

Custom backend: subclass TextToSpeech, take (tts: TtsConfig, audio: AudioConfig)
in the constructor and set tts.backend: "your_pkg.module:YourTTS".
"""

from canuseeme_core.audio.tts.base import TextToSpeech
from canuseeme_core.config import AudioConfig, TtsConfig
from canuseeme_core.plugins import resolve

BUILTIN_TTS = {
    "piper": "canuseeme_core.audio.tts.piper:PiperTTS",
    "espeak": "canuseeme_core.audio.tts.espeak:EspeakTTS",
    "none": "canuseeme_core.audio.tts.base:SilentTTS",
}


def create_tts(tts: TtsConfig, audio: AudioConfig) -> TextToSpeech:
    return resolve(tts.backend, BUILTIN_TTS)(tts, audio)
