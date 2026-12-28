# ============================================================
# File: core/application/commands/simple_wire_commands.py
# GridForge V2 — Simple Wire Application Commands
# ============================================================

"""Immutable commands for authoritative Simple Wire relationships."""

from __future__ import annotations

from uuid import UUID, uuid4

from core.model import EndpointReference
from core.network import TopologyEndpointReference
from ..command import Command
from ..reversible import ReversibleCommand


CREATE_SIMPLE_WIRE = "connectivity.create_simple_wire"
REMOVE_SIMPLE_WIRE = "connectivity.remove_simple_wire"
RECONNECT_SIMPLE_WIRE = "connectivity.reconnect_simple_wire"


class CreateSimpleWireConnectionCommand(ReversibleCommand):
    """Create one immutable Simple Wire relationship."""

    def __init__(
        self,
        *,
        endpoint_a: EndpointReference | TopologyEndpointReference,
        endpoint_b: EndpointReference | TopologyEndpointReference,
        connection_id: str | None = None,
        presentation_route: dict | None = None,
        presentation_layer_id: str = "default",
        command_id: UUID | None = None,
        correlation_id: UUID | None = None,
        causation_id: UUID | None = None,
    ) -> None:
        endpoint_a = _topology_endpoint(endpoint_a)
        endpoint_b = _topology_endpoint(endpoint_b)
        if not isinstance(presentation_layer_id, str) or not presentation_layer_id.strip():
            raise ValueError("presentation_layer_id must be a non-empty string.")
        resolved_connection_id = connection_id or f"SWC-{uuid4().hex}"
        super().__init__(
            command_type=CREATE_SIMPLE_WIRE,
            payload={
                "connection_id": resolved_connection_id,
                "endpoint_a": endpoint_a,
                "endpoint_b": endpoint_b,
                "presentation_route": None if presentation_route is None else dict(presentation_route),
                "presentation_layer_id": presentation_layer_id.strip(),
            },
            command_id=command_id or uuid4(),
            correlation_id=correlation_id,
            causation_id=causation_id,
        )

    @property
    def connection_id(self) -> str:
        return str(self.payload["connection_id"])

    def inverse(self) -> Command:
        return RemoveSimpleWireConnectionCommand(
            connection_id=self.connection_id,
            endpoint_a=self.payload["endpoint_a"],
            endpoint_b=self.payload["endpoint_b"],
            presentation_route=self.payload.get("presentation_route"),
            presentation_layer_id=self.payload.get("presentation_layer_id", "default"),
            correlation_id=self.correlation_id,
            causation_id=self.command_id,
        )


class RemoveSimpleWireConnectionCommand(ReversibleCommand):
    """Remove one Simple Wire relationship while preserving its identity."""

    def __init__(
        self,
        *,
        connection_id: str,
        endpoint_a: EndpointReference | TopologyEndpointReference | None = None,
        endpoint_b: EndpointReference | TopologyEndpointReference | None = None,
        presentation_route: dict | None = None,
        presentation_layer_id: str = "default",
        command_id: UUID | None = None,
        correlation_id: UUID | None = None,
        causation_id: UUID | None = None,
    ) -> None:
        if not isinstance(connection_id, str) or not connection_id.strip():
            raise ValueError("connection_id must be a non-empty string.")
        if endpoint_a is not None:
            endpoint_a = _topology_endpoint(endpoint_a)
        if endpoint_b is not None:
            endpoint_b = _topology_endpoint(endpoint_b)
        if not isinstance(presentation_layer_id, str) or not presentation_layer_id.strip():
            raise ValueError("presentation_layer_id must be a non-empty string.")
        super().__init__(
            command_type=REMOVE_SIMPLE_WIRE,
            payload={
                "connection_id": connection_id.strip(),
                "endpoint_a": endpoint_a,
                "endpoint_b": endpoint_b,
                "presentation_route": None if presentation_route is None else dict(presentation_route),
                "presentation_layer_id": presentation_layer_id.strip(),
            },
            command_id=command_id or uuid4(),
            correlation_id=correlation_id,
            causation_id=causation_id,
        )

    @property
    def connection_id(self) -> str:
        return str(self.payload["connection_id"])

    def inverse(self) -> Command:
        endpoint_a = self.payload.get("endpoint_a")
        endpoint_b = self.payload.get("endpoint_b")
        if not isinstance(endpoint_a, TopologyEndpointReference) or not isinstance(endpoint_b, TopologyEndpointReference):
            raise ValueError(
                "A remove command needs topology endpoint snapshots to construct an inverse create command."
            )
        return CreateSimpleWireConnectionCommand(
            connection_id=self.connection_id,
            endpoint_a=endpoint_a,
            endpoint_b=endpoint_b,
            presentation_route=self.payload.get("presentation_route"),
            presentation_layer_id=self.payload.get("presentation_layer_id", "default"),
            correlation_id=self.correlation_id,
            causation_id=self.command_id,
        )



class ReconnectSimpleWireConnectionCommand(ReversibleCommand):
    """Replace exactly one endpoint while retaining the committed wire identity."""

    def __init__(
        self, *, connection_id: str,
        expected_endpoint_a: EndpointReference | TopologyEndpointReference,
        expected_endpoint_b: EndpointReference | TopologyEndpointReference,
        replacement_endpoint: EndpointReference | TopologyEndpointReference,
        end: str,
        project_id: str,
        activation_generation: int,
        document_id: str,
        command_id: UUID | None = None,
        correlation_id: UUID | None = None,
        causation_id: UUID | None = None,
    ) -> None:
        if not isinstance(connection_id, str) or not connection_id.strip():
            raise ValueError("connection_id must be a non-empty string.")
        if end not in {"source", "target"}:
            raise ValueError("end must be 'source' or 'target'.")
        if not isinstance(project_id, str) or not project_id.strip():
            raise ValueError("project_id must be a non-empty string.")
        if isinstance(activation_generation, bool) or not isinstance(activation_generation, int) or activation_generation < 1:
            raise ValueError("activation_generation must be a positive integer.")
        if not isinstance(document_id, str) or not document_id.strip():
            raise ValueError("document_id must be a non-empty string.")
        endpoint_a = _topology_endpoint(expected_endpoint_a)
        endpoint_b = _topology_endpoint(expected_endpoint_b)
        replacement = _topology_endpoint(replacement_endpoint)
        if not (replacement.is_terminal or replacement.is_bus):
            raise ValueError(
                "A committed wire endpoint must be reconnected to a canonical electrical terminal or Bus attachment."
            )
        original = endpoint_a if end == "source" else endpoint_b
        candidate_a = replacement if end == "source" else endpoint_a
        candidate_b = endpoint_b if end == "source" else replacement
        if replacement == original or candidate_a == candidate_b:
            raise ValueError("Replacement must produce two distinct endpoints.")
        super().__init__(
            command_type=RECONNECT_SIMPLE_WIRE,
            payload={
                "connection_id": connection_id.strip(),
                "expected_endpoint_a": endpoint_a,
                "expected_endpoint_b": endpoint_b,
                "replacement_endpoint": replacement,
                "end": end,
                "project_id": project_id.strip(),
                "activation_generation": activation_generation,
                "document_id": document_id.strip(),
            },
            command_id=command_id or uuid4(),
            correlation_id=correlation_id,
            causation_id=causation_id,
        )

    def inverse(self) -> Command:
        endpoint_a = self.payload["expected_endpoint_a"]
        endpoint_b = self.payload["expected_endpoint_b"]
        replacement = self.payload["replacement_endpoint"]
        end = self.payload["end"]
        new_a = replacement if end == "source" else endpoint_a
        new_b = endpoint_b if end == "source" else replacement
        old_endpoint = endpoint_a if end == "source" else endpoint_b
        return ReconnectSimpleWireConnectionCommand(
            connection_id=self.payload["connection_id"],
            expected_endpoint_a=new_a,
            expected_endpoint_b=new_b,
            replacement_endpoint=old_endpoint,
            end=end,
            project_id=self.payload["project_id"],
            activation_generation=self.payload["activation_generation"],
            document_id=self.payload["document_id"],
            correlation_id=self.correlation_id,
            causation_id=self.command_id,
        )


def _topology_endpoint(
    value: EndpointReference | TopologyEndpointReference,
) -> TopologyEndpointReference:
    if isinstance(value, TopologyEndpointReference):
        return value
    if isinstance(value, EndpointReference):
        if value.is_terminal:
            return TopologyEndpointReference.from_terminal(value)
        if value.is_bus:
            return TopologyEndpointReference.from_bus(value)
    raise TypeError(
        "Simple Wire endpoints must be terminal EndpointReference or "
        "TopologyEndpointReference values."
    )


__all__ = [
    "CREATE_SIMPLE_WIRE",
    "REMOVE_SIMPLE_WIRE",
    "RECONNECT_SIMPLE_WIRE",
    "CreateSimpleWireConnectionCommand",
    "RemoveSimpleWireConnectionCommand",
    "ReconnectSimpleWireConnectionCommand",
]
