# ============================================================
# File: ui/tools/wire_tool.py
# GridForge V2 — Simple Wired Connection Tool
# Author: Subhendu Mishra
# ============================================================
"""Create a Simple Wire direct-connectivity relationship without a Line/Cable model."""

from __future__ import annotations

from typing import Any, Optional, Tuple

from core.application.commands.simple_wire_commands import CreateSimpleWireConnectionCommand
from core.application.commands.draft_commands import CreateDraftConnectionCommand
from core.application.draft.network import DraftEndpointReference
from core.application.errors import ApplicationError

from ui.connections.connection_preview import ConnectionPreview
from ui.connections.connection_router import ConnectionRouter, ExistingRoute
from ui.core.qt import QPointF

from .endpoint_identity_adapter import EndpointIdentityAdapter
from ui.core.snap_system import SnapIntent, SnapType
from ui.canvas.canvas_hit import CanvasHitKind
from .tool_base import ToolBase


class WireTool(ToolBase):
    """Capture two valid electrical endpoints and submit one canonical connection command."""

    TOOL_ID = "wire"

    def __init__(self, controller: Any, application: Any, selection_manager: Any, snap_system: Any, preview_layer: Any = None) -> None:
        super().__init__(controller=controller, application=application, selection_manager=selection_manager, snap_system=snap_system)
        self._start_position: Optional[Tuple[float, float]] = None
        self._start_snap: Any = None
        self._current_position: Optional[Tuple[float, float]] = None
        self._last_snap_result: Any = None
        self._last_command_result: Any = None
        self._failure_reason = ""
        self._preview = ConnectionPreview()
        self._preview_layer = preview_layer or getattr(controller, "preview_layer", None)
        self._preview_owner = f"wire-tool:{id(self)}"
        self._wire_layer_id: str | None = None
        self._wire_marker_states: dict[int, tuple[Any, str]] = {}
        self._router = ConnectionRouter()
        self._route_points: tuple[tuple[float, float], ...] = ()
        self._route_valid = False
        self._preflight_document_id: str | None = None
        self._preflight_snapshot_id: str | None = None
        self._preflight_revision: int | None = None

    @property
    def tool_id(self) -> str:
        return self.TOOL_ID

    @property
    def has_source_endpoint(self) -> bool:
        """Return whether the first electrical endpoint has been acquired."""
        return self._preview.source_endpoint is not None

    @property
    def name(self) -> str:
        return "Simple Wire (direct connection)"

    @property
    def description(self) -> str:
        return "Direct endpoint connectivity only; no conductor impedance or physical cable/line model."

    def on_activate(self) -> None:
        self._last_snap_result = None
        self._last_command_result = None
        self._clear_state()

    def on_deactivate(self) -> None:
        self._clear_state()
        self._last_snap_result = None
        self._last_command_result = None

    def on_mouse_press(self, event: Any) -> bool:
        self._ensure_active()
        snap_result = self._snap(event)
        self._last_snap_result = snap_result
        if snap_result is None:
            return False
        if getattr(snap_result, "snap_type", None) is not SnapType.OBJECT:
            return False
        try:
            position = self._position_tuple(snap_result.position)
            endpoint = self._authoring_endpoint(snap_result)
            # Resolve the active layer before mutating preview state. If the
            # document/layer context is invalid, the user must not be left
            # with a half-started wire whose source cannot be committed.
            layer_id = (
                self._capture_active_layer_id()
                if self._preview.source_endpoint is None
                else None
            )
        except (TypeError, ValueError) as exc:
            self._route_points = ()
            self._route_valid = False
            detail = str(exc).strip() or "The snapped endpoint identity is invalid."
            self._failure_reason = f"Cannot use this electrical endpoint: {detail}"
            if self._preview.source_endpoint is not None:
                self._preview.update_target(
                    None,
                    valid=False,
                    reason=self._failure_reason,
                )
                self._update_terminal_marker_feedback(
                    self._start_snap, snap_result, target_state="invalid_target"
                )
                self._show_preview()
            self._report_feedback(self._failure_reason)
            return False

        if self._preview.source_endpoint is None:
            presentation = getattr(self.application, "presentation", None)
            document_id = getattr(presentation, "document_id", None)
            if not isinstance(document_id, str) or not document_id.strip():
                self._report_feedback("Simple Wire requires an active SLD document. Open or activate an SLD document, then start the wire again.")
                return False
            # Bind the first endpoint to the document that owns this gesture.
            # Waiting until target preflight would allow a document switch
            # between clicks to silently combine identities from two SLDs.
            self._preflight_document_id = document_id.strip()
            self._failure_reason = ""
            self._preview.begin(endpoint)
            self._route_points = ()
            self._route_valid = False
            self._wire_layer_id = layer_id
            self._start_snap = snap_result
            self._start_position = position
            self._current_position = position
            self._preview.update_cursor(position)
            self._update_terminal_marker_feedback(snap_result)
            self._show_preview()
            return True
        self._current_position = position
        self._failure_reason = ""
        self._preview.update_target(endpoint, valid=True)
        self._preview.update_cursor(position)
        endpoint_pair = self._preview.get_endpoint_pair()
        same_equipment = (
            endpoint_pair is not None
            and self._same_equipment_terminals(endpoint_pair[0], endpoint_pair[1])
        )
        self._update_terminal_marker_feedback(
            self._start_snap,
            snap_result,
            target_state="invalid_target" if same_equipment else "valid_target",
        )
        if endpoint_pair is None:
            self._preview.update_target(
                None,
                valid=False,
                reason="A source endpoint is required before committing a Simple Wire.",
            )
            self._show_preview()
            return False

        if self._same_equipment_terminals(endpoint_pair[0], endpoint_pair[1]):
            reason = "A Simple Wire cannot connect two terminals on the same equipment. Choose a terminal on another electrical object."
            self._failure_reason = reason
            self._preview.update_target(
                endpoint_pair[1],
                valid=False,
                reason=reason,
            )
            self._report_targeted_feedback(reason, snap_result)
            self._show_preview()
            return False
        preflight = self._preflight_connection_candidate(endpoint_pair[0], endpoint_pair[1])
        if preflight is not None and not preflight.accepted:
            reason = preflight.reason or "The draft connection candidate is not admissible."
            self._failure_reason = reason
            self._preview.update_target(endpoint_pair[1], valid=False, reason=reason)
            self._update_terminal_marker_feedback(self._start_snap, snap_result, target_state="invalid_target")
            self._report_targeted_feedback(reason, snap_result)
            self._show_preview()
            return False

        if not self._calculate_auto_route(position, snap_result):
            self._preview.update_target(endpoint_pair[1], valid=False, reason=self._failure_reason)
            self._update_terminal_marker_feedback(self._start_snap, snap_result, target_state="invalid_target")
            self._report_targeted_feedback(self._failure_reason, snap_result)
            self._show_preview()
            return False
        presentation_route = self._route_payload_from_points(self._route_points)
        try:
            result = self._execute_connection(
                endpoint_pair[0],
                endpoint_pair[1],
                source_snap=self._start_snap,
                target_snap=snap_result,
                presentation_route=presentation_route,
            )
        except (ApplicationError, ValueError) as exc:
            # Domain/Application validation failures are normal authoring
            # outcomes. Keep the source endpoint active and report the reason
            # in the canvas instead of re-raising through Qt's event handler.
            self._last_command_result = exc
            detail = str(getattr(exc, "message", "") or exc).strip()
            self._report_connection_rejection(
                f"Connection was not created: {detail}",
                endpoint_pair[1],
                snap_result,
            )
            return False

        self._last_command_result = result
        if not getattr(result, "success", False):
            # A failed Application command is not a committed connection.
            # Keep the source endpoint and show why the attempted wire failed.
            reason = str(getattr(result, "message", "") or "").strip()
            if not reason:
                reason = "The Application rejected the connection command."
            self._report_connection_rejection(
                f"Connection was not created: {reason}",
                endpoint_pair[1],
                snap_result,
            )
            return False
        self._clear_state()
        return True

    def on_mouse_move(self, event: Any) -> bool:
        self._ensure_active()
        if self._preview.source_endpoint is None:
            return False
        snap_result = self._snap(event)
        self._last_snap_result = snap_result
        if snap_result is None:
            position = self._position_tuple(self.event_position(event))
            self._current_position = position
            self._preview.update_cursor(position)
            self._preview.update_target(
                None,
                valid=False,
                reason="Move the cursor onto a stable electrical object endpoint.",
            )
            self._update_terminal_marker_feedback(self._start_snap)
            self._route_points = ()
            self._route_valid = False
            self._show_preview()
            return True

        position = self._position_tuple(snap_result.position)
        self._current_position = position
        self._preview.update_cursor(position)

        # Grid/none snaps are valid cursor positions but are not electrical
        # endpoints. Never pass them to EndpointIdentityAdapter: the adapter
        # deliberately rejects missing object identity so that presentation
        # geometry cannot be promoted into an electrical connection.
        if getattr(getattr(snap_result, "snap_type", None), "name", None) != "OBJECT":
            self._preview.update_target(
                None,
                valid=False,
                reason="Move the cursor onto a stable electrical object endpoint.",
            )
            self._update_terminal_marker_feedback(self._start_snap)
            self._route_points = ()
            self._route_valid = False
            self._show_preview()
            return True

        try:
            endpoint = self._authoring_endpoint(snap_result)
        except (TypeError, ValueError) as exc:
            self._route_points = ()
            self._route_valid = False
            detail = str(exc).strip() or "The snapped endpoint identity is invalid."
            self._failure_reason = f"Cannot use this electrical endpoint: {detail}"
            self._preview.update_target(
                None,
                valid=False,
                reason=self._failure_reason,
            )
            self._update_terminal_marker_feedback(
                self._start_snap, snap_result, target_state="invalid_target"
            )
            self._report_feedback(self._failure_reason)
            self._show_preview()
            return True

        source_endpoint = self._preview.source_endpoint
        same_equipment = self._same_equipment_terminals(
            source_endpoint, endpoint
        )
        preflight = None
        if not same_equipment:
            preflight = self._preflight_connection_candidate(source_endpoint, endpoint)
        accepted = not same_equipment and (preflight is None or preflight.accepted)
        reason = ("A Simple Wire cannot connect two terminals on the same equipment." if same_equipment else (preflight.reason if preflight is not None and not preflight.accepted else ""))
        if accepted and not self._calculate_auto_route(position, snap_result):
            accepted = False
            reason = self._failure_reason
        elif not accepted:
            self._route_points = ()
            self._route_valid = False
        self._failure_reason = reason
        self._preview.update_target(endpoint, valid=accepted, reason=reason)
        self._update_terminal_marker_feedback(self._start_snap, snap_result, target_state="valid_target" if accepted else "invalid_target")
        self._show_preview()
        return True

    def on_mouse_release(self, event: Any) -> bool:
        self._ensure_active()
        return self._preview.source_endpoint is not None

    def on_mouse_double_click(self, event: Any) -> bool:
        # A double-click is not a second wire endpoint gesture. Qt emits a
        # distinct double-click event after the first press/release sequence;
        # forwarding it to on_mouse_press can start a new wire immediately
        # after a successful connection cleared the preview state.
        del event
        return False

    def on_key_press(self, event: Any) -> bool:
        self._ensure_active()
        if self._is_escape_event(event):
            return self.on_cancel()
        return False

    def on_cancel(self) -> bool:
        self._ensure_active()
        had_state = self._preview.source_endpoint is not None
        self._clear_state()
        return had_state

    def on_reset(self) -> None:
        self._ensure_active()
        self._clear_state()

    def _snap(self, event: Any) -> Any:
        scene_position = self.event_position(event)
        if isinstance(scene_position, (tuple, list)) and len(scene_position) >= 2:
            scene_position = QPointF(float(scene_position[0]), float(scene_position[1]))
        snap_system = self.get_snap_system()
        presentation_hit = getattr(event, "presentation_hit", None)
        if presentation_hit is not None:
            if presentation_hit.kind is CanvasHitKind.AMBIGUOUS_TERMINALS:
                # Never let nearest-point ordering silently resolve a pointer
                # hit that the canvas has already identified as ambiguous.
                return None
            if presentation_hit.kind is CanvasHitKind.TERMINAL:
                tolerance = getattr(event, "endpoint_snap_tolerance_scene", None)
                if presentation_hit.terminal_kind == "equipment_terminal":
                    exact_snap = getattr(snap_system, "snap_equipment_terminal", None)
                    if not callable(exact_snap):
                        raise TypeError("SnapSystem must resolve an explicitly selected equipment terminal.")
                    return exact_snap(
                        scene_position,
                        equipment_id=presentation_hit.equipment_id,
                        terminal_role=presentation_hit.terminal_role,
                        terminal_id=presentation_hit.terminal_id,
                        object_tolerance=tolerance,
                    )
                if presentation_hit.terminal_kind == "draft_equipment_terminal":
                    exact_snap = getattr(snap_system, "snap_draft_terminal", None)
                    if not callable(exact_snap):
                        raise TypeError("SnapSystem must resolve an explicitly selected draft terminal.")
                    return exact_snap(
                        scene_position,
                        draft_id=presentation_hit.equipment_id,
                        equipment_type=presentation_hit.draft_equipment_type,
                        terminal_role=presentation_hit.terminal_role,
                        terminal_id=presentation_hit.terminal_id,
                        object_tolerance=tolerance,
                    )
                if presentation_hit.terminal_kind == "draft_bus_attachment":
                    exact_snap = getattr(snap_system, "snap_draft_bus_attachment", None)
                    if not callable(exact_snap):
                        raise TypeError("SnapSystem must resolve an explicitly selected draft Bus attachment.")
                    return exact_snap(
                        scene_position,
                        draft_id=presentation_hit.equipment_id,
                        attachment_id=presentation_hit.attachment_id,
                        object_tolerance=tolerance,
                    )
                # An explicit terminal marker is a semantic hit, not a hint
                # for nearest-point acquisition. Terminal blocks/points and
                # unknown terminal kinds are not Simple Wire endpoints; never
                # downgrade them to a generic snap that could select a nearby
                # breaker terminal or Bus attachment by distance.
                return None
            if (
                presentation_hit.kind is CanvasHitKind.NODE
                and getattr(presentation_hit, "node_kind", None) == "bus"
            ):
                bus_id = presentation_hit.object_id
                if not isinstance(bus_id, str) or not bus_id.strip():
                    return None
                exact_bus_snap = getattr(snap_system, "snap_bus_attachment", None)
                if not callable(exact_bus_snap):
                    raise TypeError("SnapSystem must resolve an explicitly selected Bus attachment.")
                # A Bus body hit is constrained to that Bus. If none of its
                # canonical attachments is within tolerance, reject the hit;
                # never acquire a different nearby Bus/equipment terminal.
                return exact_bus_snap(
                    scene_position,
                    bus_id=bus_id,
                    object_tolerance=getattr(event, "endpoint_snap_tolerance_scene", None),
                )
        snap = getattr(snap_system, "snap", None)
        if not callable(snap):
            raise TypeError("SnapSystem must provide snap().")
        intent = SnapIntent.WIRE_TARGET if self._preview.source_endpoint is not None else SnapIntent.WIRE_START
        result = snap(
            scene_position, allow_grid=False, allow_object=True, intent=intent,
            object_tolerance=getattr(event, "endpoint_snap_tolerance_scene", None),
        )
        if getattr(result, "position", None) is None:
            return None
        return result

    def _preflight_connection_candidate(self, endpoint_from: Any, endpoint_to: Any) -> Any | None:
        """Validate every candidate against the active document/version."""
        preflight = getattr(self.application, "preflight_connection_candidate", None)
        from types import SimpleNamespace
        def rejected(reason: str) -> Any:
            return SimpleNamespace(accepted=False, reason=reason, draft_snapshot_id="", draft_revision=-1)
        if not callable(preflight):
            return rejected("Application draft connection preflight is unavailable.")
        presentation = getattr(self.application, "presentation", None)
        document_id = getattr(presentation, "document_id", None)
        if not isinstance(document_id, str) or not document_id.strip():
            return rejected("Draft Simple Wire requires an active SLD document.")
        if self._preflight_document_id is not None and self._preflight_document_id != document_id:
            return rejected("The active SLD document changed during wire preview. Cancel and restart the wire.")
        self._preflight_document_id = document_id
        try:
            result = preflight(
                document_id=document_id,
                source=self._as_draft_endpoint(endpoint_from),
                target=self._as_draft_endpoint(endpoint_to),
                expected_snapshot_id=self._preflight_snapshot_id,
                expected_revision=self._preflight_revision,
                connection_kind="simple_wire",
                layer_id=self._wire_layer_id or "default",
            )
        except (ApplicationError, TypeError, ValueError, RuntimeError) as exc:
            from types import SimpleNamespace
            return SimpleNamespace(
                accepted=False,
                reason=str(getattr(exc, "message", "") or exc).strip() or "Application rejected the draft connection preflight.",
                draft_snapshot_id="",
                draft_revision=-1,
            )
        if self._preflight_snapshot_id is None and result.draft_snapshot_id:
            self._preflight_snapshot_id = result.draft_snapshot_id
            self._preflight_revision = result.draft_revision
        return result

    def _execute_connection(
        self,
        endpoint_from: Any,
        endpoint_to: Any,
        *,
        source_snap: Any,
        target_snap: Any,
        presentation_route: dict | None = None,
    ) -> Any:
        if endpoint_from is None or endpoint_to is None:
            raise ValueError("WireTool requires two canonical electrical endpoint references.")
        if endpoint_from == endpoint_to:
            self._preview.update_target(
                endpoint_to,
                valid=False,
                reason="Choose a different electrical endpoint.",
            )
            self._show_preview()
            return None
        if isinstance(endpoint_from, DraftEndpointReference) or isinstance(endpoint_to, DraftEndpointReference):
            source = self._as_draft_endpoint(endpoint_from)
            target = self._as_draft_endpoint(endpoint_to)
            existing_id = self._existing_draft_connection_id(source, target)
            if existing_id is not None:
                self._preview.update_target(
                    endpoint_to,
                    valid=False,
                    reason=f"These endpoints are already connected by {existing_id}.",
                )
                self._show_preview()
                # The duplicate is an existing draft connection, but the
                # user gesture is anchored to the exact target snap. Navigate
                # to that terminal through the existing diagnostic locator;
                # do not invent a connection-selection identity for drafts.
                self._report_targeted_feedback(
                    f"Wire not created: these endpoints are already connected ({existing_id}).",
                    target_snap,
                )
                return None
            from uuid import uuid4
            command = CreateDraftConnectionCommand(
                document_id=getattr(self.application.presentation, "document_id", None),
                connection={
                    "connection_id": f"draft-wire-{uuid4().hex}",
                    "source": source.to_dict(),
                    "target": target.to_dict(),
                    "connection_kind": "simple_wire",
                    "route": dict(presentation_route or {}),
                    "layer_id": self._wire_layer_id or "default",
                }
            )
        else:
            command = CreateSimpleWireConnectionCommand(
                endpoint_a=endpoint_from,
                endpoint_b=endpoint_to,
                presentation_route=presentation_route,
                presentation_layer_id=self._wire_layer_id or "default",
            )
        return self.execute_command(command)

    @staticmethod
    def _same_equipment_terminals(endpoint_from: Any, endpoint_to: Any) -> bool:
        """Return True when both canonical terminal references share an owner.

        Bus attachments and junction endpoints are intentionally excluded.
        Equipment family is part of identity so equal local IDs in different
        equipment namespaces are not treated as the same physical equipment.
        """
        def owner_identity(endpoint: Any) -> tuple[str, str] | None:
            if isinstance(endpoint, DraftEndpointReference):
                if not endpoint.is_terminal:
                    return None
                return (str(endpoint.equipment_type).strip().lower(), str(endpoint.object_id))
            if bool(getattr(endpoint, "is_terminal", False)):
                equipment_type = getattr(endpoint, "equipment_type", None)
                equipment_type = getattr(equipment_type, "value", equipment_type)
                object_id = getattr(endpoint, "object_id", None)
                if equipment_type is None or object_id is None:
                    return None
                return (str(equipment_type).strip().lower(), str(object_id))
            return None

        source_owner = owner_identity(endpoint_from)
        target_owner = owner_identity(endpoint_to)
        return source_owner is not None and source_owner == target_owner

    def _capture_active_layer_id(self) -> str:
        """Capture the active document layer when the first wire endpoint is acquired."""
        getter = getattr(self.controller, "get_sld_controller", None)
        sld_controller = getter() if callable(getter) else None
        layer_id = getattr(sld_controller, "active_layer_id", "default")
        if not isinstance(layer_id, str) or not layer_id.strip():
            raise ValueError("Wire authoring requires a valid active SLD presentation layer.")
        return layer_id.strip()

    @staticmethod
    def _authoring_endpoint(snap_result: Any) -> Any:
        """Resolve one snap through the canonical identity adapter before assigning draft scope."""
        endpoint = EndpointIdentityAdapter.from_snap_result(snap_result)
        draft_id = getattr(snap_result, "draft_id", None)
        if draft_id is None:
            return endpoint
        if str(draft_id).strip() != str(endpoint.object_id):
            raise ValueError("Draft snap identity does not match the resolved endpoint object.")

        # Draft scope is assigned only after the presentation source, snap
        # candidate and canonical endpoint have agreed. The same endpoint
        # representation is used by preview and the command payload.
        if endpoint.is_bus:
            return DraftEndpointReference.bus(
                bus_id=str(endpoint.object_id),
                attachment_id=str(endpoint.attachment_id),
                scope="draft",
            )
        if endpoint.is_terminal:
            return DraftEndpointReference.terminal(
                draft_id=str(endpoint.object_id),
                equipment_type=str(endpoint.equipment_type.value),
                terminal_role=str(endpoint.terminal_role),
                scope="draft",
            )
        raise ValueError("Unsupported draft electrical endpoint kind.")

    @staticmethod
    def _as_draft_endpoint(endpoint: Any) -> DraftEndpointReference:
        if isinstance(endpoint, DraftEndpointReference):
            return endpoint
        from core.model import EndpointReference
        if not isinstance(endpoint, EndpointReference):
            raise TypeError("Unsupported endpoint type for draft connection.")
        if endpoint.is_bus:
            return DraftEndpointReference.bus(
                bus_id=str(endpoint.object_id),
                attachment_id=str(endpoint.attachment_id),
                scope="core",
            )
        return DraftEndpointReference.terminal(
            draft_id=str(endpoint.object_id),
            equipment_type=str(endpoint.equipment_type.value),
            terminal_role=str(endpoint.terminal_role),
            scope="core",
        )

    def _existing_draft_connection_id(
        self,
        source: DraftEndpointReference,
        target: DraftEndpointReference,
    ) -> str | None:
        """Avoid dispatching a duplicate draft wire for an existing endpoint pair."""
        reader = getattr(self.application, "read_draft_network", None)
        if not callable(reader):
            return None
        try:
            snapshot = reader()
        except (RuntimeError, TypeError, ValueError):
            # The Application command handler remains the authoritative guard.
            return None
        if not isinstance(snapshot, dict):
            return None
        connections = snapshot.get("connections", ())
        if not isinstance(connections, (list, tuple)):
            return None
        source_data = source.to_dict()
        target_data = target.to_dict()
        for item in connections:
            if not isinstance(item, dict):
                continue
            connection_source = item.get("source")
            connection_target = item.get("target")
            if not isinstance(connection_source, dict) or not isinstance(connection_target, dict):
                continue
            if (
                (connection_source == source_data and connection_target == target_data)
                or (connection_source == target_data and connection_target == source_data)
            ):
                connection_id = item.get("connection_id")
                return str(connection_id) if connection_id else "an existing draft connection"
        return None

    @staticmethod
    def _route_payload(
        start: Tuple[float, float] | None,
        end: Tuple[float, float],
    ) -> dict[str, Any]:
        """Build canonical orthogonal presentation metadata (bend points only)."""
        if start is None:
            raise ValueError("A source position is required to route a wire.")
        sx, sy = float(start[0]), float(start[1])
        ex, ey = float(end[0]), float(end[1])
        bends = [] if sx == ex or sy == ey else [[ex, sy]]
        return {"routing_mode": "orthogonal", "ownership": "auto", "points": bends}

    @staticmethod
    def _endpoint_payload(endpoint: Any) -> dict[str, Any] | None:
        converter = getattr(endpoint, "to_dict", None) or getattr(endpoint, "to_mapping", None)
        if not callable(converter):
            return None
        payload = converter()
        return dict(payload) if callable(getattr(payload, "items", None)) else None

    @staticmethod
    def _scene_point(item: Any, point: Any) -> tuple[float, float]:
        if hasattr(point, "x") and hasattr(point, "y"):
            x, y = float(point.x()), float(point.y())
        else:
            x, y = float(point[0]), float(point[1])
        mapper = getattr(item, "mapToScene", None)
        if callable(mapper):
            mapped = mapper(QPointF(x, y))
            return float(mapped.x()), float(mapped.y())
        return x, y

    def _routing_context(
        self, excluded_ids: set[str]
    ) -> tuple[list[tuple[float, float, float, float]], list[ExistingRoute]]:
        layer = self._preview_layer
        scene_getter = getattr(layer, "get_scene", None)
        scene = scene_getter() if callable(scene_getter) else getattr(layer, "scene", None)
        if scene is None or not callable(getattr(scene, "items", None)):
            raise RuntimeError("Simple Wire obstacle-aware routing requires the active SLD scene.")
        obstacles: list[tuple[float, float, float, float]] = []
        routes: list[ExistingRoute] = []
        seen: set[int] = set()
        for item in tuple(scene.items()):
            if item is None:
                continue
            endpoints_getter = getattr(item, "visual_endpoints", None)
            route_getter = getattr(item, "route_points", None)
            if callable(endpoints_getter) and callable(route_getter):
                if id(item) in seen:
                    continue
                seen.add(id(item))
                try:
                    a, b = endpoints_getter()
                    points = (self._scene_point(item, a),) + tuple(
                        self._scene_point(item, point) for point in tuple(route_getter())
                    ) + (self._scene_point(item, b),)
                    routes.append(ExistingRoute(
                        points=points,
                        source_endpoint_identity=self._endpoint_payload(
                            getattr(item, "source_endpoint", None)
                        ),
                        target_endpoint_identity=self._endpoint_payload(
                            getattr(item, "target_endpoint", None)
                        ),
                    ))
                except (AttributeError, TypeError, ValueError, RuntimeError) as exc:
                    raise RuntimeError(
                        "Cannot verify an existing SLD route; Simple Wire routing is blocked."
                    ) from exc
                continue
            parent_getter = getattr(item, "parentItem", None)
            if callable(parent_getter) and parent_getter() is not None:
                continue
            object_id = getattr(item, "object_id", None)
            if object_id is None or str(object_id) in excluded_ids:
                continue
            bounds_getter = getattr(item, "sceneBoundingRect", None)
            if not callable(bounds_getter):
                raise RuntimeError("Cannot inspect an SLD equipment obstacle; Simple Wire routing is blocked.")
            try:
                rect = bounds_getter()
                bounds = (
                    float(rect.left()), float(rect.top()),
                    float(rect.right()), float(rect.bottom()),
                )
            except (TypeError, ValueError, RuntimeError) as exc:
                raise RuntimeError("Cannot inspect an SLD equipment obstacle; Simple Wire routing is blocked.") from exc
            if bounds[2] > bounds[0] and bounds[3] > bounds[1]:
                obstacles.append(bounds)
        return obstacles, routes

    def _calculate_auto_route(self, target_position: tuple[float, float], target_snap: Any) -> bool:
        if self._start_position is None or self._start_snap is None:
            self._route_valid = False
            self._failure_reason = "Select a source electrical endpoint first."
            return False
        excluded = {
            str(value)
            for value in (
                getattr(self._start_snap, "object_id", None) or getattr(self._start_snap, "draft_id", None),
                getattr(target_snap, "object_id", None) or getattr(target_snap, "draft_id", None),
            )
            if value is not None
        }
        try:
            obstacles, routes = self._routing_context(excluded)
            source = self._authoring_endpoint(self._start_snap)
            target = self._authoring_endpoint(target_snap)
            scene_getter = getattr(self._preview_layer, "get_scene", None)
            scene = scene_getter() if callable(scene_getter) else getattr(self._preview_layer, "scene", None)
            scale = 1.0
            views_getter = getattr(scene, "views", None)
            if callable(views_getter):
                views = tuple(views_getter())
                if views:
                    candidate_scale = abs(float(views[0].transform().m11()))
                    if candidate_scale > 1e-9:
                        scale = candidate_scale
            path = self._router.route(
                self._start_position,
                target_position,
                obstacles=obstacles,
                existing_routes=routes,
                source_endpoint_identity=self._endpoint_payload(source),
                target_endpoint_identity=self._endpoint_payload(target),
                clearance=5.0 / scale,
                route_clearance=8.0 / scale,
            )
            self._route_points = path.points
            self._route_valid = True
            self._failure_reason = ""
            return True
        except (TypeError, ValueError, RuntimeError) as exc:
            self._route_points = ()
            self._route_valid = False
            self._failure_reason = f"No collision-free Simple Wire route: {exc}"
            return False

    @staticmethod
    def _route_payload_from_points(
        points: tuple[tuple[float, float], ...]
    ) -> dict[str, Any]:
        if len(points) < 2:
            raise ValueError("A valid computed route requires both endpoint positions.")
        return {
            "routing_mode": "orthogonal",
            "ownership": "auto",
            "points": [list(point) for point in points[1:-1]],
        }

    def _preview_polyline(self) -> tuple[Tuple[float, float], ...]:
        if self._start_position is None or self._current_position is None:
            return ()
        start = self._start_position
        end = self._current_position
        if str(getattr(self, "_failure_reason", "")).startswith("No collision-free Simple Wire route:"):
            return ()
        points = self._route_points if self._route_valid and len(self._route_points) >= 2 else (start, end)
        # Keep both endpoint entries even when they coincide at wire start;
        # PreviewLayer safely omits zero-length graphics segments.
        return tuple(points)

    def _report_connection_rejection(
        self,
        message: str,
        endpoint: Any,
        snap_result: Any,
    ) -> None:
        """Keep command failures on one targeted, non-mutating feedback path."""
        detail = str(message).strip() or "The Application rejected the connection command."
        self._failure_reason = detail
        self._preview.update_target(endpoint, valid=False, reason=detail)
        self._update_terminal_marker_feedback(
            self._start_snap, snap_result, target_state="invalid_target"
        )
        self._report_targeted_feedback(detail, snap_result)
        self._show_preview()

    def _report_targeted_feedback(self, message: str, snap_result: Any = None) -> None:
        """Target a rejected wire gesture at its exact terminal or equipment node."""
        identity = None
        domain = "node"
        if snap_result is not None:
            source = getattr(snap_result, "source", None)
            object_id = getattr(snap_result, "object_id", None)
            if object_id is None:
                object_id = getattr(source, "object_id", None)
            normalized_id = str(object_id).strip() if object_id is not None else ""
            terminal_role = getattr(snap_result, "terminal_name", None)
            draft_id = getattr(snap_result, "draft_id", None)
            if draft_id is not None:
                normalized_id = str(draft_id).strip()
                terminal_role = getattr(snap_result, "draft_terminal_role", None)
                if normalized_id and isinstance(terminal_role, str) and terminal_role.strip():
                    identity = (normalized_id, "DRAFT_TERMINAL", terminal_role.strip())
                    domain = "terminal"
            elif normalized_id and isinstance(terminal_role, str) and terminal_role.strip():
                # Committed EquipmentTerminalMarkerItem.object_id is the
                # canonical (equipment_id, terminal_role) selection identity.
                identity = (normalized_id, terminal_role.strip())
                domain = "terminal"
            elif normalized_id:
                identity = normalized_id
        reporter = getattr(self.controller, "show_targeted_diagnostic", None)
        if identity is not None and callable(reporter):
            reporter(message, identity, domain)
            return
        self._report_feedback(message)

    def _report_feedback(self, message: str) -> None:
        for name in ("show_status_message", "set_status_message", "notify_user"):
            callback = getattr(self.controller, name, None)
            if callable(callback):
                callback(message)
                return

    def _show_preview(self) -> None:
        layer = self._preview_layer
        if layer is None or self._start_position is None or self._current_position is None:
            return
        points = self._preview_polyline()
        failure_reason = str(getattr(self, "_failure_reason", ""))
        reason = failure_reason or self._preview.validation_reason
        show_connection_preview = getattr(layer, "show_connection_preview", None)
        if callable(show_connection_preview):
            failure_text = failure_reason.lower()
            if "ambiguous" in failure_text or "multiple terminals" in failure_text:
                state = "ambiguous"
            elif self._preview.target_endpoint is None:
                state = (
                    "pending_source"
                    if self._current_position == self._start_position
                    else "no_target"
                )
            else:
                state = "valid_target" if self._preview.valid else "invalid_target"
            items = tuple(show_connection_preview(
                self._preview_owner,
                points,
                target_position=self._current_position,
                state=state,
                reason=reason,
            ))
        else:
            show_polyline = getattr(layer, "show_polyline", None)
            if callable(show_polyline):
                show_polyline(self._preview_owner, points)
                items_getter = getattr(layer, "items_for_owner", None)
                items = tuple(items_getter(self._preview_owner)) if callable(items_getter) else ()
            else:
                show_segment = getattr(layer, "show_segment", None)
                if not callable(show_segment):
                    return
                show_segment(self._start_position, self._current_position)
                items_getter = getattr(layer, "items", None)
                items = tuple(items_getter()) if callable(items_getter) else ()
            if reason and items:
                set_tooltip = getattr(items[-1], "setToolTip", None)
                if callable(set_tooltip):
                    set_tooltip(reason)

    @staticmethod
    def _position_tuple(position: Any) -> Tuple[float, float]:
        if hasattr(position, "x") and hasattr(position, "y"):
            return float(position.x()), float(position.y())
        if isinstance(position, (tuple, list)) and len(position) >= 2:
            return float(position[0]), float(position[1])
        raise TypeError("SnapResult.position must provide x/y coordinates or a two-element position.")

    @staticmethod
    def _is_escape_event(event: Any) -> bool:
        if event is None:
            return False
        key = getattr(event, "key", None)
        if callable(key):
            key = key()
        if isinstance(event, dict):
            key = event.get("key", key)
        return key in ("Escape", "escape", 0x01000000)

    @staticmethod
    def _marker_identity(snap_result: Any) -> tuple[str, str] | None:
        """Return the canonical equipment/terminal-role pair represented by a snap."""
        if snap_result is None:
            return None
        object_id = getattr(snap_result, "object_id", None)
        terminal_role = getattr(snap_result, "terminal_name", None)
        if getattr(snap_result, "draft_id", None) is not None:
            object_id = getattr(snap_result, "draft_id", None)
            if str(getattr(snap_result, "draft_equipment_type", "")).strip().lower() == "bus":
                attachment_id = getattr(snap_result, "attachment_id", None)
                if object_id is None or not isinstance(attachment_id, str) or not attachment_id:
                    return None
                return str(object_id).strip(), f"BUS_ATTACHMENT:{attachment_id}"
            terminal_role = getattr(snap_result, "draft_terminal_role", None)
        if object_id is None or terminal_role is None:
            return None
        equipment_id = str(object_id).strip()
        role = str(terminal_role).strip()
        if not equipment_id or not role:
            return None
        return equipment_id, role

    def _find_terminal_markers(self, snap_result: Any) -> tuple[Any, ...]:
        """Resolve only existing UI marker items; never synthesize endpoint geometry."""
        identity = self._marker_identity(snap_result)
        if identity is None:
            return ()
        scene_getter = getattr(self.get_snap_system(), "get_scene", None)
        if not callable(scene_getter):
            return ()
        try:
            scene = scene_getter()
            items_getter = getattr(scene, "items", None)
            if not callable(items_getter):
                return ()
            equipment_id, terminal_role = identity
            if terminal_role.startswith("BUS_ATTACHMENT:"):
                attachment_id = terminal_role.split(":", 1)[1]
                return tuple(
                    item for item in items_getter()
                    if getattr(item, "terminal_selection_kind", None) == "draft_bus_attachment"
                    and str(getattr(item, "draft_id", "")) == equipment_id
                    and str(getattr(item, "attachment_id", "")) == attachment_id
                )
            expected_kind = "draft_equipment_terminal" if any(
                getattr(item, "terminal_selection_kind", None) == "draft_equipment_terminal"
                and str(getattr(item, "draft_id", "")) == equipment_id
                and str(getattr(item, "terminal_role", "")) == terminal_role
                for item in items_getter()
            ) else "equipment_terminal"
            return tuple(
                item for item in items_getter()
                if getattr(item, "terminal_selection_kind", None) == expected_kind
                and str(getattr(item, "equipment_id", "")) == equipment_id
                and str(getattr(item, "terminal_role", "")) == terminal_role
            )
        except (RuntimeError, TypeError, ValueError, AttributeError):
            return ()

    def _set_terminal_marker_state(self, marker: Any, state: str) -> None:
        setter = getattr(marker, "set_interaction_state", None)
        if not callable(setter):
            return
        try:
            setter(state)
            self._wire_marker_states[id(marker)] = (marker, state)
        except (RuntimeError, TypeError, ValueError):
            # A marker can be destroyed during a scene refresh. Feedback is
            # transient and must never interrupt the authoritative wire command.
            return

    def _clear_terminal_marker_feedback(self) -> None:
        previous = tuple(self._wire_marker_states.values())
        self._wire_marker_states.clear()
        for marker, _state in previous:
            setter = getattr(marker, "set_interaction_state", None)
            if not callable(setter):
                continue
            try:
                setter("normal")
            except (RuntimeError, TypeError, ValueError):
                continue

    def _update_terminal_marker_feedback(
        self,
        source_snap: Any,
        target_snap: Any = None,
        *,
        target_state: str = "valid_target",
    ) -> None:
        """Project transient source/target states onto existing presentation markers."""
        self._clear_terminal_marker_feedback()
        source_markers = self._find_terminal_markers(source_snap)
        target_markers = self._find_terminal_markers(target_snap)
        if len(source_markers) > 1:
            for marker in source_markers:
                self._set_terminal_marker_state(marker, "ambiguous")
        elif source_markers:
            self._set_terminal_marker_state(source_markers[0], "source")

        if len(target_markers) > 1:
            for marker in target_markers:
                self._set_terminal_marker_state(marker, "ambiguous")
        elif target_markers:
            self._set_terminal_marker_state(target_markers[0], target_state)

    def _clear_state(self) -> None:
        self._clear_terminal_marker_feedback()
        if self._preview_layer is not None:
            clear_owner = getattr(self._preview_layer, "clear_owner", None)
            if callable(clear_owner):
                clear_owner(self._preview_owner)
            else:
                clear_preview = getattr(self._preview_layer, "clear_preview", None)
                if callable(clear_preview):
                    clear_preview()
                else:
                    clear = getattr(self._preview_layer, "clear", None)
                    if callable(clear):
                        clear()
        self._start_position = None
        self._route_points = ()
        self._route_valid = False
        self._wire_layer_id = None
        self._preflight_document_id = None
        self._preflight_snapshot_id = None
        self._preflight_revision = None
        self._failure_reason = ""
        self._start_snap = None
        self._current_position = None
        self._preview.reset()

    def get_state(self) -> dict[str, Any]:
        state = super().get_state()
        state.update({
            "start_position": self._start_position,
            "current_position": self._current_position,
            "preview": self._preview.get_state(),
            "last_snap_result": self._last_snap_result,
            "last_command_result": self._last_command_result,
        })
        return state


__all__ = ["WireTool"]
