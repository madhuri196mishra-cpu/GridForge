from __future__ import annotations

from ui.plugins.plugin_events import plugin_loaded
from ui.plugins.plugin_manager import PluginDefinition, PluginManager
from ui.plugins.plugin_registry import PluginRegistry


class _Plugin:
    plugin_id = "observer-test"

    def initialize(self, context):
        return None

    def shutdown(self):
        return None


def _raising_sink(event) -> None:
    raise RuntimeError(f"observer rejected {event.event_type}")


def test_define_commits_when_event_observer_raises() -> None:
    manager = PluginManager(event_sink=_raising_sink)

    manager.define(PluginDefinition("observer-test"))

    assert manager.plugin_ids == ("observer-test",)
    assert len(manager.events) == 1
    assert len(manager.event_observer_failures) == 1
    event, failure = manager.event_observer_failures[0]
    assert event is manager.events[0]
    assert isinstance(failure, RuntimeError)


def test_throwing_unload_observer_cannot_interrupt_registration_rollback() -> None:
    manager = PluginManager(registry=PluginRegistry(), event_sink=_raising_sink)
    manager.registry.register("observer-test", _Plugin())

    failures = manager._rollback_loaded(("observer-test",))

    assert failures == []
    assert not manager.registry.contains("observer-test")
    assert len(manager.event_observer_failures) >= 2
    assert any(
        event.event_type.value == "unload_requested"
        for event, _failure in manager.event_observer_failures
    )


def test_loaded_event_observer_failure_is_diagnostic_only() -> None:
    manager = PluginManager(event_sink=_raising_sink)
    event = plugin_loaded("observer-test")

    manager._emit(event)

    assert manager.events[-1] is event
    assert manager.event_observer_failures[-1][0] is event
    assert isinstance(manager.event_observer_failures[-1][1], RuntimeError)
