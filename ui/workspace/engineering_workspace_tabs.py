# ============================================================
# File: ui/workspace/engineering_workspace_tabs.py
# GridForge V2 — Engineering Workspace Tabs
# Author: Subhendu Mishra
# ============================================================

"""Read-only engineering workspace projections sharing Application state.

These views are presentation projections only. They do not own Core,
topology, study, or SLD authority.
"""

from __future__ import annotations

import math
from typing import Any
from uuid import UUID

from ui.panels.transient_result_view import TransientResultViewWidget
from core.application.read_models import TransientResultPresentationReadModel
from core.application.report_document import EngineeringReportDocument
from ui.styling.presentation_style import resolve_style_tokens

from ui.core.qt import (
    QLabel,
    QChart,
    QChartView,
    QLineSeries,
    QValueAxis,
    QComboBox,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QPushButton,
    QSplitter,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
    Qt,
)


class TopologyWorkspaceView(QWidget):
    """Project the Application NetworkReadModel as a topology inventory."""

    def __init__(self, application: Any, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        tokens = resolve_style_tokens()
        self._application = application
        self._table = QTableWidget(self)
        self._table.setColumnCount(4)
        self._table.setHorizontalHeaderLabels(("ID", "Type", "Connections", "Status"))
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.setAccessibleName("Project topology equipment table")
        self.setAccessibleDescription("Read-only Application topology projection. Rows identify electrical equipment, connectivity references and service state.")
        self._table.setAccessibleName("Project topology equipment inventory")
        self._table.setAccessibleDescription("Read-only table of canonical equipment identity, type, connectivity and operating status.")
        self._table.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(
            tokens.space_md_px,
            tokens.space_md_px,
            tokens.space_md_px,
            tokens.space_md_px,
        )
        layout.setSpacing(tokens.space_sm_px)
        layout.addWidget(self._table)
        self.refresh()

    def refresh(self) -> None:
        network = self._application.read_network()
        elements = tuple(network.elements)
        self._table.setRowCount(len(elements))
        for row, element in enumerate(elements):
            self._table.setItem(row, 0, QTableWidgetItem(str(element.object_id)))
            self._table.setItem(row, 1, QTableWidgetItem(str(element.element_type)))
            self._table.setItem(row, 2, QTableWidgetItem(", ".join(map(str, element.connectivity_refs))))
            status = element.attributes.get("in_service")
            self._table.setItem(row, 3, QTableWidgetItem(
                "In Service" if status is True else "Out of Service" if status is False else "Unknown"
            ))
        self._table.resizeColumnsToContents()


class MapWorkspaceView(QWidget):
    """Project persisted SLD geometry as a lightweight engineering map inventory."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._document: Any | None = None
        self._list = QListWidget(self)
        self.setAccessibleName("SLD geometry map inventory")
        self.setAccessibleDescription("Read-only listing of persisted SLD node identities and their saved geometry.")
        self._list.setAccessibleName("Persisted SLD geometry records")
        self._list.setAccessibleDescription("Select a listed SLD node to inspect its persisted identity and position.")
        self._list.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(
            tokens.space_md_px,
            tokens.space_md_px,
            tokens.space_md_px,
            tokens.space_md_px,
        )
        layout.setSpacing(tokens.space_sm_px)
        layout.addWidget(QLabel("SLD Geometry Map", self))
        layout.addWidget(self._list)
        self.set_document(None)

    def set_document(self, document: Any | None) -> None:
        self._document = document
        self.refresh()

    def refresh(self) -> None:
        self._list.clear()
        document = self._document
        if document is None:
            self._list.addItem("No SLD document is currently loaded.")
            return
        for node in document.model.nodes:
            position = getattr(node, "position", None)
            if position is None:
                self._list.addItem(f"{node.node_id} — position unavailable")
            else:
                self._list.addItem(
                    f"{node.equipment_id or node.node_id} — "
                    f"({getattr(position, 'x', 0):.1f}, {getattr(position, 'y', 0):.1f})"
                )


class ReportsWorkspaceView(QWidget):
    """Project published Study Results and selectable live/archive transient runs."""

    def __init__(self, application: Any, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        tokens = resolve_style_tokens()
        from ui.projection.study_projection import study_result_detail_lines

        self._application = application
        self._study_result_detail_lines = study_result_detail_lines
        self._transient_result_provider: Any | None = None
        self._results_by_id: dict[Any, Any] = {}
        # Distinguish first-load default selection from an explicit clear sent
        # by StudyProjection/Explorer; refresh must not silently reselect row 0.
        self._result_selection_explicitly_cleared = False
        # Archive selection has the same explicit-clear lifecycle as live results.
        # Refresh-driven list mutations are fenced from operator selection changes.
        self._archive_selection_explicitly_cleared = False
        self._refreshing_archive_selection = False

        self._results_list = QListWidget(self)
        self._result_case_filter = QComboBox(self)
        self._result_type_filter = QComboBox(self)
        self._result_freshness_filter = QComboBox(self)
        self._result_case_filter.addItem("All Study Cases", None)
        self._result_type_filter.addItem("All Study Types", None)
        self._result_freshness_filter.addItem("All Result States", None)
        self._result_freshness_filter.addItem("Current", "current")
        self._result_freshness_filter.addItem("Stale", "stale")
        self._result_freshness_filter.addItem("Evidence eligible", "eligible")
        self._result_freshness_filter.addItem("Evidence ineligible", "ineligible")
        self._result_case_filter.currentIndexChanged.connect(self._apply_result_filters)
        self._result_type_filter.currentIndexChanged.connect(self._apply_result_filters)
        self._result_freshness_filter.currentIndexChanged.connect(self._apply_result_filters)
        self._results_list.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self._results_list.currentRowChanged.connect(self._show_selected_result)
        self._results_list.itemSelectionChanged.connect(self._update_live_compare_enabled)
        self._export_handler: Any | None = None
        self._study_cases_panel: Any | None = None
        self._case_selection_handler: Any | None = None
        self._archive_selection_handler: Any | None = None
        self._export_result_button = QPushButton("Export Selected Result", self)
        self._export_result_button.clicked.connect(self._request_export)
        self._export_result_button.setEnabled(False)
        self._result_details = QListWidget(self)
        self._bus_results = QTableWidget(self)
        self._bus_results.setColumnCount(4)
        self._bus_results.setHorizontalHeaderLabels(
            ("Bus ID", "Voltage (pu)", "Voltage (kV)", "Angle (deg)")
        )
        self._bus_results.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._bus_results.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._short_circuit_contributions = QTableWidget(self)
        self._short_circuit_contributions.setColumnCount(6)
        self._short_circuit_contributions.setHorizontalHeaderLabels(
            ("Record", "Identity", "From / Bus", "To", "Current Magnitude", "Angle (deg)")
        )
        self._short_circuit_contributions.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._short_circuit_contributions.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._short_circuit_inspector = QTableWidget(self)
        self._short_circuit_inspector.setColumnCount(8)
        self._short_circuit_inspector.setHorizontalHeaderLabels(
            ("Record", "Equipment / Transformer", "Terminal / Bus / Loop", "Phase / Sequence",
             "Current", "Units", "Reference Direction", "Provenance / Status")
        )
        self._short_circuit_inspector.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._short_circuit_inspector.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        result_detail_panel = QWidget(self)
        result_detail_layout = QVBoxLayout(result_detail_panel)
        result_detail_layout.setContentsMargins(
            tokens.space_md_px,
            tokens.space_md_px,
            tokens.space_md_px,
            tokens.space_md_px,
        )
        result_detail_layout.setSpacing(tokens.space_sm_px)
        result_detail_layout.addWidget(QLabel("Execution Summary and Provenance", result_detail_panel))
        result_detail_layout.addWidget(self._result_details)
        result_detail_layout.addWidget(QLabel("Power Flow Bus Voltages", result_detail_panel))
        result_detail_layout.addWidget(self._bus_results)
        result_detail_layout.addWidget(QLabel("Short-Circuit Contributions", result_detail_panel))
        result_detail_layout.addWidget(self._short_circuit_contributions)
        result_detail_layout.addWidget(QLabel(
            "Short-Circuit Equipment, Terminal and Conductor Inspector", result_detail_panel
        ))
        result_detail_layout.addWidget(self._short_circuit_inspector)
        results_splitter = QSplitter(Qt.Orientation.Horizontal, self)
        results_splitter.addWidget(self._results_list)
        results_splitter.addWidget(result_detail_panel)
        results_splitter.setStretchFactor(0, 1)
        results_splitter.setStretchFactor(1, 3)
        results_page = QWidget(self)
        results_layout = QVBoxLayout(results_page)
        results_layout.setContentsMargins(
            tokens.space_md_px,
            tokens.space_md_px,
            tokens.space_md_px,
            tokens.space_md_px,
        )
        results_layout.setSpacing(tokens.space_sm_px)
        results_layout.addWidget(QLabel(
            "Published Study Results — select an execution to inspect its numerical summary and provenance.",
            results_page,
        ))
        result_filter_row = QHBoxLayout()
        result_filter_row.setContentsMargins(
            tokens.space_md_px,
            tokens.space_md_px,
            tokens.space_md_px,
            tokens.space_md_px,
        )
        result_filter_row.setSpacing(tokens.space_sm_px)
        result_filter_row.addWidget(QLabel("Study Case", results_page))
        result_filter_row.addWidget(self._result_case_filter)
        result_filter_row.addWidget(QLabel("Study Type", results_page))
        result_filter_row.addWidget(self._result_type_filter)
        result_filter_row.addWidget(QLabel("Result State", results_page))
        result_filter_row.addWidget(self._result_freshness_filter)
        result_filter_row.addWidget(self._export_result_button)
        self._compare_live_button = QPushButton("Compare Selected Results", results_page)
        self._compare_live_button.setEnabled(False)
        self._compare_live_button.clicked.connect(self.compare_selected_executions)
        result_filter_row.addWidget(self._compare_live_button)
        results_layout.addLayout(result_filter_row)
        results_layout.addWidget(results_splitter)
        self._power_flow_chart = QChartView(results_page)
        self._power_flow_chart.setMinimumHeight(tokens.study_chart_min_height_px)
        results_layout.addWidget(self._power_flow_chart)
        self._power_flow_chart.setVisible(False)

        self._transient_runs_list = QListWidget(self)
        self._transient_runs_list.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        transient_page = QWidget(self)
        transient_layout = QVBoxLayout(transient_page)
        transient_layout.setContentsMargins(
            tokens.space_md_px,
            tokens.space_md_px,
            tokens.space_md_px,
            tokens.space_md_px,
        )
        transient_layout.setSpacing(tokens.space_sm_px)
        transient_layout.addWidget(QLabel(
            "Transient executions — select any two live/archive runs to export a comparison.",
            transient_page,
        ))
        transient_layout.addWidget(self._transient_runs_list)
        self._transient_result_view = TransientResultViewWidget(transient_page)
        transient_layout.addWidget(self._transient_result_view)
        self._export_transient_button = QPushButton(
            "Export Selected Run / Comparison", transient_page
        )
        self._export_transient_button.setEnabled(False)
        self._export_transient_button.clicked.connect(self._request_export)
        self._compare_transient_button = QPushButton("Compare Selected Runs", transient_page)
        self._compare_transient_button.setEnabled(False)
        self._compare_transient_button.clicked.connect(self.compare_selected_executions)
        self._transient_runs_list.itemSelectionChanged.connect(
            self._update_transient_export_enabled
        )
        transient_layout.addWidget(self._export_transient_button)
        transient_layout.addWidget(self._compare_transient_button)
        self._transient_result_view.setVisible(False)

        self._archive_records_by_id: dict[UUID, Any] = {}
        self._archive_verification_report: Any | None = None
        self._archive_case_filter = QComboBox(self)
        self._archive_type_filter = QComboBox(self)
        self._archive_case_filter.addItem("All Study Cases", None)
        self._archive_type_filter.addItem("All Study Types", None)
        self._archive_case_filter.currentIndexChanged.connect(self._apply_archive_filters)
        self._archive_type_filter.currentIndexChanged.connect(self._apply_archive_filters)
        self._archive_list = QListWidget(self)
        self._archive_list.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self._archive_details = QListWidget(self)
        self._archive_comparison = QTableWidget(self)
        self._archive_comparison.setColumnCount(5)
        self._archive_comparison.setHorizontalHeaderLabels(
            ("Electrical Quantity", "Left", "Right", "Delta (R-L)", "Unit / Base")
        )
        self._archive_comparison.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._archive_comparison.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._archive_comparison.setVisible(False)
        self._compare_archives = QPushButton("Compare Selected Executions", self)
        self._compare_archives.setEnabled(False)
        self._compare_archives.clicked.connect(self._compare_selected_archives)
        self._inspect_archive_button = QPushButton("Inspect Archived Result", self)
        self._inspect_archive_button.setEnabled(False)
        self._inspect_archive_button.clicked.connect(self.inspect_selected_archive)
        self._export_archive_button = QPushButton(
            "Export Selected Archive / Comparison", self
        )
        self._export_archive_button.setEnabled(False)
        self._export_archive_button.clicked.connect(self._request_export)
        self._refresh_archive_button = QPushButton("Refresh Archive", self)
        self._refresh_archive_button.clicked.connect(self.refresh)
        self._verify_archive_button = QPushButton("Verify Archive Integrity", self)
        self._verify_archive_button.clicked.connect(self.verify_archive_integrity)
        self._archive_verification_details = QListWidget(self)
        self._archive_list.itemSelectionChanged.connect(self._on_archive_selection_changed)
        self._archive_list.itemSelectionChanged.connect(self._update_archive_compare_enabled)
        self._archive_list.itemSelectionChanged.connect(self._show_selected_archive)
        archive_detail_panel = QWidget(self)
        archive_detail_layout = QVBoxLayout(archive_detail_panel)
        archive_detail_layout.setContentsMargins(
            tokens.space_md_px,
            tokens.space_md_px,
            tokens.space_md_px,
            tokens.space_md_px,
        )
        archive_detail_layout.setSpacing(tokens.space_sm_px)
        archive_detail_layout.addWidget(QLabel("Archived Execution Provenance", archive_detail_panel))
        archive_detail_layout.addWidget(self._archive_details)
        archive_splitter = QSplitter(Qt.Orientation.Horizontal, self)
        archive_splitter.addWidget(self._archive_list)
        archive_splitter.addWidget(archive_detail_panel)
        archive_splitter.setStretchFactor(0, 1)
        archive_splitter.setStretchFactor(1, 2)
        archive_page = QWidget(self)
        archive_layout = QVBoxLayout(archive_page)
        archive_layout.setContentsMargins(
            tokens.space_md_px,
            tokens.space_md_px,
            tokens.space_md_px,
            tokens.space_md_px,
        )
        archive_layout.setSpacing(tokens.space_sm_px)
        archive_layout.addWidget(QLabel(
            "Historical Study executions — select one to inspect provenance, or exactly two to compare.",
            archive_page,
        ))
        archive_filter_row = QHBoxLayout()
        archive_filter_row.setContentsMargins(
            tokens.space_md_px,
            tokens.space_md_px,
            tokens.space_md_px,
            tokens.space_md_px,
        )
        archive_filter_row.setSpacing(tokens.space_sm_px)
        archive_filter_row.addWidget(QLabel("Study Case", archive_page))
        archive_filter_row.addWidget(self._archive_case_filter)
        archive_filter_row.addWidget(QLabel("Study Type", archive_page))
        archive_filter_row.addWidget(self._archive_type_filter)
        archive_layout.addLayout(archive_filter_row)
        archive_layout.addWidget(archive_splitter)
        archive_layout.addWidget(self._compare_archives)
        archive_layout.addWidget(self._inspect_archive_button)
        archive_layout.addWidget(self._export_archive_button)
        archive_layout.addWidget(self._refresh_archive_button)
        archive_layout.addWidget(self._verify_archive_button)
        archive_layout.addWidget(QLabel("Read-only Archive Integrity Report", archive_page))
        archive_layout.addWidget(self._archive_verification_details)

        self._specialized_results_page = QWidget(self)
        self._specialized_results_layout = QVBoxLayout(self._specialized_results_page)
        self._specialized_results_layout.setContentsMargins(
            tokens.space_md_px,
            tokens.space_md_px,
            tokens.space_md_px,
            tokens.space_md_px,
        )
        self._specialized_results_layout.setSpacing(tokens.space_sm_px)
        self._specialized_results_placeholder = QLabel(
            "Detailed Power Flow, Short-Circuit, Contingency and Protection result projections.",
            self._specialized_results_page,
        )
        self._specialized_results_layout.addWidget(self._specialized_results_placeholder)
        self._specialized_results_widget: QWidget | None = None

        self._comparison_page = QWidget(self)
        comparison_layout = QVBoxLayout(self._comparison_page)
        comparison_layout.setContentsMargins(
            tokens.space_md_px,
            tokens.space_md_px,
            tokens.space_md_px,
            tokens.space_md_px,
        )
        comparison_layout.setSpacing(tokens.space_sm_px)
        self._comparison_details = QListWidget(self._comparison_page)
        comparison_layout.addWidget(QLabel(
            "Application-owned compatibility and execution comparison.",
            self._comparison_page,
        ))
        comparison_layout.addWidget(self._comparison_details)
        self._transient_signal_comparison = QTableWidget(0, 6, self._comparison_page)
        self._transient_signal_comparison.setHorizontalHeaderLabels((
            "Signal", "Unit", "Source Samples",
            "Left Values (first 20)", "Right Values (first 20)", "Delta (first 20)",
        ))
        self._transient_signal_comparison.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._transient_signal_comparison.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        comparison_layout.addWidget(self._transient_signal_comparison)
        comparison_layout.addWidget(self._archive_comparison)

        self._tabs = QTabWidget(self)
        self._tabs.addTab(results_page, "Study Results")
        self._tabs.addTab(transient_page, "Transient Runs")
        self._tabs.addTab(archive_page, "Execution Archive")
        self._tabs.addTab(self._specialized_results_page, "Detailed Results")
        self._tabs.addTab(self._comparison_page, "Comparison")

        # One project-scoped inventory brings live and archived executions
        # together without merging their identities or lifecycle semantics.
        self._catalog_page = QWidget(self)
        catalog_layout = QVBoxLayout(self._catalog_page)
        catalog_layout.setContentsMargins(
            tokens.space_md_px,
            tokens.space_md_px,
            tokens.space_md_px,
            tokens.space_md_px,
        )
        catalog_layout.setSpacing(tokens.space_sm_px)
        catalog_layout.addWidget(QLabel(
            "All published executions — live and archived records remain distinct; "
            "integrity and engineering-evidence eligibility are reported separately.",
            self._catalog_page,
        ))
        catalog_filters = QHBoxLayout()
        catalog_filters.setContentsMargins(
            tokens.space_md_px,
            tokens.space_md_px,
            tokens.space_md_px,
            tokens.space_md_px,
        )
        catalog_filters.setSpacing(tokens.space_sm_px)
        self._catalog_search = QLineEdit(self._catalog_page)
        self._catalog_search.setAccessibleName("Search Study execution catalog")
        self._catalog_search.setAccessibleDescription(
            "Search live and archived Study records by case, project, source revision, source record ID or provenance."
        )
        self._catalog_search.setPlaceholderText("Search case, project, revision, execution or provenance…")
        self._catalog_source_filter = QComboBox(self._catalog_page)
        self._catalog_source_filter.addItem("All Sources", None)
        self._catalog_source_filter.addItem("Live", "LIVE")
        self._catalog_source_filter.addItem("Archive", "ARCHIVE")
        self._catalog_source_filter.setAccessibleName("Execution source filter")
        self._catalog_evidence_filter = QComboBox(self._catalog_page)
        self._catalog_evidence_filter.addItem("All Evidence States", None)
        self._catalog_evidence_filter.addItem("Evidence Eligible", "ELIGIBLE")
        self._catalog_evidence_filter.addItem("Evidence Ineligible", "INELIGIBLE")
        self._catalog_evidence_filter.setAccessibleName("Engineering evidence eligibility filter")
        self._catalog_integrity_filter = QComboBox(self._catalog_page)
        self._catalog_integrity_filter.addItem("All Integrity States", None)
        self._catalog_integrity_filter.addItem("Verified Archive", "VERIFIED")
        self._catalog_integrity_filter.addItem("Unverified Archive", "UNVERIFIED")
        self._catalog_integrity_filter.addItem("Invalid Archive", "INVALID")
        self._catalog_integrity_filter.setAccessibleName("Archive integrity filter")
        for widget in (
            self._catalog_search, self._catalog_source_filter,
            self._catalog_evidence_filter, self._catalog_integrity_filter,
        ):
            catalog_filters.addWidget(widget)
        self._catalog_export_button = QPushButton("Export Selected Execution", self._catalog_page)
        self._catalog_export_button.setAccessibleName("Export selected Study source record")
        self._catalog_export_button.setAccessibleDescription(
            "Export exactly the selected live result or archived record through the Application export service."
        )
        self._catalog_export_button.setEnabled(False)
        self._catalog_export_button.clicked.connect(self._request_export)
        catalog_filters.addWidget(self._catalog_export_button)
        catalog_layout.addLayout(catalog_filters)

        self._catalog_table = QTableWidget(0, 10, self._catalog_page)
        self._catalog_table.setHorizontalHeaderLabels((
            "Source", "Study Case", "Study Type", "Execution Status",
            "Freshness", "Archive Integrity", "Engineering Evidence",
            "Project ID", "Source Revision", "Source Record ID",
        ))
        self._catalog_table.setAccessibleName("Live and archived Study execution catalog")
        self._catalog_table.setAccessibleDescription(
            "Each row identifies one live Study result or archived record. Status, freshness, archive integrity "
            "and engineering evidence eligibility are separate. Press Enter or double-click to open the record."
        )
        self._catalog_table.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._catalog_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._catalog_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._catalog_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self._catalog_table.itemActivated.connect(self._open_catalog_item)
        self._catalog_table.itemSelectionChanged.connect(self._update_catalog_export_enabled)
        self._catalog_table.itemSelectionChanged.connect(
            self._update_engineering_report_actions
        )
        self._catalog_search.textChanged.connect(self._apply_catalog_filters)
        self._catalog_source_filter.currentIndexChanged.connect(self._apply_catalog_filters)
        self._catalog_evidence_filter.currentIndexChanged.connect(self._apply_catalog_filters)
        self._catalog_integrity_filter.currentIndexChanged.connect(self._apply_catalog_filters)
        catalog_layout.addWidget(self._catalog_table)
        self._catalog_tab_index = self._tabs.addTab(self._catalog_page, "Execution Catalog")

        # Application-owned engineering report snapshots are projected here;
        # this catalog does not calculate or mutate discipline results.
        self._engineering_report_page = QWidget(self)
        engineering_report_layout = QVBoxLayout(self._engineering_report_page)
        engineering_report_layout.setContentsMargins(
            tokens.space_md_px,
            tokens.space_md_px,
            tokens.space_md_px,
            tokens.space_md_px,
        )
        engineering_report_layout.setSpacing(tokens.space_sm_px)
        engineering_report_layout.addWidget(QLabel(
            "Generated SLD, Control, Protection and Studies reports. Each entry is an immutable "
            "Application snapshot tied to its project activation and source revision.",
            self._engineering_report_page,
        ))
        engineering_report_actions = QHBoxLayout()
        engineering_report_actions.setContentsMargins(
            tokens.space_md_px,
            tokens.space_md_px,
            tokens.space_md_px,
            tokens.space_md_px,
        )
        engineering_report_actions.setSpacing(tokens.space_sm_px)
        self._engineering_report_generate_sld_button = QPushButton(
            "Generate Current SLD Report", self._engineering_report_page
        )
        self._engineering_report_generate_sld_button.clicked.connect(
            self._request_generate_sld_report
        )
        self._engineering_report_generate_study_button = QPushButton(
            "Generate Selected Study Report", self._engineering_report_page
        )
        self._engineering_report_generate_study_button.clicked.connect(
            self._request_generate_study_report
        )
        engineering_report_actions.addWidget(self._engineering_report_generate_sld_button)
        engineering_report_actions.addWidget(self._engineering_report_generate_study_button)
        self._engineering_report_export_button = QPushButton(
            "Export Selected Report", self._engineering_report_page
        )
        self._engineering_report_export_button.setEnabled(False)
        self._engineering_report_export_button.clicked.connect(
            self._request_engineering_report_export
        )
        self._engineering_report_package_button = QPushButton(
            "Build Complete Four-Discipline Package", self._engineering_report_page
        )
        self._engineering_report_package_button.setEnabled(False)
        self._engineering_report_package_button.clicked.connect(
            self._request_engineering_report_package
        )
        engineering_report_actions.addWidget(self._engineering_report_export_button)
        engineering_report_actions.addWidget(self._engineering_report_package_button)
        engineering_report_layout.addLayout(engineering_report_actions)
        self._engineering_report_open_source_button = QPushButton(
            "Open Study Source", self._engineering_report_page
        )
        self._engineering_report_open_source_button.setEnabled(False)
        self._engineering_report_open_source_button.clicked.connect(
            self._open_selected_engineering_report_source
        )
        engineering_report_actions.addWidget(self._engineering_report_open_source_button)
        report_filter_row = QHBoxLayout()
        report_filter_row.setContentsMargins(
            tokens.space_md_px, tokens.space_md_px,
            tokens.space_md_px, tokens.space_md_px,
        )
        report_filter_row.setSpacing(tokens.space_sm_px)
        self._engineering_report_search = QLineEdit(self._engineering_report_page)
        self._engineering_report_search.setAccessibleName("Search engineering reports")
        self._engineering_report_search.setPlaceholderText(
            "Search discipline, title, source identity, project or revision…"
        )
        self._engineering_report_discipline_filter = QComboBox(self._engineering_report_page)
        self._engineering_report_discipline_filter.addItem("All Disciplines", None)
        for discipline in ("SLD", "Control", "Protection", "Studies"):
            self._engineering_report_discipline_filter.addItem(discipline, discipline.lower())
        self._engineering_report_source_filter = QComboBox(self._engineering_report_page)
        self._engineering_report_source_filter.addItem("All Sources", None)
        self._engineering_report_source_filter.addItem("Live Study", "live")
        self._engineering_report_source_filter.addItem("Archived Study", "archive")
        self._engineering_report_source_filter.addItem("Other Reports", "other")
        self._engineering_report_search.textChanged.connect(
            self._apply_engineering_report_filters
        )
        self._engineering_report_discipline_filter.currentIndexChanged.connect(
            self._apply_engineering_report_filters
        )
        self._engineering_report_source_filter.currentIndexChanged.connect(
            self._apply_engineering_report_filters
        )
        report_filter_row.addWidget(self._engineering_report_search)
        report_filter_row.addWidget(self._engineering_report_discipline_filter)
        report_filter_row.addWidget(self._engineering_report_source_filter)
        engineering_report_layout.addLayout(report_filter_row)
        self._engineering_report_table = QTableWidget(
            0, 7, self._engineering_report_page
        )
        self._engineering_report_table.setHorizontalHeaderLabels((
            "Discipline", "Report", "Source Identity", "Project", "Activation",
            "Source Revision", "Section Status",
        ))
        self._engineering_report_table.setAccessibleName(
            "Engineering report catalog"
        )
        self._engineering_report_table.setAccessibleDescription(
            "Immutable report snapshots for SLD, Control, Protection and Studies. "
            "Select one report to export or two or more compatible reports to build a package."
        )
        self._engineering_report_table.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._engineering_report_table.setEditTriggers(
            QTableWidget.EditTrigger.NoEditTriggers
        )
        self._engineering_report_table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows
        )
        self._engineering_report_table.setSelectionMode(
            QTableWidget.SelectionMode.ExtendedSelection
        )
        self._engineering_report_table.itemSelectionChanged.connect(
            self._update_engineering_report_actions
        )
        engineering_report_layout.addWidget(self._engineering_report_table)
        self._engineering_report_tab_index = self._tabs.addTab(
            self._engineering_report_page, "Engineering Reports"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(
            tokens.space_md_px,
            tokens.space_md_px,
            tokens.space_md_px,
            tokens.space_md_px,
        )
        layout.setSpacing(tokens.space_sm_px)
        layout.addWidget(self._tabs)
        self._apply_accessibility()
        self.refresh()

    def _apply_accessibility(self) -> None:
        """Name and order all live/archive result controls, including late-bound projections."""
        self.setAccessibleName("Studies and Results workbench")
        self.setAccessibleDescription(
            "Inspect published Power Flow, Short-Circuit and Transient results; compare live and archived "
            "executions; review provenance, freshness, archive integrity and engineering evidence."
        )
        named = (
            (self._tabs, "Study Results workbench pages", "Switch between Study Results, Transient Runs, Execution Archive, Detailed Results, Comparison and Execution Catalog."),
            (self._results_list, "Published Study result executions", "Select one or more live Study executions to inspect result details or compare compatible executions."),
            (self._result_case_filter, "Published result Study Case filter", "Filter live Study results by their originating Study Case."),
            (self._result_type_filter, "Published result Study type filter", "Filter live Study results by analysis type."),
            (self._result_freshness_filter, "Published result freshness and evidence filter", "Filter live results by current/stale revision and engineering evidence eligibility."),
            (self._export_result_button, "Export selected published Study result", "Export the selected Application-published result through the configured export service."),
            (self._compare_live_button, "Compare selected live Study results", "Compare the selected live Study executions when their result contracts permit comparison."),
            (self._result_details, "Published Study result summary and provenance", "Read-only summary, source revision, execution provenance and engineering result details."),
            (self._bus_results, "Power Flow bus voltage results", "Read-only bus voltage magnitude, engineering-unit voltage and phase-angle results."),
            (self._short_circuit_contributions, "Short-Circuit contribution results", "Read-only fault contribution records and current magnitudes with reference angles."),
            (self._short_circuit_inspector, "Short-Circuit equipment and terminal inspector", "Read-only equipment, transformer terminal, conductor-loop, phase/sequence, current and provenance details."),
            (self._power_flow_chart, "Power Flow result chart", "Read-only graphical projection of the selected Power Flow result."),
            (self._transient_runs_list, "Transient execution list", "Select live or archived transient executions for inspection and comparison."),
            (self._transient_result_view, "Transient result signal and event viewer", "Inspect transient time-series signals, event markers, quality and discontinuity evidence for the selected execution."),
            (self._export_transient_button, "Export selected transient execution or comparison", "Export the selected transient run or the selected two-run comparison."),
            (self._compare_transient_button, "Compare selected transient runs", "Compare exactly the selected transient executions."),
            (self._archive_case_filter, "Archived execution Study Case filter", "Filter archived Study executions by originating Study Case."),
            (self._archive_type_filter, "Archived execution Study type filter", "Filter archived Study executions by analysis type."),
            (self._archive_list, "Archived Study executions", "Select one or two archived executions to inspect provenance or compare results."),
            (self._archive_details, "Archived execution provenance details", "Read-only original execution identity, source project revision and archive provenance."),
            (self._archive_comparison, "Archived execution engineering comparison", "Read-only engineering quantity comparison between selected archived executions."),
            (self._compare_archives, "Compare selected archived executions", "Compare exactly two selected archive records."),
            (self._inspect_archive_button, "Inspect selected archived result", "Open the selected immutable archived result in the detailed result projection."),
            (self._export_archive_button, "Export selected archived result or comparison", "Export the selected archived execution or comparison through the Application export service."),
            (self._refresh_archive_button, "Refresh Study execution archive", "Refresh the archive projection from the authoritative archive read model."),
            (self._verify_archive_button, "Verify Study archive integrity", "Request integrity verification for the displayed archive records."),
            (self._archive_verification_details, "Study archive integrity verification report", "Read-only integrity verification status and evidence details."),
            (self._comparison_details, "Study execution comparison details", "Read-only compatibility, provenance and comparison outcome details."),
            (self._transient_signal_comparison, "Transient signal comparison table", "Read-only aligned signal units, source samples, values and deltas for the selected runs."),
            (self._catalog_search, "Search Study execution catalog", "Search live and archived Study records by case, project, source revision, execution identity or provenance."),
            (self._catalog_source_filter, "Execution source filter", "Filter the catalog to live executions, archived executions or both."),
            (self._catalog_evidence_filter, "Engineering evidence eligibility filter", "Filter records by engineering evidence eligibility."),
            (self._catalog_integrity_filter, "Archive integrity filter", "Filter archived records by verification and integrity status."),
            (self._catalog_export_button, "Export selected Study source record", "Export exactly the selected live result or archived record through the Application export service."),
            (self._catalog_table, "Live and archived Study execution catalog", "Each row identifies one live result or archived record. Status, freshness, archive integrity and engineering evidence eligibility are separate."),
        )
        for widget, name, description in named:
            widget.setAccessibleName(name)
            widget.setAccessibleDescription(description)
            if isinstance(widget, (QLineEdit, QComboBox, QListWidget, QPushButton, QTableWidget, QTabWidget, QChartView)) or widget is self._transient_result_view:
                widget.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        for widget in self.findChildren(QWidget):
            if isinstance(widget, (QLineEdit, QComboBox, QListWidget, QPushButton, QTableWidget, QTabWidget, QChartView)):
                widget.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
                if not widget.accessibleName():
                    widget.setAccessibleName(widget.objectName() or f"{type(widget).__name__} in Study Results")
                if not widget.accessibleDescription():
                    widget.setAccessibleDescription(
                        "Study Results workbench control or read-only result projection. "
                        "Use the visible label and current selection to identify its engineering context."
                    )
        focus_sequences = (
            (
                self._result_case_filter, self._result_type_filter, self._result_freshness_filter,
                self._export_result_button, self._compare_live_button, self._results_list,
                self._result_details, self._bus_results, self._short_circuit_contributions,
                self._short_circuit_inspector, self._power_flow_chart,
            ),
            (
                self._transient_runs_list, self._transient_result_view,
                self._export_transient_button, self._compare_transient_button,
            ),
            (
                self._archive_case_filter, self._archive_type_filter, self._archive_list,
                self._archive_details, self._compare_archives,
                self._inspect_archive_button, self._export_archive_button,
                self._refresh_archive_button, self._verify_archive_button,
                self._archive_verification_details,
            ),
            (self._comparison_details, self._transient_signal_comparison, self._archive_comparison),
            (
                self._catalog_search, self._catalog_source_filter, self._catalog_evidence_filter,
                self._catalog_integrity_filter, self._catalog_export_button, self._catalog_table,
            ),
        )
        for sequence in focus_sequences:
            focusable = [widget for widget in sequence if widget.focusPolicy() != Qt.FocusPolicy.NoFocus]
            for previous, current in zip(focusable, focusable[1:]):
                QWidget.setTabOrder(previous, current)

    @staticmethod
    def _evidence_presentation(record: Any) -> tuple[str, str]:
        eligible = bool(getattr(record, "evidence_eligible", False))
        reasons = tuple(
            str(reason).strip()
            for reason in (getattr(record, "eligibility_reasons", ()) or ())
            if str(reason).strip()
        )
        return (
            "ELIGIBLE" if eligible else "INELIGIBLE",
            "; ".join(reasons) if reasons else ("None" if eligible else "No refusal reason was published."),
        )

    def _populate_execution_catalog(
        self,
        live_results: tuple[Any, ...],
        archived_results: tuple[Any, ...],
        case_names: dict[Any, str],
    ) -> None:
        """Project all active-project executions without conflating source, integrity or eligibility."""
        selected_reference = self._selected_catalog_execution_ref()
        rows: list[tuple[Any, ...]] = []
        for result in live_results:
            identity = getattr(result, "study_id", None)
            if identity is None:
                continue
            evidence, reasons = self._evidence_presentation(result)
            value_status = getattr(getattr(result, "value", None), "status", None)
            status = str(getattr(result, "status", "unknown")).upper()
            if str(getattr(result, "study_type", "")).strip().lower() == "protection" and value_status is not None:
                status += f" / STUDY {str(value_status).upper()}"
            case_id = getattr(result, "study_id", None)
            tooltip = "\n".join((
                f"Source: LIVE",
                f"Study Case: {case_id}",
                f"Project: {getattr(result, 'project_id', 'unknown')}",
                f"Activation generation: {getattr(result, 'activation_generation', 'unknown')}",
                f"Source revision: {getattr(result, 'source_revision', 'unknown')}",
                f"Freshness: {'CURRENT' if bool(getattr(result, 'current', False)) else 'STALE'}",
                f"Engineering evidence: {evidence}",
                f"Eligibility refusal reasons: {reasons}",
            ))
            rows.append((
                "LIVE",
                case_names.get(case_id) or str(case_id),
                str(getattr(result, "study_type", "unknown")).replace("_", " ").title(),
                status,
                "CURRENT" if bool(getattr(result, "current", False)) else "STALE",
                "NOT APPLICABLE",
                evidence,
                str(getattr(result, "project_id", "unknown")),
                str(getattr(result, "source_revision", "unknown")),
                str(identity),
                ("live", str(identity)),
                tooltip,
            ))
        for record in archived_results:
            identity = getattr(record, "record_id", None)
            if identity is None:
                continue
            evidence, reasons = self._evidence_presentation(record)
            value_status = getattr(getattr(record, "value", None), "status", None)
            status = str(getattr(record, "status", "unknown")).upper()
            if str(getattr(record, "study_type", "")).strip().lower() == "protection" and value_status is not None:
                status += f" / STUDY {str(value_status).upper()}"
            case_id = getattr(record, "study_id", None)
            integrity = str(getattr(record, "integrity_status", "unverified")).strip().upper()
            tooltip = "\n".join((
                f"Source: ARCHIVE",
                f"Archive record: {identity}",
                f"Study Case: {case_id}",
                f"Project: {getattr(record, 'project_id', 'unknown')}",
                f"Activation generation: {getattr(record, 'activation_generation', 'unknown')}",
                f"Saved at (UTC): {getattr(record, 'saved_at', 'unknown')}",
                f"Source revision: {getattr(record, 'source_revision', 'unknown')}",
                f"Archive integrity: {integrity}",
                f"Integrity detail: {getattr(record, 'integrity_message', '') or '—'}",
                f"Engineering evidence: {evidence}",
                f"Eligibility refusal reasons: {reasons}",
            ))
            rows.append((
                "ARCHIVE",
                case_names.get(case_id) or str(case_id),
                str(getattr(record, "study_type", "unknown")).replace("_", " ").title(),
                status,
                "ARCHIVED",
                integrity,
                evidence,
                str(getattr(record, "project_id", "unknown")),
                str(getattr(record, "source_revision", "unknown")),
                str(identity),
                ("archive", str(identity)),
                tooltip,
            ))
        self._catalog_table.setRowCount(len(rows))
        for row_index, row in enumerate(rows):
            *values, reference, tooltip = row
            for column, value in enumerate(values):
                cell = QTableWidgetItem(str(value))
                cell.setToolTip(tooltip)
                if column == 0:
                    cell.setData(Qt.ItemDataRole.UserRole, reference)
                self._catalog_table.setItem(row_index, column, cell)
        self._catalog_table.resizeColumnsToContents()
        if selected_reference is not None:
            for row_index in range(self._catalog_table.rowCount()):
                cell = self._catalog_table.item(row_index, 0)
                if cell is not None and cell.data(Qt.ItemDataRole.UserRole) == selected_reference:
                    self._catalog_table.setCurrentCell(row_index, 0)
                    break
        self._apply_catalog_filters()
        self._update_catalog_export_enabled()

    def _selected_catalog_execution_ref(self) -> tuple[str, str] | None:
        row = self._catalog_table.currentRow()
        if row < 0:
            return None
        cell = self._catalog_table.item(row, 0)
        reference = cell.data(Qt.ItemDataRole.UserRole) if cell is not None else None
        if (
            isinstance(reference, tuple) and len(reference) == 2
            and reference[0] in {"live", "archive"}
            and isinstance(reference[1], str) and reference[1].strip()
        ):
            return reference
        return None

    def _update_catalog_export_enabled(self) -> None:
        self._catalog_export_button.setEnabled(
            callable(self._export_handler)
            and self._selected_catalog_execution_ref() is not None
        )

    def _apply_catalog_filters(self, *_args: Any) -> None:
        source = self._catalog_source_filter.currentData()
        evidence = self._catalog_evidence_filter.currentData()
        integrity = self._catalog_integrity_filter.currentData()
        needle = self._catalog_search.text().strip().casefold()
        for row in range(self._catalog_table.rowCount()):
            cells = tuple(
                self._catalog_table.item(row, column)
                for column in range(self._catalog_table.columnCount())
            )
            source_value = cells[0].text() if cells[0] is not None else ""
            integrity_value = cells[5].text() if cells[5] is not None else ""
            evidence_value = cells[6].text() if cells[6] is not None else ""
            haystack = " ".join(
                f"{cell.text()} {cell.toolTip()}" for cell in cells if cell is not None
            ).casefold()
            visible = (
                (source is None or source_value == source)
                and (evidence is None or evidence_value == evidence)
                and (integrity is None or integrity_value == integrity)
                and (not needle or needle in haystack)
            )
            self._catalog_table.setRowHidden(row, not visible)
            if not visible and row == self._catalog_table.currentRow():
                self._catalog_table.clearSelection()
                self._catalog_table.setCurrentCell(-1, -1)
        self._update_catalog_export_enabled()

    def _open_catalog_item(self, item: Any) -> None:
        """Activate a catalog row by keyboard or pointer using the same navigation path."""
        if item is None:
            return
        self._open_catalog_execution(item.row(), item.column())

    def _open_catalog_execution(self, row: int, _column: int) -> None:
        """Open the canonical live-result or archive detail view for the selected identity."""
        if row < 0 or row >= self._catalog_table.rowCount():
            return
        source_cell = self._catalog_table.item(row, 0)
        reference = source_cell.data(Qt.ItemDataRole.UserRole) if source_cell is not None else None
        if not isinstance(reference, tuple) or len(reference) != 2:
            return
        source, identity = reference
        if self.result_for_execution(source, identity) is None:
            self.refresh()
            self._tabs.setCurrentIndex(0 if source == "live" else 2)
            details = self._result_details if source == "live" else self._archive_details
            details.clear()
            details.addItem(
                "The selected catalog record is no longer available in the active project; "
                "the catalog has been refreshed."
            )
            return
        if source == "live":
            self._tabs.setCurrentIndex(0)
            # A catalog row is authoritative across the full live inventory.
            # Clear the Study Results page's presentation-only filters before
            # locating it; otherwise an ineligible/stale result can be absent
            # from this list even though the catalog intentionally exposes it.
            self._result_case_filter.setCurrentIndex(0)
            self._result_type_filter.setCurrentIndex(0)
            self._result_freshness_filter.setCurrentIndex(0)
            self._apply_result_filters()
            for index in range(self._results_list.count()):
                item = self._results_list.item(index)
                if str(item.data(Qt.ItemDataRole.UserRole)) == identity:
                    self._result_selection_explicitly_cleared = False
                    self._results_list.clearSelection()
                    self._results_list.setCurrentRow(-1)
                    self._results_list.setCurrentRow(index)
                    item.setSelected(True)
                    self._show_selected_result(index)
                    return
        elif source == "archive":
            self._tabs.setCurrentIndex(2)
            # The catalog's identity selection must not be hidden by filters
            # left behind on the separate archive page.
            self._archive_case_filter.setCurrentIndex(0)
            self._archive_type_filter.setCurrentIndex(0)
            self._apply_archive_filters()
            for index in range(self._archive_list.count()):
                item = self._archive_list.item(index)
                if str(item.data(Qt.ItemDataRole.UserRole)) == identity:
                    self._archive_selection_explicitly_cleared = False
                    self._archive_list.clearSelection()
                    self._archive_list.setCurrentRow(index)
                    item.setSelected(True)
                    return

    def _active_project_scope(self) -> tuple[str, int] | None:
        """Return the active project identity for Reports read-model fencing."""
        try:
            lifecycle = self._application.project_lifecycle
            context = lifecycle.context
            if not lifecycle.has_project or lifecycle.state != "ACTIVE" or context is None:
                return None
            generation = int(lifecycle.activation_generation)
            if generation <= 0:
                return None
            return str(context.project_id), generation
        except (AttributeError, RuntimeError, TypeError, ValueError):
            return None

    def refresh(self) -> None:
        self._refresh_engineering_report_catalog()
        project_scope = self._active_project_scope()
        if project_scope is None:
            self._results_by_id.clear()
            self._archive_records_by_id = {}
            self._catalog_table.setRowCount(0)
            self._update_catalog_export_enabled()
            self._results_list.clear()
            self._transient_runs_list.clear()
            self._archive_list.clear()
            self._transient_result_view.clear_result()
            self._clear_comparison_projection()
            self._archive_verification_report = None
            return
        selected_id = None
        current = self._results_list.currentItem()
        if current is not None:
            selected_id = current.data(Qt.ItemDataRole.UserRole)
        # Results supports multi-selection for live/live comparison. Preserve
        # every selected execution across read-model refresh, not only currentItem().
        selected_result_ids = {
            item.data(Qt.ItemDataRole.UserRole)
            for item in self._results_list.selectedItems()
            if item.data(Qt.ItemDataRole.UserRole) is not None
        }
        selected_execution_refs = set(self.selected_study_execution_refs())
        selected_archive_ids = set(self._selected_archive_ids())
        self._archive_verification_report = None
        self._archive_verification_details.clear()
        self._archive_verification_details.addItem(
            "Archive contents refreshed; run integrity verification again for a current report."
        )

        results = tuple(self._application.read_study_results())
        case_names = {
            getattr(case, "study_id", None): str(getattr(case, "display_name", "")).strip()
            for case in tuple(getattr(self._application, "study_cases", ()) or ())
            if getattr(case, "study_id", None) is not None
        }
        self._results_by_id = {
            result.study_id: result
            for result in results
            if getattr(result, "study_id", None) is not None
        }
        self._set_filter_options(
            self._result_case_filter, "All Study Cases",
            tuple((
                case_names.get(getattr(result, "study_id", None)) or str(getattr(result, "study_id", "unknown")),
                getattr(result, "study_id", None),
            ) for result in results),
        )
        self._set_filter_options(
            self._result_type_filter, "All Study Types",
            tuple((str(result.study_type).replace("_", " ").title(), str(result.study_type).strip().lower()) for result in results),
        )
        blocked = self._results_list.blockSignals(True)
        try:
            self._results_list.clear()
            for result in results:
                study_type = str(result.study_type).replace("_", " ").title()
                freshness = "CURRENT" if bool(result.current) else "STALE"
                evidence_state = "EVIDENCE ELIGIBLE" if bool(getattr(result, "evidence_eligible", False)) else "EVIDENCE INELIGIBLE"
                source_scope = (
                    f"Draft SLD r{result.draft_revision}"
                    if getattr(result, "draft_snapshot_id", None) is not None
                    else "Committed project"
                )
                case_name = case_names.get(result.study_id) or str(result.study_id)
                lifecycle_status = str(result.status).upper()
                value_status = getattr(getattr(result, "value", None), "status", None)
                status_label = lifecycle_status
                if study_type.strip().lower() == "protection" and value_status is not None:
                    status_label += f" / STUDY {str(value_status).upper()}"
                self._results_list.addItem(
                    f"{case_name}  |  {study_type}  |  {status_label}  |  "
                    f"{freshness} · {evidence_state}  |  {source_scope}"
                )
                self._results_list.item(self._results_list.count() - 1).setData(
                    Qt.ItemDataRole.UserRole, result.study_id
                )
            restored = next(
                (
                    index for index in range(self._results_list.count())
                    if self._results_list.item(index).data(Qt.ItemDataRole.UserRole) == selected_id
                ),
                -1 if selected_id is not None or self._result_selection_explicitly_cleared
                else (0 if self._results_list.count() else -1),
            )
            self._results_list.setCurrentRow(restored)
            for index in range(self._results_list.count()):
                item = self._results_list.item(index)
                if item.data(Qt.ItemDataRole.UserRole) in selected_result_ids:
                    item.setSelected(True)
        finally:
            self._results_list.blockSignals(blocked)
        self._apply_result_filters()
        selected_result_row = self._results_list.currentRow()
        if selected_result_row >= 0:
            self._show_selected_result(selected_result_row)

        self._transient_runs_list.clear()
        live = tuple(
            result for result in results
            if str(result.study_type).strip().lower() == "transient_stability"
        )
        for result in live:
            self._transient_runs_list.addItem(
                f"LIVE — {case_names.get(result.study_id) or result.study_id} — "
                f"generation {result.activation_generation} — {result.status}"
            )
            item = self._transient_runs_list.item(self._transient_runs_list.count() - 1)
            item.setData(Qt.ItemDataRole.UserRole, ("live", str(result.study_id)))
            if ("live", str(result.study_id)) in selected_execution_refs:
                item.setSelected(True)
        archived = tuple(
            self._application.read_archived_study_results(study_type="transient_stability")
        )
        for record in archived:
            self._transient_runs_list.addItem(
                f"ARCHIVE — {case_names.get(getattr(record, 'study_id', None)) or record.study_id} — "
                f"{record.saved_at} — {record.status}"
            )
            item = self._transient_runs_list.item(self._transient_runs_list.count() - 1)
            item.setData(Qt.ItemDataRole.UserRole, ("archive", str(record.record_id)))
            if ("archive", str(record.record_id)) in selected_execution_refs:
                item.setSelected(True)

        self._archive_records_by_id = {}
        archive_load_error: Exception | None = None
        try:
            archive_records = tuple(self._application.read_archived_study_results())
        except Exception as exc:
            archive_records = ()
            archive_load_error = exc
        # All live, transient and archive reads above must belong to the
        # same project activation before any result inventory is published.
        if self._active_project_scope() != project_scope:
            self._catalog_table.setRowCount(0)
            return
        self._populate_execution_catalog(results, archive_records, case_names)
        if self._active_project_scope() != project_scope:
            self._catalog_table.setRowCount(0)
            return
        self._set_filter_options(
            self._archive_case_filter, "All Study Cases",
            tuple((
                case_names.get(getattr(record, "study_id", None)) or str(getattr(record, "study_id", "unknown")),
                getattr(record, "study_id", None),
            ) for record in archive_records),
        )
        self._set_filter_options(
            self._archive_type_filter, "All Study Types",
            tuple((str(record.study_type).replace("_", " ").title(), str(record.study_type).strip().lower()) for record in archive_records),
        )
        self._refreshing_archive_selection = True
        self._archive_list.clear()
        for record in archive_records:
            try:
                record_id = UUID(str(record.record_id))
            except (AttributeError, TypeError, ValueError):
                continue
            self._archive_records_by_id[record_id] = record
            archive_lifecycle_status = str(record.status).upper()
            archive_value_status = getattr(getattr(record, "value", None), "status", None)
            archive_status_label = archive_lifecycle_status
            if str(getattr(record, "study_type", "")).strip().lower() == "protection" and archive_value_status is not None:
                archive_status_label += f" / STUDY {str(archive_value_status).upper()}"
            evidence_label, evidence_reasons = self._evidence_presentation(record)
            integrity_label = str(getattr(record, "integrity_status", "unverified")).upper()
            self._archive_list.addItem(
                f"{case_names.get(getattr(record, 'study_id', None)) or record.study_id} | "
                f"{str(record.study_type).replace('_', ' ').title()} | "
                f"{archive_status_label} | {record.saved_at} | "
                f"INTEGRITY {integrity_label} | EVIDENCE {evidence_label}"
            )
            archive_item = self._archive_list.item(self._archive_list.count() - 1)
            archive_item.setData(Qt.ItemDataRole.UserRole, record_id)
            archive_item.setToolTip(
                f"Record: {record.record_id}\nStudy Case: {getattr(record, 'study_id', 'unknown')}\n"
                f"Project: {getattr(record, 'project_id', 'unknown')}\n"
                f"Source revision: {getattr(record, 'source_revision', 'unknown')}\n"
                f"Archive integrity: {integrity_label}\n"
                f"Engineering evidence: {evidence_label}\n"
                f"Eligibility refusal reasons: {evidence_reasons}"
            )
        matching_archive_rows = tuple(
            index for index in range(self._archive_list.count())
            if self._archive_list.item(index).data(Qt.ItemDataRole.UserRole) in selected_archive_ids
        )
        if selected_archive_ids:
            # Restore only identities that still exist; never substitute an unrelated row.
            restored_archive = matching_archive_rows[0] if matching_archive_rows else -1
        elif self._archive_selection_explicitly_cleared:
            restored_archive = -1
        else:
            # Default to the first archive only on initial load.
            restored_archive = 0 if self._archive_list.count() else -1
        self._archive_list.setCurrentRow(restored_archive)
        for index in range(self._archive_list.count()):
            item = self._archive_list.item(index)
            if item.data(Qt.ItemDataRole.UserRole) in selected_archive_ids:
                item.setSelected(True)
        if (
            not selected_archive_ids
            and not self._archive_selection_explicitly_cleared
            and restored_archive >= 0
        ):
            # setCurrentRow() changes the current index but does not select an
            # item in ExtendedSelection mode; make the initial default explicit.
            self._archive_list.item(restored_archive).setSelected(True)
        self._refreshing_archive_selection = False
        self._apply_archive_filters()
        self._show_selected_archive()
        if archive_load_error is not None:
            self._archive_details.addItem(
                f"Archive load failed: {type(archive_load_error).__name__}: {archive_load_error}"
            )
            self._archive_verification_details.addItem(
                "Integrity status unavailable because archived records could not be loaded."
            )
        self._update_archive_compare_enabled()
        self._update_transient_export_enabled()


    def bind_study_cases_panel(self, panel: Any) -> None:
        """Bind the existing StudyProjection presentation widgets and case selection."""
        required = (
            "specialized_results_widget", "select_case", "select_archived_record",
            "set_contingency_result", "set_protection_study_result",
            "set_structured_result_details", "set_result_details",
        )
        if panel is None or any(
            not callable(getattr(panel, name, None)) for name in required
        ):
            raise TypeError("Study Cases panel does not expose the required result projections.")
        widget = panel.specialized_results_widget()
        if not isinstance(widget, QWidget):
            raise TypeError("Study Cases specialized result surface must be a QWidget.")
        self._study_cases_panel = panel
        self._case_selection_handler = panel.select_case
        self._archive_selection_handler = panel.select_archived_record
        if self._specialized_results_widget is not None:
            self._specialized_results_layout.removeWidget(self._specialized_results_widget)
        else:
            self._specialized_results_layout.removeWidget(self._specialized_results_placeholder)
            self._specialized_results_placeholder.hide()
        widget.setParent(self._specialized_results_page)
        self._specialized_results_layout.addWidget(widget)
        self._specialized_results_widget = widget
        self._apply_accessibility()

    def select_result_by_study_id(self, study_id: object | None) -> None:
        """Synchronize Explorer selection to the canonical live Results list."""
        self._result_selection_explicitly_cleared = study_id is None
        target = None if study_id is None else str(study_id)
        selected_row = next(
            (
                index for index in range(self._results_list.count())
                if str(self._results_list.item(index).data(Qt.ItemDataRole.UserRole)) == target
            ),
            -1,
        )
        if self._results_list.currentRow() != selected_row:
            self._results_list.clearSelection()
            self._results_list.setCurrentRow(selected_row)

    def set_engineering_report_handlers(
        self,
        export_handler: Any | None,
        package_handler: Any | None,
        sld_builder: Any | None = None,
        study_builder: Any | None = None,
    ) -> None:
        """Bind host-owned JSON export actions for immutable report snapshots."""
        if export_handler is not None and not callable(export_handler):
            raise TypeError("Engineering report export handler must be callable or None.")
        if package_handler is not None and not callable(package_handler):
            raise TypeError("Engineering report package handler must be callable or None.")
        if sld_builder is not None and not callable(sld_builder):
            raise TypeError("SLD report builder must be callable or None.")
        if study_builder is not None and not callable(study_builder):
            raise TypeError("Study report builder must be callable or None.")
        self._engineering_report_export_handler = export_handler
        self._engineering_report_package_handler = package_handler
        self._engineering_report_sld_builder = sld_builder
        self._engineering_report_study_builder = study_builder
        self._update_engineering_report_actions()

    def focus_engineering_report_catalog(self) -> None:
        """Focus the immutable engineering report catalog page."""
        self._tabs.setCurrentIndex(self._engineering_report_tab_index)

    def _refresh_engineering_report_catalog(self) -> None:
        reader = getattr(self._application, "read_engineering_report_catalog", None)
        table = self._engineering_report_table
        table.setRowCount(0)
        self._engineering_report_documents_by_row: dict[int, EngineeringReportDocument] = {}
        if not callable(reader):
            table.setRowCount(1)
            table.setItem(0, 0, QTableWidgetItem("Unavailable"))
            table.setItem(0, 1, QTableWidgetItem(
                "Application engineering report catalog is not configured."
            ))
            self._update_engineering_report_actions()
            return
        try:
            documents = tuple(reader())
        except Exception as exc:
            table.setRowCount(1)
            table.setItem(0, 0, QTableWidgetItem("Unavailable"))
            table.setItem(0, 1, QTableWidgetItem(
                f"Report catalog read failed: {type(exc).__name__}: {exc}"
            ))
            self._update_engineering_report_actions()
            return
        table.setRowCount(len(documents))
        for row, document in enumerate(documents):
            if not isinstance(document, EngineeringReportDocument):
                continue
            revision = document.source_revision
            revision_text = (
                "unavailable" if revision is None else
                "/".join(str(getattr(revision, name)) for name in (
                    "model_revision", "topology_revision",
                    "instrumentation_revision", "protection_equipment_revision",
                    "protection_configuration_revision",
                ))
            )
            section_status = "; ".join(
                f"{section.section_id}: {section.status}"
                for section in document.sections
            )
            values = (
                document.discipline.upper(),
                document.title,
                document.source_identity,
                document.project_id,
                str(document.activation_generation),
                revision_text,
                section_status,
            )
            for column, value in enumerate(values):
                cell = QTableWidgetItem(str(value))
                cell.setData(Qt.ItemDataRole.UserRole, row)
                table.setItem(row, column, cell)
            self._engineering_report_documents_by_row[row] = document
        table.resizeColumnsToContents()
        self._apply_engineering_report_filters()
        self._update_engineering_report_actions()

    def _engineering_report_execution_reference(self, document: EngineeringReportDocument) -> tuple[str, str] | None:
        if document.discipline.strip().lower() != "studies":
            return None
        for section in document.sections:
            if section.section_id != "execution_summary" or not section.records:
                continue
            record = section.records[0]
            source = str(record.get("source", "")).strip().lower()
            identity = record.get("execution_record_id")
            if source == "archive" and not identity:
                identity = record.get("record_id")
            if source not in {"live", "archive"} or not isinstance(identity, str):
                return None
            try:
                return source, str(UUID(identity))
            except (TypeError, ValueError):
                return None
        return None

    def _apply_engineering_report_filters(self, *_args: Any) -> None:
        discipline = self._engineering_report_discipline_filter.currentData()
        source = self._engineering_report_source_filter.currentData()
        needle = self._engineering_report_search.text().strip().casefold()
        for row in range(self._engineering_report_table.rowCount()):
            document = self._engineering_report_documents_by_row.get(row)
            if document is None:
                self._engineering_report_table.setRowHidden(row, True)
                continue
            source_ref = self._engineering_report_execution_reference(document)
            source_value = source_ref[0] if source_ref is not None else "other"
            haystack = " ".join((
                document.discipline, document.title, document.source_identity,
                document.project_id, str(document.activation_generation),
                str(document.source_revision),
                " ".join(section.title + " " + " ".join(section.diagnostics) for section in document.sections),
            )).casefold()
            visible = (
                (discipline is None or document.discipline.strip().lower() == discipline)
                and (source is None or source_value == source)
                and (not needle or needle in haystack)
            )
            self._engineering_report_table.setRowHidden(row, not visible)
            if not visible and row == self._engineering_report_table.currentRow():
                self._engineering_report_table.clearSelection()
                self._engineering_report_table.setCurrentCell(-1, -1)
        self._update_engineering_report_actions()

    def _open_selected_engineering_report_source(self) -> None:
        selected = self._selected_engineering_report_documents()
        if len(selected) != 1:
            return
        reference = self._engineering_report_execution_reference(selected[0])
        if reference is None:
            return
        for row in range(self._catalog_table.rowCount()):
            cell = self._catalog_table.item(row, 0)
            if cell is not None and cell.data(Qt.ItemDataRole.UserRole) == reference:
                self._tabs.setCurrentIndex(self._catalog_tab_index)
                self._open_catalog_execution(row, 0)
                return
        self.refresh()
        for row in range(self._catalog_table.rowCount()):
            cell = self._catalog_table.item(row, 0)
            if cell is not None and cell.data(Qt.ItemDataRole.UserRole) == reference:
                self._tabs.setCurrentIndex(self._catalog_tab_index)
                self._open_catalog_execution(row, 0)
                return
        self._tabs.setCurrentIndex(self._catalog_tab_index)
        self._result_details.clear()
        self._result_details.addItem(
            "The report's exact source execution is no longer present in the active project catalog."
        )

    def _selected_engineering_report_documents(
        self,
    ) -> tuple[EngineeringReportDocument, ...]:
        rows = sorted({
            item.row() for item in self._engineering_report_table.selectedItems()
        })
        return tuple(
            self._engineering_report_documents_by_row[row]
            for row in rows
            if row in self._engineering_report_documents_by_row
        )

    def _update_engineering_report_actions(self) -> None:
        selected = self._selected_engineering_report_documents()
        self._engineering_report_export_button.setEnabled(
            callable(getattr(self, "_engineering_report_export_handler", None))
            and len(selected) == 1
        )
        selected_disciplines = {item.discipline.strip().lower() for item in selected}
        required_disciplines = {"sld", "control", "protection", "studies"}
        self._engineering_report_package_button.setEnabled(
            callable(getattr(self, "_engineering_report_package_handler", None))
            and required_disciplines.issubset(selected_disciplines)
        )
        self._engineering_report_generate_sld_button.setEnabled(
            callable(getattr(self, "_engineering_report_sld_builder", None))
        )
        self._engineering_report_generate_study_button.setEnabled(
            callable(getattr(self, "_engineering_report_study_builder", None))
            and self._selected_catalog_execution_ref() is not None
        )
        self._engineering_report_open_source_button.setEnabled(
            len(selected) == 1
            and self._engineering_report_execution_reference(selected[0]) is not None
        )

    def _request_generate_sld_report(self) -> None:
        handler = getattr(self, "_engineering_report_sld_builder", None)
        if callable(handler):
            handler()
            self._refresh_engineering_report_catalog()

    def _request_generate_study_report(self) -> None:
        handler = getattr(self, "_engineering_report_study_builder", None)
        execution_ref = self._selected_catalog_execution_ref()
        if callable(handler) and execution_ref is not None:
            handler(execution_ref)
            self._refresh_engineering_report_catalog()

    def _request_engineering_report_export(self) -> None:
        selected = self._selected_engineering_report_documents()
        handler = getattr(self, "_engineering_report_export_handler", None)
        if len(selected) == 1 and callable(handler):
            handler(selected[0])

    def _request_engineering_report_package(self) -> None:
        selected = self._selected_engineering_report_documents()
        handler = getattr(self, "_engineering_report_package_handler", None)
        if len(selected) >= 2 and callable(handler):
            handler(selected)

    def set_export_handler(self, handler: Any | None) -> None:
        """Bind the host's export workflow; Reports never serializes results itself."""
        if handler is not None and not callable(handler):
            raise TypeError("Study export handler must be callable or None.")
        self._export_handler = handler
        self._export_result_button.setEnabled(
            handler is not None and len(self._selected_live_result_refs()) == 1
        )
        self._update_transient_export_enabled()
        self._update_catalog_export_enabled()

    def _request_export(self) -> None:
        handler = self._export_handler
        if not callable(handler):
            return
        execution_refs = self.export_execution_refs_for_active_view()
        # Study Results and Execution Catalog export one selected record;
        # Transient Runs and Execution Archive may export one or compare two.
        active_page = self._tabs.currentIndex()
        if active_page == 0 and len(execution_refs) != 1:
            return
        if active_page in {1, 2} and len(execution_refs) not in {1, 2}:
            return
        if active_page == self._catalog_tab_index and len(execution_refs) != 1:
            return
        if active_page not in {0, 1, 2, self._catalog_tab_index}:
            return
        # The host callback contract is identity-bearing: it must resolve
        # precisely these live/archive records through the Application layer.
        handler(execution_refs)

    def selected_result(self) -> Any | None:
        """Return the selected immutable live StudyResultReadModel."""
        item = self._results_list.currentItem()
        if item is None:
            return None
        return self._results_by_id.get(item.data(Qt.ItemDataRole.UserRole))

    def result_for_execution(self, source: str, record_id: str) -> Any | None:
        """Resolve an execution only while its source record belongs to the active project scope."""
        normalized_source = str(source).strip().lower()
        scope = self._active_project_scope()
        if scope is None:
            return None
        try:
            identity = UUID(str(record_id))
        except (TypeError, ValueError):
            return None
        if normalized_source == "live":
            record = self._results_by_id.get(identity)
            if (
                record is None
                or str(getattr(record, "project_id", "")) != scope[0]
                or getattr(record, "activation_generation", None) != scope[1]
            ):
                return None
            return record
        if normalized_source == "archive":
            record = self._archive_records_by_id.get(identity)
            # Archived executions remain historical evidence across activation
            # generations, but must still belong to the currently open project.
            if record is None or str(getattr(record, "project_id", "")) != scope[0]:
                return None
            return record
        return None

    def _update_live_compare_enabled(self) -> None:
        selected_count = len(self._selected_live_result_refs())
        if hasattr(self, "_export_result_button"):
            self._export_result_button.setEnabled(
                callable(self._export_handler) and selected_count == 1
            )
        if hasattr(self, "_compare_live_button"):
            self._compare_live_button.setEnabled(selected_count == 2)

    def _selected_live_result_refs(self) -> tuple[tuple[str, str], ...]:
        return tuple(
            ("live", str(item.data(Qt.ItemDataRole.UserRole)))
            for item in self._results_list.selectedItems()
            if item.data(Qt.ItemDataRole.UserRole) is not None
        )

    def _update_transient_export_enabled(self) -> None:
        if not hasattr(self, "_export_transient_button"):
            return
        selected_count = len(self.selected_study_execution_refs())
        self._export_transient_button.setEnabled(
            callable(self._export_handler) and selected_count in {1, 2}
        )
        self._compare_transient_button.setEnabled(selected_count == 2)

    @staticmethod
    def _set_filter_options(combo: QComboBox, label: str, values: tuple[tuple[str, Any], ...]) -> None:
        selected = combo.currentData()
        blocked = combo.blockSignals(True)
        try:
            combo.clear()
            combo.addItem(label, None)
            seen = set()
            for display, value in values:
                if value in seen:
                    continue
                seen.add(value)
                combo.addItem(display, value)
            index = combo.findData(selected)
            combo.setCurrentIndex(index if index >= 0 else 0)
        finally:
            combo.blockSignals(blocked)

    def _apply_result_filters(self, *_args: Any) -> None:
        case_id = self._result_case_filter.currentData()
        study_type = self._result_type_filter.currentData()
        freshness = self._result_freshness_filter.currentData()
        for index in range(self._results_list.count()):
            item = self._results_list.item(index)
            result = self._results_by_id.get(item.data(Qt.ItemDataRole.UserRole))
            visible = result is not None
            if case_id is not None:
                visible = visible and str(getattr(result, "study_id", "")) == str(case_id)
            if study_type is not None:
                visible = visible and str(getattr(result, "study_type", "")).strip().lower() == study_type
            if freshness == "current":
                visible = visible and bool(getattr(result, "current", False))
            elif freshness == "stale":
                visible = visible and not bool(getattr(result, "current", False))
            elif freshness == "eligible":
                visible = visible and bool(getattr(result, "evidence_eligible", False))
            elif freshness == "ineligible":
                visible = visible and not bool(getattr(result, "evidence_eligible", False))
            item.setHidden(not visible)
            # A filtered-out result must not remain part of a live/live
            # comparison merely because QListWidget retains hidden selection.
            if not visible and item.isSelected():
                item.setSelected(False)
        row = self._results_list.currentRow()
        if row >= 0 and self._results_list.item(row).isHidden():
            self._results_list.setCurrentRow(-1)
        elif row < 0:
            self._show_selected_result(-1)
        self._update_live_compare_enabled()

    def _apply_archive_filters(self, *_args: Any) -> None:
        case_id = self._archive_case_filter.currentData()
        study_type = self._archive_type_filter.currentData()
        for index in range(self._archive_list.count()):
            item = self._archive_list.item(index)
            record_id = item.data(Qt.ItemDataRole.UserRole)
            record = self._archive_records_by_id.get(record_id)
            visible = record is not None
            if case_id is not None:
                visible = visible and str(getattr(record, "study_id", "")) == str(case_id)
            if study_type is not None:
                visible = visible and str(getattr(record, "study_type", "")).strip().lower() == study_type
            item.setHidden(not visible)
            if not visible:
                item.setSelected(False)
        self._update_archive_compare_enabled()

    def _show_selected_result(self, row: int) -> None:
        self._result_details.clear()
        self._bus_results.setRowCount(0)
        self._power_flow_chart.setVisible(False)
        if hasattr(self, "_export_result_button"):
            self._export_result_button.setEnabled(
                callable(self._export_handler)
                and 0 <= row < self._results_list.count()
                and self.selected_result() is not None
            )
        self._short_circuit_contributions.setRowCount(0)
        self._short_circuit_inspector.setRowCount(0)
        if row < 0 or row >= self._results_list.count():
            self._transient_result_view.clear_result()
            self._result_details.addItem("No published Study Result is available.")
            if callable(self._case_selection_handler):
                self._case_selection_handler(None)
            if self._study_cases_panel is not None:
                self._study_cases_panel.set_result_details(
                    "Study Results", ("No published Study Result is selected.",)
                )
            return
        item = self._results_list.item(row)
        study_id = item.data(Qt.ItemDataRole.UserRole)
        result = self._results_by_id.get(study_id)
        if result is None:
            self._transient_result_view.clear_result()
            self._result_details.addItem("The selected Study Result is no longer available.")
            if self._study_cases_panel is not None:
                self._study_cases_panel.set_result_details(
                    "Study Results", ("The selected published result is no longer available.",)
                )
            return
        try:
            lines = self._study_result_detail_lines(result)
        except Exception as exc:
            self._result_details.addItem(f"Study result details could not be formatted: {exc}")
            return
        for line in lines:
            self._result_details.addItem(str(line))

        study_type = str(result.study_type).strip().lower()
        value = getattr(result, "value", None)
        if callable(self._case_selection_handler):
            self._case_selection_handler(study_id)
        panel = self._study_cases_panel
        if panel is not None:
            if study_type == "contingency":
                panel.set_contingency_result(value, provenance=result, historical=False)
            elif study_type == "protection":
                panel.set_protection_study_result(result, historical=False)
            elif study_type not in {"transient_stability"}:
                title = f"{study_type.replace('_', ' ').title()} Result"
                panel.set_structured_result_details(
                    title, self._study_result_detail_lines(result)
                )
        if study_type == "transient_stability":
            model = getattr(self._study_cases_panel, "transient_result_model", None)
            if model is not None:
                self._transient_result_view.set_result(model)
            else:
                self._transient_result_view.clear_result()
        else:
            self._transient_result_view.clear_result()
        if study_type == "power_flow":
            buses = tuple(getattr(value, "buses", ()) or ())
            self._bus_results.setRowCount(len(buses))
            for index, bus in enumerate(buses):
                values = (
                    getattr(bus, "bus_id", None),
                    getattr(bus, "voltage_pu", None),
                    getattr(bus, "voltage_kv", None),
                    getattr(bus, "angle_deg", None),
                )
                for column, cell_value in enumerate(values):
                    rendered = "—" if cell_value is None else str(cell_value)
                    self._bus_results.setItem(index, column, QTableWidgetItem(rendered))
            self._bus_results.resizeColumnsToContents()
        elif study_type in {"short_circuit", "short-circuit"}:
            rows = []
            for record in (getattr(value, "source_contributions", {}) or {}).values():
                rows.append((
                    "Source",
                    getattr(record, "source_id", "—"),
                    getattr(record, "bus_id", "—"),
                    "—",
                    getattr(record, "magnitude", None),
                    getattr(record, "angle_deg", None),
                ))
            for record in (getattr(value, "branch_currents", {}) or {}).values():
                rows.append((
                    "Branch",
                    getattr(record, "branch_id", "—"),
                    getattr(record, "from_bus_id", "—"),
                    getattr(record, "to_bus_id", "—"),
                    getattr(record, "magnitude", None),
                    getattr(record, "angle_deg", None),
                ))
            self._short_circuit_contributions.setRowCount(len(rows))
            for index, values in enumerate(rows):
                for column, cell_value in enumerate(values):
                    rendered = "—" if cell_value is None else str(cell_value)
                    self._short_circuit_contributions.setItem(
                        index, column, QTableWidgetItem(rendered)
                    )
            self._short_circuit_contributions.resizeColumnsToContents()

            inspector_rows = []
            for record in (getattr(value, "equipment_currents", {}) or {}).values():
                inspector_rows.append((
                    "Equipment", getattr(record, "equipment_id", "—"),
                    getattr(record, "bus_id", None) or "—", "aggregate",
                    getattr(record, "current", None), "model units", "not specified",
                    f"type={getattr(record, 'equipment_type', 'unknown')}",
                ))
            for record in (getattr(value, "terminal_currents", {}) or {}).values():
                components = []
                for label, mapping_name in (("phase", "phase_currents"), ("sequence", "sequence_currents")):
                    mapping = getattr(record, mapping_name, {}) or {}
                    components.extend(f"{label} {key}={current}" for key, current in mapping.items())
                provenance = getattr(record, "sequence_provenance", {}) or {}
                inspector_rows.append((
                    "Terminal", getattr(record, "equipment_id", "—"),
                    f"{getattr(record, 'terminal_role', '—')} / {getattr(record, 'bus_id', '—')}",
                    "; ".join(components) or "—", getattr(record, "current", None),
                    getattr(record, "current_units", "—"), getattr(record, "reference_direction", "—"),
                    f"type={getattr(record, 'equipment_type', 'unknown')}; sequence={provenance}",
                ))
            for record in (getattr(value, "conductor_currents", {}) or {}).values():
                provenance = getattr(record, "provenance", {}) or {}
                inspector_rows.append((
                    "Conductor", getattr(record, "equipment_id", "—"),
                    f"{getattr(record, 'terminal_role', '—')} / {getattr(record, 'bus_id', '—')}",
                    getattr(record, "phase_or_sequence", "—"), getattr(record, "current", None),
                    getattr(record, "current_units", "—"), getattr(record, "reference_direction", "—"),
                    f"id={getattr(record, 'conductor_id', '—')}; revision={getattr(record, 'topology_revision', '—')}; "
                    f"base={getattr(record, 'base_mva', '—')} MVA / {getattr(record, 'voltage_base_kv', '—')} kV; "
                    f"provenance={provenance}",
                ))
            delta_groups = getattr(value, "transformer_delta_loop_currents", {}) or {}
            for transformer_id, loop_records in delta_groups.items():
                for record in (loop_records or {}).values():
                    inspector_rows.append((
                        "Internal delta loop", transformer_id,
                        f"{getattr(record, 'winding', '—')} / {getattr(record, 'loop_id', '—')}",
                        "internal loop", getattr(record, "current_a", None),
                        "A (primary); " + str(getattr(record, "current_pu", "—")) + " pu",
                        getattr(record, "positive_direction", "—"),
                        f"scope={getattr(record, 'measurement_scope', '—')}; "
                        f"external CT eligible={getattr(record, 'external_ct_measurement_eligible', '—')}; "
                        f"base={getattr(record, 'base_mva', '—')} MVA / "
                        f"{getattr(record, 'voltage_base_kv', '—')} kV",
                    ))
            self._short_circuit_inspector.setRowCount(len(inspector_rows))
            for index, values in enumerate(inspector_rows):
                for column, cell_value in enumerate(values):
                    rendered = "—" if cell_value is None else str(cell_value)
                    self._short_circuit_inspector.setItem(index, column, QTableWidgetItem(rendered))
            self._short_circuit_inspector.resizeColumnsToContents()
            if not inspector_rows:
                self._result_details.addItem(
                    "Equipment/terminal/conductor diagnostics are not published for this execution."
                )


    def bind_transient_result_provider(self, provider: Any) -> None:
        """Bind the Study Cases projection's immutable transient result read model."""
        if not callable(provider):
            raise TypeError("Transient result provider must be callable.")
        self._transient_result_provider = provider

    def plot_selected_result(self) -> bool:
        """Plot selected live or archived Study evidence without recalculating data."""
        selected_tab = self._tabs.currentIndex()
        result = None
        historical = False
        study_id = None

        if selected_tab == 1:
            execution_refs = self.selected_study_execution_refs()
            if len(execution_refs) == 1:
                source, identity = execution_refs[0]
                try:
                    execution_id = UUID(str(identity))
                except (TypeError, ValueError):
                    execution_id = None
                if execution_id is not None and source == "live":
                    result = self._results_by_id.get(execution_id)
                    study_id = execution_id
                elif execution_id is not None and source == "archive":
                    result = self._archive_records_by_id.get(execution_id)
                    historical = result is not None
        elif selected_tab == 2:
            selected_archive_ids = self._selected_archive_ids()
            if len(selected_archive_ids) == 1:
                result = self._archive_records_by_id.get(selected_archive_ids[0])
                historical = result is not None
        else:
            item = self._results_list.currentItem()
            study_id = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
            result = self._results_by_id.get(study_id)

        if result is None:
            self._result_details.clear()
            self._result_details.addItem(
                "Select exactly one live or archived execution in the active Results tab before plotting."
            )
            self._tabs.setCurrentIndex(selected_tab if selected_tab in {0, 1, 2} else 0)
            return False

        study_id = getattr(result, "study_id", study_id)
        study_type = str(getattr(result, "study_type", "")).strip().lower()
        if study_type == "transient_stability":
            if historical:
                reader = getattr(self._application, "read_archived_transient_study_result", None)
                try:
                    model = reader(
                        result.record_id,
                        activation_generation=getattr(result, "activation_generation", None),
                    ) if callable(reader) else None
                except Exception as exc:
                    model = None
                    self._result_details.clear()
                    self._result_details.addItem(
                        f"Archived transient presentation could not be loaded: {exc}"
                    )
            else:
                provider = self._transient_result_provider
                model = provider(study_id) if callable(provider) else None
            if not isinstance(model, TransientResultPresentationReadModel):
                self._result_details.clear()
                self._result_details.addItem(
                    "Archived transient plot unavailable: Application did not publish a matching "
                    "historical TransientResultPresentationReadModel."
                    if historical else
                    "Transient plot unavailable: the Study Cases projection has no immutable "
                    "TransientResultPresentationReadModel for the selected live execution."
                )
                self._tabs.setCurrentIndex(0)
                return False
            if (
                str(model.study_id) != str(study_id)
                or bool(getattr(model, "historical", False)) != historical
                or (
                    historical
                    and str(getattr(model, "record_id", None))
                    != str(getattr(result, "record_id", None))
                )
            ):
                self._result_details.clear()
                self._result_details.addItem(
                    "Transient plot unavailable: the Application presentation does not match "
                    "the selected live/archive execution identity."
                )
                self._tabs.setCurrentIndex(0)
                return False
            self._transient_result_view.set_result(model)
            self._transient_result_view.setVisible(True)
            self._tabs.setCurrentIndex(1)
            return True

        if study_type == "short_circuit":
            value = getattr(result, "value", None)
            source_records = tuple(
                (getattr(record, "source_id", "unknown"), getattr(record, "magnitude", None))
                for record in (getattr(value, "source_contributions", {}) or {}).values()
            )
            branch_records = tuple(
                (getattr(record, "branch_id", "unknown"), getattr(record, "magnitude", None))
                for record in (getattr(value, "branch_currents", {}) or {}).values()
            )
            chart = QChart()
            plotted_series = []
            max_index = 0
            finite_values = []
            record_groups = (
                ("Source contributions", source_records, 1),
                ("Branch currents", branch_records, len(source_records) + 1),
            )
            for label, records, start_index in record_groups:
                points = []
                for index, (_identity, magnitude) in enumerate(records, start=start_index):
                    if (
                        isinstance(magnitude, bool)
                        or not isinstance(magnitude, (int, float))
                        or not math.isfinite(float(magnitude))
                    ):
                        continue
                    points.append((float(index), float(magnitude)))
                    finite_values.append(float(magnitude))
                if not points:
                    continue
                series = QLineSeries()
                series.setName(label)
                for x_value, y_value in points:
                    series.append(x_value, y_value)
                chart.addSeries(series)
                plotted_series.append(series)
                max_index = max(max_index, start_index + len(records) - 1)
            # Add phase-current magnitude traces only where the solver published
            # explicit complex phase records. Do not synthesize missing phases.
            phase_groups = (
                ("Source", source_records, "source_contributions"),
                ("Branch", branch_records, "branch_currents"),
                ("Equipment", tuple(
                    (getattr(record, "equipment_id", "unknown"), getattr(record, "magnitude", None))
                    for record in (getattr(value, "equipment_currents", {}) or {}).values()
                ), "equipment_currents"),
            )
            for group_label, records, attribute in phase_groups:
                source_mapping = getattr(value, attribute, {}) or {}
                phase_names = sorted({
                    str(phase)
                    for record in source_mapping.values()
                    for phase in (getattr(record, "phase_currents", {}) or {})
                })
                for phase_name in phase_names:
                    points = []
                    for index, record in enumerate(source_mapping.values(), start=1):
                        phase_current = (getattr(record, "phase_currents", {}) or {}).get(phase_name)
                        if phase_current is None:
                            continue
                        try:
                            magnitude = abs(complex(phase_current))
                        except (TypeError, ValueError, OverflowError):
                            continue
                        if not math.isfinite(magnitude):
                            continue
                        points.append((float(index), magnitude))
                        finite_values.append(magnitude)
                    if not points:
                        continue
                    series = QLineSeries()
                    series.setName(f"{group_label} phase {phase_name}")
                    for x_value, y_value in points:
                        series.append(x_value, y_value)
                    chart.addSeries(series)
                    plotted_series.append(series)
                    max_index = max(max_index, len(records))

            # Sequence-current traces use only sequence components actually
            # supplied by the solver result (for example positive/negative/zero).
            sequence_groups = (
                ("Source", "source_contributions"),
                ("Branch", "branch_currents"),
                ("Equipment", "equipment_currents"),
            )
            for group_label, attribute in sequence_groups:
                records_by_id = getattr(value, attribute, {}) or {}
                sequence_names = sorted({
                    str(sequence)
                    for record in records_by_id.values()
                    for sequence in (getattr(record, "sequence_currents", {}) or {})
                })
                for sequence_name in sequence_names:
                    points = []
                    for index, record in enumerate(records_by_id.values(), start=1):
                        sequence_current = (getattr(record, "sequence_currents", {}) or {}).get(sequence_name)
                        if sequence_current is None:
                            continue
                        try:
                            magnitude = abs(complex(sequence_current))
                        except (TypeError, ValueError, OverflowError):
                            continue
                        if not math.isfinite(magnitude):
                            continue
                        points.append((float(index), magnitude))
                        finite_values.append(magnitude)
                    if not points:
                        continue
                    series = QLineSeries()
                    series.setName(f"{group_label} sequence {sequence_name}")
                    for x_value, y_value in points:
                        series.append(x_value, y_value)
                    chart.addSeries(series)
                    plotted_series.append(series)
                    max_index = max(max_index, len(records_by_id))

            if not plotted_series:
                self._result_details.clear()
                self._result_details.addItem(
                    "Short-Circuit plot unavailable: no finite source-contribution or branch-current magnitudes are published."
                )
                self._tabs.setCurrentIndex(0)
                return False

            x_axis = QValueAxis(chart)
            x_axis.setTitleText("Record order (see contribution table)")
            x_axis.setRange(0.5, float(max(1.5, max_index + 0.5)))
            y_axis = QValueAxis(chart)
            y_axis.setTitleText("Current magnitude (model units)")
            low = min(finite_values)
            high = max(finite_values)
            padding = max((high - low) * 0.05, abs(high) * 0.005, 1e-6)
            y_axis.setRange(max(0.0, low - padding), high + padding)
            chart.addAxis(x_axis, Qt.AlignmentFlag.AlignBottom)
            chart.addAxis(y_axis, Qt.AlignmentFlag.AlignLeft)
            for series in plotted_series:
                series.attachAxis(x_axis)
                series.attachAxis(y_axis)
            chart.setTitle("Short-Circuit — Available Current Contributions")
            chart.legend().setVisible(len(plotted_series) > 1)
            self._power_flow_chart.setChart(chart)
            self._power_flow_chart.setVisible(True)
            self._tabs.setCurrentIndex(0)
            return True

        if study_type == "contingency":
            value = getattr(result, "value", None)
            cases = tuple(getattr(value, "cases", ()) or ())
            points = tuple(
                (str(getattr(case, "case_id", index + 1)),
                 float(len(tuple(getattr(case, "violations", ()) or ()))))
                for index, case in enumerate(cases)
            )
            if not points:
                self._result_details.clear()
                self._result_details.addItem(
                    "Contingency plot unavailable: no evaluated outage cases are published."
                )
                self._tabs.setCurrentIndex(0)
                return False
            chart = QChart()
            series = QLineSeries()
            series.setName("Violations per outage case")
            for index, (_case_id, count) in enumerate(points, start=1):
                series.append(float(index), count)
            chart.addSeries(series)
            x_axis = QValueAxis(chart)
            x_axis.setTitleText("Contingency case order (see case detail table)")
            x_axis.setRange(1.0, float(max(2, len(points))))
            y_axis = QValueAxis(chart)
            y_axis.setTitleText("Violation count")
            y_axis.setLabelFormat("%.0f")
            y_axis.setRange(0.0, float(max(1, max(count for _case_id, count in points) + 1)))
            chart.addAxis(x_axis, Qt.AlignmentFlag.AlignBottom)
            chart.addAxis(y_axis, Qt.AlignmentFlag.AlignLeft)
            series.attachAxis(x_axis)
            series.attachAxis(y_axis)
            chart.setTitle("Contingency — Violations by Outage Case")
            chart.legend().hide()
            self._power_flow_chart.setChart(chart)
            self._power_flow_chart.setVisible(True)
            self._tabs.setCurrentIndex(0)
            return True

        if study_type == "protection":
            value = getattr(result, "value", None)
            decisions = tuple(getattr(value, "decisions", ()) or ())
            points = []
            for decision in decisions:
                operating_time = getattr(decision, "operating_time", None)
                if (
                    isinstance(operating_time, bool)
                    or not isinstance(operating_time, (int, float))
                    or not math.isfinite(float(operating_time))
                    or float(operating_time) < 0.0
                ):
                    continue
                identity = (
                    f"{getattr(decision, 'element_id', 'unknown')} / "
                    f"{getattr(decision, 'relay_id', 'unknown')}"
                )
                points.append((identity, float(operating_time)))
            if not points:
                self._result_details.clear()
                self._result_details.addItem(
                    "Protection plot unavailable: no finite relay operating-time evidence is published. "
                    "No trip or operating-time values have been inferred."
                )
                self._tabs.setCurrentIndex(0)
                return False
            chart = QChart()
            series = QLineSeries()
            series.setName("Relay operating time")
            for index, (_identity, operating_time) in enumerate(points, start=1):
                series.append(float(index), operating_time)
            chart.addSeries(series)
            x_axis = QValueAxis(chart)
            x_axis.setTitleText("Relay decision order (see Protection detail table)")
            x_axis.setRange(1.0, float(max(2, len(points))))
            y_axis = QValueAxis(chart)
            y_axis.setTitleText("Operating time (s)")
            low = min(value for _identity, value in points)
            high = max(value for _identity, value in points)
            padding = max((high - low) * 0.05, abs(high) * 0.005, 1e-6)
            y_axis.setRange(max(0.0, low - padding), high + padding)
            chart.addAxis(x_axis, Qt.AlignmentFlag.AlignBottom)
            chart.addAxis(y_axis, Qt.AlignmentFlag.AlignLeft)
            series.attachAxis(x_axis)
            series.attachAxis(y_axis)
            chart.setTitle("Protection — Evaluated Relay Operating Times (Non-operating Study)")
            chart.legend().hide()
            self._power_flow_chart.setChart(chart)
            self._power_flow_chart.setVisible(True)
            self._tabs.setCurrentIndex(0)
            return True

        if study_type != "power_flow":
            self._result_details.clear()
            self._result_details.addItem(
                f"Plot adapter is not available for {study_type or 'unknown'} results. "
                "No synthetic series has been generated."
            )
            self._tabs.setCurrentIndex(0)
            return False

        value = getattr(result, "value", None)
        buses = tuple(getattr(value, "buses", ()) or ())
        points = []
        for bus in buses:
            bus_id = getattr(bus, "bus_id", None)
            voltage = getattr(bus, "voltage_pu", None)
            if (
                bus_id is None
                or isinstance(voltage, bool)
                or not isinstance(voltage, (int, float))
                or not math.isfinite(float(voltage))
            ):
                continue
            points.append((str(bus_id), float(voltage)))
        if not points:
            self._result_details.clear()
            self._result_details.addItem(
                "Power Flow plot unavailable: this result contains no finite bus-voltage samples."
            )
            self._tabs.setCurrentIndex(0)
            return False

        chart = QChart()
        series = QLineSeries()
        series.setName("Bus voltage")
        for index, (_bus_id, voltage) in enumerate(points):
            series.append(float(index + 1), voltage)
        chart.addSeries(series)
        x_axis = QValueAxis(chart)
        x_axis.setTitleText("Bus order (see Power Flow table)")
        x_axis.setRange(1.0, float(max(2, len(points))))
        y_axis = QValueAxis(chart)
        y_axis.setTitleText("Voltage (p.u.)")
        low = min(value for _bus_id, value in points)
        high = max(value for _bus_id, value in points)
        padding = max((high - low) * 0.05, abs(high) * 0.005, 1e-6)
        y_axis.setRange(low - padding, high + padding)
        chart.addAxis(x_axis, Qt.AlignmentFlag.AlignBottom)
        chart.addAxis(y_axis, Qt.AlignmentFlag.AlignLeft)
        series.attachAxis(x_axis)
        series.attachAxis(y_axis)
        chart.setTitle("Power Flow — Bus Voltage Profile")
        chart.legend().hide()
        self._power_flow_chart.setChart(chart)
        self._power_flow_chart.setVisible(True)
        self._tabs.setCurrentIndex(0)
        return True

    def inspect_selected_result(self) -> bool:
        """Focus the selected Application-published live or archived result."""
        active_tab = self._tabs.currentIndex()
        if active_tab == 2:
            if len(self._selected_archive_ids()) == 1:
                return self.inspect_selected_archive()
            QMessageBox.information(
                self, "Inspect Archived Result",
                "Select exactly one archived execution to inspect it.",
            )
            return False
        if active_tab == 1:
            execution_refs = self.selected_study_execution_refs()
            if len(execution_refs) != 1:
                QMessageBox.information(
                    self, "Inspect Study Execution",
                    "Select exactly one live/archive execution in Transient Runs to inspect it.",
                )
                return False
            source, identity = execution_refs[0]
            if source == "live":
                selected = self.result_for_execution(source, identity)
                if selected is None:
                    return False
                for index in range(self._results_list.count()):
                    if self._results_list.item(index).data(Qt.ItemDataRole.UserRole) == selected.study_id:
                        self._tabs.setCurrentIndex(0)
                        self._results_list.setCurrentRow(index)
                        return self.inspect_selected_result()
                return False
            if source == "archive":
                try:
                    archive_id = UUID(str(identity))
                except (TypeError, ValueError):
                    return False
                for index in range(self._archive_list.count()):
                    item = self._archive_list.item(index)
                    if item.data(Qt.ItemDataRole.UserRole) == archive_id:
                        self._tabs.setCurrentIndex(2)
                        self._archive_list.clearSelection()
                        self._archive_list.setCurrentRow(index)
                        item.setSelected(True)
                        self._show_selected_archive()
                        return self.inspect_selected_archive()
                return False

        row = self._results_list.currentRow()
        if row < 0:
            row = next(
                (index for index in range(self._results_list.count())
                 if not self._results_list.item(index).isHidden()),
                -1,
            )
            if row >= 0:
                self._results_list.setCurrentRow(row)
        if row < 0:
            self._show_selected_result(-1)
            self._results_list.setFocus()
            return False
        self._show_selected_result(row)
        result = self.selected_result()
        study_type = str(getattr(result, "study_type", "")).strip().lower()
        if study_type in {"contingency", "protection"}:
            self._tabs.setCurrentIndex(3)
        elif study_type == "transient_stability":
            self._tabs.setCurrentIndex(0)
            self.plot_selected_result()
        else:
            self._tabs.setCurrentIndex(0)
        self._results_list.setFocus()
        return True

    def verify_archive_integrity(self) -> bool:
        """Run Application-owned read-only integrity verification for the active project archive."""
        project_scope = self._active_project_scope()
        if project_scope is None:
            self._archive_verification_report = None
            self._archive_verification_details.clear()
            self._archive_verification_details.addItem("No active project; archive verification was withheld.")
            return False
        self._archive_verification_details.clear()
        verify = getattr(self._application, "verify_archived_study_results", None)
        if not callable(verify):
            self._archive_verification_report = None
            self._archive_verification_details.addItem(
                "Archive integrity verification is unavailable from the Application."
            )
            return False
        try:
            report = verify()
        except Exception as exc:
            self._archive_verification_report = None
            self._archive_verification_details.addItem(
                f"Archive verification failed: {type(exc).__name__}: {exc}"
            )
            return False

        if self._active_project_scope() != project_scope:
            self._archive_verification_report = None
            self._archive_verification_details.clear()
            self._archive_verification_details.addItem("Project activation changed; archive verification was withheld.")
            return False
        if str(getattr(report, "project_id", "")) != project_scope[0]:
            self._archive_verification_report = None
            self._archive_verification_details.clear()
            self._archive_verification_details.addItem("Archive verification belongs to another project; report was withheld.")
            return False
        self._archive_verification_report = report
        scanned = int(getattr(report, "scanned_count", 0))
        valid_ids = tuple(getattr(report, "valid_record_ids", ()) or ())
        invalid_records = tuple(getattr(report, "invalid_records", ()) or ())
        status = str(getattr(report, "status", "unknown"))
        self._archive_verification_details.addItem(
            f"Archive state: {status.upper()}"
        )
        self._archive_verification_details.addItem(
            f"Project: {getattr(report, 'project_id', 'unknown')}"
        )
        self._archive_verification_details.addItem(f"Records scanned: {scanned}")
        self._archive_verification_details.addItem(f"Valid records: {len(valid_ids)}")
        self._archive_verification_details.addItem(f"Invalid records: {len(invalid_records)}")
        if status == "missing":
            self._archive_verification_details.addItem(
                "No archive directory exists for the active project."
            )
        elif status == "empty":
            self._archive_verification_details.addItem(
                "The archive directory exists but contains no execution records."
            )
        elif status == "partial":
            self._archive_verification_details.addItem(
                "Some archive records passed validation; others require inspection."
            )
        elif status == "verified":
            self._archive_verification_details.addItem(
                "Every scanned archive record passed checksum and schema validation."
            )
        for filename, diagnostic in invalid_records:
            self._archive_verification_details.addItem(
                f"INVALID — {filename}: {diagnostic}"
            )
        self._archive_verification_details.addItem(
            "Verification is read-only; no archive records were modified or repaired."
        )
        self._show_selected_archive()
        return status in {"empty", "verified"}

    def inspect_selected_archive(self) -> bool:
        """Open the detailed read-only projection for one selected archive record."""
        project_scope = self._active_project_scope()
        if project_scope is None:
            return False
        selected = self._selected_archive_ids()
        if len(selected) != 1:
            return False
        self._show_selected_archive()
        record = self._archive_records_by_id.get(selected[0])
        if record is None:
            return False
        study_type = str(getattr(record, "study_type", "")).strip().lower()
        if study_type == "transient_stability":
            reader = getattr(self._application, "read_archived_transient_study_result", None)
            try:
                model = reader(
                    record.record_id,
                    activation_generation=getattr(record, "activation_generation", None),
                ) if callable(reader) else None
            except Exception as exc:
                model = None
                self._archive_details.addItem(
                    f"Archived transient presentation unavailable: {type(exc).__name__}: {exc}"
                )
            if self._active_project_scope() != project_scope:
                self._transient_result_view.clear_result()
                self._archive_details.addItem("Project activation changed; archived transient presentation was withheld.")
                return False
            if (
                isinstance(model, TransientResultPresentationReadModel)
                and bool(getattr(model, "historical", False))
                and str(getattr(model, "study_id", None)) == str(record.study_id)
                and str(getattr(model, "record_id", None)) == str(record.record_id)
            ):
                self._transient_result_view.set_result(model)
                self._tabs.setCurrentIndex(1)
                return True
            self._archive_details.addItem(
                "Archived transient presentation is unavailable or does not match this archive record."
            )
            self._tabs.setCurrentIndex(2)
            return False
        self._tabs.setCurrentIndex(3)
        return True

    def open_archive_comparison(self) -> bool:
        """Open the archive comparison workflow; Application remains comparison authority."""
        self._tabs.setCurrentIndex(2)
        selected = self._selected_archive_ids()
        if len(selected) == 2:
            self._compare_selected_archives()
            return True
        self._archive_list.setFocus()
        self._archive_details.clear()
        self._archive_details.addItem(
            "Select exactly two archived Study executions to compare their Application-published results."
        )
        self._update_archive_compare_enabled()
        return False

    def focus_execution_catalog(self) -> None:
        """Focus the unified live/archive execution inventory for Reports navigation."""
        self._tabs.setCurrentIndex(self._catalog_tab_index)
        self._catalog_search.setFocus()

    def focus_result_filters(self) -> None:
        """Focus the existing presentation-only Study Case filter."""
        self._tabs.setCurrentIndex(0)
        self._result_case_filter.setFocus()

    def _on_archive_selection_changed(self) -> None:
        """Remember operator-cleared archive selection without treating refresh as input."""
        if self._refreshing_archive_selection:
            return
        self._archive_selection_explicitly_cleared = not bool(self._selected_archive_ids())

    def _selected_archive_ids(self) -> tuple[UUID, ...]:
        selected = []
        for index in range(self._archive_list.count()):
            item = self._archive_list.item(index)
            if item.isSelected():
                value = item.data(Qt.ItemDataRole.UserRole)
                if isinstance(value, UUID):
                    selected.append(value)
        return tuple(selected)

    def selected_archive_ids(self) -> tuple[UUID, ...]:
        """Return the selected archived execution identities in visible list order."""
        return self._selected_archive_ids()

    def _update_archive_compare_enabled(self) -> None:
        count = len(self._selected_archive_ids())
        self._export_archive_button.setEnabled(
            callable(self._export_handler) and count in {1, 2}
        )
        self._compare_archives.setEnabled(count == 2)
        self._inspect_archive_button.setEnabled(count == 1)
        self._compare_archives.setToolTip(
            "Compare exactly two archived Study executions."
            if count == 2 else "Select exactly two archived executions to compare."
        )
        self._show_selected_archive()

    def _show_selected_archive(self) -> None:
        self._archive_comparison.setRowCount(0)
        self._archive_comparison.setVisible(False)
        self._archive_details.clear()
        selected = self._selected_archive_ids()
        if len(selected) != 1:
            if callable(self._archive_selection_handler):
                self._archive_selection_handler(None)
            self._transient_result_view.clear_result()
            if self._tabs.currentIndex() == 2 and self._study_cases_panel is not None:
                self._study_cases_panel.set_result_details(
                    "Archived Study Results",
                    ("Select one archived execution to inspect its detailed result; select two to compare.",),
                )
            self._archive_details.addItem(
                "Select one archived execution to inspect its provenance; select two to compare."
            )
            return
        record = self._archive_records_by_id.get(selected[0])
        if record is None:
            if callable(self._archive_selection_handler):
                self._archive_selection_handler(None)
            self._transient_result_view.clear_result()
            if self._tabs.currentIndex() == 2 and self._study_cases_panel is not None:
                self._study_cases_panel.set_result_details(
                    "Archived Study Result",
                    ("The selected archive record is no longer available.",),
                )
            self._archive_details.addItem("The selected archived execution is no longer available.")
            return
        archive_projection_selected = False
        self._transient_result_view.clear_result()
        if callable(self._archive_selection_handler):
            archive_projection_selected = bool(
                self._archive_selection_handler(getattr(record, "record_id", selected[0]))
            )
        panel = self._study_cases_panel
        if panel is not None:
            study_type = str(getattr(record, "study_type", "")).strip().lower()
            if study_type == "contingency":
                self._transient_result_view.clear_result()
                panel.set_contingency_result(
                    getattr(record, "value", None), provenance=record, historical=True
                )
            elif study_type == "protection":
                self._transient_result_view.clear_result()
                panel.set_protection_study_result(record, historical=True)
            elif study_type == "transient_stability":
                model = (
                    getattr(panel, "transient_result_model", None)
                    if archive_projection_selected else None
                )
                if model is not None:
                    self._transient_result_view.set_result(model)
                else:
                    self._transient_result_view.clear_result()
                    lines = self._study_result_detail_lines(record)
                    panel.set_result_details(
                        "Archived Transient Stability Result",
                        ("The Application archived transient presentation read model is unavailable.", *lines),
                    )
            else:
                self._transient_result_view.clear_result()
                title = f"Archived {study_type.replace('_', ' ').title()} Result"
                panel.set_structured_result_details(
                    title, self._study_result_detail_lines(record)
                )
        for line in (
            f"Archive record: {getattr(record, 'record_id', 'unknown')}",
            f"Saved at (UTC): {getattr(record, 'saved_at', 'unknown')}",
            f"Study Case: {getattr(record, 'study_id', 'unknown')}",
            f"Project: {getattr(record, 'project_id', 'unknown')}",
            f"Study type/status: {getattr(record, 'study_type', 'unknown')} / {getattr(record, 'status', 'unknown')}",
            f"Activation generation: {getattr(record, 'activation_generation', 'unknown')}",
            f"Source revision: {getattr(record, 'source_revision', 'unknown')}",
            f"Archive integrity: {getattr(record, 'integrity_status', 'unverified').upper()}",
            f"Integrity detail: {getattr(record, 'integrity_message', '') or '—'}",
            f"Engineering evidence: {self._evidence_presentation(record)[0]}",
            f"Eligibility refusal reasons: {self._evidence_presentation(record)[1]}",
            f"SLD draft document: {getattr(record, 'draft_document_id', None) or 'not recorded'}",
            f"SLD draft snapshot: {getattr(record, 'draft_snapshot_id', None) or 'not recorded'}",
            f"SLD draft revision: {getattr(record, 'draft_revision', None) if getattr(record, 'draft_revision', None) is not None else 'not recorded'}",
            f"Message: {getattr(record, 'message', '') or '—'}",
        ):
            self._archive_details.addItem(line)
        report = self._archive_verification_report
        record_id = str(getattr(record, "record_id", selected[0]))
        if report is None:
            self._archive_details.addItem(
                "Checksum/archive contract: NOT VERIFIED — run Verify Archive Integrity after the latest refresh."
            )
        else:
            valid_ids = tuple(getattr(report, "valid_record_ids", ()) or ())
            invalid_records = tuple(getattr(report, "invalid_records", ()) or ())
            matching = tuple(
                (filename, diagnostic) for filename, diagnostic in invalid_records
                if record_id in str(filename) or record_id in str(diagnostic)
            )
            if any(str(value) == record_id for value in valid_ids):
                self._archive_details.addItem(
                    "Checksum/archive contract: VERIFIED — SHA-256 and canonical archive validation passed."
                )
            elif matching:
                self._archive_details.addItem("Checksum/archive contract: FAILED.")
                for filename, diagnostic in matching:
                    self._archive_details.addItem(
                        f"Validation diagnostic — {filename}: {diagnostic}"
                    )
            else:
                self._archive_details.addItem(
                    "Checksum/archive contract: NOT CONFIRMED for this record in the current verification scope."
                )

    def compare_selected_executions(self) -> bool:
        """Compare exactly two selected live/archive executions through Application."""
        if self._tabs.currentIndex() == 2:
            archive_ids = self._selected_archive_ids()
            execution_refs = tuple(("archive", str(identity)) for identity in archive_ids)
        elif self._tabs.currentIndex() == 0:
            execution_refs = self._selected_live_result_refs()
        elif self._tabs.currentIndex() == 1:
            execution_refs = self.selected_study_execution_refs()
        else:
            execution_refs = (
                self._selected_live_result_refs()
                or self.selected_study_execution_refs()
            )
            if not execution_refs:
                archive_ids = self._selected_archive_ids()
                execution_refs = tuple(("archive", str(identity)) for identity in archive_ids)
        if len(execution_refs) != 2:
            self._comparison_details.clear()
            self._comparison_details.addItem(
                "Select exactly two live/archive executions in Transient Runs or Execution Archive."
            )
            return False
        return self._compare_execution_refs(execution_refs)

    def _compare_selected_archives(self) -> None:
        selected = self._selected_archive_ids()
        if len(selected) != 2:
            return
        self._compare_execution_refs(
            (("archive", str(selected[0])), ("archive", str(selected[1])))
        )

    def _clear_comparison_projection(self) -> None:
        """Remove all prior comparison values before showing a new outcome."""
        self._comparison_details.clear()
        self._archive_comparison.setRowCount(0)
        self._archive_comparison.setVisible(False)
        self._transient_signal_comparison.setRowCount(0)
        self._transient_signal_comparison.setVisible(False)

    def _compare_execution_refs(
        self, execution_refs: tuple[tuple[str, str], tuple[str, str]]
    ) -> bool:
        project_scope = self._active_project_scope()
        if project_scope is None:
            self._clear_comparison_projection()
            self._comparison_details.addItem("No active project; execution comparison was withheld.")
            return False
        compare = getattr(self._application, "compare_study_execution_results", None)
        if not callable(compare):
            self._clear_comparison_projection()
            self._comparison_details.addItem(
                "Application live/archive Study comparison service is unavailable."
            )
            self._tabs.setCurrentIndex(4)
            return False
        try:
            result = compare(
                execution_refs[0][0], UUID(execution_refs[0][1]),
                execution_refs[1][0], UUID(execution_refs[1][1]),
            )
        except Exception as exc:
            self._clear_comparison_projection()
            self._comparison_details.addItem(
                f"The selected executions could not be compared: {exc}"
            )
            self._tabs.setCurrentIndex(4)
            return False

        if self._active_project_scope() != project_scope:
            self._clear_comparison_projection()
            self._comparison_details.addItem("Project activation changed; execution comparison was withheld.")
            return False
        self._clear_comparison_projection()
        archive_integrity_report = None
        archive_integrity_error = None
        compared_records = (
            getattr(result, "left", None), getattr(result, "right", None)
        )
        if any(getattr(record, "record_id", None) is not None for record in compared_records):
            verify_archive = getattr(self._application, "verify_archived_study_results", None)
            if callable(verify_archive):
                try:
                    archive_integrity_report = verify_archive()
                except Exception as exc:
                    archive_integrity_error = f"{type(exc).__name__}: {exc}"
            else:
                archive_integrity_error = "Application archive verification is unavailable."
        if self._active_project_scope() != project_scope:
            self._clear_comparison_projection()
            self._comparison_details.addItem("Project activation changed during archive verification; comparison was withheld.")
            return False
        for line in (
            f"Compatibility: {'COMPATIBLE' if getattr(result, 'compatible', False) else 'INCOMPATIBLE'}",
            str(getattr(result, "compatibility_message", "")),
            f"Same source revision: {getattr(result, 'same_source_revision', 'unknown')}",
            f"Same activation generation: {getattr(result, 'same_activation_generation', 'unknown')}",
            f"Numerical comparison: {getattr(result, 'numeric_comparison_status', 'unknown')}",
        ):
            self._comparison_details.addItem(line)
        for diagnostic in tuple(getattr(result, "transient_compatibility_diagnostics", ()) or ()):
            self._comparison_details.addItem(f"Transient compatibility: {diagnostic}")
        for label, record in (("LEFT", getattr(result, "left", None)), ("RIGHT", getattr(result, "right", None))):
            if record is None:
                continue
            source = "ARCHIVE" if getattr(record, "record_id", None) is not None else "LIVE"
            for line in (
                f"{label} — Source: {source}",
                f"{label} — Study Case: {getattr(record, 'study_id', 'unknown')}",
                f"{label} — Project: {getattr(record, 'project_id', 'unknown')}",
                f"{label} — Record / saved: {getattr(record, 'record_id', 'live')} / {getattr(record, 'saved_at', '—')}",
                f"{label} — Type / status: {getattr(record, 'study_type', 'unknown')} / {getattr(record, 'status', 'unknown')}",
                f"{label} — Activation / source revision: {getattr(record, 'activation_generation', 'unknown')} / {getattr(record, 'source_revision', 'unknown')}",
                f"{label} — Record integrity: {getattr(record, 'integrity_status', 'not_applicable').upper()}",
                f"{label} — Integrity detail: {getattr(record, 'integrity_message', '') or '—'}",
                f"{label} — Engineering evidence: {self._evidence_presentation(record)[0]}",
                f"{label} — Eligibility refusal reasons: {self._evidence_presentation(record)[1]}",
                f"{label} — SLD draft document/snapshot/revision: {getattr(record, 'draft_document_id', None) or 'not recorded'} / {getattr(record, 'draft_snapshot_id', None) or 'not recorded'} / {getattr(record, 'draft_revision', None) if getattr(record, 'draft_revision', None) is not None else 'not recorded'}",
            ):
                self._comparison_details.addItem(line)
            if getattr(record, "record_id", None) is not None:
                record_id = str(record.record_id)
                if archive_integrity_error:
                    integrity = f"UNAVAILABLE — {archive_integrity_error}"
                elif archive_integrity_report is None:
                    integrity = "NOT VERIFIED"
                else:
                    valid_ids = tuple(getattr(archive_integrity_report, "valid_record_ids", ()) or ())
                    invalid = tuple(getattr(archive_integrity_report, "invalid_records", ()) or ())
                    matching = tuple(
                        (name, message) for name, message in invalid
                        if record_id in str(name) or record_id in str(message)
                    )
                    if any(str(value) == record_id for value in valid_ids):
                        integrity = "VERIFIED"
                    elif matching:
                        integrity = "FAILED — " + "; ".join(str(message) for _, message in matching)
                    else:
                        integrity = "NOT CONFIRMED in current verification scope"
                self._comparison_details.addItem(f"{label} — Archive integrity: {integrity}")

        comparison_compatible = bool(getattr(result, "compatible", False))
        numeric_status = str(getattr(result, "numeric_comparison_status", "")).strip().upper()
        transient_comparison = numeric_status.startswith("TRANSIENT_")
        numeric_deltas = (
            tuple(getattr(result, "numeric_deltas", ()) or ())
            if comparison_compatible and numeric_status == "COMPARABLE" else ()
        )
        if not comparison_compatible and getattr(result, "numeric_deltas", ()):
            self._comparison_details.addItem(
                "Numerical deltas suppressed: the Application marked this comparison incompatible."
            )
        self._archive_comparison.setRowCount(len(numeric_deltas))
        for row_index, delta in enumerate(numeric_deltas):
            values = (
                getattr(delta, "path", "—"),
                getattr(delta, "left_value", "—"),
                getattr(delta, "right_value", "—"),
                getattr(delta, "delta", "—"),
                " / ".join(
                    str(value) for value in (
                        getattr(delta, "unit", None), getattr(delta, "base", None)
                    ) if value not in (None, "")
                ) or "—",
            )
            for column, value in enumerate(values):
                self._archive_comparison.setItem(row_index, column, QTableWidgetItem(str(value)))
        self._archive_comparison.setVisible(bool(numeric_deltas))
        self._archive_comparison.resizeColumnsToContents()

        signal_deltas = (
            tuple(getattr(result, "transient_signal_deltas", ()) or ())
            if comparison_compatible and numeric_status == "TRANSIENT_COMPARABLE" else ()
        )
        if not comparison_compatible and getattr(result, "transient_signal_deltas", ()):
            self._comparison_details.addItem(
                "Transient signal deltas suppressed: the Application marked this comparison incompatible."
            )
        self._transient_signal_comparison.setRowCount(len(signal_deltas))
        for row_index, signal in enumerate(signal_deltas):
            def preview(values: Any) -> str:
                source = tuple(values or ())
                shown = ", ".join(str(value) for value in source[:20])
                return shown + (f" … ({len(source)} total)" if len(source) > 20 else "")
            values = (
                getattr(signal, "signal_id", "—"),
                getattr(signal, "unit", "—"),
                len(getattr(signal, "deltas", ()) or ()),
                preview(getattr(signal, "left_values", ())),
                preview(getattr(signal, "right_values", ())),
                preview(getattr(signal, "deltas", ())),
            )
            for column, value in enumerate(values):
                self._transient_signal_comparison.setItem(
                    row_index, column, QTableWidgetItem(str(value))
                )
        self._transient_signal_comparison.resizeColumnsToContents()
        self._transient_signal_comparison.setVisible(bool(signal_deltas))

        transient_events = (
            tuple(getattr(result, "transient_event_matches", ()) or ())
            if comparison_compatible and numeric_status == "TRANSIENT_COMPARABLE" else ()
        )
        for event in transient_events:
            self._comparison_details.addItem(
                "Matched event: "
                f"{getattr(event, 'left_event_id', '—')} ↔ {getattr(event, 'right_event_id', '—')}; "
                f"time={getattr(event, 'event_time_s', '—')} s; "
                f"dispatch delta={getattr(event, 'dispatch_delta_s', '—')} s; "
                f"{getattr(event, 'transition_type', '—')} "
                f"{getattr(event, 'target_kind', '—')}:{getattr(event, 'target_id', '—')}"
            )
        transient_boundaries = (
            tuple(getattr(result, "transient_discontinuity_deltas", ()) or ())
            if comparison_compatible and numeric_status == "TRANSIENT_COMPARABLE" else ()
        )
        for boundary in transient_boundaries:
            for signal in tuple(getattr(boundary, "signals", ()) or ()):
                self._comparison_details.addItem(
                    f"Event boundary {getattr(boundary, 'time_s', '—')} s — "
                    f"{getattr(signal, 'signal_id', '—')}: "
                    f"pre Δ={getattr(signal, 'pre_delta', '—')} {getattr(signal, 'unit', '')}; "
                    f"post Δ={getattr(signal, 'post_delta', '—')} {getattr(signal, 'unit', '')}"
                )
        self._tabs.setCurrentIndex(4)
        return True

    def export_execution_refs_for_active_view(self) -> tuple[tuple[str, str], ...]:
        """Return export identities from the active Reports page only.

        Study Results, Transient Runs, Execution Archive and Execution
        Catalog keep independent selections. Never let a stale selection on
        an inactive page override the execution the operator is exporting.
        """
        active_page = self._tabs.currentIndex()
        if active_page == 0:
            # The Study Results page owns live execution selection. Returning
            # an empty tuple here made the shared export identity API silently
            # ignore live results whenever the operator exported from this page.
            return self._selected_live_result_refs()
        if active_page == 1:
            return self.selected_study_execution_refs()
        if active_page == 2:
            return tuple(("archive", str(identity)) for identity in self._selected_archive_ids())
        if active_page == self._catalog_tab_index:
            reference = self._selected_catalog_execution_ref()
            return (reference,) if reference is not None else ()
        return ()

    def selected_study_execution_refs(self) -> tuple[tuple[str, str], ...]:
        """Return selected live/archive execution identities in visible row order."""
        selected = []
        for index in range(self._transient_runs_list.count()):
            item = self._transient_runs_list.item(index)
            if item.isSelected():
                value = item.data(Qt.ItemDataRole.UserRole)
                if (
                    isinstance(value, tuple) and len(value) == 2
                    and value[0] in {"live", "archive"}
                    and isinstance(value[1], str) and value[1].strip()
                ):
                    selected.append((value[0], value[1]))
        return tuple(selected)


class EngineeringWorkspaceTabs(QWidget):
    """Canonical presentation host for shared project-state workspace views."""

    def __init__(
        self,
        *,
        application: Any,
        surfaces: dict[str, QWidget],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        if not surfaces:
            raise ValueError("At least one engineering surface is required.")
        self._application = application
        self._surfaces = dict(surfaces)
        self._tabs = QTabWidget(self)
        self._tabs.setObjectName("EngineeringWorkspaceTabs")
        self._topology = TopologyWorkspaceView(application, self)
        self._map = MapWorkspaceView(self)
        self._reports = ReportsWorkspaceView(application, self)
        self._surfaces.update({
            "topology": self._topology,
            "map": self._map,
            "reports": self._reports,
        })
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._tabs)
        self._tab_by_id: dict[str, int] = {}
        for surface_id, widget in self._surfaces.items():
            self._tab_by_id[surface_id] = self._tabs.addTab(widget, self._title_for(surface_id))

    def set_engineering_report_handlers(
        self,
        export_handler: Any | None,
        package_handler: Any | None,
        sld_builder: Any | None = None,
        study_builder: Any | None = None,
    ) -> None:
        """Bind immutable report generation and export through the Application host."""
        self._reports.set_engineering_report_handlers(
            export_handler, package_handler, sld_builder, study_builder
        )

    def focus_engineering_report_catalog(self) -> None:
        self._reports.focus_engineering_report_catalog()

    def set_study_export_handler(self, handler: Any | None) -> None:
        """Bind the Application-owned export workflow to the Reports surface.

        The callback receives the active Reports page's immutable execution
        identity tuple; serialization and destination selection remain outside
        the presentation layer.
        """
        self._reports.set_export_handler(handler)

    @staticmethod
    def _title_for(surface_id: str) -> str:
        return {
            "sld": "SLD",
            "topology": "Topology",
            "map": "Map",
            "reports": "Reports",
            "control": "Control",
            "protection": "Protection",
        }.get(surface_id, surface_id.replace("_", " ").title())

    @property
    def surface_ids(self) -> tuple[str, ...]:
        return tuple(self._surfaces)

    def activate(self, surface_id: str) -> None:
        if surface_id not in self._tab_by_id:
            raise KeyError(f"Unknown workspace surface: {surface_id!r}")
        self._tabs.setCurrentIndex(self._tab_by_id[surface_id])
        if surface_id == "topology":
            self._topology.refresh()
        elif surface_id == "reports":
            self._reports.refresh()
        elif surface_id == "map":
            self._map.refresh()

    def set_sld_document(self, document: Any | None) -> None:
        """Present the active SLD document on the canonical SLD editor surface."""
        sld_surface = self._surfaces.get("sld")
        if sld_surface is None:
            raise RuntimeError("The canonical SLD surface is not registered.")
        if document is None:
            clear = getattr(sld_surface, "clear_document", None)
            if not callable(clear):
                raise RuntimeError("The canonical SLD surface cannot clear its document.")
            clear()
        else:
            present = getattr(sld_surface, "present_document", None)
            if not callable(present):
                raise RuntimeError("The canonical SLD surface cannot present an SLD document.")
            present(document)
        # Map remains a secondary persisted-geometry projection only.
        self._map.set_document(document)


__all__ = [
    "EngineeringWorkspaceTabs",
    "MapWorkspaceView",
    "ReportsWorkspaceView",
    "TopologyWorkspaceView",
]
