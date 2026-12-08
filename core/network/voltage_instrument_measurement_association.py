# ============================================================
# File: core/network/voltage_instrument_measurement_association.py
# GridForge V2 — PT/CVT Measurement Association
# ============================================================

"""Resolve PT/CVT primary placement and secondary terminal identities.

The resolver reports physical topology only. It does not infer a relay,
protection zone, consumer, or measurement-channel pairing. PT/CVT primary
terminals remain two independent shunt connections; they are never treated
as a conductive bridge between the selected network endpoints.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TypeAlias

from core.model import CVT, PT, EndpointReference, EquipmentType
from .connectivity import ConnectivityError, ConnectivityResolver
from .network import Network
from .topology_endpoint_reference import TopologyEndpointReference


VoltageInstrument: TypeAlias = PT | CVT


@dataclass(frozen=True, slots=True)
class VoltageInstrumentMeasurementAssociation:
    """Immutable, canonical PT/CVT primary placement and secondary pair."""

    instrument_id: str
    instrument_type: str
    primary_a_terminal_reference: EndpointReference
    primary_a_component: tuple[TopologyEndpointReference, ...]
    primary_a_network_endpoint: TopologyEndpointReference
    primary_a_conductor_role: str
    primary_b_terminal_reference: EndpointReference
    primary_b_component: tuple[TopologyEndpointReference, ...]
    primary_b_network_endpoint: TopologyEndpointReference
    primary_b_conductor_role: str
    primary_connection_arrangement: str
    secondary_a_terminal_reference: EndpointReference
    secondary_b_terminal_reference: EndpointReference
    in_service: bool
    topology_revision: int

    def __post_init__(self) -> None:
        if not isinstance(self.instrument_id, str) or not self.instrument_id.strip():
            raise ValueError("instrument_id must be a non-empty string.")
        object.__setattr__(self, "instrument_id", self.instrument_id.strip())
        normalized_type = str(self.instrument_type).strip().upper()
        if normalized_type not in {"PT", "CVT"}:
            raise ValueError("instrument_type must be PT or CVT.")
        object.__setattr__(self, "instrument_type", normalized_type)

        roles = (
            ("primary_a_terminal_reference", "primary_a" if normalized_type == "PT" else "H1"),
            ("primary_b_terminal_reference", "primary_b" if normalized_type == "PT" else "H2"),
            ("secondary_a_terminal_reference", "secondary_a" if normalized_type == "PT" else "X1"),
            ("secondary_b_terminal_reference", "secondary_b" if normalized_type == "PT" else "X2"),
        )
        expected_type = EquipmentType.PT if normalized_type == "PT" else EquipmentType.CVT
        for field, role in roles:
            reference = getattr(self, field)
            if (not isinstance(reference, EndpointReference) or not reference.is_terminal
                    or reference.equipment_type is not expected_type
                    or reference.equipment_id != self.instrument_id
                    or reference.terminal_role != role):
                raise ValueError(f"{field} must identify {normalized_type} {self.instrument_id!r} terminal {role}.")

        for name in ("primary_a_component", "primary_b_component"):
            component = tuple(getattr(self, name))
            if not component or any(not isinstance(item, TopologyEndpointReference) for item in component):
                raise TypeError(f"{name} must contain canonical topology endpoint references.")
            object.__setattr__(self, name, component)

        primary_a = set(self.primary_a_component)
        primary_b = set(self.primary_b_component)
        if primary_a & primary_b:
            raise ValueError("PT/CVT primary terminals must resolve to distinct shunt-side topology components.")
        if TopologyEndpointReference.from_terminal(self.primary_a_terminal_reference) not in primary_a:
            raise ValueError("Primary-A topology component must contain its canonical instrument terminal.")
        if TopologyEndpointReference.from_terminal(self.primary_b_terminal_reference) not in primary_b:
            raise ValueError("Primary-B topology component must contain its canonical instrument terminal.")
        if any(item.is_junction for item in self.primary_a_component + self.primary_b_component):
            raise ValueError("PT/CVT primary lead components must not traverse a Junction.")
        for field, component, role in (
            ("primary_a_network_endpoint", primary_a, self.primary_a_conductor_role),
            ("primary_b_network_endpoint", primary_b, self.primary_b_conductor_role),
        ):
            endpoint = getattr(self, field)
            if not isinstance(endpoint, TopologyEndpointReference) or endpoint not in component or endpoint.is_junction:
                raise ValueError(f"{field} must identify a non-Junction endpoint in its primary component.")
            normalized_role = str(role).strip().upper()
            if normalized_role not in {"A", "B", "C", "N"}:
                raise ValueError(f"{field} requires an explicit phase/neutral conductor role.")
            object.__setattr__(self, "primary_a_conductor_role" if field.startswith("primary_a") else "primary_b_conductor_role", normalized_role)
        role_a = self.primary_a_conductor_role
        role_b = self.primary_b_conductor_role
        expected_arrangement = "PHASE_TO_NEUTRAL" if "N" in {role_a, role_b} else "PHASE_TO_PHASE"
        if role_a == role_b or (role_a == "N" and role_b == "N"):
            raise ValueError("PT/CVT primary conductor roles must be distinct.")
        if str(self.primary_connection_arrangement).strip().upper() != expected_arrangement:
            raise ValueError("PT/CVT primary arrangement does not match its explicit conductor roles.")
        object.__setattr__(self, "primary_connection_arrangement", expected_arrangement)
        if not isinstance(self.in_service, bool):
            raise TypeError("in_service must be a boolean.")
        if (isinstance(self.topology_revision, bool) or not isinstance(self.topology_revision, int)
                or self.topology_revision < 0):
            raise ValueError("topology_revision must be a non-negative integer.")


class VoltageInstrumentMeasurementAssociationResolver:
    """Resolve registered PT/CVT shunt placement against committed Core connectivity."""

    def __init__(self, network: Network) -> None:
        if not isinstance(network, Network):
            raise TypeError("network must be a Core Network.")
        self._network = network
        self._connectivity = ConnectivityResolver(network)

    def resolve(self, instrument: VoltageInstrument | str) -> VoltageInstrumentMeasurementAssociation:
        """Resolve one canonical PT/CVT and its two independent primary components."""
        if isinstance(instrument, str):
            if not instrument.strip():
                raise ValueError("instrument_id must be a non-empty string.")
            try:
                instrument = self._network.get_by_identity(instrument.strip())
            except KeyError as exc:
                raise ValueError(f"PT/CVT {instrument!r} is not registered in the Network.") from exc
        if not isinstance(instrument, (PT, CVT)):
            raise TypeError("instrument must be a PT, CVT or registered PT/CVT identity.")
        try:
            registered = self._network.get_by_identity(instrument.id)
        except KeyError as exc:
            raise ValueError(f"{instrument.element_type} {instrument.id!r} is not registered in the Network.") from exc
        if registered is not instrument:
            raise ValueError(f"{instrument.element_type} {instrument.id!r} is not the canonical Network object.")

        if isinstance(instrument, PT):
            instrument_type = "PT"
            primary_roles = ("primary_a", "primary_b")
            secondary_roles = ("secondary_a", "secondary_b")
            equipment_type = EquipmentType.PT
        else:
            instrument_type = "CVT"
            primary_roles = ("H1", "H2")
            secondary_roles = ("X1", "X2")
            equipment_type = EquipmentType.CVT

        references = tuple(
            self._terminal_reference(instrument, role, equipment_type)
            for role in (*primary_roles, *secondary_roles)
        )
        primary_a_component = self._resolve_primary_component(instrument, references[0])
        primary_b_component = self._resolve_primary_component(instrument, references[1])
        primary_a_endpoint, primary_a_role = self._resolve_primary_network_endpoint(instrument, references[0])
        primary_b_endpoint, primary_b_role = self._resolve_primary_network_endpoint(instrument, references[1])
        if primary_a_role == primary_b_role:
            raise ValueError(f"{instrument_type} {instrument.id!r} primary leads resolve to the same conductor role.")
        if "N" in {primary_a_role, primary_b_role}:
            if "N" not in {primary_a_role, primary_b_role} or not ({primary_a_role, primary_b_role} & {"A", "B", "C"}):
                raise ValueError(f"{instrument_type} {instrument.id!r} requires exactly one phase and one neutral.")
            arrangement = "PHASE_TO_NEUTRAL"
        else:
            if primary_a_role not in {"A", "B", "C"} or primary_b_role not in {"A", "B", "C"}:
                raise ValueError(f"{instrument_type} {instrument.id!r} phase-to-phase association requires two phase conductors.")
            arrangement = "PHASE_TO_PHASE"
        if set(primary_a_component) & set(primary_b_component):
            raise ValueError(
                f"{instrument_type} {instrument.id!r} primary terminals resolve to the same "
                "topology component; the two shunt leads must remain electrically distinct."
            )
        return VoltageInstrumentMeasurementAssociation(
            instrument_id=instrument.id,
            instrument_type=instrument_type,
            primary_a_terminal_reference=references[0],
            primary_a_component=primary_a_component,
            primary_a_network_endpoint=primary_a_endpoint,
            primary_a_conductor_role=primary_a_role,
            primary_b_terminal_reference=references[1],
            primary_b_component=primary_b_component,
            primary_b_network_endpoint=primary_b_endpoint,
            primary_b_conductor_role=primary_b_role,
            primary_connection_arrangement=arrangement,
            secondary_a_terminal_reference=references[2],
            secondary_b_terminal_reference=references[3],
            in_service=bool(instrument.in_service),
            topology_revision=self._network.state.topology_revision,
        )

    def _resolve_primary_component(
        self, instrument: VoltageInstrument, reference: EndpointReference,
    ) -> tuple[TopologyEndpointReference, ...]:
        try:
            component = self._connectivity.topology_component(
                TopologyEndpointReference.from_terminal(reference)
            )
        except (ConnectivityError, KeyError, TypeError, ValueError) as exc:
            raise ValueError(
                f"Could not resolve {instrument.element_type} {instrument.id!r} "
                f"primary terminal {reference.terminal_role}: {exc}"
            ) from exc
        if len(component) < 2:
            raise ValueError(
                f"{instrument.element_type} {instrument.id!r} primary terminal "
                f"{reference.terminal_role} has no committed SimpleWire lead."
            )
        return component

    def _resolve_primary_network_endpoint(
        self, instrument: VoltageInstrument, terminal_reference: EndpointReference,
    ) -> tuple[TopologyEndpointReference, str]:
        """Recover the directly wired network endpoint and its persisted conductor role."""
        terminal_endpoint = TopologyEndpointReference.from_terminal(terminal_reference)
        try:
            incident = self._network.connectivity.connections_for_endpoint(terminal_endpoint)
        except (ConnectivityError, TypeError, ValueError) as exc:
            raise ValueError(f"Cannot inspect {instrument.element_type} primary lead: {exc}") from exc
        if len(incident) != 1:
            raise ValueError(
                f"{instrument.element_type} {instrument.id!r} primary terminal "
                f"{terminal_reference.terminal_role} must have exactly one direct SimpleWire lead; found {len(incident)}."
            )
        connection = incident[0]
        network_endpoint = connection.endpoint_b if connection.endpoint_a == terminal_endpoint else connection.endpoint_a
        if network_endpoint.is_junction:
            raise ValueError("PT/CVT primary lead cannot terminate at an untyped Junction.")
        try:
            phase_graph = self._network.build_phase_domain_conductor_snapshot()
            matches = tuple(
                node for node in phase_graph.nodes
                if node.topology_reference == network_endpoint
                and node.conductor_role in {"A", "B", "C", "N"}
            )
        except (TypeError, ValueError, KeyError) as exc:
            raise ValueError(f"Cannot resolve persisted PT/CVT primary conductor mapping: {exc}") from exc
        if len(matches) != 1:
            raise ValueError(
                f"{instrument.element_type} {instrument.id!r} primary endpoint {network_endpoint!s} "
                f"must map to exactly one phase/neutral conductor node; found {len(matches)}."
            )
        return network_endpoint, matches[0].conductor_role

    @staticmethod
    def _terminal_reference(
        instrument: VoltageInstrument, role: str, equipment_type: EquipmentType,
    ) -> EndpointReference:
        attribute = {
            "primary_a": "primary_a", "primary_b": "primary_b",
            "secondary_a": "secondary_a", "secondary_b": "secondary_b",
            "H1": "h1_terminal", "H2": "h2_terminal",
            "X1": "x1_terminal", "X2": "x2_terminal",
        }[role]
        terminal = getattr(instrument, attribute)
        if terminal.owner is not instrument or terminal.role != role:
            raise ValueError(
                f"{instrument.element_type} {instrument.id!r} has an invalid authoritative {role} terminal."
            )
        return EndpointReference.terminal(
            equipment_type=equipment_type,
            equipment_id=instrument.id,
            terminal_role=role,
        )


__all__ = [
    "VoltageInstrumentMeasurementAssociation",
    "VoltageInstrumentMeasurementAssociationResolver",
]
