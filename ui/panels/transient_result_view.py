"""Dedicated presentation widget for bounded transient-stability result windows."""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Mapping

from core.application.read_models import TransientResultPresentationReadModel
from core.application.transient_playback import TransientPlaybackFrame, TransientPlaybackSession
from ui.styling.presentation_style import resolve_style_tokens
from ui.core.qt import (
    QChart,
    QChartView,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineSeries,
    QListWidget,
    QPushButton,
    QSlider,
    QTableWidget,
    QTableWidgetItem,
    QTimer,
    QValueAxis,
    QVBoxLayout,
    Qt,
    QWidget,
)


class TransientResultViewWidget(QWidget):
    """Inspect bounded transient signals and complete event/discontinuity history.

    The Application projection supplies exact source indices. Display down-sampling
    never changes the authoritative solver/archive trajectory.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        tokens = resolve_style_tokens()
        self.setObjectName("GridForgeTransientResultView")
        self._model: TransientResultPresentationReadModel | None = None
        self._signal_combo = QComboBox(self)
        self._provenance = QLabel(self)
        self._provenance.setWordWrap(True)
        self._solver_provenance = QLabel(self)
        self._solver_provenance.setWordWrap(True)
        self._chart_view = QChartView(self)
        self._chart_view.setMinimumHeight(tokens.transient_chart_min_height_px)
        self._playback_session: TransientPlaybackSession | None = None
        self._playback_frame_handler = None
        self._suppress_playback_navigation = False
        self._playback_marker: QLineSeries | None = None
        self._playback_x_axis: QValueAxis | None = None
        self._playback_timer = QTimer(self)
        self._playback_timer.setInterval(33)
        self._playback_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._playback_timer.timeout.connect(self._advance_playback)
        self._play = QPushButton("Play", self)
        self._pause = QPushButton("Pause", self)
        self._stop = QPushButton("Stop", self)
        self._previous = QPushButton("◀ Step", self)
        self._next = QPushButton("Step ▶", self)
        self._rate = QComboBox(self)
        for rate in (0.1, 0.25, 0.5, 1.0, 2.0, 4.0, 8.0, 16.0):
            self._rate.addItem(f"{rate:g}×", rate)
        self._rate.setCurrentIndex(3)
        self._cursor = QSlider(Qt.Orientation.Horizontal, self)
        self._cursor.setRange(0, 0)
        self._cursor.setEnabled(False)
        self._playback_time = QLabel("Playback unavailable", self)
        self._playback_controls = QHBoxLayout()
        self._playback_controls.setSpacing(tokens.space_sm_px)
        for control in (self._play, self._pause, self._stop, self._previous, self._next):
            self._playback_controls.addWidget(control)
        self._playback_controls.addWidget(QLabel("Rate", self))
        self._playback_controls.addWidget(self._rate)
        self._playback_controls.addWidget(self._cursor, 1)
        self._playback_controls.addWidget(self._playback_time)
        self._event_list = QListWidget(self)
        self._fit_trace = QPushButton("Fit full trace", self)
        self._event_details = QLabel("Select an event to inspect its complete transition evidence.", self)
        self._event_boundary_button = QPushButton("Show matching boundary", self)
        self._event_boundary_button.setEnabled(False)
        self._quality_list = QListWidget(self)
        self._discontinuity_list = QListWidget(self)
        self._discontinuity_details = QLabel("Select an event boundary to inspect its pre/post electrical states.", self)
        self._discontinuity_details.setWordWrap(True)
        self._boundary_comparison = QTableWidget(0, 4, self)
        self._boundary_comparison.setHorizontalHeaderLabels(
            ("Electrical quantity", "Recorded identity", "Pre-event", "Post-event")
        )
        self._boundary_comparison.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._boundary_comparison.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._boundary_comparison.setAlternatingRowColors(True)
        self._boundary_comparison.setMinimumHeight(tokens.result_boundary_table_min_height_px)
        self._boundary_equipment_details = QLabel(
            "Select an equipment identity in the boundary comparison to inspect its recorded evidence.", self
        )
        self._boundary_equipment_details.setWordWrap(True)
        self._quality_details = QLabel("Select a recorded sample to inspect algebraic solver quality.", self)
        self._quality_details.setWordWrap(True)
        self._event_details.setWordWrap(True)
        self._message = QLabel("Select a transient signal to inspect its complete time series.", self)
        self._message.setWordWrap(True)

        signal_row = QHBoxLayout()
        signal_row.setSpacing(tokens.space_sm_px)
        signal_row.addWidget(QLabel("Signal", self))
        signal_row.addWidget(self._signal_combo, 1)
        self._signal_details = QLabel(
            "Select a signal to inspect its engineering identity and sample coverage.",
            self,
        )
        self._signal_details.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(
            tokens.space_md_px, tokens.space_md_px,
            tokens.space_md_px, tokens.space_md_px,
        )
        layout.setSpacing(tokens.space_sm_px)
        layout.addWidget(self._provenance)
        layout.addWidget(self._solver_provenance)
        layout.addLayout(signal_row)
        layout.addWidget(self._signal_details)
        layout.addWidget(self._chart_view)
        layout.addLayout(self._playback_controls)
        event_header = QHBoxLayout()
        event_header.setSpacing(tokens.space_sm_px)
        event_header.addWidget(QLabel("Event timeline (solver dispatch order)", self), 1)
        event_header.addWidget(self._fit_trace)
        layout.addLayout(event_header)
        layout.addWidget(self._event_list)
        layout.addWidget(self._event_details)
        layout.addWidget(self._event_boundary_button)
        layout.addWidget(QLabel("Algebraic solver quality (recorded samples)", self))
        layout.addWidget(self._quality_list)
        layout.addWidget(self._quality_details)
        layout.addWidget(QLabel("Event discontinuities (pre/post sides)", self))
        layout.addWidget(self._discontinuity_list)
        layout.addWidget(self._discontinuity_details)
        layout.addWidget(self._boundary_comparison)
        layout.addWidget(self._boundary_equipment_details)
        layout.addWidget(self._message)

        self._signal_combo.currentIndexChanged.connect(self._render_selected_signal)
        self._play.clicked.connect(self._play_transient)
        self._pause.clicked.connect(self._pause_transient)
        self._stop.clicked.connect(self._stop_transient)
        self._previous.clicked.connect(lambda: self._step_transient(-1))
        self._next.clicked.connect(lambda: self._step_transient(1))
        self._rate.currentIndexChanged.connect(self._change_playback_rate)
        self._cursor.valueChanged.connect(self._seek_playback)
        self._set_playback_enabled(False)
        self._event_list.currentRowChanged.connect(self._show_selected_event_details)
        self._event_boundary_button.clicked.connect(self._open_matching_event_boundary)
        self._fit_trace.clicked.connect(self._fit_full_trace)
        self._quality_list.currentRowChanged.connect(self._show_selected_quality_details)
        self._discontinuity_list.currentRowChanged.connect(self._show_selected_discontinuity_details)
        self._boundary_comparison.currentCellChanged.connect(self._show_selected_boundary_identity_details)

        accessibility = (
            (self, "Transient Results playback and event inspection", "Read-only transient result projection with signal traces, bounded playback, solver event history, algebraic quality and pre/post event-boundary evidence."),
            (self._signal_combo, "Transient engineering signal selector", "Select a published transient signal by engineering label and unit; the adjacent details report identity, provenance and sample coverage."),
            (self._provenance, "Transient result execution and archive provenance", "Reports project, study, activation, source revision, archive/current status and source trajectory coverage."),
            (self._solver_provenance, "Transient solver provenance and execution status", "Reports solver identity, execution status and recorded solver evidence; unavailable evidence is not inferred."),
            (self._chart_view, "Transient signal time-series chart", "Read-only plotted signal and event markers. Use the event list and playback controls for keyboard-accessible navigation."),
            (self._play, "Play transient playback", "Start read-only playback of the eligible current full-source trajectory."),
            (self._pause, "Pause transient playback", "Pause the current read-only transient playback session."),
            (self._stop, "Stop transient playback", "Stop playback and return the session to its stopped frame."),
            (self._previous, "Step transient playback backward", "Move the playback cursor to the previous source sample."),
            (self._next, "Step transient playback forward", "Move the playback cursor to the next source sample."),
            (self._rate, "Transient playback rate", "Select the playback speed multiplier."),
            (self._cursor, "Transient source-sample playback position", "Seek the read-only playback session by exact source sample index."),
            (self._playback_time, "Transient playback time and state", "Reports simulation time, exact sample position and playback state."),
            (self._event_list, "Transient solver event timeline", "Browse every recorded event in solver dispatch order, including simultaneous events and events outside the plotted time window."),
            (self._fit_trace, "Fit complete transient trace", "Clear event focus and restore the complete displayed signal time range."),
            (self._event_details, "Selected transient event transition evidence", "Reports event identity, scheduling and dispatch, revision transition, action result, failures and matching boundary evidence."),
            (self._event_boundary_button, "Navigate to matching event boundary", "Move to the recorded pre/post electrical discontinuity associated with the selected event."),
            (self._quality_list, "Transient algebraic solver quality samples", "Browse recorded sample-level solver acceptance, residual, conditioning, topology and provenance evidence."),
            (self._quality_details, "Selected algebraic solver quality evidence", "Reports the selected sample's solver, acceptance, residuals, tolerance, condition estimate, topology and diagnostics."),
            (self._discontinuity_list, "Transient event discontinuity timeline", "Browse recorded event boundaries and their pre-event and post-event solve status."),
            (self._discontinuity_details, "Selected event pre/post electrical state", "Reports the recorded dynamic state, topology revisions and whether a successful post-event solution exists."),
            (self._boundary_comparison, "Transient event boundary electrical comparison", "Read-only table comparing recorded terminal voltage, branch current, electrical power, switch state and switch availability before and after an event."),
            (self._boundary_equipment_details, "Selected boundary equipment identity evidence", "Reports all recorded electrical quantities for the selected stable equipment identity."),
            (self._signal_details, "Selected transient signal engineering identity and coverage", "Reports quantity, unit, machine, Bus, equipment, component, sample coverage, source indices, time window and value range."),
            (self._message, "Transient chart and sample coverage status", "Reports event focus, displayed time range, display sampling and original source-index coverage."),
        )
        for widget, name, description in accessibility:
            widget.setAccessibleName(name)
            widget.setAccessibleDescription(description)
        for widget in (
            self._signal_combo, self._chart_view, self._play, self._pause, self._stop,
            self._previous, self._next, self._rate, self._cursor, self._event_list,
            self._fit_trace, self._event_boundary_button, self._quality_list,
            self._discontinuity_list, self._boundary_comparison,
        ):
            widget.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        focus_order = (
            self._signal_combo, self._chart_view,
            self._play, self._pause, self._stop, self._previous, self._next,
            self._rate, self._cursor, self._event_list, self._fit_trace,
            self._event_boundary_button, self._quality_list,
            self._discontinuity_list, self._boundary_comparison,
        )
        for previous, current in zip(focus_order, focus_order[1:]):
            QWidget.setTabOrder(previous, current)
        self.setVisible(False)

    def set_playback_frame_handler(self, handler) -> None:
        """Attach a read-only consumer for exact Application playback frames.

        A host may project frames onto an SLD overlay. The callback receives
        immutable Application data only; it must not mutate Core or actuate
        protection/control devices.
        """
        self._playback_frame_handler = handler
        if self._playback_session is not None:
            self._publish_playback_frame(self._playback_session.frame)

    def _set_playback_enabled(self, enabled: bool) -> None:
        for control in (self._play, self._pause, self._stop, self._previous,
                        self._next, self._rate):
            control.setEnabled(enabled)
        self._cursor.setEnabled(enabled)

    def _publish_playback_frame(self, frame: TransientPlaybackFrame) -> None:
        model = self._model
        if model is None:
            return
        blocked = self._cursor.blockSignals(True)
        try:
            self._cursor.setValue(frame.sample_index)
        finally:
            self._cursor.blockSignals(blocked)
        self._playback_time.setText(
            f"{frame.simulation_time_s:.6g} s  |  {frame.sample_index + 1}/{model.sample_count}  |  {frame.playback_state}"
        )
        self._update_playback_cursor(frame)
        if self._playback_frame_handler is not None:
            self._playback_frame_handler(frame)

    def _update_playback_cursor(self, frame: TransientPlaybackFrame) -> None:
        marker = self._playback_marker
        axis = self._playback_x_axis
        model = self._model
        if marker is None or axis is None or model is None or not model.time_s:
            return
        time_s = frame.simulation_time_s
        trace_min, trace_max = model.time_s[0], model.time_s[-1]
        if not trace_min <= time_s <= trace_max:
            marker.setVisible(False)
            return
        lower, upper = axis.min(), axis.max()
        span = upper - lower
        if span > 0 and not lower <= time_s <= upper:
            # Keep the same viewport width while following the read-only
            # playback frame, clamped to the published display time window.
            lower = max(trace_min, min(time_s - span / 2.0, trace_max - span))
            upper = min(trace_max, lower + span)
            if upper <= lower:
                lower, upper = trace_min, trace_max
            axis.setRange(lower, upper)
        y_values = [point.y() for point in marker.points()]
        if len(y_values) < 2:
            return
        marker.clear()
        marker.append(time_s, y_values[0])
        marker.append(time_s, y_values[-1])
        marker.setVisible(True)

    def _play_transient(self) -> None:
        session = self._playback_session
        if session is None:
            return
        try:
            self._publish_playback_frame(session.play())
        except (RuntimeError, ValueError):
            self._stop_playback_scheduler()
            return
        self._playback_timer.start()

    def _pause_transient(self) -> None:
        session = self._playback_session
        if session is None:
            return
        self._stop_playback_scheduler()
        try:
            self._publish_playback_frame(session.pause())
        except RuntimeError:
            self._clear_playback()

    def _stop_transient(self) -> None:
        session = self._playback_session
        self._stop_playback_scheduler()
        if session is None:
            return
        try:
            self._publish_playback_frame(session.stop())
        except RuntimeError:
            self._clear_playback()

    def _step_transient(self, samples: int) -> None:
        session = self._playback_session
        if session is None:
            return
        self._stop_playback_scheduler()
        try:
            self._publish_playback_frame(session.step(samples))
        except RuntimeError:
            self._clear_playback()

    def _seek_playback(self, sample_index: int) -> None:
        session = self._playback_session
        if session is None:
            return
        try:
            self._publish_playback_frame(session.seek_sample(int(sample_index)))
        except (RuntimeError, ValueError, IndexError):
            self._clear_playback()

    def _change_playback_rate(self, _index: int) -> None:
        session = self._playback_session
        if session is None:
            return
        rate = self._rate.currentData()
        try:
            self._publish_playback_frame(session.set_rate(float(rate)))
        except (RuntimeError, ValueError, TypeError):
            self._clear_playback()

    def _advance_playback(self) -> None:
        session = self._playback_session
        if session is None:
            self._stop_playback_scheduler()
            return
        try:
            frame = session.tick()
        except RuntimeError:
            self._clear_playback()
            return
        self._publish_playback_frame(frame)
        if frame.playback_state != "playing":
            self._stop_playback_scheduler()

    def _stop_playback_scheduler(self) -> None:
        if self._playback_timer.isActive():
            self._playback_timer.stop()

    def _clear_playback(self) -> None:
        self._stop_playback_scheduler()
        session, self._playback_session = self._playback_session, None
        if session is not None and session.state != "invalidated":
            session.invalidate("Transient result view playback context was replaced or closed.")
        self._set_playback_enabled(False)
        self._playback_time.setText("Playback unavailable")
        if self._playback_frame_handler is not None:
            self._playback_frame_handler(None)

    def clear_result(self) -> None:
        """Detach the current result and stop all playback resources."""
        self._clear_playback()
        self._model = None
        self.setVisible(False)

    def closeEvent(self, event) -> None:
        self.clear_result()
        super().closeEvent(event)

    def set_result(self, model: TransientResultPresentationReadModel) -> None:
        if not isinstance(model, TransientResultPresentationReadModel):
            raise TypeError("TransientResultViewWidget requires TransientResultPresentationReadModel.")
        self._clear_playback()
        self._suppress_playback_navigation = True
        self._model = model
        if (
            model.status == "completed"
            and model.current
            and not model.historical
            and model.sample_count
            and model.is_full_source_trajectory
        ):
            try:
                self._playback_session = TransientPlaybackSession(model)
            except (TypeError, ValueError):
                self._playback_session = None
        if self._playback_session is not None:
            self._cursor.setRange(0, model.sample_count - 1)
            self._set_playback_enabled(True)
            self._publish_playback_frame(self._playback_session.frame)
        else:
            self._cursor.setRange(0, max(0, model.sample_count - 1))
            self._set_playback_enabled(False)
            self._playback_time.setText(
                (
                    "Playback unavailable — it requires a completed, current, non-historical "
                    "full-source trajectory; this result is a bounded display projection."
                    if model.sample_count and not model.is_full_source_trajectory
                    else "Playback unavailable — result must be completed, current and non-historical."
                )
            )

        blocked = self._signal_combo.blockSignals(True)
        try:
            self._signal_combo.clear()
            for signal in model.signals:
                self._signal_combo.addItem(
                    f"{signal.label} [{signal.unit}]",
                    signal.signal_id,
                )
            self._signal_combo.setCurrentIndex(0 if model.signals else -1)
        finally:
            self._signal_combo.blockSignals(blocked)

        identity = model.provenance.get("execution_identity", {})
        mode = "ARCHIVED / HISTORICAL" if model.historical else (
            "LIVE / CURRENT" if model.current else "LIVE / STALE"
        )
        details = [
            mode,
            f"Project: {model.project_id}",
            f"Study: {model.study_id}",
            f"Activation: {model.activation_generation}",
            f"Source revision: {model.source_revision}",
            f"Study type/status: {model.study_type} / {model.status}",
            f"Displayed samples: {model.sample_count} / source samples: {model.source_sample_count}",
            f"Signals: {len(model.signals)}",
            f"Events: {len(model.events)}",
            f"Algebraic quality records: {len(model.algebraic_quality)}",
            f"Event discontinuities: {len(model.discontinuities)}",
        ]
        execution_status = str(model.provenance.get("execution_status", model.status))
        trajectory_status = str(model.provenance.get("trajectory_status", execution_status))
        last_valid_time = model.provenance.get("last_valid_time")
        termination = model.provenance.get("termination", {})
        study_lifecycle = model.provenance.get("study_lifecycle", {})
        event_schedule = model.provenance.get("event_schedule", ())
        pending_count = sum(
            1 for item in event_schedule
            if isinstance(item, Mapping) and item.get("status") in {"pending", "cancelled", "skipped"}
        )
        if trajectory_status in {"interrupted", "incomplete"} or execution_status in {"cancelled", "failed"}:
            details.append(f"PARTIAL TRAJECTORY — {trajectory_status.upper()}")
            details.append(
                f"Last valid simulation time: {float(last_valid_time):.9g} s"
                if isinstance(last_valid_time, (int, float))
                else "Last valid simulation time: unavailable"
            )
            if isinstance(termination, Mapping):
                details.append(
                    "Termination: "
                    + str(termination.get("reason", termination.get("stage", "unspecified")))
                    + " / "
                    + str(termination.get("diagnostic_message", ""))
                )
            details.append(f"Undispatched scheduled events: {pending_count}")
            if isinstance(study_lifecycle, Mapping):
                lifecycle_termination = study_lifecycle.get("termination", {})
                if isinstance(lifecycle_termination, Mapping):
                    details.append(
                        "Application termination: "
                        + str(lifecycle_termination.get("reason", "unspecified"))
                        + " / "
                        + str(lifecycle_termination.get("diagnostic_message", ""))
                    )
        elif execution_status == "completed":
            details.append("Trajectory completed at configured end time.")
        if model.record_id is not None:
            details.append(f"Archive record: {model.record_id}")
        if model.saved_at:
            details.append(f"Saved at (UTC): {model.saved_at}")
        if model.message:
            details.append(f"Message: {model.message}")
        self._provenance.setText(" | ".join(details))
        provenance_keys = (
            "machine_connections",
            "switch_connections",
            "initial_switch_states",
            "final_switch_states",
            "switch_availability_states",
            "final_detached_network_revision",
            "state_signals",
        )
        solver_details = {
            key: model.provenance[key]
            for key in provenance_keys
            if key in model.provenance
        }
        self._solver_provenance.setText(
            f"Solver provenance: {solver_details!r}" if solver_details else "Solver provenance: no additional fields recorded."
        )

        self._event_list.clear()
        self._event_boundary_button.setEnabled(False)
        self._event_boundary_button.setText("Show matching boundary")
        for index, event in enumerate(model.events, start=1):
            dispatch_label = (
                f"dispatched {event.dispatch_time:.9g} s"
                if event.dispatch_time is not None
                else "dispatch unavailable (scheduled-time marker)"
            )
            line = (
                f"{index}. {event.event_type} — {event.event_id} | "
                f"scheduled {event.scheduled_time:.9g} s / {dispatch_label} | "
                f"{event.status} | "
                f"revision {event.pre_event_revision} → {event.post_event_revision} | "
                f"post-event solve: {event.post_event_re_evaluation_status}"
            )
            if event.failure_type:
                line += f" | {event.failure_type}: {event.failure_message or ''}"
            if event.post_event_re_evaluation_failure_type:
                line += (
                    f" | re-evaluation failure: "
                    f"{event.post_event_re_evaluation_failure_type}: "
                    f"{event.post_event_re_evaluation_failure_message or ''}"
                )
            self._event_list.addItem(line)
        for item in event_schedule:
            if not isinstance(item, Mapping):
                continue
            status = str(item.get("status", "pending"))
            if status in {"pending", "cancelled", "skipped", "disabled"}:
                self._event_list.addItem(
                    f"Not dispatched — {status.upper()} | "
                    f"{item.get('event_type', 'event')} — {item.get('event_id', '')} | "
                    f"scheduled {float(item.get('scheduled_time', 0.0)):.9g} s"
                )
        if model.events or pending_count:
            self._event_list.setCurrentRow(0)
        else:
            self._event_details.setText("No event executions were recorded.")

        self._quality_list.clear()
        for quality in model.algebraic_quality:
            if quality.accepted and quality.quality_verified:
                quality_label = "VERIFIED / ACCEPTED"
            elif not quality.accepted:
                quality_label = f"{quality.status} / REJECTED"
                if not quality.quality_verified:
                    quality_label += " / quality unverified"
            else:
                quality_label = f"{quality.status} / accepted, quality unverified"
            self._quality_list.addItem(
                f"Sample {quality.sample_index} — {quality.time_s:.9g} s — {quality_label}"
            )
        if model.algebraic_quality:
            self._quality_list.setCurrentRow(0)
        else:
            self._quality_details.setText(
                "Algebraic solver quality was not persisted for this result. "
                "No legacy quality records have been inferred or generated."
            )

        self._discontinuity_list.clear()
        for item in model.discontinuities:
            self._discontinuity_list.addItem(
                f"{item.time_s:.9g} s — {', '.join(item.event_ids)} — {item.post_status}"
            )
        if model.discontinuities:
            self._discontinuity_list.setCurrentRow(0)
        else:
            self._discontinuity_details.setText("No event discontinuity sides were recorded.")
        self._suppress_playback_navigation = False

        if model.historical:
            self._message.setText(
                "Historical archive record. This view is read-only and is never projected onto the live SLD."
            )
        elif not model.current:
            self._message.setText(
                "This live result is stale relative to the current project revision. "
                "Its samples remain inspectable but are not eligible for current SLD projection."
            )
        else:
            self._message.setText(
                "All source samples are rendered in original order. Event markers use recorded dispatch times."
            )

        self.setVisible(True)
        self._render_selected_signal()

    def clear(self) -> None:
        self._model = None
        self._signal_combo.clear()
        self._signal_details.setText(
            "Select a signal to inspect its engineering identity and sample coverage."
        )
        self._event_list.clear()
        self._event_details.clear()
        self._quality_list.clear()
        self._quality_details.clear()
        self._discontinuity_list.clear()
        self._discontinuity_details.clear()
        self._provenance.clear()
        self._solver_provenance.clear()
        self._message.setText("Select a transient result to inspect its time series.")
        self._playback_marker = None
        self._playback_x_axis = None
        self._chart_view.setChart(QChart())
        self.setVisible(False)

    def _seek_playback_time(self, time_s: float, *, source: str) -> None:
        """Seek to the nearest recorded playback sample without interpolation."""
        session = self._playback_session
        model = self._model
        if self._suppress_playback_navigation or session is None or model is None or not model.time_s:
            return
        times = model.time_s
        position = bisect_left(times, float(time_s))
        candidates = []
        if position < len(times):
            candidates.append(position)
        if position > 0:
            candidates.append(position - 1)
        if not candidates:
            return
        sample_index = min(
            candidates,
            key=lambda index: (abs(times[index] - float(time_s)), index),
        )
        try:
            frame = session.seek_sample(sample_index)
        except (RuntimeError, ValueError, IndexError):
            return
        self._publish_playback_frame(frame)
        self._playback_time.setText(
            f"{frame.simulation_time_s:.6g} s  |  sample {frame.sample_index + 1}/"
            f"{model.sample_count}  |  seeked from {source} at {float(time_s):.6g} s"
        )

    def _open_matching_event_boundary(self) -> None:
        """Navigate from the selected event to its persisted discontinuity evidence."""
        model = self._model
        event_row = self._event_list.currentRow()
        if model is None or not 0 <= event_row < len(model.events):
            return
        event = model.events[event_row]
        matches = [
            index for index, boundary in enumerate(model.discontinuities)
            if event.event_id in boundary.event_ids
        ]
        if not matches:
            return
        current = self._discontinuity_list.currentRow()
        try:
            next_position = (matches.index(current) + 1) % len(matches)
        except ValueError:
            next_position = 0
        self._discontinuity_list.setCurrentRow(matches[next_position])

    def _show_selected_event_details(self, row: int) -> None:
        model = self._model
        if model is None or row < 0 or row >= len(model.events):
            self._event_details.setText("Select an event to inspect its transition evidence.")
            self._event_boundary_button.setEnabled(False)
            self._event_boundary_button.setText("Show matching boundary")
            if model is not None:
                self._render_selected_signal()
            return
        event = model.events[row]
        details = [
            f"Event: {event.event_id} ({event.event_type})",
            f"Status: {event.status}; priority: {event.priority if event.priority is not None else 'unavailable'}",
            f"Description: {event.description or 'unavailable'}",
            (
                f"Scheduled: {event.scheduled_time:.12g} s; dispatched: {event.dispatch_time:.12g} s"
                if event.dispatch_time is not None
                else f"Scheduled: {event.scheduled_time:.12g} s; dispatch time unavailable (marker uses scheduled time)"
            ),
            f"Detached revision: {event.pre_event_revision} → {event.post_event_revision}",
            f"Post-event algebraic solve: {event.post_event_re_evaluation_status}",
            f"Metadata: {dict(event.metadata)!r}",
            f"Transition result: {event.result!r}",
        ]
        if event.failure_type:
            details.append(f"Action failure: {event.failure_type}: {event.failure_message or ''}")
        if event.post_event_re_evaluation_failure_type:
            details.append(
                "Post-event solve failure: "
                f"{event.post_event_re_evaluation_failure_type}: "
                f"{event.post_event_re_evaluation_failure_message or ''}"
            )
        matching_boundaries = [
            boundary for boundary in model.discontinuities
            if event.event_id in boundary.event_ids
        ]
        if matching_boundaries:
            details.append(
                f"Recorded boundary evidence: {len(matching_boundaries)} matching boundary record(s); "
                f"statuses: {', '.join(dict.fromkeys(item.post_status for item in matching_boundaries))}"
            )
            self._event_boundary_button.setEnabled(True)
            self._event_boundary_button.setText(
                f"Show matching boundary ({len(matching_boundaries)})"
            )
        else:
            details.append("Recorded boundary evidence: unavailable for this event.")
            self._event_boundary_button.setEnabled(False)
            self._event_boundary_button.setText("No matching boundary recorded")
        self._event_details.setText(" | ".join(details))
        self._render_selected_signal()
        self._seek_playback_time(event.marker_time, source=f"event {event.event_id}")

    def _fit_full_trace(self) -> None:
        """Clear event focus and restore the complete displayed time range."""
        self._event_list.setCurrentRow(-1)
        self._render_selected_signal()

    def _show_selected_discontinuity_details(self, row: int) -> None:
        model = self._model
        if model is None or row < 0 or row >= len(model.discontinuities):
            self._discontinuity_details.setText("Select an event boundary to inspect its pre/post electrical states.")
            self._boundary_comparison.setRowCount(0)
            return
        item = model.discontinuities[row]
        details = [
            f"Boundary: {item.time_s:.12g} s",
            f"Events: {item.event_ids}",
            f"Post-state status: {item.post_status}",
            f"Pre-event dynamic state: {item.pre_state!r}",
            f"Pre-event topology revision: {item.pre_topology_revision}",
        ]
        if item.post_status == "succeeded":
            details.extend((
                f"Post-event dynamic state: {item.post_state!r}",
                f"Post-event topology revision: {item.post_topology_revision}",
            ))
        else:
            details.append("Post-event electrical solution: unavailable; no successful post-state is claimed.")
            details.append(f"Observed detached topology revision after dispatch: {item.post_topology_revision}")
        self._discontinuity_details.setText(" | ".join(details))

        def format_value(value: object, quantity: str) -> str:
            def complex_value(component: complex) -> str:
                return f"{component.real:.7g} {component.imag:+.7g}j"
            if quantity == "Terminal voltage":
                return complex_value(value)
            if quantity == "Branch current":
                return f"I₁ {complex_value(value[0])}; I₂ {complex_value(value[1])}"
            if quantity == "Electrical power":
                return f"P {float(value[0]):.7g}; Q {float(value[1]):.7g}"
            if quantity == "Switch availability":
                return "Available" if value else "Unavailable"
            return "Closed" if value else "Open"

        rows: list[tuple[str, str, str, str]] = []
        channel_groups = (
            ("Terminal voltage", item.pre_terminal_voltages, item.post_terminal_voltages),
            ("Branch current", item.pre_branch_currents, item.post_branch_currents),
            ("Electrical power", item.pre_electrical_powers, item.post_electrical_powers),
            ("Switch state", item.pre_switch_states, item.post_switch_states),
            ("Switch availability", item.pre_switch_availability_states, item.post_switch_availability_states),
        )
        for quantity, pre_values, post_values in channel_groups:
            pre = dict(pre_values or {})
            post = dict(post_values or {}) if item.post_status == "succeeded" else {}
            for identity in sorted(set(pre) | set(post), key=str):
                before = format_value(pre[identity], quantity) if identity in pre else "Not recorded"
                if item.post_status != "succeeded":
                    after = "Unavailable — post-event solve not successful"
                elif post_values is None or identity not in post:
                    after = "Not recorded"
                else:
                    after = format_value(post[identity], quantity)
                rows.append((quantity, str(identity), before, after))

        self._boundary_comparison.setRowCount(len(rows))
        for row_index, (quantity, identity, before, after) in enumerate(rows):
            for column, value in enumerate((quantity, identity, before, after)):
                self._boundary_comparison.setItem(
                    row_index, column, QTableWidgetItem(str(value))
                )
        if not rows:
            self._boundary_comparison.setRowCount(1)
            self._boundary_comparison.setItem(
                0, 0, QTableWidgetItem("No terminal, branch, power or switch records were published.")
            )
            self._boundary_comparison.setSpan(0, 0, 1, 4)
        self._boundary_comparison.resizeColumnsToContents()
        self._seek_playback_time(item.time_s, source="event discontinuity")

    def _show_selected_boundary_identity_details(
        self, row: int, _column: int, _previous_row: int, _previous_column: int
    ) -> None:
        """Show all persisted boundary quantities for the selected stable identity."""
        if row < 0 or row >= self._boundary_comparison.rowCount():
            self._boundary_equipment_details.setText(
                "Select an equipment identity in the boundary comparison to inspect its recorded evidence."
            )
            return
        identity_item = self._boundary_comparison.item(row, 1)
        if identity_item is None:
            self._boundary_equipment_details.setText("No recorded equipment identity is available for this row.")
            return
        identity = identity_item.text()
        evidence = []
        for index in range(self._boundary_comparison.rowCount()):
            recorded_identity = self._boundary_comparison.item(index, 1)
            if recorded_identity is None or recorded_identity.text() != identity:
                continue
            cells = [
                self._boundary_comparison.item(index, column)
                for column in range(4)
            ]
            if any(cell is None for cell in cells):
                continue
            evidence.append(
                f"{cells[0].text()}: pre={cells[2].text()}; post={cells[3].text()}"
            )
        self._boundary_equipment_details.setText(
            f"Recorded identity: {identity} | "
            + (" | ".join(evidence) if evidence else "No additional boundary quantities were recorded.")
        )

    def _show_selected_quality_details(self, row: int) -> None:
        model = self._model
        if model is None or row < 0 or row >= len(model.algebraic_quality):
            self._quality_details.setText("Select a recorded sample to inspect algebraic solver quality.")
            return
        quality = model.algebraic_quality[row]

        def display(value: object) -> str:
            return "unavailable" if value is None else str(value)

        details = [
            f"Recorded sample: {quality.sample_index} at {quality.time_s:.12g} s",
            f"Solver-reported time: {display(quality.solver_time_s)}",
            f"Status: {quality.status}",
            f"Accepted: {quality.accepted}; quality verified: {quality.quality_verified}",
            f"Solver: {quality.solver_name}",
            (
                f"Absolute residual: {display(quality.absolute_residual_norm)}; "
                f"normalized residual: {display(quality.normalized_residual)}; "
                f"tolerance: {display(quality.residual_tolerance)}"
            ),
            (
                f"Condition estimate: {display(quality.condition_number)}; "
                f"limit: {display(quality.condition_limit)}"
            ),
            f"Bus IDs: {quality.bus_ids}",
            f"Topology revision: {display(quality.topology_revision)}",
            f"Source IDs: {quality.source_ids}",
            (
                f"Active fault: {display(quality.active_fault_id)} / "
                f"{display(quality.active_fault_type)} / Bus {display(quality.active_fault_bus_id)}"
            ),
            f"Bus voltages: {dict(quality.bus_voltages)!r}",
            f"Study provenance: {dict(quality.study_provenance)!r}",
        ]
        if quality.diagnostics:
            details.append(f"Diagnostics: {'; '.join(quality.diagnostics)}")
        self._quality_details.setText(" | ".join(details))

    def _render_selected_signal(self, _index: int = -1) -> None:
        model = self._model
        if model is None:
            return
        signal_id = self._signal_combo.currentData()
        signal = next((item for item in model.signals if item.signal_id == signal_id), None)
        chart = QChart()
        if signal is None or model.sample_count == 0 or not signal.values:
            self._playback_marker = None
            self._playback_x_axis = None
            self._signal_details.setText(
                "Signal data unavailable in this published result. No values or channels are inferred."
            )
            chart.setTitle("No source samples are available for this signal.")
            self._chart_view.setChart(chart)
            return

        def identity(value: str | None) -> str:
            return value if value else "not recorded"

        source_first = signal.source_indices[0]
        source_last = signal.source_indices[-1]
        displayed_count = len(signal.values)
        source_count = model.source_sample_count
        coverage = (
            f"{displayed_count}/{source_count} source samples "
            f"({displayed_count / source_count * 100:.2f}% displayed)"
            if source_count else f"{displayed_count} displayed samples; source count unavailable"
        )
        self._signal_details.setText(
            f"Availability: recorded | Quantity: {signal.quantity} | Unit: {signal.unit} | "
            f"Machine: {identity(signal.machine_id)} | Bus: {identity(signal.bus_id)} | "
            f"Equipment: {identity(signal.equipment_id)} | Component: {identity(signal.component)}\n"
            f"Sample coverage: {coverage} | Display policy: {model.display_policy} | "
            f"Original source indices: {source_first}–{source_last} | "
            f"Time window: {model.time_s[0]:.9g}–{model.time_s[-1]:.9g} s | "
            f"Value range: {min(signal.values):.9g} to {max(signal.values):.9g} {signal.unit}"
        )

        line = QLineSeries()
        line.setName(signal.label)
        for position, source_index in enumerate(signal.source_indices):
            # The time vector is the bounded display window; source_index is
            # provenance into the authoritative solver trajectory, not a
            # positional index into this compacted display vector.
            line.append(model.time_s[position], signal.values[position])
        chart.addSeries(line)

        trace_min = model.time_s[0]
        trace_max = model.time_s[-1]
        x_min = trace_min
        x_max = trace_max
        selected_event_row = self._event_list.currentRow()
        if 0 <= selected_event_row < len(model.events) and trace_max > trace_min:
            selected_event = model.events[selected_event_row]
            focus_time = selected_event.marker_time
            if trace_min <= focus_time <= trace_max:
                # Focus is a view-only axis range. It uses the existing displayed
                # time vector and never changes samples, source indices or events.
                full_span = trace_max - trace_min
                focus_span = min(full_span, max(full_span * 0.10, 1e-9))
                half_span = focus_span / 2.0
                x_min = max(trace_min, focus_time - half_span)
                x_max = min(trace_max, focus_time + half_span)
                if x_max - x_min < focus_span:
                    if x_min == trace_min:
                        x_max = min(trace_max, x_min + focus_span)
                    elif x_max == trace_max:
                        x_min = max(trace_min, x_max - focus_span)
        if x_min == x_max:
            x_min -= 0.5
            x_max += 0.5
        y_min = min(signal.values)
        y_max = max(signal.values)
        if y_min == y_max:
            padding = max(abs(y_min) * 0.05, 1e-6)
        else:
            padding = (y_max - y_min) * 0.05
        y_min -= padding
        y_max += padding

        x_axis = QValueAxis(chart)
        x_axis.setTitleText("Time (s)")
        x_axis.setRange(x_min, x_max)
        y_axis = QValueAxis(chart)
        y_axis.setTitleText(signal.unit)
        y_axis.setRange(y_min, y_max)
        chart.addAxis(x_axis, Qt.AlignmentFlag.AlignBottom)
        chart.addAxis(y_axis, Qt.AlignmentFlag.AlignLeft)
        line.attachAxis(x_axis)
        line.attachAxis(y_axis)

        # Each event marker is a vertical line at the actual recorded dispatch
        # time. The separate event list preserves all events, including events
        # outside the displayed time interval and simultaneous events.
        for event in model.events:
            marker_time = event.marker_time
            if model.time_s[0] <= marker_time <= model.time_s[-1]:
                marker = QLineSeries()
                marker.setName(event.event_id)
                marker.append(marker_time, y_min)
                marker.append(marker_time, y_max)
                chart.addSeries(marker)
                marker.attachAxis(x_axis)
                marker.attachAxis(y_axis)

        playback_marker = QLineSeries()
        playback_marker.setName("Playback cursor")
        playback_marker.append(trace_min, y_min)
        playback_marker.append(trace_min, y_max)
        playback_marker.setVisible(False)
        chart.addSeries(playback_marker)
        playback_marker.attachAxis(x_axis)
        playback_marker.attachAxis(y_axis)
        self._playback_marker = playback_marker
        self._playback_x_axis = x_axis
        frame = self._playback_session.frame if self._playback_session is not None else None
        if frame is not None and trace_min <= frame.simulation_time_s <= trace_max:
            playback_marker.clear()
            playback_marker.append(frame.simulation_time_s, y_min)
            playback_marker.append(frame.simulation_time_s, y_max)
            playback_marker.setVisible(True)
        chart.setTitle(signal.label)
        chart.legend().hide()
        self._chart_view.setChart(chart)
        focused = (
            0 <= selected_event_row < len(model.events)
            and trace_min <= model.events[selected_event_row].marker_time <= trace_max
        )
        self._message.setText(
            (
                f"Event focus: {model.events[selected_event_row].event_id} at "
                f"{model.events[selected_event_row].marker_time:.9g} s. "
                f"Showing {x_min:.9g}–{x_max:.9g} s; select Fit full trace to restore the full view. "
            )
            if focused else ""
        )
        self._message.setText(
            self._message.text()
            + (
                f"Displaying {len(signal.values)} of {model.source_sample_count} source samples "
                f"using original indices {signal.source_indices[0]}–{signal.source_indices[-1]}."
                if signal.source_indices else "No source samples are available for this signal."
            )
        )


__all__ = ["TransientResultViewWidget"]
