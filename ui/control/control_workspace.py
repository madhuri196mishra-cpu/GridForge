"""First-class Control/Ladder engineering workspace.

Author: Subhendu Mishra

The workspace owns UI selection/tool state only. Persistent Control state is
projected from the Application read model and mutated only by Application
commands.
"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from core.application.control_signal_mapping import ControlSignalResolutionError
from core.application.commands.control_commands import (
    AddLadderRung,
    MoveLadderRung,
    RemoveControlComponent,
    RemoveLadderRung,
    SetLadderRungEnabled,
)
from ui.core.qt import QGraphicsView, QVBoxLayout, QWidget, Qt
from ui.canvas.control_canvas import ControlCanvas
from .control_tool_palette import ControlToolDescriptor, ControlToolRegistry
from .control_inspector import ControlInspector
from .control_status_bar import ControlStatusBar
from .control_toolbar import ControlToolbar
from .ladder.ladder_interaction import LadderInteraction
from ui.events.control_update_coordinator import ControlUpdateCoordinator
from ui.core.selection_manager import SelectionManager


class _LadderView(QGraphicsView):
    def __init__(self, *, interaction: LadderInteraction, scene: ControlCanvas, parent: QWidget | None = None) -> None:
        super().__init__(scene, parent)
        self.setObjectName("ControlLadderView")
        self._interaction = interaction
        self.setMouseTracking(True)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)

    def mouseMoveEvent(self, event) -> None:
        point = self.mapToScene(event.position().toPoint())
        self._interaction.preview(point.x(), point.y())
        super().mouseMoveEvent(event)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        scene = self.scene()
        if scene is not None and scene.items():
            self.fitInView(scene.sceneRect(), Qt.KeepAspectRatio)

    def mousePressEvent(self, event) -> None:
        if event.button() == 1:
            point = self.mapToScene(event.position().toPoint())
            if self._interaction.active_tool is not None:
                self._interaction.place(point.x(), point.y())
            else:
                self._interaction.select_at(point.x(), point.y())
            return
        super().mousePressEvent(event)


class ControlWorkspace(QWidget):
    """Engineer-facing Control workspace assembled from one Application boundary."""

    workspace_id = "control"

    def __init__(self, *, application: Any, controller: Any = None, selection_manager: SelectionManager | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        if application is None:
            raise ValueError("application is required.")
        self._disposed = False
        self._application = application
        self._controller = controller
        if selection_manager is None:
            raise ValueError("ControlWorkspace requires the canonical SelectionManager.")
        self._selection_manager = selection_manager
        self._canvas = ControlCanvas()
        self._inspector = ControlInspector(application=application)
        self._status = ControlStatusBar()
        self._toolbar = ControlToolbar(
            application=application,
            on_add_rung=self._add_rung,
            on_remove_rung=self._remove_selected_rung,
            on_remove_component=self._remove_selected_component,
            on_toggle_rung=self._toggle_selected_rung,
            on_move_rung_up=self._move_selected_rung_up,
            on_cancel_tool=self._interaction_cancel,
            on_execute_cycle=self._execute_cycle,
        )
        self._interaction = LadderInteraction(
            application=application,
            canvas=self._canvas,
            on_rung_selected=self._on_rung_selected,
            on_component_selected=self._on_component_selected,
            on_connection_selected=self._on_connection_selected,
            on_status=self._status.set_status,
            selection_manager=selection_manager,
        )
        self._tool_registry = ControlToolRegistry.create_default(application=application)
        self._view = _LadderView(interaction=self._interaction, scene=self._canvas)
        self._coordinator = ControlUpdateCoordinator(
            application=application,
            canvas=self._canvas,
            canvas_refresh=self._presentation_refresh,
        )
        self._inspector.setMinimumWidth(280)
        self._inspector.setMaximumWidth(420)
        self._view.setMinimumWidth(500)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._toolbar, 0)
        root.addWidget(self._view, 1)
        # ControlEditor owns the visible ToolShelf; this workspace retains only
        # registry metadata and activation, not a second tool-presentation widget.

        self.refresh()
        self._selection_manager.selection_changed.connect(self._on_canonical_selection)

    @property
    def update_coordinator(self) -> ControlUpdateCoordinator:
        """Return the single coordinator registered with the central UI boundary."""
        return self._coordinator

    @property
    def canvas(self) -> ControlCanvas:
        return self._canvas

    @property
    def selected_rung_id(self) -> str | None:
        return self._interaction.selected_rung_id

    @property
    def active_tool_id(self) -> str | None:
        return getattr(self._interaction.active_tool, "tool_id", None)

    @property
    def editor_canvas(self) -> QWidget:
        """Return the complete Control editor surface, including its toolbar."""
        return self

    @property
    def editor_inspector(self) -> QWidget:
        return self._inspector

    @property
    def editor_status(self) -> QWidget:
        return self._status

    @property
    def tool_definitions(self):
        """Canonical ToolDefinitions supplied to the visible Control ToolShelf."""
        return self._tool_registry.definitions()

    def activate_tool_id(self, tool_id: str) -> None:
        """Activate a Control tool by its canonical ToolDefinition ID."""
        descriptor = next(
            (item for item in self._tool_registry.descriptors() if item.tool_id == str(tool_id)),
            None,
        )
        if descriptor is None:
            raise KeyError(f"Unknown Control tool: {tool_id!r}")
        self._tool_selected(descriptor)

    def refresh(self) -> None:
        self._coordinator.refresh_current()

    def _interaction_cancel(self) -> None:
        self._interaction.cancel()
        self._status.set_status("Control tool cancelled.")

    def _execute_command(self, command: Any, success_message: str) -> None:
        try:
            result = self._application.execute(command)
        except (RuntimeError, ValueError) as exc:
            self._status.set_status(f"Control command rejected: {exc}")
            return
        if getattr(result, "success", True):
            self._status.set_status(success_message)
        else:
            self._status.set_status(
                str(getattr(result, "message", None) or "Control command failed.")
            )

    def _add_rung(self) -> None:
        try:
            model = self._application.read_control()
        except RuntimeError as exc:
            self._status.set_status(f"Cannot add a rung: {exc}")
            return
        rung_id = f"ladder-rung-{uuid4().hex[:10]}"
        self._execute_command(
            AddLadderRung(rung_id=rung_id, order=len(model.rungs)),
            f"Created Ladder rung {rung_id}.",
        )

    def _remove_selected_rung(self) -> None:
        rung_id = self._interaction.selected_rung_id
        if rung_id is None:
            self._status.set_status("Select a Ladder rung before removing it.")
            return
        self._execute_command(
            RemoveLadderRung(rung_id=rung_id),
            f"Removed Ladder rung {rung_id}.",
        )

    def _remove_selected_component(self) -> None:
        component_id = self._interaction.selected_component_id
        if component_id is None:
            self._status.set_status("Select a Ladder component before removing it.")
            return
        self._execute_command(
            RemoveControlComponent(component_id=component_id),
            f"Removed Ladder component {component_id}.",
        )

    def _toggle_selected_rung(self) -> None:
        rung_id = self._interaction.selected_rung_id
        if rung_id is None:
            self._status.set_status("Select a Ladder rung before changing its state.")
            return
        try:
            model = self._application.read_control()
        except RuntimeError as exc:
            self._status.set_status(f"Cannot change rung state: {exc}")
            return
        rung = next((item for item in model.rungs if item.rung_id == rung_id), None)
        if rung is None:
            self._status.set_status("The selected Ladder rung no longer exists.")
            return
        self._execute_command(
            SetLadderRungEnabled(rung_id=rung_id, enabled=not rung.enabled),
            f"Ladder rung {rung_id} {'enabled' if not rung.enabled else 'disabled'}.",
        )

    def _move_selected_rung_up(self) -> None:
        rung_id = self._interaction.selected_rung_id
        if rung_id is None:
            self._status.set_status("Select a Ladder rung before moving it.")
            return
        try:
            model = self._application.read_control()
        except RuntimeError as exc:
            self._status.set_status(f"Cannot move rung: {exc}")
            return
        rung = next((item for item in model.rungs if item.rung_id == rung_id), None)
        if rung is None:
            self._status.set_status("The selected Ladder rung no longer exists.")
            return
        if rung.order <= 0:
            self._status.set_status("The selected Ladder rung is already first.")
            return
        self._execute_command(
            MoveLadderRung(rung_id=rung_id, order=rung.order - 1),
            f"Moved Ladder rung {rung_id} up.",
        )

    def _execute_cycle(self, simulation_time: float | None = None) -> None:
        """Execute one explicit-time Control step; time remains externally owned."""
        self._status.clear_diagnostics()
        step_time = self._toolbar.simulation_time if simulation_time is None else float(simulation_time)
        try:
            result = self._application.execute_control_cycle(simulation_time=step_time)
        except ControlSignalResolutionError as exc:
            self._status.set_status("Control cycle blocked: engineering inputs could not be resolved.")
            self._status.set_diagnostics(
                "Engineering signal binding diagnostics:",
                exc.diagnostics,
            )
            return
        except (RuntimeError, ValueError) as exc:
            self._status.set_status(f"Control cycle blocked: {exc}")
            return
        execution = result.execution
        evaluation = result.evaluation
        self._status.set_status(
            "Control step "
            f"t={evaluation.simulation_time:g}: "
            f"{len(execution.executed_decisions)} executed, "
            f"{len(execution.failed_decisions)} failed, "
            f"{len(execution.invalid_decisions)} invalid, "
            f"{len(execution.blocked_decisions)} blocked."
        )

    def bind_instrumentation_navigator(self, navigator: Any | None) -> None:
        """Bind the composition-root-owned SLD cross-canvas navigation service."""
        self._inspector.bind_instrumentation_navigator(navigator)

    def _presentation_refresh(self) -> None:
        try:
            model = self._application.read_control()
            self._reconcile_selection(model)
            self._inspector.refresh_wiring_provenance(self._interaction.selected_component_id)
            self._toolbar.set_editing_enabled(True)
            self._status.set_status(
                f"Control: {len(model.rungs)} rung(s), {len(model.components)} component(s)"
            )
        except RuntimeError:
            self._toolbar.set_editing_enabled(False)
            self._interaction.clear_project_state()
            self._canvas.reset_scene()
            self._inspector.clear_project_state()
            self._status.set_status("Control: no active project")

    def _reconcile_selection(self, read_model: Any) -> None:
        rung_ids = {r.rung_id for r in read_model.rungs}
        if self._interaction.selected_rung_id not in rung_ids:
            self._interaction._select_rung(None)
        component_ids = {c.component_id for c in read_model.components}
        if self._interaction.selected_component_id not in component_ids:
            self._interaction._select_component(None)

    def _tool_selected(self, descriptor: ControlToolDescriptor) -> None:
        if descriptor.tool_id == "action_binding":
            self._interaction.cancel()
            try:
                model = self._application.read_control()
            except RuntimeError:
                self._status.set_status("Action Binding requires an active project.")
                return
            self._inspector.enter_action_binding_mode(model, self._interaction.selected_component_id)
            self._status.set_status("Action Binding mode: configure the selected logic output in the Inspector.")
            return
        if descriptor.tool_id == "control.interlock":
            self._interaction.cancel()
            self._status.set_status("Control Interlock mode: configure gating in the Inspector.")
            try:
                model = self._application.read_control()
                self._inspector.enter_control_interlock_mode(model, self._interaction.selected_component_id)
            except RuntimeError:
                return
            return
        self._interaction.activate(descriptor)

    def _on_canonical_selection(self, ids: object) -> None:
        """Project canonical selection into the Control presentation when mapped."""
        selected = {str(value) for value in (ids or ())}
        try:
            model = self._application.read_control()
        except RuntimeError:
            # A shared selection can change while the project is being closed
            # or switched. Do not leave the previous project's Control target
            # visible when the Application can no longer resolve its model.
            self._canvas.clear_graphical_selection()
            self._interaction._select_component(None)
            self._interaction._select_rung(None)
            self._interaction._select_connection(None)
            self._inspector.clear_project_state()
            return
        component_ids = {str(component.component_id) for component in model.components}
        component_id = next((value for value in selected if value in component_ids), None)
        if component_id is None:
            # Selection is shared across discipline workspaces. When another
            # view owns the canonical selection, clear this workspace's local
            # projection instead of leaving a stale Control Inspector target.
            self._canvas.clear_graphical_selection()
            self._interaction._select_component(None)
            self._interaction._select_rung(None)
            self._interaction._select_connection(None)
            return
        self._interaction._select_component(component_id)
        component = next((item for item in model.components if str(item.component_id) == component_id), None)
        self._canvas.clear_graphical_selection()
        item = self._canvas.find_item_by_object_id(component_id)
        if item is not None:
            item.setSelected(True)
        if component is not None and component.rung_id is not None:
            self._interaction._select_rung(str(component.rung_id))

    def _on_rung_selected(self, rung_id: str | None) -> None:
        try:
            model = self._application.read_control()
        except RuntimeError:
            return
        if rung_id is None:
            self._inspector.show_rung(model, None)
            return
        self._inspector.show_rung(model, rung_id)
        self._status.set_status(f"Selected rung: {rung_id}")

    def _on_component_selected(self, component_id: str | None) -> None:
        self._canvas.clear_graphical_selection()
        if component_id is not None:
            item = self._canvas.find_item_by_object_id(component_id)
            if item is not None:
                item.setSelected(True)
        try:
            model = self._application.read_control()
        except RuntimeError:
            return
        self._inspector.show_read_model(model, component_id)

    def _on_connection_selected(self, identity: tuple[str, str, str, str] | None) -> None:
        if identity is not None:
            self._status.set_status(
                f"Selected connection: {identity[0]}.{identity[1]} -> {identity[2]}.{identity[3]}"
            )

    def dispose(self) -> None:
        if self._disposed:
            return
        self._disposed = True
        self.bind_instrumentation_navigator(None)
        try:
            self._selection_manager.selection_changed.disconnect(self._on_canonical_selection)
        except (RuntimeError, TypeError):
            pass
        self._interaction.clear_project_state()
        self._coordinator.dispose()


__all__ = ["ControlWorkspace"]
