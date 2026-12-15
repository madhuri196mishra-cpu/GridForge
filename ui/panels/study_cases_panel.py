# ============================================================
# File: ui/panels/study_cases_panel.py
# GridForge V2 — Study Cases and Results Panel
# Author: Subhendu Mishra
# ============================================================

from __future__ import annotations

from collections.abc import Mapping
from typing import Callable, Iterable
from uuid import UUID

from ui.panels.transient_result_view import TransientResultViewWidget
from core.application.read_models import TransientResultPresentationReadModel

from ui.core.qt import (
    QComboBox, QDoubleValidator, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QFileDialog, QMessageBox, QPlainTextEdit, QPushButton, QTableWidget, QTableWidgetItem, QTimer, QVBoxLayout, QWidget,
)


def _result_field(value: object, name: str, default: object = None) -> object:
    """Read a live dataclass field or a detached archive dataclass mapping."""
    if isinstance(value, Mapping):
        fields = value.get("fields")
        if isinstance(fields, Mapping) and name in fields:
            return fields[name]
        return value.get(name, default)
    return getattr(value, name, default)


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
        self._protection_catalog_handler: Callable[[], tuple[tuple[object, ...], tuple[object, ...]]] | None = None
        self._protection_functions: tuple[object, ...] = ()
        self._protection_bindings: tuple[object, ...] = ()
        self._result_selection_handler: Callable[[UUID | None], object] | None = None
        self._selection_changed_handler: Callable[[object | None], object] | None = None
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
        self._study_type.addItem("Protection Study", "protection")
        self._protection_evaluation_time = QLineEdit("0.0", self)
        self._protection_evaluation_step = QLineEdit(self)
        self._protection_evaluation_step.setPlaceholderText("Optional evaluation step (s)")
        self._protection_scenario_id = QLineEdit(self)
        self._protection_scenario_id.setPlaceholderText("Optional fault scenario ID; blank uses configured live snapshot")
        self._protection_downstream = QComboBox(self)
        self._protection_downstream.addItem("Select downstream function…", None)
        self._protection_downstream_binding = QComboBox(self)
        self._protection_downstream_binding.addItem("Select downstream CT binding…", None)
        self._protection_upstream = QComboBox(self)
        self._protection_upstream.addItem("Select upstream function…", None)
        self._protection_upstream_binding = QComboBox(self)
        self._protection_upstream_binding.addItem("Select upstream CT binding…", None)
        self._protection_breaker_time = QLineEdit(self)
        self._protection_breaker_time.setPlaceholderText("Nominal downstream breaker clearing time (s)")
        self._protection_breaker_time_max = QLineEdit(self)
        self._protection_breaker_time_max.setPlaceholderText("Optional maximum downstream breaker clearing time (s)")
        self._protection_breaker_time_max.setValidator(QDoubleValidator(0.0, 1e9, 8, self._protection_breaker_time_max))
        self._protection_cti = QLineEdit(self)
        self._protection_cti.setPlaceholderText("Required CTI (s)")
        self._protection_scenario_rows: list[tuple[str, str, str, str, str]] = []
        self._protection_scenario_list = QListWidget(self)
        self._protection_scenario_list.setMaximumHeight(100)
        self._add_protection_scenario = QPushButton("Add Fault Scenario", self)
        self._remove_protection_scenario = QPushButton("Remove Selected Scenario", self)
        self._add_protection_scenario.clicked.connect(self._add_protection_fault_scenario)
        self._remove_protection_scenario.clicked.connect(self._remove_protection_fault_scenario)
        self._protection_coordination_rows: list[tuple[str, str, str, str, str, str, str]] = []
        self._protection_coordination_list = QListWidget(self)
        self._protection_coordination_list.setMaximumHeight(100)
        self._add_protection_pair = QPushButton("Add Coordination Pair", self)
        self._remove_protection_pair = QPushButton("Remove Selected Pair", self)
        self._add_protection_pair.clicked.connect(self._add_protection_coordination_pair)
        self._remove_protection_pair.clicked.connect(self._remove_protection_coordination_pair)
        self._study_type.currentIndexChanged.connect(self._refresh_protection_catalog)
        self._study_type.currentIndexChanged.connect(self._update_authoring_fields)
        self._protection_downstream.currentIndexChanged.connect(self._refresh_binding_choices)
        self._protection_upstream.currentIndexChanged.connect(self._refresh_binding_choices)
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
            "Optional JSON event array: breaker_open, breaker_close, equipment_state, "
            "fault_apply or fault_clear. Application owns scheduling and execution."
        )
        self._sequence_requirements = QLabel(self)
        self._sequence_requirements.setWordWrap(True)
        self._fault_type.currentIndexChanged.connect(self._update_short_circuit_sequence_guidance)
        self._update_short_circuit_sequence_guidance()
        self._contingency_elements = QLineEdit(self)
        self._contingency_elements.setPlaceholderText("Optional outage IDs; blank uses all eligible in-service equipment")
        self._contingency_element_types = QLineEdit(self)
        self._contingency_element_types.setPlaceholderText(
            "Optional canonical equipment types, e.g. line, transformer, breaker"
        )
        self._contingency_element_types.setToolTip(
            "Lowercase singular Core equipment TYPE values; blank uses all in-service candidates."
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
        form.addRow("Protection evaluation time (s)", self._protection_evaluation_time)
        form.addRow("Protection evaluation step (s)", self._protection_evaluation_step)
        form.addRow("Protection fault scenario ID", self._protection_scenario_id)
        form.addRow("Configured fault scenarios", self._protection_scenario_list)
        form.addRow(self._add_protection_scenario, self._remove_protection_scenario)
        form.addRow("Downstream Protection function", self._protection_downstream)
        form.addRow("Downstream CT measurement binding", self._protection_downstream_binding)
        form.addRow("Upstream Protection function", self._protection_upstream)
        form.addRow("Upstream CT measurement binding", self._protection_upstream_binding)
        form.addRow("Nominal downstream breaker clearing time (s)", self._protection_breaker_time)
        form.addRow("Maximum downstream breaker clearing time (s, optional)", self._protection_breaker_time_max)
        form.addRow("Required CTI (s)", self._protection_cti)
        form.addRow("Configured coordination pairs", self._protection_coordination_list)
        form.addRow(self._add_protection_pair, self._remove_protection_pair)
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
        self._result_detail_filter = QLineEdit(self)
        self._result_detail_filter.setPlaceholderText("Filter result path, equipment ID or quantity…")
        self._result_section_filter = QComboBox(self)
        self._result_section_filter.addItem("All sections", "all")
        self._result_section_filter.currentIndexChanged.connect(self._render_structured_result_details)
        self._result_detail_summary = QLabel("No structured result selected.", self)
        self._result_detail_summary.setWordWrap(True)
        self._result_detail_filter.textChanged.connect(self._render_structured_result_details)
        self._structured_result_rows: tuple[tuple[str, str, str], ...] = ()
        self._result_detail_table = QTableWidget(self)
        self._result_detail_table.setColumnCount(8)
        self._result_detail_table.setHorizontalHeaderLabels((
            "Section", "Equipment / Bus", "Service / State", "Terminals",
            "Electrical Quantities", "Current / Loss", "Rating / Loading", "Additional",
        ))
        self._result_detail_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._result_detail_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._result_detail_table.setSortingEnabled(True)
        self._result_detail_table.setVisible(False)
        self._result_detail_filter.setVisible(False)
        self._result_section_filter.setCurrentIndex(0)
        self._result_section_filter.setVisible(False)
        self._result_detail_summary.setVisible(False)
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
        self._contingency_provenance_lines: tuple[str, ...] = ()
        self._contingency_aggregate_heading = QLabel("Recurring Contingency Violations", self)
        self._contingency_aggregate_summary = QLabel("Equipment ranked by recurring violations across evaluated outage cases.", self)
        self._contingency_aggregate_summary.setWordWrap(True)
        self._contingency_aggregate_table = QTableWidget(self)
        self._contingency_aggregate_table.setColumnCount(6)
        self._contingency_aggregate_table.setHorizontalHeaderLabels((
            "Violation Class", "Affected Equipment / Bus", "Occurrences",
            "Cases Affected", "Maximum Severity", "Critical Outage Cases",
        ))
        self._contingency_aggregate_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._contingency_aggregate_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._contingency_aggregate_table.cellClicked.connect(self._on_contingency_aggregate_clicked)
        self._contingency_aggregate_table.setSortingEnabled(True)
        self._contingency_aggregate_table.setVisible(False)
        self._contingency_scenario_heading = QLabel("Contingency Scenario Ranking", self)
        self._contingency_scenario_summary = QLabel("Outage scenarios prioritized by convergence failure, violation burden and recurring affected equipment.", self)
        self._contingency_scenario_summary.setWordWrap(True)
        self._contingency_scenario_table = QTableWidget(self)
        self._contingency_scenario_table.setColumnCount(8)
        self._contingency_scenario_table.setHorizontalHeaderLabels((
            "Priority", "Outage Scenario", "Outcome", "Violations",
            "Affected Equipment", "Recurring Violations",
            "Maximum Severity", "Outage Equipment",
        ))
        self._contingency_scenario_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._contingency_scenario_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._contingency_scenario_table.cellClicked.connect(self._on_contingency_scenario_clicked)
        self._contingency_scenario_table.setSortingEnabled(True)
        self._contingency_scenario_table.setVisible(False)
        self._contingency_detail_heading = QLabel("Contingency Case Detail", self)
        self._contingency_detail_summary = QLabel("Select a contingency case to inspect its diagnostics and engineering violations.", self)
        self._contingency_detail_summary.setWordWrap(True)
        self._contingency_detail_table = QTableWidget(self)
        self._contingency_detail_table.setColumnCount(7)
        self._contingency_detail_table.setHorizontalHeaderLabels((
            "Contingency Case", "Outage Configuration", "Violation Category",
            "Affected Equipment / Bus", "Measured Value", "Limit", "Severity",
        ))
        self._contingency_detail_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._contingency_detail_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._contingency_detail_table.setVisible(False)
        self._transient_result_view = TransientResultViewWidget(self)
        self._archive_heading = QLabel("Archived Executions", self)
        self._archive_search = QLineEdit(self)
        self._archive_search.setPlaceholderText("Search archived Study Case, type, status or record ID…")
        self._archive_status_filter = QComboBox(self)
        self._archive_status_filter.addItem("All statuses", "all")
        self._archive_status_filter.addItem("Complete / evaluated", "complete")
        self._archive_status_filter.addItem("Partial", "partial")
        self._archive_status_filter.addItem("Blocked", "blocked")
        self._archive_status_filter.addItem("Failed / cancelled", "failed")
        self._archive_status_filter.currentIndexChanged.connect(self._render_archived_results)
        self._archive_search_handler: Callable[[str], object] | None = None
        self._archive_list = QListWidget(self)
        self._archive_list.setSelectionMode(QListWidget.SelectionMode.MultiSelection)
        self._archive_selection_handler: Callable[[UUID | None], object] | None = None
        self._archive_comparison_handler: Callable[[tuple[UUID, ...]], object] | None = None
        self._archive_rows: tuple[object, ...] = ()
        self._export_result: object | None = None
        self._export_handler: Callable[[object, str], object] | None = None
        self._export_button = QPushButton("Export Selected Study…", self)
        self._export_button.setEnabled(False)
        self._export_button.clicked.connect(self._export_selected_result)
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

        self._authoring_widget = QWidget(self)
        authoring_layout = QVBoxLayout(self._authoring_widget)
        authoring_layout.setContentsMargins(4, 4, 4, 4)
        authoring_layout.addWidget(QLabel("Create a New Study Case", self._authoring_widget))
        authoring_layout.addLayout(form)
        self._authoring_feedback = QLabel(
            "Create a new immutable Study Case. Existing cases are inspected read-only.",
            self._authoring_widget,
        )
        self._authoring_feedback.setWordWrap(True)
        authoring_layout.addWidget(self._authoring_feedback)
        authoring_layout.addWidget(self._create)
        self._authoring_form = form
        self._authoring_common_fields = (self._case_name, self._study_type)
        self._authoring_fields_by_type = {
            "power_flow": (self._slack_bus, self._pv_buses, self._base_mva),
            "short_circuit": (
                self._fault_bus, self._fault_type, self._sequence_requirements,
                self._fault_r, self._fault_x, self._base_mva,
            ),
            "transient_stability": (
                self._slack_bus, self._pv_buses, self._base_mva,
                self._end_time, self._dt, self._transient_events,
            ),
            "contingency": (
                self._contingency_type, self._contingency_elements,
                self._contingency_element_types, self._voltage_min,
                self._voltage_max, self._thermal_limit,
            ),
            "protection": (
                self._protection_evaluation_time, self._protection_evaluation_step,
                self._protection_scenario_id, self._fault_bus, self._fault_type,
                self._fault_r, self._fault_x, self._base_mva,
                self._protection_scenario_list, self._add_protection_scenario,
                self._remove_protection_scenario, self._protection_downstream,
                self._protection_downstream_binding, self._protection_upstream,
                self._protection_upstream_binding, self._protection_breaker_time,
                self._protection_breaker_time_max, self._protection_cti,
                self._protection_coordination_list, self._add_protection_pair,
                self._remove_protection_pair,
            ),
        }
        self._authoring_field_widgets = tuple(dict.fromkeys(
            widget for widgets in self._authoring_fields_by_type.values() for widget in widgets
        ))
        self._update_authoring_fields()

        self._command_widget = QWidget(self)
        command_layout = QHBoxLayout(self._command_widget)
        command_layout.setContentsMargins(0, 0, 0, 0)
        command_layout.addWidget(self._run)
        command_layout.addWidget(self._run_draft)
        command_layout.addWidget(self._cancel)

        # Detailed and specialized result projections are re-homed into the
        # central Reports canvas. StudyProjection continues to populate these
        # same widgets; this avoids losing Contingency, Protection and detailed
        # Power Flow / Short-Circuit presentation when Explorer is compacted.
        self._specialized_results_widget = QWidget(self)
        specialized_layout = QVBoxLayout(self._specialized_results_widget)
        specialized_layout.addWidget(QLabel(
            "Detailed and specialized Study result fields — read-only Application projections.",
            self._specialized_results_widget,
        ))
        for widget in (
            self._result_heading, self._result_list, self._result_detail_filter,
            self._result_section_filter, self._result_detail_summary,
            self._result_detail_table, self._contingency_filter,
            self._contingency_search, self._contingency_table,
            self._contingency_aggregate_heading, self._contingency_aggregate_summary,
            self._contingency_aggregate_table, self._contingency_scenario_heading,
            self._contingency_scenario_summary, self._contingency_scenario_table,
            self._contingency_detail_heading, self._contingency_detail_summary,
            self._contingency_detail_table,
        ):
            specialized_layout.addWidget(widget)

        # Keep only genuinely duplicate compatibility surfaces hidden. The
        # canonical Reports canvas owns archive, transient and export controls.
        self._legacy_results_widget = QWidget(self)
        legacy_layout = QVBoxLayout(self._legacy_results_widget)
        for widget in (
            self._export_button, self._comparison_table, self._transient_result_view,
            self._archive_heading, self._archive_search, self._archive_status_filter,
            self._archive_list, self._compare_archive,
        ):
            legacy_layout.addWidget(widget)
        self._legacy_results_widget.hide()

        # Explorer stays concise and identity-driven.
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Study Cases", self))
        layout.addWidget(self._list)
        layout.addStretch(1)
        self._archive_list.currentRowChanged.connect(self._on_archive_selected)
        self._archive_list.itemSelectionChanged.connect(self._update_archive_comparison_enabled)
        self._archive_search.textChanged.connect(self._on_archive_search_changed)
        self.set_result_details("Select a completed study to inspect its results.", ())

    def authoring_widget(self) -> QWidget:
        """Return the contextual new-case authoring surface for Study Inspector."""
        return self._authoring_widget

    def command_widget(self) -> QWidget:
        """Return the existing controller-bound Run/Run Draft/Cancel commands."""
        return self._command_widget

    def specialized_results_widget(self) -> QWidget:
        """Return detailed result projections for the canonical Reports canvas."""
        return self._specialized_results_widget

    def select_archived_record(self, record_id: UUID | None) -> bool:
        """Synchronize Reports archive selection with StudyProjection's read-only panel path."""
        target = None if record_id is None else str(record_id)
        selected_index = next(
            (
                index for index in range(self._archive_list.count())
                if str(self._archive_list.item(index).data(32)) == target
            ),
            -1,
        )
        blocked = self._archive_list.blockSignals(True)
        try:
            self._archive_list.clearSelection()
            self._archive_list.setCurrentRow(selected_index)
            if selected_index >= 0:
                self._archive_list.item(selected_index).setSelected(True)
        finally:
            self._archive_list.blockSignals(blocked)
        self._on_archive_selected(selected_index)
        return selected_index >= 0

    def _update_authoring_fields(self, *_args: object) -> None:
        """Show only the typed fields belonging to the selected Study Case kind."""
        study_type = str(self._study_type.currentData() or "")
        visible_fields = set(self._authoring_common_fields)
        visible_fields.update(self._authoring_fields_by_type.get(study_type, ()))
        for widget in (*self._authoring_common_fields, *self._authoring_field_widgets):
            visible = widget in visible_fields
            widget.setVisible(visible)
            label = self._authoring_form.labelForField(widget)
            if label is not None:
                label.setVisible(visible)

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
                status_label = {"started": "running", "ready": "configured", "created": "configured", "completed": "completed", "failed": "failed", "cancelled": "cancelled"}.get(status, status)
                freshness = "" if bool(getattr(row, "current", True)) else " [STALE]"
                display_name = str(getattr(row, "display_name", study_type))
                message = str(getattr(row, "message", "") or "")
                suffix = f" — {message}" if message else ""
                labels.append(f"{display_name} — {study_type.replace('_', ' ').title()} [{status_label.upper()}]{freshness}{suffix}")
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
        owner = getattr(handler, "__self__", None) if handler is not None else None
        catalog_provider = getattr(owner, "read_protection_authoring_catalog", None)
        if callable(catalog_provider):
            self.set_protection_catalog_handler(catalog_provider)

    def set_protection_catalog_handler(
        self,
        handler: Callable[[], tuple[tuple[object, ...], tuple[object, ...]]] | None,
    ) -> None:
        """Connect Application-owned Protection function and measurement read models."""
        self._protection_catalog_handler = handler
        self._refresh_protection_catalog()

    def _refresh_protection_catalog(self, *_args: object) -> None:
        if str(self._study_type.currentData()) != "protection" or self._protection_catalog_handler is None:
            return
        try:
            functions, bindings = self._protection_catalog_handler()
        except Exception:
            functions, bindings = (), ()
        self._protection_functions = tuple(functions)
        self._protection_bindings = tuple(bindings)
        for control in (self._protection_downstream, self._protection_upstream):
            selected = control.currentData()
            control.clear()
            control.addItem("Select Protection function…", None)
            for item in self._protection_functions:
                element_id = str(getattr(item, "element_id", "")).strip()
                if not element_id:
                    continue
                label = (
                    f"{getattr(item, 'name', '')} ({getattr(item, 'function_code', '')}) — "
                    f"Relay {getattr(item, 'relay_id', '')} [{element_id}]"
                )
                control.addItem(label, element_id)
            index = control.findData(selected)
            control.setCurrentIndex(index if index >= 0 else 0)
        self._refresh_binding_choices()

    def _refresh_binding_choices(self, *_args: object) -> None:
        for control, function_control in (
            (self._protection_downstream_binding, self._protection_downstream),
            (self._protection_upstream_binding, self._protection_upstream),
        ):
            selected = control.currentData()
            function_id = str(function_control.currentData() or "")
            control.clear()
            control.addItem("Select CT measurement binding…", None)
            for item in self._protection_bindings:
                if str(getattr(item, "protection_element_id", "")) != function_id:
                    continue
                if str(getattr(item, "measurement_type", "")).strip().lower() != "current":
                    continue
                binding_id = str(getattr(item, "binding_id", "")).strip()
                if not binding_id:
                    continue
                label = (
                    f"{getattr(item, 'phase_or_sequence', '')} / {getattr(item, 'electrical_side', '')} — "
                    f"Instrument {getattr(item, 'instrument_id', '')} — "
                    f"Channel {getattr(item, 'channel_id', '')} / RelayInput "
                    f"{getattr(item, 'relay_input_id', '')} [{binding_id}]"
                )
                control.addItem(label, binding_id)
            index = control.findData(selected)
            control.setCurrentIndex(index if index >= 0 else 0)

    def _add_protection_fault_scenario(self) -> None:
        scenario_id = self._protection_scenario_id.text().strip()
        bus_id = self._fault_bus.currentText().strip()
        if not scenario_id or not bus_id or bus_id == "Select Bus":
            return
        row = (
            scenario_id, bus_id, str(self._fault_type.currentData()),
            self._fault_r.text().strip() or "0", self._fault_x.text().strip() or "0",
        )
        if any(existing[0] == scenario_id for existing in self._protection_scenario_rows):
            return
        self._protection_scenario_rows.append(row)
        self._protection_scenario_list.addItem(
            f"{scenario_id} | {bus_id} | {row[2]} | R={row[3]} Ω | X={row[4]} Ω"
        )
        self._protection_scenario_id.clear()

    def _remove_protection_fault_scenario(self) -> None:
        index = self._protection_scenario_list.currentRow()
        if 0 <= index < len(self._protection_scenario_rows):
            self._protection_scenario_rows.pop(index)
            self._protection_scenario_list.takeItem(index)

    def _add_protection_coordination_pair(self) -> None:
        values = (
            str(self._protection_downstream.currentData() or "").strip(),
            str(self._protection_downstream_binding.currentData() or "").strip(),
            str(self._protection_upstream.currentData() or "").strip(),
            str(self._protection_upstream_binding.currentData() or "").strip(),
            self._protection_breaker_time.text().strip(),
            self._protection_cti.text().strip(),
            self._protection_breaker_time_max.text().strip(),
        )
        if not all(values[:6]):
            return
        self._protection_coordination_rows.append(values)
        self._protection_coordination_list.addItem(
            f"{values[0]} [{values[1]}] → {values[2]} [{values[3]}] | "
            f"clearing={values[4]} s"
            + (f"–{values[6]} s" if values[6] else "")
            + f" | CTI={values[5]} s"
        )
        for control in (
            self._protection_downstream, self._protection_downstream_binding,
            self._protection_upstream, self._protection_upstream_binding,
        ):
            control.setCurrentIndex(0)
        self._protection_breaker_time.clear()
        self._protection_breaker_time_max.clear()
        self._protection_cti.clear()

    def _remove_protection_coordination_pair(self) -> None:
        index = self._protection_coordination_list.currentRow()
        if 0 <= index < len(self._protection_coordination_rows):
            self._protection_coordination_rows.pop(index)
            self._protection_coordination_list.takeItem(index)

    def set_run_handler(self, handler: Callable[[UUID], object] | None) -> None:
        self._run_handler = handler
        self._update_draft_run_enabled()

    def set_run_draft_handler(self, handler: Callable[[UUID], object] | None) -> None:
        self._run_draft_handler = handler
        self._update_draft_run_enabled()

    def set_cancel_handler(self, handler: Callable[[UUID], bool] | None) -> None:
        self._cancel_handler = handler
        self._update_draft_run_enabled()

    def set_run_error_handler(self, handler: Callable[[BaseException], object] | None) -> None:
        self._run_error_handler = handler

    def set_selection_changed_handler(self, handler: Callable[[object | None], object] | None) -> None:
        """Bind the contextual Inspector to the selected immutable Study Case row."""
        self._selection_changed_handler = handler
        if handler is not None:
            handler(self.selected_case())

    def set_export_handler(self, handler: Callable[[object, str], object] | None) -> None:
        if handler is not None and not callable(handler):
            raise TypeError("export handler must be callable or None.")
        self._export_handler = handler
        self._export_button.setEnabled(handler is not None and self._export_result is not None)

    def set_export_result(self, result: object | None) -> None:
        """Bind the exact Application read model currently shown in Results."""
        self._export_result = result
        self._export_button.setEnabled(self._export_handler is not None and result is not None)

    def _export_selected_result(self) -> None:
        result = self._export_result
        if result is None or self._export_handler is None:
            return
        path, _filter = QFileDialog.getSaveFileName(
            self, "Export Study Result", "study-result.json",
            "JSON result (*.json);;Engineering CSV (*.csv)",
        )
        if not path:
            return
        try:
            self._export_handler(result, path)
        except Exception as exc:
            QMessageBox.warning(self, "Study Result Export Failed", str(exc))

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
        """Store durable execution history and render the current local status filter."""
        self._archive_rows = tuple(records)
        self._render_archived_results()

    def _render_archived_results(self, *_args: object) -> None:
        """Filter the already-read archive rows without changing archive/query authority."""
        previous_id = self.selected_archived_record_id()
        status_filter = str(self._archive_status_filter.currentData() or "all").strip().lower()
        accepted = {
            "complete": {"complete", "completed", "success", "succeeded", "evaluated"},
            "partial": {"partial"},
            "blocked": {"blocked"},
            "failed": {"failed", "error", "cancelled", "canceled", "non_converged", "non-converged"},
        }
        visible_rows = tuple(
            row for row in self._archive_rows
            if status_filter == "all"
            or str(getattr(row, "status", "unknown")).strip().lower() in accepted.get(status_filter, set())
        )
        blocked = self._archive_list.blockSignals(True)
        try:
            self._archive_list.clear()
            for row in visible_rows:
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
                index for index, row in enumerate(visible_rows)
                if getattr(row, "record_id", None) == previous_id
            ), -1)
            if restored >= 0:
                self._archive_list.setCurrentRow(restored)
        finally:
            self._archive_list.blockSignals(blocked)
        if previous_id is not None and restored < 0:
            self.set_export_result(None)
            if self._archive_selection_handler is not None:
                self._archive_selection_handler(None)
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
        self._clear_structured_result_details()
        """Display complete aligned transient samples and their event timeline."""
        self._contingency_result_value = None
        self._contingency_table.setVisible(False)
        self._contingency_filter.setVisible(False)
        self._contingency_search.setVisible(False)
        self._contingency_detail_heading.setVisible(False)
        self._contingency_detail_summary.setVisible(False)
        self._contingency_detail_table.setRowCount(0)
        self._contingency_detail_table.setVisible(False)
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
        self._clear_structured_result_details()
        """Render the Application comparison read model without recalculating values."""
        self._contingency_result_value = None
        self._contingency_table.setVisible(False)
        self._contingency_filter.setVisible(False)
        self._contingency_search.setVisible(False)
        self._contingency_detail_heading.setVisible(False)
        self._contingency_detail_summary.setVisible(False)
        self._contingency_detail_table.setRowCount(0)
        self._contingency_detail_table.setVisible(False)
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
        item = self._contingency_table.item(row, 0)
        case_id = str(item.data(33) or "") if item is not None else ""
        case = next((
            candidate for candidate in tuple(getattr(self._contingency_result_value, "cases", ()) or ())
            if str(getattr(candidate, "case_id", "")) == case_id
        ), None)
        if case is not None:
            self._render_contingency_case_detail(case)
        if self._contingency_navigation_handler is None:
            return
        targets = item.data(32) if item is not None else ()
        identities = tuple(str(value) for value in (targets or ()) if str(value).strip())
        if identities:
            self._contingency_navigation_handler(identities)

    @staticmethod
    def _contingency_violation_label(category: object) -> str:
        normalized = str(category or "unknown").strip().lower()
        return {
            "voltage_low": "Low voltage",
            "voltage_high": "High voltage",
            "thermal": "Line thermal overload",
            "transformer_thermal": "Transformer thermal overload",
        }.get(normalized, normalized.replace("_", " ").title())

    def _render_contingency_aggregate(self) -> None:
        """Rank recurring violation locations using the published case results."""
        value = self._contingency_result_value
        cases = tuple(getattr(value, "cases", ()) or ()) if value is not None else ()
        grouped: dict[tuple[str, str], dict[str, object]] = {}
        for case in cases:
            case_id = str(getattr(case, "case_id", "Unknown case"))
            outages = tuple(str(item) for item in (getattr(case, "outages", ()) or ()))
            for violation in tuple(getattr(case, "violations", ()) or ()):
                category = str(getattr(violation, "category", "unknown") or "unknown")
                equipment_id = str(getattr(violation, "element_id", "unknown") or "unknown")
                key = (category, equipment_id)
                record = grouped.setdefault(key, {
                    "case_ids": set(), "occurrences": 0, "severity": None,
                    "value": None, "limit": None, "outages": set(),
                })
                record["case_ids"].add(case_id)
                record["occurrences"] = int(record["occurrences"]) + 1
                record["outages"].update(outages)
                severity = getattr(violation, "severity", None)
                current = record["severity"]
                if isinstance(severity, (int, float)) and not isinstance(severity, bool):
                    if not isinstance(current, (int, float)) or severity > current:
                        record["severity"] = severity
                        record["value"] = getattr(violation, "value", None)
                        record["limit"] = getattr(violation, "limit", None)
                elif current is None and severity is not None:
                    record["severity"] = severity
                    record["value"] = getattr(violation, "value", None)
                    record["limit"] = getattr(violation, "limit", None)
        rows = []
        for (category, equipment_id), record in grouped.items():
            case_ids = tuple(sorted(record["case_ids"]))
            severity = record["severity"]
            severity_text = "—" if severity is None else str(severity)
            if record["value"] is not None or record["limit"] is not None:
                severity_text += f" (value {record['value']}, limit {record['limit']})"
            rows.append((
                self._contingency_violation_label(category),
                equipment_id,
                int(record["occurrences"]),
                len(case_ids),
                severity_text,
                ", ".join(case_ids),
                case_ids,
                tuple(sorted(record["outages"])),
            ))
        rows.sort(key=lambda row: (-row[2], -row[3], row[0], row[1]))
        self._contingency_aggregate_table.setSortingEnabled(False)
        self._contingency_aggregate_table.setRowCount(len(rows))
        for row_index, row in enumerate(rows):
            for column, rendered in enumerate(row[:6]):
                cell = QTableWidgetItem(str(rendered))
                if column == 1:
                    cell.setData(32, (row[1],))
                    cell.setData(33, row[6])
                    cell.setData(34, row[7])
                self._contingency_aggregate_table.setItem(row_index, column, cell)
        self._contingency_aggregate_table.setSortingEnabled(True)
        has_result = value is not None
        self._contingency_aggregate_heading.setVisible(has_result)
        self._contingency_aggregate_summary.setVisible(has_result)
        self._contingency_aggregate_table.setVisible(has_result and bool(rows))
        self._contingency_aggregate_summary.setText(
            f"{len(rows)} affected equipment/bus locations across "
            f"{len(cases)} evaluated cases; ranked by violation occurrences."
            if rows else "No engineering violations were reported in the evaluated cases."
        )
        self._contingency_aggregate_table.resizeColumnsToContents()

    def _render_contingency_scenario_ranking(self) -> None:
        """Prioritize evaluated outage cases without inventing a composite risk score."""
        value = self._contingency_result_value
        cases = tuple(getattr(value, "cases", ()) or ()) if value is not None else ()
        recurrence: dict[str, set[str]] = {}
        for case in cases:
            case_id = str(getattr(case, "case_id", "Unknown case"))
            for violation in tuple(getattr(case, "violations", ()) or ()):
                equipment_id = str(getattr(violation, "element_id", "") or "").strip()
                if equipment_id:
                    recurrence.setdefault(equipment_id, set()).add(case_id)

        ranked = []
        for index, case in enumerate(cases):
            case_id = str(getattr(case, "case_id", f"case-{index + 1}"))
            outages = tuple(dict.fromkeys(
                str(item).strip() for item in (getattr(case, "outages", ()) or ())
                if str(item).strip()
            ))
            violations = tuple(getattr(case, "violations", ()) or ())
            violation_ids = tuple(dict.fromkeys(
                str(getattr(item, "element_id", "")).strip()
                for item in violations if str(getattr(item, "element_id", "")).strip()
            ))
            success = bool(getattr(case, "success", False))
            converged = bool(getattr(case, "converged", False))
            failed = not success or not converged
            recurring_count = sum(
                1 for item in violations
                if len(recurrence.get(str(getattr(item, "element_id", "")).strip(), ())) > 1
            )
            numeric_severity = tuple(
                float(severity) for severity in (
                    getattr(item, "severity", None) for item in violations
                )
                if isinstance(severity, (int, float)) and not isinstance(severity, bool)
            )
            max_severity = max(numeric_severity) if numeric_severity else None
            outcome = (
                "Failed / non-converged" if failed and not converged
                else "Failed" if failed else "Passed"
            )
            # Failure is the first priority; remaining criteria are independent,
            # explicit engineering indicators rather than a weighted score.
            rank_key = (
                0 if failed else 1,
                -len(violations),
                -(max_severity if max_severity is not None else float("-inf")),
                -len(violation_ids),
                -recurring_count,
                case_id,
            )
            ranked.append((rank_key, (
                case_id, outcome, len(violations), len(violation_ids),
                recurring_count,
                "—" if max_severity is None else f"{max_severity:g}",
                ", ".join(outages) or "Not reported",
                tuple(dict.fromkeys((*outages, *violation_ids))),
            )))
        ranked.sort(key=lambda item: item[0])
        self._contingency_scenario_table.setSortingEnabled(False)
        self._contingency_scenario_table.setRowCount(len(ranked))
        for row_index, (_key, values) in enumerate(ranked):
            rendered_values = (row_index + 1, *values[:7])
            for column, rendered in enumerate(rendered_values):
                cell = QTableWidgetItem(str(rendered))
                if column == 1:
                    cell.setData(32, values[8])
                    cell.setData(33, values[0])
                self._contingency_scenario_table.setItem(row_index, column, cell)
        self._contingency_scenario_table.setSortingEnabled(True)
        has_result = value is not None
        self._contingency_scenario_heading.setVisible(has_result)
        self._contingency_scenario_summary.setVisible(has_result)
        self._contingency_scenario_table.setVisible(has_result and bool(ranked))
        failed_count = sum(
            1 for case in cases
            if not bool(getattr(case, "success", False))
            or not bool(getattr(case, "converged", False))
        )
        self._contingency_scenario_summary.setText(
            f"{len(cases)} scenarios ranked; {failed_count} failed or non-converged. "
            "Priority order: execution failure, violation count, maximum numeric severity, "
            "distinct affected equipment, then recurring-violation count. No weighted score is inferred."
        )
        self._contingency_scenario_table.resizeColumnsToContents()

    def _on_contingency_scenario_clicked(self, row: int, _column: int) -> None:
        item = self._contingency_scenario_table.item(row, 1)
        case_id = str(item.data(33) or "") if item is not None else ""
        case = next((
            candidate for candidate in tuple(getattr(self._contingency_result_value, "cases", ()) or ())
            if str(getattr(candidate, "case_id", "")) == case_id
        ), None)
        if case is not None:
            self._render_contingency_case_detail(case)
        if self._contingency_navigation_handler is None:
            return
        targets = item.data(32) if item is not None else ()
        identities = tuple(str(value) for value in (targets or ()) if str(value).strip())
        if identities:
            self._contingency_navigation_handler(identities)

    def _on_contingency_aggregate_clicked(self, row: int, _column: int) -> None:
        item = self._contingency_aggregate_table.item(row, 1)
        category_item = self._contingency_aggregate_table.item(row, 0)
        equipment_id = str(item.text()).strip() if item is not None else ""
        category_label = str(category_item.text()).strip() if category_item is not None else ""
        case_ids = item.data(33) if item is not None else ()
        self._render_contingency_equipment_detail(
            equipment_id, category_label, tuple(str(value) for value in (case_ids or ()))
        )
        targets = item.data(32) if item is not None else ()
        identities = tuple(str(value) for value in (targets or ()) if str(value).strip())
        if identities and self._contingency_navigation_handler is not None:
            self._contingency_navigation_handler(identities)

    def _render_contingency_equipment_detail(
        self, equipment_id: str, category_label: str, case_ids: tuple[str, ...]
    ) -> None:
        """Show every published violation occurrence for one ranked equipment/category."""
        if not equipment_id:
            return
        selected_cases = set(case_ids)
        rows = []
        for case in tuple(getattr(self._contingency_result_value, "cases", ()) or ()):
            case_id = str(getattr(case, "case_id", "Unknown case"))
            if selected_cases and case_id not in selected_cases:
                continue
            outages = tuple(str(value) for value in (getattr(case, "outages", ()) or ()))
            for violation in tuple(getattr(case, "violations", ()) or ()):
                violation_equipment = str(getattr(violation, "element_id", "") or "")
                if violation_equipment != equipment_id:
                    continue
                category = self._contingency_violation_label(
                    getattr(violation, "category", "unknown")
                )
                if category.casefold() != category_label.casefold():
                    continue
                rows.append((
                    case_id, ", ".join(outages) or "Not reported", category,
                    equipment_id,
                    getattr(violation, "value", None),
                    getattr(violation, "limit", None),
                    getattr(violation, "severity", None),
                ))
        self._contingency_detail_heading.setText(
            f"Equipment Violation Detail — {equipment_id}"
        )
        self._contingency_detail_summary.setText(
            "\n".join((
                *self._contingency_provenance_lines,
                f"Affected equipment: {equipment_id}",
                f"Violation class: {category_label}",
                f"Evaluated case occurrences: {len(rows)}",
                "Values are taken from the selected published contingency result.",
            ))
        )
        self._contingency_detail_table.setRowCount(len(rows))
        for row_index, values in enumerate(rows):
            for column, value in enumerate(values):
                rendered = "—" if value is None else str(value)
                self._contingency_detail_table.setItem(
                    row_index, column, QTableWidgetItem(rendered)
                )
        self._contingency_detail_table.setVisible(bool(rows))
        self._contingency_detail_heading.setVisible(True)
        self._contingency_detail_summary.setVisible(True)
        self._contingency_detail_table.resizeColumnsToContents()

    def _render_contingency_case_detail(self, case: object) -> None:
        """Show case-level diagnostics and violations from the published result."""
        case_id = str(getattr(case, "case_id", "Unknown case"))
        outages = tuple(str(value) for value in (getattr(case, "outages", ()) or ()))
        success = bool(getattr(case, "success", False))
        converged = bool(getattr(case, "converged", False))
        power_flow = getattr(case, "power_flow_result", None)
        diagnostics = [*self._contingency_provenance_lines,
            f"Case: {case_id}",
            f"Outage configuration: {', '.join(outages) if outages else 'Not reported'}",
            f"Outcome: {'Successful' if success else 'Failed'}",
            f"Power-flow convergence: {'Converged' if converged else 'Not converged'}",
        ]
        error = str(getattr(case, "error", "") or "").strip()
        if error:
            diagnostics.append(f"Failure detail: {error}")
        for attribute, label in (
            ("iterations", "Solver iterations"),
            ("residual_norm", "Residual norm"),
            ("normalized_residual", "Normalized residual"),
            ("solver_status", "Solver status"),
            ("message", "Solver message"),
        ):
            detail = getattr(power_flow, attribute, None) if power_flow is not None else None
            if detail not in (None, ""):
                diagnostics.append(f"{label}: {detail}")
        self._contingency_detail_summary.setText("\n".join(diagnostics))
        violations = tuple(getattr(case, "violations", ()) or ())
        self._contingency_detail_table.setRowCount(len(violations))
        for row_index, violation in enumerate(violations):
            values = (
                case_id,
                ", ".join(outages) or "Not reported",
                self._contingency_violation_label(getattr(violation, "category", "—")),
                getattr(violation, "element_id", "—"),
                getattr(violation, "value", None),
                getattr(violation, "limit", None),
                getattr(violation, "severity", None),
            )
            for column, value in enumerate(values):
                rendered = "—" if value is None else str(value)
                self._contingency_detail_table.setItem(
                    row_index, column, QTableWidgetItem(rendered)
                )
        self._contingency_detail_table.setVisible(bool(violations))
        self._contingency_detail_heading.setVisible(True)
        self._contingency_detail_summary.setVisible(True)
        self._contingency_detail_table.resizeColumnsToContents()
        self._render_contingency_aggregate()

    def set_contingency_result(self, value: object, *, provenance: object | None = None, historical: bool = False) -> None:
        self._clear_structured_result_details()
        """Render live or archived Application-published contingency cases."""
        self._contingency_result_value = value
        provenance_lines = []
        if provenance is not None:
            provenance_lines.extend((
                f"Execution source: {'ARCHIVE' if historical else 'LIVE'}",
                f"Study Case: {getattr(provenance, 'study_id', 'unknown')}",
                f"Project: {getattr(provenance, 'project_id', 'unknown')}",
                f"Activation generation: {getattr(provenance, 'activation_generation', 'unknown')}",
                f"Source revision: {getattr(provenance, 'source_revision', 'unknown')}",
                f"Execution status: {getattr(provenance, 'status', 'unknown')}",
            ))
            if historical:
                provenance_lines.append(f"Archive record: {getattr(provenance, 'record_id', 'unknown')}")
                provenance_lines.append(f"Saved at (UTC): {getattr(provenance, 'saved_at', 'unknown')}")
            message = str(getattr(provenance, 'message', '') or '').strip()
            if message:
                provenance_lines.append(f"Execution message: {message}")
        self._contingency_provenance_lines = tuple(provenance_lines)
        self._result_heading.setText('Archived Contingency Result' if historical else 'Contingency Result')
        self._transient_result_view.clear_result()
        self._transient_result_view.setVisible(False)
        self._comparison_table.setRowCount(0)
        self._comparison_table.setVisible(False)
        self._contingency_filter.setCurrentIndex(0)
        self._contingency_search.clear()
        self._contingency_detail_heading.setVisible(True)
        self._contingency_detail_summary.setVisible(True)
        self._contingency_detail_summary.setText(
            "Select a contingency case to inspect its diagnostics and engineering violations."
        )
        self._contingency_detail_table.setRowCount(0)
        self._contingency_detail_table.setVisible(False)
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
                    cell.setData(33, values[0])
                self._contingency_table.setItem(row_index, column, cell)
        self._contingency_table.setSortingEnabled(True)
        self._contingency_table.setVisible(value is not None)
        self._contingency_table.resizeColumnsToContents()
        self._contingency_filter.setVisible(value is not None)
        self._contingency_search.setVisible(value is not None)
        self._render_contingency_aggregate()
        self._render_contingency_scenario_ranking()

    def _clear_structured_result_details(self) -> None:
        self._structured_result_rows = ()
        self._result_detail_filter.clear()
        self._result_detail_filter.setVisible(False)
        self._result_section_filter.setCurrentIndex(0)
        self._result_section_filter.setVisible(False)
        self._result_detail_summary.setVisible(False)
        self._result_detail_table.setRowCount(0)
        self._result_detail_table.setVisible(False)
        self._result_list.setVisible(True)

    def set_structured_result_details(self, title: str, lines: Iterable[str]) -> None:
        """Render bounded Application result lines as searchable engineering rows."""
        self.set_result_details(title, ())
        rows: list[tuple[str, ...]] = []
        equipment_section = "Result"
        short_circuit_section = ""
        for line in lines:
            text = str(line).strip()
            if not text:
                continue
            folded = text.casefold()
            short_circuit_headers = (
                ("source contributions:", "Source Contribution"),
                ("terminal currents:", "Terminal Current"),
                ("physical conductor currents:", "Physical Conductor Current"),
                ("branch current records:", "Branch Current"),
                ("sequence currents:", "Sequence Current"),
                ("phase currents:", "Phase Current"),
            )
            matched_header = next(
                ((prefix, section) for prefix, section in short_circuit_headers
                 if folded.startswith(prefix)),
                None,
            )
            if matched_header is not None:
                short_circuit_section = matched_header[1]
                equipment_section = short_circuit_section
                continue
            if folded.startswith((
                "source contributions status:",
                "terminal currents status:",
                "physical conductor currents status:",
            )):
                continue
            if short_circuit_section in {
                "Source Contribution", "Terminal Current",
                "Physical Conductor Current", "Branch Current",
            } and ("id=" in folded or short_circuit_section == "Branch Current"):
                record = {}
                for part in text.split(","):
                    key, separator, value = part.strip().partition("=")
                    if separator:
                        record[key.strip().casefold()] = value.strip()
                if record:
                    identity = (
                        record.get("id") or record.get("source_id")
                        or record.get("equipment_id") or record.get("branch_id")
                        or "Identity unavailable"
                    )
                    rows.append((
                        short_circuit_section, identity,
                        record.get("bus", "—"), "—",
                        record.get("|i|", "—"),
                        record.get("angle", "—"),
                        record.get("terminal", "—"),
                        record.get("conductor", "—"),
                    ))
                    continue
                if short_circuit_section == "Branch Current" and ":" in text:
                    identity, _, detail = text.partition(":")
                    attributes = {}
                    for part in detail.split(","):
                        key, separator, value = part.strip().partition("=")
                        if separator:
                            attributes[key.strip().casefold()] = value.strip()
                    rows.append((
                        "Branch Current", identity.strip(),
                        attributes.get("from_bus_id", "—"),
                        attributes.get("to_bus_id", "—"),
                        attributes.get("|i|", "—"),
                        attributes.get("angle", "—"),
                        "—", "—",
                    ))
                    continue
            if short_circuit_section in {"Sequence Current", "Phase Current"} and ":" in text:
                key, _, value = text.partition(":")
                rows.append((
                    short_circuit_section, key.strip(), value.strip(),
                    "—", "—", "—", "—", "—",
                ))
                continue
            if folded.startswith("branch | service state"):
                equipment_section = "Line / Cable Branch"
                continue
            if folded.startswith("transformer | service state"):
                equipment_section = "Transformer"
                continue
            if folded.startswith("bus id | voltage"):
                equipment_section = "Bus"
                continue
            if "|" in text:
                fields = tuple(part.strip() for part in text.split("|"))
                if equipment_section == "Bus" and len(fields) >= 4:
                    rows.append((
                        "Bus", fields[0], "—", "—",
                        f"Voltage {fields[1]} pu / {fields[2]} kV",
                        f"Angle {fields[3]} deg", "—", "—",
                    ))
                    continue
                if equipment_section == "Line / Cable Branch" and len(fields) >= 8:
                    rows.append((
                        equipment_section, fields[0], fields[1], fields[2],
                        f"P/Q from {fields[3]}; P/Q to {fields[4]}",
                        f"I from/to {fields[5]}; P loss {fields[6]}",
                        fields[7], "—",
                    ))
                    continue
                if equipment_section == "Transformer" and len(fields) >= 8:
                    rows.append((
                        equipment_section, fields[0], fields[1], fields[2],
                        f"P/Q from {fields[3]}; P/Q to {fields[4]}",
                        f"I from/to {fields[5]}",
                        f"S from/to {fields[6]}; {fields[7]}", "—",
                    ))
                    continue
            path, separator, value = text.partition(": ")
            if not separator:
                path, value = "detail", text
            normalized_path = path.strip() or "detail"
            section = normalized_path.split(".", 1)[0].split("[", 1)[0] or "result"
            rows.append((section, normalized_path, value, "—", "—", "—", "—", "—"))
        self._structured_result_rows = tuple(rows)
        sections = tuple(sorted({row[0] for row in rows}, key=str.casefold))
        self._result_section_filter.blockSignals(True)
        self._result_section_filter.clear()
        self._result_section_filter.addItem("All sections", "all")
        for section in sections:
            self._result_section_filter.addItem(section.replace("_", " ").title(), section)
        self._result_section_filter.blockSignals(False)
        self._result_list.setVisible(False)
        self._result_detail_filter.setText("")
        self._result_detail_filter.setVisible(True)
        self._result_section_filter.setVisible(True)
        self._render_structured_result_details()

    def _render_structured_result_details(self, *_args: object) -> None:
        query = self._result_detail_filter.text().strip().casefold()
        section_filter = str(self._result_section_filter.currentData() or "all")
        rows = tuple(
            row for row in self._structured_result_rows
            if (section_filter == "all" or row[0] == section_filter)
            and (not query or any(query in value.casefold() for value in row))
        )
        self._result_detail_table.setSortingEnabled(False)
        self._result_detail_table.setRowCount(len(rows))
        for row_index, values in enumerate(rows):
            for column, value in enumerate(values):
                self._result_detail_table.setItem(row_index, column, QTableWidgetItem(value))
        self._result_detail_table.setSortingEnabled(True)
        self._result_detail_table.setVisible(bool(self._structured_result_rows))
        self._result_detail_summary.setText(
            f"Showing {len(rows)} of {len(self._structured_result_rows)} result fields. "
            "Filtering is presentation-only; published solver values are unchanged."
        )
        self._result_detail_summary.setVisible(bool(self._structured_result_rows))
        self._result_detail_table.resizeColumnsToContents()

    def set_result_details(self, title: str, lines: Iterable[str]) -> None:
        self._contingency_result_value = None
        self._contingency_aggregate_table.setRowCount(0)
        self._contingency_aggregate_table.setVisible(False)
        self._contingency_aggregate_heading.setVisible(False)
        self._contingency_aggregate_summary.setVisible(False)
        self._contingency_scenario_table.setRowCount(0)
        self._contingency_scenario_table.setVisible(False)
        self._contingency_scenario_heading.setVisible(False)
        self._contingency_scenario_summary.setVisible(False)
        self._contingency_table.setVisible(False)
        self._contingency_filter.setVisible(False)
        self._contingency_search.setVisible(False)
        self._contingency_detail_heading.setVisible(False)
        self._contingency_detail_summary.setVisible(False)
        self._contingency_detail_table.setRowCount(0)
        self._contingency_detail_table.setVisible(False)
        self._comparison_table.setRowCount(0)
        self._comparison_table.setVisible(False)
        self._transient_result_view.clear_result()
        self._result_heading.setText(str(title))
        self._clear_structured_result_details()
        self._result_list.clear()
        values = tuple(str(line) for line in lines)
        self._result_list.addItems(values if values else ("No numerical result payload is available.",))

    def set_protection_study_result(self, selected_result: object, *, historical: bool = False) -> None:
        """Render published live or archived Protection evidence without recalculation."""
        value = _result_field(selected_result, "value")
        if value is None:
            self.set_result_details(
                "Archived Protection Study Result" if historical else "Protection Study Result",
                (
                    f"Status: {_result_field(selected_result, 'status', 'unknown')}",
                    str(_result_field(selected_result, "message", "") or
                        "No published Protection result is available."),
                ),
            )
            return

        scenarios = tuple(_result_field(value, "fault_scenarios", ()) or ())
        dependency_fingerprints = _result_field(value, "dependency_fingerprints", {}) or {}
        lines = [
            f"Execution source: {'ARCHIVE' if historical else 'LIVE'}",
            f"Study: {_result_field(selected_result, 'study_id', 'unknown')}",
            f"Project: {_result_field(selected_result, 'project_id', 'unknown')}",
            f"Overall status: {_result_field(value, 'status', _result_field(selected_result, 'status', 'unknown'))}",
            f"Evaluation scope: {_result_field(value, 'evaluation_scope', 'unknown')} (non-operating)",
            f"Dependency snapshot: {_result_field(value, 'dependency_snapshot_status', 'unavailable')}",
            f"Dependency fingerprints: {len(dependency_fingerprints)}",
            f"Measurement snapshot evaluated: {bool(_result_field(value, 'measurement_snapshot_evaluated', False))}",
            f"Fault scenarios: {len(scenarios)}",
        ]
        if historical:
            lines.extend((
                f"Archive record: {_result_field(selected_result, 'record_id', 'unknown')}",
                f"Saved at (UTC): {_result_field(selected_result, 'saved_at', 'unknown')}",
                f"Source revision: {_result_field(selected_result, 'source_revision', 'unknown')}",
            ))

        for index, scenario in enumerate(scenarios, start=1):
            configuration = _result_field(scenario, "configuration")
            short_circuit = _result_field(scenario, "short_circuit_result")
            execution = _result_field(scenario, "execution")
            fault_type = _result_field(configuration, "fault_type", "unknown")
            fault_type = _result_field(fault_type, "value", fault_type)
            lines.extend((
                "",
                f"SCENARIO {index}: {_result_field(scenario, 'scenario_id', 'unknown')}",
                f"Fault: {fault_type} at Bus {_result_field(configuration, 'fault_bus_id', 'unknown')}",
                f"Impedance: {_result_field(configuration, 'fault_impedance', None)!s} Ω",
                f"Short-circuit status: {_result_field(_result_field(short_circuit, 'status', 'unknown'), 'value', _result_field(short_circuit, 'status', 'unknown'))}",
                f"Measurement complete: {bool(_result_field(scenario, 'measurement_contributions_complete', False))}",
                f"Relay evaluation complete: {bool(_result_field(scenario, 'relay_evaluation_completed', False))}",
            ))

            samples = tuple(_result_field(scenario, "measurement_samples", ()) or ())
            lines.append(f"Detached measurement samples retained: {len(samples)}")
            for sample in samples:
                provenance = _result_field(sample, "provenance", {})
                lines.append(
                    "  Sample "
                    f"binding={_result_field(sample, 'binding_id', 'unknown')}; "
                    f"element/input={_result_field(sample, 'protection_element_id', 'unknown')}/"
                    f"{_result_field(sample, 'relay_input_id', 'unknown')}; "
                    f"channel={_result_field(sample, 'channel_id', 'unknown')}; "
                    f"instrument={_result_field(sample, 'instrument_id', 'unknown')}; "
                    f"quantity={_result_field(sample, 'quantity_key', 'unknown')}; "
                    f"phase/sequence={_result_field(sample, 'phase_or_sequence', 'unknown')}; "
                    f"value={_result_field(sample, 'value', None)!s} "
                    f"{_result_field(sample, 'unit', '')}; "
                    f"reference basis={_result_field(sample, 'reference_basis_id', 'unknown')}"
                )
                lines.append(
                    "    Sample provenance: "
                    f"project={_result_field(provenance, 'project_id', 'unknown')}; "
                    f"activation generation={_result_field(provenance, 'activation_generation', 'unknown')}; "
                    f"topology revision={_result_field(provenance, 'topology_revision', 'unknown')}"
                )

            decisions = tuple(_result_field(execution, "decisions", ()) or ())
            lines.append(f"Relay decisions: {len(decisions)}")
            for decision in decisions:
                lines.append(
                    f"  {_result_field(decision, 'element_id', 'unknown')} / Relay "
                    f"{_result_field(decision, 'relay_id', 'unknown')}: "
                    f"pickup={bool(_result_field(decision, 'pickup', False))}; "
                    f"operate={bool(_result_field(decision, 'operate', False))}; "
                    f"trip request={bool(_result_field(decision, 'trip_request', False))}; "
                    f"blocked={bool(_result_field(decision, 'blocked', False))}; "
                    f"valid={bool(_result_field(decision, 'valid', False))}; "
                    f"operating time={_result_field(decision, 'operating_time', None)!s} s"
                )
                metadata = _result_field(decision, "metadata", {})
                evidence = _result_field(metadata, "scenario_input_evidence", {})
                if isinstance(evidence, Mapping) and evidence:
                    lines.append(
                        "    Validated input snapshots presented to relay "
                        "(not proof of causal reads):"
                    )
                    for input_id, item in evidence.items():
                        lines.append(
                            f"      {input_id}: kind={_result_field(item, 'input_kind', 'unknown')}; "
                            f"bindings={_result_field(item, 'binding_ids', ())}; "
                            f"channels={_result_field(item, 'channel_ids', ())}; "
                            f"instruments={_result_field(item, 'instrument_ids', ())}; "
                            f"quantities={_result_field(item, 'quantity_keys', ())}; "
                            f"phases={_result_field(item, 'phase_or_sequences', ())}"
                        )
                        lines.append(
                            f"        sample values={_result_field(item, 'sample_values', ())} "
                            f"{_result_field(item, 'sample_units', ())}; "
                            f"presented value={_result_field(item, 'presented_value', None)!s} "
                            f"{_result_field(item, 'presented_value_unit', '')}; "
                            f"reference basis={_result_field(item, 'presented_reference_basis_id', None)}"
                        )
                        lines.append(
                            f"        project={_result_field(item, 'project_id', 'unknown')}; "
                            f"activation generation={_result_field(item, 'activation_generation', 'unknown')}; "
                            f"topology revision={_result_field(item, 'topology_revision', 'unknown')}"
                        )

            coordination = _result_field(scenario, "coordination_report")
            for grade in tuple(_result_field(coordination, "grades", ()) or ()):
                lines.append(
                    f"  Coordination {_result_field(grade, 'downstream_function_id', 'unknown')} → "
                    f"{_result_field(grade, 'upstream_function_id', 'unknown')}: "
                    f"{_result_field(grade, 'status', 'unknown')}; available CTI="
                    f"{_result_field(grade, 'available_cti_s', None)!s} s; required CTI="
                    f"{_result_field(grade, 'required_cti_s', None)!s} s"
                )
            lines.extend(
                f"  Diagnostic: {item}"
                for item in tuple(_result_field(scenario, "diagnostics", ()) or ())
            )

        self.set_result_details(
            "Archived Protection Study — Scenario Results" if historical
            else "Protection Study — Scenario Results",
            lines,
        )

    def select_case(self, study_id: UUID | None) -> None:
        """Select a canonical Study Case identity, or clear selection when None."""
        if study_id is None:
            if self._list.currentRow() >= 0:
                self._list.setCurrentRow(-1)
            return
        index = next((i for i, row in enumerate(self._case_rows)
                      if getattr(row, "study_id", None) == study_id), -1)
        if index >= 0 and self._list.currentRow() != index:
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
        if self._selection_changed_handler is not None:
            self._selection_changed_handler(self.selected_case())
        if self._result_selection_handler is not None:
            self._result_selection_handler(self.selected_case_id())

    def _update_draft_run_enabled(self) -> None:
        row = self.selected_case()
        status = str(getattr(row, "status", "") or "").strip().lower()
        selection_runnable = row is not None and status not in {"started", "running"}
        idle = self._run_future is None
        self._run.setEnabled(
            idle and selection_runnable and self._run_handler is not None
        )
        supported_draft = getattr(row, "study_type", None) in {"power_flow", "short_circuit"}
        self._run_draft.setEnabled(
            idle and selection_runnable and self._run_draft_handler is not None and supported_draft
        )
        self._cancel.setEnabled(
            self._run_future is not None
            and self._active_study_id is not None
            and self._cancel_handler is not None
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
            fault_type, ("sequence data determined by fault type", "Select a supported fault type.")
        )
        self._sequence_requirements.setText(f"{detail}. {explanation}")
        self._sequence_requirements.setToolTip(
            "Sequence impedances are prepared from canonical in-service Core equipment "
            "and transformer grounding/winding configuration."
        )

    def _create_study_case(self) -> None:
        if self._create_handler is None:
            return
        self._authoring_feedback.setText("")
        try:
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
                self._protection_evaluation_time.text(),
                self._protection_evaluation_step.text(),
                self._protection_scenario_id.text(),
                tuple(self._protection_scenario_rows),
                tuple(self._protection_coordination_rows),
            )
        except Exception as exc:
            self._authoring_feedback.setText(
                f"Study Case creation was rejected: {exc}. Your entries have been retained."
            )
            return
        if created is None:
            self._authoring_feedback.setText(
                "Study Case creation was not accepted. Your entries have been retained; review the validation message in application diagnostics."
            )
            return
        self._authoring_feedback.setText("Study Case created successfully.")
        self._case_name.clear()
        self._pv_buses.clear()
        self._protection_scenario_id.clear()
        self._protection_scenario_rows.clear()
        self._protection_scenario_list.clear()
        self._protection_coordination_rows.clear()
        self._protection_coordination_list.clear()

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
            self._update_draft_run_enabled()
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
