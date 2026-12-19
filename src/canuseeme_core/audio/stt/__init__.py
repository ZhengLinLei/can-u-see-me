"""Speech-to-text backends. Pick one with stt.backend in the config.

Custom backend: subclass SpeechToText, take (config: SttConfig) in the
constructor and set stt.backend: "your_pkg.module:YourSTT".
"""

from canuseeme_core.actions.catalog import ActionCatalog
from canuseeme_core.audio.stt.base import SpeechToText
from canuseeme_core.config import SttConfig
from canuseeme_core.plugins import resolve

AUTO_PROMPT = "auto"

BUILTIN_STT = {
    "whispercpp": "canuseeme_core.audio.stt.whispercpp:WhisperCppSTT",
    "vosk": "canuseeme_core.audio.stt.vosk:VoskSTT",
}


def create_stt(config: SttConfig) -> SpeechToText:
    return resolve(config.backend, BUILTIN_STT)(config)


def vocabulary_prompt(robot_name: str, catalog: ActionCatalog) -> str:
    """The robot's name and every order keyword, as a comma-separated list. Measured with
    Whisper base: a plain list fixes orders without hurting chat; full sentences hurt chat."""
    words = dict.fromkeys([robot_name, *(k for spec in catalog for k in spec.keywords)])
    return ", ".join(words) + "."
