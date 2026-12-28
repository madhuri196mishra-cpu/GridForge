# ============================================================
# GridForge V2 — Electrical Equipment Insertion Command
# ============================================================

"""Immutable Application intent for inserting equipment into a Simple Wire."""

from __future__ import annotations

from typing import Mapping, Any
from enum import Enum
import math
from uuid import UUID, uuid4

from ..command import Command
from core.model.endpoint_reference import EndpointReference

INSERT_EQUIPMENT_INTO_CONNECTION = "connectivity.insert_equipment_into_connection"
ATTACH_VOLTAGE_INSTRUMENT_SHUNT = "connectivity.attach_voltage_instrument_shunt"


class PrimaryConnectionArrangement(str, Enum):
    """Explicit electrical arrangement of a PT/CVT primary measurement."""

    PHASE_TO_PHASE = "PHASE_TO_PHASE"
    PHASE_TO_NEUTRAL = "PHASE_TO_NEUTRAL"
    PHASE_TO_EARTH = "PHASE_TO_EARTH"



class InsertEquipmentIntoConnectionCommand(Command):
    """Immutable intent for one atomic electrical insertion operation.

    The command carries only value data. Core objects, Qt objects, scene state,
    and mutable UI state never cross this boundary.
    """

    def __init__(
        self,
        *,
        connection_id: str,
        equipment_type: str,
        equipment_id: str | None = None,
        insertion_position: tuple[float, float],
        orientation: float = 0.0,
        terminal_mapping: tuple[str, str] | None = None,
        creation_parameters: Mapping[str, Any] | None = None,
        segment_index: int = 0,
        terminal_anchors: Mapping[str, tuple[float, float]] | None = None,
        route_geometry: Mapping[str, Any] | None = None,
        command_id: UUID | None = None,
        correlation_id: UUID | None = None,
        causation_id: UUID | None = None,
    ) -> None:
        if not isinstance(connection_id, str) or not connection_id.strip():
            raise ValueError("connection_id must be a non-empty string.")
        if not isinstance(equipment_type, str) or not equipment_type.strip():
            raise ValueError("equipment_type must be a non-empty string.")
        if equipment_id is not None and (
            not isinstance(equipment_id, str) or not equipment_id.strip()
        ):
            raise ValueError("equipment_id must be a non-empty string when provided.")
        if (
            not isinstance(insertion_position, (tuple, list))
            or len(insertion_position) != 2
        ):
            raise TypeError("insertion_position must contain exactly two coordinates.")
        x, y = insertion_position
        if isinstance(x, bool) or isinstance(y, bool):
            raise TypeError("insertion_position coordinates must be numeric.")
        if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
            raise TypeError("insertion_position coordinates must be numeric.")
        if not math.isfinite(float(x)) or not math.isfinite(float(y)):
            raise ValueError("insertion_position coordinates must be finite.")
        if isinstance(orientation, bool) or not isinstance(orientation, (int, float)):
            raise TypeError("orientation must be numeric.")
        if not math.isfinite(float(orientation)):
            raise ValueError("orientation must be finite.")
        if isinstance(segment_index, bool) or not isinstance(segment_index, int) or segment_index < 0:
            raise ValueError("segment_index must be a non-negative integer.")
        if terminal_mapping is not None:
            if not isinstance(terminal_mapping, (tuple, list)) or len(terminal_mapping) != 2:
                raise TypeError("terminal_mapping must contain exactly two terminal roles.")
            if any(not isinstance(role, str) or not role.strip() for role in terminal_mapping):
                raise ValueError("terminal_mapping roles must be non-empty strings.")
        if creation_parameters is not None and not isinstance(creation_parameters, Mapping):
            raise TypeError("creation_parameters must be a mapping or None.")
        normalized_terminal_anchors: dict[str, tuple[float, float]] | None = None
        if terminal_anchors is not None:
            if not isinstance(terminal_anchors, Mapping):
                raise TypeError("terminal_anchors must be a mapping or None.")
            normalized_terminal_anchors = {}
            for role, anchor in terminal_anchors.items():
                if not isinstance(role, str) or not role.strip():
                    raise ValueError("terminal_anchors keys must be non-empty strings.")
                normalized_role = role.strip()
                if normalized_role in normalized_terminal_anchors:
                    raise ValueError("terminal_anchors keys must be unique after whitespace normalization.")
                if not isinstance(anchor, (tuple, list)) or len(anchor) != 2:
                    raise TypeError("terminal anchor positions must contain exactly two coordinates.")
                if any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in anchor):
                    raise TypeError("terminal anchor coordinates must be numeric.")
                if any(not math.isfinite(float(value)) for value in anchor):
                    raise ValueError("terminal anchor coordinates must be finite.")
                normalized_terminal_anchors[normalized_role] = (float(anchor[0]), float(anchor[1]))

        normalized_route_geometry: dict[str, Any] | None = None
        if route_geometry is not None:
            if not isinstance(route_geometry, Mapping):
                raise TypeError("route_geometry must be a mapping or None.")
            presentation_id = route_geometry.get("presentation_id")
            core_connection_id = route_geometry.get("core_connection_id")
            if not isinstance(presentation_id, str) or not presentation_id.strip():
                raise ValueError("route_geometry.presentation_id must be non-empty.")
            if core_connection_id != connection_id.strip():
                raise ValueError("route_geometry.core_connection_id must match connection_id.")
            if route_geometry.get("route_ownership") not in {"auto", "engineer"}:
                raise ValueError("route_geometry.route_ownership must be 'auto' or 'engineer'.")
            routing_mode = route_geometry.get("routing_mode")
            if routing_mode not in {"direct", "orthogonal", "manual"}:
                raise ValueError("route_geometry.routing_mode must be direct, orthogonal or manual.")

            def normalized_point(value: Any, field: str) -> tuple[float, float]:
                if not isinstance(value, (tuple, list)) or len(value) != 2:
                    raise TypeError(f"route_geometry.{field} must contain exactly two coordinates.")
                coordinates = []
                for coordinate in value:
                    if isinstance(coordinate, bool) or not isinstance(coordinate, (int, float)):
                        raise TypeError(f"route_geometry.{field} coordinates must be numeric.")
                    numeric = float(coordinate)
                    if not math.isfinite(numeric):
                        raise ValueError(f"route_geometry.{field} coordinates must be finite.")
                    coordinates.append(numeric)
                return (coordinates[0], coordinates[1])

            source_endpoint = route_geometry.get("source_endpoint")
            target_endpoint = route_geometry.get("target_endpoint")
            if not isinstance(source_endpoint, Mapping) or not isinstance(target_endpoint, Mapping):
                raise ValueError("route_geometry must carry both canonical SLD endpoint descriptors.")
            raw_points = route_geometry.get("points")
            if not isinstance(raw_points, (tuple, list)):
                raise TypeError("route_geometry.points must be a sequence.")
            normalized_route_geometry = {
                "presentation_id": presentation_id.strip(),
                "core_connection_id": connection_id.strip(),
                "source_endpoint": dict(source_endpoint),
                "target_endpoint": dict(target_endpoint),
                "source": normalized_point(route_geometry.get("source"), "source"),
                "target": normalized_point(route_geometry.get("target"), "target"),
                "points": tuple(
                    normalized_point(point, f"points[{index}]")
                    for index, point in enumerate(raw_points)
                ),
                "route_ownership": route_geometry["route_ownership"],
                "routing_mode": routing_mode,
            }

        super().__init__(
            command_type=INSERT_EQUIPMENT_INTO_CONNECTION,
            payload={
                "connection_id": connection_id.strip(),
                "equipment_type": equipment_type.strip().lower(),
                "equipment_id": (
                    None if equipment_id is None else equipment_id.strip()
                ),
                "insertion_position": (float(x), float(y)),
                "orientation": float(orientation),
                "terminal_mapping": None if terminal_mapping is None else tuple(str(role).strip() for role in terminal_mapping),
                "creation_parameters": {} if creation_parameters is None else dict(creation_parameters),
                "segment_index": segment_index,
                "terminal_anchors": normalized_terminal_anchors,
                "route_geometry": normalized_route_geometry,
            },
            command_id=command_id or uuid4(),
            correlation_id=correlation_id,
            causation_id=causation_id,
        )



class AttachVoltageInstrumentShuntCommand(Command):
    """Attach a new PT/CVT primary across two explicit electrical endpoints."""

    def __init__(
        self, *, equipment_type: str, primary_endpoint_a: EndpointReference,
        primary_endpoint_b: EndpointReference, insertion_position: tuple[float, float],
        creation_parameters: Mapping[str, Any], equipment_id: str | None = None,
        orientation: float = 0.0, layer_id: str = "default",
        primary_connection_arrangement: PrimaryConnectionArrangement | str | None = None,
        primary_conductor_role_a: str | None = None,
        primary_conductor_role_b: str | None = None,
        command_id: UUID | None = None, correlation_id: UUID | None = None,
        causation_id: UUID | None = None,
    ) -> None:
        resolved_command_id = command_id or uuid4()
        normalized_type = str(equipment_type).strip().lower()
        if normalized_type not in {"potential_transformer", "cvt"}:
            raise ValueError("Shunt-primary attachment supports only potential_transformer or cvt.")
        if not isinstance(primary_endpoint_a, EndpointReference) or not isinstance(primary_endpoint_b, EndpointReference):
            raise TypeError("Both primary endpoints must be canonical EndpointReference values.")
        if primary_endpoint_a == primary_endpoint_b:
            raise ValueError("PT/CVT primary endpoints must be two distinct explicit electrical endpoints.")
        if not isinstance(insertion_position, (tuple, list)) or len(insertion_position) != 2:
            raise TypeError("insertion_position must contain exactly two coordinates.")
        coordinates = []
        for value in insertion_position:
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
                raise ValueError("insertion_position coordinates must be finite numbers.")
            coordinates.append(float(value))
        if isinstance(orientation, bool) or not isinstance(orientation, (int, float)) or not math.isfinite(float(orientation)):
            raise ValueError("orientation must be a finite number.")
        if not isinstance(creation_parameters, Mapping):
            raise TypeError("creation_parameters must be a mapping.")
        if primary_connection_arrangement is not None:
            try:
                primary_connection_arrangement = PrimaryConnectionArrangement(str(getattr(primary_connection_arrangement, "value", primary_connection_arrangement)).strip().upper())
            except ValueError as exc:
                raise ValueError("Unsupported PT/CVT primary connection arrangement.") from exc
        roles = []
        for role in (primary_conductor_role_a, primary_conductor_role_b):
            if role is not None:
                if not isinstance(role, str) or role.strip().upper() not in {"A", "B", "C", "N"}:
                    raise ValueError("PT/CVT primary conductor roles must be A, B, C or N.")
                role = role.strip().upper()
            roles.append(role)
        if (
            (primary_connection_arrangement is None and any(role is not None for role in roles))
            or (primary_connection_arrangement is not None and any(role is None for role in roles))
        ):
            raise ValueError("PT/CVT primary arrangement and both conductor roles must be supplied together.")
        if primary_connection_arrangement is not None and (roles[0] is None or roles[1] is None or roles[0] == roles[1]):
            raise ValueError("PT/CVT primary conductor roles must be distinct and complete.")
        if equipment_id is not None and (not isinstance(equipment_id, str) or not equipment_id.strip()):
            raise ValueError("equipment_id must be non-empty when supplied.")
        if not isinstance(layer_id, str) or not layer_id.strip():
            raise ValueError("layer_id must be non-empty.")
        resolved_equipment_id = equipment_id.strip() if equipment_id is not None else f"shunt-{resolved_command_id.hex}"
        super().__init__(
            command_type=ATTACH_VOLTAGE_INSTRUMENT_SHUNT,
            payload={
                "equipment_type": normalized_type, "equipment_id": resolved_equipment_id,
                "primary_endpoint_a": primary_endpoint_a, "primary_endpoint_b": primary_endpoint_b,
                "primary_connection_arrangement": primary_connection_arrangement.value if primary_connection_arrangement else None,
                "primary_conductor_role_a": roles[0], "primary_conductor_role_b": roles[1],
                "insertion_position": tuple(coordinates), "orientation": float(orientation),
                "creation_parameters": dict(creation_parameters), "layer_id": layer_id.strip(),
            },
            command_id=resolved_command_id, correlation_id=correlation_id, causation_id=causation_id,
        )


__all__ = [
    "INSERT_EQUIPMENT_INTO_CONNECTION",
    "InsertEquipmentIntoConnectionCommand",
    "ATTACH_VOLTAGE_INSTRUMENT_SHUNT",
    "AttachVoltageInstrumentShuntCommand",
    "PrimaryConnectionArrangement",
]
