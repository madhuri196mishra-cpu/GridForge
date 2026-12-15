# ============================================================
# File: ui/panels/study_cases_panel.py
# GridForge V2 — Study Cases and Results Panel
# Author: Subhendu Mishra
# ============================================================

from __future__ import annotations

from typing import Callable, Iterable
from uuid import UUID

from ui.panels.transient_result_view import TransientResultViewWidget
from core.application.read_models import TransientResultPresentationReadModel

from ui.core.qt import (
    QComboBox, QDoubleValidator, QFormLayout, QLabel, QLineEdit, QListWidget,
    QPlainTextEdit, QPushButton, QTableWidget, QTableWidgetItem, QTimer, QVBoxLayout, QWidget,
)


class StudyCasesPanelWidget(QWidget):
    """Presentation surface for Application-managed Study Cases and results."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("GridForgePanel_study_cases")
        self._list = QListWidget(self)
        self._run_handler: Callable[[UUID], object] | None = None
        self._run_draft_handler: Callable[[UUID], object] | None = None
        self._active_run_button: QPushButton | None = None
        self._cancel_handler: Callable[[UUID], bool] | None = None
        self._run_error_handler: Callable[[BaseException], object] | None = None
        self._active_study_id: UUID | None = None
        self._create_handler: Callable[..., object] | None = None
        self._result_selection_handler: Callable[[UUID | None], object] | None = None
        self._case_rows: tuple[object, ...] = ()
        self._run_future = None
        self._run_timer = QTimer(self)
        self._run_timer.setInterval(100)
        self._run_timer.timeout.connect(self._poll_run_future)

        self._case_name = QLineEdit(self)
        self._case_name.setPlaceholderText("Optional Study Case name")
        self._study_type = QComboBox(self)
        self._study_type.addItem("Power Flow", "power_flow")
        self._study_type.addItem("Short-Circuit", "short_circuit")
        self._study_type.addItem("Transient Stability", "transient_stability")
        self._study_type.addItem("Contingency (N-k)", "contingency")
        self._slack_bus = QComboBox(self)
        self._fault_bus = QComboBox(self)
        self._pv_buses = QLineEdit(self)
        self._pv_buses.setPlaceholderText("Optional PV Bus IDs, comma-separated")
        self._base_mva = QLineEdit(self)
        self._base_mva.setPlaceholderText("System base MVA")
        self._fault_type = QComboBox(self)
        for label, value in (("Three-phase (3PH)", "3PH"), ("Single-line-to-ground (LG)", "LG"),
                             ("Line-to-line (LL)", "LL"), ("Double-line-to-ground (LLG)", "LLG")):
            self._fault_type.addItem(label, value)
        self._sequence_requirements = QLabel(self)
        self._sequence_requirements.setWordWrap(True)
        self._fault_type.currentIndexChanged.connect(self._update_short_circuit_sequence_guidance)
        self._update_short_circuit_sequence_guidance()
        self._fault_r = QLineEdit(self)
        self._fault_r.setPlaceholderText("Fault resistance in ohms (default 0)")
        self._fault_x = QLineEdit(self)
        self._fault_x.setPlaceholderText("Fault reactance in ohms (default 0)")
        self._end_time = QLineEdit(self)
        self._end_time.setText("10.0")
        self._dt = QLineEdit(self)
        self._dt.setText("0.01")
        self._transient_events = QPlainTextEdit(self)
        self._transient_events.setPlaceholderText(
            '[{"event_id":"evt-1","type":"fault_apply","time":1.0,"fault_type":"3PH","bus_id":"BUS-1"}, '
            '{"event_id":"evt-2","type":"fault_clear","time":1.1}]'
        )
        self._transient_events.setPlainText("[]")
        self._transient_events.setMinimumHeight(92)
        self._transient_events.setToolTip(
            "Optional JSON array of transient events. Supported types: "
            "breaker_open, breaker_close, equipment_state, fault_apply, fault_clear. "
            "The Application scheduler owns event ordering and execution."
        )
        self._contingency_elements = QLineEdit(self)
        self._contingency_elements.setPlaceholderText("Optional outage IDs; blank uses all eligible in-service equipment")
        self._contingency_element_types = QLineEdit(self)
        self._contingency_element_types.setPlaceholderText(
            "Optional canonical equipment types, e.g. line, transformer, breaker"
        )
        self._contingency_element_types.setToolTip(
            "Filter candidates using canonical Core equipment TYPE values "
            "(lowercase singular names, comma-separated). Leave blank to use "
            "all in-service candidates exposed by the active project."
        )
        self._contingency_type = QComboBox(self)
        self._contingency_type.addItem("N-1", "N-1")
        self._contingency_type.addItem("N-2", "N-2")
        self._contingency_type.addItem("N-3", "N-3")
        self._voltage_min = QLineEdit("0.95", self)
        self._voltage_max = QLineEdit("1.05", self)
        self._thermal_limit = QLineEdit("100.0", self)
        for control, minimum, maximum, decimals, hint in (
            (self._voltage_min, 0.0, 2.0, 6, "Minimum acceptable contingency bus voltage in per unit."),
            (self._voltage_max, 0.0, 2.0, 6, "Maximum acceptable contingency bus voltage in per unit."),
            (self._thermal_limit, 0.0, 100000.0, 4, "Maximum line thermal loading percentage."),
        ):
            control.setValidator(QDoubleValidator(minimum, maximum, decimals, control))
            control.setMinimumWidth(150)
            control.setToolTip(hint)

        # Keep numeric study inputs editable as text while rejecting non-numeric
        # keystrokes early. Application/StudyService validation remains authoritative.
        for control, minimum, maximum, decimals, hint in (
            (self._base_mva, 1e-9, 1e9, 8, "Positive system base in MVA."),
            (self._fault_r, 0.0, 1e9, 8, "Non-negative fault resistance in ohms."),
            (self._fault_x, -1e9, 1e9, 8, "Signed fault reactance in ohms; negative values represent capacitive reactance."),
            (self._end_time, 1e-9, 1e9, 8, "Positive transient simulation end time in seconds."),
            (self._dt, 1e-9, 1e9, 10, "Positive transient integration time step in seconds."),
        ):
            control.setValidator(QDoubleValidator(minimum, maximum, decimals, control))
            control.setMinimumWidth(150)
            control.setToolTip(hint)
        self._case_name.setMinimumWidth(150)
        self._pv_buses.setMinimumWidth(150)
        self._case_name.setToolTip("Optional descriptive name for this study case.")
        self._pv_buses.setToolTip(
            "Optional comma-separated Bus IDs for PV bus definitions; use IDs from the current network."
        )

        form = QFormLayout()
        form.addRow("Case name", self._case_name)
        form.addRow("Study type", self._study_type)
        form.addRow("Slack Bus (PF / transient init.)", self._slack_bus)
        form.addRow("PV Bus IDs (comma-separated)", self._pv_buses)
        form.addRow("System base MVA", self._base_mva)
        form.addRow("Fault Bus (short-circuit)", self._fault_bus)
        form.addRow("Fault type", self._fault_type)
        form.addRow("Sequence-network requirements", self._sequence_requirements)
        form.addRow("Fault resistance (Ω)", self._fault_r)
        form.addRow("Fault reactance (Ω)", self._fault_x)
        form.addRow("Transient end time (s)", self._end_time)
        form.addRow("Transient step (s)", self._dt)
        form.addRow("Transient event scenario (JSON)", self._transient_events)
        form.addRow("Contingency order", self._contingency_type)
        form.addRow("Outage element IDs", self._contingency_elements)
        form.addRow("Eligible equipment types", self._contingency_element_types)
        form.addRow("Contingency voltage minimum (p.u.)", self._voltage_min)
        form.addRow("Contingency voltage maximum (p.u.)", self._voltage_max)
        form.addRow("Contingency thermal limit (%)", self._thermal_limit)
        self._create = QPushButton("Create Study Case", self)
        self._create.clicked.connect(self._create_study_case)

        self._result_heading = QLabel("Study Results", self)
        self._result_list = QListWidget(self)
        self._comparison_table = QTableWidget(self)
        self._comparison_table.setColumnCount(5)
        self._comparison_table.setHorizontalHeaderLabels(("Electrical Quantity", "Left", "Right", "Delta (R-L)", "Unit / Base"))
        self._comparison_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._comparison_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._comparison_table.setVisible(False)
        self._contingency_filter = QComboBox(self)
        self._contingency_filter.addItem("All outcomes", "all")
        self._contingency_filter.addItem("Failed / non-converged", "failed")
        self._contingency_filter.addItem("Engineering violations", "violations")
        self._contingency_filter.addItem("No violations", "clear")
        self._contingency_filter.currentIndexChanged.connect(self._render_contingency_table)
        self._contingency_search = QLineEdit(self)
        self._contingency_search.setPlaceholderText("Filter case or outage equipment ID…")
        self._contingency_search.textChanged.connect(self._render_contingency_table)
        self._contingency_table = QTableWidget(self)
        self._contingency_table.setColumnCount(7)
        self._contingency_table.setHorizontalHeaderLabels((
            "Contingency Case", "Outage Equipment", "Outcome", "Convergence",
            "Violations", "Highest Severity", "Violation Equipment",
        ))
        self._contingency_navigation_handler: Callable[[tuple[str, ...]], object] | None = None
        self._contingency_table.cellClicked.connect(self._on_contingency_case_clicked)
        self._contingency_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._contingency_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._contingency_table.setSortingEnabled(True)
        self._contingency_table.setVisible(False)
        self._contingency_result_value = None
        self._transient_result_view = TransientResultViewWidget(self)
        self._archive_heading = QLabel("Archived Executions", self)
        self._archive_search = QLineEdit(self)
        self._archive_search.setPlaceholderText("Search archived Study Case, type, status or record ID…")
        self._archive_search_handler: Callable[[str], object] | None = None
        self._archive_list = QListWidget(self)
        self._archive_list.setSelectionMode(QListWidget.SelectionMode.MultiSelection)
        self._archive_selection_handler: Callable[[UUID | None], object] | None = None
        self._archive_comparison_handler: Callable[[tuple[UUID, ...]], object] | None = None
        self._archive_rows: tuple[object, ...] = ()
        self._compare_archive = QPushButton("Compare Selected Executions", self)
        self._compare_archive.clicked.connect(self._compare_selected_archives)
        self._compare_archive.setEnabled(False)
        self._run = QPushButton("Run Study", self)
        self._run.clicked.connect(self._run_selected)
        self._run_draft = QPushButton("Run Draft Study", self)
        self._run_draft.setToolTip(
            "Run Power Flow or Short-Circuit on an isolated snapshot of the active SLD document draft."
        )
        self._run_draft.setEnabled(False)
        self._run_draft.clicked.connect(self._run_selected_draft)
        self._cancel = QPushButton("Cancel Study", self)
        self._cancel.setEnabled(False)
        self._cancel.clicked.connect(self._cancel_active_study)
        self._list.currentRowChanged.connect(self._on_case_selected)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Create Study Case", self))
        layout.addLayout(form)
        layout.addWidget(self._create)
        layout.addWidget(self._list)
        layout.addWidget(self._run)
        layout.addWidget(self._run_draft)
        layout.addWidget(self._cancel)
        layout.addWidget(self._result_heading)
        layout.addWidget(self._result_list)
        layout.addWidget(self._comparison_table)
        layout.addWidget(self._contingency_filter)
        layout.addWidget(self._contingency_search)
        layout.addWidget(self._contingency_table)
        layout.addWidget(self._transient_result_view)
        layout.addWidget(self._archive_heading)
        layout.addWidget(self._archive_search)
        layout.addWidget(self._archive_list)
        layout.addWidget(self._compare_archive)
        self._archive_list.currentRowChanged.connect(self._on_archive_selected)
        self._archive_list.itemSelectionChanged.connect(self._update_archive_comparison_enabled)
        self._archive_search.textChanged.connect(self._on_archive_search_changed)
        self.set_result_details("Select a completed study to inspect its results.", ())

    def set_available_buses(self, bus_ids: Iterable[str]) -> None:
        """Refresh Bus choices from the Application network read model."""
        normalized = tuple(sorted({str(bus_id).strip() for bus_id in bus_ids if str(bus_id).strip()}))
        for combo in (self._slack_bus, self._fault_bus):
            previous = combo.currentText()
            existing = tuple(combo.itemText(index) for index in range(1, combo.count()))
            if existing == normalized:
                continue
            combo.clear()
            combo.addItem("Select Bus")
            combo.addItems(normalized)
            if previous in normalized:
                combo.setCurrentText(previous)

    def set_cases(self, cases: Iterable[object]) -> None:
        previous_id = self.selected_case_id()
        self._case_rows = tuple(cases)
        previous_signal_state = self._list.blockSignals(True)
        try:
            self._list.clear()
            labels = []
            for row in self._case_rows:
                study_type = str(getattr(row, "study_type", "study"))
                status = str(getattr(row, "status", "unknown"))
                status_label = {"started": "running", "ready": "ready"}.get(status, status)
                freshness = "" if bool(getattr(row, "current", True)) else " [STALE]"
                display_name = str(getattr(row, "display_name", study_type))
                message = str(getattr(row, "message", "") or "")
                suffix = f" — {message}" if message else ""
                labels.append(f"{display_name} [{status_label}]{freshness}{suffix}")
            self._list.addItems(tuple(labels))
            for index, row in enumerate(self._case_rows):
                details = tuple(getattr(row, "details", ()) or ())
                message = str(getattr(row, "message", "") or "")
                tooltip_lines = [
                    f"Study Case: {getattr(row, 'display_name', 'Study')}",
                    f"Type: {getattr(row, 'study_type', 'unknown')}",
                    f"Status: { {'started': 'running', 'ready': 'ready'}.get(str(getattr(row, 'status', 'unknown')), str(getattr(row, 'status', 'unknown'))) }",
                    f"Revision freshness: {'CURRENT' if bool(getattr(row, 'current', True)) else 'STALE'}",
                ]
                if message:
                    tooltip_lines.append(f"Status detail: {message}")
                tooltip_lines.extend(details)
                self._list.item(index).setToolTip("\n".join(tooltip_lines))
            restored_index = next((i for i, row in enumerate(self._case_rows)
                                   if getattr(row, "study_id", None) == previous_id), -1)
            if restored_index >= 0:
                self._list.setCurrentRow(restored_index)
            elif self._case_rows:
                self._list.setCurrentRow(0)
        finally:
            self._list.blockSignals(previous_signal_state)
        self._on_case_selected(self._list.currentRow())
        if not self._case_rows:
            self.set_result_details("No study results are available.", ())

    def set_create_handler(self, handler: Callable[..., object] | None) -> None:
        self._create_handler = handler

    def set_run_handler(self, handler: Callable[[UUID], object] | None) -> None:
        self._run_handler = handler

    def set_run_draft_handler(self, handler: Callable[[UUID], object] | None) -> None:
        self._run_draft_handler = handler
        self._update_draft_run_enabled()

    def set_cancel_handler(self, handler: Callable[[UUID], bool] | None) -> None:
        self._cancel_handler = handler

    def set_run_error_handler(self, handler: Callable[[BaseException], object] | None) -> None:
        self._run_error_handler = handler

    def set_result_selection_handler(self, handler: Callable[[UUID | None], object] | None) -> None:
        self._result_selection_handler = handler
        if handler is not None:
            handler(self.selected_case_id())

    def set_archive_search_handler(
        self, handler: Callable[[str], object] | None
    ) -> None:
        self._archive_search_handler = handler
        if handler is not None:
            handler(self._archive_search.text())

    def _on_archive_search_changed(self, value: str) -> None:
        if self._archive_search_handler is not None:
            self._archive_search_handler(str(value))

    def set_archived_results(self, records: Iterable[object]) -> None:
        """Render durable execution history independently from active Study Cases."""
        previous_id = self.selected_archived_record_id()
        self._archive_rows = tuple(records)
        blocked = self._archive_list.blockSignals(True)
        try:
            self._archive_list.clear()
            for row in self._archive_rows:
                label = (
                    f"{getattr(row, 'study_type', 'study')} "
                    f"[{getattr(row, 'status', 'unknown')}] — "
                    f"{getattr(row, 'saved_at', '')} — "
                    f"{str(getattr(row, 'record_id', ''))[:8]}"
                )
                self._archive_list.addItem(label)
                item = self._archive_list.item(self._archive_list.count() - 1)
                item.setData(32, getattr(row, "record_id", None))
                tooltip = [
                    f"Archive record: {getattr(row, 'record_id', 'unknown')}",
                    f"Saved at (UTC): {getattr(row, 'saved_at', 'unknown')}",
                    f"Study Case: {getattr(row, 'study_id', 'unknown')}",
                    f"Project: {getattr(row, 'project_id', 'unknown')}",
                    f"Activation generation: {getattr(row, 'activation_generation', 'unknown')}",
                    f"Source revision: {getattr(row, 'source_revision', 'unknown')}",
                    f"Study type/status: {getattr(row, 'study_type', 'unknown')} / {getattr(row, 'status', 'unknown')}",
                ]
                message = str(getattr(row, "message", "") or "").strip()
                if message:
                    tooltip.append(f"Message: {message}")
                item.setToolTip("\n".join(tooltip))
            restored = next((
                index for index, row in enumerate(self._archive_rows)
                if getattr(row, "record_id", None) == previous_id
            ), -1)
            if restored >= 0:
                self._archive_list.setCurrentRow(restored)
        finally:
            self._archive_list.blockSignals(blocked)
        self._update_archive_comparison_enabled()

    def set_archive_selection_handler(
        self, handler: Callable[[UUID | None], object] | None
    ) -> None:
        self._archive_selection_handler = handler
        if handler is not None:
            handler(self.selected_archived_record_id())

    def set_archive_comparison_handler(
        self, handler: Callable[[tuple[UUID, ...]], object] | None
    ) -> None:
        self._archive_comparison_handler = handler
        self._update_archive_comparison_enabled()

    def _update_archive_comparison_enabled(self) -> None:
        selected_count = len(self.selected_archived_record_ids())
        self._compare_archive.setEnabled(
            self._archive_comparison_handler is not None and selected_count == 2
        )
        self._compare_archive.setToolTip(
            "Select exactly two archived executions to compare their provenance and compatible numerical values."
            if selected_count == 2
            else "Select exactly two archived executions to enable comparison."
        )

    def selected_archived_record_ids(self) -> tuple[UUID, ...]:
        values = []
        for item in self._archive_list.selectedItems():
            value = item.data(32)
            if isinstance(value, UUID):
                values.append(value)
        return tuple(values)

    def _compare_selected_archives(self) -> None:
        if self._archive_comparison_handler is not None:
            self._archive_comparison_handler(self.selected_archived_record_ids())

    def selected_archived_record_id(self) -> UUID | None:
        item = self._archive_list.currentItem()
        value = item.data(32) if item is not None else None
        return value if isinstance(value, UUID) else None

    def _on_archive_selected(self, _index: int) -> None:
        self._update_archive_comparison_enabled()
        if self._archive_selection_handler is not None:
            self._archive_selection_handler(self.selected_archived_record_id())

    def set_transient_playback_frame_handler(self, handler) -> None:
        """Bind a read-only consumer for exact transient playback frames."""
        self._transient_result_view.set_playback_frame_handler(handler)

    def set_transient_result(self, result: TransientResultPresentationReadModel) -> None:
        """Display complete aligned transient samples and their event timeline."""
        self._contingency_result_value = None
        self._contingency_table.setVisible(False)
        self._contingency_filter.setVisible(False)
        self._contingency_search.setVisible(False)
        self._comparison_table.setRowCount(0)
        self._comparison_table.setVisible(False)
        self._result_heading.setText(
            "Archived Transient Stability Result"
            if result.historical
            else "Transient Stability Result"
        )
        self._result_list.clear()
        self._result_list.addItem(
            "Complete engineering series and event history are shown below."
        )
        self._transient_result_view.set_result(result)
        self._transient_result_view.setVisible(True)


    def set_archive_comparison_result(self, result: object) -> None:
        """Render the Application comparison read model without recalculating values."""
        self._contingency_result_value = None
        self._contingency_table.setVisible(False)
        self._contingency_filter.setVisible(False)
        self._contingency_search.setVisible(False)
        self._transient_result_view.clear_result()
        self._result_heading.setText("Archived Study Execution Comparison")
        self._result_list.clear()
        left = getattr(result, "left", None)
        right = getattr(result, "right", None)
        summary = (
            f"Compatibility: {'COMPATIBLE' if getattr(result, 'compatible', False) else 'INCOMPATIBLE'}",
            str(getattr(result, "compatibility_message", "")),
            f"Same source revision: {getattr(result, 'same_source_revision', 'unknown')}",
            f"Same activation generation: {getattr(result, 'same_activation_generation', 'unknown')}",
            f"Numerical comparison: {getattr(result, 'numeric_comparison_status', 'unknown')}",
        )
        for line in summary:
            self._result_list.addItem(line)
        for label, record in (("LEFT", left), ("RIGHT", right)):
            if record is None:
                continue
            for line in (
                f"{label} — Study Case: {getattr(record, 'study_id', 'unknown')}",
                f"{label} — Project: {getattr(record, 'project_id', 'unknown')}",
                f"{label} — Record / saved: {getattr(record, 'record_id', 'unknown')} / {getattr(record, 'saved_at', 'unknown')}",
                f"{label} — Type / status: {getattr(record, 'study_type', 'unknown')} / {getattr(record, 'status', 'unknown')}",
                f"{label} — Activation / source revision: {getattr(record, 'activation_generation', 'unknown')} / {getattr(record, 'source_revision', 'unknown')}",
            ):
                self._result_list.addItem(line)
        deltas = tuple(getattr(result, "numeric_deltas", ()) or ())
        self._comparison_table.setRowCount(len(deltas))
        for row_index, delta in enumerate(deltas):
            values = (
                getattr(delta, "path", "—"),
                getattr(delta, "left_value", "—"),
                getattr(delta, "right_value", "—"),
                getattr(delta, "delta", "—"),
                " / ".join(str(value) for value in (getattr(delta, "unit", None), getattr(delta, "base", None)) if value not in (None, "")) or "—",
            )
            for column, value in enumerate(values):
                self._comparison_table.setItem(row_index, column, QTableWidgetItem(str(value)))
        self._comparison_table.setVisible(bool(deltas))
        self._comparison_table.resizeColumnsToContents()

    def set_contingency_navigation_handler(
        self, handler: Callable[[tuple[str, ...]], object] | None
    ) -> None:
        """Bind row-click navigation to the canonical SLD selection owner."""
        if handler is not None and not callable(handler):
            raise TypeError("contingency navigation handler must be callable or None.")
        self._contingency_navigation_handler = handler

    def _on_contingency_case_clicked(self, row: int, _column: int) -> None:
        if self._contingency_navigation_handler is None:
            return
        item = self._contingency_table.item(row, 0)
        targets = item.data(32) if item is not None else ()
        identities = tuple(str(value) for value in (targets or ()) if str(value).strip())
        if identities:
            self._contingency_navigation_handler(identities)

    def set_contingency_result(self, value: object) -> None:
        """Render Application-published contingency cases in a read-only, filterable table."""
        self._contingency_result_value = value
        self._transient_result_view.clear_result()
        self._transient_result_view.setVisible(False)
        self._comparison_table.setRowCount(0)
        self._comparison_table.setVisible(False)
        self._contingency_filter.setCurrentIndex(0)
        self._contingency_search.clear()
        self._render_contingency_table()

    def _render_contingency_table(self, *_args: object) -> None:
        value = self._contingency_result_value
        cases = tuple(getattr(value, "cases", ()) or ()) if value is not None else ()
        outcome_filter = str(self._contingency_filter.currentData() or "all")
        query = self._contingency_search.text().strip().casefold()
        rows = []
        for index, case in enumerate(cases):
            outages = tuple(getattr(case, "outages", ()) or ())
            violations = tuple(getattr(case, "violations", ()) or ())
            success = bool(getattr(case, "success", False))
            converged = bool(getattr(case, "converged", False))
            if outcome_filter == "failed" and success and converged:
                continue
            if outcome_filter == "violations" and not violations:
                continue
            if outcome_filter == "clear" and violations:
                continue
            case_id = str(getattr(case, "case_id", f"case-{index + 1}"))
            outage_ids = tuple(str(item) for item in outages if str(item).strip())
            outage_text = ", ".join(outage_ids) or "Not reported"
            violation_ids = tuple(dict.fromkeys(
                str(getattr(item, "element_id", "")).strip()
                for item in violations
                if str(getattr(item, "element_id", "")).strip()
            ))
            violation_text = ", ".join(violation_ids) or "—"
            if query and not any(
                query in text.casefold()
                for text in (case_id, outage_text, violation_text)
            ):
                continue
            severity_values = tuple(
                getattr(item, "severity", None) for item in violations
                if getattr(item, "severity", None) is not None
            )
            numeric_severities = tuple(
                float(item) for item in severity_values
                if isinstance(item, (int, float)) and not isinstance(item, bool)
            )
            if numeric_severities:
                highest = f"{max(numeric_severities):g}"
            else:
                highest = max((str(item) for item in severity_values), default="—")
            outcome = "Passed" if success else "Failed"
            if not converged:
                outcome = "Non-converged" if success else "Failed / non-converged"
            rows.append((
                case_id, outage_text, outcome,
                "Converged" if converged else "Not converged",
                str(len(violations)), highest, violation_text,
                tuple(dict.fromkeys((*violation_ids, *outage_ids))),
            ))
        self._contingency_table.setSortingEnabled(False)
        self._contingency_table.setRowCount(len(rows))
        for row_index, values in enumerate(rows):
            for column, item in enumerate(values[:7]):
                cell = QTableWidgetItem(str(item))
                if column == 0:
                    cell.setData(32, values[7])
                self._contingency_table.setItem(row_index, column, cell)
        self._contingency_table.setSortingEnabled(True)
        self._contingency_table.setVisible(value is not None)
        self._contingency_table.resizeColumnsToContents()
        self._contingency_filter.setVisible(value is not None)
        self._contingency_search.setVisible(value is not None)

    def set_result_details(self, title: str, lines: Iterable[str]) -> None:
        self._contingency_result_value = None
        self._contingency_table.setVisible(False)
        self._contingency_filter.setVisible(False)
        self._contingency_search.setVisible(False)
        self._comparison_table.setRowCount(0)
        self._comparison_table.setVisible(False)
        self._transient_result_view.clear_result()
        self._result_heading.setText(str(title))
        self._result_list.clear()
        values = tuple(str(line) for line in lines)
        self._result_list.addItems(values if values else ("No numerical result payload is available.",))

    def select_case(self, study_id: UUID) -> None:
        index = next((i for i, row in enumerate(self._case_rows)
                      if getattr(row, "study_id", None) == study_id), -1)
        if index >= 0:
            self._list.setCurrentRow(index)

    def selected_case(self) -> object | None:
        index = self._list.currentRow()
        return self._case_rows[index] if 0 <= index < len(self._case_rows) else None

    @property
    def transient_result_model(self) -> TransientResultPresentationReadModel | None:
        """Expose the immutable model currently displayed by the transient result view."""
        return self._transient_result_view._model

    def selected_case_id(self) -> UUID | None:
        row = self.selected_case()
        study_id = getattr(row, "study_id", None) if row is not None else None
        return study_id if isinstance(study_id, UUID) else None

    def _on_case_selected(self, _index: int) -> None:
        self._update_draft_run_enabled()
        if self._result_selection_handler is not None:
            self._result_selection_handler(self.selected_case_id())

    def _update_draft_run_enabled(self) -> None:
        row = self.selected_case()
        supported = getattr(row, "study_type", None) in {"power_flow", "short_circuit"}
        self._run_draft.setEnabled(
            self._run_future is None
            and self._run_draft_handler is not None
            and supported
        )

    def _update_short_circuit_sequence_guidance(self, *_args: object) -> None:
        fault_type = str(self._fault_type.currentData() or "").strip().upper()
        requirements = {
            "3PH": ("positive (Z1)", "Positive-sequence network data is required."),
            "LL": ("positive (Z1) and negative (Z2)", "Positive- and negative-sequence network data are required."),
            "LG": ("positive (Z1), negative (Z2), and zero (Z0)", "All three sequence networks are required; zero-sequence data is never inferred."),
            "LLG": ("positive (Z1), negative (Z2), and zero (Z0)", "All three sequence networks are required; zero-sequence data is never inferred."),
        }
        detail, explanation = requirements.get(
            fault_type,
            ("sequence data determined by fault type", "Select a supported fault type."),
        )
        self._sequence_requirements.setText(f"{detail}. {explanation}")
        self._sequence_requirements.setToolTip(
            "Sequence impedances are prepared from canonical in-service Core equipment "
            "and transformer grounding/winding configuration. This panel does not "
            "create a parallel sequence-network authority."
        )

    def _create_study_case(self) -> None:
        if self._create_handler is None:
            return
        created = self._create_handler(
            str(self._study_type.currentData()),
            self._case_name.text(),
            self._slack_bus.currentText(),
            tuple(v.strip() for v in self._pv_buses.text().split(",") if v.strip()),
            self._base_mva.text(),
            self._fault_bus.currentText(),
            str(self._fault_type.currentData()),
            self._fault_r.text().strip() or "0",
            self._fault_x.text().strip() or "0",
            self._end_time.text(),
            self._dt.text(),
            self._contingency_elements.text(),
            str(self._contingency_type.currentData()),
            self._voltage_min.text(),
            self._voltage_max.text(),
            self._thermal_limit.text(),
            self._contingency_element_types.text(),
            self._transient_events.toPlainText(),
        )
        if created is not None:
            self._case_name.clear()
            self._pv_buses.clear()

    def _start_run(
        self,
        study_id: UUID | None,
        handler: Callable[[UUID], object] | None,
        button: QPushButton,
    ) -> None:
        if study_id is None or handler is None or self._run_future is not None:
            return
        submitted = handler(study_id)
        if not callable(getattr(submitted, "done", None)):
            return
        self._run_future = submitted
        self._active_study_id = study_id
        self._active_run_button = button
        self._run.setEnabled(False)
        self._run_draft.setEnabled(False)
        button.setText("Study queued…")
        self._cancel.setEnabled(True)
        self._run_timer.start()

    def _run_selected(self) -> None:
        self._start_run(self.selected_case_id(), self._run_handler, self._run)

    def _run_selected_draft(self) -> None:
        self._start_run(self.selected_case_id(), self._run_draft_handler, self._run_draft)

    def _cancel_active_study(self) -> None:
        study_id = self._active_study_id
        if study_id is None or self._cancel_handler is None:
            return
        self._cancel.setEnabled(False)
        if self._cancel_handler(study_id):
            self._cancel.setText("Cancellation Requested")
        else:
            self._cancel.setEnabled(True)

    def _poll_run_future(self) -> None:
        future = self._run_future
        if future is None or not future.done():
            return
        self._run_timer.stop()
        self._run_future = None
        self._active_study_id = None
        active_button = self._active_run_button or self._run
        self._active_run_button = None
        try:
            result = future.result()
        except Exception as exc:
            if self._run_error_handler is not None:
                self._run_error_handler(exc)
            active_button.setText("Study failed")
            active_button.setToolTip(str(exc))
        else:
            status = str(getattr(result, "status", "")).strip().lower()
            message = str(getattr(result, "message", "") or "").strip()
            terminal_labels = {
                "completed": "Study completed",
                "cancelled": "Study cancelled",
                "failed": "Study failed",
            }
            label = terminal_labels.get(status, "Study finished")
            active_button.setText(label)
            active_button.setToolTip(message or f"StudyService terminal status: {status or 'not reported'}.")
        self._cancel.setEnabled(False)
        self._cancel.setText("Cancel Study")
        self._run.setEnabled(True)
        self._update_draft_run_enabled()


__all__ = ["StudyCasesPanelWidget"]
