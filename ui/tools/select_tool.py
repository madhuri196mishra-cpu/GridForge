# ============================================================
# GridForge V2
# File: ui/tools/select_tool.py
# Purpose: Canonical SLD selection, box-selection, and drag-move.
# Author: Subhendu Mishra
# ============================================================

from __future__ import annotations

from typing import Any, Optional, Tuple
from math import cos, isfinite, radians, sin

from core.application.commands.sld_commands import SetSLDNodePositionsCommand, SetSLDNodeTransformsCommand
from core.application.errors import ApplicationError
from core.application.commands.draft_commands import UpdateDraftEquipmentCommand, ReconnectDraftConnectionCommand
from core.application.commands.simple_wire_commands import ReconnectSimpleWireConnectionCommand
from core.application.draft.network import DraftEndpointReference
from core.network import TopologyEndpointReference
from core.application.commands.selection_commands import MoveSelectionBatchCommand
from ui.equipment.symbol.symbol_base import SymbolBase
from core.application.services.insertion_contract import INSERTION_CONTRACTS
from .electrical_insertion_tool import ElectricalInsertionTool
from .wire_tool import WireTool
from ui.core.qt import QPointF, QRectF, QPainterPath
from ui.core.snap_system import SnapIntent, SnapType
from ui.canvas.canvas_hit import CanvasHitKind, CanvasHitTarget
from ui.sld.items.sld_connection_item import SLDConnectionItem
from .tool_base import ToolBase
from .tool_settings import ToolSettings


class SelectTool(ToolBase):
    """Canonical transient SLD selection and presentation-move tool."""

    TOOL_ID = "select"
    SHIFT_MODIFIER = 0x02000000
    CTRL_MODIFIER = 0x04000000
    META_MODIFIER = 0x10000000
    ALT_MODIFIER = 0x08000000
    DRAG_TOLERANCE = 3.0

    def __init__(self, controller: Any, application: Any, selection_manager: Any, snap_system: Any, preview_layer: Any = None) -> None:
        super().__init__(controller=controller, application=application,
                         selection_manager=selection_manager, snap_system=snap_system)
        self._drag_tolerance = self.DRAG_TOLERANCE
        self._pressed_object_id: Any = None
        self._pressed_scene_position: Optional[Tuple[float, float]] = None
        self._dragging = False
        self._insertion_active = False
        self._insertion_tool: ElectricalInsertionTool | None = None
        self._insertion_target: dict[str, Any] | None = None
        self._original_drag_position: Tuple[float, float] | None = None
        self._pressed_hit = CanvasHitTarget.none()
        self._route_edit_item: Any | None = None
        self._route_edit_bend_index: int | None = None
        self._route_edit_position: Tuple[float, float] | None = None
        self._grab_mode = False
        self._grab_axis: str | None = None
        self._rotation_pivot: Tuple[float, float] | None = None
        self._pivot_pick_pending = False
        self._terminal_block_drag_item: Any | None = None
        self._terminal_block_drag_origin: Tuple[float, float] | None = None
        self._selected_draft_wire_hit: CanvasHitTarget | None = None
        self._reconnect_armed = False
        self._reconnect_end: str | None = None
        self._reconnect_project_id: str | None = None
        self._reconnect_activation_generation: int | None = None
        self._reconnect_document_id: str | None = None
        self._reconnect_preview_owner = f"draft-wire-reconnect:{id(self)}"
        self._reconnect_preview_layer = preview_layer or getattr(controller, "preview_layer", None)
        self._pressed_mutation_blocked: tuple[str, str] | None = None
        self._lock_feedback_reported = False
        self._multi_selection_insertion_notice_reported = False

    @property
    def tool_id(self) -> str:
        return self.TOOL_ID

    @property
    def name(self) -> str:
        return "Select"

    @property
    def description(self) -> str:
        return "Select, box-select, and drag-move SLD objects."

    def apply_settings(self, settings: ToolSettings) -> None:
        super().apply_settings(settings)
        self._drag_tolerance = float(settings.get("drag_tolerance", self.DRAG_TOLERANCE))

    def on_activate(self) -> None:
        self._reconnect_armed = False
        self._reconnect_end = None
        self._reconnect_project_id = None
        self._reconnect_activation_generation = None
        self._reconnect_document_id = None
        self._selected_draft_wire_hit = None
        self._clear_draft_wire_reconnect_preview()
        self._clear_pointer_state()
        self._grab_mode = False
        self._grab_axis = None
        self._rotation_pivot = None
        self._pivot_pick_pending = False

    def on_deactivate(self) -> None:
        self._cancel_transient_insertion()
        self._clear_draft_wire_reconnect_preview()
        self._reconnect_armed = False
        self._reconnect_end = None
        self._reconnect_project_id = None
        self._reconnect_activation_generation = None
        self._reconnect_document_id = None
        self._selected_draft_wire_hit = None
        self._clear_pointer_state()
        self._grab_mode = False
        self._grab_axis = None
        self._rotation_pivot = None
        self._pivot_pick_pending = False

    def on_mouse_press(self, event: Any) -> bool:
        self._ensure_active()
        if self._reconnect_armed and not self._reconnect_context_is_current():
            self._invalidate_reconnect_context()
            return True
        if getattr(self, "_reconnect_end", None) is not None:
            return self._commit_draft_wire_reconnect(event)
        if getattr(self, "_reconnect_armed", False):
            # Keep the selected draft wire stable while the user chooses which
            # endpoint to replace. A pointer click here must not fall through
            # into ordinary selection and discard the reconnect target.
            self._report_reconnect_status(
                "Reconnect mode: press S for the source end or T for the target end; Escape cancels."
            )
            return True
        self._pressed_hit = self._event_presentation_hit(event)
        self._pressed_mutation_blocked = self._locked_layer_for_hit(self._pressed_hit)
        self._lock_feedback_reported = False
        if self._pressed_hit.kind != CanvasHitKind.SIMPLE_WIRE_SEGMENT:
            self._selected_draft_wire_hit = None
        self._pressed_object_id = self._selection_object_id(self._pressed_hit, event)
        self._pressed_scene_position = self._xy(self._event_scene_position(event))
        self._dragging = False
        self._route_edit_item = None
        self._route_edit_bend_index = None
        self._route_edit_position = None
        self._terminal_block_drag_item = None
        self._terminal_block_drag_origin = None
        if (
            self._pressed_hit.kind == CanvasHitKind.TERMINAL
            and self._pressed_hit.terminal_kind == "terminal_block"
        ):
            self._terminal_block_drag_item = self._terminal_block_annotation_item(
                self._pressed_hit.object_id
            )
            if self._terminal_block_drag_item is not None:
                begin_drag = getattr(
                    self._terminal_block_drag_item, "begin_drag", None
                )
                if callable(begin_drag):
                    begin_drag()
                position = self._terminal_block_drag_item.pos()
                self._terminal_block_drag_origin = (
                    float(position.x()), float(position.y())
                )
        modifiers = self._event_modifiers(event)

        if self._pivot_pick_pending:
            self._rotation_pivot = self._pressed_scene_position
            self._pivot_pick_pending = False
            return True
        if self._grab_mode:
            if not self._selected_transform_nodes():
                self._grab_mode = False
                self._grab_axis = None
                self._clear_pointer_state()
                return False
            return True

        if self._pressed_hit.kind == CanvasHitKind.SIMPLE_WIRE_SEGMENT:
            has_draft_identity = self._pressed_hit.draft_connection_id is not None
            has_core_identity = self._pressed_hit.core_connection_id is not None
            self._selected_draft_wire_hit = (
                self._pressed_hit if has_draft_identity != has_core_identity else None
            )
            connection_selection_id = (
                self._pressed_hit.core_connection_id
                or self._pressed_hit.draft_connection_id
            )
            if connection_selection_id is not None:
                self._handle_connection_click(connection_selection_id, modifiers)
                self._capture_route_edit_target(self._pressed_hit)
            return True

        if self._pressed_hit.kind == CanvasHitKind.CONNECTION:
            core_connection_id = self._pressed_hit.core_connection_id
            if core_connection_id is not None:
                self._handle_connection_click(core_connection_id, modifiers)
            return True

        if self._pressed_hit.kind == CanvasHitKind.TERMINAL:
            if self._pressed_object_id is not None:
                self._handle_terminal_click(self._pressed_object_id, modifiers)
            return True

        if self._pressed_object_id is None:
            if not self._has_additive_modifier(modifiers) and not self._has_toggle_modifier(modifiers):
                self.get_selection_manager().clear()
        else:
            self._handle_node_click(self._pressed_object_id, modifiers)
        return True

    def on_mouse_double_click(self, event: Any) -> bool:
        """Insert a route bend on an uncommitted Simple Wire without creating Core topology."""
        self._ensure_active()
        if self._reconnect_armed:
            # Reconnect owns pointer gestures until commit or Escape. Do not
            # let a double-click fall through into the independent bend editor.
            return True
        hit = self._event_presentation_hit(event)
        if hit.kind != CanvasHitKind.SIMPLE_WIRE_SEGMENT or hit.closest_point is None:
            return False
        locked = self._locked_layer_for_hit(hit)
        if locked is not None:
            self._report_locked_mutation(*locked)
            return True
        is_draft = hit.draft_connection_id is not None
        if not is_draft and hit.route_ownership != "engineer":
            return False
        item = self._connection_item_for_hit(hit)
        if item is None:
            return False
        insert = getattr(item, "insert_bend", None)
        if not callable(insert):
            return False
        insert(
            len(hit.route_points) if hit.segment_index is None else min(
                hit.segment_index, len(hit.route_points)
            ),
            hit.closest_point[0],
            hit.closest_point[1],
        )
        return True

    def on_mouse_move(self, event: Any) -> bool:
        self._ensure_active()
        if self._reconnect_armed and not self._reconnect_context_is_current():
            self._invalidate_reconnect_context()
            return True
        if getattr(self, "_reconnect_end", None) is not None:
            return self._update_draft_wire_reconnect_preview(event)
        if self._pressed_scene_position is None:
            return False
        current = self._xy(self._event_scene_position(event))
        self._dragging = self._dragging or (
            self._distance(self._pressed_scene_position, current) >= self._drag_tolerance
        )

        if self._pressed_mutation_blocked is None and self._dragging:
            current_lock = self._locked_layer_for_hit(self._pressed_hit)
            if current_lock is not None:
                self._pressed_mutation_blocked = current_lock
        if self._pressed_mutation_blocked is not None:
            if self._dragging:
                self._report_locked_mutation_once()
            return True

        if self._grab_mode:
            return True

        if self._route_edit_bend_index is not None and self._route_edit_item is not None:
            if self._dragging:
                self._route_edit_position = current
            return True

        if not self._dragging or self._pressed_object_id is None:
            return self._dragging
        if (
            self._pressed_hit.kind == CanvasHitKind.TERMINAL
            and self._pressed_hit.terminal_kind == "terminal_block"
            and self._terminal_block_drag_item is not None
            and self._terminal_block_drag_origin is not None
        ):
            current_lock = self._locked_layer_for_hit(self._pressed_hit)
            if current_lock is not None:
                self._pressed_mutation_blocked = current_lock
                self._report_locked_mutation_once()
                return True
            origin_x, origin_y = self._terminal_block_drag_origin
            start_x, start_y = self._pressed_scene_position
            self._terminal_block_drag_item.setPos(
                origin_x + current[0] - start_x,
                origin_y + current[1] - start_y,
            )
            return True
        if self._pressed_hit.kind == CanvasHitKind.TERMINAL:
            return True
        if self._pressed_hit.kind != CanvasHitKind.NODE:
            return True
        if self._has_multi_node_selection():
            if self._insertion_active:
                self._cancel_transient_insertion()
            self._report_multi_selection_insertion_once()
            return True
        equipment_type = self._equipment_type_for(self._pressed_object_id)
        if equipment_type not in INSERTION_CONTRACTS:
            return True
        target = self._resolve_insertion_target(current)
        if target is not None:
            if not self._insertion_active:
                self._begin_transient_insertion(equipment_type)
            if self._insertion_tool is not None:
                self._insertion_target = dict(target)
                self._insertion_tool.on_mouse_move(self._insertion_event(current, target))
            return True
        if self._insertion_active:
            self._cancel_transient_insertion()
        return True

    def on_mouse_release(self, event: Any) -> bool:
        self._ensure_active()
        if self._pressed_scene_position is None:
            self._clear_pointer_state()
            return False
        end = self._xy(self._event_scene_position(event))
        if self._pressed_mutation_blocked is None and self._dragging:
            self._pressed_mutation_blocked = self._locked_layer_for_hit(self._pressed_hit)
        if self._pressed_mutation_blocked is not None:
            if self._dragging:
                self._report_locked_mutation_once()
            if (
                self._terminal_block_drag_item is not None
                and self._terminal_block_drag_origin is not None
            ):
                self._terminal_block_drag_item.setPos(*self._terminal_block_drag_origin)
            self._cancel_transient_insertion()
            self._grab_mode = False
            self._grab_axis = None
            self._clear_pointer_state()
            return True

        if self._grab_mode:
            try:
                if self._dragging:
                    start = self._pressed_scene_position
                    # Snap the translation vector, not the absolute pointer
                    # endpoint. Snapping an endpoint and subtracting an
                    # arbitrary press position introduces a fractional delta,
                    # shifting every selected node off the engineering grid.
                    delta_x, delta_y = end[0] - start[0], end[1] - start[1]
                    if self._grab_axis == "x":
                        delta_y = 0.0
                    elif self._grab_axis == "y":
                        delta_x = 0.0
                    snap_grid_point = getattr(self.get_snap_system(), "snap_grid_point", None)
                    if callable(snap_grid_point):
                        snapped_position = snap_grid_point(QPointF(delta_x, delta_y))
                        if snapped_position is not None:
                            delta_x = float(snapped_position.x())
                            delta_y = float(snapped_position.y())
                    self._commit_group_transform(delta_x=delta_x, delta_y=delta_y)
            finally:
                self._grab_mode = False
                self._grab_axis = None
                self._clear_pointer_state()
            return True

        if self._route_edit_bend_index is not None and self._route_edit_item is not None:
            try:
                locked = self._locked_layer_for_hit(self._pressed_hit)
                if locked is not None:
                    self._report_locked_mutation(*locked)
                    return True
                if self._dragging and self._route_edit_position is not None:
                    item = self._route_edit_item
                    item.set_bend(
                        self._route_edit_bend_index,
                        self._route_edit_position[0],
                        self._route_edit_position[1],
                    )
            finally:
                # Route-edit interaction state is transient even when the
                # Application rejects the proposed presentation command.
                self._clear_pointer_state()
            return True

        if self._dragging:
            if (
                self._pressed_hit.kind == CanvasHitKind.TERMINAL
                and self._pressed_hit.terminal_kind == "terminal_block"
                and self._terminal_block_drag_item is not None
            ):
                locked = self._locked_layer_for_hit(self._pressed_hit)
                if locked is not None:
                    self._report_locked_mutation(*locked)
                else:
                    commit = getattr(
                        self._terminal_block_drag_item, "commit_drag_position", None
                    )
                    if callable(commit):
                        commit()
            elif self._pressed_hit.kind == CanvasHitKind.NONE and self._pressed_object_id is None:
                self._box_select(self._pressed_scene_position, end, self._event_modifiers(event))
            elif self._pressed_hit.kind == CanvasHitKind.NODE and self._is_selected(self._pressed_object_id):
                if self._insertion_active and self._has_multi_node_selection():
                    self._cancel_transient_insertion()
                    self._report_multi_selection_insertion_once()
                if self._insertion_active and self._insertion_tool is not None:
                    target = self._resolve_insertion_target(end)
                    if target is not None:
                        self._insertion_target = dict(target)
                        accepted = self._insertion_tool.on_mouse_release(self._insertion_event(end, target))
                        self._finish_transient_insertion()
                        self._clear_pointer_state()
                        return bool(accepted)
                self._commit_drag_move(self._pressed_object_id, end)
        self._cancel_transient_insertion()
        self._clear_pointer_state()
        return True

    def on_key_press(self, event: Any) -> bool:
        self._ensure_active()
        key = self._event_key(event)
        if key == 16777216 or key in ("Escape", "escape"):  # Qt.Key_Escape
            return self.on_cancel()
        if self._reconnect_armed and not self._reconnect_context_is_current():
            self._invalidate_reconnect_context()
            return True
        if key in (82, "R", "r") and getattr(self, "_selected_draft_wire_hit", None) is not None:
            self._arm_draft_wire_reconnect(self._selected_draft_wire_hit)
            return True
        if getattr(self, "_reconnect_armed", False) and key in (83, "S", "s"):
            self._reconnect_end = "source"
            self._show_reconnect_endpoint_choice()
            self._report_reconnect_status("Reconnect source end: selected endpoint is highlighted; move to a valid electrical endpoint and click to commit.")
            return True
        if getattr(self, "_reconnect_armed", False) and key in (84, "T", "t"):
            self._reconnect_end = "target"
            self._show_reconnect_endpoint_choice()
            self._report_reconnect_status("Reconnect target end: selected endpoint is highlighted; move to a valid electrical endpoint and click to commit.")
            return True
        if key in (71, "G", "g"):  # Grab: arm the next pointer drag for the selected group.
            locked = self._locked_layer_for_transform_selection()
            if locked is not None:
                self._report_locked_mutation(*locked)
                return True
            self._grab_mode = True
            self._grab_axis = None
            self._clear_pointer_state()
            return True
        if getattr(self, "_grab_mode", False) and key in (88, "X", "x"):
            self._grab_axis = "x"
            return True
        if getattr(self, "_grab_mode", False) and key in (89, "Y", "y"):
            self._grab_axis = "y"
            return True
        if key in (80, "P", "p"):  # Pick a transient shared pivot with the next canvas click.
            self._pivot_pick_pending = True
            return True
        if key in (83, "S", "s"):
            factor = (1.0 / 1.1) if self._event_modifiers(event) & self.SHIFT_MODIFIER else 1.1
            self._commit_group_transform(scale_factor=factor)
            return True
        if key in (72, "H", "h"):
            self._commit_group_transform(mirror_x=True)
            return True
        if key in (86, "V", "v"):
            self._commit_group_transform(mirror_y=True)
            return True
        return False

    def on_cancel(self) -> bool:
        had_state = (
            self._pressed_scene_position is not None
            or self._dragging
            or self._insertion_active
            or self._route_edit_bend_index is not None
            or self._grab_mode
            or self._pivot_pick_pending
            or self._reconnect_armed
        )
        self._cancel_transient_insertion()
        self._grab_mode = False
        self._grab_axis = None
        self._pivot_pick_pending = False
        self._rotation_pivot = None
        self._clear_draft_wire_reconnect_preview()
        self._reconnect_armed = False
        self._reconnect_end = None
        self._reconnect_project_id = None
        self._reconnect_activation_generation = None
        self._reconnect_document_id = None
        self._clear_pointer_state()
        return had_state

    @staticmethod
    def _draft_connection_from_snapshot(
        snapshot: dict[str, Any], connection_id: str
    ) -> dict[str, Any] | None:
        """Resolve one draft connection from a structurally valid snapshot.

        Snapshot payloads cross the Application/UI boundary. Reject malformed
        collections and records rather than allowing an AttributeError to
        escape a canvas event handler or treating partial data as authoritative.
        """
        connections = snapshot.get("connections", ())
        if not isinstance(connections, (tuple, list)):
            raise TypeError("DraftNetwork snapshot connections must be a list or tuple.")
        matches = []
        for item in connections:
            if not isinstance(item, dict):
                raise TypeError("DraftNetwork snapshot contains a malformed connection record.")
            candidate_id = item.get("connection_id")
            if not isinstance(candidate_id, str) or not candidate_id.strip():
                raise ValueError("DraftNetwork snapshot contains a connection without a valid identity.")
            if candidate_id == connection_id:
                matches.append(item)
        if len(matches) > 1:
            raise ValueError(f"DraftNetwork snapshot contains duplicate connection identity {connection_id!r}.")
        return matches[0] if matches else None

    def _reconnect_context_is_current(self) -> bool:
        """Confirm the armed Core or Draft wire belongs to the captured activation/document."""
        hit = self._selected_draft_wire_hit
        if hit is None:
            return False
        draft_id = getattr(hit, "draft_connection_id", None)
        core_id = getattr(hit, "core_connection_id", None)
        has_draft = isinstance(draft_id, str) and bool(draft_id.strip())
        has_core = isinstance(core_id, str) and bool(core_id.strip())
        if has_draft == has_core:
            return False
        try:
            if has_draft:
                reader = getattr(self.application, "read_draft_network", None)
                if not callable(reader):
                    return False
                snapshot = reader()
                if not isinstance(snapshot, dict):
                    return False
                connection = self._draft_connection_from_snapshot(snapshot, draft_id)
                project_id = snapshot.get("project_id")
                generation = snapshot.get("activation_generation")
            else:
                network = self.application.read_network()
                matches = tuple(item for item in getattr(network, "simple_wires", ()) if item.connection_id == core_id)
                connection = matches[0] if len(matches) == 1 else None
                lifecycle = getattr(self.application, "project_lifecycle", None)
                context = getattr(lifecycle, "context", None)
                project_id = getattr(context, "project_id", None)
                generation = getattr(lifecycle, "activation_generation", None)
        except (ApplicationError, RuntimeError, TypeError, ValueError):
            return False
        presentation = getattr(self.application, "presentation", None)
        document_id = getattr(presentation, "document_id", None)
        return bool(
            connection is not None and project_id == self._reconnect_project_id
            and generation == self._reconnect_activation_generation
            and not isinstance(generation, bool) and isinstance(generation, int) and generation >= 1
            and document_id == self._reconnect_document_id
        )

    def _invalidate_reconnect_context(self) -> None:
        """Drop stale reconnect selection and its owned preview without touching topology."""
        self._clear_draft_wire_reconnect_preview()
        self._reconnect_armed = False
        self._reconnect_end = None
        self._reconnect_project_id = None
        self._reconnect_activation_generation = None
        self._reconnect_document_id = None
        self._selected_draft_wire_hit = None
        self._report_reconnect_status(
            "Reconnect cancelled: the active wire, project, or SLD document changed. Select the current wire again."
        )

    def _report_reconnect_status(self, message: str) -> None:
        callback = getattr(self.controller, "show_status_message", None)
        if callable(callback):
            callback(message)

    def _reconnect_snap(self, event: Any) -> Any | None:
        position = self._event_scene_position(event)
        if position is None:
            return None
        if isinstance(position, (tuple, list)):
            position = QPointF(float(position[0]), float(position[1]))
        hit = self._event_presentation_hit(event)
        if hit.kind == CanvasHitKind.AMBIGUOUS_TERMINALS:
            return None
        if hit.kind == CanvasHitKind.TERMINAL:
            snap_system = self.get_snap_system()
            tolerance = getattr(event, "endpoint_snap_tolerance_scene", None)
            exact = None
            arguments = {}
            if hit.terminal_kind == "equipment_terminal":
                exact = getattr(snap_system, "snap_equipment_terminal", None)
                arguments = {
                    "equipment_id": hit.equipment_id,
                    "terminal_role": hit.terminal_role,
                    "terminal_id": hit.terminal_id,
                    "object_tolerance": tolerance,
                }
            elif hit.terminal_kind == "draft_equipment_terminal":
                exact = getattr(snap_system, "snap_draft_terminal", None)
                arguments = {
                    "draft_id": hit.equipment_id,
                    "equipment_type": hit.draft_equipment_type,
                    "terminal_role": hit.terminal_role,
                    "terminal_id": hit.terminal_id,
                    "object_tolerance": tolerance,
                }
            elif hit.terminal_kind == "draft_bus_attachment":
                exact = getattr(snap_system, "snap_draft_bus_attachment", None)
                arguments = {
                    "draft_id": hit.equipment_id,
                    "attachment_id": hit.attachment_id,
                    "object_tolerance": tolerance,
                }
            if callable(exact):
                try:
                    exact_result = exact(position, **arguments)
                except (ApplicationError, RuntimeError, TypeError, ValueError):
                    return None
                if getattr(exact_result, "snap_type", None) is SnapType.OBJECT:
                    return exact_result
                return None
            # A terminal hit is an explicit semantic selection. If its typed
            # identity is unsupported or its exact resolver is unavailable,
            # never fall back to nearest-object snapping: that could silently
            # reconnect to a neighboring terminal.
            return None
        snap_system = self.get_snap_system()
        if hit.kind is CanvasHitKind.NODE and hit.node_kind == "bus":
            bus_id = hit.object_id
            exact_bus = getattr(snap_system, "snap_bus_attachment", None)
            if not isinstance(bus_id, str) or not bus_id.strip() or not callable(exact_bus):
                return None
            try:
                exact_result = exact_bus(
                    position,
                    bus_id=bus_id,
                    object_tolerance=getattr(event, "endpoint_snap_tolerance_scene", None),
                )
            except (ApplicationError, RuntimeError, TypeError, ValueError):
                return None
            if (
                getattr(exact_result, "snap_type", None) is SnapType.OBJECT
                and getattr(exact_result, "bus_id", None) == bus_id
                and isinstance(getattr(exact_result, "attachment_id", None), str)
                and bool(exact_result.attachment_id.strip())
            ):
                return exact_result
            # An explicit committed Bus body hit is scoped to that Bus. Do
            # not let an unresolved attachment fall through to global snapping.
            return None
        snap = getattr(snap_system, "snap", None)
        if not callable(snap):
            return None
        try:
            result = snap(
                position, allow_grid=False, allow_object=True,
                intent=SnapIntent.WIRE_TARGET,
                object_tolerance=getattr(event, "endpoint_snap_tolerance_scene", None),
            )
        except (ApplicationError, RuntimeError, TypeError, ValueError):
            return None
        if getattr(result, "snap_type", None) is not SnapType.OBJECT:
            return None
        return result

    def _show_reconnect_preview(
        self,
        points: tuple[tuple[float, float], ...],
        target_position: tuple[float, float],
        state: str,
        reason: str,
    ) -> None:
        """Render reconnect route and endpoint state through the shared preview layer."""
        layer = self._reconnect_preview_layer
        show = getattr(layer, "show_connection_preview", None) if layer is not None else None
        if callable(show):
            show(
                self._reconnect_preview_owner,
                points,
                target_position=target_position,
                state=state,
                reason=reason,
            )
            return
        # Retain compatibility with older preview-layer adapters.
        show_polyline = getattr(layer, "show_polyline", None) if layer is not None else None
        if callable(show_polyline) and len(points) >= 2:
            show_polyline(self._reconnect_preview_owner, points)

    def _show_reconnect_endpoint_choice(self) -> None:
        """Mark the original endpoint being replaced before the pointer moves."""
        hit = self._selected_draft_wire_hit
        if hit is None or self._reconnect_end is None:
            return
        source = WireTool._position_tuple(hit.source_point)
        target = WireTool._position_tuple(hit.target_point)
        route = tuple(hit.route_points)
        points = (source, *route, target)
        selected = source if self._reconnect_end == "source" else target
        self._show_reconnect_preview(
            points,
            selected,
            "pending_source",
            f"Selected {self._reconnect_end} endpoint; move to a replacement electrical endpoint.",
        )

    def _update_draft_wire_reconnect_preview(self, event: Any) -> bool:
        hit = self._selected_draft_wire_hit
        if hit is None or getattr(self, "_reconnect_end", None) is None:
            return False
        snap_result = self._reconnect_snap(event)
        if snap_result is None:
            position = self._event_scene_position(event)
            if position is not None:
                cursor = WireTool._position_tuple(position)
                fixed = hit.target_point if self._reconnect_end == "source" else hit.source_point
                fixed_xy = WireTool._position_tuple(fixed)
                points = (cursor, fixed_xy) if self._reconnect_end == "source" else (fixed_xy, cursor)
                hit_target = self._event_presentation_hit(event)
                ambiguous = hit_target.kind == CanvasHitKind.AMBIGUOUS_TERMINALS
                self._show_reconnect_preview(
                    points,
                    cursor,
                    "ambiguous" if ambiguous else "no_target",
                    "Multiple terminal targets are ambiguous." if ambiguous else "No valid electrical endpoint at this pointer position.",
                )
            else:
                self._clear_draft_wire_reconnect_preview()
            return True
        try:
            endpoint = WireTool._authoring_endpoint(snap_result)
            if getattr(hit, "core_connection_id", None) is not None:
                # Committed Core reconnect accepts canonical Core terminal
                # references and Bus attachment references. Preserve the
                # explicit endpoint kind; never promote a draft-scoped
                # lookalike into Core topology.
                if bool(getattr(endpoint, "is_terminal", False)):
                    TopologyEndpointReference.from_terminal(endpoint)
                elif bool(getattr(endpoint, "is_bus", False)):
                    TopologyEndpointReference.from_bus(endpoint)
                else:
                    raise ValueError(
                        "A committed Simple Wire requires a terminal or Bus attachment."
                    )
            else:
                WireTool._as_draft_endpoint(endpoint)
        except (TypeError, ValueError):
            cursor = WireTool._position_tuple(snap_result.position)
            self._show_reconnect_preview(
                (cursor, cursor),
                cursor,
                "invalid_target",
                "The snapped object is not a valid endpoint for this wire.",
            )
            return True
        fixed = hit.target_point if self._reconnect_end == "source" else hit.source_point
        if fixed is None:
            self._clear_draft_wire_reconnect_preview()
            return True
        cursor = WireTool._position_tuple(snap_result.position)
        fixed_xy = WireTool._position_tuple(fixed)
        route_points = tuple(hit.route_points)
        if route_points:
            points = (
                (cursor, *route_points, fixed_xy)
                if self._reconnect_end == "source"
                else (fixed_xy, *route_points, cursor)
            )
        else:
            bends = [] if fixed_xy[0] == cursor[0] or fixed_xy[1] == cursor[1] else [(cursor[0], fixed_xy[1])]
            points = (fixed_xy, *bends, cursor)
        self._show_reconnect_preview(
            points,
            cursor,
            "valid_target",
            f"Valid replacement for the {self._reconnect_end} endpoint; click to commit.",
        )
        return True

    def _clear_draft_wire_reconnect_preview(self) -> None:
        layer = self._reconnect_preview_layer
        clear = getattr(layer, "clear_owner", None) if layer is not None else None
        if callable(clear):
            clear(self._reconnect_preview_owner)

    def _commit_draft_wire_reconnect(self, event: Any) -> bool:
        hit = self._selected_draft_wire_hit
        if hit is not None and getattr(hit, "core_connection_id", None) is not None:
            return self._commit_committed_wire_reconnect(event)
        connection_id = getattr(hit, "draft_connection_id", None) if hit is not None else None
        if not isinstance(connection_id, str) or not connection_id:
            self.on_cancel()
            return False
        snap_result = self._reconnect_snap(event)
        if snap_result is None:
            # A failed click must not leave the last valid hover route visible
            # as though it represented the endpoint under the current pointer.
            self._clear_draft_wire_reconnect_preview()
            self._report_reconnect_status("Reconnect rejected: click a valid electrical endpoint.")
            return False
        command_accepted = False
        try:
            replacement = WireTool._as_draft_endpoint(
                WireTool._authoring_endpoint(snap_result)
            )
            reader = getattr(self.application, "read_draft_network", None)
            if not callable(reader):
                raise RuntimeError("Application does not expose the active DraftNetwork snapshot.")
            snapshot = reader()
            if not isinstance(snapshot, dict):
                raise RuntimeError("No active DraftNetwork is available.")
            current = self._draft_connection_from_snapshot(snapshot, connection_id)
            if current is None:
                raise KeyError(f"Draft Simple Wire {connection_id!r} no longer exists.")
            source = DraftEndpointReference.from_value(current["source"])
            target = DraftEndpointReference.from_value(current["target"])
            old_endpoint = source if self._reconnect_end == "source" else target
            if replacement == old_endpoint:
                raise ValueError("Choose a different endpoint from the existing wire endpoint.")
            presentation = getattr(self.application, "presentation", None)
            document_id = getattr(presentation, "document_id", None)
            project_id = snapshot.get("project_id")
            activation_generation = snapshot.get("activation_generation")
            if (
                project_id != self._reconnect_project_id
                or activation_generation != self._reconnect_activation_generation
                or document_id != self._reconnect_document_id
            ):
                self._clear_draft_wire_reconnect_preview()
                self._reconnect_armed = False
                self._reconnect_end = None
                self._reconnect_project_id = None
                self._reconnect_activation_generation = None
                self._reconnect_document_id = None
                self._selected_draft_wire_hit = None
                self._report_reconnect_status(
                    "Reconnect cancelled: the active project or SLD document changed. Select the wire again in the current document."
                )
                return False
            if not isinstance(project_id, str) or not project_id.strip():
                raise RuntimeError("Reconnect snapshot lacks its canonical project identity.")
            if (
                isinstance(activation_generation, bool)
                or not isinstance(activation_generation, int)
                or activation_generation < 1
            ):
                raise RuntimeError("Reconnect snapshot lacks its active project generation.")
            command = ReconnectDraftConnectionCommand(
                connection_id=connection_id,
                expected_source=source.to_dict(),
                expected_target=target.to_dict(),
                end=self._reconnect_end,
                replacement_endpoint=replacement.to_dict(),
                project_id=project_id,
                activation_generation=activation_generation,
                document_id=document_id,
            )
            result = self.execute_command(command)
            if not getattr(result, "success", False):
                raise RuntimeError(getattr(result, "message", "Application rejected draft Simple Wire reconnect."))
            command_accepted = True
            # A successful command result is the commit boundary. Read the
            # DraftNetwork back before refreshing UI so a projection failure
            # cannot be confused with a failed electrical mutation.
            committed_snapshot = reader()
            if not isinstance(committed_snapshot, dict):
                raise RuntimeError(
                    "Reconnect command was accepted, but committed DraftNetwork read-back is unavailable. Do not retry the reconnect; reload the active SLD projection first."
                )
            committed = self._draft_connection_from_snapshot(
                committed_snapshot, connection_id
            )
            if committed is None:
                raise RuntimeError(
                    "Reconnect command was accepted, but the committed wire is absent from DraftNetwork read-back. Do not retry the reconnect; reconcile the active project state."
                )
            committed_source = DraftEndpointReference.from_value(committed["source"])
            committed_target = DraftEndpointReference.from_value(committed["target"])
            expected_source = replacement if self._reconnect_end == "source" else source
            expected_target = replacement if self._reconnect_end == "target" else target
            if committed_source != expected_source or committed_target != expected_target:
                raise RuntimeError(
                    "Reconnect command was accepted, but DraftNetwork read-back does not match the requested endpoints. Do not retry; reconcile the active project state."
                )
        except (ApplicationError, KeyError, RuntimeError, TypeError, ValueError) as exc:
            self._clear_draft_wire_reconnect_preview()
            if command_accepted:
                # Never label a post-commit read-back failure as a rejected
                # command: the engineer must reconcile state, not repeat it.
                self._report_reconnect_status(
                    f"Reconnect command was accepted, but commit confirmation failed: {exc}. Do not retry the reconnect; reconcile the active project state."
                )
                self._reconnect_armed = False
                self._reconnect_end = None
                self._reconnect_project_id = None
                self._reconnect_activation_generation = None
                self._reconnect_document_id = None
                self._selected_draft_wire_hit = None
                return True
            # A rejected command remains armed for correction.
            self._report_reconnect_status(f"Reconnect not committed: {exc}")
            return False
        # DraftNetwork commands do not mutate the persistent SLDDocument; refresh
        # the composite projection explicitly so the replacement endpoint is
        # resolved against current terminal geometry immediately after commit.
        get_sld_controller = getattr(self.controller, "get_sld_controller", None)
        sld_controller = get_sld_controller() if callable(get_sld_controller) else None
        refresh_presentation = getattr(sld_controller, "refresh_presentation", None)
        refresh_error = None
        if callable(refresh_presentation):
            # Refresh is a read/projection operation. A single immediate retry
            # is safe after the DraftNetwork commit has been read back exactly.
            for attempt in range(2):
                try:
                    refreshed = refresh_presentation()
                    if refreshed is not False:
                        refresh_error = None
                        break
                    refresh_error = RuntimeError(
                        "The SLD controller has no active presentation refresh handler."
                    )
                except Exception as exc:
                    refresh_error = exc
                if attempt == 0:
                    continue
        else:
            refresh_error = RuntimeError(
                "The SLD controller does not expose presentation refresh."
            )
        self._clear_draft_wire_reconnect_preview()
        if refresh_error is not None:
            self._report_reconnect_status(
                f"Reconnect committed and verified in DraftNetwork; the SLD canvas refresh failed after one retry: {refresh_error}. Do not repeat the reconnect. Re-select the wire or reopen the SLD projection to reconcile the display."
            )
        else:
            self._report_reconnect_status(
                f"Draft Simple Wire {connection_id} reconnected; the opposite endpoint and route were preserved."
            )
        self._reconnect_armed = False
        self._reconnect_end = None
        self._reconnect_project_id = None
        self._reconnect_activation_generation = None
        self._reconnect_document_id = None
        self._selected_draft_wire_hit = None
        return True

    def _commit_committed_wire_reconnect(self, event: Any) -> bool:
        """Commit a selected Core Simple Wire reconnect through Application only."""
        hit = self._selected_draft_wire_hit
        connection_id = getattr(hit, "core_connection_id", None) if hit is not None else None
        if not isinstance(connection_id, str) or not connection_id.strip():
            self.on_cancel()
            return False
        snap_result = self._reconnect_snap(event)
        if snap_result is None:
            self._clear_draft_wire_reconnect_preview()
            self._report_reconnect_status(
                "Reconnect rejected: click an exact, unambiguous electrical terminal or Bus attachment."
            )
            return False
        command_accepted = False
        try:
            endpoint = WireTool._authoring_endpoint(snap_result)
            if bool(getattr(endpoint, "is_terminal", False)):
                replacement = TopologyEndpointReference.from_terminal(endpoint)
            elif bool(getattr(endpoint, "is_bus", False)):
                replacement = TopologyEndpointReference.from_bus(endpoint)
            else:
                raise ValueError(
                    "A committed Simple Wire can only reconnect to a canonical electrical terminal or Bus attachment."
                )
            network = self.application.read_network()
            matches = tuple(item for item in getattr(network, "simple_wires", ()) if item.connection_id == connection_id)
            if len(matches) != 1:
                raise KeyError(f"Committed Simple Wire {connection_id!r} is missing or ambiguous.")
            current = matches[0]
            source = TopologyEndpointReference.from_mapping(current.endpoint_a)
            target = TopologyEndpointReference.from_mapping(current.endpoint_b)
            if not (source.is_terminal or source.is_bus) or not (target.is_terminal or target.is_bus):
                raise ValueError(
                    "Committed Simple Wire endpoint snapshot must contain terminal or Bus attachment identities."
                )
            old_endpoint = source if self._reconnect_end == "source" else target
            if replacement == old_endpoint:
                raise ValueError("Choose a different terminal from the existing wire endpoint.")
            presentation = getattr(self.application, "presentation", None)
            document_id = getattr(presentation, "document_id", None)
            lifecycle = getattr(self.application, "project_lifecycle", None)
            context = getattr(lifecycle, "context", None)
            project_id = getattr(context, "project_id", None)
            activation_generation = getattr(lifecycle, "activation_generation", None)
            if project_id != self._reconnect_project_id or activation_generation != self._reconnect_activation_generation or document_id != self._reconnect_document_id:
                self._invalidate_reconnect_context()
                return False
            if not isinstance(project_id, str) or not project_id.strip():
                raise RuntimeError("Active project identity is unavailable.")
            if isinstance(activation_generation, bool) or not isinstance(activation_generation, int) or activation_generation < 1:
                raise RuntimeError("Active project activation generation is unavailable.")
            command = ReconnectSimpleWireConnectionCommand(
                connection_id=connection_id, expected_endpoint_a=source,
                expected_endpoint_b=target, replacement_endpoint=replacement,
                end=self._reconnect_end, project_id=project_id,
                activation_generation=activation_generation, document_id=document_id,
            )
            result = self.execute_command(command)
            if not getattr(result, "success", False):
                raise RuntimeError(getattr(result, "message", "Application rejected committed Simple Wire reconnect."))
            command_accepted = True
            committed_network = self.application.read_network()
            committed_matches = tuple(item for item in getattr(committed_network, "simple_wires", ()) if item.connection_id == connection_id)
            if len(committed_matches) != 1:
                raise RuntimeError("Reconnect was accepted, but committed Network read-back is missing or ambiguous. Do not retry; reconcile the project state.")
            committed = committed_matches[0]
            committed_source = TopologyEndpointReference.from_mapping(committed.endpoint_a)
            committed_target = TopologyEndpointReference.from_mapping(committed.endpoint_b)
            expected_source = replacement if self._reconnect_end == "source" else source
            expected_target = replacement if self._reconnect_end == "target" else target
            if committed_source != expected_source or committed_target != expected_target:
                raise RuntimeError("Reconnect was accepted, but Network read-back differs from the requested endpoints. Do not retry; reconcile the project state.")
        except (ApplicationError, KeyError, RuntimeError, TypeError, ValueError) as exc:
            self._clear_draft_wire_reconnect_preview()
            if command_accepted:
                self._report_reconnect_status(f"Committed reconnect was accepted, but read-back confirmation failed: {exc}. Do not retry; reconcile the project state.")
                self._reconnect_armed = False
                self._reconnect_end = None
                self._reconnect_project_id = None
                self._reconnect_activation_generation = None
                self._reconnect_document_id = None
                self._selected_draft_wire_hit = None
                return True
            self._report_reconnect_status(f"Committed reconnect not committed: {exc}")
            return False
        get_sld_controller = getattr(self.controller, "get_sld_controller", None)
        sld_controller = get_sld_controller() if callable(get_sld_controller) else None
        refresh = getattr(sld_controller, "refresh_presentation", None)
        refresh_error = None
        if callable(refresh):
            # The Core reconnect has already committed and its endpoint
            # identities have been read back exactly. Refresh is a projection
            # operation, so one immediate retry is safe; never repeat the
            # electrical mutation when presentation refresh fails.
            for attempt in range(2):
                try:
                    refreshed = refresh()
                    if refreshed is not False:
                        refresh_error = None
                        break
                    refresh_error = RuntimeError(
                        "SLD presentation refresh was not accepted."
                    )
                except Exception as exc:
                    refresh_error = exc
                if attempt == 0:
                    continue
        else:
            refresh_error = RuntimeError("SLD controller does not expose presentation refresh.")
        self._clear_draft_wire_reconnect_preview()
        if refresh_error is None:
            self._report_reconnect_status(f"Committed Simple Wire {connection_id} reconnected and verified; the opposite endpoint and connection identity were preserved.")
        else:
            self._report_reconnect_status(f"Committed Simple Wire {connection_id} reconnected and verified in Core; SLD refresh failed: {refresh_error}. Do not repeat the reconnect; reopen or refresh the SLD projection.")
        self._reconnect_armed = False
        self._reconnect_end = None
        self._reconnect_project_id = None
        self._reconnect_activation_generation = None
        self._reconnect_document_id = None
        self._selected_draft_wire_hit = None
        return True

    def _selected_transform_nodes(self) -> list[Any]:
        presentation = getattr(self.application, "presentation", None)
        model = getattr(presentation, "model", None)
        if model is None:
            return []
        manager = self.get_selection_manager()
        selected_ids = tuple(manager.get_selected_ids(domain=manager.NODE))
        equipment_getter = getattr(model, "get_node_by_equipment_id_optional", None)
        node_getter = getattr(model, "get_node_optional", None)
        nodes = []
        seen = set()
        scene = self._scene()
        items = tuple(scene.items()) if scene is not None and callable(getattr(scene, "items", None)) else ()
        for selected_id in selected_ids:
            selected_key = str(selected_id)
            node = equipment_getter(selected_key) if callable(equipment_getter) else None
            if node is None and callable(node_getter):
                node = node_getter(selected_key)
            if node is None and selected_key.startswith("presentation:") and callable(node_getter):
                node = node_getter(selected_key[len("presentation:"):])
            if node is None:
                # A group transform is all-or-nothing: never silently apply
                # to only the resolvable subset of a user's selection.
                return []
            node_key = str(node.node_id)
            if node_key in seen:
                continue
            seen.add(node_key)
            symbol = node.presentation
            if symbol is None:
                accepted_ids = {selected_key, node_key, str(node.equipment_id)}
                item = next((
                    candidate for candidate in items
                    if str(getattr(candidate, "object_id", "")) in accepted_ids
                    and getattr(candidate, "symbol_instance", None) is not None
                ), None)
                symbol = getattr(item, "symbol_instance", None)
            if symbol is None:
                return []
            try:
                nodes.append((node, SymbolBase.from_dict(symbol.to_dict())))
            except (AttributeError, TypeError, ValueError):
                return []
        if len(nodes) != len(seen) or not nodes:
            return []
        return nodes

    def selected_transform_nodes(self) -> tuple[Any, ...]:
        """Expose the fully preflighted selected node/symbol snapshots to canvas UI."""
        return tuple(self._selected_transform_nodes())

    def selected_transform_count(self) -> int:
        """Return the number of fully resolvable selected SLD nodes."""
        return len(self.selected_transform_nodes())

    def apply_group_transform(
        self,
        *,
        rotation_degrees: float = 0.0,
        mirror_x: bool = False,
        mirror_y: bool = False,
    ) -> bool:
        """Public selection-tool entry point for contextual group transforms."""
        if len(self.selected_transform_nodes()) < 2:
            self.controller.show_status_message(
                "Select at least two resolvable equipment symbols for a group transform."
            )
            return False
        try:
            committed = self._commit_group_transform(
                rotation_degrees=rotation_degrees,
                mirror_x=mirror_x,
                mirror_y=mirror_y,
            )
        except (KeyError, RuntimeError, TypeError, ValueError) as exc:
            self.controller.show_status_message(
                f"Group symbol transform rejected: {exc}"
            )
            return False
        return bool(committed)

    def _commit_group_transform(
        self,
        *,
        rotation_degrees: float = 0.0,
        scale_factor: float = 1.0,
        delta_x: float = 0.0,
        delta_y: float = 0.0,
        mirror_x: bool = False,
        mirror_y: bool = False,
    ) -> bool:
        selected = self._selected_transform_nodes()
        if len(selected) < 2:
            return False
        values = (rotation_degrees, scale_factor, delta_x, delta_y)
        if any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in values):
            raise TypeError("group transform values must be numeric")
        if any(not isfinite(float(value)) for value in values):
            raise ValueError("group transform values must be finite")
        if not isinstance(mirror_x, bool) or not isinstance(mirror_y, bool):
            raise TypeError("group mirror flags must be boolean")
        if scale_factor <= 0.0:
            raise ValueError("group scale factor must be positive")
        if mirror_x and mirror_y:
            raise ValueError("apply one group mirror axis per operation")
        nodes = [node for node, _symbol in selected]
        locked = self._locked_layer_for_transform_selection()
        if locked is not None:
            self._report_locked_mutation(*locked)
            return False
        if self._rotation_pivot is None:
            scene = self._scene()
            items = tuple(scene.items()) if scene is not None and callable(getattr(scene, "items", None)) else ()
            object_ids = {
                str(value)
                for node in nodes
                for value in (
                    node.equipment_id,
                    f"presentation:{node.node_id}",
                    node.node_id,
                )
                if value is not None
            }
            bounds = []
            for item in items:
                if str(getattr(item, "object_id", "")) not in object_ids:
                    continue
                # Use the same symbol-bearing graphics item selected for each
                # node; labels/handles sharing object_id must not skew the pivot.
                if getattr(item, "symbol_instance", None) is None:
                    continue
                getter = getattr(item, "sceneBoundingRect", None)
                if not callable(getter):
                    continue
                rect = getter()
                x = float(rect.x())
                y = float(rect.y())
                width = float(rect.width())
                height = float(rect.height())
                bounds.append((x, y, x + width, y + height))
            if bounds:
                pivot = (
                    (min(value[0] for value in bounds) + max(value[2] for value in bounds)) / 2.0,
                    (min(value[1] for value in bounds) + max(value[3] for value in bounds)) / 2.0,
                )
            else:
                xs = [float(node.x) for node in nodes]
                ys = [float(node.y) for node in nodes]
                pivot = ((min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0)
        else:
            pivot = self._rotation_pivot
        angle = radians(float(rotation_degrees))
        c, sn = cos(angle), sin(angle)
        transforms = []
        for node, symbol in selected:
            dx, dy = float(node.x) - pivot[0], float(node.y) - pivot[1]
            if mirror_x:
                dx = -dx
                # The graphics item applies its local reflection before its
                # rotation. Negating the symbol angle makes the resulting
                # linear transform equal a reflection about the group axis in
                # canvas coordinates, including already-rotated symbols.
                symbol.rotation = (-float(symbol.rotation)) % 360.0
                symbol.set_property(
                    "mirror_x", not bool(symbol.get_property("mirror_x", False))
                )
            if mirror_y:
                dy = -dy
                symbol.rotation = (-float(symbol.rotation)) % 360.0
                symbol.set_property(
                    "mirror_y", not bool(symbol.get_property("mirror_y", False))
                )
            x = pivot[0] + (dx * c - dy * sn) * scale_factor + delta_x
            y = pivot[1] + (dx * sn + dy * c) * scale_factor + delta_y
            symbol.rotation = (symbol.rotation + float(rotation_degrees)) % 360.0
            updated_scale = float(symbol.scale) * float(scale_factor)
            if not isfinite(updated_scale) or updated_scale <= 0.0:
                raise ValueError("group transform produces an invalid symbol scale")
            symbol.scale = updated_scale
            transforms.append({
                "node_id": str(node.node_id),
                "x": x,
                "y": y,
                "presentation": symbol.to_dict(),
            })
        result = self.application.execute(SetSLDNodeTransformsCommand(transforms=transforms))
        if not getattr(result, "success", False):
            raise RuntimeError(getattr(result, "message", "Failed to transform selected SLD nodes."))
        return True

    def _box_select(self, start: Tuple[float, float], end: Tuple[float, float], modifiers: int) -> None:
        """Select semantic SLD objects using deliberate marquee domains.

        Drag left-to-right is a window marquee (complete containment);
        right-to-left is a crossing marquee (route geometry intersects).
        Alt selects connections only, Alt+Shift selects nodes and connections,
        and the unmodified gesture remains node-only. Existing Shift/Ctrl
        additive/toggle semantics are preserved within each selected domain.
        """
        scene = self._scene()
        if scene is None:
            return
        left, right = sorted((float(start[0]), float(end[0])))
        top, bottom = sorted((float(start[1]), float(end[1])))
        marquee = QRectF(left, top, right - left, bottom - top)
        window_mode = float(end[0]) >= float(start[0])
        alt = bool(modifiers & self.ALT_MODIFIER)
        shift = self._has_additive_modifier(modifiers)
        include_nodes = not alt or (alt and shift)
        include_connections = alt
        selected_nodes: list[Any] = []
        selected_connections: list[Any] = []
        seen_nodes: set[str] = set()
        seen_connections: set[str] = set()
        items_method = getattr(scene, "items", None)
        if not callable(items_method):
            return

        for item in tuple(items_method()):
            # A semantic connection is represented once regardless of how
            # many segment/label wrappers the renderer has realized.
            core_id = getattr(item, "core_connection_id", None)
            draft_id = getattr(item, "draft_connection_id", None)
            is_connection = isinstance(item, SLDConnectionItem)
            if is_connection:
                if not include_connections:
                    continue
                semantic_id = core_id if core_id is not None else draft_id
                if semantic_id is None:
                    semantic_id = getattr(item, "object_id", None)
                if semantic_id is None:
                    continue
                semantic_id = str(semantic_id)
                if not semantic_id or semantic_id in seen_connections:
                    continue
                bounds_getter = getattr(item, "sceneBoundingRect", None)
                if not callable(bounds_getter):
                    continue
                try:
                    bounds = bounds_getter()
                    if window_mode:
                        hit = marquee.contains(bounds)
                    else:
                        shape_getter = getattr(item, "shape", None)
                        if callable(shape_getter):
                            scene_shape = item.mapToScene(shape_getter())
                            hit = scene_shape.intersects(QPainterPath(marquee))
                        else:
                            hit = marquee.intersects(bounds)
                except (RuntimeError, ReferenceError, TypeError, ValueError):
                    continue
                if hit:
                    seen_connections.add(semantic_id)
                    selected_connections.append(semantic_id)
                continue

            if not include_nodes:
                continue
            # Terminal markers and terminal annotation handles are a separate
            # selection domain and are deliberately excluded from node marquee.
            if (
                getattr(item, "terminal_id", None) is not None
                or getattr(item, "terminal_kind", None) is not None
                or getattr(item, "hit_kind", None) == "terminal"
            ):
                continue
            object_id = getattr(item, "object_id", None)
            # Select the symbol-bearing node projection, not its labels,
            # selection handles, terminal markers or other same-ID overlays.
            if object_id is None or getattr(item, "symbol_instance", None) is None:
                continue
            node_id = str(object_id)
            if not node_id or node_id in seen_nodes:
                continue
            rect_method = getattr(item, "sceneBoundingRect", None)
            if not callable(rect_method):
                continue
            try:
                bounds = rect_method()
                hit = marquee.contains(bounds) if window_mode else marquee.intersects(bounds)
            except (RuntimeError, ReferenceError, TypeError, ValueError):
                continue
            if hit:
                seen_nodes.add(node_id)
                selected_nodes.append(object_id)

        manager = self.get_selection_manager()
        additive = self._has_additive_modifier(modifiers)
        toggle = self._has_toggle_modifier(modifiers)
        if not additive and not toggle:
            manager.clear()
        for domain, object_ids in (
            (manager.NODE, selected_nodes),
            (manager.CONNECTION, selected_connections),
        ):
            for object_id in object_ids:
                if toggle:
                    manager.toggle_selection(object_id, domain=domain)
                else:
                    manager.add_to_selection(object_id, domain=domain)

    def _commit_drag_move(self, object_id: Any, end: Tuple[float, float]) -> None:
        application = self.application
        presentation = getattr(application, "presentation", None)
        document_id = getattr(presentation, "document_id", None)
        model = getattr(presentation, "model", None)
        if presentation is None or model is None:
            return

        start = self._pressed_scene_position
        if start is None:
            return
        delta_x = end[0] - start[0]
        delta_y = end[1] - start[1]
        snap_grid_point = getattr(self.get_snap_system(), "snap_grid_point", None)
        if callable(snap_grid_point):
            snapped_position = snap_grid_point(QPointF(delta_x, delta_y))
            if snapped_position is not None:
                delta_x = float(snapped_position.x())
                delta_y = float(snapped_position.y())

        manager = self.get_selection_manager()
        selected_ids = tuple(manager.get_selected_ids(domain=manager.NODE))
        if object_id not in selected_ids:
            selected_ids = (object_id,)
        selected_ids = tuple(dict.fromkeys(str(value) for value in selected_ids))
        for selected_id in selected_ids:
            locked = self._locked_layer_for_node(selected_id)
            if locked is not None:
                self._report_locked_mutation(*locked)
                return

        draft_snapshot = None
        if isinstance(document_id, str) and document_id.strip():
            reader = getattr(application, "read_draft_network", None)
            if callable(reader):
                draft_snapshot = reader(document_id=document_id)
        draft_equipment = {
            str(item.get("draft_id")): item
            for item in (draft_snapshot.get("equipment", ()) if isinstance(draft_snapshot, dict) else ())
            if isinstance(item, dict) and item.get("draft_id") is not None
        }

        core_positions: list[dict[str, Any]] = []
        draft_commands: list[Any] = []
        unresolved_ids: list[str] = []
        seen_node_ids: set[str] = set()
        seen_draft_ids: set[str] = set()
        getter = getattr(model, "get_node_by_equipment_id_optional", None)
        node_getter = getattr(model, "get_node_optional", None)
        for selected_id in selected_ids:
            node = getter(selected_id) if callable(getter) else None
            if node is None and callable(node_getter):
                node = node_getter(selected_id)
            if node is not None:
                node_id = str(node.node_id)
                if node_id not in seen_node_ids:
                    seen_node_ids.add(node_id)
                    core_positions.append({
                        "node_id": node_id,
                        "x": float(node.x) + delta_x,
                        "y": float(node.y) + delta_y,
                    })
                continue
            draft_item = draft_equipment.get(selected_id)
            if draft_item is None:
                unresolved_ids.append(selected_id)
                continue
            draft_id = str(draft_item.get("draft_id", ""))
            placement = draft_item.get("placement")
            if (
                not draft_id
                or draft_id in seen_draft_ids
                or not isinstance(placement, (tuple, list))
                or len(placement) != 2
                or any(isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(float(value)) for value in placement)
            ):
                unresolved_ids.append(selected_id)
                continue
            seen_draft_ids.add(draft_id)
            draft_commands.append(UpdateDraftEquipmentCommand(
                draft_id=draft_id,
                changes={"placement": [
                    float(placement[0]) + delta_x,
                    float(placement[1]) + delta_y,
                ]},
                document_id=str(document_id) if document_id else None,
            ))

        show_status = getattr(self.controller, "show_status_message", None)
        if unresolved_ids:
            if callable(show_status):
                show_status(
                    "Move cancelled: selected item(s) could not be resolved in the active "
                    f"Core/DraftNetwork scope ({', '.join(unresolved_ids)}). No objects were moved."
                )
            return

        if draft_commands:
            if not isinstance(document_id, str) or not document_id.strip():
                if callable(show_status):
                    show_status("Move cancelled: the active SLD document identity is unavailable.")
                return
            children: list[Any] = []
            if core_positions:
                children.append(SetSLDNodePositionsCommand(positions=core_positions))
            children.extend(draft_commands)
            result = application.execute(MoveSelectionBatchCommand(
                commands=tuple(children),
                document_id=document_id,
            ))
            if not getattr(result, "success", False):
                raise RuntimeError(getattr(result, "message", "Failed to atomically move the selected SLD objects."))
            return

        if not core_positions:
            return
        result = application.execute(SetSLDNodePositionsCommand(positions=core_positions))
        if not getattr(result, "success", False):
            raise RuntimeError(getattr(result, "message", "Failed to move selected SLD nodes."))

    def _has_multi_node_selection(self) -> bool:
        """Return whether this gesture owns more than one selected SLD node."""
        manager = self.get_selection_manager()
        getter = getattr(manager, "get_selected_ids", None)
        if not callable(getter):
            return False
        domain = getattr(manager, "NODE", "node")
        return len(tuple(getter(domain=domain))) > 1

    def _report_multi_selection_insertion_once(self) -> None:
        if self._multi_selection_insertion_notice_reported:
            return
        self._multi_selection_insertion_notice_reported = True
        callback = getattr(self.controller, "show_status_message", None)
        if callable(callback):
            callback(
                "Inline wire insertion is a single-equipment action. "
                "A multi-selection drag moves the group without splitting wires; "
                "select one equipment item to insert it into a wire."
            )

    def _equipment_type_for(self, object_id: Any) -> str | None:
        presentation = getattr(self.application, "presentation", None)
        model = getattr(presentation, "model", None)
        if model is None:
            return None
        node = None
        getter = getattr(model, "get_node_by_equipment_id_optional", None)
        if callable(getter):
            node = getter(str(object_id))
        if node is None:
            getter = getattr(model, "get_node_optional", None)
            if callable(getter):
                node = getter(str(object_id))
        if node is None:
            return None
        raw = getattr(node, "element_type", None)
        if raw is None:
            raw = (getattr(node, "properties", {}) or {}).get("element_type")
        return None if raw is None else str(getattr(raw, "value", raw)).strip().lower()

    def _begin_transient_insertion(self, equipment_type: str) -> None:
        tool = self._insertion_tool or self._resolve_insertion_tool()
        if tool is None:
            return
        presentation = getattr(self.application, "presentation", None)
        model = getattr(presentation, "model", None)
        node = None
        if model is not None:
            getter = getattr(model, "get_node_by_equipment_id_optional", None)
            if callable(getter):
                node = getter(str(self._pressed_object_id))
        orientation = float((getattr(node, "properties", {}) or {}).get("rotation", 0.0)) if node is not None else 0.0
        tool.begin(equipment_type, equipment_id=str(self._pressed_object_id), creation_parameters={}, orientation=orientation)
        if not tool.is_active:
            tool.activate()
        self._insertion_tool = tool
        self._insertion_active = True
        self._original_drag_position = self._pressed_scene_position

    def _resolve_insertion_tool(self) -> ElectricalInsertionTool | None:
        manager_getter = getattr(self.controller, "get_tool_manager", None)
        manager = manager_getter() if callable(manager_getter) else getattr(self.controller, "_tool_manager", None)
        if manager is not None:
            for name in ("get_tool", "get", "tool", "find_tool"):
                getter = getattr(manager, name, None)
                if callable(getter):
                    try:
                        candidate = getter(ElectricalInsertionTool.TOOL_ID)
                    except (KeyError, TypeError, ValueError):
                        candidate = None
                    if isinstance(candidate, ElectricalInsertionTool):
                        return candidate
        preview_layer = None
        symbol_registry = None
        for owner in (self.controller, getattr(self.application, "presentation", None)):
            if owner is None:
                continue
            preview_layer = preview_layer or getattr(owner, "preview_layer", None) or getattr(owner, "_preview_layer", None)
            symbol_registry = symbol_registry or getattr(owner, "symbol_registry", None)
        try:
            return ElectricalInsertionTool(controller=self.controller, application=self.application, selection_manager=self.get_selection_manager(), snap_system=self.get_snap_system(), preview_layer=preview_layer, symbol_registry=symbol_registry)
        except (TypeError, ValueError):
            return None

    def _resolve_insertion_target(self, position: Tuple[float, float]) -> dict[str, Any] | None:
        item = self._connection_item_at(position)
        if item is None:
            return None
        resolver = getattr(item, "insertion_target", None)
        if not callable(resolver):
            return None
        try:
            target = resolver(position)
        except (TypeError, ValueError):
            return None
        if not isinstance(target, dict) or not target.get("connection_id"):
            return None
        if str(getattr(item, "connection_kind", "")).upper() != "SIMPLE_WIRE":
            return None
        return dict(target, connection_item=item)

    def _connection_item_at(self, position: Tuple[float, float]) -> Any | None:
        for name in ("connection_item_at", "sld_connection_item_at", "canvas_item_at"):
            resolver = getattr(self.controller, name, None)
            if callable(resolver):
                try:
                    item = resolver(position)
                except (TypeError, ValueError):
                    item = None
                if item is not None and callable(getattr(item, "insertion_target", None)):
                    return item
        scene = self._scene()
        items_method = getattr(scene, "items", None) if scene is not None else None
        if not callable(items_method):
            return None
        try:
            items = tuple(items_method(QPointF(float(position[0]), float(position[1]))))
        except (TypeError, ValueError):
            try:
                items = tuple(items_method())
            except TypeError:
                return None
        for item in items:
            if callable(getattr(item, "insertion_target", None)) and str(getattr(item, "connection_kind", "")).upper() == "SIMPLE_WIRE":
                return item
        return None

    @staticmethod
    def _insertion_event(position: Tuple[float, float], target: dict[str, Any]) -> dict[str, Any]:
        return {"scene_position": position, "connection_item": target.get("connection_item")}

    def _finish_transient_insertion(self) -> None:
        tool = self._insertion_tool
        self._insertion_active = False
        self._insertion_target = None
        self._original_drag_position = None
        if tool is not None and tool.is_active:
            tool.deactivate()
        self._insertion_tool = None

    def _cancel_transient_insertion(self) -> None:
        tool = self._insertion_tool
        if tool is not None:
            try:
                if tool.is_active:
                    tool.on_cancel()
            finally:
                if tool.is_active:
                    tool.deactivate()
        self._insertion_active = False
        self._insertion_target = None
        self._original_drag_position = None

    def _scene(self) -> Any:
        return getattr(self.get_selection_manager(), "scene", None)

    def select_simple_wire_for_reconnect(self, connection_id: str) -> bool:
        """Select one projected committed or draft Simple Wire by canonical identity."""
        if not isinstance(connection_id, str) or not connection_id.strip() or not self.is_active:
            return False
        scene = self._scene()
        items_method = getattr(scene, "items", None)
        if not callable(items_method):
            return False
        matching_items = []
        for item in tuple(items_method()):
            if not isinstance(item, SLDConnectionItem):
                continue
            core_match = getattr(item, "core_connection_id", None) == connection_id
            draft_match = getattr(item, "draft_connection_id", None) == connection_id
            if core_match != draft_match:
                matching_items.append((item, core_match))
        if len(matching_items) != 1:
            return False
        item, committed = matching_items[0]
        if str(getattr(item, "connection_kind", "") or "").upper() != "SIMPLE_WIRE":
            return False
        try:
            source, target = item.visual_endpoints()
            midpoint = (
                (float(source[0]) + float(target[0])) / 2.0,
                (float(source[1]) + float(target[1])) / 2.0,
            )
            hit_data = item.insertion_target(midpoint)
            hit = CanvasHitTarget.from_connection_item(item, hit_data)
        except (RuntimeError, ReferenceError, TypeError, ValueError, IndexError):
            return False
        if (
            hit.kind is not CanvasHitKind.SIMPLE_WIRE_SEGMENT
            or (hit.core_connection_id == connection_id) != committed
            or (hit.draft_connection_id == connection_id) == committed
        ):
            return False
        if self._locked_layer_for_hit(hit) is not None:
            return False
        self._selected_draft_wire_hit = hit
        views_getter = getattr(scene, "views", None)
        if callable(views_getter):
            try:
                views = tuple(views_getter())
            except (RuntimeError, TypeError):
                views = ()
            if views:
                center_on = getattr(views[0], "centerOn", None)
                if callable(center_on):
                    center_on(item)
        self._handle_connection_click(connection_id, 0)
        self._clear_pointer_state()
        return True

    def select_draft_wire_for_reconnect(self, connection_id: str) -> bool:
        """Backward-compatible DraftNetwork-only Inspector entry point."""
        if not isinstance(connection_id, str) or not connection_id.strip():
            return False
        scene = self._scene()
        items_method = getattr(scene, "items", None)
        if not callable(items_method):
            return False
        if not any(
            isinstance(item, SLDConnectionItem)
            and getattr(item, "draft_connection_id", None) == connection_id
            and getattr(item, "core_connection_id", None) is None
            for item in tuple(items_method())
        ):
            return False
        return self.select_simple_wire_for_reconnect(connection_id)

    def arm_selected_simple_wire_reconnect(self) -> bool:
        """Validate the selected committed or draft wire and enter endpoint-choice mode."""
        selected_hit = getattr(self, "_selected_draft_wire_hit", None)
        if selected_hit is None:
            return False
        return self._arm_draft_wire_reconnect(selected_hit)

    def arm_selected_draft_wire_reconnect(self) -> bool:
        """Backward-compatible alias for the unified Simple Wire reconnect flow."""
        selected_hit = getattr(self, "_selected_draft_wire_hit", None)
        if selected_hit is None or getattr(selected_hit, "draft_connection_id", None) is None:
            return False
        return self.arm_selected_simple_wire_reconnect()

    def _arm_draft_wire_reconnect(self, selected_hit: CanvasHitTarget) -> bool:
        """Arm reconnect for exactly one current Core or Draft Simple Wire identity."""
        locked = self._locked_layer_for_hit(selected_hit)
        if locked is not None:
            self._report_locked_mutation(*locked)
            return False
        draft_id = getattr(selected_hit, "draft_connection_id", None)
        core_id = getattr(selected_hit, "core_connection_id", None)
        has_draft = isinstance(draft_id, str) and bool(draft_id.strip())
        has_core = isinstance(core_id, str) and bool(core_id.strip())
        if has_draft == has_core:
            self._selected_draft_wire_hit = None
            self._clear_draft_wire_reconnect_preview()
            self._report_reconnect_status("Reconnect unavailable: the selected wire has no unique canonical identity.")
            return False
        presentation = getattr(self.application, "presentation", None)
        document_id = getattr(presentation, "document_id", None)
        project_id = None
        activation_generation = None
        current = None
        try:
            if has_draft:
                reader = getattr(self.application, "read_draft_network", None)
                snapshot = reader() if callable(reader) else None
                current = self._draft_connection_from_snapshot(snapshot, draft_id) if isinstance(snapshot, dict) else None
                project_id = snapshot.get("project_id") if isinstance(snapshot, dict) else None
                activation_generation = snapshot.get("activation_generation") if isinstance(snapshot, dict) else None
            else:
                network = self.application.read_network()
                matches = tuple(item for item in getattr(network, "simple_wires", ()) if item.connection_id == core_id)
                current = matches[0] if len(matches) == 1 else None
                lifecycle = getattr(self.application, "project_lifecycle", None)
                context = getattr(lifecycle, "context", None)
                project_id = getattr(context, "project_id", None)
                activation_generation = getattr(lifecycle, "activation_generation", None)
        except (ApplicationError, KeyError, RuntimeError, TypeError, ValueError):
            current = None
        if (
            current is None
            or not isinstance(document_id, str) or not document_id.strip()
            or not isinstance(project_id, str) or not project_id.strip()
            or isinstance(activation_generation, bool)
            or not isinstance(activation_generation, int) or activation_generation < 1
        ):
            self._selected_draft_wire_hit = None
            self._clear_draft_wire_reconnect_preview()
            self._report_reconnect_status("Reconnect unavailable: the selected wire or its active project/document identity is stale. Select the current wire and try again.")
            return False
        self._selected_draft_wire_hit = selected_hit
        self._reconnect_project_id = project_id
        self._reconnect_activation_generation = activation_generation
        self._reconnect_document_id = document_id
        self._clear_draft_wire_reconnect_preview()
        self._reconnect_armed = True
        self._reconnect_end = None
        self._report_reconnect_status("Reconnect mode: choose source end (S) or target end (T); Escape cancels.")
        return True

    def _is_selected(self, object_id: Any) -> bool:
        manager = self.get_selection_manager()
        return bool(manager.is_selected(object_id, domain=manager.NODE))

    def _handle_node_click(self, object_id: Any, modifiers: int) -> None:
        manager = self.get_selection_manager()
        if self._has_toggle_modifier(modifiers):
            manager.toggle_selection(object_id, domain=manager.NODE)
        elif self._has_additive_modifier(modifiers):
            manager.add_to_selection(object_id, domain=manager.NODE)
        else:
            manager.select_single(object_id, domain=manager.NODE)

    def _handle_connection_click(self, core_connection_id: str, modifiers: int) -> None:
        manager = self.get_selection_manager()
        if self._has_toggle_modifier(modifiers):
            manager.toggle_selection(core_connection_id, domain=manager.CONNECTION)
        elif self._has_additive_modifier(modifiers):
            manager.add_to_selection(core_connection_id, domain=manager.CONNECTION)
        else:
            manager.select_single(core_connection_id, domain=manager.CONNECTION)

    def _handle_terminal_click(self, terminal_id: Any, modifiers: int) -> None:
        manager = self.get_selection_manager()
        if self._has_toggle_modifier(modifiers):
            manager.toggle_selection(terminal_id, domain=manager.TERMINAL)
        elif self._has_additive_modifier(modifiers):
            manager.add_to_selection(terminal_id, domain=manager.TERMINAL)
        else:
            manager.select_single(terminal_id, domain=manager.TERMINAL)

    def _active_sld_document(self) -> Any | None:
        """Return the Application-bound active SLD document, if available."""
        try:
            service = getattr(self.application, "sld_service", None)
            document = getattr(service, "document", None)
        except (RuntimeError, AttributeError):
            return None
        presentation = getattr(self.application, "presentation", None)
        if document is None or document is not presentation:
            return None
        return document

    def _locked_layer_id(self, layer_id: Any) -> str | None:
        if not isinstance(layer_id, str) or not layer_id.strip():
            return None
        document = self._active_sld_document()
        if document is None:
            return None
        for layer in getattr(document, "layers", ()):
            if str(getattr(layer, "layer_id", "")) == layer_id and bool(getattr(layer, "locked", False)):
                return layer_id
        return None

    def _locked_layer_for_node(self, identity: str) -> tuple[str, str] | None:
        document = self._active_sld_document()
        if document is None:
            return None
        model = getattr(document, "model", None)
        candidates = (identity[len("presentation:") :],) if identity.startswith("presentation:") else (identity,)
        node = None
        for candidate_id in candidates:
            for getter_name in ("get_node_optional", "get_node_by_equipment_id_optional"):
                getter = getattr(model, getter_name, None)
                if callable(getter):
                    node = getter(candidate_id)
                    if node is not None:
                        break
            if node is not None:
                break
        if node is not None:
            layer_id = self._locked_layer_id(getattr(node, "layer_id", None))
            return (layer_id, identity) if layer_id is not None else None

        reader = getattr(self.application, "read_draft_network", None)
        if callable(reader):
            snapshot = reader(document_id=getattr(document, "document_id", None))
            if isinstance(snapshot, dict):
                for item in snapshot.get("equipment", ()):
                    if not isinstance(item, dict) or str(item.get("draft_id", "")) != identity:
                        continue
                    layer_id = self._locked_layer_id(item.get("layer_id", "default"))
                    return (layer_id, identity) if layer_id is not None else None
        return None

    def _locked_layer_for_connection(self, identity: str) -> tuple[str, str] | None:
        document = self._active_sld_document()
        if document is None:
            return None
        model = getattr(document, "model", None)
        connection = None
        getter = getattr(model, "get_connection_optional", None)
        if callable(getter):
            connection = getter(identity)
        if connection is None:
            for candidate in getattr(model, "connections", ()):
                properties = getattr(candidate, "properties", {})
                if identity in {
                    str(getattr(candidate, "connection_id", "")),
                    str(properties.get("core_connection_id", "")),
                    str(properties.get("draft_connection_id", "")),
                }:
                    connection = candidate
                    break
        if connection is not None:
            layer_id = self._locked_layer_id(getattr(connection, "layer_id", None))
            return (layer_id, identity) if layer_id is not None else None

        reader = getattr(self.application, "read_draft_network", None)
        if callable(reader):
            snapshot = reader(document_id=getattr(document, "document_id", None))
            if isinstance(snapshot, dict):
                for item in snapshot.get("connections", ()):
                    if not isinstance(item, dict) or str(item.get("connection_id", "")) != identity:
                        continue
                    layer_id = self._locked_layer_id(item.get("layer_id", "default"))
                    return (layer_id, identity) if layer_id is not None else None
        return None

    def _locked_layer_for_hit(self, hit: CanvasHitTarget) -> tuple[str, str] | None:
        if not isinstance(hit, CanvasHitTarget):
            return None
        if hit.kind == CanvasHitKind.TERMINAL and hit.terminal_kind == "terminal_block":
            item = self._terminal_block_annotation_item(hit.object_id)
            if item is not None and bool(getattr(item, "gridforge_layer_locked", False)):
                return (
                    str(getattr(item, "gridforge_layer_id", "default")),
                    str(hit.object_id),
                )
        if hit.kind in {CanvasHitKind.CONNECTION, CanvasHitKind.SIMPLE_WIRE_SEGMENT}:
            identity = (
                hit.core_connection_id or hit.draft_connection_id
                or hit.presentation_id or hit.object_id
            )
            return self._locked_layer_for_connection(str(identity)) if identity is not None else None
        if hit.kind == CanvasHitKind.TERMINAL and hit.terminal_kind in {
            "equipment_terminal", "draft_equipment_terminal", "draft_bus_attachment",
        }:
            return (
                self._locked_layer_for_node(str(hit.equipment_id))
                if hit.equipment_id is not None else None
            )
        if hit.kind in {CanvasHitKind.NODE, CanvasHitKind.TERMINAL} and isinstance(hit.object_id, str):
            return self._locked_layer_for_node(hit.object_id)
        return None

    def _locked_layer_for_transform_selection(self) -> tuple[str, str] | None:
        for node, _symbol in self._selected_transform_nodes():
            locked = self._locked_layer_for_node(str(node.node_id))
            if locked is not None:
                return locked
        return None

    def _report_locked_mutation(self, layer_id: str, identity: str) -> None:
        callback = getattr(self.controller, "show_status_message", None)
        if callable(callback):
            callback(
                f"Cannot edit {identity!r}: SLD layer {layer_id!r} is locked. "
                "Unlock the layer or move the object to an editable layer."
            )

    def _report_locked_mutation_once(self) -> None:
        if self._pressed_mutation_blocked is None or self._lock_feedback_reported:
            return
        self._report_locked_mutation(*self._pressed_mutation_blocked)
        self._lock_feedback_reported = True

    def _capture_route_edit_target(self, hit: CanvasHitTarget) -> None:
        if hit.kind != CanvasHitKind.SIMPLE_WIRE_SEGMENT:
            return
        if hit.route_ownership != "engineer":
            return
        route_points = hit.route_points
        if not route_points:
            return
        segment_index = hit.segment_index
        if segment_index is None:
            return
        # A routed polyline is [source, bend0, ..., bendN, target].
        # A segment therefore borders one existing bend; choose the adjacent
        # bend deterministically without inspecting the graphics scene again.
        bend_index = segment_index if segment_index < len(route_points) else len(route_points) - 1
        self._route_edit_item = self._connection_item_for_hit(hit)
        if self._route_edit_item is None:
            return
        self._route_edit_bend_index = bend_index
        self._route_edit_position = hit.closest_point

    def _connection_item_for_hit(self, hit: CanvasHitTarget) -> Any | None:
        manager = self.get_selection_manager()
        scene = getattr(manager, "scene", None)
        if scene is None:
            return None
        items_method = getattr(scene, "items", None)
        if not callable(items_method):
            return None
        for item in tuple(items_method()):
            if (
                getattr(item, "presentation_id", None) == hit.presentation_id
                and getattr(item, "core_connection_id", None) == hit.core_connection_id
                and (
                    hit.draft_connection_id is None
                    or getattr(item, "projection_source", None) == "draft_network"
                )
            ):
                return item
        return None

    @classmethod
    def _has_additive_modifier(cls, modifiers: int) -> bool:
        return bool(modifiers & (cls.SHIFT_MODIFIER | cls.META_MODIFIER))

    @classmethod
    def _has_toggle_modifier(cls, modifiers: int) -> bool:
        return bool(modifiers & (cls.CTRL_MODIFIER | cls.META_MODIFIER))

    @staticmethod
    def _event_presentation_hit(event: Any) -> CanvasHitTarget:
        value = getattr(event, "presentation_hit", None)
        if value is None:
            value = getattr(event, "hit_target", None)
        if isinstance(event, dict):
            value = event.get("presentation_hit", event.get("hit_target", value))
        if isinstance(value, CanvasHitTarget):
            return value
        # Legacy raw/dict events expose only object_id. Preserve their node
        # selection semantics without attempting to reconstruct scene hits.
        object_id = SelectTool._event_object_id(event)
        return CanvasHitTarget.node(object_id) if object_id is not None else CanvasHitTarget.none()

    @staticmethod
    def _selection_object_id(hit: CanvasHitTarget, event: Any) -> Any:
        if hit.kind in {CanvasHitKind.CONNECTION, CanvasHitKind.SIMPLE_WIRE_SEGMENT}:
            return hit.core_connection_id or hit.draft_connection_id
        if hit.kind in {CanvasHitKind.NODE, CanvasHitKind.TERMINAL}:
            return hit.object_id
        return SelectTool._event_object_id(event)

    @staticmethod
    def _event_object_id(event: Any) -> Any:
        value = getattr(event, "object_id", None)
        return event.get("object_id", value) if isinstance(event, dict) else value

    @staticmethod
    def _event_scene_position(event: Any) -> Any:
        value = getattr(event, "scene_position", None)
        if isinstance(event, dict):
            value = event.get("scene_position", value)
        return value if value is not None else getattr(event, "position", None)

    @staticmethod
    def _event_modifiers(event: Any) -> int:
        value = getattr(event, "modifiers", 0)
        if callable(value):
            value = value()
        if isinstance(event, dict):
            value = event.get("modifiers", value)
        return int(value or 0)

    @staticmethod
    def _event_key(event: Any) -> Any:
        value = getattr(event, "key", None)
        if callable(value):
            value = value()
        return event.get("key", value) if isinstance(event, dict) else value

    @staticmethod
    def _xy(value: Any) -> Tuple[float, float]:
        if value is None:
            raise ValueError("Canvas event position is required.")
        x = value.x() if callable(getattr(value, "x", None)) else value[0]
        y = value.y() if callable(getattr(value, "y", None)) else value[1]
        return float(x), float(y)

    @staticmethod
    def _distance(a: Tuple[float, float], b: Tuple[float, float]) -> float:
        dx, dy = b[0] - a[0], b[1] - a[1]
        return (dx * dx + dy * dy) ** 0.5

    def _clear_pointer_state(self) -> None:
        self._pressed_object_id = None
        self._pressed_scene_position = None
        self._dragging = False
        self._pressed_hit = CanvasHitTarget.none()
        self._route_edit_item = None
        self._route_edit_bend_index = None
        self._route_edit_position = None
        self._terminal_block_drag_item = None
        self._terminal_block_drag_origin = None
        self._pressed_mutation_blocked = None
        self._lock_feedback_reported = False
        self._multi_selection_insertion_notice_reported = False

    def _terminal_block_annotation_item(self, object_id: Any) -> Any | None:
        """Resolve the selected terminal-block annotation by its stable presentation identity."""
        if not isinstance(object_id, str) or not object_id:
            return None
        scene = self._scene()
        items_method = getattr(scene, "items", None) if scene is not None else None
        if not callable(items_method):
            return None
        for item in tuple(items_method()):
            if (
                getattr(item, "object_id", None) == object_id
                and getattr(item, "terminal_selection_kind", None) == "terminal_block"
                and callable(getattr(item, "commit_drag_position", None))
                and callable(getattr(item, "setPos", None))
            ):
                return item
        return None

    def get_state(self) -> dict[str, Any]:
        state = super().get_state()
        state.update({
            "pressed_object_id": self._pressed_object_id,
            "pressed_scene_position": self._pressed_scene_position,
            "dragging": self._dragging,
            "insertion_active": self._insertion_active,
            "insertion_target": dict(self._insertion_target or {}),
            "original_drag_position": self._original_drag_position,
            "pressed_hit": self._pressed_hit,
            "route_edit_active": self._route_edit_bend_index is not None,
            "route_edit_bend_index": self._route_edit_bend_index,
            "route_edit_position": self._route_edit_position,
            "grab_mode": self._grab_mode,
            "grab_axis": self._grab_axis,
            "rotation_pivot": self._rotation_pivot,
            "pivot_pick_pending": self._pivot_pick_pending,
        })
        return state


__all__ = ["SelectTool"]
