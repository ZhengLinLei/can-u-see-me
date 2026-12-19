from typing import Any, Protocol


class LanguageModel(Protocol):
    def complete_json(self, messages: list[dict], schema: dict) -> dict[str, Any] | None:
        """Chat completion forced to match `schema`. None if the output is unusable."""
        ...

    def complete_text(self, messages: list[dict], max_tokens: int) -> str:
        """Free-text chat completion."""
        ...
