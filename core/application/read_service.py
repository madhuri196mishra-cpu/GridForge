# ============================================================
# File: core/application/read_service.py
# GridForge V2 — Application Read Services
# Author: Subhendu Mishra
# ============================================================
"""Read-only Application boundaries for authoritative Core state."""

from __future__ import annotations

from abc import ABC, abstractmethod
from bisect import bisect_left
from collections.abc import Mapping
from dataclasses import dataclass, fields, is_dataclass, replace
from enum import Enum
import csv
import io
import json
import math
from datetime import datetime, timezone
from typing import Any, Callable
from types import MappingProxyType
from uuid import UUID

from .revision import ProjectRevision

from core.solver.power_flow.result import PowerFlowResult
from core.solver.dynamics.events import EventExecution, EventTransition
from core.solver.dynamics.dae_solver import AlgebraicNetworkSolution
from core.solver.dynamics.transient_stability import TransientDiscontinuity, TransientStabilityResult
from core.solver.short_circuit.result import ShortCircuitConductorCurrent, ShortCircuitTransformerDeltaLoopCurrent

from core.network.network import Network
from core.protection.protection_system import ProtectionSystem
from core.protection.decision import ProtectionDecision
from core.model.ct import CTPolarity
from core.model.cvt import CVTPolarity

from .read_models import (
    ElementReadModel,
    MeasurementChannelReadModel,
    MeasurementChannelConfigurationReadModel,
    EngineeringParameterReadModel,
    NetworkReadModel,
    InstrumentationEquipmentItemReadModel,
    InstrumentationTerminalReadModel,
    ProtectionReadModel,
    RelayInputBindingReadModel,
    RelayReadModel,
    SimpleWireReadModel,
    StudyResultReadModel,
    study_evidence_eligibility,
    TransientEventReadModel,
    TransientAlgebraicQualityReadModel,
    TransientSignalReadModel,
    TransientResultPresentationReadModel,
    TransientDiscontinuityReadModel,
    _find_result_evidence,
    _freeze,
)

_ELEMENT_COLLECTIONS = (
    "buses", "grids", "generators", "synchronous_machines", "loads",
    "motors", "shunts", "capacitors", "reactors", "solar", "batteries",
    "current_transformers", "potential_transformers", "capacitive_voltage_transformers",
    "lines", "cables", "transformers", "breakers", "switches",
    "disconnectors", "fuses",
)

_ELEMENT_TYPE_ALIASES = {
    "bus": "buses", "buses": "buses", "grid": "grids", "grids": "grids",
    "generator": "generators", "generators": "generators",
    "synchronous_machine": "synchronous_machines", "synchronous_machines": "synchronous_machines",
    "load": "loads", "loads": "loads", "motor": "motors", "motors": "motors",
    "shunt": "shunts", "shunts": "shunts", "capacitor": "capacitors", "capacitors": "capacitors",
    "reactor": "reactors", "reactors": "reactors", "solar": "solar",
    "battery": "batteries", "batteries": "batteries",
    "ct": "current_transformers", "current_transformer": "current_transformers", "current_transformers": "current_transformers",
    "pt": "potential_transformers", "potential_transformer": "potential_transformers", "potential_transformers": "potential_transformers",
    "cvt": "capacitive_voltage_transformers", "capacitive_voltage_transformer": "capacitive_voltage_transformers", "capacitive_voltage_transformers": "capacitive_voltage_transformers",
"line": "lines", "lines": "lines", "cable": "cables", "cables": "cables",
    "transformer": "transformers", "transformers": "transformers", "breaker": "breakers", "breakers": "breakers",
    "switch": "switches", "switches": "switches", "disconnector": "disconnectors", "disconnectors": "disconnectors",
    "fuse": "fuses", "fuses": "fuses",
}

_CORE_ELEMENT_TYPES = {
    "buses": "bus", "grids": "grid", "generators": "generator",
    "synchronous_machines": "synchronous_machine", "loads": "load",
    "motors": "motor", "shunts": "shunt", "capacitors": "capacitor",
    "reactors": "reactor", "solar": "solar", "batteries": "battery",
    "current_transformers": "current_transformer",
    "potential_transformers": "potential_transformer",
    "capacitive_voltage_transformers": "capacitive_voltage_transformer",
    "lines": "line", "cables": "cable", "transformers": "transformer",
    "breakers": "breaker", "switches": "switch", "disconnectors": "disconnector",
    "fuses": "fuse",
}

_FIELD_CONTRACTS: dict[str, tuple[tuple[str, tuple[str, ...]], ...]] = {
    "buses": (("nominal_voltage_kv", ("nominal_voltage_kv",)), ("voltage_pu", ("voltage_pu",)), ("angle_deg", ("angle_deg",)), ("frequency_hz", ("frequency_hz",)), ("in_service", ("in_service",))),
    "lines": (("resistance_ohm", ("resistance_ohm", "r")), ("reactance_ohm", ("reactance_ohm", "x")), ("shunt_susceptance_siemens", ("shunt_susceptance_siemens", "b")), ("zero_sequence_resistance_ohm", ("zero_sequence_resistance_ohm",)), ("zero_sequence_reactance_ohm", ("zero_sequence_reactance_ohm",)), ("rate_mva", ("rate_mva", "rated_power")), ("in_service", ("in_service",))),
    "cables": (("length_km", ("length_km",)), ("rated_voltage_kv", ("rated_voltage_kv",)), ("rated_current_a", ("rated_current_a",)), ("r1_ohm_per_km", ("r1_ohm_per_km", "r1")), ("x1_ohm_per_km", ("x1_ohm_per_km", "x1")), ("b1_us_per_km", ("b1_us_per_km", "b1")), ("r0_ohm_per_km", ("r0_ohm_per_km", "r0")), ("x0_ohm_per_km", ("x0_ohm_per_km", "x0")), ("b0_us_per_km", ("b0_us_per_km", "b0")), ("thermal_limit_mva", ("thermal_limit_mva",)), ("conductor_count", ("conductor_count",)), ("in_service", ("in_service",))),
    "transformers": (("r", ("r",)), ("x", ("x",)), ("b", ("b",)), ("impedance_basis", ("impedance_basis",)), ("impedance_base_mva", ("impedance_base_mva",)), ("impedance_base_voltage_kv", ("impedance_base_voltage_kv",)), ("rate_mva", ("rate_mva", "rated_power")), ("tap", ("tap",)), ("tap_ratio", ("tap_ratio",)), ("turns_ratio", ("turns_ratio",)), ("shift", ("shift",)), ("phase_shift_rad", ("phase_shift_rad",)), ("phase_shift_deg", ("phase_shift_deg",)), ("in_service", ("in_service",))),
    "switches": (("closed", ("closed",)), ("in_service", ("in_service",)), ("normally_closed", ("normally_closed",)), ("rated_voltage_kv", ("rated_voltage_kv",)), ("rated_current_a", ("rated_current_a",))),
    "breakers": (("closed", ("closed",)), ("failed", ("failed",)), ("in_service", ("in_service",)), ("voltage_kv", ("voltage_kv", "rated_voltage_kv")), ("current_a", ("current_a", "rated_current_a")), ("interrupting_ka", ("interrupting_ka",))),
    "disconnectors": (("closed", ("closed",)), ("in_service", ("in_service",)), ("normally_closed", ("normally_closed",)), ("voltage_kv", ("voltage_kv", "rated_voltage_kv")), ("rated_current_a", ("rated_current_a",)), ("operating_time", ("operating_time",))),
    "fuses": (("in_service", ("in_service",)), ("blown", ("blown",)), ("rated_current_a", ("rated_current_a",)), ("rated_voltage_v", ("rated_voltage_v",)), ("interrupting_rating_ka", ("interrupting_rating_ka",))),
    "loads": (("p", ("p",)), ("q", ("q",)), ("in_service", ("in_service",))),
    "generators": (("p", ("p", "active_power_injection_mw")), ("q", ("q", "reactive_power_injection_mvar")), ("V_setpoint", ("V_setpoint", "v_setpoint")), ("q_min", ("q_min",)), ("q_max", ("q_max",)), ("in_service", ("in_service",))),
    "synchronous_machines": (("active_power_injection_mw", ("active_power_injection_mw",)), ("reactive_power_injection_mvar", ("reactive_power_injection_mvar",)), ("rated_power_mva", ("rated_power_mva",)), ("rated_voltage_kv", ("rated_voltage_kv",)), ("frequency_hz", ("frequency_hz",)), ("in_service", ("in_service",))),
    "motors": (("rated_mva", ("rated_mva",)), ("rated_kv", ("rated_kv",)), ("power_factor", ("power_factor",)), ("p", ("p",)), ("q", ("q",)), ("efficiency", ("efficiency",)), ("slip", ("slip",)), ("starting_current_pu", ("starting_current_pu",)), ("running", ("running",)), ("in_service", ("in_service",))),
    "shunts": (("g_pu", ("g_pu",)), ("b_pu", ("b_pu",)), ("in_service", ("in_service",))),
    "capacitors": (("reactive_power_injection_mvar", ("reactive_power_injection_mvar", "q")), ("in_service", ("in_service",))),
    "reactors": (("reactive_power_injection_mvar", ("reactive_power_injection_mvar", "q")), ("in_service", ("in_service",))),
    "solar": (("p_mw", ("p_mw", "p")), ("q_mvar", ("q_mvar", "q")), ("p_min_mw", ("p_min_mw",)), ("p_max_mw", ("p_max_mw",)), ("q_min_mvar", ("q_min_mvar",)), ("q_max_mvar", ("q_max_mvar",)), ("in_service", ("in_service",))),
    "batteries": (("p_mw", ("p_mw", "p")), ("q_mvar", ("q_mvar", "q")), ("max_charge_mw", ("max_charge_mw",)), ("max_discharge_mw", ("max_discharge_mw",)), ("energy_capacity_mwh", ("energy_capacity_mwh",)), ("soc", ("soc",)), ("soc_min", ("soc_min",)), ("soc_max", ("soc_max",)), ("in_service", ("in_service",))),
    "grids": (("nominal_voltage_kv", ("nominal_voltage_kv",)), ("frequency_hz", ("frequency_hz",)), ("voltage_pu", ("voltage_pu",)), ("angle_deg", ("angle_deg",)), ("p_mw", ("p_mw", "p")), ("q_mvar", ("q_mvar", "q")), ("short_circuit_mva", ("short_circuit_mva",)), ("x_over_r", ("x_over_r",)), ("z1_pu", ("z1_pu",)), ("z2_pu", ("z2_pu",)), ("z0_pu", ("z0_pu",)), ("impedance_base_mva", ("impedance_base_mva",)), ("impedance_base_voltage_kv", ("impedance_base_voltage_kv",)), ("neutral_grounding_impedance_ohm", ("neutral_grounding_impedance_ohm",)), ("in_service", ("in_service",)), ("grounded", ("grounded",))),
    "current_transformers": (("primary_rated_current_a", ("primary_rated_current_a",)), ("secondary_rated_current_a", ("secondary_rated_current_a",)), ("ratio", ("ratio",)), ("burden_va", ("burden_va",)), ("accuracy_class", ("accuracy_class",)), ("frequency_hz", ("frequency_hz",)), ("polarity", ("polarity",)), ("in_service", ("in_service",))),
    "potential_transformers": (("primary_voltage_kv", ("primary_voltage_kv",)), ("secondary_voltage_v", ("secondary_voltage_v",)), ("voltage_ratio", ("voltage_ratio", "ratio")), ("accuracy_class", ("accuracy_class",)), ("burden_va", ("burden_va",)), ("phase_displacement_deg", ("phase_displacement_deg",)), ("in_service", ("in_service",))),
    "capacitive_voltage_transformers": (("rated_primary_voltage_kv", ("rated_primary_voltage_kv",)), ("rated_secondary_voltage_v", ("rated_secondary_voltage_v",)), ("voltage_ratio", ("voltage_ratio", "ratio")), ("accuracy_class", ("accuracy_class",)), ("rated_burden_va", ("rated_burden_va",)), ("polarity", ("polarity",)), ("frequency_hz", ("frequency_hz",)), ("in_service", ("in_service",))),
    "relays": (("relay_type", ("relay_type", "type")), ("function_type", ("function_type",)), ("plugin_id", ("plugin_id",)), ("in_service", ("in_service",)), ("enabled", ("enabled",)), ("blocked", ("blocked",)), ("picked_up", ("picked_up",)), ("tripped", ("tripped",))),
}

_REQUIRED_FIELDS = {element_type: frozenset(canonical for canonical, _ in fields) for element_type, fields in _FIELD_CONTRACTS.items()}
# Cable's nameplate and zero-sequence values are optional in the Core model.
# A valid cable requires its length and positive-sequence series data; missing
# optional values must remain absent in the read model rather than making a
# committed branch impossible to inspect.
_REQUIRED_FIELDS["cables"] = frozenset({
    "length_km",
    "r1_ohm_per_km",
    "x1_ohm_per_km",
    "b1_us_per_km",
    "conductor_count",
    "in_service",
})
# Grid short-circuit strength and sequence impedances are optional Core
# engineering values. Keep them in the projection vocabulary when present,
# but do not reject a valid Grid when they have not yet been configured.
# Line zero-sequence values are an optional coupled pair in Core.
_REQUIRED_FIELDS["lines"] = frozenset({
    "resistance_ohm", "reactance_ohm", "shunt_susceptance_siemens",
    "rate_mva", "in_service",
})
_REQUIRED_FIELDS["grids"] = frozenset({
    "nominal_voltage_kv",
    "frequency_hz",
    "voltage_pu",
    "angle_deg",
    "p_mw",
    "q_mvar",
    "in_service",
    "grounded",
})

_PARAMETER_METADATA: dict[str, dict[str, Any]] = {
    "nominal_voltage_kv": {"unit": "kV", "datatype": "float"},
    "impedance_base_mva": {"unit": "MVA", "datatype": "float", "editable": True, "study_impact": True},
    "impedance_base_voltage_kv": {"unit": "kV", "datatype": "float", "editable": True, "study_impact": True},
    "neutral_grounding_impedance_ohm": {"unit": "ohm", "datatype": "complex", "editable": False, "study_impact": True},
    "voltage_pu": {"unit": "pu", "datatype": "float"},
    "angle_deg": {"unit": "deg", "datatype": "float"},

    "resistance_ohm": {"unit": "ohm", "datatype": "float", "editable": True, "study_impact": True},
    "reactance_ohm": {"unit": "ohm", "datatype": "float", "editable": True, "study_impact": True},
    "shunt_susceptance_siemens": {"unit": "S", "datatype": "float", "editable": True, "study_impact": True},
    "zero_sequence_resistance_ohm": {
        "unit": "ohm", "datatype": "float", "editable": True, "study_impact": True,
        "coupling_group": "line_zero_sequence",
        "validation": {"authoritative": "Core", "paired_with": "zero_sequence_reactance_ohm"},
    },
    "zero_sequence_reactance_ohm": {
        "unit": "ohm", "datatype": "float", "editable": True, "study_impact": True,
        "coupling_group": "line_zero_sequence",
        "validation": {"authoritative": "Core", "paired_with": "zero_sequence_resistance_ohm"},
    },
    "length_km": {"unit": "km", "datatype": "float", "editable": True, "study_impact": True},
    "thermal_limit_mva": {"unit": "MVA", "datatype": "float", "editable": True, "study_impact": True, "validation": {"authoritative": "Core", "non_negative": True}},
    "conductor_count": {"datatype": "int", "editable": True, "study_impact": True, "validation": {"authoritative": "Core", "minimum": 1}},
    "conductor_system_summary": {
        "datatype": "mapping", "editable": False, "derived": True, "study_impact": True,
        "validation": {"description": "Read-only inventory and impedance-matrix summary; edit through the typed Cable conductor configuration workflow."},
    },
    "conductor_system_configuration": {
        "datatype": "mapping", "editable": False, "derived": True, "study_impact": True,
        "validation": {"description": "Complete declared physical conductor configuration, including ordered series impedance and optional supplied shunt-admittance matrices. Edit through the shared Line/Cable conductor editor."},
    },
    "transformer_configuration_summary": {
        "datatype": "mapping", "editable": False, "derived": True, "study_impact": True,
        "validation": {"description": "Read-only winding, neutral grounding and earth-return, neutral-terminal mapping, phase-role, vector-group, zero-sequence test and multiport evidence summary. Configure through the dedicated Transformer editor in the Properties panel; Application commands and Core validation remain authoritative."},
    },
    "rated_voltage_kv": {"unit": "kV", "datatype": "float", "editable": True, "study_impact": True},
    "rated_current_a": {"unit": "A", "datatype": "float", "editable": True, "study_impact": True},
    "r1_ohm_per_km": {"unit": "ohm/km", "datatype": "float", "editable": True, "study_impact": True},
    "x1_ohm_per_km": {"unit": "ohm/km", "datatype": "float", "editable": True, "study_impact": True},
    "b1_us_per_km": {"unit": "µS/km", "datatype": "float", "editable": True, "study_impact": True},
    "r0_ohm_per_km": {"unit": "ohm/km", "datatype": "float", "editable": True, "study_impact": True},
    "x0_ohm_per_km": {"unit": "ohm/km", "datatype": "float", "editable": True, "study_impact": True},
    "b0_us_per_km": {"unit": "µS/km", "datatype": "float", "editable": True, "study_impact": True},
    "rate_mva": {"unit": "MVA", "datatype": "float", "editable": True, "study_impact": True},
    "impedance_basis": {"datatype": "enum", "choices": ("pu", "engineering"), "editable": True, "study_impact": True},
    "impedance_base_mva": {"unit": "MVA", "datatype": "float", "editable": True, "study_impact": True},
    "impedance_base_voltage_kv": {"unit": "kV", "datatype": "float", "editable": False, "study_impact": True},
    "tap": {"datatype": "float", "study_impact": True},
    "tap_ratio": {"datatype": "float", "derived": True, "study_impact": True},
    "turns_ratio": {"datatype": "float", "derived": True, "study_impact": True},
    "shift": {"unit": "rad", "datatype": "float", "study_impact": True},
    "phase_shift_rad": {"unit": "rad", "datatype": "float", "derived": True, "study_impact": True},
    "phase_shift_deg": {"unit": "deg", "datatype": "float", "derived": True, "study_impact": True},
    "q_min": {
        "unit": "MVAr", "datatype": "float", "editable": True, "study_impact": True,
        "coupling_group": "generator_q_limits",
        "validation": {"authoritative": "Core", "paired_with": "q_max"},
    },
    "q_max": {
        "unit": "MVAr", "datatype": "float", "editable": True, "study_impact": True,
        "coupling_group": "generator_q_limits",
        "validation": {"authoritative": "Core", "paired_with": "q_min"},
    },
    "in_service": {"datatype": "bool", "topology_impact": True, "study_impact": True},
    # Instrument-transformer engineering contracts.  Core remains the
    # authoritative validator; these descriptors only describe presentation.
    "primary_rated_current_a": {
        "unit": "A", "datatype": "float", "editable": True, "study_impact": True,
        "validation": {"authoritative": "Core", "positive": True},
    },
    "secondary_rated_current_a": {
        "unit": "A", "datatype": "float", "editable": True, "study_impact": True,
        "validation": {"authoritative": "Core", "positive": True},
    },
    "ratio": {
        "datatype": "float", "editable": False, "derived": True, "study_impact": True,
        "coupling_group": "ct_ratio",
        "validation": {"depends_on": ("primary_rated_current_a", "secondary_rated_current_a")},
    },
    "burden_va": {
        "unit": "VA", "datatype": "float", "editable": True, "study_impact": True,
        "validation": {"authoritative": "Core"},
    },
    "accuracy_class": {
        "datatype": "str", "editable": True, "study_impact": True,
        "validation": {"authoritative": "Core"},
    },
    "polarity": {
        "datatype": "enum", "editable": True, "study_impact": True,
        "choices": tuple(value.value for value in CTPolarity),
        "validation": {"authoritative": "Core"},
    },
    "primary_voltage_kv": {
        "unit": "kV", "datatype": "float", "editable": True, "study_impact": True,
        "validation": {"authoritative": "Core", "positive": True},
    },
    "secondary_voltage_v": {
        "unit": "V", "datatype": "float", "editable": True, "study_impact": True,
        "validation": {"authoritative": "Core", "positive": True},
    },
    "voltage_ratio": {
        "datatype": "float", "editable": False, "derived": True, "study_impact": True,
        "coupling_group": "voltage_ratio",
        "validation": {"depends_on": ("primary_voltage_kv", "secondary_voltage_v")},
    },
    "phase_displacement_deg": {
        "unit": "deg", "datatype": "float", "editable": True, "study_impact": True,
        "validation": {"authoritative": "Core"},
    },
    "rated_primary_voltage_kv": {
        "unit": "kV", "datatype": "float", "editable": True, "study_impact": True,
        "validation": {"authoritative": "Core", "positive": True},
    },
    "rated_secondary_voltage_v": {
        "unit": "V", "datatype": "float", "editable": True, "study_impact": True,
        "validation": {"authoritative": "Core", "positive": True},
    },
    "rated_burden_va": {
        "unit": "VA", "datatype": "float", "editable": True, "study_impact": True,
        "validation": {"authoritative": "Core"},
    },
    "frequency_hz": {
        "unit": "Hz", "datatype": "float", "editable": True, "study_impact": True,
        "validation": {"authoritative": "Core", "positive": True},
    },
    "cvt_polarity": {
        "datatype": "enum", "editable": True, "study_impact": True,
        "choices": tuple(value.value for value in CVTPolarity),
        "validation": {"authoritative": "Core"},
    },
    "p": {"unit": "MW", "datatype": "float", "editable": True, "study_impact": True},
    "q": {"unit": "MVAr", "datatype": "float", "editable": True, "study_impact": True},
    "V_setpoint": {"unit": "pu", "datatype": "float", "editable": True, "study_impact": True, "validation": {"authoritative": "Core", "positive": True}},
}

# Application-owned read metadata.  These descriptors are intentionally
# generic and read-only: they describe the meaning exposed to projections
# without duplicating Core validation or providing a UI mutation authority.
class ReadService(ABC):
    """Framework-neutral contract for Application network read operations."""
    @abstractmethod
    def network(self) -> NetworkReadModel: raise NotImplementedError
    @abstractmethod
    def element(self, element_type: str, object_id: str) -> ElementReadModel: raise NotImplementedError

    def instrumentation_equipment(self) -> tuple[InstrumentationEquipmentItemReadModel, ...]:
        """Return physical RTD/Thermocouple identities when supported by the adapter."""
        raise NotImplementedError("This read adapter does not expose instrumentation equipment.")

class NetworkReadService(ReadService):
    """Default read adapter over the authoritative Core Network aggregate."""
    def __init__(self, network: Network) -> None:
        if not isinstance(network, Network): raise TypeError("NetworkReadService requires a Network")
        self._network = network
    def network(self) -> NetworkReadModel:
        """Return only NETWORK-domain presentation elements.

        Relays remain authoritative Core Network objects and are exposed
        through ProtectionReadService; they are intentionally excluded from
        the network presentation read collection because Relay presentation
        identity is owned exclusively by the PROTECTION projection domain.
        """
        elements: list[ElementReadModel] = []
        for element_type in _ELEMENT_COLLECTIONS:
            for model in getattr(self._network, element_type): elements.append(self._to_read_model(element_type, model))
        simple_wires = tuple(
            SimpleWireReadModel(
                connection_id=connection.connection_id,
                endpoint_a=connection.endpoint_a.to_mapping(),
                endpoint_b=connection.endpoint_b.to_mapping(),
                kind=connection.kind,
            )
            for connection in self._network.connectivity.connections
        )
        return NetworkReadModel(elements=tuple(elements), simple_wires=simple_wires)

    def instrumentation_equipment(self) -> tuple[InstrumentationEquipmentItemReadModel, ...]:
        """Project the active Network's existing RTD/Thermocouple objects and terminals.

        The returned keys follow the established presentation identity
        convention: equipment ID plus canonical terminal role. Equipment
        incarnation remains a separate provenance field. These keys are not
        persisted Core terminal IDs or terminal numbers.
        """
        projected: list[InstrumentationEquipmentItemReadModel] = []
        for equipment_type, collection, configuration_field in (
            ("RTD", self._network.rtds, "wiring_configuration"),
            ("THERMOCOUPLE", self._network.thermocouples, "thermocouple_type"),
        ):
            for equipment in collection:
                equipment_id = str(equipment.id)
                incarnation_id = getattr(equipment, "equipment_incarnation_id", None)
                terminals = tuple(
                    InstrumentationTerminalReadModel(
                        terminal_key=f"{equipment_id}:{terminal.role}",
                        equipment_id=equipment_id,
                        equipment_incarnation_id=incarnation_id,
                        terminal_role=str(terminal.role),
                        display_index=display_index,
                        endpoint_id=(
                            str(getattr(terminal.endpoint, "id"))
                            if getattr(terminal, "endpoint", None) is not None
                            and getattr(terminal.endpoint, "id", None) is not None
                            else None
                        ),
                        connected=terminal.endpoint is not None,
                    )
                    for display_index, terminal in enumerate(equipment.terminals, start=1)
                )
                configuration = getattr(equipment, configuration_field, None)
                configuration_value = getattr(configuration, "value", configuration)
                projected.append(
                    InstrumentationEquipmentItemReadModel(
                        equipment_id=equipment_id,
                        equipment_incarnation_id=incarnation_id,
                        equipment_type=equipment_type,
                        name=str(equipment.name),
                        configuration=str(configuration_value),
                        in_service=bool(equipment.in_service),
                        terminals=terminals,
                    )
                )
        return tuple(sorted(projected, key=lambda item: (item.equipment_type, item.equipment_id)))

    def study_applicability(self, study_id: str) -> Mapping[str, Any]:
        """Return one immutable, network-wide Line/Cable study-data report."""
        from core.analysis.network_line_cable_applicability import (
            assess_network_line_cable_study_applicability,
        )

        report = assess_network_line_cable_study_applicability(self._network, study_id)
        findings = tuple(
            MappingProxyType(dict(item))
            for item in report.get("equipment_findings", ())
        )
        detached = dict(report)
        detached["equipment_findings"] = findings
        return MappingProxyType(detached)

    def element(self, element_type: str, object_id: str) -> ElementReadModel:
        """Return one NETWORK-domain element read model.

        Relay is a Core Network object, but its presentation/read ownership is
        PROTECTION. Generic Network element reads therefore reject Relay
        explicitly; callers needing Relay presentation data must use the
        Application protection read boundary.
        """
        requested = element_type.strip().lower()
        if requested in {"relay", "relays"}:
            raise ValueError(
                "Relay is owned by the protection read boundary; "
                "use Application.read_relay() instead of read_element()."
            )
        read_model_type = _ELEMENT_TYPE_ALIASES.get(requested, requested)
        if read_model_type == "relays":
            raise ValueError(
                "Relay is owned by the protection read boundary; "
                "use Application.read_relay() instead of read_element()."
            )
        core_type = _CORE_ELEMENT_TYPES.get(read_model_type)
        if core_type is None:
            raise KeyError(f"Unknown Application network element type: {element_type}")
        model = self._network.get_by_id(core_type, object_id)
        return self._to_read_model(read_model_type, model)
    @staticmethod
    def _value(model: Any, names: tuple[str, ...]) -> Any:
        for name in names:
            value = getattr(model, name, None)
            if value is not None: return value.value if hasattr(value, "value") else value
        return None
    @classmethod
    def _project_attributes(cls, element_type: str, model: Any) -> dict[str, Any]:
        attributes: dict[str, Any] = {}; missing_required: list[str] = []
        for canonical, aliases in _FIELD_CONTRACTS.get(element_type, ()):
            value = cls._value(model, aliases)
            if value is None:
                if canonical in _REQUIRED_FIELDS.get(element_type, ()): missing_required.append(canonical)
                continue
            if isinstance(value, (str, int, float, bool, complex)): attributes[canonical] = value
            elif canonical in _REQUIRED_FIELDS.get(element_type, ()): missing_required.append(canonical)
        if missing_required: raise ValueError(f"Missing required Application field(s) for {element_type}: {', '.join(missing_required)}")
        if element_type in {"lines", "cables"}:
            conductor_system = getattr(model, "conductor_system", None)
            attributes["conductor_system_summary"] = (
                conductor_system.summary() if conductor_system is not None else None
            )
            attributes["conductor_system_configuration"] = (
                conductor_system.configuration() if conductor_system is not None else None
            )
        if element_type == "transformers":
            enum_value = lambda value: value.value if hasattr(value, "value") else value
            vector_group = getattr(model, "vector_group_configuration", None)
            test_configuration = getattr(model, "zero_sequence_test_configuration", None)
            multiport = getattr(model, "phase_domain_terminal_admittance_siemens", None)
            evidence = getattr(model, "zero_sequence_multiport_evidence", None)
            attributes["transformer_configuration_summary"] = {
                "hv_winding_connection": enum_value(getattr(model, "hv_winding_connection", None)),
                "lv_winding_connection": enum_value(getattr(model, "lv_winding_connection", None)),
                "hv_terminal_role": getattr(model, "hv_terminal_role", None),
                "lv_terminal_role": getattr(model, "lv_terminal_role", None),
                "hv_neutral_terminal_role": getattr(model, "hv_neutral_terminal_role", None),
                "lv_neutral_terminal_role": getattr(model, "lv_neutral_terminal_role", None),
                "hv_neutral_grounding_impedance_ohm": getattr(model, "hv_neutral_grounding_impedance_ohm", None),
                "hv_neutral_earth_return_impedance_ohm": getattr(model, "hv_neutral_earth_return_impedance_ohm", None),
                "lv_neutral_earth_return_impedance_ohm": getattr(model, "lv_neutral_earth_return_impedance_ohm", None),
                "hv_phase_roles": getattr(model, "hv_phase_roles", None),
                "lv_phase_roles": getattr(model, "lv_phase_roles", None),
                "lv_neutral_grounding_impedance_ohm": getattr(model, "lv_neutral_grounding_impedance_ohm", None),
                "impedance_reference_winding": getattr(model, "impedance_reference_winding", None),
                "zero_sequence_resistance_ohm": getattr(model, "zero_sequence_resistance_ohm", None),
                "zero_sequence_reactance_ohm": getattr(model, "zero_sequence_reactance_ohm", None),
                "core_construction": enum_value(getattr(model, "core_construction", None)),
                "zero_sequence_test_basis": getattr(model, "zero_sequence_test_basis", None),
                "vector_group": ({
                    "connection": enum_value(vector_group.connection),
                    "clock_number": vector_group.clock_number,
                    "hv_polarity": enum_value(vector_group.hv_polarity),
                    "lv_polarity": enum_value(vector_group.lv_polarity),
                    "phase_displacement_deg": vector_group.phase_displacement_deg,
                } if vector_group is not None else None),
                "zero_sequence_test": ({
                    "energized_winding": enum_value(test_configuration.energized_winding),
                    "other_winding_condition": enum_value(test_configuration.other_winding_condition),
                    "neutral_return_included": test_configuration.neutral_return_included,
                } if test_configuration is not None else None),
                "two_winding_test_data_available": getattr(model, "zero_sequence_two_winding_test_data", None) is not None,
                "zero_sequence_two_winding_test_data": getattr(model, "zero_sequence_two_winding_test_data", None),
                "physical_conductor_construction_available": getattr(model, "physical_conductor_construction", None) is not None,
                # Keep the complete typed source inputs on the immutable
                # Application read side. Counts/availability alone are not
                # sufficient for an engineer to inspect or review the exact
                # configured multiport and its provenance.
                "physical_conductor_construction": getattr(model, "physical_conductor_construction", None),
                "phase_domain_terminal_count": len(multiport) if multiport is not None else None,
                "phase_domain_matrix_available": multiport is not None,
                "phase_domain_terminal_admittance_siemens": multiport,
                "phase_domain_multiport_tap_ratio": getattr(model, "phase_domain_multiport_tap_ratio", None),
                "phase_domain_multiport_phase_shift_rad": getattr(model, "phase_domain_multiport_phase_shift_rad", None),
                "zero_sequence_multiport_evidence_available": evidence is not None,
                "zero_sequence_multiport_evidence_reference": (
                    getattr(evidence, "core_zero_sequence_test_reference", None) if evidence is not None else None
                ),
                "zero_sequence_multiport_evidence": evidence,
                "phase_domain_delta_loop_states": tuple(getattr(model, "phase_domain_delta_loop_states", ())),
                "delta_loop_state_count": len(getattr(model, "phase_domain_delta_loop_states", ())),
            }
        if element_type == "fuses" and "in_service" in attributes and "blown" in attributes: attributes["conducts"] = bool(attributes["in_service"] and not attributes["blown"])
        if element_type == "disconnectors" and "closed" in attributes: attributes["conducts"] = bool(attributes["closed"] and attributes.get("in_service", True))
        if element_type == "reactors" and "reactive_power_injection_mvar" in attributes: attributes["absorption_mvar"] = abs(float(attributes["reactive_power_injection_mvar"]))
        if element_type == "batteries":
            if "soc" in attributes: attributes["state_of_charge"] = attributes["soc"]; attributes["soc_percent"] = float(attributes["soc"]) * 100.0
            if "energy_capacity_mwh" in attributes and "soc" in attributes:
                stored = float(attributes["energy_capacity_mwh"]) * float(attributes["soc"]); attributes["stored_energy_mwh"] = stored; attributes["available_energy_mwh"] = max(0.0, float(attributes["energy_capacity_mwh"]) - stored)
        return attributes
    @staticmethod
    def _to_read_model(element_type: str, model: Any) -> ElementReadModel:
        object_id = str(getattr(model, "id")); name = getattr(model, "name", None); labels = {"name": str(name)} if name is not None else {}
        connectivity_refs, terminal_connectivity = NetworkReadService._connectivity(model); attributes = NetworkReadService._project_attributes(element_type, model)
        if element_type in {"lines", "cables"}:
            from core.analysis.branch_conductor_applicability import (
                assess_line_cable_study_applicability,
            )
            attributes["study_applicability_diagnostics"] = (
                assess_line_cable_study_applicability(model)
            )
        raw_equipment_type = str(getattr(type(model), "TYPE", "")).strip()
        if not raw_equipment_type or raw_equipment_type.lower() == "electrical_object":
            raw_equipment_type = type(model).__name__
        attributes["canonical_equipment_type"] = raw_equipment_type.lower()
        terminal_inventory = NetworkReadService._terminal_inventory(model)
        engineering_parameters = NetworkReadService._engineering_parameters(
            element_type,
            attributes,
        )
        endpoint_from_id, endpoint_to_id = NetworkReadService._branch_endpoint_ids(model)
        if endpoint_from_id is not None: attributes.update({"from_endpoint": endpoint_from_id, "endpoint_from_id": endpoint_from_id, "from_terminal": endpoint_from_id})
        if endpoint_to_id is not None: attributes.update({"to_endpoint": endpoint_to_id, "endpoint_to_id": endpoint_to_id, "to_terminal": endpoint_to_id})
        if terminal_connectivity: attributes["terminal_connectivity"] = terminal_connectivity
        if terminal_inventory: attributes["terminal_inventory"] = terminal_inventory
        return ElementReadModel(object_id=object_id, element_type=element_type, labels=labels, connectivity_refs=connectivity_refs, attributes=attributes, engineering_parameters=engineering_parameters)
    @staticmethod
    def _engineering_parameters(
        element_type: str,
        attributes: dict[str, Any],
    ) -> tuple[EngineeringParameterReadModel, ...]:
        from .read_models import EngineeringParameterReadModel, SimpleWireReadModel

        result: list[EngineeringParameterReadModel] = []
        if element_type == "grids":
            for optional_field in (
                "impedance_base_mva",
                "impedance_base_voltage_kv",
                "neutral_grounding_impedance_ohm",
            ):
                attributes.setdefault(optional_field, None)
        basis = str(attributes.get("impedance_basis", "")).lower()
        for parameter_id, value in attributes.items():
            if parameter_id in {"from_endpoint", "endpoint_from_id", "from_terminal", "to_endpoint", "endpoint_to_id", "to_terminal", "terminal_connectivity", "terminal_inventory", "canonical_equipment_type"}:
                continue
            metadata = dict(_PARAMETER_METADATA.get(parameter_id, {}))
            if element_type == "grids" and parameter_id in {
                "impedance_base_mva",
                "impedance_base_voltage_kv",
                "neutral_grounding_impedance_ohm",
            }:
                metadata["editable"] = True
                metadata["validation"] = {**dict(metadata.get("validation", {})), "nullable": True}
            if element_type in {"loads", "generators"} and parameter_id == "in_service":
                metadata["editable"] = True
            if element_type in {"lines", "cables"} and parameter_id == "in_service":
                # Line and Cable both expose typed Application update commands.
                # Keep service-state editing symmetric in the engineering inspector.
                metadata["editable"] = True
            if element_type == "cables" and parameter_id == "conductor_count" and attributes.get("conductor_system_summary") is not None:
                metadata["editable"] = False
                metadata["validation"] = {
                    **dict(metadata.get("validation", {})),
                    "reason": "Conductor count is owned by the explicit physical conductor inventory.",
                }
            if element_type == "capacitive_voltage_transformers" and parameter_id == "polarity":
                metadata["choices"] = tuple(value.value for value in CVTPolarity)
                metadata["datatype"] = "enum"
                metadata["editable"] = True
                metadata["derived"] = False
            if element_type in {
                "current_transformers",
                "potential_transformers",
                "capacitive_voltage_transformers",
            }:
                metadata["editable"] = parameter_id not in {"ratio", "voltage_ratio"}
                if parameter_id in {"ratio", "voltage_ratio"}:
                    metadata["derived"] = True
                    metadata["editable"] = False
            if element_type == "transformers" and parameter_id in {"r", "x", "b", "impedance_basis", "impedance_base_mva", "tap", "shift", "rate_mva", "in_service"}:
                metadata["editable"] = True
            if parameter_id in {"r", "x"}:
                metadata.setdefault("unit", "pu" if basis == "pu" else "ohm")
                metadata.setdefault("study_impact", True)
                metadata.setdefault("coupling_group", "transformer_impedance")
            elif parameter_id == "b":
                metadata.setdefault("unit", "pu" if basis == "pu" else "S")
                metadata.setdefault("study_impact", True)
                metadata.setdefault("coupling_group", "transformer_impedance")
            if parameter_id in {"r", "x", "b"} and basis:
                metadata["validation"] = {"depends_on": ("impedance_basis", "impedance_base_mva", "impedance_base_voltage_kv")}
            result.append(EngineeringParameterReadModel(
                parameter_id=parameter_id,
                value=value,
                unit=metadata.get("unit"),
                datatype=metadata.get("datatype", type(value).__name__),
                choices=tuple(metadata.get("choices", ())),
                editable=bool(metadata.get("editable", False)),
                derived=bool(metadata.get("derived", False)),
                validation=metadata.get("validation", {}),
                coupling_group=metadata.get("coupling_group"),
                topology_impact=bool(metadata.get("topology_impact", False)),
                study_impact=bool(metadata.get("study_impact", False)),
            ))
        return tuple(result)

    @staticmethod
    def _connectivity(model: Any) -> tuple[tuple[str, ...], tuple[tuple[str, str | None], ...]]:
        refs: list[str] = []
        terminal_connectivity: list[tuple[str, str | None]] = []
        terminals = getattr(model, "terminals", None)
        if terminals is not None:
            for terminal in terminals:
                role = getattr(terminal, "role", None) or getattr(terminal, "terminal_name", None)
                terminal_id = getattr(terminal, "id", None) or getattr(terminal, "terminal_id", None)
                endpoint = getattr(terminal, "endpoint", None)
                endpoint_id = getattr(endpoint, "id", None)
                if terminal_id is not None:
                    refs.append(str(terminal_id))
                if role is not None:
                    terminal_connectivity.append(
                        (str(role), None if endpoint_id is None else str(endpoint_id))
                    )
            canonical_refs = tuple(sorted(set(refs)))
            canonical_terminal_connectivity = tuple(sorted(
                terminal_connectivity,
                key=lambda item: (item[0], item[1] is not None, item[1] or ""),
            ))
            return canonical_refs, canonical_terminal_connectivity
        for attribute in ("from_terminal", "to_terminal", "terminal"):
            value = getattr(model, attribute, None)
            value_id = getattr(value, "id", None) if value is not None else None
            if value_id is not None:
                refs.append(str(value_id))
        # Branch endpoint order is semantic (from -> to), so retain it.
        return tuple(dict.fromkeys(refs)), ()

    @staticmethod
    def _terminal_inventory(model: Any) -> tuple[Mapping[str, Any], ...]:
        """Return detached canonical terminal identity/connectivity records."""
        records: list[Mapping[str, Any]] = []
        terminals = getattr(model, "terminals", None)
        if terminals is None:
            return ()
        for terminal in terminals:
            role_value = getattr(terminal, "role", None) or getattr(terminal, "terminal_name", None)
            terminal_id_value = getattr(terminal, "id", None) or getattr(terminal, "terminal_id", None)
            if role_value is None or terminal_id_value is None:
                continue
            endpoint = getattr(terminal, "endpoint", None)
            endpoint_id = getattr(endpoint, "id", None)
            record: dict[str, Any] = {
                "terminal_id": str(terminal_id_value),
                "terminal_role": str(role_value),
                "endpoint_id": None if endpoint_id is None else str(endpoint_id),
            }
            for field in ("phase", "phase_id", "conductor", "conductor_id"):
                value = getattr(terminal, field, None)
                if value is not None:
                    record[field] = value.value if hasattr(value, "value") else value
            records.append(record)
        return tuple(sorted(
            records,
            key=lambda item: (str(item["terminal_role"]), str(item["terminal_id"])),
        ))
    @staticmethod
    def _branch_endpoint_ids(model: Any) -> tuple[str | None, str | None]:
        def endpoint_id(terminal: Any) -> str | None:
            if terminal is None: return None
            endpoint = getattr(terminal, "endpoint", None); value = getattr(endpoint, "id", None)
            if value is not None: return str(value)
            terminal_value = getattr(terminal, "id", None); return None if terminal_value is None else str(terminal_value)
        return endpoint_id(getattr(model, "from_terminal", None)), endpoint_id(getattr(model, "to_terminal", None))

class ProtectionReadService:
    """Read adapter over authoritative physical Relays, optionally scoped by runtime configuration."""
    def __init__(self, source: Network | ProtectionSystem, decision_provider: Any | None = None) -> None:
        if not isinstance(source, (Network, ProtectionSystem)): raise TypeError("ProtectionReadService requires a Network or ProtectionSystem")
        if decision_provider is not None and not callable(decision_provider): raise TypeError("decision_provider must be callable.")
        self._source = source
        self._decision_provider = decision_provider
    def protection(self) -> ProtectionReadModel:
        return ProtectionReadModel(relays=tuple(self._to_read_model(relay, self._decision_provider) for relay in self._relays()))
    def relay(self, object_id: str) -> RelayReadModel:
        for relay in self._relays():
            if relay.id == object_id: return self._to_read_model(relay, self._decision_provider)
        raise KeyError(f"Relay '{object_id}' is not represented by the authoritative protection source")
    def _relays(self) -> tuple[Any, ...]:
        if isinstance(self._source, Network): return self._source.relays
        return self._source.relays()
    @staticmethod
    def _to_read_model(relay: Any, decision_provider: Any | None = None) -> RelayReadModel:
        bindings = tuple(
            RelayInputBindingReadModel(
                input_name=str(name),
                channel_id=None if getattr(channel, "id", None) is None else str(getattr(channel, "id")),
            )
            for name, channel in sorted(relay.input_channels.items())
        )
        provided = decision_provider(str(relay.id)) if decision_provider is not None else None
        if provided is None:
            element_decisions: tuple[ProtectionDecision, ...] = ()
        elif isinstance(provided, ProtectionDecision):
            element_decisions = (provided,)
        elif isinstance(provided, (tuple, list)):
            element_decisions = tuple(provided)
        else:
            raise TypeError(
                "Protection decision provider must return a ProtectionDecision, "
                "a sequence of decisions, or None."
            )
        # Preserve the legacy singular projection only when it is unambiguous.
        decision = element_decisions[0] if len(element_decisions) == 1 else None
        return RelayReadModel(
            object_id=str(relay.id),
            name=str(relay.name),
            relay_type=str(relay.type),
            function_type=str(relay.function_type),
            plugin_id=None if relay.plugin_id is None else str(relay.plugin_id),
            settings=relay.settings,
            in_service=bool(relay.in_service),
            enabled=bool(relay.enabled),
            blocked=bool(relay.blocked),
            picked_up=bool(relay.picked_up),
            tripped=bool(relay.tripped),
            input_channel_bindings=bindings,
            decision=decision,
            element_decisions=element_decisions,
        )

@dataclass(frozen=True, slots=True)
class ArchivedStudyResultReadModel:
    """Read-only archive row with stable execution identity and provenance."""

    record_id: UUID
    saved_at: str
    study_id: UUID
    project_id: str
    activation_generation: int
    source_revision: ProjectRevision
    study_type: str
    status: str
    message: str
    metadata: Any
    value: Any
    draft_document_id: str | None = None
    draft_snapshot_id: str | None = None
    draft_revision: int | None = None
    case_revision: int | None = None
    case_fingerprint: str | None = None
    integrity_status: str = "unverified"
    integrity_message: str = ""
    evidence_eligible: bool = False
    eligibility_reasons: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.evidence_eligible, bool):
            raise TypeError("evidence_eligible must be a boolean.")
        if not isinstance(self.eligibility_reasons, tuple) or any(
            not isinstance(reason, str) or not reason.strip()
            for reason in self.eligibility_reasons
        ):
            raise TypeError("eligibility_reasons must be a tuple of non-empty strings.")
        if self.evidence_eligible and self.eligibility_reasons:
            raise ValueError("Eligible archived Study Results cannot carry refusal reasons.")
        object.__setattr__(
            self, "eligibility_reasons",
            tuple(reason.strip() for reason in self.eligibility_reasons),
        )

    @property
    def transformer_earth_return(self) -> Any:
        """Winding-specific earth-return evidence from the archived canonical result."""
        evidence = _find_result_evidence(self.value, "transformer_earth_return")
        return _freeze(evidence) if isinstance(evidence, Mapping) else MappingProxyType({})

    @property
    def transformer_delta_loop_currents(self) -> Any:
        """Find internal-loop diagnostics inside detached result snapshots."""
        def find(value: Any, depth: int = 0) -> Any:
            if depth > 8:
                return ()
            if isinstance(value, Mapping):
                direct = value.get("transformer_delta_loop_currents")
                if direct is not None:
                    return direct
                for key in ("fields", "values", "short_circuit", "result", "value"):
                    nested = value.get(key)
                    if nested is not None:
                        found = find(nested, depth + 1)
                        if found:
                            return found
                return ()
            if isinstance(value, (tuple, list)):
                for item in value:
                    found = find(item, depth + 1)
                    if found:
                        return found
            return ()
        return find(self.value)


@dataclass(frozen=True, slots=True)
class StudyResultNumericDeltaReadModel:
    """One numerical difference whose physical unit and bases are identical."""

    path: str
    left_value: complex | float
    right_value: complex | float
    delta: complex | float
    unit: str
    base: tuple[Any, ...]


@dataclass(frozen=True, slots=True)
class TransientDiscontinuitySignalDeltaReadModel:
    """Pre/post values and deltas for one typed signal at an event boundary."""

    signal_id: str
    unit: str
    left_pre: float
    right_pre: float
    pre_delta: float
    left_post: float
    right_post: float
    post_delta: float


@dataclass(frozen=True, slots=True)
class TransientDiscontinuityDeltaReadModel:
    """Matched event boundary with separate pre-event and post-event deltas."""

    event_semantic_keys: tuple[tuple[Any, ...], ...]
    time_s: float
    left_pre_topology_revision: int | None
    right_pre_topology_revision: int | None
    left_post_topology_revision: int | None
    right_post_topology_revision: int | None
    signals: tuple[TransientDiscontinuitySignalDeltaReadModel, ...]


@dataclass(frozen=True, slots=True)
class TransientSemanticEventMatchReadModel:
    """One event pair matched by engineering operation, not run-local event ID."""

    semantic_key: tuple[Any, ...]
    left_event_id: str
    right_event_id: str
    event_time_s: float
    left_dispatch_time_s: float | None
    right_dispatch_time_s: float | None
    dispatch_delta_s: float | None
    transition_type: str
    target_kind: str
    target_id: str
    previous_state: Any
    new_state: Any


@dataclass(frozen=True, slots=True)
class TransientSignalDeltaReadModel:
    """Exact-grid per-signal transient delta; no interpolation or index pairing."""

    signal_id: str
    unit: str
    left_values: tuple[float, ...]
    right_values: tuple[float, ...]
    deltas: tuple[float, ...]

    def __post_init__(self) -> None:
        if not self.signal_id or not self.unit:
            raise ValueError("Transient signal delta identity and unit must be non-empty.")
        left = tuple(float(value) for value in self.left_values)
        right = tuple(float(value) for value in self.right_values)
        delta = tuple(float(value) for value in self.deltas)
        if not (len(left) == len(right) == len(delta)):
            raise ValueError("Transient signal delta arrays must have identical lengths.")
        if any(not math.isfinite(value) for values in (left, right, delta) for value in values):
            raise ValueError("Transient signal comparison values must be finite.")
        object.__setattr__(self, "left_values", left)
        object.__setattr__(self, "right_values", right)
        object.__setattr__(self, "deltas", delta)


@dataclass(frozen=True, slots=True)
class StudyResultComparisonReadModel:
    """Two-execution comparison with only base-compatible numeric deltas."""

    left: StudyResultReadModel | ArchivedStudyResultReadModel
    right: StudyResultReadModel | ArchivedStudyResultReadModel
    compatible: bool
    compatibility_message: str
    same_source_revision: bool
    same_activation_generation: bool
    numeric_deltas: tuple[StudyResultNumericDeltaReadModel, ...] = ()
    numeric_comparison_status: str = "NO_BASE_COMPATIBLE_VALUES"
    transient_signal_deltas: tuple[TransientSignalDeltaReadModel, ...] = ()
    transient_compatibility_diagnostics: tuple[str, ...] = ()
    transient_event_matches: tuple[TransientSemanticEventMatchReadModel, ...] = ()
    transient_discontinuity_deltas: tuple[TransientDiscontinuityDeltaReadModel, ...] = ()
    comparison_scope: str = "UNKNOWN"
    provenance_diagnostics: tuple[str, ...] = ()
    transformer_earth_return_deltas: tuple[Mapping[str, Any], ...] = ()


def _transformer_earth_return_comparison(
    left_value: Any, right_value: Any, *, allow_deltas: bool = True,
) -> tuple[Mapping[str, Any], ...]:
    """Compare winding evidence using physical identity, not archive mapping keys."""
    left_records = _find_result_evidence(left_value, "transformer_earth_return")
    right_records = _find_result_evidence(right_value, "transformer_earth_return")
    left_records = left_records if isinstance(left_records, Mapping) else {}
    right_records = right_records if isinstance(right_records, Mapping) else {}

    def number(value: Any) -> complex | None:
        if isinstance(value, bool):
            return None
        if isinstance(value, (int, float, complex)):
            result = complex(value)
            return result if math.isfinite(result.real) and math.isfinite(result.imag) else None
        if isinstance(value, Mapping):
            if value.get("$type") == "complex":
                try:
                    result = complex(float(value["real"]), float(value["imag"]))
                except (KeyError, TypeError, ValueError):
                    return None
                return result if math.isfinite(result.real) and math.isfinite(result.imag) else None
            if "real" in value and "imaginary" in value:
                try:
                    result = complex(float(value["real"]), float(value["imaginary"]))
                except (TypeError, ValueError):
                    return None
                return result if math.isfinite(result.real) and math.isfinite(result.imag) else None
        return None

    def get(mapping: Any, key: str, default: Any = None) -> Any:
        return mapping.get(key, default) if isinstance(mapping, Mapping) else default

    identity_fields = (
        "transformer_id", "winding", "neutral_terminal_label",
        "neutral_node_id", "earth_node_id",
    )

    def physical_identity(record: Any) -> tuple[Any, ...] | None:
        if not isinstance(record, Mapping):
            return None
        values = tuple(get(record, field) for field in identity_fields)
        if not all(value is not None and str(value).strip() for value in values):
            return None
        try:
            hash(values)
        except TypeError:
            return None
        return values

    left_items = list(left_records.items())
    right_items = list(right_records.items())
    unmatched_left = set(range(len(left_items)))
    unmatched_right = set(range(len(right_items)))
    pairs: list[tuple[Any, Any, Any, Any, str | None]] = []

    # First match unique, complete physical winding identities. Archive dictionary
    # keys are storage labels and may legitimately change between snapshots.
    left_by_identity: dict[tuple[Any, ...], list[int]] = {}
    right_by_identity: dict[tuple[Any, ...], list[int]] = {}
    for index, (_, record) in enumerate(left_items):
        identity = physical_identity(record)
        if identity is not None:
            left_by_identity.setdefault(identity, []).append(index)
    for index, (_, record) in enumerate(right_items):
        identity = physical_identity(record)
        if identity is not None:
            right_by_identity.setdefault(identity, []).append(index)
    ambiguous_left: set[int] = set()
    ambiguous_right: set[int] = set()
    for identity in set(left_by_identity) | set(right_by_identity):
        left_matches = left_by_identity.get(identity, ())
        right_matches = right_by_identity.get(identity, ())
        if len(left_matches) > 1 or len(right_matches) > 1:
            ambiguous_left.update(left_matches)
            ambiguous_right.update(right_matches)
            continue
        if len(left_matches) == 1 and len(right_matches) == 1:
            left_index, right_index = left_matches[0], right_matches[0]
            pairs.append((
                left_items[left_index][0], left_items[left_index][1],
                right_items[right_index][0], right_items[right_index][1], None,
            ))
            unmatched_left.discard(left_index)
            unmatched_right.discard(right_index)

    # For remaining records, a shared storage key is useful only as a diagnostic
    # pairing. If its physical identity changed, the result is explicitly withheld.
    right_by_key: dict[Any, list[int]] = {}
    for index in unmatched_right - ambiguous_right:
        right_by_key.setdefault(right_items[index][0], []).append(index)
    for left_index in sorted(unmatched_left - ambiguous_left):
        left_key, left_record = left_items[left_index]
        candidates = right_by_key.get(left_key, ())
        if len(candidates) == 1:
            right_index = candidates[0]
            right_key, right_record = right_items[right_index]
            pairs.append((left_key, left_record, right_key, right_record, None))
            unmatched_left.discard(left_index)
            unmatched_right.discard(right_index)
            right_by_key[left_key] = []

    for index in sorted(unmatched_left):
        key, record = left_items[index]
        status = "AMBIGUOUS_WINDING_IDENTITY" if index in ambiguous_left else "WINDING_REMOVED"
        pairs.append((key, record, None, None, status))
    for index in sorted(unmatched_right):
        key, record = right_items[index]
        status = "AMBIGUOUS_WINDING_IDENTITY" if index in ambiguous_right else "WINDING_ADDED"
        pairs.append((None, None, key, record, status))

    comparisons: list[Mapping[str, Any]] = []
    for left_key, left, right_key, right, one_sided_status in sorted(
        pairs, key=lambda item: (str(item[0] if item[0] is not None else item[2]), str(item[0]), str(item[2]))
    ):
        winding_id = left_key if left_key is not None else right_key
        if one_sided_status is not None or not isinstance(left, Mapping) or not isinstance(right, Mapping):
            identity_source = left if isinstance(left, Mapping) else right
            status = one_sided_status or "WINDING_EVIDENCE_MISSING"
            comparisons.append(MappingProxyType({
                "winding_id": str(winding_id),
                "left_winding_key": None if left_key is None else str(left_key),
                "right_winding_key": None if right_key is None else str(right_key),
                "transformer_id": get(identity_source, "transformer_id"),
                "winding": get(identity_source, "winding"),
                "status": status,
                "configuration_status": status,
                "evidence_disposition": (
                    "AMBIGUOUS" if status == "AMBIGUOUS_WINDING_IDENTITY"
                    else "LEFT_ONLY" if left is not None
                    else "RIGHT_ONLY"
                ),
                "physical_identity_complete": physical_identity(identity_source) is not None,
                "ambiguous_identity": status == "AMBIGUOUS_WINDING_IDENTITY",
                "electrode_configuration_changed": False,
                "return_topology_changed": False,
                "return_path_configuration_changed": False,
                "operating_values_comparable": False,
                "basis_compatible": False,
                "left": left,
                "right": right,
            }))
            continue

        left_electrode, right_electrode = get(left, "electrode", {}), get(right, "electrode", {})
        left_return, right_return = get(left, "earth_return", {}), get(right, "earth_return", {})
        left_segments = tuple(get(left_return, "earth_return_segments", ()) or ())
        right_segments = tuple(get(right_return, "earth_return_segments", ()) or ())

        def segment_topology(segments: tuple[Any, ...]) -> tuple[Any, ...]:
            return tuple(
                (get(segment, "connection_id"), get(segment, "from_node_id"), get(segment, "to_node_id"))
                for segment in segments
            )

        def segment_configuration(segments: tuple[Any, ...]) -> tuple[Any, ...]:
            return tuple(
                (get(segment, "connection_id"), get(segment, "source_reference"), get(segment, "impedance_ohm"))
                for segment in segments
            )

        electrode_basis_left = (
            get(left_electrode, "connection_id"), get(left_electrode, "source_reference"),
            get(left_electrode, "impedance_ohm"),
        )
        electrode_basis_right = (
            get(right_electrode, "connection_id"), get(right_electrode, "source_reference"),
            get(right_electrode, "impedance_ohm"),
        )
        return_topology_left = segment_topology(left_segments)
        return_topology_right = segment_topology(right_segments)
        return_configuration_left = segment_configuration(left_segments)
        return_configuration_right = segment_configuration(right_segments)
        winding_identity_compatible = (
            physical_identity(left) is not None
            and physical_identity(left) == physical_identity(right)
        )
        electrode_configuration_changed = electrode_basis_left != electrode_basis_right
        return_topology_changed = return_topology_left != return_topology_right
        return_path_configuration_changed = return_configuration_left != return_configuration_right
        reconciled = (
            str(get(left, "status", "")).upper() == "RECONCILED"
            and str(get(right, "status", "")).upper() == "RECONCILED"
        )
        basis_compatible = (
            allow_deltas and reconciled and winding_identity_compatible
            and not electrode_configuration_changed and not return_topology_changed
            and not return_path_configuration_changed
            and bool(electrode_basis_left[0]) and bool(return_topology_left)
        )
        if not allow_deltas:
            structural_status = "EXECUTION_NOT_ELIGIBLE"
        elif not reconciled:
            structural_status = "UNRECONCILED_EVIDENCE"
        elif not winding_identity_compatible:
            structural_status = "WINDING_IDENTITY_CHANGED"
        elif electrode_configuration_changed and return_topology_changed:
            structural_status = "ELECTRODE_AND_RETURN_TOPOLOGY_CHANGED"
        elif electrode_configuration_changed and return_path_configuration_changed:
            structural_status = "ELECTRODE_AND_RETURN_PATH_CONFIGURATION_CHANGED"
        elif electrode_configuration_changed:
            structural_status = "ELECTRODE_CONFIGURATION_CHANGED"
        elif return_topology_changed:
            structural_status = "RETURN_TOPOLOGY_CHANGED"
        elif return_path_configuration_changed:
            structural_status = "RETURN_PATH_CONFIGURATION_CHANGED"
        elif not electrode_basis_left[0] or not return_topology_left:
            structural_status = "GROUNDING_BASIS_INCOMPLETE"
        else:
            structural_status = "BASE_COMPATIBLE"
        item: dict[str, Any] = {
            "winding_id": str(winding_id),
            "left_winding_key": str(left_key),
            "right_winding_key": str(right_key),
            "transformer_id": get(left, "transformer_id"),
            "winding": get(left, "winding"),
            "status": structural_status,
            "configuration_status": structural_status,
            "evidence_disposition": (
                "KEY_PAIRED_IDENTITY_CHANGED"
                if not winding_identity_compatible
                else "MATCHED_PHYSICAL_IDENTITY"
            ),
            "physical_identity_complete": winding_identity_compatible,
            "ambiguous_identity": False,
            "electrode_configuration_changed": electrode_configuration_changed,
            "return_topology_changed": return_topology_changed,
            "return_path_configuration_changed": return_path_configuration_changed,
            "operating_values_comparable": basis_compatible,
            "basis_compatible": basis_compatible,
            "left": left,
            "right": right,
            "left_current_residual_a": get(left, "current_reconciliation_residual_a"),
            "right_current_residual_a": get(right, "current_reconciliation_residual_a"),
            "left_earth_node_kcl": get(left, "earth_node_kcl"),
            "right_earth_node_kcl": get(right, "earth_node_kcl"),
        }
        if basis_compatible:
            for name, left_source, right_source, field in (
                ("electrode_current_delta_a", left_electrode, right_electrode, "current_leaving_neutral_a"),
                ("electrode_voltage_drop_delta_v", left_electrode, right_electrode, "voltage_drop_v"),
                ("earth_return_voltage_drop_delta_v", left_return, right_return, "voltage_drop_v"),
            ):
                left_number, right_number = number(get(left_source, field)), number(get(right_source, field))
                item[name] = None if left_number is None or right_number is None else right_number - left_number
            segment_deltas = []
            for left_segment, right_segment in zip(left_segments, right_segments):
                left_current, right_current = number(get(left_segment, "current_a")), number(get(right_segment, "current_a"))
                left_drop, right_drop = number(get(left_segment, "voltage_drop_v")), number(get(right_segment, "voltage_drop_v"))
                segment_deltas.append(MappingProxyType({
                    "connection_id": get(left_segment, "connection_id"),
                    "current_delta_a": None if left_current is None or right_current is None else right_current - left_current,
                    "voltage_drop_delta_v": None if left_drop is None or right_drop is None else right_drop - left_drop,
                    "left_voltage_drop_residual_v": get(left_segment, "voltage_drop_residual_v"),
                    "right_voltage_drop_residual_v": get(right_segment, "voltage_drop_residual_v"),
                }))
            item["segment_deltas"] = tuple(segment_deltas)
        comparisons.append(MappingProxyType(item))
    return tuple(comparisons)

def _study_result_numeric_observations(value: Any) -> dict[str, tuple[complex | float, str, tuple[Any, ...]]]:
    """Extract only solver values whose unit and engineering bases are explicit."""
    observations: dict[str, tuple[complex | float, str, tuple[Any, ...]]] = {}
    ambiguous_observations: set[str] = set()
    visited = 0

    def add_observation(
        identity: str,
        observation: tuple[complex | float, str, tuple[Any, ...]],
    ) -> None:
        # Duplicate physical identities are ambiguous; never let traversal
        # order silently choose which value participates in a comparison.
        if identity in ambiguous_observations:
            return
        if identity in observations:
            observations.pop(identity, None)
            ambiguous_observations.add(identity)
            return
        observations[identity] = observation

    def visit(item: Any, path: str, depth: int) -> None:
        nonlocal visited
        if depth > 12 or visited >= 20000 or item is None:
            return
        visited += 1
        if isinstance(item, PowerFlowResult):
            # Both a stable solver snapshot and stable bus identities are
            # mandatory. Positional fallback would silently pair different
            # buses when the result's ordering changes.
            if item.snapshot_id is None or not item.bus_ids:
                return
            for bus_id, magnitude, angle in zip(item.bus_ids, item.voltage_magnitudes, item.voltage_angles):
                prefix = f"bus:{bus_id!r}"
                add_observation(
                    f"{prefix}.voltage_magnitude",
                    (magnitude, "p.u.", (item.snapshot_id,)),
                )
                add_observation(
                    f"{prefix}.voltage_angle",
                    (angle, "deg", (item.snapshot_id,)),
                )
            return
        if isinstance(item, ShortCircuitConductorCurrent):
            # Match by physical conductor/terminal identity, never by collection
            # position. Topology revision is part of the comparison base so a
            # conductor record from a different topology cannot be paired.
            identity = (
                item.equipment_id,
                item.terminal_role,
                item.conductor_id,
                item.bus_id,
                item.phase_or_sequence,
            )
            observation_path = f"conductor:{identity!r}"
            base = (
                item.base_mva,
                item.voltage_base_kv,
                item.topology_revision,
                item.phase_or_sequence,
                item.reference_direction,
                item.current_units,
            )
            add_observation(
                f"{observation_path}.current",
                (item.current, "p.u.", base),
            )
            return
        if isinstance(item, ShortCircuitTransformerDeltaLoopCurrent):
            # A transformer may contain multiple loops and winding records.
            # Include all physical identifiers in the key; direction and
            # current base are also required to agree before calculating delta.
            identity = (item.transformer_id, item.loop_id, item.winding)
            observation_path = f"transformer_delta_loop:{identity!r}"
            base = (
                item.base_mva,
                item.voltage_base_kv,
                item.current_base_a,
                item.positive_direction,
            )
            add_observation(
                f"{observation_path}.current_a",
                (item.current_a, "A", base),
            )
            add_observation(
                f"{observation_path}.current_pu",
                (item.current_pu, "p.u.", base),
            )
            return
        if isinstance(item, Mapping):
            for key, nested in item.items():
                visit(nested, f"{path}.{key}", depth + 1)
            return
        if isinstance(item, (tuple, list)):
            for index, nested in enumerate(item):
                visit(nested, f"{path}[{index}]", depth + 1)
            return
        if is_dataclass(item) and not isinstance(item, type):
            for descriptor in fields(item):
                visit(getattr(item, descriptor.name), f"{path}.{descriptor.name}", depth + 1)

    visit(value, "result", 0)
    return observations


class StudyReadService:
    """Canonical Application read boundary for live and archived study results.

    The service adapts the existing StudyService and StudyResultArchive. It
    performs no execution, mutation, numerical reinterpretation or measurement
    generation. Archived values remain detached snapshots.
    """

    def __init__(
        self,
        studies: Any,
        archive: Any | None = None,
        *,
        draft_version_provider: Callable[[str], tuple[str, int] | None] | None = None,
        study_case_provider: Callable[[UUID], Any | None] | None = None,
    ) -> None:
        if studies is None or not callable(getattr(studies, "get_result", None)):
            raise TypeError("studies must provide get_result().")
        if not callable(getattr(studies, "results", None)):
            raise TypeError("studies must provide results().")
        if draft_version_provider is not None and not callable(draft_version_provider):
            raise TypeError("draft_version_provider must be callable or None.")
        if study_case_provider is not None and not callable(study_case_provider):
            raise TypeError("study_case_provider must be callable or None.")
        self._studies = studies
        self._archive = None
        self._draft_version_provider = draft_version_provider
        self._study_case_provider = study_case_provider
        self.configure_archive(archive)

    def configure_archive(self, archive: Any | None) -> None:
        if archive is not None and not callable(getattr(archive, "load_all", None)):
            raise TypeError("archive must provide load_all().")
        if archive is not None and not callable(getattr(archive, "load_latest", None)):
            raise TypeError("archive must provide load_latest().")
        if archive is not None and not callable(getattr(archive, "load_record", None)):
            raise TypeError("archive must provide load_record() for individual execution retrieval.")
        self._archive = archive

    @staticmethod
    def _to_read_model(
        result: Any,
        *,
        current_project_id: str | None = None,
        current_activation_generation: int | None = None,
        current_revision: ProjectRevision | None = None,
        current_draft_version: tuple[str, int] | None = None,
        current_study_case: Any | None = None,
    ) -> StudyResultReadModel | None:
        if result is None:
            return None
        source_revision = result.source_revision
        current = (
            current_project_id is not None
            and current_activation_generation is not None
            and current_revision is not None
            and result.project_id == current_project_id
            and result.activation_generation == current_activation_generation
            and source_revision.matches_study_state(current_revision)
        )
        if result.draft_snapshot_id is not None:
            current = current and current_draft_version == (
                result.draft_snapshot_id,
                result.draft_revision,
            )
        manifest = getattr(result, "execution_manifest", None)
        case_revision = getattr(manifest, "case_revision", None)
        case_fingerprint = getattr(manifest, "case_fingerprint", None)
        current_case_revision = getattr(current_study_case, "case_revision", None)
        current_case_fingerprint = getattr(current_study_case, "case_fingerprint", None)
        case_current = (
            case_revision is not None and case_fingerprint is not None
            and current_case_revision is not None and current_case_fingerprint is not None
            and case_revision == current_case_revision
            and case_fingerprint == current_case_fingerprint
        )
        current = bool(current and case_current)
        evidence_eligible, eligibility_reasons = study_evidence_eligibility(
            status=result.status, metadata=result.metadata, current=bool(current),
            case_revision=case_revision, case_fingerprint=case_fingerprint,
            current_case_revision=current_case_revision,
            current_case_fingerprint=current_case_fingerprint,
        )
        if str(result.study_type).strip().casefold() == "protection":
            protection_status = getattr(result.value, "status", None)
            if protection_status != "evaluated":
                evidence_eligible = False
                eligibility_reasons = tuple(eligibility_reasons) + (
                    "PROTECTION_STUDY_ENGINEERING_EVIDENCE_INCOMPLETE",
                )
        return StudyResultReadModel(
            study_id=result.study_id,
            project_id=result.project_id,
            activation_generation=result.activation_generation,
            source_revision=source_revision,
            study_type=result.study_type,
            status=result.status,
            value=result.value,
            message=result.message,
            metadata=result.metadata,
            current=current,
            evidence_eligible=evidence_eligible,
            eligibility_reasons=eligibility_reasons,
            draft_document_id=result.draft_document_id,
            draft_snapshot_id=result.draft_snapshot_id,
            draft_revision=result.draft_revision,
            case_revision=case_revision,
            case_fingerprint=case_fingerprint,
        )

    @staticmethod
    def _archived_to_read_model(record: Any) -> ArchivedStudyResultReadModel:
        result = record.result
        manifest = getattr(result, "execution_manifest", None)
        case_revision = getattr(manifest, "case_revision", None)
        case_fingerprint = getattr(manifest, "case_fingerprint", None)
        metadata = result.metadata if isinstance(result.metadata, Mapping) else {}
        eligibility_reasons: list[str] = []
        if result.status != "completed":
            eligibility_reasons.append(
                f"EXECUTION_NOT_COMPLETED:{result.status or 'unknown'}"
            )
        if metadata.get("result_discarded") is True:
            eligibility_reasons.append("RESULT_DISCARDED")
        if metadata.get("draft_snapshot_stale") is True:
            eligibility_reasons.append("DRAFT_SNAPSHOT_STALE")
        if manifest is None:
            eligibility_reasons.append("STUDY_EXECUTION_MANIFEST_UNAVAILABLE")
        else:
            manifest_identity = (
                getattr(manifest, "study_id", None),
                getattr(manifest, "project_id", None),
                getattr(manifest, "activation_generation", None),
                getattr(manifest, "study_type", None),
                getattr(manifest, "source_revision", None),
            )
            result_identity = (
                result.study_id,
                result.project_id,
                result.activation_generation,
                result.study_type,
                result.source_revision,
            )
            if manifest_identity != result_identity:
                eligibility_reasons.append("STUDY_EXECUTION_MANIFEST_IDENTITY_MISMATCH")
        # StudyCaseDefinition.study_id is the stable Study Case identity. The
        # execution manifest must bind that same identity to the archived result.
        if manifest is None or case_revision is None or case_fingerprint is None:
            eligibility_reasons.append("STUDY_CASE_PROVENANCE_UNAVAILABLE")
        elif (
            isinstance(case_revision, bool)
            or not isinstance(case_revision, int)
            or case_revision < 1
            or not isinstance(case_fingerprint, str)
            or len(case_fingerprint) != 64
            or any(character not in "0123456789abcdef" for character in case_fingerprint)
            or getattr(manifest, "study_id", None) != result.study_id
        ):
            eligibility_reasons.append("STUDY_CASE_PROVENANCE_INVALID")
        return ArchivedStudyResultReadModel(
            record_id=record.record_id,
            saved_at=record.saved_at,
            study_id=result.study_id,
            project_id=result.project_id,
            activation_generation=result.activation_generation,
            source_revision=result.source_revision,
            study_type=result.study_type,
            status=result.status,
            message=result.message,
            metadata=result.metadata,
            value=result.value,
            draft_document_id=result.draft_document_id,
            draft_snapshot_id=result.draft_snapshot_id,
            draft_revision=result.draft_revision,
            case_revision=case_revision,
            case_fingerprint=case_fingerprint,
            evidence_eligible=not eligibility_reasons,
            eligibility_reasons=tuple(eligibility_reasons),
        )

    @staticmethod
    def _select_transient_sample_indices(
        time_source: Any,
        discontinuities: Any,
        *,
        start_index: int,
        end_index: int,
        max_display_samples: int | None,
    ) -> tuple[int, ...]:
        count = end_index - start_index
        if max_display_samples is None:
            return tuple(range(start_index, end_index))
        if (
            isinstance(max_display_samples, bool)
            or not isinstance(max_display_samples, int)
            or max_display_samples <= 0
            or max_display_samples > 10000
        ):
            raise ValueError("max_display_samples must be an integer from 1 through 10000 or None.")
        if count <= max_display_samples:
            return tuple(range(start_index, end_index))
        pinned = {start_index, end_index - 1}
        for record in discontinuities or ():
            boundary_time = getattr(record, "time", None)
            if boundary_time is None or not math.isfinite(float(boundary_time)):
                continue
            if count == 0:
                continue
            position = bisect_left(time_source, float(boundary_time), start_index, end_index)
            candidates = [
                candidate for candidate in (position - 1, position)
                if start_index <= candidate < end_index
            ]
            if candidates:
                nearest = min(
                    candidates,
                    key=lambda candidate: abs(float(time_source[candidate]) - float(boundary_time)),
                )
                pinned.add(nearest)
        if len(pinned) > max_display_samples:
            raise ValueError(
                "The requested transient display bound is smaller than the number of "
                "required trajectory endpoints and event-discontinuity anchors."
            )
        selected = set(pinned)
        slots = max_display_samples - len(selected)
        if slots:
            span = max(0, count - 1)
            for index in range(slots):
                candidate = (
                    start_index
                    if slots == 1
                    else start_index + round(index * span / (slots - 1))
                )
                selected.add(candidate)
            if len(selected) < max_display_samples:
                for candidate in range(start_index, end_index):
                    selected.add(candidate)
                    if len(selected) >= max_display_samples:
                        break
        return tuple(sorted(selected))

    @staticmethod
    def _transient_presentation(
        row: Any,
        *,
        historical: bool,
        record_id: UUID | None = None,
        saved_at: str | None = None,
        sample_start_index: int = 0,
        sample_end_index: int | None = None,
        max_display_samples: int | None = 2000,
        max_exact_window_samples: int | None = None,
    ) -> TransientResultPresentationReadModel | None:
        value = getattr(row, "value", None)
        transient_fields: Mapping[str, Any] | None = None
        if isinstance(value, TransientStabilityResult):
            transient_fields = {
                "time": value.time,
                "states": value.states,
                "terminal_voltages": value.terminal_voltages,
                "electrical_powers": value.electrical_powers,
                "branch_currents": value.branch_currents,
                "switch_states": value.switch_states,
                "switch_availability_states": value.switch_availability_states,
                "conductor_temperatures": value.conductor_temperatures,
                "events": value.events,
                "algebraic_quality": value.algebraic_quality,
                "discontinuities": value.discontinuities,
                "provenance": value.provenance,
            }
        elif isinstance(value, Mapping) and value.get("$dataclass") == (
            f"{TransientStabilityResult.__module__}.{TransientStabilityResult.__qualname__}"
        ):
            # Schema-v1 archive records deliberately retain their historical
            # generic-dataclass mapping semantics. Adapt the known payload
            # shape here without mutating/retyping the archived source record.
            candidate = value.get("fields")
            if not isinstance(candidate, Mapping):
                raise ValueError("Legacy transient result mapping has no canonical fields object.")
            transient_fields = candidate
        else:
            return None

        time_source = transient_fields.get("time", ())
        raw_states = transient_fields.get("states", ())
        voltage_source = transient_fields.get("terminal_voltages", ())
        power_source = transient_fields.get("electrical_powers", ())
        branch_current_source = transient_fields.get("branch_currents", ())
        switch_state_source = transient_fields.get("switch_states", ())
        switch_availability_source = transient_fields.get("switch_availability_states", ())
        conductor_temperature_source = transient_fields.get("conductor_temperatures", ())
        raw_discontinuities = transient_fields.get("discontinuities", ())
        source_sample_count = len(time_source)
        if (
            isinstance(sample_start_index, bool)
            or not isinstance(sample_start_index, int)
            or sample_start_index < 0
            or sample_start_index > source_sample_count
        ):
            raise ValueError("Transient sample_start_index is outside the authoritative trajectory.")
        sample_end = source_sample_count if sample_end_index is None else sample_end_index
        if (
            isinstance(sample_end, bool)
            or not isinstance(sample_end, int)
            or sample_end < sample_start_index
            or sample_end > source_sample_count
        ):
            raise ValueError("Transient sample_end_index is outside the authoritative trajectory.")
        if max_exact_window_samples is not None and (
            isinstance(max_exact_window_samples, bool)
            or not isinstance(max_exact_window_samples, int)
            or max_exact_window_samples <= 0
        ):
            raise ValueError("max_exact_window_samples must be a positive integer or None.")
        if (
            max_exact_window_samples is not None
            and sample_end - sample_start_index > max_exact_window_samples
        ):
            raise ValueError(
                f"Exact transient sample windows are limited to {max_exact_window_samples} source samples per query."
            )
        previous_time = None
        for source_index in range(source_sample_count):
            source_time = float(time_source[source_index])
            if not math.isfinite(source_time) or (
                previous_time is not None and source_time <= previous_time
            ):
                raise ValueError("Transient source time samples must be finite and strictly increasing.")
            previous_time = source_time
        source_time_start = None if source_sample_count == 0 else float(time_source[0])
        source_time_end = None if source_sample_count == 0 else float(time_source[-1])
        sample_count = source_sample_count
        if len(raw_states) != sample_count:
            raise ValueError("Transient time and state sample counts must match exactly.")
        if len(voltage_source) != sample_count or len(power_source) != sample_count:
            raise ValueError("Transient time, voltage and electrical-power sample counts must match exactly.")
        for channel_name, channel_source in (
            ("branch-current", branch_current_source),
            ("switch-state", switch_state_source),
            ("switch-availability", switch_availability_source),
            ("conductor-temperature", conductor_temperature_source),
        ):
            if channel_source and len(channel_source) != sample_count:
                raise ValueError(f"Transient time and {channel_name} sample counts must match exactly.")

        def validate_mapping_identity(channel_name: str, channel_source: Any) -> None:
            if not channel_source or sample_count == 0:
                return
            expected_identity = set(channel_source[0])
            for source_index in range(sample_count):
                if set(channel_source[source_index]) != expected_identity:
                    raise ValueError(
                        f"Transient {channel_name} identities changed at source sample {source_index}."
                    )

        for channel_name, channel_source in (
            ("terminal-voltage", voltage_source),
            ("electrical-power", power_source),
            ("branch-current", branch_current_source),
            ("switch-state", switch_state_source),
            ("switch-availability", switch_availability_source),
            ("conductor-temperature", conductor_temperature_source),
        ):
            validate_mapping_identity(channel_name, channel_source)

        source_indices = StudyReadService._select_transient_sample_indices(
            time_source,
            raw_discontinuities,
            start_index=sample_start_index,
            end_index=sample_end,
            max_display_samples=max_display_samples,
        )
        time_s = tuple(float(time_source[index]) for index in source_indices)
        voltage_samples = tuple(dict(voltage_source[index]) for index in source_indices)
        power_samples = tuple(dict(power_source[index]) for index in source_indices)
        # These channels are optional in older and partial transient results.
        # Keep absent channels empty instead of indexing a missing source.
        branch_current_samples = (
            tuple(dict(branch_current_source[index]) for index in source_indices)
            if branch_current_source is not None and len(branch_current_source) > 0
            else ()
        )
        switch_state_samples = (
            tuple(dict(switch_state_source[index]) for index in source_indices)
            if switch_state_source is not None and len(switch_state_source) > 0
            else ()
        )
        switch_availability_samples = (
            tuple(dict(switch_availability_source[index]) for index in source_indices)
            if switch_availability_source is not None and len(switch_availability_source) > 0
            else ()
        )
        conductor_temperature_samples = (
            tuple(dict(conductor_temperature_source[index]) for index in source_indices)
            if conductor_temperature_source is not None and len(conductor_temperature_source) > 0
            else ()
        )
        display_sample_count = len(source_indices)
        signals: list[TransientSignalReadModel] = []

        # State column labels are authored by the solver from its global
        # MultiMachineSystem state layout. Legacy results without descriptors
        # remain fully inspectable through explicit unlabeled State N signals.
        provenance_source = transient_fields.get("provenance", {})
        if not isinstance(provenance_source, Mapping):
            raise ValueError("Transient solver provenance must be a mapping.")
        state_descriptors = provenance_source.get("state_signals", ())
        if getattr(raw_states, "ndim", None) == 2:
            state_width = int(raw_states.shape[1])
        elif len(raw_states):
            state_width = len(raw_states[0])
        else:
            state_width = 0
        if len(raw_states) != sample_count:
            raise ValueError("Transient time and state sample counts must match exactly.")
        if any(len(sample) != state_width for sample in raw_states):
            raise ValueError("Transient state rows must retain a consistent column width.")
        if len(voltage_samples) != display_sample_count or len(power_samples) != display_sample_count:
            raise ValueError("Displayed transient time, voltage and electrical-power samples must align exactly.")
        for channel_name, samples in (("branch-current", branch_current_samples), ("switch-state", switch_state_samples), ("switch-availability", switch_availability_samples)):
            if samples and len(samples) != display_sample_count:
                raise ValueError(f"Displayed transient time and {channel_name} samples must align exactly.")
        if state_descriptors:
            if not isinstance(state_descriptors, (tuple, list)):
                raise ValueError("Transient solver state_signals provenance must be an ordered sequence.")
            descriptors = []
            for descriptor in state_descriptors:
                if not isinstance(descriptor, Mapping):
                    raise ValueError("Transient state signal descriptor must be a mapping.")
                global_index = descriptor.get("global_index")
                if (
                    isinstance(global_index, bool)
                    or not isinstance(global_index, int)
                    or global_index < 0
                    or global_index >= state_width
                ):
                    raise ValueError("Transient state signal descriptor has an invalid global_index.")
                descriptors.append(descriptor)
            indices = tuple(int(item["global_index"]) for item in descriptors)
            if len(indices) != len(set(indices)) or set(indices) != set(range(state_width)):
                raise ValueError("Transient state signal descriptors must cover every state column exactly once.")
        else:
            descriptors = tuple(
                {
                    "signal_id": f"state:{index}",
                    "global_index": index,
                    "label": f"State {index} (unlabeled)",
                    "state_name": f"state_{index}",
                    "unit": "unknown",
                    "machine_id": None,
                }
                for index in range(state_width)
            )

        for descriptor in descriptors:
            index = int(descriptor["global_index"])
            signals.append(TransientSignalReadModel(
                signal_id=str(descriptor.get("signal_id") or f"state:{index}"),
                label=str(descriptor.get("label") or f"State {index}"),
                quantity=str(descriptor.get("state_name") or f"state_{index}"),
                unit=str(descriptor.get("unit") or "unknown"),
                values=tuple(float(raw_states[source_index][index]) for source_index in source_indices),
                source_indices=source_indices,
                machine_id=(
                    None if descriptor.get("machine_id") is None
                    else str(descriptor.get("machine_id"))
                ),
            ))

        bus_ids: tuple[str, ...] = ()
        if voltage_samples:
            bus_ids = tuple(sorted(str(bus_id) for bus_id in voltage_samples[0]))
            expected = set(bus_ids)
            for sample_index, sample in enumerate(voltage_samples):
                if set(sample) != expected:
                    raise ValueError(
                        f"Transient terminal-voltage Bus identities changed at sample {sample_index}; "
                        "the Application read model will not reorder or silently fill missing samples."
                    )
        for bus_id in bus_ids:
            signals.extend((
                TransientSignalReadModel(
                    signal_id=f"voltage:{bus_id}:real",
                    label=f"{bus_id} — Re(V)",
                    quantity="terminal_voltage_real",
                    unit="p.u.",
                    values=tuple(float(sample[bus_id].real) for sample in voltage_samples),
                    source_indices=source_indices,
                    bus_id=bus_id,
                    component="real",
                ),
                TransientSignalReadModel(
                    signal_id=f"voltage:{bus_id}:imag",
                    label=f"{bus_id} — Im(V)",
                    quantity="terminal_voltage_imag",
                    unit="p.u.",
                    values=tuple(float(sample[bus_id].imag) for sample in voltage_samples),
                    source_indices=source_indices,
                    bus_id=bus_id,
                    component="imag",
                ),
            ))

        machine_ids: tuple[str, ...] = ()
        if power_samples:
            machine_ids = tuple(sorted(str(machine_id) for machine_id in power_samples[0]))
            expected = set(machine_ids)
            for sample_index, sample in enumerate(power_samples):
                if set(sample) != expected:
                    raise ValueError(
                        f"Transient electrical-power machine identities changed at sample {sample_index}; "
                        "the Application read model will not reorder or silently fill missing samples."
                    )
        for machine_id in machine_ids:
            for component_index, component, label in (
                (0, "active_power", "P"),
                (1, "reactive_power", "Q"),
            ):
                values = []
                for sample_index, sample in enumerate(power_samples):
                    pair = sample[machine_id]
                    if not isinstance(pair, (tuple, list)) or len(pair) != 2:
                        raise ValueError(
                            f"Transient electrical-power sample {sample_index} for machine '{machine_id}' "
                            "must contain exactly P and Q."
                        )
                    values.append(float(pair[component_index]))
                signals.append(TransientSignalReadModel(
                    signal_id=f"power:{machine_id}:{component}",
                    label=f"{machine_id} — {label}",
                    quantity=component,
                    unit="p.u.",
                    values=tuple(values),
                    source_indices=source_indices,
                    machine_id=machine_id,
                    component=component,
                ))

        if branch_current_samples:
            branch_ids = tuple(sorted(str(branch_id) for branch_id in branch_current_samples[0]))
            expected_branch_ids = set(branch_ids)
            for sample_index, sample in enumerate(branch_current_samples):
                if set(sample) != expected_branch_ids:
                    raise ValueError(f"Transient branch-current identities changed at sample {sample_index}.")
            for branch_id in branch_ids:
                for terminal_index, terminal in ((0, "from"), (1, "to")):
                    for component, label, getter in (
                        ("real", "Re(I)", lambda value: value.real),
                        ("imag", "Im(I)", lambda value: value.imag),
                        ("magnitude", "|I|", abs),
                    ):
                        values = []
                        for sample_index, sample in enumerate(branch_current_samples):
                            pair = sample[branch_id]
                            if not isinstance(pair, (tuple, list)) or len(pair) != 2:
                                raise ValueError(f"Transient branch current '{branch_id}' sample {sample_index} must contain two terminal currents.")
                            values.append(float(getter(complex(pair[terminal_index]))))
                        signals.append(TransientSignalReadModel(
                            signal_id=f"branch_current:{branch_id}:{terminal}:{component}",
                            label=f"{branch_id} — {terminal.title()} {label}",
                            quantity="branch_current",
                            unit="p.u.",
                            values=tuple(values),
                            source_indices=source_indices,
                            equipment_id=branch_id,
                            component=f"{terminal}_{component}",
                        ))
        if switch_state_samples:
            switch_ids = tuple(sorted(str(switch_id) for switch_id in switch_state_samples[0]))
            expected_switch_ids = set(switch_ids)
            if not switch_availability_samples or any(set(sample) != expected_switch_ids for sample in switch_availability_samples):
                raise ValueError("Transient switch availability channels must cover every recorded switch sample.")
            for sample_index, (sample, availability_sample) in enumerate(zip(switch_state_samples, switch_availability_samples)):
                if set(sample) != expected_switch_ids or any(type(value) is not bool for value in sample.values()):
                    raise ValueError(f"Transient switch conduction identities/states are invalid at sample {sample_index}.")
                if set(availability_sample) != expected_switch_ids or any(type(value) is not bool for value in availability_sample.values()):
                    raise ValueError(f"Transient switch availability identities/states are invalid at sample {sample_index}.")
            for switch_id in switch_ids:
                signals.append(TransientSignalReadModel(
                    signal_id=f"switch:{switch_id}:conduction",
                    label=f"{switch_id} — Conduction state",
                    quantity="switch_conduction_state",
                    unit="bool",
                    values=tuple(1.0 if sample[switch_id] else 0.0 for sample in switch_state_samples),
                    source_indices=source_indices,
                    equipment_id=switch_id,
                    component="discrete",
                ))
                signals.append(TransientSignalReadModel(
                    signal_id=f"switch:{switch_id}:availability",
                    label=f"{switch_id} — Availability",
                    quantity="switch_availability_state",
                    unit="bool",
                    values=tuple(1.0 if sample[switch_id] else 0.0 for sample in switch_availability_samples),
                    source_indices=source_indices,
                    equipment_id=switch_id,
                    component="discrete",
                ))

        if conductor_temperature_samples:
            if len(conductor_temperature_samples) != display_sample_count:
                raise ValueError("Displayed transient time and conductor-temperature sample counts must match exactly.")
            conductor_ids = tuple(sorted(str(key) for key in conductor_temperature_samples[0]))
            expected_conductor_ids = set(conductor_ids)
            for sample_index, sample in enumerate(conductor_temperature_samples):
                if set(sample) != expected_conductor_ids:
                    raise ValueError(f"Transient conductor-temperature identities changed at sample {sample_index}.")
            for conductor_key in conductor_ids:
                if ":" not in conductor_key:
                    raise ValueError(
                        f"Transient conductor-temperature identity {conductor_key!r} "
                        "must include branch and conductor identities."
                    )
                branch_id, conductor_identity = conductor_key.split(":", 1)
                segment_index = None
                conductor_id = conductor_identity
                marker = ":segment:"
                if marker in conductor_identity:
                    conductor_id, raw_segment_index = conductor_identity.rsplit(marker, 1)
                    if not conductor_id or not raw_segment_index.isdecimal():
                        raise ValueError(
                            f"Transient distributed conductor-temperature identity {conductor_key!r} "
                            "has an invalid segment identity."
                        )
                    segment_index = int(raw_segment_index)
                signals.append(TransientSignalReadModel(
                    signal_id=f"conductor_temperature:{conductor_key}",
                    label=(
                        f"{branch_id} — Conductor {conductor_id} segment {segment_index + 1} temperature"
                        if segment_index is not None
                        else f"{branch_id} — Conductor {conductor_id} temperature"
                    ),
                    quantity="conductor_temperature",
                    unit="degC",
                    values=tuple(float(sample[conductor_key]) for sample in conductor_temperature_samples),
                    source_indices=source_indices,
                    equipment_id=branch_id,
                    component=conductor_id,
                    conductor_id=conductor_id,
                    segment_index=segment_index,
                ))

        event_records = []
        event_class_name = f"{EventExecution.__module__}.{EventExecution.__qualname__}"
        for event in transient_fields.get("events", ()):
            if isinstance(event, EventExecution):
                event_data = {
                    "event_id": event.event_id,
                    "event_type": event.event_type,
                    "scheduled_time": event.scheduled_time,
                    "dispatch_time": event.dispatch_time,
                    "priority": event.priority,
                    "description": event.description,
                    "status": event.status,
                    "metadata": event.metadata,
                    "result": event.result,
                    "failure_type": event.failure_type,
                    "failure_message": event.failure_message,
                    "pre_event_revision": event.pre_event_revision,
                    "post_event_revision": event.post_event_revision,
                    "post_event_re_evaluation_status": event.post_event_re_evaluation_status,
                    "post_event_re_evaluation_failure_type": event.post_event_re_evaluation_failure_type,
                    "post_event_re_evaluation_failure_message": event.post_event_re_evaluation_failure_message,
                    "transition": (
                        None if event.transition is None else {
                            "transition_type": event.transition.transition_type,
                            "target_kind": event.transition.target_kind,
                            "target_id": event.transition.target_id,
                            "previous_state": event.transition.previous_state,
                            "new_state": event.transition.new_state,
                            "source_topology_revision": event.transition.source_topology_revision,
                            "pre_event_revision": event.transition.pre_event_revision,
                            "post_event_revision": event.transition.post_event_revision,
                            "details": event.transition.details,
                        }
                    ),
                }
            elif isinstance(event, Mapping) and event.get("$dataclass") == event_class_name:
                legacy_event_fields = event.get("fields")
                if not isinstance(legacy_event_fields, Mapping):
                    raise ValueError("Legacy EventExecution mapping has no canonical fields object.")
                scheduled_time = float(legacy_event_fields["time"])
                legacy_transition = legacy_event_fields.get("transition")
                if isinstance(legacy_transition, Mapping) and isinstance(legacy_transition.get("fields"), Mapping):
                    legacy_transition = legacy_transition["fields"]
                if isinstance(legacy_transition, Mapping) and legacy_transition.get("$dataclass"):
                    legacy_transition = legacy_transition.get("fields")
                typed_transition = (
                    EventTransition.from_mapping(legacy_transition)
                    if isinstance(legacy_transition, Mapping) else None
                )
                event_data = {
                    "event_id": str(legacy_event_fields["event_id"]),
                    "event_type": str(legacy_event_fields["event_type"]),
                    "scheduled_time": scheduled_time,
                    "dispatch_time": None,
                    "priority": None,
                    "description": None,
                    "status": "succeeded",
                    "metadata": {},
                    "result": legacy_event_fields.get("result"),
                    "failure_type": None,
                    "failure_message": None,
                    "pre_event_revision": None,
                    "post_event_revision": None,
                    "post_event_re_evaluation_status": "unavailable",
                    "post_event_re_evaluation_failure_type": None,
                    "post_event_re_evaluation_failure_message": None,
                    "transition": (
                        None if typed_transition is None else {
                            "transition_type": typed_transition.transition_type,
                            "target_kind": typed_transition.target_kind,
                            "target_id": typed_transition.target_id,
                            "previous_state": typed_transition.previous_state,
                            "new_state": typed_transition.new_state,
                            "source_topology_revision": typed_transition.source_topology_revision,
                            "pre_event_revision": typed_transition.pre_event_revision,
                            "post_event_revision": typed_transition.post_event_revision,
                            "details": typed_transition.details,
                        }
                    ),
                }
            else:
                raise ValueError("Transient event history contains an unknown event record type.")
            event_records.append(TransientEventReadModel(**event_data))
        events = tuple(event_records)
        quality_source = transient_fields.get("algebraic_quality", ())
        if quality_source is None:
            quality_source = ()
        if not isinstance(quality_source, (tuple, list)):
            raise ValueError("Transient algebraic_quality must be an ordered sequence.")
        quality_records = []
        if quality_source and len(quality_source) != sample_count:
            raise ValueError(
                "Transient algebraic-quality record count must match the recorded time sample count."
            )
        algebraic_solution_name = (
            f"{AlgebraicNetworkSolution.__module__}.{AlgebraicNetworkSolution.__qualname__}"
        )
        for display_index, sample_index in enumerate(source_indices if quality_source else ()):
            record = quality_source[sample_index]
            if isinstance(record, AlgebraicNetworkSolution):
                quality_fields = record
                def quality_value(name: str, default: Any = None) -> Any:
                    return getattr(quality_fields, name, default)
            elif isinstance(record, Mapping) and record.get("$dataclass") == algebraic_solution_name:
                legacy_fields = record.get("fields")
                if not isinstance(legacy_fields, Mapping):
                    raise ValueError("Legacy AlgebraicNetworkSolution mapping has no canonical fields object.")
                def quality_value(name: str, default: Any = None) -> Any:
                    return legacy_fields.get(name, default)
            else:
                raise ValueError("Transient algebraic quality contains an unknown record type.")
            solver_time = quality_value("simulation_time")
            if solver_time is not None and not math.isclose(
                float(solver_time), time_s[display_index], rel_tol=0.0, abs_tol=1e-12
            ):
                raise ValueError(
                    f"Transient algebraic-quality source sample {sample_index} time does not match the recorded time vector."
                )
            quality_records.append(TransientAlgebraicQualityReadModel(
                sample_index=sample_index,
                time_s=time_s[display_index],
                status=quality_value("status", "UNAVAILABLE"),
                accepted=quality_value("accepted", False),
                quality_verified=quality_value("quality_verified", False),
                solver_name=quality_value("solver_name", "unavailable"),
                solver_time_s=None if solver_time is None else float(solver_time),
                bus_voltages=quality_value("bus_voltages", {}),
                absolute_residual_norm=quality_value("absolute_residual_norm"),
                normalized_residual=quality_value("normalized_residual"),
                residual_tolerance=quality_value("residual_tolerance"),
                condition_number=quality_value("condition_number"),
                condition_limit=quality_value("condition_limit"),
                bus_ids=tuple(quality_value("bus_ids", ())),
                topology_revision=quality_value("topology_revision"),
                source_ids=tuple(quality_value("source_ids", ())),
                active_fault_id=quality_value("active_fault_id"),
                active_fault_bus_id=quality_value("active_fault_bus_id"),
                active_fault_type=quality_value("active_fault_type"),
                study_provenance=quality_value("study_provenance", {}),
                diagnostics=tuple(quality_value("diagnostics", ())),
                branch_currents=quality_value("branch_currents", {}),
                switch_states=quality_value("switch_states", {}),
                switch_availability_states=quality_value("switch_availability_states", {}),
            ))
        algebraic_quality = tuple(quality_records)
        discontinuity_records = []
        discontinuity_class_name = f"{TransientDiscontinuity.__module__}.{TransientDiscontinuity.__qualname__}"
        for record in transient_fields.get("discontinuities", ()):
            if isinstance(record, TransientDiscontinuity):
                discontinuity = record
                discontinuity_records.append(TransientDiscontinuityReadModel(
                    time_s=discontinuity.time,
                    event_ids=discontinuity.event_ids,
                    post_status=discontinuity.post_status,
                    pre_state=tuple(float(value) for value in discontinuity.pre_state),
                    pre_terminal_voltages=discontinuity.pre_terminal_voltages,
                    pre_electrical_powers=discontinuity.pre_electrical_powers,
                    pre_topology_revision=discontinuity.pre_topology_revision,
                    pre_branch_currents=(discontinuity.pre_algebraic_quality.branch_currents if discontinuity.pre_algebraic_quality is not None else {}),
                    pre_switch_states=(discontinuity.pre_algebraic_quality.switch_states if discontinuity.pre_algebraic_quality is not None else {}),
                    pre_switch_availability_states=(discontinuity.pre_algebraic_quality.switch_availability_states if discontinuity.pre_algebraic_quality is not None else {}),
                    post_branch_currents=(discontinuity.post_algebraic_quality.branch_currents if discontinuity.post_algebraic_quality is not None else None),
                    post_switch_states=(discontinuity.post_algebraic_quality.switch_states if discontinuity.post_algebraic_quality is not None else None),
                    post_switch_availability_states=(discontinuity.post_algebraic_quality.switch_availability_states if discontinuity.post_algebraic_quality is not None else None),
                    post_state=None if discontinuity.post_state is None else tuple(float(value) for value in discontinuity.post_state),
                    post_terminal_voltages=discontinuity.post_terminal_voltages,
                    post_electrical_powers=discontinuity.post_electrical_powers,
                    post_topology_revision=discontinuity.post_topology_revision,
                ))
            elif isinstance(record, Mapping) and record.get("$dataclass") == discontinuity_class_name:
                raise ValueError("Legacy generic discontinuity records are not supported; use archive schema v4.")
            else:
                raise ValueError("Transient discontinuities contain an unknown record type.")
        discontinuities = tuple(discontinuity_records)
        provenance = dict(provenance_source)
        provenance.setdefault("unavailable_physical_channels", {})
        provenance["unavailable_physical_channels"] = {
            **dict(provenance["unavailable_physical_channels"]),
            "conductor_temperature": "No conductor thermal model, thermal parameters, or initial thermal state are part of the current transient solver contract.",
        }
        lifecycle_metadata = getattr(row, "metadata", {})
        if isinstance(lifecycle_metadata, Mapping):
            provenance["study_lifecycle"] = dict(lifecycle_metadata)
        display_policy = (
            "exact"
            if source_indices == tuple(range(source_sample_count))
            else (
                "exact_window"
                if len(source_indices) == sample_end - sample_start_index
                else "deterministic_downsample"
            )
        )
        provenance["presentation_window"] = {
            "source_sample_count": source_sample_count,
            "displayed_sample_count": display_sample_count,
            "start_index": sample_start_index,
            "end_index_exclusive": sample_end,
            "source_indices": source_indices,
            "display_policy": display_policy,
        }
        provenance["application_status"] = str(getattr(row, "status", "unknown"))
        provenance["execution_identity"] = {
            "study_id": str(row.study_id),
            "project_id": row.project_id,
            "activation_generation": row.activation_generation,
            "source_revision": row.source_revision,
            "current": bool(getattr(row, "current", False)) if not historical else False,
            "historical": historical,
            "record_id": None if record_id is None else str(record_id),
            "saved_at": saved_at,
        }
        return TransientResultPresentationReadModel(
            study_id=row.study_id,
            project_id=row.project_id,
            activation_generation=row.activation_generation,
            source_revision=row.source_revision,
            study_type=row.study_type,
            status=row.status,
            message=str(getattr(row, "message", "") or ""),
            current=bool(getattr(row, "current", False)) if not historical else False,
            historical=historical,
            record_id=record_id,
            saved_at=saved_at,
            time_s=time_s,
            signals=tuple(signals),
            events=events,
            source_indices=source_indices,
            source_sample_count=source_sample_count,
            window_start_index=sample_start_index,
            window_end_index=sample_end,
            source_time_start_s=source_time_start,
            source_time_end_s=source_time_end,
            display_policy=display_policy,
            provenance=provenance,
            algebraic_quality=algebraic_quality,
            discontinuities=discontinuities,
        )

    def transient_result(
        self,
        study_id: UUID,
        *,
        project_id: str,
        activation_generation: int,
        current_revision: ProjectRevision | None = None,
        max_display_samples: int = 2000,
    ) -> TransientResultPresentationReadModel | None:
        row = self.result(
            study_id,
            project_id=project_id,
            activation_generation=activation_generation,
            current_revision=current_revision,
        )
        if row is None:
            return None
        return self._transient_presentation(
            row, historical=False, max_display_samples=max_display_samples
        )

    def transient_result_window(
        self,
        study_id: UUID,
        *,
        project_id: str,
        activation_generation: int,
        start_index: int,
        end_index: int,
        current_revision: ProjectRevision | None = None,
    ) -> TransientResultPresentationReadModel | None:
        """Return an exact, bounded source-index window without down-sampling."""
        row = self.result(
            study_id,
            project_id=project_id,
            activation_generation=activation_generation,
            current_revision=current_revision,
        )
        if row is None:
            return None
        return self._transient_presentation(
            row,
            historical=False,
            sample_start_index=start_index,
            sample_end_index=end_index,
            max_display_samples=None,
            max_exact_window_samples=10000,
        )

    def archived_transient_result(
        self,
        record_id: UUID,
        *,
        project_id: str,
        activation_generation: int | None = None,
        max_display_samples: int = 2000,
    ) -> TransientResultPresentationReadModel | None:
        row = self.archived_result(
            record_id,
            project_id=project_id,
            activation_generation=activation_generation,
        )
        return self._transient_presentation(
            row,
            historical=True,
            record_id=row.record_id,
            saved_at=row.saved_at,
            max_display_samples=max_display_samples,
        )

    def archived_transient_result_window(
        self,
        record_id: UUID,
        *,
        project_id: str,
        start_index: int,
        end_index: int,
        activation_generation: int | None = None,
    ) -> TransientResultPresentationReadModel | None:
        """Return an exact archived source-index window without down-sampling."""
        row = self.archived_result(
            record_id,
            project_id=project_id,
            activation_generation=activation_generation,
        )
        return self._transient_presentation(
            row,
            historical=True,
            record_id=row.record_id,
            saved_at=row.saved_at,
            sample_start_index=start_index,
            sample_end_index=end_index,
            max_display_samples=None,
            max_exact_window_samples=10000,
        )

    def result(
        self,
        study_id: UUID,
        *,
        project_id: str,
        activation_generation: int,
        current_revision: ProjectRevision | None = None,
    ) -> StudyResultReadModel | None:
        result = self._studies.get_result(
            study_id,
            project_id=project_id,
            activation_generation=activation_generation,
        )
        current_case = self._study_case_provider(result.study_id) if result is not None and self._study_case_provider is not None else None
        draft_version = (
            self._draft_version_provider(result.draft_document_id)
            if result is not None
            and result.draft_document_id is not None
            and self._draft_version_provider is not None
            else None
        )
        return self._to_read_model(
            result,
            current_project_id=project_id,
            current_activation_generation=activation_generation,
            current_revision=current_revision,
            current_draft_version=draft_version,
            current_study_case=current_case,
        )

    def results(
        self,
        *,
        project_id: str,
        activation_generation: int,
        current_revision: ProjectRevision | None = None,
    ) -> tuple[StudyResultReadModel, ...]:
        rows = []
        for result in self._studies.results(
            project_id=project_id,
            activation_generation=activation_generation,
        ):
            current_case = self._study_case_provider(result.study_id) if self._study_case_provider is not None else None
            draft_version = (
                self._draft_version_provider(result.draft_document_id)
                if result.draft_document_id is not None
                and self._draft_version_provider is not None
                else None
            )
            rows.append(self._to_read_model(
                result,
                current_project_id=project_id,
                current_activation_generation=activation_generation,
                current_revision=current_revision,
                current_draft_version=draft_version,
                current_study_case=current_case,
            ))
        return tuple(row for row in rows if row is not None)

    def archived_results(
        self,
        *,
        project_id: str,
        activation_generation: int | None = None,
        study_id: UUID | None = None,
        study_type: str | None = None,
        status: str | None = None,
        saved_after: str | None = None,
        saved_before: str | None = None,
        search: str | None = None,
    ) -> tuple[ArchivedStudyResultReadModel, ...]:
        if self._archive is None:
            return ()
        if status is not None and status not in {"completed", "failed", "cancelled"}:
            raise ValueError("status must be completed, failed, cancelled, or None.")
        if study_type is not None and (not isinstance(study_type, str) or not study_type.strip()):
            raise ValueError("study_type must be a non-empty string or None.")
        def parse_timestamp(value: str | None, label: str) -> datetime | None:
            if value is None:
                return None
            try:
                parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            except (AttributeError, ValueError) as exc:
                raise ValueError(f"{label} must be an ISO-8601 timestamp.") from exc
            return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)

        after = parse_timestamp(saved_after, "saved_after")
        before = parse_timestamp(saved_before, "saved_before")
        if after is not None and before is not None and after > before:
            raise ValueError("saved_after must not be later than saved_before.")
        records = self._archive.load_all(
            project_id,
            activation_generation=activation_generation,
            study_id=study_id,
            skip_invalid_records=True,
        )
        needle = search.strip().casefold() if isinstance(search, str) else ""
        rows = []
        for record in records:
            row = self._archived_to_read_model(record)
            if study_type is not None and row.study_type != study_type.strip():
                continue
            if status is not None and row.status != status:
                continue
            saved_at = parse_timestamp(row.saved_at, "archived saved_at")
            if after is not None and (saved_at is None or saved_at < after):
                continue
            if before is not None and (saved_at is None or saved_at > before):
                continue
            if needle:
                # Search immutable execution provenance as well as descriptive
                # fields so archived runs remain discoverable after the active
                # project revision or activation generation advances.
                haystack = " ".join((
                    str(row.record_id), str(row.study_id), row.project_id,
                    str(row.activation_generation), str(row.source_revision),
                    row.study_type, row.status, row.message,
                    str(row.draft_document_id or ""),
                    str(row.draft_snapshot_id or ""),
                    str(row.draft_revision if row.draft_revision is not None else ""),
                    str(row.metadata),
                )).casefold()
                if needle not in haystack:
                    continue
            rows.append(row)
        if rows:
            verification = self.verify_archived_results(
                project_id=project_id,
                activation_generation=activation_generation,
            )
            verified_ids = set(verification.valid_record_ids)
            diagnostics = tuple(verification.invalid_records)
            annotated = []
            for row in rows:
                if row.record_id in verified_ids:
                    annotated.append(replace(
                        row,
                        integrity_status="verified",
                        integrity_message="Archive envelope, checksum and execution provenance verified.",
                    ))
                    continue
                matching = tuple(
                    message for path, message in diagnostics
                    if str(row.record_id) in path
                )
                annotated.append(replace(
                    row,
                    integrity_status="invalid" if matching else "unverified",
                    integrity_message=(
                        "; ".join(matching)
                        if matching
                        else "Record was retrieved, but the verification scan did not confirm its identity."
                    ),
                ))
            rows = annotated
        return tuple(sorted(rows, key=lambda row: (row.saved_at, str(row.record_id)), reverse=True))

    def archived_result(
        self, record_id: UUID, *, project_id: str,
        activation_generation: int | None = None,
    ) -> ArchivedStudyResultReadModel:
        """Read one exact archive identity without enumerating unrelated executions."""
        if not isinstance(record_id, UUID):
            raise TypeError("record_id must be a UUID.")
        if not isinstance(project_id, str) or not project_id.strip():
            raise ValueError("project_id must be a non-empty string.")
        if self._archive is None:
            raise RuntimeError("Study Result archive is not configured.")
        record = self._archive.load_record(
            project_id.strip(),
            record_id,
            activation_generation=activation_generation,
        )
        if record is None:
            raise KeyError(
                f"Archived Study Result record '{record_id}' was not found in this project scope."
            )
        row = self._archived_to_read_model(record)
        if row.project_id != project_id.strip():
            raise KeyError("Archived Study Result belongs to another project.")
        if activation_generation is not None and row.activation_generation != activation_generation:
            raise KeyError("Archived Study Result belongs to another activation generation.")
        verification = self.verify_archived_results(
            project_id=project_id.strip(),
            activation_generation=row.activation_generation,
        )
        if row.record_id in verification.valid_record_ids:
            integrity_status = "verified"
            integrity_message = "Archive envelope, checksum and execution provenance verified."
        else:
            matching_diagnostics = tuple(
                message for path, message in verification.invalid_records
                if str(row.record_id) in path
            )
            integrity_status = "invalid" if matching_diagnostics else "unverified"
            integrity_message = (
                "; ".join(matching_diagnostics)
                if matching_diagnostics
                else "Record was retrieved, but the verification scan did not confirm its identity."
            )
        return replace(
            row,
            integrity_status=integrity_status,
            integrity_message=integrity_message,
        )

    def compare_study_results(
        self, left_record_id: UUID | StudyResultReadModel | ArchivedStudyResultReadModel,
        right_record_id: UUID | StudyResultReadModel | ArchivedStudyResultReadModel, *,
        project_id: str, activation_generation: int | None = None,
        current_revision: ProjectRevision | None = None,
    ) -> StudyResultComparisonReadModel:
        """Compare two project-scoped live and/or archived result snapshots."""
        def resolve(reference: Any) -> StudyResultReadModel | ArchivedStudyResultReadModel:
            if isinstance(reference, ArchivedStudyResultReadModel):
                if reference.project_id != project_id:
                    raise KeyError("Archived Study Result belongs to another project.")
                if (
                    activation_generation is not None
                    and reference.activation_generation != activation_generation
                ):
                    raise KeyError("Archived Study Result belongs to another activation generation.")
                # Never trust a caller-supplied detached archive row as proof
                # of integrity. Re-resolve its immutable record identity from
                # the configured archive so status, payload and verification
                # evidence all come from the authoritative persistence boundary.
                return self.archived_result(
                    reference.record_id,
                    project_id=project_id,
                    activation_generation=(
                        activation_generation
                        if activation_generation is not None
                        else reference.activation_generation
                    ),
                )
            if isinstance(reference, StudyResultReadModel):
                if reference.project_id != project_id:
                    raise KeyError("Live Study Result belongs to another project.")
                if activation_generation is not None and reference.activation_generation != activation_generation:
                    raise KeyError("Live Study Result belongs to another activation generation.")
                return reference
            return self.archived_result(
                reference,
                project_id=project_id,
                activation_generation=activation_generation,
            )

        left = resolve(left_record_id)
        right = resolve(right_record_id)
        provenance_diagnostics: list[str] = []
        same_source_revision = left.source_revision == right.source_revision
        same_activation_generation = left.activation_generation == right.activation_generation
        if not same_source_revision:
            provenance_diagnostics.append("SOURCE_REVISION_MISMATCH")
        if not same_activation_generation:
            provenance_diagnostics.append("ACTIVATION_GENERATION_MISMATCH")
        comparison_scope = (
            "SAME_REVISION_AND_GENERATION"
            if same_source_revision and same_activation_generation
            else "CROSS_REVISION_AND_GENERATION"
            if not same_source_revision and not same_activation_generation
            else "CROSS_REVISION"
            if not same_source_revision
            else "CROSS_GENERATION"
        )
        # Archive rows remain inspectable/exportable, and comparisons across
        # revisions/generations remain possible when engineering bases match.
        # The scope is always surfaced so historical deltas cannot be mistaken
        # for same-revision results.
        # Archive rows remain inspectable/exportable when integrity is not
        # confirmed, but numerical comparison must fail closed: otherwise a
        # damaged, ambiguous, or unverified historical payload could produce
        # apparently authoritative engineering deltas.
        for label, record in (("Left", left), ("Right", right)):
            if isinstance(record, ArchivedStudyResultReadModel):
                integrity_status = str(getattr(record, "integrity_status", "unverified")).strip().lower()
                if integrity_status != "verified":
                    detail = str(getattr(record, "integrity_message", "") or "No integrity diagnostic is available.")
                    raise ValueError(
                        f"{label} archived Study Result cannot be compared because archive integrity "
                        f"is {integrity_status or 'unverified'}: {detail}"
                    )
        left_is_historical = isinstance(left, ArchivedStudyResultReadModel)
        right_is_historical = isinstance(right, ArchivedStudyResultReadModel)
        # Result comparison is an explicit exact analytical operation, not a
        # chart projection; retain every source sample so its time-grid and
        # signal deltas are never inferred from a down-sampled display.
        left_transient = self._transient_presentation(
            left, historical=left_is_historical,
            record_id=getattr(left, "record_id", None), saved_at=getattr(left, "saved_at", None),
            max_display_samples=None,
        )
        right_transient = self._transient_presentation(
            right, historical=right_is_historical,
            record_id=getattr(right, "record_id", None), saved_at=getattr(right, "saved_at", None),
            max_display_samples=None,
        )
        if left_transient is not None or right_transient is not None:
            diagnostics: list[str] = []
            if left_transient is None or right_transient is None:
                diagnostics.append("TRANSIENT_RESULT_TYPE_MISMATCH")
            if left.project_id != right.project_id:
                diagnostics.append("PROJECT_ID_MISMATCH")
            if left.study_type != right.study_type:
                diagnostics.append("STUDY_TYPE_MISMATCH")
            if left.status != "completed" or right.status != "completed":
                diagnostics.append("INCOMPLETE_OR_NON_SUCCESSFUL_EXECUTION")
            for label, record in (("LEFT", left), ("RIGHT", right)):
                if isinstance(record, (StudyResultReadModel, ArchivedStudyResultReadModel)) and not record.evidence_eligible:
                    diagnostics.extend(
                        f"{label}_EVIDENCE_INELIGIBLE:{reason}"
                        for reason in record.eligibility_reasons
                    )
            if left_transient is not None and right_transient is not None:
                if left_transient.time_s != right_transient.time_s:
                    diagnostics.append("TIME_GRID_MISMATCH")
                left_signals = {item.signal_id: item for item in left_transient.signals}
                right_signals = {item.signal_id: item for item in right_transient.signals}
                if set(left_signals) != set(right_signals):
                    diagnostics.append("SIGNAL_IDENTITY_SET_MISMATCH")
                # Compare provenance only within the same named semantic dimension.
                # The canonical Core topology fingerprint and detached prepared-network
                # fingerprint have different authorities/input domains; neither is
                # compared to, nor substituted for, the other.
                required_provenance = (
                    "nominal_frequency_hz",
                    "power_base_mva",
                    "bus_voltage_bases_kv",
                    "canonical_topology_fingerprint",
                    "prepared_network_topology_fingerprint",
                    "machine_model_manifest",
                )
                for key in required_provenance:
                    left_value = left_transient.provenance.get(key)
                    right_value = right_transient.provenance.get(key)
                    if left_value is None or right_value is None:
                        diagnostics.append(f"PROVENANCE_UNAVAILABLE:{key}")
                    elif left_value != right_value:
                        diagnostics.append(f"PROVENANCE_MISMATCH:{key}")
                for signal_id in sorted(set(left_signals).intersection(right_signals)):
                    a, b = left_signals[signal_id], right_signals[signal_id]
                    identity_a = (a.quantity, a.unit, a.machine_id, a.bus_id, a.component)
                    identity_b = (b.quantity, b.unit, b.machine_id, b.bus_id, b.component)
                    if identity_a != identity_b:
                        diagnostics.append(f"SIGNAL_SEMANTICS_MISMATCH:{signal_id}")
                def semantic_value(value: Any) -> Any:
                    if isinstance(value, Mapping):
                        return tuple(
                            (str(key), semantic_value(item))
                            for key, item in sorted(value.items(), key=lambda pair: str(pair[0]))
                        )
                    if isinstance(value, (tuple, list)):
                        return tuple(semantic_value(item) for item in value)
                    if isinstance(value, (str, int, float, bool, type(None))):
                        return value
                    return (type(value).__module__, type(value).__qualname__, str(value))

                def event_key(event: TransientEventReadModel) -> tuple[Any, ...] | None:
                    transition = event.transition
                    if transition is None:
                        return None
                    transition_type = transition.get("transition_type")
                    target_kind = transition.get("target_kind")
                    target_id = transition.get("target_id")
                    if not all(isinstance(value, str) and value.strip() for value in (transition_type, target_kind, target_id)):
                        return None
                    return (
                        event.event_type,
                        event.scheduled_time,
                        transition_type,
                        target_kind,
                        target_id,
                        semantic_value(transition.get("previous_state")),
                        semantic_value(transition.get("new_state")),
                    )
                left_event_keys = [event_key(event) for event in left_transient.events]
                right_event_keys = [event_key(event) for event in right_transient.events]
                if any(key is None for key in left_event_keys + right_event_keys):
                    diagnostics.append("EVENT_SEMANTIC_IDENTITY_UNAVAILABLE")
                else:
                    if len(set(left_event_keys)) != len(left_event_keys) or len(set(right_event_keys)) != len(right_event_keys):
                        diagnostics.append("EVENT_SEMANTIC_IDENTITY_AMBIGUOUS")
                    elif set(left_event_keys) != set(right_event_keys):
                        diagnostics.append("EVENT_SEMANTIC_SET_MISMATCH")
                    elif any(event.status != "succeeded" for event in left_transient.events + right_transient.events):
                        diagnostics.append("EVENT_DISPATCH_NOT_SUCCESSFUL")
                    else:
                        right_by_key = {
                            event_key(event): event for event in right_transient.events
                        }
                        for event, key in zip(left_transient.events, left_event_keys):
                            peer = right_by_key[key]
                            if (
                                event.post_event_re_evaluation_status != "succeeded"
                                or peer.post_event_re_evaluation_status != "succeeded"
                            ):
                                diagnostics.append(f"EVENT_POST_EVALUATION_NOT_SUCCESSFUL:{event.event_id}")
            deltas: list[TransientSignalDeltaReadModel] = []
            event_matches: list[TransientSemanticEventMatchReadModel] = []
            discontinuity_deltas: list[TransientDiscontinuityDeltaReadModel] = []
            if not diagnostics and left_transient is not None and right_transient is not None:
                right_signals = {item.signal_id: item for item in right_transient.signals}
                def boundary_key(
                    boundary: TransientDiscontinuityReadModel,
                    events: tuple[TransientEventReadModel, ...],
                ) -> tuple[Any, ...] | None:
                    if boundary.post_status != "succeeded":
                        return None
                    keys = []
                    for event_id in boundary.event_ids:
                        event = next((item for item in events if item.event_id == event_id), None)
                        if event is None:
                            return None
                        key = event_key(event)
                        if key is None:
                            return None
                        keys.append(key)
                    return (boundary.time_s, tuple(sorted(keys, key=repr)))
                left_boundaries = {
                    boundary_key(item, left_transient.events): item
                    for item in left_transient.discontinuities
                }
                right_boundaries = {
                    boundary_key(item, right_transient.events): item
                    for item in right_transient.discontinuities
                }
                if None in left_boundaries or None in right_boundaries:
                    diagnostics.append("DISCONTINUITY_BOUNDARY_EVIDENCE_UNAVAILABLE")
                elif set(left_boundaries) != set(right_boundaries):
                    diagnostics.append("DISCONTINUITY_BOUNDARY_SET_MISMATCH")
                elif len(left_boundaries) != len(left_transient.discontinuities) or len(right_boundaries) != len(right_transient.discontinuities):
                    diagnostics.append("DISCONTINUITY_BOUNDARY_IDENTITY_AMBIGUOUS")
                if not diagnostics:
                    state_descriptors = left_transient.provenance.get("state_signals")
                    right_state_descriptors = right_transient.provenance.get("state_signals")
                    if not isinstance(state_descriptors, (tuple, list)) or state_descriptors != right_state_descriptors:
                        diagnostics.append("DISCONTINUITY_STATE_DESCRIPTOR_MISMATCH")
                    else:
                        for boundary_key_value in sorted(left_boundaries, key=repr):
                            left_boundary = left_boundaries[boundary_key_value]
                            right_boundary = right_boundaries[boundary_key_value]
                            if (
                                left_boundary.post_state is None or right_boundary.post_state is None
                                or left_boundary.post_terminal_voltages is None or right_boundary.post_terminal_voltages is None
                                or left_boundary.post_electrical_powers is None or right_boundary.post_electrical_powers is None
                            ):
                                diagnostics.append("DISCONTINUITY_POST_SIDE_UNAVAILABLE")
                                break
                            left_values: dict[str, tuple[str, float, float]] = {}
                            right_values: dict[str, tuple[str, float, float]] = {}
                            for descriptor in state_descriptors:
                                index = descriptor.get("global_index")
                                signal_id = descriptor.get("signal_id")
                                unit = descriptor.get("unit")
                                if not isinstance(index, int) or not isinstance(signal_id, str) or not isinstance(unit, str):
                                    diagnostics.append("DISCONTINUITY_STATE_DESCRIPTOR_INVALID")
                                    break
                                if index >= len(left_boundary.pre_state) or index >= len(right_boundary.pre_state) or index >= len(left_boundary.post_state) or index >= len(right_boundary.post_state):
                                    diagnostics.append("DISCONTINUITY_STATE_WIDTH_MISMATCH")
                                    break
                                left_values[signal_id] = (unit, left_boundary.pre_state[index], left_boundary.post_state[index])
                                right_values[signal_id] = (unit, right_boundary.pre_state[index], right_boundary.post_state[index])
                            if diagnostics:
                                break
                            for side_name, left_map, right_map in (
                                ("voltage", left_boundary.pre_terminal_voltages, right_boundary.pre_terminal_voltages),
                            ):
                                if set(left_map) != set(right_map):
                                    diagnostics.append("DISCONTINUITY_PRE_VOLTAGE_IDENTITY_MISMATCH")
                                    break
                            if diagnostics:
                                break
                            if set(left_boundary.pre_electrical_powers) != set(right_boundary.pre_electrical_powers):
                                diagnostics.append("DISCONTINUITY_PRE_POWER_IDENTITY_MISMATCH")
                                break
                            if set(left_boundary.post_terminal_voltages) != set(right_boundary.post_terminal_voltages):
                                diagnostics.append("DISCONTINUITY_POST_VOLTAGE_IDENTITY_MISMATCH")
                                break
                            if set(left_boundary.post_electrical_powers) != set(right_boundary.post_electrical_powers):
                                diagnostics.append("DISCONTINUITY_POST_POWER_IDENTITY_MISMATCH")
                                break
                            for bus_id in sorted(left_boundary.pre_terminal_voltages):
                                for component, unit in (("real", "p.u."), ("imag", "p.u.")):
                                    signal_id = f"voltage:{bus_id}:{component}"
                                    lv = getattr(left_boundary.pre_terminal_voltages[bus_id], component)
                                    rv = getattr(right_boundary.pre_terminal_voltages[bus_id], component)
                                    lp = getattr(left_boundary.post_terminal_voltages[bus_id], component)
                                    rp = getattr(right_boundary.post_terminal_voltages[bus_id], component)
                                    left_values[signal_id] = (unit, lv, lp)
                                    right_values[signal_id] = (unit, rv, rp)
                            for machine_id in sorted(left_boundary.pre_electrical_powers):
                                for index, component in ((0, "active_power"), (1, "reactive_power")):
                                    signal_id = f"power:{machine_id}:{component}"
                                    left_values[signal_id] = ("p.u.", left_boundary.pre_electrical_powers[machine_id][index], left_boundary.post_electrical_powers[machine_id][index])
                                    right_values[signal_id] = ("p.u.", right_boundary.pre_electrical_powers[machine_id][index], right_boundary.post_electrical_powers[machine_id][index])
                            if set(left_values) != set(right_values):
                                diagnostics.append("DISCONTINUITY_SIGNAL_IDENTITY_MISMATCH")
                                break
                            boundary_signals = tuple(
                                TransientDiscontinuitySignalDeltaReadModel(
                                    signal_id=signal_id,
                                    unit=left_values[signal_id][0],
                                    left_pre=left_values[signal_id][1],
                                    right_pre=right_values[signal_id][1],
                                    pre_delta=right_values[signal_id][1] - left_values[signal_id][1],
                                    left_post=left_values[signal_id][2],
                                    right_post=right_values[signal_id][2],
                                    post_delta=right_values[signal_id][2] - left_values[signal_id][2],
                                )
                                for signal_id in sorted(left_values)
                                if left_values[signal_id][0] == right_values[signal_id][0]
                            )
                            if len(boundary_signals) != len(left_values):
                                diagnostics.append("DISCONTINUITY_SIGNAL_UNIT_MISMATCH")
                                break
                            discontinuity_deltas.append(TransientDiscontinuityDeltaReadModel(
                                event_semantic_keys=boundary_key_value[1],
                                time_s=boundary_key_value[0],
                                left_pre_topology_revision=left_boundary.pre_topology_revision,
                                right_pre_topology_revision=right_boundary.pre_topology_revision,
                                left_post_topology_revision=left_boundary.post_topology_revision,
                                right_post_topology_revision=right_boundary.post_topology_revision,
                                signals=boundary_signals,
                            ))
                if not diagnostics:
                    for signal in sorted(left_transient.signals, key=lambda item: item.signal_id):
                        other = right_signals[signal.signal_id]
                        deltas.append(TransientSignalDeltaReadModel(
                            signal_id=signal.signal_id,
                            unit=signal.unit,
                            left_values=signal.values,
                            right_values=other.values,
                            deltas=tuple(b - a for a, b in zip(signal.values, other.values)),
                        ))
                    right_by_key = {event_key(event): event for event in right_transient.events}
                    for event in left_transient.events:
                        key = event_key(event)
                        transition = event.transition
                        peer = right_by_key[key]
                        event_matches.append(TransientSemanticEventMatchReadModel(
                            semantic_key=key,
                            left_event_id=event.event_id,
                            right_event_id=peer.event_id,
                            event_time_s=event.scheduled_time,
                            left_dispatch_time_s=event.dispatch_time,
                            right_dispatch_time_s=peer.dispatch_time,
                            dispatch_delta_s=(
                                None if event.dispatch_time is None or peer.dispatch_time is None
                                else peer.dispatch_time - event.dispatch_time
                            ),
                            transition_type=str(transition["transition_type"]),
                            target_kind=str(transition["target_kind"]),
                            target_id=str(transition["target_id"]),
                            previous_state=transition.get("previous_state"),
                            new_state=transition.get("new_state"),
                        ))
            compatible_transient = not diagnostics
            return StudyResultComparisonReadModel(
                left=left,
                right=right,
                compatible=compatible_transient,
                compatibility_message=(
                    (
                        "Transient trajectories are compatible on the exact recorded time grid."
                        if compatible_transient else
                        "Transient trajectory comparison rejected: " + "; ".join(diagnostics)
                    )
                    + (
                        " Provenance scope: " + comparison_scope + "."
                        if provenance_diagnostics else
                        " Provenance scope: " + comparison_scope + "."
                    )
                ),
                same_source_revision=same_source_revision,
                same_activation_generation=same_activation_generation,
                comparison_scope=comparison_scope,
                provenance_diagnostics=tuple(provenance_diagnostics),
                numeric_deltas=(),
                numeric_comparison_status="TRANSIENT_COMPARABLE" if compatible_transient else "TRANSIENT_INCOMPATIBLE",
                transient_signal_deltas=tuple(deltas),
                transient_compatibility_diagnostics=tuple(diagnostics),
                transient_event_matches=tuple(event_matches),
                transient_discontinuity_deltas=tuple(discontinuity_deltas),
            )
        eligibility_diagnostics: list[str] = []
        for label, record in (("LEFT", left), ("RIGHT", right)):
            status = str(getattr(record, "status", "")).strip().lower()
            if status != "completed":
                eligibility_diagnostics.append(f"{label}_EXECUTION_NOT_COMPLETED:{status or 'unknown'}")
            metadata = getattr(record, "metadata", {})
            if isinstance(metadata, Mapping):
                if metadata.get("result_discarded") is True:
                    eligibility_diagnostics.append(f"{label}_RESULT_DISCARDED")
                if metadata.get("draft_snapshot_stale") is True:
                    eligibility_diagnostics.append(f"{label}_DRAFT_SNAPSHOT_STALE")
            if isinstance(record, StudyResultReadModel) and not record.evidence_eligible:
                eligibility_diagnostics.extend(
                    f"{label}_EVIDENCE_INELIGIBLE:{reason}"
                    for reason in record.eligibility_reasons
                )
            elif isinstance(record, StudyResultReadModel) and (
                not record.current
                or (current_revision is not None and not record.source_revision.matches_study_state(current_revision))
            ):
                eligibility_diagnostics.append(f"{label}_LIVE_RESULT_NOT_CURRENT")
            elif isinstance(record, ArchivedStudyResultReadModel):
                if not record.evidence_eligible:
                    eligibility_diagnostics.extend(
                        f"{label}_ARCHIVED_EVIDENCE_INELIGIBLE:{reason}"
                        for reason in record.eligibility_reasons
                    )
                if record.integrity_status != "verified":
                    eligibility_diagnostics.append(
                        f"{label}_ARCHIVE_INTEGRITY_NOT_VERIFIED:{record.integrity_status}"
                    )

        compatible = (
            left.project_id == right.project_id
            and left.study_type == right.study_type
            and not eligibility_diagnostics
        )
        if left.project_id != right.project_id:
            message = "Comparison rejected: records belong to different projects."
        elif left.study_type != right.study_type:
            message = "Comparison rejected: study types differ."
        elif eligibility_diagnostics:
            message = (
                "Numerical comparison rejected: execution evidence is not eligible: "
                + "; ".join(eligibility_diagnostics)
            )
        else:
            message = (
                "Same project, study type and eligible completed evidence; compare values with engineering bases shown. "
                f"Provenance scope: {comparison_scope}."
            )
        numeric_deltas: list[StudyResultNumericDeltaReadModel] = []
        if compatible:
            left_values = _study_result_numeric_observations(left.value)
            right_values = _study_result_numeric_observations(right.value)
            for path in sorted(set(left_values).intersection(right_values)):
                left_value, left_unit, left_base = left_values[path]
                right_value, right_unit, right_base = right_values[path]
                if left_unit != right_unit or left_base != right_base:
                    continue
                finite = all(
                    math.isfinite(part)
                    for value in (left_value, right_value)
                    for part in ((value.real, value.imag) if isinstance(value, complex) else (float(value),))
                )
                if not finite:
                    continue
                numeric_deltas.append(StudyResultNumericDeltaReadModel(
                    path=path, left_value=left_value, right_value=right_value,
                    delta=right_value - left_value, unit=left_unit, base=left_base,
                ))
        return StudyResultComparisonReadModel(
            left=left,
            right=right,
            compatible=compatible,
            compatibility_message=message,
            same_source_revision=same_source_revision,
            same_activation_generation=same_activation_generation,
            numeric_deltas=tuple(numeric_deltas),
            transformer_earth_return_deltas=_transformer_earth_return_comparison(
                left.value, right.value, allow_deltas=compatible,
            ),
            comparison_scope=comparison_scope,
            provenance_diagnostics=tuple(provenance_diagnostics),
            numeric_comparison_status="COMPARABLE" if numeric_deltas else "NO_BASE_COMPATIBLE_VALUES",
        )

    def compare_archived_results(
        self, left_record_id: UUID | StudyResultReadModel | ArchivedStudyResultReadModel,
        right_record_id: UUID | StudyResultReadModel | ArchivedStudyResultReadModel, *,
        project_id: str, activation_generation: int | None = None,
        current_revision: ProjectRevision | None = None,
    ) -> StudyResultComparisonReadModel:
        """Compatibility alias for the unified live/archive comparison contract."""
        return self.compare_study_results(
            left_record_id, right_record_id, project_id=project_id,
            activation_generation=activation_generation, current_revision=current_revision,
        )

    def export_transformer_earth_return_comparison(
        self, left_record_id: UUID | StudyResultReadModel | ArchivedStudyResultReadModel,
        right_record_id: UUID | StudyResultReadModel | ArchivedStudyResultReadModel, *,
        project_id: str, activation_generation: int | None = None,
        current_revision: ProjectRevision | None = None,
    ) -> str:
        """Export winding-specific earth-return comparison with both source evidence sets."""
        comparison = self.compare_study_results(
            left_record_id, right_record_id, project_id=project_id,
            activation_generation=activation_generation, current_revision=current_revision,
        )
        if not comparison.transformer_earth_return_deltas:
            raise ValueError("Comparison contains no matched transformer earth-return winding evidence.")

        def encode(value: Any) -> Any:
            if value is None or isinstance(value, (str, bool, int)):
                return value
            if isinstance(value, float):
                return value if math.isfinite(value) else {"non_finite": repr(value)}
            if isinstance(value, complex):
                if not math.isfinite(value.real) or not math.isfinite(value.imag):
                    return {"non_finite_complex": repr(value)}
                return {"real": value.real, "imaginary": value.imag}
            if isinstance(value, UUID):
                return str(value)
            if isinstance(value, Enum):
                return encode(value.value)
            if isinstance(value, Mapping):
                return {str(key): encode(item) for key, item in value.items()}
            if isinstance(value, (tuple, list)):
                return [encode(item) for item in value]
            if is_dataclass(value) and not isinstance(value, type):
                return {
                    item.name: encode(getattr(value, item.name))
                    for item in fields(value)
                }
            return repr(value)

        def execution(record: Any) -> dict[str, Any]:
            return {
                "source_kind": "archive" if isinstance(record, ArchivedStudyResultReadModel) else "live",
                "record_id": encode(getattr(record, "record_id", None)),
                "saved_at": getattr(record, "saved_at", None),
                "study_id": encode(record.study_id),
                "project_id": record.project_id,
                "activation_generation": record.activation_generation,
                "source_revision": encode(record.source_revision),
                "study_type": record.study_type,
                "status": record.status,
                "integrity_status": getattr(record, "integrity_status", "not_applicable"),
                "integrity_message": getattr(record, "integrity_message", ""),
                "transformer_earth_return": encode(
                    _find_result_evidence(record.value, "transformer_earth_return") or {}
                ),
            }

        payload = {
            "format": "GridForgeTransformerEarthReturnComparison",
            "schema_version": 1,
            "project_id": project_id,
            "comparison": {
                "compatible": comparison.compatible,
                "compatibility_message": comparison.compatibility_message,
                "comparison_scope": comparison.comparison_scope,
                "same_source_revision": comparison.same_source_revision,
                "same_activation_generation": comparison.same_activation_generation,
                "provenance_diagnostics": encode(comparison.provenance_diagnostics),
                "winding_comparisons": encode(comparison.transformer_earth_return_deltas),
                "evidence_summary": {
                    "matched_physical_identity": sum(
                        item.get("evidence_disposition") == "MATCHED_PHYSICAL_IDENTITY"
                        for item in comparison.transformer_earth_return_deltas
                    ),
                    "key_paired_identity_changed": sum(
                        item.get("evidence_disposition") == "KEY_PAIRED_IDENTITY_CHANGED"
                        for item in comparison.transformer_earth_return_deltas
                    ),
                    "left_only": sum(
                        item.get("evidence_disposition") == "LEFT_ONLY"
                        for item in comparison.transformer_earth_return_deltas
                    ),
                    "right_only": sum(
                        item.get("evidence_disposition") == "RIGHT_ONLY"
                        for item in comparison.transformer_earth_return_deltas
                    ),
                    "ambiguous": sum(
                        item.get("evidence_disposition") == "AMBIGUOUS"
                        for item in comparison.transformer_earth_return_deltas
                    ),
                },
            },
            "left": execution(comparison.left),
            "right": execution(comparison.right),
        }
        try:
            return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Transformer earth-return comparison export is not canonical JSON: {exc}") from exc

    def export_transformer_earth_return_comparison_csv(
        self, left_record_id: UUID | StudyResultReadModel | ArchivedStudyResultReadModel,
        right_record_id: UUID | StudyResultReadModel | ArchivedStudyResultReadModel, *,
        project_id: str, activation_generation: int | None = None,
        current_revision: ProjectRevision | None = None,
    ) -> str:
        """Export a winding-grouped, side-explicit CSV engineering comparison report."""
        payload = json.loads(self.export_transformer_earth_return_comparison(
            left_record_id, right_record_id, project_id=project_id,
            activation_generation=activation_generation, current_revision=current_revision,
        ))
        output = io.StringIO(newline="")
        columns = (
            "record_type", "transformer_id", "winding", "winding_id",
            "comparison_status", "configuration_status", "evidence_disposition",
            "left_winding_key", "right_winding_key", "physical_identity_complete",
            "ambiguous_identity", "electrode_configuration_changed",
            "return_topology_changed", "return_path_configuration_changed",
            "operating_values_comparable", "evidence_side", "element_id", "source_reference",
            "from_node_id", "to_node_id", "impedance_ohm", "current_a",
            "voltage_drop_v", "voltage_drop_residual_v",
            "current_reconciliation_residual_a", "earth_node_kcl",
            "delta_name", "delta_value", "evidence_json",
        )
        writer = csv.DictWriter(output, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        def compact(value: Any) -> str:
            return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)

        def write(**values: Any) -> None:
            writer.writerow({key: compact(value) if isinstance(value, (dict, list, tuple)) else value
                             for key, value in values.items()})

        write(
            record_type="comparison_metadata",
            comparison_status="COMPATIBLE" if payload["comparison"].get("compatible") else "INCOMPATIBLE",
            evidence_json={
                "comparison": payload.get("comparison", {}),
                "project_id": payload.get("project_id"),
            },
        )
        for side in ("left", "right"):
            execution = payload.get(side, {})
            write(
                record_type="execution_metadata",
                evidence_side=side,
                comparison_status=execution.get("status"),
                evidence_json=execution,
            )

        for winding in payload["comparison"]["winding_comparisons"]:
            transformer_id = winding.get("transformer_id")
            winding_name = winding.get("winding")
            winding_id = winding.get("winding_id", "")
            status = winding.get("status", "UNKNOWN")
            write(
                record_type="winding_summary", transformer_id=transformer_id,
                winding=winding_name, winding_id=winding_id,
                comparison_status=status,
                configuration_status=winding.get("configuration_status", status),
                evidence_disposition=winding.get("evidence_disposition"),
                left_winding_key=winding.get("left_winding_key"),
                right_winding_key=winding.get("right_winding_key"),
                physical_identity_complete=winding.get("physical_identity_complete"),
                ambiguous_identity=winding.get("ambiguous_identity"),
                current_reconciliation_residual_a={
                    "left": winding.get("left_current_residual_a"),
                    "right": winding.get("right_current_residual_a"),
                },
                earth_node_kcl={
                    "left": winding.get("left_earth_node_kcl"),
                    "right": winding.get("right_earth_node_kcl"),
                },
                evidence_json=winding,
            )
            for side in ("left", "right"):
                record = winding.get(side)
                if not isinstance(record, Mapping):
                    write(
                        record_type="missing_winding_evidence", transformer_id=transformer_id,
                        winding=winding_name, winding_id=winding_id,
                        comparison_status=status, evidence_side=side,
                    )
                    continue
                electrode = record.get("electrode")
                if isinstance(electrode, Mapping):
                    write(
                        record_type="grounding_electrode", transformer_id=transformer_id,
                        winding=winding_name, winding_id=winding_id,
                        comparison_status=status, evidence_side=side,
                        element_id=electrode.get("connection_id"),
                        source_reference=electrode.get("source_reference"),
                        impedance_ohm=electrode.get("impedance_ohm"),
                        current_a=electrode.get("current_leaving_neutral_a"),
                        voltage_drop_v=electrode.get("voltage_drop_v"),
                        voltage_drop_residual_v=electrode.get("voltage_drop_residual_v"),
                        evidence_json=electrode,
                    )
                earth_return = record.get("earth_return")
                segments = earth_return.get("earth_return_segments", ()) if isinstance(earth_return, Mapping) else ()
                for segment in segments:
                    if not isinstance(segment, Mapping):
                        continue
                    write(
                        record_type="earth_return_segment", transformer_id=transformer_id,
                        winding=winding_name, winding_id=winding_id,
                        comparison_status=status, evidence_side=side,
                        element_id=segment.get("connection_id"),
                        source_reference=segment.get("source_reference"),
                        from_node_id=segment.get("from_node_id"),
                        to_node_id=segment.get("to_node_id"),
                        impedance_ohm=segment.get("impedance_ohm"),
                        current_a=segment.get("current_a"),
                        voltage_drop_v=segment.get("voltage_drop_v"),
                        voltage_drop_residual_v=segment.get("voltage_drop_residual_v"),
                        evidence_json=segment,
                    )
            for delta_name in (
                "electrode_current_delta_a", "electrode_voltage_drop_delta_v",
                "earth_return_voltage_drop_delta_v",
            ):
                if delta_name in winding:
                    write(
                        record_type="winding_delta", transformer_id=transformer_id,
                        winding=winding_name, winding_id=winding_id,
                        comparison_status=status, delta_name=delta_name,
                        delta_value=winding.get(delta_name),
                    )
            for segment in winding.get("segment_deltas", ()):
                write(
                    record_type="segment_delta", transformer_id=transformer_id,
                    winding=winding_name, winding_id=winding_id,
                    comparison_status=status, element_id=segment.get("connection_id"),
                    delta_name="current_delta_a",
                    delta_value=segment.get("current_delta_a"),
                    evidence_json=segment,
                )
                write(
                    record_type="segment_delta", transformer_id=transformer_id,
                    winding=winding_name, winding_id=winding_id,
                    comparison_status=status, element_id=segment.get("connection_id"),
                    delta_name="voltage_drop_delta_v",
                    delta_value=segment.get("voltage_drop_delta_v"),
                    evidence_json=segment,
                )
        return output.getvalue()

    def export_study_comparison(
        self, left_record_id: UUID | StudyResultReadModel | ArchivedStudyResultReadModel,
        right_record_id: UUID | StudyResultReadModel | ArchivedStudyResultReadModel, *,
        project_id: str, activation_generation: int | None = None,
        current_revision: ProjectRevision | None = None,
    ) -> str:
        """Return a versioned lossless export for two live and/or archived transient runs."""
        comparison = self.compare_study_results(
            left_record_id, right_record_id, project_id=project_id,
            activation_generation=activation_generation, current_revision=current_revision,
        )
        left, right = comparison.left, comparison.right
        transient_name = (
            f"{TransientStabilityResult.__module__}."
            f"{TransientStabilityResult.__qualname__}"
        )

        def is_transient(value: Any) -> bool:
            return (
                isinstance(value, TransientStabilityResult)
                or (isinstance(value, Mapping) and value.get("$dataclass") == transient_name)
                or (
                    isinstance(value, Mapping)
                    and value.get("$type") == "solver_result"
                    and value.get("class") == transient_name
                )
            )

        if not (is_transient(left.value) or is_transient(right.value)):
            raise ValueError("Comparison does not contain a transient-stability result.")

        def encode(value: Any, _active: set[int] | None = None) -> Any:
            if value is None or isinstance(value, (str, bool, int)):
                return value
            if _active is None:
                _active = set()

            def encode_compound(builder: Any) -> Any:
                identity = id(value)
                if identity in _active:
                    raise ValueError("Transient comparison export cannot encode cyclic values.")
                _active.add(identity)
                try:
                    return builder()
                finally:
                    _active.remove(identity)

            if isinstance(value, float):
                if math.isfinite(value):
                    return value
                label = "nan" if math.isnan(value) else (
                    "positive_infinity" if value > 0 else "negative_infinity"
                )
                return {"$type": "float", "value": label}
            if isinstance(value, complex):
                if not math.isfinite(value.real) or not math.isfinite(value.imag):
                    raise ValueError("Transient comparison export contains a non-finite complex value.")
                return {"$type": "complex", "real": value.real, "imag": value.imag}
            if isinstance(value, UUID):
                return {"$type": "uuid", "value": str(value)}
            if isinstance(value, Enum):
                if type(value) not in (CTPolarity, CVTPolarity):
                    raise ValueError(
                        "Transient comparison export cannot encode unregistered enum "
                        f"{type(value).__module__}.{type(value).__qualname__}."
                    )
                return {
                    "$type": "enum",
                    "class": f"{type(value).__module__}.{type(value).__qualname__}",
                    "value": encode(value.value, _active),
                }
            if isinstance(value, Mapping):
                if any(not isinstance(key, str) for key in value):
                    raise ValueError("Transient comparison export requires string mapping keys.")
                return encode_compound(
                    lambda: {key: encode(item, _active) for key, item in value.items()}
                )
            if isinstance(value, (tuple, list)):
                return encode_compound(lambda: [encode(item, _active) for item in value])
            if isinstance(value, (set, frozenset)):
                def encode_set() -> list[Any]:
                    encoded = [encode(item, _active) for item in value]
                    return sorted(encoded, key=lambda item: json.dumps(item, sort_keys=True, separators=(",", ":")))
                return encode_compound(encode_set)
            if hasattr(value, "dtype") and hasattr(value, "shape") and callable(getattr(value, "tolist", None)):
                dtype = value.dtype
                if getattr(dtype, "kind", None) not in "biufc" or getattr(dtype, "hasobject", True):
                    raise ValueError("Transient comparison export contains an unsupported array dtype.")
                return encode_compound(lambda: {
                    "$type": "ndarray",
                    "dtype": dtype.str,
                    "shape": list(value.shape),
                    "data": encode(value.tolist(), _active),
                })
            if hasattr(value, "item") and callable(value.item) and type(value).__module__.startswith("numpy"):
                return encode(value.item(), _active)
            if is_dataclass(value) and not isinstance(value, type):
                known_tags = {
                    TransientStabilityResult: "solver_result",
                    EventExecution: "event_execution",
                    EventTransition: "event_transition",
                    TransientDiscontinuity: "transient_discontinuity",
                    AlgebraicNetworkSolution: "algebraic_network_solution",
                    ProjectRevision: "project_revision",
                    StudyResultNumericDeltaReadModel: "numeric_delta",
                    TransientDiscontinuitySignalDeltaReadModel: "discontinuity_signal_delta",
                    TransientDiscontinuityDeltaReadModel: "discontinuity_delta",
                    TransientSemanticEventMatchReadModel: "semantic_event_match",
                    TransientSignalDeltaReadModel: "signal_delta",
                }
                value_type = type(value)
                tag = known_tags.get(value_type)
                if tag is None:
                    raise ValueError(
                        "Transient comparison export cannot encode unregistered dataclass "
                        f"{value_type.__module__}.{value_type.__qualname__}."
                    )
                qualified = f"{value_type.__module__}.{value_type.__qualname__}"
                return encode_compound(lambda: {
                    "$type": tag,
                    "class": qualified,
                    "fields": {item.name: encode(getattr(value, item.name), _active) for item in fields(value)},
                })
            raise ValueError(
                f"Transient comparison export cannot encode {type(value).__module__}.{type(value).__qualname__}."
            )

        archive_verification: Any | None = None
        archive_verification_error: str | None = None

        def archive_integrity(record: Any) -> dict[str, Any]:
            nonlocal archive_verification, archive_verification_error
            if not isinstance(record, ArchivedStudyResultReadModel):
                return {"status": "not_applicable", "diagnostics": []}
            if archive_verification is None and archive_verification_error is None:
                try:
                    if self._archive is None or not callable(getattr(self._archive, "verify", None)):
                        raise RuntimeError("Archive verification is unavailable.")
                    archive_verification = self._archive.verify(project_id)
                except Exception as exc:
                    archive_verification_error = f"{type(exc).__name__}: {exc}"
            if archive_verification_error is not None:
                return {"status": "unavailable", "diagnostics": [archive_verification_error]}
            record_id = str(record.record_id)
            valid_ids = tuple(getattr(archive_verification, "valid_record_ids", ()) or ())
            invalid = tuple(getattr(archive_verification, "invalid_records", ()) or ())
            matching = [
                {"record": str(name), "message": str(message)}
                for name, message in invalid
                if record_id in str(name) or record_id in str(message)
            ]
            if any(str(value) == record_id for value in valid_ids):
                return {"status": "verified", "diagnostics": []}
            if matching:
                return {"status": "failed", "diagnostics": matching}
            return {
                "status": "not_confirmed",
                "diagnostics": ["Record identity was not present in the verifier's valid or invalid record set."],
            }

        def record_payload(record: Any) -> dict[str, Any]:
            return {
                "source_kind": "archive" if isinstance(record, ArchivedStudyResultReadModel) else "live",
                "record_id": None if getattr(record, "record_id", None) is None else str(record.record_id),
                "saved_at": getattr(record, "saved_at", None),
                "study_id": str(record.study_id),
                "project_id": record.project_id,
                "activation_generation": record.activation_generation,
                "source_revision": encode(record.source_revision),
                "study_type": record.study_type,
                "status": record.status,
                "message": record.message,
                "draft_document_id": getattr(record, "draft_document_id", None),
                "draft_snapshot_id": getattr(record, "draft_snapshot_id", None),
                "draft_revision": getattr(record, "draft_revision", None),
                "integrity_status": getattr(record, "integrity_status", "not_applicable"),
                "integrity_message": getattr(record, "integrity_message", ""),
                "metadata": encode(record.metadata),
                "archive_integrity": archive_integrity(record),
                "value": encode(record.value),
            }

        comparison_status = str(comparison.numeric_comparison_status).strip().upper()
        numeric_comparable = comparison.compatible and comparison_status == "COMPARABLE"
        transient_comparable = (
            comparison.compatible and comparison_status == "TRANSIENT_COMPARABLE"
        )
        payload = {
            "format": "GridForgeTransientComparison",
            "schema_version": 3,
            "provenance_schema": "gridforge.study-execution-provenance",
            "provenance_schema_version": 1,
            "project_id": project_id,
            "left": record_payload(left),
            "right": record_payload(right),
            "comparison": {
                "compatible": comparison.compatible,
                "compatibility_message": comparison.compatibility_message,
                "same_source_revision": comparison.same_source_revision,
                "same_activation_generation": comparison.same_activation_generation,
                "comparison_scope": comparison.comparison_scope,
                "provenance_diagnostics": encode(comparison.provenance_diagnostics),
                "numeric_comparison_status": comparison.numeric_comparison_status,
                "transient_compatibility_diagnostics": encode(comparison.transient_compatibility_diagnostics),
                "transient_signal_deltas": encode(
                    comparison.transient_signal_deltas if transient_comparable else ()
                ),
                "transient_event_matches": encode(
                    comparison.transient_event_matches if transient_comparable else ()
                ),
                "transient_discontinuity_deltas": encode(
                    comparison.transient_discontinuity_deltas if transient_comparable else ()
                ),
                "numeric_deltas": encode(
                    comparison.numeric_deltas if numeric_comparable else ()
                ),
            },
        }
        try:
            return json.dumps(
                payload, sort_keys=True, separators=(",", ":"),
                ensure_ascii=False, allow_nan=False,
            )
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Transient comparison export is not canonical JSON: {exc}") from exc

    def export_archived_comparison(
        self, left_record_id: UUID | StudyResultReadModel | ArchivedStudyResultReadModel,
        right_record_id: UUID | StudyResultReadModel | ArchivedStudyResultReadModel, *,
        project_id: str, activation_generation: int | None = None,
        current_revision: ProjectRevision | None = None,
    ) -> str:
        """Compatibility alias for the unified live/archive comparison export."""
        return self.export_study_comparison(
            left_record_id, right_record_id, project_id=project_id,
            activation_generation=activation_generation, current_revision=current_revision,
        )

    def verify_archived_results(self, *, project_id: str, activation_generation: int | None = None) -> Any:
        if self._archive is None or not callable(getattr(self._archive, "verify", None)):
            raise RuntimeError("Study Result archive verification is unavailable.")
        return self._archive.verify(project_id, activation_generation=activation_generation)

    def snapshot(self, *, project_id: str, activation_generation: int, current_revision: ProjectRevision | None = None) -> tuple[StudyResultReadModel, ...]:
        return self.results(
            project_id=project_id,
            activation_generation=activation_generation,
            current_revision=current_revision,
        )




class MeasurementChannelReadService:
    """Detached read boundary over the Application-owned channel lifecycle service."""

    def __init__(
        self,
        measurement_service: Any,
        *,
        commissioning_qualification_provider: Callable[[Any], tuple[str, tuple[str, ...]]] | None = None,
    ) -> None:
        if measurement_service is None or not callable(getattr(measurement_service, "get", None)):
            raise TypeError("measurement_service must provide get(channel_id).")
        if commissioning_qualification_provider is not None and not callable(commissioning_qualification_provider):
            raise TypeError("commissioning_qualification_provider must be callable or None.")
        self._measurement_service = measurement_service
        self._commissioning_qualification_provider = commissioning_qualification_provider

    def channel(self, channel_id: str) -> MeasurementChannelReadModel:
        normalized = str(channel_id).strip()
        if not normalized:
            raise ValueError("channel_id must be non-empty.")
        channel = self._measurement_service.get(normalized)
        if channel is None:
            raise KeyError(f"MeasurementChannel '{normalized}' is not available.")
        validity = channel.validity()
        source_reference = getattr(channel, "source_terminal", None)
        equipment_type = getattr(source_reference, "equipment_type", None)
        equipment_type = getattr(equipment_type, "value", equipment_type)
        source_equipment_type = str(equipment_type).strip().casefold() if equipment_type is not None else None
        instrument_types = {
            "ct", "current_transformer", "current_transformers",
            "pt", "potential_transformer", "potential_transformers",
            "cvt", "capacitive_voltage_transformer", "capacitive_voltage_transformers",
        }
        if source_equipment_type in instrument_types:
            if self._commissioning_qualification_provider is None:
                commissioning_status = "NOT COMMISSIONED"
                commissioning_diagnostics = (
                    "No Application commissioning-qualification provider is configured for this instrument-backed channel.",
                )
            else:
                commissioning_status, commissioning_diagnostics = self._commissioning_qualification_provider(channel)
        else:
            commissioning_status = "NOT_REQUIRED"
            commissioning_diagnostics = ()
        return MeasurementChannelReadModel(
            channel_id=str(channel.id),
            value=channel.engineering_value,
            unit=str(channel.unit),
            signal_type=channel.signal_type.value,
            phase=channel.phase.value,
            quality=channel.quality.value,
            available=bool(channel.available),
            timestamp=channel.timestamp,
            timestamp_domain=channel.timestamp_domain,
            sample_sequence=channel.sample_sequence,
            stale_after=channel.stale_after,
            producer_id=getattr(channel, "producer_id", None),
            validity=validity.value,
            source_equipment_type=source_equipment_type,
            commissioning_status=commissioning_status,
            commissioning_diagnostics=tuple(commissioning_diagnostics),
        )

    def configuration(self, channel_id: str) -> MeasurementChannelConfigurationReadModel:
        normalized = str(channel_id).strip()
        if not normalized:
            raise ValueError("channel_id must be non-empty.")
        channel = self._measurement_service.get(normalized)
        if channel is None:
            raise KeyError(f"MeasurementChannel '{normalized}' is not available.")
        reference = channel.source_terminal
        reference_mapping = (
            reference.to_mapping()
            if reference is not None and callable(getattr(reference, "to_mapping", None))
            else None
        )
        return MeasurementChannelConfigurationReadModel(
            channel_id=str(channel.id),
            name=str(channel.name),
            source_id=str(channel.source_id) if channel.source_id is not None else None,
            source_equipment_type=(
                str(reference.equipment_type.value) if reference_mapping is not None else None
            ),
            source_terminal_reference=reference_mapping,
            signal_type=channel.signal_type.value,
            phase=channel.phase.value,
            unit=str(channel.unit),
            nominal_value=float(channel.nominal_value),
            scale=float(channel.scale),
            polarity=float(channel.polarity),
            timestamp_domain=channel.timestamp_domain,
            stale_after=channel.stale_after,
            producer_id=getattr(channel, "producer_id", None),
        )

    def configurations(self) -> tuple[MeasurementChannelConfigurationReadModel, ...]:
        registry = getattr(self._measurement_service, "channels", {})
        return tuple(self.configuration(channel_id) for channel_id in sorted(registry))

    def channels(self) -> tuple[MeasurementChannelReadModel, ...]:
        registry = getattr(self._measurement_service, "channels", {})
        return tuple(self.channel(channel_id) for channel_id in sorted(registry))

__all__ = [
    "ArchivedStudyResultReadModel",
    "StudyReadService",
    "StudyResultComparisonReadModel",
    "StudyResultNumericDeltaReadModel",
    "NetworkReadService",
    "ProtectionReadService",
    "MeasurementChannelReadService",
    "ReadService",
]
