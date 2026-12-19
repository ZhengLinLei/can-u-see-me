"""Language model backends, loaded in-process (no server).

Custom backend: any class with complete_json / complete_text (see LanguageModel),
taking (config: LlmConfig), set as llm.backend: "your_pkg.module:YourLLM".
"""

from canuseeme_core.config import LlmConfig
from canuseeme_core.llm.base import LanguageModel
from canuseeme_core.plugins import resolve

BUILTIN_LLM = {"llamacpp": "canuseeme_core.llm.llamacpp:LlamaCppModel"}


def create_llm(config: LlmConfig) -> LanguageModel:
    return resolve(config.backend, BUILTIN_LLM)(config)
