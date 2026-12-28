"""Immutable Application command for replacing a committed Simple Wire with a branch."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from uuid import UUID, uuid4

from core.application.command import Command
from core.network import TopologyEndpointReference

REPLACE_COMMITTED_SIMPLE_WIRE = "connectivity.replace_committed_simple_wire"


class ReplaceCommittedSimpleWireCommand(Command):
    """Replace one exact committed Simple Wire with a Line or Cable atomically."""

    def __init__(
        self,
        *,
        connection_id: str,
        endpoint_a: TopologyEndpointReference,
        endpoint_b: TopologyEndpointReference,
        branch_kind: str,
        branch_id: str,
        parameters: Mapping[str, Any],
        name: str = "",
        presentation_route: Mapping[str, Any] | None = None,
        presentation_layer_id: str = "default",
        command_id: UUID | None = None,
        correlation_id: UUID | None = None,
        causation_id: UUID | None = None,
    ) -> None:
        if not isinstance(connection_id, str) or not connection_id.strip():
            raise ValueError("connection_id must be a non-empty string.")
        if not isinstance(branch_id, str) or not branch_id.strip():
            raise ValueError("branch_id must be a non-empty string.")
        if not isinstance(endpoint_a, TopologyEndpointReference) or not isinstance(endpoint_b, TopologyEndpointReference):
            raise TypeError("Both endpoint snapshots must be TopologyEndpointReference values.")
        if endpoint_a == endpoint_b:
            raise ValueError("Replacement endpoints must be distinct.")
        normalized_kind = str(branch_kind).strip().lower()
        if normalized_kind not in {"line", "cable"}:
            raise ValueError("branch_kind must be 'line' or 'cable'.")
        if not isinstance(parameters, Mapping):
            raise TypeError("parameters must be a mapping of explicit engineering values.")
        if not isinstance(presentation_layer_id, str) or not presentation_layer_id.strip():
            raise ValueError("presentation_layer_id must be a non-empty string.")
        if presentation_route is not None and not isinstance(presentation_route, Mapping):
            raise TypeError("presentation_route must be a mapping or None.")
        super().__init__(
            command_type=REPLACE_COMMITTED_SIMPLE_WIRE,
            payload={
                "connection_id": connection_id.strip(),
                "endpoint_a": endpoint_a,
                "endpoint_b": endpoint_b,
                "branch_kind": normalized_kind,
                "branch_id": branch_id.strip(),
                "parameters": dict(parameters),
                "name": str(name),
                "presentation_route": None if presentation_route is None else dict(presentation_route),
                "presentation_layer_id": presentation_layer_id.strip(),
            },
            command_id=command_id or uuid4(),
            correlation_id=correlation_id,
            causation_id=causation_id,
        )


__all__ = ["REPLACE_COMMITTED_SIMPLE_WIRE", "ReplaceCommittedSimpleWireCommand"]