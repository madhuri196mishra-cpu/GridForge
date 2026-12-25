# ============================================================
# GridForge V2 — Electrical Equipment Insertion Service
# ============================================================

"""Application transaction service for series equipment insertion."""

from __future__ import annotations

from collections.abc import Callable, Mapping
import math
from typing import Any

from core.model import Bus, EndpointReference
from core.model.endpoint_reference import EquipmentType
from core.network import EndpointCompatibility, EndpointCompatibilityError
from core.network.topology_endpoint_reference import TopologyEndpointReference
from ..commands.insertion_commands import PrimaryConnectionArrangement
from ..creation_schema import creation_definition_for

from ..command import Command
from ..commands.breaker_commands import CreateBreakerCommand
from ..commands.connection_commands import ConnectTerminalCommand, DisconnectTerminalCommand
from ..commands.measurement_commands import (
    CreateCapacitiveVoltageTransformerCommand,
    CreateCurrentTransformerCommand,
)
from ..commands.pt_commands import CreatePTCommand
from ..commands.model_commands import CreateDisconnectorCommand, CreateTransformerCommand
from ..commands.simple_wire_commands import CreateSimpleWireConnectionCommand, RemoveSimpleWireConnectionCommand
from ..errors import ValidationError
from ..endpoint_resolver import EndpointResolver
from ..results import ApplicationResult
from ..transaction import Transaction
from .insertion_contract import INSERTION_CONTRACTS, InsertionContract

CommandExecutor = Callable[[Command, Transaction], ApplicationResult[Any]]


_CREATION_ALLOWED_FIELDS: dict[str, frozenset[str]] = {
    "breaker": frozenset({
        "name", "in_service", "closed", "failed", "voltage_kv", "current_a",
        "interrupting_ka", "phase_domain_pole_states", "presentation_x", "presentation_y",
    }),
    "disconnector": frozenset({
        "voltage_kv", "rated_current_a", "operating_time", "closed", "in_service",
        "name", "phase_domain_conductor_roles", "presentation_x", "presentation_y",
    }),
    "transformer": frozenset({
        "r", "x", "b", "impedance_basis", "impedance_base_mva",
        "impedance_base_voltage_kv", "tap", "shift", "name", "rate_mva",
        "presentation_x", "presentation_y",
    }),
    "current_transformer": frozenset({
        "name", "primary_rated_current_a", "secondary_rated_current_a", "burden_va",
        "accuracy_class", "frequency_hz", "polarity", "in_service",
        "presentation_x", "presentation_y",
    }),
    "potential_transformer": frozenset({
        "name", "primary_voltage_kv", "secondary_voltage_v", "accuracy_class",
        "burden_va", "phase_displacement_deg", "in_service",
        "presentation_x", "presentation_y",
    }),
    "cvt": frozenset({
        "name", "rated_primary_voltage_kv", "rated_secondary_voltage_v",
        "accuracy_class", "rated_burden_va", "polarity", "frequency_hz",
        "in_service", "presentation_x", "presentation_y",
    }),
}


class ElectricalInsertionService:
    """Own the complete Application-side insertion workflow.

    Core topology remains owned by Network/ConnectivityStore. SLD mutation is
    coordinated by Application's pre-commit hook from the returned immutable
    insertion metadata.
    """

    def __init__(self, *, command_executor: CommandExecutor) -> None:
        if not callable(command_executor):
            raise TypeError("command_executor must be callable.")
        self._command_executor = command_executor

    @staticmethod
    def _resolve_series_ct_targets(
        network: Any,
        terminal_targets: tuple[EndpointReference, ...] | list[EndpointReference],
        *,
        inserting_equipment_type: str = "current_transformer",
    ) -> dict[EndpointReference, Any]:
        """Resolve only canonical CT P1/P2 terminals as stackable series endpoints.

        PT/CVT primary terminals remain shunt-only. Other terminal families are
        not silently converted into CT series boundaries. A target CT terminal
        may be unbound or Bus-attached; its old Bus attachment is released
        transactionally by the caller before the replacement Simple Wire is
        committed.
        """
        resolved: dict[EndpointReference, Any] = {}
        for reference in terminal_targets:
            if not reference.is_terminal:
                continue
            equipment_type = (
                reference.equipment_type.value
                if reference.equipment_type is not None
                else ""
            )
            if equipment_type in {"pt", "cvt"}:
                raise ValidationError(
                    code="INSERTION_TERMINAL_ENDPOINT_UNSUPPORTED",
                    message=(
                        "PT/CVT primary terminals are shunt measurement boundaries and "
                        "cannot be treated as series insertion endpoints."
                    ),
                    details={
                        "endpoint_equipment_id": reference.object_id,
                        "endpoint_terminal_role": reference.terminal_role,
                        "endpoint_equipment_type": equipment_type,
                    },
                )
            if equipment_type != "ct":
                # Preserve the established insertion contract for ordinary
                # equipment terminals; only CT primary endpoints need the
                # special internal-series-node handling below.
                continue
            if reference.terminal_role not in {"P1", "P2"}:
                raise ValidationError(
                    code="INSERTION_TERMINAL_ENDPOINT_UNSUPPORTED",
                    message="Only CT primary terminals P1/P2 may be used as stacked series endpoints.",
                    details={
                        "endpoint_equipment_id": reference.object_id,
                        "endpoint_terminal_role": reference.terminal_role,
                        "endpoint_equipment_type": equipment_type,
                    },
                )
            if inserting_equipment_type not in {"ct", "current_transformer"}:
                raise ValidationError(
                    code="INSERTION_CT_STACKING_REQUIRES_CT",
                    message="Only a new current transformer may be inserted into an existing CT primary lead.",
                    details={
                        "inserting_equipment_type": inserting_equipment_type,
                        "endpoint_equipment_id": reference.object_id,
                        "endpoint_terminal_role": reference.terminal_role,
                    },
                )
            try:
                equipment = network.get_by_identity(reference.object_id)
            except KeyError as exc:
                raise ValidationError(
                    code="INSERTION_CT_PRIMARY_TARGET_MISSING",
                    message="The selected CT primary terminal owner is no longer registered.",
                    details={"equipment_id": reference.object_id},
                ) from exc
            terminal = next(
                (
                    item for item in getattr(equipment, "terminals", ())
                    if str(getattr(item, "role", "")) == reference.terminal_role
                ),
                None,
            )
            if terminal is None:
                raise ValidationError(
                    code="INSERTION_CT_PRIMARY_TARGET_INVALID",
                    message="The selected CT primary terminal identity cannot be resolved.",
                    details={
                        "equipment_id": reference.object_id,
                        "terminal_role": reference.terminal_role,
                    },
                )
            endpoint = getattr(terminal, "endpoint", None)
            if endpoint is not None and not isinstance(endpoint, Bus):
                raise ValidationError(
                    code="INSERTION_CT_PRIMARY_TARGET_ENDPOINT_UNSUPPORTED",
                    message=(
                        "Stacked CT insertion requires the selected CT primary terminal "
                        "to be unbound or attached to one canonical Bus; another endpoint "
                        "kind cannot be safely replaced."
                    ),
                    details={
                        "equipment_id": reference.object_id,
                        "terminal_role": reference.terminal_role,
                        "endpoint_type": type(endpoint).__name__,
                    },
                )
            resolved[reference] = terminal
        return resolved

    @staticmethod
    def _resolve_ct_insertion_terminal_mapping(
        terminal_mapping: tuple[str, str],
        terminal_targets: tuple[EndpointReference, ...] | list[EndpointReference],
        series_ct_targets: Mapping[EndpointReference, Any],
    ) -> tuple[str, str]:
        """Orient a new CT so stacked CT-to-CT leads join opposite polarities.

        terminal_targets are ordered exactly like the selected Simple Wire
        endpoints (A, B). A new CT terminal connected to an existing CT primary
        terminal must be the opposite primary role. If both ends are existing
        CTs, both constraints must be satisfiable by the new CT's P1/P2 pair.
        """
        canonical = tuple(terminal_mapping)
        if not series_ct_targets:
            return canonical
        if len(canonical) != 2 or set(canonical) != {"P1", "P2"}:
            raise ValidationError(
                code="INSERTION_CT_TERMINAL_MAPPING_INVALID",
                message="CT series insertion requires distinct P1/P2 primary terminals.",
                details={"terminal_mapping": canonical},
            )
        if len(terminal_targets) != 2:
            raise ValidationError(
                code="INSERTION_CT_ENDPOINT_ORIENTATION_INVALID",
                message="CT series insertion requires exactly two ordered connection endpoints.",
                details={"endpoint_count": len(terminal_targets)},
            )

        opposite_role = {"P1": "P2", "P2": "P1"}
        required_roles: list[str | None] = []
        target_roles: list[str | None] = []
        for reference in terminal_targets:
            target_terminal = series_ct_targets.get(reference)
            if target_terminal is None:
                required_roles.append(None)
                target_roles.append(None)
                continue
            target_role = str(getattr(target_terminal, "role", ""))
            if target_role not in opposite_role:
                raise ValidationError(
                    code="INSERTION_CT_PRIMARY_TARGET_INVALID",
                    message="Stacked CT endpoint must resolve to a canonical P1 or P2 terminal.",
                    details={
                        "equipment_id": reference.object_id,
                        "terminal_role": reference.terminal_role,
                        "resolved_terminal_role": target_role,
                    },
                )
            target_roles.append(target_role)
            required_roles.append(opposite_role[target_role])

        constrained = [role for role in required_roles if role is not None]
        if not constrained:
            return canonical
        if len(constrained) == 2 and constrained[0] == constrained[1]:
            raise ValidationError(
                code="INSERTION_CT_PRIMARY_ORIENTATION_CONFLICT",
                message=(
                    "The selected lead joins equal-polarity CT primary terminals; "
                    "one inserted CT cannot preserve opposite-polarity series continuity at both ends."
                ),
                details={
                    "endpoint_a_equipment_id": terminal_targets[0].object_id,
                    "endpoint_a_terminal_role": target_roles[0],
                    "endpoint_b_equipment_id": terminal_targets[1].object_id,
                    "endpoint_b_terminal_role": target_roles[1],
                },
            )

        if required_roles[0] is not None and required_roles[1] is not None:
            return required_roles[0], required_roles[1]
        if required_roles[0] is not None:
            return required_roles[0], opposite_role[required_roles[0]]
        return opposite_role[required_roles[1]], required_roles[1]

    def execute(
        self,
        command: Command,
        context: Any,
        transaction: Transaction,
    ) -> ApplicationResult[Any]:
        if not isinstance(transaction, Transaction):
            raise TypeError("transaction must be a Transaction.")
        network = getattr(context, "network", None)
        if network is None:
            raise RuntimeError("Electrical insertion requires the canonical Network.")

        payload = command.payload
        equipment_type = str(payload["equipment_type"]).strip().lower()
        contract = INSERTION_CONTRACTS.get(equipment_type)
        if contract is None:
            raise ValidationError(
                code="EQUIPMENT_NOT_INSERTION_CAPABLE",
                message=f"Equipment type {equipment_type!r} is not insertion-capable.",
                details={"equipment_type": equipment_type},
            )
        if contract.insertion_mode == "SHUNT_PRIMARY":
            raise ValidationError(
                code="SHUNT_INSTRUMENT_REQUIRES_ATTACHMENT",
                message=(
                    f"{equipment_type!r} primary terminals are shunt-connected; "
                    "they cannot be inserted in series into a Simple Wire. "
                    "Use the explicit voltage-transformer primary attachment workflow."
                ),
                details={
                    "equipment_type": equipment_type,
                    "insertion_mode": contract.insertion_mode,
                    "required_terminal_mapping": contract.terminal_mapping,
                },
            )
        if contract.insertion_mode not in {"SERIES", "SERIES_PRIMARY"}:
            raise ValidationError(
                code="UNSUPPORTED_INSERTION_MODE",
                message=f"Unsupported insertion mode {contract.insertion_mode!r}.",
                details={"equipment_type": equipment_type, "insertion_mode": contract.insertion_mode},
            )

        connection_id = str(payload["connection_id"]).strip()
        if not connection_id:
            raise ValidationError(
                code="INVALID_INSERTION_CONNECTION",
                message="Insertion requires a non-empty connection ID.",
                details={},
            )
        route_geometry = payload.get("route_geometry")
        if not isinstance(route_geometry, Mapping):
            raise ValidationError(
                code="INSERTION_ROUTE_GEOMETRY_MISSING",
                message="Insertion requires the exact realized SLD route geometry snapshot.",
                details={"connection_id": connection_id},
            )
        if (
            route_geometry.get("core_connection_id") != connection_id
            or not isinstance(route_geometry.get("presentation_id"), str)
            or not route_geometry.get("presentation_id", "").strip()
        ):
            raise ValidationError(
                code="INSERTION_ROUTE_GEOMETRY_IDENTITY_MISMATCH",
                message="Insertion route geometry does not identify the selected Core and SLD connection.",
                details={"connection_id": connection_id},
            )

        connection = network.get_simple_wire_connection(connection_id)
        endpoint_a = connection.endpoint_a
        endpoint_b = connection.endpoint_b

        # Reserve deterministic replacement identities before any equipment,
        # terminal, or topology mutation. A collision discovered after removing
        # the original relationship would unnecessarily depend on rollback to
        # recover the user's original connection.
        first_connection_id = f"{connection_id}-A"
        second_connection_id = f"{connection_id}-B"
        if first_connection_id == second_connection_id:
            raise ValidationError(
                code="INSERTION_CONNECTION_ID_COLLISION",
                message="Replacement connection IDs collide.",
                details={"connection_id": connection_id},
            )
        existing_connection_ids = tuple(
            candidate
            for candidate in (first_connection_id, second_connection_id)
            if network.connectivity.contains(candidate)
        )
        if existing_connection_ids:
            raise ValidationError(
                code="INSERTION_REPLACEMENT_CONNECTION_ID_EXISTS",
                message="One or more deterministic replacement connection IDs are already in use.",
                details={
                    "connection_id": connection_id,
                    "conflicting_connection_ids": existing_connection_ids,
                },
            )
        if endpoint_a == endpoint_b:
            raise ValidationError(
                code="INVALID_INSERTION_CONNECTION",
                message="The target Simple Wire must have two distinct endpoints.",
                details={"connection_id": connection_id},
            )

        requested_equipment_id = payload.get("equipment_id")
        existing_equipment = False
        equipment_id = (
            str(requested_equipment_id).strip()
            if requested_equipment_id is not None
            else f"insert-{command.command_id.hex}"
        )
        try:
            existing = network.get_by_identity(equipment_id)
        except KeyError:
            existing = None
        if existing is not None:
            # Existing-equipment insertion is the canonical SelectTool drag
            # path. Reuse the Core identity; never recreate the object merely
            # to make it fit the insertion workflow.
            expected_class = {
                "breaker": "Breaker",
                "disconnector": "Disconnector",
                "transformer": "Transformer",
                "current_transformer": "CurrentTransformer",
                "potential_transformer": "PT",
                "cvt": "CapacitiveVoltageTransformer",
            }[equipment_type]
            actual_type = str(
                getattr(getattr(existing, "equipment_type", None), "value", getattr(existing, "equipment_type", ""))
            ).strip().lower()
            class_name = type(existing).__name__.strip().lower()
            canonical_type = {"potential_transformer": "pt", "cvt": "cvt"}.get(
                equipment_type, equipment_type
            )
            if class_name != expected_class.lower() and actual_type not in {
                equipment_type, expected_class.lower(), canonical_type
            }:
                raise ValidationError(
                    code="EQUIPMENT_TYPE_MISMATCH",
                    message=f"Equipment {equipment_id!r} is not a {equipment_type}.",
                    details={"equipment_id": equipment_id, "equipment_type": equipment_type},
                )
            current_connections = tuple(network.connectivity.connections_for_equipment(equipment_id))
            if current_connections:
                raise ValidationError(
                    code="EQUIPMENT_ALREADY_CONNECTED",
                    message=(
                        f"Equipment {equipment_id!r} already participates in electrical topology "
                        "and cannot be inserted without creating conflicting connectivity."
                    ),
                    details={
                        "equipment_id": equipment_id,
                        "connection_ids": tuple(c.connection_id for c in current_connections),
                    },
                )
            terminal_roles = {str(getattr(t, "role", "")) for t in getattr(existing, "terminals", ())}
            missing_roles = tuple(role for role in contract.terminal_mapping if role not in terminal_roles)
            if missing_roles:
                raise ValidationError(
                    code="EQUIPMENT_TERMINALS_INCOMPATIBLE",
                    message=f"Existing {equipment_type} is missing required insertion terminals.",
                    details={"equipment_id": equipment_id, "missing_roles": missing_roles},
                )
            occupied = tuple(
                str(getattr(terminal, "role", ""))
                for terminal in getattr(existing, "terminals", ())
                if getattr(terminal, "endpoint", None) is not None
            )
            if occupied:
                raise ValidationError(
                    code="EQUIPMENT_TERMINAL_ALREADY_BOUND",
                    message=f"Equipment {equipment_id!r} has occupied electrical terminals.",
                    details={"equipment_id": equipment_id, "terminal_roles": occupied},
                )
            existing_equipment = True

        mapping = payload.get("terminal_mapping")
        terminal_mapping = (
            tuple(mapping)
            if mapping is not None
            else contract.terminal_mapping
        )
        if tuple(terminal_mapping) != contract.terminal_mapping:
            raise ValidationError(
                code="UNSUPPORTED_TERMINAL_MAPPING",
                message=(
                    f"{equipment_type!r} insertion requires terminal mapping "
                    f"{contract.terminal_mapping!r}."
                ),
                details={
                    "equipment_type": equipment_type,
                    "requested_mapping": tuple(terminal_mapping),
                    "required_mapping": contract.terminal_mapping,
                },
            )

        parameters = dict(payload.get("creation_parameters") or {})
        forbidden = {
            "endpoint", "endpoint_from", "endpoint_to", "endpoint_a", "endpoint_b",
            "p1_endpoint", "p2_endpoint", "s1_endpoint", "s2_endpoint",
            "primary_a", "primary_b", "secondary_a", "secondary_b",
            "h1_endpoint", "h2_endpoint", "x1_endpoint", "x2_endpoint",
            "command_id", "correlation_id", "causation_id",
        }
        if forbidden.intersection(parameters):
            raise ValidationError(
                code="INSERTION_ENDPOINT_OVERRIDE",
                message="Insertion creation parameters cannot override terminal endpoints.",
                details={
                    "equipment_type": equipment_type,
                    "equipment_id": equipment_id,
                    "fields": sorted(forbidden.intersection(parameters)),
                },
            )
        self._validate_creation_parameters(
            equipment_type=equipment_type,
            equipment_id=equipment_id,
            parameters=parameters,
            required_fields=() if existing_equipment else None,
        )
        if equipment_type in {"breaker", "disconnector"}:
            conductor_roles = self._resolve_insertion_conductor_roles(
                network=network,
                endpoint_a=endpoint_a,
                endpoint_b=endpoint_b,
            )
            if existing_equipment:
                self._validate_existing_switching_conductor_construction(
                    equipment=existing,
                    equipment_type=equipment_type,
                    conductor_roles=conductor_roles,
                )
            else:
                parameters = self._apply_switching_conductor_construction(
                    equipment_type=equipment_type,
                    parameters=parameters,
                    conductor_roles=conductor_roles,
                )
            self._validate_creation_parameters(
                equipment_type=equipment_type,
                equipment_id=equipment_id,
                parameters=parameters,
                required_fields=() if existing_equipment else None,
            )

        # Validate all placement metadata before constructing child commands
        # or mutating Core state. These values are persisted in the result and
        # consumed by the projection layer, so malformed metadata must not
        # survive until after topology has changed.
        raw_position = payload.get("insertion_position")
        if not isinstance(raw_position, (tuple, list)) or len(raw_position) != 2:
            raise ValidationError(
                code="INVALID_INSERTION_POSITION",
                message="Insertion position must contain exactly two coordinates.",
                details={},
            )
        insertion_position_values: list[float] = []
        for coordinate in raw_position:
            if isinstance(coordinate, bool) or not isinstance(coordinate, (int, float)):
                raise ValidationError(
                    code="INVALID_INSERTION_POSITION",
                    message="Insertion coordinates must be finite numeric values.",
                    details={"insertion_position": raw_position},
                )
            numeric_coordinate = float(coordinate)
            if not math.isfinite(numeric_coordinate):
                raise ValidationError(
                    code="INVALID_INSERTION_POSITION",
                    message="Insertion coordinates must be finite numeric values.",
                    details={"insertion_position": raw_position},
                )
            insertion_position_values.append(numeric_coordinate)
        insertion_position = tuple(insertion_position_values)

        raw_orientation = payload.get("orientation")
        if isinstance(raw_orientation, bool) or not isinstance(raw_orientation, (int, float)):
            raise ValidationError(
                code="INVALID_INSERTION_ORIENTATION",
                message="Insertion orientation must be a finite numeric value.",
                details={"orientation": raw_orientation},
            )
        orientation = float(raw_orientation)
        if not math.isfinite(orientation):
            raise ValidationError(
                code="INVALID_INSERTION_ORIENTATION",
                message="Insertion orientation must be a finite numeric value.",
                details={"orientation": raw_orientation},
            )

        raw_terminal_anchors = payload.get("terminal_anchors")
        terminal_anchors: dict[str, tuple[float, float]] | None = None
        if raw_terminal_anchors is not None:
            if not isinstance(raw_terminal_anchors, Mapping):
                raise ValidationError(
                    code="INVALID_INSERTION_TERMINAL_ANCHORS",
                    message="Terminal anchors must be a mapping from terminal roles to coordinate pairs.",
                    details={},
                )
            terminal_anchors = {}
            for raw_role, raw_anchor in raw_terminal_anchors.items():
                if not isinstance(raw_role, str) or not raw_role.strip():
                    raise ValidationError(
                        code="INVALID_INSERTION_TERMINAL_ANCHORS",
                        message="Terminal anchor roles must be non-empty strings.",
                        details={},
                    )
                if not isinstance(raw_anchor, (tuple, list)) or len(raw_anchor) != 2:
                    raise ValidationError(
                        code="INVALID_INSERTION_TERMINAL_ANCHORS",
                        message="Each terminal anchor must contain exactly two coordinates.",
                        details={"terminal_role": raw_role},
                    )
                coordinates: list[float] = []
                for coordinate in raw_anchor:
                    if isinstance(coordinate, bool) or not isinstance(coordinate, (int, float)):
                        raise ValidationError(
                            code="INVALID_INSERTION_TERMINAL_ANCHORS",
                            message="Terminal anchor coordinates must be finite numeric values.",
                            details={"terminal_role": raw_role},
                        )
                    numeric_coordinate = float(coordinate)
                    if not math.isfinite(numeric_coordinate):
                        raise ValidationError(
                            code="INVALID_INSERTION_TERMINAL_ANCHORS",
                            message="Terminal anchor coordinates must be finite numeric values.",
                            details={"terminal_role": raw_role},
                        )
                    coordinates.append(numeric_coordinate)
                normalized_role = raw_role.strip()
                if normalized_role not in terminal_mapping:
                    raise ValidationError(
                        code="INVALID_INSERTION_TERMINAL_ANCHORS",
                        message="Terminal anchors may only be supplied for the two mapped insertion terminals.",
                        details={
                            "terminal_role": normalized_role,
                            "allowed_terminal_roles": tuple(terminal_mapping),
                        },
                    )
                if normalized_role in terminal_anchors:
                    raise ValidationError(
                        code="INVALID_INSERTION_TERMINAL_ANCHORS",
                        message="Terminal anchor roles must be unique after normalization.",
                        details={"terminal_role": normalized_role},
                    )
                terminal_anchors[normalized_role] = (coordinates[0], coordinates[1])

        raw_segment_index = payload.get("segment_index")
        if isinstance(raw_segment_index, bool) or not isinstance(raw_segment_index, int) or raw_segment_index < 0:
            raise ValidationError(
                code="INVALID_INSERTION_SEGMENT_INDEX",
                message="Insertion segment index must be a non-negative integer.",
                details={"segment_index": raw_segment_index},
            )
        segment_index = raw_segment_index

        # The first mapped terminal is connected to the first side of the
        # existing relationship; the second mapped terminal is connected to
        # the second side. The explicit mapping is the engineering contract,
        # not a UI terminal-name guess.
        input_role, output_role = terminal_mapping
        equipment_type_enum = {
            "current_transformer": EquipmentType.CURRENTTRANSFORMER,
            "potential_transformer": EquipmentType.PT,
            "cvt": EquipmentType.CVT,
        }.get(equipment_type)
        if equipment_type_enum is None:
            equipment_type_enum = EquipmentType(equipment_type)
        input_ref = EndpointReference.terminal(
            equipment_type=equipment_type_enum,
            equipment_id=equipment_id,
            terminal_role=input_role,
        )
        output_ref = EndpointReference.terminal(
            equipment_type=equipment_type_enum,
            equipment_id=equipment_id,
            terminal_role=output_role,
        )

        # Simple Wire stores TopologyEndpointReference values. CONNECT_TERMINAL
        # deliberately accepts only canonical EndpointReference values, so
        # unwrap Bus/Terminal topology identities at this Application boundary.
        # Junctions have no equipment-terminal identity and cannot be silently
        # converted into one.
        terminal_targets: list[EndpointReference] = []
        for topology_endpoint in (endpoint_a, endpoint_b):
            if isinstance(topology_endpoint, TopologyEndpointReference):
                if topology_endpoint.is_junction:
                    raise ValidationError(
                        code="INSERTION_UNSUPPORTED_TOPOLOGY_ENDPOINT",
                        message=(
                            "Equipment insertion cannot attach a primary terminal "
                            "directly to a topology junction."
                        ),
                        details={
                            "connection_id": connection_id,
                            "junction_id": topology_endpoint.junction_id,
                        },
                    )
                target_reference = topology_endpoint.identity
            else:
                target_reference = topology_endpoint
            if not isinstance(target_reference, EndpointReference):
                raise ValidationError(
                    code="INSERTION_INVALID_TOPOLOGY_ENDPOINT",
                    message="The selected Simple Wire endpoint has no canonical electrical endpoint identity.",
                    details={"connection_id": connection_id},
                )
            terminal_targets.append(target_reference)

        series_ct_targets = self._resolve_series_ct_targets(
            network, terminal_targets, inserting_equipment_type=equipment_type
        )
        terminal_mapping = self._resolve_ct_insertion_terminal_mapping(
            terminal_mapping, terminal_targets, series_ct_targets
        )
        input_role, output_role = terminal_mapping
        # The effective mapping is polarity-aware for stacked CTs. Rebuild the
        # inserted endpoint identities before any Core child command executes.
        input_ref = EndpointReference.terminal(
            equipment_type=equipment_type_enum,
            equipment_id=equipment_id,
            terminal_role=input_role,
        )
        output_ref = EndpointReference.terminal(
            equipment_type=equipment_type_enum,
            equipment_id=equipment_id,
            terminal_role=output_role,
        )

        # All endpoint-kind and stacked-instrument preflight checks above must
        # complete before a new Core object is created. Rejected insertion
        # gestures therefore do not transiently mutate Network membership.
        # New-equipment insertion still uses the canonical creation command.
        # Existing-equipment insertion deliberately skips creation and reuses
        # the already registered Core object.
        if series_ct_targets and existing_equipment:
            raise ValidationError(
                code="EXISTING_EQUIPMENT_STACKED_INSERTION_UNSUPPORTED",
                message="Stacked CT insertion requires a new, unconnected CT instance.",
                details={"equipment_id": equipment_id},
            )
        if not existing_equipment:
            create_command = self._creation_command(
                equipment_type=equipment_type,
                equipment_id=equipment_id,
                parameters=parameters,
                command=command,
            )
            create_result = self._command_executor(create_command, transaction)
            if not create_result.success:
                raise ValidationError(
                    code="EQUIPMENT_CREATION_FAILED",
                    message=create_result.message or "Equipment creation failed.",
                    details=dict(create_result.metadata),
                )


        # Disconnect the old CT terminal-to-Bus attachment first. The
        # replacement Simple Wire becomes the sole connection between that CT
        # terminal and the newly inserted CT terminal. The newly inserted
        # terminal on this side intentionally remains endpoint-unbound; its
        # connectivity is represented by the canonical Simple Wire endpoint.
        for target_ref, target_terminal in series_ct_targets.items():
            if getattr(target_terminal, "endpoint", None) is None:
                continue
            disconnect_result = self._command_executor(
                DisconnectTerminalCommand(
                    terminal=target_ref,
                    correlation_id=command.correlation_id,
                    causation_id=command.command_id,
                ),
                transaction,
            )
            if not disconnect_result.success:
                raise ValidationError(
                    code="INSERTION_CT_PRIMARY_DISCONNECT_FAILED",
                    message=disconnect_result.message or "The previous CT primary Bus attachment could not be released.",
                    details={
                        "equipment_id": target_ref.object_id,
                        "terminal_role": target_ref.terminal_role,
                        "metadata": dict(disconnect_result.metadata),
                    },
                )

        # Synchronize Bus-side inserted terminals through the canonical
        # Application connection path. A CT-to-CT series lead is represented
        # by the Simple Wire relationship below; it must not be collapsed by
        # attaching the new Terminal directly to the old Terminal's former Bus.
        for role, target_ref in ((input_role, terminal_targets[0]), (output_role, terminal_targets[1])):
            if target_ref in series_ct_targets:
                continue
            connect_result = self._command_executor(
                ConnectTerminalCommand(
                    terminal=(input_ref if role == input_role else output_ref),
                    target=target_ref,
                    correlation_id=command.correlation_id,
                    causation_id=command.command_id,
                ),
                transaction,
            )
            if not connect_result.success:
                raise ValidationError(
                    code="INSERTION_TERMINAL_CONNECTION_FAILED",
                    message=connect_result.message or f"Terminal {role!r} connection failed.",
                    details={
                        "equipment_id": equipment_id,
                        "terminal_role": role,
                        "target": dict(target_ref.to_mapping()),
                        "metadata": dict(connect_result.metadata),
                    },
                )

        # The canonical connection service above is deliberately the only
        # terminal mutation path. Verify the resulting local Terminal state
        # before replacing the relationship so a stale/contradictory Core
        # state can never be hidden by the new Simple Wires.
        inserted_equipment = network.get_by_identity(equipment_id)
        terminals_by_role = {
            str(getattr(terminal, "role", "")): terminal
            for terminal in getattr(inserted_equipment, "terminals", ())
        }
        for role, target_ref in ((input_role, terminal_targets[0]), (output_role, terminal_targets[1])):
            terminal = terminals_by_role.get(role)
            if terminal is None:
                raise ValidationError(
                    code="INSERTION_TERMINAL_STATE_INVALID",
                    message=f"Required insertion terminal {role!r} is missing.",
                    details={"equipment_id": equipment_id, "terminal_role": role},
                )
            if target_ref in series_ct_targets:
                if getattr(terminal, "endpoint", None) is not None:
                    raise ValidationError(
                        code="INSERTION_CT_PRIMARY_TERMINAL_NOT_ISOLATED",
                        message=(
                            f"Inserted CT primary terminal {role!r} must remain endpoint-unbound "
                            "when its lead is connected to another CT primary terminal."
                        ),
                        details={"equipment_id": equipment_id, "terminal_role": role},
                    )
                continue
            if getattr(terminal, "endpoint", None) is None:
                raise ValidationError(
                    code="INSERTION_TERMINAL_STATE_INVALID",
                    message=f"Required insertion terminal {role!r} is not connected.",
                    details={"equipment_id": equipment_id, "terminal_role": role},
                )
            # CONNECT_TERMINAL resolves the Bus-side target through the
            # canonical Application endpoint resolver and compares object
            # identity so Terminal.endpoint and topology cannot diverge.
            expected_endpoint = EndpointResolver.resolve(context, target_ref)
            if terminal.endpoint is not expected_endpoint:
                raise ValidationError(
                    code="INSERTION_TERMINAL_TOPOLOGY_MISMATCH",
                    message=f"Insertion terminal {role!r} does not reference the canonical topology endpoint.",
                    details={
                        "equipment_id": equipment_id,
                        "terminal_role": role,
                        "target": dict(target_ref.to_mapping()),
                    },
                )
        for target_ref, target_terminal in series_ct_targets.items():
            if getattr(target_terminal, "endpoint", None) is not None:
                raise ValidationError(
                    code="INSERTION_CT_PRIMARY_TERMINAL_NOT_ISOLATED",
                    message="The previous CT primary terminal still retains its former Bus endpoint.",
                    details={
                        "equipment_id": target_ref.object_id,
                        "terminal_role": target_ref.terminal_role,
                    },
                )

        # CT secondary terminals are intentionally outside the insertion
        # contract. They must retain exactly the state produced before the
        # insertion transaction (normally disconnected) and are never touched
        # by the primary-path connection commands above.
        secondary_roles = {
            "current_transformer": ("S1", "S2"),
            "potential_transformer": ("secondary_a", "secondary_b"),
            "cvt": ("X1", "X2"),
        }.get(equipment_type, ())
        for role in secondary_roles:
            terminal = terminals_by_role.get(role)
            if terminal is None:
                raise ValidationError(
                    code="INSERTION_INSTRUMENT_SECONDARY_MISSING",
                    message=f"{equipment_type} is missing required secondary terminal {role!r}.",
                    details={"equipment_id": equipment_id, "terminal_role": role},
                )
            if getattr(terminal, "endpoint", None) is not None:
                raise ValidationError(
                    code="INSERTION_INSTRUMENT_SECONDARY_CONNECTED",
                    message=(
                        f"{equipment_type} secondary terminal {role!r} must remain "
                        "unconnected during primary-path insertion."
                    ),
                    details={"equipment_id": equipment_id, "terminal_role": role},
                )

        # Remove the original relationship only after both inserted terminals
        # have been established through the canonical Application path.
        remove_result = self._command_executor(
            RemoveSimpleWireConnectionCommand(
                connection_id=connection_id,
                endpoint_a=endpoint_a,
                endpoint_b=endpoint_b,
                correlation_id=command.correlation_id,
                causation_id=command.command_id,
            ),
            transaction,
        )
        if not remove_result.success:
            raise ValidationError(
                code="INSERTION_ORIGINAL_CONNECTION_REMOVE_FAILED",
                message=remove_result.message or "Original connection removal failed.",
                details=dict(remove_result.metadata),
            )

        first_result = self._command_executor(
            CreateSimpleWireConnectionCommand(
                connection_id=first_connection_id,
                endpoint_a=endpoint_a,
                endpoint_b=input_ref,
                correlation_id=command.correlation_id,
                causation_id=command.command_id,
            ),
            transaction,
        )
        if not first_result.success:
            raise ValidationError(
                code="INSERTION_FIRST_CONNECTION_FAILED",
                message=first_result.message or "First replacement connection failed.",
                details=dict(first_result.metadata),
            )

        second_result = self._command_executor(
            CreateSimpleWireConnectionCommand(
                connection_id=second_connection_id,
                endpoint_a=output_ref,
                endpoint_b=endpoint_b,
                correlation_id=command.correlation_id,
                causation_id=command.command_id,
            ),
            transaction,
        )
        if not second_result.success:
            raise ValidationError(
                code="INSERTION_SECOND_CONNECTION_FAILED",
                message=second_result.message or "Second replacement connection failed.",
                details=dict(second_result.metadata),
            )

        # Validate the authoritative aggregate before the outer transaction can
        # commit. The original direct relationship must be gone.
        if network.connectivity.contains(connection_id):
            raise ValidationError(
                code="INSERTION_DIRECT_CONNECTION_REMAINS",
                message="The original Simple Wire remains after insertion.",
                details={"connection_id": connection_id},
            )
        if not network.connectivity.contains(first_connection_id) or not network.connectivity.contains(second_connection_id):
            raise ValidationError(
                code="INSERTION_REPLACEMENT_CONNECTION_MISSING",
                message="Insertion did not produce both replacement Simple Wires.",
                details={
                    "first_connection_id": first_connection_id,
                    "second_connection_id": second_connection_id,
                },
            )

        try:
            network.connectivity.validate(network)
            network.validate()
        except Exception as exc:
            raise ValidationError(
                code="INSERTION_TOPOLOGY_INVALID",
                message=f"Inserted topology failed Core validation: {exc}",
                details={"connection_id": connection_id, "equipment_id": equipment_id},
            ) from exc

        return ApplicationResult.success_result(
            value=(None if existing_equipment else create_result.value),
            message=f"{equipment_type.title()} {equipment_id} inserted into {connection_id}.",
            metadata={
                "insertion": True,
                "connection_id": connection_id,
                "equipment_type": equipment_type,
                "equipment_id": equipment_id,
                "existing_equipment": existing_equipment,
                "insertion_position": insertion_position,
                "orientation": orientation,
                "segment_index": segment_index,
                "terminal_anchors": (
                    None if terminal_anchors is None else dict(terminal_anchors)
                ),
                "route_geometry": route_geometry,
                "terminal_mapping": tuple(terminal_mapping),
                "endpoint_a": dict(endpoint_a.to_mapping()),
                "endpoint_b": dict(endpoint_b.to_mapping()),
                "input_endpoint": dict(input_ref.to_mapping()),
                "output_endpoint": dict(output_ref.to_mapping()),
                "replacement_connection_ids": (first_connection_id, second_connection_id),
                "sld_node_id": f"sld-core-{equipment_id}",
                "sld_connection_ids": (
                    f"sld-wire-{first_connection_id}",
                    f"sld-wire-{second_connection_id}",
                ),
            },
        )


    def attach_voltage_instrument_shunt(self, command: Command, context: Any, transaction: Transaction) -> ApplicationResult[Any]:
        """Create a PT/CVT with two explicit primary attachments and no feeder split."""
        if not isinstance(transaction, Transaction):
            raise TypeError("transaction must be a Transaction.")
        network = getattr(context, "network", None)
        if network is None:
            raise RuntimeError("Voltage-instrument shunt attachment requires the canonical Network.")
        payload = command.payload
        equipment_type = str(payload.get("equipment_type", "")).strip().lower()
        contract = INSERTION_CONTRACTS.get(equipment_type)
        if equipment_type not in {"potential_transformer", "cvt"} or contract is None or contract.insertion_mode != "SHUNT_PRIMARY":
            raise ValidationError(code="INVALID_SHUNT_INSTRUMENT_TYPE", message="Only PT/CVT equipment with a SHUNT_PRIMARY contract can use this attachment command.", details={"equipment_type": equipment_type})
        endpoint_a, endpoint_b = payload.get("primary_endpoint_a"), payload.get("primary_endpoint_b")
        if not isinstance(endpoint_a, EndpointReference) or not isinstance(endpoint_b, EndpointReference):
            raise ValidationError(code="INVALID_SHUNT_PRIMARY_ENDPOINT", message="Both primary terminals require canonical explicit EndpointReference values.", details={})
        if endpoint_a == endpoint_b:
            raise ValidationError(code="SHUNT_PRIMARY_ENDPOINTS_NOT_DISTINCT", message="PT/CVT primary terminals must attach to two distinct electrical endpoints.", details={})
        arrangement = payload.get("primary_connection_arrangement")
        conductor_role_a = payload.get("primary_conductor_role_a")
        conductor_role_b = payload.get("primary_conductor_role_b")
        arrangement = self._validate_shunt_primary_phase_mapping(
            network=network,
            endpoint_a=endpoint_a,
            endpoint_b=endpoint_b,
            arrangement=arrangement,
            conductor_role_a=conductor_role_a,
            conductor_role_b=conductor_role_b,
        )
        equipment_id = str(payload["equipment_id"]).strip()
        if not equipment_id:
            raise ValidationError(code="INVALID_SHUNT_EQUIPMENT_ID", message="Shunt attachment requires a non-empty equipment identity.", details={})
        try:
            existing = network.get_by_identity(equipment_id)
        except KeyError:
            existing = None
        if existing is not None:
            raise ValidationError(code="SHUNT_EQUIPMENT_ALREADY_EXISTS", message=f"Equipment identity {equipment_id!r} already exists; shunt attachment creates a new instrument.", details={"equipment_id": equipment_id})

        try:
            EndpointResolver.resolve(context, endpoint_a)
            EndpointResolver.resolve(context, endpoint_b)
            equipment_type_enum = EquipmentType.PT if equipment_type == "potential_transformer" else EquipmentType.CVT
            role_a, role_b = contract.terminal_mapping
            instrument_endpoint_a = EndpointReference.terminal(equipment_type=equipment_type_enum, equipment_id=equipment_id, terminal_role=role_a)
            instrument_endpoint_b = EndpointReference.terminal(equipment_type=equipment_type_enum, equipment_id=equipment_id, terminal_role=role_b)
            EndpointCompatibility.validate_pair(instrument_endpoint_a, endpoint_a)
            EndpointCompatibility.validate_pair(instrument_endpoint_b, endpoint_b)
        except (KeyError, TypeError, ValueError, EndpointCompatibilityError) as exc:
            raise ValidationError(code="SHUNT_PRIMARY_ENDPOINT_INVALID", message=f"PT/CVT primary endpoint pair is not electrically compatible: {exc}", details={"endpoint_a": dict(endpoint_a.to_mapping()), "endpoint_b": dict(endpoint_b.to_mapping())}) from exc

        parameters = dict(payload.get("creation_parameters") or {})
        forbidden = {"endpoint", "endpoint_from", "endpoint_to", "endpoint_a", "endpoint_b", "primary_a", "primary_b", "secondary_a", "secondary_b", "h1_endpoint", "h2_endpoint", "x1_endpoint", "x2_endpoint", "p1_endpoint", "p2_endpoint", "s1_endpoint", "s2_endpoint", "presentation_x", "presentation_y", "command_id", "correlation_id", "causation_id"}
        supplied_forbidden = forbidden.intersection(parameters)
        if supplied_forbidden:
            raise ValidationError(code="SHUNT_ENDPOINT_OVERRIDE", message="Primary/secondary endpoints and presentation identity are owned by the shunt command.", details={"fields": sorted(supplied_forbidden)})
        self._validate_creation_parameters(equipment_type=equipment_type, equipment_id=equipment_id, parameters=parameters)
        required = ("primary_voltage_kv", "secondary_voltage_v") if equipment_type == "potential_transformer" else ("rated_primary_voltage_kv", "rated_secondary_voltage_v", "frequency_hz", "polarity")
        missing = tuple(field for field in required if parameters.get(field) is None)
        if missing:
            raise ValidationError(code="SHUNT_INSTRUMENT_NAMEPLATE_INCOMPLETE", message=f"{equipment_type} shunt insertion requires explicit nameplate fields.", details={"equipment_id": equipment_id, "missing_fields": missing})
        if equipment_type == "cvt":
            polarity = str(getattr(parameters.get("polarity"), "value", parameters.get("polarity"))).strip().upper()
            if polarity not in {"NORMAL", "REVERSED"}:
                raise ValidationError(code="INVALID_CVT_POLARITY", message="CVT polarity must be NORMAL or REVERSED.", details={"polarity": parameters.get("polarity")})

        raw_position = payload.get("insertion_position")
        if not isinstance(raw_position, (tuple, list)) or len(raw_position) != 2:
            raise ValidationError(code="INVALID_SHUNT_INSERTION_POSITION", message="Shunt symbol placement requires exactly two finite coordinates.", details={})
        position = []
        for coordinate in raw_position:
            if isinstance(coordinate, bool) or not isinstance(coordinate, (int, float)) or not math.isfinite(float(coordinate)):
                raise ValidationError(code="INVALID_SHUNT_INSERTION_POSITION", message="Shunt symbol placement coordinates must be finite.", details={"insertion_position": raw_position})
            position.append(float(coordinate))
        orientation = payload.get("orientation")
        if isinstance(orientation, bool) or not isinstance(orientation, (int, float)) or not math.isfinite(float(orientation)):
            raise ValidationError(code="INVALID_SHUNT_INSERTION_ORIENTATION", message="Shunt symbol orientation must be finite.", details={"orientation": orientation})
        layer_id = str(payload.get("layer_id", "default")).strip()
        if not layer_id:
            raise ValidationError(code="INVALID_SHUNT_PRESENTATION_LAYER", message="Shunt symbol presentation layer must be non-empty.", details={})
        connection_ids = (f"SHUNT-{command.command_id.hex}-A", f"SHUNT-{command.command_id.hex}-B")
        collisions = tuple(connection_id for connection_id in connection_ids if network.connectivity.contains(connection_id))
        if collisions:
            raise ValidationError(code="SHUNT_CONNECTION_ID_COLLISION", message="A deterministic shunt primary connection identity is already in use.", details={"connection_ids": collisions})

        common = dict(parameters, presentation_x=position[0], presentation_y=position[1], correlation_id=command.correlation_id, causation_id=command.command_id)
        if equipment_type == "potential_transformer":
            create_command = CreatePTCommand(pt_id=equipment_id, primary_a=endpoint_a, primary_b=endpoint_b, **common)
        else:
            create_command = CreateCapacitiveVoltageTransformerCommand(transformer_id=equipment_id, h1_endpoint=endpoint_a, h2_endpoint=endpoint_b, **common)
        created = self._command_executor(create_command, transaction)
        if not created.success:
            raise ValidationError(code="SHUNT_INSTRUMENT_CREATION_FAILED", message=created.message or "PT/CVT creation failed.", details=dict(created.metadata))

        for connection_id, terminal_ref, target_ref in ((connection_ids[0], instrument_endpoint_a, endpoint_a), (connection_ids[1], instrument_endpoint_b, endpoint_b)):
            connected = self._command_executor(
                CreateSimpleWireConnectionCommand(connection_id=connection_id, endpoint_a=terminal_ref, endpoint_b=target_ref, presentation_layer_id=layer_id, correlation_id=command.correlation_id, causation_id=command.command_id),
                transaction,
            )
            if not connected.success:
                raise ValidationError(code="SHUNT_PRIMARY_WIRING_FAILED", message=connected.message or f"Primary terminal {terminal_ref.terminal_role!r} could not be wired.", details={"equipment_id": equipment_id, "terminal_role": terminal_ref.terminal_role, "connection_id": connection_id, "metadata": dict(connected.metadata)})

        created_equipment = network.get_by_identity(equipment_id)
        terminals = {str(getattr(item, "role", "")): item for item in getattr(created_equipment, "terminals", ())}
        for role, reference, connection_id in ((role_a, endpoint_a, connection_ids[0]), (role_b, endpoint_b, connection_ids[1])):
            terminal = terminals.get(role)
            expected = EndpointResolver.resolve(context, reference)
            if terminal is None or terminal.endpoint is not expected:
                raise ValidationError(code="SHUNT_PRIMARY_TERMINAL_STATE_MISMATCH", message=f"PT/CVT primary terminal {role!r} does not retain its explicit endpoint.", details={"equipment_id": equipment_id, "terminal_role": role, "connection_id": connection_id})
            if not network.connectivity.contains(connection_id):
                raise ValidationError(code="SHUNT_PRIMARY_CONNECTION_MISSING", message=f"PT/CVT primary Simple Wire {connection_id!r} is missing.", details={"equipment_id": equipment_id, "terminal_role": role})
        try:
            network.connectivity.validate(network)
            network.validate()
            # Reconstruct the association from committed Core connectivity.
            # The command payload is not accepted as proof that both independent
            # primary leads retained the selected conductor roles.
            from core.network import VoltageInstrumentMeasurementAssociationResolver

            association = VoltageInstrumentMeasurementAssociationResolver(network).resolve(
                created_equipment
            )
            expected_arrangement = str(
                getattr(arrangement, "value", arrangement)
            ).strip().upper()
            expected_role_a = str(
                getattr(conductor_role_a, "value", conductor_role_a)
            ).strip().upper()
            expected_role_b = str(
                getattr(conductor_role_b, "value", conductor_role_b)
            ).strip().upper()
            actual_arrangement = str(
                getattr(
                    association.primary_connection_arrangement,
                    "value",
                    association.primary_connection_arrangement,
                )
            ).strip().upper()
            actual_role_a = str(
                getattr(
                    association.primary_a_conductor_role,
                    "value",
                    association.primary_a_conductor_role,
                )
            ).strip().upper()
            actual_role_b = str(
                getattr(
                    association.primary_b_conductor_role,
                    "value",
                    association.primary_b_conductor_role,
                )
            ).strip().upper()
            if (
                actual_arrangement != expected_arrangement
                or actual_role_a != expected_role_a
                or actual_role_b != expected_role_b
            ):
                raise ValueError(
                    "Committed PT/CVT primary association does not match the "
                    "explicit endpoint conductor mapping."
                )
        except Exception as exc:
            raise ValidationError(code="SHUNT_PRIMARY_TOPOLOGY_INVALID", message=f"PT/CVT shunt topology failed Core validation: {exc}", details={"equipment_id": equipment_id}) from exc

        return ApplicationResult.success_result(
            value=created.value,
            message=f"{equipment_type.title()} {equipment_id} attached in shunt across two explicit endpoints.",
            metadata={
                "shunt_attachment": True, "equipment_type": equipment_type, "equipment_id": equipment_id,
                "insertion_position": tuple(position), "orientation": float(orientation), "layer_id": layer_id,
                "terminal_mapping": tuple(contract.terminal_mapping),
                "primary_connection_arrangement": arrangement.value,
                "primary_conductor_roles": (conductor_role_a, conductor_role_b), "sld_node_id": f"sld-core-{equipment_id}",
                "connections": tuple({
                    "connection_id": connection_id, "sld_connection_id": f"sld-wire-{connection_id}",
                    "endpoint_a": dict(terminal_ref.to_mapping()), "endpoint_b": dict(target_ref.to_mapping()),
                    "layer_id": layer_id,
                } for connection_id, terminal_ref, target_ref in (
                    (connection_ids[0], instrument_endpoint_a, endpoint_a),
                    (connection_ids[1], instrument_endpoint_b, endpoint_b),
                )),
            },
        )


    @staticmethod
    def _validate_shunt_primary_phase_mapping(
        *,
        network: Any,
        endpoint_a: EndpointReference,
        endpoint_b: EndpointReference,
        arrangement: Any,
        conductor_role_a: Any,
        conductor_role_b: Any,
    ) -> PrimaryConnectionArrangement:
        """Prove the selected PT/CVT conductor roles and return the normalized arrangement."""
        if arrangement is None or conductor_role_a is None or conductor_role_b is None:
            raise ValidationError(
                code="SHUNT_PRIMARY_PHASE_MAPPING_REQUIRED",
                message=(
                    "PT/CVT insertion requires an explicit primary arrangement and "
                    "conductor role for each endpoint; no phase or neutral role is inferred."
                ),
                details={},
            )
        try:
            arrangement = PrimaryConnectionArrangement(
                str(getattr(arrangement, "value", arrangement)).upper()
            )
            role_a = str(conductor_role_a).strip().upper()
            role_b = str(conductor_role_b).strip().upper()
            if role_a not in {"A", "B", "C", "N"} or role_b not in {"A", "B", "C", "N"} or role_a == role_b:
                raise ValueError("Conductor roles must be distinct A/B/C/N values.")
            if arrangement is PrimaryConnectionArrangement.PHASE_TO_PHASE:
                if role_a not in {"A", "B", "C"} or role_b not in {"A", "B", "C"}:
                    raise ValueError("Phase-to-phase requires two phase conductors.")
            elif arrangement is PrimaryConnectionArrangement.PHASE_TO_NEUTRAL:
                if (role_a in {"A", "B", "C"}) == (role_b in {"A", "B", "C"}):
                    raise ValueError("Phase-to-neutral requires exactly one phase and one neutral conductor.")
            else:
                raise ValueError(
                    "Phase-to-earth requires a dedicated earth-domain equipment endpoint "
                    "contract and is not enabled in this workflow."
                )
            phase_graph = network.build_phase_domain_conductor_snapshot()
            for endpoint, role in ((endpoint_a, role_a), (endpoint_b, role_b)):
                topology_reference = (
                    TopologyEndpointReference.from_bus(endpoint)
                    if endpoint.is_bus
                    else TopologyEndpointReference.from_terminal(endpoint)
                )
                phase_graph.require_unique_topology_node(
                    topology_reference,
                    conductor_role=role,
                )
        except (KeyError, TypeError, ValueError) as exc:
            raise ValidationError(
                code="SHUNT_PRIMARY_PHASE_MAPPING_INVALID",
                message=(
                    "PT/CVT primary conductor arrangement is not proven by the "
                    f"canonical phase-domain graph: {exc}"
                ),
                details={
                    "arrangement": str(arrangement),
                    "role_a": str(conductor_role_a),
                    "role_b": str(conductor_role_b),
                },
            ) from exc
        return arrangement

    @staticmethod
    def _validate_existing_switching_conductor_construction(
        *,
        equipment: Any,
        equipment_type: str,
        conductor_roles: tuple[str, ...],
    ) -> None:
        """Preserve existing equipment state while requiring compatible poles."""
        required = set(conductor_roles)
        if equipment_type == "breaker":
            raw = getattr(equipment, "phase_domain_pole_states", None)
            supplied = (
                {
                    str(role).strip().upper()
                    for role in raw
                }
                if isinstance(raw, Mapping)
                else set()
            )
        elif equipment_type == "disconnector":
            raw = getattr(equipment, "phase_domain_conductor_roles", None)
            supplied = (
                {str(role).strip().upper() for role in raw}
                if isinstance(raw, (tuple, list))
                else set()
            )
        else:
            raise ValueError(
                f"Unsupported switching insertion equipment type: {equipment_type!r}."
            )
        if supplied != required:
            raise ValidationError(
                code="INSERTION_EXISTING_SWITCHING_CONSTRUCTION_MISMATCH",
                message="Existing switching equipment must carry exactly the physical conductor roles at the selected wire endpoints; its operating state will not be overwritten.",
                details={
                    "equipment_id": getattr(equipment, "id", None),
                    "required_roles": conductor_roles,
                    "supplied_roles": tuple(sorted(supplied)),
                },
            )

    @staticmethod
    def _apply_switching_conductor_construction(
        *,
        equipment_type: str,
        parameters: Mapping[str, Any],
        conductor_roles: tuple[str, ...],
    ) -> dict[str, Any]:
        """Bind physical pole construction to the exact conductor roles at insertion."""
        updated = dict(parameters)
        required_roles = set(conductor_roles)
        if not required_roles or not required_roles.issubset({"A", "B", "C", "N"}):
            raise ValidationError(
                code="INSERTION_PHASE_DOMAIN_CONDUCTORS_UNRESOLVED",
                message="Switching insertion requires a non-empty A/B/C/N physical conductor inventory.",
                details={"conductor_roles": tuple(conductor_roles)},
            )
        if equipment_type == "breaker":
            pole_states = updated.get("phase_domain_pole_states")
            if pole_states is None:
                # The global closed flag remains the initial operating state.
                # Per-pole True values establish the physical pole inventory;
                # the topology builder combines both authorities.
                updated["phase_domain_pole_states"] = {
                    role: True for role in conductor_roles
                }
            else:
                normalized = {
                    str(role).strip().upper(): state
                    for role, state in pole_states.items()
                }
                if set(normalized) != required_roles:
                    raise ValidationError(
                        code="INSERTION_PHASE_DOMAIN_POLE_MAPPING_MISMATCH",
                        message="Breaker pole-state mapping must match the inserted connection's physical conductor roles.",
                        details={
                            "required_roles": conductor_roles,
                            "supplied_roles": tuple(sorted(normalized)),
                        },
                    )
                updated["phase_domain_pole_states"] = {
                    role: normalized[role] for role in conductor_roles
                }
        elif equipment_type == "disconnector":
            supplied_roles = updated.get("phase_domain_conductor_roles")
            if supplied_roles is None:
                updated["phase_domain_conductor_roles"] = conductor_roles
            else:
                normalized_roles = tuple(
                    str(role).strip().upper() for role in supplied_roles
                )
                if set(normalized_roles) != required_roles or len(normalized_roles) != len(required_roles):
                    raise ValidationError(
                        code="INSERTION_PHASE_DOMAIN_CONDUCTOR_ROLES_MISMATCH",
                        message="Disconnector conductor roles must match the inserted connection's physical conductor roles.",
                        details={
                            "required_roles": conductor_roles,
                            "supplied_roles": normalized_roles,
                        },
                    )
                updated["phase_domain_conductor_roles"] = conductor_roles
        else:
            raise ValueError(
                f"Unsupported switching insertion equipment type: {equipment_type!r}."
            )
        return updated

    @staticmethod
    def _resolve_insertion_conductor_roles(
        *,
        network: Any,
        endpoint_a: TopologyEndpointReference,
        endpoint_b: TopologyEndpointReference,
    ) -> tuple[str, ...]:
        """Resolve the exact physical conductor roles carried by both wire ends."""
        if not isinstance(endpoint_a, TopologyEndpointReference) or not isinstance(
            endpoint_b, TopologyEndpointReference
        ):
            raise ValidationError(
                code="INSERTION_PHASE_DOMAIN_ENDPOINT_INVALID",
                message="Switching-equipment insertion requires canonical topology endpoints.",
                details={},
            )
        builder = getattr(network, "build_phase_domain_conductor_snapshot", None)
        if not callable(builder):
            raise ValidationError(
                code="INSERTION_PHASE_DOMAIN_CONSTRUCTION_UNAVAILABLE",
                message="The Network cannot resolve the existing physical conductor construction.",
                details={},
            )
        try:
            snapshot = builder()
            nodes = tuple(getattr(snapshot, "nodes", ()))
        except Exception as exc:
            raise ValidationError(
                code="INSERTION_PHASE_DOMAIN_CONSTRUCTION_UNAVAILABLE",
                message="The existing network cannot provide a valid phase-domain conductor snapshot for switching-equipment insertion.",
                details={"reason": str(exc)},
            ) from exc

        supported_roles = {"A", "B", "C", "N"}
        roles_by_endpoint: list[set[str]] = []
        for endpoint in (endpoint_a, endpoint_b):
            roles = {
                str(getattr(node, "conductor_role", "")).strip().upper()
                for node in nodes
                if getattr(node, "topology_reference", None) == endpoint
                and str(getattr(node, "conductor_role", "")).strip().upper()
                in supported_roles
            }
            roles_by_endpoint.append(roles)
        roles_a, roles_b = roles_by_endpoint
        if not roles_a or not roles_b:
            raise ValidationError(
                code="INSERTION_PHASE_DOMAIN_CONDUCTORS_UNRESOLVED",
                message="Both ends of the selected wire must resolve to explicit physical conductor roles before inserting a Breaker or Disconnector.",
                details={
                    "endpoint_a_roles": tuple(sorted(roles_a)),
                    "endpoint_b_roles": tuple(sorted(roles_b)),
                },
            )
        if roles_a != roles_b:
            raise ValidationError(
                code="INSERTION_PHASE_DOMAIN_CONDUCTOR_ROLES_MISMATCH",
                message="The selected wire endpoints carry different physical conductor roles; switching equipment cannot be inserted across the mismatch.",
                details={
                    "endpoint_a_roles": tuple(sorted(roles_a)),
                    "endpoint_b_roles": tuple(sorted(roles_b)),
                },
            )
        role_order = ("A", "B", "C", "N")
        return tuple(role for role in role_order if role in roles_a)

    @staticmethod
    def _validate_creation_parameters(
        *,
        equipment_type: str,
        equipment_id: str,
        parameters: Mapping[str, Any],
        required_fields: tuple[str, ...] | None = None,
    ) -> None:
        """Validate insertion data against the canonical Application creation contract.

        New equipment must supply every required engineering parameter from the
        canonical CreationDefinition. Reusing an existing, already-configured
        Core object passes an empty required-field override; its identity and
        operating state are preserved rather than reconstructed from creation data.
        """
        allowed = _CREATION_ALLOWED_FIELDS[equipment_type]
        invalid_fields = sorted(set(parameters) - allowed)
        if required_fields is None:
            definition = creation_definition_for(equipment_type)
            required_fields = tuple(
                item.parameter_id
                for item in definition.parameter_definitions
                if item.required_before_create
            )
        missing_fields = tuple(
            field
            for field in required_fields
            if field not in parameters or parameters[field] is None
        )
        invalid_values: dict[str, str] = {}

        numeric_fields = {
            "voltage_kv", "rated_current_a", "operating_time", "presentation_x",
            "presentation_y", "r", "x", "b", "impedance_base_mva",
            "impedance_base_voltage_kv", "tap", "shift", "rate_mva",
            "primary_rated_current_a", "secondary_rated_current_a", "burden_va",
            "primary_voltage_kv", "secondary_voltage_v", "rated_primary_voltage_kv",
            "rated_secondary_voltage_v", "rated_burden_va", "phase_displacement_deg",
            "frequency_hz", "current_a", "interrupting_ka",
        }
        positive_fields = {
            "voltage_kv", "rated_current_a", "operating_time", "impedance_base_mva",
            "impedance_base_voltage_kv", "tap", "rate_mva",
            "primary_rated_current_a", "secondary_rated_current_a", "burden_va",
            "primary_voltage_kv", "secondary_voltage_v", "rated_primary_voltage_kv",
            "rated_secondary_voltage_v", "frequency_hz",
        }
        boolean_fields = {
            "breaker": ("closed", "in_service", "failed"),
            "disconnector": ("closed", "in_service"),
        }.get(equipment_type, ())
        for field in boolean_fields:
            if field in parameters and type(parameters[field]) is not bool:
                invalid_values[field] = "must be a boolean"
        if equipment_type == "breaker" and "phase_domain_pole_states" in parameters:
            pole_states = parameters["phase_domain_pole_states"]
            if not isinstance(pole_states, Mapping) or not pole_states:
                invalid_values["phase_domain_pole_states"] = "must be a non-empty conductor-role-to-boolean mapping"
            elif (
                any(
                    not isinstance(role, str)
                    or role.strip().upper() not in {"A", "B", "C", "N"}
                    or type(state) is not bool
                    for role, state in pole_states.items()
                )
                or len({str(role).strip().upper() for role in pole_states}) != len(pole_states)
            ):
                invalid_values["phase_domain_pole_states"] = "must map unique A/B/C/N conductor roles to booleans"
        if equipment_type == "disconnector" and "phase_domain_conductor_roles" in parameters:
            roles = parameters["phase_domain_conductor_roles"]
            if (
                not isinstance(roles, (tuple, list))
                or not roles
                or any(
                    not isinstance(role, str)
                    or role.strip().upper() not in {"A", "B", "C", "N"}
                    for role in roles
                )
                or len({str(role).strip().upper() for role in roles}) != len(roles)
            ):
                invalid_values["phase_domain_conductor_roles"] = "must contain unique A/B/C/N conductor roles"

        for field in numeric_fields.intersection(parameters):
            value = parameters[field]
            if value is None:
                continue
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                invalid_values[field] = "must be numeric"
                continue
            numeric = float(value)
            if not math.isfinite(numeric):
                invalid_values[field] = "must be finite"
            elif field in positive_fields and numeric <= 0.0:
                invalid_values[field] = "must be greater than zero"

        if equipment_type == "transformer":
            basis = parameters.get("impedance_basis")
            if basis is None:
                if "impedance_basis" not in missing_fields:
                    missing_fields = (*missing_fields, "impedance_basis")
            else:
                normalized_basis = (
                    basis.value if hasattr(basis, "value") else str(basis).strip().lower()
                )
                if normalized_basis not in {"pu", "engineering"}:
                    invalid_values["impedance_basis"] = "must be 'pu' or 'engineering'"

            if parameters.get("impedance_base_mva") is None and parameters.get("rate_mva") is None:
                missing_fields = (*missing_fields, "impedance_base_mva_or_rate_mva")

        if invalid_fields or missing_fields or invalid_values:
            details = {
                "equipment_type": equipment_type,
                "equipment_id": equipment_id,
                "missing_fields": tuple(dict.fromkeys(missing_fields)),
                "invalid_fields": tuple(invalid_fields),
            }
            if invalid_values:
                details["invalid_values"] = dict(invalid_values)
            raise ValidationError(
                code="INVALID_INSERTION_CREATION_PARAMETERS",
                message=f"Invalid engineering parameters for {equipment_type!r} insertion.",
                details=details,
            )

    @staticmethod
    def _creation_command(
        *,
        equipment_type: str,
        equipment_id: str,
        parameters: Mapping[str, Any],
        command: Command,
    ) -> Command:
        common = dict(
            parameters,
            command_id=None,
            correlation_id=command.correlation_id,
            causation_id=command.command_id,
        )
        if equipment_type == "breaker":
            return CreateBreakerCommand(
                breaker_id=equipment_id,
                **common,
            )
        if equipment_type == "disconnector":
            return CreateDisconnectorCommand(
                disconnector_id=equipment_id,
                **common,
            )
        if equipment_type == "transformer":
            return CreateTransformerCommand(
                transformer_id=equipment_id,
                **common,
            )
        if equipment_type == "current_transformer":
            return CreateCurrentTransformerCommand(
                transformer_id=equipment_id,
                **common,
            )
        if equipment_type == "potential_transformer":
            return CreatePTCommand(
                pt_id=equipment_id,
                **common,
            )
        if equipment_type == "cvt":
            return CreateCapacitiveVoltageTransformerCommand(
                transformer_id=equipment_id,
                **common,
            )
        raise ValueError(f"Unsupported insertion-capable equipment type: {equipment_type!r}")


class ElectricalInsertionCommandHandlers:
    """Register the insertion command in the single Application registry."""

    def __init__(self, service: ElectricalInsertionService) -> None:
        if not isinstance(service, ElectricalInsertionService):
            raise TypeError("service must be an ElectricalInsertionService.")
        self._service = service

    def handlers(self) -> dict[str, Any]:
        from ..commands.insertion_commands import (INSERT_EQUIPMENT_INTO_CONNECTION, ATTACH_VOLTAGE_INSTRUMENT_SHUNT)
        return {INSERT_EQUIPMENT_INTO_CONNECTION: self.execute, ATTACH_VOLTAGE_INSTRUMENT_SHUNT: self.attach_voltage_instrument_shunt}

    def execute(self, command: Command, context: Any, transaction: Transaction) -> ApplicationResult:
        return self._service.execute(command, context, transaction)

    def attach_voltage_instrument_shunt(
        self, command: Command, context: Any, transaction: Transaction
    ) -> ApplicationResult[Any]:
        """Delegate the PT/CVT shunt command to the canonical insertion service."""
        return self._service.attach_voltage_instrument_shunt(
            command, context, transaction
        )


__all__ = [
    "ElectricalInsertionService",
    "ElectricalInsertionCommandHandlers",
]
