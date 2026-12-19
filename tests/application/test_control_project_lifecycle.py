from __future__ import annotations

import pytest

from core.application.bootstrap import create_application
from core.application.control_signal_mapping import ControlSignalMapping


def test_failed_project_activation_restores_the_exact_control_cycle_mapping():
    application = create_application()
    try:
        lifecycle = application.project_lifecycle
        previous_project_id = lifecycle.context.project_id
        previous_configuration = application.control_service.configuration
        previous_generation = lifecycle.activation_generation
        previous_mapping = ControlSignalMapping()
        application.configure_control_signal_mapping(
            previous_mapping,
            project_id=previous_project_id,
        )
        previous_cycle = application.control_cycle

        original_provider = lifecycle._protection_snapshot_provider

        def reject_candidate(project_id: str, generation: int):
            if project_id != previous_project_id:
                raise RuntimeError("forced post-Control activation failure")
            return original_provider(project_id, generation)

        lifecycle._protection_snapshot_provider = reject_candidate

        with pytest.raises(RuntimeError, match="forced post-Control activation failure"):
            application.new_project("Rejected candidate", decision="discard")

        assert lifecycle.context.project_id == previous_project_id
        assert lifecycle.activation_generation == previous_generation
        assert application.control_service.configuration is previous_configuration
        assert application.control_engine.configuration is previous_configuration
        assert application.control_engine.logic_engine is previous_configuration.program.engine
        assert application.control_engine.activation_generation == previous_generation
        assert application.control_signal_mapping is previous_mapping
        assert application.control_cycle is previous_cycle
        assert application.control_cycle.signal_mapping is previous_mapping
    finally:
        application.shutdown()


def test_project_replacement_and_close_rebind_then_deactivate_control_runtime():
    application = create_application()
    try:
        original_project_id = application.project_lifecycle.context.project_id
        mapping = ControlSignalMapping()
        application.configure_control_signal_mapping(
            mapping,
            project_id=original_project_id,
        )
        application.start_control_scheduler(time_step=0.01, period_seconds=1.0)

        replacement = application.new_project(
            "Replacement project",
            decision="discard",
        )

        assert replacement.project_id != original_project_id
        assert application.control_service.configuration.project_id == replacement.project_id
        assert application.control_engine.configuration is application.control_service.configuration
        assert application.control_engine.logic_engine is application.control_service.program.engine
        assert application.control_engine.activation_generation == application.project_lifecycle.activation_generation
        assert application.control_signal_mapping is None
        assert application.control_cycle.signal_mapping is None
        assert application.control_scheduler_snapshot["state"] == "stopped"
        assert application.measurement_channel_service.project_id == replacement.project_id
        assert application.measurement_channel_service.activation_generation == application.project_lifecycle.activation_generation

        application.close_project(decision="discard")

        assert application.project_lifecycle.has_project is False
        assert application.control_engine.configuration is None
        assert application.control_engine.logic_engine is None
        assert application.control_engine.activation_generation == 0
        assert application.control_service.configuration.project_id == "closed-project"
        assert application.control_signal_mapping is None
        assert application.control_scheduler_snapshot["state"] == "stopped"
        assert application.measurement_channel_service.project_id is None
        assert application.measurement_channel_service.activation_generation == 0
        with pytest.raises(RuntimeError, match="active project"):
            application.execute_control_cycle(simulation_time=0.01)
    finally:
        application.shutdown()


def test_application_project_duplication_uses_persistence_without_activating_the_copy(tmp_path):
    application = create_application()
    try:
        source = tmp_path / "source.gridforge"
        target = tmp_path / "clone.gridforge"
        active_project_id = application.project_lifecycle.context.project_id
        active_generation = application.project_lifecycle.activation_generation
        application.save_project_as(str(source))

        duplicated = application.duplicate_project(str(source), str(target), mode="clone")

        assert duplicated.project_id != active_project_id
        assert duplicated.path == target
        assert target.is_dir()
        assert application.project_lifecycle.context.project_id == active_project_id
        assert application.project_lifecycle.activation_generation == active_generation
    finally:
        application.shutdown()
