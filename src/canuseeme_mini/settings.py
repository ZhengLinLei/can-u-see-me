"""The `behavior:` section of config/canuseeme_mini.yaml."""

from dataclasses import dataclass, field


@dataclass
class MiniSettings:
    # Gesture (an action name from actions.yaml) to perform for each outcome.
    # Keys: a safety reason, "succeeded" or "not_understood". null = do nothing.
    feedback_gestures: dict[str, str | None] = field(
        default_factory=lambda: {
            "not_understood": "tilt_head",
            "target_not_found": "shake_head",
            "target_not_mentioned": "tilt_head",
            "obstacle": "shake_head",
            "sensor_unavailable": "shake_head",
            "target_lost": "shake_head",
            "no_distance": "shake_head",
            "timeout": "shake_head",
            "succeeded": None,
        }
    )
