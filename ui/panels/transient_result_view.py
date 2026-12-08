"""Dedicated presentation widget for bounded transient-stability result windows."""

from __future__ import annotations

from collections.abc import Mapping

from core.application.read_models import TransientResultPresentationReadModel
from core.application.transient_playback import TransientPlaybackFrame, TransientPlaybackSession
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
        self.setObjectName("GridForgeTransientResultView")
        self._model: TransientResultPresentationReadModel | None = None
        self._signal_combo = QComboBox(self)
        self._provenance = QLabel(self)
        self._provenance.setWordWrap(True)
        self._solver_provenance = QLabel(self)
        self._solver_provenance.setWordWrap(True)
        self._chart_view = QChartView(self)
        self._chart_view.setMinimumHeight(260)
        self._playback_session: TransientPlaybackSession | None = None
        self._playback_frame_handler = None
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
        for control in (self._play, self._pause, self._stop, self._previous, self._next):
            self._playback_controls.addWidget(control)
        self._playback_controls.addWidget(QLabel("Rate", self))
        self._playback_controls.addWidget(self._rate)
        self._playback_controls.addWidget(self._cursor, 1)
        self._playback_controls.addWidget(self._playback_time)
        self._event_list = QListWidget(self)
        self._event_details = QLabel("Select an event to inspect its complete transition evidence.", self)
        self._quality_list = QListWidget(self)
        self._discontinuity_list = QListWidget(self)
        self._discontinuity_details = QLabel("Select an event boundary to inspect its pre/post electrical states.", self)
        self._discontinuity_details.setWordWrap(True)
        self._quality_details = QLabel("Select a recorded sample to inspect algebraic solver quality.", self)
        self._quality_details.setWordWrap(True)
        self._event_details.setWordWrap(True)
        self._message = QLabel("Select a transient signal to inspect its complete time series.", self)
        self._message.setWordWrap(True)

        signal_row = QHBoxLayout()
        signal_row.addWidget(QLabel("Signal", self))
        signal_row.addWidget(self._signal_combo, 1)

        layout = QVBoxLayout(self)
        layout.addWidget(self._provenance)
        layout.addWidget(self._solver_provenance)
        layout.addLayout(signal_row)
        layout.addWidget(self._chart_view)
        layout.addLayout(self._playback_controls)
        layout.addWidget(QLabel("Event timeline (solver dispatch order)", self))
        layout.addWidget(self._event_list)
        layout.addWidget(self._event_details)
        layout.addWidget(QLabel("Algebraic solver quality (recorded samples)", self))
        layout.addWidget(self._quality_list)
        layout.addWidget(self._quality_details)
        layout.addWidget(QLabel("Event discontinuities (pre/post sides)", self))
        layout.addWidget(self._discontinuity_list)
        layout.addWidget(self._discontinuity_details)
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
        self._quality_list.currentRowChanged.connect(self._show_selected_quality_details)
        self._discontinuity_list.currentRowChanged.connect(self._show_selected_discontinuity_details)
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
        if self._playback_frame_handler is not None:
            self._playback_frame_handler(frame)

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
        self._event_list.clear()
        self._event_details.clear()
        self._quality_list.clear()
        self._quality_details.clear()
        self._discontinuity_list.clear()
        self._discontinuity_details.clear()
        self._provenance.clear()
        self._solver_provenance.clear()
        self._message.setText("Select a transient result to inspect its time series.")
        self._chart_view.setChart(QChart())
        self.setVisible(False)

    def _show_selected_event_details(self, row: int) -> None:
        model = self._model
        if model is None or row < 0 or row >= len(model.events):
            self._event_details.setText("Select an event to inspect its transition evidence.")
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
        self._event_details.setText(" | ".join(details))

    def _show_selected_discontinuity_details(self, row: int) -> None:
        model = self._model
        if model is None or row < 0 or row >= len(model.discontinuities):
            self._discontinuity_details.setText("Select an event boundary to inspect its pre/post electrical states.")
            return
        item = model.discontinuities[row]
        details = [
            f"Boundary: {item.time_s:.12g} s",
            f"Events: {item.event_ids}",
            f"Post-state status: {item.post_status}",
            f"Pre-event dynamic state: {item.pre_state!r}",
            f"Pre-event terminal voltages: {dict(item.pre_terminal_voltages)!r}",
            f"Pre-event electrical powers: {dict(item.pre_electrical_powers)!r}",
            f"Pre-event topology revision: {item.pre_topology_revision}",
        ]
        if item.post_status == "succeeded":
            details.extend((
                f"Post-event dynamic state: {item.post_state!r}",
                f"Post-event terminal voltages: {dict(item.post_terminal_voltages or {})!r}",
                f"Post-event electrical powers: {dict(item.post_electrical_powers or {})!r}",
                f"Post-event topology revision: {item.post_topology_revision}",
            ))
        else:
            details.append("Post-event electrical solution: unavailable; no successful post-state is claimed.")
            details.append(f"Observed detached topology revision after dispatch: {item.post_topology_revision}")
        self._discontinuity_details.setText(" | ".join(details))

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
        if signal is None or model.sample_count == 0:
            chart.setTitle("No source samples are available for this signal.")
            self._chart_view.setChart(chart)
            return

        line = QLineSeries()
        line.setName(signal.label)
        for position, source_index in enumerate(signal.source_indices):
            # The time vector is the bounded display window; source_index is
            # provenance into the authoritative solver trajectory, not a
            # positional index into this compacted display vector.
            line.append(model.time_s[position], signal.values[position])
        chart.addSeries(line)

        x_min = model.time_s[0]
        x_max = model.time_s[-1]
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

        chart.setTitle(signal.label)
        chart.legend().hide()
        self._chart_view.setChart(chart)
        self._message.setText(
            f"Displaying {len(signal.values)} of {model.source_sample_count} source samples "
            f"using original indices {signal.source_indices[0]}–{signal.source_indices[-1]}."
            if signal.source_indices else "No source samples are available for this signal."
        )


__all__ = ["TransientResultViewWidget"]
