from __future__ import annotations

from uuid import UUID

import pytest

from core.control.component_capabilities import create_control_component
from core.control.configuration import ControlConfiguration, InterlockConfiguration
from core.control.logic import LadderProgram
from core.control.logic.engine import LogicConnectionError, LogicDependencyError


def _program_with_component(instance_id: str | None = None) -> LadderProgram:
    program = LadderProgram("control")
    program.add_rung("r1")
    component = create_control_component("coil", "C-1", {})
    program.add_component(
        component,
        rung_id="r1",
        component_instance_id=instance_id,
    )
    return program


def test_new_component_registration_has_a_valid_incarnation_identity() -> None:
    program = _program_with_component()
    identity = program.engine.component_instance_id("C-1")
    assert str(UUID(identity)) == identity


def test_remove_then_add_same_component_id_creates_a_new_incarnation() -> None:
    program = _program_with_component()
    first_identity = program.engine.component_instance_id("C-1")
    program.remove_component("C-1")
    program.add_component(
        create_control_component("coil", "C-1", {}),
        rung_id="r1",
    )
    assert program.engine.component_instance_id("C-1") != first_identity


def test_restore_component_preserves_the_removed_incarnation() -> None:
    program = _program_with_component()
    first_identity = program.engine.component_instance_id("C-1")
    component = program.remove_component("C-1")
    program.restore_component(
        component,
        rung_id="r1",
        position=0,
        order=0,
        state=component.initial_state(),
        component_instance_id=first_identity,
    )
    assert program.engine.component_instance_id("C-1") == first_identity
    assert program.rungs()[0].elements[0].component_instance_id == first_identity


def test_control_schema_v2_round_trip_preserves_component_identity() -> None:
    configuration = ControlConfiguration(project_id="PROJECT-1", program=_program_with_component())
    payload = configuration.to_dict()
    restored = ControlConfiguration.from_dict(payload)
    assert payload["schema_version"] == 2
    assert restored.program.engine.component_instance_id("C-1") == (
        configuration.program.engine.component_instance_id("C-1")
    )


def test_control_schema_v1_migration_is_deterministic() -> None:
    configuration = ControlConfiguration(project_id="PROJECT-1", program=_program_with_component())
    legacy = configuration.to_dict()
    legacy["schema_version"] = 1
    for component in legacy["program"]["components"]:
        component.pop("component_instance_id")
    for rung in legacy["program"]["rungs"]:
        for element in rung["elements"]:
            element.pop("component_instance_id")

    first = ControlConfiguration.from_dict(legacy)
    second = ControlConfiguration.from_dict(legacy)
    first_id = first.program.engine.component_instance_id("C-1")
    assert first_id == second.program.engine.component_instance_id("C-1")
    assert first.to_dict()["schema_version"] == 2


def test_control_schema_v2_rejects_mismatched_ladder_incarnation_reference() -> None:
    configuration = ControlConfiguration(project_id="PROJECT-1", program=_program_with_component())
    payload = configuration.to_dict()
    payload["program"]["rungs"][0]["elements"][0]["component_instance_id"] = (
        "00000000-0000-0000-0000-000000000001"
    )
    with pytest.raises(ValueError, match="mismatched component_instance_id"):
        ControlConfiguration.from_dict(payload)



def _two_component_program() -> LadderProgram:
    program = LadderProgram("control")
    program.add_rung("r1")
    program.add_component(create_control_component("coil", "C-1", {}), rung_id="r1")
    program.add_component(create_control_component("coil", "C-2", {}), rung_id="r1")
    return program


def test_connection_persists_both_component_incarnation_identities() -> None:
    program = _two_component_program()
    source_id = program.engine.component_instance_id("C-1")
    target_id = program.engine.component_instance_id("C-2")
    connection = program.engine.connect(
        "C-1", "OUT", "C-2", "IN",
        source_component_instance_id=source_id,
        target_component_instance_id=target_id,
    )
    assert connection.source_component_instance_id == source_id
    assert connection.target_component_instance_id == target_id


def test_connection_rejects_a_reused_component_id_with_stale_incarnation() -> None:
    program = _two_component_program()
    stale_source_id = program.engine.component_instance_id("C-1")
    program.remove_component("C-1")
    program.add_component(create_control_component("coil", "C-1", {}), rung_id="r1")
    with pytest.raises(LogicConnectionError, match="Stale Control connection source component incarnation"):
        program.engine.connect(
            "C-1", "OUT", "C-2", "IN",
            source_component_instance_id=stale_source_id,
            target_component_instance_id=program.engine.component_instance_id("C-2"),
        )


def test_dependency_rejects_a_reused_component_id_with_stale_incarnation() -> None:
    program = _two_component_program()
    stale_source_id = program.engine.component_instance_id("C-1")
    target_id = program.engine.component_instance_id("C-2")
    program.remove_component("C-1")
    program.add_component(create_control_component("coil", "C-1", {}), rung_id="r1")
    with pytest.raises(LogicDependencyError, match="Stale Control dependency"):
        program.engine.add_dependency(
            "C-1", "C-2",
            source_component_instance_id=stale_source_id,
            target_component_instance_id=target_id,
        )


def test_action_binding_configuration_rejects_stale_source_incarnation() -> None:
    from core.control.action import ControlActionBinding
    from core.control.decision import ControlActionType

    program = _program_with_component()
    stale_id = program.engine.component_instance_id("C-1")
    program.remove_component("C-1")
    program.add_component(create_control_component("coil", "C-1", {}), rung_id="r1")
    binding = ControlActionBinding(
        control_id="ACTION-1",
        source_component="C-1",
        source_output="OUT",
        source_component_instance_id=stale_id,
        target_equipment_id="BRK-1",
        action_type=ControlActionType.TRIP,
        reason="identity regression",
    )
    with pytest.raises(ValueError, match="stale component incarnation"):
        ControlConfiguration(project_id="PROJECT-1", program=program, action_bindings=(binding,))



def test_control_schema_v2_round_trip_preserves_connection_and_dependency_identities() -> None:
    program = _two_component_program()
    source_id = program.engine.component_instance_id("C-1")
    target_id = program.engine.component_instance_id("C-2")
    program.engine.connect(
        "C-1", "OUT", "C-2", "IN",
        source_component_instance_id=source_id,
        target_component_instance_id=target_id,
    )
    program.engine.add_dependency(
        "C-1", "C-2",
        source_component_instance_id=source_id,
        target_component_instance_id=target_id,
    )
    restored = ControlConfiguration.from_dict(
        ControlConfiguration(project_id="PROJECT-1", program=program).to_dict()
    )
    connection = restored.program.connections()[0]
    dependency = restored.program.engine.explicit_dependencies()[0]
    assert (connection.source_component_instance_id, connection.target_component_instance_id) == (source_id, target_id)
    assert (dependency.source_component_instance_id, dependency.target_component_instance_id) == (source_id, target_id)


def test_control_schema_v2_rejects_connection_without_incarnation_identity() -> None:
    program = _two_component_program()
    program.engine.connect("C-1", "OUT", "C-2", "IN")
    payload = ControlConfiguration(project_id="PROJECT-1", program=program).to_dict()
    payload["program"]["connections"][0].pop("source_component_instance_id")
    with pytest.raises(ValueError, match="connection is missing component incarnation identity"):
        ControlConfiguration.from_dict(payload)


def test_control_schema_v2_rejects_dependency_without_incarnation_identity() -> None:
    program = _two_component_program()
    program.engine.add_dependency("C-1", "C-2")
    payload = ControlConfiguration(project_id="PROJECT-1", program=program).to_dict()
    payload["program"]["dependencies"][0].pop("target_component_instance_id")
    with pytest.raises(ValueError, match="dependency is missing component incarnation identity"):
        ControlConfiguration.from_dict(payload)


def test_control_schema_v2_rejects_action_binding_without_incarnation_identity() -> None:
    program = _program_with_component()
    binding = {
        "control_id": "ACTION-1",
        "source_component": "C-1",
        "source_output": "OUT",
        "target_equipment_id": "BRK-1",
        "action_type": "trip",
        "reason": "identity regression",
        "target_equipment_type": "breaker",
        "interlock_id": None,
    }
    payload = ControlConfiguration(project_id="PROJECT-1", program=program).to_dict()
    payload["action_bindings"] = [binding]
    with pytest.raises(ValueError, match="action binding is missing source component incarnation identity"):
        ControlConfiguration.from_dict(payload)



def _configuration_with_all_component_references() -> ControlConfiguration:
    from core.control.action import ControlActionBinding
    from core.control.decision import ControlActionType

    program = _two_component_program()
    source_id = program.engine.component_instance_id("C-1")
    target_id = program.engine.component_instance_id("C-2")
    program.engine.connect(
        "C-1", "OUT", "C-2", "IN",
        source_component_instance_id=source_id,
        target_component_instance_id=target_id,
    )
    program.engine.add_dependency(
        "C-1", "C-2",
        source_component_instance_id=source_id,
        target_component_instance_id=target_id,
    )
    binding = ControlActionBinding(
        control_id="ACTION-1",
        source_component="C-1",
        source_output="OUT",
        target_equipment_id="BRK-1",
        action_type=ControlActionType.TRIP,
        reason="fork identity regression",
        source_component_instance_id=source_id,
        interlock_id="INTERLOCK-1",
    )
    interlock = InterlockConfiguration(
        interlock_id="INTERLOCK-1",
        required_inputs=("IN",),
        metadata={
            "source_component_id": "C-1",
            "source_component_instance_id": source_id,
        },
    )
    return ControlConfiguration(
        project_id="PROJECT-1",
        program=program,
        action_bindings=(binding,),
        interlocks=(interlock,),
    )


def test_project_clone_preserves_all_control_component_incarnations() -> None:
    source = _configuration_with_all_component_references()
    cloned = source.clone_for_project("PROJECT-CLONE")

    assert cloned.project_id == "PROJECT-CLONE"
    assert {
        item.component_instance_id for item in cloned.program.engine.records()
    } == {
        item.component_instance_id for item in source.program.engine.records()
    }
    assert cloned.program.connections()[0].source_component_instance_id == (
        source.program.connections()[0].source_component_instance_id
    )
    assert cloned.action_bindings[0].source_component_instance_id == (
        source.action_bindings[0].source_component_instance_id
    )
    assert dict(cloned.interlocks[0].metadata) == dict(source.interlocks[0].metadata)


def test_independent_project_fork_remaps_every_control_incarnation_reference() -> None:
    source = _configuration_with_all_component_references()
    source_payload_before = source.to_dict()
    forked = source.fork_for_project("PROJECT-FORK")

    source_ids = {
        item.component_id: item.component_instance_id
        for item in source.program.engine.records()
    }
    fork_ids = {
        item.component_id: item.component_instance_id
        for item in forked.program.engine.records()
    }
    assert forked.project_id == "PROJECT-FORK"
    assert set(source_ids) == set(fork_ids)
    assert all(source_ids[key] != fork_ids[key] for key in source_ids)

    for rung in forked.program.rungs():
        for element in rung.elements:
            assert element.component_instance_id == fork_ids[element.component_id]

    connection = forked.program.connections()[0]
    assert connection.source_component_instance_id == fork_ids[connection.source_component]
    assert connection.target_component_instance_id == fork_ids[connection.target_component]

    dependency = forked.program.engine.explicit_dependencies()[0]
    assert dependency.source_component_instance_id == fork_ids[dependency.source_component]
    assert dependency.target_component_instance_id == fork_ids[dependency.target_component]

    binding = forked.action_bindings[0]
    assert binding.source_component_instance_id == fork_ids[binding.source_component]
    interlock = forked.interlocks[0]
    assert interlock.metadata["source_component_id"] == "C-1"
    assert interlock.metadata["source_component_instance_id"] == fork_ids["C-1"]
    assert binding.interlock_id == interlock.interlock_id
    assert source.to_dict() == source_payload_before


def test_control_configuration_rejects_stale_source_owned_interlock_identity() -> None:
    program = _program_with_component()
    stale_interlock = InterlockConfiguration(
        interlock_id="INTERLOCK-STALE",
        required_inputs=("IN",),
        metadata={
            "source_component_id": "C-1",
            "source_component_instance_id": "00000000-0000-4000-8000-000000000001",
        },
    )
    with pytest.raises(ValueError, match="stale source component incarnation"):
        ControlConfiguration(
            project_id="PROJECT-1",
            program=program,
            interlocks=(stale_interlock,),
        )


def test_clone_and_fork_require_a_distinct_project_identity() -> None:
    source = _configuration_with_all_component_references()
    with pytest.raises(ValueError, match="distinct non-empty project_id"):
        source.clone_for_project(source.project_id)
    with pytest.raises(ValueError, match="distinct non-empty project_id"):
        source.fork_for_project(source.project_id)
