"""Explorer-region manager for non-destructive SLD presentation layers."""

from __future__ import annotations

from uuid import uuid4
from threading import get_ident
import logging

from core.application.events import ProjectClosed, ProjectLoaded, SLDPresentationChanged
from ui.core.qt import (
    QCheckBox, QDoubleSpinBox, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QPushButton, QVBoxLayout, QWidget, Qt, Signal,
)


_LOGGER = logging.getLogger(__name__)


class SLDLayerManagerWidget(QWidget):
    """Thin UI over the canonical SLDController layer-command API."""

    _queued_application_event = Signal(object)

    def __init__(self, *, sld_controller, parent=None, auto_subscribe: bool = True) -> None:
        super().__init__(parent)
        self._controller = sld_controller
        self._owner_thread_id = get_ident()
        self._disposed = False
        self._queued_application_event.connect(
            self._apply_application_event,
            Qt.ConnectionType.QueuedConnection,
        )
        self._event_bus = sld_controller.application.event_bus
        self._event_subscriptions: list[tuple[type, object]] = []
        self.destroyed.connect(self._dispose_event_subscriptions)
        if not isinstance(auto_subscribe, bool):
            raise TypeError("auto_subscribe must be bool.")
        self.setObjectName("SLDLayerManager")
        self.setAccessibleName("SLD layer manager")
        self.setAccessibleDescription("Manage SLD presentation layers, their order, visibility, lock state and opacity through the SLD controller.")
        self._layers: tuple = ()

        root = QVBoxLayout(self)
        self._list = QListWidget(self)
        self._list.setObjectName("SLDLayerList")
        self._list.setAccessibleName("SLD presentation layers")
        self._list.setAccessibleDescription("Select a presentation layer to inspect or change its name, visibility, lock state and opacity.")
        self._list.setFocusPolicy(Qt.StrongFocus)
        root.addWidget(self._list)

        self._name = QLineEdit(self)
        self._name.setObjectName("SLDLayerName")
        self._name.setAccessibleName("Layer name")
        self._name.setAccessibleDescription("Enter the display name for the selected SLD presentation layer.")
        self._name.setFocusPolicy(Qt.StrongFocus)
        self._name.setPlaceholderText("Layer name")
        root.addWidget(self._name)

        self._visible = QCheckBox("Visible", self)
        self._visible.setAccessibleName("Layer visibility")
        self._visible.setAccessibleDescription("Show or hide the selected SLD presentation layer.")
        self._visible.setFocusPolicy(Qt.StrongFocus)
        self._locked = QCheckBox("Locked", self)
        self._locked.setAccessibleName("Layer edit lock")
        self._locked.setAccessibleDescription("Prevent or allow editing of objects on the selected presentation layer.")
        self._locked.setFocusPolicy(Qt.StrongFocus)
        checks = QHBoxLayout()
        checks.addWidget(self._visible)
        checks.addWidget(self._locked)
        root.addLayout(checks)

        self._opacity = QDoubleSpinBox(self)
        self._opacity.setObjectName("SLDLayerOpacity")
        self._opacity.setAccessibleName("Layer opacity")
        self._opacity.setAccessibleDescription("Set the selected presentation layer opacity from fully transparent to fully opaque.")
        self._opacity.setFocusPolicy(Qt.StrongFocus)
        self._opacity.setRange(0.0, 1.0)
        self._opacity.setDecimals(2)
        self._opacity.setSingleStep(0.05)
        self._opacity.setPrefix("Opacity ")
        root.addWidget(self._opacity)

        actions = QHBoxLayout()
        self._add = QPushButton("Add", self)
        self._rename = QPushButton("Rename", self)
        self._delete = QPushButton("Delete", self)
        self._up = QPushButton("Up", self)
        self._down = QPushButton("Down", self)
        for button, name, description in (
            (self._add, "Add SLD layer", "Create a new presentation layer through the SLD controller."),
            (self._rename, "Rename SLD layer", "Rename the selected presentation layer."),
            (self._delete, "Delete SLD layer", "Delete the selected presentation layer using the controller's layer policy."),
            (self._up, "Move SLD layer up", "Move the selected presentation layer earlier in drawing order."),
            (self._down, "Move SLD layer down", "Move the selected presentation layer later in drawing order."),
        ):
            button.setAccessibleName(name)
            button.setAccessibleDescription(description)
            button.setFocusPolicy(Qt.StrongFocus)
            actions.addWidget(button)
        root.addLayout(actions)

        self._status = QLabel(self)
        self._status.setObjectName("SLDLayerStatus")
        self._status.setAccessibleName("SLD layer manager status")
        self._status.setAccessibleDescription("Reports layer creation, editing, deletion and validation feedback.")
        root.addWidget(self._status)

        self._list.currentRowChanged.connect(self._selection_changed)
        self._visible.toggled.connect(lambda value: self._update_selected(visible=value))
        self._locked.toggled.connect(lambda value: self._update_selected(locked=value))
        self._opacity.valueChanged.connect(lambda value: self._update_selected(opacity=value))
        self._add.clicked.connect(self._create_layer)
        self._rename.clicked.connect(self._rename_layer)
        self._delete.clicked.connect(self._delete_layer)
        self._up.clicked.connect(lambda: self._move_layer(-1))
        self._down.clicked.connect(lambda: self._move_layer(1))
        self.refresh()
        if auto_subscribe:
            self.subscribe()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.refresh()

    def _on_presentation_changed(self, event) -> None:
        self._queue_application_event(event)

    def _on_project_lifecycle_changed(self, event) -> None:
        self._queue_application_event(event)

    def _queue_application_event(self, event) -> None:
        if self._disposed:
            return
        if get_ident() != self._owner_thread_id:
            self._queued_application_event.emit(event)
            return
        self._apply_application_event(event)

    def _active_project_scope(self) -> tuple[str, int] | None:
        lifecycle = getattr(self._controller.application, "project_lifecycle", None)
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

    def _apply_application_event(self, event) -> None:
        if self._disposed:
            return
        scope = self._active_project_scope()
        if isinstance(event, ProjectClosed):
            if scope is not None:
                return
        else:
            payload = getattr(event, "payload", {}) or {}
            if (
                scope is None
                or payload.get("project_id") != scope[0]
                or payload.get("activation_generation") != scope[1]
            ):
                return
        self.refresh()

    def subscribe(self) -> None:
        """Acquire Application observers after the composition root records ownership."""
        if self._disposed:
            raise RuntimeError("A disposed SLDLayerManagerWidget cannot subscribe.")
        if self._event_bus is None or self._event_subscriptions:
            return
        try:
            for event_type, callback in (
                (SLDPresentationChanged, self._on_presentation_changed),
                (ProjectLoaded, self._on_project_lifecycle_changed),
                (ProjectClosed, self._on_project_lifecycle_changed),
            ):
                # Retain attempted ownership before acquisition so rollback
                # also compensates a subscribe implementation that raises late.
                self._event_subscriptions.append((event_type, callback))
                self._event_bus.subscribe(event_type, callback)
        except BaseException as exc:
            try:
                self.dispose()
            except BaseException as cleanup_exc:
                raise BaseExceptionGroup(
                    "SLD layer manager subscription acquisition and rollback failed.",
                    [exc, cleanup_exc],
                ) from exc
            raise

    def dispose(self) -> None:
        """Release exact Application observers; failed unsubscriptions remain retryable."""
        self._disposed = True
        event_bus = self._event_bus
        if event_bus is None:
            return
        failures: list[BaseException] = []
        remaining: list[tuple[type, object]] = []
        for event_type, callback in reversed(self._event_subscriptions):
            try:
                event_bus.unsubscribe(event_type, callback)
            except BaseException as exc:
                failures.append(exc)
                remaining.append((event_type, callback))
        self._event_subscriptions = list(reversed(remaining))
        if not self._event_subscriptions:
            self._event_bus = None
        if failures:
            raise BaseExceptionGroup(
                "SLD layer manager observer teardown failed; cleanup remains retryable.",
                failures,
            )

    def _dispose_event_subscriptions(self, *_args) -> None:
        # Qt destruction is a final safety net. Owners should call dispose()
        # before destroying the widget so a failed disconnect can be retried.
        try:
            self.dispose()
        except BaseException:
            _LOGGER.exception("SLD layer manager observer cleanup failed during QObject destruction.")

    def refresh(self) -> None:
        document = self._controller.active_document
        self._layers = () if document is None else document.layers
        active_id = None
        if document is not None:
            try:
                active_id = self._controller.active_layer_id
            except Exception:
                active_id = document.default_layer_id
        self._list.blockSignals(True)
        self._list.clear()
        selected = 0
        for index, layer in enumerate(self._layers):
            flags = []
            if not layer.visible:
                flags.append("hidden")
            if layer.locked:
                flags.append("locked")
            suffix = f" ({', '.join(flags)})" if flags else ""
            item = QListWidgetItem(f"{layer.name}{suffix}")
            self._list.addItem(item)
            if layer.layer_id == active_id:
                selected = index
        self._list.setCurrentRow(selected if self._layers else -1)
        self._list.blockSignals(False)
        self._selection_changed(self._list.currentRow())

    def _selected(self):
        row = self._list.currentRow()
        return self._layers[row] if 0 <= row < len(self._layers) else None

    def _selection_changed(self, row: int) -> None:
        layer = self._selected()
        controls = layer is not None
        for widget in (self._name, self._visible, self._locked, self._opacity,
                       self._rename, self._delete, self._up, self._down):
            widget.setEnabled(controls)
        if layer is None:
            self._name.clear()
            return
        self._name.setText(layer.name)
        for widget in (self._visible, self._locked, self._opacity):
            widget.blockSignals(True)
        self._visible.setChecked(layer.visible)
        self._locked.setChecked(layer.locked)
        self._opacity.setValue(layer.opacity)
        for widget in (self._visible, self._locked, self._opacity):
            widget.blockSignals(False)
        try:
            if not layer.locked:
                self._controller.set_active_layer(layer.layer_id)
        except Exception as exc:
            self._status.setText(str(exc))

    def _apply(self, action) -> None:
        try:
            action()
            self._status.setText("")
        except Exception as exc:
            self._status.setText(str(exc))
        self.refresh()

    def _update_selected(self, **changes) -> None:
        layer = self._selected()
        if layer is None:
            return
        self._apply(lambda: self._controller.update_layer(layer.layer_id, **changes))

    def _create_layer(self) -> None:
        name = f"Layer {len(self._layers) + 1}"
        self._apply(lambda: self._controller.create_layer(
            layer_id=f"layer-{uuid4().hex}", name=name
        ))

    def _rename_layer(self) -> None:
        layer = self._selected()
        name = self._name.text().strip()
        if layer is None or not name:
            return
        self._apply(lambda: self._controller.update_layer(layer.layer_id, name=name))

    def _delete_layer(self) -> None:
        layer = self._selected()
        if layer is None or layer.layer_id == "default":
            self._status.setText("The Default layer cannot be deleted.")
            return
        self._apply(lambda: self._controller.delete_layer(layer.layer_id, reassign_to="default"))

    def _move_layer(self, offset: int) -> None:
        row = self._list.currentRow()
        target = row + offset
        if row < 0 or target < 0 or target >= len(self._layers):
            return
        ordered = [item.layer_id for item in self._layers]
        ordered[row], ordered[target] = ordered[target], ordered[row]
        self._apply(lambda: self._controller.reorder_layers(ordered))
        self._list.setCurrentRow(target)


__all__ = ["SLDLayerManagerWidget"]
