from __future__ import annotations

from core.application.bootstrap import create_application
from core.application.commands.control_commands import AddControlComponent, AddLadderRung
from core.network.network import Network
from ui.control.control_inspector import ControlInspector
from ui.core.qt import QApplication, QComboBox, QLineEdit


_COMPONENTS = (
    ("normally_open_contact", {}, ()),
    ("normally_closed_contact", {}, ()),
    ("coil", {}, ()),
    ("set_coil", {}, ()),
    ("reset_coil", {}, ()),
    ("timer", {"mode": "ton", "preset": 1.0}, ("mode", "preset")),
    ("ton_timer", {"preset": 1.0}, ("mode", "preset")),
    ("tof_timer", {"preset": 1.0}, ("mode", "preset")),
    ("tp_timer", {"preset": 1.0}, ("mode", "preset")),
    ("latch", {"mode": "sr"}, ("mode",)),
    ("sr_latch", {}, ("mode",)),
    ("rs_latch", {}, ("mode",)),
    ("and_gate", {}, ()),
    ("or_gate", {}, ()),
    ("not_gate", {}, ()),
    ("xor_gate", {}, ()),
    ("interlock", {"condition_count": 1}, ("condition_count",)),
    ("undervoltage_comparator", {"pickup": 1.0, "pickup_unit": "V"}, ("pickup", "pickup_unit")),
)


def _application_with_components():
    app = create_application(Network())
    app.execute(AddLadderRung(rung_id="rung-inspector", order=0))
    for component_type, configuration, _editable_fields in _COMPONENTS:
        app.execute(AddControlComponent(
            component_id=f"component-{component_type}",
            component_type=component_type,
            rung_id="rung-inspector",
            configuration=configuration,
        ))
    return app


def _inspector(app, component_type: str) -> ControlInspector:
    inspector = ControlInspector(application=app)
    inspector.show_read_model(app.read_control(), f"component-{component_type}")
    return inspector


def test_inspector_editor_coverage_matches_every_canonical_capability():
    app = QApplication.instance() or QApplication([])
    application = _application_with_components()

    for component_type, _configuration, expected_fields in _COMPONENTS:
        inspector = _inspector(application, component_type)
        assert tuple(inspector._configuration_fields) == expected_fields
        assert inspector._apply.isEnabled() is bool(expected_fields)

    assert app is not None


def test_timer_editor_updates_mode_and_preset_through_canonical_timer_contract():
    app = QApplication.instance() or QApplication([])
    application = _application_with_components()
    inspector = _inspector(application, "ton_timer")

    assert tuple(inspector._configuration_fields) == ("mode", "preset")
    mode_editor = inspector._configuration_fields["mode"][1]
    preset_editor = inspector._configuration_fields["preset"][1]
    assert isinstance(mode_editor, QComboBox)
    assert isinstance(preset_editor, QLineEdit)
    mode_editor.setCurrentText("tof")
    preset_editor.setText("2.5")

    inspector._apply_configuration()

    component = next(
        item for item in application.read_control().components
        if item.component_id == "component-ton_timer"
    )
    assert component.configuration == {"mode": "tof", "preset": 2.5}
    assert component.component_type == "timer"
    assert app is not None


def test_generic_latch_editor_submits_validated_priority_mode():
    app = QApplication.instance() or QApplication([])
    application = _application_with_components()
    inspector = _inspector(application, "latch")

    mode_editor = inspector._configuration_fields["mode"][1]
    assert isinstance(mode_editor, QComboBox)
    mode_editor.setCurrentText("rs")

    inspector._apply_configuration()

    component = next(
        item for item in application.read_control().components
        if item.component_id == "component-latch"
    )
    assert component.configuration == {"mode": "rs"}
    assert app is not None


def test_interlock_editor_updates_condition_input_contract():
    app = QApplication.instance() or QApplication([])
    application = _application_with_components()
    inspector = _inspector(application, "interlock")

    count_editor = inspector._configuration_fields["condition_count"][1]
    assert isinstance(count_editor, QLineEdit)
    count_editor.setText("3")

    inspector._apply_configuration()

    component = next(
        item for item in application.read_control().components
        if item.component_id == "component-interlock"
    )
    assert "CONDITION_3" in component.inputs
    assert app is not None


def test_non_finite_numeric_configuration_is_rejected_before_application_command():
    app = QApplication.instance() or QApplication([])
    application = _application_with_components()
    inspector = _inspector(application, "undervoltage_comparator")

    pickup_editor = inspector._configuration_fields["pickup"][1]
    assert isinstance(pickup_editor, QLineEdit)
    pickup_editor.setText("nan")

    inspector._apply_configuration()

    component = next(
        item for item in application.read_control().components
        if item.component_id == "component-undervoltage_comparator"
    )
    assert component.configuration == {"pickup": 1.0, "pickup_unit": "V"}
    assert "finite number" in inspector._signal_status.text()
    assert app is not None


def test_invalid_interlock_configuration_is_rejected_without_changing_read_model():
    app = QApplication.instance() or QApplication([])
    application = _application_with_components()
    inspector = _inspector(application, "interlock")

    count_editor = inspector._configuration_fields["condition_count"][1]
    assert isinstance(count_editor, QLineEdit)
    count_editor.setText("0")

    inspector._apply_configuration()

    component = next(
        item for item in application.read_control().components
        if item.component_id == "component-interlock"
    )
    assert component.inputs == ("ENABLE", "CONDITION_1")
    assert "rejected" in inspector._signal_status.text().lower()
    assert app is not None

def test_required_configuration_fields_are_enforced_before_application_command():
    app = QApplication.instance() or QApplication([])
    application = _application_with_components()
    inspector = _inspector(application, "undervoltage_comparator")

    assert inspector._required_configuration_fields == {"pickup", "pickup_unit"}
    pickup_editor = inspector._configuration_fields["pickup"][1]
    assert isinstance(pickup_editor, QLineEdit)
    pickup_editor.clear()

    inspector._apply_configuration()

    component = next(
        item for item in application.read_control().components
        if item.component_id == "component-undervoltage_comparator"
    )
    assert component.configuration == {"pickup": 1.0, "pickup_unit": "V"}
    assert "pickup is required" in inspector._signal_status.text()
    assert app is not None


def test_commissioning_required_capability_is_visible_in_inspector():
    app = QApplication.instance() or QApplication([])
    application = _application_with_components()
    inspector = _inspector(application, "undervoltage_comparator")

    assert "Commissioning required before execution" in inspector._configuration_label.text()
    assert app is not None


def test_interlock_mode_captures_and_replaces_selected_component_incarnation():
    app = QApplication.instance() or QApplication([])
    application = _application_with_components()
    inspector = ControlInspector(application=application)
    read_model = application.read_control()

    first = next(
        item for item in read_model.components
        if item.component_id == "component-coil"
    )
    inspector.enter_control_interlock_mode(
        read_model, first.component_id, first.component_instance_id
    )
    assert inspector._selected_instance_id == str(first.component_instance_id)
    assert inspector._resolve_selected_component().component_id == first.component_id

    second = next(
        item for item in read_model.components
        if item.component_id == "component-ton_timer"
    )
    inspector.enter_control_interlock_mode(
        read_model, second.component_id, second.component_instance_id
    )
    assert inspector._selected_id == second.component_id
    assert inspector._selected_instance_id == str(second.component_instance_id)
    assert inspector._resolve_selected_component().component_id == second.component_id
    assert app is not None


def test_interlock_mode_clears_component_identity_when_selection_is_missing():
    app = QApplication.instance() or QApplication([])
    application = _application_with_components()
    inspector = ControlInspector(application=application)
    read_model = application.read_control()
    current = next(item for item in read_model.components if item.component_id == "component-coil")

    inspector.enter_control_interlock_mode(
        read_model, current.component_id, current.component_instance_id
    )
    inspector.enter_control_interlock_mode(read_model, "missing-component", None)

    assert inspector._selected_id is None
    assert inspector._selected_instance_id is None
    assert app is not None


def test_interlock_mode_rejects_stale_canvas_incarnation_instead_of_rebinding_by_id():
    app = QApplication.instance() or QApplication([])
    application = _application_with_components()
    inspector = ControlInspector(application=application)
    read_model = application.read_control()
    current = next(item for item in read_model.components if item.component_id == "component-coil")

    inspector.enter_control_interlock_mode(
        read_model,
        current.component_id,
        "00000000-0000-4000-8000-000000000000",
    )

    assert inspector._selected_id is None
    assert inspector._selected_instance_id is None
    assert not inspector._interlock_button.isEnabled()
    assert app is not None
