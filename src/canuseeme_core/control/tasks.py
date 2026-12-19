"""Tasks turn an approved action into robot commands, ticked by the executor.

Every motion task re-checks obstacles on every tick, so the robot stops even
if something appears after the order was approved.

Custom executors: subclass Task, accept (request, spec, control) in the
constructor and set `executor: "your_pkg.module:YourTask"` in actions.yaml.
"""

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum

from canuseeme_core.actions.catalog import ActionSpec
from canuseeme_core.actions.types import ActionRequest
from canuseeme_core.config import ControlConfig
from canuseeme_core.plugins import load_object
from canuseeme_core.robot.base import RobotAdapter
from canuseeme_core.safety import reasons
from canuseeme_core.safety.obstacles import ObstacleChecker
from canuseeme_core.world.model import WorldModel
from canuseeme_core.world.types import Observation, WorldSnapshot


class TaskStatus(Enum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


@dataclass(frozen=True)
class TaskResult:
    status: TaskStatus
    reason: str | None = None
    detail: str = ""


RUNNING = TaskResult(TaskStatus.RUNNING)


@dataclass
class TaskContext:
    robot: RobotAdapter
    world: WorldModel
    obstacles: ObstacleChecker
    control: ControlConfig


class Task(ABC):
    def __init__(self, request: ActionRequest):
        self.request = request
        self.started_at = 0.0

    def begin(self, ctx: TaskContext, now: float) -> None:
        self.started_at = now
        self.on_start(ctx)

    def on_start(self, ctx: TaskContext) -> None:
        pass

    @abstractmethod
    def tick(self, ctx: TaskContext, now: float) -> TaskResult: ...

    def cancel(self, ctx: TaskContext) -> None:
        ctx.robot.stop()

    @staticmethod
    def succeed(ctx: TaskContext, detail: str = "") -> TaskResult:
        ctx.robot.stop()
        return TaskResult(TaskStatus.SUCCEEDED, None, detail)

    @staticmethod
    def fail(ctx: TaskContext, reason: str, detail: str) -> TaskResult:
        ctx.robot.stop()
        return TaskResult(TaskStatus.FAILED, reason, detail)


class StopTask(Task):
    def tick(self, ctx, now):
        return self.succeed(ctx)


class VelocityTask(Task):
    """Drives at a fixed velocity for a fixed time (move / turn)."""

    def __init__(self, request, vx: float, vy: float, wz_deg: float, duration_s: float, heading_deg: float | None):
        super().__init__(request)
        self.vx, self.vy, self.wz_deg = vx, vy, wz_deg
        self.duration_s = duration_s
        self.heading_deg = heading_deg

    def tick(self, ctx, now):
        check = ctx.obstacles.check(ctx.world.snapshot(), self.heading_deg)
        if check.blocked:
            return self.fail(ctx, check.reason or reasons.OBSTACLE, check.detail)
        if now - self.started_at >= self.duration_s:
            return self.succeed(ctx)
        ctx.robot.velocity(self.vx, self.vy, self.wz_deg)
        return RUNNING


class TargetTask(Task):
    """Base for tasks that follow a target in view (go_to, look_at)."""

    def __init__(self, request):
        super().__init__(request)
        self.target_id = request.target
        self.last_seen = 0.0
        self.last_bearing = 0.0

    def on_start(self, ctx):
        self.last_seen = self.started_at

    def locate(self, snapshot: WorldSnapshot, now: float) -> Observation | None:
        observation = snapshot.find(self.target_id)
        if observation is None:
            # Ids like "apple_1" can be renumbered between frames: fall back
            # to the same label closest to where the target was.
            label = (self.target_id or "").rsplit("_", 1)[0].replace("_", " ")
            same_label = [o for o in snapshot.objects if o.label == label]
            if same_label:
                observation = min(same_label, key=lambda o: abs(o.bearing_deg - self.last_bearing))
        if observation is not None:
            self.last_seen, self.last_bearing = now, observation.bearing_deg
        return observation

    def guard(self, ctx: TaskContext, observation: Observation | None, now: float) -> TaskResult | None:
        """Common failure checks; returns a result to end the task, or None to continue."""
        if now - self.started_at > ctx.control.goto_timeout_s:
            return self.fail(ctx, reasons.TIMEOUT, f"could not reach {self.target_id} in time")
        if observation is None:
            if now - self.last_seen > ctx.control.target_lost_timeout_s:
                return self.fail(ctx, reasons.TARGET_LOST, f"lost sight of {self.target_id}")
            ctx.robot.stop()
            return RUNNING
        return None

    def rotate_towards(self, ctx: TaskContext, observation: Observation) -> TaskResult:
        check = ctx.obstacles.check(ctx.world.snapshot(), None)
        if check.blocked:
            return self.fail(ctx, check.reason or reasons.OBSTACLE, check.detail)
        ctx.robot.velocity(0.0, 0.0, math.copysign(ctx.control.angular_speed_deg, observation.bearing_deg))
        return RUNNING


class GoToTask(TargetTask):
    def on_start(self, ctx):
        super().on_start(ctx)
        observation = ctx.world.snapshot().find(self.target_id)
        self.distance_known = observation is not None and observation.distance_m is not None

    def tick(self, ctx, now):
        if not self.distance_known:
            return self.fail(ctx, reasons.NO_DISTANCE, f"cannot tell how far {self.target_id} is")
        snapshot = ctx.world.snapshot()
        observation = self.locate(snapshot, now)
        if (result := self.guard(ctx, observation, now)) is not None:
            return result
        assert observation is not None

        if observation.distance_m is not None and observation.distance_m <= ctx.control.arrive_distance_m:
            return self.succeed(ctx, f"arrived at {self.target_id}")
        if abs(observation.bearing_deg) > ctx.control.bearing_tolerance_deg:
            return self.rotate_towards(ctx, observation)

        check = ctx.obstacles.check(snapshot, 0.0)
        if check.blocked:
            return self.fail(ctx, check.reason or reasons.OBSTACLE, check.detail)
        max_turn = ctx.control.angular_speed_deg
        steering = max(-max_turn, min(max_turn, observation.bearing_deg * ctx.control.steering_gain))
        ctx.robot.velocity(ctx.control.linear_speed, 0.0, steering)
        return RUNNING


class LookAtTask(TargetTask):
    def tick(self, ctx, now):
        observation = self.locate(ctx.world.snapshot(), now)
        if (result := self.guard(ctx, observation, now)) is not None:
            return result
        assert observation is not None
        if abs(observation.bearing_deg) <= ctx.control.bearing_tolerance_deg:
            return self.succeed(ctx, f"looking at {self.target_id}")
        return self.rotate_towards(ctx, observation)


class GestureTask(Task):
    """Sends a named command to the robot (sit, wave, nod...) and waits for it."""

    def __init__(self, request, command: str, duration_s: float):
        super().__init__(request)
        self.command = command
        self.duration_s = duration_s

    def on_start(self, ctx):
        ctx.robot.gesture(self.command, self.request.params)

    def tick(self, ctx, now):
        if now - self.started_at >= self.duration_s:
            return TaskResult(TaskStatus.SUCCEEDED)
        return RUNNING


def build_task(request: ActionRequest, spec: ActionSpec, control: ControlConfig) -> Task:
    params = request.params
    executor = spec.executor

    if executor == "stop":
        return StopTask(request)

    if executor == "move":
        direction = params.get("direction", "forward")
        distance = float(params.get("distance_m", 0.3))
        lin, strafe = control.linear_speed, control.strafe_speed
        vx, vy, speed, heading = {
            "forward": (lin, 0.0, lin, 0.0),
            "backward": (-lin, 0.0, lin, 180.0),
            "left": (0.0, strafe, strafe, 90.0),
            "right": (0.0, -strafe, strafe, -90.0),
        }[direction]
        return VelocityTask(request, vx, vy, 0.0, distance / speed, heading)

    if executor == "turn":
        direction = params.get("direction", "left")
        angle = 180.0 if direction == "around" else abs(float(params.get("angle_deg", 90.0)))
        sign = -1.0 if direction == "right" else 1.0
        return VelocityTask(request, 0.0, 0.0, sign * control.angular_speed_deg, angle / control.angular_speed_deg, None)

    if executor == "go_to":
        return GoToTask(request)
    if executor == "look_at":
        return LookAtTask(request)
    if executor == "gesture":
        return GestureTask(request, spec.command or spec.name, spec.duration_s or control.gesture_duration_s)

    return load_object(executor)(request, spec, control)
