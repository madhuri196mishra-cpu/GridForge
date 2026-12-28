# ============================================================
# File: core/network/electrical_boundary.py
# GridForge V2
# Author: Subhendu Mishra
# ============================================================

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType
from typing import Any

from core.model import Branch, Breaker, Cable, CurrentTransformer, Disconnector, Fuse, Line, Switch, Transformer
from core.model.endpoint_reference import EndpointReference, EndpointReferenceKind


class ElectricalBoundaryType(str, Enum):
    BUS_TERMINATION = "BUS_TERMINATION"
    SWITCHING_BOUNDARY = "SWITCHING_BOUNDARY"
    BRANCH_BOUNDARY = "BRANCH_BOUNDARY"


class EndpointCompatibilityError(ValueError):
    """Raised when endpoint identity or Simple Wire compatibility is invalid."""


@dataclass(frozen=True, slots=True)
class ElectricalBoundary:
    equipment_id: str
    terminal_role: str
    boundary_type: ElectricalBoundaryType
    attached_bus_id: str | None
    opposite_terminal: EndpointReference | None
    conductive: bool


class EndpointCompatibility:
    """Canonical Core endpoint compatibility and resolution contract."""

    _DOMAIN_ROLES = {
        # EquipmentType values follow each model's canonical TYPE, so CT
        # and PT resolve as "ct" and "pt" (not their Python class names).
        "ct": {"P1": "primary", "P2": "primary", "S1": "secondary", "S2": "secondary"},
        "current_transformer": {"P1": "primary", "P2": "primary", "S1": "secondary", "S2": "secondary"},
        "pt": {"primary_a": "primary", "primary_b": "primary", "secondary_a": "secondary", "secondary_b": "secondary"},
        "potential_transformer": {"primary_a": "primary", "primary_b": "primary", "secondary_a": "secondary", "secondary_b": "secondary"},
        "cvt": {"H1": "primary", "H2": "primary", "X1": "secondary", "X2": "secondary"},
        # Line/Cable power terminals share the primary power-conductor domain
        # with CT/PT/CVT primary terminals. Without these explicit roles, a
        # shunt instrument lead to a Line/Cable terminal is rejected as
        # primary-vs-generic even though Bus endpoints correctly bypass this
        # terminal-domain comparison.
        "line": {"FROM": "primary", "TO": "primary"},
        "cable": {"FROM": "primary", "TO": "primary"},
        # Series power-path equipment uses the same primary conductor domain.
        # This permits direct Line/Cable ↔ Transformer/Switchgear connections
        # while retaining explicit rejection of measurement-secondary roles.
        "transformer": {"FROM": "primary", "TO": "primary"},
        "breaker": {"from": "primary", "to": "primary"},
        "switch": {"from": "primary", "to": "primary"},
        "disconnector": {"from": "primary", "to": "primary"},
        "fuse": {"from": "primary", "to": "primary"},
        # Single-terminal power equipment connects to a primary power path.
        # Bus attachment remains a shared topology vertex; direct terminal
        # wiring between these families must use the same primary domain.
        "grid": {"terminal": "primary"},
        "generator": {"terminal": "primary"},
        "load": {"terminal": "primary"},
        "shunt": {"terminal": "primary"},
        "capacitor": {"terminal": "primary"},
        "reactor": {"terminal": "primary"},
        "solar": {"terminal": "primary"},
        "battery": {"terminal": "primary"},
        "motor": {"terminal": "primary"},
        "synchronous_machine": {"terminal": "primary"},
        # RTD and thermocouple terminals belong to instrumentation signal
        # circuits, not the ordinary power Simple Wire topology. Their
        # dedicated Signal/Measurement wiring contract is separate.
        "rtd": {"A": "signal", "B": "signal", "B1": "signal", "B2": "signal", "A1": "signal", "A2": "signal"},
        "thermocouple": {"POSITIVE": "signal", "NEGATIVE": "signal"},
        # Retain the descriptive legacy key for callers that still use it.
        "capacitive_voltage_transformer": {"H1": "primary", "H2": "primary", "X1": "secondary", "X2": "secondary"},
    }

    @classmethod
    def validate_pair(cls, first: EndpointReference, second: EndpointReference, network: Any | None = None) -> None:
        if not isinstance(first, EndpointReference) or not isinstance(second, EndpointReference):
            raise EndpointCompatibilityError("Simple Wire endpoints must be EndpointReference values.")
        if first == second:
            raise EndpointCompatibilityError("A Simple Wire cannot connect an endpoint to itself.")
        if network is not None:
            cls.validate_reference(first, network)
            cls.validate_reference(second, network)

        # Measurement secondary circuits are not ordinary power-network wire
        # endpoints. Enforce this before the Bus fast path so a CT/PT/CVT
        # secondary cannot be wired directly to a Bus either.
        for reference in (first, second):
            if reference.is_terminal:
                domain = cls.domain(reference)
                if domain == "secondary":
                    raise EndpointCompatibilityError(
                        "Measurement-secondary terminals cannot be connected by an ordinary Simple Wire."
                    )
                if domain != "primary":
                    raise EndpointCompatibilityError(
                        "Instrumentation signal terminals require the dedicated Signal/Measurement wiring contract; "
                        "ordinary Simple Wire accepts only primary power terminals."
                    )

        if first.is_bus or second.is_bus:
            return
        if first.equipment_type == second.equipment_type and first.object_id == second.object_id:
            raise EndpointCompatibilityError("A Simple Wire cannot connect two terminals on the same equipment.")
        if cls.domain(first) != cls.domain(second):
            raise EndpointCompatibilityError("Terminal compatibility violation: endpoints belong to different electrical domains.")

    @classmethod
    def validate_topology_pair(cls, first: Any, second: Any, network: Any | None = None) -> None:
        """Validate electrical domains for any supported topology endpoint pair.

        Bus attachments and Junctions are shared topology vertices, but they
        must not provide a bypass around the measurement-secondary isolation
        rule. Terminal-to-terminal pairs retain the stricter domain matching
        enforced by validate_pair.
        """
        from core.network.topology_endpoint_reference import TopologyEndpointReference

        if not isinstance(first, TopologyEndpointReference) or not isinstance(second, TopologyEndpointReference):
            raise EndpointCompatibilityError(
                "Simple Wire endpoints must be canonical topology endpoint references."
            )
        if first == second:
            raise EndpointCompatibilityError("A Simple Wire cannot connect a topology endpoint to itself.")

        terminal_references: list[EndpointReference] = []
        bus_references: list[EndpointReference] = []
        for endpoint in (first, second):
            if endpoint.is_terminal:
                reference = endpoint.terminal_reference
                terminal_references.append(reference)
                if network is not None:
                    cls.validate_reference(reference, network)
                domain = cls.domain(reference)
                if domain == "secondary":
                    raise EndpointCompatibilityError(
                        "Measurement-secondary terminals cannot be connected by an ordinary Simple Wire."
                    )
                if domain != "primary":
                    raise EndpointCompatibilityError(
                        "Instrumentation signal terminals require the dedicated Signal/Measurement wiring contract; "
                        "ordinary Simple Wire accepts only primary power terminals."
                    )
            elif endpoint.is_bus:
                reference = endpoint.bus_reference
                bus_references.append(reference)
                if network is not None:
                    cls.validate_reference(reference, network)
            elif not endpoint.is_junction:
                raise EndpointCompatibilityError("Unsupported topology endpoint kind.")

        if len(terminal_references) == 2:
            cls.validate_pair(terminal_references[0], terminal_references[1], network)
        elif len(terminal_references) == 1 and len(bus_references) == 1:
            cls.validate_pair(terminal_references[0], bus_references[0], network)

    @classmethod
    def validate_reference(cls, reference: EndpointReference, network: Any) -> None:
        if not isinstance(reference, EndpointReference):
            raise EndpointCompatibilityError("Endpoint must be an EndpointReference.")
        if reference.is_bus:
            from core.model.bus import Bus
            try:
                bus = network.get_by_identity(reference.object_id)
            except KeyError as exc:
                raise EndpointCompatibilityError(f"Bus '{reference.object_id}' is not registered.") from exc
            if not isinstance(bus, Bus):
                raise EndpointCompatibilityError(f"Endpoint '{reference.object_id}' is not a registered Bus.")
            return
        if reference.equipment_type is None or not reference.terminal_role:
            raise EndpointCompatibilityError("Terminal endpoint requires equipment type and terminal role.")
        try:
            equipment = network.get_by_identity(reference.object_id)
        except KeyError as exc:
            raise EndpointCompatibilityError(f"Terminal equipment '{reference.object_id}' is not registered.") from exc
        expected = reference.equipment_type.value.strip().lower()
        actual = str(getattr(equipment, "element_type", "")).strip().lower()
        if actual == "electrical_object":
            actual = type(equipment).__name__.strip().lower()
        if actual != expected:
            raise EndpointCompatibilityError(f"Endpoint '{reference.object_id}' declares '{expected}' but resolves to '{actual}'.")
        matches = [t for t in getattr(equipment, "terminals", ()) if t.owner is equipment and t.role == reference.terminal_role]
        if len(matches) != 1:
            raise EndpointCompatibilityError(f"Endpoint {reference} must resolve to exactly one owned terminal.")

    @classmethod
    def domain(cls, reference: EndpointReference) -> str:
        if reference.equipment_type is None:
            return "generic"
        return cls._DOMAIN_ROLES.get(reference.equipment_type.value, {}).get(reference.terminal_role or "", "generic")

    @classmethod
    def connection_matrix(cls):
        """Return the immutable Core Simple Wire and grounding boundary matrix.

        This is a read-only projection of the same terminal-role policy used by
        validate_pair() and validate_topology_pair(); it is not a second
        connectivity authority and does not include Application insertion UI.
        """
        terminal_domains = MappingProxyType({
            equipment_type: MappingProxyType(dict(roles))
            for equipment_type, roles in cls._DOMAIN_ROLES.items()
        })
        simple_wire = MappingProxyType({
            "bus_attachment_to_bus_attachment": "ALLOW_DISTINCT_ENDPOINTS",
            "bus_attachment_to_primary_terminal": "ALLOW",
            "primary_terminal_to_primary_terminal": "ALLOW_DISTINCT_EQUIPMENT",
            "measurement_secondary_terminal": "REJECT",
            "instrumentation_signal_terminal": "DEDICATED_SIGNAL_MEASUREMENT_ONLY",
            "same_equipment_terminal_pair": "REJECT",
            "unknown_terminal_domain": "REJECT",
        })
        grounding = MappingProxyType({
            "connection_kinds": (
                "BOND", "EQUIPMENT_BOND", "SCREEN_BOND",
                "GROUND_ELECTRODE", "EARTH_RETURN",
            ),
            "neutral_to_earth": "EXPLICIT_GROUND_ELECTRODE",
            "earth_node_to_reference": "EXPLICIT_EARTH_RETURN",
            "implicit_equipotential_earth": "REJECT",
            "transformer_winding_cross_connection": "REJECT",
        })
        return MappingProxyType({
            "terminal_domains": terminal_domains,
            "simple_wire": simple_wire,
            "grounding": grounding,
        })


class ElectricalBoundaryResolver:
    """Canonical interpretation of physical attachment and conductive boundaries."""

    def __init__(self, network: Any) -> None:
        if network is None:
            raise ValueError("network is required.")
        self.network = network

    def resolve(self, reference: EndpointReference) -> ElectricalBoundary:
        EndpointCompatibility.validate_reference(reference, self.network)
        if reference.kind is EndpointReferenceKind.BUS:
            return ElectricalBoundary(reference.object_id, "bus", ElectricalBoundaryType.BUS_TERMINATION, reference.object_id, None, True)
        equipment = self.network.get_by_identity(reference.object_id)
        terminal = self._terminal(equipment, reference.terminal_role or "")
        attached_bus_id = self._attached_bus_id(reference, terminal)
        from core.model import Breaker, Switch, Disconnector, Fuse, Branch, Line, Cable, Transformer
        if isinstance(equipment, (Breaker, Switch, Disconnector, Fuse)):
            opposite = self._opposite_reference(equipment, terminal)
            return ElectricalBoundary(equipment.id, terminal.role, ElectricalBoundaryType.SWITCHING_BOUNDARY, attached_bus_id, opposite, conduction_state(equipment))
        if isinstance(equipment, (Branch, Line, Cable, Transformer)):
            return ElectricalBoundary(equipment.id, terminal.role, ElectricalBoundaryType.BRANCH_BOUNDARY, attached_bus_id, None, conduction_state(equipment))
        return ElectricalBoundary(equipment.id, terminal.role, ElectricalBoundaryType.BUS_TERMINATION, attached_bus_id, None, True)

    @staticmethod
    def _terminal(equipment: Any, role: str) -> Any:
        matches = [t for t in getattr(equipment, "terminals", ()) if t.owner is equipment and t.role == role]
        if len(matches) != 1:
            raise EndpointCompatibilityError(f"Equipment '{equipment.id}' terminal role '{role}' is not uniquely registered.")
        return matches[0]

    def _attached_bus_id(self, reference: EndpointReference, terminal: Any) -> str | None:
        from .connectivity import ConnectivityError, ConnectivityResolver
        direct = getattr(terminal, "endpoint", None)
        direct_bus_id: str | None = None
        if direct is not None:
            from core.model.bus import Bus
            if not isinstance(direct, Bus):
                raise EndpointCompatibilityError(
                    f"Terminal '{terminal.role}' on '{terminal.owner.id}' has a non-Bus physical endpoint."
                )
            direct_bus_id = str(direct.id)
        try:
            wire_bus_id = ConnectivityResolver(self.network).bus_for_terminal(reference)
        except ConnectivityError as exc:
            raise EndpointCompatibilityError(str(exc)) from exc
        if direct_bus_id is not None and wire_bus_id is not None and direct_bus_id != wire_bus_id:
            raise EndpointCompatibilityError(
                f"Terminal '{terminal.role}' on '{terminal.owner.id}' has contradictory connectivity: "
                f"physical endpoint={direct_bus_id!r}, Simple Wire boundary={wire_bus_id!r}."
            )
        return wire_bus_id or direct_bus_id

    @staticmethod
    def _opposite_reference(equipment: Any, terminal: Any) -> EndpointReference:
        candidates = tuple(t for t in getattr(equipment, "terminals", ()) if t.owner is equipment and t is not terminal)
        if len(candidates) != 1:
            raise EndpointCompatibilityError(f"Equipment '{equipment.id}' does not expose exactly one authoritative opposite terminal.")
        from core.model.endpoint_reference import EquipmentType
        raw_type = str(equipment.element_type).strip().lower()
        if raw_type == "electrical_object":
            raw_type = type(equipment).__name__.strip().lower()
        try:
            equipment_type = EquipmentType(raw_type)
        except ValueError as exc:
            raise EndpointCompatibilityError(f"Unsupported switching equipment type '{equipment.element_type}'.") from exc
        return EndpointReference.terminal(equipment_type=equipment_type, equipment_id=equipment.id, terminal_role=candidates[0].role)


def conduction_state(element: Any) -> bool:
    """Reusable present conduction contract."""
    conducts = getattr(element, "conducts", None)
    if conducts is not None:
        return bool(conducts)
    # A CT primary is a series conductor: its primary terminals belong to
    # the same electrical path while the measurement secondary remains isolated.
    if isinstance(element, CurrentTransformer):
        return bool(getattr(element, "in_service", False))
    if isinstance(element, (Branch, Line, Cable, Transformer)):
        return bool(getattr(element, "in_service", False))
    if isinstance(element, Breaker):
        return bool(getattr(element, "in_service", False)) and bool(getattr(element, "closed", False)) and not bool(getattr(element, "failed", False))
    if isinstance(element, (Switch, Disconnector)):
        return bool(getattr(element, "in_service", False)) and bool(getattr(element, "closed", False))
    if isinstance(element, Fuse):
        return bool(getattr(element, "in_service", False)) and not bool(getattr(element, "blown", False))
    return False


__all__=["ElectricalBoundary","ElectricalBoundaryResolver","ElectricalBoundaryType","EndpointCompatibility","EndpointCompatibilityError","conduction_state"]
