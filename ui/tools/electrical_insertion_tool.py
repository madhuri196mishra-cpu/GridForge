# ============================================================
# GridForge V2 — Electrical Insertion Interaction Tool
# ============================================================

"""Transient UI interaction for series insertion and explicit PT/CVT shunt attachment."""

from __future__ import annotations

import math
from typing import Any, Mapping
from uuid import uuid4

from core.application.errors import ApplicationError
from core.model import EndpointReference
from core.application.commands.insertion_commands import (
    AttachVoltageInstrumentShuntCommand,
    InsertEquipmentIntoConnectionCommand,
)
from core.application.services.insertion_contract import INSERTION_CONTRACTS
from ui.canvas.symbol_preview_item import SymbolPreviewItem
from ui.styling.presentation_style import VisualState, visual_pen
from ui.core.qt import QBrush, QGraphicsEllipseItem, QGraphicsLineItem, QLineF, QPointF, QRectF, Qt
from .tool_base import ToolBase
from .endpoint_identity_adapter import EndpointIdentityAdapter


class ElectricalInsertionTool(ToolBase):
    """UI-only gesture coordinator; it never mutates Core or persistent SLD state."""

    TOOL_ID = "electrical-insertion"

    def __init__(
        self,
        controller: Any,
        application: Any,
        selection_manager: Any,
        snap_system: Any,
        preview_layer: Any = None,
        symbol_registry: Any = None,
    ) -> None:
        super().__init__(
            controller=controller,
            application=application,
            selection_manager=selection_manager,
            snap_system=snap_system,
        )
        self._preview_layer = preview_layer
        self._symbol_registry = symbol_registry
        self._equipment_type: str | None = None
        self._equipment_id: str | None = None
        self._creation_parameters: dict[str, Any] = {}
        self._orientation = 0.0
        self._target: dict[str, Any] | None = None
        self._target_item: Any | None = None
        self._last_resolution_ambiguous = False
        self._last_draft_connection_id: str | None = None
        self._preview_owner = f"electrical-insertion:{uuid4().hex}"
        self._shunt_mode = False
        self._shunt_position: tuple[float, float] | None = None
        self._shunt_endpoint_a: Any | None = None
        self._shunt_endpoint_a_position: tuple[float, float] | None = None
        self._pending_shunt_endpoint: tuple[Any, tuple[float, float]] | None = None
        self._placement_started_this_interaction = False
        self._shunt_hover_position: tuple[float, float] | None = None
        self._primary_connection_arrangement: str | None = None
        self._primary_conductor_role_a: str | None = None
        self._primary_conductor_role_b: str | None = None

    @property
    def tool_id(self) -> str:
        return self.TOOL_ID

    @property
    def name(self) -> str:
        return "Insert Equipment"

    def begin(self, equipment_type: str, *, equipment_id: str | None = None,
              creation_parameters: Mapping[str, Any] | None = None,
              orientation: float = 0.0,
              primary_connection_arrangement: str | None = None,
              primary_conductor_role_a: str | None = None,
              primary_conductor_role_b: str | None = None) -> None:
        equipment_type = str(equipment_type).strip().lower()
        contract = INSERTION_CONTRACTS.get(equipment_type)
        if contract is None:
            raise ValueError(f"Equipment type {equipment_type!r} is not insertion-capable.")
        if contract.insertion_mode not in {"SERIES", "SERIES_PRIMARY", "SHUNT_PRIMARY"}:
            raise ValueError(f"Equipment type {equipment_type!r} has an unsupported insertion mode.")
        self._shunt_mode = contract.insertion_mode == "SHUNT_PRIMARY"
        self._clear_shunt_state()
        self._equipment_type = equipment_type
        self._equipment_id = equipment_id
        self._creation_parameters = dict(creation_parameters or {})
        self._orientation = float(orientation)
        self._primary_connection_arrangement = primary_connection_arrangement
        self._primary_conductor_role_a = primary_conductor_role_a
        self._primary_conductor_role_b = primary_conductor_role_b
        self._clear_target()

    @property
    def last_resolution_ambiguous(self) -> bool:
        return self._last_resolution_ambiguous

    def insertion_target(self, event: Any) -> dict[str, Any] | None:
        if self._shunt_mode:
            return self._resolve_shunt_placement(event)
        return self._resolve_target(event)

    def on_activate(self) -> None:
        self._clear_target()

    def on_deactivate(self) -> None:
        self._clear_target()
        self._clear_shunt_state()

    def on_mouse_press(self, event: Any) -> bool:
        """Accept a series-wire insertion or begin a two-endpoint PT/CVT shunt workflow."""
        self._ensure_active()
        if self._equipment_type is None:
            return False
        if self._shunt_mode:
            return self._on_shunt_mouse_press(event)
        target = self._resolve_target(event)
        if target is None:
            self._clear_target()
            return False
        self._set_target(target)
        return True

    def on_mouse_move(self, event: Any) -> bool:
        self._ensure_active()
        if self._shunt_mode:
            return self._on_shunt_mouse_move(event)
        target = self._resolve_target(event)
        if target is None:
            self._clear_target()
            return False
        self._set_target(target)
        return True

    def on_mouse_release(self, event: Any) -> bool:
        self._ensure_active()
        if self._equipment_type is None:
            return False
        if self._shunt_mode:
            return self._on_shunt_mouse_release(event)
        # A previous hover target is visual guidance only. The release
        # position must independently resolve to one current, unambiguous
        # connection; stale hover state must never authorize topology mutation.
        target = self._resolve_target(event)
        if target is None:
            draft_connection_id = self._last_draft_connection_id
            self._clear_target()
            if draft_connection_id is not None:
                self._report_feedback(
                    f"Draft Simple Wire {draft_connection_id} is not a committed Core connection. "
                    "Commit the DraftNetwork connection before inserting series equipment."
                )
            else:
                self._report_feedback(
                    "No eligible committed Simple Wire segment at the release point. "
                    "Move to another segment to retry or press Esc to cancel."
                )
            return False
        anchors = self._terminal_anchors()
        required_roles = INSERTION_CONTRACTS[self._equipment_type].terminal_mapping
        missing_anchors = tuple(role for role in required_roles if role not in anchors)
        if missing_anchors:
            self._report_feedback(
                "Insertion symbol definition is missing terminal anchors: "
                + ", ".join(missing_anchors)
            )
            return False
        try:
            command = InsertEquipmentIntoConnectionCommand(
                connection_id=str(target["connection_id"]),
                equipment_type=self._equipment_type,
                equipment_id=self._equipment_id,
                insertion_position=tuple(target["closest_point"]),
                orientation=self._orientation,
                terminal_mapping=INSERTION_CONTRACTS[self._equipment_type].terminal_mapping,
                creation_parameters=self._creation_parameters,
                segment_index=int(target["segment_index"]),
                terminal_anchors=anchors,
                route_geometry=target["route_geometry"],
            )
        except (TypeError, ValueError) as exc:
            # Malformed or stale hit snapshots can fail immutable command
            # construction before Application.execute is reached. Treat this
            # as a rejected gesture, not an exception escaping Qt dispatch.
            self._clear_target()
            self._report_feedback(
                f"Electrical insertion target is invalid; reselect a current wire segment: {exc}"
            )
            return False
        try:
            result = self.execute_command(command)
        except ApplicationError as exc:
            # CommandManager rolls back before surfacing a structured
            # Application error. Keep the insertion intent and preview.
            self._set_target(target)
            detail = str(getattr(exc, "message", "") or exc)
            self._report_targeted_feedback(
                f"Electrical insertion was not committed; preview retained: {detail}", target
            )
            return False
        except RuntimeError as exc:
            # Application.execute also uses RuntimeError for its pre-command
            # save/commit gate. Do not swallow unrelated post-commit/runtime
            # failures because those may follow a successful Core commit.
            detail = str(exc)
            if not detail.startswith((
                "Another DraftNetwork commit is in progress",
                "Project persistence is in progress",
            )):
                raise
            self._set_target(target)
            self._report_targeted_feedback(
                f"Electrical insertion is temporarily blocked; preview retained: {detail}", target
            )
            return False
        if not getattr(result, "success", False):
            self._set_target(target)
            detail = getattr(result, "message", "Electrical insertion failed.")
            self._report_targeted_feedback(
                f"Electrical insertion was not committed; preview retained: {detail}",
                target,
            )
            return False
        equipment_id = str(result.metadata.get("equipment_id"))
        self.get_selection_manager().select_single(equipment_id)
        self._report_feedback(self._success_feedback(equipment_id))
        self._clear_target()
        return True

    def _success_feedback(self, equipment_id: str) -> str:
        """Report the electrical meaning of a completed insertion, not just placement."""
        if self._equipment_type == "current_transformer":
            return (
                f"Current Transformer {equipment_id} inserted in series (P1-P2). "
                "Secondary terminals S1/S2 remain separate for measurement wiring."
            )
        if self._equipment_type == "breaker":
            return (
                f"Breaker {equipment_id} inserted in series; the original connection "
                "has been replaced by two independently addressable connections."
            )
        if self._equipment_type == "disconnector":
            return (
                f"Disconnector {equipment_id} inserted in series; the original "
                "connection has been split into two connections."
            )
        if self._equipment_type == "transformer":
            return (
                f"Transformer {equipment_id} inserted in series; verify winding "
                "voltage bases and parameters before running a study."
            )
        return f"{self._equipment_type} {equipment_id} inserted into the existing connection."

    def on_key_press(self, event: Any) -> bool:
        if self._is_escape_event(event):
            if self._shunt_mode:
                self._clear_shunt_state()
            else:
                self._clear_target()
            return True
        if self._shunt_mode:
            key = getattr(event, "key", None)
            if callable(key):
                key = key()
            if isinstance(event, dict):
                key = event.get("key", key)
            raw_key = getattr(key, "value", key)
            if raw_key in (ord("R"), ord("r"), "R", "r", "Key_R") and self._shunt_position is not None:
                self._orientation = (self._orientation + 90.0) % 360.0
                self._show_shunt_preview(self._shunt_hover_position)
                self._report_feedback(f"Voltage instrument orientation: {self._orientation:g}°")
                return True
        return False

    def on_cancel(self) -> bool:
        had_target = self._target is not None or self._shunt_position is not None or self._shunt_endpoint_a is not None
        self._clear_target()
        self._clear_shunt_state()
        return had_target


    def _resolve_shunt_placement(self, event: Any) -> dict[str, Any] | None:
        """Resolve a symbol placement point; no existing wire is selected or split."""
        try:
            snap = self.snap_system.snap(
                self.event_position(event), allow_grid=True, allow_object=True, intent="PLACE"
            )
            position = getattr(snap, "position", None)
            if position is None:
                return None
            return {"closest_point": self._position_tuple(position), "insertion_mode": "SHUNT_PRIMARY"}
        except (AttributeError, TypeError, ValueError, RuntimeError):
            return None

    def _snap_shunt_endpoint(self, event: Any) -> tuple[Any, tuple[float, float]] | None:
        """Resolve only the endpoint explicitly hit by the engineer.

        Equipment terminals use canonical equipment_id/terminal_role identity.
        A Bus-body hit is constrained to that Bus and resolves one unique
        attachment; all other hit kinds, including ambiguous terminals, fail
        closed. There is deliberately no global nearest-endpoint fallback.
        """
        try:
            hit = getattr(event, "presentation_hit", None)
            tolerance = getattr(event, "endpoint_snap_tolerance_scene", None)
            if tolerance is None:
                tolerance = getattr(event, "insertion_tolerance_scene", None)
            if isinstance(event, dict):
                hit = event.get("presentation_hit", hit)
                tolerance = event.get(
                    "endpoint_snap_tolerance_scene",
                    event.get("insertion_tolerance_scene", tolerance),
                )
            if tolerance is None:
                tolerance = getattr(self.snap_system, "tolerance", None)
            kind_value = getattr(hit, "kind", None)
            kind = getattr(kind_value, "value", kind_value)
            position = self.event_position(event)
            if kind == "terminal" and getattr(hit, "terminal_kind", None) == "equipment_terminal":
                snap = self.snap_system.snap_equipment_terminal(
                    position,
                    equipment_id=hit.equipment_id,
                    terminal_role=hit.terminal_role,
                    terminal_id=hit.terminal_id,
                    object_tolerance=tolerance,
                )
            elif kind == "node" and isinstance(getattr(hit, "object_id", None), str):
                snap = self.snap_system.snap_bus_attachment(
                    position,
                    bus_id=hit.object_id,
                    attachment_id=getattr(hit, "attachment_id", None),
                    object_tolerance=tolerance,
                )
            else:
                return None
            if snap is None or getattr(snap, "position", None) is None:
                return None
            return EndpointIdentityAdapter.from_snap_result(snap), self._position_tuple(snap.position)
        except (AttributeError, TypeError, ValueError, RuntimeError) as exc:
            self._report_feedback(f"PT/CVT primary endpoint snap rejected: {exc}")
            return None

    def _on_shunt_mouse_press(self, event: Any) -> bool:
        if self._shunt_position is None:
            placement = self._resolve_shunt_placement(event)
            if placement is None:
                self._report_feedback("Place the PT/CVT symbol at a valid SLD position.")
                return False
            self._shunt_position = tuple(placement["closest_point"])
            self._placement_started_this_interaction = True
            self._show_shunt_preview()
            self._report_feedback("Select the first primary endpoint. PT/CVT insertion is shunt-only; the feeder will remain intact.")
            return True
        snapped = self._snap_shunt_endpoint(event)
        if snapped is None:
            return False
        endpoint, position = snapped
        if self._shunt_endpoint_a is not None and endpoint == self._shunt_endpoint_a:
            self._report_feedback("The second PT/CVT primary endpoint must be distinct from the first.")
            return False
        self._pending_shunt_endpoint = (endpoint, position)
        self._show_shunt_preview(position)
        return True

    def _on_shunt_mouse_move(self, event: Any) -> bool:
        if self._shunt_position is None:
            return False
        self._shunt_hover_position = None
        if self._shunt_endpoint_a is not None:
            snapped = self._snap_shunt_endpoint(event)
            if snapped is not None:
                self._shunt_hover_position = snapped[1]
        else:
            try:
                self._shunt_hover_position = self._position_tuple(self.event_position(event))
            except (TypeError, ValueError):
                self._shunt_hover_position = None
        self._show_shunt_preview(self._shunt_hover_position)
        return True

    def _on_shunt_mouse_release(self, event: Any) -> bool:
        if self._placement_started_this_interaction:
            self._placement_started_this_interaction = False
            return True
        if self._pending_shunt_endpoint is None:
            return False
        pressed_endpoint, _pressed_position = self._pending_shunt_endpoint
        self._pending_shunt_endpoint = None
        # The release point must still identify the same explicit canonical
        # endpoint selected on press. A drag-away, stale marker, or changed
        # hit target cannot authorize a shunt attachment.
        released = self._snap_shunt_endpoint(event)
        if released is None or released[0] != pressed_endpoint:
            self._report_feedback(
                "PT/CVT endpoint selection changed before release; select the endpoint again."
            )
            self._show_shunt_preview()
            return False
        endpoint, position = released
        if self._shunt_endpoint_a is None:
            self._shunt_endpoint_a = endpoint
            self._shunt_endpoint_a_position = position
            self._shunt_hover_position = None
            self._show_shunt_preview()
            self._report_feedback("First primary endpoint selected. Select the second, distinct electrical endpoint.")
            return True
        if endpoint == self._shunt_endpoint_a:
            self._report_feedback("PT/CVT primary endpoints must be distinct.")
            return False
        return self._commit_shunt(endpoint, position)

    def _show_shunt_preview(self, hover_position: tuple[float, float] | None = None) -> None:
        if self._preview_layer is None or self._equipment_type is None or self._shunt_position is None:
            return
        clear_owner = getattr(self._preview_layer, "clear_owner", None)
        if callable(clear_owner):
            clear_owner(self._preview_owner)
        mapping = INSERTION_CONTRACTS[self._equipment_type].terminal_mapping
        anchors = self._terminal_anchors()
        anchor_a = self._rotated_anchor(anchors.get(mapping[0]), self._shunt_position)
        anchor_b = self._rotated_anchor(anchors.get(mapping[1]), self._shunt_position)
        items = []
        pen = visual_pen("connection", VisualState.PREVIEW, width=2.2)
        pen.setStyle(Qt.PenStyle.DashLine)
        if self._shunt_endpoint_a_position is not None:
            line = QGraphicsLineItem(QLineF(QPointF(*anchor_a), QPointF(*self._shunt_endpoint_a_position)))
            line.setPen(pen)
            line.setOpacity(0.72)
            items.append(line)
            marker_position = self._shunt_endpoint_a_position
            radius = 3.0
            marker = QGraphicsEllipseItem(QRectF(marker_position[0]-radius, marker_position[1]-radius, radius*2, radius*2))
            marker_pen = visual_pen("terminal", VisualState.PREVIEW, width=1.3)
            marker.setPen(marker_pen)
            marker.setBrush(QBrush(marker_pen.color()))
            items.append(marker)
        target_b = hover_position or (self._pending_shunt_endpoint[1] if self._pending_shunt_endpoint else None)
        if target_b is not None:
            line = QGraphicsLineItem(QLineF(QPointF(*anchor_b), QPointF(*target_b)))
            line.setPen(pen)
            line.setOpacity(0.72)
            items.append(line)
            radius = 3.0
            marker = QGraphicsEllipseItem(QRectF(target_b[0]-radius, target_b[1]-radius, radius*2, radius*2))
            marker_pen = visual_pen("terminal", VisualState.PREVIEW, width=1.3)
            marker.setPen(marker_pen)
            marker.setBrush(QBrush(marker_pen.color()))
            items.append(marker)
        definition = self._symbol_definition()
        if definition is not None:
            items.append(SymbolPreviewItem(
                definition, position=self._shunt_position, rotation=self._orientation,
                terminal_names=mapping, element_type=self._equipment_type, preview_opacity=0.62,
            ))
        add_owned = getattr(self._preview_layer, "add_items_for_owner", None)
        if callable(add_owned):
            add_owned(self._preview_owner, items)
        else:
            add_items = getattr(self._preview_layer, "add_items", None)
            if callable(add_items):
                add_items(items)

    def _commit_shunt(self, endpoint_b: Any, endpoint_b_position: tuple[float, float]) -> bool:
        if self._equipment_type is None or self._shunt_position is None or self._shunt_endpoint_a is None:
            return False
        if not all((self._primary_connection_arrangement, self._primary_conductor_role_a, self._primary_conductor_role_b)):
            self._report_feedback(
                "PT/CVT insertion requires an explicit primary arrangement and conductor roles. "
                "Configure phase-to-phase or phase-to-neutral with endpoint conductor roles before insertion."
            )
            return False
        mapping = INSERTION_CONTRACTS[self._equipment_type].terminal_mapping
        anchors = self._terminal_anchors()
        missing = tuple(role for role in mapping if role not in anchors)
        if missing:
            self._report_feedback("PT/CVT symbol definition is missing primary terminal anchors: " + ", ".join(missing))
            return False
        try:
            layer_id = "default"
            getter = getattr(self.controller, "get_sld_controller", None)
            layer_controller = getter() if callable(getter) else self.controller
            active_layer = getattr(layer_controller, "active_layer_id", None)
            if callable(active_layer):
                active_layer = active_layer()
            if isinstance(active_layer, str) and active_layer.strip():
                layer_id = active_layer.strip()
            command = AttachVoltageInstrumentShuntCommand(
                equipment_type=self._equipment_type,
                primary_endpoint_a=self._shunt_endpoint_a,
                primary_endpoint_b=endpoint_b,
                insertion_position=self._shunt_position,
                orientation=self._orientation,
                creation_parameters=self._creation_parameters,
                equipment_id=self._equipment_id,
                layer_id=layer_id,
                primary_connection_arrangement=self._primary_connection_arrangement,
                primary_conductor_role_a=self._primary_conductor_role_a,
                primary_conductor_role_b=self._primary_conductor_role_b,
            )
            result = self.execute_command(command)
            if not getattr(result, "success", False):
                self._report_shunt_rejection(
                    getattr(result, "message", "PT/CVT shunt attachment failed."),
                    endpoint_b,
                )
                self._show_shunt_preview(endpoint_b_position)
                return False
            equipment_id = str(result.metadata.get("equipment_id"))
            self.get_selection_manager().select_single(equipment_id)
            self._report_feedback(f"{self._equipment_type} attached in shunt across two explicit endpoints.")
            self._clear_shunt_state()
            return True
        except ApplicationError as exc:
            # Expected Application/Core validation failures are normal
            # engineering feedback, not unhandled Qt input-handler errors.
            # Preserve the complete two-endpoint intent so the engineer can
            # correct the selection/configuration and retry without restarting.
            detail = str(getattr(exc, "message", "") or exc)
            self._show_shunt_preview(endpoint_b_position)
            self._report_shunt_rejection(
                f"PT/CVT shunt attachment was not committed; preview retained: {detail}",
                endpoint_b,
                error=exc,
            )
            return False
        except RuntimeError as exc:
            # Persistence/commit gates may temporarily block the command.
            # Retain the exact endpoint selections for a deliberate retry.
            detail = str(exc)
            if not detail.startswith((
                "Another DraftNetwork commit is in progress",
                "Project persistence is in progress",
            )):
                raise
            self._show_shunt_preview(endpoint_b_position)
            self._report_shunt_rejection(
                f"PT/CVT shunt attachment is temporarily blocked; preview retained: {detail}",
                endpoint_b,
            )
            return False
        except (KeyError, TypeError, ValueError) as exc:
            self._report_shunt_rejection(
                f"PT/CVT shunt attachment rejected: {exc}",
                endpoint_b,
                error=exc,
            )
            self._show_shunt_preview(endpoint_b_position)
            return False

    def _report_shunt_rejection(
        self,
        message: str,
        endpoint_b: Any,
        *,
        error: Any = None,
    ) -> None:
        """Target a shunt rejection only when a canonical endpoint identity is known."""
        details = getattr(error, "details", None)
        if not isinstance(details, Mapping):
            details = {}
        bus_id = details.get("bus_id")
        attachment_id = details.get("attachment_id")
        equipment_id = details.get("equipment_id")
        terminal_role = details.get("terminal_role")
        if (
            isinstance(bus_id, str) and bus_id.strip()
            and isinstance(attachment_id, str) and attachment_id.strip()
        ):
            identity = EndpointReference.bus(bus_id.strip(), attachment_id.strip())
            domain = "bus_attachment"
        elif (
            isinstance(equipment_id, str) and equipment_id.strip()
            and isinstance(terminal_role, str) and terminal_role.strip()
        ):
            identity = (equipment_id.strip(), terminal_role.strip())
            domain = "terminal"
        else:
            endpoint = endpoint_b if endpoint_b is not None else self._shunt_endpoint_a
            if isinstance(endpoint, EndpointReference) and endpoint.is_bus:
                identity = endpoint
                domain = "bus_attachment"
            elif (
                isinstance(endpoint, EndpointReference)
                and endpoint.is_terminal
                and isinstance(endpoint.equipment_id, str)
                and endpoint.equipment_id.strip()
                and isinstance(endpoint.terminal_role, str)
                and endpoint.terminal_role.strip()
            ):
                identity = (endpoint.equipment_id.strip(), endpoint.terminal_role.strip())
                domain = "terminal"
            else:
                self._report_feedback(message)
                return
        reporter = getattr(self.controller, "show_targeted_diagnostic", None)
        if callable(reporter):
            reporter(
                str(message).strip() or "PT/CVT shunt attachment was not committed.",
                identity,
                domain,
            )
            return
        self._report_feedback(message)

    def _clear_shunt_state(self) -> None:
        self._shunt_position = None
        self._shunt_endpoint_a = None
        self._shunt_endpoint_a_position = None
        self._pending_shunt_endpoint = None
        self._placement_started_this_interaction = False
        self._shunt_hover_position = None
        if self._preview_layer is not None:
            clear_owner = getattr(self._preview_layer, "clear_owner", None)
            if callable(clear_owner):
                clear_owner(self._preview_owner)

    def _resolve_target(self, event: Any) -> dict[str, Any] | None:
        self._last_resolution_ambiguous = False
        self._last_draft_connection_id = None
        position = self._position_tuple(self.event_position(event))
        explicit_item = event.get("connection_item") if isinstance(event, dict) else None
        if explicit_item is not None:
            return self._target_for_item(explicit_item, position)

        scene = None
        get_scene = getattr(self.snap_system, "get_scene", None)
        if callable(get_scene):
            scene = get_scene()
        if scene is None:
            get_scene = getattr(self.controller, "get_scene", None)
            if callable(get_scene):
                scene = get_scene()
        if scene is None:
            scene = getattr(self.controller, "scene", None)

        try:
            tolerance = max(0.0, float(getattr(event, "insertion_tolerance_scene", 0.0) or 0.0))
        except (TypeError, ValueError):
            tolerance = 0.0
        items_at = getattr(scene, "items", None)
        if not callable(items_at):
            return None
        try:
            if tolerance > 0.0:
                query = QRectF(
                    position[0] - tolerance,
                    position[1] - tolerance,
                    tolerance * 2.0,
                    tolerance * 2.0,
                )
                hit_items = tuple(items_at(query))
            else:
                hit_items = tuple(items_at(QPointF(*position)))
        except (TypeError, RuntimeError):
            hit_items = ()

        candidates: list[tuple[float, Any, dict[str, Any]]] = []
        for candidate_item in hit_items:
            target = self._target_for_item(candidate_item, position, set_target_item=False)
            if target is None:
                continue
            try:
                distance = float(target["distance"])
            except (KeyError, TypeError, ValueError):
                continue
            if not math.isfinite(distance) or (tolerance > 0.0 and distance > tolerance):
                continue
            candidates.append((distance, candidate_item, target))

        if candidates:
            candidates.sort(key=lambda candidate: candidate[0])
            nearest_distance = candidates[0][0]
            nearest = [
                candidate for candidate in candidates
                if abs(candidate[0] - nearest_distance) <= max(1e-6, tolerance * 1e-4)
            ]
            nearest_connection_ids = {
                str(candidate[2].get("connection_id")) for candidate in nearest
            }
            if len(nearest_connection_ids) > 1:
                # Geometric ambiguity at a crossing is never resolved by
                # graphics stacking order or converted into ordinary placement.
                self._last_resolution_ambiguous = True
                self._clear_target()
                return None
            _, item, target = candidates[0]
            resolved = dict(target)
            resolved["_graphics_item"] = item
            return resolved

        # Compatibility path for controller adapters without scene point queries.
        for name in ("connection_item_at", "sld_connection_item_at", "canvas_item_at"):
            resolver = getattr(self.controller, name, None)
            if callable(resolver):
                item = resolver(position)
                target = self._target_for_item(item, position)
                if target is not None:
                    return target
        return None

    def _target_for_item(
        self,
        item: Any,
        position: tuple[float, float],
        *,
        set_target_item: bool = True,
    ) -> dict[str, Any] | None:
        if item is None:
            return None
        resolver = getattr(item, "insertion_target", None)
        if not callable(resolver):
            return None
        try:
            target = resolver(position)
        except (TypeError, ValueError, RuntimeError):
            return None
        if not isinstance(target, dict):
            return None
        connection_id = target.get("connection_id")
        if not isinstance(connection_id, str) or not connection_id.strip():
            # DraftNetwork wires intentionally have no Core connection ID.
            # The insertion command mutates a committed Core connection, so
            # never substitute a presentation/draft ID as its authority.
            draft_id = target.get("draft_connection_id")
            if isinstance(draft_id, str) and draft_id.strip():
                self._last_draft_connection_id = draft_id.strip()
            return None
        resolved = dict(target)
        resolved["_graphics_item"] = item
        return resolved

    def _set_target(self, target: dict[str, Any]) -> None:
        resolved = dict(target)
        target_item = resolved.pop("_graphics_item", None)
        if self._target == resolved and self._target_item is target_item:
            self._show_preview(resolved)
            return
        # Clear the previous wire's highlight before replacing its graphics
        # item. Target resolution must remain side-effect free: otherwise the
        # old item is lost before its visual state can be restored.
        self._clear_target_visual()
        self._target = resolved
        self._target_item = target_item
        self._show_preview(resolved)
        if self._target_item is not None:
            setter = getattr(self._target_item, "set_visual_state", None)
            if callable(setter):
                setter("preview")

    def _show_preview(self, target: dict[str, Any]) -> None:
        if self._preview_layer is None or self._equipment_type is None:
            return
        # Replace only this insertion interaction's preview; other tools
        # may own independent transient graphics in the same layer.
        clear_owner = getattr(self._preview_layer, "clear_owner", None)
        if callable(clear_owner):
            clear_owner(self._preview_owner)
        position = tuple(target["closest_point"])
        anchors = self._terminal_anchors()
        mapping = INSERTION_CONTRACTS[self._equipment_type].terminal_mapping
        input_anchor = self._rotated_anchor(anchors.get(mapping[0]), position)
        output_anchor = self._rotated_anchor(anchors.get(mapping[1]), position)
        source = tuple(target.get("source", position))
        destination = tuple(target.get("target", position))
        route = [tuple(point) for point in target.get("route", ())]
        segment = int(target.get("segment_index", 0))
        polyline = [source, *route, destination]
        if segment >= len(polyline) - 1:
            return
        # Match the committed SLDService route split exactly: each
        # replacement lead terminates at the real equipment terminal anchor.
        # The symbol centre is a placement coordinate, never a conductor bend.
        first = [*polyline[:segment + 1], input_anchor]
        second = [output_anchor, *polyline[segment + 1:]]
        items = []
        for points in (first, second):
            for a, b in zip(points, points[1:]):
                line = QGraphicsLineItem(QLineF(QPointF(*a), QPointF(*b)))
                pen = visual_pen("connection", VisualState.PREVIEW, width=2.6)
                pen.setStyle(Qt.PenStyle.SolidLine)
                line.setPen(pen)
                line.setOpacity(0.62)
                items.append(line)

        # Mark the exact symbol terminal anchors so the engineer can see
        # where the existing route will reconnect on either side.
        anchor_pen = visual_pen("terminal", VisualState.PREVIEW, width=1.25)
        anchor_pen.setStyle(Qt.PenStyle.SolidLine)
        anchor_brush = QBrush(anchor_pen.color())
        for anchor in (input_anchor, output_anchor):
            radius = 2.8
            marker = QGraphicsEllipseItem(QRectF(
                float(anchor[0]) - radius,
                float(anchor[1]) - radius,
                radius * 2.0,
                radius * 2.0,
            ))
            marker.setPen(anchor_pen)
            marker.setBrush(anchor_brush)
            marker.setOpacity(0.78)
            marker.setZValue(1.0)
            items.append(marker)

        definition = self._symbol_definition()
        if definition is not None:
            items.append(SymbolPreviewItem(
                definition,
                position=position,
                rotation=self._orientation,
                terminal_names=mapping,
                element_type=self._equipment_type,
                preview_opacity=0.55,
            ))
        add_owned = getattr(self._preview_layer, "add_items_for_owner", None)
        if callable(add_owned):
            add_owned(self._preview_owner, items)
        else:
            add_items = getattr(self._preview_layer, "add_items", None)
            if callable(add_items):
                add_items(items)

    def _terminal_anchors(self) -> dict[str, tuple[float, float]]:
        definition = self._symbol_definition()
        if definition is None or self._equipment_type is None:
            return {}
        return {
            str(role): tuple(definition.get_terminal_anchor(role))
            for role in INSERTION_CONTRACTS[self._equipment_type].terminal_mapping
            if definition.has_terminal_anchor(role)
        }

    def _symbol_definition(self) -> Any | None:
        registry = self._symbol_registry
        if registry is None or self._equipment_type is None:
            return None
        require = getattr(registry, "require", None)
        if not callable(require):
            return None
        try:
            return require(self._equipment_type)
        except KeyError:
            return None

    def _rotated_anchor(self, anchor: tuple[float, float] | None,
                        position: tuple[float, float]) -> tuple[float, float]:
        if anchor is None:
            return position
        lx, ly = float(anchor[0]), float(anchor[1])
        radians = math.radians(self._orientation)
        return (
            position[0] + lx * math.cos(radians) - ly * math.sin(radians),
            position[1] + lx * math.sin(radians) + ly * math.cos(radians),
        )

    def _clear_target_visual(self) -> None:
        if self._target_item is not None:
            setter = getattr(self._target_item, "set_visual_state", None)
            if callable(setter):
                setter("normal")
        if self._preview_layer is not None:
            clear_owner = getattr(self._preview_layer, "clear_owner", None)
            if callable(clear_owner):
                clear_owner(self._preview_owner)
            else:
                clear = getattr(self._preview_layer, "clear", None)
                if callable(clear):
                    clear()

    def _clear_target(self) -> None:
        self._clear_target_visual()
        self._target = None
        self._target_item = None

    def _report_targeted_feedback(self, message: str, target: Any) -> None:
        connection_id = target.get("connection_id") if isinstance(target, Mapping) else None
        reporter = getattr(self.controller, "show_targeted_diagnostic", None)
        if connection_id is not None and callable(reporter):
            reporter(message, str(connection_id), "connection")
            return
        self._report_feedback(message)

    def _report_feedback(self, message: str) -> None:
        for name in ("show_status_message", "set_status_message", "notify_user"):
            callback = getattr(self.controller, name, None)
            if callable(callback):
                callback(message)
                return

    @staticmethod
    def _position_tuple(position: Any) -> tuple[float, float]:
        if hasattr(position, "x") and hasattr(position, "y"):
            return float(position.x()), float(position.y())
        if isinstance(position, (tuple, list)) and len(position) >= 2:
            return float(position[0]), float(position[1])
        raise TypeError("Scene position must expose x/y coordinates.")


__all__ = ["ElectricalInsertionTool"]
