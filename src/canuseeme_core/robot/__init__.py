from canuseeme_core.config import RobotConfig
from canuseeme_core.plugins import resolve
from canuseeme_core.robot.base import RobotAdapter
from canuseeme_core.world.model import WorldModel

BUILTIN_ADAPTERS = {
    "mock": "canuseeme_core.robot.mock:MockRobot",
    "http": "canuseeme_core.robot.http:HttpRobot",
    "ros2": "canuseeme_core.robot.ros2:Ros2Robot",
}


def create_robot(config: RobotConfig, world: WorldModel) -> RobotAdapter:
    return resolve(config.adapter, BUILTIN_ADAPTERS)(config.options, world)
