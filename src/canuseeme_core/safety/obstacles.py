"""Obstacle checks from lidar and proximity sensors.

Used before an action starts (ObstaclePolicy) and on every control tick while
it runs (tasks), so a move that was safe when ordered still stops in time.
"""

from dataclasses import dataclass

from canuseeme_core.config import SafetyConfig, SensorsConfig
from canuseeme_core.safety import reasons
from canuseeme_core.world.describe import direction_name
from canuseeme_core.world.types import WorldSnapshot, wrap_deg


@dataclass(frozen=True)
class ObstacleCheck:
    blocked: bool
    reason: str | None = None
    distance_m: float | None = None
    detail: str = ""


CLEAR = ObstacleCheck(blocked=False)


class ObstacleChecker:
    def __init__(self, safety: SafetyConfig, sensors: SensorsConfig):
        self._safety = safety
        self._sensors = sensors

    def check(self, snapshot: WorldSnapshot, heading_deg: float | None) -> ObstacleCheck:
        """heading_deg: direction of travel; None means rotating in place."""
        if snapshot.lidar is None and self._sensors.lidar_required:
            return ObstacleCheck(True, reasons.SENSOR_UNAVAILABLE, None, "the lidar is not sending data")

        nearest = self.nearest(snapshot, heading_deg)
        limit = self._safety.footprint_radius_m if heading_deg is None else self._safety.stop_distance_m
        if nearest is not None and nearest < limit:
            return ObstacleCheck(
                True, reasons.OBSTACLE, nearest, f"obstacle {nearest:.2f} m {direction_name(heading_deg)}"
            )
        return ObstacleCheck(False, distance_m=nearest)

    def nearest(self, snapshot: WorldSnapshot, heading_deg: float | None) -> float | None:
        half_width = 180.0 if heading_deg is None else self._safety.sector_half_width_deg
        distances = []
        if snapshot.lidar is not None:
            distance = snapshot.lidar.min_range(heading_deg, half_width)
            if distance is not None:
                distances.append(distance)
        for reading in snapshot.proximity:
            if heading_deg is None or abs(wrap_deg(reading.angle_deg - heading_deg)) <= half_width:
                distances.append(reading.distance_m)
        return min(distances) if distances else None

    def summary(self, snapshot: WorldSnapshot) -> str:
        """One line for the LLM: where the closest obstacle is."""
        candidates = []
        if snapshot.lidar is not None and (nearest := snapshot.lidar.nearest()) is not None:
            candidates.append(nearest)
        candidates += [(r.distance_m, r.angle_deg) for r in snapshot.proximity]
        if not candidates:
            return "no range sensors" if snapshot.lidar is None else "clear"
        distance, angle = min(candidates)
        return f"nearest {distance:.1f} m {direction_name(angle)}"
