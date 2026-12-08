from __future__ import annotations

import pytest

from core.measurement.measurement_channel import (
    MeasurementChannel,
    MeasurementPhase,
    MeasurementQuality,
    MeasurementSignalType,
)
from core.measurement.protection_scenario_measurement import ProtectionScenarioMeasurementAdapter
from core.model import Bus, EndpointReference, EquipmentType
from core.model.pt import PT
from core.network import (
    Network,
    PhaseDomainConductorNode,
    PhaseDomainNodeKind,
    SimpleWireConnection,
    TopologyEndpointReference,
)
from core.protection.input_contracts import normalize_protection_input_unit
from core.protection.protection_measurement_binding import ProtectionMeasurementBinding
from core.solver.short_circuit.fault_types import FaultType
from core.solver.short_circuit.result import ContributionStatus, ShortCircuitResult


def _pt_network(source: PT) -> Network:
    network = Network()
    buses = (
        Bus("BUS-1", nominal_voltage_kv=11.0),
        Bus("BUS-2", nominal_voltage_kv=11.0),
    )
    for bus in buses:
        network.add_bus(bus)
    network.add_potential_transformer(source)
    for index, (role, bus, phase) in enumerate((
        ("primary_a", buses[0], "A"),
        ("primary_b", buses[1], "B"),
    )):
        bus_endpoint = EndpointReference.bus(bus.id, f"attachment-{index}")
        terminal_endpoint = EndpointReference.terminal(
            equipment_type=EquipmentType.PT,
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


def _channel(source: PT, unit: str = "V") -> MeasurementChannel:
    return MeasurementChannel(
        id="MC-PT-SC",
        signal_type=MeasurementSignalType.VOLTAGE,
        source=source,
        source_terminal=EndpointReference.terminal(
            equipment_type=EquipmentType.PT,
            equipment_id=source.id,
            terminal_role="secondary_a",
        ),
        secondary_terminal=EndpointReference.terminal(
            equipment_type=EquipmentType.PT,
            equipment_id=source.id,
            terminal_role="secondary_b",
        ),
        phase=MeasurementPhase.AB,
        unit=unit,
        quality=MeasurementQuality.UNKNOWN,
    )


@pytest.mark.parametrize(("unit", "expected", "output_unit"), [("V", 110.0, "V"), ("kV", 0.11, "kV"), ("KV", 0.11, "kV"), ("kv", 0.11, "kV")])
def test_protection_scenario_converts_pt_voltage_without_mutating_live_channel(unit: str, expected: float, output_unit: str) -> None:
    source = PT("PT-SC", primary_voltage_kv=11.0, secondary_voltage_v=110.0)
    network = _pt_network(source)
    channel = _channel(source, unit)
    binding = ProtectionMeasurementBinding(
        binding_id="BIND-PT-SC",
        protection_element_id="RELAY-27",
        source_equipment_id="BUS-1",
        source_endpoint_reference=EndpointReference.bus("BUS-1", "attachment-0"),
        electrical_side="bus",
        measurement_type="voltage",
        phase_or_sequence="AB",
        result_quantity="sequence_bus_voltages_pu",
        instrument_id=source.id,
        instrument_ratio=source.voltage_ratio,
        channel_id=channel.id,
        relay_input_id="voltage",
    )
    result = ShortCircuitResult(
        FaultType.THREE_PHASE,
        0,
        "BUS-1",
        True,
        {
            "sequence_bus_voltage_status": ContributionStatus.COMPLETE,
            "sequence_bus_voltages_pu": {
                "BUS-1": {"positive": 1.0 + 0.0j},
                "BUS-2": {"positive": 1.0 + 0.0j},
            },
        },
        provenance={
            "project_id": "PROJECT-1",
            "activation_generation": 1,
            "topology_revision": network.state.topology_revision,
            "bus_voltage_bases_kv": {"BUS-1": 11.0, "BUS-2": 11.0},
        },
    )

    sample = ProtectionScenarioMeasurementAdapter().convert_voltage_pt_cvt_sample(
        scenario_id="SCENARIO-1",
        binding=binding,
        result=result,
        instrument=source,
        channel=channel,
        network=network,
    )

    assert sample.value == pytest.approx(expected)
    assert sample.unit == output_unit
    assert sample.provenance["secondary_voltage_v"] == pytest.approx(110.0)
    assert sample.phase_or_sequence == "AB"
    assert sample.instrument_id == source.id
    assert sample.binding_id == binding.binding_id
    assert sample.relay_input_id == binding.relay_input_id
    assert sample.provenance["primary_terminal_role"] == "primary_a"
    assert sample.provenance["source_equipment_id"] == "BUS-1"
    assert sample.provenance["electrical_side"] == "bus"
    assert sample.provenance["measurement_phase_pair"] == "AB"
    assert channel.raw_value == 0.0



@pytest.mark.parametrize(
    ("value", "unit", "measurement_type", "expected"),
    [
        (110.0, "V", "voltage", 110.0),
        (0.11, "kV", "voltage", 110.0),
        (0.11, "KV", "voltage", 110.0),
        (5.0, "A", "current", 5.0),
    ],
)
def test_protection_input_units_are_normalized_before_relay_contract_validation(
    value: float, unit: str, measurement_type: str, expected: float
) -> None:
    assert normalize_protection_input_unit(value, unit, measurement_type) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("unit", "measurement_type"),
    [("mV", "voltage"), ("kA", "current"), ("V", "current"), ("A", "voltage")],
)
def test_protection_input_unit_normalization_rejects_unsupported_units(
    unit: str, measurement_type: str
) -> None:
    with pytest.raises(ValueError):
        normalize_protection_input_unit(1.0, unit, measurement_type)



@pytest.mark.parametrize("unit", ["V", "kV", "KV", "kv"])
def test_voltage_protection_input_contract_accepts_case_insensitive_supported_units(unit):
    from types import SimpleNamespace

    from core.protection.input_contracts import validate_protection_input_contracts

    element = SimpleNamespace(
        enabled=True,
        function_code="27",
        element_id="RELAY-27",
        input_channel_ids={"voltage": "CH-27"},
        residual_current_input=None,
    )
    configuration = SimpleNamespace(project_id="PROJECT-1", elements=(element,))
    channel = SimpleNamespace(
        signal_type=MeasurementSignalType.VOLTAGE,
        phase=MeasurementPhase.AB,
        unit=unit,
    )

    assert validate_protection_input_contracts(
        configuration, {"CH-27": channel}
    ) == ()
