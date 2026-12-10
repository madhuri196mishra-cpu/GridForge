"""Application-owned resolution of plugin terminal-current exchanges.

This boundary routes explicitly declared SI terminal-current contributions
onto the activated project's phase-domain conductor graph. It performs no
machine physics, load conversion, phase inference, or network solution.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from types import MappingProxyType
from typing import Mapping, Sequence

from core.application.solver_provider import ElectricalExchange, ElectricalExchangeFrame
from core.network.phase_domain_conductor_network import (
    PhaseDomainConductorNetwork,
    PhaseDomainNodeKind,
)
from core.network.topology_endpoint_reference import TopologyEndpointReference


TERMINAL_CURRENT_INJECTION_CHANNEL = "network.terminal_current_injection.si.v1"


class NetworkExchangeResolutionError(ValueError):
    """Raised when plugin current contributions cannot be bound unambiguously."""


@dataclass(frozen=True, slots=True)
class TerminalCurrentInjection:
    """One plugin-computed physical conductor current, expressed in amperes.

    The plugin must already have computed the current using its own numerical
    method and must identify the exact canonical Core terminal, conductor
    role, and bus phase identity. Positive current is defined as injected into
    the network. Application only validates, routes, and converts to per-unit.
    """

    terminal_reference: TopologyEndpointReference
    conductor_role: str
    phase_identity: str
    current_a: complex
    current_sign_convention: str = "positive_into_network"
    schema_version: int = 1

    def __post_init__(self) -> None:
        if not isinstance(self.terminal_reference, TopologyEndpointReference):
            raise TypeError("terminal_reference must be a TopologyEndpointReference.")
        if not self.terminal_reference.is_terminal:
            raise ValueError("terminal current contributions require a canonical equipment Terminal.")
        if not isinstance(self.conductor_role, str) or not self.conductor_role.strip():
            raise ValueError("conductor_role must be a non-empty physical conductor role.")
        role = self.conductor_role.strip().upper()
        if role not in {"A", "B", "C"}:
            raise ValueError("network current injection currently accepts phase conductors A, B, or C only.")
        object.__setattr__(self, "conductor_role", role)
        if not isinstance(self.phase_identity, str) or not self.phase_identity.strip():
            raise ValueError("phase_identity must be an explicit non-empty bus phase identity.")
        object.__setattr__(self, "phase_identity", self.phase_identity.strip())
        if isinstance(self.current_a, bool) or not isinstance(self.current_a, (int, float, complex)):
            raise TypeError("current_a must be a finite complex numeric value.")
        try:
            current = complex(self.current_a)
        except (TypeError, ValueError, OverflowError) as exc:
            raise TypeError("current_a must be a finite complex numeric value.") from exc
        if not isfinite(current.real) or not isfinite(current.imag):
            raise ValueError("current_a must be finite.")
        object.__setattr__(self, "current_a", current)
        if self.current_sign_convention != "positive_into_network":
            raise ValueError("current_sign_convention must be positive_into_network.")
        if isinstance(self.schema_version, bool) or self.schema_version != 1:
            raise ValueError("Unsupported terminal current injection schema version.")


@dataclass(frozen=True, slots=True)
class TerminalCurrentInjectionBatch:
    """One solver exchange containing all terminal currents from one instance."""

    contributions: tuple[TerminalCurrentInjection, ...]
    schema_version: int = 1

    def __post_init__(self) -> None:
        items = tuple(self.contributions)
        if not items or any(not isinstance(item, TerminalCurrentInjection) for item in items):
            raise ValueError("current injection batch must contain typed terminal contributions.")
        if isinstance(self.schema_version, bool) or self.schema_version != 1:
            raise ValueError("Unsupported terminal current injection batch schema version.")
        identities = tuple(
            (item.terminal_reference, item.conductor_role) for item in items
        )
        if len(identities) != len(set(identities)):
            raise ValueError("current injection batch contains duplicate terminal conductor identities.")
        object.__setattr__(self, "contributions", items)


@dataclass(frozen=True, slots=True)
class ResolvedTerminalCurrentInjection:
    source_instance_id: str
    bus_id: str
    conductor_role: str
    phase_identity: str
    current_a: complex
    current_pu: complex
    terminal_reference: TopologyEndpointReference


@dataclass(frozen=True, slots=True)
class ResolvedNetworkExchange:
    """Immutable phase-resolved network injections for one committed barrier."""

    project_id: str
    activation_generation: int
    topology_revision: int
    epoch: int
    time: float
    current_injections_pu_by_bus_phase: Mapping[tuple[str, str], complex]
    contributions: tuple[ResolvedTerminalCurrentInjection, ...]

    def __post_init__(self) -> None:
        values = {}
        for key, raw in self.current_injections_pu_by_bus_phase.items():
            if not isinstance(key, tuple) or len(key) != 2:
                raise TypeError("resolved injection keys must be (bus_id, phase_identity) tuples.")
            bus_id, phase_id = (str(item).strip() for item in key)
            if not bus_id or not phase_id:
                raise ValueError("resolved injection bus and phase identities must be non-empty.")
            value = complex(raw)
            if not isfinite(value.real) or not isfinite(value.imag):
                raise ValueError("resolved per-unit current must be finite.")
            values[(bus_id, phase_id)] = value
        object.__setattr__(self, "current_injections_pu_by_bus_phase", MappingProxyType(values))
        object.__setattr__(self, "contributions", tuple(self.contributions))


class NetworkExchangeResolver:
    """Resolve only typed terminal-current batches against an exact active graph."""

    @staticmethod
    def resolve(
        frame: ElectricalExchangeFrame,
        conductor_network: PhaseDomainConductorNetwork,
        exchanges: Sequence[ElectricalExchange],
        *,
        phase_identity_by_bus_role: Mapping[tuple[str, str], str],
    ) -> ResolvedNetworkExchange:
        if not isinstance(frame, ElectricalExchangeFrame):
            raise TypeError("frame must be an ElectricalExchangeFrame.")
        if not isinstance(conductor_network, PhaseDomainConductorNetwork):
            raise TypeError("conductor_network must be a PhaseDomainConductorNetwork.")
        if not isinstance(phase_identity_by_bus_role, Mapping):
            raise TypeError("phase_identity_by_bus_role must be an explicit mapping.")

        provenance = frame.channels.get("power_flow_operating_point")
        if not isinstance(provenance, Mapping):
            raise NetworkExchangeResolutionError(
                "exchange frame lacks Power Flow project activation provenance."
            )
        expected = (
            provenance.get("project_id"),
            provenance.get("activation_generation"),
            provenance.get("topology_revision"),
        )
        actual = (
            conductor_network.project_id,
            conductor_network.activation_generation,
            conductor_network.topology_revision,
        )
        if expected != actual or frame.topology_revision != conductor_network.topology_revision:
            raise NetworkExchangeResolutionError(
                "phase-domain conductor graph does not match the exchange frame project activation and topology."
            )

        normalized_phase_map: dict[tuple[str, str], str] = {}
        for raw_key, raw_phase in phase_identity_by_bus_role.items():
            if not isinstance(raw_key, tuple) or len(raw_key) != 2:
                raise TypeError("phase identity keys must be (bus_id, conductor_role) tuples.")
            bus_id = str(raw_key[0]).strip()
            role = str(raw_key[1]).strip().upper()
            phase = str(raw_phase).strip()
            if not bus_id or role not in {"A", "B", "C"} or not phase:
                raise ValueError("phase identity map contains an invalid bus, role, or phase identity.")
            key = (bus_id, role)
            if key in normalized_phase_map:
                raise ValueError("phase identity map contains duplicate normalized keys.")
            normalized_phase_map[key] = phase

        resolved: list[ResolvedTerminalCurrentInjection] = []
        totals: dict[tuple[str, str], complex] = {}
        seen: set[tuple[str, TopologyEndpointReference, str]] = set()
        for exchange in tuple(exchanges):
            if not isinstance(exchange, ElectricalExchange):
                raise TypeError("exchanges must contain ElectricalExchange values.")
            if exchange.channel != TERMINAL_CURRENT_INJECTION_CHANNEL:
                # State telemetry and P/Q demand envelopes are not currents.
                continue
            batch = exchange.payload
            if not isinstance(batch, TerminalCurrentInjectionBatch):
                raise NetworkExchangeResolutionError(
                    f"exchange from {exchange.source_instance_id!r} uses the current-injection channel "
                    "without a TerminalCurrentInjectionBatch payload."
                )
            for item in batch.contributions:
                identity = (exchange.source_instance_id, item.terminal_reference, item.conductor_role)
                if identity in seen:
                    raise NetworkExchangeResolutionError(
                        "duplicate source terminal/conductor current contribution."
                    )
                seen.add(identity)
                try:
                    node = conductor_network.require_unique_topology_node(
                        item.terminal_reference,
                        conductor_role=item.conductor_role,
                    )
                except (KeyError, ValueError) as exc:
                    raise NetworkExchangeResolutionError(
                        f"terminal {item.terminal_reference!s} conductor {item.conductor_role} "
                        "does not resolve to exactly one phase-domain node."
                    ) from exc
                if node.kind is not PhaseDomainNodeKind.EQUIPMENT_TERMINAL or not node.bus_id:
                    raise NetworkExchangeResolutionError(
                        "current injection terminal must have an explicit equipment-terminal Bus attachment."
                    )
                bus_id = node.bus_id
                if bus_id not in frame.current_base_a_by_bus or bus_id not in frame.phase_ids_by_bus:
                    raise NetworkExchangeResolutionError(
                        f"Bus {bus_id!r} has no current base or explicit phase identities in the frame."
                    )
                phase_key = (bus_id, item.conductor_role)
                mapped_phase = normalized_phase_map.get(phase_key)
                if mapped_phase is None or mapped_phase != item.phase_identity:
                    raise NetworkExchangeResolutionError(
                        f"terminal phase identity for Bus {bus_id!r}/{item.conductor_role} "
                        "does not match the explicit Application phase map."
                    )
                if item.phase_identity not in frame.phase_ids_by_bus[bus_id]:
                    raise NetworkExchangeResolutionError(
                        f"phase identity {item.phase_identity!r} is not declared for Bus {bus_id!r}."
                    )
                base_a = frame.current_base_a_by_bus[bus_id]
                current_pu = item.current_a / base_a
                key = (bus_id, item.phase_identity)
                totals[key] = totals.get(key, 0j) + current_pu
                resolved.append(ResolvedTerminalCurrentInjection(
                    source_instance_id=exchange.source_instance_id,
                    bus_id=bus_id,
                    conductor_role=item.conductor_role,
                    phase_identity=item.phase_identity,
                    current_a=item.current_a,
                    current_pu=current_pu,
                    terminal_reference=item.terminal_reference,
                ))

        return ResolvedNetworkExchange(
            project_id=conductor_network.project_id,
            activation_generation=conductor_network.activation_generation,
            topology_revision=conductor_network.topology_revision,
            epoch=frame.epoch,
            time=frame.time,
            current_injections_pu_by_bus_phase=totals,
            contributions=tuple(resolved),
        )


__all__ = [
    "TERMINAL_CURRENT_INJECTION_CHANNEL",
    "NetworkExchangeResolutionError",
    "TerminalCurrentInjection",
    "TerminalCurrentInjectionBatch",
    "ResolvedTerminalCurrentInjection",
    "ResolvedNetworkExchange",
    "NetworkExchangeResolver",
]
