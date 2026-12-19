"""Short-term memory: the last turns of the conversation and who took part."""

from collections import deque

from canuseeme.prompts import SUMMARY_PROMPT


class Conversation:
    def __init__(self, max_turns: int):
        self._turns: deque[tuple[str, str]] = deque(maxlen=max_turns)  # (user/event text, reply json)
        self._says: deque[str] = deque(maxlen=max_turns)
        self.participants: set[int] = set()

    def messages(self, system: str, content: str) -> list[dict]:
        messages = [{"role": "system", "content": system}]
        for past_content, reply_json in self._turns:
            messages.append({"role": "user", "content": past_content})
            messages.append({"role": "assistant", "content": reply_json})
        messages.append({"role": "user", "content": content})
        return messages

    def add_turn(self, content: str, reply_json: str, say: str) -> None:
        self._turns.append((content, reply_json))
        self._says.append(say)

    def recent_says(self) -> list[str]:
        return list(self._says)

    def has_history(self) -> bool:
        return bool(self._turns)

    def summary_messages(self, robot_name: str) -> list[dict]:
        lines = []
        for (content, _), say in zip(self._turns, self._says):
            lines.append(content if content.startswith("EVENT") else f"Person: {content}")
            lines.append(f"{robot_name}: {say}")
        return [
            {"role": "system", "content": SUMMARY_PROMPT},
            {"role": "user", "content": "\n".join(lines)},
        ]

    def reset(self) -> None:
        self._turns.clear()
        self._says.clear()
        self.participants.clear()
