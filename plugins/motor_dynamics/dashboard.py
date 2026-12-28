"""StudyCompleted-driven charts; presentation updates are marshalled to the Qt thread."""
from __future__ import annotations

from typing import Any

import numpy as np

from core.application.events import StudyCompleted
from ui.core.qt import (
    QObject, QPointF, QChart, QChartView, QLineSeries, QSplitter,
    QValueAxis, QVBoxLayout, QWidget, Qt, Signal,
)


class _StudyCompletionBridge(QObject):
    """Queued signal bridge from the synchronous Application event bus to Qt."""

    completed = Signal(object)


class MotorTelemetryDashboardWidget(QWidget):
    def __init__(
        self,
        read_models: Any,
        event_bus: Any = None,
        parent: QWidget | None = None,
        *,
        auto_subscribe: bool = True,
    ):
        super().__init__(parent)
        self.read_models = read_models
        self.event_bus = event_bus
        self._bridge = _StudyCompletionBridge(self)
        self._bridge.completed.connect(self._on_study_completed)
        self.splitter = QSplitter(Qt.Orientation.Horizontal, self)
        layout = QVBoxLayout(self)
        layout.addWidget(self.splitter)
        self._charts = {}

        for key, title, ytitle in (
            ("current", "Stator Inrush Current Profile", "Current (A)"),
            ("temperature", "Winding Temperature Dynamics", "Temperature (°C)"),
        ):
            series = QLineSeries()
            chart = QChart()
            chart.setTitle(title)
            chart.addSeries(series)
            xaxis, yaxis = QValueAxis(), QValueAxis()
            xaxis.setTitleText("Time (s)")
            yaxis.setTitleText(ytitle)
            chart.addAxis(xaxis, Qt.AlignmentFlag.AlignBottom)
            chart.addAxis(yaxis, Qt.AlignmentFlag.AlignLeft)
            series.attachAxis(xaxis)
            series.attachAxis(yaxis)
            self.splitter.addWidget(QChartView(chart))
            self._charts[key] = (series, xaxis, yaxis)

        if not isinstance(auto_subscribe, bool):
            raise TypeError("auto_subscribe must be bool.")
        self._subscribed = False
        self._disposed = False
        if auto_subscribe:
            self.subscribe()

    def subscribe(self) -> None:
        """Acquire the Application subscription after the composition root owns this widget."""
        if self._disposed:
            raise RuntimeError("A disposed MotorTelemetryDashboardWidget cannot subscribe.")
        if self._subscribed:
            return
        self._subscribe(self.event_bus)

    def _subscribe(self, bus: Any) -> None:
        subscribe = getattr(bus, "subscribe", None) if bus is not None else None
        if callable(subscribe):
            unsubscribe = getattr(bus, "unsubscribe", None)
            if not callable(unsubscribe):
                raise TypeError("Motor telemetry event bus must provide unsubscribe().")
            self._subscribed = True
            try:
                subscribe(StudyCompleted, self._handle_study_completed_event)
            except BaseException as subscribe_error:
                try:
                    unsubscribe(StudyCompleted, self._handle_study_completed_event)
                except BaseException as cleanup_error:
                    # Keep the exact bus/callback ownership for dispose() retry.
                    raise BaseExceptionGroup(
                        "Motor telemetry subscription failed and rollback remains pending.",
                        [subscribe_error, cleanup_error],
                    ) from subscribe_error
                self._subscribed = False
                raise

    def _handle_study_completed_event(self, event: StudyCompleted) -> None:
        # ApplicationEventBus publishes synchronously; emitting a Qt signal
        # ensures widget mutations run on the widget's owning thread.
        self._bridge.completed.emit(event)

    def _on_study_completed(self, event: StudyCompleted) -> None:
        if self._disposed:
            return
        payload = event.payload
        motor_id = payload.get("motor_id")
        if not isinstance(motor_id, str) or not motor_id:
            # Canonical StudyService events carry study_id, not plugin-specific
            # motor_id. Resolve the association published with the result snapshot.
            study_id = payload.get("study_id")
            resolve_motor = getattr(self.read_models, "get_motor_id_for_study", None)
            motor_id = resolve_motor(study_id) if callable(resolve_motor) and isinstance(study_id, str) else None
        if not isinstance(motor_id, str) or not motor_id:
            return

        summary = self.read_models.get_simulation_summary(motor_id)
        if summary is None:
            return
        # A queued completion can outlive the project activation that produced
        # its result. Render only when event and stored result carry identical
        # project provenance; legacy unscoped plugin snapshots are not accepted.
        project_id = payload.get("project_id")
        generation = payload.get("activation_generation")
        if (
            not isinstance(project_id, str)
            or not project_id
            or isinstance(generation, bool)
            or not isinstance(generation, int)
            or summary.project_id != project_id
            or summary.activation_generation != generation
        ):
            return

        for key, channel in (
            ("current", "stator_current_a"),
            ("temperature", "winding_temperature_c"),
        ):
            vector = self.read_models.get_raw_channel_vector(motor_id, channel)
            if vector is None or not vector.size:
                continue
            stride = max(1, int(np.ceil(vector.size / 1500)))
            indices = np.arange(0, vector.size, stride)
            times = indices * summary.sample_period_s
            points = [QPointF(float(t), float(y)) for t, y in zip(times, vector[indices])]
            series, xaxis, yaxis = self._charts[key]
            series.replace(points)
            xaxis.setRange(float(times[0]), max(float(times[-1]), float(times[0]) + summary.sample_period_s))
            values = vector[indices]
            lo, hi = float(np.min(values)), float(np.max(values))
            pad = max((hi - lo) * 0.05, 1e-3)
            yaxis.setRange(lo - pad, hi + pad)

    def dispose(self) -> None:
        """Release the dashboard's exact Application event subscription."""
        if self._disposed and not self._subscribed:
            return
        if self._subscribed:
            if self.event_bus is None:
                raise RuntimeError("Motor telemetry subscription has no owning event bus.")
            self.event_bus.unsubscribe(StudyCompleted, self._handle_study_completed_event)
            self._subscribed = False
        self._disposed = True

    def closeEvent(self, event: Any) -> None:
        try:
            self.dispose()
        except Exception:
            # Keep the widget alive so the composition-root owner can retry.
            event.ignore()
            return
        super().closeEvent(event)
