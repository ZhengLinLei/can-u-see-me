"""Spoken replies to clear orders, from templates instead of the LLM.

Instant, never contradicts what the robot actually does, and saves an LLM call
per order. Covers both outcomes: the order started (confirmations) or safety
denied it (denials, by reason). A denial reason without a template returns
None so the caller can let the LLM explain it.
"""

import random
from collections import defaultdict

from canuseeme.settings import TalkerSettings
from canuseeme_core.actions.types import ActionRequest
from canuseeme_core.text import PhraseMatcher
from canuseeme_core.world.types import PersonObservation, WorldSnapshot


class Confirmations:
    def __init__(
        self, settings: TalkerSettings, aliases: dict[str, list[str]] | None = None, rng: random.Random | None = None
    ):
        self._settings = settings
        self._rng = rng or random.Random()
        self._last: dict[str, str] = {}
        self._labels = {label: PhraseMatcher([label, *words]) for label, words in (aliases or {}).items()}

    def phrase(self, request: ActionRequest, snapshot: WorldSnapshot) -> str:
        """Confirmation for an order that just started."""
        observation = snapshot.find(request.target) if request.target else None
        key, options = self._options(self._settings.confirmations, request, observation.kind if observation else None)
        return self._render(key, options or [""], request, snapshot)

    def denial(self, request: ActionRequest, reason: str | None, snapshot: WorldSnapshot) -> str | None:
        """Explanation for an order safety denied, or None if there is no template for `reason`."""
        options = self._settings.denials.get(reason or "")
        if not options:
            return None
        return self._render(f"denial.{reason}", options, request, snapshot)

    def _render(self, key: str, options: list[str], request: ActionRequest, snapshot: WorldSnapshot) -> str:
        fresh = [o for o in options if o != self._last.get(key)] or options
        template = self._rng.choice(fresh)
        self._last[key] = template

        observation = snapshot.find(request.target) if request.target else None
        words = self._settings.words
        values = defaultdict(
            str,
            target=self._target_name(observation),
            asked=self._asked(request),
            direction=words.get(str(request.params.get("direction", "")), ""),
            distance_cm=f"{float(request.params['distance_m']) * 100:.0f}" if "distance_m" in request.params else "",
            angle=f"{float(request.params['angle_deg']):.0f}" if "angle_deg" in request.params else "",
        )
        return template.format_map(values)

    @staticmethod
    def _options(table: dict[str, list[str]], request: ActionRequest, kind: str | None) -> tuple[str, list[str]]:
        for key in (f"{request.name}.{request.params.get('direction')}", f"{request.name}.{kind}", request.name, "default"):
            if table.get(key):
                return key, table[key]
        return "default", []

    def _target_name(self, observation) -> str:
        words = self._settings.words
        if observation is None:
            return ""
        if isinstance(observation, PersonObservation):
            return observation.name or words.get("unknown_person", "")
        return self._settings.object_names.get(observation.label, words.get("unknown_object", observation.label))

    def _asked(self, request: ActionRequest) -> str:
        """What the person asked for, from their own words ("ve hacia la botella" -> "la botella")."""
        utterance = request.utterance or ""
        for label, matcher in self._labels.items():
            if matcher.matches(utterance):
                return self._settings.object_names.get(label, label)
        return self._settings.words.get("unknown_object", "")
