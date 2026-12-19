import json
from dataclasses import dataclass, field
from typing import Any

SOURCE_USER = "user"  # asked for by a person (goes through every policy)
SOURCE_REPLAN = "replan"  # proposed by the LLM after a failure
SOURCE_SYSTEM = "system"  # emitted by the brain itself (feedback gestures)

NOT_VISIBLE = "not_visible"  # target id the LLM may pick when the thing is not in view


@dataclass(frozen=True)
class ActionRequest:
    name: str
    target: str | None = None
    params: dict[str, Any] = field(default_factory=dict)
    source: str = SOURCE_USER
    utterance: str | None = None

    def signature(self) -> str:
        """Identity used to detect the same order repeated in a loop."""
        return json.dumps([self.name, self.target, self.params], sort_keys=True, default=str)

    def describe(self) -> str:
        parts = [self.name]
        if self.target:
            parts.append(self.target)
        parts += [f"{k}={v}" for k, v in self.params.items()]
        return " ".join(parts)

    @classmethod
    def from_llm(cls, data: Any, source: str, utterance: str | None) -> "ActionRequest | None":
        if not isinstance(data, dict) or not data.get("name"):
            return None
        return cls(
            name=str(data["name"]),
            target=data.get("target"),
            params=dict(data.get("params") or {}),
            source=source,
            utterance=utterance,
        )
