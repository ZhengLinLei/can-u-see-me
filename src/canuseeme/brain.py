"""Brain for talking robots: every utterance gets a spoken reply and, if it
was an order, an action that goes through the safety pipeline.

Who decides the action (deterministic first, small LLMs are unreliable at it):
  1. Chat (no order words)        -> LLM replies, actions disabled in the schema.
  2. Clear order (keyword parser) -> the parser decides and safety checks; a
                                     template confirms or explains the denial
                                     (no LLM; the LLM only for reasons without
                                     a template).
  3. Order the parser can't read  -> the LLM proposes the action, safety checks.

Feedback loop: when an action is denied or fails (obstacle, target not in
view...), the LLM gets an EVENT and explains it naturally. It may propose one
alternative action (`max_replans`), which goes through safety again.
"""

import difflib
import logging

from canuseeme.confirmations import Confirmations
from canuseeme.conversation import Conversation
from canuseeme.prompts import (
    CONTEXT,
    EVENT_DENIED,
    EVENT_FAILED,
    EVENT_SUCCEEDED,
    EXAMPLE,
    GROUNDING_HINT,
    NO_REPEAT_HINT,
    NOTE_DENIED,
    SYSTEM_PROMPT,
)
from canuseeme.reply import Reply, reply_schema
from canuseeme.settings import TalkerSettings
from canuseeme_core.actions.keyword_parser import KeywordParser
from canuseeme_core.actions.types import SOURCE_REPLAN, SOURCE_SYSTEM, SOURCE_USER, ActionRequest
from canuseeme_core.audio.tts.base import TextToSpeech
from canuseeme_core.brain.base import BaseBrain
from canuseeme_core.events import ActionFinished, Idle, Outcome, StopRequested, Utterance
from canuseeme_core.llm.base import LanguageModel
from canuseeme_core.runtime import Runtime
from canuseeme_core.safety import reasons
from canuseeme_core.text import PhraseMatcher
from canuseeme_core.world.types import WorldSnapshot

log = logging.getLogger(__name__)

SEARCHED_FACTS_PER_PERSON = 3


class TalkingBrain(BaseBrain):
    def __init__(self, runtime: Runtime, llm: LanguageModel, tts: TextToSpeech, settings: TalkerSettings):
        super().__init__(runtime)
        self.llm = llm
        self.tts = tts
        self.settings = settings
        self.conversation = Conversation(settings.max_history_turns)
        self.confirmations = Confirmations(settings, self.config.vision.objects.aliases)
        self._replans_left = 0
        aliases = self.config.vision.objects.aliases
        self.parser = KeywordParser(self.catalog, aliases, self.config.safety.person_target_words)
        self._order_words = PhraseMatcher(self.catalog.all_keywords(), fuzzy=True)
        self._label_words = {label: PhraseMatcher([label, *words]) for label, words in aliases.items()}
        name = self.config.identity.name
        self._examples = "\n".join(
            EXAMPLE.format(**{k: v.replace("{name}", name) for k, v in example.items()})
            for example in settings.examples
        )

    # --- events -----------------------------------------------------------

    def on_utterance(self, event: Utterance) -> None:
        self._replans_left = self.settings.max_replans
        text = event.text
        snapshot = self.world.snapshot()
        is_order = self._order_words.matches(text)

        parsed = self.parser.parse(text, snapshot) if is_order else None
        if parsed is not None:
            self._handle_parsed_order(parsed, snapshot)
            return

        reply = self._ask(snapshot, text, allow_action=is_order)
        self._learn(reply, snapshot)
        request = ActionRequest.from_llm(reply.action, SOURCE_USER, text)
        if request is not None:
            verdict = self.request_action(request)
            if not verdict.allowed:
                # History keeps what the LLM intended, then the EVENT explaining why it didn't happen.
                self.conversation.add_turn(text, reply.to_json(), reply.say)
                self._speak(self._explain(EVENT_DENIED, verdict.request, verdict.detail))
                return
        self.conversation.add_turn(text, reply.to_json(), reply.say)
        self._speak(reply.say)

    def _handle_parsed_order(self, request: ActionRequest, snapshot: WorldSnapshot) -> None:
        """The action is already decided: confirm it from a template, or let the LLM explain the denial."""
        assert request.utterance is not None
        verdict = self.request_action(request)
        if verdict.allowed:
            action = {"name": verdict.request.name, "target": verdict.request.target}
            reply = Reply(say=self.confirmations.phrase(verdict.request, snapshot), action=action)
        elif (say := self.confirmations.denial(request, verdict.reason, snapshot)) is not None:
            reply = Reply(say=say)
        else:
            note = NOTE_DENIED.format(action=self._action_phrase(request), detail=verdict.detail)
            reply = self._ask(snapshot, request.utterance, allow_action=False, note=note)
        self.conversation.add_turn(request.utterance, reply.to_json(), reply.say)
        self._speak(reply.say)

    def on_action_finished(self, event: ActionFinished) -> None:
        if event.request.source == SOURCE_SYSTEM:
            return
        if event.outcome is Outcome.SUCCEEDED:
            if self.settings.announce_success:
                note = EVENT_SUCCEEDED.format(action=event.request.describe(), detail=event.detail or "done")
                self._say_note(note, allow_action=False)
            return
        self._speak(self._explain(EVENT_FAILED, event.request, event.detail or event.reason or "unknown error"))

    def on_stop(self, event: StopRequested) -> None:
        if self.settings.stop_reply:
            self._speak(self.settings.stop_reply)

    def on_idle(self, event: Idle) -> None:
        self._close_conversation()

    def shutdown(self) -> None:
        self._close_conversation()

    # --- LLM --------------------------------------------------------------

    def _ask(self, snapshot: WorldSnapshot, content: str, allow_action: bool = True, note: str = "") -> Reply:
        """content: what the person said, or an EVENT line. Retries once if the reply
        repeats itself or mentions things that are not in view."""
        system = SYSTEM_PROMPT.format(
            name=self.config.identity.name,
            language=self.config.identity.language,
            context=CONTEXT.format(text=context) if (context := self.context.text()) else "",
            actions=self.catalog.describe(),
            examples=self._examples,
            world=self.describe_world(snapshot),
            memory=self._memory_text(snapshot, content),
            note=note,
        )
        schema = reply_schema(self.catalog, snapshot.target_ids(), allow_action)
        messages = self.conversation.messages(system, content)
        reply = Reply.from_dict(self.llm.complete_json(messages, schema), self.settings.fallback_reply)
        if not allow_action:
            reply.action = None  # the grammar already forbids it; this guards custom LLM backends

        hint = self._problem_hint(reply.say, snapshot, content)
        if hint:
            messages[-1] = {**messages[-1], "content": content + hint}
            retry = Reply.from_dict(self.llm.complete_json(messages, schema), self.settings.fallback_reply)
            if self._problem_hint(retry.say, snapshot, content):
                log.warning("reply still not grounded after retry: %s", retry.say)
            reply = retry
            if not allow_action:
                reply.action = None
        return reply

    def _action_phrase(self, request: ActionRequest) -> str:
        """'go_to apple_1' -> "go_to apple_1 (walk to a person or object in view...)" for the LLM."""
        spec = self.catalog.get(request.name)
        description = spec.description.rstrip(".").lower() if spec and spec.description else ""
        return f"{request.describe()} ({description})" if description else request.describe()

    def _problem_hint(self, say: str, snapshot: WorldSnapshot, content: str) -> str:
        if self._is_repeat(say):
            return NO_REPEAT_HINT
        if self._mentions_unseen(say, snapshot, content):
            return GROUNDING_HINT
        return ""

    def _mentions_unseen(self, say: str, snapshot: WorldSnapshot, content: str) -> bool:
        """Deterministic hallucination check: the reply names an object that is neither
        in view nor mentioned by the person ("No veo ninguna manzana" is fine)."""
        visible = {o.label for o in snapshot.objects} | ({"person"} if snapshot.people else set())
        return any(
            label not in visible and words.matches(say) and not words.matches(content)
            for label, words in self._label_words.items()
        )

    def _explain(self, template: str, request: ActionRequest, detail: str) -> str:
        """Gets a natural explanation for a denied/failed action, maybe with one alternative action."""
        note = template.format(action=request.describe(), detail=detail)
        allow = self._replans_left > 0
        snapshot = self.world.snapshot()
        reply = self._ask(snapshot, note, allow_action=allow)
        self.conversation.add_turn(note, reply.to_json(), reply.say)

        alternative = ActionRequest.from_llm(reply.action, SOURCE_REPLAN, None)
        if alternative is None or alternative.signature() == request.signature():
            return reply.say
        self._replans_left -= 1
        verdict = self.request_action(alternative)
        if verdict.allowed:
            return reply.say
        # The alternative was denied too: explain without allowing more actions.
        note = EVENT_DENIED.format(action=alternative.describe(), detail=verdict.detail)
        final = self._ask(self.world.snapshot(), note, allow_action=False)
        self.conversation.add_turn(note, final.to_json(), final.say)
        return final.say

    def _say_note(self, note: str, allow_action: bool) -> None:
        reply = self._ask(self.world.snapshot(), note, allow_action=allow_action)
        self.conversation.add_turn(note, reply.to_json(), reply.say)
        self._speak(reply.say)

    def _is_repeat(self, say: str) -> bool:
        return any(
            difflib.SequenceMatcher(None, say.lower(), old.lower()).ratio() >= self.settings.repetition_similarity
            for old in self.conversation.recent_says()
        )

    # --- memory (RAG over SQLite FTS5) -------------------------------------

    def _memory_text(self, snapshot: WorldSnapshot, content: str) -> str:
        lines = []
        for person in snapshot.known_people():
            assert person.person_id is not None
            self.conversation.participants.add(person.person_id)
            facts = self.memory.get_facts(person.person_id, self.config.memory.max_facts_per_person)
            facts += self.memory.search_facts(person.person_id, content, SEARCHED_FACTS_PER_PERSON)
            texts = list(dict.fromkeys(f.text for f in facts))
            lines.append(f"{person.name}: " + ("; ".join(texts) if texts else "no facts yet"))
            if summary := self.memory.get_last_summary(person.person_id):
                lines.append(f"Last conversation with {person.name}: {summary.text}")
        return "\n".join(lines) if lines else "nothing about the people in view"

    def _learn(self, reply: Reply, snapshot: WorldSnapshot) -> None:
        names = {p.name.lower(): p.person_id for p in snapshot.known_people() if p.name and p.person_id}

        if reply.new_person_name and snapshot.unknown_people_count() and self.runtime.vision is not None:
            person_id = self.runtime.vision.enroll_unknown(reply.new_person_name)
            if person_id is not None:
                names[reply.new_person_name.lower()] = person_id
                self.conversation.participants.add(person_id)

        # Facts are only saved for people in view, so the model cannot attach
        # memories to someone who isn't there.
        for person, fact in reply.remember:
            person_id = names.get(person.lower())
            if person_id is None:
                log.info("ignoring fact about %r: not in view", person)
                continue
            self.memory.add_fact(person_id, fact)

    def _close_conversation(self) -> None:
        if self.settings.summarize_on_idle and self.conversation.has_history() and self.conversation.participants:
            summary = self.llm.complete_text(self.conversation.summary_messages(self.config.identity.name), 120)
            if summary:
                for person_id in self.conversation.participants:
                    self.memory.add_summary(person_id, summary)
                log.info("summary saved: %s", summary)
        self.conversation.reset()

    # --- voice ------------------------------------------------------------

    def _speak(self, text: str) -> None:
        if not text:
            return
        log.info("say: %s", text)
        self.runtime.speaking.set()
        try:
            self.tts.speak(text)
        finally:
            self.runtime.speaking.clear()
