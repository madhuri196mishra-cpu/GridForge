from core.application.commands.phase_domain_conductor_commands import (
    UpdatePhaseDomainConnectionCommand,
    UpdatePhaseDomainNodeCommand,
)
from core.network.phase_domain_conductor_network import (
    PhaseDomainConnection,
    PhaseDomainConnectionKind,
    PhaseDomainConductorNode,
    PhaseDomainNodeKind,
)


def _node(*, source_reference: str) -> PhaseDomainConductorNode:
    return PhaseDomainConductorNode(
        node_id="node-a",
        kind=PhaseDomainNodeKind.EQUIPMENT_TERMINAL,
        conductor_role="A",
        conductor_id="cable-a-phase-a",
        equipment_id="equipment-a",
        terminal_role="A",
        source_reference=source_reference,
    )


def _connection(*, impedance: complex) -> PhaseDomainConnection:
    return PhaseDomainConnection(
        connection_id="segment-a",
        kind=PhaseDomainConnectionKind.CONTINUITY,
        from_node_id="node-a",
        to_node_id="node-b",
        impedance_ohm=impedance,
    )


def test_update_node_command_inverse_restores_previous_immutable_snapshot():
    previous = _node(source_reference="drawing-1")
    updated = _node(source_reference="drawing-2")

    command = UpdatePhaseDomainNodeCommand(node=updated, previous=previous)
    inverse = command.inverse()

    assert inverse.payload["node"] == previous
    assert inverse.payload["previous"] == updated
    assert inverse.payload["node"].node_id == command.payload["node"].node_id


def test_update_node_command_rejects_identity_change():
    previous = _node(source_reference="drawing-1")
    updated = PhaseDomainConductorNode(
        node_id="different-node",
        kind=PhaseDomainNodeKind.EQUIPMENT_TERMINAL,
        conductor_role="A",
        conductor_id="cable-a-phase-a",
        equipment_id="equipment-a",
        terminal_role="A",
    )

    try:
        UpdatePhaseDomainNodeCommand(node=updated, previous=previous)
    except ValueError as exc:
        assert "preserve its canonical node_id" in str(exc)
    else:
        raise AssertionError("Node identity changes must be rejected.")


def test_update_connection_command_inverse_restores_previous_impedance():
    previous = _connection(impedance=0.1 + 0.2j)
    updated = _connection(impedance=0.3 + 0.4j)

    command = UpdatePhaseDomainConnectionCommand(
        connection=updated, previous=previous
    )
    inverse = command.inverse()

    assert inverse.payload["connection"] == previous
    assert inverse.payload["previous"] == updated
    assert inverse.payload["connection"].connection_id == command.payload["connection"].connection_id


def test_update_connection_command_rejects_identity_change():
    previous = _connection(impedance=0.1 + 0.2j)
    updated = PhaseDomainConnection(
        connection_id="different-segment",
        kind=PhaseDomainConnectionKind.CONTINUITY,
        from_node_id="node-a",
        to_node_id="node-b",
        impedance_ohm=0.3 + 0.4j,
    )

    try:
        UpdatePhaseDomainConnectionCommand(
            connection=updated, previous=previous
        )
    except ValueError as exc:
        assert "preserve its canonical connection_id" in str(exc)
    else:
        raise AssertionError("Segment identity changes must be rejected.")

from core.application.services.phase_domain_conductor_service import (
    PhaseDomainConductorNetworkCommandHandlers,
)


def test_handler_registry_exposes_all_phase_domain_mutation_commands():
    handlers = PhaseDomainConductorNetworkCommandHandlers().handlers()

    assert set(handlers) == {
        "connectivity.create_phase_domain_node",
        "connectivity.update_phase_domain_node",
        "connectivity.remove_phase_domain_node",
        "connectivity.create_phase_domain_connection",
        "connectivity.update_phase_domain_connection",
        "connectivity.remove_phase_domain_connection",
    }
