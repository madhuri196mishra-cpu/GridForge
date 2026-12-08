# ============================================================
# File: tests/core/measurement/test_measurement_conversion_contract.py
# GridForge V2 — GF-AUD-204 Measurement Conversion Contract Tests
# Author: Subhendu Mishra
# ============================================================

from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.analysis.line_flow import LineFlowResult
from core.measurement.measurement_channel import (
    MeasurementChannel,
    MeasurementPhase,
    MeasurementSignalType,
)
from core.measurement.measurement_generation import (
    MeasurementGeneration,
    PreparedMeasurementContext,
)
from core.model import Bus, EndpointReference, EquipmentType
from core.network import (Network, PhaseDomainConductorNode, PhaseDomainNodeKind, SimpleWireConnection, TopologyEndpointReference)
from core.model.ct import CurrentTransformer
from core.model.cvt import CapacitiveVoltageTransformer
from core.model.pt import PT
from core.solver.power_flow.result import PowerFlowResult


def _prepared_power_flow() -> SimpleNamespace:
    return SimpleNamespace(
        base_mva=100.0,
        bus_voltage_bases={"BUS-1": 11.0},
        input=SimpleNamespace(index_of=lambda bus_id: {"BUS-1": 0}[bus_id]),
    )


def _current_channel() -> MeasurementChannel:
    return MeasurementChannel(
        id="CH-I",
        signal_type=MeasurementSignalType.CURRENT,
        phase=MeasurementPhase.A,
        unit="A",
    )


def _voltage_channel(source) -> MeasurementChannel:
    equipment_type = (
        EquipmentType.PT
        if isinstance(source, PT)
        else EquipmentType.CAPACITIVEVOLTAGETRANSFORMER
    )
    terminal_a = "secondary_a" if equipment_type is EquipmentType.PT else "X1"
    terminal_b = "secondary_b" if equipment_type is EquipmentType.PT else "X2"
    return MeasurementChannel(
        id="CH-V",
        signal_type=MeasurementSignalType.VOLTAGE,
        source=source,
        source_terminal=EndpointReference.terminal(
            equipment_type=equipment_type, equipment_id=source.id, terminal_role=terminal_a
        ),
        secondary_terminal=EndpointReference.terminal(
            equipment_type=equipment_type, equipment_id=source.id, terminal_role=terminal_b
        ),
        phase=MeasurementPhase.AB,
        unit="V",
    )



def _voltage_network(source, instrument_type: str) -> Network:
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
        (roles[0], bus_a, "A"),
        (roles[1], bus_b, "B"),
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



def test_ct_conversion_is_pu_to_base_current_to_primary_to_secondary() -> None:
    source = CurrentTransformer(
        "CT-1",
        primary_rated_current_a=1000.0,
        secondary_rated_current_a=5.0,
    )
    quantity = LineFlowResult(
        line_id="L1",
        from_bus="BUS-1",
        to_bus="BUS-2",
        current_from=2.0 + 0.0j,
        current_to=0.0 + 0.0j,
        p_from=0.0,
        q_from=0.0,
        p_to=0.0,
        q_to=0.0,
        p_loss=0.0,
        q_balance=0.0,
    )
    context = PreparedMeasurementContext(
        source_id="CT-1",
        source_terminal=EndpointReference.terminal(equipment_type=EquipmentType.CURRENTTRANSFORMER, equipment_id="CT-1", terminal_role="P1"),
        bus_id="BUS-1",
        electrical_side="from",
        quantity=quantity,
    )

    value = MeasurementGeneration().generate_current(
        context,
        source,
        _current_channel(),
        prepared_power_flow=_prepared_power_flow(),
    )

    expected_base_a = 100.0 * 1000.0 / (3.0**0.5 * 11.0)
    assert value == pytest.approx(2.0 * expected_base_a / 200.0)


def test_pt_conversion_is_pu_to_primary_voltage_to_secondary_voltage() -> None:
    source = PT(
        "PT-1",
        primary_voltage_kv=11.0,
        secondary_voltage_v=110.0,
    )
    quantity = PowerFlowResult(
        success=True,
        iterations=1,
        error=0.0,
        pv_to_pq=(),
        history=(),
        message="ok",
        voltage_magnitudes=(1.1,),
        voltage_angles=(0.0,),
    )
    context = PreparedMeasurementContext(
        source_id="PT-1",
        source_terminal=EndpointReference.terminal(equipment_type=EquipmentType.PT, equipment_id="PT-1", terminal_role="primary_a"),
        bus_id="BUS-1",
        electrical_side=None,
        quantity=quantity,
    )

    value = MeasurementGeneration().generate_voltage(
        context,
        source,
        _voltage_channel(source),
        _prepared_power_flow(),
        network=_voltage_network(source, "PT"),
    )

    assert value == pytest.approx(121.0)


def test_pt_power_flow_voltage_respects_kv_channel_unit() -> None:
    source = PT("PT-KV", primary_voltage_kv=11.0, secondary_voltage_v=110.0)
    channel = _voltage_channel(source)
    channel.unit = "kV"
    context = PreparedMeasurementContext(
        "PT-KV",
        EndpointReference.terminal(
            equipment_type=EquipmentType.PT,
            equipment_id=source.id,
            terminal_role="primary_a",
        ),
        "BUS-1",
        None,
        _power_flow_result(),
    )

    value = MeasurementGeneration().generate_voltage(
        context,
        source,
        channel,
        _prepared_power_flow(),
        network=_voltage_network(source, "PT"),
    )

    assert value == pytest.approx(0.11)
    assert channel.raw_value == pytest.approx(0.11)


def test_cvt_uses_declared_voltage_ratio_not_a_pu_ratio_shortcut() -> None:
    source = CapacitiveVoltageTransformer(
        "CVT-1",
        rated_primary_voltage_kv=220.0,
        rated_secondary_voltage_v=110.0,
    )
    quantity = PowerFlowResult(
        success=True,
        iterations=1,
        error=0.0,
        pv_to_pq=(),
        history=(),
        message="ok",
        voltage_magnitudes=(1.0,),
        voltage_angles=(0.0,),
    )
    prepared = SimpleNamespace(
        base_mva=100.0,
        bus_voltage_bases={"BUS-1": 220.0},
        input=SimpleNamespace(index_of=lambda bus_id: 0),
    )
    context = PreparedMeasurementContext(
        source_id="CVT-1",
        source_terminal=EndpointReference.terminal(equipment_type=EquipmentType.CAPACITIVEVOLTAGETRANSFORMER, equipment_id="CVT-1", terminal_role="H1"),
        bus_id="BUS-1",
        electrical_side=None,
        quantity=quantity,
    )

    value = MeasurementGeneration().generate_voltage(
        context,
        source,
        _voltage_channel(source),
        prepared,
        network=_voltage_network(source, "CVT"),
    )

    assert value == pytest.approx(110.0)


def test_measurement_source_binding_rejects_mismatched_source_identity() -> None:
    source = CurrentTransformer("CT-actual")
    context = PreparedMeasurementContext(
        source_id="CT-requested",
        source_terminal=EndpointReference.terminal(equipment_type=EquipmentType.CURRENTTRANSFORMER, equipment_id="CT-requested", terminal_role="P1"),
        bus_id="BUS-1",
        electrical_side="from",
        quantity=LineFlowResult(
            line_id="L1",
            from_bus="BUS-1",
            to_bus="BUS-2",
            current_from=1.0,
            current_to=0.0,
            p_from=0.0,
            q_from=0.0,
            p_to=0.0,
            q_to=0.0,
            p_loss=0.0,
            q_balance=0.0,
        ),
    )

    with pytest.raises(ValueError, match="source_id"):
        MeasurementGeneration().generate_current(
            context,
            source,
            _current_channel(),
            prepared_power_flow=_prepared_power_flow(),
        )
