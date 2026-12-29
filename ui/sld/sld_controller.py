# ============================================================
# GridForge V2
# ============================================================
# File: ui/sld/sld_controller.py
# Purpose: SLD document/state coordination and presentation edits.
# Author: Subhendu Mishra
# ============================================================
"""Controller for the presentation-owned SLD workflow.

The controller coordinates SLD document structure, presentation geometry and
interaction state. Electrical/domain mutations cross the Application command
boundary; document-owned presentation metadata is persisted by SLDDocument.
The controller never composes Application services.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Dict, Optional

from core.application import Application
from core.application.commands.selection_commands import DeleteSelectionBatchCommand
from core.application.commands.equipment_deletion import create_equipment_delete_command
from core.application.commands.simple_wire_commands import RemoveSimpleWireConnectionCommand
from core.application.commands.committed_branch_replacement_commands import ReplaceCommittedSimpleWireCommand
from core.network import TopologyEndpointReference
from core.application.commands.draft_commands import RemoveDraftEquipmentCommand, RemoveDraftConnectionCommand
from core.application.events import ProjectClosed, ProjectLoaded
from core.application.commands.model_commands import ReplaceBranchModelCommand
from ui.sld.simple_wire_selection import _core_endpoint
from core.application.sld_presentation_types import SLDCoreEquipmentBinding
from core.application.commands.sld_commands import (
    RecommissionSLDEquipmentBindingCommand,
    AddSLDConnectionCommand,
    AddSLDNodeCommand,
    RemoveSLDConnectionCommand,
    RemoveSLDNodeCommand,
    SetSLDNodePositionCommand,
    SetSLDNodePresentationCommand,
    SetSLDNodePropertiesCommand,
    SetSLDCTFeederRootCommand,
    SetSLDAnnotationBlocksCommand,
    SetSLDConnectionRouteCommand,
    CreateSLDLayerCommand,
    UpdateSLDLayerCommand,
    DeleteSLDLayerCommand,
    ReorderSLDLayersCommand,
)

from .sld_document import SLDDocument
from .sld_model import SLDAnnotationBlock, SLDConnection, SLDNode
from .sld_projection_manager import SLDProjectionManager
from .sld_state import SLDState
from ui.workspace.project_workspace import ProjectWorkspaceLifecycle


class SLDController:
    """Application-facing controller for SLD document operations."""

    def __init__(
        self,
        state: Optional[SLDState] = None,
        projection_manager: Optional[SLDProjectionManager] = None,
        application: Optional[Application] = None,
        workspace_lifecycle: Optional[ProjectWorkspaceLifecycle] = None,
        *,
        auto_subscribe: bool = True,
    ) -> None:
        if not isinstance(projection_manager, SLDProjectionManager):
            raise TypeError(
                "SLDController requires the canonical SLDProjectionManager "
                "from the Application read/projection composition."
            )
        self._state = state if state is not None else SLDState()
        self._projection_manager = projection_manager
        self._application = application
        self._workspace_lifecycle = workspace_lifecycle
        self._document_activation_handler = None
        self._presentation_refresh_handler = None
        self._active_layer_by_document: dict[str, str] = {}
        self._disposed = False
        self._project_event_subscriptions: list[tuple[type, object]] = []
        if not isinstance(auto_subscribe, bool):
            raise TypeError("auto_subscribe must be bool.")
        if auto_subscribe:
            self.subscribe()

    def subscribe(self) -> None:
        """Acquire project observers after the composition root records ownership."""
        if self._disposed:
            raise RuntimeError("A disposed SLDController cannot subscribe.")
        if self._application is None or self._project_event_subscriptions:
            return
        try:
            for event_type, callback in (
                (ProjectLoaded, self._on_project_loaded),
                (ProjectClosed, self._on_project_closed),
            ):
                # Track first so rollback compensates a subscription that
                # registers with the bus before raising.
                self._project_event_subscriptions.append((event_type, callback))
                self._application.event_bus.subscribe(event_type, callback)
        except BaseException as exc:
            try:
                self.dispose()
            except BaseException as cleanup_exc:
                raise BaseExceptionGroup(
                    "SLDController subscription acquisition and rollback failed.",
                    [exc, cleanup_exc],
                ) from exc
            raise

    @property
    def state(self) -> SLDState:
        return self._state

    @property
    def application(self) -> Application:
        return self._require_application()

    def bind_workspace_lifecycle(
        self,
        lifecycle: ProjectWorkspaceLifecycle,
    ) -> None:
        """Bind the one canonical workspace lifecycle after UI composition.

        The composition graph creates SLDController before the workspace host
        can be realized. This explicit one-time binding completes that graph
        without creating a second controller or inferring lifecycle ownership.
        """
        if not isinstance(lifecycle, ProjectWorkspaceLifecycle):
            raise TypeError(
                "lifecycle must be the canonical ProjectWorkspaceLifecycle."
            )
        if self._workspace_lifecycle is lifecycle:
            return
        if self._workspace_lifecycle is not None:
            raise RuntimeError(
                "SLDController is already bound to a different ProjectWorkspaceLifecycle."
            )
        self._workspace_lifecycle = lifecycle

    def bind_presentation_refresh_handler(self, handler: Any) -> None:
        """Bind the canonical canvas refresh used after SLD-only presentation edits."""
        if not callable(handler):
            raise TypeError("presentation refresh handler must be callable.")
        if self._presentation_refresh_handler is handler:
            return
        if self._presentation_refresh_handler is not None:
            raise RuntimeError("A presentation refresh handler is already bound.")
        self._presentation_refresh_handler = handler

    def unbind_presentation_refresh_handler(self, handler: Any) -> None:
        """Release only the refresh handler installed by the owning canvas composition."""
        if self._presentation_refresh_handler is handler:
            self._presentation_refresh_handler = None

    def _refresh_presentation(self) -> None:
        handler = self._presentation_refresh_handler
        if handler is not None:
            handler()

    def refresh_presentation(self) -> bool:
        """Refresh the active composite SLD projection after an Application draft edit."""
        handler = self._presentation_refresh_handler
        if handler is None:
            return False
        handler()
        return True

    def bind_document_activation_handler(self, handler: Any) -> None:
        """Bind document activation to the coordinated workspace transaction.

        The composition root supplies ProjectWorkspaceApplicationAdapter.activate_document
        so controller callers cannot bypass transition guards, presentation bridging,
        workspace publication, and projection reconciliation.
        """
        if not callable(handler):
            raise TypeError("document activation handler must be callable.")
        if self._document_activation_handler is handler:
            return
        if self._document_activation_handler is not None:
            raise RuntimeError("A document activation handler is already bound.")
        self._document_activation_handler = handler

    @property
    def active_document(self) -> Optional[SLDDocument]:
        lifecycle = self._workspace_lifecycle
        if lifecycle is None:
            presentation = self.application.presentation
            return presentation if isinstance(presentation, SLDDocument) else None
        document = lifecycle.documents.active_document
        if document is None:
            return None
        if not isinstance(document, SLDDocument):
            raise TypeError("The active workspace document is not an SLDDocument.")
        return document

    @property
    def document_manager(self):
        lifecycle = self._workspace_lifecycle
        return lifecycle.documents if lifecycle is not None else None

    def register_document(self, document: SLDDocument) -> None:
        """Compatibility adapter: registration belongs to ProjectWorkspaceLifecycle."""
        if not isinstance(document, SLDDocument):
            raise TypeError("document must be an SLDDocument")
        lifecycle = self._workspace_lifecycle
        if lifecycle is None:
            raise RuntimeError("SLDController requires the canonical ProjectWorkspaceLifecycle.")
        existing = lifecycle.documents.get(document.document_id)
        if existing is None:
            lifecycle.register_document(document)
        elif existing is not document:
            self._active_layer_by_document.pop(document.document_id, None)
            lifecycle.replace_document(document)
        if lifecycle.documents.active_document_id == document.document_id:
            self.reconcile_presentation()

    def unregister_document(self, document_id: str) -> SLDDocument:
        lifecycle = self._require_workspace_lifecycle()
        document = lifecycle.documents.require(document_id)
        if not isinstance(document, SLDDocument):
            raise TypeError("Document is not an SLDDocument.")
        lifecycle.remove_document(document_id)
        self._active_layer_by_document.pop(document_id, None)
        return document

    def replace_document(self, document: SLDDocument) -> SLDDocument:
        """Compatibility adapter; project lifecycle owns replacement/activation."""
        if not isinstance(document, SLDDocument):
            raise TypeError("document must be an SLDDocument")
        lifecycle = self._require_workspace_lifecycle()
        existing = lifecycle.documents.get(document.document_id)
        replaced = existing is not document
        if replaced:
            self._active_layer_by_document.pop(document.document_id, None)
        lifecycle.replace_document(document)
        self.reconcile_presentation()
        if replaced:
            # Reset transient local-view dirtiness only after replacement and
            # presentation reconciliation succeed. The DocumentManager
            # remains authoritative for persistent dirty state and derives it
            # from the replacement document's own modified flag.
            self._state.local_view_dirty = False
        return document

    def get_document(self, document_id: str) -> Optional[SLDDocument]:
        lifecycle = self._workspace_lifecycle
        if lifecycle is None:
            return None
        document = lifecycle.documents.get(document_id)
        return document if isinstance(document, SLDDocument) else None

    def activate_document(self, document_id: str) -> SLDDocument:
        """Request activation from the canonical workspace lifecycle."""
        lifecycle = self._require_workspace_lifecycle()
        document = lifecycle.documents.require(document_id)
        if not isinstance(document, SLDDocument):
            raise TypeError("Document is not an SLDDocument.")
        activation_handler = self._document_activation_handler
        if activation_handler is not None:
            activation_handler(document_id)
            # The workspace adapter publishes the committed transition; its
            # subscriber reconciles controller state and all document projections.
            if lifecycle.documents.active_document is not document:
                raise RuntimeError(
                    "Workspace activation completed without adopting the requested SLD document."
                )
            if self.application.presentation is not document:
                raise RuntimeError(
                    "Workspace activation completed without updating the Application presentation."
                )
        else:
            # Compatibility path for isolated controller compositions that have
            # not yet installed the workspace adapter.
            previous = lifecycle.documents.active_document_id
            if previous != document_id:
                lifecycle.activate_document_id(document_id)
                try:
                    self.application.activate_presentation(document)
                except BaseException:
                    if previous is not None:
                        lifecycle.activate_document_id(previous)
                        previous_document = lifecycle.documents.active_document
                        if previous_document is not None:
                            try:
                                self.application.activate_presentation(previous_document)
                            except BaseException:
                                pass
                    raise
        self._state.active_document_id = document_id
        self._state.clear_selection()
        self._state.mark_clean() if not lifecycle.documents.is_dirty(document_id) else None
        if self.application.sld_service.document is not document:
            self.application.sld_service.bind_document(document)
        return document

    def reconcile_presentation(self) -> Optional[SLDDocument]:
        """Reconcile controller state to the canonical active workspace document."""
        document = self.active_document
        if document is None:
            self._state.reset()
            return None
        if self.application.presentation is not document:
            self.application.activate_presentation(document)
        if self._state.active_document_id != document.document_id:
            # A document switch restores that document's own dirty state from
            # DocumentManager; do not carry the previous document's local-view
            # flag across identities.
            self._state.local_view_dirty = False
        self._state.active_document_id = document.document_id
        self._state.clear_selection()
        return document

    def _active_project_scope(self) -> tuple[str, int] | None:
        lifecycle = getattr(self._application, "project_lifecycle", None)
        context = getattr(lifecycle, "context", None) if lifecycle is not None else None
        project_id = getattr(context, "project_id", None)
        generation = getattr(lifecycle, "activation_generation", None)
        if (
            not isinstance(project_id, str)
            or not project_id.strip()
            or isinstance(generation, bool)
            or not isinstance(generation, int)
            or generation < 1
        ):
            return None
        return project_id.strip(), generation

    def _on_project_loaded(self, event: ProjectLoaded) -> None:
        if self._disposed:
            return
        scope = self._active_project_scope()
        payload = getattr(event, "payload", {}) or {}
        if (
            scope is None
            or payload.get("project_id") != scope[0]
            or payload.get("activation_generation") != scope[1]
        ):
            return
        # Active-layer selection is transient UI state, not project persistence.
        # A newly loaded project may reuse document/layer IDs, so never carry
        # authoring selection across the project boundary.
        self._active_layer_by_document.clear()
        # ProjectLoaded installs deserialized SLD documents as the persisted
        # baseline. Persistent dirtiness is separately restored by the
        # DocumentManager from each document's modified state.
        self._state.local_view_dirty = False
        self.reconcile_presentation()

    def _on_project_closed(self, _event: ProjectClosed) -> None:
        if self._disposed:
            return
        # A delayed close event must not reset a replacement project's state.
        if self._active_project_scope() is not None:
            return
        self._active_layer_by_document.clear()
        self._state.reset()

    def dispose(self) -> None:
        """Release project observers exactly; retain failed disconnects for retry."""
        self._disposed = True
        failures: list[BaseException] = []
        if self._application is not None:
            event_bus = self._application.event_bus
            remaining: list[tuple[type, object]] = []
            for event_type, callback in reversed(self._project_event_subscriptions):
                try:
                    event_bus.unsubscribe(event_type, callback)
                except BaseException as exc:
                    failures.append(exc)
                    remaining.append((event_type, callback))
            self._project_event_subscriptions = list(reversed(remaining))
        self._active_layer_by_document.clear()
        self._state.reset()
        self._document_activation_handler = None
        self._presentation_refresh_handler = None
        if failures:
            raise BaseExceptionGroup(
                "SLDController project observer teardown failed; cleanup remains retryable.",
                failures,
            )

    @property
    def document_count(self) -> int:
        manager = self.document_manager
        return len(manager) if manager is not None else 0

    def _repair_active_layer_selection(self, document: SLDDocument) -> str | None:
        """Choose the first authorable layer, or clear transient selection if none exists."""
        candidates = sorted(
            (layer for layer in document.layers if layer.visible and not layer.locked),
            key=lambda layer: (layer.order, layer.layer_id),
        )
        if not candidates:
            self._active_layer_by_document.pop(document.document_id, None)
            return None
        layer_id = candidates[0].layer_id
        self._active_layer_by_document[document.document_id] = layer_id
        return layer_id

    @property
    def active_layer_id(self) -> str:
        """Transient authoring layer for the active SLD document."""
        document = self._require_active_document()
        active = self._active_layer_by_document.get(document.document_id)
        if active is not None and any(
            layer.layer_id == active and layer.visible and not layer.locked
            for layer in document.layers
        ):
            return active
        repaired = self._repair_active_layer_selection(document)
        if repaired is None:
            raise RuntimeError("No visible, unlocked SLD layer is available for authoring.")
        return repaired

    def set_active_layer(self, layer_id: str) -> None:
        document = self._require_active_document()
        layer = next((item for item in document.layers if item.layer_id == layer_id), None)
        if layer is None:
            raise KeyError(f"Unknown SLD layer: {layer_id}")
        if layer.locked or not layer.visible:
            raise ValueError("An SLD authoring layer must be visible and unlocked.")
        self._active_layer_by_document[document.document_id] = layer_id

    def _execute_layer_command(self, command: Any) -> None:
        self._require_active_document()
        result = self.application.execute(command)
        if not result.success:
            raise RuntimeError(result.message)
        self._state.mark_dirty()

    def create_layer(self, *, layer_id: str, name: str, opacity: float = 1.0) -> None:
        self._execute_layer_command(CreateSLDLayerCommand(layer_id=layer_id, name=name, opacity=opacity))
        self._active_layer_by_document[self._require_active_document().document_id] = layer_id

    def update_layer(self, layer_id: str, **changes: Any) -> None:
        self._execute_layer_command(UpdateSLDLayerCommand(layer_id=layer_id, **changes))
        document = self._require_active_document()
        selected = self._active_layer_by_document.get(document.document_id)
        if selected == layer_id:
            self._repair_active_layer_selection(document)

    def delete_layer(self, layer_id: str, *, reassign_to: str = "default") -> None:
        self._execute_layer_command(DeleteSLDLayerCommand(layer_id=layer_id, reassign_to=reassign_to))
        document = self._require_active_document()
        if self._active_layer_by_document.get(document.document_id) == layer_id:
            target = next((layer for layer in document.layers if layer.layer_id == reassign_to), None)
            if target is not None and target.visible and not target.locked:
                self._active_layer_by_document[document.document_id] = reassign_to
            else:
                self._repair_active_layer_selection(document)

    def reorder_layers(self, layer_ids: list[str] | tuple[str, ...]) -> None:
        self._execute_layer_command(ReorderSLDLayersCommand(layer_ids=layer_ids))

    def add_node(self, node: SLDNode) -> None:
        document = self._require_active_document()
        layer_id = node.layer_id if node.layer_id != "default" else self.active_layer_id
        if not any(layer.layer_id == layer_id and not layer.locked for layer in document.layers):
            raise ValueError("The target SLD layer is missing or locked.")
        result = self.application.execute(AddSLDNodeCommand(
            node_id=node.node_id,
            equipment_id=node.equipment_id,
            x=node.x,
            y=node.y,
            layer_id=layer_id,
            authoring=None if node.authoring is None else node.authoring.to_dict(),
            core_binding=None if node.core_binding is None else node.core_binding.to_dict(),
        ))
        if not result.success:
            raise RuntimeError(result.message)
        self._state.mark_dirty()

    def preview_recommission_equipment_binding(self, node_id: str) -> Mapping[str, Any]:
        """Return an Application-owned immutable preview; never expose a live Core object."""
        self._require_active_document()
        preview = self.application.preview_sld_equipment_recommission(node_id)
        if preview.get("document_id") != self._require_active_document().document_id:
            raise RuntimeError("The recommission preview belongs to a different active SLD document.")
        return preview

    def recommission_equipment_binding(
        self, node_id: str, *, expected_incarnation_id: str,
        engineer_confirmed: bool, confirmation_note: str,
    ) -> None:
        """Submit an explicit rebind after engineer review of the Core incarnation."""
        document = self._require_active_document()
        node = document.model.get_node_optional(node_id)
        if node is None:
            raise ValueError(f"Unknown SLD node: {node_id!r}.")
        if not node.equipment_id:
            raise ValueError("Only an SLD node with a retained logical equipment ID can be recommissioned.")
        binding = node.core_binding
        if isinstance(binding, Mapping):
            binding = SLDCoreEquipmentBinding.from_dict(binding)
        if binding is None:
            binding = SLDCoreEquipmentBinding(
                equipment_id=node.equipment_id, incarnation_id=None,
                binding_revision=None, qualification="legacy_unqualified",
            )
        if not isinstance(binding, SLDCoreEquipmentBinding):
            raise TypeError("SLD node has an unsupported Core binding representation.")
        if binding.qualification != "legacy_unqualified":
            raise ValueError("Only legacy-unqualified SLD equipment nodes can be recommissioned.")
        result = self.application.execute(
            RecommissionSLDEquipmentBindingCommand(
                node_id=node.node_id, equipment_id=node.equipment_id,
                expected_binding=binding.to_dict(),
                expected_incarnation_id=expected_incarnation_id,
                engineer_confirmed=engineer_confirmed,
                confirmation_note=confirmation_note,
            )
        )
        if not result.success:
            raise RuntimeError(result.message)
        self._state.mark_dirty()

    def set_node_presentation(self, node_id: str, presentation: Any) -> None:
        """Persist a presentation-only symbol change through Application history."""
        self._require_active_document()
        result = self.application.execute(
            SetSLDNodePresentationCommand(
                node_id=node_id,
                presentation=presentation.to_dict()
                if callable(getattr(presentation, "to_dict", None))
                else dict(presentation),
            )
        )
        if not result.success:
            raise RuntimeError(result.message)
        self._state.mark_dirty()

    def set_ct_feeder_root(
        self,
        feeder_id: str,
        root_endpoint: TopologyEndpointReference | None,
    ) -> None:
        """Persist an explicit feeder-root topology endpoint through Application history."""
        self._require_active_document()
        if root_endpoint is not None and not isinstance(root_endpoint, TopologyEndpointReference):
            raise TypeError("root_endpoint must be a canonical TopologyEndpointReference or None.")
        mapping = None if root_endpoint is None else dict(root_endpoint.to_mapping())
        result = self.application.execute(
            SetSLDCTFeederRootCommand(feeder_id=feeder_id, root_endpoint=mapping)
        )
        if not result.success:
            raise RuntimeError(result.message)
        self._state.mark_dirty()

    def ct_feeder_root(self, feeder_id: str) -> TopologyEndpointReference | None:
        """Return the persisted explicit root anchor for one feeder, if configured."""
        self._require_active_document()
        if not isinstance(feeder_id, str) or not feeder_id.strip():
            raise ValueError("feeder_id must be a non-empty string.")
        roots = self.application.sld_service.document.get_metadata("ct_feeder_roots", {})
        if not isinstance(roots, Mapping):
            raise RuntimeError("Persisted CT feeder-root registry is malformed.")
        raw = roots.get(feeder_id.strip())
        return None if raw is None else TopologyEndpointReference.from_mapping(raw)

    def resolve_ct_feeder_sequence(self, feeder_id: str):
        """Resolve the persisted feeder root against the active Core topology."""
        root = self.ct_feeder_root(feeder_id)
        if root is None:
            raise ValueError(f"CT feeder {feeder_id!r} has no explicitly authored root endpoint.")
        return self.application.resolve_ct_feeder_sequence(root)

    def set_node_properties(self, node_id: str, properties: Dict[str, Any]) -> None:
        self._require_active_document()
        result = self.application.execute(SetSLDNodePropertiesCommand(node_id=node_id, properties=properties))
        if not result.success:
            raise RuntimeError(result.message)
        self._state.mark_dirty()

    def set_annotation_blocks(self, annotation_blocks: list[dict[str, Any]]) -> None:
        """Persist annotation edits through Application history on their owning layers.

        New blocks without an explicit layer inherit the active authoring layer.
        Existing blocks retain their current layer when callers submit legacy
        payloads without layer_id. Locked-layer content is immutable, including
        deletion through this full-replacement API.
        """
        document = self._require_active_document()
        if not isinstance(annotation_blocks, list):
            raise TypeError("annotation_blocks must be supplied as a list.")
        existing = {block.block_id: block for block in document.annotation_blocks}
        proposed: list[dict[str, Any]] = []
        proposed_ids: set[str] = set()
        # Do not silently redirect authoring when the engineer's selected
        # layer has become locked/hidden. Recovery is appropriate for stale
        # or deleted layer IDs, not for an explicitly selected non-authorable
        # layer whose contents must remain protected.
        selected_layer_id = self._active_layer_by_document.get(document.document_id)
        selected_layer = next(
            (layer for layer in document.layers if layer.layer_id == selected_layer_id),
            None,
        )
        if selected_layer is not None and (selected_layer.locked or not selected_layer.visible):
            raise ValueError(
                f"Cannot author annotation content on SLD layer {selected_layer.layer_id!r}: "
                "the selected layer is locked or hidden."
            )
        active_layer_id = self.active_layer_id
        layers = {layer.layer_id: layer for layer in document.layers}
        for value in annotation_blocks:
            if callable(getattr(value, "to_dict", None)):
                payload = value.to_dict()
            elif isinstance(value, dict):
                payload = dict(value)
            else:
                raise TypeError("Each annotation block must be a mapping or SLDAnnotationBlock.")
            # Accept the compact authoring payload emitted by the annotation
            # editor. SLDAnnotationBlock.from_dict validates the canonical
            # persisted shape, so materialize its documented presentation
            # defaults here rather than rejecting otherwise valid new blocks.
            payload.setdefault("visible", True)
            payload.setdefault("offset_x", 70.0)
            payload.setdefault("offset_y", -20.0)
            payload.setdefault("quadrant", "custom")
            block_id = payload.get("block_id")
            if not isinstance(block_id, str) or not block_id.strip():
                raise ValueError("Annotation block requires a non-empty block_id.")
            if block_id in proposed_ids:
                raise ValueError("Duplicate SLD annotation block ID: " + block_id)
            proposed_ids.add(block_id)
            current = existing.get(block_id)
            if "layer_id" not in payload:
                payload["layer_id"] = (
                    current.layer_id if current is not None else active_layer_id
                )
            elif current is None and payload["layer_id"] == "default":
                # Match equipment/wire authoring: Default means the current
                # authoring layer for newly created visual objects.
                payload["layer_id"] = active_layer_id
            normalized = SLDAnnotationBlock.from_dict(payload)
            payload = normalized.to_dict()
            layer = layers.get(normalized.layer_id)
            if layer is None:
                raise ValueError("Annotation block references an unknown SLD layer.")
            if layer.locked:
                unchanged = current is not None and normalized == current
                if not unchanged:
                    raise ValueError("Cannot create, edit, move, or remove annotation content on a locked SLD layer.")
            proposed.append(payload)
        removed_locked = [
            block.block_id for block in document.annotation_blocks
            if block.layer_id in layers and layers[block.layer_id].locked
            and block.block_id not in proposed_ids
        ]
        if removed_locked:
            raise ValueError(
                "Cannot remove annotation content from locked SLD layer(s): "
                + ", ".join(sorted(removed_locked))
            )
        result = self.application.execute(
            SetSLDAnnotationBlocksCommand(annotation_blocks=proposed)
        )
        if not result.success:
            raise RuntimeError(result.message)
        self._state.mark_dirty()

    def set_node_position(self, node_id: str, x: float, y: float) -> None:
        self._require_active_document()
        result = self.application.execute(SetSLDNodePositionCommand(node_id=node_id, x=x, y=y))
        if not result.success:
            raise RuntimeError(result.message)
        self._state.mark_dirty()

    def arrange_nodes(self, object_ids: tuple[str, ...] | list[str] | None = None) -> tuple:
        document = self._require_active_document()
        ids = tuple(node.node_id for node in document.model.nodes) if object_ids is None else tuple(object_ids)
        for node_id in ids:
            if not document.model.has_node(node_id):
                raise KeyError(node_id)
        placements = self._projection_manager.arrange(ids)
        for placement in placements:
            self.set_node_position(placement.object_id, placement.x, placement.y)
        return placements

    def replace_selected_branch_model(
        self, *, connection_id: str, replacement_type: str, parameters: Mapping[str, Any],
    ) -> Any:
        """Replace a selected SLD Line/Cable using explicit target-model parameters."""
        document = self._require_active_document()
        identity = str(connection_id).strip()
        if not identity:
            raise ValueError("connection_id is required.")
        connection = document.model.get_connection_optional(identity)
        if connection is None:
            raise KeyError(f"SLD branch connection {identity!r} is not present in the active document.")
        properties = connection.properties
        current = str(properties.get("connection_kind", "")).strip().upper()
        replacement = str(replacement_type).strip().lower()
        if current not in {"LINE", "CABLE"}:
            raise ValueError("Only a selected Line or Cable branch can be replaced.")
        if replacement not in {"line", "cable"} or replacement.upper() == current:
            raise ValueError("Choose the opposite branch model type: Line or Cable.")
        source = _core_endpoint(connection.source_endpoint)
        target = _core_endpoint(connection.target_endpoint)
        result = self._require_application().execute(ReplaceBranchModelCommand(
            branch_id=identity, expected_type=current.lower(), replacement_type=replacement,
            endpoint_from=source, endpoint_to=target, parameters=dict(parameters),
        ))
        if not result.success:
            raise RuntimeError(result.message)
        self._state.mark_dirty()
        refresh = self._presentation_refresh_handler
        if callable(refresh):
            refresh()
        return result

    def replace_selected_simple_wire(
        self,
        *,
        connection_id: str,
        replacement_type: str,
        branch_id: str,
        parameters: Mapping[str, Any],
        name: str = "",
    ) -> Any:
        """Replace one selected committed Simple Wire through the Application command boundary."""
        document = self._require_active_document()
        identity = str(connection_id).strip()
        if not identity:
            raise ValueError("connection_id is required.")
        connection = document.model.get_connection_optional(identity)
        if connection is None:
            matches = tuple(
                item for item in document.model.connections
                if str(item.properties.get("core_connection_id") or "") == identity
            )
            connection = matches[0] if len(matches) == 1 else None
        if connection is None:
            raise KeyError(f"SLD Simple Wire presentation {identity!r} is not present in the active document.")

        properties = connection.properties
        if str(properties.get("connection_kind", "")).strip().upper() != "SIMPLE_WIRE":
            raise ValueError("Selected SLD connection is not a Simple Wire projection.")
        if str(properties.get("lifecycle_state", "BOUND")).strip().upper() != "BOUND":
            raise ValueError("Only a BOUND committed Simple Wire can be replaced.")
        core_connection_id = str(properties.get("core_connection_id") or "").strip()
        if not core_connection_id:
            raise ValueError("Selected Simple Wire presentation has no canonical Core connection identity.")

        layer = next((item for item in document.layers if item.layer_id == connection.layer_id), None)
        if layer is None or layer.locked:
            raise ValueError("Cannot replace a Simple Wire on a missing or locked SLD layer.")

        source = _core_endpoint(connection.source_endpoint)
        target = _core_endpoint(connection.target_endpoint)
        source_topology = (
            TopologyEndpointReference.from_bus(source)
            if source.is_bus
            else TopologyEndpointReference.from_terminal(source)
        )
        target_topology = (
            TopologyEndpointReference.from_bus(target)
            if target.is_bus
            else TopologyEndpointReference.from_terminal(target)
        )
        route = connection.route.to_dict() if connection.route is not None else None
        result = self._require_application().execute(ReplaceCommittedSimpleWireCommand(
            connection_id=core_connection_id,
            endpoint_a=source_topology,
            endpoint_b=target_topology,
            branch_kind=replacement_type,
            branch_id=branch_id,
            parameters=dict(parameters),
            name=name,
            presentation_route=route,
            presentation_layer_id=connection.layer_id,
        ))
        if not result.success:
            raise RuntimeError(result.message)

        self._state.deselect_connection(connection.connection_id)
        self._state.mark_dirty()
        self._refresh_presentation()
        return result

    def remove_node(self, node_id: str) -> SLDNode:
        """Remove only the persistent SLD representation identified by ``node_id``.

        This method intentionally does not infer or initiate Core-equipment deletion.
        A future coordinated engineer-deletion intent must enter the Application as
        a dedicated compound command and is not implied by SLD node removal.
        """
        document = self._require_active_document()
        node = document.model.get_node(node_id)
        result = self.application.execute(RemoveSLDNodeCommand(node_id=node_id))
        if not result.success:
            raise RuntimeError(result.message)
        self._state.deselect_node(node_id)
        self._state.mark_dirty()
        return node

    def delete_selection(self) -> bool:
        """Delete a mixed semantic SLD selection through one document-scoped Application transaction."""
        document = self._require_active_document()
        application = self._require_application()
        node_ids = tuple(sorted(str(value) for value in self._state.selected_node_ids))
        selected_connection_ids = tuple(sorted(str(value) for value in self._state.selected_connection_ids))
        if not node_ids and not selected_connection_ids:
            return False

        network = application.read_network()
        elements = {str(item.object_id): item for item in network.elements}
        wires = {str(item.connection_id): item for item in network.simple_wires}
        draft_data = application.read_draft_network(document.document_id)
        draft_data = draft_data if isinstance(draft_data, Mapping) else {}
        draft_equipment = {
            str(item.get("draft_id", "")): item
            for item in draft_data.get("equipment", ()) if isinstance(item, Mapping)
        }
        draft_connections = {
            str(item.get("connection_id", "")): item
            for item in draft_data.get("connections", ()) if isinstance(item, Mapping)
        }

        # Give the engineer early, all-or-nothing feedback before composing a
        # destructive batch. Application SLDService lock preflight remains the
        # authoritative final guard for every committed mutation.
        locked_layer_ids = {
            str(layer.layer_id) for layer in document.layers if bool(layer.locked)
        }

        def reject_locked(layer_id: Any, identity: str) -> None:
            normalized = str(layer_id or "default")
            if normalized in locked_layer_ids:
                raise ValueError(
                    f"Cannot delete {identity!r}: SLD layer {normalized!r} is locked. "
                    "Unlock the layer or move the object to an editable layer."
                )

        for selected_id in node_ids:
            node = document.model.get_node_optional(selected_id)
            if node is None:
                by_equipment = getattr(document.model, "get_node_by_equipment_id_optional", None)
                node = by_equipment(selected_id) if callable(by_equipment) else None
            if node is not None:
                reject_locked(node.layer_id, selected_id)
                for connection in document.model.connections:
                    if (
                        connection.source_node_id == node.node_id
                        or connection.target_node_id == node.node_id
                    ):
                        reject_locked(connection.layer_id, connection.connection_id)
                for block in document.annotation_blocks:
                    if block.node_id == node.node_id:
                        reject_locked(block.layer_id, block.block_id)
                continue

            draft_item = draft_equipment.get(selected_id)
            if draft_item is not None:
                reject_locked(draft_item.get("layer_id", "default"), selected_id)
                for draft_connection in draft_connections.values():
                    attached = any(
                        isinstance(draft_connection.get(endpoint_name), Mapping)
                        and draft_connection[endpoint_name].get("scope") == "draft"
                        and str(draft_connection[endpoint_name].get("object_id", "")).strip() == selected_id
                        for endpoint_name in ("source", "target")
                    )
                    if attached:
                        reject_locked(
                            draft_connection.get("layer_id", "default"),
                            str(draft_connection.get("connection_id", "")),
                        )

        for selected_id in selected_connection_ids:
            connection = document.model.get_connection_optional(selected_id)
            if connection is None:
                matches = tuple(
                    item for item in document.model.connections
                    if str(item.properties.get("core_connection_id") or "") == selected_id
                    or str(item.properties.get("draft_connection_id") or "") == selected_id
                )
                connection = matches[0] if len(matches) == 1 else None
            if connection is not None:
                reject_locked(connection.layer_id, selected_id)
            elif selected_id in draft_connections:
                reject_locked(
                    draft_connections[selected_id].get("layer_id", "default"),
                    selected_id,
                )

        commands: list[Any] = []
        command_keys: set[tuple[str, str]] = set()
        selected_core_equipment: set[str] = set()
        selected_draft_equipment: set[str] = set()

        def append(command: Any, identity: str) -> None:
            key = (command.command_type, identity)
            if key not in command_keys:
                command_keys.add(key)
                commands.append(command)

        def endpoint_equipment_id(endpoint: Any) -> str | None:
            if hasattr(endpoint, "to_mapping"):
                endpoint = endpoint.to_mapping()
            elif hasattr(endpoint, "to_dict"):
                endpoint = endpoint.to_dict()
            if not isinstance(endpoint, Mapping):
                return None
            if str(endpoint.get("kind", "")).strip().lower() not in {"terminal", "bus"}:
                return None
            reference = endpoint.get("endpoint", endpoint)
            if not isinstance(reference, Mapping):
                return None
            value = str(reference.get("object_id", "")).strip()
            return value or None

        for node_id in node_ids:
            node = document.model.get_node_optional(node_id)
            if node is None:
                by_equipment = getattr(document.model, "get_node_by_equipment_id_optional", None)
                node = by_equipment(node_id) if callable(by_equipment) else None
            if node is None:
                if node_id in elements:
                    element_type = str(elements[node_id].element_type).strip().upper()
                    append(create_equipment_delete_command(element_type, node_id), node_id)
                    selected_core_equipment.add(node_id)
                    continue
                if node_id in draft_equipment:
                    append(RemoveDraftEquipmentCommand(draft_id=node_id, document_id=document.document_id), node_id)
                    selected_draft_equipment.add(node_id)
                    continue
                raise KeyError(f"Selected SLD node {node_id!r} is no longer in the active document or DraftNetwork.")
            equipment_id = str(node.equipment_id or "").strip()
            if equipment_id and equipment_id in elements:
                element_type = str(elements[equipment_id].element_type).strip().upper()
                append(create_equipment_delete_command(element_type, equipment_id), equipment_id)
                selected_core_equipment.add(equipment_id)
                continue
            properties = node.properties if isinstance(node.properties, Mapping) else {}
            draft_id = str(properties.get("draft_id") or properties.get("draft_equipment_id") or "").strip()
            if draft_id and draft_id in draft_equipment:
                append(RemoveDraftEquipmentCommand(draft_id=draft_id, document_id=document.document_id), draft_id)
                selected_draft_equipment.add(draft_id)
                continue
            if equipment_id:
                raise ValueError(f"Selected SLD node {node_id!r} references unresolved equipment {equipment_id!r}.")
            # Node removal is intentionally not a cascading presentation delete.
            # Include every attached engineer-owned SLD-only connection as an
            # explicit child so Application can preflight and order the whole
            # dependency-closed deletion before any mutation.
            for attached in document.model.connections:
                if attached.source_node_id != node.node_id and attached.target_node_id != node.node_id:
                    continue
                attached_properties = attached.properties
                if (
                    attached_properties.get("core_connection_id")
                    or attached_properties.get("projection_source") is not None
                    or attached_properties.get("connection_kind") == "SIMPLE_WIRE"
                    or attached_properties.get("orphaned_from_core_connection_id")
                    or attached_properties.get("presentation_owner") != "engineer"
                ):
                    raise ValueError(
                        f"Cannot delete SLD-only node {node.node_id!r}: attached connection "
                        f"{attached.connection_id!r} is not an independently deletable engineer connection."
                    )
                append(
                    RemoveSLDConnectionCommand(connection_id=attached.connection_id),
                    attached.connection_id,
                )
            append(RemoveSLDNodeCommand(node_id=node_id), node_id)

        for selected_id in selected_connection_ids:
            connection = document.model.get_connection_optional(selected_id)
            if connection is None and selected_id in draft_connections:
                append(RemoveDraftConnectionCommand(connection_id=selected_id, document_id=document.document_id), selected_id)
                continue
            if connection is None:
                matches = tuple(
                    item for item in document.model.connections
                    if str(item.properties.get("core_connection_id") or "") == selected_id
                    or str(item.properties.get("draft_connection_id") or "") == selected_id
                )
                if len(matches) != 1:
                    raise KeyError(
                        f"Selected connection {selected_id!r} does not resolve in the active SLD document."
                    )
                connection = matches[0]
            properties = connection.properties
            core_id = str(properties.get("core_connection_id") or "").strip()
            draft_id = str(properties.get("draft_connection_id") or "").strip()
            connection_kind = str(properties.get("connection_kind", "")).strip().upper()
            if connection_kind in {"LINE", "CABLE"}:
                if not core_id or core_id not in elements:
                    raise ValueError(
                        f"Selected {connection_kind} presentation {connection.connection_id!r} "
                        "has no resolvable canonical Core branch identity."
                    )
                core_element_type = str(elements[core_id].element_type).strip().upper()
                if core_element_type != connection_kind:
                    raise ValueError(
                        f"Selected {connection_kind} presentation {connection.connection_id!r} "
                        f"does not match Core element type {core_element_type!r}."
                    )
                append(create_equipment_delete_command(core_element_type, core_id), core_id)
                selected_core_equipment.add(core_id)
            elif connection_kind == "SIMPLE_WIRE" or core_id:
                if not core_id or core_id not in wires:
                    raise ValueError(
                        f"Selected Core-backed connection {connection.connection_id!r} has no resolvable Simple Wire identity."
                    )
                append(RemoveSimpleWireConnectionCommand(connection_id=core_id), core_id)
            elif draft_id or connection.connection_id in draft_connections:
                identity = draft_id or connection.connection_id
                if identity not in draft_connections:
                    raise ValueError(f"Selected DraftNetwork connection {identity!r} is stale.")
                append(RemoveDraftConnectionCommand(connection_id=identity, document_id=document.document_id), identity)
            else:
                append(RemoveSLDConnectionCommand(connection_id=connection.connection_id), connection.connection_id)

        for equipment_id in selected_core_equipment:
            for wire_id, wire in wires.items():
                if equipment_id in {
                    endpoint_equipment_id(wire.endpoint_a),
                    endpoint_equipment_id(wire.endpoint_b),
                }:
                    append(RemoveSimpleWireConnectionCommand(connection_id=wire_id), wire_id)

        for draft_id in selected_draft_equipment:
            for connection_id, item in draft_connections.items():
                attached = any(
                    isinstance(item.get(endpoint_name), Mapping)
                    and item[endpoint_name].get("scope") == "draft"
                    and str(item[endpoint_name].get("object_id", "")).strip() == draft_id
                    for endpoint_name in ("source", "target")
                )
                if attached:
                    append(
                        RemoveDraftConnectionCommand(connection_id=connection_id, document_id=document.document_id),
                        connection_id,
                    )

        if not commands:
            return False
        result = application.execute(
            DeleteSelectionBatchCommand(commands=tuple(commands), document_id=document.document_id)
        )
        if not result.success:
            raise RuntimeError(result.message)
        self._state.clear_selection()
        self._state.mark_dirty()
        return True
    def read_instrumentation_wiring_projection(self):
        """Project canonical physical wiring onto the active SLD document nodes.

        The returned value is a detached presentation snapshot. This method
        does not add SLDConnection records, mutate Core topology, or persist
        duplicate cable/wire identity in the document.
        """
        document = self._require_active_document()
        from .instrumentation_wiring_projection import SLDInstrumentationWiringAdapter

        read_model = self.application.read_instrumentation_wiring()
        return SLDInstrumentationWiringAdapter().project(
            read_model, document.model,
            route_overrides=document.instrumentation_wiring_routes(),
        )

    def add_connection(self, connection: SLDConnection) -> None:
        self._require_active_document()
        document = self._require_active_document()
        layer_id = connection.layer_id if connection.layer_id != "default" else self.active_layer_id
        if not any(layer.layer_id == layer_id and not layer.locked for layer in document.layers):
            raise ValueError("The target SLD layer is missing or locked.")
        result = self.application.execute(AddSLDConnectionCommand(
            connection_id=connection.connection_id,
            source_node_id=connection.source_node_id,
            target_node_id=connection.target_node_id,
            source_endpoint=None if connection.source_endpoint is None else connection.source_endpoint.to_dict(),
            target_endpoint=None if connection.target_endpoint is None else connection.target_endpoint.to_dict(),
            source_reference=None if connection.source_reference is None else connection.source_reference.to_dict(),
            target_reference=None if connection.target_reference is None else connection.target_reference.to_dict(),
            intent=None if connection.intent is None else connection.intent.to_dict(),
            core_binding=None if connection.core_binding is None else connection.core_binding.to_dict(),
            connection_kind=connection.properties.get("connection_kind"),
            core_connection_id=connection.properties.get("core_connection_id"),
            presentation_owner=connection.properties.get("presentation_owner") or "engineer",
            projection_source=connection.properties.get("projection_source"),
            route=connection.route.to_dict(),
            layer_id=layer_id,
        ))
        if not result.success:
            raise RuntimeError(result.message)
        self._state.mark_dirty()

    def set_instrumentation_terminal_block_layout(
        self,
        block_id: str,
        *,
        offset_x: float,
        offset_y: float,
        visible: bool = True,
    ) -> None:
        """Persist one terminal-block SLD layout after canonical identity resolution."""
        document = self._require_active_document()
        read_model = self.application.read_instrumentation_wiring()
        matches = tuple(item for item in read_model.terminal_blocks if str(item.get("id", "")) == block_id)
        if len(matches) != 1:
            raise ValueError("Terminal-block layout target is not uniquely present in the active Application inventory.")
        panel_id = str(matches[0].get("panel_id", ""))
        panel_nodes = tuple(node for node in document.model.nodes if node.equipment_id == panel_id)
        if len(panel_nodes) != 1:
            raise ValueError("Terminal-block layout requires exactly one panel node in the active SLD document.")
        document.set_instrumentation_terminal_block_layout(
            block_id, offset_x=offset_x, offset_y=offset_y, visible=visible,
        )
        self._state.mark_dirty()
        self._refresh_presentation()

    def clear_instrumentation_terminal_block_layout(self, block_id: str) -> None:
        """Restore the default panel-relative layout for one terminal block."""
        document = self._require_active_document()
        read_model = self.application.read_instrumentation_wiring()
        matches = tuple(item for item in read_model.terminal_blocks if str(item.get("id", "")) == block_id)
        if len(matches) != 1:
            raise ValueError("Terminal-block layout target is not uniquely present in the active Application inventory.")
        panel_id = str(matches[0].get("panel_id", ""))
        panel_nodes = tuple(node for node in document.model.nodes if node.equipment_id == panel_id)
        if len(panel_nodes) != 1:
            raise ValueError("Terminal-block layout requires exactly one panel node in the active SLD document.")
        document.clear_instrumentation_terminal_block_layout(block_id)
        self._state.mark_dirty()
        self._refresh_presentation()

    def set_instrumentation_wiring_route(
        self,
        carrier_kind: str,
        carrier_id: str,
        segment_index: int,
        points: tuple[tuple[float, float], ...] | list[tuple[float, float]],
    ) -> None:
        """Persist SLD-only physical route geometry for a canonical carrier segment."""
        document = self._require_active_document()
        # Re-read the Application inventory and resolve the requested carrier
        # identity before accepting presentation geometry.
        projection = self.read_instrumentation_wiring_projection()
        match = next((
            segment for segment in projection.segments
            if segment.carrier_kind == carrier_kind
            and segment.carrier_id == carrier_id
            and segment.segment_index == segment_index
        ), None)
        if match is None:
            raise ValueError("Physical wiring route target is not present in the active Application projection.")
        document.set_instrumentation_wiring_route(carrier_kind, carrier_id, segment_index, points)
        self._state.mark_dirty()

    def clear_instrumentation_wiring_route(
        self, carrier_kind: str, carrier_id: str, segment_index: int,
    ) -> None:
        """Return one physical segment to automatic presentation routing."""
        document = self._require_active_document()
        projection = self.read_instrumentation_wiring_projection()
        if not any(
            segment.carrier_kind == carrier_kind
            and segment.carrier_id == carrier_id
            and segment.segment_index == segment_index
            for segment in projection.segments
        ):
            raise ValueError("Physical wiring route target is not present in the active Application projection.")
        document.clear_instrumentation_wiring_route(carrier_kind, carrier_id, segment_index)
        self._state.mark_dirty()

    def set_connection_route(
        self,
        connection_id: str,
        points: tuple[tuple[float, float], ...] | list[tuple[float, float]],
        *,
        routing_mode: str = "manual",
        core_connection_id: str | None = None,
    ) -> None:
        document = self._require_active_document()
        if core_connection_id is not None:
            connection = document.model.get_connection(connection_id)
            bound_core_id = connection.properties.get("core_connection_id")
            if bound_core_id != core_connection_id:
                raise ValueError(
                    "SLD route edit rejected because the presentation connection "
                    "is not bound to the requested Core connection identity."
                )
        result = self.application.execute(SetSLDConnectionRouteCommand(
            connection_id=connection_id,
            route={"routing_mode": routing_mode, "ownership": "engineer", "points": [list(point) for point in points]},
        ))
        if not result.success:
            raise RuntimeError(result.message)
        self._state.mark_dirty()

    def remove_connection(self, connection_id: str) -> SLDConnection:
        document = self._require_active_document()
        connection = document.model.get_connection(connection_id)
        if connection.properties.get("connection_kind") == "SIMPLE_WIRE":
            from .simple_wire_selection import delete_selected_simple_wire
            result = delete_selected_simple_wire(self.application, connection_id)
        else:
            result = self.application.execute(RemoveSLDConnectionCommand(connection_id=connection_id))
        if not result.success:
            raise RuntimeError(result.message)
        self._state.deselect_connection(connection_id)
        self._state.mark_dirty()
        return connection

    def select_node(self, node_id: str, *, additive: bool = False) -> None:
        """Update transient SLD selection only; selection is not deletion intent."""
        document = self._require_active_document()
        if not document.model.has_node(node_id):
            raise KeyError(node_id)
        self._state.select_node(node_id, additive=additive)

    def select_connection(self, connection_id: str, *, additive: bool = False) -> None:
        document = self._require_active_document()
        if not document.model.has_connection(connection_id):
            raise KeyError(connection_id)
        self._state.select_connection(connection_id, additive=additive)

    def clear_selection(self) -> None:
        self._state.clear_selection()

    def mark_clean(self) -> None:
        document = self.active_document
        if document is not None:
            document.mark_clean()
        self._state.mark_clean()

    def get_state(self) -> Dict[str, Any]:
        return {
            "active_document_id": self._state.active_document_id,
            "selected_node_ids": tuple(sorted(self._state.selected_node_ids)),
            "selected_connection_ids": tuple(sorted(self._state.selected_connection_ids)),
            "active_tool_id": self._state.active_tool_id,
            "interaction_mode": self._state.interaction_mode,
            "local_view_dirty": self._state.local_view_dirty,
        }

    def _require_workspace_lifecycle(self) -> ProjectWorkspaceLifecycle:
        if self._workspace_lifecycle is None:
            raise RuntimeError("SLDController requires the canonical ProjectWorkspaceLifecycle.")
        return self._workspace_lifecycle

    def _require_application(self) -> Application:
        if self._application is None:
            raise RuntimeError("SLDController requires an Application for persistent mutations.")
        return self._application

    def _require_active_document(self) -> SLDDocument:
        document = self.active_document
        if document is None:
            raise RuntimeError("No active SLD document")
        return document
