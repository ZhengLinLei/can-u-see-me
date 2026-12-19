"""Safety policies: deterministic checks every action passes before it runs.

Each policy either approves the request (possibly adjusted, e.g. clamped
params) or denies it with a reason. The LLM never has the last word: if it
hallucinates an order, a target or a parameter, a policy stops it here.

To add your own, subclass Policy and list "your_pkg.module:YourPolicy" in
safety.policies (see examples/custom_policy.py).
"""

import dataclasses
from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass

from canuseeme_core.actions.catalog import TARGET_NONE, TARGET_REQUIRED, ActionCatalog, ActionSpec
from canuseeme_core.actions.types import NOT_VISIBLE, SOURCE_USER, ActionRequest
from canuseeme_core.config import Config
from canuseeme_core.safety import reasons
from canuseeme_core.safety.obstacles import ObstacleChecker
from canuseeme_core.text import PhraseMatcher
from canuseeme_core.world.types import PersonObservation, WorldSnapshot

MOVE_HEADINGS = {"forward": 0.0, "backward": 180.0, "left": 90.0, "right": -90.0}


@dataclass(frozen=True)
class Verdict:
    allowed: bool
    request: ActionRequest
    reason: str | None = None
    detail: str = ""


@dataclass(frozen=True)
class SafetyContext:
    snapshot: WorldSnapshot
    now: float


class Policy(ABC):
    def __init__(self, config: Config, catalog: ActionCatalog, obstacles: ObstacleChecker):
        self.config = config
        self.catalog = catalog
        self.obstacles = obstacles

    @abstractmethod
    def check(self, request: ActionRequest, ctx: SafetyContext) -> Verdict: ...

    def accepted(self, request: ActionRequest, ctx: SafetyContext) -> None:
        """Called once the request passed every policy (for stateful policies)."""

    def spec(self, request: ActionRequest) -> ActionSpec:
        spec = self.catalog.get(request.name)
        assert spec is not None, "CatalogPolicy runs first and rejects unknown actions"
        return spec

    @staticmethod
    def ok(request: ActionRequest) -> Verdict:
        return Verdict(True, request)

    @staticmethod
    def deny(request: ActionRequest, reason: str, detail: str) -> Verdict:
        return Verdict(False, request, reason, detail)


class CatalogPolicy(Policy):
    """The action exists, has the target it needs, and params are valid (clamped or denied)."""

    def check(self, request, ctx):
        spec = self.catalog.get(request.name)
        if spec is None:
            return self.deny(request, reasons.UNKNOWN_ACTION, f"'{request.name}' is not an action")

        target = request.target
        if spec.target == TARGET_NONE:
            target = None
        elif spec.target == TARGET_REQUIRED and not target:
            return self.deny(request, reasons.INVALID_PARAMS, f"'{spec.name}' needs a target")

        params = {}
        for param in spec.params:
            value = request.params.get(param.name, param.default)
            if value is None:
                continue
            if param.type == "enum":
                if value not in param.values:
                    return self.deny(request, reasons.INVALID_PARAMS, f"{param.name}={value!r} is not valid")
            elif param.type in ("number", "integer"):
                try:
                    value = float(value)
                except (TypeError, ValueError):
                    return self.deny(request, reasons.INVALID_PARAMS, f"{param.name} must be a number")
                low = param.minimum if param.minimum is not None else value
                high = param.maximum if param.maximum is not None else value
                if not low <= value <= high:
                    if not self.config.safety.clamp_params:
                        return self.deny(request, reasons.INVALID_PARAMS, f"{param.name}={value} out of range")
                    value = min(max(value, low), high)
                if param.type == "integer":
                    value = int(round(value))
            params[param.name] = value

        return self.ok(dataclasses.replace(request, target=target, params=params))


class CommandIntentPolicy(Policy):
    """A person's utterance must contain an order word before the robot acts on it.

    Stops the classic hallucination: "hola, ¿cómo te llamas?" -> the LLM decides to walk.
    """

    def __init__(self, config, catalog, obstacles):
        super().__init__(config, catalog, obstacles)
        self._order_words = PhraseMatcher(catalog.all_keywords(), fuzzy=True)

    def check(self, request, ctx):
        if request.source != SOURCE_USER or self.spec(request).executor == "stop":
            return self.ok(request)
        if request.utterance and self._order_words.matches(request.utterance):
            return self.ok(request)
        return self.deny(request, reasons.NOT_A_COMMAND, "the person did not give an order")


class TargetGroundingPolicy(Policy):
    """The target must be something actually in view right now."""

    def check(self, request, ctx):
        if not request.target:
            return self.ok(request)
        observation = ctx.snapshot.find(request.target)
        if observation is None:
            what = "what was asked for" if request.target == NOT_VISIBLE else f"'{request.target}'"
            return self.deny(request, reasons.TARGET_NOT_FOUND, f"{what} is not in view")
        if observation.kind not in self.spec(request).target_kinds:
            return self.deny(request, reasons.INVALID_PARAMS, f"'{request.name}' cannot target a {observation.kind}")
        return self.ok(request)


class TargetMentionPolicy(Policy):
    """The target must be what the person named ("la manzana" -> apple), not
    another visible thing the LLM picked instead."""

    def __init__(self, config, catalog, obstacles):
        super().__init__(config, catalog, obstacles)
        self._aliases = config.vision.objects.aliases
        self._person_words = PhraseMatcher(config.safety.person_target_words)

    def check(self, request, ctx):
        if request.source != SOURCE_USER or not request.target:
            return self.ok(request)
        observation = ctx.snapshot.find(request.target)
        if observation is None:
            return self.ok(request)  # TargetGroundingPolicy handles it
        utterance = request.utterance or ""

        if isinstance(observation, PersonObservation):
            names = [observation.name] if observation.name else []
            if PhraseMatcher(names).matches(utterance) or self._person_words.matches(utterance):
                return self.ok(request)
        else:
            words = [observation.label, *self._aliases.get(observation.label, [])]
            if PhraseMatcher(words).matches(utterance):
                return self.ok(request)
        return self.deny(request, reasons.TARGET_NOT_MENTIONED, f"the person did not ask for '{request.target}'")


class KnownSpeakerPolicy(Policy):
    """Optional: only obey movement orders while a known person is in view."""

    def check(self, request, ctx):
        if request.source == SOURCE_USER and self.spec(request).moves and not ctx.snapshot.known_people():
            return self.deny(request, reasons.UNKNOWN_SPEAKER, "no known person is in view")
        return self.ok(request)


class ObstaclePolicy(Policy):
    """Don't start moving towards something already too close."""

    def check(self, request, ctx):
        spec = self.spec(request)
        if not spec.moves:
            return self.ok(request)
        result = self.obstacles.check(ctx.snapshot, motion_heading(request, spec, ctx.snapshot))
        if result.blocked:
            return self.deny(request, result.reason or reasons.OBSTACLE, result.detail)
        return self.ok(request)


class RateLimitPolicy(Policy):
    """Breaks loops: too many actions, or the same one over and over."""

    def __init__(self, config, catalog, obstacles):
        super().__init__(config, catalog, obstacles)
        self._history: deque[tuple[float, str]] = deque()

    def check(self, request, ctx):
        if self.spec(request).executor == "stop":
            return self.ok(request)
        self._forget(ctx.now)
        cfg = self.config.safety
        if len(self._history) >= cfg.max_actions_per_window:
            return self.deny(request, reasons.RATE_LIMITED, "too many actions in a short time")
        same = sum(1 for _, signature in self._history if signature == request.signature())
        if same >= cfg.max_identical_actions:
            return self.deny(request, reasons.REPEATED_ACTION, "the same action was repeated too many times")
        return self.ok(request)

    def accepted(self, request, ctx):
        self._history.append((ctx.now, request.signature()))

    def _forget(self, now: float) -> None:
        while self._history and now - self._history[0][0] > self.config.safety.rate_window_s:
            self._history.popleft()


def motion_heading(request: ActionRequest, spec: ActionSpec, snapshot: WorldSnapshot) -> float | None:
    """Direction of travel for obstacle checks; None = rotation in place."""
    if spec.executor == "move":
        return MOVE_HEADINGS.get(request.params.get("direction", "forward"), 0.0)
    if spec.executor == "go_to":
        observation = snapshot.find(request.target)
        return observation.bearing_deg if observation else 0.0
    return None


BUILTIN_POLICIES: dict[str, type[Policy]] = {
    "catalog": CatalogPolicy,
    "command_intent": CommandIntentPolicy,
    "target_grounding": TargetGroundingPolicy,
    "target_mention": TargetMentionPolicy,
    "known_speaker": KnownSpeakerPolicy,
    "obstacle": ObstaclePolicy,
    "rate_limit": RateLimitPolicy,
}
