"""The actions this robot can perform, loaded from config/actions.yaml.

The catalog is the single source of truth for: what the LLM is allowed to
emit (JSON schema), what the prompt lists, which words count as an order,
parameter limits, and which executor runs each action.
"""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from canuseeme_core.actions.types import NOT_VISIBLE

TARGET_NONE = "none"
TARGET_REQUIRED = "required"
TARGET_OPTIONAL = "optional"

MOTION_EXECUTORS = {"move", "turn", "go_to", "look_at"}


@dataclass(frozen=True)
class ParamSpec:
    name: str
    type: str  # number | integer | enum | string
    default: Any = None
    minimum: float | None = None
    maximum: float | None = None
    values: tuple[str, ...] = ()
    keywords: dict[str, tuple[str, ...]] = field(default_factory=dict)  # enum value -> phrases
    units: dict[str, float] = field(default_factory=dict)  # unit word -> multiplier

    def json_schema(self) -> dict:
        if self.type == "enum":
            return {"enum": list(self.values)}
        if self.type == "integer":
            schema: dict[str, Any] = {"type": "integer"}
            if self.minimum is not None:
                schema["minimum"] = int(self.minimum)
            if self.maximum is not None:
                schema["maximum"] = int(self.maximum)
            return schema
        return {"type": self.type}

    def describe(self) -> str:
        if self.type == "enum":
            return f"{self.name}: {'|'.join(self.values)}"
        if self.minimum is not None and self.maximum is not None:
            return f"{self.name}: {self.minimum:g}-{self.maximum:g}"
        return f"{self.name}: {self.type}"


@dataclass(frozen=True)
class ActionSpec:
    name: str
    executor: str  # built-in executor name or "package.module:TaskClass"
    description: str = ""
    keywords: tuple[str, ...] = ()
    target: str = TARGET_NONE
    target_kinds: tuple[str, ...] = ("object", "person")
    params: tuple[ParamSpec, ...] = ()
    command: str | None = None  # name sent to the robot adapter for gestures
    duration_s: float | None = None
    motion: bool | None = None  # override for custom executors

    @property
    def moves(self) -> bool:
        return self.motion if self.motion is not None else self.executor in MOTION_EXECUTORS

    def param(self, name: str) -> ParamSpec | None:
        return next((p for p in self.params if p.name == name), None)


def _param_from_dict(name: str, data: dict) -> ParamSpec:
    return ParamSpec(
        name=name,
        type=data.get("type", "number"),
        default=data.get("default"),
        minimum=data.get("min"),
        maximum=data.get("max"),
        values=tuple(data.get("values", ())),
        keywords={value: tuple(words) for value, words in (data.get("keywords") or {}).items()},
        units={unit: float(mult) for unit, mult in (data.get("units") or {}).items()},
    )


def _action_from_dict(name: str, data: dict) -> ActionSpec:
    return ActionSpec(
        name=name,
        executor=data.get("executor", "gesture"),
        description=data.get("description", ""),
        keywords=tuple(data.get("keywords", ())),
        target=data.get("target", TARGET_NONE),
        target_kinds=tuple(data.get("target_kinds", ("object", "person"))),
        params=tuple(_param_from_dict(p, d or {}) for p, d in (data.get("params") or {}).items()),
        command=data.get("command"),
        duration_s=data.get("duration_s"),
        motion=data.get("motion"),
    )


class ActionCatalog:
    def __init__(self, specs: Iterable[ActionSpec]):
        self._specs = {spec.name: spec for spec in specs}

    @classmethod
    def load(cls, path: str | Path) -> "ActionCatalog":
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        return cls.from_dict(data)

    @classmethod
    def from_dict(cls, data: dict) -> "ActionCatalog":
        return cls(_action_from_dict(name, d or {}) for name, d in (data.get("actions") or {}).items())

    def __iter__(self) -> Iterator[ActionSpec]:
        return iter(self._specs.values())

    def get(self, name: str) -> ActionSpec | None:
        return self._specs.get(name)

    def all_keywords(self) -> list[str]:
        """Every phrase that marks an utterance as an order (stop excluded)."""
        return [k for spec in self if spec.executor != "stop" for k in spec.keywords]

    def json_schema(self, target_ids: Iterable[str], include: Iterable[str] | None = None) -> dict:
        """Schema for one action or null. Targets are restricted to ids in view,
        plus "not_visible" so the model has a valid way to say "it isn't here"."""
        targets = [*dict.fromkeys(target_ids), NOT_VISIBLE]
        allowed = set(include) if include is not None else None
        variants: list[dict] = [{"type": "null"}]
        for spec in self:
            if allowed is None or spec.name in allowed:
                variants.append(self._action_schema(spec, targets))
        return {"anyOf": variants}

    def describe(self, include: Iterable[str] | None = None) -> str:
        allowed = set(include) if include is not None else None
        lines = []
        for spec in self:
            if allowed is not None and spec.name not in allowed:
                continue
            args = []
            if spec.target != TARGET_NONE:
                args.append("target" if spec.target == TARGET_REQUIRED else "target?")
            args += [p.describe() for p in spec.params]
            examples = f" (e.g. {', '.join(spec.keywords[:3])})" if spec.keywords else ""
            lines.append(f"- {spec.name}({'; '.join(args)}): {spec.description}{examples}")
        return "\n".join(lines)

    @staticmethod
    def _action_schema(spec: ActionSpec, targets: list[str]) -> dict:
        properties: dict[str, Any] = {"name": {"const": spec.name}}
        required = ["name"]
        if spec.target == TARGET_REQUIRED:
            properties["target"] = {"enum": targets}
            required.append("target")
        elif spec.target == TARGET_OPTIONAL:
            properties["target"] = {"anyOf": [{"enum": targets}, {"type": "null"}]}
            required.append("target")
        if spec.params:
            # Params with a default are optional, so the model can leave out
            # what the person didn't say instead of inventing a value.
            properties["params"] = {
                "type": "object",
                "properties": {p.name: p.json_schema() for p in spec.params},
                "required": [p.name for p in spec.params if p.default is None],
                "additionalProperties": False,
            }
            required.append("params")
        return {"type": "object", "properties": properties, "required": required, "additionalProperties": False}
