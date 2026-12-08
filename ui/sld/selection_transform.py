"""Pure preflight for atomic SLD symbol-selection transforms.

The helper deliberately resolves every selected identity before returning a
command payload. A stale, unsupported, or malformed member rejects the whole
selection rather than silently transforming only a subset.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from math import isfinite
from typing import Any

from ui.equipment.symbol.symbol_base import SymbolBase


def prepare_selected_symbol_transforms(
    selected_ids: Sequence[object],
    find_node: Callable[[object], object | None],
    *,
    rotation_delta: float = 0.0,
    mirror: str | None = None,
) -> tuple[dict[str, Any], ...] | None:
    """Return a complete renderer-neutral transform payload or None."""
    if not callable(find_node):
        return None
    try:
        identities = tuple(selected_ids)
    except TypeError:
        return None
    if not identities or mirror not in (None, "horizontal", "vertical"):
        return None
    if (
        isinstance(rotation_delta, bool)
        or not isinstance(rotation_delta, (int, float))
        or not isfinite(float(rotation_delta))
    ):
        return None

    transforms: list[dict[str, Any]] = []
    seen_node_ids: set[str] = set()
    for selected_id in identities:
        try:
            node = find_node(selected_id)
        except (KeyError, RuntimeError, TypeError, ValueError):
            return None
        if node is None:
            return None

        node_id = getattr(node, "node_id", None)
        if not isinstance(node_id, str) or not node_id.strip():
            return None
        if node_id in seen_node_ids:
            continue

        x = getattr(node, "x", None)
        y = getattr(node, "y", None)
        if any(
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not isfinite(float(value))
            for value in (x, y)
        ):
            return None

        symbol = getattr(node, "presentation", None)
        to_dict = getattr(symbol, "to_dict", None)
        if not callable(to_dict):
            return None
        try:
            raw_presentation = to_dict()
        except (AttributeError, RuntimeError, TypeError, ValueError):
            return None
        if not isinstance(raw_presentation, Mapping):
            return None

        try:
            presentation = SymbolBase.from_dict(raw_presentation).to_dict()
        except (TypeError, ValueError, OverflowError):
            return None
        raw_properties = presentation.get("properties", {})
        if not isinstance(raw_properties, Mapping):
            return None
        properties = dict(raw_properties)

        rotation = presentation.get("rotation", 0.0)
        if (
            isinstance(rotation, bool)
            or not isinstance(rotation, (int, float))
            or not isfinite(float(rotation))
        ):
            return None
        if rotation_delta:
            updated_rotation = float(rotation) + float(rotation_delta)
            if not isfinite(updated_rotation):
                return None
            presentation["rotation"] = updated_rotation

        if mirror is not None:
            property_name = "mirror_x" if mirror == "horizontal" else "mirror_y"
            current_value = properties.get(property_name, False)
            if not isinstance(current_value, bool):
                return None
            properties[property_name] = not current_value

        presentation["properties"] = properties
        transforms.append({
            "node_id": node_id,
            "x": float(x),
            "y": float(y),
            "presentation": presentation,
        })
        seen_node_ids.add(node_id)

    return tuple(transforms) if transforms else None
