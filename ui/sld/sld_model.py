# ============================================================
# GridForge V2
# ============================================================
# File:
#     ui/sld/sld_model.py
# Author: Subhendu Mishra
#
# Purpose:
#     UI-side structural model for the GridForge Single Line
#     Diagram (SLD) subsystem.
#
# Architectural Role# ============================================================
# GridForge V2
# ============================================================
# File:
#     ui/sld/sld_model.py
#
# Purpose:
#     UI-side structural model for the GridForge Single Line
#     Diagram (SLD) subsystem.
#
# Architectural Role:
#     SLD is a first-class GridForge V2 UI capability. This file
#     defines the document-level visual structure represented by
#     the SLD without introducing Qt, rendering, or electrical
#     calculation responsibilities.
#
# ============================================================

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import math
from typing import Any, ClassVar, Dict, Mapping, Optional, Tuple

from ui.equipment.symbol.symbol_base import SymbolBase

from core.application.sld_presentation_types import (
    SLDConnectionIntent,
    SLDCoreConnectionBinding,
    SLDCoreEquipmentBinding,
    SLDEndpoint,
    SLDEndpointKind,
    SLDEndpointReference,
    SLDEquipmentAuthoring,
    SLDPresentationLayer,
)


# ============================================================
# SLD Presentation Layer and Data Annotation Block
# ============================================================


@dataclass(frozen=True, slots=True)
class SLDAnnotationBlock:
    """Presentation-only data block bound to a node and Application read data."""

    block_id: str
    node_id: str
    fields: Tuple[str, ...]
    visible: bool = True
    offset_x: float = 70.0
    offset_y: float = -20.0
    quadrant: str = "custom"
    layer_id: str = "default"

    QUADRANT_OFFSETS: ClassVar[dict[str, tuple[float, float]]] = {
        "top_right": (70.0, -20.0),
        "top_left": (-70.0, -20.0),
        "bottom_right": (70.0, 20.0),
        "bottom_left": (-70.0, 20.0),
    }
    VALID_QUADRANTS: ClassVar[frozenset[str]] = frozenset((*QUADRANT_OFFSETS, "custom"))

    def __post_init__(self) -> None:
        if not isinstance(self.block_id, str) or not self.block_id.strip():
            raise ValueError("block_id must be a non-empty string")
        if not isinstance(self.node_id, str) or not self.node_id.strip():
            raise ValueError("node_id must be a non-empty string")
        if not isinstance(self.layer_id, str) or not self.layer_id.strip():
            raise ValueError("layer_id must be a non-empty string")
        if not isinstance(self.fields, (tuple, list)) or not self.fields:
            raise ValueError("annotation fields must be a non-empty sequence")
        if any(not isinstance(field, str) or not field.strip() for field in self.fields):
            raise ValueError("annotation fields must contain non-empty strings")
        if len(set(self.fields)) != len(self.fields):
            raise ValueError("annotation fields must be unique")
        for field in self.fields:
            if field not in {"identity", "type"} and not (
                field.startswith("label:") and field[6:].strip()
                or field.startswith("attribute:") and field[10:].strip()
                or field.startswith("parameter:") and field[10:].strip()
            ):
                raise ValueError("unsupported annotation field: " + field)
        if not isinstance(self.visible, bool):
            raise TypeError("visible must be boolean")
        if not isinstance(self.quadrant, str) or self.quadrant not in self.VALID_QUADRANTS:
            raise ValueError("quadrant must be one of: " + ", ".join(sorted(self.VALID_QUADRANTS)))
        for name in ("offset_x", "offset_y"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise TypeError(name + " must be numeric")
            if not math.isfinite(float(value)):
                raise ValueError(name + " must be finite")
        if self.quadrant in self.QUADRANT_OFFSETS:
            object.__setattr__(self, "offset_x", self.QUADRANT_OFFSETS[self.quadrant][0])
            object.__setattr__(self, "offset_y", self.QUADRANT_OFFSETS[self.quadrant][1])
        object.__setattr__(self, "fields", tuple(self.fields))
        object.__setattr__(self, "offset_x", float(self.offset_x))
        object.__setattr__(self, "offset_y", float(self.offset_y))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "block_id": self.block_id,
            "node_id": self.node_id,
            "visible": self.visible,
            "fields": list(self.fields),
            "offset_x": self.offset_x,
            "offset_y": self.offset_y,
            "quadrant": self.quadrant,
            "layer_id": self.layer_id,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "SLDAnnotationBlock":
        if not isinstance(data, Mapping):
            raise TypeError("SLD annotation block payload must be a mapping")
        allowed = {"block_id", "node_id", "visible", "fields", "offset_x", "offset_y", "quadrant", "layer_id"}
        required = allowed - {"quadrant", "layer_id"}
        unknown = sorted(set(data) - allowed)
        missing = sorted(required - set(data))
        if unknown:
            raise ValueError("Unknown SLD annotation block fields: " + ", ".join(unknown))
        if missing:
            raise ValueError("Missing SLD annotation block fields: " + ", ".join(missing))
        return cls(
            block_id=data["block_id"],
            node_id=data["node_id"],
            visible=data["visible"],
            fields=tuple(data["fields"]) if isinstance(data["fields"], (tuple, list)) else data["fields"],
            offset_x=data["offset_x"],
            offset_y=data["offset_y"],
            quadrant=data.get("quadrant", "custom"),
            layer_id=data.get("layer_id", "default"),
        )


# ============================================================
# SLD Node
# ============================================================


@dataclass
class SLDNode:
    """
    Structural node in an SLD document.

    This is a UI/document representation only. It does not own
    the authoritative electrical equipment model.
    """

    node_id: str
    equipment_id: Optional[str] = None
    x: float = 0.0
    y: float = 0.0
    presentation: SymbolBase | Mapping[str, Any] | None = None
    properties: Dict[str, Any] = field(default_factory=dict)
    layer_id: str = "default"
    authoring: SLDEquipmentAuthoring | None = None
    core_binding: SLDCoreEquipmentBinding | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.node_id, str) or not self.node_id:
            raise ValueError("node_id must be a non-empty string")

        if isinstance(self.x, bool) or not isinstance(self.x, (int, float)):
            raise TypeError("x must be numeric")

        if isinstance(self.y, bool) or not isinstance(self.y, (int, float)):
            raise TypeError("y must be numeric")

        self.node_id = str(self.node_id)
        if not isinstance(self.layer_id, str) or not self.layer_id.strip():
            raise ValueError("layer_id must be a non-empty string")

        if self.equipment_id is not None:
            self.equipment_id = str(self.equipment_id)

        self.x = float(self.x)
        self.y = float(self.y)

        if self.presentation is not None:
            if isinstance(self.presentation, SymbolBase):
                self.presentation = SymbolBase.from_dict(self.presentation.to_dict())
            elif isinstance(self.presentation, Mapping):
                self.presentation = SymbolBase.from_dict(self.presentation)
            else:
                raise TypeError("presentation must be a SymbolBase, mapping, or None")

        self.properties = dict(self.properties)
        if isinstance(self.authoring, Mapping):
            self.authoring = SLDEquipmentAuthoring.from_dict(self.authoring)
        elif self.authoring is not None and not isinstance(self.authoring, SLDEquipmentAuthoring):
            raise TypeError("authoring must be SLDEquipmentAuthoring, mapping, or None")
        if isinstance(self.core_binding, Mapping):
            self.core_binding = SLDCoreEquipmentBinding.from_dict(self.core_binding)
        elif self.core_binding is not None and not isinstance(self.core_binding, SLDCoreEquipmentBinding):
            raise TypeError("core_binding must be SLDCoreEquipmentBinding, mapping, or None")
        if self.core_binding is None and self.equipment_id is not None:
            self.core_binding = SLDCoreEquipmentBinding(
                equipment_id=self.equipment_id,
                incarnation_id=None,
                binding_revision=None,
                qualification="legacy_unqualified",
            )
        if self.core_binding is not None and self.equipment_id not in (None, self.core_binding.equipment_id):
            raise ValueError("legacy equipment_id conflicts with typed Core binding")

    @property
    def position(self) -> Tuple[float, float]:
        """Return the logical SLD position."""
        return self.x, self.y

    def set_presentation(self, presentation: SymbolBase | Mapping[str, Any]) -> None:
        """Replace the canonical renderer-neutral symbol presentation state."""
        if isinstance(presentation, SymbolBase):
            self.presentation = SymbolBase.from_dict(presentation.to_dict())
        elif isinstance(presentation, Mapping):
            self.presentation = SymbolBase.from_dict(presentation)
        else:
            raise TypeError("presentation must be a SymbolBase or mapping")

    def clear_presentation(self) -> None:
        """Remove presentation state so a configured default can be materialized."""
        self.presentation = None

    def set_position(self, x: float, y: float) -> None:
        """Update the logical SLD position."""
        if isinstance(x, bool) or not isinstance(x, (int, float)):
            raise TypeError("x must be numeric")

        if isinstance(y, bool) or not isinstance(y, (int, float)):
            raise TypeError("y must be numeric")

        self.x = float(x)
        self.y = float(y)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize this node."""
        return {
            "node_id": self.node_id,
            "equipment_id": self.equipment_id,
            "x": self.x,
            "y": self.y,
            "presentation": (
                None
                if self.presentation is None
                else self.presentation.to_dict()
            ),
            "properties": dict(self.properties),
            "layer_id": self.layer_id,
            **(
                {"core_binding": self.core_binding.to_dict()}
                if self.core_binding is not None else {}
            ),
        }

    def to_v5_dict(self) -> Dict[str, Any]:
        """Serialize the v5 node contract without the legacy equipment_id field."""
        binding = self.core_binding
        if binding is None and self.equipment_id is not None:
            binding = SLDCoreEquipmentBinding(
                equipment_id=self.equipment_id,
                incarnation_id=None,
                binding_revision=None,
                qualification="legacy_unqualified",
            )
        return {
            "node_id": self.node_id,
            "x": self.x,
            "y": self.y,
            "presentation": None if self.presentation is None else self.presentation.to_dict(),
            "properties": dict(self.properties),
            "layer_id": self.layer_id,
            "authoring": None if self.authoring is None else self.authoring.to_dict(),
            "core_binding": None if binding is None else binding.to_dict(),
        }

    @classmethod
    def from_v5_dict(cls, data: Mapping[str, Any]) -> "SLDNode":
        """Deserialize a typed v5 node without accepting the legacy equipment_id alias."""
        if not isinstance(data, Mapping):
            raise TypeError("SLD v5 node payload must be a mapping")
        allowed = {"node_id", "x", "y", "presentation", "properties", "layer_id", "authoring", "core_binding"}
        if set(data) != allowed:
            raise ValueError("Invalid SLD v5 node fields")
        return cls(
            node_id=data["node_id"],
            equipment_id=(
                data["core_binding"]["equipment_id"]
                if isinstance(data["core_binding"], Mapping) else None
            ),
            x=data["x"],
            y=data["y"],
            presentation=data["presentation"],
            properties=dict(data["properties"]),
            layer_id=data["layer_id"],
            authoring=data["authoring"],
            core_binding=data["core_binding"],
        )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "SLDNode":
        """Deserialize a canonical SLD node without silently dropping fields."""
        if not isinstance(data, Mapping):
            raise TypeError("SLD node payload must be a mapping.")
        required = {"node_id", "equipment_id", "x", "y", "presentation", "properties", "layer_id"}
        allowed = required | {"core_binding"}
        unknown = sorted(set(data) - allowed)
        if unknown:
            raise ValueError("Unknown canonical SLD node fields: " + ", ".join(unknown))
        missing = sorted(required - set(data))
        if missing:
            raise ValueError("Missing canonical SLD node fields: " + ", ".join(missing))
        equipment_id = None if data.get("equipment_id") is None else str(data["equipment_id"])
        core_binding = data.get("core_binding")
        if core_binding is None and equipment_id is not None:
            core_binding = SLDCoreEquipmentBinding(
                equipment_id=equipment_id,
                incarnation_id=None,
                binding_revision=None,
                qualification="legacy_unqualified",
            )
        return cls(
            node_id=str(data["node_id"]),
            equipment_id=equipment_id,
            x=data.get("x", 0.0),
            y=data.get("y", 0.0),
            presentation=data.get("presentation"),
            properties=dict(data.get("properties", {})),
            layer_id=data["layer_id"],
            core_binding=core_binding,
        )


# ============================================================
# SLD Semantic Endpoint / Route Presentation Types
# ============================================================


@dataclass(frozen=True, slots=True)
class SLDRoute:
    """Presentation-only route state with explicit automatic/engineer ownership."""

    routing_mode: str = "orthogonal"
    ownership: str = "auto"
    points: tuple[tuple[float, float], ...] = ()

    def __post_init__(self) -> None:
        if self.routing_mode not in {"direct", "orthogonal", "manual"}:
            raise ValueError("unsupported SLD routing_mode")
        if self.ownership not in {"auto", "engineer"}:
            raise ValueError("route ownership must be 'auto' or 'engineer'")
        import math
        normalized = []
        for point in self.points:
            if not isinstance(point, (tuple, list)) or len(point) != 2:
                raise ValueError("route points must be two-dimensional coordinates")
            x, y = point
            if isinstance(x, bool) or isinstance(y, bool) or not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
                raise ValueError("route coordinates must be numeric")
            if not math.isfinite(float(x)) or not math.isfinite(float(y)):
                raise ValueError("route coordinates must be finite")
            point_value = (float(x), float(y))
            # Consecutive duplicate bends create zero-length path segments.
            # Canonicalize only the presentation route; route points never
            # define electrical endpoints or Core connectivity.
            if not normalized or point_value != normalized[-1]:
                normalized.append(point_value)
        object.__setattr__(self, "points", tuple(normalized))

    def to_dict(self) -> Dict[str, Any]:
        return {"routing_mode": self.routing_mode, "ownership": self.ownership, "points": [list(p) for p in self.points]}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | None) -> "SLDRoute":
        if data is None:
            raise ValueError("canonical SLD route must be an object")
        if not isinstance(data, Mapping):
            raise TypeError("SLD route payload must be a mapping.")
        allowed = {"routing_mode", "ownership", "points"}
        unknown = sorted(set(data) - allowed)
        if unknown:
            raise ValueError("Unknown canonical SLD route fields: " + ", ".join(unknown))
        missing = sorted(allowed - set(data))
        if missing:
            raise ValueError("Missing canonical SLD route fields: " + ", ".join(missing))
        if not isinstance(data["points"], (list, tuple)):
            raise TypeError("SLD route points must be an array or immutable sequence.")
        return cls(
            routing_mode=data["routing_mode"],
            ownership=data["ownership"],
            points=tuple(tuple(point) for point in data["points"]),
        )


# ============================================================
# SLD Connection
# ============================================================


@dataclass
class SLDConnection:
    """Presentation-side connection carrying semantic endpoints and route state."""

    connection_id: str
    source_node_id: str
    target_node_id: str
    properties: Dict[str, Any] = field(default_factory=dict)
    source_endpoint: SLDEndpoint | None = None
    target_endpoint: SLDEndpoint | None = None
    route: SLDRoute = field(default_factory=SLDRoute)
    layer_id: str = "default"
    source_reference: SLDEndpointReference | None = None
    target_reference: SLDEndpointReference | None = None
    intent: SLDConnectionIntent | None = None
    core_binding: SLDCoreConnectionBinding | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.connection_id, str) or not self.connection_id:
            raise ValueError("connection_id must be a non-empty string")
        if not isinstance(self.source_node_id, str) or not self.source_node_id:
            raise ValueError("source_node_id must be a non-empty string")
        if not isinstance(self.target_node_id, str) or not self.target_node_id:
            raise ValueError("target_node_id must be a non-empty string")
        if not isinstance(self.layer_id, str) or not self.layer_id.strip():
            raise ValueError("layer_id must be a non-empty string")
        self.connection_id = str(self.connection_id)
        self.source_node_id = str(self.source_node_id)
        self.target_node_id = str(self.target_node_id)
        self.properties = dict(self.properties)
        if isinstance(self.source_endpoint, Mapping):
            object.__setattr__(self, "source_endpoint", SLDEndpoint.from_dict(self.source_endpoint))
        elif self.source_endpoint is not None and not isinstance(self.source_endpoint, SLDEndpoint):
            raise TypeError("source_endpoint must be an SLDEndpoint or mapping")
        if isinstance(self.target_endpoint, Mapping):
            object.__setattr__(self, "target_endpoint", SLDEndpoint.from_dict(self.target_endpoint))
        elif self.target_endpoint is not None and not isinstance(self.target_endpoint, SLDEndpoint):
            raise TypeError("target_endpoint must be an SLDEndpoint or mapping")
        if isinstance(self.route, Mapping):
            object.__setattr__(self, "route", SLDRoute.from_dict(self.route))
        elif not isinstance(self.route, SLDRoute):
            raise TypeError("route must be an SLDRoute or mapping")
        for name, contract, parser in (
            ("source_reference", SLDEndpointReference, SLDEndpointReference.from_dict),
            ("target_reference", SLDEndpointReference, SLDEndpointReference.from_dict),
            ("intent", SLDConnectionIntent, SLDConnectionIntent.from_dict),
            ("core_binding", SLDCoreConnectionBinding, SLDCoreConnectionBinding.from_dict),
        ):
            value = getattr(self, name)
            if isinstance(value, Mapping):
                setattr(self, name, parser(value))
            elif value is not None and not isinstance(value, contract):
                raise TypeError(f"{name} has an invalid contract type")
        for name in ("source_reference", "target_reference"):
            reference = getattr(self, name)
            node_field = name.replace("_reference", "_node_id")
            if reference is not None and reference.node_id != getattr(self, node_field):
                raise ValueError(f"{name}.node_id must match {node_field}")
        if self.core_binding is None:
            if self.intent is not None and self.intent.state == "bound":
                raise ValueError("bound SLD connection intent requires an explicit Core connection binding")
        else:
            if self.intent is None or self.intent.state != "bound":
                raise ValueError("Core-bound SLD connections require an explicit bound intent")
            if self.source_reference is None or self.target_reference is None:
                raise ValueError("Core-bound SLD connections require both typed endpoint references")
            if self.source_reference != self.core_binding.source_endpoint:
                raise ValueError("source_reference must match the Core connection binding source endpoint")
            if self.target_reference != self.core_binding.target_endpoint:
                raise ValueError("target_reference must match the Core connection binding target endpoint")
        self.validate()

    def validate(self) -> None:
        """Validate endpoint identity against the connection's node identity and binding."""
        if self.source_endpoint is not None and self.source_endpoint.node_id != self.source_node_id:
            raise ValueError("source_endpoint.node_id must match source_node_id")
        if self.target_endpoint is not None and self.target_endpoint.node_id != self.target_node_id:
            raise ValueError("target_endpoint.node_id must match target_node_id")
        for name, reference, node_id in (
            ("source_reference", self.source_reference, self.source_node_id),
            ("target_reference", self.target_reference, self.target_node_id),
        ):
            if reference is not None and reference.node_id != node_id:
                raise ValueError(f"{name}.node_id must match its connection endpoint node identity")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "connection_id": self.connection_id,
            "source_node_id": self.source_node_id,
            "target_node_id": self.target_node_id,
            "source_endpoint": None if self.source_endpoint is None else self.source_endpoint.to_dict(),
            "target_endpoint": None if self.target_endpoint is None else self.target_endpoint.to_dict(),
            "route": self.route.to_dict(),
            "properties": dict(self.properties),
            "layer_id": self.layer_id,
        }

    def to_v5_dict(self) -> Dict[str, Any]:
        """Serialize typed intent/binding while preserving the sole route owner."""
        intent = self.intent
        if intent is None:
            if self.core_binding is not None:
                raise ValueError("Core-bound v5 SLD connections require an explicit bound intent")
            intent = SLDConnectionIntent(
                kind="legacy_or_unclassified_connection",
                state="incomplete",
                provenance={
                    "source": "in_memory_v4_connection",
                    "legacy_source_endpoint": None if self.source_endpoint is None else self.source_endpoint.to_dict(),
                    "legacy_target_endpoint": None if self.target_endpoint is None else self.target_endpoint.to_dict(),
                },
                validation={
                    "status": "unresolved",
                    "reason": "Explicit engineering reconciliation is required before Core promotion.",
                },
            )
        else:
            # v5 has one typed endpoint-reference representation. Preserve any
            # still-populated v4 endpoint payload as provenance even when an
            # explicit intent already exists; otherwise serialization would
            # silently discard endpoint evidence merely because intent was set.
            provenance = dict(intent.provenance)
            if self.source_endpoint is not None:
                provenance.setdefault("legacy_source_endpoint", self.source_endpoint.to_dict())
            if self.target_endpoint is not None:
                provenance.setdefault("legacy_target_endpoint", self.target_endpoint.to_dict())
            if provenance != dict(intent.provenance):
                intent = SLDConnectionIntent(
                    kind=intent.kind,
                    state=intent.state,
                    provenance=provenance,
                    validation=intent.validation,
                )
        if intent.state == "bound" and self.core_binding is None:
            raise ValueError("bound v5 SLD connections require an explicit Core connection binding")
        return {
            "connection_id": self.connection_id,
            "source_node_id": self.source_node_id,
            "target_node_id": self.target_node_id,
            "source_reference": None if self.source_reference is None else self.source_reference.to_dict(),
            "target_reference": None if self.target_reference is None else self.target_reference.to_dict(),
            "intent": intent.to_dict(),
            "core_binding": None if self.core_binding is None else self.core_binding.to_dict(),
            "route": self.route.to_dict(),
            "properties": dict(self.properties),
            "layer_id": self.layer_id,
        }

    @classmethod
    def from_v5_dict(cls, data: Mapping[str, Any]) -> "SLDConnection":
        """Deserialize a typed v5 connection; route geometry has one owner."""
        if not isinstance(data, Mapping):
            raise TypeError("SLD v5 connection payload must be a mapping")
        allowed = {
            "connection_id", "source_node_id", "target_node_id", "source_reference",
            "target_reference", "intent", "core_binding", "route", "properties", "layer_id",
        }
        if set(data) != allowed:
            raise ValueError("Invalid SLD v5 connection fields")
        if not isinstance(data["intent"], Mapping):
            raise ValueError("v5 SLD connections require an explicit connection intent mapping")
        if data["intent"].get("state") == "bound" and data["core_binding"] is None:
            raise ValueError("bound v5 SLD connections require a Core binding")
        return cls(
            connection_id=data["connection_id"],
            source_node_id=data["source_node_id"],
            target_node_id=data["target_node_id"],
            source_endpoint=None,
            target_endpoint=None,
            route=SLDRoute.from_dict(data["route"]),
            properties=dict(data["properties"]),
            layer_id=data["layer_id"],
            source_reference=data["source_reference"],
            target_reference=data["target_reference"],
            intent=data["intent"],
            core_binding=data["core_binding"],
        )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "SLDConnection":
        if not isinstance(data, Mapping):
            raise TypeError("SLD connection payload must be a mapping.")
        allowed = {"connection_id", "source_node_id", "target_node_id", "source_endpoint", "target_endpoint", "route", "properties", "layer_id"}
        unknown = sorted(set(data) - allowed)
        if unknown:
            raise ValueError("Unknown canonical SLD connection fields: " + ", ".join(unknown))
        missing = sorted(allowed - set(data))
        if missing:
            raise ValueError("Missing canonical SLD connection fields: " + ", ".join(missing))
        return cls(
            connection_id=str(data["connection_id"]),
            source_node_id=str(data["source_node_id"]),
            target_node_id=str(data["target_node_id"]),
            source_endpoint=(None if data.get("source_endpoint") is None else SLDEndpoint.from_dict(data["source_endpoint"])),
            target_endpoint=(None if data.get("target_endpoint") is None else SLDEndpoint.from_dict(data["target_endpoint"])),
            route=SLDRoute.from_dict(data.get("route")),
            properties=dict(data.get("properties", {})),
            layer_id=data["layer_id"],
        )


# ============================================================
# SLD Model
# ============================================================


class SLDModel:
    """
    Structural document model for an SLD.

    The model owns UI/document structure only.

    It does not:
        - perform electrical calculations;
        - own the authoritative Core network;
        - create Qt graphics objects;
        - render;
        - process input events;
        - execute tools;
        - perform solver operations.
    """

    def __init__(self) -> None:
        self._nodes: Dict[str, SLDNode] = {}
        self._connections: Dict[str, SLDConnection] = {}

    # --------------------------------------------------------
    # Nodes
    # --------------------------------------------------------

    @property
    def nodes(self) -> Tuple[SLDNode, ...]:
        """Return an immutable snapshot of all nodes."""
        return tuple(self._nodes.values())

    @property
    def node_count(self) -> int:
        """Return the number of SLD nodes."""
        return len(self._nodes)

    def add_node(self, node: SLDNode) -> SLDNode:
        """Add a node to the model."""
        if not isinstance(node, SLDNode):
            raise TypeError("node must be an SLDNode")

        if node.node_id in self._nodes:
            raise ValueError(
                f"node already exists: {node.node_id!r}"
            )

        self._nodes[node.node_id] = node
        return node

    def create_node(
        self,
        node_id: str,
        equipment_id: Optional[str] = None,
        x: float = 0.0,
        y: float = 0.0,
        properties: Optional[Mapping[str, Any]] = None,
        presentation: SymbolBase | Mapping[str, Any] | None = None,
        layer_id: str = "default",
        authoring: SLDEquipmentAuthoring | Mapping[str, Any] | None = None,
        core_binding: SLDCoreEquipmentBinding | Mapping[str, Any] | None = None,
    ) -> SLDNode:
        """Create and add an SLD node, preserving typed authoring and Core identity."""
        node = SLDNode(
            node_id=node_id,
            equipment_id=equipment_id,
            x=x,
            y=y,
            presentation=presentation,
            properties=dict(properties or {}),
            layer_id=layer_id,
            authoring=authoring,
            core_binding=core_binding,
        )
        return self.add_node(node)

    def get_node(self, node_id: str) -> SLDNode:
        """Return a node or raise KeyError."""
        try:
            return self._nodes[node_id]
        except KeyError:
            raise KeyError(f"unknown node: {node_id!r}") from None

    def get_node_optional(self, node_id: str) -> Optional[SLDNode]:
        """Return a node or None."""
        return self._nodes.get(node_id)

    def has_node(self, node_id: str) -> bool:
        """Return whether a node exists."""
        return node_id in self._nodes

    def get_node_by_equipment_id_optional(self, equipment_id: str) -> Optional[SLDNode]:
        """Return the projection node for an equipment identity, if present."""
        if not isinstance(equipment_id, str) or not equipment_id:
            raise ValueError("equipment_id must be a non-empty string")
        for node in self._nodes.values():
            if node.equipment_id == equipment_id:
                return node
        return None

    def remove_node(
        self,
        node_id: str,
        *,
        preserve_connection_ids: Tuple[str, ...] = (),
    ) -> SLDNode:
        """Remove a node and cascade-delete attached connections unless preserved.

        Preserved connections are used only for ownership-aware orphan
        reconciliation. They remain authored presentation artifacts with
        cleared semantic endpoints and an explicit ORPHANED lifecycle.
        """
        node = self.get_node(node_id)
        preserved = {str(connection_id) for connection_id in preserve_connection_ids}
        connection_ids = [
            connection_id
            for connection_id, connection in self._connections.items()
            if (
                connection.source_node_id == node_id
                or connection.target_node_id == node_id
            )
        ]

        unknown_preserved = preserved.difference(connection_ids)
        if unknown_preserved:
            raise ValueError(
                "Cannot preserve connections that are not attached to the removed node: "
                + ", ".join(sorted(unknown_preserved))
            )
        for connection_id in preserved:
            connection = self._connections[connection_id]
            if (
                str(connection.properties.get("lifecycle_state", "BOUND")).strip().upper() != "ORPHANED"
                or connection.source_endpoint is not None
                or connection.target_endpoint is not None
            ):
                raise ValueError(
                    f"Cannot preserve SLD connection {connection_id!r} without an explicit, detached ORPHANED lifecycle."
                )

        for connection_id in connection_ids:
            if connection_id not in preserved:
                del self._connections[connection_id]

        del self._nodes[node_id]
        return node

    # --------------------------------------------------------
    # Connections
    # --------------------------------------------------------

    @property
    def connections(self) -> Tuple[SLDConnection, ...]:
        """Return an immutable snapshot of all connections."""
        return tuple(self._connections.values())

    @property
    def connection_count(self) -> int:
        """Return the number of SLD connections."""
        return len(self._connections)

    def add_connection(
        self,
        connection: SLDConnection,
    ) -> SLDConnection:
        """Add a complete SLD connection state to the model."""
        if not isinstance(connection, SLDConnection):
            raise TypeError("connection must be an SLDConnection")

        if connection.connection_id in self._connections:
            raise ValueError(
                f"connection already exists: "
                f"{connection.connection_id!r}"
            )

        orphaned = (
            str(connection.properties.get("lifecycle_state", "BOUND")).upper() == "ORPHANED"
            and connection.source_endpoint is None
            and connection.target_endpoint is None
        )
        if connection.source_node_id not in self._nodes and not orphaned:
            raise ValueError(
                f"unknown source node: "
                f"{connection.source_node_id!r}"
            )

        if connection.target_node_id not in self._nodes and not orphaned:
            raise ValueError(
                f"unknown target node: "
                f"{connection.target_node_id!r}"
            )

        # Only explicitly orphaned, semantically detached presentation may
        # retain historical source/target node IDs after a Core deletion.
        # BOUND connections remain structurally strict.
        connection.validate()
        self._connections[connection.connection_id] = connection
        return connection

    def create_connection(
        self,
        connection_id: str,
        source_node_id: str,
        target_node_id: str,
        source_endpoint: SLDEndpoint | Mapping[str, Any] | None = None,
        target_endpoint: SLDEndpoint | Mapping[str, Any] | None = None,
        route: SLDRoute | Mapping[str, Any] | None = None,
        properties: Optional[Mapping[str, Any]] = None,
        layer_id: str = "default",
        source_reference: SLDEndpointReference | Mapping[str, Any] | None = None,
        target_reference: SLDEndpointReference | Mapping[str, Any] | None = None,
        intent: SLDConnectionIntent | Mapping[str, Any] | None = None,
        core_binding: SLDCoreConnectionBinding | Mapping[str, Any] | None = None,
    ) -> SLDConnection:
        """Create and add a connection while preserving typed endpoint and intent contracts."""
        connection = SLDConnection(
            connection_id=connection_id,
            source_node_id=source_node_id,
            target_node_id=target_node_id,
            source_endpoint=source_endpoint,
            target_endpoint=target_endpoint,
            route=SLDRoute.from_dict(route) if isinstance(route, Mapping) else (route or SLDRoute()),
            properties=dict(properties or {}),
            layer_id=layer_id,
            source_reference=source_reference,
            target_reference=target_reference,
            intent=intent,
            core_binding=core_binding,
        )
        return self.add_connection(connection)

    def get_connection(
        self,
        connection_id: str,
    ) -> SLDConnection:
        """Return a connection or raise KeyError."""
        try:
            return self._connections[connection_id]
        except KeyError:
            raise KeyError(
                f"unknown connection: {connection_id!r}"
            ) from None

    def get_connection_optional(
        self,
        connection_id: str,
    ) -> Optional[SLDConnection]:
        """Return a connection or None."""
        return self._connections.get(connection_id)

    def has_connection(self, connection_id: str) -> bool:
        """Return whether a connection exists."""
        return connection_id in self._connections

    def remove_connection(
        self,
        connection_id: str,
    ) -> SLDConnection:
        """Remove a connection."""
        connection = self.get_connection(connection_id)
        del self._connections[connection_id]
        return connection

    # --------------------------------------------------------
    # Model lifecycle
    # --------------------------------------------------------

    def clear(self) -> None:
        """Remove all nodes and connections."""
        self._nodes.clear()
        self._connections.clear()

    # --------------------------------------------------------
    # Serialization
    # --------------------------------------------------------

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the complete SLD model."""
        return {
            "nodes": [
                node.to_dict()
                for node in self._nodes.values()
            ],
            "connections": [
                connection.to_dict()
                for connection in self._connections.values()
            ],
        }

    def to_v5_dict(self) -> Dict[str, Any]:
        """Serialize the single canonical v5 node and connection collections."""
        return {
            "nodes": [node.to_v5_dict() for node in self._nodes.values()],
            "connections": [connection.to_v5_dict() for connection in self._connections.values()],
        }

    @classmethod
    def from_v5_dict(cls, data: Mapping[str, Any]) -> "SLDModel":
        """Load typed v5 records into the same canonical node/connection collections."""
        if not isinstance(data, Mapping) or set(data) != {"nodes", "connections"}:
            raise ValueError("SLD v5 model requires exactly nodes and connections")
        if not isinstance(data["nodes"], list) or not isinstance(data["connections"], list):
            raise TypeError("SLD v5 model nodes and connections must be arrays")
        model = cls()
        for node_data in data["nodes"]:
            model.add_node(SLDNode.from_v5_dict(node_data))
        for connection_data in data["connections"]:
            model.add_connection(SLDConnection.from_v5_dict(connection_data))
        return model

    @classmethod
    def from_dict(
        cls,
        data: Mapping[str, Any],
    ) -> "SLDModel":
        """Deserialize a canonical SLD model while preserving insertion order."""
        if not isinstance(data, Mapping):
            raise TypeError("SLD model payload must be a mapping.")
        allowed = {"nodes", "connections"}
        unknown = sorted(set(data) - allowed)
        if unknown:
            raise ValueError("Unknown canonical SLD model fields: " + ", ".join(unknown))
        missing = sorted(allowed - set(data))
        if missing:
            raise ValueError("Missing canonical SLD model fields: " + ", ".join(missing))
        if not isinstance(data["nodes"], list) or not isinstance(data["connections"], list):
            raise TypeError("SLD model nodes and connections must be arrays.")
        model = cls()

        for node_data in data["nodes"]:
            model.add_node(
                SLDNode.from_dict(node_data)
            )

        for connection_data in data["connections"]:
            model.add_connection(
                SLDConnection.from_dict(connection_data)
            )

        return model

    # --------------------------------------------------------
    # Diagnostics
    # --------------------------------------------------------

    def get_state(self) -> Dict[str, Any]:
        """Return a diagnostic snapshot."""
        return {
            "node_count": self.node_count,
            "connection_count": self.connection_count,
            "node_ids": tuple(self._nodes.keys()),
            "connection_ids": tuple(self._connections.keys()),
        }

    def __repr__(self) -> str:
        return (
            f"SLDModel("
            f"nodes={self.node_count}, "
            f"connections={self.connection_count})"
        )
#     SLD is a first-class GridForge V2 UI capability. This file
#     defines the document-level visual structure represented by
#     the SLD without introducing Qt, rendering, or electrical
#     calculation responsibilities.
#
# Responsibilities:
#     - represent SLD nodes/equipment references;
#     - represent SLD connections;
#     - maintain stable UI identifiers;
#     - maintain logical positions;
#     - maintain UI/document properties;
#     - provide serialization boundaries.
#
# Does NOT:
#     - perform electrical calculations;
#     - execute power-flow/short-circuit/other analysis;
#     - create Qt graphics objects;
#     - render symbols;
#     - process mouse/keyboard events;
#     - replace the Core electrical network model.
#
# Relationship:
#
#     SLDDocument
#          |
#          v
#      SLDModel
#       /    \
#      v      v
#    Nodes  Connections
#       |
#       v
#    Canvas / Items / Renderers
#
# Important Boundary:
#     The SLD model is a UI/document representation. The Core
#     remains authoritative for electrical-engine data and
#     calculations. Synchronization will be introduced through
#     the appropriate controller/adapter layer.
#
# ============================================================
