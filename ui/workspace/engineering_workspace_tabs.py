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

from typing import Any
from uuid import UUID

from ui.core.qt import (
    QLabel,
    QComboBox,
    QHBoxLayout,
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
        self._application = application
        self._table = QTableWidget(self)
        self._table.setColumnCount(4)
        self._table.setHorizontalHeaderLabels(("ID", "Type", "Connections", "Status"))
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        layout = QVBoxLayout(self)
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
        layout = QVBoxLayout(self)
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
        from ui.projection.study_projection import study_result_detail_lines

        self._application = application
        self._study_result_detail_lines = study_result_detail_lines
        self._results_by_id: dict[Any, Any] = {}

        self._results_list = QListWidget(self)
        self._result_case_filter = QComboBox(self)
        self._result_type_filter = QComboBox(self)
        self._result_freshness_filter = QComboBox(self)
        self._result_case_filter.addItem("All Study Cases", None)
        self._result_type_filter.addItem("All Study Types", None)
        self._result_freshness_filter.addItem("All Result States", None)
        self._result_freshness_filter.addItem("Current", "current")
        self._result_freshness_filter.addItem("Stale", "stale")
        self._result_case_filter.currentIndexChanged.connect(self._apply_result_filters)
        self._result_type_filter.currentIndexChanged.connect(self._apply_result_filters)
        self._result_freshness_filter.currentIndexChanged.connect(self._apply_result_filters)
        self._results_list.currentRowChanged.connect(self._show_selected_result)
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
        result_detail_panel = QWidget(self)
        result_detail_layout = QVBoxLayout(result_detail_panel)
        result_detail_layout.addWidget(QLabel("Execution Summary and Provenance", result_detail_panel))
        result_detail_layout.addWidget(self._result_details)
        result_detail_layout.addWidget(QLabel("Power Flow Bus Voltages", result_detail_panel))
        result_detail_layout.addWidget(self._bus_results)
        result_detail_layout.addWidget(QLabel("Short-Circuit Contributions", result_detail_panel))
        result_detail_layout.addWidget(self._short_circuit_contributions)
        results_splitter = QSplitter(Qt.Orientation.Horizontal, self)
        results_splitter.addWidget(self._results_list)
        results_splitter.addWidget(result_detail_panel)
        results_splitter.setStretchFactor(0, 1)
        results_splitter.setStretchFactor(1, 3)
        results_page = QWidget(self)
        results_layout = QVBoxLayout(results_page)
        results_layout.addWidget(QLabel(
            "Published Study Results — select an execution to inspect its numerical summary and provenance.",
            results_page,
        ))
        result_filter_row = QHBoxLayout()
        result_filter_row.addWidget(QLabel("Study Case", results_page))
        result_filter_row.addWidget(self._result_case_filter)
        result_filter_row.addWidget(QLabel("Study Type", results_page))
        result_filter_row.addWidget(self._result_type_filter)
        result_filter_row.addWidget(QLabel("Result State", results_page))
        result_filter_row.addWidget(self._result_freshness_filter)
        results_layout.addLayout(result_filter_row)
        results_layout.addWidget(results_splitter)

        self._transient_runs_list = QListWidget(self)
        self._transient_runs_list.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        transient_page = QWidget(self)
        transient_layout = QVBoxLayout(transient_page)
        transient_layout.addWidget(QLabel(
            "Transient executions — select any two live/archive runs to export a comparison.",
            transient_page,
        ))
        transient_layout.addWidget(self._transient_runs_list)

        self._archive_records_by_id: dict[UUID, Any] = {}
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
        self._archive_list.itemSelectionChanged.connect(self._update_archive_compare_enabled)
        archive_detail_panel = QWidget(self)
        archive_detail_layout = QVBoxLayout(archive_detail_panel)
        archive_detail_layout.addWidget(QLabel("Archived Execution Provenance", archive_detail_panel))
        archive_detail_layout.addWidget(self._archive_details)
        archive_detail_layout.addWidget(self._archive_comparison)
        archive_splitter = QSplitter(Qt.Orientation.Horizontal, self)
        archive_splitter.addWidget(self._archive_list)
        archive_splitter.addWidget(archive_detail_panel)
        archive_splitter.setStretchFactor(0, 1)
        archive_splitter.setStretchFactor(1, 2)
        archive_page = QWidget(self)
        archive_layout = QVBoxLayout(archive_page)
        archive_layout.addWidget(QLabel(
            "Historical Study executions — select one to inspect provenance, or exactly two to compare.",
            archive_page,
        ))
        archive_filter_row = QHBoxLayout()
        archive_filter_row.addWidget(QLabel("Study Case", archive_page))
        archive_filter_row.addWidget(self._archive_case_filter)
        archive_filter_row.addWidget(QLabel("Study Type", archive_page))
        archive_filter_row.addWidget(self._archive_type_filter)
        archive_layout.addLayout(archive_filter_row)
        archive_layout.addWidget(archive_splitter)
        archive_layout.addWidget(self._compare_archives)

        self._tabs = QTabWidget(self)
        self._tabs.addTab(results_page, "Study Results")
        self._tabs.addTab(transient_page, "Transient Runs")
        self._tabs.addTab(archive_page, "Execution Archive")
        layout = QVBoxLayout(self)
        layout.addWidget(self._tabs)
        self.refresh()

    def refresh(self) -> None:
        selected_id = None
        current = self._results_list.currentItem()
        if current is not None:
            selected_id = current.data(Qt.ItemDataRole.UserRole)

        results = tuple(self._application.read_study_results())
        self._results_by_id = {
            result.study_id: result
            for result in results
            if getattr(result, "study_id", None) is not None
        }
        self._set_filter_options(
            self._result_case_filter, "All Study Cases",
            tuple((str(getattr(result, "study_id", "unknown")), getattr(result, "study_id", None)) for result in results),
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
                source_scope = (
                    f"Draft SLD r{result.draft_revision}"
                    if getattr(result, "draft_snapshot_id", None) is not None
                    else "Committed project"
                )
                self._results_list.addItem(
                    f"{study_type}  |  {str(result.status).upper()}  |  "
                    f"{freshness}  |  {source_scope}"
                )
                self._results_list.item(self._results_list.count() - 1).setData(
                    Qt.ItemDataRole.UserRole, result.study_id
                )
            restored = next(
                (
                    index for index in range(self._results_list.count())
                    if self._results_list.item(index).data(Qt.ItemDataRole.UserRole) == selected_id
                ),
                0 if self._results_list.count() else -1,
            )
            self._results_list.setCurrentRow(restored)
        finally:
            self._results_list.blockSignals(blocked)
        self._apply_result_filters()

        self._transient_runs_list.clear()
        live = tuple(
            result for result in results
            if str(result.study_type).strip().lower() == "transient_stability"
        )
        for result in live:
            self._transient_runs_list.addItem(
                f"LIVE — generation {result.activation_generation} — "
                f"{result.status} — {result.study_id}"
            )
            item = self._transient_runs_list.item(self._transient_runs_list.count() - 1)
            item.setData(Qt.ItemDataRole.UserRole, ("live", str(result.study_id)))
        archived = tuple(
            self._application.read_archived_study_results(study_type="transient_stability")
        )
        for record in archived:
            self._transient_runs_list.addItem(
                f"ARCHIVE — {record.saved_at} — {record.status} — {record.record_id}"
            )
            item = self._transient_runs_list.item(self._transient_runs_list.count() - 1)
            item.setData(Qt.ItemDataRole.UserRole, ("archive", str(record.record_id)))

        previous_archive_id = None
        current_archive = self._archive_list.currentItem()
        if current_archive is not None:
            previous_archive_id = current_archive.data(Qt.ItemDataRole.UserRole)
        self._archive_records_by_id = {}
        try:
            archive_records = tuple(self._application.read_archived_study_results())
        except Exception:
            archive_records = ()
        self._set_filter_options(
            self._archive_case_filter, "All Study Cases",
            tuple((str(getattr(record, "study_id", "unknown")), getattr(record, "study_id", None)) for record in archive_records),
        )
        self._set_filter_options(
            self._archive_type_filter, "All Study Types",
            tuple((str(record.study_type).replace("_", " ").title(), str(record.study_type).strip().lower()) for record in archive_records),
        )
        self._archive_list.clear()
        for record in archive_records:
            try:
                record_id = UUID(str(record.record_id))
            except (AttributeError, TypeError, ValueError):
                continue
            self._archive_records_by_id[record_id] = record
            self._archive_list.addItem(
                f"{str(record.study_type).replace('_', ' ').title()} | "
                f"{str(record.status).upper()} | {record.saved_at} | {record.record_id}"
            )
            archive_item = self._archive_list.item(self._archive_list.count() - 1)
            archive_item.setData(Qt.ItemDataRole.UserRole, record_id)
            archive_item.setToolTip(
                f"Record: {record.record_id}\\nStudy Case: {getattr(record, 'study_id', 'unknown')}\\n"
                f"Project: {getattr(record, 'project_id', 'unknown')}\\n"
                f"Source revision: {getattr(record, 'source_revision', 'unknown')}"
            )
        restored_archive = next(
            (index for index in range(self._archive_list.count())
             if self._archive_list.item(index).data(Qt.ItemDataRole.UserRole) == previous_archive_id),
            0 if self._archive_list.count() else -1,
        )
        self._archive_list.setCurrentRow(restored_archive)
        self._apply_archive_filters()
        self._show_selected_archive()
        self._update_archive_compare_enabled()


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
            item.setHidden(not visible)
        row = self._results_list.currentRow()
        if row >= 0 and self._results_list.item(row).isHidden():
            self._results_list.setCurrentRow(-1)
        elif row < 0:
            self._show_selected_result(-1)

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
        self._short_circuit_contributions.setRowCount(0)
        if row < 0 or row >= self._results_list.count():
            self._result_details.addItem("No published Study Result is available.")
            return
        item = self._results_list.item(row)
        study_id = item.data(Qt.ItemDataRole.UserRole)
        result = self._results_by_id.get(study_id)
        if result is None:
            self._result_details.addItem("The selected Study Result is no longer available.")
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


    def _selected_archive_ids(self) -> tuple[UUID, ...]:
        selected = []
        for index in range(self._archive_list.count()):
            item = self._archive_list.item(index)
            if item.isSelected():
                value = item.data(Qt.ItemDataRole.UserRole)
                if isinstance(value, UUID):
                    selected.append(value)
        return tuple(selected)

    def _update_archive_compare_enabled(self) -> None:
        count = len(self._selected_archive_ids())
        self._compare_archives.setEnabled(count == 2)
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
            self._archive_details.addItem(
                "Select one archived execution to inspect its provenance; select two to compare."
            )
            return
        record = self._archive_records_by_id.get(selected[0])
        if record is None:
            self._archive_details.addItem("The selected archived execution is no longer available.")
            return
        for line in (
            f"Archive record: {getattr(record, 'record_id', 'unknown')}",
            f"Saved at (UTC): {getattr(record, 'saved_at', 'unknown')}",
            f"Study Case: {getattr(record, 'study_id', 'unknown')}",
            f"Project: {getattr(record, 'project_id', 'unknown')}",
            f"Study type/status: {getattr(record, 'study_type', 'unknown')} / {getattr(record, 'status', 'unknown')}",
            f"Activation generation: {getattr(record, 'activation_generation', 'unknown')}",
            f"Source revision: {getattr(record, 'source_revision', 'unknown')}",
            f"Message: {getattr(record, 'message', '') or '—'}",
        ):
            self._archive_details.addItem(line)

    def _compare_selected_archives(self) -> None:
        selected = self._selected_archive_ids()
        if len(selected) != 2:
            return
        compare = getattr(self._application, "compare_archived_study_results", None)
        if not callable(compare):
            self._archive_details.clear()
            self._archive_details.addItem("Application archive comparison service is unavailable.")
            return
        try:
            result = compare(selected[0], selected[1])
        except Exception:
            self._archive_details.clear()
            self._archive_details.addItem("The selected archived executions could not be compared.")
            return
        self._archive_details.clear()
        for line in (
            f"Compatibility: {'COMPATIBLE' if getattr(result, 'compatible', False) else 'INCOMPATIBLE'}",
            str(getattr(result, "compatibility_message", "")),
            f"Same source revision: {getattr(result, 'same_source_revision', 'unknown')}",
            f"Same activation generation: {getattr(result, 'same_activation_generation', 'unknown')}",
            f"Numerical comparison: {getattr(result, 'numeric_comparison_status', 'unknown')}",
        ):
            self._archive_details.addItem(line)
        for label, record in (("LEFT", getattr(result, "left", None)), ("RIGHT", getattr(result, "right", None))):
            if record is None:
                continue
            for line in (
                f"{label} — Study Case: {getattr(record, 'study_id', 'unknown')}",
                f"{label} — Project: {getattr(record, 'project_id', 'unknown')}",
                f"{label} — Record / saved: {getattr(record, 'record_id', 'unknown')} / {getattr(record, 'saved_at', 'unknown')}",
                f"{label} — Type / status: {getattr(record, 'study_type', 'unknown')} / {getattr(record, 'status', 'unknown')}",
                f"{label} — Activation / source revision: {getattr(record, 'activation_generation', 'unknown')} / {getattr(record, 'source_revision', 'unknown')}",
            ):
                self._archive_details.addItem(line)
        deltas = tuple(getattr(result, "numeric_deltas", ()) or ())
        self._archive_comparison.setRowCount(len(deltas))
        for row_index, delta in enumerate(deltas):
            values = (
                getattr(delta, "path", "—"),
                getattr(delta, "left_value", "—"),
                getattr(delta, "right_value", "—"),
                getattr(delta, "delta", "—"),
                " / ".join(str(value) for value in (getattr(delta, "unit", None), getattr(delta, "base", None)) if value not in (None, "")) or "—",
            )
            for column, value in enumerate(values):
                self._archive_comparison.setItem(row_index, column, QTableWidgetItem(str(value)))
        self._archive_comparison.setVisible(bool(deltas))
        self._archive_comparison.resizeColumnsToContents()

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
