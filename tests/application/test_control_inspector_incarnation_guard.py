from __future__ import annotations

from unittest.mock import Mock

import pytest

from core.application.commands.control_commands import (AddLogicDependency, ConnectControlSignals, DisconnectControlSignals, MoveLadderElement, RemoveControlActionBinding, RemoveControlComponent, RemoveLogicDependency, UpdateControlComponent)
from core.application.services.control_service import ControlApplicationService
from core.control.component_capabilities import create_control_component
from core.control.configuration import ControlConfiguration
from core.control.logic import LadderProgram
from core.control.logic.coils import LogicCoil


CURRENT_ID = "11111111-1111-4111-8111-111111111111"
STALE_ID = "22222222-2222-4222-8222-222222222222"


def _service():
    program = LadderProgram("control")
    program.add_rung("R-1")
    program.add_component(
        create_control_component("coil", "C-1", {}),
        rung_id="R-1",
        component_instance_id=CURRENT_ID,
    )
    return ControlApplicationService(
        ControlConfiguration(project_id="PROJECT-1", program=program)
    )


def _service_with_two_components():
    program = LadderProgram("control")
    program.add_rung("R-1")
    program.add_component(
        create_control_component("coil", "C-1", {}),
        rung_id="R-1",
        component_instance_id=CURRENT_ID,
    )
    program.add_component(
        LogicCoil("C-2"),
        rung_id="R-1",
        component_instance_id=STALE_ID,
    )
    return ControlApplicationService(
        ControlConfiguration(project_id="PROJECT-1", program=program)
    )


def test_move_ladder_element_command_requires_expected_incarnation():
    with pytest.raises(TypeError, match="component_instance_id"):
        MoveLadderElement(component_id="C-1", rung_id="R-1", position=1)


def test_application_rejects_move_without_expected_incarnation():
    service = _service()

    with pytest.raises(ValueError, match="requires the expected incarnation identity"):
        service.move_element(
            Mock(), component_id="C-1", rung_id="R-1", position=1,
        )


def test_application_rejects_move_for_replaced_incarnation():
    service = _service()

    with pytest.raises(ValueError, match="Stale Control component reference"):
        service.move_element(
            Mock(), component_id="C-1", rung_id="R-1", position=1,
            component_instance_id=STALE_ID,
        )


def test_connect_control_signals_command_requires_both_endpoint_incarnations():
    with pytest.raises(TypeError, match="source_component_instance_id"):
        ConnectControlSignals(
            source_component="C-1", source_output="OUT",
            target_component="C-2", target_input="IN",
            target_component_instance_id=STALE_ID,
        )


def test_disconnect_control_signals_command_requires_both_endpoint_incarnations():
    with pytest.raises(TypeError, match="target_component_instance_id"):
        DisconnectControlSignals(
            source_component="C-1", source_output="OUT",
            target_component="C-2", target_input="IN",
            source_component_instance_id=CURRENT_ID,
        )


def test_application_rejects_signal_connection_without_both_endpoint_incarnations():
    service = _service_with_two_components()

    with pytest.raises(ValueError, match="requires the expected incarnation identities"):
        service.connect_signals(
            Mock(),
            source_component="C-1", source_output="OUT",
            target_component="C-2", target_input="IN",
            source_component_instance_id=CURRENT_ID,
        )


def test_application_rejects_signal_connection_from_replaced_endpoint():
    service = _service_with_two_components()

    with pytest.raises(ValueError, match="Stale Control connection"):
        service.connect_signals(
            Mock(),
            source_component="C-1", source_output="OUT",
            target_component="C-2", target_input="IN",
            source_component_instance_id=STALE_ID,
            target_component_instance_id=STALE_ID,
        )


def test_application_rejects_signal_disconnection_without_both_endpoint_incarnations():
    service = _service_with_two_components()
    service.connect_signals(
        Mock(),
        source_component="C-1", source_output="OUT",
        target_component="C-2", target_input="IN",
        source_component_instance_id=CURRENT_ID,
        target_component_instance_id=STALE_ID,
    )

    with pytest.raises(ValueError, match="requires the expected incarnation identities"):
        service.disconnect_signals(
            Mock(),
            source_component="C-1", source_output="OUT",
            target_component="C-2", target_input="IN",
        )


def test_application_rejects_signal_disconnection_for_replaced_endpoint():
    service = _service_with_two_components()
    service.connect_signals(
        Mock(),
        source_component="C-1", source_output="OUT",
        target_component="C-2", target_input="IN",
        source_component_instance_id=CURRENT_ID,
        target_component_instance_id=STALE_ID,
    )

    with pytest.raises(ValueError, match="Stale Control connection"):
        service.disconnect_signals(
            Mock(),
            source_component="C-1", source_output="OUT",
            target_component="C-2", target_input="IN",
            source_component_instance_id=STALE_ID,
            target_component_instance_id=STALE_ID,
        )


def test_add_logic_dependency_command_requires_both_endpoint_incarnations():
    with pytest.raises(TypeError, match="source_component_instance_id"):
        AddLogicDependency(
            source_component="C-1", target_component="C-2",
            target_component_instance_id=STALE_ID,
        )


def test_remove_logic_dependency_command_requires_both_endpoint_incarnations():
    with pytest.raises(TypeError, match="target_component_instance_id"):
        RemoveLogicDependency(
            source_component="C-1", target_component="C-2",
            source_component_instance_id=CURRENT_ID,
        )


def test_application_rejects_dependency_add_without_both_endpoint_incarnations():
    service = _service_with_two_components()

    with pytest.raises(ValueError, match="requires the expected incarnation identities"):
        service.add_dependency(
            Mock(), source_component="C-1", target_component="C-2",
            source_component_instance_id=CURRENT_ID,
        )


def test_application_rejects_dependency_add_for_replaced_endpoint():
    service = _service_with_two_components()

    with pytest.raises(ValueError, match="Stale Control dependency"):
        service.add_dependency(
            Mock(), source_component="C-1", target_component="C-2",
            source_component_instance_id=STALE_ID,
            target_component_instance_id=STALE_ID,
        )


def test_dependency_add_and_remove_preserve_endpoint_incarnations_and_undo():
    service = _service_with_two_components()
    source_id = service.program.engine.component_instance_id("C-1")
    target_id = service.program.engine.component_instance_id("C-2")
    add_tx = Mock()
    added = service.add_dependency(
        add_tx, source_component="C-1", target_component="C-2",
        source_component_instance_id=source_id,
        target_component_instance_id=target_id,
    )

    assert added.success
    dependency = added.value
    assert dependency.source_component_instance_id == source_id
    assert dependency.target_component_instance_id == target_id

    remove_tx = Mock()
    removed = service.remove_dependency(
        remove_tx, source_component="C-1", target_component="C-2",
        source_component_instance_id=source_id,
        target_component_instance_id=target_id,
    )

    assert removed.success
    assert service.program.engine.explicit_dependencies() == ()


def test_application_rejects_dependency_remove_without_both_endpoint_incarnations():
    service = _service_with_two_components()
    source_id = service.program.engine.component_instance_id("C-1")
    target_id = service.program.engine.component_instance_id("C-2")
    service.add_dependency(
        Mock(), source_component="C-1", target_component="C-2",
        source_component_instance_id=source_id,
        target_component_instance_id=target_id,
    )

    with pytest.raises(ValueError, match="requires the expected incarnation identities"):
        service.remove_dependency(
            Mock(), source_component="C-1", target_component="C-2",
        )


def test_application_rejects_dependency_remove_for_replaced_endpoint():
    service = _service_with_two_components()
    source_id = service.program.engine.component_instance_id("C-1")
    target_id = service.program.engine.component_instance_id("C-2")
    service.add_dependency(
        Mock(), source_component="C-1", target_component="C-2",
        source_component_instance_id=source_id,
        target_component_instance_id=target_id,
    )

    with pytest.raises(ValueError, match="Stale Control dependency"):
        service.remove_dependency(
            Mock(), source_component="C-1", target_component="C-2",
            source_component_instance_id=STALE_ID,
            target_component_instance_id=target_id,
        )


def test_remove_action_binding_command_requires_source_component_incarnation():
    with pytest.raises(TypeError, match="source_component_instance_id"):
        RemoveControlActionBinding(binding_id="B-1")


def _service_with_action_binding():
    service = _service()
    service.add_action_binding(
        Mock(),
        binding={
            "control_id": "B-1",
            "source_component": "C-1",
            "source_component_instance_id": CURRENT_ID,
            "source_output": "OUT",
            "target_equipment_id": "EQ-1",
            "action_type": "trip",
            "reason": "incarnation regression",
        },
    )
    return service


def test_application_rejects_action_binding_removal_without_source_incarnation():
    service = _service_with_action_binding()

    with pytest.raises(ValueError, match="requires the expected source component incarnation"):
        service.remove_action_binding(Mock(), binding_id="B-1")


def test_application_rejects_action_binding_removal_for_replaced_source():
    service = _service_with_action_binding()

    with pytest.raises(ValueError, match="Stale Control action binding"):
        service.remove_action_binding(
            Mock(), binding_id="B-1",
            source_component_instance_id=STALE_ID,
        )


def test_application_removes_action_binding_with_current_source_incarnation():
    service = _service_with_action_binding()

    result = service.remove_action_binding(
        Mock(), binding_id="B-1",
        source_component_instance_id=CURRENT_ID,
    )

    assert result.success
    assert service.action_bindings == ()


def test_application_rejects_source_owned_interlock_removal_without_incarnation():
    service = _service()
    service.add_interlock(
        Mock(),
        configuration={
            "interlock_id": "I-1",
            "required_inputs": ["IN"],
            "metadata": {
                "source_component_id": "C-1",
                "source_component_instance_id": CURRENT_ID,
            },
        },
    )

    with pytest.raises(ValueError, match="requires the expected source component ID and incarnation UUID"):
        service.remove_interlock(Mock(), interlock_id="I-1")


def test_update_control_component_command_carries_expected_incarnation():
    command = UpdateControlComponent(
        component_id="C-1",
        component_type="coil",
        configuration={},
        component_instance_id=CURRENT_ID,
    )

    assert command.payload["component_instance_id"] == CURRENT_ID


def test_update_control_component_command_requires_expected_incarnation():
    with pytest.raises(TypeError, match="component_instance_id"):
        UpdateControlComponent(
            component_id="C-1",
            component_type="coil",
            configuration={},
        )


def test_application_rejects_configuration_update_without_expected_incarnation():
    service = _service()

    with pytest.raises(ValueError, match="requires the expected incarnation identity"):
        service.update_component(
            Mock(),
            component_id="C-1",
            component_type="coil",
            configuration={},
        )


def test_remove_control_component_command_requires_expected_incarnation():
    with pytest.raises(TypeError, match="component_instance_id"):
        RemoveControlComponent(component_id="C-1")


def test_remove_control_component_command_carries_expected_incarnation():
    command = RemoveControlComponent(
        component_id="C-1",
        component_instance_id=CURRENT_ID,
    )

    assert command.payload["component_instance_id"] == CURRENT_ID


def test_application_rejects_component_removal_without_expected_incarnation():
    service = _service()

    with pytest.raises(ValueError, match="requires the expected incarnation identity"):
        service.remove_component(
            Mock(),
            component_id="C-1",
        )


def test_application_rejects_component_removal_for_replaced_incarnation():
    service = _service()

    with pytest.raises(ValueError, match="Stale Control component reference"):
        service.remove_component(
            Mock(),
            component_id="C-1",
            component_instance_id=STALE_ID,
        )


def test_application_rejects_configuration_update_for_replaced_component():
    service = _service()

    with pytest.raises(ValueError, match="Stale Control component reference"):
        service.update_component(
            Mock(),
            component_id="C-1",
            component_type="coil",
            configuration={},
            component_instance_id=STALE_ID,
        )


def test_application_rejects_interlock_creation_from_replaced_component():
    service = _service()

    with pytest.raises(ValueError, match="Stale Control interlock source"):
        service.add_interlock(
            Mock(),
            configuration={
                "interlock_id": "I-1",
                "required_inputs": ["IN"],
                "metadata": {
                    "source_component_id": "C-1",
                    "source_component_instance_id": STALE_ID,
                },
            },
        )


def test_application_rejects_interlock_removal_from_replaced_component():
    service = _service()
    service.add_interlock(
        Mock(),
        configuration={
            "interlock_id": "I-1",
            "required_inputs": ["IN"],
            "metadata": {
                "source_component_id": "C-1",
                "source_component_instance_id": CURRENT_ID,
            },
        },
    )

    with pytest.raises(ValueError, match="Stale Control interlock selection"):
        service.remove_interlock(
            Mock(),
            interlock_id="I-1",
            source_component_id="C-1",
            source_component_instance_id=STALE_ID,
        )
