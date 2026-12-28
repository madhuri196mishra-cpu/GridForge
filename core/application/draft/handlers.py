# ============================================================
# File: core/application/draft/handlers.py
# GridForge V2
# Author: Subhendu Mishra
# ============================================================
"""Application-owned draft authoring and deterministic Draft→Core commit."""

from __future__ import annotations

from typing import Any, Mapping

from core.model import EndpointReference, EquipmentType
from core.network import TopologyEndpointReference
from ..creation import CreationCommitIntent, CreationCommandPreparer, validate_creation_contract_metadata
from ..creation_schema import creation_definition_for
from ..results import ApplicationResult
from ..services.simple_wire_service import SimpleWireConnectionService
from .network import DraftConnection, DraftEndpointReference, DraftEquipment, DraftNetwork
from .connection_preflight import validate_connection_candidate
from .diagnostics import DraftNetworkValidationError, DraftValidationDiagnostic


def _thaw_payload(value: Any) -> Any:
    """Convert immutable Command containers into canonical mutable containers."""
    if isinstance(value, Mapping):
        return {key: _thaw_payload(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw_payload(item) for item in value]
    if isinstance(value, frozenset):
        return {_thaw_payload(item) for item in value}
    return value


def _draft_authoring_graph_signature(data: Mapping[str, Any]) -> tuple[Any, ...]:
    """Compare authored graph state while excluding derived validation and registry metadata."""
    payload = _thaw_payload(data)
    equipment_fields = (
        "draft_id", "equipment_type", "display_name", "terminal_contract",
        "engineering_data", "endpoints", "placement", "presentation", "layer_id",
    )
    connection_fields = (
        "connection_id", "source", "target", "connection_kind", "route", "layer_id",
    )
    equipment = tuple(sorted(
        (
            str(item.get("draft_id", "")),
            {key: item.get(key) for key in equipment_fields},
        )
        for item in payload.get("equipment", ())
        if isinstance(item, Mapping)
    ))
    connections = tuple(sorted(
        (
            str(item.get("connection_id", "")),
            {key: item.get(key) for key in connection_fields},
        )
        for item in payload.get("connections", ())
        if isinstance(item, Mapping)
    ))
    return (
        payload.get("project_id"),
        payload.get("activation_generation"),
        equipment,
        connections,
    )



def _record_draft_undo(draft: DraftNetwork, transaction: Any) -> None:
    """Register exact immutable DraftNetwork objects as the transaction inverse."""
    snapshot = draft.snapshot_state()
    transaction.record_undo(
        lambda snapshot=snapshot, draft=draft: draft.restore_state(snapshot)
    )


class DraftCommandHandlers:
    def __init__(self, draft_provider):
        self._draft_provider = draft_provider

    def _draft(self, command) -> DraftNetwork:
        document_id = command.payload.get("document_id")
        if not isinstance(document_id, str) or not document_id.strip():
            raise ValueError("Draft authoring command requires a captured document_id.")
        draft = self._draft_provider(document_id)
        if draft is None:
            raise RuntimeError("Application DraftNetwork is not active for the requested SLD document.")
        return draft

    def handlers(self):
        return {
            "draft.add_equipment": self.add_equipment,
            "draft.update_equipment": self.update_equipment,
            "draft.remove_equipment": self.remove_equipment,
            "draft.add_connection": self.add_connection,
            "draft.create_connection": self.add_connection,
            "draft.remove_connection": self.remove_connection,
            "draft.update_connection_route": self.update_connection_route,
            "draft.reconnect_connection": self.reconnect_connection,
            "draft.paste_selection": self.paste_selection,
            "draft.replace_connection_with_branch": self.replace_connection_with_branch,
        }

    def add_equipment(self, command, context, transaction):
        draft = self._draft(command)
        equipment = DraftEquipment.from_dict(
            _thaw_payload(command.payload["equipment"])
        )
        _record_draft_undo(draft, transaction)
        draft.add_equipment(equipment)
        return ApplicationResult.success_result(value={"draft_id": equipment.draft_id})

    def update_equipment(self, command, context, transaction):
        draft = self._draft(command)
        snapshot = draft.snapshot_state()
        equipment = draft.update_equipment(
            str(command.payload["draft_id"]),
            **_thaw_payload(command.payload["changes"]),
        )
        transaction.record_undo(
            lambda snapshot=snapshot, equipment=equipment, draft=draft:
                draft.restore_state(
                    snapshot,
                    expected_equipment_replacements={equipment.draft_id: equipment},
                )
        )
        return ApplicationResult.success_result(value={"draft_id": equipment.draft_id})

    def remove_equipment(self, command, context, transaction):
        draft = self._draft(command)
        _record_draft_undo(draft, transaction)
        equipment = draft.remove_equipment(str(command.payload["draft_id"]))
        return ApplicationResult.success_result(value={"draft_id": equipment.draft_id})

    def add_connection(self, command, context, transaction):
        draft = self._draft(command)
        connection = DraftConnection.from_dict(_thaw_payload(command.payload["connection"]))
        # Reject invalid candidates before registering a transaction inverse.
        # A failed preflight must not trigger snapshot restoration that replaces
        # otherwise unchanged draft objects and can stale UI projection references.
        network = getattr(context, "network", None)
        findings = validate_connection_candidate(draft, connection, network=network)
        if findings:
            raise ValueError(findings[0].message)
        _record_draft_undo(draft, transaction)
        draft.add_connection(connection, network=network)
        return ApplicationResult.success_result(value={"connection_id": connection.connection_id})

    def update_connection_route(self, command, context, transaction):
        draft = self._draft(command)
        payload = command.payload
        if str(payload.get("project_id", "")) != draft.project_id:
            raise ValueError("Draft route update project_id does not match the active project.")
        if int(payload.get("activation_generation", -1)) != draft.activation_generation:
            raise ValueError(
                "Draft route update activation_generation does not match the active project."
            )
        connection_id = str(payload["connection_id"])
        # Build and validate the replacement before recording an inverse. A
        # rejected edit must leave both the draft object and command history intact.
        current = next(
            (item for item in draft.connections if item.connection_id == connection_id),
            None,
        )
        if current is None:
            raise KeyError(f"Unknown draft connection: {connection_id}")
        replacement = DraftConnection(
            connection_id=current.connection_id,
            source=current.source,
            target=current.target,
            connection_kind=current.connection_kind,
            route=_thaw_payload(payload["route"]),
            validation_state=dict(current.validation_state),
            layer_id=current.layer_id,
        )
        draft.validate_connection_candidate(
            replacement,
            replacing_connection_id=connection_id,
            network=getattr(context, "network", None),
        )
        _record_draft_undo(draft, transaction)
        updated = draft.update_connection_route(
            connection_id,
            _thaw_payload(payload["route"]),
        )
        return ApplicationResult.success_result(
            value={"connection_id": updated.connection_id}
        )

    def reconnect_connection(self, command, context, transaction):
        """Preflight and replace one endpoint while retaining route/layer/identity."""
        draft = self._draft(command)
        payload = command.payload
        connection_id = str(payload["connection_id"])
        current = next(
            (item for item in draft.connections if item.connection_id == connection_id),
            None,
        )
        if current is None:
            raise KeyError(f"Unknown draft connection: {connection_id}")
        expected_source = DraftEndpointReference.from_value(_thaw_payload(payload["expected_source"]))
        expected_target = DraftEndpointReference.from_value(_thaw_payload(payload["expected_target"]))
        replacement_endpoint = DraftEndpointReference.from_value(_thaw_payload(payload["replacement_endpoint"]))
        if current.source != expected_source or current.target != expected_target:
            raise ValueError(
                f"{connection_id}: reconnect rejected because the selected wire endpoints changed."
            )
        expected_project_id = str(payload.get("project_id", "")).strip()
        expected_generation = payload.get("activation_generation")
        if (
            not expected_project_id
            or expected_project_id != draft.project_id
            or isinstance(expected_generation, bool)
            or not isinstance(expected_generation, int)
            or expected_generation != draft.activation_generation
        ):
            raise RuntimeError(
                "Draft reconnect rejected because the captured project activation generation is stale."
            )
        end = str(payload.get("end", ""))
        if end not in {"source", "target"}:
            raise ValueError("Draft reconnect end must be 'source' or 'target'.")
        old_endpoint = current.source if end == "source" else current.target
        if replacement_endpoint == old_endpoint:
            raise ValueError("Draft reconnect replacement endpoint must differ from the existing endpoint.")
        source = replacement_endpoint if end == "source" else current.source
        target = replacement_endpoint if end == "target" else current.target
        candidate = DraftConnection(
            connection_id=current.connection_id,
            source=source,
            target=target,
            connection_kind=current.connection_kind,
            route=dict(current.route),
            validation_state={},
            layer_id=current.layer_id,
        )
        network = getattr(context, "network", None)
        if network is None and any(
            endpoint.scope == "core"
            for endpoint in (current.source, current.target, replacement_endpoint)
        ):
            raise RuntimeError(
                "Draft reconnect requires the active Core Network to validate Core endpoint membership."
            )
        draft.validate_connection_candidate(
            candidate,
            replacing_connection_id=connection_id,
            network=network,
            allow_endpoint_replacement=True,
        )
        # Replacement is atomic. Register the inverse with the exact new
        # immutable object as the only permitted occupant of this identity;
        # rollback must still reject unrelated concurrent identity changes.
        snapshot = draft.snapshot_state()
        updated = draft.replace_connection(candidate, network=network)
        transaction.record_undo(
            lambda snapshot=snapshot, updated=updated, draft=draft:
                draft.restore_state(
                    snapshot,
                    expected_replacements={updated.connection_id: updated},
                )
        )
        return ApplicationResult.success_result(
            value={"connection_id": updated.connection_id},
            message=f"Draft wire {connection_id} reconnected at its {end} end.",
            metadata={
                "connection_id": connection_id,
                "reconnected_end": end,
                "route_preserved": True,
                "layer_id": updated.layer_id,
            },
        )

    def remove_connection(self, command, context, transaction):
        draft = self._draft(command)
        _record_draft_undo(draft, transaction)
        connection = draft.remove_connection(str(command.payload["connection_id"]))
        return ApplicationResult.success_result(value={"connection_id": connection.connection_id})

    def replace_connection_with_branch(self, command, context, transaction):
        """Replace a Simple Wire with one modeled Line/Cable and two leads atomically."""
        draft = self._draft(command)
        payload = _thaw_payload(command.payload)
        expected_snapshot_id = payload.get("expected_snapshot_id")
        expected_revision = payload.get("expected_revision")
        expected_draft_snapshot = payload.get("expected_draft_snapshot")
        if (
            not isinstance(expected_snapshot_id, str)
            or not expected_snapshot_id.strip()
            or isinstance(expected_revision, bool)
            or not isinstance(expected_revision, int)
            or expected_revision < 0
            or not isinstance(expected_draft_snapshot, Mapping)
            or expected_snapshot_id != draft.snapshot_id
            or draft.revision < expected_revision
        ):
            raise ValueError(
                "Branch replacement has an invalid or stale snapshot fence: "
                f"expected {expected_snapshot_id!r}@{expected_revision!r}, current "
                f"{draft.snapshot_id!r}@{draft.revision!r}."
            )
        if _draft_authoring_graph_signature(expected_draft_snapshot) != (
            _draft_authoring_graph_signature(draft.to_dict())
        ):
            raise ValueError(
                "Branch replacement is stale: the active authoring graph differs "
                "from the captured DraftNetwork snapshot; refresh the selected wire and retry."
            )
        # A monotonic revision increase is accepted only when the complete
        # authored graph has been restored exactly (the command-history redo
        # case). Any real equipment, endpoint, route or topology edit is rejected.

        connection_id = str(payload["connection_id"])
        original = next(
            (item for item in draft.connections if item.connection_id == connection_id),
            None,
        )
        if original is None:
            raise KeyError(f"Unknown draft connection: {connection_id}")
        if original.connection_kind != "simple_wire":
            raise ValueError("Only a Simple Wire can be replaced by a Line or Cable branch.")

        equipment = DraftEquipment.from_dict(payload["equipment"])
        equipment_type = equipment.equipment_type.strip().lower()
        if equipment_type not in {"line", "cable"}:
            raise ValueError("Branch replacement supports only modeled Line or Cable equipment.")
        parameter_errors = creation_definition_for(equipment_type).validate_values(
            equipment.engineering_data
        )
        if parameter_errors:
            raise ValueError(
                f"{equipment_type.title()} engineering configuration is incomplete: "
                + "; ".join(parameter_errors)
            )
        if not {"FROM", "TO"}.issubset(set(equipment.terminal_contract)):
            raise ValueError(
                f"{equipment_type}: canonical terminal contract must include FROM and TO."
            )
        if equipment.endpoint_mapping.get("FROM") != "endpoint_from" or equipment.endpoint_mapping.get("TO") != "endpoint_to":
            raise ValueError(
                f"{equipment_type}: canonical FROM/TO endpoint mappings are required."
            )
        if not {"FROM", "TO"}.issubset(set(equipment.required_connection_terminals)):
            raise ValueError(
                f"{equipment_type}: both branch terminals must require one connection."
            )

        branch_metadata = equipment.presentation.get("branch_replacement")
        if not isinstance(branch_metadata, Mapping):
            raise ValueError("Branch equipment must retain the replaced wire presentation snapshot.")
        if (
            branch_metadata.get("connection_id") != original.connection_id
            or _thaw_payload(branch_metadata.get("route", {})) != _thaw_payload(original.route)
            or branch_metadata.get("layer_id") != original.layer_id
        ):
            raise ValueError(
                "Branch presentation metadata does not match the selected wire's route and layer."
            )

        raw_connections = payload.get("connections", ())
        if not isinstance(raw_connections, (tuple, list)) or len(raw_connections) != 2:
            raise ValueError("Branch replacement requires exactly two terminal connections.")
        leads = tuple(DraftConnection.from_dict(item) for item in raw_connections)
        from_ref = DraftEndpointReference.terminal(
            draft_id=equipment.draft_id,
            equipment_type=equipment_type,
            terminal_role="FROM",
        )
        to_ref = DraftEndpointReference.terminal(
            draft_id=equipment.draft_id,
            equipment_type=equipment_type,
            terminal_role="TO",
        )
        expected_pairs = ((original.source, from_ref), (to_ref, original.target))
        actual_pairs = tuple((item.source, item.target) for item in leads)
        if actual_pairs != expected_pairs:
            raise ValueError(
                "Branch leads must preserve source→FROM and TO→target endpoint direction exactly."
            )
        if any(item.connection_kind != "simple_wire" for item in leads):
            raise ValueError("Line/Cable branch leads must be Simple Wire connections.")
        if any(item.layer_id != original.layer_id for item in leads):
            raise ValueError("Both replacement leads must retain the original SLD presentation layer.")
        if len({item.connection_id for item in leads}) != 2 or any(
            item.connection_id == original.connection_id for item in leads
        ):
            raise ValueError("Replacement leads require two new, distinct connection identities.")

        # Build and validate the complete candidate graph before mutating the live
        # DraftNetwork. A failed second lead or terminal contract leaves the wire intact.
        candidate = DraftNetwork.from_dict(
            draft.to_dict(),
            project_id=draft.project_id,
            activation_generation=draft.activation_generation,
            revision=draft.revision,
            snapshot_id=draft.snapshot_id,
        )
        candidate.remove_connection(connection_id)
        candidate.add_equipment(equipment)
        network = getattr(context, "network", None)
        for lead in leads:
            candidate.add_connection(lead, network=network)
        errors = candidate.validate(network=network)
        if errors:
            raise ValueError("Branch replacement candidate is invalid: " + "; ".join(errors))
        required_errors = candidate.validate_required_connections()
        branch_errors = tuple(
            error for error in required_errors
            if error.startswith(equipment.draft_id + ":")
        )
        if branch_errors:
            raise ValueError("Branch replacement terminal validation failed: " + "; ".join(branch_errors))

        # One immutable snapshot is the only rollback/undo boundary for all three
        # topology edits. The live graph is changed only after full candidate validation.
        snapshot = draft.snapshot_state()

        def undo_branch_replacement(
            snapshot=snapshot,
            draft=draft,
            equipment=equipment,
            leads=leads,
        ):
            # Remove only the immutable objects introduced by this operation.
            # restore_state intentionally refuses to discard untracked additions.
            for lead in reversed(leads):
                current = next(
                    (item for item in draft.connections if item.connection_id == lead.connection_id),
                    None,
                )
                if current is not None:
                    if current != lead:
                        raise ValueError(
                            f"Cannot undo branch replacement: lead {lead.connection_id!r} changed."
                        )
                    draft.remove_connection(lead.connection_id)
            current_equipment = next(
                (item for item in draft.equipment if item.draft_id == equipment.draft_id),
                None,
            )
            if current_equipment is not None:
                if current_equipment != equipment:
                    raise ValueError(
                        f"Cannot undo branch replacement: equipment {equipment.draft_id!r} changed."
                    )
                draft.remove_equipment(equipment.draft_id)
            draft.restore_state(snapshot)

        transaction.record_undo(undo_branch_replacement)
        draft.remove_connection(connection_id)
        draft.add_equipment(equipment)
        for lead in leads:
            draft.add_connection(lead, network=network)
        return ApplicationResult.success_result(
            value={
                "replaced_connection_id": connection_id,
                "equipment_id": equipment.draft_id,
                "equipment_type": equipment_type,
                "connection_ids": tuple(item.connection_id for item in leads),
            },
            metadata={
                "replaced_connection_id": connection_id,
                "equipment_id": equipment.draft_id,
                "equipment_type": equipment_type,
                "connection_ids": tuple(item.connection_id for item in leads),
            },
        )

    def paste_selection(self, command, context, transaction):
        """Preflight and add a complete clipboard graph under one transaction."""
        draft = self._draft(command)
        payload = _thaw_payload(command.payload)
        equipment = tuple(
            DraftEquipment.from_dict(item)
            for item in payload.get("equipment", ())
        )
        connections = tuple(
            DraftConnection.from_dict(item)
            for item in payload.get("connections", ())
        )
        if not equipment:
            raise ValueError("A draft clipboard paste requires at least one equipment item.")
        equipment_ids = tuple(item.draft_id for item in equipment)
        connection_ids = tuple(item.connection_id for item in connections)
        if len(set(equipment_ids)) != len(equipment_ids):
            raise ValueError("Clipboard paste contains duplicate draft equipment identities.")
        if len(set(connection_ids)) != len(connection_ids):
            raise ValueError("Clipboard paste contains duplicate draft connection identities.")
        if set(equipment_ids) & {item.draft_id for item in draft.equipment}:
            raise ValueError("Clipboard paste collides with existing DraftNetwork equipment.")
        if set(connection_ids) & {item.connection_id for item in draft.connections}:
            raise ValueError("Clipboard paste collides with existing DraftNetwork connections.")

        # Validate the complete candidate graph before touching the live DraftNetwork.
        candidate = DraftNetwork.from_dict(
            draft.to_dict(),
            project_id=draft.project_id,
            activation_generation=draft.activation_generation,
        )
        for item in equipment:
            candidate.add_equipment(item)
        network = getattr(context, "network", None)
        for connection in connections:
            candidate.add_connection(connection, network=network)

        # One inverse snapshot makes the complete group atomic for rollback/undo.
        _record_draft_undo(draft, transaction)
        for item in equipment:
            draft.add_equipment(item)
        for connection in connections:
            draft.add_connection(connection, network=network)
        return ApplicationResult.success_result(
            value={"draft_ids": equipment_ids, "connection_ids": connection_ids},
            metadata={"draft_ids": equipment_ids, "connection_ids": connection_ids},
        )


class DraftConnectivityResolver:
    def _to_core_endpoint(self, endpoint, core_id_map):
        """Translate one canonical DraftEndpointReference to Core identity."""
        if endpoint.scope == "draft":
            try:
                core_id = core_id_map[endpoint.object_id]
            except KeyError as exc:
                raise ValueError(
                    f"Draft endpoint references unknown draft equipment {endpoint.object_id!r}."
                ) from exc
        else:
            core_id = endpoint.object_id

        if endpoint.is_junction:
            return TopologyEndpointReference.from_junction(core_id)

        if endpoint.is_bus:
            return EndpointReference.bus(
                core_id,
                endpoint.attachment_id or "",
            )

        try:
            equipment_type = EquipmentType(endpoint.equipment_type or "")
        except ValueError as exc:
            raise ValueError(
                f"Unsupported draft endpoint equipment type: {endpoint.equipment_type!r}"
            ) from exc
        return EndpointReference.terminal(
            equipment_type=equipment_type,
            equipment_id=core_id,
            terminal_role=endpoint.terminal_role or "",
        )

    _to_core_connection_endpoint = _to_core_endpoint


class CommitNetworkHandler:
    def __init__(self, draft_provider, command_executor, creation_contract_provider=None):
        if not callable(command_executor):
            raise TypeError("command_executor must be callable.")
        if creation_contract_provider is not None and not callable(creation_contract_provider):
            raise TypeError("creation_contract_provider must be callable or None.")
        self._draft_provider = draft_provider
        self._command_executor = command_executor
        self._creation_contract_provider = creation_contract_provider
        self._resolver = DraftConnectivityResolver()

    @staticmethod
    def _core_id_for(item) -> str:
        """Derive the deterministic Application-owned Core identity for a draft."""
        equipment_type = str(item.equipment_type).strip().lower()
        draft_id = str(item.draft_id).strip()
        if not equipment_type or not draft_id:
            raise ValueError("Draft equipment requires non-empty type and draft identity.")
        return f"{equipment_type}-{draft_id}"

    @staticmethod
    def _order_prepared_equipment_commands(prepared_commands):
        """Order Core creation by draft endpoint-owner dependencies.

        Creation commands may reference another draft asset's deterministic Core
        identity (for example, a Line/Cable endpoint referencing a draft Bus).
        All commands are prepared before mutation, then executed only after their
        draft-owned endpoint objects have been created. Independent commands retain
        deterministic draft-ID ordering. Cyclic dependencies fail before mutation.
        """
        pending = {
            draft_id: set(dependencies)
            for draft_id, (_command, dependencies) in prepared_commands.items()
        }
        ordered = []
        while pending:
            pending_ids = set(pending)
            ready = sorted(
                draft_id
                for draft_id, dependencies in pending.items()
                if not (dependencies & pending_ids)
            )
            if not ready:
                cycle_ids = ", ".join(sorted(pending))
                raise ValueError(
                    "Draft equipment creation dependencies contain a cycle among: "
                    f"{cycle_ids}."
                )
            for draft_id in ready:
                ordered.append(prepared_commands[draft_id][0])
                pending.pop(draft_id)
        return tuple(ordered)

    @staticmethod
    def _terminal_for_equipment(item, endpoint, semantic_name):
        return (
            endpoint.is_terminal
            and endpoint.scope == "draft"
            and endpoint.object_id == item.draft_id
            and endpoint.equipment_type == str(item.equipment_type).strip().lower()
            and endpoint.terminal_role == semantic_name
        )

    def _resolve_equipment_endpoints(self, item, core_ids, connections):
        """Resolve only endpoint fields represented by actual draft connections.

        Placement and property editing must remain possible before wiring. A creation
        endpoint mapping describes how a connected terminal is passed to a Core create
        command; it does not, by itself, make that terminal mandatory or connected.
        DraftConnection is the sole topology authority. Required connection
        cardinality must be defined by explicit equipment-specific commit rules;
        it must not be inferred from endpoint mappings.
        """
        resolved = {}
        for semantic_name in sorted(item.endpoint_mapping):
            if semantic_name not in item.terminal_contract:
                raise ValueError(
                    f"{item.draft_id}: mapped endpoint {semantic_name!r} does not identify "
                    "a canonical equipment terminal."
                )

            terminal_connections = []
            for connection in connections:
                if self._terminal_for_equipment(item, connection.source, semantic_name):
                    terminal_connections.append((connection, connection.target))
                if self._terminal_for_equipment(item, connection.target, semantic_name):
                    terminal_connections.append((connection, connection.source))

            if len(terminal_connections) > 1:
                raise ValueError(
                    f"{item.draft_id}: terminal {semantic_name!r} has multiple "
                    f"DraftConnections ({len(terminal_connections)}); resolve the "
                    "connection conflict before commit."
                )

            # An unwired terminal is allowed here. Do not promote
            # DraftEquipment.endpoints into a parallel topology source; the draft
            # connection graph is authoritative and a missing endpoint remains absent.
            if not terminal_connections:
                continue

            _, graph_endpoint = terminal_connections[0]
            resolved[semantic_name] = self._resolver._to_core_endpoint(
                graph_endpoint, core_ids
            )
        return resolved

    @staticmethod
    def _validation_diagnostic(
        snapshot,
        document_id: str | None,
        code: str,
        message: str,
        **target: Any,
    ) -> DraftValidationDiagnostic:
        return DraftValidationDiagnostic(
            code=code,
            message=message,
            document_id=document_id,
            project_id=snapshot.project_id,
            activation_generation=snapshot.activation_generation,
            draft_revision=snapshot.revision,
            snapshot_id=snapshot.snapshot_id,
            **target,
        )

    @classmethod

    def _validate_connection_terminal_compatibility(
        cls,
        snapshot,
        canonical_contracts,
        registry,
        document_id: str | None,
    ) -> tuple[DraftValidationDiagnostic, ...]:
        """Return identity-bearing diagnostics for non-connectable Simple Wire terminals."""
        draft_by_id = {item.draft_id: item for item in snapshot.equipment}
        diagnostics: list[DraftValidationDiagnostic] = []
        for connection in snapshot.connections:
            if connection.connection_kind != "simple_wire":
                diagnostics.append(cls._validation_diagnostic(
                    snapshot,
                    document_id,
                    "connection.kind_unsupported",
                    f"{connection.connection_id}: unsupported connection kind {connection.connection_kind!r}.",
                    connection_id=connection.connection_id,
                    target_kind="connection",
                    corrective_action="Use the supported Simple Wire connection workflow.",
                ))
                continue
            for side, endpoint in (("source", connection.source), ("target", connection.target)):
                if not endpoint.is_terminal:
                    continue
                item = None
                if endpoint.scope == "draft":
                    item = draft_by_id.get(endpoint.object_id)
                    if item is None:
                        diagnostics.append(cls._validation_diagnostic(
                            snapshot,
                            document_id,
                            "connection.endpoint_draft_equipment_missing",
                            f"{connection.connection_id}: terminal endpoint references unknown draft equipment {endpoint.object_id!r}.",
                            connection_id=connection.connection_id,
                            equipment_id=endpoint.object_id,
                            endpoint_side=side,
                            endpoint_scope="draft",
                            endpoint_kind="terminal",
                            terminal_role=endpoint.terminal_role,
                            target_kind="connection",
                            corrective_action="Reconnect the wire to an existing draft equipment terminal.",
                        ))
                        continue
                    if str(item.equipment_type).strip().lower() != endpoint.equipment_type:
                        diagnostics.append(cls._validation_diagnostic(
                            snapshot,
                            document_id,
                            "connection.endpoint_equipment_type_mismatch",
                            f"{connection.connection_id}: endpoint equipment type does not match its canonical draft equipment.",
                            connection_id=connection.connection_id,
                            equipment_id=item.draft_id,
                            endpoint_side=side,
                            endpoint_scope="draft",
                            endpoint_kind="terminal",
                            terminal_role=endpoint.terminal_role,
                            target_kind="connection",
                            corrective_action="Reconnect the wire to the canonical terminal for this equipment.",
                        ))
                        continue
                    contract = canonical_contracts.get(item.draft_id)
                else:
                    try:
                        contract = registry.resolve(endpoint.equipment_type or "")
                    except (KeyError, TypeError, ValueError) as exc:
                        diagnostics.append(cls._validation_diagnostic(
                            snapshot,
                            document_id,
                            "connection.core_terminal_contract_unavailable",
                            f"{connection.connection_id}: cannot resolve the trusted terminal contract for {endpoint.equipment_type!r}: {exc}",
                            connection_id=connection.connection_id,
                            equipment_id=endpoint.object_id,
                            endpoint_side=side,
                            endpoint_scope="core",
                            endpoint_kind="terminal",
                            terminal_role=endpoint.terminal_role,
                            target_kind="connection",
                            corrective_action="Refresh the Core equipment reference and reconnect the wire to a valid terminal.",
                        ))
                        continue

                if contract is None:
                    diagnostics.append(cls._validation_diagnostic(
                        snapshot,
                        document_id,
                        "connection.terminal_contract_unavailable",
                        f"{connection.connection_id}: no canonical creation contract is available for terminal {endpoint.equipment_type}.{endpoint.terminal_role}.",
                        connection_id=connection.connection_id,
                        equipment_id=endpoint.object_id,
                        endpoint_side=side,
                        endpoint_scope=endpoint.scope,
                        endpoint_kind="terminal",
                        terminal_role=endpoint.terminal_role,
                        target_kind="connection",
                        corrective_action="Refresh the equipment contract and reconnect this wire.",
                    ))
                    continue
                canonical_equipment_type = contract.get("equipment_type")
                if (
                    not isinstance(canonical_equipment_type, str)
                    or canonical_equipment_type.strip().lower() != endpoint.equipment_type
                ):
                    diagnostics.append(cls._validation_diagnostic(
                        snapshot,
                        document_id,
                        "connection.terminal_contract_equipment_type_mismatch",
                        f"{connection.connection_id}: trusted terminal contract identity does not match {endpoint.equipment_type!r}.",
                        connection_id=connection.connection_id,
                        equipment_id=endpoint.object_id,
                        endpoint_side=side,
                        endpoint_scope=endpoint.scope,
                        endpoint_kind="terminal",
                        terminal_role=endpoint.terminal_role,
                        target_kind="connection",
                        corrective_action="Refresh the canonical equipment contract and reconnect this wire.",
                    ))
                    continue

                terminal_contract = contract.get("terminal_contract")
                if (
                    not isinstance(terminal_contract, (tuple, list))
                    or endpoint.terminal_role not in terminal_contract
                ):
                    diagnostics.append(cls._validation_diagnostic(
                        snapshot,
                        document_id,
                        "connection.terminal_not_in_contract",
                        f"{connection.connection_id}: terminal {endpoint.equipment_type}.{endpoint.terminal_role} is absent from the canonical terminal inventory.",
                        connection_id=connection.connection_id,
                        equipment_id=endpoint.object_id,
                        endpoint_side=side,
                        endpoint_scope=endpoint.scope,
                        endpoint_kind="terminal",
                        terminal_role=endpoint.terminal_role,
                        target_kind="connection",
                        corrective_action="Choose a terminal exposed by the canonical equipment contract.",
                    ))
                    continue

                requirements = contract.get("terminal_requirements", ())
                if not isinstance(requirements, (tuple, list)) or any(
                    not isinstance(record, Mapping) for record in requirements
                ):
                    diagnostics.append(cls._validation_diagnostic(
                        snapshot,
                        document_id,
                        "connection.terminal_requirements_invalid",
                        f"{connection.connection_id}: trusted terminal requirements for {endpoint.equipment_type!r} are malformed.",
                        connection_id=connection.connection_id,
                        equipment_id=endpoint.object_id,
                        endpoint_side=side,
                        endpoint_scope=endpoint.scope,
                        endpoint_kind="terminal",
                        terminal_role=endpoint.terminal_role,
                        target_kind="connection",
                        corrective_action="Refresh the canonical equipment contract before reconnecting this wire.",
                    ))
                    continue
                requirement_names = tuple(
                    record.get("terminal_name") for record in requirements
                )
                if (
                    any(not isinstance(name, str) or not name.strip() for name in requirement_names)
                    or len(set(requirement_names)) != len(requirement_names)
                ):
                    diagnostics.append(cls._validation_diagnostic(
                        snapshot,
                        document_id,
                        "connection.terminal_requirements_invalid",
                        f"{connection.connection_id}: trusted terminal requirements for {endpoint.equipment_type!r} contain blank or duplicate terminal identities.",
                        connection_id=connection.connection_id,
                        equipment_id=endpoint.object_id,
                        endpoint_side=side,
                        endpoint_scope=endpoint.scope,
                        endpoint_kind="terminal",
                        terminal_role=endpoint.terminal_role,
                        target_kind="connection",
                        corrective_action="Refresh the canonical equipment contract before reconnecting this wire.",
                    ))
                    continue
                matching_requirements = tuple(
                    record for record in requirements
                    if record.get("terminal_name") == endpoint.terminal_role
                )
                if len(matching_requirements) != 1:
                    diagnostics.append(cls._validation_diagnostic(
                        snapshot,
                        document_id,
                        "connection.terminal_not_in_contract",
                        f"{connection.connection_id}: terminal {endpoint.equipment_type}.{endpoint.terminal_role} is not present in the trusted canonical creation contract.",
                        connection_id=connection.connection_id,
                        equipment_id=endpoint.object_id,
                        endpoint_side=side,
                        endpoint_scope=endpoint.scope,
                        endpoint_kind="terminal",
                        terminal_role=endpoint.terminal_role,
                        target_kind="connection",
                        corrective_action="Choose a terminal exposed by the canonical equipment contract.",
                    ))
                    continue
                requirement = matching_requirements[0]
                allowed_connection_types = requirement.get("allowed_connection_types", ())
                if (
                    not isinstance(allowed_connection_types, (tuple, list))
                    or any(
                        not isinstance(value, str) or not value.strip()
                        for value in allowed_connection_types
                    )
                ):
                    diagnostics.append(cls._validation_diagnostic(
                        snapshot,
                        document_id,
                        "connection.terminal_connection_types_invalid",
                        f"{connection.connection_id}: trusted connection-type permissions for {endpoint.equipment_type}.{endpoint.terminal_role} are malformed.",
                        connection_id=connection.connection_id,
                        equipment_id=endpoint.object_id,
                        endpoint_side=side,
                        endpoint_scope=endpoint.scope,
                        endpoint_kind="terminal",
                        terminal_role=endpoint.terminal_role,
                        target_kind="terminal",
                        corrective_action="Refresh the canonical equipment contract before reconnecting this wire.",
                    ))
                    continue
                allowed = set(allowed_connection_types)
                if not ({"electrical", "simple_wire"} & allowed):
                    diagnostics.append(cls._validation_diagnostic(
                        snapshot,
                        document_id,
                        "connection.terminal_incompatible",
                        f"{connection.connection_id}: terminal {endpoint.equipment_type}.{endpoint.terminal_role} does not permit ordinary electrical Simple Wire connections; use the dedicated measurement/acquisition workflow where applicable.",
                        connection_id=connection.connection_id,
                        equipment_id=endpoint.object_id,
                        endpoint_side=side,
                        endpoint_scope=endpoint.scope,
                        endpoint_kind="terminal",
                        terminal_role=endpoint.terminal_role,
                        target_kind="terminal",
                        corrective_action="Use the dedicated measurement/acquisition wiring workflow for this terminal.",
                    ))
        return tuple(diagnostics)

    def __call__(self, command, context, transaction):
        payload = command.payload
        document_id = payload.get("document_id")
        if not isinstance(document_id, str) or not document_id.strip():
            raise DraftNetworkValidationError((DraftValidationDiagnostic(
                code="draft.document_identity_missing",
                message="CommitNetworkCommand requires a captured document_id.",
                project_id=str(payload.get("project_id") or "") or None,
                corrective_action="Activate the intended SLD document and retry the commit.",
            ),))
        active_draft = self._draft_provider(document_id)
        if active_draft is None:
            raise DraftNetworkValidationError((DraftValidationDiagnostic(
                code="draft.not_active",
                message="Application DraftNetwork is not active for the captured SLD document.",
                document_id=document_id,
                corrective_action="Refresh the SLD document and recreate or restore the draft.",
            ),))

        project_id = str(payload.get("project_id") or "")
        try:
            activation_generation = int(payload.get("activation_generation"))
        except (TypeError, ValueError):
            raise DraftNetworkValidationError((DraftValidationDiagnostic(
                code="draft.activation_generation_missing",
                message="CommitNetworkCommand requires a captured project activation generation.",
                document_id=document_id,
                project_id=project_id or active_draft.project_id,
                activation_generation=active_draft.activation_generation,
                draft_revision=active_draft.revision,
                snapshot_id=active_draft.snapshot_id,
                corrective_action="Refresh the project scope and retry the commit.",
            ),))
        if project_id != active_draft.project_id:
            raise DraftNetworkValidationError((DraftValidationDiagnostic(
                code="draft.project_scope_mismatch",
                message="CommitNetworkCommand project_id does not match the active project.",
                document_id=document_id,
                project_id=active_draft.project_id,
                activation_generation=active_draft.activation_generation,
                draft_revision=active_draft.revision,
                snapshot_id=active_draft.snapshot_id,
                corrective_action="Reopen the intended project and refresh the draft.",
            ),))
        if activation_generation != active_draft.activation_generation:
            raise DraftNetworkValidationError((DraftValidationDiagnostic(
                code="draft.activation_generation_mismatch",
                message="CommitNetworkCommand activation_generation does not match the active project.",
                document_id=document_id,
                project_id=active_draft.project_id,
                activation_generation=active_draft.activation_generation,
                draft_revision=active_draft.revision,
                snapshot_id=active_draft.snapshot_id,
                corrective_action="Refresh the active project and recreate the stale draft command.",
            ),))

        try:
            draft_payload = _thaw_payload(payload["draft_network"])
            snapshot = DraftNetwork.from_dict(
                draft_payload,
                project_id=project_id,
                activation_generation=activation_generation,
                revision=active_draft.revision,
                snapshot_id=active_draft.snapshot_id,
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise DraftNetworkValidationError((DraftValidationDiagnostic(
                code="draft.payload_invalid",
                message=f"CommitNetworkCommand draft payload is invalid: {exc}",
                document_id=document_id,
                project_id=active_draft.project_id,
                activation_generation=active_draft.activation_generation,
                draft_revision=active_draft.revision,
                snapshot_id=active_draft.snapshot_id,
                corrective_action="Refresh the draft snapshot before committing.",
            ),)) from exc
        if snapshot.to_dict() != draft_payload:
            raise DraftNetworkValidationError((self._validation_diagnostic(
                snapshot,
                document_id,
                "draft.payload_not_canonical",
                "CommitNetworkCommand draft_network payload is not canonical.",
                corrective_action="Refresh the draft snapshot and retry the commit.",
            ),))
        # Refuse a captured payload that no longer represents the active
        # document's authoring state before any Core mutation or draft clearing.
        # The immutable command boundary recursively freezes containers; thaw
        # the Application-owned snapshot through the same normalization so
        # tuple/list representation cannot create a false stale-snapshot result.
        active_payload = _thaw_payload(active_draft.to_dict())
        if snapshot.to_dict() != active_payload:
            raise DraftNetworkValidationError((self._validation_diagnostic(
                snapshot,
                document_id,
                "draft.snapshot_stale",
                "CommitNetworkCommand draft_network does not match the current active DraftNetwork snapshot.",
                corrective_action="Refresh the Properties Inspector diagnostics and commit the current draft revision.",
            ),))
        if not snapshot.equipment and not snapshot.connections:
            raise DraftNetworkValidationError((self._validation_diagnostic(
                snapshot,
                document_id,
                "draft.empty",
                "DraftNetwork commit is empty; add equipment or connections before committing.",
                corrective_action="Place equipment or create a connection before committing the network.",
            ),))

        registry = (
            self._creation_contract_provider()
            if self._creation_contract_provider is not None else None
        )
        if registry is None:
            raise DraftNetworkValidationError((self._validation_diagnostic(
                snapshot,
                document_id,
                "equipment.creation_contract_registry_missing",
                "Canonical creation contracts are not configured in the Application composition path.",
                corrective_action="Restore the canonical equipment creation-contract registry before committing.",
            ),))

        canonical_contracts = {}
        contract_diagnostics: list[DraftValidationDiagnostic] = []
        for item in snapshot.equipment:
            try:
                canonical_contract = registry.resolve(item.equipment_type)
                validate_creation_contract_metadata(
                    equipment_type=item.equipment_type,
                    command_type=item.command_type,
                    id_field=item.id_field,
                    parameter_mapping=item.parameter_mapping,
                    endpoint_mapping=item.endpoint_mapping,
                    terminal_contract=item.terminal_contract,
                    required_connection_terminals=item.required_connection_terminals,
                    parameter_contract=item.parameter_contract,
                    conditional_requirements=item.conditional_requirements,
                    canonical_contract=canonical_contract,
                    command_field_dispositions=item.command_field_dispositions,
                )
            except (KeyError, TypeError, ValueError) as exc:
                contract_diagnostics.append(self._validation_diagnostic(
                    snapshot,
                    document_id,
                    "equipment.creation_contract_invalid",
                    f"{item.draft_id}: canonical creation contract validation failed: {exc}",
                    equipment_id=item.draft_id,
                    target_kind="equipment",
                    corrective_action="Correct the equipment configuration or restore its canonical creation contract.",
                ))
                continue
            canonical_contracts[item.draft_id] = canonical_contract
        if contract_diagnostics:
            raise DraftNetworkValidationError(contract_diagnostics)

        network = getattr(context, "network", None)
        if network is None:
            raise DraftNetworkValidationError((self._validation_diagnostic(
                snapshot,
                document_id,
                "core.network_unavailable",
                "CommitNetworkHandler requires the canonical Core Network.",
                corrective_action="Restore the active Core Network before committing the draft.",
            ),))

        diagnostics = list(
            snapshot.validation_diagnostics(network, document_id=document_id)
        )
        diagnostics.extend(
            snapshot.required_connection_diagnostics(document_id=document_id)
        )
        diagnostics.extend(
            self._validate_connection_terminal_compatibility(
                snapshot, canonical_contracts, registry, document_id
            )
        )
        if diagnostics:
            raise DraftNetworkValidationError(diagnostics)

        # Allocate deterministic identities and detect every global Core
        # collision before the first Core mutation is permitted.
        core_ids: dict[str, str] = {}
        identity_diagnostics: list[DraftValidationDiagnostic] = []
        for item in sorted(
            snapshot.equipment,
            key=lambda value: (0 if value.equipment_type == "bus" else 1, value.draft_id),
        ):
            try:
                core_ids[item.draft_id] = self._core_id_for(item)
            except (TypeError, ValueError) as exc:
                identity_diagnostics.append(self._validation_diagnostic(
                    snapshot,
                    document_id,
                    "equipment.core_identity_invalid",
                    f"{item.draft_id}: cannot derive a canonical Core identity: {exc}",
                    equipment_id=item.draft_id,
                    target_kind="equipment",
                    corrective_action="Correct the draft equipment identity before committing.",
                ))
        reverse_core_ids: dict[str, str] = {}
        for draft_id, core_id in core_ids.items():
            previous = reverse_core_ids.get(core_id)
            if previous is not None:
                identity_diagnostics.append(self._validation_diagnostic(
                    snapshot,
                    document_id,
                    "equipment.core_identity_duplicate",
                    f"Draft equipment {draft_id!r} and {previous!r} map to duplicate Core identity {core_id!r}.",
                    equipment_id=draft_id,
                    target_kind="equipment",
                    corrective_action="Resolve the duplicate draft equipment identity before committing.",
                ))
            else:
                reverse_core_ids[core_id] = draft_id
            try:
                existing_equipment = network.get_by_identity(core_id)
            except KeyError:
                continue
            except Exception as exc:
                identity_diagnostics.append(self._validation_diagnostic(
                    snapshot,
                    document_id,
                    "equipment.core_identity_lookup_failed",
                    f"Cannot verify Core identity availability for draft equipment {draft_id!r} ({core_id!r}): {exc}",
                    equipment_id=draft_id,
                    target_kind="equipment",
                    corrective_action="Restore the Core Network identity lookup and retry the SLD commit.",
                ))
                continue
            if existing_equipment is None:
                identity_diagnostics.append(self._validation_diagnostic(
                    snapshot,
                    document_id,
                    "equipment.core_identity_lookup_invalid",
                    f"Core Network returned no identity result for {core_id!r} without reporting that the identity is absent.",
                    equipment_id=draft_id,
                    target_kind="equipment",
                    corrective_action="Restore the Core Network identity lookup contract and retry the SLD commit.",
                ))
                continue
            identity_diagnostics.append(self._validation_diagnostic(
                snapshot,
                document_id,
                "equipment.core_identity_collision",
                f"Core identity collision: draft equipment {draft_id!r} maps to existing Core identity {core_id!r}.",
                equipment_id=draft_id,
                target_kind="equipment",
                corrective_action="Resolve the existing Core identity or assign a distinct draft equipment identity.",
            ))
        if identity_diagnostics:
            raise DraftNetworkValidationError(identity_diagnostics)

        # Prepare every Core equipment command before the first transaction
        # mutation. A preparation failure is tied to the exact draft object.
        preparer = CreationCommandPreparer()
        prepared_commands: dict[str, tuple[Any, set[str]]] = {}
        created_elements = []
        preparation_diagnostics: list[DraftValidationDiagnostic] = []
        for item in sorted(
            snapshot.equipment,
            key=lambda value: (0 if value.equipment_type == "bus" else 1, value.draft_id),
        ):
            try:
                values = dict(item.engineering_data)
                if "name" not in values:
                    for parameter_id, command_field in item.parameter_mapping.items():
                        if command_field == "name":
                            values[parameter_id] = item.display_name
                            break
                canonical_contract = canonical_contracts[item.draft_id]
                endpoints = self._resolve_equipment_endpoints(
                    item, core_ids, snapshot.connections
                )
                intent = CreationCommitIntent(
                    command_type=canonical_contract["command_type"],
                    id_field=canonical_contract["id_field"],
                    object_id=core_ids[item.draft_id],
                    parameter_mapping=canonical_contract["parameter_mapping"],
                    endpoint_mapping=canonical_contract["endpoint_mapping"],
                    values=values,
                    endpoints=endpoints,
                    position=item.placement,
                    parameter_contract=canonical_contract["parameter_contract"],
                    conditional_requirements=canonical_contract["conditional_requirements"],
                    equipment_type=canonical_contract["equipment_type"],
                    command_field_dispositions=canonical_contract.get("command_field_dispositions", {}),
                )
                prepared = preparer.prepare(intent, canonical_contract=canonical_contract)
            except (KeyError, TypeError, ValueError) as exc:
                preparation_diagnostics.append(self._validation_diagnostic(
                    snapshot,
                    document_id,
                    "equipment.creation_preparation_failed",
                    f"{item.draft_id}: Core creation command preparation failed: {exc}",
                    equipment_id=item.draft_id,
                    target_kind="equipment",
                    corrective_action="Correct the equipment parameters and endpoint mappings before committing.",
                ))
                continue
            dependencies = {
                reverse_core_ids[str(endpoint.object_id)]
                for endpoint in endpoints.values()
                if getattr(endpoint, "object_id", None) is not None
                and str(endpoint.object_id) in reverse_core_ids
            }
            prepared_commands[item.draft_id] = (prepared, dependencies)
            x, y = item.placement if item.placement is not None else (None, None)
            created_elements.append({
                "draft_id": item.draft_id,
                "core_id": core_ids[item.draft_id],
                "element_type": item.equipment_type,
                "x": x,
                "y": y,
                "presentation": dict(item.presentation),
                "sld_node_id": (
                    f"sld-branch-{core_ids[item.draft_id]}"
                    if item.equipment_type in {"line", "cable"}
                    else f"sld-core-{core_ids[item.draft_id]}"
                ),
                "command_field_dispositions": {
                    field_name: dict(disposition)
                    for field_name, disposition in canonical_contract.get(
                        "command_field_dispositions", {}
                    ).items()
                },
            })
        if preparation_diagnostics:
            raise DraftNetworkValidationError(preparation_diagnostics)
        try:
            ordered_prepared_commands = self._order_prepared_equipment_commands(
                prepared_commands
            )
        except ValueError as exc:
            raise DraftNetworkValidationError((self._validation_diagnostic(
                snapshot,
                document_id,
                "equipment.creation_dependency_cycle",
                f"Core equipment creation order is invalid: {exc}",
                target_kind="equipment",
                corrective_action="Resolve cyclic draft endpoint dependencies before committing.",
            ),)) from exc

        # Prepare every Simple Wire command before the first Core mutation.
        connection_service = SimpleWireConnectionService()
        prepared_connections = []
        committed_connections = []
        connection_diagnostics: list[DraftValidationDiagnostic] = []
        for connection in sorted(snapshot.connections, key=lambda value: value.connection_id):
            try:
                source = self._resolver._to_core_connection_endpoint(connection.source, core_ids)
                target = self._resolver._to_core_connection_endpoint(connection.target, core_ids)
                prepared = connection_service.create_command(
                    connection_id=connection.connection_id,
                    source=source,
                    target=target,
                )
            except (KeyError, TypeError, ValueError) as exc:
                connection_diagnostics.append(self._validation_diagnostic(
                    snapshot,
                    document_id,
                    "connection.core_translation_failed",
                    f"{connection.connection_id}: Core Simple Wire command preparation failed: {exc}",
                    connection_id=connection.connection_id,
                    target_kind="connection",
                    corrective_action="Reconnect this wire to valid Core or draft endpoints and retry.",
                ))
                continue
            prepared_connections.append(prepared)
            route = dict(connection.route)
            # Draft routes may carry only authored bend points. The committed
            # SLD projection requires the full canonical presentation contract.
            # Defaults match SLDRoute's explicit model defaults; they do not
            # affect Core electrical endpoints or connectivity.
            route.setdefault("routing_mode", "orthogonal")
            route.setdefault("ownership", "auto")
            route.setdefault("points", [])
            committed_connections.append({
                "connection_id": connection.connection_id,
                "endpoint_a": dict(source.to_mapping()),
                "endpoint_b": dict(target.to_mapping()),
                "connection_kind": connection.connection_kind,
                "route": route,
                "layer_id": connection.layer_id,
            })
        if connection_diagnostics:
            raise DraftNetworkValidationError(connection_diagnostics)

        # Draft authoring state is a transaction participant. It is cleared
        # only after every preflight and command preparation step succeeds.
        draft_snapshot = active_draft.to_dict()
        transaction.record_undo(
            lambda snapshot=draft_snapshot, draft=active_draft: draft.restore_snapshot(snapshot)
        )

        for prepared_command in ordered_prepared_commands:
            self._command_executor(prepared_command, transaction)
        for prepared_command in prepared_connections:
            self._command_executor(prepared_command, transaction)

        active_draft.clear_after_commit()
        return ApplicationResult.success_result(
            value={
                "project_id": project_id,
                "equipment_count": len(snapshot.equipment),
                "connection_count": len(snapshot.connections),
            },
            metadata={
                "created_elements": tuple(created_elements),
                "committed_connections": tuple(committed_connections),
            },
        )



__all__ = ["DraftCommandHandlers", "DraftConnectivityResolver", "CommitNetworkHandler"]
