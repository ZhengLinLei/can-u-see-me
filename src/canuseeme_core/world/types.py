"""Immutable observations of the world. Angles in degrees, + = left (ROS convention)."""

from dataclasses import dataclass, field
from typing import ClassVar

import numpy as np


def wrap_deg(angle: float) -> float:
    """Wraps to [-180, 180)."""
    return (angle + 180.0) % 360.0 - 180.0


@dataclass(frozen=True)
class ObjectObservation:
    id: str  # "apple_1"
    label: str  # "apple"
    confidence: float
    bearing_deg: float
    distance_m: float | None
    distance_source: str  # "lidar" | "camera" | "none"
    timestamp: float

    kind: ClassVar[str] = "object"


@dataclass(frozen=True)
class PersonObservation:
    id: str  # the name if known, else "unknown_1"
    person_id: int | None
    name: str | None
    score: float
    bearing_deg: float
    distance_m: float | None
    distance_source: str
    timestamp: float

    kind: ClassVar[str] = "person"

    @property
    def is_known(self) -> bool:
        return self.person_id is not None


Observation = ObjectObservation | PersonObservation


@dataclass(frozen=True, eq=False)
class LidarScan:
    angle_min_deg: float
    angle_increment_deg: float
    ranges: np.ndarray = field(repr=False)
    range_min: float
    range_max: float
    timestamp: float

    def _valid(self) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        ranges = np.asarray(self.ranges, dtype=np.float32)
        angles = self.angle_min_deg + np.arange(len(ranges)) * self.angle_increment_deg
        valid = np.isfinite(ranges) & (ranges >= self.range_min) & (ranges <= self.range_max)
        return ranges, angles, valid

    def min_range(self, center_deg: float | None, half_width_deg: float) -> float | None:
        """Closest return inside the sector (or all around when center is None)."""
        ranges, angles, valid = self._valid()
        if center_deg is not None:
            diff = (angles - center_deg + 180.0) % 360.0 - 180.0
            valid &= np.abs(diff) <= half_width_deg
        if not valid.any():
            return None
        return float(ranges[valid].min())

    def nearest(self) -> tuple[float, float] | None:
        """(distance_m, angle_deg) of the closest return."""
        ranges, angles, valid = self._valid()
        if not valid.any():
            return None
        index = int(np.argmin(np.where(valid, ranges, np.inf)))
        return float(ranges[index]), wrap_deg(float(angles[index]))


@dataclass(frozen=True)
class ProximityReading:
    name: str
    angle_deg: float
    distance_m: float
    timestamp: float


@dataclass(frozen=True)
class WorldSnapshot:
    timestamp: float
    people: tuple[PersonObservation, ...] = ()
    objects: tuple[ObjectObservation, ...] = ()
    lidar: LidarScan | None = None  # only present when fresh
    proximity: tuple[ProximityReading, ...] = ()  # only fresh readings

    def observations(self) -> tuple[Observation, ...]:
        return self.people + self.objects

    def find(self, target_id: str | None) -> Observation | None:
        return next((o for o in self.observations() if o.id == target_id), None)

    def target_ids(self) -> list[str]:
        return [o.id for o in self.observations()]

    def known_people(self) -> list[PersonObservation]:
        return [p for p in self.people if p.is_known]

    def unknown_people_count(self) -> int:
        return sum(1 for p in self.people if not p.is_known)
