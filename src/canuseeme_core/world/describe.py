"""Renders a world snapshot as compact text for the LLM prompt."""

from canuseeme_core.world.types import Observation, WorldSnapshot


def direction_name(angle_deg: float | None) -> str:
    if angle_deg is None:
        return "around"
    if abs(angle_deg) <= 45:
        return "ahead"
    if abs(angle_deg) >= 135:
        return "behind"
    return "to the left" if angle_deg > 0 else "to the right"


def describe_bearing(bearing_deg: float) -> str:
    if abs(bearing_deg) < 7:
        return "straight ahead"
    return f"{abs(bearing_deg):.0f}° to the {'left' if bearing_deg > 0 else 'right'}"


def describe_distance(observation: Observation) -> str:
    if observation.distance_m is None:
        return "distance unknown"
    prefix = "" if observation.distance_source == "lidar" else "~"
    return f"{prefix}{observation.distance_m:.1f} m"


def _describe(observation: Observation, title: str) -> str:
    return (
        f'{title} (id "{observation.id}", {describe_distance(observation)}, '
        f"{describe_bearing(observation.bearing_deg)})"
    )


def describe_world(snapshot: WorldSnapshot, obstacles: str, activity: str) -> str:
    people = [_describe(p, p.name if p.is_known else "unknown person") for p in snapshot.people]
    objects = [_describe(o, o.label) for o in snapshot.objects]
    return "\n".join(
        [
            "People: " + ("; ".join(people) if people else "none"),
            "Objects: " + ("; ".join(objects) if objects else "none"),
            f"Obstacles: {obstacles}",
            f"Robot: {activity}",
        ]
    )
