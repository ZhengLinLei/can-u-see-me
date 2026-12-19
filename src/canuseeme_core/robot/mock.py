"""Logs commands instead of moving. Use it to develop without the robot.

options:
  fake_lidar_range_m: 2.0   # publish a constant 360° scan, to exercise the safety layer
"""

import logging
import threading
import time

import numpy as np

from canuseeme_core.robot.base import RobotAdapter
from canuseeme_core.world.types import LidarScan

log = logging.getLogger(__name__)


class MockRobot(RobotAdapter):
    def __init__(self, options, world):
        super().__init__(options, world)
        self.calls: list[tuple] = []
        self._last_logged: tuple | None = None
        self._lock = threading.Lock()
        self._halt = threading.Event()
        self._fake_range = options.get("fake_lidar_range_m")

    def start(self):
        if self._fake_range is not None:
            threading.Thread(target=self._publish_fake_lidar, name="mock-lidar", daemon=True).start()

    def close(self):
        self._halt.set()

    def velocity(self, vx, vy, wz_deg):
        self._record(("velocity", round(vx, 3), round(vy, 3), round(wz_deg, 1)))

    def stop(self):
        self._record(("stop",))

    def gesture(self, command, params):
        self._record(("gesture", command, dict(params)))

    def _record(self, call: tuple) -> None:
        with self._lock:
            self.calls.append(call)
            if call != self._last_logged:  # velocity is resent every tick; log changes only
                log.info("robot <- %s", call)
                self._last_logged = call

    def _publish_fake_lidar(self) -> None:
        ranges = np.full(360, float(self._fake_range), dtype=np.float32)
        while not self._halt.wait(0.1):
            self.world.update_lidar(LidarScan(-180.0, 1.0, ranges, 0.05, 12.0, time.time()))
