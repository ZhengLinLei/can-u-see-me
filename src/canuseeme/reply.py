"""The JSON the LLM must answer with, and its parsed form."""

import json
from dataclasses import dataclass, field
from typing import Any

from canuseeme_core.actions.catalog import ActionCatalog


@dataclass
class Reply:
    say: str
    action: dict[str, Any] | None = None
    remember: list[tuple[str, str]] = field(default_factory=list)  # (person name, fact)
    new_person_name: str | None = None

    @classmethod
    def from_dict(cls, data: dict | None, fallback_say: str) -> "Reply":
        if not data:
            return cls(say=fallback_say)
        remember = [
            (str(item.get("person", "")).strip(), str(item.get("fact", "")).strip())
            for item in data.get("remember") or []
            if isinstance(item, dict)
        ]
        name = data.get("new_person_name")
        return cls(
            say=str(data.get("say") or fallback_say).strip(),
            action=data.get("action") if isinstance(data.get("action"), dict) else None,
            remember=[(p, f) for p, f in remember if p and f],
            new_person_name=str(name).strip() if name else None,
        )

    def to_json(self) -> str:
        """How the reply is stored in the conversation history."""
        return json.dumps({"action": self.action, "say": self.say}, ensure_ascii=False)


def reply_schema(catalog: ActionCatalog, target_ids: list[str], allow_action: bool) -> dict:
    # "action" comes first so the spoken text is written knowing what it decided.
    return {
        "type": "object",
        "properties": {
            "action": catalog.json_schema(target_ids) if allow_action else {"type": "null"},
            "say": {"type": "string"},
            "remember": {
                "type": "array",
                "maxItems": 3,
                "items": {
                    "type": "object",
                    "properties": {"person": {"type": "string"}, "fact": {"type": "string"}},
                    "required": ["person", "fact"],
                    "additionalProperties": False,
                },
            },
            "new_person_name": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        },
        "required": ["action", "say", "remember", "new_person_name"],
        "additionalProperties": False,
    }
