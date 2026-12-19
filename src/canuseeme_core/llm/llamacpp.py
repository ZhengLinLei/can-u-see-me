"""Any GGUF model through llama-cpp-python, in the same process.

JSON output is enforced with a grammar built from the schema: the model
cannot produce anything that doesn't match (unknown actions, invented
target ids, malformed JSON).
"""

import json
import logging
import re

from canuseeme_core.config import LlmConfig

log = logging.getLogger(__name__)

THINK_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL)


class LlamaCppModel:
    def __init__(self, config: LlmConfig):
        from llama_cpp import Llama

        self._config = config
        self._llm = Llama(
            model_path=config.model_path,
            n_ctx=config.context_size,
            n_threads=config.threads,
            n_gpu_layers=config.gpu_layers,
            chat_format=config.chat_format,
            verbose=False,
        )

    def complete_json(self, messages, schema):
        content = self._complete(messages, self._config.max_tokens, {"type": "json_object", "schema": schema})
        try:
            data = json.loads(content)
        except json.JSONDecodeError:
            log.warning("LLM returned invalid JSON: %r", content[:200])
            return None
        return data if isinstance(data, dict) else None

    def complete_text(self, messages, max_tokens):
        return THINK_BLOCK.sub("", self._complete(messages, max_tokens)).strip()

    def _complete(self, messages: list[dict], max_tokens: int, response_format: dict | None = None) -> str:
        kwargs = {
            "messages": self._with_suffix(messages),
            "temperature": self._config.temperature,
            "max_tokens": max_tokens,
            "repeat_penalty": self._config.repeat_penalty,
        }
        if response_format is not None:
            kwargs["response_format"] = response_format
        result = self._llm.create_chat_completion(**kwargs)
        return result["choices"][0]["message"]["content"] or ""

    def _with_suffix(self, messages: list[dict]) -> list[dict]:
        suffix = self._config.prompt_suffix
        if not suffix or not messages or messages[-1]["role"] != "user":
            return messages
        last = {**messages[-1], "content": messages[-1]["content"] + suffix}
        return [*messages[:-1], last]
