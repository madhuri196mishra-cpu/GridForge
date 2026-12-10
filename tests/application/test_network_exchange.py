from __future__ import annotations

import pytest

from core.application.network_exchange import (
    TERMINAL_CURRENT_INJECTION_CHANNEL,
    NetworkExchangeResolutionError,
    NetworkExchangeResolver,
    TerminalCurrentInjection,
    TerminalCurrentInjectionBatch,
)
from core.application.solver_provider import ElectricalExchange, ElectricalExchangeFrame
from core.model.endpoint_reference import EndpointReference, EquipmentType
from core.network.phase_domain_conductor_network import (
    PhaseDomainConductorNetwork,
    PhaseDomainConductorNode,
    PhaseDomainNodeKind,
)
from core.network.topology_endpoint_reference import TopologyEndpointReference


def _terminal_reference():
    return TopologyEndpointReference.from_terminal(
        EndpointReference.terminal(
            equipment_type=EquipmentType.BREAKER,
            equipment_id="CB-1",
            terminal_role="from",
        )
    )


def _network(*, revision=12, duplicate=False):
    reference = _terminal_reference()
    nodes = [
        PhaseDomainConductorNode(
            node_id="cb-from-phase-a",
            kind=PhaseDomainNodeKind.EQUIPMENT_TERMINAL,
            conductor_role="A",
            conductor_id="conductor-a",
            equipment_id="CB-1",
            terminal_role="from",
            bus_id="BUS-1",
            topology_reference=reference,
        )
    ]
    if duplicate:
        nodes.append(PhaseDomainConductorNode(
            node_id="cb-from-phase-a-duplicate",
            kind=PhaseDomainNodeKind.EQUIPMENT_TERMINAL,
            conductor_role="A",
            conductor_id="conductor-a-duplicate",
            equipment_id="CB-1",
            terminal_role="from",
            bus_id="BUS-1",
            topology_reference=reference,
        ))
    return PhaseDomainConductorNetwork(
        project_id="PROJECT-1",
        activation_generation=7,
        topology_revision=revision,
        nodes=tuple(sorted(nodes, key=lambda item: item.node_id)),
        connections=(),
    )


def _frame(*, revision=12):
    return ElectricalExchangeFrame(
        epoch=3,
        time=0.15,
        bus_voltages_pu={"BUS-1": 0.99 + 0.01j},
        voltage_base_kv_by_bus={"BUS-1": 13.8},
        current_base_a_by_bus={"BUS-1": 100.0},
        phase_ids_by_bus={"BUS-1": ("phase-A", "phase-B", "phase-C")},
        power_base_mva=10.0,
        frequency_hz=50.0,
        topology_revision=revision,
        channels={
            "power_flow_operating_point": {
                "project_id": "PROJECT-1",
                "activation_generation": 7,
                "topology_revision": revision,
            }
        },
    )


def _exchange(source, current):
    item = TerminalCurrentInjection(
        terminal_reference=_terminal_reference(),
        conductor_role="A",
        phase_identity="phase-A",
        current_a=current,
    )
    return ElectricalExchange(
        source_instance_id=source,
        channel=TERMINAL_CURRENT_INJECTION_CHANNEL,
        payload=TerminalCurrentInjectionBatch((item,)),
    )


def _phase_map():
    return {("BUS-1", "A"): "phase-A"}


def test_resolver_routes_and_aggregates_explicit_terminal_currents_in_per_unit():
    result = NetworkExchangeResolver.resolve(
        _frame(),
        _network(),
        (_exchange("generator-1", 10 + 5j), _exchange("motor-1", 20 - 2j)),
        phase_identity_by_bus_role=_phase_map(),
    )

    assert result.project_id == "PROJECT-1"
    assert result.activation_generation == 7
    assert result.topology_revision == 12
    assert result.epoch == 3
    assert result.time == pytest.approx(0.15)
    assert result.current_injections_pu_by_bus_phase[("BUS-1", "phase-A")] == pytest.approx(
        0.3 + 0.03j
    )
    assert len(result.contributions) == 2


def test_demand_and_state_channels_are_not_interpreted_as_current_injections():
    demand = ElectricalExchange(
        source_instance_id="load-1",
        channel="load.zip_demand",
        payload={"p_kw": 125.0, "q_kvar": 35.0},
    )
    state = ElectricalExchange(
        source_instance_id="motor-1",
        channel="motor.induction_dq.state",
        payload={"rotor_speed_rad_s": 150.0},
    )

    result = NetworkExchangeResolver.resolve(
        _frame(), _network(), (demand, state),
        phase_identity_by_bus_role=_phase_map(),
    )

    assert result.current_injections_pu_by_bus_phase == {}
    assert result.contributions == ()


def test_resolver_rejects_topology_activation_or_revision_mismatch():
    with pytest.raises(NetworkExchangeResolutionError, match="project activation and topology"):
        NetworkExchangeResolver.resolve(
            _frame(), _network(revision=13), (_exchange("generator-1", 10j),),
            phase_identity_by_bus_role=_phase_map(),
        )


def test_resolver_rejects_ambiguous_terminal_conductor_binding():
    with pytest.raises(NetworkExchangeResolutionError, match="exactly one phase-domain node"):
        NetworkExchangeResolver.resolve(
            _frame(), _network(duplicate=True), (_exchange("generator-1", 10j),),
            phase_identity_by_bus_role=_phase_map(),
        )


def test_resolver_requires_explicit_phase_identity_mapping():
    with pytest.raises(NetworkExchangeResolutionError, match="explicit Application phase map"):
        NetworkExchangeResolver.resolve(
            _frame(), _network(), (_exchange("generator-1", 10j),),
            phase_identity_by_bus_role={},
        )


def test_injection_payload_on_reserved_channel_must_use_typed_batch():
    invalid = ElectricalExchange(
        source_instance_id="generator-1",
        channel=TERMINAL_CURRENT_INJECTION_CHANNEL,
        payload={"current_a": 10.0},
    )
    with pytest.raises(NetworkExchangeResolutionError, match="TerminalCurrentInjectionBatch"):
        NetworkExchangeResolver.resolve(
            _frame(), _network(), (invalid,),
            phase_identity_by_bus_role=_phase_map(),
        )


def test_terminal_current_contract_rejects_wrong_sign_and_non_finite_values():
    with pytest.raises(ValueError, match="positive_into_network"):
        TerminalCurrentInjection(
            terminal_reference=_terminal_reference(),
            conductor_role="A",
            phase_identity="phase-A",
            current_a=10.0,
            current_sign_convention="positive_out_of_network",
        )
    with pytest.raises(ValueError, match="finite"):
        TerminalCurrentInjection(
            terminal_reference=_terminal_reference(),
            conductor_role="A",
            phase_identity="phase-A",
            current_a=complex(float("inf"), 0.0),
        )


def test_terminal_current_contract_rejects_non_numeric_payload():
    with pytest.raises(TypeError, match="finite complex numeric"):
        TerminalCurrentInjection(
            terminal_reference=_terminal_reference(),
            conductor_role="A",
            phase_identity="phase-A",
            current_a="12.5",
        )
