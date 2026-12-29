# ============================================================
# File: core/application/revision_service.py
# GridForge V2 — Project Revision / Dirty-State Service
# Author: Subhendu Mishra
# ============================================================

"""Authoritative Application-owned project revision tracking."""

from __future__ import annotations

from dataclasses import dataclass, replace

from .command import Command
from .revision import DocumentRevision, ProjectRevision


@dataclass(frozen=True, slots=True)
class _RevisionTransition:
    before: ProjectRevision
    after: ProjectRevision
    command_id: str


class RevisionService:
    """Own the authoritative in-memory project and per-document revision state."""

    DOCUMENT_REVISION_METADATA_KEY = "application_document_revision"
    _SLD_PROJECTION_COMMANDS = frozenset({
        "connectivity.create_simple_wire", "connectivity.remove_simple_wire",
        "connectivity.reconnect_simple_wire", "connectivity.replace_committed_simple_wire",
        "model.create_line", "model.create_cable", "model.delete_line", "model.delete_cable",
        "network.commit_draft", "sld.delete_selection_batch",
    })

    # Draft authoring is serialized in the canonical project package. Draft
    # commands therefore participate in project dirty-state tracking even
    # though they do not mutate the committed Core Network until commit.
    _MUTATING_COMMAND_PREFIXES = ("model.", "control.", "protection.", "measurement.", "application.", "connectivity.", "network.", "draft.")
    _TOPOLOGY_COMMANDS = frozenset({
        "model.connect_terminal", "model.disconnect_terminal", "model.reconnect_terminal",
        "connectivity.create_simple_wire", "connectivity.remove_simple_wire",
        "connectivity.reconnect_simple_wire",
        "connectivity.replace_committed_simple_wire",
        "connectivity.create_junction", "connectivity.remove_junction",
        "network.commit_draft", "model.create_bus", "model.delete_bus", "model.create_line", "model.delete_line",
        "model.create_transformer", "model.delete_transformer",
        "model.create_cable", "model.delete_cable",
        "model.replace_branch_model",
        "model.create_switch", "model.delete_switch",
        "model.open_switch", "model.close_switch",
        "model.put_switch_in_service", "model.take_switch_out_of_service",
        "model.create_disconnector", "model.delete_disconnector",
        "model.open_disconnector", "model.close_disconnector",
        "model.put_disconnector_in_service", "model.take_disconnector_out_of_service",
        "model.create_fuse", "model.delete_fuse",
        "model.blow_fuse", "model.reset_fuse",
        "model.put_fuse_in_service", "model.take_fuse_out_of_service",
        "model.put_capacitor_in_service", "model.take_capacitor_out_of_service",
        "model.put_battery_in_service", "model.take_battery_out_of_service",
        "model.create_breaker", "model.delete_breaker",
        "model.open_breaker", "model.close_breaker", "model.trip_breaker",
        "control.execute_trip_batch",
        "model.put_breaker_in_service", "model.take_breaker_out_of_service",
        "connectivity.insert_equipment_into_connection",
        "connectivity.create_phase_domain_node",
        "connectivity.update_phase_domain_node",
        "connectivity.remove_phase_domain_node",
        "connectivity.create_phase_domain_connection",
        "connectivity.update_phase_domain_connection",
        "connectivity.remove_phase_domain_connection",
    })
    _TOPOLOGY_STATE_FIELDS = frozenset({"closed", "in_service", "tripped", "blown", "status", "endpoint", "endpoint_from", "endpoint_to", "endpoint_a", "endpoint_b"})
    _NON_ELECTRICAL_TOPOLOGY_TYPES = frozenset({"current_transformer", "capacitive_voltage_transformer", "potential_transformer", "pt", "relay"})
    # Exact canonical Application command identities. Do not infer these
    # domains from substrings: PT uses the full "potential_transformer"
    # command family, not a "_pt" suffix.
    _INSTRUMENTATION_COMMANDS = frozenset({
        "model.create_current_transformer",
        "model.update_current_transformer",
        "model.delete_current_transformer",
        "model.put_current_transformer_in_service",
        "model.take_current_transformer_out_of_service",
        "model.create_capacitive_voltage_transformer",
        "model.update_capacitive_voltage_transformer",
        "model.delete_capacitive_voltage_transformer",
        "model.put_capacitive_voltage_transformer_in_service",
        "model.take_capacitive_voltage_transformer_out_of_service",
        "model.create_potential_transformer",
        "model.update_potential_transformer",
        "model.delete_potential_transformer",
        "model.put_potential_transformer_in_service",
        "model.take_potential_transformer_out_of_service",
        "measurement.create_channel",
        "measurement.update_channel",
        "measurement.delete_channel",
    })
    _PROTECTION_EQUIPMENT_COMMANDS = frozenset({
        "model.create_relay",
        "model.update_relay",
        "model.delete_relay",
        "model.put_relay_in_service",
        "model.take_relay_out_of_service",
    })
    _PROTECTION_CONFIGURATION_COMMANDS = frozenset({
        "protection.create_configuration",
        "protection.update_configuration",
        "protection.delete_configuration",
        "protection.bind_measurement",
        "protection.unbind_measurement",
        "protection.create_measurement_binding",
        "protection.rebind_measurement_binding",
        "protection.set_synchronism_check_configuration",
        "protection.create_differential_scheme",
        "protection.update_differential_scheme",
        "protection.delete_differential_scheme",
    })
    _TOPOLOGY_UPDATE_COMMANDS = frozenset({
        "model.update_bus", "model.update_grid", "model.update_generator", "model.update_synchronous_machine", "model.update_load", "model.update_motor", "model.update_shunt", "model.update_capacitor", "model.update_reactor", "model.update_solar", "model.update_battery", "model.update_current_transformer", "model.update_capacitive_voltage_transformer", "model.update_pt", "model.update_relay", "model.update_breaker",
        "model.update_switch",
        # Shunt service state and Bus attachment affect the electrical network
        # consumed by topology snapshots and study preparation.
        "model.update_capacitor",
        "model.update_potential_transformer",
        "model.update_disconnector",
        "model.update_fuse",
        # These branch/equipment states alter the electrically connected
        # network used by topology snapshots and numerical preparation.
        "model.update_line",
        "model.update_transformer",
        "model.update_cable",
    })

    def __init__(self) -> None:
        self._current = ProjectRevision()
        self._persisted_state = self._current
        self._undo: list[_RevisionTransition] = []
        self._redo: list[_RevisionTransition] = []
        self._persisted_generation = 0
        self._document_revisions: dict[str, DocumentRevision] = {}

    @property
    def revision(self) -> ProjectRevision:
        return self._current

    def register_document(self, document: object) -> DocumentRevision:
        """Load one document's persisted counters without making the document dirty."""
        document_id = getattr(document, "document_id", None)
        getter = getattr(document, "get_metadata", None)
        if not isinstance(document_id, str) or not document_id.strip() or not callable(getter):
            raise TypeError("A revision-scoped document must expose document_id and get_metadata().")
        existing = self._document_revisions.get(document_id)
        persisted = getter(self.DOCUMENT_REVISION_METADATA_KEY, None)
        if persisted is None:
            loaded = DocumentRevision()
        else:
            loaded = DocumentRevision.from_dict(persisted)
        if existing is not None:
            if existing != loaded:
                raise RuntimeError(
                    f"Document revision metadata for {document_id!r} diverges from Application authority."
                )
            return existing
        self._document_revisions[document_id] = loaded
        return loaded

    def register_documents(self, documents: object) -> dict[str, DocumentRevision]:
        """Register a complete restored document collection without mutating it."""
        if isinstance(documents, (str, bytes)):
            raise TypeError("documents must be an iterable of persistent documents.")
        try:
            values = tuple(documents)
        except TypeError as exc:
            raise TypeError("documents must be an iterable of persistent documents.") from exc
        registered: dict[str, DocumentRevision] = {}
        for document in values:
            document_id = getattr(document, "document_id", None)
            if not isinstance(document_id, str) or not document_id.strip():
                raise TypeError("Every registered document must have a persistent document_id.")
            if document_id in registered:
                raise ValueError(f"Duplicate document identity {document_id!r} in revision registration.")
            registered[document_id] = self.register_document(document)
        return registered

    def document_revision(self, document_id: str) -> DocumentRevision:
        if not isinstance(document_id, str) or not document_id.strip():
            raise ValueError("document_id must be a non-empty string.")
        try:
            return self._document_revisions[document_id]
        except KeyError as exc:
            raise KeyError(f"Document {document_id!r} has not been registered with RevisionService.") from exc

    @classmethod
    def _document_revision_deltas(cls, command: Command) -> tuple[int, int]:
        """Classify one outer command as engineering and/or presentation change."""
        if not isinstance(command, Command):
            raise TypeError("command must be a Command.")
        command_type = command.command_type
        if command_type.startswith("sld."):
            engineering = 0
            if command_type == "sld.delete_selection_batch":
                children = tuple(command.payload.get("commands", ()))
                engineering = int(any(
                    isinstance(child, Command) and (
                        child.command_type.startswith("model.delete_")
                        or child.command_type == "connectivity.remove_simple_wire"
                    )
                    for child in children
                ))
            return engineering, 1
        if command_type.startswith("draft."):
            return 1, 0
        if command_type.startswith("electrical_insertion."):
            return 1, 1
        has_presentation_geometry = (
            command.payload.get("presentation_x") is not None
            and command.payload.get("presentation_y") is not None
        )
        if command_type in cls._SLD_PROJECTION_COMMANDS or has_presentation_geometry:
            return 1, 1
        return 1, 0

    def record_document_mutation(
        self, document: object, command: Command, *, expected_document_revision: int
    ) -> DocumentRevision:
        """Advance one document exactly once after its outer command has committed."""
        if not isinstance(command, Command):
            raise TypeError("command must be a Command.")
        document_id = getattr(document, "document_id", None)
        if command.document_id != document_id:
            raise ValueError("Committed command document scope does not match the target document.")
        if command.expected_document_revision != expected_document_revision:
            raise ValueError("Committed command does not carry its captured document revision.")
        current = self._document_revisions.get(document_id)
        if current is None:
            current = self.register_document(document)
        if current.document_revision != expected_document_revision:
            raise RuntimeError(
                f"Stale document revision for {document_id!r}: expected "
                f"{expected_document_revision}, current {current.document_revision}."
            )
        engineering_delta, presentation_delta = self._document_revision_deltas(command)
        updated = DocumentRevision(
            document_revision=current.document_revision + 1,
            engineering_revision=current.engineering_revision + engineering_delta,
            presentation_revision=current.presentation_revision + presentation_delta,
        )
        setter = getattr(document, "set_metadata", None)
        if not callable(setter):
            raise TypeError("A revision-scoped document must expose set_metadata().")
        setter(self.DOCUMENT_REVISION_METADATA_KEY, updated.to_dict())
        self._document_revisions[document_id] = updated
        return updated

    def record_document_history_change(
        self, document: object, command: Command, *, operation: str
    ) -> DocumentRevision:
        """Advance document counters after a committed undo/redo; never rewind them."""
        if operation not in {"undo", "redo"}:
            raise ValueError("Document history operation must be 'undo' or 'redo'.")
        document_id = getattr(document, "document_id", None)
        if command.document_id != document_id:
            raise ValueError("History command document scope does not match the active document.")
        current = self._document_revisions.get(document_id)
        if current is None:
            current = self.register_document(document)
        engineering_delta, presentation_delta = self._document_revision_deltas(command)
        updated = DocumentRevision(
            document_revision=current.document_revision + 1,
            engineering_revision=current.engineering_revision + engineering_delta,
            presentation_revision=current.presentation_revision + presentation_delta,
        )
        document.set_metadata(self.DOCUMENT_REVISION_METADATA_KEY, updated.to_dict())
        self._document_revisions[document_id] = updated
        return updated

    def record_document_presentation_change(self, document: object) -> DocumentRevision:
        """Record a non-command persistent presentation change on the active document."""
        document_id = getattr(document, "document_id", None)
        current = self._document_revisions.get(document_id)
        if current is None:
            current = self.register_document(document)
        updated = DocumentRevision(
            document_revision=current.document_revision + 1,
            engineering_revision=current.engineering_revision,
            presentation_revision=current.presentation_revision + 1,
        )
        document.set_metadata(self.DOCUMENT_REVISION_METADATA_KEY, updated.to_dict())
        self._document_revisions[document_id] = updated
        return updated

    @property
    def is_dirty(self) -> bool:
        """Return whether model/topology/presentation state differs from persisted state.

        Validation is read-only and never changes revision counters. An
        unresolved SLD equipment reference is therefore a validation
        diagnostic, not a second dirty-state authority.
        """
        current = self._current
        persisted = self._persisted_state
        # Instrumentation/Protection revisions are monotonic freshness tokens.
        # User undo can advance them while restoring the persisted model state;
        # they must not by themselves keep the project dirty.
        return (
            current.model_revision != persisted.model_revision
            or current.topology_revision != persisted.topology_revision
            or current.presentation_revision != persisted.presentation_revision
        )

    def snapshot_state(self) -> tuple[
        ProjectRevision,
        ProjectRevision,
        tuple[_RevisionTransition, ...],
        tuple[_RevisionTransition, ...],
        int,
    ]:
        """Capture all revision state needed by an activation rollback."""
        return (
            self._current,
            self._persisted_state,
            tuple(self._undo),
            tuple(self._redo),
            self._persisted_generation,
            dict(self._document_revisions),
        )

    def restore_state(self, state: tuple[
        ProjectRevision,
        ProjectRevision,
        tuple[_RevisionTransition, ...],
        tuple[_RevisionTransition, ...],
        int,
    ]) -> None:
        """Restore a previously captured activation revision state."""
        if not isinstance(state, tuple) or len(state) not in {5, 6}:
            raise TypeError("Invalid revision transaction state.")
        current, persisted, undo, redo, generation = state[:5]
        document_revisions = state[5] if len(state) == 6 else {}
        if not isinstance(current, ProjectRevision) or not isinstance(persisted, ProjectRevision):
            raise TypeError("Invalid revision snapshots.")
        if not isinstance(undo, tuple) or not all(isinstance(item, _RevisionTransition) and isinstance(item.command_id, str) for item in undo):
            raise TypeError("Invalid undo history snapshot.")
        if not isinstance(redo, tuple) or not all(isinstance(item, _RevisionTransition) and isinstance(item.command_id, str) for item in redo):
            raise TypeError("Invalid redo history snapshot.")
        if not isinstance(generation, int) or isinstance(generation, bool) or generation < 0:
            raise ValueError("persisted generation must be a non-negative integer.")
        self._current = current
        self._persisted_state = persisted
        self._undo = list(undo)
        self._redo = list(redo)
        if not isinstance(document_revisions, dict) or any(
            not isinstance(key, str) or not isinstance(value, DocumentRevision)
            for key, value in document_revisions.items()
        ):
            raise TypeError("Invalid per-document revision snapshot.")
        self._persisted_generation = generation
        self._document_revisions = dict(document_revisions)

    def mark_persisted(self, snapshot: ProjectRevision | None = None) -> ProjectRevision:
        """Record the revision represented by a successful persistence operation.

        When a save captured an earlier revision, preserve that revision as the
        persisted baseline instead of declaring a newer live revision clean.
        Omitting snapshot retains the existing mark-current behavior for callers
        that have no asynchronous or re-entrant persistence window.
        """
        if snapshot is not None and not isinstance(snapshot, ProjectRevision):
            raise TypeError("snapshot must be a ProjectRevision or None.")
        current = self._current
        persisted = snapshot if snapshot is not None else current
        self._persisted_generation += 1
        self._current = ProjectRevision(
            model_revision=current.model_revision,
            topology_revision=current.topology_revision,
            presentation_revision=current.presentation_revision,
            persisted_revision=self._persisted_generation,
            instrumentation_revision=current.instrumentation_revision,
            protection_equipment_revision=current.protection_equipment_revision,
            protection_configuration_revision=current.protection_configuration_revision,
        )
        self._persisted_state = ProjectRevision(
            model_revision=persisted.model_revision,
            topology_revision=persisted.topology_revision,
            presentation_revision=persisted.presentation_revision,
            persisted_revision=self._persisted_generation,
            instrumentation_revision=persisted.instrumentation_revision,
            protection_equipment_revision=persisted.protection_equipment_revision,
            protection_configuration_revision=persisted.protection_configuration_revision,
        )
        return self._current

    @classmethod
    def is_topology_command(cls, command: Command) -> bool:
        """Return whether a command changes authoritative switching topology."""
        if not isinstance(command, Command):
            raise TypeError("command must be a Command")
        command_type = command.command_type
        if command_type == "sld.delete_selection_batch":
            return any(
                cls.is_topology_command(child)
                for child in tuple(command.payload.get("commands", ()))
                if isinstance(child, Command)
            )
        # Measurement/protection equipment is not conductive topology. Its
        # creation or engineering/protection updates must never acquire a
        # topology revision merely because an endpoint association field is
        # present in the command payload.
        command_element = command_type.split("model.", 1)[-1]
        command_element = command_element.split(".", 1)[-1]
        for prefix in ("create_", "update_", "delete_", "open_", "close_", "trip_", "put_", "take_", "blow_", "reset_"):
            if command_element.startswith(prefix):
                command_element = command_element[len(prefix):]
                break
        if command_element in cls._NON_ELECTRICAL_TOPOLOGY_TYPES:
            return False
        if command_type in cls._TOPOLOGY_COMMANDS:
            return True
        # Single-terminal equipment changes topology only when the mutation
        # actually supplies/changes a physical Bus attachment. Merely adding
        # an isolated injection is a model mutation, not a topology mutation.
        if command_type.startswith("model.create_") and command_type not in cls._TOPOLOGY_COMMANDS:
            return any(command.payload.get(field) is not None for field in ("endpoint", "endpoint_from", "endpoint_to", "endpoint_a", "endpoint_b"))
        if command_type.startswith("model.delete_") and command_type not in cls._TOPOLOGY_COMMANDS:
            return False
        if command_type in cls._TOPOLOGY_UPDATE_COMMANDS:
            return any(command.payload.get(field) is not None for field in cls._TOPOLOGY_STATE_FIELDS)
        return False

    @classmethod
    def _next_for_command(cls, revision: ProjectRevision, command: Command, *, topology_revision: int | None = None) -> ProjectRevision:
        """Derive the next revision from the canonical Application mutation contract."""
        if not isinstance(revision, ProjectRevision):
            raise TypeError("revision must be a ProjectRevision")
        if not isinstance(command, Command):
            raise TypeError("command must be a Command")

        if not command.command_type.startswith(cls._MUTATING_COMMAND_PREFIXES):
            return revision

        model_revision = revision.model_revision + 1
        if cls.is_topology_command(command):
            if topology_revision is None:
                topology_revision = revision.topology_revision + 1
            if not isinstance(topology_revision, int) or isinstance(topology_revision, bool) or topology_revision < revision.topology_revision:
                raise ValueError("topology_revision must be a non-decreasing Core topology revision.")
        else:
            topology_revision = revision.topology_revision
        instrumentation_revision = revision.instrumentation_revision
        protection_equipment_revision = revision.protection_equipment_revision
        protection_configuration_revision = revision.protection_configuration_revision
        if command.command_type in cls._INSTRUMENTATION_COMMANDS:
            instrumentation_revision += 1
        if command.command_type in cls._PROTECTION_EQUIPMENT_COMMANDS:
            protection_equipment_revision += 1
        if command.command_type in cls._PROTECTION_CONFIGURATION_COMMANDS:
            protection_configuration_revision += 1
        return ProjectRevision(
            model_revision=model_revision,
            topology_revision=topology_revision,
            presentation_revision=revision.presentation_revision,
            persisted_revision=revision.persisted_revision,
            instrumentation_revision=instrumentation_revision,
            protection_equipment_revision=protection_equipment_revision,
            protection_configuration_revision=protection_configuration_revision,
        )

    def _record_transition(self, after: ProjectRevision, *, command_id: str) -> ProjectRevision:
        if after == self._current:
            return self._current
        self._undo.append(_RevisionTransition(self._current, after, command_id))
        self._current = after
        self._redo.clear()
        return self._current

    @property
    def has_undo_transition(self) -> bool:
        """Whether the last revision-bearing command has an undo transition."""
        return bool(self._undo)

    @property
    def has_redo_transition(self) -> bool:
        """Whether an application revision transition is available for redo."""
        return bool(self._redo)

    def record_command_success(self, command: Command, *, topology_revision: int | None = None) -> ProjectRevision:
        """Record a successful mutation using the committed Core topology revision when supplied."""
        return self._record_transition(self._next_for_command(self._current, command, topology_revision=topology_revision), command_id=str(command.command_id))

    def record_draft_commit(
        self,
        command: Command,
        created_elements: tuple[dict, ...] | list[dict],
        *,
        topology_revision: int | None = None,
    ) -> ProjectRevision:
        """Record one aggregate Draft→Core commit, including equipment revision domains.

        Child creation commands share the outer transaction and intentionally do
        not run independent pre-commit hooks. Classify their committed equipment
        here so CT/PT/CVT and Relay creation cannot bypass their freshness domains.
        """
        if not isinstance(command, Command) or command.command_type != "network.commit_draft":
            raise ValueError("record_draft_commit requires network.commit_draft.")
        if not isinstance(created_elements, (tuple, list)):
            raise TypeError("created_elements must be a tuple or list.")

        element_types = {
            str(item.get("element_type", "")).strip().lower()
            for item in created_elements
            if isinstance(item, dict)
        }
        after = self._next_for_command(
            self._current,
            command,
            topology_revision=topology_revision,
        )
        instrumentation_types = {
            "current_transformer",
            "cvt",
            "capacitive_voltage_transformer",
            "pt",
            "potential_transformer",
        }
        protection_equipment_types = {"relay"}
        after = replace(
            after,
            instrumentation_revision=(
                after.instrumentation_revision
                + int(bool(element_types & instrumentation_types))
            ),
            protection_equipment_revision=(
                after.protection_equipment_revision
                + int(bool(element_types & protection_equipment_types))
            ),
        )
        return self._record_transition(after, command_id=str(command.command_id))

    def record_selection_batch(
        self, command: Command, *, has_core_mutation: bool,
        has_topology_mutation: bool = False,
        topology_revision: int | None = None,
    ) -> ProjectRevision:
        """Record one mixed Core/SLD delete with separate model/topology revision effects."""
        if not isinstance(command, Command) or command.command_type != "sld.delete_selection_batch":
            raise ValueError("record_selection_batch requires sld.delete_selection_batch.")
        if not isinstance(has_core_mutation, bool) or not isinstance(has_topology_mutation, bool):
            raise TypeError("Core and topology mutation flags must be explicit bool values.")
        if has_topology_mutation and not has_core_mutation:
            raise ValueError("A topology mutation in a selection batch must also be a Core mutation.")
        if has_topology_mutation:
            if not isinstance(topology_revision, int) or isinstance(topology_revision, bool):
                raise ValueError("A topology-changing selection delete requires the committed topology revision.")
            if topology_revision < self._current.topology_revision:
                raise ValueError("topology_revision must not move backwards.")
        elif topology_revision is not None:
            raise ValueError("A selection delete without topology mutation cannot supply topology_revision.")
        deleted_types = {
            child.command_type.removeprefix("model.delete_")
            for child in tuple(command.payload.get("commands", ()))
            if isinstance(child, Command)
            and child.command_type.startswith("model.delete_")
        }
        instrumentation_types = {
            "current_transformer", "potential_transformer", "pt",
            "capacitive_voltage_transformer", "cvt",
        }
        protection_equipment_types = {"relay"}
        next_revision = ProjectRevision(
            model_revision=self._current.model_revision + int(has_core_mutation),
            topology_revision=(topology_revision if has_topology_mutation else self._current.topology_revision),
            presentation_revision=self._current.presentation_revision + 1,
            persisted_revision=self._current.persisted_revision,
            instrumentation_revision=(
                self._current.instrumentation_revision
                + int(bool(deleted_types & instrumentation_types))
            ),
            protection_equipment_revision=(
                self._current.protection_equipment_revision
                + int(bool(deleted_types & protection_equipment_types))
            ),
            protection_configuration_revision=self._current.protection_configuration_revision,
        )
        return self._record_transition(next_revision, command_id=str(command.command_id))

    def record_presentation_change(self, command: Command) -> ProjectRevision:
        """Record one successfully committed persistent SLD presentation command.

        SLD association validation does not advance this revision; only an
        Application command that actually mutates persistent presentation
        state does so.
        """
        if not isinstance(command, Command):
            raise TypeError("command must be a Command")
        next_revision = ProjectRevision(
            model_revision=self._current.model_revision,
            topology_revision=self._current.topology_revision,
            presentation_revision=self._current.presentation_revision + 1,
            persisted_revision=self._current.persisted_revision,
            instrumentation_revision=self._current.instrumentation_revision,
            protection_equipment_revision=self._current.protection_equipment_revision,
            protection_configuration_revision=self._current.protection_configuration_revision,
        )
        return self._record_transition(next_revision, command_id=str(command.command_id))

    def has_undo_transition_for(self, command: Command) -> bool:
        return bool(self._undo) and self._undo[-1].command_id == str(command.command_id)

    def has_redo_transition_for(self, command: Command) -> bool:
        return bool(self._redo) and self._redo[-1].command_id == str(command.command_id)

    def record_undo(self, *, topology_revision: int | None = None) -> ProjectRevision:
        """Restore model/presentation revision while adopting the actual Core topology revision."""
        if not self._undo:
            raise RuntimeError("No revision transition is available to undo.")
        transition = self._undo[-1]
        if transition.after != self._current:
            raise RuntimeError("Revision undo state is inconsistent with current revision.")
        before = transition.before
        if topology_revision is not None and (not isinstance(topology_revision, int) or isinstance(topology_revision, bool) or topology_revision < 0):
            raise ValueError("topology_revision must be a non-negative integer.")
        changed_instrumentation = transition.before.instrumentation_revision != transition.after.instrumentation_revision
        changed_protection_equipment = transition.before.protection_equipment_revision != transition.after.protection_equipment_revision
        changed_protection_configuration = transition.before.protection_configuration_revision != transition.after.protection_configuration_revision
        before = ProjectRevision(
            model_revision=before.model_revision,
            topology_revision=topology_revision if topology_revision is not None else before.topology_revision,
            presentation_revision=before.presentation_revision,
            persisted_revision=before.persisted_revision,
            instrumentation_revision=max(self._current.instrumentation_revision, before.instrumentation_revision) + int(changed_instrumentation),
            protection_equipment_revision=max(self._current.protection_equipment_revision, before.protection_equipment_revision) + int(changed_protection_equipment),
            protection_configuration_revision=max(self._current.protection_configuration_revision, before.protection_configuration_revision) + int(changed_protection_configuration),
        )
        # Transaction rollback restores the exact pre-transaction snapshot.
        # User undo is a new state transition, so these freshness tokens advance.
        self._undo.pop()
        self._current = before
        self._redo.append(_RevisionTransition(before, transition.after, transition.command_id))
        return self._current

    def record_redo(self, *, topology_revision: int | None = None) -> ProjectRevision:
        """Restore the exact revision state represented by the latest redo transition."""
        if not self._redo:
            raise RuntimeError("No revision transition is available to redo.")
        transition = self._redo[-1]
        if transition.before != self._current:
            raise RuntimeError("Revision redo state is inconsistent with current revision.")
        after = transition.after
        if topology_revision is not None and (not isinstance(topology_revision, int) or isinstance(topology_revision, bool) or topology_revision < 0):
            raise ValueError("topology_revision must be a non-negative integer.")
        changed_instrumentation = transition.before.instrumentation_revision != transition.after.instrumentation_revision
        changed_protection_equipment = transition.before.protection_equipment_revision != transition.after.protection_equipment_revision
        changed_protection_configuration = transition.before.protection_configuration_revision != transition.after.protection_configuration_revision
        after = ProjectRevision(
            model_revision=after.model_revision,
            topology_revision=topology_revision if topology_revision is not None else after.topology_revision,
            presentation_revision=after.presentation_revision,
            persisted_revision=after.persisted_revision,
            instrumentation_revision=max(self._current.instrumentation_revision, after.instrumentation_revision) + int(changed_instrumentation),
            protection_equipment_revision=max(self._current.protection_equipment_revision, after.protection_equipment_revision) + int(changed_protection_equipment),
            protection_configuration_revision=max(self._current.protection_configuration_revision, after.protection_configuration_revision) + int(changed_protection_configuration),
        )
        # Do not consume redo history until all consistency checks and target
        # revision construction have succeeded.
        self._redo.pop()
        self._current = after
        self._undo.append(_RevisionTransition(transition.before, after, transition.command_id))
        return self._current

    def initialize_from_network(self, *, topology_revision: int) -> ProjectRevision:
        """Initialize the active project's revision from pre-existing Core state."""
        if not isinstance(topology_revision, int) or isinstance(topology_revision, bool) or topology_revision < 0:
            raise ValueError("topology_revision must be a non-negative integer.")
        self._current = ProjectRevision(topology_revision=topology_revision)
        self._persisted_state = self._current
        self._undo.clear()
        self._redo.clear()
        self._persisted_generation = 0
        self._document_revisions.clear()
        return self._current

    def clear_transitions(self) -> None:
        """Clear undo/redo revision journals without changing dirty-state truth.

        This must accompany an explicit Application command-history clear.
        Revision counters and the persisted baseline describe project state,
        not whether the user can still undo to an earlier state.
        """
        self._undo.clear()
        self._redo.clear()

    def initialize_after_project_merge(self, *, topology_revision: int) -> ProjectRevision:
        """Mark a newly activated merge dirty until the two-parent revision is saved."""
        if not isinstance(topology_revision, int) or isinstance(topology_revision, bool) or topology_revision < 0:
            raise ValueError("topology_revision must be a non-negative integer.")
        self._persisted_state = ProjectRevision()
        self._current = ProjectRevision(model_revision=1, topology_revision=topology_revision, presentation_revision=1)
        self._undo.clear()
        self._redo.clear()
        self._persisted_generation = 0
        self._document_revisions.clear()
        return self._current

    def reset_for_project(self) -> ProjectRevision:
        """Reset revision/history state only after successful project activation."""
        self._current = ProjectRevision()
        self._persisted_state = self._current
        self._undo.clear()
        self._redo.clear()
        self._persisted_generation = 0
        self._document_revisions.clear()
        return self._current


__all__ = ["RevisionService"]
