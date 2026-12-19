"""Interface to the locomotion AI / robot controller.

Commands go out through velocity/stop/gesture. Sensor data (lidar,
proximity) comes back by calling world.update_lidar / update_proximity.
Units: m/s and deg/s; + angular = counter-clockwise (left).

Methods may be called from several threads (executor, listener's emergency
stop), so implementations must be thread-safe.
"""

from abc import ABC, abstractmethod
from typing import Any

from canuseeme_core.world.model import WorldModel


class RobotAdapter(ABC):
    def __init__(self, options: dict[str, Any], world: WorldModel):
        self.options = options
        self.world = world

    def start(self) -> None:
        """Connect and start receiving sensor data."""

    def close(self) -> None:
        """Disconnect."""

    @abstractmethod
    def velocity(self, vx: float, vy: float, wz_deg: float) -> None: ...

    @abstractmethod
    def stop(self) -> None: ...

    @abstractmethod
    def gesture(self, command: str, params: dict[str, Any]) -> None: ...
