"""ROS 2 bridge (needs a ROS 2 install: use docker/Dockerfile.ros2).

options:
  node_name: canuseeme_brain
  cmd_vel_topic: /cmd_vel                 # geometry_msgs/Twist
  gesture_topic: /canuseeme/gesture        # std_msgs/String, JSON {"command", "params"}
  scan_topic: /scan                       # sensor_msgs/LaserScan (optional)
  lidar_yaw_offset_deg: 0.0               # lidar zero vs. robot forward
  range_topics:                           # sensor_msgs/Range (optional)
    front: {topic: /range/front, angle_deg: 0}
"""

import json
import math
import threading
import time

import numpy as np

from canuseeme_core.robot.base import RobotAdapter
from canuseeme_core.world.types import LidarScan, ProximityReading


class Ros2Robot(RobotAdapter):
    def __init__(self, options, world):
        super().__init__(options, world)
        import rclpy
        from geometry_msgs.msg import Twist
        from rclpy.qos import qos_profile_sensor_data
        from sensor_msgs.msg import LaserScan, Range
        from std_msgs.msg import String

        self._rclpy = rclpy
        self._Twist = Twist
        self._String = String
        if not rclpy.ok():
            rclpy.init()
        self._node = rclpy.create_node(options.get("node_name", "canuseeme_brain"))
        self._cmd_vel = self._node.create_publisher(Twist, options.get("cmd_vel_topic", "/cmd_vel"), 10)
        self._gestures = self._node.create_publisher(String, options.get("gesture_topic", "/canuseeme/gesture"), 10)
        self._lidar_offset = float(options.get("lidar_yaw_offset_deg", 0.0))

        if scan_topic := options.get("scan_topic"):
            self._node.create_subscription(LaserScan, scan_topic, self._on_scan, qos_profile_sensor_data)
        for name, spec in (options.get("range_topics") or {}).items():
            self._node.create_subscription(
                Range,
                spec["topic"],
                lambda msg, n=name, a=float(spec.get("angle_deg", 0.0)): self._on_range(n, a, msg),
                qos_profile_sensor_data,
            )
        self._spin_thread = threading.Thread(target=rclpy.spin, args=(self._node,), name="ros2", daemon=True)

    def start(self):
        self._spin_thread.start()

    def close(self):
        self._node.destroy_node()
        if self._rclpy.ok():
            self._rclpy.shutdown()

    def velocity(self, vx, vy, wz_deg):
        msg = self._Twist()
        msg.linear.x, msg.linear.y = float(vx), float(vy)
        msg.angular.z = math.radians(wz_deg)
        self._cmd_vel.publish(msg)

    def stop(self):
        self.velocity(0.0, 0.0, 0.0)

    def gesture(self, command, params):
        self._gestures.publish(self._String(data=json.dumps({"command": command, "params": params})))

    def _on_scan(self, msg) -> None:
        self.world.update_lidar(
            LidarScan(
                math.degrees(msg.angle_min) + self._lidar_offset,
                math.degrees(msg.angle_increment),
                np.asarray(msg.ranges, dtype=np.float32),
                float(msg.range_min),
                float(msg.range_max),
                time.time(),
            )
        )

    def _on_range(self, name: str, angle_deg: float, msg) -> None:
        self.world.update_proximity(ProximityReading(name, angle_deg, float(msg.range), time.time()))
