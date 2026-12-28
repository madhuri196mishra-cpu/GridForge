from __future__ import annotations

from types import SimpleNamespace

from ui.panels.ct_secondary_channel_editor import CTSecondaryChannelEditor
from ui.panels.default_panels import PropertiesPanelWidget
from core.application.events import ApplicationEvent
from ui.plugins.shell_plugin import ShellPlugin
from ui.plugins.status_plugin import StatusPlugin
from ui.panels.voltage_transformer_secondary_circuit_panel import (
    VoltageTransformerSecondaryCircuitPanel,
)


class _EventBus:
    def __init__(self) -> None:
        self.subscriptions: list[tuple[type, object]] = []

    def subscribe(self, event_type: type, callback: object) -> None:
        self.subscriptions.append((event_type, callback))

    def unsubscribe(self, event_type: type, callback: object) -> None:
        self.subscriptions.remove((event_type, callback))


class _Signal:
    def __init__(self) -> None:
        self.callbacks: list[object] = []

    def connect(self, callback: object) -> None:
        self.callbacks.append(callback)

    def disconnect(self, callback: object) -> None:
        self.callbacks.remove(callback)


def test_ct_secondary_editor_unbinds_exact_application_callback(qapp, monkeypatch) -> None:
    editor = CTSecondaryChannelEditor()
    monkeypatch.setattr(editor, "_refresh_channels", lambda: None)
    bus = _EventBus()
    application = SimpleNamespace(
        execute=lambda command: None,
        read_measurement_channel_configurations=lambda *args: (),
        read_measurement_channels=lambda *args: (),
        event_bus=bus,
    )

    editor.bind_application(application)
    assert len(bus.subscriptions) == 1

    editor.unbind_application()

    assert bus.subscriptions == []
    assert editor._application is None
    assert editor._event_callback is None
    editor.unbind_application()


def test_pt_cvt_editor_unbinds_exact_application_callback(qapp, monkeypatch) -> None:
    editor = VoltageTransformerSecondaryCircuitPanel()
    monkeypatch.setattr(editor, "_refresh", lambda: None)
    bus = _EventBus()
    application = SimpleNamespace(
        read_instrumentation_wiring=lambda *args: (),
        add_instrumentation_wiring_record=lambda *args: None,
        update_instrumentation_wiring_record=lambda *args: None,
        event_bus=bus,
    )

    editor.bind_application(application)
    assert len(bus.subscriptions) == 1

    editor.unbind_application()

    assert bus.subscriptions == []
    assert editor._application is None
    assert editor._event_callback is None
    editor.unbind_application()


def test_properties_panel_disconnects_exact_controller_callbacks(qapp) -> None:
    panel = PropertiesPanelWidget()
    tool_changed = _Signal()
    state_changed = _Signal()
    panel._creation_controller = object()
    panel._configuration_signal_bindings = [
        (tool_changed, panel._on_tool_changed),
        (state_changed, panel._refresh_commit_network_action),
    ]
    tool_changed.connect(panel._on_tool_changed)
    state_changed.connect(panel._refresh_commit_network_action)

    panel.unbind_configuration_runtime()

    assert tool_changed.callbacks == []
    assert state_changed.callbacks == []
    assert panel._configuration_signal_bindings == []
    assert panel._creation_controller is None
    assert panel._application is None


def test_properties_panel_retains_failed_disconnect_for_retry(qapp) -> None:
    panel = PropertiesPanelWidget()

    class _RetrySignal(_Signal):
        def __init__(self) -> None:
            super().__init__()
            self.fail = True

        def disconnect(self, callback: object) -> None:
            if self.fail:
                raise ValueError("disconnect failed")
            super().disconnect(callback)

    signal = _RetrySignal()
    callback = panel._on_tool_changed
    signal.connect(callback)
    panel._configuration_signal_bindings = [(signal, callback)]

    try:
        panel.unbind_configuration_runtime()
    except ExceptionGroup as exc:
        assert "runtime observer teardown failed" in str(exc)
    else:
        raise AssertionError("Expected controller disconnect failure")

    assert panel._configuration_signal_bindings == [(signal, callback)]

    signal.fail = False
    panel.unbind_configuration_runtime()
    assert signal.callbacks == []
    assert panel._configuration_signal_bindings == []

def test_status_plugin_shutdown_unsubscribes_authoritative_observers(qapp) -> None:
    plugin = StatusPlugin()
    signal = _Signal()
    callback = lambda: None
    signal.connect(callback)
    bus = _EventBus()
    event_callback = lambda event: None
    bus.subscribe(ApplicationEvent, event_callback)

    class _ProjectAdapter:
        def __init__(self) -> None:
            self.callbacks = [lambda change: None]

        def unsubscribe(self, handler: object) -> None:
            self.callbacks.remove(handler)

    adapter = _ProjectAdapter()
    project_callback = adapter.callbacks[0]
    plugin._status_callbacks = [(signal, callback)]
    plugin._application_event_handler = event_callback
    plugin._project_change_handler = project_callback
    plugin._application_event_subscribed = True
    plugin._project_change_subscribed = True
    plugin._status_sources = (bus, object(), adapter)

    plugin.shutdown()

    assert signal.callbacks == []
    assert bus.subscriptions == []
    assert adapter.callbacks == []
    assert plugin._status_callbacks == []
    assert plugin._status_sources is None


def test_shell_plugin_retries_context_unsubscribe_after_failed_cleanup() -> None:
    plugin = ShellPlugin()

    class _ContextStore:
        def __init__(self) -> None:
            self.callbacks = [plugin._refresh_engineering_context_label]
            self.fail = True

        def unsubscribe(self, callback: object) -> None:
            if self.fail:
                raise RuntimeError("unsubscribe failed")
            self.callbacks.remove(callback)

    store = _ContextStore()
    plugin._engineering_context_store = store
    plugin._engineering_context_subscribed = True

    try:
        plugin.shutdown()
    except RuntimeError as exc:
        assert "unsubscribe failed" in str(exc)
    else:
        raise AssertionError("Expected context-store unsubscribe failure")

    assert plugin._engineering_context_store is store
    assert store.callbacks == [plugin._refresh_engineering_context_label]

    store.fail = False
    plugin.shutdown()
    assert store.callbacks == []
    assert plugin._engineering_context_store is None

def test_panels_plugin_retries_properties_observer_teardown_after_failed_initialization(
    qapp, monkeypatch
) -> None:
    from ui.plugins.panels_plugin import PanelsPlugin

    plugin = PanelsPlugin()
    calls = 0

    class _PropertiesPanel:
        def unbind_configuration_runtime(self) -> None:
            nonlocal calls
            calls += 1
            if calls == 1:
                raise RuntimeError("observer disconnect failed")

    # Model the exact failed-initialization state: ownership was retained for
    # compensation, but PluginManager correctly kept initialized=False.
    plugin._panels = {"properties": _PropertiesPanel()}
    plugin._initialized = False
    monkeypatch.setattr(plugin, "_remove_dock", lambda dock: None)

    try:
        plugin.shutdown()
    except RuntimeError as exc:
        assert "observer disconnect failed" in str(exc)
    else:
        raise AssertionError("Expected first observer teardown attempt to fail")

    assert plugin._panels["properties"] is not None
    assert plugin.initialized is False

    # The cleanup retry must run despite initialized=False and only release
    # retained plugin ownership after the observer disconnect succeeds.
    plugin.shutdown()

    assert calls == 2
    assert plugin._panels == {}
    assert plugin.initialized is False

def test_ct_transient_editor_releases_partial_lifecycle_subscriptions(qapp, monkeypatch) -> None:
    from core.application.events import CTTransientModelChanged, ProjectClosed, ProjectLoaded
    from ui.panels.ct_transient_model_editor import CTTransientModelEditor

    class _Bus:
        def __init__(self) -> None:
            self.subscriptions: list[tuple[type, object]] = []

        def subscribe(self, event_type: type, callback: object) -> None:
            if event_type is ProjectClosed:
                raise RuntimeError("second lifecycle subscription failed")
            self.subscriptions.append((event_type, callback))

        def unsubscribe(self, event_type: type, callback: object) -> None:
            self.subscriptions.remove((event_type, callback))

    editor = CTTransientModelEditor()
    monkeypatch.setattr(editor, "_refresh_model", lambda: None)
    bus = _Bus()
    application = SimpleNamespace(
        ct_transient_model_service=SimpleNamespace(configure=lambda *args: None),
        event_bus=bus,
    )

    try:
        editor.bind_application(application)
    except RuntimeError as exc:
        assert "second lifecycle subscription failed" in str(exc)
    else:
        raise AssertionError("Expected partial lifecycle subscription failure")

    assert (CTTransientModelChanged, editor._event_callback) in bus.subscriptions
    assert (ProjectLoaded, editor._lifecycle_callback) in bus.subscriptions

    editor.dispose()

    assert bus.subscriptions == []
    assert editor._application is None
    assert editor._event_callback is None
    assert editor._lifecycle_callback is None

