"""SLD-facing, non-authoritative phase-domain conductor editing session.

This adapter owns transient selection and candidate previews only. The
Application remains the sole mutation boundary and Core remains the graph
validator and topology authority.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from core.application.commands.phase_domain_conductor_commands import (
    CreatePhaseDomainNodeCommand,
    UpdatePhaseDomainNodeCommand,
    RemovePhaseDomainNodeCommand,
    CreatePhaseDomainConnectionCommand,
    UpdatePhaseDomainConnectionCommand,
    RemovePhaseDomainConnectionCommand,
)
from core.network.phase_domain_conductor_network import (
    PhaseDomainConductorNetwork,
    PhaseDomainConductorNode,
    PhaseDomainConnection,
)


@dataclass(frozen=True, slots=True)
class PhaseDomainEditorSelection:
    node_id: str | None = None
    connection_id: str | None = None

    def __post_init__(self) -> None:
        if self.node_id is not None and self.connection_id is not None:
            raise ValueError("Select either a conductor node or a segment, not both.")
        for name in ("node_id", "connection_id"):
            value = getattr(self, name)
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise ValueError(f"{name} must be a non-empty string or None.")


class PhaseDomainConductorEditorSession:
    """Transient editor adapter over Application graph queries and commands."""

    REQUIRED_COMMANDS = (
        "connectivity.create_phase_domain_node",
        "connectivity.update_phase_domain_node",
        "connectivity.remove_phase_domain_node",
        "connectivity.create_phase_domain_connection",
        "connectivity.update_phase_domain_connection",
        "connectivity.remove_phase_domain_connection",
    )

    def __init__(self, application: Any) -> None:
        if application is None or not callable(getattr(application, "execute_phase_domain_command", None)):
            raise TypeError("application must expose the revision-fenced phase-domain command boundary.")
        if not callable(getattr(application, "read_phase_domain_conductor_graph", None)):
            raise TypeError("application must expose read_phase_domain_conductor_graph().")
        supports = getattr(application, "supports", None)
        if not callable(supports) or any(not supports(command_type) for command_type in self.REQUIRED_COMMANDS):
            raise RuntimeError("The active Application does not support the complete phase-domain edit command set.")
        self._application = application
        self._selection = PhaseDomainEditorSelection()

    @property
    def selection(self) -> PhaseDomainEditorSelection:
        return self._selection

    def snapshot(self) -> PhaseDomainConductorNetwork:
        return self._application.read_phase_domain_conductor_graph()

    def endpoint_catalog(self) -> Any:
        return self._application.read_phase_domain_endpoint_catalog()

    def select_node(self, node_id: str | None) -> PhaseDomainEditorSelection:
        if node_id is not None and node_id not in {node.node_id for node in self.snapshot().nodes}:
            raise KeyError(f"Phase-domain node not found: {node_id}")
        self._selection = PhaseDomainEditorSelection(node_id=node_id)
        return self._selection

    def select_connection(self, connection_id: str | None) -> PhaseDomainEditorSelection:
        if connection_id is not None and connection_id not in {
            edge.connection_id for edge in self.snapshot().connections
        }:
            raise KeyError(f"Phase-domain segment not found: {connection_id}")
        self._selection = PhaseDomainEditorSelection(connection_id=connection_id)
        return self._selection

    def preview_node(self, node: PhaseDomainConductorNode) -> PhaseDomainConductorNetwork:
        if not isinstance(node, PhaseDomainConductorNode):
            raise TypeError("node must be a PhaseDomainConductorNode.")
        current = self.snapshot()
        return PhaseDomainConductorNetwork(
            project_id=current.project_id,
            activation_generation=current.activation_generation,
            topology_revision=current.topology_revision,
            nodes=(*current.nodes, node),
            connections=current.connections,
        )

    def preview_connection(self, connection: PhaseDomainConnection) -> PhaseDomainConductorNetwork:
        if not isinstance(connection, PhaseDomainConnection):
            raise TypeError("connection must be a PhaseDomainConnection.")
        current = self.snapshot()
        return PhaseDomainConductorNetwork(
            project_id=current.project_id,
            activation_generation=current.activation_generation,
            topology_revision=current.topology_revision,
            nodes=current.nodes,
            connections=(*current.connections, connection),
        )

    def commit_node(self, node: PhaseDomainConductorNode) -> Any:
        if not isinstance(node, PhaseDomainConductorNode):
            raise TypeError("node must be a PhaseDomainConductorNode.")
        candidate = self.preview_node(node)
        result = self._application.execute_phase_domain_command(
            CreatePhaseDomainNodeCommand(node=node),
            project_id=candidate.project_id,
            activation_generation=candidate.activation_generation,
            topology_revision=candidate.topology_revision,
        )
        if result.success:
            self._selection = PhaseDomainEditorSelection(node_id=node.node_id)
        return result

    def commit_connection(self, connection: PhaseDomainConnection) -> Any:
        if not isinstance(connection, PhaseDomainConnection):
            raise TypeError("connection must be a PhaseDomainConnection.")
        candidate = self.preview_connection(connection)
        result = self._application.execute_phase_domain_command(
            CreatePhaseDomainConnectionCommand(connection=connection),
            project_id=candidate.project_id,
            activation_generation=candidate.activation_generation,
            topology_revision=candidate.topology_revision,
        )
        if result.success:
            self._selection = PhaseDomainEditorSelection(connection_id=connection.connection_id)
        return result

    def preview_updated_node(self, node: PhaseDomainConductorNode) -> PhaseDomainConductorNetwork:
        if not isinstance(node, PhaseDomainConductorNode):
            raise TypeError("node must be a PhaseDomainConductorNode.")
        current = self.snapshot()
        previous = next((item for item in current.nodes if item.node_id == node.node_id), None)
        if previous is None:
            raise KeyError(f"Phase-domain node not found: {node.node_id}")
        return PhaseDomainConductorNetwork(
            project_id=current.project_id,
            activation_generation=current.activation_generation,
            topology_revision=current.topology_revision,
            nodes=tuple(node if item.node_id == node.node_id else item for item in current.nodes),
            connections=current.connections,
        )

    def preview_updated_connection(self, connection: PhaseDomainConnection) -> PhaseDomainConductorNetwork:
        if not isinstance(connection, PhaseDomainConnection):
            raise TypeError("connection must be a PhaseDomainConnection.")
        current = self.snapshot()
        previous = next((item for item in current.connections if item.connection_id == connection.connection_id), None)
        if previous is None:
            raise KeyError(f"Phase-domain segment not found: {connection.connection_id}")
        return PhaseDomainConductorNetwork(
            project_id=current.project_id,
            activation_generation=current.activation_generation,
            topology_revision=current.topology_revision,
            nodes=current.nodes,
            connections=tuple(
                connection if item.connection_id == connection.connection_id else item
                for item in current.connections
            ),
        )

    def commit_updated_node(self, node: PhaseDomainConductorNode) -> Any:
        candidate = self.preview_updated_node(node)
        previous = next(item for item in self.snapshot().nodes if item.node_id == node.node_id)
        result = self._application.execute_phase_domain_command(
            UpdatePhaseDomainNodeCommand(node=node, previous=previous),
            project_id=candidate.project_id,
            activation_generation=candidate.activation_generation,
            topology_revision=candidate.topology_revision,
        )
        if result.success:
            self._selection = PhaseDomainEditorSelection(node_id=node.node_id)
        return result

    def commit_updated_connection(self, connection: PhaseDomainConnection) -> Any:
        candidate = self.preview_updated_connection(connection)
        previous = next(item for item in self.snapshot().connections if item.connection_id == connection.connection_id)
        result = self._application.execute_phase_domain_command(
            UpdatePhaseDomainConnectionCommand(connection=connection, previous=previous),
            project_id=candidate.project_id,
            activation_generation=candidate.activation_generation,
            topology_revision=candidate.topology_revision,
        )
        if result.success:
            self._selection = PhaseDomainEditorSelection(connection_id=connection.connection_id)
        return result

    def remove_selected(self) -> Any:
        selection = self._selection
        graph = self.snapshot()
        if selection.connection_id is not None:
            edge = next((item for item in graph.connections if item.connection_id == selection.connection_id), None)
            if edge is None:
                self._selection = PhaseDomainEditorSelection()
                raise KeyError(f"Phase-domain segment no longer exists: {selection.connection_id}")
            result = self._application.execute_phase_domain_command(
                RemovePhaseDomainConnectionCommand(connection_id=edge.connection_id, connection=edge),
                project_id=graph.project_id,
                activation_generation=graph.activation_generation,
                topology_revision=graph.topology_revision,
            )
        elif selection.node_id is not None:
            node = next((item for item in graph.nodes if item.node_id == selection.node_id), None)
            if node is None:
                self._selection = PhaseDomainEditorSelection()
                raise KeyError(f"Phase-domain node no longer exists: {selection.node_id}")
            result = self._application.execute_phase_domain_command(
                RemovePhaseDomainNodeCommand(node_id=node.node_id, node=node),
                project_id=graph.project_id,
                activation_generation=graph.activation_generation,
                topology_revision=graph.topology_revision,
            )
        else:
            raise RuntimeError("Select a phase-domain node or segment before removing it.")
        if result.success:
            self._selection = PhaseDomainEditorSelection()
        return result


__all__ = ["PhaseDomainEditorSelection", "PhaseDomainConductorEditorSession"]
