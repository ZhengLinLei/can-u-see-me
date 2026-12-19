"""Example: a robot adapter template (e.g. a serial-controlled XGO / Microduck).

Enable it with:

    robot:
      adapter: "examples.custom_robot:SerialRobot"
      options:
        port: /dev/ttyUSB0
        baudrate: 115200

Fill in the TODOs with your controller's protocol. Keep every method fast
and thread-safe: stop() can be called from the listener thread at any time.
"""

import logging
import threading

from canuseeme_core.robot.base import RobotAdapter

log = logging.getLogger(__name__)


class SerialRobot(RobotAdapter):
    def __init__(self, options, world):
        super().__init__(options, world)
        self._lock = threading.Lock()
        self._port = options.get("port", "/dev/ttyUSB0")
        self._baudrate = int(options.get("baudrate", 115200))
        self._serial = None

    def start(self):
        # TODO: open the port, e.g. self._serial = serial.Serial(self._port, self._baudrate)
        # TODO: start a thread that reads sensors and calls self.world.update_lidar / update_proximity
        log.info("SerialRobot on %s @ %d", self._port, self._baudrate)

    def close(self):
        # TODO: self._serial.close()
        pass

    def velocity(self, vx, vy, wz_deg):
        with self._lock:
            # TODO: send your controller's walk command (vx, vy in m/s, wz in deg/s, + = left)
            pass

    def stop(self):
        with self._lock:
            # TODO: send your controller's stop command
            pass

    def gesture(self, command, params):
        with self._lock:
            # TODO: map `command` (sit, stand, wave, nod...) to your controller's action ids
            pass
