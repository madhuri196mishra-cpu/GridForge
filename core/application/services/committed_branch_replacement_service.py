"""Atomic Application workflow for committed Simple Wire branch replacement."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from core.application.command import Command
from core.application.commands.simple_wire_commands import RemoveSimpleWireConnectionCommand
from core.application.commands.committed_branch_replacement_commands import (
    REPLACE_COMMITTED_SIMPLE_WIRE,
)
from core.application.endpoint_resolver import resolve_endpoint, resolve_terminal_reference
from core.application.errors import ResourceError, ValidationError
from core.application.results import ApplicationResult
from core.application.transaction import Transaction
from core.model.conductor import BranchConductorSystem
from core.network import (
    EndpointCompatibility,
    EndpointCompatibilityError,
    TopologyEndpointReference,
    TopologyEndpointReferenceKind,
)
from .simple_wire_service import SimpleWireConnectionService


_LINE_FIELDS = frozenset({
    "resistance_ohm",
    "reactance_ohm",
    "shunt_susceptance_siemens",
    "zero_sequence_resistance_ohm",
    "zero_sequence_reactance_ohm",
    "conductor_system",
    "rate_mva",
})
_CABLE_FIELDS = frozenset({
    "length_km",
    "rated_voltage_kv",
    "rated_current_a",
    "r1_ohm_per_km",
    "x1_ohm_per_km",
    "b1_us_per_km",
    "r0_ohm_per_km",
    "x0_ohm_per_km",
    "b0_us_per_km",
    "thermal_limit_mva",
    "conductor_count",
    "in_service",
    "conductor_system",
})


class CommittedSimpleWireBranchReplacementService:
    """Coordinates canonical Core mutations without owning SLD presentation state."""

    def __init__(self, model_service: Any) -> None:
        self._model_service = model_service
        self._simple_wire_service = SimpleWireConnectionService()

    def execute(self, command: Command, context: Any, transaction: Transaction) -> ApplicationResult:
        if not isinstance(command, Command) or command.command_type != REPLACE_COMMITTED_SIMPLE_WIRE:
            raise TypeError("A committed Simple Wire replacement command is required.")
        if not isinstance(transaction, Transaction) or not transaction.active:
            raise TypeError("An active Application transaction is required.")

        network = getattr(context, "network", None)
        if network is None:
            raise ResourceError(
                code="NETWORK_CONTEXT_MISSING",
                message="Application context does not expose the canonical Core Network.",
                details={},
            )

        payload = command.payload
        connection_id = str(payload["connection_id"])
        branch_id = str(payload["branch_id"])
        branch_kind = str(payload["branch_kind"])
        endpoint_a = payload["endpoint_a"]
        endpoint_b = payload["endpoint_b"]
        parameters = dict(payload["parameters"])

        if branch_id == connection_id:
            raise ValidationError(
                code="BRANCH_ID_COLLISION",
                message="The replacement branch must have a distinct identity from the Simple Wire it replaces.",
                details={"connection_id": connection_id, "branch_id": branch_id},
            )

        try:
            connection = network.get_simple_wire_connection(connection_id)
        except (KeyError, TypeError, ValueError) as exc:
            raise ResourceError(
                code="SIMPLE_WIRE_NOT_FOUND",
                message=f"Committed Simple Wire '{connection_id}' was not found.",
                details={"connection_id": connection_id},
            ) from exc

        if connection.endpoint_a != endpoint_a or connection.endpoint_b != endpoint_b:
            raise ValidationError(
                code="SIMPLE_WIRE_ENDPOINT_SNAPSHOT_MISMATCH",
                message="The selected Simple Wire no longer has the exact endpoint identities captured by this replacement command.",
                details={"connection_id": connection_id},
            )

        try:
            network.get_by_identity(branch_id)
        except KeyError:
            pass
        else:
            raise ValidationError(
                code="BRANCH_ID_ALREADY_EXISTS",
                message=f"An electrical object with identity '{branch_id}' already exists.",
                details={"branch_id": branch_id},
            )

        endpoint_from = self._resolve_branch_endpoint(endpoint_a, context, network)
        endpoint_to = self._resolve_branch_endpoint(endpoint_b, context, network)
        if endpoint_from is endpoint_to:
            raise ValidationError(
                code="INVALID_BRANCH_ENDPOINTS",
                message="A replacement branch requires two distinct canonical endpoints.",
                details={"connection_id": connection_id},
            )

        if branch_kind == "line":
            required = {"resistance_ohm", "reactance_ohm"}
            allowed = _LINE_FIELDS
        else:
            required = {"length_km", "r1_ohm_per_km", "x1_ohm_per_km"}
            allowed = _CABLE_FIELDS
        missing = sorted(required.difference(parameters))
        unknown = sorted(set(parameters).difference(allowed))
        if missing or unknown:
            raise ValidationError(
                code="INCOMPLETE_BRANCH_PARAMETERS" if missing else "UNSUPPORTED_BRANCH_PARAMETERS",
                message=(
                    "Explicit engineering parameters are required for the replacement branch."
                    if missing else "The replacement contains unsupported engineering parameters."
                ),
                details={"branch_kind": branch_kind, "missing": missing, "unknown": unknown},
            )
        self._validate_engineering_parameters(branch_kind, parameters)

        # Removing the wire first frees its canonical endpoints. Both the
        # removal and subsequent branch creation register inverses on the same
        # transaction; failure during creation restores the original wire.
        remove_command = RemoveSimpleWireConnectionCommand(
            connection_id=connection_id,
            endpoint_a=endpoint_a,
            endpoint_b=endpoint_b,
            presentation_route=payload.get("presentation_route"),
            presentation_layer_id=str(payload.get("presentation_layer_id", "default")),
            correlation_id=command.correlation_id,
            causation_id=command.command_id,
        )
        self._simple_wire_service.execute(remove_command, context, transaction)

        branch_values = dict(parameters)
        branch_values.update({
            "line_id" if branch_kind == "line" else "cable_id": branch_id,
            "endpoint_from": endpoint_from,
            "endpoint_to": endpoint_to,
            "name": str(payload.get("name", "")),
            "transaction": transaction,
        })
        if branch_kind == "line":
            result = self._model_service.line_service.create_line(**branch_values)
        else:
            result = self._model_service.cable_service.create_cable(**branch_values)

        return ApplicationResult.success_result(
            value=result.value,
            message=f"Committed Simple Wire '{connection_id}' replaced with {branch_kind.title()} '{branch_id}'.",
            metadata={
                "replaced_connection_id": connection_id,
                "branch_kind": branch_kind,
                "branch_id": branch_id,
                "endpoint_a": dict(endpoint_a.to_mapping()),
                "endpoint_b": dict(endpoint_b.to_mapping()),
                "presentation_route": payload.get("presentation_route"),
                "presentation_layer_id": payload.get("presentation_layer_id", "default"),
                "presentation_reconciliation": "pending",
            },
        )

    @staticmethod
    def _validate_engineering_parameters(branch_kind: str, parameters: Mapping[str, Any]) -> None:
        """Reject absent, non-numeric or non-finite engineering inputs before Core mutation."""
        import math

        numeric_fields = (
            _LINE_FIELDS if branch_kind == "line" else _CABLE_FIELDS
        )
        required_fields = (
            {"resistance_ohm", "reactance_ohm"}
            if branch_kind == "line"
            else {"length_km", "r1_ohm_per_km", "x1_ohm_per_km"}
        )
        for field, value in parameters.items():
            if field not in numeric_fields:
                continue
            if field == "conductor_system":
                if value is not None and not isinstance(value, BranchConductorSystem):
                    raise ValidationError(
                        code="INVALID_BRANCH_CONDUCTOR_SYSTEM",
                        message="conductor_system must be an explicit canonical BranchConductorSystem value or None.",
                        details={"branch_kind": branch_kind, "field": field, "value_type": type(value).__name__},
                    )
                continue
            if field == "in_service":
                if not isinstance(value, bool):
                    raise ValidationError(
                        code="INVALID_CABLE_SERVICE_STATE",
                        message="Cable in_service must be a boolean value.",
                        details={"field": field, "value": repr(value)},
                    )
                continue
            if value is None:
                if field in required_fields:
                    raise ValidationError(
                        code="INVALID_BRANCH_PARAMETER",
                        message=f"Required engineering parameter '{field}' cannot be None.",
                        details={"branch_kind": branch_kind, "field": field},
                    )
                continue
            if field == "conductor_count":
                if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                    raise ValidationError(
                        code="INVALID_CABLE_CONDUCTOR_COUNT",
                        message="Cable conductor_count must be a positive integer.",
                        details={"field": field, "value": value},
                    )
                continue
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
                raise ValidationError(
                    code="INVALID_BRANCH_PARAMETER",
                    message=f"Engineering parameter '{field}' must be a finite numeric value.",
                    details={"branch_kind": branch_kind, "field": field, "value": repr(value)},
                )
        if branch_kind == "cable" and float(parameters["length_km"]) <= 0.0:
            raise ValidationError(
                code="INVALID_CABLE_LENGTH",
                message="Cable replacement requires a positive explicit length_km.",
                details={"length_km": parameters["length_km"]},
            )

    @staticmethod
    def _resolve_branch_endpoint(reference: TopologyEndpointReference, context: Any, network: Any) -> Any:
        if not isinstance(reference, TopologyEndpointReference):
            raise ValidationError(
                code="INVALID_TOPOLOGY_ENDPOINT",
                message="Replacement endpoints must be canonical topology endpoint references.",
                details={},
            )
        if reference.kind is TopologyEndpointReferenceKind.TERMINAL:
            try:
                EndpointCompatibility.validate_reference(reference.terminal_reference, network)
                return resolve_terminal_reference(context, reference.terminal_reference)
            except EndpointCompatibilityError as exc:
                raise ValidationError(
                    code="INVALID_BRANCH_ENDPOINT",
                    message=str(exc),
                    details={"endpoint": dict(reference.to_mapping())},
                ) from exc
        if reference.kind is TopologyEndpointReferenceKind.BUS:
            try:
                EndpointCompatibility.validate_reference(reference.bus_reference, network)
                return resolve_endpoint(context, reference.bus_reference)
            except EndpointCompatibilityError as exc:
                raise ValidationError(
                    code="INVALID_BRANCH_ENDPOINT",
                    message=str(exc),
                    details={"endpoint": dict(reference.to_mapping())},
                ) from exc
        raise ValidationError(
            code="JUNCTION_BRANCH_ENDPOINT_UNSUPPORTED",
            message="Line and Cable Core models currently require Bus or equipment Terminal endpoints; a Junction endpoint cannot be converted without an explicit junction-branch model.",
            details={"endpoint": dict(reference.to_mapping())},
        )


class CommittedSimpleWireBranchReplacementCommandHandlers:
    """Register committed Simple Wire replacement in the canonical Application command bus."""

    def __init__(self, model_service: Any) -> None:
        self._service = CommittedSimpleWireBranchReplacementService(model_service)

    def handlers(self) -> dict[str, Any]:
        return {REPLACE_COMMITTED_SIMPLE_WIRE: self.replace}

    def replace(self, command: Command, context: Any, transaction: Transaction) -> ApplicationResult:
        return self._service.execute(command, context, transaction)


__all__ = [
    "CommittedSimpleWireBranchReplacementService",
    "CommittedSimpleWireBranchReplacementCommandHandlers",
]