from __future__ import annotations

from types import MethodType, SimpleNamespace

from core.application.errors import ValidationError
from ui.panels.default_panels import PropertiesPanelWidget


class _Button:
    def __init__(self) -> None:
        self.enabled = True

    def setEnabled(self, enabled: bool) -> None:
        self.enabled = enabled


class _Label:
    def __init__(self) -> None:
        self.value = "Current Inspector state"
        self.properties = {}

    def setText(self, value: str) -> None:
        self.value = value

    def setProperty(self, key, value) -> None:
        self.properties[key] = value


def _bind_error_association(panel):
    panel._associate_application_error_field = MethodType(
        PropertiesPanelWidget._associate_application_error_field, panel
    )
    panel._parameter_tooltip = PropertiesPanelWidget._parameter_tooltip
    return panel


def _panel_with_target(target: object):
    button = _Button()
    label = _Label()
    panel = SimpleNamespace(
        logical_panel=SimpleNamespace(target=target),
        _apply_button=button,
        _validation_label=label,
    )
    return panel, button, label


def test_apply_success_does_not_overwrite_a_synchronously_refreshed_target():
    submitted_target = object()
    refreshed_target = object()
    panel, button, label = _panel_with_target(refreshed_target)

    PropertiesPanelWidget._complete_apply_success(panel, submitted_target)

    assert button.enabled is True
    assert label.value == "Current Inspector state"


def test_apply_success_finalizes_when_submitted_target_is_still_current():
    submitted_target = object()
    panel, button, label = _panel_with_target(submitted_target)

    PropertiesPanelWidget._complete_apply_success(panel, submitted_target)

    assert button.enabled is False
    assert label.value == "Engineering update accepted."



def test_application_validation_error_preserves_stable_code_and_category():
    panel, _button, label = _panel_with_target(object())
    error = ValidationError(
        "RATED_VOLTAGE_OUT_OF_RANGE",
        "Rated voltage is outside the equipment limits.",
    )

    _bind_error_association(panel)
    PropertiesPanelWidget._present_application_error(panel, error)

    assert label.value == (
        "Engineering update rejected [RATED_VOLTAGE_OUT_OF_RANGE] "
        "(validation): Rated voltage is outside the equipment limits."
    )
    assert panel._validation_label is label


class _TextControl:
    def __init__(self) -> None:
        self.value = "committed"

    def setText(self, value: str) -> None:
        self.value = value


class _CheckControl:
    def __init__(self) -> None:
        self.value = False

    def setChecked(self, value: bool) -> None:
        self.value = value


def test_rejected_apply_retains_attempted_values_for_same_editable_target(monkeypatch):
    import ui.panels.default_panels as default_panels
    from ui.projection.projection_state import EngineeringParameterState

    monkeypatch.setattr(default_panels, "QLineEdit", _TextControl)
    monkeypatch.setattr(default_panels, "QCheckBox", _CheckControl)

    target = object()
    text_control = _TextControl()
    check_control = _CheckControl()
    panel = SimpleNamespace(
        logical_panel=SimpleNamespace(target=target),
        _parameter_states={
            "rated_voltage_kv": EngineeringParameterState(
                parameter_id="rated_voltage_kv", value=11.0, datatype="float",
                editable=True, inspectable=True,
            ),
            "enabled": EngineeringParameterState(
                parameter_id="enabled", value=False, datatype="bool",
                editable=True, inspectable=True,
            ),
            "derived": EngineeringParameterState(
                parameter_id="derived", value=1.0, datatype="float",
                editable=True, derived=True, inspectable=True,
            ),
        },
        _parameter_controls={
            "rated_voltage_kv": text_control,
            "enabled": check_control,
            "derived": _TextControl(),
        },
    )

    PropertiesPanelWidget._restore_rejected_parameter_values(
        panel, target, {"rated_voltage_kv": 33.0, "enabled": True, "derived": 2.0}
    )

    assert text_control.value == "33.0"
    assert check_control.value is True
    assert panel._parameter_controls["derived"].value == "committed"


def test_rejected_apply_does_not_restore_values_after_selection_change():
    from ui.projection.projection_state import EngineeringParameterState

    text_control = _TextControl()
    panel = SimpleNamespace(
        logical_panel=SimpleNamespace(target=object()),
        _parameter_states={
            "rated_voltage_kv": EngineeringParameterState(
                parameter_id="rated_voltage_kv", value=11.0, datatype="float",
                editable=True, inspectable=True,
            ),
        },
        _parameter_controls={"rated_voltage_kv": text_control},
    )

    PropertiesPanelWidget._restore_rejected_parameter_values(
        panel, object(), {"rated_voltage_kv": 33.0}
    )

    assert text_control.value == "committed"


class _FieldControl:
    def __init__(self) -> None:
        self.properties = {}
        self.tooltip = ""
        self.focused = False

    def setProperty(self, key, value) -> None:
        self.properties[key] = value

    def setToolTip(self, value) -> None:
        self.tooltip = value

    def setFocus(self) -> None:
        self.focused = True


def test_application_error_associates_explicit_parameter_identity():
    from core.application.errors import ValidationError
    from ui.projection.projection_state import EngineeringParameterState

    target = SimpleNamespace(object_id="breaker-17")
    field = _FieldControl()
    panel = SimpleNamespace(
        logical_panel=SimpleNamespace(target=target),
        _parameter_states={"rated_voltage_kv": EngineeringParameterState(
            parameter_id="rated_voltage_kv", value=11.0, datatype="float",
            editable=True, inspectable=True,
        )},
        _parameter_controls={"rated_voltage_kv": field},
        _validation_label=_Label(),
    )
    error = ValidationError(
        "RATED_VOLTAGE_OUT_OF_RANGE", "Rated voltage exceeds equipment limits.",
        details={"equipment_id": "breaker-17", "parameter_id": "rated_voltage_kv"},
    )

    _bind_error_association(panel)
    PropertiesPanelWidget._present_application_error(panel, error, submitted_target=target)

    assert field.properties["role"] == "validationError"
    assert "Rated voltage exceeds equipment limits." in field.tooltip
    assert field.focused is True


def test_application_error_does_not_associate_field_after_selection_change():
    from core.application.errors import ValidationError
    from ui.projection.projection_state import EngineeringParameterState

    field = _FieldControl()
    submitted_target = SimpleNamespace(object_id="breaker-17")
    panel = SimpleNamespace(
        logical_panel=SimpleNamespace(target=SimpleNamespace(object_id="bus-4")),
        _parameter_states={"rated_voltage_kv": EngineeringParameterState(
            parameter_id="rated_voltage_kv", value=11.0, datatype="float",
            editable=True, inspectable=True,
        )},
        _parameter_controls={"rated_voltage_kv": field},
        _validation_label=_Label(),
    )
    error = ValidationError(
        "RATED_VOLTAGE_OUT_OF_RANGE", "Rated voltage exceeds equipment limits.",
        details={"equipment_id": "breaker-17", "parameter_id": "rated_voltage_kv"},
    )

    _bind_error_association(panel)
    PropertiesPanelWidget._present_application_error(panel, error, submitted_target=submitted_target)

    assert field.properties == {}
    assert field.focused is False


def test_application_error_does_not_highlight_derived_parameter():
    from core.application.errors import ValidationError
    from ui.projection.projection_state import EngineeringParameterState

    target = SimpleNamespace(object_id="breaker-17")
    field = _FieldControl()
    panel = SimpleNamespace(
        logical_panel=SimpleNamespace(target=target),
        _parameter_states={"calculated_impedance": EngineeringParameterState(
            parameter_id="calculated_impedance", value=0.12, datatype="float",
            editable=True, derived=True, inspectable=True,
        )},
        _parameter_controls={"calculated_impedance": field},
        _validation_label=_Label(),
    )
    error = ValidationError(
        "INVALID_IMPEDANCE", "Calculated impedance is invalid.",
        details={"equipment_id": "breaker-17", "parameter_id": "calculated_impedance"},
    )

    _bind_error_association(panel)
    PropertiesPanelWidget._present_application_error(panel, error, submitted_target=target)

    assert field.properties == {}
    assert field.focused is False
