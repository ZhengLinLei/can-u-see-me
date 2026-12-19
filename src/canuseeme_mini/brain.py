"""Brain for silent robots: orders in, actions out.

1. Keyword parser (deterministic, instant) handles clear orders.
2. If it can't, and the text contains an order word, a small LLM maps it
   to one action (optional: llm.enabled: false for keyword-only robots).
3. Feedback (denied, obstacle, lost target...) becomes a gesture, since the
   robot cannot speak. Gestures never trigger more gestures.
"""

import logging

from canuseeme_core.actions.keyword_parser import KeywordParser
from canuseeme_core.actions.types import SOURCE_SYSTEM, SOURCE_USER, ActionRequest
from canuseeme_core.brain.base import BaseBrain
from canuseeme_core.events import ActionFinished, Outcome, Utterance
from canuseeme_core.llm.base import LanguageModel
from canuseeme_core.runtime import Runtime
from canuseeme_core.text import PhraseMatcher
from canuseeme_core.world.types import WorldSnapshot
from canuseeme_mini.prompts import CONTEXT, SYSTEM_PROMPT, TURN
from canuseeme_mini.settings import MiniSettings

log = logging.getLogger(__name__)


class SilentBrain(BaseBrain):
    def __init__(self, runtime: Runtime, llm: LanguageModel | None, settings: MiniSettings):
        super().__init__(runtime)
        self.llm = llm
        self.settings = settings
        self.parser = KeywordParser(
            self.catalog, self.config.vision.objects.aliases, self.config.safety.person_target_words
        )
        self._order_words = PhraseMatcher(self.catalog.all_keywords(), fuzzy=True)

    def on_utterance(self, event: Utterance) -> None:
        if not self._order_words.matches(event.text):
            return  # people chatting near the robot: not for us
        snapshot = self.world.snapshot()
        request = self.parser.parse(event.text, snapshot)
        if request is None and self.llm is not None:
            request = self._ask_llm(event.text, snapshot)
        if request is None:
            self.gesture("not_understood")
            return
        verdict = self.request_action(request)
        if not verdict.allowed and verdict.reason:
            self.gesture(verdict.reason)

    def on_action_finished(self, event: ActionFinished) -> None:
        if event.request.source == SOURCE_SYSTEM:
            return  # a feedback gesture finished: never chain more gestures
        self.gesture("succeeded" if event.outcome is Outcome.SUCCEEDED else event.reason or "")

    def gesture(self, key: str) -> None:
        name = self.settings.feedback_gestures.get(key)
        if not name:
            return
        if self.catalog.get(name) is None:
            log.warning("feedback gesture %r is not in the action catalog", name)
            return
        self.request_action(ActionRequest(name, source=SOURCE_SYSTEM))

    def _ask_llm(self, text: str, snapshot: WorldSnapshot) -> ActionRequest | None:
        assert self.llm is not None
        context = self.context.text()
        system = SYSTEM_PROMPT.format(
            context=CONTEXT.format(text=context) if context else "", actions=self.catalog.describe()
        )
        turn = TURN.format(world=self.describe_world(snapshot), text=text)
        schema = {
            "type": "object",
            "properties": {"action": self.catalog.json_schema(snapshot.target_ids())},
            "required": ["action"],
            "additionalProperties": False,
        }
        data = self.llm.complete_json([{"role": "system", "content": system}, {"role": "user", "content": turn}], schema)
        return ActionRequest.from_llm((data or {}).get("action"), SOURCE_USER, text)
