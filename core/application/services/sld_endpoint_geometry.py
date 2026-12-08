"""Renderer-independent SLD terminal/attachment coordinate transforms.

The inputs are persisted presentation values; this module deliberately has no
Qt or graphics-item dependency so Application validation and the renderer can
share the same coordinate convention.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any, Sequence


def transform_local_anchor(
    position: Sequence[float],
    local_anchor: Sequence[float],
    *,
    rotation_deg: float = 0.0,
    scale: float = 1.0,
    mirror_x: bool = False,
    mirror_y: bool = False,
) -> tuple[float, float]:
    """Map a symbol-local anchor into SLD document coordinates.

    Match EquipmentItem's transform order: reflection, uniform scale, then
    rotation, followed by translation to the persisted node position.
    """
    if len(position) != 2 or len(local_anchor) != 2:
        raise ValueError("position and local_anchor must contain two coordinates")
    values = tuple(float(value) for value in (*position, *local_anchor, rotation_deg, scale))
    if not all(math.isfinite(value) for value in values) or scale <= 0:
        raise ValueError("SLD anchor transform values must be finite and scale positive")
    x, y = values[2], values[3]
    x *= -1.0 if mirror_x else 1.0
    y *= -1.0 if mirror_y else 1.0
    x *= values[5]
    y *= values[5]
    angle = math.radians(values[4])
    cosine, sine = math.cos(angle), math.sin(angle)
    return (
        values[0] + x * cosine - y * sine,
        values[1] + x * sine + y * cosine,
    )


def transform_presentation_anchor(
    position: Sequence[float],
    local_anchor: Sequence[float],
    presentation: Mapping[str, Any],
) -> tuple[float, float]:
    """Map a local anchor using the persisted SymbolBase transform contract."""
    if not isinstance(presentation, Mapping):
        raise TypeError("presentation must be a mapping")
    properties = presentation.get("properties", {})
    if not isinstance(properties, Mapping):
        raise TypeError("presentation properties must be a mapping")
    return transform_local_anchor(
        position,
        local_anchor,
        rotation_deg=presentation.get("rotation", 0.0),
        scale=presentation.get("scale", 1.0),
        mirror_x=bool(properties.get("mirror_x", False)),
        mirror_y=bool(properties.get("mirror_y", False)),
    )


def interpolate_anchor(
    start: Sequence[float], end: Sequence[float], fraction: float
) -> tuple[float, float]:
    """Return a deterministic point along a presentation segment."""
    if len(start) != 2 or len(end) != 2:
        raise ValueError("segment endpoints must contain two coordinates")
    fraction = float(fraction)
    values = tuple(float(value) for value in (*start, *end, fraction))
    if not all(math.isfinite(value) for value in values) or not 0.0 <= fraction <= 1.0:
        raise ValueError("segment coordinates must be finite and fraction within [0, 1]")
    return (
        values[0] + (values[2] - values[0]) * fraction,
        values[1] + (values[3] - values[1]) * fraction,
    )


__all__ = ["transform_local_anchor", "transform_presentation_anchor", "interpolate_anchor"]
