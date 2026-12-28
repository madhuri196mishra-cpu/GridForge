from __future__ import annotations

from types import SimpleNamespace

from ui.control.control_workspace import ControlWorkspace


class _Signal:
    def disconnect(self, _callback: object) -> None:
        return None


def test_control_workspace_retries_only_failed_teardown_step() -> None:
    calls: dict[str, int] = {}

    def operation(name: str, *, fail_first: bool = False):
        def run() -> None:
            calls[name] = calls.get(name, 0) + 1
            if fail_first and calls[name] == 1:
                raise RuntimeError(f"{name} cleanup failed")
        return run

    workspace = SimpleNamespace(
        _disposed=False,
        _dispose_pending_steps=None,
        _scheduler_timer=SimpleNamespace(stop=operation("timer")),
        _stop_scheduler_for_disposal=operation("scheduler"),
        bind_instrumentation_navigator=lambda navigator: operation("navigator")(),
        _selection_manager=SimpleNamespace(selection_state_changed=_Signal()),
        _on_canonical_selection=lambda _ids: None,
        _disconnect_owned_signal=ControlWorkspace._disconnect_owned_signal,
        _interaction=SimpleNamespace(clear_project_state=operation("interaction")),
        _view=SimpleNamespace(dispose=operation("view", fail_first=True)),
        _coordinator=SimpleNamespace(dispose=operation("coordinator")),
    )

    try:
        ControlWorkspace.dispose(workspace)
    except BaseExceptionGroup as exc:
        assert "failed cleanup steps remain retryable" in str(exc)
    else:
        raise AssertionError("Expected first Control view teardown to fail")

    assert workspace._disposed is True
    assert [label for label, _operation in workspace._dispose_pending_steps] == [
        "Control view"
    ]
    first_pass = dict(calls)

    ControlWorkspace.dispose(workspace)

    assert workspace._dispose_pending_steps == []
    assert calls["view"] == 2
    assert all(value == 1 for name, value in calls.items() if name != "view")
    assert first_pass == {name: value for name, value in calls.items() if name != "view"}

class _CompletedFuture:
    def __init__(self, error: BaseException | None = None) -> None:
        self.error = error
        self.consumed = False

    def result(self):
        self.consumed = True
        if self.error is not None:
            raise self.error
        return None


def test_control_disposal_keeps_stop_step_retryable_while_cycle_is_in_flight() -> None:
    calls = {"manual": 0, "scheduled": 0}
    application = SimpleNamespace(
        stop_control_scheduler=lambda: {"state": "stopping"},
        control_scheduler_future_pending=True,
        control_manual_cycle_future_pending=False,
        collect_manual_control_cycle_future=lambda: calls.__setitem__("manual", calls["manual"] + 1),
        collect_control_scheduler_future=lambda: calls.__setitem__("scheduled", calls["scheduled"] + 1),
    )
    workspace = SimpleNamespace(_application=application)

    try:
        ControlWorkspace._stop_scheduler_for_disposal(workspace)
    except RuntimeError as exc:
        assert "retry workspace disposal" in str(exc)
    else:
        raise AssertionError("Expected disposal to remain retryable while a cycle is in flight")

    assert calls == {"manual": 0, "scheduled": 0}


def test_control_disposal_collects_completed_manual_and_scheduler_futures() -> None:
    manual = _CompletedFuture(RuntimeError("cancelled manual cycle"))
    scheduled = _CompletedFuture(RuntimeError("cancelled scheduled cycle"))
    application = SimpleNamespace(
        stop_control_scheduler=lambda: {"state": "stopped"},
        control_scheduler_future_pending=False,
        control_manual_cycle_future_pending=False,
        collect_manual_control_cycle_future=lambda: manual,
        collect_control_scheduler_future=lambda: scheduled,
    )
    workspace = SimpleNamespace(_application=application)

    ControlWorkspace._stop_scheduler_for_disposal(workspace)

    assert manual.consumed is True
    assert scheduled.consumed is True
