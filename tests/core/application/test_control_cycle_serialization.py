from __future__ import annotations

from threading import Event, RLock, Thread
from types import SimpleNamespace
from uuid import uuid4

from core.application.application import Application
from core.application.command import Command


def test_application_control_cycle_holds_command_lock_through_interlock_dispatch():
    cycle_entered = Event()
    release_cycle = Event()
    command_attempted = Event()
    command_entered = Event()
    failures = []

    execution = SimpleNamespace(
        executed_decisions=(),
        blocked_decisions=(),
        failed_decisions=(),
    )
    cycle_result = SimpleNamespace(simulation_time=1.0, execution=execution)

    class BlockingControlCycle:
        def execute(self, **_kwargs):
            cycle_entered.set()
            if not release_cycle.wait(3.0):
                raise AssertionError("test did not release the Control cycle")
            return cycle_result

    class RecordingCommandManager:
        def execute(self, _command):
            command_entered.set()
            return SimpleNamespace(success=False)

    configuration = SimpleNamespace(project_id="PROJECT-1")
    logic_engine = object()
    application = object.__new__(Application)
    application._execution_lock = RLock()
    application._command_manager = RecordingCommandManager()
    application._reject_during_async_commit = lambda: None
    application._validation_service = None
    application._control_signal_mapping = None
    application._control_service = SimpleNamespace(
        configuration=configuration,
        program=SimpleNamespace(engine=logic_engine),
    )
    application._control_engine = SimpleNamespace(
        configuration=configuration,
        logic_engine=logic_engine,
        activation_generation=7,
    )
    application._control_cycle = BlockingControlCycle()
    application._project_lifecycle = SimpleNamespace(
        context=SimpleNamespace(project_id="PROJECT-1"),
        has_project=True,
        state="ACTIVE",
        activation_generation=7,
    )
    application._project_scope_metadata = lambda: {
        "project_id": "PROJECT-1",
        "activation_generation": 7,
    }
    application._event_bus = SimpleNamespace(publish=lambda _event: None)

    def run_control_cycle():
        try:
            application.execute_control_cycle(simulation_time=1.0)
        except BaseException as exc:  # preserve thread failures for the test
            failures.append(exc)

    def run_user_command():
        try:
            command_attempted.set()
            application.execute(
                Command(
                    command_type="test.noop",
                    payload={},
                    command_id=uuid4(),
                )
            )
        except BaseException as exc:
            failures.append(exc)

    control_thread = Thread(target=run_control_cycle)
    control_thread.start()
    assert cycle_entered.wait(2.0)

    command_thread = Thread(target=run_user_command)
    command_thread.start()
    assert command_attempted.wait(2.0)
    try:
        assert not command_entered.wait(0.2), (
            "an Application command entered while Control's interlock/dispatch "
            "sequence still held the precondition snapshot"
        )
    finally:
        release_cycle.set()
        control_thread.join(2.0)
        command_thread.join(2.0)

    assert not control_thread.is_alive()
    assert not command_thread.is_alive()
    assert command_entered.is_set()
    assert failures == []
