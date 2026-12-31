# ============================================================
# File: ui/canvas/sld_canvas_render_system.py
# GridForge V2 — SLD Canvas Render System
# Author: Subhendu Mishra
# ============================================================
"""Realize renderer-neutral SLD snapshots into transient graphics."""

from __future__ import annotations

from dataclasses import dataclass
import logging
import math
from time import perf_counter
from types import SimpleNamespace
from typing import Any, Callable

from ui.core.qt import QGraphicsScene, QPointF, QGraphicsItem, QGraphicsRectItem, QGraphicsTextItem, QGraphicsLineItem, QGraphicsEllipseItem, QGraphicsPathItem, QPainterPath, QPen, QBrush, QColor, Qt
from ui.connections.connection_router import ConnectionRouter, ExistingRoute
from ui.sld.sld_endpoint_resolver import SLDEndpointResolver
from ui.sld.sld_model import SLDEndpoint, SLDEndpointKind
from ui.sld.sld_equipment_identity import equipment_type_for_semantic
from ui.sld.sld_vocabulary import semantic_type

from .semantic_presentation_realization import SemanticPresentationRealization
from .sld_canvas_projection import SLDCanvasSnapshot, SLDCanvasAnnotation, CompositeSLDCanvasSnapshot
from .sld_graphics_item_factory import SLDGraphicsItemFactory
from .draft_sld_projection import DraftSLDCanvasSnapshot, DraftSLDCanvasNode, DraftSLDCanvasConnection
from .draft_presentation_factory import DraftPresentationFactory
from ui.styling.presentation_style import VisualState, visual_pen
from core.application.transient_playback import TransientPlaybackFrame


_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class RenderDiagnostic:
    """Structured presentation-realization failure visible to UI consumers."""

    node_id: str
    equipment_id: str | None
    equipment_type: str | None
    symbol_id: str | None
    requested_presentation: str | None
    category: str
    message: str
    canvas: str = "SLD"
    connection_id: str | None = None
    code: str | None = None
    realization_stage: str = "node_realization"
    target_identity: str | None = None
    target_domain: str = "node"


class _TerminalBlockAnnotationItem(QGraphicsTextItem):
    """Movable SLD-only terminal-block label with a stable layout commit identity."""

    def __init__(
        self,
        text: str,
        *,
        layout_identity: str,
        anchor_x: float,
        anchor_y: float,
        on_commit: Callable[..., None],
    ) -> None:
        super().__init__(text)
        self._layout_identity = layout_identity
        self._anchor_x = float(anchor_x)
        self._anchor_y = float(anchor_y)
        self._on_commit = on_commit
        self._position_before_drag = self.pos()
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges, True)
        self.setToolTip("Drag to reposition this terminal block and its terminal labels.")

    def begin_drag(self) -> None:
        """Capture the last persisted position before SelectTool moves the label."""
        self._position_before_drag = self.pos()

    def mousePressEvent(self, event: Any) -> None:
        self.begin_drag()
        super().mousePressEvent(event)

    def commit_drag_position(self) -> bool:
        """Persist the current graphics position as panel-relative SLD metadata."""
        position = self.pos()
        # The commit callback synchronously refreshes the canvas and may
        # replace/delete this graphics item. Capture the accepted position
        # before crossing that callback boundary; do not dereference the item
        # after a successful callback.
        previous_position = self._position_before_drag
        self._position_before_drag = position
        try:
            self._on_commit(
                self._layout_identity,
                offset_x=float(position.x()) - self._anchor_x,
                offset_y=float(position.y()) - self._anchor_y,
            )
        except Exception:
            try:
                self.setPos(previous_position)
            except RuntimeError:
                # A failing refresh may already have replaced the graphics item.
                # In that case the active scene projection owns the visible state.
                pass
            self._position_before_drag = previous_position
            _LOGGER.exception(
                "Unable to persist terminal-block SLD layout for %s",
                self._layout_identity,
            )
            return False
        return True

    def mouseReleaseEvent(self, event: Any) -> None:
        super().mouseReleaseEvent(event)
        self.commit_drag_position()



class _SignalProvenanceItem(QGraphicsTextItem):
    """Transient SLD label that navigates to one exact resolved signal consumer."""

    def __init__(
        self,
        text: str,
        detail: str,
        target: dict[str, Any],
        navigate: Callable[[dict[str, Any]], Any],
    ) -> None:
        super().__init__(str(text))
        self._target = dict(target)
        self._navigate = navigate
        self.setToolTip(
            str(detail) + "\nDouble-click to open the canonical Control or Protection endpoint."
        )
        self.setAcceptedMouseButtons(Qt.MouseButton.LeftButton)

    def mouseDoubleClickEvent(self, event: Any) -> None:
        try:
            result = self._navigate(dict(self._target))
            message = getattr(result, "message", None)
            if message:
                self.setToolTip(str(message))
        except Exception as exc:
            self.setToolTip(f"Endpoint navigation failed: {type(exc).__name__}: {exc}")
            _LOGGER.exception("SLD signal-provenance navigation failed")
        event.accept()


class SLDCanvasRenderSystem:
    """Render an SLD snapshot using explicitly composed dependencies."""

    DEFAULT_ANNOTATION_MIN_ZOOM = 0.65

    # Explicit, deterministic scene layers: wires behind equipment, labels above.
    CONNECTION_Z_VALUE = 10.0
    EQUIPMENT_Z_VALUE = 20.0
    ANNOTATION_Z_VALUE = 30.0
    LAYER_Z_STRIDE = 100.0

    @classmethod
    def _layer_z(cls, layer_order: int, technical_band: float) -> float:
        """Compose document layer order with the stable within-layer technical Z band."""
        return float(layer_order) * cls.LAYER_Z_STRIDE + float(technical_band)

    def __init__(self, scene: QGraphicsScene, item_factory: SLDGraphicsItemFactory,
                 semantic_realization: SemanticPresentationRealization, snap_system: Any = None,
                 selection_manager: Any = None,
                 annotation_min_zoom: float = DEFAULT_ANNOTATION_MIN_ZOOM) -> None:
        if scene is None:
            raise ValueError("scene must not be None")
        if not isinstance(item_factory, SLDGraphicsItemFactory):
            raise TypeError("item_factory must be an SLDGraphicsItemFactory")
        if not isinstance(semantic_realization, SemanticPresentationRealization):
            raise TypeError("semantic_realization must be a SemanticPresentationRealization")
        self._scene = scene
        self._item_factory = item_factory
        self._draft_presentation_factory = DraftPresentationFactory(
            item_factory.equipment_registry,
            item_factory.symbol_registry,
        )
        self._semantic_realization = semantic_realization
        self._snap_system = snap_system
        self._selection_manager = None
        if snap_system is not None:
            if getattr(snap_system, "get_scene", lambda: None)() is not scene:
                raise ValueError("SLDCanvasRenderSystem snap_system must target the same active SLD scene.")
            if not callable(getattr(snap_system, "register_item", None)) or not callable(getattr(snap_system, "unregister_item", None)):
                raise TypeError("snap_system must expose canonical register_item()/unregister_item() lifecycle APIs.")
        if isinstance(annotation_min_zoom, bool) or not isinstance(annotation_min_zoom, (int, float)):
            raise TypeError("annotation_min_zoom must be numeric.")
        annotation_min_zoom = float(annotation_min_zoom)
        if not math.isfinite(annotation_min_zoom) or annotation_min_zoom <= 0.0:
            raise ValueError("annotation_min_zoom must be finite and greater than zero.")
        self._annotation_min_zoom = annotation_min_zoom
        self._annotation_density = "standard"
        self._annotation_density_max_priority = 30
        self._annotation_profile = "engineering"
        self._annotation_category_visibility = {"authored": True, "study": True, "live_measurement": True, "nameplate": True, "terminal": True}
        self._annotation_legend_visible = True
        self._annotation_legend_item: QGraphicsTextItem | None = None
        self._zoom_level = 1.0
        self._annotations_zoom_visible = self._zoom_level >= self._annotation_min_zoom
        self._navigation_controller: Any = None
        self._annotation_base_visibility: dict[str, bool] = {}
        self._annotation_base_positions: dict[str, tuple[float, float]] = {}
        self._annotation_layout_context: tuple[dict[str, Any], set[str], dict[str, str], set[str]] | None = None
        self._annotation_priorities: dict[str, int] = {}
        self._items: dict[str, tuple[Any, ...]] = {}
        self._instrumentation_connection_metadata: dict[str, tuple[str, frozenset[str], frozenset[str]]] = {}
        self._connection_label_signal_ids: dict[str, tuple[str, ...]] = {}
        self._highlighted_instrumentation_ids: set[str] = set()
        self._highlighted_merge_conflict_ids: set[str] = set()
        self._instrumentation_highlight_overlays: dict[int, Any] = {}
        self._selection_outline_overlays: dict[int, Any] = {}
        self._signal_provenance_provider: Callable[[], dict[str, tuple[dict[str, Any], ...]]] | None = None
        self._provenance_navigation_callback: Callable[[dict[str, Any]], Any] | None = None
        self._provenance_items: dict[str, tuple[Any, ...]] = {}
        self._transient_playback_frame: TransientPlaybackFrame | None = None
        self._transient_playback_items: dict[str, QGraphicsTextItem] = {}
        self._render_signatures: dict[str, str] = {}
        self._unsupported_presentations: dict[str, str] = {}
        self._unsupported_connections: dict[str, str] = {}
        self._degraded_node_ids: set[str] = set()
        self._degraded_diagnostics: dict[str, RenderDiagnostic] = {}
        self._reported_diagnostics: dict[str, tuple[str, ...]] = {}
        self._render_diagnostics: tuple[RenderDiagnostic, ...] = ()
        self._diagnostic_sink: Callable[[RenderDiagnostic], None] | None = None
        self._connection_router = ConnectionRouter()
        self._endpoint_resolver = SLDEndpointResolver()
        self._route_edit_controller: Any = None
        self._terminal_block_layout_handler: Callable[..., None] | None = None
        # Track only connections established by this renderer. Qt may emit a
        # RuntimeWarning (rather than raising) when disconnecting an absent slot.
        self._route_edit_bound_items: dict[int, Any] = {}
        self._last_sync_metrics: dict[str, object] = {}
        if selection_manager is not None:
            self.bind_selection_manager(selection_manager)

    @property
    def last_sync_metrics(self) -> dict[str, object]:
        """Return a defensive copy of the latest successful scene synchronization metrics."""
        return dict(self._last_sync_metrics)

    @property
    def scene(self) -> QGraphicsScene:
        return self._scene

    @property
    def item_factory(self) -> SLDGraphicsItemFactory:
        return self._item_factory

    @property
    def semantic_realization(self) -> SemanticPresentationRealization:
        return self._semantic_realization

    @property
    def snap_system(self) -> Any:
        """Return the one presentation snap service bound to this SLD renderer."""
        return self._snap_system

    @property
    def unsupported_presentations(self) -> dict[str, str]:
        """Return authored node IDs whose presentation could not be realized."""
        return dict(self._unsupported_presentations)

    def bind_navigation_controller(self, navigation_controller: Any) -> None:
        """Observe the canonical viewport zoom to keep annotation density readable."""
        if navigation_controller is None:
            raise ValueError("navigation_controller must not be None")
        add_listener = getattr(navigation_controller, "add_zoom_changed_listener", None)
        remove_listener = getattr(navigation_controller, "remove_zoom_changed_listener", None)
        add_viewport_listener = getattr(navigation_controller, "add_viewport_changed_listener", None)
        remove_viewport_listener = getattr(navigation_controller, "remove_viewport_changed_listener", None)
        get_zoom_level = getattr(navigation_controller, "get_zoom_level", None)
        if not all(callable(value) for value in (
            add_listener, remove_listener, add_viewport_listener,
            remove_viewport_listener, get_zoom_level,
        )):
            raise TypeError("navigation_controller must expose zoom/viewport listener and state APIs")
        if self._navigation_controller is navigation_controller:
            self.set_zoom_level(get_zoom_level())
            return
        self._unbind_navigation_controller()
        self._navigation_controller = navigation_controller
        self.set_zoom_level(get_zoom_level())
        add_listener(self.set_zoom_level)
        add_viewport_listener(self._reflow_annotation_layout)

    def _unbind_navigation_controller(self) -> None:
        controller = self._navigation_controller
        self._navigation_controller = None
        remove_listener = getattr(controller, "remove_zoom_changed_listener", None)
        remove_viewport_listener = getattr(controller, "remove_viewport_changed_listener", None)
        if callable(remove_listener):
            remove_listener(self.set_zoom_level)
        if callable(remove_viewport_listener):
            remove_viewport_listener(self._reflow_annotation_layout)

    def set_zoom_level(self, level: float) -> None:
        """Update transient annotation visibility without changing saved SLD settings."""
        if isinstance(level, bool) or not isinstance(level, (int, float)):
            raise TypeError("zoom level must be numeric")
        level = float(level)
        if not math.isfinite(level) or level <= 0.0:
            raise ValueError("zoom level must be finite and greater than zero")
        self._zoom_level = level
        annotations_visible_at_zoom = level >= self._annotation_min_zoom
        self._annotations_zoom_visible = annotations_visible_at_zoom
        # Every zoom changes the visible scene rectangle, even when the
        # annotation visibility threshold itself has not been crossed.
        self._reflow_annotation_layout()

    @property
    def annotation_density(self) -> str:
        """Current transient label-density preset."""
        return self._annotation_density

    @property
    def annotation_profile(self) -> str:
        return self._annotation_profile

    @property
    def annotation_category_visibility(self) -> dict[str, bool]:
        return dict(self._annotation_category_visibility)

    @staticmethod
    def _annotation_category(render_id: str) -> str:
        identity = render_id.removeprefix("annotation:")
        if identity.startswith("__study_result__:"): return "study"
        if identity.startswith("__live_measurement__:"): return "live_measurement"
        if identity.startswith("__nameplate__:"): return "nameplate"
        if identity.startswith(("__gf_terminal_point__:", "__gf_terminal_block__:")): return "terminal"
        return "authored"

    def set_annotation_category_visibility(self, category: str, visible: bool) -> None:
        if category not in self._annotation_category_visibility: raise ValueError("Unknown SLD annotation category.")
        if not isinstance(visible, bool): raise TypeError("annotation category visibility must be boolean.")
        self._annotation_category_visibility[category] = visible
        self._reflow_annotation_layout()

    def set_annotation_profile(self, profile: str) -> None:
        profiles = {
            "engineering": {"authored": True, "study": True, "live_measurement": True, "nameplate": True, "terminal": True},
            "operational": {"authored": True, "study": False, "live_measurement": True, "nameplate": False, "terminal": True},
            "study": {"authored": True, "study": True, "live_measurement": False, "nameplate": True, "terminal": True},
            "nameplate": {"authored": True, "study": False, "live_measurement": False, "nameplate": True, "terminal": True},
        }
        if not isinstance(profile, str) or profile not in profiles: raise ValueError("Unknown SLD annotation profile.")
        self._annotation_profile = profile
        self._annotation_category_visibility = dict(profiles[profile])
        self._reflow_annotation_layout()
    @property
    def annotation_legend_visible(self) -> bool:
        return self._annotation_legend_visible

    def set_annotation_legend_visible(self, visible: bool) -> None:
        if not isinstance(visible, bool):
            raise TypeError("annotation legend visibility must be boolean.")
        self._annotation_legend_visible = visible
        self._sync_annotation_legend()

    def _sync_annotation_legend(self) -> None:
        """Keep a compact, non-interactive annotation key anchored to the viewport."""
        if self._annotation_legend_item is None:
            item = QGraphicsTextItem()
            item.setAcceptedMouseButtons(Qt.NoButton)
            item.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, False)
            item.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, False)
            item.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
            item.setZValue(1000000.0)
            self._scene.addItem(item)
            self._annotation_legend_item = item
        item = self._annotation_legend_item
        item.setHtml(
            '<div style="background-color:#F7F8FA;border:1px solid #AAB2BD;'
            'padding:4px 7px;font-size:9pt;color:#26313B;">'
            '<b>ANNOTATION KEY</b><br>'
            '<span style="color:#21845B">● Live</span> &nbsp;'
            '<span style="color:#3977B8">● Study</span> &nbsp;'
            '<span style="color:#A66A16">● Nameplate</span> &nbsp;'
            '<span style="color:#26313B">● Authored</span> &nbsp;'
            '<span style="color:#65717E">● Terminal</span></div>'
        )
        bounds = self._viewport_scene_bounds()
        if bounds is not None:
            item.setPos(bounds.left() + 12.0, bounds.top() + 12.0)
        else:
            item.setPos(12.0, 12.0)
        item.setVisible(self._annotation_legend_visible)
    def set_annotation_density(self, density: str) -> None:
        """Apply a presentation-only annotation density without changing document data."""
        limits = {"minimal": 25, "standard": 30, "all": 100}
        if not isinstance(density, str) or density not in limits:
            raise ValueError("annotation density must be 'minimal', 'standard', or 'all'.")
        if density == self._annotation_density:
            return
        self._annotation_density = density
        self._annotation_density_max_priority = limits[density]
        self._reflow_annotation_layout()

    def bind_diagnostic_sink(self, sink: Callable[[RenderDiagnostic], None] | None) -> None:
        """Bind an optional application/UI diagnostic consumer."""
        if sink is not None and not callable(sink):
            raise TypeError("diagnostic sink must be callable or None")
        self._diagnostic_sink = sink

    @property
    def render_diagnostics(self) -> tuple[RenderDiagnostic, ...]:
        """Return structured diagnostics for the latest synchronization."""
        return self._render_diagnostics

    @property
    def has_render_failures(self) -> bool:
        return bool(self._render_diagnostics or self._unsupported_connections)

    @property
    def unsupported_connections(self) -> dict[str, str]:
        """Return authored connection IDs whose presentation could not be realized."""
        return dict(self._unsupported_connections)

    def bind_selection_manager(self, selection_manager: Any) -> None:
        """Bind the canonical transient SelectionManager for presentation reconciliation."""
        if selection_manager is None:
            raise ValueError("selection_manager must not be None")
        if not callable(getattr(selection_manager, "get_selected_ids", None)):
            raise TypeError("selection_manager must expose get_selected_ids().")
        if not callable(getattr(selection_manager, "is_selected", None)):
            raise TypeError("selection_manager must expose is_selected().")
        previous = self._selection_manager
        if previous is not None and previous is not selection_manager:
            previous_signal = getattr(previous, "selection_changed", None)
            disconnect = getattr(previous_signal, "disconnect", None)
            if callable(disconnect):
                try:
                    disconnect(self._sync_selection_outline_overlays)
                except (RuntimeError, TypeError):
                    pass
            unregister = getattr(previous, "unregister_item", None)
            if callable(unregister):
                for items in tuple(getattr(self, "_items", {}).values()):
                    for item in items:
                        unregister(item)
        self._selection_manager = selection_manager
        changed_signal = getattr(selection_manager, "selection_changed", None)
        connect = getattr(changed_signal, "connect", None)
        if callable(connect):
            try:
                connect(self._sync_selection_outline_overlays)
            except (RuntimeError, TypeError):
                _LOGGER.exception("Unable to bind SLD selection-outline updates.")
        register = getattr(selection_manager, "register_item", None)
        if callable(register):
            for items in tuple(getattr(self, "_items", {}).values()):
                for item in items:
                    register(item)
        self._sync_selection_outline_overlays()

    @property
    def selection_manager(self) -> Any:
        """Return the canonical selection projection dependency, if bound."""
        return self._selection_manager


    def set_provenance_navigation_callback(
        self,
        callback: Callable[[dict[str, Any]], Any] | None,
    ) -> None:
        """Bind host-owned navigation for exact SLD signal-consumer labels."""
        if callback is not None and not callable(callback):
            raise TypeError("provenance navigation callback must be callable or None.")
        self._provenance_navigation_callback = callback
        self._refresh_signal_provenance_items()

    def set_signal_provenance_provider(
        self,
        provider: Callable[[], dict[str, tuple[dict[str, Any], ...]]] | None,
    ) -> None:
        """Bind a read-only provider of resolved Control/Protection consumers."""
        if provider is not None and not callable(provider):
            raise TypeError("signal provenance provider must be callable or None.")
        self._signal_provenance_provider = provider
        self._refresh_signal_provenance_items()

    def _clear_signal_provenance_items(self) -> None:
        for labels in tuple(self._provenance_items.values()):
            for label in labels:
                try:
                    if label is not None and label.scene() is self._scene:
                        self._scene.removeItem(label)
                except RuntimeError:
                    _LOGGER.debug("A stale SLD signal-provenance label was already destroyed.")
        self._provenance_items.clear()

    def set_transient_playback_frame(self, frame: TransientPlaybackFrame | None) -> None:
        """Set the exact-sample frame used by disposable branch/switch labels."""
        if frame is not None and not isinstance(frame, TransientPlaybackFrame):
            raise TypeError("frame must be TransientPlaybackFrame or None.")
        self._transient_playback_frame = frame
        self._refresh_transient_playback_items()

    def _refresh_transient_playback_items(self) -> None:
        """Project only recorded branch-current and switch-state channels."""
        frame = self._transient_playback_frame
        desired: dict[str, tuple[str, float, float, float, float]] = {}
        if frame is not None and frame.playback_state == "playing":
            branch_values: dict[str, dict[str, float]] = {}
            conductor_temperatures: dict[str, list[tuple[str, float]]] = {}
            switch_values: dict[str, bool] = {}
            switch_availability: dict[str, bool] = {}
            for signal in frame.signals:
                identity = signal.equipment_id
                if identity is None:
                    continue
                if signal.quantity == "branch_current" and signal.component in {"from_magnitude", "to_magnitude"}:
                    branch_values.setdefault(identity, {})[signal.component] = signal.value
                elif signal.quantity == "conductor_temperature":
                    conductor_temperatures.setdefault(identity, []).append((signal.component or "conductor", signal.value))
                elif signal.quantity == "switch_conduction_state":
                    switch_values[identity] = bool(signal.value)
                elif signal.quantity == "switch_availability_state":
                    switch_availability[identity] = bool(signal.value)

            for render_id, items in tuple(self._items.items()):
                if not items:
                    continue
                item = items[0]
                try:
                    bounds = item.sceneBoundingRect()
                    if not bounds.isValid() or bounds.isNull() or not item.isVisible():
                        continue
                    core_connection_id = getattr(item, "core_connection_id", None)
                    equipment_id = getattr(item, "object_id", None)
                    branch_identity = (
                        str(core_connection_id)
                        if core_connection_id is not None and (str(core_connection_id) in branch_values or str(core_connection_id) in conductor_temperatures)
                        else str(equipment_id)
                        if equipment_id is not None and (str(equipment_id) in branch_values or str(equipment_id) in conductor_temperatures)
                        else None
                    )
                    if branch_identity is not None:
                        lines = []
                        currents = branch_values.get(branch_identity, {})
                        if "from_magnitude" in currents:
                            lines.append(f"I(from): {currents['from_magnitude']:.4g} pu")
                        if "to_magnitude" in currents:
                            lines.append(f"I(to): {currents['to_magnitude']:.4g} pu")
                        for conductor_id, temperature in sorted(conductor_temperatures.get(branch_identity, ())):
                            lines.append(f"T({conductor_id}): {temperature:.4g} °C")
                        if lines:
                            desired[f"branch:{render_id}"] = (
                                "\n".join(lines[:6]),
                                float(bounds.center().x()) + 5.0,
                                float(bounds.center().y()) - 12.0,
                                float(item.zValue()) + 1.0,
                                float(item.opacity()),
                            )
                        continue
                    if equipment_id is not None and str(equipment_id) in switch_values:
                        identity = str(equipment_id)
                        available = switch_availability.get(identity, True)
                        state = "UNAVAILABLE" if not available else (
                            "CLOSED" if switch_values[identity] else "OPEN"
                        )
                        desired[f"switch:{render_id}"] = (
                            f"SWITCH: {state}",
                            float(bounds.right()) + 5.0,
                            float(bounds.top()) - 16.0,
                            float(item.zValue()) + 1.0,
                            float(item.opacity()),
                        )
                except (AttributeError, RuntimeError, TypeError, ValueError):
                    continue

        for key in tuple(self._transient_playback_items):
            if key not in desired:
                item = self._transient_playback_items.pop(key)
                try:
                    if item.scene() is self._scene:
                        self._scene.removeItem(item)
                except (RuntimeError, ReferenceError):
                    continue

        for key, (label_text, x, y, z, opacity) in desired.items():
            item = self._transient_playback_items.get(key)
            if item is None:
                item = QGraphicsTextItem()
                item.setAcceptedMouseButtons(Qt.NoButton)
                item.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, False)
                self._scene.addItem(item)
                self._transient_playback_items[key] = item
            item.setPlainText(label_text)
            item.setPos(x, y)
            item.setZValue(z)
            item.setScale(0.75)
            item.setOpacity(max(0.0, min(1.0, opacity)))
            item.setVisible(True)

    def _refresh_signal_provenance_items(self) -> None:
        """Rebuild transient route labels from the current resolved endpoint snapshot."""
        self._clear_signal_provenance_items()
        provider = self._signal_provenance_provider
        navigate = self._provenance_navigation_callback
        if not callable(provider) or not callable(navigate):
            return
        try:
            targets = provider()
        except Exception:
            _LOGGER.exception("Unable to read current SLD signal-provenance targets")
            return
        if not isinstance(targets, dict):
            _LOGGER.error("Signal-provenance provider returned a non-mapping value")
            return

        for connection_id, signal_ids in self._connection_label_signal_ids.items():
            route_items = self._items.get(connection_id, ())
            if not route_items:
                continue
            route_item = route_items[0]
            try:
                if not route_item.isVisible():
                    continue
                bounds = route_item.sceneBoundingRect()
                if not bounds.isValid() or bounds.isNull():
                    continue
            except (AttributeError, RuntimeError, TypeError, ValueError):
                continue

            labels: list[Any] = []
            row = 0
            for signal_id in signal_ids:
                for target in targets.get(signal_id, ()):
                    if not isinstance(target, dict):
                        continue
                    label_text = str(target.get("label") or "").strip()
                    detail = str(target.get("detail") or "").strip()
                    if not label_text or not detail:
                        continue
                    label = _SignalProvenanceItem(label_text, detail, target, navigate)
                    label.setPos(
                        float(bounds.center().x()) + 6.0,
                        float(bounds.center().y()) - 12.0 + row * 15.0,
                    )
                    label.setScale(0.65)
                    label.setOpacity(float(route_item.opacity()))
                    label.setVisible(bool(route_item.isVisible()))
                    label.setZValue(float(route_item.zValue()) + 0.5)
                    self._scene.addItem(label)
                    labels.append(label)
                    row += 1
            if labels:
                self._provenance_items[connection_id] = tuple(labels)

    @staticmethod
    def _create_opacity_independent_highlight_overlay(item: Any) -> QGraphicsPathItem:
        """Create a non-interactive route highlight that is not dimmed by its layer."""
        path_getter = getattr(item, "path", None)
        pen_getter = getattr(item, "pen", None)
        if not callable(path_getter) or not callable(pen_getter):
            raise TypeError("Instrumentation highlight requires a path-based graphics item.")
        overlay = QGraphicsPathItem(path_getter(), item)
        overlay.setPen(QPen(pen_getter()))
        overlay.setBrush(Qt.BrushStyle.NoBrush)
        overlay.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        overlay.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, False)
        overlay.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, False)
        overlay.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresParentOpacity, True)
        overlay.setZValue(1.0)
        return overlay

    def clear_merge_conflict_highlight(self) -> None:
        """Remove transient merge-conflict styling from the comparison scene."""
        for entity_id in tuple(self._highlighted_merge_conflict_ids):
            for item in self._items.get(entity_id, ()):
                setter = getattr(item, "set_visual_state", None)
                if not callable(setter):
                    continue
                try:
                    setter(VisualState.NORMAL)
                except (RuntimeError, TypeError, ValueError):
                    _LOGGER.debug("Unable to clear merge-conflict highlight for %s", entity_id)
        self._highlighted_merge_conflict_ids.clear()

    def highlight_merge_conflicts(self, entity_ids: Any) -> tuple[str, ...]:
        """Apply conflict state to exact realized SLD node/connection identities."""
        if isinstance(entity_ids, str):
            raise TypeError("entity_ids must be an iterable of IDs, not a string.")
        try:
            supplied = tuple(entity_ids)
        except TypeError as exc:
            raise TypeError("entity_ids must be an iterable of non-empty strings.") from exc
        if any(not isinstance(value, str) or not value.strip() for value in supplied):
            raise ValueError("entity_ids must contain only non-empty strings.")
        requested = tuple(sorted({value.strip() for value in supplied}))
        self.clear_merge_conflict_highlight()
        matched: list[str] = []
        for entity_id in requested:
            visible = False
            for item in self._items.get(entity_id, ()):
                if item is None:
                    continue
                is_visible = getattr(item, "isVisible", None)
                if callable(is_visible) and not is_visible():
                    continue
                setter = getattr(item, "set_visual_state", None)
                if not callable(setter):
                    continue
                try:
                    setter(VisualState.CONFLICT)
                except (RuntimeError, TypeError, ValueError):
                    continue
                visible = True
            if visible:
                self._highlighted_merge_conflict_ids.add(entity_id)
                matched.append(entity_id)
        return tuple(matched)

    def clear_instrumentation_highlight(self) -> None:
        """Remove only the transient highlight applied to projected physical routes."""
        for overlay in tuple(self._instrumentation_highlight_overlays.values()):
            try:
                parent = overlay.parentItem()
                if parent is not None:
                    overlay.setParentItem(None)
                scene = overlay.scene()
                if scene is not None:
                    scene.removeItem(overlay)
            except (RuntimeError, ReferenceError):
                _LOGGER.debug("A stale SLD instrumentation highlight overlay was already destroyed.")
        self._instrumentation_highlight_overlays.clear()
        for item_id in tuple(self._highlighted_instrumentation_ids):
            for item in self._items.get(item_id, ()):
                setter = getattr(item, "set_visual_state", None)
                if not callable(setter):
                    continue
                try:
                    setter(VisualState.NORMAL)
                except (RuntimeError, TypeError, ValueError):
                    _LOGGER.debug("Unable to reset transient SLD wiring highlight for %s", item_id)
        self._highlighted_instrumentation_ids.clear()

    def highlight_instrumentation_routes(
        self,
        *,
        signal_carrier_pairs: Any,
        terminal_point_ids: Any = (),
    ) -> tuple[tuple[str, ...], Any | None]:
        """Highlight visible SLD segments matching exact signal/carrier pairs and sink identities."""
        def normalized(values: Any) -> frozenset[str]:
            if values is None:
                return frozenset()
            if isinstance(values, str):
                values = (values,)
            try:
                return frozenset(
                    str(value).strip()
                    for value in values
                    if value is not None and str(value).strip()
                )
            except TypeError:
                return frozenset()

        pairs: frozenset[tuple[str, str]] = frozenset()
        if signal_carrier_pairs is not None:
            try:
                pairs = frozenset(
                    (str(pair[0]).strip(), str(pair[1]).strip())
                    for pair in signal_carrier_pairs
                    if isinstance(pair, (tuple, list))
                    and len(pair) == 2
                    and str(pair[0]).strip()
                    and str(pair[1]).strip()
                )
            except TypeError:
                pairs = frozenset()
        terminals = normalized(terminal_point_ids)
        self.clear_merge_conflict_highlight()
        self.clear_instrumentation_highlight()
        if not pairs:
            return (), None

        candidate_ids: list[str] = []
        available_terminal_ids: set[str] = set()
        for connection_id, metadata in self._instrumentation_connection_metadata.items():
            carrier_id, connection_signals, connection_terminals = metadata
            if not any(
                pair_carrier_id == carrier_id and signal_id in connection_signals
                for signal_id, pair_carrier_id in pairs
            ):
                continue
            candidate_ids.append(connection_id)
            available_terminal_ids.update(connection_terminals)
        if terminals and not terminals.issubset(available_terminal_ids):
            return (), None

        matched: list[str] = []
        bounds: Any | None = None
        for connection_id in candidate_ids:
            visible_match = False
            for item in self._items.get(connection_id, ()):
                if item is None:
                    continue
                is_visible = getattr(item, "isVisible", None)
                if callable(is_visible) and not is_visible():
                    continue
                setter = getattr(item, "set_visual_state", None)
                if not callable(setter):
                    continue
                try:
                    setter(VisualState.SELECTED)
                    rect = item.sceneBoundingRect()
                    overlay = self._create_opacity_independent_highlight_overlay(item)
                except (AttributeError, RuntimeError, TypeError, ValueError):
                    continue
                self._instrumentation_highlight_overlays[id(item)] = overlay
                self._highlighted_instrumentation_ids.add(connection_id)
                bounds = rect if bounds is None else bounds.united(rect)
                visible_match = True
            if visible_match:
                matched.append(connection_id)
        return tuple(matched), bounds

    def _set_opacity_independent_selection_outline(self, item: Any, selected: bool) -> None:
        """Project selection with a crisp, non-interactive outline above faded layer content."""
        key = id(item)
        previous = self._selection_outline_overlays.pop(key, None)
        if previous is not None:
            try:
                previous.setParentItem(None)
                scene = previous.scene()
                if scene is not None:
                    scene.removeItem(previous)
            except (RuntimeError, ReferenceError):
                pass
        if not selected:
            return

        path = QPainterPath()
        shape_getter = getattr(item, "shape", None)
        if callable(shape_getter) and not (
            hasattr(item, "_start") and hasattr(item, "_end")
        ):
            try:
                path = QPainterPath(shape_getter())
            except (RuntimeError, TypeError, ValueError):
                path = QPainterPath()
        if hasattr(item, "_start") and hasattr(item, "_end"):
            start = item._start
            end = item._end
            radius = float(getattr(item, "_radius", 0.0))
            path.moveTo(start)
            path.lineTo(end)
            if radius > 0.0:
                path.addEllipse(start, radius, radius)
                path.addEllipse(end, radius, radius)
        if path.isEmpty():
            return

        role = "bus" if hasattr(item, "_start") and hasattr(item, "_end") else (
            "protection" if str(getattr(item, "_element_type", "")).lower() == "relay"
            else "symbol"
        )
        overlay = QGraphicsPathItem(path, item)
        overlay.setPen(visual_pen(role, VisualState.SELECTED, width=3.0))
        overlay.setBrush(Qt.BrushStyle.NoBrush)
        overlay.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        overlay.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, False)
        overlay.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, False)
        overlay.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresParentOpacity, True)
        overlay.setZValue(1001.0)
        self._selection_outline_overlays[key] = overlay

    def _sync_selection_outline_overlays(self, *_args: Any) -> None:
        """Keep opacity-independent equipment/bus outlines synchronized with live selection."""
        manager = self._selection_manager
        if manager is None:
            return
        for items in tuple(self._items.values()):
            for item in items:
                if not (hasattr(item, "_element_type") or (
                    hasattr(item, "_start") and hasattr(item, "_end")
                )):
                    continue
                object_id = getattr(item, "object_id", None)
                if object_id is None:
                    continue
                try:
                    selected = bool(manager.is_selected(str(object_id)))
                except (RuntimeError, TypeError, ValueError):
                    selected = False
                self._set_opacity_independent_selection_outline(item, selected)

    def _restore_node_selection(self, node: Any, item: Any) -> None:
        """Project canonical Core selection onto the current permanent item."""
        equipment_id = getattr(node, "equipment_id", None)
        if equipment_id is None or self._selection_manager is None:
            return
        if not bool(getattr(node, "layer_visible", True)):
            deselect = getattr(self._selection_manager, "deselect", None)
            if callable(deselect):
                deselect(str(equipment_id))
            selected = False
        else:
            selected = bool(self._selection_manager.is_selected(str(equipment_id)))
        setter = getattr(item, "set_visual_selected", None)
        if callable(setter):
            setter(selected)
        else:
            setter = getattr(item, "set_graphical_selected", None)
            if callable(setter):
                setter(selected)
            else:
                setter = getattr(item, "setSelected", None)
                if callable(setter):
                    setter(selected)
        self._set_opacity_independent_selection_outline(item, selected)

    def _restore_connection_selection(self, connection: Any, item: Any) -> None:
        """Project canonical Core connection selection onto a recreated item.

        Renderer reconciliation is presentation-only: the SelectionManager remains
        the sole semantic selection authority, and the persistent SLD presentation
        identity is never used to decide selection.
        """
        if self._selection_manager is None:
            return
        core_connection_id = getattr(connection, "properties", {}).get("core_connection_id")
        if core_connection_id is None:
            return
        if not bool(getattr(connection, "layer_visible", True)):
            deselect = getattr(self._selection_manager, "deselect", None)
            if callable(deselect):
                deselect(str(core_connection_id))
            selected = False
        else:
            selected = bool(self._selection_manager.is_selected(str(core_connection_id)))
        setter = getattr(item, "setSelected", None)
        if callable(setter):
            setter(selected)
            refresh = getattr(item, "_refresh_pen", None)
            if callable(refresh):
                refresh()
            return
        setter = getattr(item, "set_visual_selected", None)
        if callable(setter):
            setter(selected)
            return
        setter = getattr(item, "set_graphical_selected", None)
        if (callable(setter)):
            setter(selected)

    def _restore_draft_connection_selection(self, connection: Any, item: Any) -> None:
        """Restore transient draft-wire selection after incremental realization."""
        if self._selection_manager is None:
            return
        domain = getattr(self._selection_manager, "CONNECTION", "connection")
        if not bool(getattr(connection, "layer_visible", True)):
            deselect = getattr(self._selection_manager, "deselect", None)
            if callable(deselect):
                deselect(str(connection.connection_id), domain=domain)
            selected = False
        else:
            selected = bool(
                self._selection_manager.is_selected(
                    str(connection.connection_id),
                    domain=domain,
                )
            )
        setter = getattr(item, "setSelected", None)
        if callable(setter):
            setter(selected)
            refresh = getattr(item, "_refresh_pen", None)
            if callable(refresh):
                refresh()

    def bind_terminal_block_layout_handler(self, handler: Callable[..., None] | None) -> None:
        """Bind the SLDController presentation-layout command used by block labels."""
        if handler is not None and not callable(handler):
            raise TypeError("terminal-block layout handler must be callable or None.")
        self._terminal_block_layout_handler = handler

    def bind_route_edit_controller(self, controller: Any) -> None:
        """Bind the existing route-edit controller to realized connection items."""
        if controller is None or not callable(getattr(controller, "handle_route_edit_request", None)):
            raise TypeError("route edit controller must expose handle_route_edit_request().")
        if self._route_edit_controller is controller:
            return
        self._unbind_route_edit_controller()
        self._route_edit_controller = controller
        self._bind_route_edit_items()

    def _bind_route_edit_items(self) -> None:
        if self._route_edit_controller is None:
            return
        for items in tuple(self._items.values()):
            for item in items:
                self._bind_route_edit_item(item)

    def _bind_route_edit_item(self, item: Any) -> None:
        """Connect one route-edit signal at most once for this renderer."""
        controller = self._route_edit_controller
        if controller is None or item is None:
            return
        item_key = id(item)
        if item_key in self._route_edit_bound_items:
            return
        signal = getattr(item, "route_edit_requested", None)
        connect = getattr(signal, "connect", None) if signal is not None else None
        if not callable(connect):
            return
        connect(controller.handle_route_edit_request)
        # Keep a strong reference until the matching disconnect is attempted.
        self._route_edit_bound_items[item_key] = item

    def _unbind_route_edit_item(self, item: Any) -> None:
        if item is None:
            return
        item_key = id(item)
        bound_item = self._route_edit_bound_items.pop(item_key, None)
        if bound_item is not item:
            # Never ask Qt to disconnect a slot this renderer did not connect.
            return
        controller = self._route_edit_controller
        if controller is None:
            return
        signal = getattr(item, "route_edit_requested", None)
        disconnect = getattr(signal, "disconnect", None) if signal is not None else None
        if callable(disconnect):
            try:
                disconnect(controller.handle_route_edit_request)
            except (RuntimeError, TypeError):
                # The QObject/signal may already have been destroyed during teardown.
                pass

    def _unbind_route_edit_controller(self) -> None:
        controller = self._route_edit_controller
        if controller is None:
            return
        for items in tuple(self._items.values()):
            for item in items:
                self._unbind_route_edit_item(item)
        self._route_edit_controller = None

    def synchronize(self, snapshot: SLDCanvasSnapshot | CompositeSLDCanvasSnapshot) -> None:
        """Incrementally reconcile the scene with one complete immutable snapshot."""
        if isinstance(snapshot, CompositeSLDCanvasSnapshot):
            committed = snapshot.committed
            draft = snapshot.draft
        elif isinstance(snapshot, SLDCanvasSnapshot):
            committed = snapshot
            draft = DraftSLDCanvasSnapshot(nodes=(), connections=())
        else:
            raise TypeError("snapshot must be an SLDCanvasSnapshot or CompositeSLDCanvasSnapshot")
        if not isinstance(draft, DraftSLDCanvasSnapshot):
            raise TypeError("CompositeSLDCanvasSnapshot.draft must be a DraftSLDCanvasSnapshot")
        self.clear_instrumentation_highlight()
        self._clear_signal_provenance_items()
        self._instrumentation_connection_metadata = {
            connection.connection_id: (
                str(connection.properties.get("carrier_id") or ""),
                frozenset(
                    str(value).strip()
                    for value in (connection.properties.get("signal_ids") or ())
                    if value is not None and str(value).strip()
                ),
                frozenset(
                    str(value).strip()
                    for value in (
                        connection.properties.get("source_terminal_point_id"),
                        connection.properties.get("target_terminal_point_id"),
                    )
                    if value is not None and str(value).strip()
                ),
            )
            for connection in committed.connections
            if connection.projection_source == "instrumentation_wiring"
            and connection.properties.get("carrier_id")
        }
        self._connection_label_signal_ids = {
            connection.connection_id: tuple(
                str(value).strip()
                for value in (connection.properties.get("signal_ids") or ())
                if value is not None and str(value).strip()
            )
            for connection in committed.connections
            if connection.projection_source == "instrumentation_wiring"
            and connection.properties.get("carrier_id")
            and connection.properties.get("segment_index", 1) == 1
        }
        sync_started = perf_counter()
        sync_metrics: dict[str, object] = {
            "committed_node_count": len(committed.nodes),
            "draft_node_count": len(draft.nodes),
            "committed_connection_count": len(committed.connections),
            "draft_connection_count": len(draft.connections),
            "annotation_count": len(committed.annotations),
            "removed_item_count": 0,
            "committed_node_realizations": 0,
            "committed_node_reuses": 0,
            "draft_node_realizations": 0,
            "draft_node_reuses": 0,
            "committed_connection_realizations": 0,
            "committed_connection_reuses": 0,
            "draft_connection_realizations": 0,
            "draft_connection_reuses": 0,
            "annotation_realizations": 0,
            "annotation_reuses": 0,
            "automatic_route_count": 0,
            "obstacle_extraction_seconds": 0.0,
            "existing_route_extraction_seconds": 0.0,
            "route_search_seconds": 0.0,
            "annotation_reflow_seconds": 0.0,
        }
        draft_layers = {layer.layer_id: layer for layer in draft.layers}

        self._unsupported_presentations.clear()
        self._unsupported_connections.clear()
        self._render_diagnostics = ()

        desired_ids = {node.node_id for node in committed.nodes}
        desired_ids.update(connection.connection_id for connection in committed.connections)
        phase_domain_overlay = committed.phase_domain_overlay
        if phase_domain_overlay is not None:
            desired_ids.update(f"phase-domain:node:{node.node_id}" for node in phase_domain_overlay.nodes)
            desired_ids.update(f"phase-domain:connection:{segment.connection_id}" for segment in phase_domain_overlay.segments)
        desired_ids.update(self._annotation_render_id(annotation.block_id) for annotation in committed.annotations)
        desired_ids.update(self._draft_render_id(node.draft_id) for node in draft.nodes)
        desired_ids.update(self._draft_render_id(connection.connection_id) for connection in draft.connections)
        for diagnostic_id in tuple(self._reported_diagnostics):
            if diagnostic_id not in desired_ids:
                self._reported_diagnostics.pop(diagnostic_id, None)
        for item_id in tuple(self._items):
            if item_id not in desired_ids:
                self._remove_realized(item_id)
                sync_metrics["removed_item_count"] = int(sync_metrics["removed_item_count"]) + 1

        realized: dict[str, Any] = {
            node_id: items[0]
            for node_id, items in self._items.items()
            if items
        }

        # Realize nodes first so endpoint resolution can use canonical symbol
        # anchors and existing Bus attachment geometry.
        for node in committed.nodes:
            signature = self._node_signature(node)
            if (
                self._render_signatures.get(node.node_id) == signature
                and node.node_id in self._items
                and node.node_id not in self._degraded_node_ids
            ):
                retained_item = self._items[node.node_id][0]
                self._restore_retained_realization(retained_item, register_snap=True)
                retained_item.setVisible(bool(node.layer_visible))
                realized[node.node_id] = retained_item
                sync_metrics["committed_node_reuses"] = int(sync_metrics["committed_node_reuses"]) + 1
                self._restore_node_selection(node, retained_item)
                continue

            # A degraded placeholder is not a successful realization. Retry it
            # on the next explicit snapshot synchronization, but retain the
            # current visible item until a replacement is ready.
            previous_degraded = (
                self._items.get(node.node_id, (None,))[0]
                if node.node_id in self._degraded_node_ids else None
            )
            # Preserve the current item until the replacement is realized.
            previous_items = self._items.get(node.node_id, ())
            previous_item = previous_items[0] if previous_items else None
            try:
                if node.equipment_id is None:
                    raise ValueError("Committed SLD equipment requires an authoritative equipment identity.")
                selection = self._semantic_realization.realize(node)
                item = self._item_factory.create_node(node, selection)
            except Exception as exc:
                message = f"{type(exc).__name__}: {exc}"
                code = self._node_failure_code(node, exc)
                self._unsupported_presentations[node.node_id] = message
                semantic_value = node.properties.get("element_type")
                semantic_value_text = None if semantic_value is None else str(semantic_value)
                try:
                    canonical_semantic = semantic_type(semantic_value_text) if semantic_value_text else None
                    canonical_equipment_type = (
                        equipment_type_for_semantic(canonical_semantic)
                        if canonical_semantic is not None else None
                    )
                except (TypeError, ValueError):
                    canonical_semantic = semantic_value_text
                    canonical_equipment_type = None
                diagnostic = RenderDiagnostic(
                    node_id=node.node_id,
                    equipment_id=node.equipment_id,
                    equipment_type=canonical_equipment_type,
                    symbol_id=getattr(node.presentation, "symbol_id", None),
                    requested_presentation=getattr(node.presentation, "representation_id", None),
                    category="presentation_realization",
                    message=message,
                    code=code,
                    realization_stage="SemanticPresentationRealization -> SLDGraphicsItemFactory.create_node",
                )
                # Missing/unresolved domain identity must not be represented
                # by a fabricated generic equipment placeholder. Remove any
                # stale realization before recording the new diagnostic.
                if code in {"MISSING_EQUIPMENT_ID", "EQUIPMENT_READ_MODEL_NOT_FOUND"}:
                    self._remove_realized(node.node_id)
                    self._render_signatures.pop(node.node_id, None)
                    self._degraded_node_ids.add(node.node_id)
                    self._degraded_diagnostics[node.node_id] = diagnostic
                    self._record_diagnostic(node.node_id, diagnostic)
                    continue
                self._record_diagnostic(node.node_id, diagnostic)
                self._degraded_diagnostics[node.node_id] = diagnostic
                # Missing or unresolved domain identity is not a presentation
                # degradation: fabricating a generic equipment placeholder
                # would imply an object the Application read model cannot
                # establish. Remove any stale realization and expose only the
                # structured diagnostic until authoritative identity returns.
                if code in {"MISSING_EQUIPMENT_ID", "EQUIPMENT_READ_MODEL_NOT_FOUND"}:
                    self._remove_realized(node.node_id)
                    self._render_signatures.pop(node.node_id, None)
                    self._degraded_node_ids.add(node.node_id)
                    continue
                degraded = previous_degraded
                if degraded is None and previous_item is not None:
                    # Retain the last-good visible item, but leave its prior
                    # signature untouched so the next synchronization retries.
                    previous_item.setToolTip(
                        f"SLD refresh failed [{code}]\n"
                        f"node={node.node_id} equipment={getattr(previous_item, 'object_id', node.node_id)}\n{message}"
                    )
                    self._degraded_node_ids.add(node.node_id)
                    realized[node.node_id] = previous_item
                    self._restore_node_selection(node, previous_item)
                    continue
                if degraded is None:
                    degraded = self._create_degraded_realization(node, message, code)
                    degraded.setZValue(self._layer_z(node.layer_order, self.EQUIPMENT_Z_VALUE))
                    degraded.setOpacity(float(node.layer_opacity))
                    degraded.setVisible(bool(node.layer_visible))
                    self._scene.addItem(degraded)
                    if self._selection_manager is not None:
                        register_selection_item = getattr(self._selection_manager, "register_item", None)
                        if callable(register_selection_item):
                            register_selection_item(degraded)
                    self._items[node.node_id] = (degraded,)
                else:
                    degraded.setToolTip(
                        f"Unsupported presentation [{code}]\n"
                        f"node={node.node_id} equipment={getattr(degraded, 'object_id', node.node_id)}\n{message}"
                    )
                self._apply_layer_lock_presentation(
                    degraded, node.layer_id, node.layer_locked
                )
                self._render_signatures[node.node_id] = signature
                self._degraded_node_ids.add(node.node_id)
                realized[node.node_id] = degraded
                self._restore_node_selection(node, degraded)
                continue
            item.setZValue(self._layer_z(node.layer_order, self.EQUIPMENT_Z_VALUE))
            item.setOpacity(float(node.layer_opacity))
            item.setVisible(bool(node.layer_visible))
            self._apply_layer_lock_presentation(
                item, node.layer_id, node.layer_locked
            )
            if callable(getattr(item, "set_visual_state", None)):
                item.set_visual_state(VisualState.NORMAL)
            self._attach_realized_item(item, register_snap=True)
            if previous_item is not None:
                self._remove_realized(node.node_id)
            self._items[node.node_id] = (item,)
            self._render_signatures[node.node_id] = signature
            self._degraded_diagnostics.pop(node.node_id, None)
            self._clear_reported_diagnostic(node.node_id)
            self._degraded_node_ids.discard(node.node_id)
            realized[node.node_id] = item
            sync_metrics["committed_node_realizations"] = int(sync_metrics["committed_node_realizations"]) + 1
            self._restore_node_selection(node, item)

        # Draft nodes are realized after committed nodes but before either
        # connection set, so one shared scene/registry can resolve mixed endpoints.
        for node in draft.nodes:
            render_id = self._draft_render_id(node.draft_id)
            layer = draft_layers.get(node.layer_id)
            if layer is None and not draft.layers and node.layer_id == "default":
                # Compatibility for direct renderer callers predating the
                # document-layer registry on DraftSLDCanvasSnapshot.
                layer = SimpleNamespace(layer_id="default", visible=True, opacity=1.0, order=0, locked=False)
            if layer is None:
                raise ValueError(f"Draft equipment {node.draft_id!r} references unknown SLD layer {node.layer_id!r}.")
            signature = self._draft_node_signature(node, layer)
            if (
                self._render_signatures.get(render_id) == signature
                and render_id in self._items
                and render_id not in self._degraded_node_ids
            ):
                retained_item = self._items[render_id][0]
                self._restore_retained_realization(retained_item, register_snap=True)
                retained_item.setVisible(bool(layer.visible))
                realized[render_id] = retained_item
                sync_metrics["draft_node_reuses"] = int(sync_metrics["draft_node_reuses"]) + 1
                continue
            # A fallback is visible but is not a successful symbol realization.
            # Keep it in place until a real symbol can replace it.
            previous_degraded = (
                self._items.get(render_id, (None,))[0]
                if render_id in self._degraded_node_ids else None
            )
            if render_id in self._items and previous_degraded is None:
                self._remove_realized(render_id)
            try:
                item = self._draft_presentation_factory.create_node(node)
                item.setZValue(self._layer_z(layer.order, self.EQUIPMENT_Z_VALUE))
                item.setOpacity(float(layer.opacity))
                item.setVisible(bool(layer.visible))
                self._apply_layer_lock_presentation(item, layer.layer_id, layer.locked)
                self._attach_realized_item(item, register_snap=True)
                if previous_degraded is not None:
                    self._remove_realized(render_id)
                self._items[render_id] = (item,)
                self._render_signatures[render_id] = signature
                self._clear_reported_diagnostic(render_id)
                self._degraded_node_ids.discard(render_id)
                realized[render_id] = item
                sync_metrics["draft_node_realizations"] = int(sync_metrics["draft_node_realizations"]) + 1
            except Exception as exc:
                message = f"{type(exc).__name__}: {exc}"
                code = "DRAFT_PRESENTATION_REALIZATION_FAILED"
                symbol_id = None
                # Diagnose catalogue failures by the failing lookup stage rather
                # than parsing exception text; retain the original realization
                # exception as the primary failure.
                try:
                    definition = self._item_factory.equipment_registry.require(
                        node.equipment_type
                    )
                except KeyError as lookup_error:
                    code = "DRAFT_EQUIPMENT_DEFINITION_MISSING"
                    message = f"{message}; equipment catalogue lookup: {lookup_error}"
                else:
                    symbol_id = definition.symbol_id
                    try:
                        self._item_factory.symbol_registry.require(symbol_id)
                    except KeyError as lookup_error:
                        code = "DRAFT_SYMBOL_DEFINITION_MISSING"
                        message = f"{message}; symbol catalogue lookup: {lookup_error}"
                self._unsupported_presentations[render_id] = message
                diagnostic = RenderDiagnostic(
                    node_id=render_id,
                    equipment_id=node.draft_id,
                    equipment_type=node.equipment_type,
                    symbol_id=symbol_id,
                    requested_presentation="symbol",
                    category="draft_presentation_realization",
                    message=message,
                    code=code,
                    realization_stage="DraftPresentationFactory -> SymbolPreviewItem",
                )
                self._record_diagnostic(render_id, diagnostic)
                # A failed symbol lookup must not make placed draft equipment
                # silently disappear. Keep a selectable, visible fallback in
                # the same scene and expose the underlying error as its tooltip.
                fallback = previous_degraded
                if fallback is None:
                    fallback = QGraphicsRectItem(-70.0, -34.0, 140.0, 68.0)
                    fallback.object_id = node.draft_id
                    fallback.draft_id = node.draft_id
                    fallback.is_draft_presentation = True
                    fallback.setPos(float(node.x), float(node.y))
                    fallback.setZValue(self._layer_z(layer.order, self.EQUIPMENT_Z_VALUE))
                    fallback.setOpacity(float(layer.opacity))
                    fallback.setVisible(bool(layer.visible))
                    label = QGraphicsTextItem(
                        f"Symbol unavailable\n{node.display_name}", fallback
                    )
                    label.setPos(-62.0, -24.0)
                    fallback.setFlag(
                        QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, True
                    )
                    fallback.setAcceptedMouseButtons(Qt.MouseButton.LeftButton)
                    self._scene.addItem(fallback)
                    if self._selection_manager is not None:
                        register_selection_item = getattr(self._selection_manager, "register_item", None)
                        if callable(register_selection_item):
                            register_selection_item(fallback)
                    self._items[render_id] = (fallback,)
                fallback.setZValue(self._layer_z(layer.order, self.EQUIPMENT_Z_VALUE))
                fallback.setOpacity(float(layer.opacity))
                fallback.setVisible(bool(layer.visible))
                fallback.setToolTip(
                    f"Draft symbol unavailable [{code}]\n"
                    f"draft={node.draft_id} type={node.equipment_type}\n{message}"
                )
                self._render_signatures[render_id] = signature
                self._degraded_node_ids.add(render_id)
                realized[render_id] = fallback
                sync_metrics["draft_node_realizations"] = int(sync_metrics["draft_node_realizations"]) + 1

        node_by_id = {node.node_id: node for node in committed.nodes}
        # Use stable connection identity ordering so automatic route layout is
        # reproducible across read-model collection ordering and reopen cycles.
        ordered_connections = sorted(
            committed.connections,
            key=lambda item: str(item.connection_id),
        )
        connection_by_id = {
            str(item.connection_id): item for item in ordered_connections
        }
        processed_connection_ids: set[str] = set()
        for connection in ordered_connections:
            previous_items = self._items.get(connection.connection_id, ())
            previous_item = previous_items[0] if previous_items else None
            if connection.source_node_id not in realized:
                if previous_item is not None:
                    self._remove_realized(connection.connection_id)
                self._record_connection_failure(connection, "SOURCE_NODE_NOT_FOUND", f"No realized SLD node for source {connection.source_node_id!r}.")
                continue
            if connection.target_node_id not in realized:
                if previous_item is not None:
                    self._remove_realized(connection.connection_id)
                self._record_connection_failure(connection, "TARGET_NODE_NOT_FOUND", f"No realized SLD node for target {connection.target_node_id!r}.")
                continue
            if connection.source_endpoint is None:
                if previous_item is not None:
                    self._remove_realized(connection.connection_id)
                self._record_connection_failure(connection, "SOURCE_ENDPOINT_NOT_FOUND", "Persisted SLD connection has no source endpoint identity.")
                continue
            if connection.target_endpoint is None:
                if previous_item is not None:
                    self._remove_realized(connection.connection_id)
                self._record_connection_failure(connection, "TARGET_ENDPOINT_NOT_FOUND", "Persisted SLD connection has no target endpoint identity.")
                continue
            try:
                # Resolve terminal geometry before checking the connection
                # signature. A symbol rotation/mirror can move a terminal
                # anchor without changing the equipment centre or endpoint ID.
                source = self._endpoint_resolver.resolve(connection.source_endpoint, realized)
                target = self._endpoint_resolver.resolve(connection.target_endpoint, realized)
            except (KeyError, TypeError, ValueError) as exc:
                if previous_item is not None:
                    self._remove_realized(connection.connection_id)
                self._record_connection_failure(connection, "TERMINAL_ANCHOR_NOT_FOUND", f"{type(exc).__name__}: {exc}")
                continue

            signature = self._connection_signature(
                connection,
                node_by_id,
                source_position=(float(source.x()), float(source.y())),
                target_position=(float(target.x()), float(target.y())),
            )
            if (
                self._render_signatures.get(connection.connection_id) == signature
                and connection.connection_id in self._items
            ):
                self._restore_connection_selection(
                    connection, self._items[connection.connection_id][0]
                )
                processed_connection_ids.add(str(connection.connection_id))
                sync_metrics["committed_connection_reuses"] = int(sync_metrics["committed_connection_reuses"]) + 1
                continue

            item = None
            try:
                route_points = connection.route.points
                if connection.route.ownership == "auto":
                    # Route around realized non-endpoint SLD objects. These
                    # bounds are presentation geometry only; endpoint identity
                    # and Core topology remain owned by the canonical model.
                    obstacle_started = perf_counter()
                    obstacle_bounds = []
                    for node_id, obstacle_item in realized.items():
                        if node_id in (connection.source_node_id, connection.target_node_id):
                            continue
                        bounds_getter = getattr(obstacle_item, "sceneBoundingRect", None)
                        if not callable(bounds_getter):
                            continue
                        bounds = bounds_getter()
                        obstacle_bounds.append((
                            float(bounds.left()),
                            float(bounds.top()),
                            float(bounds.right()),
                            float(bounds.bottom()),
                        ))
                    sync_metrics["obstacle_extraction_seconds"] = (
                        float(sync_metrics["obstacle_extraction_seconds"]) + perf_counter() - obstacle_started
                    )
                    # Existing realized connection paths are presentation
                    # geometry only. Use them as a soft routing cost so new
                    # automatic routes prefer fewer overlaps/crossings without
                    # changing endpoint identity or electrical connectivity.
                    existing_routes_started = perf_counter()
                    existing_routes = []
                    for existing_id, existing_items in tuple(self._items.items()):
                        if (
                            existing_id == connection.connection_id
                            or str(existing_id) not in processed_connection_ids
                        ):
                            continue
                        for existing_item in existing_items:
                            endpoints_getter = getattr(existing_item, "visual_endpoints", None)
                            route_getter = getattr(existing_item, "route_points", None)
                            if not callable(endpoints_getter) or not callable(route_getter):
                                continue
                            try:
                                visual_source, visual_target = endpoints_getter()
                                route_points_existing = tuple(route_getter())
                                map_to_scene = getattr(existing_item, "mapToScene", None)
                                if callable(map_to_scene):
                                    def scene_point(point):
                                        mapped = map_to_scene(QPointF(float(point[0]), float(point[1])))
                                        return (float(mapped.x()), float(mapped.y()))
                                    visual_source = scene_point(visual_source)
                                    visual_target = scene_point(visual_target)
                                    route_points_existing = tuple(
                                        scene_point(point) for point in route_points_existing
                                    )
                                existing_connection = connection_by_id.get(str(existing_id))
                                existing_routes.append(ExistingRoute(
                                    points=(
                                        tuple(visual_source),
                                        *route_points_existing,
                                        tuple(visual_target),
                                    ),
                                    source_endpoint_identity=(
                                        getattr(existing_connection, "source_endpoint", None)
                                        if existing_connection is not None else None
                                    ),
                                    target_endpoint_identity=(
                                        getattr(existing_connection, "target_endpoint", None)
                                        if existing_connection is not None else None
                                    ),
                                ))
                            except (TypeError, ValueError, RuntimeError):
                                # Stale or unsupported presentation geometry is
                                # ignored; it must never block electrical work.
                                continue
                    sync_metrics["existing_route_extraction_seconds"] = (
                        float(sync_metrics["existing_route_extraction_seconds"])
                        + perf_counter() - existing_routes_started
                    )
                    sync_metrics["automatic_route_count"] = int(sync_metrics["automatic_route_count"]) + 1
                    route_clearance = 8.0
                    clearance = 5.0
                    views_getter = getattr(self._scene, "views", None)
                    if callable(views_getter):
                        views = tuple(views_getter())
                        if views:
                            try:
                                scale = abs(float(views[0].transform().m11()))
                            except (AttributeError, TypeError, ValueError, RuntimeError):
                                scale = 1.0
                            if math.isfinite(scale) and scale > 1e-9:
                                route_clearance /= scale
                                clearance /= scale
                    route_started = perf_counter()
                    route = self._connection_router.route(
                        (source.x(), source.y()),
                        (target.x(), target.y()),
                        obstacles=obstacle_bounds,
                        existing_routes=existing_routes,
                        source_endpoint_identity=connection.source_endpoint,
                        target_endpoint_identity=connection.target_endpoint,
                        clearance=clearance,
                        route_clearance=route_clearance,
                    )
                    sync_metrics["route_search_seconds"] = (
                        float(sync_metrics["route_search_seconds"]) + perf_counter() - route_started
                    )
                    route_points = tuple(route.points[1:-1])
                elif connection.route.routing_mode == "orthogonal":
                    # Engineer-owned bends remain authored, but a rotated or
                    # mirrored endpoint can move away from the first/last
                    # authored bend. Add presentation-only elbow points so
                    # endpoint segments remain orthogonal without rewriting
                    # the engineer's persisted intermediate bends.
                    route_points = self._orthogonal_engineer_route_points(
                        source, target, route_points
                    )
                item = self._item_factory.create_connection(connection, source, target)
                item.setZValue(self._layer_z(connection.layer_order, self.CONNECTION_Z_VALUE))
                item.setOpacity(float(connection.layer_opacity))
                item.setVisible(bool(connection.layer_visible))
                item.set_visual_route(source, target, route_points, ownership=connection.route.ownership)
                self._apply_layer_lock_presentation(
                    item, connection.layer_id, connection.layer_locked
                )
                self._bind_route_edit_item(item)
                if callable(getattr(item, "set_visual_state", None)):
                    item.set_visual_state(VisualState.NORMAL)
                self._restore_connection_selection(connection, item)
                self._attach_realized_item(item)
                if previous_item is not None:
                    self._remove_realized(connection.connection_id)
                self._items[connection.connection_id] = (item,)
                self._render_signatures[connection.connection_id] = signature
                processed_connection_ids.add(str(connection.connection_id))
                self._clear_reported_diagnostic(connection.connection_id)
                sync_metrics["committed_connection_realizations"] = int(sync_metrics["committed_connection_realizations"]) + 1
            except Exception as exc:
                if item is not None:
                    self._unbind_route_edit_item(item)
                if previous_item is not None:
                    # The prior route belongs to an older projection signature.
                    # A failed replacement must never leave that geometry visible
                    # as though it represented the current committed connection.
                    # Retire it through the normal ownership-aware cleanup path;
                    # if cleanup is temporarily incomplete, _remove_realized
                    # keeps the hidden item tracked so a later sync can retry.
                    self._remove_realized(connection.connection_id)
                    # Do not let the failed projection reuse the retired item
                    # merely because its old signature still matches.
                    self._render_signatures.pop(connection.connection_id, None)
                self._record_connection_failure(
                    connection, "CONNECTION_REALIZATION_FAILED",
                    f"{type(exc).__name__}: {exc}"
                )

        # Phase-domain conductors are a separate physical overlay. They are
        # never inserted into the conventional SLD connection collection and
        # never participate in topology or route inference.
        if phase_domain_overlay is not None:
            # Equipment-terminal graph nodes must resolve to the exact
            # realized SLD terminal snap point. A symbol centre is never an
            # acceptable substitute for a missing/ambiguous terminal pin.
            phase_domain_positions = {
                node.node_id: (float(node.x), float(node.y))
                for node in phase_domain_overlay.nodes
            }
            realized_sld_items = {
                node_id: items[0]
                for node_id, items in self._items.items()
                if items and not node_id.startswith("phase-domain:")
            }
            for node in phase_domain_overlay.nodes:
                if not node.anchor_node_id:
                    continue
                render_id = f"phase-domain:node:{node.node_id}"
                try:
                    if node.anchor_equipment_id and node.terminal_role:
                        endpoint = SLDEndpoint(
                            kind=SLDEndpointKind.EQUIPMENT,
                            node_id=node.anchor_node_id,
                            equipment_id=node.anchor_equipment_id,
                            terminal_role=node.terminal_role,
                        )
                    elif node.anchor_bus_id and node.bus_attachment_id:
                        endpoint = SLDEndpoint(
                            kind=SLDEndpointKind.BUS,
                            node_id=node.anchor_node_id,
                            bus_id=node.anchor_bus_id,
                            attachment_id=node.bus_attachment_id,
                        )
                    else:
                        raise ValueError(
                            "Phase-domain node lacks a complete canonical equipment-terminal "
                            "or Bus-attachment identity."
                        )
                    position = self._endpoint_resolver.resolve(endpoint, realized_sld_items)
                    phase_domain_positions[node.node_id] = (
                        float(position.x()), float(position.y())
                    )
                    self._unsupported_connections.pop(render_id, None)
                except (KeyError, TypeError, ValueError, RuntimeError) as exc:
                    phase_domain_positions.pop(node.node_id, None)
                    self._unsupported_connections[render_id] = (
                        f"Canonical SLD endpoint pin could not be resolved: {type(exc).__name__}: {exc}"
                    )

            for segment in phase_domain_overlay.segments:
                render_id = f"phase-domain:connection:{segment.connection_id}"
                source_position = phase_domain_positions.get(segment.source_node_id)
                target_position = phase_domain_positions.get(segment.target_node_id)
                if source_position is None or target_position is None:
                    self._remove_realized(render_id)
                    self._unsupported_connections[render_id] = (
                        "Phase-domain segment withheld because one or both endpoint positions are unavailable."
                    )
                    continue
                try:
                    signature = repr((segment, source_position, target_position))
                    if self._render_signatures.get(render_id) == signature and render_id in self._items:
                        continue
                    self._remove_realized(render_id)
                    line = QGraphicsLineItem(
                        float(source_position[0]), float(source_position[1]),
                        float(target_position[0]), float(target_position[1]),
                    )
                    pen = QPen(QColor("#167d8d"))
                    pen.setWidthF(2.2)
                    pen.setStyle(
                        Qt.PenStyle.DashLine if segment.in_service
                        else Qt.PenStyle.DotLine
                    )
                    line.setPen(pen)
                    line.object_id = render_id
                    line.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, True)
                    line.setAcceptedMouseButtons(Qt.MouseButton.LeftButton)
                    line.setZValue(self._layer_z(0, self.CONNECTION_Z_VALUE + 0.15))
                    line.setToolTip(
                        f"Phase-domain {segment.conductor_role} · {segment.connection_kind} "
                        f"· Z={segment.impedance_ohm.real:g}+j{segment.impedance_ohm.imag:g} Ω"
                        + (f" · Source: {segment.source_reference}" if segment.source_reference else "")
                    )
                    self._attach_realized_item(line)
                    self._items[render_id] = (line,)
                    self._render_signatures[render_id] = signature
                    self._unsupported_connections.pop(render_id, None)
                except (TypeError, ValueError, RuntimeError) as exc:
                    self._unsupported_connections[render_id] = f"{type(exc).__name__}: {exc}"
            for node in phase_domain_overlay.nodes:
                render_id = f"phase-domain:node:{node.node_id}"
                position = phase_domain_positions.get(node.node_id)
                if position is None:
                    self._remove_realized(render_id)
                    continue
                try:
                    signature = repr((node, position))
                    if self._render_signatures.get(render_id) == signature and render_id in self._items:
                        continue
                    self._remove_realized(render_id)
                    marker = QGraphicsEllipseItem(
                        float(position[0]) - 4.0, float(position[1]) - 4.0, 8.0, 8.0
                    )
                    pen = QPen(QColor("#167d8d"))
                    pen.setWidthF(1.5)
                    marker.setPen(pen)
                    marker.setBrush(QBrush(QColor("#e7f4f5")))
                    marker.object_id = render_id
                    marker.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, True)
                    marker.setAcceptedMouseButtons(Qt.MouseButton.LeftButton)
                    marker.setZValue(self._layer_z(0, self.CONNECTION_Z_VALUE + 0.25))
                    marker.setToolTip(
                        f"Phase-domain node · {node.kind} · conductor {node.conductor_role}"
                        + (" · SLD terminal pin" if node.terminal_role else
                           " · SLD Bus anchor" if node.anchored else " · presentation layout")
                    )
                    self._attach_realized_item(marker)
                    self._items[render_id] = (marker,)
                    self._render_signatures[render_id] = signature
                    self._unsupported_connections.pop(render_id, None)
                except (TypeError, ValueError, RuntimeError) as exc:
                    self._unsupported_connections[render_id] = f"{type(exc).__name__}: {exc}"

        for connection in draft.connections:
            render_id = self._draft_render_id(connection.connection_id)
            try:
                # Resolve endpoint geometry before comparing signatures. A
                # draft node can move while the wire's endpoint identities stay
                # unchanged; geometry must therefore participate in the
                # reconciliation decision or the visible wire remains stale.
                layer = draft_layers.get(connection.layer_id)
                if layer is None and not draft.layers and connection.layer_id == "default":
                    # Preserve compatibility for legacy direct renderer callers.
                    layer = SimpleNamespace(layer_id="default", visible=True, unlocked=True, opacity=1.0, order=0, locked=False)
                if layer is None:
                    raise ValueError(f"Draft connection {connection.connection_id!r} references unknown SLD layer {connection.layer_id!r}.")
                source, source_id = self._resolve_draft_endpoint(connection.source, realized)
                target, target_id = self._resolve_draft_endpoint(connection.target, realized)
                signature = self._draft_connection_signature(
                    connection,
                    source_position=(source.x(), source.y()),
                    target_position=(target.x(), target.y()),
                    layer=layer,
                )
                if (
                    self._render_signatures.get(render_id) == signature
                    and render_id in self._items
                ):
                    self._restore_draft_connection_selection(
                        connection, self._items[render_id][0]
                    )
                    sync_metrics["draft_connection_reuses"] = int(sync_metrics["draft_connection_reuses"]) + 1
                    continue
                if render_id in self._items:
                    self._remove_realized(render_id)
                item = self._item_factory.create_draft_connection(
                    connection,
                    source,
                    target,
                    source_object_id=source_id,
                    target_object_id=target_id,
                )
                item.setZValue(self._layer_z(layer.order, self.CONNECTION_Z_VALUE))
                item.setOpacity(float(layer.opacity))
                item.setVisible(bool(layer.visible))
                self._apply_layer_lock_presentation(item, layer.layer_id, layer.locked)
                if callable(getattr(item, "set_visual_state", None)):
                    # Uncommitted Simple Wires are authoring previews, not committed Core
                    # connectivity. Keep them visibly distinct until commit.
                    item.set_visual_state(VisualState.PREVIEW)
                self._scene.addItem(item)
                self._restore_draft_connection_selection(connection, item)
                self._items[render_id] = (item,)
                self._render_signatures[render_id] = signature
                self._clear_reported_diagnostic(render_id)
                sync_metrics["draft_connection_realizations"] = int(sync_metrics["draft_connection_realizations"]) + 1
            except Exception as exc:
                # If endpoint resolution or recreation fails, do not leave a
                # previously realized wire at obsolete endpoint coordinates.
                if render_id in self._items:
                    self._remove_realized(render_id)
                self._record_draft_connection_failure(
                    connection,
                    "DRAFT_CONNECTION_REALIZATION_FAILED",
                    f"{type(exc).__name__}: {exc}",
                )

        # Annotation graphics are transient and derived from projected
        # Application read-model values plus persisted SLD presentation config.
        self._annotation_priorities = {
            self._annotation_render_id(annotation.block_id): int(annotation.priority)
            for annotation in committed.annotations
        }
        for annotation in committed.annotations:
            render_id = self._annotation_render_id(annotation.block_id)
            signature = self._annotation_signature(annotation)
            if self._render_signatures.get(render_id) == signature and render_id in self._items:
                sync_metrics["annotation_reuses"] = int(sync_metrics["annotation_reuses"]) + 1
                continue
            previous_items = self._items.get(render_id, ())
            previous_item = previous_items[0] if previous_items else None
            if (
                annotation.selection_kind == "terminal_block"
                and annotation.layout_identity
                and annotation.anchor_x is not None
                and annotation.anchor_y is not None
                and self._terminal_block_layout_handler is not None
            ):
                item = _TerminalBlockAnnotationItem(
                    annotation.text,
                    layout_identity=annotation.layout_identity,
                    anchor_x=annotation.anchor_x,
                    anchor_y=annotation.anchor_y,
                    on_commit=self._terminal_block_layout_handler,
                )
            else:
                item = QGraphicsTextItem(annotation.text)
                category = self._annotation_category(render_id)
                category_colors = {"study": "#3977B8", "live_measurement": "#21845B", "nameplate": "#A66A16", "terminal": "#65717E"}
                if category in category_colors:
                    item.setDefaultTextColor(QColor(category_colors[category]))
            if annotation.selection_kind is not None:
                # Terminal block/point labels represent stable Application
                # identities and participate in the canonical SelectTool hit path.
                item.object_id = annotation.block_id
                item.terminal_selection_kind = annotation.selection_kind
                item.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, True)
                item.setAcceptedMouseButtons(Qt.MouseButton.LeftButton)
            else:
                # Ordinary data labels remain click-through.
                item.setAcceptedMouseButtons(Qt.NoButton)
            item.setPos(float(annotation.x), float(annotation.y))
            self._annotation_base_positions[render_id] = (
                float(annotation.x), float(annotation.y)
            )
            item.setOpacity(float(annotation.layer_opacity))
            item.setVisible(bool(annotation.visible) and bool(annotation.layer_visible) and self._zoom_level >= self._annotation_min_zoom)
            item.setZValue(self._layer_z(annotation.layer_order, self.ANNOTATION_Z_VALUE))
            self._apply_layer_lock_presentation(
                item, annotation.layer_id, annotation.layer_locked
            )
            self._attach_realized_item(item)
            if previous_item is not None:
                self._remove_realized(render_id)
            self._annotation_priorities[render_id] = int(annotation.priority)
            self._annotation_base_visibility[render_id] = bool(annotation.visible) and bool(annotation.layer_visible)
            self._items[render_id] = (item,)
            self._render_signatures[render_id] = signature
            sync_metrics["annotation_realizations"] = int(sync_metrics["annotation_realizations"]) + 1

        annotation_reflow_started = perf_counter()
        annotation_node_ids = {node.node_id for node in committed.nodes}
        annotation_node_ids.update(self._draft_render_id(node.draft_id) for node in draft.nodes)
        annotation_owners = {
            self._annotation_render_id(annotation.block_id): annotation.node_id
            for annotation in committed.annotations
        }
        annotation_wire_ids = {connection.connection_id for connection in committed.connections}
        annotation_wire_ids.update(
            self._draft_render_id(connection.connection_id) for connection in draft.connections
        )
        if phase_domain_overlay is not None:
            annotation_wire_ids.update(
                f"phase-domain:connection:{segment.connection_id}"
                for segment in phase_domain_overlay.segments
            )
        self._annotation_layout_context = (
            realized, annotation_node_ids, annotation_owners, annotation_wire_ids
        )
        self._reflow_annotation_layout()
        sync_metrics["annotation_reflow_seconds"] = max(0.0, perf_counter() - annotation_reflow_started)
        if self._selection_manager is not None:
            reconcile_selection = getattr(self._selection_manager, "sync_graphics", None)
            if callable(reconcile_selection):
                reconcile_selection(scene=self._scene)
        self._refresh_signal_provenance_items()
        self._refresh_transient_playback_items()
        sync_metrics["realized_item_count"] = len(self._items)
        sync_metrics["synchronize_seconds"] = max(0.0, perf_counter() - sync_started)
        self._last_sync_metrics = sync_metrics

    def _viewport_scene_bounds(self) -> Any | None:
        """Return the current visible scene rectangle without changing navigation."""
        controller = self._navigation_controller
        get_view = getattr(controller, "get_view", None)
        view = get_view() if callable(get_view) else None
        viewport_method = getattr(view, "viewport", None)
        map_to_scene = getattr(view, "mapToScene", None)
        if not callable(viewport_method) or not callable(map_to_scene):
            return None
        viewport = viewport_method()
        rect_method = getattr(viewport, "rect", None)
        if not callable(rect_method):
            return None
        try:
            mapped = map_to_scene(rect_method())
            bounds_method = getattr(mapped, "boundingRect", None)
            return bounds_method() if callable(bounds_method) else None
        except (RuntimeError, TypeError, ValueError):
            return None

    def _reflow_annotation_layout(self) -> None:
        """Keep visible labels clear of scene obstacles and fully inside the viewport.

        Any edge adjustment is transient graphics positioning only. The authored
        annotation coordinates remain the reset point and are never persisted by
        this layout pass.
        """
        context = self._annotation_layout_context
        if context is None:
            self._sync_annotation_legend()
            return
        realized_nodes, node_render_ids, annotation_owners, wire_render_ids = context
        node_bounds = {}
        for node_id in sorted(node_render_ids):
            node = realized_nodes.get(node_id)
            if node is None or not node.isVisible():
                continue
            node_bounds[node_id] = node.sceneBoundingRect().adjusted(-4.0, -3.0, 4.0, 3.0)
        wire_bounds = []
        for wire_id in sorted(wire_render_ids):
            items = self._items.get(wire_id, ())
            wire = items[0] if items else None
            if wire is None or not wire.isVisible():
                continue
            wire_bounds.append(wire.sceneBoundingRect().adjusted(-4.0, -4.0, 4.0, 4.0))
        placed_annotation_bounds = []
        viewport_bounds = self._viewport_scene_bounds()
        viewport_margin = 6.0 / max(self._zoom_level, 0.01)
        if viewport_bounds is not None:
            viewport_bounds = viewport_bounds.adjusted(
                viewport_margin, viewport_margin, -viewport_margin, -viewport_margin
            )
        candidates = sorted(
            self._annotation_priorities,
            key=lambda render_id: (self._annotation_priorities[render_id], render_id),
        )
        for render_id in candidates:
            items = self._items.get(render_id, ())
            if not items:
                continue
            item = items[0]
            if item is None:
                continue
            base_visible = self._annotation_base_visibility.get(render_id, False)
            category_visible = self._annotation_category_visibility.get(self._annotation_category(render_id), True)
            if (
                not base_visible
                or not category_visible
                or self._zoom_level < self._annotation_min_zoom
                or self._annotation_priorities[render_id] > self._annotation_density_max_priority
            ):
                item.setScale(1.0)
                item.setVisible(False)
                continue
            item.setVisible(True)
            owner_id = annotation_owners.get(render_id)
            occupied = [bounds for node_id, bounds in node_bounds.items() if node_id != owner_id]
            occupied.extend(wire_bounds)
            occupied.extend(placed_annotation_bounds)
            base_position = self._annotation_base_positions.get(render_id)
            if base_position is None:
                current = item.pos()
                base_position = (float(current.x()), float(current.y()))
                self._annotation_base_positions[render_id] = base_position
            placed = False
            # Keep authored coordinates as the first choice, then try a small,
            # deterministic set of renderer-only positions around the label.
            # This is especially important when several independent data
            # channels and nameplate/study overlays belong to one SLD node.
            can_translate = getattr(item, "terminal_selection_kind", None) is None
            for scale in (1.0, 0.9, 0.8, 0.7, 0.6):
                item.setScale(scale)
                item.setPos(*base_position)
                base_bounds = item.sceneBoundingRect().adjusted(-4.0, -3.0, 4.0, 3.0)
                width = max(1.0, base_bounds.width())
                height = max(1.0, base_bounds.height())
                if can_translate:
                    offsets = (
                        (0.0, 0.0),
                        (0.0, height + 8.0),
                        (0.0, -(height + 8.0)),
                        (width + 10.0, 0.0),
                        (-(width + 10.0), 0.0),
                        (width + 10.0, height + 8.0),
                        (-(width + 10.0), height + 8.0),
                        (width + 10.0, -(height + 8.0)),
                        (-(width + 10.0), -(height + 8.0)),
                    )
                else:
                    # Selectable terminal-block labels have a drag-to-commit
                    # contract. They must remain at the authored position.
                    offsets = ((0.0, 0.0),)
                for offset_x, offset_y in offsets:
                    item.setPos(base_position[0] + offset_x, base_position[1] + offset_y)
                    bounds = item.sceneBoundingRect().adjusted(-4.0, -3.0, 4.0, 3.0)
                    if viewport_bounds is not None and can_translate:
                        dx = 0.0
                        dy = 0.0
                        if bounds.left() < viewport_bounds.left():
                            dx = viewport_bounds.left() - bounds.left()
                        elif bounds.right() > viewport_bounds.right():
                            dx = viewport_bounds.right() - bounds.right()
                        if bounds.top() < viewport_bounds.top():
                            dy = viewport_bounds.top() - bounds.top()
                        elif bounds.bottom() > viewport_bounds.bottom():
                            dy = viewport_bounds.bottom() - bounds.bottom()
                        if dx or dy:
                            item.moveBy(dx, dy)
                            bounds = item.sceneBoundingRect().adjusted(-4.0, -3.0, 4.0, 3.0)
                    inside_viewport = viewport_bounds is None or viewport_bounds.contains(bounds)
                    if inside_viewport and not any(bounds.intersects(other) for other in occupied):
                        placed_annotation_bounds.append(bounds)
                        placed = True
                        break
                if placed:
                    break
            if not placed:
                item.setScale(1.0)
                item.setPos(*base_position)
                item.setVisible(False)
        self._sync_annotation_legend()

    @staticmethod
    def _annotation_render_id(block_id: str) -> str:
        return f"annotation:{block_id}"

    @staticmethod
    def _annotation_signature(annotation: SLDCanvasAnnotation) -> str:
        return repr((
            annotation.block_id, annotation.node_id, annotation.x, annotation.y,
            annotation.text, annotation.visible, annotation.layer_id,
            annotation.layer_visible, annotation.layer_opacity, annotation.layer_order,
            annotation.layer_locked, annotation.priority, annotation.selection_kind,
            annotation.layout_identity, annotation.anchor_x, annotation.anchor_y,
        ))

    @staticmethod
    def _draft_render_id(identity: str) -> str:
        return f"draft:{identity}"

    @staticmethod
    def _draft_node_signature(node: DraftSLDCanvasNode, layer: Any | None = None) -> str:
        layer_signature = None if layer is None else (
            layer.layer_id, layer.visible, layer.opacity, layer.order, layer.locked
        )
        return repr((node.draft_id, node.equipment_type, node.display_name, node.x, node.y,
                     node.rotation, node.terminal_roles, node.presentation, node.validation_state,
                     node.layer_id, layer_signature))

    @staticmethod
    def _draft_connection_signature(
        connection: DraftSLDCanvasConnection,
        *,
        source_position: tuple[float, float],
        target_position: tuple[float, float],
        layer: Any | None = None,
    ) -> str:
        layer_signature = None if layer is None else (
            layer.layer_id, layer.visible, layer.opacity, layer.order, layer.locked
        )
        return repr((
            connection.connection_id,
            connection.source,
            connection.target,
            source_position,
            target_position,
            connection.connection_kind,
            connection.route,
            connection.validation_state,
            connection.layer_id,
            layer_signature,
        ))

    def _resolve_draft_endpoint(self, endpoint: Any, realized: dict[str, Any]) -> tuple[QPointF, str]:
        """Resolve Draft/Core endpoint identity through already-realized presentation items."""
        if getattr(endpoint, "is_terminal", False):
            if getattr(endpoint, "scope", "draft") == "draft":
                render_id = self._draft_render_id(str(endpoint.object_id))
                item = realized.get(render_id)
                if item is None:
                    raise KeyError(f"No realized draft item for {endpoint.object_id!r}")
                candidates = tuple(getattr(item, "snap_points", lambda: ())())
                matches = tuple(
                    candidate for candidate in candidates
                    if str(candidate.get("draft_id")) == str(endpoint.object_id)
                    and str(candidate.get("draft_terminal_role")) == str(endpoint.terminal_role)
                )
                object_id = str(endpoint.object_id)
            else:
                object_id = str(endpoint.object_id)
                item = next((value for value in realized.values()
                             if str(getattr(value, "object_id", "")) == object_id), None)
                if item is None:
                    raise KeyError(f"No realized Core item for {object_id!r}")
                candidates = tuple(getattr(item, "snap_points", lambda: ())())
                matches = tuple(
                    candidate for candidate in candidates
                    if str(candidate.get("object_id")) == object_id
                    and str(candidate.get("terminal_name")) == str(endpoint.terminal_role)
                )
        elif getattr(endpoint, "is_bus", False):
            object_id = str(endpoint.object_id)
            item = next((value for value in realized.values()
                         if str(getattr(value, "object_id", "")) == object_id), None)
            if item is None:
                raise KeyError(f"No realized Bus item for {object_id!r}")
            candidates = tuple(getattr(item, "snap_points", lambda: ())())
            matches = tuple(
                candidate for candidate in candidates
                if str(candidate.get("bus_id")) == object_id
                and str(candidate.get("attachment_id")) == str(endpoint.attachment_id)
            )
        else:
            raise TypeError(f"Unsupported draft endpoint: {endpoint!r}")
        if len(matches) != 1:
            raise ValueError(f"Endpoint {endpoint.to_dict()!r} resolved to {len(matches)} presentation candidates")
        position = matches[0].get("position")
        if position is None:
            raise ValueError("Resolved endpoint has no scene position")
        return QPointF(float(position.x()), float(position.y())), object_id

    def _record_diagnostic(self, identity: str, diagnostic: RenderDiagnostic) -> None:
        """Keep active diagnostics visible while reporting each unchanged failure once."""
        self._render_diagnostics = (*self._render_diagnostics, diagnostic)
        key = (
            diagnostic.category,
            diagnostic.node_id,
            diagnostic.connection_id or "",
            diagnostic.code,
            diagnostic.message,
        )
        if self._reported_diagnostics.get(identity) == key:
            return
        self._reported_diagnostics[identity] = key
        if self._diagnostic_sink is not None:
            self._diagnostic_sink(diagnostic)

    def _clear_reported_diagnostic(self, identity: str) -> None:
        self._reported_diagnostics.pop(identity, None)

    def _record_draft_connection_failure(self, connection: Any, code: str, message: str) -> None:
        render_id = self._draft_render_id(connection.connection_id)
        self._unsupported_connections[render_id] = message
        source_identity = getattr(connection.source, "object_id", None)
        target_identity = (
            str(source_identity).strip()
            if isinstance(source_identity, str) and source_identity.strip()
            else None
        )
        diagnostic = RenderDiagnostic(
            node_id=render_id,
            equipment_id=None,
            equipment_type=None,
            symbol_id=None,
            requested_presentation=None,
            category="draft_connection_realization",
            message=message,
            connection_id=connection.connection_id,
            code=code,
            target_identity=target_identity,
        )
        self._record_diagnostic(render_id, diagnostic)

    def _record_connection_failure(self, connection: Any, code: str, message: str) -> None:
        """Keep failed connection realization observable through RenderDiagnostic."""
        self._unsupported_connections[connection.connection_id] = message
        source_endpoint = getattr(connection, "source_endpoint", None)
        endpoint_identity = (
            getattr(source_endpoint, "equipment_id", None)
            or getattr(source_endpoint, "bus_id", None)
        )
        target_identity = (
            str(endpoint_identity).strip()
            if isinstance(endpoint_identity, str) and endpoint_identity.strip()
            else None
        )
        diagnostic = RenderDiagnostic(
            node_id=connection.source_node_id,
            equipment_id=None,
            equipment_type=None,
            symbol_id=None,
            requested_presentation=None,
            category="connection_realization",
            message=message,
            connection_id=connection.connection_id,
            code=code,
            target_identity=target_identity,
        )
        self._record_diagnostic(connection.connection_id, diagnostic)

    def _create_degraded_realization(self, node: Any, message: str, code: str) -> Any:
        """Create a visible/selectable presentation fallback without Core mutation."""
        item = QGraphicsRectItem(-70.0, -34.0, 140.0, 68.0)
        item.object_id = node.equipment_id or node.node_id
        item.node_id = node.node_id
        item.setToolTip(
            f"Unsupported presentation [{code}]\n"
            f"node={node.node_id} equipment={item.object_id}\n{message}"
        )
        text = QGraphicsTextItem(f"Unsupported Symbol\n{item.object_id}", item)
        text.setPos(-62.0, -24.0)
        item.setPos(float(node.x), float(node.y))
        return item

    @staticmethod
    def _node_failure_code(node: Any, exc: Exception) -> str:
        """Classify node realization failures without hiding the underlying error."""
        message = str(exc)
        if node.equipment_id is None:
            return "MISSING_EQUIPMENT_ID"
        if "absent from Application read state" in message or "identity does not match" in message:
            return "EQUIPMENT_READ_MODEL_NOT_FOUND"
        return "PRESENTATION_REALIZATION_FAILED"

    @staticmethod
    def _node_signature(node: Any) -> str:
        presentation = getattr(node.presentation, "to_dict", lambda: None)()
        properties = tuple(sorted((str(key), repr(value)) for key, value in node.properties.items()))
        read_model = node.read_model
        read_model_signature = None if read_model is None else (
            read_model.object_id,
            read_model.element_type,
            tuple(sorted((str(key), str(value)) for key, value in read_model.labels.items())),
            tuple(read_model.connectivity_refs),
            tuple(sorted((str(key), repr(value)) for key, value in read_model.attributes.items())),
            repr(read_model.engineering_parameters),
        )
        return repr((
            node.node_id, node.equipment_id, node.x, node.y,
            presentation, properties, read_model_signature,
            node.layer_id, node.layer_visible, node.layer_opacity, node.layer_order, node.layer_locked,
        ))

    @staticmethod
    def _orthogonal_engineer_route_points(
        source: QPointF,
        target: QPointF,
        points: tuple[tuple[float, float], ...],
    ) -> tuple[tuple[float, float], ...]:
        """Keep engineer-authored orthogonal routes orthogonal after endpoint motion.

        Only endpoint doglegs are synthesized. Existing intermediate bends
        remain unchanged and persisted route ownership/geometry is untouched.
        """
        source_point = (float(source.x()), float(source.y()))
        target_point = (float(target.x()), float(target.y()))
        authored = tuple((float(x), float(y)) for x, y in points)
        if not authored:
            if source_point[0] != target_point[0] and source_point[1] != target_point[1]:
                return ((target_point[0], source_point[1]),)
            return ()

        effective: list[tuple[float, float]] = []
        first = authored[0]
        if source_point[0] != first[0] and source_point[1] != first[1]:
            effective.append((first[0], source_point[1]))
        effective.extend(authored)
        last = authored[-1]
        if last[0] != target_point[0] and last[1] != target_point[1]:
            effective.append((target_point[0], last[1]))

        # Avoid zero-length segments when a synthesized elbow coincides with
        # an authored point or an endpoint.
        normalized: list[tuple[float, float]] = []
        for point in effective:
            if point != source_point and (not normalized or point != normalized[-1]):
                normalized.append(point)
        while normalized and normalized[-1] == target_point:
            normalized.pop()
        return tuple(normalized)

    @staticmethod
    def _connection_signature(
        connection: Any,
        node_by_id: dict[str, Any] | None = None,
        *,
        source_position: tuple[float, float] | None = None,
        target_position: tuple[float, float] | None = None,
    ) -> str:
        route = getattr(connection.route, "to_dict", lambda: None)()
        properties = tuple(sorted((str(key), repr(value)) for key, value in connection.properties.items()))
        source_node = None if node_by_id is None else node_by_id.get(connection.source_node_id)
        target_node = None if node_by_id is None else node_by_id.get(connection.target_node_id)
        node_geometry = (
            getattr(source_node, "x", None), getattr(source_node, "y", None),
            getattr(target_node, "x", None), getattr(target_node, "y", None),
        )
        # Terminal positions are presentation geometry resolved from the
        # current realized items. Include them independently of node centres
        # so rotation/reflection triggers connection reprojection.
        endpoint_geometry = (source_position, target_position)
        return repr((
            connection.connection_id, connection.source_node_id,
            connection.target_node_id, node_geometry, endpoint_geometry,
            connection.source_endpoint, connection.target_endpoint,
            connection.connection_kind, connection.presentation_owner,
            connection.projection_source, route, properties,
            connection.layer_id, connection.layer_visible, connection.layer_opacity,
            connection.layer_order, connection.layer_locked,
        ))

    @staticmethod
    def _apply_layer_lock_presentation(item: Any, layer_id: str, locked: bool) -> None:
        """Expose lock identity on realized graphics without disabling inspection."""
        normalized_layer = str(layer_id).strip()
        if not normalized_layer:
            raise ValueError("SLD graphics lock metadata requires a layer identity.")
        item.gridforge_layer_id = normalized_layer
        item.gridforge_layer_locked = bool(locked)
        tooltip_getter = getattr(item, "toolTip", None)
        tooltip_setter = getattr(item, "setToolTip", None)
        if not callable(tooltip_setter):
            return
        current_tooltip = str(tooltip_getter()) if callable(tooltip_getter) else ""
        previous_lock_tooltip = getattr(item, "_gridforge_lock_tooltip", None)
        base_tooltip = getattr(item, "_gridforge_base_tooltip", None)
        if base_tooltip is None or (
            previous_lock_tooltip is not None
            and current_tooltip != previous_lock_tooltip
        ):
            base_tooltip = current_tooltip
            item._gridforge_base_tooltip = base_tooltip
        if locked:
            prefix = f"🔒 Locked SLD layer: {normalized_layer}. Unlock this layer to edit."
            composed_tooltip = f"{prefix}\n{base_tooltip}" if base_tooltip else prefix
            tooltip_setter(composed_tooltip)
            item._gridforge_lock_tooltip = composed_tooltip
            badge = getattr(item, "_gridforge_lock_badge", None)
            if badge is None:
                badge = QGraphicsTextItem("🔒")
                badge.setParentItem(item)
                badge.setAcceptedMouseButtons(Qt.NoButton)
                badge.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, False)
                badge.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, False)
                # Keep the lock state legible at low layer opacity. Visibility still
                # inherits from the parent, so a hidden layer hides its badge.
                badge.setFlag(
                    QGraphicsItem.GraphicsItemFlag.ItemIgnoresParentOpacity, True
                )
                badge.setZValue(1000.0)
                badge.setToolTip(prefix)
                item._gridforge_lock_badge = badge
            bounds = item.boundingRect()
            badge_bounds = badge.boundingRect()
            badge.setPos(
                float(bounds.right()) - float(badge_bounds.width()),
                float(bounds.top()),
            )
        else:
            tooltip_setter(base_tooltip)
            item._gridforge_lock_tooltip = None
            badge = getattr(item, "_gridforge_lock_badge", None)
            if badge is not None:
                scene_getter = getattr(badge, "scene", None)
                scene = scene_getter() if callable(scene_getter) else None
                if scene is not None:
                    scene.removeItem(badge)
                badge.setParentItem(None)
                delattr(item, "_gridforge_lock_badge")

        # Terminal-block labels are selectable for inspection but must not
        # retain Qt's independent drag path when their owning layer is locked.
        set_flag = getattr(item, "setFlag", None)
        if callable(set_flag) and hasattr(item, "_layout_identity"):
            set_flag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, not bool(locked))

    def _attach_realized_item(self, item: Any, *, register_snap: bool = False) -> None:
        """Attach a transient item atomically with its optional snap registration.

        If registration fails after scene insertion, roll back both presentation
        resources before propagating the failure to the caller.
        """
        self._scene.addItem(item)
        try:
            if self._selection_manager is not None:
                register_selection_item = getattr(self._selection_manager, "register_item", None)
                if callable(register_selection_item):
                    register_selection_item(item)
            if (
                register_snap
                and self._snap_system is not None
                and callable(getattr(item, "snap_points", None))
            ):
                self._snap_system.register_item(item)
        except Exception:
            try:
                if self._selection_manager is not None:
                    unregister_selection_item = getattr(self._selection_manager, "unregister_item", None)
                    if callable(unregister_selection_item):
                        unregister_selection_item(item)
            except Exception:
                _LOGGER.exception("Failed to roll back selection lookup registration")
            try:
                self._snap_system.unregister_item(item)
            except Exception:
                # Preserve the attachment failure; scene rollback still matters.
                pass
            finally:
                if item.scene() is self._scene:
                    self._scene.removeItem(item)
            raise

    def _restore_retained_realization(self, item: Any, *, register_snap: bool) -> None:
        """Restore scene and interaction indexes before reusing a retained item."""
        if item is None:
            raise ValueError("A retained SLD realization must not be None.")
        scene_getter = getattr(item, "scene", None)
        if not callable(scene_getter) or scene_getter() is not self._scene:
            self._attach_realized_item(item, register_snap=register_snap)
            return

        if self._selection_manager is not None:
            register_selection_item = getattr(
                self._selection_manager, "register_item", None
            )
            if callable(register_selection_item):
                register_selection_item(item)

        if (
            register_snap
            and self._snap_system is not None
            and callable(getattr(item, "snap_points", None))
        ):
            registered_items = getattr(self._snap_system, "registered_items", ())
            if not any(candidate is item for candidate in registered_items):
                self._snap_system.register_item(item)

    def _remove_realized(self, item_id: str) -> None:
        """Remove one realization without dropping ownership before cleanup succeeds."""
        items = self._items.get(item_id, ())
        retained: list[Any] = []
        for item in items:
            cleanup_failed = False
            # Retire the presentation from interaction before unregistering
            # external indexes. If snap cleanup fails, generic candidate
            # discovery still filters this detached item by visibility.
            try:
                if item is not None:
                    set_visible = getattr(item, "setVisible", None)
                    if callable(set_visible):
                        set_visible(False)
            except (RuntimeError, ReferenceError):
                pass
            except Exception:
                cleanup_failed = True
                _LOGGER.exception(
                    "Failed to deactivate SLD snap presentation for item %s",
                    item_id,
                )

            try:
                self._unbind_route_edit_item(item)
            except (RuntimeError, ReferenceError):
                # A deleted Qt wrapper cannot retain a live callback target.
                pass
            except Exception:
                cleanup_failed = True
                _LOGGER.exception("Failed to unbind route-edit callback for SLD item %s", item_id)

            try:
                if self._selection_manager is not None:
                    unregister_selection_item = getattr(
                        self._selection_manager, "unregister_item", None
                    )
                    if callable(unregister_selection_item):
                        # Equipment terminal markers are selectable child
                        # QGraphicsItems. SelectionManager may have indexed a
                        # child after terminal inspection even though the
                        # renderer registers only the owning EquipmentItem.
                        # Unregister every renderer-owned child before the
                        # parent leaves the scene so no stale Qt wrapper stays
                        # reachable through the identity lookup.
                        selection_items = [item]
                        terminal_markers = getattr(item, "terminal_markers", ())
                        if isinstance(terminal_markers, (tuple, list)):
                            selection_items.extend(terminal_markers)
                        for selection_item in selection_items:
                            try:
                                unregister_selection_item(selection_item)
                            except (RuntimeError, ReferenceError):
                                pass
                            except Exception:
                                cleanup_failed = True
                                _LOGGER.exception(
                                    "Failed to unregister selection lookup item for SLD item %s",
                                    item_id,
                                )
            except (RuntimeError, ReferenceError):
                pass
            except Exception:
                cleanup_failed = True
                _LOGGER.exception("Failed to unregister selection lookup item for SLD item %s", item_id)

            try:
                if self._snap_system is not None and callable(getattr(self._snap_system, "unregister_item", None)):
                    self._snap_system.unregister_item(item)
            except (RuntimeError, ReferenceError):
                pass
            except Exception:
                cleanup_failed = True
                _LOGGER.exception("Failed to unregister snap candidate for SLD item %s", item_id)

            try:
                if item is not None:
                    scene = item.scene()
                    if scene is self._scene:
                        self._scene.removeItem(item)
                    elif scene is not None:
                        cleanup_failed = True
                selection_overlays = getattr(self, "_selection_outline_overlays", None)
                if isinstance(selection_overlays, dict):
                    selection_overlays.pop(id(item), None)
            except (RuntimeError, ReferenceError):
                # The C++ graphics object is already gone; there is no scene item to retry.
                pass
            except Exception:
                cleanup_failed = True
                _LOGGER.exception("Failed to remove SLD graphics item %s from scene", item_id)

            if cleanup_failed:
                retained.append(item)

        if retained:
            # Keep the exact objects reachable so a later synchronize()/clear()
            # can retry unregister/detach operations that failed transiently.
            self._items[item_id] = retained
            return

        self._items.pop(item_id, None)
        self._render_signatures.pop(item_id, None)
        self._annotation_base_visibility.pop(item_id, None)
        self._annotation_base_positions.pop(item_id, None)
        self._annotation_priorities.pop(item_id, None)
        self._degraded_diagnostics.pop(item_id, None)
        self._clear_reported_diagnostic(item_id)
        self._degraded_node_ids.discard(item_id)

    def clear(self) -> None:
        """Clear every tracked realization even if individual cleanup steps fail."""
        self.clear_instrumentation_highlight()
        self._clear_signal_provenance_items()
        self._transient_playback_frame = None
        self._refresh_transient_playback_items()
        self._instrumentation_connection_metadata.clear()
        self._connection_label_signal_ids.clear()
        if self._annotation_legend_item is not None:
            if self._annotation_legend_item.scene() is self._scene:
                self._scene.removeItem(self._annotation_legend_item)
            self._annotation_legend_item = None
        for item_id in tuple(self._items):
            self._remove_realized(item_id)
        if self._snap_system is not None and callable(getattr(self._snap_system, "clear_candidates", None)):
            try:
                self._snap_system.clear_candidates()
            except Exception:
                _LOGGER.exception("Failed to clear SLD snap candidates")
        self._render_signatures.clear()
        self._annotation_base_visibility.clear()
        self._annotation_base_positions.clear()
        self._annotation_layout_context = None
        self._annotation_priorities.clear()
        self._degraded_node_ids.clear()
        self._degraded_diagnostics.clear()
        self._reported_diagnostics.clear()
        self._unsupported_presentations.clear()
        self._unsupported_connections.clear()
        self._render_diagnostics = ()

    def dispose(self) -> None:
        self._unbind_navigation_controller()
        self.clear()
        self._unbind_route_edit_controller()
        self._terminal_block_layout_handler = None


__all__ = ["RenderDiagnostic", "SLDCanvasRenderSystem"]
