"""Protection engineering capability and curve presentation panels.

These widgets are read-only projections of canonical Core catalog and TCC
read models. They do not create relay elements, alter settings, grade studies,
or issue equipment commands.
"""
from __future__ import annotations

from math import isfinite
from typing import Any

from core.protection import (
    ProtectionFunctionStatus,
    get_protection_function,
    list_protection_functions,
)
from ui.styling.presentation_style import resolve_style_tokens


def _accessible(
    widget: Any,
    name: str,
    description: str,
    *,
    focusable: bool = True,
) -> None:
    """Apply a consistent accessible name, description and focus policy."""
    widget.setAccessibleName(name)
    widget.setAccessibleDescription(description)
    widget.setFocusPolicy(
        Qt.FocusPolicy.StrongFocus if focusable else Qt.FocusPolicy.NoFocus
    )

from ui.core.qt import (
    QChart,
    QChartView,
    QCheckBox,
    QGroupBox,
    QLabel,
    QLineSeries,
    QLogValueAxis,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    Qt,
    QValueAxis,
    QVBoxLayout,
    QWidget,
)


def _active_project_scope(application: Any) -> tuple[str, int] | None:
    """Capture the active project identity for Protection read-model panels."""
    try:
        lifecycle = application.project_lifecycle
        context = lifecycle.context
        if not lifecycle.has_project or lifecycle.state != "ACTIVE" or context is None:
            return None
        generation = int(lifecycle.activation_generation)
        if generation <= 0:
            return None
        return str(context.project_id), generation
    except (AttributeError, RuntimeError, TypeError, ValueError):
        return None


class ProtectionFunctionCatalogPanel(QGroupBox):
    """Display every canonical ANSI function and its actual implementation status."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("ANSI Protection Function Catalogue", parent)
        tokens = resolve_style_tokens()
        self._table = QTableWidget(0, 5, self)
        self._table.setHorizontalHeaderLabels(
            ("ANSI", "Function", "Implementation", "Input contract", "Creation policy")
        )
        self._table.setWordWrap(True)
        self._table.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        _accessible(self._table, "ANSI protection function catalogue", "Read-only catalogue of ANSI function codes, implementation status, input contracts and creation policy.")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(
            tokens.space_md_px, tokens.space_md_px,
            tokens.space_md_px, tokens.space_md_px,
        )
        layout.setSpacing(tokens.space_sm_px)
        layout.addWidget(self._table)
        self.refresh()

    def refresh(self) -> None:
        codes = list_protection_functions()
        self._table.setRowCount(len(codes))
        for row, code in enumerate(codes):
            specification = get_protection_function(code)
            implementation = (
                specification.implementation.__name__
                if specification.implementation is not None
                else "—"
            )
            contract = specification.input_contract
            if contract is None:
                input_text = "No declared input contract"
            elif not contract.supported:
                input_text = f"FAIL-CLOSED: {contract.unsupported_reason}"
            else:
                input_text = ", ".join(contract.inputs) or "No inputs declared"
            if specification.status is ProtectionFunctionStatus.IMPLEMENTED:
                policy = "Available to factory"
            elif specification.status is ProtectionFunctionStatus.PARTIAL:
                policy = "Blocked until closure"
            else:
                policy = "Unavailable"
            values = (
                specification.code,
                specification.name,
                f"{specification.status.value} · {implementation}",
                input_text,
                policy,
            )
            for column, value in enumerate(values):
                self._table.setItem(row, column, QTableWidgetItem(str(value)))
        self._table.resizeColumnsToContents()


class ProtectionTCCPanel(QGroupBox):
    """Render an immutable IEC/IEEE TCC read model for the selected 51/51N relay."""

    def __init__(
        self,
        *,
        application: Any,
        selection_manager: Any,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__("Time-Current Characteristic (TCC)", parent)
        tokens = resolve_style_tokens()
        self._application = application
        self._selection_manager = selection_manager
        self._disposed = False
        self._summary = QLabel("Select an ANSI 51 or 51N relay with complete settings.", self)
        self._summary.setWordWrap(True)
        _accessible(self._summary, "Protection TCC status", "Explains the selected relay and the availability or limitations of its time-current characteristic data.", focusable=False)
        self._chart = QChart()
        self._chart.setTitle("IEC 60255 / IEEE C37.112 inverse-time characteristics")
        self._chart.legend().setVisible(True)
        self._chart_x_axis = QLogValueAxis()
        self._chart_y_axis = QLogValueAxis()
        self._chart_x_axis.setBase(10.0)
        self._chart_y_axis.setBase(10.0)
        self._chart_x_axis.setTitleText("Current (A) — logarithmic")
        self._chart_y_axis.setTitleText("Operating time (s) — logarithmic")
        self._chart_x_axis.setLabelFormat("%.3g")
        self._chart_y_axis.setLabelFormat("%.3g")
        self._chart_x_axis.setMinorTickCount(8)
        self._chart_y_axis.setMinorTickCount(8)
        self._chart.addAxis(self._chart_x_axis, Qt.AlignmentFlag.AlignBottom)
        self._chart.addAxis(self._chart_y_axis, Qt.AlignmentFlag.AlignLeft)
        self._chart_view = QChartView(self._chart, self)
        self._chart_view.setMinimumHeight(tokens.protection_tcc_chart_min_height_px)
        self._chart_view.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        _accessible(self._chart_view, "Protection time-current characteristic plot", "Read-only logarithmic plot of current in amperes against operating time in seconds for the selected relay elements.")
        self._table = QTableWidget(0, 5, self)
        self._table.setHorizontalHeaderLabels(("Function element", "Curve", "Current multiple", "Current (A)", "Operating time (s)"))
        self._table.setWordWrap(True)
        self._table.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        _accessible(self._table, "Protection TCC sample table", "Read-only IEC or IEEE curve samples by function element, current multiple, current and operating time.")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(
            tokens.space_md_px, tokens.space_md_px,
            tokens.space_md_px, tokens.space_md_px,
        )
        layout.setSpacing(tokens.space_sm_px)
        layout.addWidget(self._summary)
        self._phase_checkbox = QCheckBox("Phase overcurrent (51)", self)
        self._phase_checkbox.setChecked(True)
        self._phase_checkbox.setAccessibleName("Show phase overcurrent TCC curves")
        self._phase_checkbox.setAccessibleDescription("Include or exclude ANSI 51 phase inverse-time characteristics from the TCC plot and sample table.")
        self._ground_checkbox = QCheckBox("Ground overcurrent (51N)", self)
        self._ground_checkbox.setChecked(True)
        self._ground_checkbox.setAccessibleName("Show ground overcurrent TCC curves")
        self._ground_checkbox.setAccessibleDescription("Include or exclude ANSI 51N ground inverse-time characteristics from the TCC plot and sample table.")
        self._grid_checkbox = QCheckBox("Logarithmic grid", self)
        self._grid_checkbox.setChecked(True)
        self._grid_checkbox.setAccessibleName("Show TCC logarithmic grid")
        self._grid_checkbox.setAccessibleDescription("Show or hide major and minor logarithmic grid lines on both TCC axes.")
        layout.addWidget(self._phase_checkbox)
        layout.addWidget(self._ground_checkbox)
        layout.addWidget(self._grid_checkbox)
        self._phase_checkbox.toggled.connect(self.refresh)
        self._ground_checkbox.toggled.connect(self.refresh)
        self._grid_checkbox.toggled.connect(self._set_grid_visible)
        self._analysis_splitter = QSplitter(Qt.Orientation.Vertical, self)
        self._analysis_splitter.setObjectName("ProtectionTCCAnalysisSplitter")
        self._analysis_splitter.setChildrenCollapsible(False)
        self._chart_view.setObjectName("ProtectionTCCCurveView")
        self._table.setObjectName("ProtectionTCCSampleTable")
        self._table.setMinimumHeight(120)
        self._analysis_splitter.addWidget(self._chart_view)
        self._analysis_splitter.addWidget(self._table)
        self._analysis_splitter.setStretchFactor(0, 2)
        self._analysis_splitter.setStretchFactor(1, 1)
        layout.addWidget(self._analysis_splitter, 1)
        self._selection_changed_callback = self._on_selection_changed
        selection_manager.selection_changed.connect(self._selection_changed_callback)
        self.refresh()

    def _on_selection_changed(self, _ids: Any) -> None:
        self.refresh()

    def _set_grid_visible(self, visible: bool) -> None:
        if self._disposed:
            return
        self._chart_x_axis.setGridLineVisible(bool(visible))
        self._chart_y_axis.setGridLineVisible(bool(visible))
        self._chart_x_axis.setMinorGridLineVisible(bool(visible))
        self._chart_y_axis.setMinorGridLineVisible(bool(visible))

    def dispose(self) -> None:
        if self._disposed:
            return
        self._disposed = True
        manager = self._selection_manager
        signal = getattr(manager, "selection_changed", None) if manager is not None else None
        disconnect = getattr(signal, "disconnect", None)
        if callable(disconnect):
            try:
                disconnect(self._selection_changed_callback)
            except (RuntimeError, TypeError):
                pass
        self._selection_manager = None
        self._application = None

    def refresh(self) -> None:
        if self._disposed:
            return
        self._table.setRowCount(0)
        self._chart.removeAllSeries()
        project_scope = _active_project_scope(self._application)
        if project_scope is None:
            self._summary.setText("No active project; Protection TCC results are unavailable.")
            return
        selected = tuple(self._selection_manager.selected_ids)
        if not selected:
            if _active_project_scope(self._application) == project_scope:
                self._summary.setText("Select one or more relays to compare their configured inverse-time function TCCs.")
            return
        selected_relay_ids = tuple(dict.fromkeys(
            str(item).split(":", 1)[0].strip()
            for item in selected
            if str(item).split(":", 1)[0].strip()
        ))
        try:
            protection = self._application.read_protection()
            relay_by_id = {
                str(item.object_id): item for item in protection.relays
            }
            selected_relays = tuple(
                relay_by_id[relay_id]
                for relay_id in selected_relay_ids
                if relay_id in relay_by_id
            )
            curve_read_models = tuple(
                (relay_id, curve_model)
                for relay_id in selected_relay_ids
                if relay_id in relay_by_id
                for curve_model in self._application.read_protection_tcc_curves(
                    relay_id=relay_id
                )
            )
        except RuntimeError:
            if _active_project_scope(self._application) == project_scope:
                self._summary.setText("Protection read boundary unavailable.")
            return
        if _active_project_scope(self._application) != project_scope:
            return
        if not selected_relays:
            self._summary.setText("The selected presentation objects do not resolve to Protection relays.")
            return
        if not curve_read_models:
            self._summary.setText(
                "Selected relays have no configured protection-function elements."
            )
            return

        rows: list[tuple[str, str, str, str, str]] = []
        chart_points: dict[str, list[tuple[float, float]]] = {}
        curve_labels: dict[str, str] = {}
        notices: list[str] = []
        for relay_id, curve_read_model in curve_read_models:
            code = str(curve_read_model.function_code).strip().upper()
            if code == "51" and not self._phase_checkbox.isChecked():
                continue
            if code == "51N" and not self._ground_checkbox.isChecked():
                continue
            if curve_read_model.curve is None:
                if curve_read_model.diagnostic:
                    notices.append(
                        f"{curve_read_model.element_id}: {curve_read_model.diagnostic}"
                    )
                continue
            model = curve_read_model.curve
            curve_label = f"{model.curve_standard} {model.curve}"
            element_id = f"{relay_id}/{curve_read_model.element_id}"
            chart_points[element_id] = []
            curve_labels[element_id] = (
                f"{relay_id} · {code} · {model.curve_standard} {model.curve}"
            )
            for point in model.points:
                rows.append((
                    element_id,
                    curve_label,
                    f"{point.multiple:.4g}",
                    f"{point.current:.6g}",
                    "∞" if point.time == float("inf") else f"{point.time:.6g}",
                ))
                if (
                    isfinite(point.current)
                    and isfinite(point.time)
                    and point.current > 0.0
                    and point.time > 0.0
                ):
                    chart_points[element_id].append((point.current, point.time))
        self._table.setRowCount(len(rows))
        series_by_element: dict[str, QLineSeries] = {}
        chart_x: list[float] = []
        chart_y: list[float] = []
        for row, values in enumerate(rows):
            for column, value in enumerate(values):
                self._table.setItem(row, column, QTableWidgetItem(value))
        for element_id, points in chart_points.items():
            if not points:
                continue
            series = QLineSeries()
            series.setName(f"{element_id} · {curve_labels.get(element_id, 'TCC')}")
            series_by_element[element_id] = series
            self._chart.addSeries(series)
            series.attachAxis(self._chart_x_axis)
            series.attachAxis(self._chart_y_axis)
            for current_a, operating_time_s in points:
                # Preserve physical units in the series; QLogValueAxis performs
                # logarithmic scaling and formats ticks as amperes/seconds.
                series.append(current_a, operating_time_s)
                chart_x.append(current_a)
                chart_y.append(operating_time_s)
        if chart_x and chart_y:
            x_min, x_max = min(chart_x), max(chart_x)
            y_min, y_max = min(chart_y), max(chart_y)
            self._chart_x_axis.setRange(
                x_min / 1.15, x_max * 1.15 if x_max > x_min else x_max * 1.5
            )
            self._chart_y_axis.setRange(
                y_min / 1.15, y_max * 1.15 if y_max > y_min else y_max * 1.5
            )
        self._table.resizeColumnsToContents()
        if rows:
            summary = (
                f"{len(selected_relays)} selected relay(s): generated {len(rows)} "
                "immutable TCC samples for configured ANSI 51/51N elements. "
                "Current values use each element's configured pickup basis; "
                "CT scaling is not inferred."
            )
        else:
            summary = "No eligible ANSI 51/51N TCC was generated for the selected relays."
        if notices:
            summary += "\n\n" + "\n".join(notices)
        if _active_project_scope(self._application) != project_scope:
            return
        self._summary.setText(summary)


class ProtectionCoordinationStudyPanel(QGroupBox):
    """Project actual Protection Study coordination grades as a read-only table."""

    _COLUMNS = (
        "Scenario", "Downstream function", "Downstream current (A)",
        "Downstream time (s)", "Upstream function", "Upstream current (A)",
        "Upstream time (s)", "Breaker clearing (s)", "Available CTI (s)",
        "Required CTI (s)", "Nominal grade", "Tolerance CTI (s)",
        "Tolerance grade", "Tolerance assessment reason",
        "Maximum breaker clearing (s)", "Downstream timing envelope (min–max s)",
        "Upstream timing envelope (min–max s)", "Timing evidence references",
    )

    def __init__(self, *, application: Any, parent: QWidget | None = None) -> None:
        super().__init__("Protection Coordination Study Results", parent)
        tokens = resolve_style_tokens()
        self._application = application
        self._in_progress_study_ids: set[str] = set()
        self._summary = QLabel("No Protection Study coordination results are available.", self)
        self._summary.setWordWrap(True)
        _accessible(self._summary, "Protection coordination result status", "Reports whether current, completed, evidence-eligible Protection Study coordination results are available.", focusable=False)
        self._tcc_summary = QLabel("TCC provider coordination is awaiting a current Protection Study.", self)
        self._tcc_summary.setWordWrap(True)
        _accessible(
            self._tcc_summary,
            "TCC provider coordination status",
            "Reports provider-derived device curves, exact Protection Study binding and breaker timing evidence diagnostics.",
            focusable=False,
        )
        self._table = QTableWidget(0, len(self._COLUMNS), self)
        self._table.setHorizontalHeaderLabels(self._COLUMNS)
        self._table.setWordWrap(True)
        self._table.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        _accessible(self._table, "Protection coordination grading table", "Read-only coordination grades including downstream and upstream operating points, breaker clearing, CTI, tolerance assessment and timing evidence.")
        self._plot = QChart()
        self._plot.setTitle("Study-driven coordination operating points and supplied timing bounds")
        self._plot.legend().setVisible(True)
        self._plot_x_axis = QValueAxis()
        self._plot_y_axis = QValueAxis()
        self._plot_x_axis.setTitleText("log10(Function current / A)")
        self._plot_y_axis.setTitleText("log10(Time / s)")
        self._plot_x_axis.setLabelFormat("%.2f")
        self._plot_y_axis.setLabelFormat("%.2f")
        self._plot.addAxis(self._plot_x_axis, Qt.AlignmentFlag.AlignBottom)
        self._plot.addAxis(self._plot_y_axis, Qt.AlignmentFlag.AlignLeft)
        self._plot_view = QChartView(self._plot, self)
        self._plot_view.setMinimumHeight(tokens.protection_coordination_plot_min_height_px)
        self._plot_view.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        _accessible(self._plot_view, "Protection coordination operating-point plot", "Read-only logarithmic plot of study-derived downstream and upstream function operating points and supplied timing bounds.")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(
            tokens.space_md_px, tokens.space_md_px,
            tokens.space_md_px, tokens.space_md_px,
        )
        layout.setSpacing(tokens.space_sm_px)
        layout.addWidget(self._summary)
        layout.addWidget(self._tcc_summary)
        self._analysis_splitter = QSplitter(Qt.Orientation.Vertical, self)
        self._analysis_splitter.setObjectName("ProtectionCoordinationAnalysisSplitter")
        self._analysis_splitter.setChildrenCollapsible(False)
        self._plot_view.setObjectName("ProtectionCoordinationPlotView")
        self._table.setObjectName("ProtectionCoordinationEvidenceTable")
        self._table.setMinimumHeight(140)
        self._analysis_splitter.addWidget(self._plot_view)
        self._analysis_splitter.addWidget(self._table)
        self._analysis_splitter.setStretchFactor(0, 1)
        self._analysis_splitter.setStretchFactor(1, 1)
        layout.addWidget(self._analysis_splitter, 1)
        self.refresh()

    @staticmethod
    def _number(value: Any) -> str:
        if value is None:
            return "—"
        try:
            number = float(value)
        except (TypeError, ValueError):
            return str(value)
        if number == float("inf"):
            return "∞"
        if number == float("-inf"):
            return "−∞"
        return f"{number:.6g}"

    @classmethod
    def _envelope_summary(cls, envelope: Any) -> str:
        if envelope is None:
            return "Not supplied"
        minimum = cls._number(getattr(envelope, "minimum_time_s", None))
        maximum = cls._number(getattr(envelope, "maximum_time_s", None))
        current = cls._number(getattr(envelope, "current_a", None))
        return f"{minimum}–{maximum} s @ {current} A"

    def set_study_in_progress(self, study_id: Any, in_progress: bool) -> None:
        """Suppress a prior result while this Study Case is executing a rerun."""
        key = str(study_id).strip()
        if not key:
            return
        if in_progress:
            self._in_progress_study_ids.add(key)
        else:
            self._in_progress_study_ids.discard(key)

    def clear_in_progress(self) -> None:
        """Clear execution markers; the owning workspace performs one refresh."""
        self._in_progress_study_ids.clear()

    def refresh(self) -> None:
        self._table.setRowCount(0)
        project_scope = _active_project_scope(self._application)
        if project_scope is None:
            self._summary.setText("No active project; Protection Study coordination results are hidden.")
            self._tcc_summary.setText("TCC provider coordination is unavailable without an active project.")
            self._refresh_coordination_plot([])
            return
        reader = getattr(self._application, "read_study_results", None)
        if not callable(reader):
            if _active_project_scope(self._application) == project_scope:
                self._summary.setText("Application does not expose the Protection Study result read model.")
            return
        try:
            results = tuple(reader())
        except Exception as exc:
            if _active_project_scope(self._application) == project_scope:
                self._summary.setText(f"Protection Study results unavailable: {type(exc).__name__}: {exc}")
            return
        if _active_project_scope(self._application) != project_scope:
            return

        rows: list[tuple[str, ...]] = []
        plot_records: list[dict[str, Any]] = []
        stale_rows = 0
        ineligible_rows = 0
        in_progress_rows = 0
        reports_seen = 0
        active_project_id, active_generation = project_scope

        for result in results:
            if str(getattr(result, "study_type", "")).strip().lower() != "protection":
                continue
            if (
                str(getattr(result, "project_id", "")) != active_project_id
                or int(getattr(result, "activation_generation", -1)) != active_generation
            ):
                stale_rows += 1
                continue
            study_id = str(getattr(result, "study_id", "unknown"))
            if study_id in self._in_progress_study_ids:
                in_progress_rows += 1
                continue
            current = bool(getattr(result, "current", False))
            completed = str(getattr(result, "status", "")).strip().lower() == "completed"
            evidence_eligible = bool(getattr(result, "evidence_eligible", False))
            if not evidence_eligible:
                ineligible_rows += 1
                continue
            if not current or not completed:
                stale_rows += 1
                continue
            protection_result = getattr(result, "value", None)
            for scenario in tuple(getattr(protection_result, "fault_scenarios", ()) or ()):
                report = getattr(scenario, "coordination_report", None)
                if report is None:
                    continue
                reports_seen += 1
                for grade in tuple(getattr(report, "grades", ()) or ()):
                    plot_records.append({
                        "study_id": study_id,
                        "scenario_id": str(getattr(grade, "scenario_id", getattr(scenario, "scenario_id", "unknown"))),
                        "downstream_id": str(getattr(grade, "downstream_function_id", "—")),
                        "upstream_id": str(getattr(grade, "upstream_function_id", "—")),
                        "downstream_current_a": getattr(grade, "downstream_current_a", None),
                        "upstream_current_a": getattr(grade, "upstream_current_a", None),
                        "downstream_time_s": getattr(grade, "downstream_operating_time_s", None),
                        "upstream_time_s": getattr(grade, "upstream_operating_time_s", None),
                        "breaker_s": getattr(grade, "downstream_breaker_clearing_time_s", None),
                        "breaker_max_s": getattr(grade, "downstream_breaker_clearing_time_max_s", None),
                        "downstream_envelope": getattr(grade, "downstream_timing_envelope", None),
                        "upstream_envelope": getattr(grade, "upstream_timing_envelope", None),
                        "cti_s": getattr(grade, "available_cti_s", None),
                        "required_cti_s": getattr(grade, "required_cti_s", None),
                        "status": str(getattr(grade, "status", "NOT_EVALUABLE")),
                        "tolerance_status": str(getattr(grade, "tolerance_status", "NOT_ASSESSED")),
                    })
                    rows.append((
                        study_id,
                        str(getattr(grade, "scenario_id", getattr(scenario, "scenario_id", "unknown"))),
                        str(getattr(grade, "downstream_function_id", "—")),
                        self._number(getattr(grade, "downstream_current_a", None)),
                        self._number(getattr(grade, "downstream_operating_time_s", None)),
                        str(getattr(grade, "upstream_function_id", "—")),
                        self._number(getattr(grade, "upstream_current_a", None)),
                        self._number(getattr(grade, "upstream_operating_time_s", None)),
                        self._number(getattr(grade, "downstream_breaker_clearing_time_s", None)),
                        self._number(getattr(grade, "available_cti_s", None)),
                        self._number(getattr(grade, "required_cti_s", None)),
                        str(getattr(grade, "status", "NOT_EVALUABLE")),
                        self._number(getattr(grade, "tolerance_available_cti_s", None)),
                        str(getattr(grade, "tolerance_status", "NOT_ASSESSED")),
                        str(getattr(grade, "tolerance_reason", "No tolerance assessment reason published.")),
                        self._number(getattr(grade, "downstream_breaker_clearing_time_max_s", None)),
                        self._envelope_summary(getattr(grade, "downstream_timing_envelope", None)),
                        self._envelope_summary(getattr(grade, "upstream_timing_envelope", None)),
                        "; ".join(
                            str(getattr(envelope, "evidence_reference", "")).strip()
                            for envelope in (
                                getattr(grade, "downstream_timing_envelope", None),
                                getattr(grade, "upstream_timing_envelope", None),
                            )
                            if envelope is not None and str(getattr(envelope, "evidence_reference", "")).strip()
                        ) or "Not supplied",
                    ))

        # Include study identity in the first visible column without inventing
        # relationships: each row is copied from one explicit Core grade.
        if _active_project_scope(self._application) != project_scope:
            return
        self._table.setColumnCount(len(self._COLUMNS) + 1)
        self._table.setHorizontalHeaderLabels(("Study ID",) + self._COLUMNS)
        self._table.setRowCount(len(rows))
        for row_index, values in enumerate(rows):
            for column, value in enumerate(values):
                self._table.setItem(row_index, column, QTableWidgetItem(value))
        self._table.resizeColumnsToContents()
        self._summary.setText(
            f"{len(rows)} explicit coordination grade(s) from {reports_seen} current, "
            f"completed Protection Study report(s). {stale_rows} non-current or "
            "non-completed Protection result(s), "
            f"{ineligible_rows} evidence-ineligible result(s), and "
            f"{in_progress_rows} result(s) superseded by an in-progress rerun were excluded. "
            "Tolerance CTI and reason "
            "and typed manufacturer/test timing envelopes are taken directly from the "
            "immutable Core grade. Evidence references are provenance labels, not authentication."
            if rows else
            "No current, completed Protection Study contains a static coordination report. "
            f"{stale_rows} non-current or non-completed Protection result(s), "
            f"{ineligible_rows} evidence-ineligible result(s), and "
            f"{in_progress_rows} result(s) superseded by an in-progress rerun were excluded."
        )
        if _active_project_scope(self._application) != project_scope:
            return
        self._refresh_coordination_plot(plot_records)
        self._refresh_tcc_provider_coordination(results, project_scope)

    def _refresh_tcc_provider_coordination(
        self, results: tuple[Any, ...], project_scope: tuple[str, int]
    ) -> None:
        """Bind validated provider curves to each current Protection Study result."""
        if _active_project_scope(self._application) != project_scope:
            return
        service = getattr(self._application, "tcc_coordination_service", None)
        curve_reader = getattr(self._application, "read_protection_tcc_curves", None)
        if service is None or not callable(getattr(service, "build", None)):
            self._tcc_summary.setText(
                "TCC coordination service is not registered; provider coordination is unavailable."
            )
            return
        if not callable(curve_reader):
            self._tcc_summary.setText(
                "Canonical Protection TCC read models are unavailable; no device curves were inferred."
            )
            return
        try:
            from core.application.tcc_coordination import TCCDeviceCurve
            from core.protection.tcc_provider_contract import (
                TCCCharacteristicPoint,
                TCCCharacteristicResult,
                TCCDeviceFamily,
            )
            read_models = tuple(curve_reader())
            configuration_reader = getattr(
                self._application, "read_protection_function_configurations", None
            )
            configurations = tuple(configuration_reader()) if callable(configuration_reader) else ()
            configuration_by_id = {
                str(item.element_id): item for item in configurations
            }
            curves = []
            refused = []
            for item in read_models:
                model = getattr(item, "curve", None)
                if model is None:
                    diagnostic = str(getattr(item, "diagnostic", "")).strip()
                    if diagnostic:
                        refused.append(f"{getattr(item, 'element_id', 'unknown')}: {diagnostic}")
                    continue
                points = tuple(
                    TCCCharacteristicPoint(
                        current_a=float(point.current),
                        operating_time_s=float(point.time),
                    )
                    for point in model.points
                )
                characteristic = TCCCharacteristicResult(
                    provider_id="gridforge.protection.iec-ieee",
                    provider_version="application-read-model-v1",
                    standard=str(model.curve_standard),
                    characteristic_id=str(model.curve),
                    points=points,
                )
                configuration = configuration_by_id.get(str(item.element_id))
                target_type = str(
                    getattr(configuration, "action_target_type", "") or ""
                ).strip().lower()
                target_id = getattr(configuration, "action_target_id", None)
                breaker_id = (
                    str(target_id).strip()
                    if target_type in {"breaker", "circuit_breaker", "circuit-breaker"}
                    and isinstance(target_id, str) and target_id.strip()
                    else None
                )
                curves.append(TCCDeviceCurve(
                    device_id=f"{item.relay_id}:{item.element_id}",
                    device_family=TCCDeviceFamily.OVERCURRENT_RELAY,
                    characteristic=characteristic,
                    function_id=str(item.element_id),
                    breaker_id=breaker_id,
                ))
        except (AttributeError, TypeError, ValueError, RuntimeError) as exc:
            if _active_project_scope(self._application) == project_scope:
                self._tcc_summary.setText(
                    f"TCC provider projection refused: {type(exc).__name__}: {exc}"
                )
            return
        if _active_project_scope(self._application) != project_scope:
            return

        eligible = [
            item for item in results
            if str(getattr(item, "study_type", "")).strip().lower() == "protection"
            and str(getattr(item, "project_id", "")) == project_scope[0]
            and int(getattr(item, "activation_generation", -1)) == project_scope[1]
            and bool(getattr(item, "current", False))
            and bool(getattr(item, "evidence_eligible", False))
            and str(getattr(item, "status", "")).strip().lower() == "completed"
            and str(getattr(item, "study_id", "")) not in self._in_progress_study_ids
        ]
        if not eligible:
            self._tcc_summary.setText(
                "No current, completed and evidence-eligible Protection Study is available for TCC binding."
            )
            return
        if not curves:
            detail = " ".join(refused[:3])
            self._tcc_summary.setText(
                "No validated IEC/IEEE device curves are available; TCC coordination fails closed. "
                + detail
            )
            return

        summaries = []
        for result in eligible:
            study = getattr(result, "value", None)
            try:
                snapshot = service.build(study, tuple(curves))
            except (AttributeError, TypeError, ValueError, RuntimeError) as exc:
                summaries.append(
                    f"{str(getattr(result, 'study_id', 'study'))[:8]}: REFUSED — "
                    f"{type(exc).__name__}: {exc}"
                )
                continue
            binding = snapshot.binding
            if (
                binding.project_id != project_scope[0]
                or binding.study_id != getattr(result, "study_id", None)
            ):
                summaries.append(
                    f"{str(getattr(result, 'study_id', 'study'))[:8]}: REFUSED — "
                    "TCC snapshot identity does not match the published Study result."
                )
                continue
            self._overlay_tcc_provider_curves(
                snapshot, study_label=str(binding.study_id)[:8]
            )
            state = (
                f"{len(snapshot.curves)} provider curve(s), {len(snapshot.grades)} "
                f"authoritative grade(s), model revision {binding.model_revision}, "
                f"topology revision {binding.topology_revision}"
            )
            diagnostics = tuple(snapshot.diagnostics)
            summaries.append(
                f"{str(binding.study_id)[:8]}: {state}."
                + (
                    (" Diagnostics: " + " | ".join(diagnostics))
                    if diagnostics
                    else " No coordination diagnostics; breaker evidence is assessed only where an explicit breaker association exists."
                )
            )
        if _active_project_scope(self._application) == project_scope:
            suffix = (
                " Curve refusals: " + " | ".join(refused[:3])
                if refused else ""
            )
            self._tcc_summary.setText("TCC provider coordination — " + " ".join(summaries) + suffix)

    def _overlay_tcc_provider_curves(self, snapshot: Any, *, study_label: str) -> None:
        """Overlay exact provider samples on the shared log-current/log-time plot."""
        from math import log10

        x_values: list[float] = []
        y_values: list[float] = []
        for curve in tuple(getattr(snapshot, "curves", ())):
            samples = tuple(getattr(getattr(curve, "characteristic", None), "points", ()) or ())
            valid = [
                (float(point.current_a), float(point.operating_time_s))
                for point in samples
                if isfinite(float(point.current_a))
                and isfinite(float(point.operating_time_s))
                and float(point.current_a) > 0.0
                and float(point.operating_time_s) > 0.0
            ]
            if len(valid) < 2:
                continue
            series = QLineSeries()
            series.setName(
                f"{study_label} · TCC {curve.device_id} · "
                f"{curve.characteristic.standard} {curve.characteristic.characteristic_id}"
            )
            self._plot.addSeries(series)
            series.attachAxis(self._plot_x_axis)
            series.attachAxis(self._plot_y_axis)
            for current_a, operating_time_s in valid:
                x_value, y_value = log10(current_a), log10(operating_time_s)
                series.append(x_value, y_value)
                x_values.append(x_value)
                y_values.append(y_value)
        if not x_values or not y_values:
            return
        x_min = min(float(self._plot_x_axis.min()), min(x_values))
        x_max = max(float(self._plot_x_axis.max()), max(x_values))
        y_min = min(float(self._plot_y_axis.min()), min(y_values))
        y_max = max(float(self._plot_y_axis.max()), max(y_values))
        self._plot_x_axis.setRange(
            x_min - 0.15, x_max + 0.15 if x_max > x_min else x_max + 0.5
        )
        self._plot_y_axis.setRange(
            y_min - 0.15, y_max + 0.15 if y_max > y_min else y_max + 0.5
        )

    def _refresh_coordination_plot(self, records: list[dict[str, Any]]) -> None:
        """Plot exact-scenario grade data; never extrapolate a TCC from one point."""
        self._plot.removeAllSeries()
        x_values: list[float] = []
        y_values: list[float] = []

        def add_series(name: str, points: list[tuple[Any, Any]]) -> None:
            valid = [
                (float(current), float(seconds))
                for current, seconds in points
                if current is not None and seconds is not None
                and isfinite(float(current)) and isfinite(float(seconds))
                and float(current) > 0.0 and float(seconds) > 0.0
            ]
            if not valid:
                return
            series = QLineSeries()
            series.setName(name)
            series.setPointsVisible(True)
            self._plot.addSeries(series)
            series.attachAxis(self._plot_x_axis)
            series.attachAxis(self._plot_y_axis)
            for current, seconds in valid:
                x_value, y_value = log10(current), log10(seconds)
                series.append(x_value, y_value)
                x_values.append(x_value)
                y_values.append(y_value)

        for record in records:
            tag = f'{record["study_id"]} / {record["scenario_id"]}'
            grade_label = (
                f'CTI {self._number(record["cti_s"])} / '
                f'{self._number(record["required_cti_s"])} s · '
                f'{record["status"]} · {record["tolerance_status"]}'
            )
            tag = f"{tag} · {grade_label}"
            down_current, up_current = record["downstream_current_a"], record["upstream_current_a"]
            down_time, up_time = record["downstream_time_s"], record["upstream_time_s"]
            add_series(f'{tag} · downstream {record["downstream_id"]}', [(down_current, down_time)])
            add_series(f'{tag} · upstream {record["upstream_id"]}', [(up_current, up_time)])
            if down_time is not None and record["breaker_s"] is not None:
                clearing_points = [
                    (down_current, float(down_time) + float(record["breaker_s"]))
                ]
                if record["breaker_max_s"] is not None:
                    clearing_points.append(
                        (down_current, float(down_time) + float(record["breaker_max_s"]))
                    )
                add_series(
                    f'{tag} · downstream + breaker clearing bound(s)',
                    clearing_points,
                )
            for role, current_key, envelope_key in (
                ("downstream", "downstream_current_a", "downstream_envelope"),
                ("upstream", "upstream_current_a", "upstream_envelope"),
            ):
                envelope = record[envelope_key]
                if envelope is None:
                    continue
                current = getattr(envelope, "current_a", None)
                scenario_current = record[current_key]
                if (
                    current is None or scenario_current is None
                    or abs(float(current) - float(scenario_current))
                    > max(1e-9, abs(float(scenario_current)) * 1e-9)
                ):
                    continue
                add_series(
                    f'{tag} · {role} supplied timing bounds',
                    [
                        (current, getattr(envelope, "minimum_time_s", None)),
                        (current, getattr(envelope, "maximum_time_s", None)),
                    ],
                )

        if x_values and y_values:
            x_min, x_max = min(x_values), max(x_values)
            y_min, y_max = min(y_values), max(y_values)
            self._plot_x_axis.setRange(x_min - 0.15, x_max + 0.15 if x_max > x_min else x_max + 0.5)
            self._plot_y_axis.setRange(y_min - 0.15, y_max + 0.15 if y_max > y_min else y_max + 0.5)
        elif records:
            self._summary.setText(
                self._summary.text()
                + "\n\nNo finite, positive current/time points are available for logarithmic plotting; "
                "the exact Core grade records remain visible in the table."
            )
        else:
            self._summary.setText(
                self._summary.text()
                + "\n\nNo current coordination grade records are available to plot."
            )
        if x_values:
            self._summary.setText(
                self._summary.text()
                + "\n\nPlot shows exact-scenario operating points, exact-current supplied timing "
                "bounds, and nominal/maximum downstream breaker-clearing endpoints. Current is "
                "shown in each function's supplied ampere basis; no cross-CT normalization is "
                "inferred. Do not compare horizontal positions across functions unless their CT "
                "ratios and current bases are known to be equivalent. It does not synthesize "
                "continuous TCC curves, interpolation, or missing "
                "manufacturer envelopes."
            )


class ProtectionAnalysisCoveragePanel(QGroupBox):
    """Expose analysis capability and explicit model boundaries to engineers."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Protection Analysis Coverage", parent)
        self._label = QLabel(self)
        self._label.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.addWidget(self._label)
        self.refresh()

    def refresh(self) -> None:
        self._label.setText(
            "STATIC COORDINATION\n"
            "Application Protection Study grades explicitly configured ANSI 51/51N "
            "pairs against fault-scenario current. Pair identity, CT binding, "
            "breaker clearing time and required CTI are explicit inputs. Missing "
            "or unsupported data produces diagnostics, not a pass.\n\n"
            "TRANSIENT COORDINATION\n"
            "Time-series traces are bound to individual protection functions. "
            "Characteristic-normalized progress requires relay-specific confirmation. "
            "Reset-memory and overshoot require supplied evidence; an unassessed "
            "overshoot cannot produce a COORDINATED grade.\n\n"
            "RL FAULT TRANSIENT\n"
            "The analytical producer is an independent per-phase Thevenin series-RL "
            "model. It reports instantaneous signed primary amperes and a decaying "
            "DC offset. It is not a network EMT solver and is not a CT-secondary or "
            "relay-RMS measurement trace.\n\n"
            "FUNCTION STATUS\n"
            "IMPLEMENTED functions may be constructed through the canonical factory. "
            "PARTIAL functions remain blocked. NOT_IMPLEMENTED functions remain "
            "unavailable. The ANSI catalogue tab shows the live canonical status "
            "and input-contract reason."
        )


__all__ = [
    "ProtectionFunctionCatalogPanel",
    "ProtectionTCCPanel",
    "ProtectionAnalysisCoveragePanel",
    "ProtectionCoordinationStudyPanel",
]
