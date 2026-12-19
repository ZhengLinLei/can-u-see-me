"""Runs one task at a time at a fixed rate. A new task preempts the current one."""

import logging
import threading
import time
from collections.abc import Callable

from canuseeme_core.actions.types import ActionRequest
from canuseeme_core.control.tasks import Task, TaskContext, TaskResult, TaskStatus
from canuseeme_core.safety import reasons

log = logging.getLogger(__name__)

FinishedCallback = Callable[[ActionRequest, TaskResult], None]


class Executor:
    def __init__(self, ctx: TaskContext, hz: float, on_finished: FinishedCallback):
        self._ctx = ctx
        self._period = 1.0 / hz
        self._on_finished = on_finished
        self._lock = threading.Lock()
        self._current: Task | None = None
        self._halt = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._loop, name="executor", daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._halt.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
        self.stop_all()

    def submit(self, task: Task) -> None:
        with self._lock:
            if self._current is not None:
                self._current.cancel(self._ctx)  # preempted: no feedback, the brain already knows
            self._current = task
            task.begin(self._ctx, time.monotonic())

    def stop_all(self) -> None:
        """Emergency stop. Safe to call from any thread (e.g. the listener)."""
        with self._lock:
            self._current = None
        self._ctx.robot.stop()

    def current_request(self) -> ActionRequest | None:
        with self._lock:
            return self._current.request if self._current else None

    def step(self, now: float | None = None) -> None:
        """Ticks the current task once. Called by the loop; public for tests."""
        now = time.monotonic() if now is None else now
        with self._lock:
            task = self._current
            if task is None:
                return
            try:
                result = task.tick(self._ctx, now)
            except Exception:
                log.exception("task %s crashed", task.request.describe())
                self._ctx.robot.stop()
                result = TaskResult(TaskStatus.FAILED, reasons.ERROR, "internal error")
            if result.status is TaskStatus.RUNNING:
                return
            self._current = None
        self._on_finished(task.request, result)

    def _loop(self) -> None:
        while not self._halt.is_set():
            started = time.monotonic()
            self.step(started)
            self._halt.wait(max(0.0, self._period - (time.monotonic() - started)))
