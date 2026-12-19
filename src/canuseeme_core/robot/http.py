"""Talks to the locomotion controller over HTTP (JSON POST).

options:
  base_url: http://127.0.0.1:9000
  timeout_s: 0.3
  paths: {velocity: /velocity, stop: /stop, gesture: /gesture}
  sensors_path: /sensors      # optional GET, polled at sensors_hz
  sensors_hz: 10

Bodies sent:
  velocity: {"vx": 0.1, "vy": 0.0, "wz_deg": 0.0}
  stop:     {}
  gesture:  {"command": "sit", "params": {}}
Expected sensors response:
  {"lidar": {"angle_min_deg", "angle_increment_deg", "ranges", "range_min", "range_max"},
   "proximity": [{"name", "angle_deg", "distance_m"}]}
"""

import json
import logging
import threading
import time
import urllib.request

import numpy as np

from canuseeme_core.robot.base import RobotAdapter
from canuseeme_core.world.types import LidarScan, ProximityReading

log = logging.getLogger(__name__)

DEFAULT_PATHS = {"velocity": "/velocity", "stop": "/stop", "gesture": "/gesture"}


class HttpRobot(RobotAdapter):
    def __init__(self, options, world):
        super().__init__(options, world)
        self._base_url = options.get("base_url", "http://127.0.0.1:9000").rstrip("/")
        self._timeout = float(options.get("timeout_s", 0.3))
        self._paths = {**DEFAULT_PATHS, **options.get("paths", {})}
        self._sensors_path = options.get("sensors_path")
        self._sensors_period = 1.0 / float(options.get("sensors_hz", 10))
        self._halt = threading.Event()

    def start(self):
        if self._sensors_path:
            threading.Thread(target=self._poll_sensors, name="http-sensors", daemon=True).start()

    def close(self):
        self._halt.set()

    def velocity(self, vx, vy, wz_deg):
        self._post(self._paths["velocity"], {"vx": vx, "vy": vy, "wz_deg": wz_deg})

    def stop(self):
        self._post(self._paths["stop"], {})

    def gesture(self, command, params):
        self._post(self._paths["gesture"], {"command": command, "params": params})

    def _post(self, path: str, body: dict) -> None:
        request = urllib.request.Request(
            self._base_url + path,
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            urllib.request.urlopen(request, timeout=self._timeout).close()
        except OSError as error:
            log.warning("robot POST %s failed: %s", path, error)

    def _poll_sensors(self) -> None:
        while not self._halt.wait(self._sensors_period):
            try:
                with urllib.request.urlopen(self._base_url + self._sensors_path, timeout=self._timeout) as response:
                    data = json.load(response)
            except (OSError, ValueError) as error:
                log.debug("sensor poll failed: %s", error)
                continue
            now = time.time()
            if lidar := data.get("lidar"):
                self.world.update_lidar(
                    LidarScan(
                        float(lidar["angle_min_deg"]),
                        float(lidar["angle_increment_deg"]),
                        np.asarray(lidar["ranges"], dtype=np.float32),
                        float(lidar.get("range_min", 0.05)),
                        float(lidar.get("range_max", 12.0)),
                        now,
                    )
                )
            for reading in data.get("proximity", []):
                self.world.update_proximity(
                    ProximityReading(reading["name"], float(reading["angle_deg"]), float(reading["distance_m"]), now)
                )
