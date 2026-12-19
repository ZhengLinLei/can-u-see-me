"""Monocular estimates: bearing from pixel position, distance from known real height."""

import math


def bearing_deg(center_x_px: float, image_width: int, hfov_deg: float) -> float:
    """Horizontal angle to a pixel column; + = left of the camera axis."""
    focal = (image_width / 2) / math.tan(math.radians(hfov_deg / 2))
    return -math.degrees(math.atan((center_x_px - image_width / 2) / focal))


def distance_from_height(height_px: float, image_height: int, vfov_deg: float, real_height_m: float) -> float | None:
    """Pinhole model: distance = focal * real_height / pixel_height."""
    if height_px <= 0:
        return None
    focal = (image_height / 2) / math.tan(math.radians(vfov_deg / 2))
    return focal * real_height_m / height_px
