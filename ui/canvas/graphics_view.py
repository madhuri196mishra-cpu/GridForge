"""
GridForge V2 — Canvas Graphics View
===================================

File:
    ui/canvas/graphics_view.py

Purpose
-------
Thin Qt viewport boundary for the GridForge SLD canvas.

Architectural role
------------------
GraphicsView is a Qt viewport boundary. Canvas services are composed
outside the view and injected into it.

It does not:
    - create Presentation controllers;
    - create ToolManager;
    - create InteractionManager;
    - create NavigationController;
    - own tool lifecycle;
    - perform electrical calculations;
    - modify Core state;
    - construct domain objects.

The Application layer is the explicit Core↔UI integration boundary.
GraphicsView does not bypass that boundary.

Author:
    Subhendu Mishra
"""

from __future__ import annotations

from core.application.services.insertion_contract import INSERTION_CONTRACTS

import math
from collections import deque
from collections.abc import Mapping
from dataclasses import replace
from time import perf_counter
from typing import Any, Optional

from ui.core.qt import QAction, QBrush, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QEvent, QFormLayout, QGraphicsScene, QGraphicsView, QLineEdit, QMenu, QPainter, QPointF, QRectF, Qt, Signal, QHBoxLayout, QToolButton, QWidget, QLabel
from ui.styling.presentation_style import resolve_style_tokens, token_color
from ui.canvas.interaction_manager import InteractionManager
from ui.canvas.navigation_controller import NavigationController
from ui.canvas.mouse_event_adapter import CanvasMouseEvent
from ui.canvas.canvas_hit import CanvasHitKind, CanvasHitTarget


class GraphicsView(QGraphicsView):
    """Canonical GridForge Canvas viewport."""

    cursor_scene_position = Signal(object)
    layers_requested = Signal()
    PALETTE_EQUIPMENT_MIME = "application/x-gridforge-equipment-type"

    def __init__(
        self,
        controller: Any,
        tool_manager: Any,
        *,
        scene: QGraphicsScene,
        interaction_manager: Optional[InteractionManager] = None,
        navigation_controller: Optional[NavigationController] = None,
        parent: Optional[Any] = None,
        sld_controller: Any | None = None,
    ) -> None:
        if controller is None:
            raise ValueError("controller must not be None.")
        if tool_manager is None:
            raise ValueError("tool_manager must not be None.")
        if scene is None:
            raise ValueError("scene must not be None.")

        super().__init__(parent)
        tokens = resolve_style_tokens()
        self.controller = controller
        self.sld_controller: Any | None = None
        self.tool_manager = tool_manager
        self._scene = scene
        self._last_cursor_scene_position: tuple[float, float] | None = None
        self.interaction_manager = interaction_manager
        self.navigation_controller = navigation_controller
        self._terminal_zoom_listener = None
        self._terminal_ambiguity_tooltip = ""
        self._palette_drag_equipment_type: str | None = None
        self._palette_drag_previous_tool_id: str | None = None
        self._palette_drag_insertion_started = False
        self._palette_drag_insertion_ambiguous = False
        self._palette_drag_preview_started = False
        self._space_pan_active = False
        self._navigation_pan_button: int | None = None
        self._input_dispatch_samples: dict[str, deque[float]] = {}
        self._paint_samples: deque[float] = deque(maxlen=512)

        if self._scene.parent() is None:
            self._scene.setParent(self)
        self.setScene(self._scene)
        if self.navigation_controller is not None:
            self._terminal_zoom_listener = self._apply_terminal_zoom_level
            self.navigation_controller.add_zoom_changed_listener(self._terminal_zoom_listener)
            self._apply_terminal_zoom_level(self.navigation_controller.get_zoom_level())
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)
        self.setObjectName("SLDCanvasView")
        self.setBackgroundBrush(QBrush(token_color("canvas_background")))
        # Electrical symbols and connection routes are vector geometry. Enable
        # predictable edge/text quality while keeping the view's update policy
        # incremental for interactive edits.
        self.setRenderHints(
            self.renderHints()
            | QPainter.RenderHint.Antialiasing
            | QPainter.RenderHint.TextAntialiasing
        )
        self.setViewportUpdateMode(
            QGraphicsView.ViewportUpdateMode.MinimalViewportUpdate
        )
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        # Transient, selection-aware presentation controls. This overlay is a
        # viewport child and never becomes part of the persistent SLD scene.
        self._contextual_strip = QWidget(self.viewport())
        self._contextual_strip.setObjectName("SLDContextualToolStrip")
        strip_layout = QHBoxLayout(self._contextual_strip)
        strip_layout.setContentsMargins(
            tokens.space_xs_px,
            tokens.space_xs_px,
            tokens.space_xs_px,
            tokens.space_xs_px,
        )
        strip_layout.setSpacing(tokens.space_xs_px)
        self._single_symbol_buttons = []
        for label, tooltip, operation in (
            ("↶", "Rotate selected symbol 90° counter-clockwise (Q)", "rotate_ccw"),
            ("↷", "Rotate selected symbol 90° clockwise (E)", "rotate_cw"),
            ("Flip H", "Mirror selected symbol horizontally", "flip_h"),
            ("Flip V", "Mirror selected symbol vertically", "flip_v"),
        ):
            button = QToolButton(self._contextual_strip)
            button.setText(label)
            button.setToolTip(tooltip)
            button.setAccessibleName(tooltip)
            if operation in {"rotate_ccw", "rotate_cw"}:
                degrees = -90.0 if operation == "rotate_ccw" else 90.0
                button.clicked.connect(
                    lambda _checked=False, value=degrees:
                        self.apply_selection_rotation(value, single_symbol_only=True)
                )
            else:
                button.clicked.connect(
                    lambda _checked=False, op=operation: self._apply_contextual_symbol_action(op)
                )
            strip_layout.addWidget(button)
            self._single_symbol_buttons.append(button)

        self._group_transform_buttons = []
        for label, tooltip, rotation, mirror_x, mirror_y in (
            ("↶ Group", "Rotate selected group 90° counter-clockwise", -90.0, False, False),
            ("↷ Group", "Rotate selected group 90° clockwise", 90.0, False, False),
            ("Flip H", "Mirror selected group horizontally (H)", 0.0, True, False),
            ("Flip V", "Mirror selected group vertically (V)", 0.0, False, True),
        ):
            button = QToolButton(self._contextual_strip)
            button.setText(label)
            button.setToolTip(tooltip)
            button.setAccessibleName(tooltip)
            if rotation:
                button.clicked.connect(
                    lambda _checked=False, degrees=rotation:
                        self.apply_selection_rotation(degrees)
                )
            else:
                button.clicked.connect(
                    lambda _checked=False, mx=mirror_x, my=mirror_y:
                        self._apply_contextual_group_action(mirror_x=mx, mirror_y=my)
                )
            strip_layout.addWidget(button)
            button.hide()
            self._group_transform_buttons.append(button)
        self._annotation_quadrant_button = QToolButton(self._contextual_strip)
        self._annotation_quadrant_button.setToolTip(
            "Cycle selected equipment annotations through top-right, top-left, bottom-right, and bottom-left quadrants"
        )
        self._annotation_quadrant_button.setAccessibleName("Change annotation quadrant")
        self._annotation_quadrant_button.clicked.connect(self._cycle_contextual_annotation_quadrant)
        strip_layout.addWidget(self._annotation_quadrant_button)
        self._branch_replacement_button = QToolButton(self._contextual_strip)
        self._branch_replacement_button.setText("Replace Wire")
        self._branch_replacement_button.setToolTip(
            "Replace the selected draft Simple Wire with a Line or Cable"
        )
        self._branch_replacement_button.setAccessibleName(
            "Replace selected Simple Wire with Line or Cable"
        )
        self._branch_replacement_button.clicked.connect(self._start_branch_replacement)
        strip_layout.addWidget(self._branch_replacement_button)
        self._branch_replacement_button.hide()
        self._contextual_strip.hide()

        self._symbol_rotation_actions = []
        self._routed_shortcut_actions = []
        self._action_router = None

        if sld_controller is not None:
            self.bind_sld_controller(sld_controller)

        self._scene.selectionChanged.connect(self._refresh_contextual_tool_strip)
        self.horizontalScrollBar().valueChanged.connect(self._refresh_contextual_tool_strip)
        self.verticalScrollBar().valueChanged.connect(self._refresh_contextual_tool_strip)

    @staticmethod
    def _summarize_timing_samples(samples: Any) -> dict[str, float | int]:
        """Summarize bounded monotonic timing samples without retaining Qt events."""
        values = sorted(float(value) for value in samples)
        if not values:
            return {"count": 0, "last_ms": 0.0, "p50_ms": 0.0, "p95_ms": 0.0, "max_ms": 0.0}

        def percentile(fraction: float) -> float:
            index = max(0, min(len(values) - 1, math.ceil(fraction * len(values)) - 1))
            return values[index] * 1000.0

        return {
            "count": len(values),
            "last_ms": float(samples[-1]) * 1000.0,
            "p50_ms": percentile(0.50),
            "p95_ms": percentile(0.95),
            "max_ms": values[-1] * 1000.0,
        }

    def _record_input_dispatch(self, event_name: str, started: float) -> None:
        samples = self._input_dispatch_samples.setdefault(event_name, deque(maxlen=512))
        samples.append(max(0.0, perf_counter() - started))

    @property
    def last_view_metrics(self) -> dict[str, dict[str, float | int]]:
        """Return recent UI-thread paint and input-dispatch durations in milliseconds.

        These are bounded diagnostic samples, not frame-rate or input-to-visible
        measurements. They retain no Qt events and do not schedule extra paints.
        """
        return {
            "paint": self._summarize_timing_samples(self._paint_samples),
            "input_dispatch": {
                name: self._summarize_timing_samples(samples)
                for name, samples in self._input_dispatch_samples.items()
            },
        }

    def paintEvent(self, event: Any) -> None:
        started = perf_counter()
        try:
            super().paintEvent(event)
        finally:
            self._paint_samples.append(max(0.0, perf_counter() - started))

    def viewportEvent(self, event: Any) -> bool:
        """Measure viewport-delivered mouse/wheel dispatch at the Qt viewport boundary."""
        event_names = (
            (QEvent.Type.MouseButtonPress, "mouse_press"),
            (QEvent.Type.MouseButtonRelease, "mouse_release"),
            (QEvent.Type.MouseMove, "mouse_move"),
            (QEvent.Type.MouseButtonDblClick, "mouse_double_click"),
            (QEvent.Type.Wheel, "wheel"),
        )
        event_name = next(
            (name for kind, name in event_names if event.type() == kind), None
        )
        if event_name is None:
            return super().viewportEvent(event)
        started = perf_counter()
        try:
            return super().viewportEvent(event)
        finally:
            self._record_input_dispatch(event_name, started)

    def event(self, event: Any) -> bool:
        """Measure key dispatch without changing Qt event routing."""
        event_type = event.type()
        if event_type not in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
            return super().event(event)
        event_name = (
            "key_press" if event_type == QEvent.Type.KeyPress else "key_release"
        )
        started = perf_counter()
        try:
            return super().event(event)
        finally:
            self._record_input_dispatch(event_name, started)

    def bind_action_router(self, action_router: Any) -> None:
        """Bind SLD-scoped shortcuts to the canonical UIActionRouter.

        These actions belong to this editor and its child widgets only. They
        cannot fire while focus belongs to Control, Protection, Study, or an
        unrelated property editor. The router remains the sole dispatch path.
        """
        if action_router is None or not callable(getattr(action_router, "dispatch", None)):
            raise TypeError("action_router must provide dispatch().")
        if not callable(getattr(action_router, "is_enabled", None)):
            raise TypeError("action_router must provide is_enabled().")
        if not hasattr(action_router, "definitions"):
            raise TypeError("action_router must expose canonical definitions.")
        candidates: list[tuple[Any, str, str]] = []
        shortcut_owners: dict[str, str] = {}
        reserved_canvas_shortcuts = {
            "g": "Toggle grid visibility",
            "ctrl+g": "Toggle grid snapping",
            "o": "Toggle object/terminal snapping",
        }
        for definition in action_router.definitions.values():
            action_id = str(getattr(definition, "action_id", ""))
            shortcut = getattr(definition, "shortcut", None)
            editor_type = getattr(definition, "metadata", {}).get("editor_type")
            is_sld_tool = action_id.startswith("tool.sld.") and editor_type == "sld"
            is_sld_action = getattr(definition, "scope", None) == "sld"
            if not shortcut or not (is_sld_tool or is_sld_action):
                continue
            identity = self._normalize_shortcut(str(shortcut))
            reserved_owner = reserved_canvas_shortcuts.get(identity)
            if reserved_owner is not None:
                raise ValueError(
                    f"SLD shortcut {shortcut!r} for {action_id!r} conflicts with "
                    f"the SLD canvas control {reserved_owner!r}."
                )
            previous_owner = shortcut_owners.get(identity)
            if previous_owner is not None and previous_owner != action_id:
                raise ValueError(
                    f"SLD shortcut conflict for {shortcut!r}: "
                    f"{previous_owner!r} and {action_id!r}."
                )
            shortcut_owners[identity] = action_id
            candidates.append((definition, action_id, str(shortcut)))

        self._action_router = action_router
        for action in tuple(self._routed_shortcut_actions):
            self.removeAction(action)
            action.deleteLater()
        self._routed_shortcut_actions.clear()

        for definition, action_id, shortcut in candidates:
            action = QAction(str(getattr(definition, "title", action_id)), self)
            action.setObjectName(f"canvas.shortcut.{action_id}")
            action.setShortcut(shortcut)
            action.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            action.triggered.connect(
                lambda _checked=False, key=action_id, router=action_router:
                    router.dispatch(key) if router.is_enabled(key) else None
            )
            self.addAction(action)
            self._routed_shortcut_actions.append(action)

    @staticmethod
    def _normalize_shortcut(shortcut: str) -> str:
        """Normalize modifier order and aliases for editor shortcut validation."""
        aliases = {"control": "ctrl", "cmd": "meta"}
        parts = [aliases.get(part.strip().casefold(), part.strip().casefold())
                 for part in shortcut.split("+") if part.strip()]
        if not parts:
            raise ValueError("SLD shortcuts must contain a key.")
        modifier_order = ("ctrl", "alt", "shift", "meta")
        modifiers = set(parts[:-1])
        return "+".join((*[name for name in modifier_order if name in modifiers], parts[-1]))

    def bind_sld_controller(self, sld_controller: Any) -> None:
        """Bind the canonical SLD document/command capability for contextual edits."""
        if sld_controller is None:
            raise ValueError("sld_controller must not be None.")
        if not callable(getattr(sld_controller, "set_node_presentation", None)):
            raise TypeError("sld_controller must provide set_node_presentation().")
        if not callable(getattr(sld_controller, "set_annotation_blocks", None)):
            raise TypeError("sld_controller must provide set_annotation_blocks().")
        if not hasattr(type(sld_controller), "active_document"):
            raise TypeError("sld_controller must expose active_document.")
        if self.sld_controller is not None and self.sld_controller is not sld_controller:
            raise RuntimeError("GraphicsView is already bound to a different SLDController.")
        self.sld_controller = sld_controller
        self._refresh_contextual_tool_strip()

    def bind_services(
        self,
        *,
        interaction_manager: InteractionManager,
        navigation_controller: NavigationController,
    ) -> None:
        if interaction_manager is None:
            raise ValueError("interaction_manager must not be None.")
        if navigation_controller is None:
            raise ValueError("navigation_controller must not be None.")
        if self.interaction_manager is not None:
            raise RuntimeError("interaction_manager is already bound.")
        if self.navigation_controller is not None:
            raise RuntimeError("navigation_controller is already bound.")
        self.interaction_manager = interaction_manager
        self.navigation_controller = navigation_controller

    @property
    def graphics_scene(self) -> QGraphicsScene:
        return self._scene

    @property
    def last_cursor_scene_position(self) -> tuple[float, float] | None:
        return self._last_cursor_scene_position

    def _selected_presentation_node(self):
        """Resolve exactly one selected SLD node through canonical UI selection."""
        application = getattr(self.controller, "application", None)
        presentation = getattr(application, "presentation", None)
        model = getattr(presentation, "model", None)
        selection_manager = getattr(self.tool_manager, "selection_manager", None)
        active_document = getattr(self.sld_controller, "active_document", None)
        active_model = getattr(active_document, "model", None)
        if (
            model is None
            or selection_manager is None
            or active_document is None
            or active_model is not model
        ):
            return None, None

        # The SelectTool stores node selection in the typed NODE domain.
        # Do not let a connection selection with a coincident identifier
        # accidentally resolve as an equipment symbol.
        node_domain = getattr(selection_manager, "NODE", "node")
        selected_ids = tuple(selection_manager.get_selected_ids(domain=node_domain))
        if len(selected_ids) != 1:
            return None, None
        selected_id = str(selected_ids[0])

        # CanvasHitTarget.NODE may expose the stable presentation item ID
        # ("presentation:<node-id>"), while the SLD model is keyed by node ID.
        # Resolve the same identity variants accepted by SelectTool's group
        # transform path before falling back to the bound equipment identity.
        node = None
        getter = getattr(model, "get_node_optional", None)
        if selected_id.startswith("presentation:") and callable(getter):
            node = getter(selected_id[len("presentation:"):])
        if node is None:
            equipment_getter = getattr(model, "get_node_by_equipment_id_optional", None)
            if callable(equipment_getter):
                node = equipment_getter(selected_id)
        if node is None and callable(getter):
            node = getter(selected_id)
        if node is None:
            return None, None
        active_nodes = getattr(active_model, "nodes", None)
        if active_nodes is not None and node.node_id not in active_nodes:
            return None, None

        accepted_item_ids = (
            selected_id,
            str(getattr(node, "node_id", "")),
            str(getattr(node, "equipment_id", "")),
            f"presentation:{getattr(node, 'node_id', '')}",
        )
        candidates = selection_manager.get_items_for_ids(
            accepted_item_ids, scene=self._scene
        )
        item = next(
            (
                candidate for candidate in candidates
                if str(getattr(candidate, "object_id", "")) in accepted_item_ids
                and getattr(candidate, "symbol_instance", None) is not None
            ),
            None,
        )
        if item is None or getattr(item, "symbol_instance", None) is None:
            return None, None
        return node, item

    def _selected_draft_equipment(self):
        """Resolve exactly one selected DraftNetwork equipment item in the active document."""
        if self.tool_manager is None:
            return None
        application = getattr(self.controller, "application", None)
        presentation = getattr(application, "presentation", None)
        document_id = getattr(presentation, "document_id", None)
        document = getattr(self.sld_controller, "active_document", None)
        if (application is None or not isinstance(document_id, str) or not document_id.strip()
                or document is None
                or getattr(document, "document_id", document_id) != document_id
                or getattr(document, "model", None) is not getattr(presentation, "model", None)):
            return None
        manager = getattr(self.tool_manager, "selection_manager", None)
        if manager is None:
            return None
        selected = tuple(manager.get_selected_ids(domain=getattr(manager, "NODE", "node")))
        if len(selected) != 1:
            return None
        draft_id = str(selected[0])
        reader = getattr(application, "read_draft_network", None)
        if not callable(reader):
            return None
        try:
            snapshot = reader(document_id=document_id)
        except (RuntimeError, TypeError, ValueError):
            # A document switch can race selection refresh. Treat that as a
            # stale selection, not as an exception escaping the Qt event path.
            return None
        if not isinstance(snapshot, Mapping):
            return None
        equipment = next((item for item in snapshot.get("equipment", ())
                          if isinstance(item, dict) and str(item.get("draft_id", "")) == draft_id), None)
        if equipment is None:
            return None
        candidates = manager.get_items_for_ids((draft_id,), scene=self._scene)
        item = next((candidate for candidate in candidates
                     if str(getattr(candidate, "object_id", "")) == draft_id
                     and callable(getattr(candidate, "mapRectToScene", None))
                     and callable(getattr(candidate, "boundingRect", None))), None)
        if item is None:
            return None
        return draft_id, equipment, item

    def _rotate_selected_draft_equipment(self, operation: str) -> bool:
        """Persist DraftNetwork symbol rotation through its Application command."""
        resolved = self._selected_draft_equipment()
        if resolved is None:
            return False
        draft_id, equipment, _item = resolved
        raw_presentation = equipment.get("presentation", {})
        if not isinstance(raw_presentation, Mapping):
            self.controller.show_status_message("Draft equipment rotation rejected: invalid presentation data.")
            return False
        presentation = dict(raw_presentation)
        raw_rotation = presentation.get("rotation", presentation.get("orientation", 0.0))
        if isinstance(raw_rotation, bool) or not isinstance(raw_rotation, (int, float)):
            self.controller.show_status_message("Draft equipment rotation rejected: invalid current orientation.")
            return False
        rotation = float(raw_rotation)
        if not math.isfinite(rotation):
            self.controller.show_status_message("Draft equipment rotation rejected: non-finite current orientation.")
            return False
        if operation == "rotate_ccw":
            rotation = (rotation - 90.0) % 360.0
        elif operation == "rotate_cw":
            rotation = (rotation + 90.0) % 360.0
        else:
            return False
        presentation["rotation"] = rotation
        application = getattr(self.controller, "application", None)
        document_id = getattr(getattr(application, "presentation", None), "document_id", None)
        try:
            from core.application.commands.draft_commands import UpdateDraftEquipmentCommand
            result = application.execute(UpdateDraftEquipmentCommand(
                draft_id=draft_id, changes={"presentation": presentation}, document_id=document_id,
            ))
        except (KeyError, RuntimeError, TypeError, ValueError) as exc:
            self.controller.show_status_message(f"Draft equipment rotation rejected: {exc}")
            return False
        if not getattr(result, "success", False):
            self.controller.show_status_message(
                "Draft equipment rotation rejected: "
                + str(getattr(result, "message", "Application command failed."))
            )
            return False
        self.controller.show_status_message(f"Draft equipment orientation: {rotation:g}°")
        self._refresh_contextual_tool_strip()
        return True

    def _rotation_selection_mode(self) -> str | None:
        """Return single/group only for a complete, active-document symbol selection."""
        if self.sld_controller is None or self.tool_manager is None:
            return None
        document = getattr(self.sld_controller, "active_document", None)
        application = getattr(self.controller, "application", None)
        presentation = getattr(application, "presentation", None)
        if document is None or getattr(document, "model", None) is not getattr(presentation, "model", None):
            return None
        selection_manager = getattr(self.tool_manager, "selection_manager", None)
        if selection_manager is None:
            return None
        node_domain = getattr(selection_manager, "NODE", "node")
        selected_ids = tuple(selection_manager.get_selected_ids(domain=node_domain))
        if len(selected_ids) == 1:
            node, item = self._selected_presentation_node()
            if node is not None and item is not None:
                return "single"
            return "draft_single" if self._selected_draft_equipment() is not None else None
        if len(selected_ids) < 2:
            return None
        select_tool = (
            self.tool_manager.get_tool("select")
            if callable(getattr(self.tool_manager, "get_tool", None))
            else None
        )
        resolver = getattr(select_tool, "selected_transform_nodes", None)
        if not callable(resolver):
            return None
        resolved = tuple(resolver())
        # SelectTool preflights every selected node and symbol; a partial
        # resolution is never advertised or transformed.
        return "group" if len(resolved) == len(selected_ids) else None

    def can_rotate_selection(self) -> bool:
        """Whether the active SLD selection is fully resolvable for rotation."""
        return self._rotation_selection_mode() is not None

    def can_rotate_single_selection(self) -> bool:
        """Whether Q/E may rotate exactly one active SLD symbol."""
        return self._rotation_selection_mode() in {"single", "draft_single"}

    def apply_selection_rotation(
        self,
        rotation_degrees: float,
        *,
        single_symbol_only: bool = False,
    ) -> bool:
        """Rotate one symbol or a fully resolved group through existing Application commands."""
        if (
            isinstance(rotation_degrees, bool)
            or not isinstance(rotation_degrees, (int, float))
            or not math.isfinite(float(rotation_degrees))
            or not math.isclose(abs(float(rotation_degrees)), 90.0)
        ):
            raise ValueError("Selection rotation must be exactly +90 or -90 degrees.")
        mode = self._rotation_selection_mode()
        if mode in {"single", "draft_single"}:
            operation = "rotate_cw" if rotation_degrees > 0 else "rotate_ccw"
            return bool(self._apply_contextual_symbol_action(operation))
        if mode == "group" and not single_symbol_only:
            return bool(self._apply_contextual_group_action(
                rotation_degrees=float(rotation_degrees)
            ))
        if not single_symbol_only:
            self.controller.show_status_message(
                "Rotation rejected: select one symbol or a fully resolvable SLD symbol group."
            )
        return False

    def _refresh_contextual_tool_strip(self, *_args) -> None:
        """Anchor single- or multi-selection controls to visible SLD content."""
        document = getattr(self.sld_controller, "active_document", None)
        if document is None:
            self._contextual_strip.hide()
            return
        branch_selection = self._selected_draft_wire_item()
        if branch_selection is not None:
            branch_item, _selected_connection_id = branch_selection
            for button in self._single_symbol_buttons:
                button.hide()
            for button in self._group_transform_buttons:
                button.hide()
            self._annotation_quadrant_button.hide()
            self._branch_replacement_button.show()
            viewport_bounds = self.mapFromScene(
                branch_item.mapRectToScene(branch_item.boundingRect())
            ).boundingRect()
            viewport_rect = self.viewport().rect()
            if not viewport_bounds.intersects(viewport_rect):
                self._contextual_strip.hide()
                return
            self._contextual_strip.adjustSize()
            width = self._contextual_strip.sizeHint().width()
            height = self._contextual_strip.sizeHint().height()
            x = min(max(4, viewport_bounds.right() + 8), max(4, viewport_rect.width() - width - 4))
            y = min(max(4, viewport_bounds.top() - height - 8), max(4, viewport_rect.height() - height - 4))
            self._contextual_strip.move(x, y)
            self._contextual_strip.show()
            self._contextual_strip.raise_()
            return
        self._branch_replacement_button.hide()
        rotation_mode = self._rotation_selection_mode()
        if rotation_mode is None:
            self._contextual_strip.hide()
            return
        select_tool = (
            self.tool_manager.get_tool("select")
            if self.tool_manager is not None
            and callable(getattr(self.tool_manager, "get_tool", None))
            else None
        )
        group_mode = rotation_mode == "group"
        draft_single_mode = rotation_mode == "draft_single"
        for index, button in enumerate(self._single_symbol_buttons):
            button.setVisible(not group_mode and (not draft_single_mode or index < 2))
        for button in self._group_transform_buttons:
            button.setVisible(group_mode)
        self._annotation_quadrant_button.setVisible(not group_mode and not draft_single_mode)

        if draft_single_mode:
            resolved = self._selected_draft_equipment()
            if resolved is None:
                self._contextual_strip.hide()
                return
            _draft_id, _equipment, item = resolved
            scene_bounds = item.mapRectToScene(item.boundingRect())
        elif group_mode:
            selected = select_tool.selected_transform_nodes()
            active_model = getattr(document, "model", None)
            application = getattr(self.controller, "application", None)
            presentation = getattr(application, "presentation", None)
            if active_model is None or getattr(presentation, "model", None) is not active_model:
                self._contextual_strip.hide()
                return
            active_nodes = getattr(active_model, "nodes", None)
            if not selected:
                self._contextual_strip.hide()
                return
            selection_manager = getattr(self.tool_manager, "selection_manager", None)
            if selection_manager is None:
                self._contextual_strip.hide()
                return
            accepted_ids_by_node = []
            requested_ids = []
            for node, _symbol in selected:
                if active_nodes is not None and node.node_id not in active_nodes:
                    self._contextual_strip.hide()
                    return
                accepted_ids = (
                    str(node.node_id),
                    str(node.equipment_id),
                    f"presentation:{node.node_id}",
                )
                accepted_ids_by_node.append(accepted_ids)
                requested_ids.extend(accepted_ids)
            candidates = selection_manager.get_items_for_ids(
                requested_ids, scene=self._scene
            )
            candidates_by_id = {
                str(getattr(candidate, "object_id", "")): candidate
                for candidate in candidates
                if getattr(candidate, "symbol_instance", None) is not None
            }
            scene_bounds_list = []
            for accepted_ids in accepted_ids_by_node:
                item = next(
                    (candidates_by_id.get(object_id) for object_id in accepted_ids
                     if candidates_by_id.get(object_id) is not None),
                    None,
                )
                if item is None:
                    self._contextual_strip.hide()
                    return
                scene_bounds_list.append(item.mapRectToScene(item.boundingRect()))
            scene_bounds = scene_bounds_list[0]
            for bounds in scene_bounds_list[1:]:
                scene_bounds = scene_bounds.united(bounds)
        else:
            node, item = self._selected_presentation_node()
            if node is None or item is None:
                self._contextual_strip.hide()
                return
            document_model = getattr(document, "model", None)
            nodes = getattr(document_model, "nodes", None)
            if nodes is not None and node.node_id not in nodes:
                self._contextual_strip.hide()
                return
            annotation_blocks = tuple(
                block for block in getattr(document, "annotation_blocks", ())
                if block.node_id == node.node_id
            )
            self._annotation_quadrant_button.setEnabled(bool(annotation_blocks))
            self._annotation_quadrant_button.setText("Label ↻")
            scene_bounds = item.mapRectToScene(item.boundingRect())

        # Keep the overlay attached only while the selected content is actually
        # visible. Clamping off-screen content to a viewport edge is misleading.
        viewport_bounds = self.mapFromScene(scene_bounds).boundingRect()
        viewport_rect = self.viewport().rect()
        if not viewport_bounds.intersects(viewport_rect):
            self._contextual_strip.hide()
            return
        anchor_x = viewport_bounds.right()
        anchor_y = viewport_bounds.top()
        self._contextual_strip.adjustSize()
        width = self._contextual_strip.sizeHint().width()
        height = self._contextual_strip.sizeHint().height()
        x = min(max(4, anchor_x + 8), max(4, viewport_rect.width() - width - 4))
        y = min(max(4, anchor_y - height - 8), max(4, viewport_rect.height() - height - 4))
        self._contextual_strip.move(x, y)
        self._contextual_strip.show()
        self._contextual_strip.raise_()

    def _selected_draft_wire_item(self) -> tuple[Any, str] | None:
        """Resolve one selected, editable DraftNetwork Simple Wire for contextual actions."""
        if self.tool_manager is None:
            return None
        try:
            select_tool = self.tool_manager.get_tool("select")
        except (KeyError, RuntimeError, TypeError):
            return None
        hit = getattr(select_tool, "_selected_draft_wire_hit", None)
        if hit is None or getattr(hit, "kind", None) != CanvasHitKind.SIMPLE_WIRE_SEGMENT:
            return None
        draft_connection_id = getattr(hit, "draft_connection_id", None)
        if not draft_connection_id:
            return None
        selection_manager = getattr(self.tool_manager, "selection_manager", None)
        if selection_manager is None:
            return None
        selected_connections = tuple(
            selection_manager.get_selected_ids(
                domain=getattr(selection_manager, "CONNECTION", "connection")
            )
        )
        if selected_connections != (draft_connection_id,):
            return None
        locked = getattr(select_tool, "_locked_layer_for_hit", lambda _hit: None)(hit)
        if locked is not None:
            return None
        resolver = getattr(select_tool, "_connection_item_for_hit", None)
        if not callable(resolver):
            return None
        item = resolver(hit)
        return (item, draft_connection_id) if item is not None else None

    def _start_branch_replacement(self) -> None:
        """Collect canonical Line/Cable parameters, then activate the draft-only interaction."""
        from core.application.creation_schema import creation_definition_for

        branch_selection = self._selected_draft_wire_item()
        if branch_selection is None:
            self.controller.show_status_message(
                "Select exactly one editable DraftNetwork Simple Wire before replacing it."
            )
            return
        _branch_item, selected_connection_id = branch_selection

        kind_dialog = QDialog(self)
        kind_dialog.setWindowTitle("Replace Simple Wire")
        kind_dialog.setModal(True)
        kind_dialog.setAccessibleName("Replace Simple Wire")
        kind_dialog.setAccessibleDescription("Choose whether the selected DraftNetwork Simple Wire will be replaced by a Line or Cable.")
        kind_form = QFormLayout(kind_dialog)
        kind_combo = QComboBox(kind_dialog)
        kind_combo.setAccessibleName("Replacement equipment type")
        kind_combo.setAccessibleDescription("Choose Line or Cable for the selected draft wire replacement.")
        kind_combo.setFocusPolicy(Qt.StrongFocus)
        kind_combo.addItem("Line", "line")
        kind_combo.addItem("Cable", "cable")
        kind_form.addRow("Replacement equipment", kind_combo)
        kind_buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            parent=kind_dialog,
        )
        kind_buttons.accepted.connect(kind_dialog.accept)
        kind_buttons.rejected.connect(kind_dialog.reject)
        kind_buttons.setAccessibleName("Replacement equipment dialog actions")
        kind_buttons.setAccessibleDescription("Accept the selected replacement equipment type or cancel the replacement.")
        kind_buttons.setFocusPolicy(Qt.StrongFocus)
        kind_form.addRow(kind_buttons)
        kind_ok = kind_buttons.button(QDialogButtonBox.StandardButton.Ok)
        kind_cancel = kind_buttons.button(QDialogButtonBox.StandardButton.Cancel)
        kind_ok.setAccessibleName("Continue to replacement engineering parameters")
        kind_ok.setAccessibleDescription("Confirm the selected Line or Cable replacement type and continue to its engineering parameters.")
        kind_cancel.setAccessibleName("Cancel Simple Wire replacement")
        kind_cancel.setAccessibleDescription("Close without replacing the selected DraftNetwork Simple Wire.")
        kind_ok.setFocusPolicy(Qt.StrongFocus)
        kind_cancel.setFocusPolicy(Qt.StrongFocus)
        QWidget.setTabOrder(kind_combo, kind_ok)
        QWidget.setTabOrder(kind_ok, kind_cancel)
        if kind_dialog.exec() != QDialog.DialogCode.Accepted:
            return
        equipment_type = str(kind_combo.currentData())
        definition = creation_definition_for(equipment_type)

        parameter_dialog = QDialog(self)
        parameter_dialog.setWindowTitle(f"{equipment_type.title()} Engineering Parameters")
        parameter_dialog.setModal(True)
        parameter_dialog.setAccessibleName(f"{equipment_type.title()} engineering parameters")
        parameter_dialog.setAccessibleDescription(f"Configure the canonical creation parameters for the replacement {equipment_type} before the draft interaction begins.")
        parameter_form = QFormLayout(parameter_dialog)
        editors: dict[str, tuple[Any, str]] = {}
        for parameter in definition.parameter_definitions:
            datatype = parameter.datatype.lower()
            label = parameter.display_name
            if parameter.unit:
                label = f"{label} ({parameter.unit})"
            if datatype in {"bool", "boolean"}:
                editor = QCheckBox(parameter_dialog)
                editor.setChecked(bool(parameter.default_value) if parameter.default_value is not None else False)
                editor_kind = "bool"
            elif datatype == "enum":
                editor = QComboBox(parameter_dialog)
                for choice in parameter.choices:
                    editor.addItem(str(choice), choice)
                if parameter.default_value is not None:
                    index = editor.findData(parameter.default_value)
                    if index >= 0:
                        editor.setCurrentIndex(index)
                editor_kind = "enum"
            else:
                editor = QLineEdit(parameter_dialog)
                editor.setPlaceholderText("Required" if parameter.required_before_create else "Optional")
                if parameter.default_value is not None:
                    editor.setText(str(parameter.default_value))
                editor_kind = datatype
            editor.setAccessibleName(str(parameter.display_name or parameter.parameter_id))
            editor.setAccessibleDescription(f"{parameter.parameter_id}; data type {datatype}; units {parameter.unit or 'unspecified'}; {'required' if parameter.required_before_create else 'optional'}.")
            editor.setFocusPolicy(Qt.StrongFocus)
            parameter_form.addRow(label, editor)
            editors[parameter.parameter_id] = (editor, editor_kind)

        parameter_buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            parent=parameter_dialog,
        )
        parameter_buttons.accepted.connect(parameter_dialog.accept)
        parameter_buttons.rejected.connect(parameter_dialog.reject)
        parameter_buttons.setAccessibleName("Engineering parameter dialog actions")
        parameter_buttons.setAccessibleDescription("Accept the replacement engineering parameters or cancel without changing the selected draft wire.")
        parameter_buttons.setFocusPolicy(Qt.StrongFocus)
        parameter_form.addRow(parameter_buttons)
        parameter_ok = parameter_buttons.button(QDialogButtonBox.StandardButton.Ok)
        parameter_cancel = parameter_buttons.button(QDialogButtonBox.StandardButton.Cancel)
        parameter_ok.setAccessibleName("Accept replacement engineering parameters")
        parameter_ok.setAccessibleDescription("Accept the configured Line or Cable creation parameters and continue the draft replacement interaction.")
        parameter_cancel.setAccessibleName("Cancel replacement engineering parameters")
        parameter_cancel.setAccessibleDescription("Close without changing the selected DraftNetwork Simple Wire.")
        parameter_ok.setFocusPolicy(Qt.StrongFocus)
        parameter_cancel.setFocusPolicy(Qt.StrongFocus)
        parameter_focus_controls = [editor for editor, _kind in editors.values()]
        parameter_focus_controls.extend((parameter_ok, parameter_cancel))
        for previous, current in zip(parameter_focus_controls, parameter_focus_controls[1:]):
            QWidget.setTabOrder(previous, current)
        if parameter_dialog.exec() != QDialog.DialogCode.Accepted:
            return

        values: dict[str, Any] = {}
        try:
            for parameter_id, (editor, editor_kind) in editors.items():
                if editor_kind == "bool":
                    value = bool(editor.isChecked())
                elif editor_kind == "enum":
                    value = editor.currentData()
                else:
                    raw = str(editor.text()).strip()
                    if not raw:
                        value = None
                    elif editor_kind in {"int", "integer"}:
                        value = int(raw)
                    elif editor_kind in {"float", "number"}:
                        value = float(raw)
                    else:
                        value = raw
                if value is not None:
                    values[parameter_id] = value
            errors = definition.validate_values(values)
            if errors:
                self.controller.show_status_message(
                    "Branch replacement parameters are invalid: " + "; ".join(errors)
                )
                return
            branch_tool = self.tool_manager.get_tool("branch-replacement")
            branch_tool.begin(
                equipment_type,
                connection_id=selected_connection_id,
                creation_parameters=values,
            )
            self.tool_manager.activate("branch-replacement")
        except (KeyError, TypeError, ValueError, RuntimeError, OverflowError) as exc:
            self.controller.show_status_message(f"Branch replacement could not start: {exc}")
            return
        self.controller.show_status_message(
            f"{equipment_type.title()} branch replacement is armed for the selected wire. Click and release on that wire to continue."
        )

    def _apply_contextual_group_action(
        self,
        *,
        rotation_degrees: float = 0.0,
        mirror_x: bool = False,
        mirror_y: bool = False,
    ) -> bool:
        """Route contextual group operations through the canonical SelectTool."""
        select_tool = (
            self.tool_manager.get_tool("select")
            if self.tool_manager is not None
            and callable(getattr(self.tool_manager, "get_tool", None))
            else None
        )
        apply_transform = getattr(select_tool, "apply_group_transform", None)
        if not callable(apply_transform):
            self.controller.show_status_message(
                "Group transformation is unavailable in the active SLD workspace."
            )
            return False
        committed = bool(apply_transform(
            rotation_degrees=rotation_degrees,
            mirror_x=mirror_x,
            mirror_y=mirror_y,
        ))
        self._refresh_contextual_tool_strip()
        return committed

    def _cycle_contextual_annotation_quadrant(self) -> None:
        """Persist annotation placement through the existing Application command path."""
        if self.sld_controller is None:
            return
        node, _item = self._selected_presentation_node()
        document = getattr(self.sld_controller, "active_document", None)
        if node is None or document is None:
            return
        blocks = tuple(getattr(document, "annotation_blocks", ()))
        selected_blocks = tuple(block for block in blocks if block.node_id == node.node_id)
        if not selected_blocks:
            return
        quadrants = ("top_right", "top_left", "bottom_right", "bottom_left")
        updated = []
        for block in blocks:
            payload = block.to_dict()
            if block.node_id == node.node_id:
                current = block.quadrant
                payload["quadrant"] = (
                    quadrants[(quadrants.index(current) + 1) % len(quadrants)]
                    if current in quadrants else "top_right"
                )
            updated.append(payload)
        try:
            self.sld_controller.set_annotation_blocks(updated)
        except (KeyError, RuntimeError, TypeError, ValueError) as exc:
            self.controller.show_status_message(f"Annotation placement update rejected: {exc}")
            return
        self._refresh_contextual_tool_strip()

    def _apply_contextual_symbol_action(self, operation: str) -> bool:
        """Persist a single-symbol presentation change through SLDController."""
        from ui.equipment.symbol.symbol_base import SymbolBase

        if self.sld_controller is None:
            self.controller.show_status_message("Contextual SLD editing is not bound to the active document.")
            return False
        if self._selected_draft_equipment() is not None:
            if operation in {"rotate_ccw", "rotate_cw"}:
                return self._rotate_selected_draft_equipment(operation)
            self.controller.show_status_message(
                "Draft equipment currently supports rotation only; mirror editing is not enabled."
            )
            return False
        node, item = self._selected_presentation_node()
        if node is None or item is None:
            return False
        source = node.presentation or item.symbol_instance
        presentation = SymbolBase.from_dict(source.to_dict())
        if operation == "rotate_ccw":
            presentation.rotation = (presentation.rotation - 90.0) % 360.0
        elif operation == "rotate_cw":
            presentation.rotation = (presentation.rotation + 90.0) % 360.0
        elif operation == "flip_h":
            # Reflect across the canvas vertical axis, not the symbol's
            # already-rotated local axis. The item applies local reflection
            # before rotation, so negate the angle to compose the world-space
            # reflection correctly.
            presentation.rotation = (-float(presentation.rotation)) % 360.0
            presentation.set_property("mirror_x", not bool(presentation.get_property("mirror_x", False)))
        elif operation == "flip_v":
            presentation.rotation = (-float(presentation.rotation)) % 360.0
            presentation.set_property("mirror_y", not bool(presentation.get_property("mirror_y", False)))
        else:
            raise ValueError(f"Unsupported contextual symbol action: {operation}")
        try:
            self.sld_controller.set_node_presentation(
                str(node.node_id),
                presentation,
            )
        except (KeyError, RuntimeError, TypeError, ValueError) as exc:
            self.controller.show_status_message(
                f"SLD symbol presentation update rejected: {exc}"
            )
            return False
        self._refresh_contextual_tool_strip()
        return True

    def _palette_type_from_event(self, event: Any) -> str | None:
        mime = event.mimeData()
        if mime is None or not mime.hasFormat(self.PALETTE_EQUIPMENT_MIME):
            return None
        try:
            value = bytes(mime.data(self.PALETTE_EQUIPMENT_MIME)).decode("utf-8").strip()
        except (TypeError, UnicodeDecodeError):
            return None
        return value or None

    def _begin_palette_drag(self, equipment_type: str) -> bool:
        if self.interaction_manager is None:
            return False
        registry = getattr(self.tool_manager, "equipment_registry", None)
        creation_context = getattr(self.tool_manager, "creation_context", None)
        if registry is None or creation_context is None or creation_context.active:
            return False
        try:
            definition = registry.require(equipment_type)
            previous_tool_id = self.tool_manager.active_tool_id
            self.tool_manager.activate(definition.tool_id, cancel_active_creation=False)
        except (KeyError, TypeError, ValueError, RuntimeError):
            return False
        self._palette_drag_equipment_type = definition.equipment_type
        self._palette_drag_previous_tool_id = previous_tool_id
        self._palette_drag_insertion_started = False
        self._palette_drag_preview_started = False
        return True

    def _map_viewport_to_scene_precise(self, position: Any) -> QPointF:
        """Map viewport coordinates through the inverse transform without rounding."""
        viewport_point = QPointF(float(position.x()), float(position.y()))
        inverse, invertible = self.viewportTransform().inverted()
        if invertible:
            return QPointF(inverse.map(viewport_point))
        # A singular view transform cannot be inverted; retain Qt's mapping fallback.
        return QPointF(self.mapToScene(viewport_point.toPoint()))

    def _palette_event_without_hit(self, event: Any) -> CanvasMouseEvent:
        position = event.position()
        viewport_point = QPointF(float(position.x()), float(position.y()))
        scene_point = self._map_viewport_to_scene_precise(viewport_point)
        modifiers = int(event.modifiers())
        return CanvasMouseEvent(
            position=viewport_point,
            scene_position=QPointF(scene_point),
            presentation_hit=CanvasHitTarget.none(),
            button=int(Qt.MouseButton.LeftButton.value),
            buttons=int(Qt.MouseButton.LeftButton.value),
            modifiers=modifiers,
            insertion_intent=False,
        )

    def _adapt_palette_event(self, event: Any) -> CanvasMouseEvent | None:
        adapter = getattr(self.interaction_manager, "input_adapter", None)
        if adapter is None:
            return None
        try:
            semantic = adapter.adapt(event)
            # The insertion corridor is specified in viewport pixels, not
            # scene units, so its physical hit width remains stable at every zoom.
            viewport = semantic.position
            x, y = float(viewport.x()), float(viewport.y())
            center = semantic.scene_position
            left = self._map_viewport_to_scene_precise(QPointF(x - 15.0, y))
            right = self._map_viewport_to_scene_precise(QPointF(x + 15.0, y))
            up = self._map_viewport_to_scene_precise(QPointF(x, y - 15.0))
            down = self._map_viewport_to_scene_precise(QPointF(x, y + 15.0))
            tolerance = max(
                math.hypot(float(left.x()) - float(center.x()), float(left.y()) - float(center.y())),
                math.hypot(float(right.x()) - float(center.x()), float(right.y()) - float(center.y())),
                math.hypot(float(up.x()) - float(center.x()), float(up.y()) - float(center.y())),
                math.hypot(float(down.x()) - float(center.x()), float(down.y()) - float(center.y())),
            )
            return CanvasMouseEvent(
                position=semantic.position,
                scene_position=semantic.scene_position,
                object_id=semantic.object_id,
                presentation_hit=semantic.presentation_hit,
                button=semantic.button,
                buttons=semantic.buttons,
                modifiers=semantic.modifiers,
                event_type=semantic.event_type,
                timestamp=semantic.timestamp,
                insertion_intent=semantic.insertion_intent,
                insertion_tolerance_scene=tolerance,
            )
        except (AttributeError, TypeError, ValueError, RuntimeError):
            return None

    def _request_pt_cvt_primary_configuration(self) -> dict[str, str] | None:
        """Collect explicit PT/CVT primary arrangement and conductor roles."""
        dialog = QDialog(self)
        dialog.setWindowTitle("PT/CVT Primary Connection")
        dialog.setModal(True)
        dialog.setAccessibleName("PT/CVT primary connection configuration")
        dialog.setAccessibleDescription("Specify the PT or CVT primary conductor arrangement and exact conductor roles before insertion.")
        form = QFormLayout(dialog)
        instruction = QLabel("Select the measured primary conductors. Phase-to-earth insertion is not yet available.", dialog)
        instruction.setAccessibleName("PT/CVT primary connection instructions")
        instruction.setAccessibleDescription(
            "Phase-to-phase and phase-to-neutral primary arrangements are supported by this insertion workflow; "
            "phase-to-earth insertion is not available here."
        )
        form.addRow(instruction)
        arrangement = QComboBox(dialog)
        arrangement.setAccessibleName("Primary connection arrangement")
        arrangement.setAccessibleDescription("Select phase-to-phase or phase-to-neutral primary connection.")
        arrangement.setFocusPolicy(Qt.StrongFocus)
        arrangement.addItem("Phase-to-phase", "PHASE_TO_PHASE")
        arrangement.addItem("Phase-to-neutral", "PHASE_TO_NEUTRAL")
        role_a = QComboBox(dialog)
        role_a.setAccessibleName("Primary conductor A role")
        role_a.setAccessibleDescription("Select the exact phase conductor for primary conductor A.")
        role_a.setFocusPolicy(Qt.StrongFocus)
        role_b = QComboBox(dialog)
        role_b.setAccessibleName("Primary conductor B role")
        role_b.setAccessibleDescription("Select the exact phase or neutral conductor for primary conductor B.")
        role_b.setFocusPolicy(Qt.StrongFocus)
        form.addRow("Primary conductor A", role_a)
        form.addRow("Primary conductor B", role_b)
        form.insertRow(0, "Primary arrangement", arrangement)
        def refresh_roles(*_args: Any) -> None:
            selected_a = role_a.currentData()
            role_a.blockSignals(True)
            role_a.clear()
            for role in ("A", "B", "C"):
                role_a.addItem(role, role)
            if selected_a in {"A", "B", "C"}:
                role_a.setCurrentIndex(("A", "B", "C").index(selected_a))
            role_a.blockSignals(False)
            role_b.clear()
            if arrangement.currentData() == "PHASE_TO_NEUTRAL":
                role_b.addItem("N — Neutral", "N")
            else:
                for role in ("A", "B", "C"):
                    if role != role_a.currentData():
                        role_b.addItem(role, role)
        arrangement.currentIndexChanged.connect(refresh_roles)
        role_a.currentIndexChanged.connect(refresh_roles)
        refresh_roles()
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, parent=dialog)
        buttons.setAccessibleName("PT/CVT primary connection dialog actions")
        buttons.setAccessibleDescription("Accept the explicit primary conductor arrangement or cancel the insertion configuration.")
        buttons.setFocusPolicy(Qt.StrongFocus)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        primary_ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        primary_cancel = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        primary_ok.setAccessibleName("Accept PT/CVT primary conductor configuration")
        primary_ok.setAccessibleDescription("Confirm the selected primary arrangement and exact conductor roles.")
        primary_cancel.setAccessibleName("Cancel PT/CVT primary connection configuration")
        primary_cancel.setAccessibleDescription("Close without starting PT/CVT insertion.")
        primary_ok.setFocusPolicy(Qt.StrongFocus)
        primary_cancel.setFocusPolicy(Qt.StrongFocus)
        for previous, current in zip(
            (arrangement, role_a, role_b, primary_ok),
            (role_a, role_b, primary_ok, primary_cancel),
        ):
            QWidget.setTabOrder(previous, current)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        return {
            "primary_connection_arrangement": str(arrangement.currentData()),
            "primary_conductor_role_a": str(role_a.currentData()),
            "primary_conductor_role_b": str(role_b.currentData()),
        }

    def _begin_palette_insertion(self, event: Any) -> bool:
        semantic = self._adapt_palette_event(event)
        if semantic is None:
            return False
        hit = semantic.hit_target
        # Resolve against the full 15-pixel viewport corridor. The semantic
        # point hit may be empty when the pointer is close to, but not directly
        # on, the routed wire.
        creation_context = self.tool_manager.creation_context
        if not creation_context.active:
            return False
        draft = creation_context.require_draft()
        contract = INSERTION_CONTRACTS.get(self._palette_drag_equipment_type)
        shunt_primary = contract is not None and contract.insertion_mode == "SHUNT_PRIMARY"
        insertion_tool = self.tool_manager.get_tool("electrical-insertion")
        parameters = dict(draft.snapshot_values())
        orientation = float(draft.orientation)
        try:
            insertion_tool.begin(
                self._palette_drag_equipment_type,
                creation_parameters=parameters,
                orientation=orientation,
            )
            candidate = insertion_tool.insertion_target(semantic)
            if candidate is None:
                return False
            hit_connection_id = getattr(hit, "core_connection_id", None)
            if (
                not shunt_primary
                and getattr(getattr(hit, "kind", None), "value", None) == "simple_wire_segment"
                and hit_connection_id
                and str(candidate.get("connection_id", "")) != str(hit_connection_id)
            ):
                return False
            primary_configuration: dict[str, str] = {}
            if shunt_primary:
                selected = self._request_pt_cvt_primary_configuration()
                if selected is None:
                    return False
                primary_configuration = selected
            return bool(
                self.tool_manager.begin_equipment_insertion(
                    self._palette_drag_equipment_type,
                    creation_parameters=parameters,
                    orientation=orientation,
                    equipment_id=None,
                    initial_event=semantic,
                    **primary_configuration,
                )
            )
        except (KeyError, TypeError, ValueError, RuntimeError):
            return False

    def _retain_failed_palette_insertion(self, message: str | None = None) -> None:
        """End Qt's one-shot palette drag but retain the active insertion interaction."""
        self._finish_palette_drag(restore_previous_tool=False)
        if message:
            callback = getattr(self.controller, "show_status_message", None)
            if callable(callback):
                callback(message)

    def _finish_palette_drag(self, *, restore_previous_tool: bool) -> None:
        previous_tool_id = self._palette_drag_previous_tool_id
        try:
            if restore_previous_tool:
                self.tool_manager.cancel()
                if self.tool_manager.active_tool_id != previous_tool_id:
                    self.tool_manager.activate(previous_tool_id)
        finally:
            self._palette_drag_equipment_type = None
            self._palette_drag_previous_tool_id = None
            self._palette_drag_insertion_started = False
            self._palette_drag_insertion_ambiguous = False
            self._palette_drag_preview_started = False

    def dragEnterEvent(self, event: Any) -> None:
        equipment_type = self._palette_type_from_event(event)
        if equipment_type is None:
            event.ignore()
            return
        if self._palette_drag_equipment_type is None and not self._begin_palette_drag(equipment_type):
            event.ignore()
            return
        if self._palette_drag_equipment_type != equipment_type:
            event.ignore()
            return
        event.acceptProposedAction()

    def dragMoveEvent(self, event: Any) -> None:
        if self._palette_drag_equipment_type is None or self.interaction_manager is None:
            event.ignore()
            return
        shift_mask = int(Qt.KeyboardModifier.ShiftModifier.value)
        insertion_requested = bool(int(event.modifiers()) & shift_mask)
        if not self._palette_drag_preview_started:
            preview_event = self._palette_event_without_hit(event)
            self.interaction_manager.mouse_move(preview_event)
            self._palette_drag_preview_started = True
        if not self._palette_drag_insertion_started:
            insertion_started = self._begin_palette_insertion(event)
            insertion_tool = self.tool_manager.get_tool("electrical-insertion")
            self._palette_drag_insertion_ambiguous = bool(
                not insertion_started
                and getattr(insertion_tool, "last_resolution_ambiguous", False)
            )
            if insertion_started:
                self._palette_drag_insertion_started = True
            elif self._palette_drag_insertion_ambiguous:
                self.controller.show_status_message(
                    "Insertion target is ambiguous. Move away from the crossing or cancel the drop."
                )
                event.acceptProposedAction()
                return
            elif insertion_requested:
                # Explicit Shift insertion remains fail-closed when no
                # eligible wire target can be resolved.
                self.interaction_manager.mouse_move(
                    self._palette_event_without_hit(event)
                )
                event.acceptProposedAction()
                return
        elif self._palette_drag_insertion_started:
            semantic = self._adapt_palette_event(event)
            self.interaction_manager.mouse_move(semantic if semantic is not None else event)
        elif not insertion_requested:
            self.interaction_manager.mouse_move(self._palette_event_without_hit(event))
        event.acceptProposedAction()

    def dropEvent(self, event: Any) -> None:
        if self._palette_drag_equipment_type is None or self.interaction_manager is None:
            event.ignore()
            return
        shift_mask = int(Qt.KeyboardModifier.ShiftModifier.value)
        insertion_requested = bool(int(event.modifiers()) & shift_mask) or self._palette_drag_insertion_started
        if not self._palette_drag_preview_started:
            self.interaction_manager.mouse_move(self._palette_event_without_hit(event))
            self._palette_drag_preview_started = True
        if not insertion_requested:
            insertion_requested = self._begin_palette_insertion(event)
            self._palette_drag_insertion_started = insertion_requested
            insertion_tool = self.tool_manager.get_tool("electrical-insertion")
            self._palette_drag_insertion_ambiguous = bool(
                not insertion_requested
                and getattr(insertion_tool, "last_resolution_ambiguous", False)
            )
        if self._palette_drag_insertion_ambiguous:
            self.controller.show_status_message(
                "Insertion target is ambiguous. Drop cancelled; move away from the crossing."
            )
            self._finish_palette_drag(restore_previous_tool=True)
            event.ignore()
            return
        if insertion_requested:
            if not self._palette_drag_insertion_started:
                if not self._begin_palette_insertion(event):
                    self._finish_palette_drag(restore_previous_tool=True)
                    event.ignore()
                    return
                self._palette_drag_insertion_started = True
            semantic = self._adapt_palette_event(event)
            if semantic is None or not self._palette_drag_insertion_started:
                if self._palette_drag_insertion_started:
                    self._retain_failed_palette_insertion(
                        "Insertion target could not be resolved. The insertion preview is retained; move to another wire segment to retry or press Esc to cancel."
                    )
                else:
                    self._finish_palette_drag(restore_previous_tool=True)
                event.ignore()
                return
            hit = semantic.hit_target
            try:
                insertion_tool = self.tool_manager.get_tool("electrical-insertion")
                candidate = insertion_tool.insertion_target(semantic)
            except (KeyError, TypeError, ValueError, RuntimeError):
                candidate = None
            hit_connection_id = getattr(hit, "core_connection_id", None)
            if candidate is None or (
                getattr(getattr(hit, "kind", None), "value", None) == "simple_wire_segment"
                and hit_connection_id
                and str(candidate.get("connection_id", "")) != str(hit_connection_id)
            ):
                self._retain_failed_palette_insertion(
                    "The release target is no longer the wire selected for insertion. Preview retained; move to an eligible segment and retry or press Esc to cancel."
                )
                event.ignore()
                return
            handled = self.interaction_manager.mouse_release(semantic)
        else:
            if self._palette_drag_insertion_started:
                self._finish_palette_drag(restore_previous_tool=True)
                event.ignore()
                return
            semantic = self._palette_event_without_hit(event)
            pressed = self.interaction_manager.mouse_press(semantic)
            handled = self.interaction_manager.mouse_release(semantic) if pressed else False
        if handled:
            self._finish_palette_drag(restore_previous_tool=False)
            event.acceptProposedAction()
        elif self._palette_drag_insertion_started:
            # Qt's palette drag is one-shot, but the ElectricalInsertionTool
            # interaction must remain active after a rolled-back command so
            # the engineer can move the preview and retry without re-dragging.
            self._retain_failed_palette_insertion()
            event.ignore()
        else:
            self._finish_palette_drag(restore_previous_tool=True)
            event.ignore()

    def dragLeaveEvent(self, event: Any) -> None:
        if self._palette_drag_equipment_type is not None:
            self._finish_palette_drag(restore_previous_tool=True)
        super().dragLeaveEvent(event)

    @staticmethod
    def _event_flag_value(event: Any, name: str) -> int:
        value = getattr(event, name, None)
        value = value() if callable(value) else value
        raw = getattr(value, "value", value)
        try:
            return int(raw)
        except (TypeError, ValueError):
            return 0

    @staticmethod
    def _event_viewport_position(event: Any) -> QPointF:
        position = getattr(event, "position", None)
        if callable(position):
            value = position()
            return QPointF(float(value.x()), float(value.y()))
        point = event.pos()
        return QPointF(float(point.x()), float(point.y()))

    def mousePressEvent(self, event: Any) -> None:
        # Restore canvas focus even when InteractionManager consumes the press.
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        navigation = self.navigation_controller
        button = self._event_flag_value(event, "button")
        middle_button = int(Qt.MouseButton.MiddleButton.value)
        left_button = int(Qt.MouseButton.LeftButton.value)
        if navigation is not None and (
            button == middle_button
            or (self._space_pan_active and button == left_button)
        ):
            navigation.start_pan(self._event_viewport_position(event))
            self._navigation_pan_button = button
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        if self.interaction_manager is not None:
            semantic_event = event
            adapter = getattr(self.interaction_manager, "input_adapter", None)
            if adapter is not None and button == left_button:
                semantic_event = adapter.adapt(event)
                hit = semantic_event.presentation_hit
                if hit.kind is CanvasHitKind.AMBIGUOUS_TERMINALS:
                    menu = QMenu(self)
                    menu.setTitle("Overlapping electrical terminals — choose endpoint")
                    menu.setAccessibleName("Ambiguous electrical terminal chooser")
                    menu.setToolTipsVisible(True)
                    menu.addSection("Overlapping electrical terminals — choose endpoint")
                    action_candidates = []
                    for candidate_index, candidate in enumerate(hit.terminal_candidates):
                        label = (
                            f"{candidate.equipment_id} — {candidate.terminal_role}"
                            f" [{candidate.terminal_id}]"
                        )
                        action = menu.addAction(label)
                        action.setToolTip(
                            "Select this canonical equipment terminal as the pointer target."
                        )
                        action.setData(candidate_index)
                        action_candidates.append(candidate)
                    viewport_position = (
                        event.position()
                        if callable(getattr(event, "position", None))
                        else QPointF(float(event.pos().x()), float(event.pos().y()))
                    )
                    selected_action = menu.exec(
                        self.viewport().mapToGlobal(viewport_position.toPoint())
                    )
                    selected_index = selected_action.data() if selected_action is not None else None
                    selected_candidate = (
                        action_candidates[selected_index]
                        if isinstance(selected_index, int)
                        and not isinstance(selected_index, bool)
                        and 0 <= selected_index < len(action_candidates)
                        else None
                    )
                    if selected_candidate is None:
                        event.accept()
                        return
                    semantic_event = replace(
                        semantic_event,
                        object_id=selected_candidate.object_id,
                        presentation_hit=selected_candidate,
                    )
            if self.interaction_manager.mouse_press(semantic_event):
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: Any) -> None:
        navigation = self.navigation_controller
        if navigation is not None and navigation.is_panning:
            self._update_terminal_ambiguity_tooltip(CanvasHitTarget.none())
            navigation.update_pan(self._event_viewport_position(event))
            event.accept()
            self._refresh_contextual_tool_strip()
            return
        # mapToScene(QPoint) rounds/truncates QPointF mouse positions to
        # integer viewport coordinates. Invert the current viewport transform
        # instead so cursor feedback remains aligned during pan and placement.
        viewport_position = (
            event.position()
            if callable(getattr(event, "position", None))
            else QPointF(float(event.pos().x()), float(event.pos().y()))
        )
        inverse, invertible = self.viewportTransform().inverted()
        if invertible:
            point = inverse.map(
                QPointF(float(viewport_position.x()), float(viewport_position.y()))
            )
        else:
            integer_position = (
                viewport_position.toPoint()
                if callable(getattr(viewport_position, "toPoint", None))
                else event.pos()
            )
            point = self.mapToScene(integer_position)
        self._last_cursor_scene_position = (float(point.x()), float(point.y()))
        self.cursor_scene_position.emit(self._last_cursor_scene_position)
        semantic_event = event
        if self.interaction_manager is not None:
            adapter = getattr(self.interaction_manager, "input_adapter", None)
            if adapter is not None:
                semantic_event = adapter.adapt(event)
                self._update_terminal_ambiguity_tooltip(
                    semantic_event.presentation_hit
                )
            else:
                self._update_terminal_ambiguity_tooltip(CanvasHitTarget.none())
            if self.interaction_manager.mouse_move(semantic_event):
                self._refresh_contextual_tool_strip()
                return
        else:
            self._update_terminal_ambiguity_tooltip(CanvasHitTarget.none())
        super().mouseMoveEvent(event)
        self._refresh_contextual_tool_strip()

    def _update_terminal_ambiguity_tooltip(self, hit: CanvasHitTarget) -> None:
        """Expose overlapping canonical terminal choices during pointer hover."""
        candidates = (
            hit.terminal_candidates
            if hit.kind is CanvasHitKind.AMBIGUOUS_TERMINALS
            else ()
        )
        if candidates:
            labels = [
                f"{candidate.equipment_id} — {candidate.terminal_role}"
                for candidate in candidates
            ]
            tooltip = (
                "Overlapping electrical terminals; click to choose an endpoint:\n"
                + "\n".join(labels)
            )
        else:
            tooltip = ""

        if tooltip == self._terminal_ambiguity_tooltip:
            return
        self._terminal_ambiguity_tooltip = tooltip
        # The viewport owns pointer delivery; its standard Qt tooltip is
        # non-modal and does not intercept the subsequent click/menu action.
        self.viewport().setToolTip(tooltip)

    def mouseReleaseEvent(self, event: Any) -> None:
        navigation = self.navigation_controller
        button = self._event_flag_value(event, "button")
        if (
            navigation is not None
            and navigation.is_panning
            and button == self._navigation_pan_button
        ):
            navigation.end_pan()
            self._navigation_pan_button = None
            self.unsetCursor()
            event.accept()
            self._refresh_contextual_tool_strip()
            return
        if self.interaction_manager is not None and self.interaction_manager.mouse_release(event):
            self._refresh_contextual_tool_strip()
            return
        super().mouseReleaseEvent(event)
        self._refresh_contextual_tool_strip()

    def mouseDoubleClickEvent(self, event: Any) -> None:
        if self.interaction_manager is not None and self.interaction_manager.mouse_double_click(event):
            return
        super().mouseDoubleClickEvent(event)

    def wheelEvent(self, event: Any) -> None:
        if self.navigation_controller is not None and self.navigation_controller.handle_wheel(event):
            self._refresh_contextual_tool_strip()
            return
        super().wheelEvent(event)
        self._refresh_contextual_tool_strip()

    def contextMenuEvent(self, event: Any) -> None:
        """Expose selection-aware canonical commands and the SLD layer manager."""
        if self.sld_controller is None:
            super().contextMenuEvent(event)
            return

        menu = QMenu(self)
        menu.setObjectName("SLDCanvasContextMenu")
        menu.setTitle("SLD Canvas")
        router = self._action_router
        if router is not None:
            # The menu is a projection of the canonical action router. Keep
            # unavailable commands visible, but let its live enabled provider
            # decide whether the current complete selection can use them.
            groups = (
                (
                    ("copy", "Copy"),
                    ("edit.cut", "Cut"),
                    ("delete", "Delete"),
                ),
                (
                    ("edit.rotate", "Rotate 90° clockwise"),
                    ("edit.rotate_ccw", "Rotate 90° counter-clockwise"),
                    ("sld.rotate_symbol_cw", "Rotate symbol clockwise"),
                    ("sld.rotate_symbol_ccw", "Rotate symbol counter-clockwise"),
                ),
                (
                    ("edit.mirror_horizontal", "Mirror horizontally"),
                    ("edit.mirror_vertical", "Mirror vertically"),
                    ("paste", "Paste"),
                ),
            )
            for group_index, group in enumerate(groups):
                if group_index:
                    menu.addSeparator()
                for action_id, label in group:
                    if action_id not in router.definitions:
                        continue
                    action = menu.addAction(label)
                    action.setObjectName(f"context.action.{action_id}")
                    action.setEnabled(bool(router.is_enabled(action_id)))
                    action.triggered.connect(
                        lambda _checked=False, selected_id=action_id, bound_router=router:
                            bound_router.dispatch(selected_id)
                    )
            menu.addSeparator()

        manage_layers = menu.addAction("Manage SLD Layers…")
        manage_layers.setObjectName("context.manage_sld_layers")
        selected = menu.exec(event.globalPos())
        if selected == manage_layers:
            self.layers_requested.emit()
        event.accept()

    def keyPressEvent(self, event: Any) -> None:
        key = event.key()
        modifiers = self._event_flag_value(event, "modifiers")
        shift = int(Qt.KeyboardModifier.ShiftModifier.value)
        no_modifiers = modifiers == 0
        navigation = self.navigation_controller

        if key == Qt.Key.Key_Space:
            self._space_pan_active = True
            event.accept()
            return
        if navigation is not None:
            zoom_in_key = (
                (key == Qt.Key.Key_Plus and modifiers in (0, shift))
                or (key == Qt.Key.Key_Equal and no_modifiers)
            )
            if zoom_in_key:
                navigation.zoom_in()
                event.accept()
                self._refresh_contextual_tool_strip()
                return
            if no_modifiers and key == Qt.Key.Key_Minus:
                navigation.zoom_out()
                event.accept()
                self._refresh_contextual_tool_strip()
                return
            if no_modifiers and key == Qt.Key.Key_0:
                navigation.fit_content()
                event.accept()
                self._refresh_contextual_tool_strip()
                return
            if no_modifiers and key == Qt.Key.Key_Home:
                navigation.reset_view()
                event.accept()
                self._refresh_contextual_tool_strip()
                return
        # A palette drag temporarily activates an equipment tool and owns
        # additional preview/restore state in this viewport. The generic
        # InteractionManager can cancel the active tool, but it cannot release
        # this viewport-owned drag session; handle Escape here before dispatch.
        if (
            key == Qt.Key.Key_Escape
            and self._palette_drag_equipment_type is not None
        ):
            self._finish_palette_drag(restore_previous_tool=True)
            event.accept()
            return
        if self.interaction_manager is not None and self.interaction_manager.key_press(event):
            return
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event: Any) -> None:
        if event.key() == Qt.Key.Key_Space:
            self._space_pan_active = False
            event.accept()
            return
        if self.interaction_manager is not None and self.interaction_manager.key_release(event):
            return
        super().keyReleaseEvent(event)

    def resizeEvent(self, event: Any) -> None:
        super().resizeEvent(event)
        self._refresh_contextual_tool_strip()
        if self.navigation_controller is not None:
            self.navigation_controller.notify_viewport_changed()

    def _apply_terminal_zoom_level(self, level: float) -> None:
        """Project navigation scale into SLD terminal-marker presentation only."""
        value = float(level)
        self._scene.setProperty("gridforge_terminal_zoom_level", value)
        for item in self._scene.items():
            setter = getattr(item, "set_terminal_zoom_level", None)
            if callable(setter):
                setter(value)
        self._scene.update()

    def dispose(self) -> None:
        if self.navigation_controller is not None and self._terminal_zoom_listener is not None:
            self.navigation_controller.remove_zoom_changed_listener(self._terminal_zoom_listener)
            self._terminal_zoom_listener = None
        for action in tuple(self._routed_shortcut_actions):
            self.removeAction(action)
            action.deleteLater()
        self._routed_shortcut_actions.clear()
        self.interaction_manager = None
        self.navigation_controller = None
        self._contextual_strip.hide()
        self.sld_controller = None
        self.controller = None
        self.tool_manager = None


__all__ = ["GraphicsView"]
