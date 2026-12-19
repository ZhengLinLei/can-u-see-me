"""The deterministic brain: an event loop that coordinates the AIs and the robot.

Template for variants (canuseeme, canuseeme_mini) and for your own robot:
subclass BaseBrain and implement on_utterance / on_action_finished. Every
action goes through request_action(), which runs the safety pipeline before
anything reaches the robot.
"""

import logging
import queue
import threading
import time
from abc import ABC, abstractmethod

from canuseeme_core.actions.types import ActionRequest
from canuseeme_core.context import ContextFile
from canuseeme_core.control.tasks import build_task
from canuseeme_core.events import ActionFinished, Event, Idle, StopRequested, Utterance
from canuseeme_core.runtime import Runtime
from canuseeme_core.safety.policies import SafetyContext, Verdict
from canuseeme_core.world.describe import describe_world
from canuseeme_core.world.types import WorldSnapshot

log = logging.getLogger(__name__)


class BaseBrain(ABC):
    def __init__(self, runtime: Runtime):
        self.runtime = runtime
        self.config = runtime.config
        self.world = runtime.world
        self.catalog = runtime.catalog
        self.memory = runtime.memory
        self.executor = runtime.executor
        self.context = ContextFile(self.config.identity.context_path, self.config.identity.context_max_chars)

    # --- event loop -------------------------------------------------------

    def run(self, halt: threading.Event) -> None:
        while not halt.is_set():
            try:
                event = self.runtime.events.get(timeout=0.2)
            except queue.Empty:
                continue
            self.dispatch(event)

    def dispatch(self, event: Event) -> None:
        try:
            if isinstance(event, Utterance):
                self.on_utterance(event)
            elif isinstance(event, ActionFinished):
                self.on_action_finished(event)
            elif isinstance(event, StopRequested):
                self.on_stop(event)
            elif isinstance(event, Idle):
                self.on_idle(event)
        except Exception:
            log.exception("brain failed handling %s", type(event).__name__)

    # --- hooks for variants -----------------------------------------------

    @abstractmethod
    def on_utterance(self, event: Utterance) -> None: ...

    @abstractmethod
    def on_action_finished(self, event: ActionFinished) -> None: ...

    def on_stop(self, event: StopRequested) -> None:
        """The robot is already stopped by the listener; react if you want."""

    def on_idle(self, event: Idle) -> None:
        """No speech for a while."""

    def shutdown(self) -> None:
        """Called once before the runtime closes."""

    # --- helpers ----------------------------------------------------------

    def request_action(self, request: ActionRequest) -> Verdict:
        """The only way to move the robot: safety pipeline, then executor."""
        snapshot = self.world.snapshot()
        verdict = self.runtime.safety.evaluate(request, SafetyContext(snapshot, time.time()))
        if verdict.allowed:
            spec = self.catalog.get(verdict.request.name)
            assert spec is not None
            self.executor.submit(build_task(verdict.request, spec, self.config.control))
            log.info("action: %s (%s)", verdict.request.describe(), request.source)
        else:
            log.info("denied: %s -> %s (%s)", request.describe(), verdict.reason, verdict.detail)
        return verdict

    def describe_world(self, snapshot: WorldSnapshot) -> str:
        current = self.executor.current_request()
        activity = f"doing {current.describe()}" if current else "idle"
        return describe_world(snapshot, self.runtime.obstacles.summary(snapshot), activity)
