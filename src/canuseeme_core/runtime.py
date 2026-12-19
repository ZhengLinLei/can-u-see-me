"""Builds and owns every long-lived component. Variants add their brain on top."""

import logging
import queue
import threading
import time
from dataclasses import dataclass
from typing import Any

from canuseeme_core.actions.catalog import ActionCatalog
from canuseeme_core.actions.types import ActionRequest
from canuseeme_core.config import Config
from canuseeme_core.control.executor import Executor
from canuseeme_core.control.tasks import TaskContext, TaskResult, TaskStatus
from canuseeme_core.events import ActionFinished, Outcome
from canuseeme_core.memory.store import MemoryStore
from canuseeme_core.robot import create_robot
from canuseeme_core.robot.base import RobotAdapter
from canuseeme_core.safety.obstacles import ObstacleChecker
from canuseeme_core.safety.pipeline import SafetyPipeline
from canuseeme_core.world.model import WorldModel


@dataclass
class Runtime:
    config: Config
    events: "queue.Queue[Any]"
    world: WorldModel
    catalog: ActionCatalog
    memory: MemoryStore
    robot: RobotAdapter
    obstacles: ObstacleChecker
    safety: SafetyPipeline
    executor: Executor
    speaking: threading.Event  # set while the robot talks; the listener ignores the mic
    vision: Any = None  # VisionWorker when enabled
    listener: Any = None  # Listener when enabled

    def start(self) -> None:
        self.robot.start()
        self.executor.start()
        if self.vision is not None:
            self.vision.start()
        if self.listener is not None:
            self.listener.start()

    def close(self) -> None:
        if self.listener is not None:
            self.listener.stop()
        if self.vision is not None:
            self.vision.stop()
        self.executor.close()
        self.robot.close()
        self.memory.close()


def build_runtime(config: Config, *, with_vision: bool = True, with_listener: bool = True) -> Runtime:
    events: queue.Queue[Any] = queue.Queue()
    world = WorldModel(config.vision, config.sensors)
    catalog = ActionCatalog.load(config.actions.catalog_path)
    memory = MemoryStore(config.memory)
    robot = create_robot(config.robot, world)
    obstacles = ObstacleChecker(config.safety, config.sensors)
    safety = SafetyPipeline.from_config(config, catalog, obstacles)

    def on_finished(request: ActionRequest, result: TaskResult) -> None:
        outcome = Outcome.SUCCEEDED if result.status is TaskStatus.SUCCEEDED else Outcome.FAILED
        events.put(ActionFinished(request, outcome, result.reason, result.detail, time.time()))

    executor = Executor(TaskContext(robot, world, obstacles, config.control), config.control.hz, on_finished)
    speaking = threading.Event()

    vision = None
    if with_vision and config.vision.enabled:
        from canuseeme_core.perception.vision import VisionWorker

        vision = VisionWorker(config.vision, world, memory)

    listener = None
    if with_listener:
        from canuseeme_core.audio.listener import Listener
        from canuseeme_core.audio.stt import AUTO_PROMPT, vocabulary_prompt

        if config.stt.prompt == AUTO_PROMPT:
            config.stt.prompt = vocabulary_prompt(config.identity.name, catalog)

        listener = Listener(config, events, speaking, on_stop=executor.stop_all)

    return Runtime(config, events, world, catalog, memory, robot, obstacles, safety, executor, speaking, vision, listener)


def setup_logging(level: str = "INFO") -> None:
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
