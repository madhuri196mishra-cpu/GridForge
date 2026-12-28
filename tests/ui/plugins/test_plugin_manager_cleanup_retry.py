from __future__ import annotations

import pytest

from ui.plugins.plugin_context import PluginContext
from ui.plugins.plugin_events import PluginEventType
from ui.plugins.plugin_manager import PluginDefinition, PluginManager


class _PartialPlugin:
    def __init__(self) -> None:
        self.initialize_calls = 0
        self.shutdown_calls = 0
        self.fail_shutdown_calls = 2

    def initialize(self, context):
        self.initialize_calls += 1
        raise RuntimeError("initialization acquired a resource then failed")

    def shutdown(self):
        self.shutdown_calls += 1
        if self.shutdown_calls <= self.fail_shutdown_calls:
            raise RuntimeError("partial cleanup failed")


def _manager():
    manager = PluginManager(definitions=(PluginDefinition("partial"),))
    plugin = _PartialPlugin()
    manager.registry.register("partial", plugin, enabled=True)
    manager.set_context("partial", PluginContext())
    return manager, plugin


def _cause_failed_compensation(manager):
    with pytest.raises(ExceptionGroup):
        manager.initialize("partial")


def test_failed_initialization_compensation_is_canonical_cleanup_pending() -> None:
    manager, plugin = _manager()

    _cause_failed_compensation(manager)

    state = manager.state_store.require("partial")
    assert state.registered
    assert not state.initialized
    assert state.cleanup_pending
    assert manager.registry.contains("partial")
    assert manager.cleanup_pending_plugin_ids == ("partial",)
    assert plugin.shutdown_calls == 1


def test_reinitialization_is_rejected_until_cleanup_succeeds() -> None:
    manager, plugin = _manager()
    _cause_failed_compensation(manager)

    with pytest.raises(RuntimeError, match="pending cleanup"):
        manager.initialize("partial")

    assert plugin.initialize_calls == 1
    assert manager.state_store.require("partial").cleanup_pending


def test_unload_retries_cleanup_and_preserves_pending_state_after_retry_failure() -> None:
    manager, plugin = _manager()
    _cause_failed_compensation(manager)

    with pytest.raises(Exception):
        manager.unload("partial")

    assert plugin.shutdown_calls == 2
    assert manager.registry.contains("partial")
    assert manager.state_store.require("partial").cleanup_pending

    manager.unload("partial")

    assert plugin.shutdown_calls == 3
    assert not manager.registry.contains("partial")
    assert not manager.state_store.contains("partial")
    assert manager.cleanup_pending_plugin_ids == ()


def test_shutdown_all_retries_cleanup_pending_uninitialized_plugins() -> None:
    manager, plugin = _manager()
    _cause_failed_compensation(manager)

    with pytest.raises(ExceptionGroup):
        manager.shutdown_all()

    assert plugin.shutdown_calls == 2
    assert manager.registry.contains("partial")
    assert manager.state_store.require("partial").cleanup_pending

    manager.shutdown_all()

    assert plugin.shutdown_calls == 3
    assert manager.registry.contains("partial")
    assert not manager.state_store.require("partial").cleanup_pending


def test_cleanup_retry_events_distinguish_retry_and_completion() -> None:
    manager, _plugin = _manager()
    _cause_failed_compensation(manager)

    with pytest.raises(Exception):
        manager.unload("partial")
    manager.unload("partial")

    retry_failures = [
        event for event in manager.events
        if getattr(event, "operation", None) == "cleanup_retry"
    ]
    completions = [
        event for event in manager.events
        if event.event_type is PluginEventType.SHUTDOWN
        and event.metadata.get("cleanup_completed")
    ]
    assert retry_failures
    assert completions
    assert completions[-1].metadata["cleanup_pending"] is False



def test_pending_cleanup_blocks_disable_and_unregistration() -> None:
    manager, plugin = _manager()
    _cause_failed_compensation(manager)

    with pytest.raises(RuntimeError, match="pending cleanup"):
        manager.enable("partial")
    with pytest.raises(RuntimeError, match="pending cleanup"):
        manager.disable("partial")
    with pytest.raises(RuntimeError, match="cleanup-pending"):
        manager.registry.unregister("partial", shutdown=False)

    assert manager.registry.contains("partial")
    assert manager.state_store.require("partial").cleanup_pending
    assert plugin.shutdown_calls == 1


def test_failed_compensation_event_marks_pending_cleanup() -> None:
    manager, _plugin = _manager()
    _cause_failed_compensation(manager)

    failures = [
        event for event in manager.events
        if getattr(event, "operation", None) == "rollback_shutdown"
    ]
    assert failures
    assert failures[-1].metadata["cleanup_pending"] is True
    assert manager.state_store.require("partial").cleanup_pending
