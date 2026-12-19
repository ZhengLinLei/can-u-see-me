"""Events the brain reacts to. Producers: the listener and the executor."""

from dataclasses import dataclass
from enum import Enum

from canuseeme_core.actions.types import ActionRequest


class Outcome(Enum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"


@dataclass(frozen=True)
class Utterance:
    text: str
    timestamp: float


@dataclass(frozen=True)
class StopRequested:
    """Already handled (the robot is stopped); lets the brain react, e.g. by speaking."""

    text: str
    timestamp: float


@dataclass(frozen=True)
class Idle:
    """No speech for a while: the conversation is over."""

    timestamp: float


@dataclass(frozen=True)
class ActionFinished:
    request: ActionRequest
    outcome: Outcome
    reason: str | None
    detail: str
    timestamp: float


Event = Utterance | StopRequested | Idle | ActionFinished
