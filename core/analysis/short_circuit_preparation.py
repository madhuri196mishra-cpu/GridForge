"""Detached numerical preparation for Short-Circuit studies."""

from __future__ import annotations

import cmath
import math
from enum import Enum
from typing import Any, Optional

from core.solver.short_circuit.fault_types import FaultType
from core.solver.short_circuit.input import ShortCircuitInput
from core.solver.short_circuit.sequence_snapshot import (
    SequenceBranchSnapshot,
    SequenceNetworkSnapshot,
    SequenceSourceSnapshot,
)
from .sequence_network_preparation import SequenceNetworkPreparation
from core.network.topology_snapshot import TopologySnapshot
from core.model.transformer import Transformer


class ShortCircuitPreparation:
    """Prepare a detached Short-Circuit numerical problem from Core.

    The Network and sequence-network inputs are retained only for the duration
    of ``prepare`` and are released afterwards so the preparation object cannot
    become a long-lived holder of live Core state.
    """

    def __init__(self, network: Any, sequence_network: Optional[Any] = None, *, base_mva: float | None = None) -> None:
        if network is None or not hasattr(network, "buses"):
            raise ValueError("Short Circuit preparation requires a Network with buses.")
        if len(network.buses) == 0:
            raise ValueError("Short Circuit preparation requires at least one bus.")
        self._network = network
        self._sequence_network = sequence_network
        self.base_mva = base_mva
        self._topology_snapshot = None

    @staticmethod
    def _require_complete_physical_conductor_coverage(
        network: Any,
        physical_topology: Any,
    ) -> None:
        """Reject phase-domain studies that silently omit active scalar branches.

        The topology projection intentionally contains only Line/Cable objects
        with an explicit BranchConductorSystem. That is useful for optional
        physical-conductor enrichment of ordinary sequence studies, but it is
        not a complete phase-domain network when any in-service Line/Cable is
        omitted.
        """
        configured_ids = {
            item.equipment_id
            for item in physical_topology.branches
            if item.in_service
        }
        missing_ids = []
        for collection_name in ("lines", "cables"):
            for branch in getattr(network, collection_name, ()):
                if not bool(getattr(branch, "in_service", True)):
                    continue
                equipment_id = getattr(branch, "id", None)
                if not isinstance(equipment_id, str) or not equipment_id.strip():
                    raise ValueError(
                        f"In-service {collection_name[:-1]} has no canonical equipment identity for phase-domain coverage."
                    )
                if equipment_id not in configured_ids:
                    missing_ids.append(equipment_id)
        if missing_ids:
            missing = ", ".join(sorted(set(missing_ids)))
            raise ValueError(
                "Phase-domain preparation requires an explicit physical "
                "conductor system for every in-service Line/Cable branch; "
                f"missing configuration: {missing}."
            )

    def prepare(self, fault_type: FaultType, fault_bus: Any, Zf: complex = 0.0, *, elements: Any | None = None, topology_snapshot: TopologySnapshot | None = None, phase_domain_case: Any | None = None, phase_domain_sources: Any | None = None, phase_domain_faults: Any | None = None) -> ShortCircuitInput:
        network = self._network
        if network is None:
            raise RuntimeError("Short Circuit preparation has already been consumed.")
        if topology_snapshot is None:
            network.rebuild_topology()
            topology_snapshot = network.topology_snapshot
            if topology_snapshot is None:
                raise ValueError("Short Circuit requires a canonical TopologySnapshot.")
        canonical_snapshot = self._validate_topology_snapshot(network, topology_snapshot)
        captured_topology_revision = network.topology_revision
        captured_model_signature = self._capture_network_model_signature(network)
        self._topology_snapshot = canonical_snapshot
        try:
            normalized_type = FaultType.from_value(fault_type)
            bus_ids = tuple(topology_snapshot.bus_ids)
            if not bus_ids:
                raise ValueError("TopologySnapshot must contain at least one Bus for Short Circuit preparation.")
            if len(set(bus_ids)) != len(bus_ids):
                raise ValueError("TopologySnapshot bus IDs must be unique for Short Circuit preparation.")
            bus_index = self._resolve_fault_bus_index(fault_bus, bus_ids)
            if (
                phase_domain_case is not None
                or phase_domain_sources is not None
                or phase_domain_faults is not None
            ):
                from core.analysis.phase_domain_source_preparation import (
                    require_supported_inverter_source_inventory,
                )
                require_supported_inverter_source_inventory(network)
            if phase_domain_sources is not None or phase_domain_faults is not None:
                if phase_domain_case is not None:
                    raise ValueError("Supply either phase_domain_case or explicit phase_domain_sources/faults.")
                sources = tuple(phase_domain_sources or ())
                faults = tuple(phase_domain_faults or ())
                if not faults:
                    raise ValueError("Phase-domain preparation requires explicit fault connections.")
                if self.base_mva is None:
                    raise ValueError("Phase-domain preparation requires an explicit study MVA base.")
                from core.network import build_phase_domain_conductor_network
                from core.network.physical_conductor_topology import build_physical_conductor_topology_snapshot
                from core.analysis.physical_conductor_preparation import prepare_physical_conductor_impedance_snapshot
                from core.analysis.phase_domain_network_preparation import assemble_phase_domain_admittance
                from core.solver.short_circuit.phase_domain_solver import PhaseDomainShortCircuitCase
                graph = network.build_phase_domain_conductor_snapshot()
                if phase_domain_sources is None:
                    from core.analysis.phase_domain_source_preparation import prepare_phase_domain_source_equivalents
                    sources = prepare_phase_domain_source_equivalents(network, graph)
                if not sources:
                    raise ValueError("Phase-domain preparation requires at least one explicit or automatically prepared source equivalent.")
                physical_topology = build_physical_conductor_topology_snapshot(network, topology_snapshot)
                self._require_complete_physical_conductor_coverage(network, physical_topology)
                if not physical_topology.branches:
                    raise ValueError("Phase-domain preparation requires at least one active Line/Cable conductor branch.")
                physical_impedances = prepare_physical_conductor_impedance_snapshot(
                    network, physical_topology, base_mva=self.base_mva
                )
                admittance = assemble_phase_domain_admittance(graph, physical_impedances)
                from core.analysis.transformer_multiport_preparation import prepare_transformer_phase_domain_multiport
                transformer_primitives = tuple(
                    prepare_transformer_phase_domain_multiport(transformer, graph)
                    for transformer in getattr(network, "transformers", ())
                    if getattr(transformer, "in_service", True)
                )
                phase_domain_case = PhaseDomainShortCircuitCase(
                    graph=graph, admittance=admittance, impedances=physical_impedances,
                    sources=sources, faults=faults, base_mva=self.base_mva,
                    transformer_primitives=transformer_primitives,
                )
            if phase_domain_case is not None:
                from core.solver.short_circuit.phase_domain_solver import PhaseDomainShortCircuitCase
                if not isinstance(phase_domain_case, PhaseDomainShortCircuitCase):
                    raise TypeError("phase_domain_case must be a PhaseDomainShortCircuitCase.")
                if self.base_mva is None:
                    raise ValueError("Phase-domain preparation requires an explicit study MVA base.")
                # A caller-supplied typed case may carry valid-looking project
                # revisions while embedding stale graph or impedance data.
                # Rebuild every Network-derived primitive from this captured
                # detached Network and require exact value equality; only
                # source/fault declarations are caller-owned study inputs.
                from core.network import build_phase_domain_conductor_network
                from core.network.physical_conductor_topology import build_physical_conductor_topology_snapshot
                from core.analysis.physical_conductor_preparation import prepare_physical_conductor_impedance_snapshot
                from core.analysis.phase_domain_network_preparation import assemble_phase_domain_admittance
                authoritative_graph = network.build_phase_domain_conductor_snapshot()
                authoritative_topology = build_physical_conductor_topology_snapshot(network, topology_snapshot)
                self._require_complete_physical_conductor_coverage(network, authoritative_topology)
                if not authoritative_topology.branches:
                    raise ValueError("Phase-domain preparation requires at least one active Line/Cable conductor branch.")
                authoritative_impedances = prepare_physical_conductor_impedance_snapshot(
                    network, authoritative_topology, base_mva=float(self.base_mva)
                )
                authoritative_admittance = assemble_phase_domain_admittance(
                    authoritative_graph, authoritative_impedances
                )
                from core.analysis.transformer_multiport_preparation import prepare_transformer_phase_domain_multiport
                authoritative_transformer_primitives = tuple(
                    prepare_transformer_phase_domain_multiport(transformer, authoritative_graph)
                    for transformer in getattr(network, "transformers", ())
                    if getattr(transformer, "in_service", True)
                )
                if phase_domain_case.graph != authoritative_graph:
                    raise ValueError("Supplied phase-domain case graph does not match the captured authoritative Network graph.")
                if phase_domain_case.impedances != authoritative_impedances:
                    raise ValueError("Supplied phase-domain case impedances do not match the captured Line/Cable conductor inventory.")
                if phase_domain_case.admittance != authoritative_admittance:
                    raise ValueError("Supplied phase-domain case admittance does not match the captured authoritative Network preparation.")
                if phase_domain_case.transformer_primitives != authoritative_transformer_primitives:
                    raise ValueError("Supplied phase-domain transformer multiports do not match the captured authoritative Transformer models and winding terminal graph.")
                if complex(Zf) != 0j:
                    raise ValueError("Phase-domain fault impedance must be declared on the explicit fault connections, not duplicated in Zf.")
                if (
                    phase_domain_case.graph.project_id,
                    phase_domain_case.graph.activation_generation,
                    phase_domain_case.graph.topology_revision,
                ) != (
                    topology_snapshot.project_id,
                    topology_snapshot.activation_generation,
                    topology_snapshot.topology_revision,
                ):
                    raise ValueError("Phase-domain case provenance does not match the captured project topology.")
                if self.base_mva is None or not math.isclose(phase_domain_case.base_mva, float(self.base_mva), rel_tol=1e-9, abs_tol=1e-9):
                    raise ValueError("Phase-domain case and ShortCircuitPreparation must use the same explicit MVA base.")

                # Bind every numerical source to a live, registered Core
                # equipment owner. A graph node alone is not proof that an
                # electrical source exists or is in service.
                from core.solver.short_circuit.phase_domain_solver import (
                    PhaseDomainSourceEquivalent,
                )
                for source in phase_domain_case.sources:
                    source_node_ids = (
                        (source.node_id,)
                        if isinstance(source, PhaseDomainSourceEquivalent)
                        else source.node_ids
                    )
                    source_nodes = tuple(
                        phase_domain_case.graph.node(node_id)
                        for node_id in source_node_ids
                    )
                    equipment_ids = {node.equipment_id for node in source_nodes}
                    if len(equipment_ids) != 1 or None in equipment_ids:
                        raise ValueError(
                            f"Phase-domain source {source.source_id!r} must resolve to exactly one registered equipment owner."
                        )
                    equipment_id = next(iter(equipment_ids))
                    try:
                        equipment = network.get_by_identity(equipment_id)
                    except (KeyError, TypeError) as exc:
                        raise ValueError(
                            f"Phase-domain source {source.source_id!r} references unregistered equipment {equipment_id!r}."
                        ) from exc
                    if equipment is None or str(getattr(equipment, "id", "")) != equipment_id:
                        raise ValueError(
                            f"Phase-domain source owner {equipment_id!r} is not the canonical registered Network object."
                        )
                    equipment_type = str(getattr(equipment, "element_type", "")).strip().lower()
                    if equipment_type not in {"grid", "generator", "motor"}:
                        raise ValueError(
                            f"Phase-domain source owner {equipment_id!r} has unsupported source model type {equipment_type!r}."
                        )
                    if getattr(equipment, "in_service", None) is not True:
                        raise ValueError(
                            f"Phase-domain source owner {equipment_id!r} is not explicitly in service."
                        )
                    # A matching equipment_id/role string is not sufficient:
                    # the source node must correspond to a real Core terminal
                    # owned by this exact registered equipment object.
                    declared_terminals = tuple(getattr(equipment, "terminals", ()) or ())
                    if not declared_terminals or any(
                        getattr(terminal, "owner", None) is not equipment
                        for terminal in declared_terminals
                    ):
                        raise ValueError(
                            f"Phase-domain source owner {equipment_id!r} does not expose a complete terminal collection owned by the canonical equipment object."
                        )
                    for node in source_nodes:
                        if getattr(node.kind, "value", node.kind) != "EQUIPMENT_TERMINAL":
                            raise ValueError(
                                f"Phase-domain source node {node.node_id!r} must be an EQUIPMENT_TERMINAL, not {getattr(node.kind, 'value', node.kind)!r}."
                            )
                        matching_terminals = tuple(
                            terminal for terminal in declared_terminals
                            if getattr(terminal, "role", None) == node.terminal_role
                        )
                        if len(matching_terminals) != 1:
                            raise ValueError(
                                f"Phase-domain source node {node.node_id!r} must resolve to exactly one authoritative Core terminal role on equipment {equipment_id!r}."
                            )
                    if equipment_type == "motor" and getattr(equipment, "running", None) is not True:
                        raise ValueError(
                            f"Motor source {equipment_id!r} is not explicitly running; no motor contribution is admitted."
                        )
                    if any(node.terminal_role != "terminal" for node in source_nodes):
                        raise ValueError(
                            f"Phase-domain source {source.source_id!r} must attach to the authoritative terminal role."
                        )
                    if any(node.conductor_role not in {"A", "B", "C"} for node in source_nodes):
                        raise ValueError(
                            f"Phase-domain source {source.source_id!r} may inject only into explicitly declared phase conductors; neutral/PE source injection is unsupported."
                        )
                voltage_bases: dict[str, float] = {}
                for bus_id in bus_ids:
                    bus = network.get_by_identity(bus_id)
                    nominal_kv = getattr(bus, "nominal_voltage_kv", None)
                    if nominal_kv is not None:
                        value = float(nominal_kv)
                        if math.isfinite(value) and value > 0.0:
                            voltage_bases[bus_id] = value
                self._assert_network_unchanged(network, canonical_snapshot, captured_topology_revision, captured_model_signature)
                return ShortCircuitInput(
                    fault_type=normalized_type,
                    fault_bus_index=bus_index,
                    fault_bus_id=bus_ids[bus_index],
                    prefault_voltage=1.0 + 0.0j,
                    fault_impedance=0.0j,
                    bus_ids=bus_ids,
                    sequence_snapshot=None,
                    sequence_elements=(),
                    project_id=topology_snapshot.project_id,
                    activation_generation=topology_snapshot.activation_generation,
                    topology_revision=topology_snapshot.topology_revision,
                    base_mva=self.base_mva,
                    bus_voltage_bases_kv=voltage_bases,
                    phase_domain_case=phase_domain_case,
                )
            prefault_voltages = tuple(
                self._prepare_prefault_voltage(network, bus_id)
                for bus_id in bus_ids
            )
            prefault_voltage = prefault_voltages[bus_index]
            snapshot = self._prepare_sequence_snapshot(network, normalized_type, bus_ids, topology_snapshot)
            required_sequences = (
                ("positive", "negative")
                if normalized_type is FaultType.LINE_LINE
                else ("positive", "negative", "zero")
                if normalized_type.is_unbalanced
                else ("positive",)
            )
            unavailable_at_fault = tuple(
                sequence for sequence in required_sequences
                if not snapshot.is_bus_available(sequence, bus_index)
            )
            if unavailable_at_fault:
                raise ValueError(
                    f"Fault Bus '{bus_ids[bus_index]}' belongs to an ungrounded or "
                    f"numerically unavailable sequence-network component for: "
                    f"{', '.join(unavailable_at_fault)} sequence. No earth-return "
                    "path is declared for this component."
                )

            positive_matrix = snapshot.get_matrix("positive")
            zbus = tuple(tuple(complex(value) for value in row) for row in positive_matrix.tolist())
            thevenin_impedance = complex(positive_matrix[bus_index, bus_index])

            if elements is None:
                sequence_elements = tuple(str(element_id) for element_id in snapshot.positive.keys())
            else:
                sequence_elements = tuple(str(getattr(element, "id", element)) for element in elements)
            if normalized_type.is_unbalanced:
                for name in required_sequences:
                    if not snapshot.has_matrix(name):
                        raise ValueError(f"{name.capitalize()}-sequence matrix is required for this unsymmetrical fault study.")
                if not sequence_elements:
                    raise ValueError("At least one sequence-network element is required for an unsymmetrical fault study.")

            voltage_bases: dict[str, float] = {}
            for bus_id in bus_ids:
                bus = network.get_by_identity(bus_id)
                nominal_kv = getattr(bus, "nominal_voltage_kv", None)
                if nominal_kv is None:
                    continue
                try:
                    nominal_kv = float(nominal_kv)
                except (TypeError, ValueError):
                    continue
                if math.isfinite(nominal_kv) and nominal_kv > 0.0:
                    voltage_bases[bus_id] = nominal_kv

            self._assert_network_unchanged(network, canonical_snapshot, captured_topology_revision, captured_model_signature)
            return ShortCircuitInput(
                fault_type=normalized_type,
                fault_bus_index=bus_index,
                fault_bus_id=bus_ids[bus_index],
                prefault_voltage=prefault_voltage,
                fault_impedance=complex(Zf),
                bus_ids=bus_ids,
                thevenin_impedance=thevenin_impedance,
                zbus=zbus,
                sequence_snapshot=snapshot,
                sequence_elements=sequence_elements,
                prefault_voltages=prefault_voltages,
                project_id=topology_snapshot.project_id,
                activation_generation=topology_snapshot.activation_generation,
                topology_revision=topology_snapshot.topology_revision,
                base_mva=self.base_mva,
                bus_voltage_bases_kv=voltage_bases,
            )
        finally:
            self._network = None
            self._sequence_network = None

    @staticmethod
    def _validate_topology_snapshot(network: Any, supplied: TopologySnapshot) -> TopologySnapshot:
        """Require the supplied topology to equal this Network's canonical view."""
        if not isinstance(supplied, TopologySnapshot):
            raise TypeError("topology_snapshot must be a Core TopologySnapshot.")
        if getattr(network, "topology_dirty", True):
            raise ValueError(
                "Short Circuit cannot use a supplied topology snapshot while the Network topology is dirty; "
                "rebuild the captured Network topology first."
            )
        canonical = network.topology_snapshot
        if not isinstance(canonical, TopologySnapshot):
            raise ValueError(
                "Short Circuit requires the captured Network's canonical TopologySnapshot; "
                "the Network has no valid current topology."
            )
        provenance_fields = (
            ("project_id", supplied.project_id, canonical.project_id),
            ("activation_generation", supplied.activation_generation, canonical.activation_generation),
            ("topology_revision", supplied.topology_revision, canonical.topology_revision),
        )
        for name, actual, expected in provenance_fields:
            if actual != expected:
                raise ValueError(
                    f"Short Circuit topology provenance mismatch for {name}: "
                    f"supplied={actual!r}, Network={expected!r}."
                )
        content_fields = (
            ("bus_ids", supplied.bus_ids, canonical.bus_ids),
            ("bus_adjacency", dict(supplied.bus_adjacency), dict(canonical.bus_adjacency)),
            ("equipment_bus_attachments", supplied.equipment_bus_attachments, canonical.equipment_bus_attachments),
            ("conductive_edges", supplied.conductive_edges, canonical.conductive_edges),
            ("instrument_primary_paths", supplied.instrument_primary_paths, canonical.instrument_primary_paths),
            ("islands", supplied.islands, canonical.islands),
        )
        for name, actual, expected in content_fields:
            if actual != expected:
                raise ValueError(
                    f"Short Circuit topology content mismatch for {name}; "
                    "the supplied snapshot does not describe the captured Network."
                )
        return canonical

    @classmethod
    def _freeze_model_value(cls, value: Any, active: set[int] | None = None) -> Any:
        """Build a deterministic in-process value signature for Core model state."""
        if value is None or isinstance(value, (bool, int, str, bytes)):
            return value
        if isinstance(value, float):
            return ("float", value.hex()) if math.isfinite(value) else ("float", repr(value))
        if isinstance(value, complex):
            return ("complex", value.real.hex(), value.imag.hex())
        if isinstance(value, Enum):
            return (type(value).__module__, type(value).__qualname__, value.value)
        if active is None:
            active = set()
        if isinstance(value, dict):
            frozen_items = [
                (
                    cls._freeze_model_value(key, active),
                    cls._freeze_model_value(item, active),
                )
                for key, item in value.items()
            ]
            return tuple(sorted(frozen_items, key=repr))
        if isinstance(value, (tuple, list)):
            return tuple(cls._freeze_model_value(item, active) for item in value)
        if isinstance(value, (set, frozenset)):
            return tuple(sorted((cls._freeze_model_value(item, active) for item in value), key=repr))
        if hasattr(value, "tolist") and callable(value.tolist):
            try:
                return (type(value).__qualname__, cls._freeze_model_value(value.tolist(), active))
            except (TypeError, ValueError):
                pass
        # Equipment references inside terminals/model records are represented
        # by canonical identity; each registered owner is expanded separately.
        object_id = getattr(value, "id", None)
        if object_id is not None:
            return ("reference", type(value).__module__, type(value).__qualname__, str(object_id))
        identity = id(value)
        if identity in active:
            return ("cycle", type(value).__module__, type(value).__qualname__)
        attributes = getattr(value, "__dict__", None)
        if isinstance(attributes, dict):
            active.add(identity)
            try:
                excluded = {"owner", "_owner", "_network", "network", "registry", "_gridforge_network_token"}
                frozen = tuple(sorted(
                    (
                        name,
                        cls._freeze_model_value(item, active),
                    )
                    for name, item in attributes.items()
                    if name not in excluded and not callable(item)
                ))
                return (type(value).__module__, type(value).__qualname__, frozen)
            finally:
                active.remove(identity)
        return (type(value).__module__, type(value).__qualname__, repr(value))

    @classmethod
    def _capture_network_model_signature(cls, network: Any) -> tuple[Any, ...]:
        registry = getattr(network, "registry", None)
        objects = getattr(registry, "_objects", None)
        if not isinstance(objects, dict):
            raise ValueError(
                "Short Circuit requires the canonical Network registry to capture a stable model revision."
            )
        excluded = {"owner", "_owner", "_network", "network", "registry", "_gridforge_network_token"}
        signatures = []
        for object_id, element in sorted(objects.items(), key=lambda item: str(item[0])):
            attributes = getattr(element, "__dict__", None)
            if not isinstance(attributes, dict):
                raise ValueError(
                    f"Short Circuit cannot capture model state for registered equipment {object_id!r}; "
                    "the Core object does not expose its authoritative instance fields."
                )
            frozen_attributes = tuple(sorted(
                (
                    name,
                    cls._freeze_model_value(value),
                )
                for name, value in attributes.items()
                if name not in excluded and not callable(value)
            ))
            signatures.append((str(object_id), id(element), frozen_attributes))
        return tuple(signatures)

    @classmethod
    def _assert_network_unchanged(
        cls,
        network: Any,
        captured: TopologySnapshot,
        captured_revision: int,
        captured_model_signature: tuple[Any, ...],
    ) -> None:
        cls._assert_topology_unchanged(network, captured, captured_revision)
        if cls._capture_network_model_signature(network) != captured_model_signature:
            raise RuntimeError(
                "Network electrical model data changed during Short Circuit preparation; "
                "discard the partial preparation and retry against a stable model revision."
            )

    @staticmethod
    def _assert_topology_unchanged(
        network: Any,
        captured: TopologySnapshot,
        captured_revision: int,
    ) -> None:
        """Reject topology mutation while the detached numerical case is prepared."""
        if network.topology_dirty or network.topology_revision != captured_revision:
            raise RuntimeError(
                "Network topology changed during Short Circuit preparation; "
                "discard the partial preparation and retry against a stable Network."
            )
        current = network.topology_snapshot
        if not isinstance(current, TopologySnapshot) or current != captured:
            raise RuntimeError(
                "Network canonical topology changed during Short Circuit preparation; "
                "discard the partial preparation and retry against a stable Network."
            )

    def _prepare_sequence_snapshot(self, network: Any, fault_type: FaultType, bus_ids: tuple[str, ...], topology_snapshot: TopologySnapshot | None = None) -> SequenceNetworkSnapshot:
        if self._sequence_network is not None:
            sequence_network = self._sequence_network
            if fault_type.requires_zero_sequence:
                for transformer in (item for item in self._branch_elements(network) if isinstance(item, Transformer) and bool(getattr(item, "in_service", True))):
                    if (
                        getattr(transformer, "hv_winding_connection", None) is not None
                        and getattr(transformer, "lv_winding_connection", None) is not None
                        and getattr(transformer.hv_winding_connection, "value", transformer.hv_winding_connection) == "WYE_GROUNDED"
                        and getattr(transformer.lv_winding_connection, "value", transformer.lv_winding_connection) == "WYE_GROUNDED"
                    ):
                        supplied_stamps = {
                            str(getattr(item, "transformer_id", ""))
                            for item in getattr(sequence_network, "transformer_zero_sequence_two_bus_stamps", ())
                        }
                        if str(transformer.id) not in supplied_stamps:
                            raise ValueError(
                                f"Externally supplied sequence network lacks the explicit D14I two-Bus zero-sequence stamp for grounded-wye/grounded-wye Transformer '{transformer.id}'."
                            )
            requires_tap_aware_matrix = any(
                isinstance(element, Transformer)
                and (
                    not math.isclose(float(getattr(element, "tap", 1.0)), 1.0, rel_tol=0.0, abs_tol=1e-12)
                    or not math.isclose(float(getattr(element, "shift", 0.0)), 0.0, rel_tol=0.0, abs_tol=1e-12)
                )
                for element in self._branch_elements(network)
                if bool(getattr(element, "in_service", True))
            )
            if requires_tap_aware_matrix and getattr(sequence_network, "transformer_tap_convention", None) != "FROM_SIDE_COMPLEX_TAP_V1":
                raise ValueError(
                    "An externally supplied sequence network cannot be used with a non-unity transformer tap/phase shift "
                    "unless it declares the canonical FROM_SIDE_COMPLEX_TAP_V1 stamping convention."
                )
        else:
            required = (
                ("positive", "negative")
                if fault_type is FaultType.LINE_LINE
                else ("positive", "negative", "zero")
                if fault_type.is_unbalanced
                else ("positive",)
            )
            sequence_network = SequenceNetworkPreparation(network, base_mva=self.base_mva, topology_snapshot=topology_snapshot).prepare(required)
        if self._sequence_network is not None:
            # External sequence matrices do not own physical-conductor inputs.
            # Re-prepare this separate product from the authoritative Network
            # and canonical topology; never infer it from supplied Z1/Z2/Z0.
            from core.network.physical_conductor_topology import build_physical_conductor_topology_snapshot
            from core.analysis.physical_conductor_preparation import (
                PhysicalConductorImpedanceSnapshot,
                prepare_physical_conductor_impedance_snapshot,
            )
            physical_topology = build_physical_conductor_topology_snapshot(network, topology_snapshot)
            if not physical_topology.branches:
                physical_impedances = PhysicalConductorImpedanceSnapshot(
                    project_id=physical_topology.project_id,
                    activation_generation=physical_topology.activation_generation,
                    topology_revision=physical_topology.topology_revision,
                    branches=(),
                )
                physical_diagnostics = ()
            elif self.base_mva is None:
                physical_impedances = None
                physical_diagnostics = ("UNAVAILABLE: explicit study base_mva is required for physical-conductor per-unit preparation.",)
            else:
                physical_impedances = prepare_physical_conductor_impedance_snapshot(
                    network, physical_topology, base_mva=self.base_mva
                )
                physical_diagnostics = ()
            try:
                sequence_network.physical_conductor_topology = physical_topology
                sequence_network.physical_conductor_impedances = physical_impedances
                sequence_network.physical_conductor_impedance_diagnostics = physical_diagnostics
            except (AttributeError, TypeError) as exc:
                if physical_topology.branches:
                    raise ValueError("Externally supplied immutable sequence data cannot carry the required D15E physical-conductor snapshot.") from exc
        return SequenceNetworkSnapshot.from_sequence_network(
            sequence_network,
            bus_ids=bus_ids,
            branches=self._prepare_branch_snapshots(network, sequence_network, bus_ids),
            sources=self._prepare_source_snapshots(network, sequence_network, bus_ids),
        )

    def _prepare_branch_snapshots(self, network: Any, sequence_network: Any, bus_ids: tuple[str, ...]) -> tuple[SequenceBranchSnapshot, ...]:
        index = {bus_id: position for position, bus_id in enumerate(bus_ids)}
        records: list[SequenceBranchSnapshot] = []
        seen: set[str] = set()
        for element in self._branch_elements(network):
            if not bool(getattr(element, "in_service", True)):
                continue
            bus_a, bus_b = self._end_buses(element)
            if bus_a is None or bus_b is None or bus_a is bus_b:
                continue
            from_id = str(getattr(bus_a, "id", bus_a))
            to_id = str(getattr(bus_b, "id", bus_b))
            branch_id = str(getattr(element, "id", element))
            if branch_id in seen:
                continue
            positive = self._sequence_value(sequence_network, branch_id, element, "positive")
            if positive is None:
                continue
            negative = self._sequence_value(sequence_network, branch_id, element, "negative")
            zero = self._sequence_value(sequence_network, branch_id, element, "zero")
            records.append(
                SequenceBranchSnapshot(
                    branch_id=branch_id,
                    from_bus_id=from_id,
                    to_bus_id=to_id,
                    from_bus_index=index[from_id],
                    to_bus_index=index[to_id],
                    positive=positive,
                    negative=negative,
                    zero=zero,
                    equipment_type=type(element).__name__,
                    from_terminal_role=str(getattr(getattr(element.from_terminal, "role", "FROM"), "value", getattr(element.from_terminal, "role", "FROM"))).strip().upper(),
                    to_terminal_role=str(getattr(getattr(element.to_terminal, "role", "TO"), "value", getattr(element.to_terminal, "role", "TO"))).strip().upper(),
                    tap_ratio=float(getattr(element, "tap", 1.0)),
                    phase_shift_rad=float(getattr(element, "shift", 0.0)),
                )
            )
            seen.add(branch_id)
        return tuple(records)

    def _prepare_source_snapshots(self, network: Any, sequence_network: Any, bus_ids: tuple[str, ...]) -> tuple[SequenceSourceSnapshot, ...]:
        index = {bus_id: position for position, bus_id in enumerate(bus_ids)}
        records: list[SequenceSourceSnapshot] = []
        for source in self._source_elements(network):
            if not bool(getattr(source, "in_service", True)):
                continue
            bus = self._single_bus(source)
            if bus is None:
                continue
            bus_id = str(getattr(bus, "id", bus))
            source_id = str(getattr(source, "id", source))
            positive = self._sequence_value(sequence_network, source_id, source, "positive")
            internal_voltage = self._source_internal_voltage(source)
            if positive is None or internal_voltage is None:
                continue
            records.append(
                SequenceSourceSnapshot(
                    source_id=source_id,
                    source_type=type(source).__name__,
                    bus_id=bus_id,
                    bus_index=index[bus_id],
                    positive=positive,
                    negative=self._sequence_value(sequence_network, source_id, source, "negative"),
                    zero=self._sequence_value(sequence_network, source_id, source, "zero"),
                    internal_voltage=internal_voltage,
                )
            )
        return tuple(records)

    @staticmethod
    def _sequence_value(sequence_network: Any, element_id: str, element: Any, sequence: str) -> complex | None:
        data = getattr(sequence_network, sequence, {})
        value = data.get(element_id)
        if value is None:
            original_id = getattr(element, "id", None)
            value = data.get(original_id)
        return None if value is None else complex(value)

    @staticmethod
    def _source_internal_voltage(source: Any) -> complex | None:
        explicit = getattr(source, "internal_voltage", None)
        if explicit is not None:
            value = complex(explicit)
            if math.isfinite(value.real) and math.isfinite(value.imag):
                return value
            return None
        magnitude = getattr(source, "voltage_pu", None)
        angle_deg = getattr(source, "angle_deg", None)
        if magnitude is None:
            return None
        try:
            magnitude = float(magnitude)
            angle = 0.0 if angle_deg is None else math.radians(float(angle_deg))
        except (TypeError, ValueError):
            return None
        if not math.isfinite(magnitude) or not math.isfinite(angle) or magnitude <= 0.0:
            return None
        return magnitude * cmath.exp(1j * angle)

    @staticmethod
    def _source_elements(network: Any) -> list[Any]:
        result: list[Any] = []
        for collection_name in ("grids", "generators", "synchronous_machines", "motors"):
            result.extend(getattr(network, collection_name, ()) or ())
        return result

    @staticmethod
    def _branch_elements(network: Any) -> list[Any]:
        result: list[Any] = []
        seen: set[int] = set()
        for collection_name in ("lines", "cables", "transformers"):
            for element in getattr(network, collection_name, ()) or ():
                if id(element) not in seen:
                    seen.add(id(element))
                    result.append(element)
        return result

    def _end_buses(self, element: Any) -> tuple[Any | None, Any | None]:
        records = {(r.equipment_id, r.terminal_role): r.bus_id for r in self._topology_snapshot.equipment_bus_attachments}
        from_id = records.get((str(element.id), getattr(element.from_terminal, 'role', '')))
        to_id = records.get((str(element.id), getattr(element.to_terminal, 'role', '')))
        return (self._network.get_by_identity(from_id) if from_id else None, self._network.get_by_identity(to_id) if to_id else None)

    def _single_bus(self, element: Any) -> Any | None:
        role = getattr(getattr(element, 'terminal', None), 'role', '')
        bus_id = next((r.bus_id for r in self._topology_snapshot.equipment_bus_attachments if r.equipment_id == str(element.id) and r.terminal_role == role), None)
        return self._network.get_by_identity(bus_id) if bus_id else None

    @staticmethod
    def _prepare_prefault_voltage(network: Any, bus_id: str) -> complex:
        bus = network.get_by_identity(bus_id)
        try:
            magnitude = float(bus.V)
            angle = float(bus.theta)
        except (AttributeError, TypeError, ValueError):
            magnitude = float(getattr(bus, "voltage_pu", 1.0))
            angle = math.radians(float(getattr(bus, "angle_deg", 0.0)))
        if not math.isfinite(magnitude) or not math.isfinite(angle) or magnitude < 0.0:
            raise ValueError("Bus prefault voltage state must contain finite, non-negative values.")
        return magnitude * cmath.exp(1j * angle)

    @staticmethod
    def _resolve_fault_bus_index(fault_bus: Any, bus_ids: tuple[str, ...]) -> int:
        candidate = str(getattr(fault_bus, "id", fault_bus))
        try:
            return bus_ids.index(candidate)
        except ValueError as exc:
            raise ValueError(f"Fault bus '{fault_bus}' was not found in the Network.") from exc


__all__ = ["ShortCircuitPreparation"]
