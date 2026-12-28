# ============================================================
# File: core/application/draft/network.py
# GridForge V2
# Author: Subhendu Mishra
# ============================================================
"""Application-owned SLD authoring state; never authoritative Core state."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from math import isfinite
from types import MappingProxyType
from typing import Any, Mapping
from uuid import uuid4

from core.model.endpoint_reference import is_canonical_bus_attachment_id

from .diagnostics import DraftValidationDiagnostic


def _freeze_nested(value: Any) -> Any:
    """Recursively freeze nested authoring payloads into one stable representation."""
    if isinstance(value, Mapping):
        return MappingProxyType({key: _freeze_nested(item) for key, item in value.items()})
    if isinstance(value, (tuple, list)):
        return tuple(_freeze_nested(item) for item in value)
    if isinstance(value, (set, frozenset)):
        return frozenset(_freeze_nested(item) for item in value)
    return value


def _thaw_nested(value: Any) -> Any:
    """Serialize recursively frozen authoring payloads with canonical JSON containers."""
    if isinstance(value, Mapping):
        return {key: _thaw_nested(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_thaw_nested(item) for item in value]
    if isinstance(value, (set, frozenset)):
        return sorted((_thaw_nested(item) for item in value), key=repr)
    return deepcopy(value)


@dataclass(frozen=True, slots=True)
class DraftEndpointReference:
    """Stable authoring identity for a draft terminal or a Bus attachment."""
    kind: str
    object_id: str
    terminal_role: str | None = None
    attachment_id: str | None = None
    equipment_type: str | None = None
    scope: str = "draft"

    def __post_init__(self) -> None:
        if not isinstance(self.kind, str) or self.kind not in {"terminal", "bus", "junction"}:
            raise ValueError("Draft endpoint kind must be terminal, bus, or junction.")
        if not isinstance(self.object_id, str) or not self.object_id.strip():
            raise ValueError("Draft endpoint object_id must be non-empty.")
        object.__setattr__(self, "object_id", self.object_id.strip())
        if not isinstance(self.scope, str) or self.scope not in {"draft", "core"}:
            raise ValueError("Draft endpoint scope must be draft or core.")
        for field_name in ("terminal_role", "attachment_id", "equipment_type"):
            value = getattr(self, field_name)
            if value is not None and not isinstance(value, str):
                raise ValueError(
                    f"Draft endpoint {field_name} must be a string when supplied."
                )
        if self.kind == "terminal":
            if not isinstance(self.terminal_role, str) or not self.terminal_role.strip():
                raise ValueError("Draft terminal endpoint requires terminal_role.")
            if not isinstance(self.equipment_type, str) or not self.equipment_type.strip():
                raise ValueError("Draft terminal endpoint requires equipment_type.")
            if self.attachment_id is not None:
                raise ValueError("Draft terminal endpoint cannot carry attachment_id.")
            object.__setattr__(self, "terminal_role", self.terminal_role.strip())
            object.__setattr__(self, "equipment_type", self.equipment_type.strip().lower())
        elif self.kind == "bus":
            if not isinstance(self.attachment_id, str) or not self.attachment_id.strip():
                raise ValueError("Draft Bus endpoint requires attachment_id.")
            if self.terminal_role is not None or self.equipment_type is not None:
                raise ValueError("Draft Bus endpoint cannot carry terminal identity.")
            attachment_id = self.attachment_id.strip()
            if not is_canonical_bus_attachment_id(attachment_id):
                raise ValueError(
                    "Bus attachment_id must use canonical non-negative 'attachment-N' form."
                )
            object.__setattr__(self, "attachment_id", attachment_id)
        else:
            if self.scope != "core":
                raise ValueError("Junction endpoints must reference an existing Core Junction.")
            if self.terminal_role is not None or self.attachment_id is not None or self.equipment_type is not None:
                raise ValueError("Junction endpoints cannot carry terminal or Bus attachment identity.")

    @classmethod
    def terminal(cls, *, draft_id: str, equipment_type: str, terminal_role: str, scope: str = "draft") -> "DraftEndpointReference":
        return cls("terminal", draft_id, terminal_role=terminal_role, equipment_type=equipment_type, scope=scope)

    @classmethod
    def bus(
        cls,
        *,
        bus_id: str,
        attachment_id: str,
        scope: str = "draft",
    ) -> "DraftEndpointReference":
        """Create a canonical draft or committed Bus attachment boundary."""
        return cls(
            "bus",
            bus_id,
            attachment_id=attachment_id,
            scope=scope,
        )

    @property
    def is_terminal(self) -> bool: return self.kind == "terminal"
    @property
    def is_bus(self) -> bool: return self.kind == "bus"
    @property
    def is_junction(self) -> bool: return self.kind == "junction"

    def to_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "object_id": self.object_id, "terminal_role": self.terminal_role,
                "attachment_id": self.attachment_id, "equipment_type": self.equipment_type, "scope": self.scope}

    def to_core_reference(self):
        """Translate this canonical authoring identity without substituting endpoints."""
        from core.model import EndpointReference, EquipmentType
        if self.is_junction:
            from core.network import TopologyEndpointReference
            return TopologyEndpointReference.from_junction(self.object_id)
        if self.is_bus:
            return EndpointReference.bus(self.object_id, self.attachment_id or "")
        canonical_type = str(self.equipment_type).strip().lower()
        core_type = {
            "potential_transformer": "pt",
            "current_transformer": "ct",
        }.get(canonical_type, canonical_type)
        return EndpointReference.terminal(
            equipment_type=EquipmentType(core_type),
            equipment_id=self.object_id,
            terminal_role=self.terminal_role or "",
        )

    @classmethod
    def from_value(cls, value: Any) -> "DraftEndpointReference":
        if isinstance(value, cls):
            return value
        if not isinstance(value, Mapping):
            raise TypeError("Draft endpoint must be a mapping or DraftEndpointReference.")
        allowed_fields = {
            "kind", "object_id", "terminal_role", "attachment_id",
            "equipment_type", "scope",
        }
        unsupported = set(value) - allowed_fields
        if unsupported:
            raise ValueError(
                f"Draft endpoint contains unsupported fields: {sorted(unsupported)!r}."
            )
        for field_name in ("kind", "object_id"):
            field_value = value.get(field_name)
            if not isinstance(field_value, str) or not field_value.strip():
                raise ValueError(
                    f"Draft endpoint {field_name} must be a non-empty string."
                )
        scope = value.get("scope", "draft")
        if not isinstance(scope, str) or not scope.strip():
            raise ValueError("Draft endpoint scope must be a non-empty string.")
        for field_name in ("terminal_role", "attachment_id", "equipment_type"):
            field_value = value.get(field_name)
            if field_value is not None and not isinstance(field_value, str):
                raise ValueError(
                    f"Draft endpoint {field_name} must be a string when supplied."
                )
        return cls(
            value["kind"],
            value["object_id"],
            value.get("terminal_role"),
            value.get("attachment_id"),
            value.get("equipment_type"),
            scope,
        )




@dataclass(frozen=True, slots=True)
class DraftEquipment:
    draft_id: str
    equipment_type: str
    display_name: str
    terminal_contract: tuple[str, ...]
    engineering_data: Mapping[str, Any] = field(default_factory=dict)
    endpoints: Mapping[str, DraftEndpointReference] = field(default_factory=dict)
    placement: tuple[float, float] | None = None
    presentation: Mapping[str, Any] = field(default_factory=dict)
    validation_state: Mapping[str, Any] = field(default_factory=dict)
    command_type: str = ""
    id_field: str = ""
    parameter_mapping: Mapping[str, str] = field(default_factory=dict)
    endpoint_mapping: Mapping[str, str] = field(default_factory=dict)
    required_connection_terminals: tuple[str, ...] = ()
    parameter_contract: tuple[Mapping[str, Any], ...] = ()
    conditional_requirements: tuple[Mapping[str, Any], ...] = ()
    command_field_dispositions: Mapping[str, Mapping[str, str]] = field(default_factory=dict)
    layer_id: str = "default"

    def __post_init__(self) -> None:
        for field_name in ("draft_id", "equipment_type", "display_name", "command_type", "id_field", "layer_id"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(
                    f"DraftEquipment {field_name} must be a non-empty string."
                )
        if not isinstance(self.terminal_contract, (tuple, list)):
            raise TypeError("DraftEquipment terminal_contract must be a sequence.")
        if any(not isinstance(role, str) or not role.strip() for role in self.terminal_contract):
            raise ValueError("DraftEquipment terminal_contract entries must be non-empty strings.")
        if len(set(self.terminal_contract)) != len(self.terminal_contract):
            raise ValueError("DraftEquipment terminal_contract entries must be unique.")
        object.__setattr__(self, "draft_id", self.draft_id.strip())
        object.__setattr__(self, "equipment_type", self.equipment_type.strip())
        object.__setattr__(self, "display_name", self.display_name.strip())
        object.__setattr__(self, "command_type", self.command_type.strip())
        object.__setattr__(self, "id_field", self.id_field.strip())
        object.__setattr__(self, "layer_id", self.layer_id.strip())
        object.__setattr__(self, "terminal_contract", tuple(role.strip() for role in self.terminal_contract))
        if self.placement is not None:
            if (
                not isinstance(self.placement, (tuple, list))
                or len(self.placement) != 2
                or any(
                    isinstance(value, bool) or not isinstance(value, (int, float))
                    for value in self.placement
                )
            ):
                raise ValueError("Draft equipment placement must be a finite numeric (x, y) pair or None.")
            placement = (float(self.placement[0]), float(self.placement[1]))
            if not all(isfinite(value) for value in placement):
                raise ValueError("Draft equipment placement coordinates must be finite.")
            object.__setattr__(self, "placement", placement)
        if not isinstance(self.endpoints, Mapping):
            raise TypeError("DraftEquipment endpoints must be a mapping.")
        normalized_endpoints: dict[str, DraftEndpointReference] = {}
        for role, raw_endpoint in self.endpoints.items():
            if not isinstance(role, str) or not role.strip():
                raise ValueError("DraftEquipment endpoint-map roles must be non-empty strings.")
            endpoint = DraftEndpointReference.from_value(raw_endpoint)
            if (
                not endpoint.is_terminal
                or endpoint.object_id != self.draft_id
                or endpoint.terminal_role != role.strip()
                or endpoint.equipment_type != self.equipment_type.strip().lower()
            ):
                raise ValueError(
                    f"DraftEquipment endpoint mapping for {role!r} must reference "
                    "its own matching canonical terminal."
                )
            if role.strip() not in self.terminal_contract:
                raise ValueError(
                    f"DraftEquipment endpoint mapping role {role!r} is absent from terminal_contract."
                )
            normalized_endpoints[role.strip()] = endpoint
        if not isinstance(self.parameter_mapping, Mapping) or not isinstance(self.endpoint_mapping, Mapping):
            raise TypeError("DraftEquipment parameter and endpoint mappings must be mappings.")
        for mapping_name, mapping in (
            ("parameter_mapping", self.parameter_mapping),
            ("endpoint_mapping", self.endpoint_mapping),
        ):
            if any(
                not isinstance(key, str) or not key.strip()
                or not isinstance(value, str) or not value.strip()
                for key, value in mapping.items()
            ):
                raise ValueError(
                    f"DraftEquipment {mapping_name} keys and values must be non-empty strings."
                )
        object.__setattr__(self, "engineering_data", _freeze_nested(dict(self.engineering_data)))
        object.__setattr__(self, "endpoints", MappingProxyType(normalized_endpoints))
        object.__setattr__(self, "presentation", _freeze_nested(dict(self.presentation)))
        object.__setattr__(self, "validation_state", _freeze_nested(dict(self.validation_state)))
        object.__setattr__(self, "parameter_mapping", MappingProxyType(dict(self.parameter_mapping)))
        object.__setattr__(self, "endpoint_mapping", MappingProxyType(dict(self.endpoint_mapping)))
        if not isinstance(self.required_connection_terminals, (tuple, list)):
            raise TypeError("DraftEquipment required_connection_terminals must be a sequence.")
        if any(not isinstance(role, str) or not role.strip() for role in self.required_connection_terminals):
            raise ValueError("Required connection terminal names must be non-empty strings.")
        required_terminals = tuple(role.strip() for role in self.required_connection_terminals)
        if any(not role for role in required_terminals):
            raise ValueError("Required connection terminal names must be non-empty.")
        if len(set(required_terminals)) != len(required_terminals):
            raise ValueError("Required connection terminal names must be unique.")
        if not set(required_terminals).issubset(set(self.terminal_contract)):
            raise ValueError("Required connection terminals must belong to the canonical terminal contract.")
        object.__setattr__(self, "required_connection_terminals", required_terminals)
        object.__setattr__(self, "parameter_contract", tuple(_freeze_nested(dict(x)) for x in self.parameter_contract))
        object.__setattr__(self, "conditional_requirements", tuple(_freeze_nested(dict(x)) for x in self.conditional_requirements))
        if not isinstance(self.command_field_dispositions, Mapping):
            raise TypeError("Draft command-field dispositions must be a mapping.")
        allowed_dispositions = {
            "metadata", "operating_point", "later_configuration",
            "lifecycle_state", "operational_state", "measurement_association",
            "provisional_default", "not_applicable",
        }
        requires_workflow = {
            "operating_point", "later_configuration", "lifecycle_state",
            "operational_state", "measurement_association",
        }
        dispositions: dict[str, Mapping[str, str]] = {}
        for field_name, raw in self.command_field_dispositions.items():
            if not isinstance(field_name, str) or not field_name.strip() or not isinstance(raw, Mapping):
                raise TypeError("Draft command-field dispositions require named mapping values.")
            kind, reason, workflow = raw.get("kind"), raw.get("reason"), raw.get("workflow")
            if not isinstance(kind, str) or kind not in allowed_dispositions:
                raise ValueError(f"Unsupported draft command-field disposition for {field_name!r}.")
            if not isinstance(reason, str) or not reason.strip():
                raise ValueError(f"Draft command-field disposition {field_name!r} requires a reason.")
            if kind in requires_workflow and (not isinstance(workflow, str) or not workflow.strip()):
                raise ValueError(f"Draft command-field disposition {field_name!r} requires a workflow.")
            if set(raw) - {"kind", "reason", "workflow"}:
                raise ValueError(f"Draft command-field disposition {field_name!r} contains unsupported fields.")
            normalized = {"kind": kind, "reason": reason.strip()}
            if isinstance(workflow, str) and workflow.strip():
                normalized["workflow"] = workflow.strip()
            dispositions[field_name.strip()] = MappingProxyType(normalized)
        object.__setattr__(self, "command_field_dispositions", _freeze_nested(dispositions))

    def to_dict(self) -> dict[str, Any]:
        return {"draft_id": self.draft_id, "equipment_type": self.equipment_type, "display_name": self.display_name,
                "terminal_contract": list(self.terminal_contract), "engineering_data": _thaw_nested(self.engineering_data),
                "endpoints": {k: v.to_dict() for k, v in self.endpoints.items()},
                "placement": None if self.placement is None else list(self.placement),
                "presentation": _thaw_nested(self.presentation), "validation_state": _thaw_nested(self.validation_state),
                "command_type": self.command_type, "id_field": self.id_field,
                "parameter_mapping": dict(self.parameter_mapping), "endpoint_mapping": dict(self.endpoint_mapping),
                "required_connection_terminals": list(self.required_connection_terminals),
                "parameter_contract": _thaw_nested(self.parameter_contract),
                "conditional_requirements": _thaw_nested(self.conditional_requirements),
                "command_field_dispositions": _thaw_nested(self.command_field_dispositions), "layer_id": self.layer_id}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "DraftEquipment":
        if not isinstance(data, Mapping):
            raise TypeError("DraftEquipment snapshot entry must be a mapping.")

        mapping_fields = (
            "engineering_data", "endpoints", "presentation", "validation_state",
            "parameter_mapping", "endpoint_mapping", "command_field_dispositions",
        )
        mappings: dict[str, Mapping[str, Any]] = {}
        for field_name in mapping_fields:
            value = data.get(field_name, {})
            if not isinstance(value, Mapping):
                raise ValueError(
                    f"DraftEquipment {field_name} must be a mapping."
                )
            mappings[field_name] = value

        sequence_fields = (
            "terminal_contract", "required_connection_terminals",
            "parameter_contract", "conditional_requirements",
        )
        sequences: dict[str, tuple[Any, ...]] = {}
        for field_name in sequence_fields:
            value = data.get(field_name, ())
            if not isinstance(value, (tuple, list)):
                raise ValueError(
                    f"DraftEquipment {field_name} must be a sequence."
                )
            sequences[field_name] = tuple(value)

        for field_name in ("parameter_contract", "conditional_requirements"):
            if any(not isinstance(item, Mapping) for item in sequences[field_name]):
                raise ValueError(
                    f"DraftEquipment {field_name} entries must be mappings."
                )
        if any(
            not isinstance(value, Mapping)
            for value in mappings["command_field_dispositions"].values()
        ):
            raise ValueError(
                "DraftEquipment command_field_dispositions entries must be mappings."
            )

        placement = data.get("placement")
        if placement is not None:
            if (
                not isinstance(placement, (tuple, list))
                or len(placement) != 2
                or any(
                    isinstance(value, bool) or not isinstance(value, (int, float))
                    for value in placement
                )
            ):
                raise ValueError(
                    "DraftEquipment placement must be a numeric (x, y) pair or None."
                )

        required_text_fields = ("draft_id", "equipment_type", "command_type", "id_field")
        for field_name in required_text_fields:
            value = data.get(field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(
                    f"DraftEquipment snapshot {field_name} must be a non-empty string."
                )
        display_name = data.get("display_name", data["equipment_type"])
        if not isinstance(display_name, str) or not display_name.strip():
            raise ValueError(
                "DraftEquipment snapshot display_name must be a non-empty string."
            )
        for field_name in ("terminal_contract", "required_connection_terminals"):
            if any(not isinstance(value, str) or not value.strip() for value in sequences[field_name]):
                raise ValueError(
                    f"DraftEquipment snapshot {field_name} entries must be non-empty strings."
                )

        return cls(
            data["draft_id"],
            data["equipment_type"],
            display_name,
            tuple(sequences["terminal_contract"]),
            dict(mappings["engineering_data"]),
            {
                key: DraftEndpointReference.from_value(value)
                for key, value in mappings["endpoints"].items()
            },
            None if placement is None else (float(placement[0]), float(placement[1])),
            dict(mappings["presentation"]),
            dict(mappings["validation_state"]),
            data["command_type"],
            data["id_field"],
            dict(mappings["parameter_mapping"]),
            dict(mappings["endpoint_mapping"]),
            tuple(sequences["required_connection_terminals"]),
            tuple(dict(value) for value in sequences["parameter_contract"]),
            tuple(dict(value) for value in sequences["conditional_requirements"]),
            {
                str(key): dict(value)
                for key, value in mappings["command_field_dispositions"].items()
            },
            data.get("layer_id", "default"),
        )


@dataclass(frozen=True, slots=True)
class DraftConnection:
    """Uncommitted Simple Wire relationship; never a Line/Cable equipment asset."""
    connection_id: str
    source: DraftEndpointReference
    target: DraftEndpointReference
    connection_kind: str = "simple_wire"
    route: Mapping[str, Any] = field(default_factory=dict)
    validation_state: Mapping[str, Any] = field(default_factory=dict)
    layer_id: str = "default"

    def __post_init__(self) -> None:
        if not isinstance(self.connection_id, str) or not self.connection_id.strip(): raise ValueError("Draft connection_id is required.")
        object.__setattr__(self, "source", DraftEndpointReference.from_value(self.source))
        object.__setattr__(self, "target", DraftEndpointReference.from_value(self.target))
        if self.source == self.target: raise ValueError("Draft connection endpoints must be distinct.")
        object.__setattr__(self, "connection_id", self.connection_id.strip())
        if not isinstance(self.layer_id, str) or not self.layer_id.strip():
            raise ValueError("DraftConnection requires a non-empty presentation layer_id.")
        object.__setattr__(self, "layer_id", self.layer_id.strip())
        if not isinstance(self.connection_kind, str):
            raise ValueError("DraftConnection connection_kind must be a string.")
        connection_kind = self.connection_kind.strip().lower()
        if connection_kind != "simple_wire":
            raise ValueError(
                "DraftConnection represents only a Simple Wire authoring relationship; "
                "Line and Cable are DraftEquipment assets, not connection kinds."
            )
        object.__setattr__(self, "connection_kind", connection_kind)

        # Route coordinates are presentation metadata, never electrical
        # endpoints. Canonicalize consecutive duplicate bends at the draft
        # boundary and reject malformed/non-finite coordinates before they
        # reach projection or commit. Keep non-consecutive revisits intact:
        # they may represent an intentional authored route.
        if not isinstance(self.route, Mapping):
            raise TypeError("DraftConnection route must be a mapping.")
        if not isinstance(self.validation_state, Mapping):
            raise TypeError("DraftConnection validation_state must be a mapping.")
        route = dict(self.route)
        if "points" in route:
            raw_points = route["points"]
            if not isinstance(raw_points, (tuple, list)):
                raise ValueError("Draft connection route points must be a sequence.")
            normalized_points = []
            for index, raw_point in enumerate(raw_points):
                if not isinstance(raw_point, (tuple, list)) or len(raw_point) != 2:
                    raise ValueError(
                        f"Draft connection route point {index} must contain exactly two coordinates."
                    )
                point = []
                for coordinate in raw_point:
                    if isinstance(coordinate, bool) or not isinstance(coordinate, (int, float)):
                        raise ValueError("Draft connection route coordinates must be numeric and finite.")
                    value = float(coordinate)
                    if not isfinite(value):
                        raise ValueError("Draft connection route coordinates must be numeric and finite.")
                    point.append(value)
                normalized = (point[0], point[1])
                if not normalized_points or normalized != normalized_points[-1]:
                    normalized_points.append(normalized)
            # Route points are intermediate bends, not endpoint-inclusive
            # polylines; a single bend is a valid authored route.
            route["points"] = tuple(normalized_points)
        object.__setattr__(self, "route", _freeze_nested(route))
        object.__setattr__(self, "validation_state", _freeze_nested(dict(self.validation_state)))

    @property
    def source_draft_id(self) -> str: return self.source.object_id
    @property
    def target_draft_id(self) -> str: return self.target.object_id
    @property
    def source_terminal(self) -> str | None: return self.source.terminal_role
    @property
    def target_terminal(self) -> str | None: return self.target.terminal_role

    def to_dict(self) -> dict[str, Any]:
        def canonical_value(value: Any) -> Any:
            # Command payloads thaw immutable tuples into lists. Keep nested
            # route metadata canonical across that round-trip.
            if isinstance(value, Mapping):
                return {str(key): canonical_value(item) for key, item in value.items()}
            if isinstance(value, (tuple, list)):
                return [canonical_value(item) for item in value]
            return deepcopy(value)

        return {
            "connection_id": self.connection_id,
            "source": self.source.to_dict(),
            "target": self.target.to_dict(),
            "connection_kind": self.connection_kind,
            "route": canonical_value(self.route),
            "validation_state": canonical_value(self.validation_state),
            "layer_id": self.layer_id,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "DraftConnection":
        if not isinstance(data, Mapping):
            raise TypeError("DraftConnection snapshot entry must be a mapping.")
        # Reject the former dual-source representation instead of silently
        # maintaining two independent endpoint identities.
        if "source" not in data or "target" not in data:
            raise ValueError(
                "DraftConnection requires canonical source and target DraftEndpointReference values."
            )
        if "connection_id" not in data:
            raise ValueError("DraftConnection snapshot requires connection_id.")
        for field_name in ("route", "validation_state"):
            value = data.get(field_name, {})
            if not isinstance(value, Mapping):
                raise ValueError(
                    f"DraftConnection {field_name} must be a mapping."
                )
        source = DraftEndpointReference.from_value(data["source"])
        target = DraftEndpointReference.from_value(data["target"])
        if source == target:
            raise ValueError("DraftConnection snapshot endpoints must be distinct.")
        connection_id = data["connection_id"]
        if not isinstance(connection_id, str) or not connection_id.strip():
            raise ValueError("DraftConnection snapshot connection_id must be non-empty.")
        connection_kind = data.get("connection_kind", "simple_wire")
        if not isinstance(connection_kind, str) or connection_kind.strip().lower() != "simple_wire":
            raise ValueError("DraftConnection snapshot connection_kind must be 'simple_wire'.")
        layer_id = data.get("layer_id", "default")
        if not isinstance(layer_id, str) or not layer_id.strip():
            raise ValueError("DraftConnection snapshot layer_id must be non-empty.")
        return cls(
            connection_id,
            source,
            target,
            connection_kind,
            dict(data.get("route", {})),
            dict(data.get("validation_state", {})),
            layer_id,
        )


class DraftNetwork:
    SCHEMA = 2
    def __init__(self, project_id: str, activation_generation: int):
        if not isinstance(project_id, str) or not project_id.strip():
            raise ValueError("DraftNetwork project_id must be a non-empty string.")
        if (
            isinstance(activation_generation, bool)
            or not isinstance(activation_generation, int)
            or activation_generation < 1
        ):
            raise ValueError(
                "DraftNetwork activation_generation must be a positive integer."
            )
        self.project_id = project_id
        self.activation_generation = activation_generation
        self._equipment: dict[str, DraftEquipment] = {}
        self._connections: dict[str, DraftConnection] = {}
        self.validation_state: dict[str, Any] = {}
        # Runtime-only, monotonic authoring version. It is deliberately not
        # serialized: project activation/generation scopes a newly loaded draft.
        self._revision = 0
        self._snapshot_id = uuid4().hex

    @property
    def revision(self) -> int:
        """Return the monotonic in-memory version of this DraftNetwork graph."""
        return self._revision

    @property
    def snapshot_id(self) -> str:
        """Return the in-memory identity of this draft snapshot lineage."""
        return self._snapshot_id

    @property
    def version_token(self) -> tuple[str, int]:
        """Return the identity/revision pair used to fence future draft studies."""
        return self._snapshot_id, self._revision

    def _mark_changed(self) -> None:
        self._revision += 1

    @property
    def equipment(self) -> tuple[DraftEquipment, ...]: return tuple(self._equipment.values())
    @property
    def connections(self) -> tuple[DraftConnection, ...]: return tuple(self._connections.values())
    def require_equipment(self, draft_id: str) -> DraftEquipment: return self._equipment[draft_id]

    def add_equipment(self, equipment: DraftEquipment) -> None:
        if not isinstance(equipment, DraftEquipment):
            raise TypeError("equipment must be a DraftEquipment.")
        if equipment.draft_id in self._equipment:
            raise ValueError(
                f"Draft equipment already exists: {equipment.draft_id}"
            )
        self._equipment[equipment.draft_id] = equipment
        self.validation_state = {}
        self._mark_changed()

    def update_equipment(self, draft_id: str, **changes: Any) -> DraftEquipment:
        current = self.require_equipment(draft_id); allowed = {"display_name","engineering_data","endpoints","placement","presentation","validation_state","layer_id"}
        unknown = set(changes) - allowed
        if unknown: raise ValueError(f"Unsupported DraftEquipment fields: {sorted(unknown)!r}")
        values = {name: getattr(current, name) for name in ("draft_id","equipment_type","display_name","terminal_contract","engineering_data","endpoints","placement","presentation","validation_state","command_type","id_field","parameter_mapping","endpoint_mapping","required_connection_terminals","parameter_contract","conditional_requirements","command_field_dispositions","layer_id")}
        values.update(changes)
        updated = DraftEquipment(**values)
        self._equipment[draft_id] = updated
        self.validation_state = {}
        self._mark_changed()
        return updated

    def remove_equipment(self, draft_id: str) -> DraftEquipment:
        equipment = self._equipment.pop(draft_id)

        # Endpoint identity includes scope. A committed Core endpoint may
        # legitimately share the same object_id string as a transient draft
        # item; removing that draft item must not erase the independent Core
        # connection.
        def belongs_to_removed_draft(endpoint: DraftEndpointReference) -> bool:
            return endpoint.scope == "draft" and endpoint.object_id == draft_id

        for connection_id, connection in tuple(self._connections.items()):
            if (
                belongs_to_removed_draft(connection.source)
                or belongs_to_removed_draft(connection.target)
            ):
                self._connections.pop(connection_id)
        self.validation_state = {}
        self._mark_changed()
        return equipment

    def _validate_endpoint(self, endpoint: DraftEndpointReference, *, connection_id: str | None = None, network: Any | None = None) -> None:
        prefix = f"{connection_id}: " if connection_id else ""
        if endpoint.is_junction:
            if endpoint.scope != "core":
                raise ValueError(f"{prefix}Junction endpoints must reference Core topology.")
            if network is not None:
                try:
                    get_junction = getattr(network, "get_junction", None)
                    if not callable(get_junction):
                        raise ValueError(
                            "Core Network cannot verify Junction membership."
                        )
                    junction = get_junction(endpoint.object_id)
                except Exception as exc:
                    raise ValueError(
                        f"{prefix}Core Junction membership could not be verified "
                        f"for {endpoint.object_id!r}: {exc}"
                    ) from exc
                if junction is None:
                    raise ValueError(
                        f"{prefix}Core Junction membership lookup returned no result "
                        f"for {endpoint.object_id!r}."
                    )
            return
        if endpoint.is_bus:
            if endpoint.terminal_role is not None or endpoint.equipment_type is not None:
                raise ValueError(f"{prefix}Draft Bus endpoint cannot carry terminal identity.")
            if not endpoint.attachment_id:
                raise ValueError(f"{prefix}Bus endpoint attachment is missing.")
            if endpoint.scope == "draft":
                equipment = self._equipment.get(endpoint.object_id)
                if equipment is None:
                    raise ValueError(
                        f"{prefix}unknown draft Bus {endpoint.object_id!r}."
                    )
                if str(equipment.equipment_type).strip().lower() != "bus":
                    raise ValueError(
                        f"{prefix}draft Bus endpoint {endpoint.object_id!r} "
                        "does not identify DraftEquipment(type='bus')."
                    )
                # DraftEndpointReference validates the canonical unbounded
                # non-negative attachment index before draft membership is checked.
                return
            if endpoint.scope == "core":
                if network is None:
                    return
                from core.network.electrical_boundary import EndpointCompatibility, EndpointCompatibilityError
                try:
                    EndpointCompatibility.validate_reference(endpoint.to_core_reference(), network)
                except EndpointCompatibilityError as exc:
                    raise ValueError(f"{prefix}{exc}") from exc
                return
            raise ValueError(f"{prefix}unsupported Bus endpoint scope {endpoint.scope!r}.")
        if endpoint.scope == "core":
            if network is None:
                return
            from core.network.electrical_boundary import (
                EndpointCompatibility,
                EndpointCompatibilityError,
            )
            try:
                core_reference = endpoint.to_core_reference()
                EndpointCompatibility.validate_reference(core_reference, network)
                if endpoint.is_terminal:
                    try:
                        connectivity = getattr(network, "connectivity", None)
                        connections_for_endpoint = getattr(
                            connectivity, "connections_for_endpoint", None
                        )
                        if not callable(connections_for_endpoint):
                            raise ValueError(
                                "Core Network cannot verify terminal connection occupancy."
                            )
                        existing_connections = connections_for_endpoint(core_reference)
                    except Exception as exc:
                        raise ValueError(
                            f"{prefix}Core terminal connection occupancy could not be verified: {exc}"
                        ) from exc
                    if existing_connections:
                        raise ValueError(
                            f"{prefix}Core terminal {endpoint!r} already participates "
                            "in a persistent Simple Wire connection."
                        )
            except EndpointCompatibilityError as exc:
                raise ValueError(f"{prefix}{exc}") from exc
            return
        equipment = self._equipment.get(endpoint.object_id)
        if equipment is None: raise ValueError(f"{prefix}unknown draft equipment {endpoint.object_id!r}.")
        if endpoint.terminal_role not in equipment.terminal_contract: raise ValueError(f"{prefix}unknown terminal role {endpoint.terminal_role!r} for {endpoint.object_id!r}.")
        # DraftEquipment.endpoints stores the declared *opposite* endpoint
        # for this terminal role, so it must not be compared with this terminal
        # reference. DraftConnection is the authoring topology authority;
        # CommitNetworkHandler reconciles any declaration with the graph's
        # opposite endpoint before preparing Core commands.

    @staticmethod
    def _endpoint_pair_key(
        source: DraftEndpointReference,
        target: DraftEndpointReference,
    ) -> tuple[DraftEndpointReference, DraftEndpointReference]:
        """Return an orientation-independent key for one semantic wire pair."""
        return tuple(sorted((source, target), key=lambda endpoint: repr(endpoint.to_dict())))

    def validate_connection_candidate(
        self,
        connection: DraftConnection,
        *,
        replacing_connection_id: str | None = None,
        network: Any | None = None,
        allow_endpoint_replacement: bool = False,
    ) -> None:
        """Validate a candidate without changing draft state or transaction history.

        ``replacing_connection_id`` permits an immutable route replacement while
        retaining the existing connection identity and endpoint pair. All other
        connections remain subject to duplicate-ID and duplicate-pair checks.
        """
        existing = self._connections.get(connection.connection_id)
        if existing is not None and connection.connection_id != replacing_connection_id:
            raise ValueError(f"Draft connection already exists: {connection.connection_id}")
        if replacing_connection_id is not None:
            if replacing_connection_id != connection.connection_id or existing is None:
                raise ValueError("Draft route replacement must target its existing connection identity.")
            if existing.connection_kind != connection.connection_kind:
                raise ValueError("Draft connection replacement cannot change connection kind.")
            if not allow_endpoint_replacement and (
                existing.source != connection.source or existing.target != connection.target
            ):
                raise ValueError("Draft route replacement cannot change connection endpoints.")
        if connection.connection_kind != "simple_wire":
            raise ValueError("Only simple_wire DraftConnection is supported by the canonical authoring contract.")
        if (
            network is None
            and (replacing_connection_id is None or allow_endpoint_replacement)
            and any(
                endpoint.scope == "core"
                for endpoint in (connection.source, connection.target)
            )
        ):
            raise ValueError(
                f"{connection.connection_id}: creating a wire to a Core endpoint "
                "requires the active Core Network for membership and occupancy validation."
            )
        self._validate_endpoint(connection.source, connection_id=connection.connection_id, network=network)
        self._validate_endpoint(connection.target, connection_id=connection.connection_id, network=network)
        if connection.source == connection.target:
            raise ValueError(f"{connection.connection_id}: self-connection is invalid.")
        if (
            connection.source.is_terminal
            and connection.target.is_terminal
            and connection.source.scope == connection.target.scope
            and connection.source.object_id == connection.target.object_id
            and connection.source.equipment_type == connection.target.equipment_type
        ):
            raise ValueError(
                f"{connection.connection_id}: a Simple Wire cannot connect two terminals on the same equipment."
            )

        # Equipment terminals are single-connection endpoints in Core.
        # Bus attachments and Junctions are shared topology vertices, so only
        # terminal identities are subject to this occupancy rule. During a
        # reconnect, ignore the connection being replaced but reject a target
        # already owned by any other draft wire.
        for endpoint in (connection.source, connection.target):
            if not endpoint.is_terminal:
                continue
            for existing_connection in self._connections.values():
                if existing_connection.connection_id == replacing_connection_id:
                    continue
                if endpoint in (existing_connection.source, existing_connection.target):
                    raise ValueError(
                        f"{connection.connection_id}: terminal endpoint {endpoint!r} "
                        f"already participates in draft connection "
                        f"{existing_connection.connection_id!r}."
                    )

        # Reuse the canonical Core electrical-domain policy during draft
        # preflight; never wait until commit to reject measurement-secondary
        # terminals or other incompatible Simple Wire endpoint pairs.
        from core.network.electrical_boundary import (
            EndpointCompatibility,
            EndpointCompatibilityError,
        )
        try:
            from core.network import TopologyEndpointReference

            def topology_reference(endpoint: DraftEndpointReference):
                reference = endpoint.to_core_reference()
                if endpoint.is_junction:
                    return reference
                if endpoint.is_bus:
                    return TopologyEndpointReference.from_bus(reference)
                return TopologyEndpointReference.from_terminal(reference)

            EndpointCompatibility.validate_topology_pair(
                topology_reference(connection.source),
                topology_reference(connection.target),
            )
        except EndpointCompatibilityError as exc:
            raise ValueError(f"{connection.connection_id}: {exc}") from exc

        candidate_pair = self._endpoint_pair_key(connection.source, connection.target)
        for existing in self._connections.values():
            if existing.connection_id == replacing_connection_id:
                continue
            if self._endpoint_pair_key(existing.source, existing.target) == candidate_pair:
                raise ValueError(
                    f"{connection.connection_id}: duplicate endpoint pair; "
                    f"already used by {existing.connection_id}."
                )

    def add_connection(self, connection: DraftConnection, *, network: Any | None = None) -> None:
        if not isinstance(connection, DraftConnection):
            raise TypeError("connection must be a DraftConnection.")
        if connection.connection_id in self._connections:
            raise ValueError(
                f"Draft connection already exists: {connection.connection_id}"
            )
        self.validate_connection_candidate(connection, network=network)
        # Mutate only after every preflight check succeeds, so a rejected wire
        # cannot leave partially updated draft state. Existing identities are
        # changed only through replace_connection(), which has explicit
        # endpoint-replacement semantics.
        self._connections[connection.connection_id] = connection
        self.validation_state = {}
        self._mark_changed()

    def replace_connection(self, connection: DraftConnection, *, network: Any | None = None) -> DraftConnection:
        """Atomically replace an immutable draft connection after complete preflight."""
        if not isinstance(connection, DraftConnection):
            raise TypeError("connection must be a DraftConnection.")
        self.validate_connection_candidate(
            connection,
            replacing_connection_id=connection.connection_id,
            network=network,
            allow_endpoint_replacement=True,
        )
        self._connections[connection.connection_id] = connection
        self.validation_state = {}
        self._mark_changed()
        return connection

    def update_connection_route(
        self,
        connection_id: str,
        route: Mapping[str, Any],
    ) -> DraftConnection:
        """Replace presentation route metadata without changing electrical identity."""
        current = self._connections[connection_id]
        updated = DraftConnection(
            connection_id=current.connection_id,
            source=current.source,
            target=current.target,
            connection_kind=current.connection_kind,
            route=dict(route),
            validation_state=dict(current.validation_state),
            layer_id=current.layer_id,
        )
        self.validate_connection_candidate(
            updated,
            replacing_connection_id=connection_id,
        )
        self._connections[connection_id] = updated
        self.validation_state = {}
        self._mark_changed()
        return updated

    def remove_connection(self, connection_id: str) -> DraftConnection:
        connection = self._connections.pop(connection_id)
        self.validation_state = {}
        self._mark_changed()
        return connection

    def _validation_diagnostic(
        self,
        *,
        document_id: str | None,
        code: str,
        message: str,
        **target: Any,
    ) -> DraftValidationDiagnostic:
        return DraftValidationDiagnostic(
            code=code,
            message=message,
            document_id=document_id,
            project_id=self.project_id,
            activation_generation=self.activation_generation,
            draft_revision=self.revision,
            snapshot_id=self.snapshot_id,
            **target,
        )


    def validation_diagnostics(
        self,
        network: Any | None = None,
        *,
        document_id: str | None = None,
    ) -> tuple[DraftValidationDiagnostic, ...]:
        """Return immutable structural and endpoint diagnostics without mutating draft state."""
        diagnostics: list[DraftValidationDiagnostic] = []
        seen_pairs: set[tuple[DraftEndpointReference, DraftEndpointReference]] = set()
        seen_terminal_connections: dict[DraftEndpointReference, str] = {}
        for item in self._equipment.values():
            if item.placement is None:
                diagnostics.append(self._validation_diagnostic(
                    document_id=document_id,
                    code="equipment.placement_missing",
                    message=f"{item.draft_id}: placement is required.",
                    equipment_id=item.draft_id,
                    target_kind="equipment",
                    corrective_action="Place the equipment on the SLD canvas before committing.",
                ))
            if len(set(item.terminal_contract)) != len(item.terminal_contract):
                diagnostics.append(self._validation_diagnostic(
                    document_id=document_id,
                    code="equipment.terminal_contract_duplicate",
                    message=f"{item.draft_id}: duplicate terminal role in contract.",
                    equipment_id=item.draft_id,
                    target_kind="equipment",
                    corrective_action="Correct the equipment terminal contract before committing.",
                ))

        for item in self._connections.values():
            endpoints_valid = True
            for side, endpoint in (("source", item.source), ("target", item.target)):
                try:
                    self._validate_endpoint(
                        endpoint, connection_id=item.connection_id, network=network
                    )
                except (KeyError, TypeError, ValueError) as exc:
                    endpoints_valid = False
                    diagnostics.append(self._validation_diagnostic(
                        document_id=document_id,
                        code="connection.endpoint_invalid",
                        message=str(exc),
                        connection_id=item.connection_id,
                        equipment_id=(
                            endpoint.object_id
                            if endpoint.is_terminal or endpoint.is_bus else None
                        ),
                        endpoint_side=side,
                        endpoint_scope=endpoint.scope,
                        endpoint_kind=(
                            "terminal" if endpoint.is_terminal
                            else "bus_attachment" if endpoint.is_bus
                            else None
                        ),
                        terminal_role=endpoint.terminal_role if endpoint.is_terminal else None,
                        attachment_id=endpoint.attachment_id if endpoint.is_bus else None,
                        target_kind="connection",
                        corrective_action="Reconnect this wire to a valid, available electrical endpoint.",
                    ))
            if not endpoints_valid:
                continue

            # Reapply the canonical electrical-domain policy to the captured
            # graph. Authoring-time candidate checks are not a trust boundary:
            # restored or externally supplied snapshots must receive the same
            # secondary-terminal and cross-domain checks before Core mutation.
            from core.network.electrical_boundary import (
                EndpointCompatibility,
                EndpointCompatibilityError,
            )
            from core.network.topology_endpoint_reference import TopologyEndpointReference

            def topology_reference(endpoint: DraftEndpointReference):
                reference = endpoint.to_core_reference()
                if endpoint.is_junction:
                    return reference
                if endpoint.is_bus:
                    return TopologyEndpointReference.from_bus(reference)
                return TopologyEndpointReference.from_terminal(reference)

            try:
                EndpointCompatibility.validate_topology_pair(
                    topology_reference(item.source),
                    topology_reference(item.target),
                )
            except (EndpointCompatibilityError, TypeError, ValueError) as exc:
                diagnostics.append(self._validation_diagnostic(
                    document_id=document_id,
                    code="connection.endpoint_incompatible",
                    message=f"{item.connection_id}: {exc}",
                    connection_id=item.connection_id,
                    target_kind="connection",
                    corrective_action="Reconnect this wire using two endpoints in the same permitted electrical domain.",
                ))

            # Revalidate terminal cardinality across the complete captured
            # graph. Authoring commands enforce this incrementally, but imported,
            # restored or externally modified snapshots must not bypass it at commit.
            for endpoint in dict.fromkeys((item.source, item.target)):
                if not endpoint.is_terminal:
                    continue
                previous_connection_id = seen_terminal_connections.get(endpoint)
                if previous_connection_id is not None:
                    diagnostics.append(self._validation_diagnostic(
                        document_id=document_id,
                        code="connection.terminal_multiple_connections",
                        message=(
                            f"{item.connection_id}: terminal {endpoint!r} already "
                            f"participates in draft connection {previous_connection_id!r}."
                        ),
                        connection_id=item.connection_id,
                        equipment_id=endpoint.object_id,
                        endpoint_scope=endpoint.scope,
                        endpoint_kind="terminal",
                        terminal_role=endpoint.terminal_role,
                        target_kind="terminal",
                        corrective_action="Remove the duplicate wire or reconnect it to an available terminal.",
                    ))
                else:
                    seen_terminal_connections[endpoint] = item.connection_id

            pair = self._endpoint_pair_key(item.source, item.target)
            if pair in seen_pairs:
                diagnostics.append(self._validation_diagnostic(
                    document_id=document_id,
                    code="connection.duplicate_pair",
                    message=f"{item.connection_id}: duplicate endpoint pair.",
                    connection_id=item.connection_id,
                    target_kind="connection",
                    corrective_action="Remove the duplicate wire or connect a different endpoint pair.",
                ))
            seen_pairs.add(pair)
            if item.source == item.target:
                diagnostics.append(self._validation_diagnostic(
                    document_id=document_id,
                    code="connection.self_connection",
                    message=f"{item.connection_id}: self-connection is invalid.",
                    connection_id=item.connection_id,
                    target_kind="connection",
                    corrective_action="Reconnect the wire between two distinct endpoints.",
                ))
        return tuple(diagnostics)


    def required_connection_diagnostics(
        self,
        *,
        document_id: str | None = None,
    ) -> tuple[DraftValidationDiagnostic, ...]:
        """Return one typed blocker for each required terminal with invalid cardinality."""
        diagnostics: list[DraftValidationDiagnostic] = []
        for item in self._equipment.values():
            for role in item.required_connection_terminals:
                matches: list[tuple[str, str]] = []
                for connection in self._connections.values():
                    if connection.connection_kind != "simple_wire":
                        continue
                    for side, endpoint in (("source", connection.source), ("target", connection.target)):
                        if (
                            endpoint.is_terminal
                            and endpoint.scope == "draft"
                            and endpoint.object_id == item.draft_id
                            and endpoint.equipment_type == item.equipment_type.strip().lower()
                            and endpoint.terminal_role == role
                        ):
                            matches.append((connection.connection_id, side))
                if not matches:
                    diagnostics.append(self._validation_diagnostic(
                        document_id=document_id,
                        code="terminal.required_missing",
                        message=f"{item.draft_id}: required terminal {role!r} is not connected.",
                        equipment_id=item.draft_id,
                        endpoint_scope="draft",
                        endpoint_kind="terminal",
                        terminal_role=role,
                        target_kind="terminal",
                        corrective_action="Connect this required terminal with exactly one valid Simple Wire.",
                    ))
                elif len(matches) > 1:
                    diagnostics.append(self._validation_diagnostic(
                        document_id=document_id,
                        code="terminal.multiple_connections",
                        message=(
                            f"{item.draft_id}: required terminal {role!r} has "
                            f"{len(matches)} connections; exactly one is allowed."
                        ),
                        equipment_id=item.draft_id,
                        endpoint_scope="draft",
                        endpoint_kind="terminal",
                        terminal_role=role,
                        target_kind="terminal",
                        corrective_action="Remove duplicate wires so exactly one connection remains on this terminal.",
                    ))
        return tuple(diagnostics)


    def validate(self, network: Any | None = None) -> tuple[str, ...]:
        diagnostics = self.validation_diagnostics(network)
        errors = tuple(item.message for item in diagnostics)
        self.validation_state = {"errors": errors, "valid": not errors}
        return errors

    def validate_required_connections(self) -> tuple[str, ...]:
        """Compatibility string API backed by the typed required-terminal contract."""
        return tuple(
            item.message for item in self.required_connection_diagnostics()
        )

    def clear_after_commit(self) -> None:
        if self._equipment or self._connections:
            self._equipment.clear()
            self._connections.clear()
            self.validation_state = {}
            self._mark_changed()
    def snapshot_state(self) -> tuple[tuple[tuple[str, DraftEquipment], ...], tuple[tuple[str, DraftConnection], ...], dict[str, Any]]:
        """Capture exact immutable draft objects for transaction rollback/undo."""
        return (
            tuple(self._equipment.items()),
            tuple(self._connections.items()),
            deepcopy(self.validation_state),
        )

    def restore_state(
        self,
        snapshot: tuple[
            tuple[tuple[str, DraftEquipment], ...],
            tuple[tuple[str, DraftConnection], ...],
            dict[str, Any],
        ],
        *,
        expected_replacements: Mapping[str, DraftConnection] | None = None,
        expected_equipment_replacements: Mapping[str, DraftEquipment] | None = None,
    ) -> None:
        """Restore a transaction snapshot without replacing captured objects or overwriting collisions."""
        if not isinstance(snapshot, tuple) or len(snapshot) != 3:
            raise TypeError("DraftNetwork state snapshot must be a three-part tuple.")
        equipment_items, connection_items, validation_state = snapshot
        if not isinstance(equipment_items, tuple) or not isinstance(connection_items, tuple):
            raise TypeError("DraftNetwork state snapshot collections must be tuples.")
        if not isinstance(validation_state, Mapping):
            raise TypeError("DraftNetwork validation snapshot must be a mapping.")

        equipment_snapshot = dict(equipment_items)
        connection_snapshot = dict(connection_items)
        if len(equipment_snapshot) != len(equipment_items) or len(connection_snapshot) != len(connection_items):
            raise ValueError("DraftNetwork state snapshot contains duplicate identities.")
        if any(key != item.draft_id for key, item in equipment_items):
            raise ValueError("DraftNetwork equipment snapshot identity does not match its object.")
        if any(key != item.connection_id for key, item in connection_items):
            raise ValueError("DraftNetwork connection snapshot identity does not match its object.")

        # A transaction that only removes draft objects may leave a subset of
        # the captured dictionaries. Never overwrite an unexpected object that
        # now occupies a captured identity, or silently discard an object that
        # was not part of this transaction's original state.
        allowed_equipment_replacements = dict(expected_equipment_replacements or {})
        if any(
            key != item.draft_id or key not in equipment_snapshot
            for key, item in allowed_equipment_replacements.items()
        ):
            raise ValueError("DraftNetwork rollback equipment replacement identities do not match the captured snapshot.")
        for identity, current in self._equipment.items():
            captured = equipment_snapshot.get(identity)
            if captured is not current and allowed_equipment_replacements.get(identity) is not current:
                raise ValueError(
                    f"Cannot restore DraftNetwork equipment {identity!r}: identity is occupied by an unexpected object."
                )
        allowed_replacements = dict(expected_replacements or {})
        if any(
            key != item.connection_id or key not in connection_snapshot
            for key, item in allowed_replacements.items()
        ):
            raise ValueError("DraftNetwork rollback replacement identities do not match the captured snapshot.")
        for identity, current in self._connections.items():
            captured = connection_snapshot.get(identity)
            if captured is not current and allowed_replacements.get(identity) is not current:
                raise ValueError(
                    f"Cannot restore DraftNetwork connection {identity!r}: identity is occupied by an unexpected object."
                )

        self._equipment = equipment_snapshot
        self._connections = connection_snapshot
        self.validation_state = deepcopy(dict(validation_state))
        # Undo/rollback restores content but never rewinds the version observed
        # by an in-flight draft study.
        self._mark_changed()

    def restore_snapshot(self, snapshot: Mapping[str, Any]) -> None:
        restored = DraftNetwork.from_dict(
            snapshot,
            project_id=self.project_id,
            activation_generation=self.activation_generation,
            revision=self.revision,
            snapshot_id=self.snapshot_id,
        )
        self._equipment = restored._equipment
        self._connections = restored._connections
        self.validation_state = restored.validation_state
        self._mark_changed()
    def to_dict(self) -> dict[str, Any]: return {"schema": self.SCHEMA, "project_id": self.project_id, "activation_generation": self.activation_generation, "equipment": [x.to_dict() for x in self.equipment], "connections": [x.to_dict() for x in self.connections], "validation_state": deepcopy(self.validation_state)}

    @classmethod
    def from_dict(
        cls,
        data: Mapping[str, Any],
        *,
        project_id: str,
        activation_generation: int,
        revision: int = 0,
        snapshot_id: str | None = None,
    ) -> "DraftNetwork":
        if not isinstance(data, Mapping):
            raise TypeError("DraftNetwork snapshot must be a mapping.")
        schema = data.get("schema")
        if isinstance(schema, bool) or not isinstance(schema, int):
            raise ValueError("DraftNetwork snapshot schema must be an integer.")
        if schema != cls.SCHEMA:
            raise ValueError(
                f"Unsupported DraftNetwork snapshot schema {schema!r}; "
                f"expected {cls.SCHEMA}."
            )
        if "project_id" not in data:
            raise ValueError("DraftNetwork snapshot is missing required project_id metadata.")
        if not isinstance(project_id, str) or not project_id.strip():
            raise ValueError("DraftNetwork restore requires a non-empty project_id.")
        for collection_name in ("equipment", "connections"):
            if collection_name not in data:
                raise ValueError(
                    f"DraftNetwork snapshot is missing required {collection_name} collection."
                )
            collection = data[collection_name]
            if not isinstance(collection, (tuple, list)):
                raise ValueError(
                    f"DraftNetwork snapshot {collection_name} must be a sequence."
                )
            if any(not isinstance(item, Mapping) for item in collection):
                raise ValueError(
                    f"DraftNetwork snapshot {collection_name} entries must be mappings."
                )
        validation_state = data.get("validation_state", {})
        if not isinstance(validation_state, Mapping):
            raise ValueError("DraftNetwork snapshot validation_state must be a mapping.")
        if isinstance(revision, bool) or not isinstance(revision, int) or revision < 0:
            raise ValueError("DraftNetwork revision must be a non-negative integer.")
        if snapshot_id is not None and (not isinstance(snapshot_id, str) or not snapshot_id.strip()):
            raise ValueError("DraftNetwork snapshot_id must be a non-empty string when supplied.")
        if data.get("project_id", project_id) != project_id:
            raise ValueError("DraftNetwork project_id does not match project metadata.")
        # activation_generation is a runtime fencing token, not durable project
        # identity. Validate the saved value as metadata, then rebase the loaded
        # draft onto the caller's newly active runtime generation.
        if "activation_generation" not in data:
            raise ValueError(
                "DraftNetwork snapshot is missing required activation_generation metadata."
            )
        persisted_generation = data["activation_generation"]
        if (
            isinstance(persisted_generation, bool)
            or not isinstance(persisted_generation, int)
            or persisted_generation < 1
        ):
            raise ValueError(
                "Persisted DraftNetwork activation_generation must be a positive integer."
            )
        draft = cls(project_id, activation_generation)
        for item in data.get("equipment", ()):
            draft.add_equipment(DraftEquipment.from_dict(item))
        for item in data.get("connections", ()):
            connection = DraftConnection.from_dict(item)
            if connection.connection_id in draft._connections:
                raise ValueError(
                    "DraftNetwork snapshot contains duplicate connection identity: "
                    f"{connection.connection_id}"
                )
            # Snapshot reconstruction is not a new authoring operation. Keep
            # the captured graph intact here, then run structural/electrical
            # graph validation below. Core membership and occupancy are
            # deliberately deferred until the restored graph is validated
            # against its active Core Network.
            draft._connections[connection.connection_id] = connection
        draft.validation_state = deepcopy(dict(validation_state))
        draft._revision = revision
        draft._snapshot_id = snapshot_id.strip() if snapshot_id is not None else uuid4().hex
        connection_diagnostics = tuple(
            item for item in draft.validation_diagnostics()
            if item.code.startswith("connection.")
        )
        if connection_diagnostics:
            details = "; ".join(item.message for item in connection_diagnostics)
            raise ValueError(
                "DraftNetwork snapshot contains an invalid connection graph: "
                + details
            )
        return draft

    @classmethod
    def empty(cls, project_id: str, activation_generation: int) -> "DraftNetwork": return cls(project_id, activation_generation)


__all__ = ["DraftEndpointReference", "DraftEquipment", "DraftConnection", "DraftNetwork"]
