# ============================================================
# GridForge V2 — Dedicated Transformer Configuration Editor
# ============================================================

"""Engineer-facing Transformer configuration surface.

The widget owns only staged presentation values. All accepted edits are
translated to an immutable Application intent and committed through the
existing Application command pipeline.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from dataclasses import fields, is_dataclass
from enum import Enum
from typing import Any

from ui.core.qt import (
    QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QPlainTextEdit, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, Qt,
)
from ui.projection.projection_state import ProjectionState, is_projection_target_current, projection_target_scope
from .engineering_parameter_editor import (
    EngineeringConfigurationIntent,
    EngineeringParameterEditor,
)


def _json_value(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, complex):
        return [value.real, value.imag]
    if isinstance(value, Mapping):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json_value(item) for item in value]
    if is_dataclass(value) and not isinstance(value, type):
        return {item.name: _json_value(getattr(value, item.name)) for item in fields(value)}
    return value


def _json_text(value: Any) -> str:
    if value is None:
        return ""
    return json.dumps(_json_value(value), separators=(",", ":"), sort_keys=True)


def _control_text(control: Any) -> str:
    return control.toPlainText() if isinstance(control, QPlainTextEdit) else control.text()


def _set_control_text(control: Any, value: str) -> None:
    if isinstance(control, QPlainTextEdit):
        control.setPlainText(value)
    else:
        control.setText(value)


def _parse_json(control: Any, field: str, *, blank: Any = None) -> Any:
    raw = _control_text(control).strip()
    if not raw:
        return blank
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{field} must contain valid JSON: {exc.msg}.") from exc


def _validate_terminal_admittance_matrix(matrix: Any, labels: tuple[str, ...]) -> list[list[list[float]]]:
    """Validate imported/entered SI terminal admittance data before submission."""
    if not isinstance(matrix, (tuple, list)) or len(matrix) != len(labels):
        raise ValueError("Matrix dimensions must match the complete ordered HV/LV terminal inventory.")
    normalized: list[list[list[float]]] = []
    for row_index, row in enumerate(matrix):
        if not isinstance(row, (tuple, list)) or len(row) != len(labels):
            raise ValueError(f"Matrix row {row_index + 1} must contain exactly {len(labels)} terminal values.")
        cells: list[list[float]] = []
        for column_index, cell in enumerate(row):
            if isinstance(cell, Mapping) and set(cell) == {"real", "imag"}:
                parts = (cell["real"], cell["imag"])
            elif isinstance(cell, (tuple, list)) and len(cell) == 2:
                parts = cell
            else:
                parts = (cell, 0.0)
            try:
                real, imag = float(parts[0]), float(parts[1])
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError(f"Matrix cell {labels[row_index]} × {labels[column_index]} must be a real or [real, imag] Siemens value.") from exc
            if not math.isfinite(real) or not math.isfinite(imag):
                raise ValueError(f"Matrix cell {labels[row_index]} × {labels[column_index]} must be finite.")
            cells.append([real, imag])
        normalized.append(cells)

    import numpy as np
    values = np.asarray([[complex(real, imag) for real, imag in row] for row in normalized], dtype=complex)
    matrix_scale = max(float(np.max(np.abs(values))), float(np.finfo(float).tiny))
    if not np.allclose(values, values.T, rtol=1e-9, atol=1e-12 * matrix_scale):
        raise ValueError("Terminal admittance matrix is not reciprocal: Y must equal its transpose in the declared terminal order.")
    conductance = (values.real + values.real.T) * 0.5
    eigenvalues = np.linalg.eigvalsh(conductance)
    conductance_scale = max(float(np.max(np.abs(eigenvalues))), float(np.finfo(float).tiny))
    if float(np.min(eigenvalues)) < -1e-10 * conductance_scale:
        raise ValueError("Terminal admittance matrix is not passive: its symmetric conductance part must be positive semidefinite.")
    return normalized


def _parse_optional_complex(control: Any, field: str) -> Any:
    value = _parse_json(control, field)
    if value is None:
        return None
    if isinstance(value, dict) and set(value) == {"real", "imag"}:
        return {"real": float(value["real"]), "imag": float(value["imag"])}
    if isinstance(value, list) and len(value) == 2:
        return [float(value[0]), float(value[1])]
    raise ValueError(f"{field} must be blank or a JSON [real, imag] pair.")


class TransformerConfigurationEditor(QWidget):
    """Staged winding, test-evidence and multiport editor for one Transformer."""

    _TEXT_FIELDS = (
        "hv_winding_connection", "lv_winding_connection",
        "hv_terminal_role", "lv_terminal_role",
        "hv_neutral_terminal_role", "lv_neutral_terminal_role",
        "hv_neutral_grounding_impedance_ohm", "lv_neutral_grounding_impedance_ohm",
        "hv_neutral_earth_return_impedance_ohm", "lv_neutral_earth_return_impedance_ohm",
        "hv_phase_roles", "lv_phase_roles", "core_construction",
        "impedance_reference_winding", "zero_sequence_test_basis",
        "zero_sequence_resistance_ohm", "zero_sequence_reactance_ohm",
        "vector_group_configuration", "zero_sequence_test_configuration",
        "zero_sequence_two_winding_test_data",
        "phase_domain_terminal_admittance_siemens",
        "zero_sequence_multiport_evidence", "phase_domain_delta_loop_states",
        "phase_domain_multiport_tap_ratio", "phase_domain_multiport_phase_shift_rad",
    )

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("TransformerConfigurationEditor")
        self._target: ProjectionState | None = None
        self._target_scope: tuple[str, int, str] | None = None
        self._editor: EngineeringParameterEditor | None = None
        self._controls: dict[str, Any] = {}
        self._status = QLabel("Select a committed Transformer to configure winding and multiport data.", self)
        self._status.setWordWrap(True)
        self.setAccessibleName("Transformer engineering configuration editor")
        self.setAccessibleDescription("Stage transformer winding construction, neutral grounding, zero-sequence test evidence and externally supplied terminal-admittance multiport data.")
        self._status.setAccessibleName("Transformer configuration status")
        self._status.setAccessibleDescription("Reports staged-edit validation and Application command outcomes for the selected Transformer.")
        self._status.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 8, 0, 8)

        winding_group = QGroupBox("Winding construction and zero-sequence tests", self)
        winding_group.setAccessibleName("Transformer winding and zero-sequence configuration")
        winding_group.setAccessibleDescription("Edit HV/LV winding connections, phase and neutral terminal roles, grounding impedance, vector group and zero-sequence test evidence.")
        winding_form = QFormLayout(winding_group)
        for field, label, hint in (
            ("hv_winding_connection", "HV winding connection", "Core winding-connection value"),
            ("lv_winding_connection", "LV winding connection", "Core winding-connection value"),
            ("hv_terminal_role", "HV terminal role", "SLD terminal role"),
            ("lv_terminal_role", "LV terminal role", "SLD terminal role"),
            ("hv_neutral_terminal_role", "HV neutral terminal role", "Blank when no neutral terminal is declared"),
            ("lv_neutral_terminal_role", "LV neutral terminal role", "Blank when no neutral terminal is declared"),
            ("hv_phase_roles", "HV ordered phase roles", 'JSON array, e.g. ["A","B","C"]'),
            ("lv_phase_roles", "LV ordered phase roles", 'JSON array, e.g. ["A","B","C"]'),
            ("hv_neutral_grounding_impedance_ohm", "HV neutral grounding impedance (ohm)", "JSON [real, imag]"),
            ("lv_neutral_grounding_impedance_ohm", "LV neutral grounding impedance (ohm)", "JSON [real, imag]"),
            ("hv_neutral_earth_return_impedance_ohm", "HV neutral earth-return impedance (ohm)", "JSON [real, imag] or null"),
            ("lv_neutral_earth_return_impedance_ohm", "LV neutral earth-return impedance (ohm)", "JSON [real, imag] or null"),
            ("core_construction", "Core construction", "THREE_LIMB, FIVE_LIMB or SHELL_FORM"),
            ("impedance_reference_winding", "Impedance reference winding", "HV or LV"),
            ("zero_sequence_test_basis", "Zero-sequence test basis", "Manufacturer/test basis identifier"),
            ("zero_sequence_resistance_ohm", "Zero-sequence resistance (ohm)", "Measured/test value"),
            ("zero_sequence_reactance_ohm", "Zero-sequence reactance (ohm)", "Measured/test value"),
            ("vector_group_configuration", "Vector-group contract", "JSON object with connection, clock_number and polarity declarations"),
            ("zero_sequence_test_configuration", "Zero-sequence test contract", "JSON object with energized_winding and test conditions"),
            ("zero_sequence_two_winding_test_data", "Two-winding test data", "JSON object matching the typed test-data contract"),
        ):
            control = QPlainTextEdit(winding_group) if field in {"hv_phase_roles", "lv_phase_roles", "vector_group_configuration", "zero_sequence_test_configuration", "zero_sequence_two_winding_test_data"} else QLineEdit(winding_group)
            control.setPlaceholderText(hint)
            control.setAccessibleName(label)
            control.setAccessibleDescription(f"Transformer engineering parameter {field}. {hint} Values are staged locally and validated by the Application/Core boundary when applied.")
            control.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            if isinstance(control, QPlainTextEdit):
                control.setMinimumHeight(88)
                control.setMaximumHeight(150)
                control.setToolTip(hint + " Enter structured JSON; the field scrolls independently.")
            self._controls[field] = control
            winding_form.addRow(label, control)
        root.addWidget(winding_group)

        multiport_group = QGroupBox("Externally supplied terminal-admittance multiport", self)
        multiport_group.setAccessibleName("Transformer terminal-admittance multiport")
        multiport_group.setAccessibleDescription("Inspect and stage externally supplied SI terminal-admittance matrix and supporting manufacturer/test evidence.")
        multiport_form = QFormLayout(multiport_group)
        self._matrix_table = QTableWidget(multiport_group)
        self._matrix_table.setAccessibleName("Ordered transformer terminal-admittance matrix")
        self._matrix_table.setAccessibleDescription("Displays the terminal-ordered complex admittance matrix in Siemens; it is not synthesized from scalar impedance or vector-group labels.")
        self._matrix_table.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._matrix_table.setObjectName("TransformerTerminalAdmittanceMatrix")
        self._matrix_grid_button = QPushButton("Build / load ordered terminal matrix grid", multiport_group)
        self._matrix_grid_button.setAccessibleName("Build or load ordered terminal matrix grid")
        self._matrix_grid_button.setAccessibleDescription("Create or load the matrix grid using the selected Transformer's authoritative ordered terminal inventory.")
        self._matrix_grid_button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._matrix_grid_button.clicked.connect(self._on_build_matrix_grid)
        multiport_form.addRow("Ordered terminal matrix", self._matrix_grid_button)
        multiport_form.addRow("Admittance matrix (S)", self._matrix_table)
        for field, label, hint in (
            ("phase_domain_terminal_admittance_siemens", "Terminal admittance matrix (S)", 'Import JSON envelope: {"units":"S","terminal_order":["HV:A",...],"values":[[ [real,imag],... ],...] }'),
            ("zero_sequence_multiport_evidence", "Manufacturer / test evidence", 'JSON object: {"core_zero_sequence_test_reference":"...","delta_circulating_test_references":{"HV":"..."} }'),
            ("phase_domain_delta_loop_states", "Internal delta-loop states", "JSON array of explicit loop-state records; not external terminal currents"),
            ("phase_domain_multiport_tap_ratio", "Matrix tap-ratio snapshot", "Numeric ratio used when the matrix was supplied"),
            ("phase_domain_multiport_phase_shift_rad", "Matrix phase-shift snapshot (rad)", "Numeric phase shift used when the matrix was supplied"),
        ):
            control = QPlainTextEdit(multiport_group) if field in {"phase_domain_terminal_admittance_siemens", "zero_sequence_multiport_evidence", "phase_domain_delta_loop_states"} else QLineEdit(multiport_group)
            control.setPlaceholderText(hint)
            control.setAccessibleName(label)
            control.setAccessibleDescription(f"Transformer multiport engineering parameter {field}. {hint} Values are staged locally and validated by the Application/Core boundary when applied.")
            control.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            control.setToolTip(hint)
            if isinstance(control, QPlainTextEdit):
                control.setMinimumHeight(104 if field == "phase_domain_terminal_admittance_siemens" else 88)
                control.setMaximumHeight(180 if field == "phase_domain_terminal_admittance_siemens" else 150)
                control.setToolTip(hint + " Enter structured JSON; the field scrolls independently.")
            self._controls[field] = control
            multiport_form.addRow(label, control)
        root.addWidget(multiport_group)

        note = QLabel(
            "Matrix data is explicit manufacturer/test input; it is never synthesized from scalar r/x or vector-group labels. "
            "Use SIEMENS for matrix values. Core/Application validation remains authoritative for terminal ordering, "
            "dimensions, grounding, topology and evidence fingerprints.",
            self,
        )
        note.setWordWrap(True)
        note.setAccessibleName("Transformer multiport engineering data guidance")
        note.setAccessibleDescription("Manufacturer/test input is authoritative; matrix units are Siemens and Core/Application validation governs terminal ordering, dimensions, grounding, topology and evidence fingerprints.")
        root.addWidget(note)

        actions = QHBoxLayout()
        self._apply_winding = QPushButton("Apply Winding / Test Configuration", self)
        self._apply_multiport = QPushButton("Apply Multiport and Evidence", self)
        self._cancel = QPushButton("Discard Staged Edits", self)
        for button, name, description in (
            (self._apply_winding, "Apply transformer winding and test configuration", "Submit staged winding, grounding and zero-sequence test configuration through the Application command boundary."),
            (self._apply_multiport, "Apply transformer multiport and evidence", "Submit the externally supplied terminal-admittance matrix and supporting evidence through the Application command boundary."),
            (self._cancel, "Discard transformer staged edits", "Restore the editor from the current authoritative Transformer projection without submitting changes."),
        ):
            button.setAccessibleName(name)
            button.setAccessibleDescription(description)
            button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        actions.addWidget(self._apply_winding)
        actions.addWidget(self._apply_multiport)
        actions.addWidget(self._cancel)
        root.addLayout(actions)
        root.addWidget(self._status)
        self._apply_winding.clicked.connect(self._submit_winding)
        self._apply_multiport.clicked.connect(self._submit_multiport)
        self._cancel.clicked.connect(self._restore_projection)
        self.setVisible(False)

    def bind_application(self, application: Any) -> None:
        self._editor = EngineeringParameterEditor(application)

    def set_target(self, target: ProjectionState | None) -> None:
        self._target = target if target is not None and str(target.display_type).lower() in {"transformer", "transformers"} else None
        self._target_scope = projection_target_scope(self._target)
        visible = self._target is not None and self._target.identity_kind == "element"
        self.setVisible(visible)
        if not visible:
            self._status.setText("Select a committed Transformer to configure winding and multiport data.")
            return
        self._load_projection()

    def _summary(self) -> Mapping[str, Any]:
        if self._target is None:
            return {}
        value = self._target.attributes.get("transformer_configuration_summary", {})
        return value if isinstance(value, Mapping) else {}

    def _load_projection(self) -> None:
        summary = self._summary()
        mapping = {
            "hv_winding_connection": "hv_winding_connection",
            "lv_winding_connection": "lv_winding_connection",
            "hv_terminal_role": "hv_terminal_role",
            "lv_terminal_role": "lv_terminal_role",
            "hv_neutral_terminal_role": "hv_neutral_terminal_role",
            "lv_neutral_terminal_role": "lv_neutral_terminal_role",
            "hv_neutral_grounding_impedance_ohm": "hv_neutral_grounding_impedance_ohm",
            "lv_neutral_grounding_impedance_ohm": "lv_neutral_grounding_impedance_ohm",
            "hv_neutral_earth_return_impedance_ohm": "hv_neutral_earth_return_impedance_ohm",
            "lv_neutral_earth_return_impedance_ohm": "lv_neutral_earth_return_impedance_ohm",
            "hv_phase_roles": "hv_phase_roles",
            "lv_phase_roles": "lv_phase_roles",
            "core_construction": "core_construction",
            "impedance_reference_winding": "impedance_reference_winding",
            "zero_sequence_test_basis": "zero_sequence_test_basis",
            "zero_sequence_resistance_ohm": "zero_sequence_resistance_ohm",
            "zero_sequence_reactance_ohm": "zero_sequence_reactance_ohm",
            "vector_group_configuration": "vector_group",
            "zero_sequence_test_configuration": "zero_sequence_test",
            "zero_sequence_two_winding_test_data": "zero_sequence_two_winding_test_data",
            "phase_domain_terminal_admittance_siemens": "phase_domain_terminal_admittance_siemens",
            "zero_sequence_multiport_evidence": "zero_sequence_multiport_evidence",
            "phase_domain_delta_loop_states": "phase_domain_delta_loop_states",
            "phase_domain_multiport_tap_ratio": "phase_domain_multiport_tap_ratio",
            "phase_domain_multiport_phase_shift_rad": "phase_domain_multiport_phase_shift_rad",
        }
        for field, key in mapping.items():
            value = summary.get(key)
            if field in {"hv_neutral_grounding_impedance_ohm", "lv_neutral_grounding_impedance_ohm",
                         "hv_neutral_earth_return_impedance_ohm", "lv_neutral_earth_return_impedance_ohm"}:
                rendered = _json_text(value)
            elif field in {"hv_phase_roles", "lv_phase_roles", "vector_group_configuration",
                           "zero_sequence_test_configuration", "zero_sequence_two_winding_test_data",
                           "phase_domain_terminal_admittance_siemens", "zero_sequence_multiport_evidence",
                           "phase_domain_delta_loop_states"}:
                rendered = _json_text(value)
            else:
                rendered = "" if value is None else str(_json_value(value))
            _set_control_text(self._controls[field], rendered)
        self._load_matrix_table(summary.get("phase_domain_terminal_admittance_siemens"))
        self._status.setText(
            f"Transformer {self._target.object_id}: staged values are read-only until an Apply action. "
            "Discard restores the latest projected configuration."
        )

    def _terminal_labels(self) -> tuple[str, ...]:
        labels: list[str] = []
        for winding, field, neutral_field in (
            ("HV", "hv_phase_roles", "hv_neutral_terminal_role"),
            ("LV", "lv_phase_roles", "lv_neutral_terminal_role"),
        ):
            roles = _parse_json(self._controls[field], field, blank=[])
            if not isinstance(roles, list) or any(not isinstance(role, str) or not role.strip() for role in roles):
                raise ValueError(f"{field} must be a JSON array of ordered phase roles.")
            labels.extend(f"{winding}:{role.strip()}" for role in roles)
            if _control_text(self._controls[neutral_field]).strip():
                labels.append(f"{winding}:N")
        if len(labels) < 2 or len(set(labels)) != len(labels):
            raise ValueError("The winding inventory must produce a unique ordered terminal list.")
        return tuple(labels)

    def _load_matrix_table(self, matrix: Any) -> None:
        if matrix is None:
            self._matrix_table.setRowCount(0)
            self._matrix_table.setColumnCount(0)
            return
        self._build_matrix_grid(matrix, allow_projection_matrix=True)

    def _on_build_matrix_grid(self, checked: bool = False) -> None:
        del checked
        try:
            self._build_matrix_grid()
        except (TypeError, ValueError, OverflowError) as exc:
            self._status.setText(f"Cannot import terminal matrix: {exc}")

    def _build_matrix_grid(self, matrix: Any = None, *, allow_projection_matrix: bool = False) -> None:
        labels = self._terminal_labels()
        if matrix is None:
            payload = _parse_json(
                self._controls["phase_domain_terminal_admittance_siemens"],
                "phase_domain_terminal_admittance_siemens",
            )
            if payload is None:
                matrix = None
            elif isinstance(payload, Mapping):
                if set(payload) != {"units", "terminal_order", "values"}:
                    raise ValueError("Matrix import must contain exactly units, terminal_order and values.")
                if payload["units"] != "S":
                    raise ValueError("Matrix import units must be explicitly declared as SIEMENS (S); conversions are not inferred.")
                if not isinstance(payload["terminal_order"], list) or tuple(payload["terminal_order"]) != labels:
                    raise ValueError("Imported terminal_order must exactly match the current ordered inventory: " + ", ".join(labels))
                matrix = payload["values"]
            else:
                raise ValueError("Matrix import requires the explicit envelope with units and terminal_order.")
        elif isinstance(matrix, Mapping):
            if set(matrix) != {"units", "terminal_order", "values"} or matrix.get("units") != "S" or tuple(matrix.get("terminal_order", ())) != labels:
                raise ValueError("Imported matrix units and terminal_order must exactly match the active Transformer inventory.")
            matrix = matrix["values"]
        elif not allow_projection_matrix:
            raise ValueError("External matrix imports require explicit SIEMENS (S) units and terminal_order metadata.")
        if matrix is not None:
            matrix = _validate_terminal_admittance_matrix(matrix, labels)
        self._matrix_table.setRowCount(len(labels))
        self._matrix_table.setColumnCount(len(labels))
        self._matrix_table.setHorizontalHeaderLabels(list(labels))
        self._matrix_table.setVerticalHeaderLabels(list(labels))
        for row in range(len(labels)):
            for column in range(len(labels)):
                value = "" if matrix is None else matrix[row][column]
                if isinstance(value, Mapping):
                    rendered = f"{value.get('real', 0.0)},{value.get('imag', 0.0)}"
                elif isinstance(value, (tuple, list)) and len(value) == 2:
                    rendered = f"{value[0]},{value[1]}"
                elif isinstance(value, complex):
                    rendered = f"{value.real},{value.imag}"
                else:
                    rendered = "" if value is None else str(value)
                self._matrix_table.setItem(row, column, QTableWidgetItem(rendered))
        self._status.setText("Matrix grid terminal order: " + ", ".join(labels))

    def _matrix_from_grid(self) -> list[list[list[float]]]:
        labels = self._terminal_labels()
        if self._matrix_table.rowCount() != len(labels) or self._matrix_table.columnCount() != len(labels):
            raise ValueError("Build the matrix grid after confirming the ordered winding terminal inventory.")
        matrix: list[list[list[float]]] = []
        for row in range(len(labels)):
            cells: list[list[float]] = []
            for column in range(len(labels)):
                item = self._matrix_table.item(row, column)
                raw = "" if item is None else item.text().strip()
                if not raw:
                    raise ValueError(f"Matrix cell {labels[row]} × {labels[column]} is empty.")
                parts = [part.strip() for part in raw.split(",")]
                if len(parts) == 1:
                    real, imag = float(parts[0]), 0.0
                elif len(parts) == 2:
                    real, imag = float(parts[0]), float(parts[1])
                else:
                    raise ValueError(f"Matrix cell {labels[row]} × {labels[column]} must be real or real,imag.")
                cells.append([real, imag])
            matrix.append(cells)
        matrix = _validate_terminal_admittance_matrix(matrix, labels)
        _set_control_text(self._controls["phase_domain_terminal_admittance_siemens"], _json_text({
            "units": "S", "terminal_order": list(labels), "values": matrix,
        }))
        return matrix

    def _base_inventory(self) -> dict[str, Any]:
        def text(field: str) -> str:
            return _control_text(self._controls[field]).strip()
        def optional_text(field: str) -> str | None:
            return text(field) or None
        def string_array(field: str) -> tuple[str, ...]:
            value = _parse_json(self._controls[field], field, blank=[])
            if not isinstance(value, list) or any(not isinstance(item, str) or not item.strip() for item in value):
                raise ValueError(f"{field} must be a JSON array of non-empty strings in terminal order.")
            return tuple(item.strip() for item in value)
        hv_roles = string_array("hv_phase_roles")
        lv_roles = string_array("lv_phase_roles")
        if not hv_roles or not lv_roles:
            raise ValueError("Explicit non-empty HV and LV phase-role arrays are required.")
        for field in ("hv_winding_connection", "lv_winding_connection", "hv_terminal_role", "lv_terminal_role", "core_construction"):
            if not text(field):
                raise ValueError(f"{field} is required for a complete Transformer winding inventory.")
        return {
            "hv_winding_connection": text("hv_winding_connection"),
            "lv_winding_connection": text("lv_winding_connection"),
            "hv_terminal_role": text("hv_terminal_role"),
            "lv_terminal_role": text("lv_terminal_role"),
            "hv_neutral_terminal_role": optional_text("hv_neutral_terminal_role"),
            "lv_neutral_terminal_role": optional_text("lv_neutral_terminal_role"),
            "hv_phase_roles": hv_roles,
            "lv_phase_roles": lv_roles,
            "core_construction": text("core_construction"),
            "hv_neutral_grounding_impedance_ohm": _parse_optional_complex(self._controls["hv_neutral_grounding_impedance_ohm"], "hv_neutral_grounding_impedance_ohm"),
            "lv_neutral_grounding_impedance_ohm": _parse_optional_complex(self._controls["lv_neutral_grounding_impedance_ohm"], "lv_neutral_grounding_impedance_ohm"),
            "hv_neutral_earth_return_impedance_ohm": _parse_optional_complex(self._controls["hv_neutral_earth_return_impedance_ohm"], "hv_neutral_earth_return_impedance_ohm"),
            "lv_neutral_earth_return_impedance_ohm": _parse_optional_complex(self._controls["lv_neutral_earth_return_impedance_ohm"], "lv_neutral_earth_return_impedance_ohm"),
            "replace_physical_conductor_configuration": True,
        }

    def _winding_values(self) -> dict[str, Any]:
        values = self._base_inventory()
        for field in ("impedance_reference_winding", "zero_sequence_test_basis"):
            value = _control_text(self._controls[field]).strip()
            if value:
                values[field] = value
        for field in ("zero_sequence_resistance_ohm", "zero_sequence_reactance_ohm"):
            raw = self._controls[field].text().strip()
            if raw:
                values[field] = float(raw)
        for field in ("vector_group_configuration", "zero_sequence_test_configuration", "zero_sequence_two_winding_test_data"):
            value = _parse_json(self._controls[field], field)
            if value is not None:
                values[field] = value
        return values

    def _submit_winding(self) -> None:
        try:
            self._submit(self._winding_values(), "Winding and zero-sequence test configuration accepted.")
        except (RuntimeError, TypeError, ValueError, OverflowError) as exc:
            self._status.setText(f"Transformer configuration rejected: {exc}")

    def _submit_multiport(self) -> None:
        try:
            values = self._winding_values()
            if self._matrix_table.rowCount():
                matrix = self._matrix_from_grid()
            else:
                payload = _parse_json(self._controls["phase_domain_terminal_admittance_siemens"], "phase_domain_terminal_admittance_siemens")
                if payload is None:
                    matrix = None
                elif not isinstance(payload, Mapping) or set(payload) != {"units", "terminal_order", "values"}:
                    raise ValueError("Matrix import requires explicit units, terminal_order and values metadata.")
                else:
                    labels = self._terminal_labels()
                    if payload["units"] != "S":
                        raise ValueError("Matrix units must be explicitly declared as SIEMENS (S).")
                    if not isinstance(payload["terminal_order"], list) or tuple(payload["terminal_order"]) != labels:
                        raise ValueError("Matrix terminal_order does not match the active ordered winding inventory.")
                    matrix = _validate_terminal_admittance_matrix(payload["values"], labels)
            evidence = _parse_json(self._controls["zero_sequence_multiport_evidence"], "zero_sequence_multiport_evidence")
            loops = _parse_json(self._controls["phase_domain_delta_loop_states"], "phase_domain_delta_loop_states", blank=[])
            if matrix is not None and (not isinstance(matrix, list) or not matrix or any(not isinstance(row, list) for row in matrix)):
                raise ValueError("The terminal admittance matrix must be a non-empty JSON row matrix.")
            if not isinstance(loops, list):
                raise ValueError("Delta-loop states must be a JSON array.")
            values.update({
                "phase_domain_terminal_admittance_siemens": matrix,
                "zero_sequence_multiport_evidence": evidence,
                "phase_domain_delta_loop_states": loops,
                "phase_domain_multiport_tap_ratio": self._optional_float("phase_domain_multiport_tap_ratio"),
                "phase_domain_multiport_phase_shift_rad": self._optional_float("phase_domain_multiport_phase_shift_rad"),
                "replace_phase_domain_multiport_configuration": True,
            })
            self._submit(values, "Transformer multiport and evidence configuration accepted.")
        except (RuntimeError, TypeError, ValueError, OverflowError) as exc:
            self._status.setText(f"Transformer multiport rejected: {exc}")

    def _optional_float(self, field: str) -> float | None:
        raw = self._controls[field].text().strip()
        return None if not raw else float(raw)

    def _submit(self, values: Mapping[str, Any], success_message: str) -> None:
        if self._target is None or self._editor is None:
            raise RuntimeError("Transformer editor is not bound to a selected Transformer and Application.")
        if self._target.identity_kind != "element":
            raise ValueError("Transformer engineering configuration is available only for committed elements.")
        target = self._target
        if self._target_scope is None or not is_projection_target_current(self._editor._application, target):
            raise RuntimeError("Transformer edit blocked: the selected target belongs to a stale project activation or SLD document.")
        intent = EngineeringConfigurationIntent(
            element_type="transformer",
            element_id=target.object_id,
            values=values,
            identity_kind="element",
        )
        if self._target is not target or not is_projection_target_current(self._editor._application, target):
            raise RuntimeError("Transformer target changed before the engineering command could be submitted.")
        result = self._editor.submit(intent)
        if not getattr(result, "success", False):
            raise ValueError(getattr(result, "message", None) or "Application rejected the Transformer update.")
        self._status.setText(success_message + " The Application command completed; the projected read model remains authoritative.")
        
    def _restore_projection(self) -> None:
        self._load_projection()


__all__ = ["TransformerConfigurationEditor"]
