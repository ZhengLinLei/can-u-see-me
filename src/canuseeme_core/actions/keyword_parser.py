"""Deterministic order parser: keywords -> ActionRequest, without any LLM.

Returns None when the text is not clearly one order, so the caller can fall
back to the LLM or ignore it. Everything it knows comes from the catalog
(action keywords, enum keywords, units) and the label aliases in the config.
"""

import re

from canuseeme_core.actions.catalog import TARGET_NONE, TARGET_REQUIRED, ActionCatalog, ActionSpec
from canuseeme_core.actions.types import NOT_VISIBLE, SOURCE_USER, ActionRequest
from canuseeme_core.text import PhraseMatcher, normalize, words_to_numbers
from canuseeme_core.world.types import WorldSnapshot

NUMBER_WITH_UNIT = re.compile(r"(\d+(?:\.\d+)?)\s*([a-z]+)")


class KeywordParser:
    def __init__(self, catalog: ActionCatalog, aliases: dict[str, list[str]], person_words: list[str]):
        self._catalog = catalog
        self._actions = {
            spec.name: PhraseMatcher(spec.keywords, fuzzy=True)
            for spec in catalog
            if spec.keywords and spec.executor != "stop"  # stop is handled by the listener
        }
        self._labels = {label: PhraseMatcher([label, *words]) for label, words in aliases.items()}
        self._person_words = PhraseMatcher(person_words)

    def parse(self, text: str, snapshot: WorldSnapshot) -> ActionRequest | None:
        candidates = [self._catalog.get(name) for name, matcher in self._actions.items() if matcher.matches(text)]
        if not candidates:
            return None

        target = self._find_target(text, snapshot)
        if target is not None:
            preferred = [s for s in candidates if s.target != TARGET_NONE]
        else:
            preferred = [s for s in candidates if s.target != TARGET_REQUIRED]
        if len(preferred) != 1:
            return None  # ambiguous

        spec = preferred[0]
        return ActionRequest(
            name=spec.name,
            target=target if spec.target != TARGET_NONE else None,
            params=self._parse_params(spec, text),
            source=SOURCE_USER,
            utterance=text,
        )

    def _find_target(self, text: str, snapshot: WorldSnapshot) -> str | None:
        for person in snapshot.known_people():
            if PhraseMatcher([person.name]).matches(text):
                return person.id

        for label, matcher in self._labels.items():
            if matcher.matches(text):
                visible = [o for o in snapshot.objects if o.label == label]
                if not visible:
                    return NOT_VISIBLE  # asked for something that is not here
                return min(visible, key=lambda o: o.distance_m if o.distance_m is not None else 1e9).id

        if self._person_words.matches(text) and snapshot.people:
            return min(snapshot.people, key=lambda p: p.distance_m if p.distance_m is not None else 1e9).id
        return None

    @staticmethod
    def _parse_params(spec: ActionSpec, text: str) -> dict:
        normalized = normalize(text)
        params = {}
        for param in spec.params:
            if param.keywords:
                for value, phrases in param.keywords.items():
                    if PhraseMatcher(phrases).matches(normalized):
                        params[param.name] = value
                        break
            if param.units:
                for number, unit in NUMBER_WITH_UNIT.findall(words_to_numbers(normalized)):
                    if unit in param.units:
                        params[param.name] = float(number) * param.units[unit]
                        break
        return params
