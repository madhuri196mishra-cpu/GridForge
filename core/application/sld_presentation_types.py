"""UI-neutral value types for SLD presentation commands and read models.

These types describe presentation identity/configuration only. They do not
own electrical connectivity, equipment state, or rendering behavior.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
from typing import Any, ClassVar, Dict, Mapping


@dataclass(frozen=True, slots=True)
class SLDPresentationLayer:
    """Renderer-neutral, document-owned visual layer configuration."""

    layer_id: str
    name: str
    visible: bool = True
    locked: bool = False
    opacity: float = 1.0
    order: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.layer_id, str) or not self.layer_id.strip():
            raise ValueError("layer_id must be a non-empty string")
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("layer name must be a non-empty string")
        if not isinstance(self.visible, bool) or not isinstance(self.locked, bool):
            raise TypeError("layer visible and locked must be boolean")
        if isinstance(self.opacity, bool) or not isinstance(self.opacity, (int, float)) or not math.isfinite(float(self.opacity)) or not 0.0 <= float(self.opacity) <= 1.0:
            raise ValueError("layer opacity must be finite and between 0 and 1")
        if isinstance(self.order, bool) or not isinstance(self.order, int) or self.order < 0:
            raise ValueError("layer order must be a non-negative integer")
        object.__setattr__(self, "opacity", float(self.opacity))

    def to_dict(self) -> Dict[str, Any]:
        return {"layer_id": self.layer_id, "name": self.name, "visible": self.visible, "locked": self.locked, "opacity": self.opacity, "order": self.order}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "SLDPresentationLayer":
        if not isinstance(data, Mapping):
            raise TypeError("SLD presentation layer payload must be a mapping")
        allowed = {"layer_id", "name", "visible", "locked", "opacity", "order"}
        unknown = sorted(set(data) - allowed)
        missing = sorted(allowed - set(data))
        if unknown or missing:
            raise ValueError("Invalid SLD presentation layer fields; unknown=" + ", ".join(unknown) + "; missing=" + ", ".join(missing))
        return cls(**{key: data[key] for key in allowed})


class SLDEndpointKind(str, Enum):
    """Presentation-side classification of an authoritative electrical endpoint."""
    EQUIPMENT = "equipment"
    BUS = "bus"


@dataclass(frozen=True, slots=True)
class SLDEndpoint:
    """Immutable SLD endpoint descriptor; never an electrical topology authority."""

    kind: SLDEndpointKind
    node_id: str
    equipment_id: str | None = None
    terminal_role: str | None = None
    bus_id: str | None = None
    attachment_id: str | None = None
    terminal_point_id: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.kind, SLDEndpointKind):
            raise TypeError("kind must be an SLDEndpointKind")
        if not isinstance(self.node_id, str) or not self.node_id:
            raise ValueError("node_id must be a non-empty string")
        if self.kind is SLDEndpointKind.EQUIPMENT:
            if not isinstance(self.equipment_id, str) or not self.equipment_id:
                raise ValueError("equipment endpoints require equipment_id")
            if not isinstance(self.terminal_role, str) or not self.terminal_role:
                raise ValueError("equipment endpoints require terminal_role")
            if self.bus_id is not None or self.attachment_id is not None:
                raise ValueError("equipment endpoints cannot carry bus attachment identity")
            if self.terminal_point_id is not None and (
                not isinstance(self.terminal_point_id, str) or not self.terminal_point_id
            ):
                raise ValueError("terminal_point_id must be a non-empty string when supplied")
        else:
            if not isinstance(self.bus_id, str) or not self.bus_id:
                raise ValueError("bus endpoints require bus_id")
            if not isinstance(self.attachment_id, str) or not self.attachment_id:
                raise ValueError("bus endpoints require attachment_id")
            if self.equipment_id is not None or self.terminal_role is not None or self.terminal_point_id is not None:
                raise ValueError("bus endpoints cannot carry equipment terminal identity")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "kind": self.kind.value,
            "node_id": self.node_id,
            "equipment_id": self.equipment_id,
            "terminal_role": self.terminal_role,
            "bus_id": self.bus_id,
            "attachment_id": self.attachment_id,
            "terminal_point_id": self.terminal_point_id,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "SLDEndpoint":
        if not isinstance(data, Mapping):
            raise TypeError("SLD endpoint payload must be a mapping.")
        allowed = {
            "kind", "node_id", "equipment_id", "terminal_role", "bus_id",
            "attachment_id", "terminal_point_id",
        }
        unknown = sorted(set(data) - allowed)
        if unknown:
            raise ValueError("Unknown canonical SLD endpoint fields: " + ", ".join(unknown))
        try:
            kind = SLDEndpointKind(str(data["kind"]))
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("SLD endpoint kind must be 'equipment' or 'bus'.") from exc
        required = {"kind", "node_id"}
        if kind is SLDEndpointKind.EQUIPMENT:
            required.update({"equipment_id", "terminal_role"})
        else:
            required.update({"bus_id", "attachment_id"})
        missing = sorted(required - set(data))
        if missing:
            raise ValueError("Missing canonical SLD endpoint fields: " + ", ".join(missing))
        return cls(
            kind=kind,
            node_id=str(data["node_id"]),
            equipment_id=data.get("equipment_id"),
            terminal_role=data.get("terminal_role"),
            bus_id=data.get("bus_id"),
            attachment_id=data.get("attachment_id"),
            terminal_point_id=data.get("terminal_point_id"),
        )
