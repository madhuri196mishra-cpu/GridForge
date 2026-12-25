"""Immutable Application commands for physical conductor graph mutations."""
from __future__ import annotations

from uuid import UUID, uuid4

from core.network.phase_domain_conductor_network import (
    PhaseDomainConductorNode,
    PhaseDomainConnection,
)
from ..command import Command
from ..reversible import ReversibleCommand

CREATE_PHASE_DOMAIN_NODE = "connectivity.create_phase_domain_node"
UPDATE_PHASE_DOMAIN_NODE = "connectivity.update_phase_domain_node"
REMOVE_PHASE_DOMAIN_NODE = "connectivity.remove_phase_domain_node"
CREATE_PHASE_DOMAIN_CONNECTION = "connectivity.create_phase_domain_connection"
UPDATE_PHASE_DOMAIN_CONNECTION = "connectivity.update_phase_domain_connection"
REMOVE_PHASE_DOMAIN_CONNECTION = "connectivity.remove_phase_domain_connection"
SET_PHASE_DOMAIN_EARTH_DOMAIN = "connectivity.set_phase_domain_earth_domain"


class CreatePhaseDomainNodeCommand(ReversibleCommand):
    def __init__(self, *, node: PhaseDomainConductorNode, command_id: UUID | None = None,
                 correlation_id: UUID | None = None, causation_id: UUID | None = None) -> None:
        if not isinstance(node, PhaseDomainConductorNode):
            raise TypeError("node must be a PhaseDomainConductorNode.")
        super().__init__(command_type=CREATE_PHASE_DOMAIN_NODE, payload={"node": node},
                         command_id=command_id or uuid4(), correlation_id=correlation_id,
                         causation_id=causation_id)

    def inverse(self) -> Command:
        node = self.payload["node"]
        return RemovePhaseDomainNodeCommand(node_id=node.node_id, node=node,
                                             correlation_id=self.correlation_id,
                                             causation_id=self.command_id)


class UpdatePhaseDomainNodeCommand(ReversibleCommand):
    def __init__(self, *, node: PhaseDomainConductorNode, previous: PhaseDomainConductorNode,
                 command_id: UUID | None = None, correlation_id: UUID | None = None,
                 causation_id: UUID | None = None) -> None:
        if not isinstance(node, PhaseDomainConductorNode) or not isinstance(previous, PhaseDomainConductorNode):
            raise TypeError("node and previous must be PhaseDomainConductorNode instances.")
        if node.node_id != previous.node_id:
            raise ValueError("Updated node must preserve its canonical node_id.")
        super().__init__(command_type=UPDATE_PHASE_DOMAIN_NODE,
                         payload={"node": node, "previous": previous},
                         command_id=command_id or uuid4(), correlation_id=correlation_id,
                         causation_id=causation_id)

    def inverse(self) -> Command:
        return UpdatePhaseDomainNodeCommand(
            node=self.payload["previous"], previous=self.payload["node"],
            correlation_id=self.correlation_id, causation_id=self.command_id,
        )


class UpdatePhaseDomainConnectionCommand(ReversibleCommand):
    def __init__(self, *, connection: PhaseDomainConnection, previous: PhaseDomainConnection,
                 command_id: UUID | None = None, correlation_id: UUID | None = None,
                 causation_id: UUID | None = None) -> None:
        if not isinstance(connection, PhaseDomainConnection) or not isinstance(previous, PhaseDomainConnection):
            raise TypeError("connection and previous must be PhaseDomainConnection instances.")
        if connection.connection_id != previous.connection_id:
            raise ValueError("Updated segment must preserve its canonical connection_id.")
        super().__init__(command_type=UPDATE_PHASE_DOMAIN_CONNECTION,
                         payload={"connection": connection, "previous": previous},
                         command_id=command_id or uuid4(), correlation_id=correlation_id,
                         causation_id=causation_id)

    def inverse(self) -> Command:
        return UpdatePhaseDomainConnectionCommand(
            connection=self.payload["previous"], previous=self.payload["connection"],
            correlation_id=self.correlation_id, causation_id=self.command_id,
        )


class RemovePhaseDomainNodeCommand(ReversibleCommand):
    def __init__(self, *, node_id: str, node: PhaseDomainConductorNode | None = None,
                 command_id: UUID | None = None, correlation_id: UUID | None = None,
                 causation_id: UUID | None = None) -> None:
        if not isinstance(node_id, str) or not node_id.strip():
            raise ValueError("node_id must be non-empty.")
        if node is not None and (not isinstance(node, PhaseDomainConductorNode) or node.node_id != node_id):
            raise ValueError("node snapshot must match node_id.")
        super().__init__(command_type=REMOVE_PHASE_DOMAIN_NODE,
                         payload={"node_id": node_id.strip(), "node": node},
                         command_id=command_id or uuid4(), correlation_id=correlation_id,
                         causation_id=causation_id)

    def inverse(self) -> Command:
        node = self.payload.get("node")
        if not isinstance(node, PhaseDomainConductorNode):
            raise ValueError("Removing a phase-domain node requires its immutable snapshot for undo.")
        return CreatePhaseDomainNodeCommand(node=node, correlation_id=self.correlation_id,
                                             causation_id=self.command_id)


class CreatePhaseDomainConnectionCommand(ReversibleCommand):
    def __init__(self, *, connection: PhaseDomainConnection, command_id: UUID | None = None,
                 correlation_id: UUID | None = None, causation_id: UUID | None = None) -> None:
        if not isinstance(connection, PhaseDomainConnection):
            raise TypeError("connection must be a PhaseDomainConnection.")
        super().__init__(command_type=CREATE_PHASE_DOMAIN_CONNECTION,
                         payload={"connection": connection}, command_id=command_id or uuid4(),
                         correlation_id=correlation_id, causation_id=causation_id)

    def inverse(self) -> Command:
        connection = self.payload["connection"]
        return RemovePhaseDomainConnectionCommand(
            connection_id=connection.connection_id, connection=connection,
            correlation_id=self.correlation_id, causation_id=self.command_id,
        )


class RemovePhaseDomainConnectionCommand(ReversibleCommand):
    def __init__(self, *, connection_id: str, connection: PhaseDomainConnection | None = None,
                 command_id: UUID | None = None, correlation_id: UUID | None = None,
                 causation_id: UUID | None = None) -> None:
        if not isinstance(connection_id, str) or not connection_id.strip():
            raise ValueError("connection_id must be non-empty.")
        if connection is not None and (
            not isinstance(connection, PhaseDomainConnection)
            or connection.connection_id != connection_id
        ):
            raise ValueError("connection snapshot must match connection_id.")
        super().__init__(command_type=REMOVE_PHASE_DOMAIN_CONNECTION,
                         payload={"connection_id": connection_id.strip(), "connection": connection},
                         command_id=command_id or uuid4(), correlation_id=correlation_id,
                         causation_id=causation_id)

    def inverse(self) -> Command:
        connection = self.payload.get("connection")
        if not isinstance(connection, PhaseDomainConnection):
            raise ValueError("Removing a phase-domain connection requires its immutable snapshot for undo.")
        return CreatePhaseDomainConnectionCommand(connection=connection,
                                                   correlation_id=self.correlation_id,
                                                   causation_id=self.command_id)



class SetPhaseDomainEarthDomainCommand(ReversibleCommand):
    """Replace a local earth node and its complete dependent connection set."""

    def __init__(
        self,
        *,
        node: PhaseDomainConductorNode | None,
        connections: tuple[PhaseDomainConnection, ...],
        expected_node: PhaseDomainConductorNode | None = None,
        expected_connections: tuple[PhaseDomainConnection, ...] = (),
        command_id: UUID | None = None,
        correlation_id: UUID | None = None,
        causation_id: UUID | None = None,
    ) -> None:
        from core.network.phase_domain_conductor_network import PhaseDomainNodeKind

        if node is None and expected_node is None:
            raise ValueError("The command must create, update, or remove a local earth node.")
        for value, name in ((node, "node"), (expected_node, "expected_node")):
            if value is not None:
                if not isinstance(value, PhaseDomainConductorNode):
                    raise TypeError(f"{name} must be a PhaseDomainConductorNode or None.")
                if value.kind is not PhaseDomainNodeKind.EARTH_NODE:
                    raise ValueError(f"{name} must be a local EARTH_NODE.")
        if node is not None and expected_node is not None and node.node_id != expected_node.node_id:
            raise ValueError("An earth-domain update must preserve its stable node_id.")

        raw_replacement = tuple(connections)
        raw_previous = tuple(expected_connections)
        if any(not isinstance(item, PhaseDomainConnection) for item in (*raw_replacement, *raw_previous)):
            raise TypeError("Earth-domain connection snapshots must contain PhaseDomainConnection records.")
        replacement = tuple(sorted(raw_replacement, key=lambda item: item.connection_id))
        previous = tuple(sorted(raw_previous, key=lambda item: item.connection_id))
        if len({item.connection_id for item in replacement}) != len(replacement):
            raise ValueError("Replacement earth-domain connections contain duplicate identities.")
        if len({item.connection_id for item in previous}) != len(previous):
            raise ValueError("Expected earth-domain connections contain duplicate identities.")
        identity = node.node_id if node is not None else expected_node.node_id
        if node is None and replacement:
            raise ValueError("Removing a local earth node cannot leave replacement connections.")
        if node is not None:
            if not replacement or any(identity not in {item.from_node_id, item.to_node_id} for item in replacement):
                raise ValueError("Every replacement connection must explicitly reference the local earth node.")
        if expected_node is None and previous:
            raise ValueError("Creating a local earth node cannot declare prior dependent connections.")
        if expected_node is not None and any(identity not in {item.from_node_id, item.to_node_id} for item in previous):
            raise ValueError("Every expected connection must explicitly reference the prior local earth node.")

        super().__init__(
            command_type=SET_PHASE_DOMAIN_EARTH_DOMAIN,
            payload={
                "node": node,
                "connections": replacement,
                "expected_node": expected_node,
                "expected_connections": previous,
            },
            command_id=command_id or uuid4(),
            correlation_id=correlation_id,
            causation_id=causation_id,
        )

    def inverse(self) -> Command:
        return SetPhaseDomainEarthDomainCommand(
            node=self.payload["expected_node"],
            connections=self.payload["expected_connections"],
            expected_node=self.payload["node"],
            expected_connections=self.payload["connections"],
            correlation_id=self.correlation_id,
            causation_id=self.command_id,
        )


__all__ = [
    "CREATE_PHASE_DOMAIN_NODE", "UPDATE_PHASE_DOMAIN_NODE", "REMOVE_PHASE_DOMAIN_NODE",
    "CREATE_PHASE_DOMAIN_CONNECTION", "UPDATE_PHASE_DOMAIN_CONNECTION", "REMOVE_PHASE_DOMAIN_CONNECTION",
    "SET_PHASE_DOMAIN_EARTH_DOMAIN",
    "CreatePhaseDomainNodeCommand", "UpdatePhaseDomainNodeCommand", "RemovePhaseDomainNodeCommand",
    "CreatePhaseDomainConnectionCommand", "UpdatePhaseDomainConnectionCommand", "RemovePhaseDomainConnectionCommand",
    "SetPhaseDomainEarthDomainCommand",
]
