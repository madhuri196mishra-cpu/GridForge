"""Protection engineering capability and TCC curve/settings presentation panels.

Catalogue and study-result views are read-only projections. TCC settings are
edited only through the canonical Application protection configuration command;
the panel does not own protection execution or engineering calculations.
"""
from __future__ import annotations

import csv
import hashlib
from html import escape as html_escape
from math import isfinite, sqrt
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
    QAreaSeries,
    QChart,
    QChartView,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineSeries,
    QLogValueAxis,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    Qt,
    QValueAxis,
    QVBoxLayout,
    QWidget,
)
from .tcc_settings_dialog import ProtectionTCCSettingsDialog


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
        self._disposed = False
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
        if self._disposed:
            return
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

    def dispose(self) -> None:
        """Fence refresh ingress before the parent workspace releases this view."""
        self._disposed = True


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
        # Retain the exact external signal object and callback identity; the
        # SelectionManager is borrowed and may be replaced or torn down later.
        self._selection_changed_signal = selection_manager.selection_changed
        self._disposed = False
        self._summary = QLabel("Select an ANSI 51 or 51N relay with complete settings.", self)
        self._summary.setWordWrap(True)
        _accessible(self._summary, "Protection TCC status", "Explains the selected relay and the availability or limitations of its time-current characteristic data.", focusable=False)
        self._edit_selector = QComboBox(self)
        self._edit_selector.setObjectName("ProtectionTCCSettingsElementSelector")
        self._edit_selector.setAccessibleName("Protection function to edit TCC settings")
        self._edit_selector.setAccessibleDescription("Choose one configured ANSI 51 or 51N function from the selected relays.")
        self._edit_button = QPushButton("Edit TCC Settings", self)
        self._edit_button.setObjectName("EditProtectionTCCSettings")
        self._edit_button.setAccessibleName("Edit selected TCC settings")
        self._edit_button.setAccessibleDescription("Edit pickup, IEC or IEEE curve family and time dial using the canonical Protection configuration command.")
        self._edit_button.setEnabled(False)
        self._edit_button.clicked.connect(self._edit_selected_settings)
        self._provider_selector = QComboBox(self)
        self._provider_selector.setObjectName("ProtectionTCCProviderSelector")
        self._provider_selector.setAccessibleName("TCC characteristic provider")
        self._provider_selector.setAccessibleDescription(
            "Select the Application IEC/IEEE relay projection or an explicitly registered plugin provider for the selected relay functions."
        )
        self._provider_summary = QLabel("No plugin TCC provider has been discovered.", self)
        self._provider_summary.setWordWrap(True)
        _accessible(
            self._provider_summary,
            "TCC provider discovery status",
            "Shows registered provider identity, version, plugin ownership and declared device families; curve calculation uses the selected provider only.",
            focusable=False,
        )
        self._refresh_provider_choices()
        self._provider_selector.currentIndexChanged.connect(self.refresh)
        self._scenario_read_diagnostic: str | None = None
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
        self._table = QTableWidget(0, 7, self)
        self._table.setHorizontalHeaderLabels((
            "Function element", "Curve", "Current multiple", "Current (A)",
            "Operating time (s)", "Minimum time (s)", "Maximum time (s)",
        ))
        self._table.setWordWrap(True)
        self._table.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._table.cellClicked.connect(self._on_curve_table_cell_clicked)
        _accessible(self._table, "Protection TCC sample table", "Read-only IEC or IEEE curve samples by function element, current multiple, current and operating time.")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(
            tokens.space_md_px, tokens.space_md_px,
            tokens.space_md_px, tokens.space_md_px,
        )
        layout.setSpacing(tokens.space_sm_px)
        layout.addWidget(self._summary)
        layout.addWidget(self._edit_selector)
        layout.addWidget(self._edit_button)
        layout.addWidget(self._provider_selector)
        layout.addWidget(self._provider_summary)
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
        self._scenario_combo = QComboBox(self)
        self._scenario_combo.setAccessibleName("Protection fault scenario")
        self._scenario_combo.setAccessibleDescription("Choose an explicitly calculated Protection Study fault scenario to overlay its recorded relay operating points; no fault current is inferred.")
        self._scenario_combo.addItem("No Protection fault scenario selected", None)
        layout.addWidget(self._phase_checkbox)
        layout.addWidget(self._ground_checkbox)
        layout.addWidget(self._grid_checkbox)
        layout.addWidget(self._scenario_combo)
        self._scenario_combo.currentIndexChanged.connect(self._scenario_changed)
        self._scenario_items: dict[str, Any] = {}
        self._scenario_metadata: dict[str, tuple[str, str]] = {}
        self._envelopes_checkbox = QCheckBox("Provider tolerance envelopes", self)
        self._envelopes_checkbox.setChecked(True)
        self._envelopes_checkbox.setAccessibleName("Show provider tolerance envelopes")
        self._envelopes_checkbox.setAccessibleDescription(
            "Show or hide the exact minimum and maximum operating-time bounds returned by the selected TCC provider."
        )
        layout.addWidget(self._envelopes_checkbox)
        self._annotations_checkbox = QCheckBox("Pickup and study annotations", self)
        self._annotations_checkbox.setChecked(True)
        self._annotations_checkbox.setAccessibleName("Show TCC pickup and study operating-point annotations")
        self._annotations_checkbox.setAccessibleDescription("Show or hide pickup reference lines and finite operating points supplied by the selected Protection Study scenario.")
        layout.addWidget(self._annotations_checkbox)
        self._annotations_checkbox.toggled.connect(self._set_annotations_visible)
        self._envelopes_checkbox.toggled.connect(self._set_envelopes_visible)
        self._phase_checkbox.toggled.connect(self.refresh)
        self._ground_checkbox.toggled.connect(self.refresh)
        self._grid_checkbox.toggled.connect(self._set_grid_visible)

        navigation = QHBoxLayout()
        self._fit_button = QPushButton("Fit", self)
        self._zoom_in_button = QPushButton("Zoom +", self)
        self._zoom_out_button = QPushButton("Zoom −", self)
        self._pan_left_button = QPushButton("←", self)
        self._pan_right_button = QPushButton("→", self)
        self._pan_up_button = QPushButton("↑", self)
        self._pan_down_button = QPushButton("↓", self)
        self._export_button = QPushButton("Export samples CSV…", self)
        self._report_button = QPushButton("Export report HTML…", self)
        for button, name, description in (
            (self._fit_button, "Fit TCC curves", "Fit both logarithmic axes to all current curves and study points."),
            (self._zoom_in_button, "Zoom in TCC plot", "Zoom in around the geometric centre of the current logarithmic axis ranges."),
            (self._zoom_out_button, "Zoom out TCC plot", "Zoom out around the geometric centre of the current logarithmic axis ranges."),
            (self._pan_left_button, "Pan TCC plot left", "Pan the TCC chart viewport left."),
            (self._pan_right_button, "Pan TCC plot right", "Pan the TCC chart viewport right."),
            (self._pan_up_button, "Pan TCC plot up", "Pan the TCC chart viewport up."),
            (self._pan_down_button, "Pan TCC plot down", "Pan the TCC chart viewport down."),
            (self._export_button, "Export TCC samples", "Export immutable Application-projected curve samples with relay/function identities to CSV."),
            (self._report_button, "Export TCC report document", "Export an HTML TCC report containing project/activation provenance, curve samples and selected study-scenario evidence."),
        ):
            button.setAccessibleName(name)
            button.setAccessibleDescription(description)
            navigation.addWidget(button)
        navigation.addStretch(1)
        layout.addLayout(navigation)
        self._fit_button.clicked.connect(self.refresh)
        self._zoom_in_button.clicked.connect(lambda: self._zoom_axes(0.8))
        self._zoom_out_button.clicked.connect(lambda: self._zoom_axes(1.25))
        self._pan_left_button.clicked.connect(lambda: self._pan_chart(-80.0, 0.0))
        self._pan_right_button.clicked.connect(lambda: self._pan_chart(80.0, 0.0))
        self._pan_up_button.clicked.connect(lambda: self._pan_chart(0.0, 80.0))
        self._pan_down_button.clicked.connect(lambda: self._pan_chart(0.0, -80.0))
        self._export_button.clicked.connect(self._export_samples_csv)
        self._report_button.clicked.connect(self._export_report_html)

        self._curve_controls = QWidget(self)
        self._curve_controls_layout = QHBoxLayout(self._curve_controls)
        self._curve_controls_layout.setContentsMargins(0, 0, 0, 0)
        self._curve_controls_layout.setSpacing(tokens.space_sm_px)
        layout.addWidget(self._curve_controls)
        self._curve_series: dict[str, QLineSeries] = {}
        self._curve_export_rows: list[tuple[str, ...]] = []
        self._curve_export_scope: tuple[str, int] | None = None
        self._envelope_series: list[QAreaSeries] = []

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
        self._selection_changed_signal.connect(self._selection_changed_callback)
        self.refresh()

    def _refresh_provider_choices(self) -> None:
        """Expose only registered, available providers for relay characteristics."""
        selector = getattr(self, "_provider_selector", None)
        if selector is None:
            return
        current = selector.currentData()
        choices: list[tuple[str, str]] = []
        descriptors: tuple[Any, ...] = ()
        registry = getattr(self._application, "tcc_provider_registry", None)
        try:
            from core.protection.tcc_provider_contract import TCCDeviceFamily
            descriptors = tuple(registry.descriptors()) if registry is not None else ()
            for descriptor in descriptors:
                if (
                    descriptor.available
                    and TCCDeviceFamily.OVERCURRENT_RELAY in descriptor.supported_families
                ):
                    choices.append((
                        f"{descriptor.plugin_id} · {descriptor.provider_id} v{descriptor.provider_version}",
                        descriptor.provider_id,
                    ))
        except (AttributeError, RuntimeError, TypeError, ValueError):
            choices = []
            descriptors = ()
        selector.blockSignals(True)
        selector.clear()
        selector.addItem("Application IEC/IEEE relay curves", None)
        for label, provider_id in sorted(choices, key=lambda item: item[1]):
            selector.addItem(label, provider_id)
        index = selector.findData(current)
        selector.setCurrentIndex(index if index >= 0 else 0)
        selector.blockSignals(False)
        selected_id = selector.currentData()
        if isinstance(selected_id, str):
            selected = next((item for item in descriptors if item.provider_id == selected_id), None)
            if selected is not None:
                families = ", ".join(sorted(item.value for item in selected.supported_families))
                self._provider_summary.setText(
                    f"Selected provider {selected.provider_id} v{selected.provider_version} "
                    f"from plugin {selected.plugin_id}; declared families: {families}. "
                    "Requests are bound to the selected Protection relay and its current IEC/IEEE settings."
                )
                return
        compatible_count = len(choices)
        self._provider_summary.setText(
            f"{len(descriptors)} registered provider(s) discovered; {compatible_count} "
            "available provider(s) declare overcurrent-relay support. "
            "The Application IEC/IEEE projection remains selected until a plugin provider is explicitly chosen."
        )

    def _calculate_provider_characteristic(
        self, provider_id: str, relay_id: str, curve_read_model: Any,
        model: Any, project_scope: tuple[str, int], configuration: Any = None,
    ) -> Any:
        """Request one exact relay characteristic from the selected plugin provider."""
        from core.protection.tcc_provider_contract import (
            TCCCharacteristicRequest, TCCDeviceFamily, TCCScalarInput, TCCTextInput,
        )
        target_type = str(getattr(configuration, "action_target_type", "") or "").strip().lower()
        target_id = getattr(configuration, "action_target_id", None)
        has_sld_target = (
            target_type in {"breaker", "switch", "disconnector", "fuse", "motor"}
            and isinstance(target_id, str) and bool(target_id.strip())
        )
        fingerprint = "|".join((
            project_scope[0], str(project_scope[1]), relay_id,
            str(curve_read_model.element_id), str(curve_read_model.function_code),
            target_type, str(target_id or ""), str(model.curve_standard), str(model.curve),
            format(float(model.pickup), ".17g"), format(float(model.time_dial), ".17g"),
        ))
        request = TCCCharacteristicRequest(
            device_id=relay_id,
            project_id=project_scope[0],
            configuration_revision=hashlib.sha256(fingerprint.encode("utf-8")).hexdigest(),
            device_family=TCCDeviceFamily.OVERCURRENT_RELAY,
            inputs=(
                TCCScalarInput("pickup_current", float(model.pickup), "A"),
                TCCScalarInput("time_dial", float(model.time_dial), "1"),
            ),
            attributes=(
                TCCTextInput("protection_function_id", str(curve_read_model.element_id)),
                TCCTextInput("ansi_function_code", str(curve_read_model.function_code)),
                TCCTextInput("curve_standard", str(model.curve_standard)),
                TCCTextInput("curve_family", str(model.curve)),
            ) + ((TCCTextInput("sld_equipment_id", target_id.strip()), TCCTextInput("sld_action_target_type", target_type)) if has_sld_target else ()),
        )
        registry = getattr(self._application, "tcc_provider_registry", None)
        if registry is None:
            raise RuntimeError("Application TCC provider registry is unavailable.")
        return registry.calculate(request, provider_id=provider_id)

    def _on_selection_changed(self, _ids: Any) -> None:
        self.refresh()

    def _edit_selected_settings(self) -> None:
        if self._disposed or self._application is None:
            return
        element_id = self._edit_selector.currentData()
        if not isinstance(element_id, str) or not element_id:
            self._summary.setText("Select a configured ANSI 51 or 51N function to edit its TCC settings.")
            return
        project_scope = _active_project_scope(self._application)
        if project_scope is None:
            self._summary.setText("No active project; TCC settings cannot be edited.")
            return
        try:
            configurations = self._application.read_protection_function_configurations()
        except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
            self._summary.setText(f"Protection configuration is unavailable: {type(exc).__name__}: {exc}")
            return
        if _active_project_scope(self._application) != project_scope:
            return
        configuration = next(
            (item for item in configurations if str(item.element_id) == element_id),
            None,
        )
        if configuration is None:
            self._summary.setText("The selected Protection function no longer exists; refresh the TCC view.")
            return
        dialog = ProtectionTCCSettingsDialog(
            application=self._application,
            configuration=configuration,
            parent=self,
        )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.refresh()

    def _on_curve_table_cell_clicked(self, row: int, _column: int) -> None:
        if self._disposed or row < 0 or row >= self._table.rowCount():
            return
        item = self._table.item(row, 0)
        if item is None:
            return
        identity = item.data(Qt.ItemDataRole.UserRole)
        sld_identity = item.data(Qt.ItemDataRole.UserRole + 1)
        if isinstance(identity, str) and identity:
            self._select_curve_identity(
                identity,
                sld_identity=sld_identity if isinstance(sld_identity, str) and sld_identity else identity,
            )

    def _set_envelopes_visible(self, visible: bool) -> None:
        if self._disposed:
            return
        for series in tuple(self._envelope_series):
            series.setVisible(bool(visible))

    def _set_grid_visible(self, visible: bool) -> None:
        if self._disposed:
            return
        self._chart_x_axis.setGridLineVisible(bool(visible))
        self._chart_y_axis.setGridLineVisible(bool(visible))
        self._chart_x_axis.setMinorGridLineVisible(bool(visible))
        self._chart_y_axis.setMinorGridLineVisible(bool(visible))

    def _scenario_changed(self, _index: int) -> None:
        if self._disposed:
            return
        self.refresh()

    def _refresh_scenario_choices(self, project_scope: tuple[str, int]) -> None:
        reader = getattr(self._application, "read_study_results", None)
        candidates: list[tuple[str, str, Any]] = []
        if callable(reader):
            self._scenario_read_diagnostic = None
            try:
                results = tuple(reader())
            except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
                self._scenario_read_diagnostic = (
                    f"Protection Study scenarios unavailable: {type(exc).__name__}: {exc}"
                )
                results = ()
            for result in results:
                value = getattr(result, "value", None)
                if (
                    getattr(result, "project_id", None) != project_scope[0]
                    or getattr(result, "activation_generation", None) != project_scope[1]
                    or not bool(getattr(result, "current", False))
                    or getattr(value, "project_id", None) != project_scope[0]
                    or getattr(value, "activation_generation", None) != project_scope[1]
                ):
                    continue
                study_id = str(getattr(result, "study_id", "study"))
                revision = str(getattr(getattr(result, "source_revision", None), "value", getattr(result, "source_revision", "")))
                for scenario in tuple(getattr(value, "fault_scenarios", ()) or ()):
                    scenario_id = str(getattr(scenario, "scenario_id", "")).strip()
                    if scenario_id:
                        key = f"{study_id}:{revision}:{scenario_id}"
                        label = f"{study_id[:8]} · {scenario_id}"
                        candidates.append((key, label, scenario))
        previous = self._scenario_combo.currentData()
        self._scenario_combo.blockSignals(True)
        self._scenario_combo.clear()
        self._scenario_combo.addItem("No Protection fault scenario selected", None)
        self._scenario_items = {}
        self._scenario_metadata = {}
        for key, label, scenario in candidates:
            if key in self._scenario_items:
                continue
            self._scenario_items[key] = scenario
            self._scenario_metadata[key] = (key.split(":", 2)[0], key.split(":", 2)[1])
            self._scenario_combo.addItem(label, key)
        if isinstance(previous, str):
            index = self._scenario_combo.findData(previous)
            if index >= 0:
                self._scenario_combo.setCurrentIndex(index)
        self._scenario_combo.blockSignals(False)

    def _selected_scenario(self) -> Any | None:
        scenario_id = self._scenario_combo.currentData()
        return self._scenario_items.get(scenario_id) if isinstance(scenario_id, str) else None

    def _scenario_operating_points(self) -> list[tuple[str, float, float]]:
        scenario = self._selected_scenario()
        if scenario is None:
            return []
        report = getattr(scenario, "coordination_report", None)
        grades = tuple(getattr(report, "grades", ()) or ())
        points: list[tuple[str, float, float]] = []
        for grade in grades:
            for role, current, operating_time in (
                ("downstream", getattr(grade, "downstream_current_a", None), getattr(grade, "downstream_operating_time_s", None)),
                ("upstream", getattr(grade, "upstream_current_a", None), getattr(grade, "upstream_operating_time_s", None)),
            ):
                if current is None or operating_time is None:
                    continue
                try:
                    current_value = float(current)
                    time_value = float(operating_time)
                except (TypeError, ValueError):
                    continue
                if not isfinite(current_value) or not isfinite(time_value) or current_value <= 0.0 or time_value <= 0.0:
                    continue
                identity = str(getattr(grade, f"{role}_function_id", role))
                points.append((f"{identity} · {role}", current_value, time_value))
        return points

    def _set_annotations_visible(self, visible: bool) -> None:
        if self._disposed:
            return
        for series in tuple(getattr(self, "_annotation_series", ())):
            series.setVisible(bool(visible))

    def _pan_chart(self, dx: float, dy: float) -> None:
        if self._disposed:
            return
        self._chart.scroll(float(dx), float(dy))

    def _export_report_html(self) -> None:
        if self._disposed or not self._curve_export_rows or self._curve_export_scope is None:
            self._summary.setText("No current TCC data is available for a report.")
            return
        if _active_project_scope(self._application) != self._curve_export_scope:
            self._summary.setText("TCC report refused: the active project or activation changed.")
            return
        filename, _selected_filter = QFileDialog.getSaveFileName(
            self, "Export TCC report", "protection_tcc_report.html",
            "HTML documents (*.html)",
        )
        if not filename:
            return
        scenario = self._selected_scenario()
        scenario_key = self._scenario_combo.currentData()
        scenario_id = str(getattr(scenario, "scenario_id", "Not selected")) if scenario is not None else "Not selected"
        study_id, source_revision = (
            self._scenario_metadata.get(scenario_key, ("Not available", "Not available"))
            if isinstance(scenario_key, str) else ("Not available", "Not available")
        )
        rows = "".join(
            "<tr>" + "".join(f"<td>{html_escape(str(value))}</td>" for value in row) + "</tr>"
            for row in self._curve_export_rows
        )
        grades = tuple(getattr(getattr(scenario, "coordination_report", None), "grades", ()) or ()) if scenario is not None else ()
        grade_rows = "".join(
            "<tr>" + "".join(
                f"<td>{html_escape(str(value if value is not None else 'Not evaluable'))}</td>"
                for value in (
                    getattr(grade, "downstream_function_id", ""),
                    getattr(grade, "downstream_current_a", None),
                    getattr(grade, "downstream_operating_time_s", None),
                    getattr(grade, "upstream_function_id", ""),
                    getattr(grade, "upstream_current_a", None),
                    getattr(grade, "upstream_operating_time_s", None),
                    getattr(grade, "downstream_breaker_clearing_time_s", None),
                    getattr(grade, "available_cti_s", None),
                    getattr(grade, "required_cti_s", None),
                    getattr(grade, "status", ""),
                    getattr(grade, "tolerance_status", ""),
                    getattr(grade, "reason", ""),
                    getattr(grade, "tolerance_reason", ""),
                )
            ) + "</tr>"
            for grade in grades
        )
        document = (
            "<!doctype html><html><head><meta charset='utf-8'>"
            "<title>GridForge Protection TCC Report</title>"
            "<style>body{font-family:Arial,sans-serif;margin:28px;color:#20252b}"
            "table{border-collapse:collapse;width:100%}th,td{border:1px solid #9aa3ad;padding:6px;text-align:left}"
            "th{background:#e9edf1}</style></head><body>"
            "<h1>GridForge Protection Time-Current Characteristic Report</h1>"
            f"<p><b>Project:</b> {html_escape(self._curve_export_scope[0])}</p>"
            f"<p><b>Activation generation:</b> {self._curve_export_scope[1]}</p>"
            f"<p><b>Selected Protection fault scenario:</b> {html_escape(scenario_id)}</p>"
            f"<p><b>Study ID:</b> {html_escape(study_id)}. <b>Source revision:</b> {html_escape(source_revision)}</p>"
            "<p><b>Current unit:</b> A. <b>Operating-time unit:</b> s. "
            "<b>Axes:</b> base-10 logarithmic.</p>"
            "<p><b>Curve authority:</b> canonical Application Protection TCC read models or the explicitly selected, registered plugin provider. "
            "Provider tolerance bounds and source evidence are shown only when returned by that provider. No CT scaling or unsupported device-family characteristic is inferred.</p>"
            "<p><b>Engineer / issue date:</b> not supplied by the current TCC read model.</p>"
            "<h2>Immutable curve sample schedule</h2><table><thead><tr>"
            "<th>Function element</th><th>Curve</th><th>Current multiple</th>"
            "<th>Current (A)</th><th>Operating time (s)</th>"
            "<th>Minimum time (s)</th><th>Maximum time (s)</th></tr></thead>"
            f"<tbody>{rows}</tbody></table>"
            "<h2>Study coordination grading</h2><table><thead><tr>"
            "<th>Downstream function</th><th>Current (A)</th><th>Operating time (s)</th>"
            "<th>Upstream function</th><th>Current (A)</th><th>Operating time (s)</th>"
            "<th>Breaker clearing (s)</th><th>Available CTI (s)</th><th>Required CTI (s)</th>"
            "<th>Nominal grade</th><th>Tolerance grade</th><th>Reason</th><th>Tolerance reason</th>"
            f"</tr></thead><tbody>{grade_rows}</tbody></table></body></html>"
        )
        try:
            with open(filename, "w", encoding="utf-8", newline="") as stream:
                stream.write(document)
        except OSError as exc:
            self._summary.setText(f"TCC report export failed: {type(exc).__name__}: {exc}")
            return
        self._summary.setText(
            f"Exported TCC HTML report with {len(self._curve_export_rows)} sample rows and project/activation provenance."
        )

    def _zoom_axes(self, factor: float) -> None:
        if self._disposed or not isfinite(float(factor)) or factor <= 0.0:
            return
        for axis in (self._chart_x_axis, self._chart_y_axis):
            minimum = float(axis.min())
            maximum = float(axis.max())
            if minimum <= 0.0 or maximum <= minimum:
                continue
            centre = sqrt(minimum * maximum)
            half_log_span = 0.5 * (maximum / minimum) ** 0.5
            span = half_log_span * float(factor)
            axis.setRange(centre / span, centre * span)

    def _select_curve_identity(self, relay_id: str, *, sld_identity: str | None = None) -> None:
        if self._disposed or self._selection_manager is None:
            return
        if not isinstance(relay_id, str) or not relay_id.strip():
            return
        relay_identity = relay_id.strip()
        equipment_identity = (
            sld_identity.strip()
            if isinstance(sld_identity, str) and sld_identity.strip()
            else relay_identity
        )
        if equipment_identity != relay_identity:
            self._selection_manager.select_linked_identities({
                self._selection_manager.NODE: equipment_identity,
                self._selection_manager.PROTECTION: relay_identity,
            })
        else:
            self._selection_manager.select_across_domains(
                relay_identity,
                domains=(self._selection_manager.NODE, self._selection_manager.PROTECTION),
            )

    def _clear_curve_controls(self) -> None:
        while self._curve_controls_layout.count():
            item = self._curve_controls_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._curve_series.clear()
        self._envelope_series.clear()

    def _export_samples_csv(self) -> None:
        if self._disposed or not self._curve_export_rows or self._curve_export_scope is None:
            self._summary.setText("No current TCC samples are available to export.")
            return
        if _active_project_scope(self._application) != self._curve_export_scope:
            self._summary.setText("TCC export refused: the active project or activation changed.")
            return
        filename, _selected_filter = QFileDialog.getSaveFileName(
            self,
            "Export TCC sample schedule",
            "protection_tcc_samples.csv",
            "CSV files (*.csv)",
        )
        if not filename:
            return
        try:
            with open(filename, "w", encoding="utf-8", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(("project_id", self._curve_export_scope[0]))
                writer.writerow(("activation_generation", self._curve_export_scope[1]))
                writer.writerow((
                    "function_element", "curve", "current_multiple", "current_a",
                    "operating_time_s", "minimum_operating_time_s", "maximum_operating_time_s",
                ))
                writer.writerows(self._curve_export_rows)
        except (OSError, csv.Error) as exc:
            self._summary.setText(f"TCC CSV export failed: {type(exc).__name__}: {exc}")
            return
        self._summary.setText(
            f"Exported {len(self._curve_export_rows)} immutable TCC samples with project and activation provenance."
        )

    def dispose(self) -> None:
        """Release the exact borrowed selection subscription; retain failures for retry."""
        if (
            self._disposed
            and self._selection_manager is None
            and self._selection_changed_signal is None
            and self._application is None
        ):
            return
        self._disposed = True
        signal = self._selection_changed_signal
        disconnect = getattr(signal, "disconnect", None)
        if callable(disconnect):
            try:
                disconnect(self._selection_changed_callback)
            except (RuntimeError, TypeError):
                # Qt reports these when the sender/connection is already gone.
                # Other failures are allowed to escape so the owning
                # ProtectionWorkspace can retain and retry this cleanup step.
                pass
        self._selection_changed_signal = None
        self._selection_manager = None
        self._application = None

    def refresh(self) -> None:
        if self._disposed:
            return
        self._table.setRowCount(0)
        self._chart.removeAllSeries()
        self._clear_curve_controls()
        self._edit_selector.clear()
        self._edit_button.setEnabled(False)
        self._annotation_series: list[QLineSeries] = []
        self._curve_export_rows = []
        self._curve_export_scope = None
        self._envelope_series = []
        self._refresh_provider_choices()
        selected_provider_id = self._provider_selector.currentData()
        project_scope = _active_project_scope(self._application)
        if project_scope is None:
            self._summary.setText("No active project; Protection TCC results are unavailable.")
            return
        self._refresh_scenario_choices(project_scope)
        selected_protection_ids = tuple(
            str(item).split(":", 1)[0].strip()
            for item in self._selection_manager.get_selected_ids(domain=self._selection_manager.PROTECTION)
            if str(item).split(":", 1)[0].strip()
        )
        selected_node_ids = tuple(
            str(item).strip()
            for item in self._selection_manager.get_selected_ids(domain=self._selection_manager.NODE)
            if str(item).strip()
        )
        selected = tuple(dict.fromkeys((*selected_protection_ids, *selected_node_ids)))
        if not selected:
            if _active_project_scope(self._application) == project_scope:
                self._summary.setText("Select a relay or its explicitly associated SLD trip device to view TCC curves.")
            return
        try:
            protection = self._application.read_protection()
            relay_by_id = {str(item.object_id): item for item in protection.relays}
            configuration_reader = getattr(self._application, "read_protection_function_configurations", None)
            configurations = tuple(configuration_reader()) if callable(configuration_reader) else ()
            configuration_by_id = {str(item.element_id): item for item in configurations}
            selected_relay_candidates = [
                str(item).split(":", 1)[0].strip()
                for item in selected_protection_ids
                if str(item).split(":", 1)[0].strip() in relay_by_id
            ]
            explicit_trip_types = {"breaker", "switch", "disconnector", "fuse", "motor"}
            for configuration in configurations:
                if (
                    configuration.action_target_type in explicit_trip_types
                    and configuration.action_target_id in selected_node_ids
                    and str(configuration.relay_id) in relay_by_id
                ):
                    selected_relay_candidates.append(str(configuration.relay_id))
            # A node whose identity is exactly the relay identity is a valid
            # direct match; no name, topology-neighbour or fuzzy mapping is used.
            selected_relay_candidates.extend(
                identity for identity in selected_node_ids if identity in relay_by_id
            )
            selected_relay_ids = tuple(dict.fromkeys(selected_relay_candidates))
            selected_relays = tuple(relay_by_id[relay_id] for relay_id in selected_relay_ids)
            curve_read_models = tuple(
                (relay_id, curve_model)
                for relay_id in selected_relay_ids
                if relay_id in relay_by_id
                for curve_model in self._application.read_protection_tcc_curves(
                    relay_id=relay_id
                )
            )
        except (AttributeError, RuntimeError, TypeError, ValueError):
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

        for relay_id, curve_read_model in curve_read_models:
            code = str(curve_read_model.function_code).strip().upper()
            if code in {"51", "51N"}:
                self._edit_selector.addItem(
                    f"{relay_id} · ANSI {code} · {curve_read_model.element_id}",
                    str(curve_read_model.element_id),
                )
        self._edit_button.setEnabled(self._edit_selector.count() > 0)

        rows: list[tuple[str, str, str, str, str]] = []
        chart_points: dict[str, list[tuple[float, float]]] = {}
        curve_labels: dict[str, str] = {}
        curve_sld_targets: dict[str, str] = {}
        pickup_annotations: list[tuple[str, str, float]] = []
        provider_bands: dict[str, tuple[Any, ...]] = {}
        notices: list[str] = []
        if selected_provider_id:
            notices.append(f"Selected TCC provider: {selected_provider_id}.")
        if self._scenario_read_diagnostic:
            notices.append(self._scenario_read_diagnostic)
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
            configuration = configuration_by_id.get(str(curve_read_model.element_id))
            provider_result = None
            if selected_provider_id:
                try:
                    provider_result = self._calculate_provider_characteristic(
                        str(selected_provider_id), relay_id, curve_read_model, model,
                        project_scope, configuration,
                    )
                except Exception as exc:
                    notices.append(
                        f"{curve_read_model.element_id}: provider {selected_provider_id} refused the request "
                        f"({type(exc).__name__}: {exc}); no built-in curve was substituted."
                    )
                    continue
            curve_label = (
                f"{model.curve_standard} {model.curve} · pickup {model.pickup:.6g} A "
                f"· TMS/TD {model.time_dial:.6g}"
                + (f" · provider {provider_result.provider_id} v{provider_result.provider_version}" if provider_result is not None else "")
                + (f" · evidence {', '.join(provider_result.source_evidence_ids)}" if provider_result is not None and provider_result.source_evidence_ids else "")
            )
            element_id = f"{relay_id}/{curve_read_model.element_id}"
            chart_points[element_id] = []
            target_type = str(getattr(configuration, "action_target_type", "") or "").strip().lower()
            target_id = getattr(configuration, "action_target_id", None)
            curve_sld_targets[element_id] = (
                str(target_id).strip()
                if target_type in {"breaker", "switch", "disconnector", "fuse", "motor"}
                and isinstance(target_id, str) and target_id.strip()
                else relay_id
            )
            curve_labels[element_id] = (
                f"{relay_id} · {code} · {model.curve_standard} {model.curve}"
            )
            if isfinite(float(model.pickup)) and float(model.pickup) > 0.0:
                pickup_annotations.append((element_id, code, float(model.pickup)))
            if curve_sld_targets[element_id] == relay_id:
                notices.append(
                    f"{curve_read_model.element_id}: no explicit SLD trip-device association; linked selection requires exact shared identity."
                )
            band_by_current: dict[float, Any] = {}
            if provider_result is None:
                samples = tuple(
                    (float(point.multiple), float(point.current), float(point.time))
                    for point in model.points
                )
            else:
                samples = tuple(
                    (float(point.current_a) / float(model.pickup), float(point.current_a), float(point.operating_time_s))
                    for point in provider_result.points
                )
                if provider_result.operating_band:
                    provider_bands[element_id] = tuple(provider_result.operating_band)
                    band_by_current = {
                        float(band.current_a): band for band in provider_result.operating_band
                    }
                else:
                    notices.append(
                        f"{curve_read_model.element_id}: selected provider supplied no tolerance envelope."
                    )
            for multiple, current_a, operating_time_s in samples:
                band = band_by_current.get(current_a)
                minimum_time = f"{float(band.minimum_time_s):.6g}" if band is not None else "—"
                maximum_time = f"{float(band.maximum_time_s):.6g}" if band is not None else "—"
                rows.append((
                    element_id, curve_label, f"{multiple:.4g}", f"{current_a:.6g}",
                    "∞" if operating_time_s == float("inf") else f"{operating_time_s:.6g}",
                    minimum_time, maximum_time,
                ))
                if (
                    isfinite(current_a) and isfinite(operating_time_s)
                    and current_a > 0.0 and operating_time_s > 0.0
                ):
                    chart_points[element_id].append((current_a, operating_time_s))
        self._table.setRowCount(len(rows))
        self._clear_curve_controls()
        self._curve_export_rows = list(rows)
        self._curve_export_scope = project_scope
        series_by_element: dict[str, QLineSeries] = {}
        chart_x: list[float] = []
        chart_y: list[float] = []
        for row, values in enumerate(rows):
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    relay_identity = value.split("/", 1)[0]
                    item.setData(Qt.ItemDataRole.UserRole, relay_identity)
                    item.setData(
                        Qt.ItemDataRole.UserRole + 1,
                        curve_sld_targets.get(value, relay_identity),
                    )
                self._table.setItem(row, column, item)
        for element_id, bands in provider_bands.items():
            lower = QLineSeries()
            upper = QLineSeries()
            valid_bands = tuple(
                band for band in bands
                if isfinite(float(band.current_a))
                and isfinite(float(band.minimum_time_s))
                and isfinite(float(band.maximum_time_s))
                and float(band.current_a) > 0.0
                and float(band.minimum_time_s) > 0.0
                and float(band.maximum_time_s) >= float(band.minimum_time_s)
            )
            if len(valid_bands) < 2:
                notices.append(f"{element_id}: tolerance envelope has fewer than two valid aligned samples and was withheld.")
                continue
            for band in valid_bands:
                lower.append(float(band.current_a), float(band.minimum_time_s))
                upper.append(float(band.current_a), float(band.maximum_time_s))
                chart_x.append(float(band.current_a))
                chart_y.extend((float(band.minimum_time_s), float(band.maximum_time_s)))
            envelope = QAreaSeries(upper, lower)
            envelope.setName(f"{element_id} · provider operating-time tolerance envelope")
            envelope.setOpacity(0.22)
            self._chart.addSeries(envelope)
            envelope.attachAxis(self._chart_x_axis)
            envelope.attachAxis(self._chart_y_axis)
            self._envelope_series.append(envelope)
        for element_id, points in chart_points.items():
            if not points:
                continue
            series = QLineSeries()
            series.setName(f"{element_id} · {curve_labels.get(element_id, 'TCC')}")
            series_by_element[element_id] = series
            self._curve_series[element_id] = series
            self._chart.addSeries(series)
            series.attachAxis(self._chart_x_axis)
            series.attachAxis(self._chart_y_axis)
            relay_identity = element_id.split("/", 1)[0]
            sld_identity = curve_sld_targets.get(element_id, relay_identity)
            series.clicked.connect(
                lambda _point, identity=relay_identity, equipment=sld_identity:
                    self._select_curve_identity(identity, sld_identity=equipment)
            )
            visibility = QCheckBox(curve_labels.get(element_id, element_id), self._curve_controls)
            visibility.setChecked(True)
            visibility.setAccessibleName(f"Show TCC curve {element_id}")
            visibility.setAccessibleDescription(
                f"Show or hide the curve for Protection relay {relay_identity}, function {element_id.split('/', 1)[-1]}."
            )
            visibility.toggled.connect(series.setVisible)
            self._curve_controls_layout.addWidget(visibility)
            for current_a, operating_time_s in points:
                # Preserve physical units in the series; QLogValueAxis performs
                # logarithmic scaling and formats ticks as amperes/seconds.
                series.append(current_a, operating_time_s)
                chart_x.append(current_a)
                chart_y.append(operating_time_s)
        scenario_points = self._scenario_operating_points()
        for _label, current_a, operating_time_s in scenario_points:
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
            # Pickup annotations are vertical reference lines, not calculated
            # operating points. Their source is the configured relay pickup.
            for element_id, code, pickup_a in pickup_annotations:
                annotation = QLineSeries()
                annotation.setName(f"{element_id} · {code} pickup {pickup_a:.6g} A")
                annotation.append(pickup_a, y_min / 1.15)
                annotation.append(pickup_a, y_max * 1.15 if y_max > y_min else y_max * 1.5)
                self._chart.addSeries(annotation)
                annotation.attachAxis(self._chart_x_axis)
                annotation.attachAxis(self._chart_y_axis)
                self._annotation_series.append(annotation)
            for label, current_a, operating_time_s in scenario_points:
                marker = QLineSeries()
                marker.setName(f"Study operating point · {label}")
                marker.append(current_a * 0.97, operating_time_s)
                marker.append(current_a, operating_time_s * 1.03)
                marker.append(current_a * 1.03, operating_time_s)
                marker.append(current_a, operating_time_s * 0.97)
                marker.append(current_a * 0.97, operating_time_s)
                self._chart.addSeries(marker)
                marker.attachAxis(self._chart_x_axis)
                marker.attachAxis(self._chart_y_axis)
                self._annotation_series.append(marker)
            self._set_annotations_visible(self._annotations_checkbox.isChecked())
            self._set_envelopes_visible(self._envelopes_checkbox.isChecked())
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
        selected_scenario = self._selected_scenario()
        if selected_scenario is not None:
            scenario_id = str(getattr(selected_scenario, "scenario_id", ""))
            scenario_report = getattr(selected_scenario, "coordination_report", None)
            grades = tuple(getattr(scenario_report, "grades", ()) or ())
            summary += (
                f"\nSelected fault scenario: {scenario_id}. "
                f"Study-provided coordination grades: {len(grades)}. "
                "Operating-point markers are shown only where the completed study supplied finite positive current and time values."
            )
        summary += (
            "\nDevice-family provider coverage: IEC/IEEE inverse-time relay functions are sourced from the canonical Protection Application projection unless an explicitly selected registered plugin provider is shown in the curve legend. "
            "Fuse, breaker/trip-unit, recloser, motor and transformer device curves are not synthesized here; they require validated provider data and remain unavailable unless an authoritative provider supplies them."
        )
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
        self._disposed = False
        self._in_progress_study_ids: set[str] = set()
        self._provider_envelope_series: list[QAreaSeries] = []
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
        self._provider_selector = QComboBox(self)
        self._provider_selector.setObjectName("ProtectionCoordinationTCCProviderSelector")
        self._provider_selector.setAccessibleName("TCC coordination provider")
        self._provider_selector.setAccessibleDescription(
            "Choose an explicitly registered provider for the multi-device Protection Study TCC projection. No synthetic provider is used."
        )
        layout.addWidget(self._provider_selector)
        self._provider_selector.currentIndexChanged.connect(self.refresh)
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
        if self._disposed:
            return
        key = str(study_id).strip()
        if not key:
            return
        if in_progress:
            self._in_progress_study_ids.add(key)
        else:
            self._in_progress_study_ids.discard(key)

    def clear_in_progress(self) -> None:
        """Clear execution markers; the owning workspace performs one refresh."""
        if self._disposed:
            return
        self._in_progress_study_ids.clear()

    def refresh(self) -> None:
        if self._disposed:
            return
        self._refresh_provider_choices()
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
        except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
            if _active_project_scope(self._application) == project_scope:
                message = f"Protection Study results unavailable: {type(exc).__name__}: {exc}"
                self._summary.setText(message)
                self._tcc_summary.setText("TCC provider coordination unavailable: " + message)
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

    def _refresh_provider_choices(self) -> None:
        """Refresh registered providers without silently choosing among them."""
        current = self._provider_selector.currentData()
        choices: list[tuple[str, str]] = []
        registry = getattr(self._application, "tcc_provider_registry", None)
        try:
            from core.protection.tcc_provider_contract import TCCDeviceFamily
            descriptors = registry.descriptors() if registry is not None else ()
            for descriptor in descriptors:
                if descriptor.available and TCCDeviceFamily.OVERCURRENT_RELAY in descriptor.supported_families:
                    choices.append((
                        f"{descriptor.plugin_id} · {descriptor.provider_id} v{descriptor.provider_version}",
                        descriptor.provider_id,
                    ))
        except (AttributeError, RuntimeError, TypeError, ValueError):
            choices = []
        self._provider_selector.blockSignals(True)
        self._provider_selector.clear()
        self._provider_selector.addItem("Select registered TCC provider…", None)
        for label, provider_id in sorted(choices, key=lambda item: item[1]):
            self._provider_selector.addItem(label, provider_id)
        index = self._provider_selector.findData(current)
        self._provider_selector.setCurrentIndex(index if index >= 0 else 0)
        self._provider_selector.blockSignals(False)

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
        provider_id = self._provider_selector.currentData()
        if not isinstance(provider_id, str) or not provider_id.strip():
            self._tcc_summary.setText(
                "Select an available registered TCC provider to calculate provider-backed multi-device curves. "
                "No built-in or manufacturer characteristic is fabricated."
            )
            return
        registry = getattr(self._application, "tcc_provider_registry", None)
        if registry is None:
            self._tcc_summary.setText("Application TCC provider registry is unavailable.")
            return
        try:
            import hashlib
            from core.application.tcc_coordination import TCCDeviceCurve
            from core.protection.tcc_provider_contract import (
                TCCCharacteristicRequest, TCCDeviceFamily, TCCScalarInput, TCCTextInput,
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
                configuration = configuration_by_id.get(str(item.element_id))
                target_type = str(getattr(configuration, "action_target_type", "") or "").strip().lower()
                target_id = getattr(configuration, "action_target_id", None)
                has_sld_target = (
                    target_type in {"breaker", "switch", "disconnector", "fuse", "motor"}
                    and isinstance(target_id, str) and bool(target_id.strip())
                )
                device_id = str(item.relay_id)
                fingerprint = "|".join((
                    project_scope[0], str(project_scope[1]), device_id, str(item.element_id),
                    str(item.function_code), target_type, str(target_id or ""),
                    str(model.curve_standard), str(model.curve),
                    format(float(model.pickup), ".17g"), format(float(model.time_dial), ".17g"),
                ))
                attributes = (
                    TCCTextInput("protection_function_id", str(item.element_id)),
                    TCCTextInput("ansi_function_code", str(item.function_code)),
                    TCCTextInput("curve_standard", str(model.curve_standard)),
                    TCCTextInput("curve_family", str(model.curve)),
                ) + ((TCCTextInput("sld_equipment_id", target_id.strip()), TCCTextInput("sld_action_target_type", target_type)) if has_sld_target else ())
                request = TCCCharacteristicRequest(
                    device_id=device_id,
                    project_id=project_scope[0],
                    configuration_revision=hashlib.sha256(fingerprint.encode("utf-8")).hexdigest(),
                    device_family=TCCDeviceFamily.OVERCURRENT_RELAY,
                    inputs=(
                        TCCScalarInput("pickup_current", float(model.pickup), "A"),
                        TCCScalarInput("time_dial", float(model.time_dial), "1"),
                    ),
                    attributes=attributes,
                )
                try:
                    characteristic = registry.calculate(request, provider_id=provider_id)
                except Exception as exc:
                    refused.append(
                        f"{device_id}/{item.element_id}: provider {provider_id} refused the request "
                        f"({type(exc).__name__}: {exc})."
                    )
                    continue
                breaker_id = (
                    target_id.strip()
                    if target_type in {"breaker", "circuit_breaker", "circuit-breaker"}
                    and isinstance(target_id, str) and target_id.strip()
                    else None
                )
                curves.append(TCCDeviceCurve(
                    device_id=device_id,
                    device_family=TCCDeviceFamily.OVERCURRENT_RELAY,
                    characteristic=characteristic,
                    function_id=str(item.element_id),
                    breaker_id=breaker_id,
                    equipment_id=target_id.strip() if has_sld_target else None,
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
                f"No validated curves were returned by provider {provider_id}; TCC coordination fails closed. "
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
            bands = tuple(getattr(curve.characteristic, "operating_band", ()) or ())
            valid_bands = tuple(
                band for band in bands
                if isfinite(float(band.current_a))
                and isfinite(float(band.minimum_time_s))
                and isfinite(float(band.maximum_time_s))
                and float(band.current_a) > 0.0
                and float(band.minimum_time_s) > 0.0
                and float(band.maximum_time_s) >= float(band.minimum_time_s)
            )
            if len(valid_bands) >= 2:
                lower = QLineSeries()
                upper = QLineSeries()
                for band in valid_bands:
                    x_value = log10(float(band.current_a))
                    lower.append(x_value, log10(float(band.minimum_time_s)))
                    upper.append(x_value, log10(float(band.maximum_time_s)))
                    x_values.append(x_value)
                    y_values.extend((log10(float(band.minimum_time_s)), log10(float(band.maximum_time_s))))
                envelope = QAreaSeries(upper, lower)
                envelope.setName(f"{study_label} · {curve.device_id} · provider tolerance envelope")
                envelope.setOpacity(0.22)
                self._plot.addSeries(envelope)
                envelope.attachAxis(self._plot_x_axis)
                envelope.attachAxis(self._plot_y_axis)
                self._provider_envelope_series.append(envelope)
            series = QLineSeries()
            evidence_ids = tuple(getattr(curve.characteristic, "source_evidence_ids", ()) or ())
            evidence_label = f" · evidence {', '.join(evidence_ids)}" if evidence_ids else " · source evidence not supplied"
            equipment_label = f" · SLD equipment {curve.equipment_id}" if curve.equipment_id else " · SLD equipment association unavailable"
            series.setName(
                f"{study_label} · TCC {curve.device_id} · "
                f"{curve.characteristic.standard} {curve.characteristic.characteristic_id}"
                + equipment_label + evidence_label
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
        self._provider_envelope_series.clear()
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


    def dispose(self) -> None:
        """Fence stale refreshes and release the borrowed Application reference."""
        if self._disposed:
            return
        self._disposed = True
        self._in_progress_study_ids.clear()
        self._application = None


class ProtectionAnalysisCoveragePanel(QGroupBox):
    """Expose analysis capability and explicit model boundaries to engineers."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Protection Analysis Coverage", parent)
        self._disposed = False
        self._label = QLabel(self)
        self._label.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.addWidget(self._label)
        self.refresh()

    def refresh(self) -> None:
        if self._disposed:
            return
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


    def dispose(self) -> None:
        """Prevent future refresh work after workspace teardown begins."""
        self._disposed = True


__all__ = [
    "ProtectionFunctionCatalogPanel",
    "ProtectionTCCPanel",
    "ProtectionAnalysisCoveragePanel",
    "ProtectionCoordinationStudyPanel",
]
