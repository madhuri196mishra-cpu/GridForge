# ============================================================
# File: tests/core/test_measurement_generation.py
# GridForge V2 — GF-AUD-204 Measurement Generation Tests
# Author: Subhendu Mishra
# ============================================================

from __future__ import annotations

from dataclasses import FrozenInstanceError
from pathlib import Path

import numpy as np
import pytest
from scipy.sparse import csr_matrix

from core.analysis.line_flow import LineFlowResult
from core.analysis.transformer_flow import TransformerFlowResult
from core.analysis.power_flow_preparation import PreparedPowerFlow
from core.model import Bus, EndpointReference, EquipmentType
from core.network import (Network, PhaseDomainConductorNode, PhaseDomainNodeKind, SimpleWireConnection, TopologyEndpointReference)
from core.model.ct import CTPolarity, CurrentTransformer
from core.model.cvt import CapacitiveVoltageTransformer
from core.model.pt import PT
from core.measurement.measurement_channel import (
    MeasurementChannel,
    MeasurementQuality,
    MeasurementSignalType,
)
from core.numerical.ybus import YBus
from core.solver.power_flow.input import PowerFlowBusType, PowerFlowInput
from core.solver.power_flow.result import PowerFlowResult
from core.solver.short_circuit.fault_types import FaultType
from core.solver.short_circuit.result import ShortCircuitResult
from core.measurement.measurement_generation import (
    MeasurementGeneration,
    PreparedMeasurementContext,
    UnsupportedMeasurementQuantity,
)


def _channel(signal_type: MeasurementSignalType) -> MeasurementChannel:
    unit = "A" if signal_type is MeasurementSignalType.CURRENT else "V"
    return MeasurementChannel(
        id="MC-01",
        signal_type=signal_type,
        unit=unit,
        quality=MeasurementQuality.UNKNOWN,
    )


def _voltage_channel(source) -> MeasurementChannel:
    equipment_type = EquipmentType.PT if isinstance(source, PT) else EquipmentType.CVT
    terminal_a = "secondary_a" if equipment_type is EquipmentType.PT else "X1"
    terminal_b = "secondary_b" if equipment_type is EquipmentType.PT else "X2"
    return MeasurementChannel(
        id=f"MC-{source.id}",
        signal_type=MeasurementSignalType.VOLTAGE,
        source=source,
        source_terminal=_terminal(equipment_type, source.id, terminal_a),
        secondary_terminal=_terminal(equipment_type, source.id, terminal_b),
        unit="V",
        quality=MeasurementQuality.UNKNOWN,
    )



def _terminal(equipment_type: EquipmentType, equipment_id: str, role: str) -> EndpointReference:
    return EndpointReference.terminal(equipment_type=equipment_type, equipment_id=equipment_id, terminal_role=role)


def _power_flow_result() -> PowerFlowResult:
    return PowerFlowResult(
        success=True,
        iterations=2,
        error=0.0,
        pv_to_pq=(),
        history=(0.0,),
        message="ok",
        voltage_magnitudes=(1.0, 0.95),
        voltage_angles=(0.0, -2.0),
    )


def _voltage_network(source, instrument_type: str, phase_roles: tuple[str, str] = ("A", "B")) -> Network:
    network = Network()
    bus_a = Bus("BUS-1", nominal_voltage_kv=11.0)
    bus_b = Bus("BUS-2", nominal_voltage_kv=11.0)
    network.add_bus(bus_a)
    network.add_bus(bus_b)
    if instrument_type == "PT":
        network.add_potential_transformer(source)
        roles = ("primary_a", "primary_b")
        equipment_type = EquipmentType.PT
    else:
        network.add_capacitive_voltage_transformer(source)
        roles = ("H1", "H2")
        equipment_type = EquipmentType.CAPACITIVEVOLTAGETRANSFORMER

    for index, (role, bus, phase) in enumerate((
        (roles[0], bus_a, phase_roles[0]),
        (roles[1], bus_b, phase_roles[1]),
    )):
        bus_endpoint = EndpointReference.bus(bus.id, f"attachment-{index}")
        terminal_endpoint = EndpointReference.terminal(
            equipment_type=equipment_type,
            equipment_id=source.id,
            terminal_role=role,
        )
        network.add_simple_wire_connection(SimpleWireConnection(
            f"{source.id}-PRIMARY-{index}",
            TopologyEndpointReference.from_terminal(terminal_endpoint),
            TopologyEndpointReference.from_bus(bus_endpoint),
        ))
        network.add_phase_domain_node(PhaseDomainConductorNode(
            node_id=f"{source.id}-BUS-{index}-{phase}",
            kind=PhaseDomainNodeKind.BUS_CONDUCTOR,
            conductor_role=phase,
            conductor_id=f"{bus.id}-CONDUCTOR-{phase}",
            bus_id=bus.id,
            topology_reference=TopologyEndpointReference.from_bus(bus_endpoint),
        ))
    network.rebuild_topology()
    return network


def _prepared_power_flow() -> PreparedPowerFlow:
    input_data = PowerFlowInput(
        bus_ids=("BUS-2", "BUS-1"),
        bus_types=(PowerFlowBusType.SLACK, PowerFlowBusType.PQ),
        p_spec=(0.0, -0.5),
        q_spec=(0.0, -0.2),
        q_min=(None, None),
        q_max=(None, None),
        initial_vm=(1.0, 1.0),
        initial_va=(0.0, 0.0),
    )
    ybus = YBus(
        matrix=csr_matrix(np.eye(2, dtype=complex)),
        bus_ids=input_data.bus_ids,
    )
    return PreparedPowerFlow(
        input=input_data,
        ybus=ybus,
        base_mva=100.0,
        bus_voltage_bases={"BUS-2": 11.0, "BUS-1": 11.0},
    )


def _current_base_a() -> float:
    return 100.0 * 1000.0 / (np.sqrt(3.0) * 11.0)


def test_prepared_context_is_immutable_and_does_not_store_solver_index() -> None:
    quantity = LineFlowResult("L1", "BUS-1", "BUS-2", 1 + 2j, 3 + 4j, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    context = PreparedMeasurementContext("CT-01", _terminal(EquipmentType.CURRENTTRANSFORMER, "CT-01", "P1"), "BUS-1", "from", quantity)
    assert context.quantity is quantity
    assert context.bus_id == "BUS-1"
    assert not hasattr(context, "bus_index")
    with pytest.raises(FrozenInstanceError):
        context.bus_id = "BUS-2"


def test_context_preserves_actual_analysis_quantity_without_core_objects() -> None:
    quantity = LineFlowResult("L1", "BUS-1", "BUS-2", 1 + 0j, 0j, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    context = PreparedMeasurementContext("CT-01", _terminal(EquipmentType.CURRENTTRANSFORMER, "CT-01", "P1"), "BUS-1", "from", quantity)
    assert context.quantity is quantity
    assert not hasattr(context.quantity, "network")
    assert not hasattr(context, "bus_index")


def test_line_current_uses_pu_to_base_to_ct_secondary_chain() -> None:
    result = LineFlowResult("L1", "BUS-1", "BUS-2", 2 + 3j, 4 + 5j, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    source = CurrentTransformer("CT-01", primary_rated_current_a=100, secondary_rated_current_a=5)
    channel = _channel(MeasurementSignalType.CURRENT)
    context = PreparedMeasurementContext("CT-01", _terminal(EquipmentType.CURRENTTRANSFORMER, "CT-01", "P1"), "BUS-1", "from", result)
    prepared = _prepared_power_flow()
    value = MeasurementGeneration().generate_current(context, source, channel, prepared_power_flow=prepared)
    assert value == pytest.approx((2 + 3j) * _current_base_a() / source.ratio)
    assert channel.raw_value == value


def test_transformer_current_uses_pu_to_base_to_ct_secondary_chain() -> None:
    result = TransformerFlowResult(
        transformer_id="T1", from_bus="BUS-1", to_bus="BUS-2",
        tap_ratio=1.0, phase_shift_deg=0.0,
        p_from=0.0, q_from=0.0, p_to=0.0, q_to=0.0,
        p_loss=0.0, q_loss=0.0, s_from_pu=0.0, s_to_pu=0.0,
        i_from_pu=1.5, i_to_pu=0.7,
    )
    source = CurrentTransformer("CT-01", primary_rated_current_a=100, secondary_rated_current_a=5)
    channel = _channel(MeasurementSignalType.CURRENT)
    context = PreparedMeasurementContext("CT-01", _terminal(EquipmentType.CURRENTTRANSFORMER, "CT-01", "P1"), "BUS-1", "from", result)
    value = MeasurementGeneration().generate_current(context, source, channel, prepared_power_flow=_prepared_power_flow())
    assert value == pytest.approx(result.i_from_pu * _current_base_a() / source.ratio)


def test_current_conversion_requires_prepared_numerical_base() -> None:
    result = LineFlowResult("L1", "BUS-1", "BUS-2", 2 + 0j, 0j, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    source = CurrentTransformer("CT-01")
    channel = _channel(MeasurementSignalType.CURRENT)
    context = PreparedMeasurementContext("CT-01", _terminal(EquipmentType.CURRENTTRANSFORMER, "CT-01", "P1"), "BUS-1", "from", result)
    with pytest.raises(TypeError, match="prepared_power_flow"):
        MeasurementGeneration().generate_current(context, source, channel, prepared_power_flow=None)


def test_endpoint_correlation_rejects_positional_bus_guessing() -> None:
    result = LineFlowResult("L1", "BUS-1", "BUS-2", 2 + 0j, 3 + 0j, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    source = CurrentTransformer("CT-01")
    channel = _channel(MeasurementSignalType.CURRENT)
    context = PreparedMeasurementContext("CT-01", _terminal(EquipmentType.CURRENTTRANSFORMER, "CT-01", "P1"), "BUS-WRONG", "from", result)
    with pytest.raises(UnsupportedMeasurementQuantity):
        MeasurementGeneration().generate_current(context, source, channel, prepared_power_flow=_prepared_power_flow())


def test_power_flow_voltage_uses_bus_id_and_physical_voltage_base() -> None:
    prepared = _prepared_power_flow()
    result = _power_flow_result()
    source = PT("PT-01", primary_voltage_kv=11, secondary_voltage_v=110)
    channel = _voltage_channel(source)
    context = PreparedMeasurementContext("PT-01", _terminal(EquipmentType.PT, "PT-01", "primary_a"), "BUS-1", None, result)
    value = MeasurementGeneration().generate_voltage(context, source, channel, prepared, network=_voltage_network(source, "PT"))
    assert value == pytest.approx(result.voltage_magnitudes[prepared.input.index_of("BUS-1")] * 11000.0 / source.voltage_ratio)
    assert value != result.voltage_magnitudes[0] / source.voltage_ratio


def test_cvt_voltage_uses_existing_power_flow_quantity() -> None:
    prepared = _prepared_power_flow()
    result = _power_flow_result()
    source = CapacitiveVoltageTransformer("CVT-01", rated_primary_voltage_kv=220, rated_secondary_voltage_v=110)
    channel = _voltage_channel(source)
    context = PreparedMeasurementContext("CVT-01", _terminal(EquipmentType.CAPACITIVEVOLTAGETRANSFORMER, "CVT-01", "H1"), "BUS-2", None, result)
    value = MeasurementGeneration().generate_voltage(context, source, channel, prepared, network=_voltage_network(source, "CVT"))
    assert value == pytest.approx(result.voltage_magnitudes[prepared.input.index_of("BUS-2")] * 11000.0 / source.voltage_ratio)


def test_voltage_generation_rejects_reversed_pt_secondary_pair() -> None:
    source = PT("PT-REVERSED", primary_voltage_kv=11, secondary_voltage_v=110)
    network = _voltage_network(source, "PT")
    context = PreparedMeasurementContext(
        "PT-REVERSED",
        _terminal(EquipmentType.PT, "PT-REVERSED", "primary_a"),
        "BUS-1",
        None,
        _power_flow_result(),
    )
    channel = MeasurementChannel(
        id="MC-PT-REVERSED",
        signal_type=MeasurementSignalType.VOLTAGE,
        source=source,
        source_terminal=_terminal(EquipmentType.PT, "PT-REVERSED", "secondary_b"),
        secondary_terminal=_terminal(EquipmentType.PT, "PT-REVERSED", "secondary_a"),
        unit="V",
        quality=MeasurementQuality.UNKNOWN,
    )

    with pytest.raises(UnsupportedMeasurementQuantity, match="reversed or incomplete"):
        MeasurementGeneration().generate_voltage(
            context, source, channel, _prepared_power_flow(), network=network
        )


def test_post_fault_phase_to_phase_voltage_uses_sequence_bus_phasors_and_instrument_ratio() -> None:
    source = PT("PT-SC", primary_voltage_kv=11, secondary_voltage_v=110)
    network = _voltage_network(source, "PT")
    result = ShortCircuitResult(
        FaultType.THREE_PHASE,
        0,
        "BUS-1",
        True,
        {
            "sequence_bus_voltage_status": "COMPLETE",
            "sequence_bus_voltages_pu": {
                "BUS-1": {"positive": 0.8 + 0.0j},
                "BUS-2": {"positive": 0.8 + 0.0j},
            },
        },
        provenance={"bus_voltage_bases_kv": {"BUS-1": 11.0, "BUS-2": 11.0}},
    )
    context = PreparedMeasurementContext(
        "PT-SC",
        _terminal(EquipmentType.PT, "PT-SC", "primary_a"),
        "BUS-1",
        None,
        result,
    )
    channel = MeasurementChannel(
        id="MC-PT-SC",
        signal_type=MeasurementSignalType.VOLTAGE,
        source=source,
        source_terminal=_terminal(EquipmentType.PT, "PT-SC", "secondary_a"),
        secondary_terminal=_terminal(EquipmentType.PT, "PT-SC", "secondary_b"),
        unit="V",
        quality=MeasurementQuality.UNKNOWN,
    )

    value = MeasurementGeneration().generate_short_circuit_voltage(
        context, source, channel, network=network
    )

    assert value == pytest.approx(88.0)
    assert channel.raw_value == pytest.approx(88.0)


def test_post_fault_voltage_rejects_phase_to_neutral_without_neutral_phasor() -> None:
    source = PT("PT-SC-PN", primary_voltage_kv=11, secondary_voltage_v=110)
    network = _voltage_network(source, "PT", phase_roles=("A", "N"))
    result = ShortCircuitResult(
        FaultType.THREE_PHASE,
        0,
        "BUS-1",
        True,
        {
            "sequence_bus_voltage_status": "COMPLETE",
            "sequence_bus_voltages_pu": {
                "BUS-1": {"positive": 1.0 + 0.0j},
                "BUS-2": {"positive": 0.0 + 0.0j},
            },
        },
        provenance={"bus_voltage_bases_kv": {"BUS-1": 11.0, "BUS-2": 11.0}},
    )
    context = PreparedMeasurementContext(
        "PT-SC-PN",
        _terminal(EquipmentType.PT, "PT-SC-PN", "primary_a"),
        "BUS-1",
        None,
        result,
    )
    channel = MeasurementChannel(
        id="MC-PT-SC-PN",
        signal_type=MeasurementSignalType.VOLTAGE,
        source=source,
        source_terminal=_terminal(EquipmentType.PT, "PT-SC-PN", "secondary_a"),
        secondary_terminal=_terminal(EquipmentType.PT, "PT-SC-PN", "secondary_b"),
        unit="V",
        quality=MeasurementQuality.UNKNOWN,
    )

    with pytest.raises(UnsupportedMeasurementQuantity, match="physical neutral-conductor voltage"):
        MeasurementGeneration().generate_short_circuit_voltage(
            context, source, channel, network=network
        )


def test_voltage_generation_rejects_bus_on_opposite_pt_primary_side() -> None:
    prepared = _prepared_power_flow()
    result = _power_flow_result()
    source = PT("PT-TOPOLOGY", primary_voltage_kv=11, secondary_voltage_v=110)
    channel = _voltage_channel(source)
    context = PreparedMeasurementContext(
        "PT-TOPOLOGY",
        _terminal(EquipmentType.PT, "PT-TOPOLOGY", "primary_a"),
        "BUS-2",
        None,
        result,
    )
    with pytest.raises(UnsupportedMeasurementQuantity, match="not connected"):
        MeasurementGeneration().generate_voltage(
            context, source, channel, prepared,
            network=_voltage_network(source, "PT"),
        )


def test_cvt_voltage_uses_existing_power_flow_quantity() -> None:
    prepared = _prepared_power_flow()
    result = _power_flow_result()
    source = CapacitiveVoltageTransformer("CVT-01", rated_primary_voltage_kv=220, rated_secondary_voltage_v=110)
    channel = _voltage_channel(source)
    context = PreparedMeasurementContext("CVT-01", _terminal(EquipmentType.CAPACITIVEVOLTAGETRANSFORMER, "CVT-01", "H1"), "BUS-2", None, result)
    value = MeasurementGeneration().generate_voltage(
        context, source, channel, prepared, network=_voltage_network(source, "CVT")
    )
    assert value == pytest.approx(result.voltage_magnitudes[prepared.input.index_of("BUS-2")] * 11000.0 / source.voltage_ratio)



def test_ct_polarity_is_taken_from_authoritative_source() -> None:
    result = LineFlowResult("L1", "BUS-1", "BUS-2", 2 + 0j, 0j, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    source = CurrentTransformer("CT-01", primary_rated_current_a=100, secondary_rated_current_a=5, polarity=CTPolarity.P2_P1)
    channel = _channel(MeasurementSignalType.CURRENT)
    context = PreparedMeasurementContext("CT-01", _terminal(EquipmentType.CURRENTTRANSFORMER, "CT-01", "P1"), "BUS-1", "from", result)
    value = MeasurementGeneration().generate_current(context, source, channel, prepared_power_flow=_prepared_power_flow())
    assert value == pytest.approx(-result.current_from * _current_base_a() / source.ratio)


def test_out_of_service_source_marks_channel_unavailable() -> None:
    result = LineFlowResult("L1", "BUS-1", "BUS-2", 2 + 0j, 0j, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    source = CurrentTransformer("CT-01", in_service=False)
    channel = _channel(MeasurementSignalType.CURRENT)
    context = PreparedMeasurementContext("CT-01", _terminal(EquipmentType.CURRENTTRANSFORMER, "CT-01", "P1"), "BUS-1", "from", result)
    MeasurementGeneration().generate_current(context, source, channel, prepared_power_flow=_prepared_power_flow())
    assert channel.available is False


def test_supported_short_circuit_fault_quantity_uses_pu_to_base_to_ct_chain() -> None:
    result = ShortCircuitResult(FaultType.THREE_PHASE, 1, "BUS-2", True, {"fault_current": 5 + 1j, "fault_current_magnitude": 5.099})
    source = CurrentTransformer("CT-01")
    channel = _channel(MeasurementSignalType.CURRENT)
    context = PreparedMeasurementContext("CT-01", _terminal(EquipmentType.CURRENTTRANSFORMER, "CT-01", "P1"), "BUS-2", None, result)
    value = MeasurementGeneration().generate_short_circuit(context, source, channel, "fault_current", prepared_power_flow=_prepared_power_flow())
    assert value == pytest.approx((5 + 1j) * _current_base_a() / source.ratio)


def test_short_circuit_requires_prepared_numerical_base() -> None:
    result = ShortCircuitResult(FaultType.THREE_PHASE, 1, "BUS-2", True, {"fault_current": 5 + 1j})
    source = CurrentTransformer("CT-01")
    channel = _channel(MeasurementSignalType.CURRENT)
    context = PreparedMeasurementContext("CT-01", _terminal(EquipmentType.CURRENTTRANSFORMER, "CT-01", "P1"), "BUS-2", None, result)
    with pytest.raises(TypeError, match="prepared_power_flow"):
        MeasurementGeneration().generate_short_circuit(context, source, channel, "fault_current", prepared_power_flow=None)


def test_short_circuit_phase_family_consumes_existing_member() -> None:
    result = ShortCircuitResult(FaultType.LINE_LINE, 1, "BUS-2", True, {"phase_currents": {"Ia": 2 + 1j, "Ib": 3 + 0j, "Ic": 0j}})
    source = CurrentTransformer("CT-01")
    channel = _channel(MeasurementSignalType.CURRENT)
    context = PreparedMeasurementContext("CT-01", _terminal(EquipmentType.CURRENTTRANSFORMER, "CT-01", "P1"), "BUS-2", None, result)
    value = MeasurementGeneration().generate_short_circuit(context, source, channel, "phase_currents.Ia", prepared_power_flow=_prepared_power_flow())
    assert value == pytest.approx((2 + 1j) * _current_base_a() / source.ratio)


def test_arbitrary_short_circuit_branch_mapping_is_rejected() -> None:
    result = ShortCircuitResult(FaultType.THREE_PHASE, 1, "BUS-2", True, {"fault_current": 5 + 1j})
    source = CurrentTransformer("CT-01")
    channel = _channel(MeasurementSignalType.CURRENT)
    context = PreparedMeasurementContext("CT-01", _terminal(EquipmentType.CURRENTTRANSFORMER, "CT-01", "P1"), "BUS-2", "from", result)
    with pytest.raises(UnsupportedMeasurementQuantity, match="branch"):
        MeasurementGeneration().generate_short_circuit(context, source, channel, "branch_current", prepared_power_flow=_prepared_power_flow())


def test_post_fault_bus_voltage_mapping_is_rejected() -> None:
    result = ShortCircuitResult(FaultType.THREE_PHASE, 1, "BUS-2", True, {"fault_current": 5 + 1j, "Vprefault": 1 + 0j})
    source = PT("PT-01")
    channel = _voltage_channel(source)
    context = PreparedMeasurementContext("PT-01", _terminal(EquipmentType.PT, "PT-01", "primary_a"), "BUS-1", None, result)
    with pytest.raises(UnsupportedMeasurementQuantity, match="power-flow voltage"):
        MeasurementGeneration().generate_voltage(
            context, source, channel, _prepared_power_flow(),
            network=_voltage_network(source, "PT"),
        )


def test_measurement_generation_has_no_forbidden_dependencies() -> None:
    path = Path(__file__).parents[2] / "core" / "measurement" / "measurement_generation.py"
    text = path.read_text(encoding="utf-8")
    forbidden = (
        "PowerFlowAnalysis", "ShortCircuitAnalysis", "PowerFlowSolver", "ShortCircuitSolver",
        "Network", "Bus", "Terminal", "CurrentTransformer", "CapacitiveVoltageTransformer",
    )
    assert not any(f"import {name}" in text for name in forbidden)
    assert "from core.model.ct" not in text
    assert "from core.model.pt" not in text
    assert "from core.model.cvt" not in text



def test_post_fault_voltage_updates_kv_channel_in_kv_but_returns_canonical_volts() -> None:
    source = PT("PT-SC-KV", primary_voltage_kv=11, secondary_voltage_v=110)
    network = _voltage_network(source, "PT")
    result = ShortCircuitResult(
        FaultType.THREE_PHASE,
        0,
        "BUS-1",
        True,
        {
            "sequence_bus_voltage_status": "COMPLETE",
            "sequence_bus_voltages_pu": {
                "BUS-1": {"positive": 0.8 + 0.0j},
                "BUS-2": {"positive": 0.8 + 0.0j},
            },
        },
        provenance={"bus_voltage_bases_kv": {"BUS-1": 11.0, "BUS-2": 11.0}},
    )
    context = PreparedMeasurementContext(
        "PT-SC-KV",
        _terminal(EquipmentType.PT, "PT-SC-KV", "primary_a"),
        "BUS-1",
        None,
        result,
    )
    channel = MeasurementChannel(
        id="MC-PT-SC-KV",
        signal_type=MeasurementSignalType.VOLTAGE,
        source=source,
        source_terminal=_terminal(EquipmentType.PT, "PT-SC-KV", "secondary_a"),
        secondary_terminal=_terminal(EquipmentType.PT, "PT-SC-KV", "secondary_b"),
        unit="kV",
        quality=MeasurementQuality.UNKNOWN,
    )

    value_v = MeasurementGeneration().generate_short_circuit_voltage(
        context, source, channel, network=network, update_channel=True
    )

    assert value_v == pytest.approx(88.0)
    assert channel.raw_value == pytest.approx(0.088)
