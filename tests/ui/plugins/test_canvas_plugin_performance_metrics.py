from types import SimpleNamespace

import pytest

from ui.plugins.canvas_plugin import CanvasPlugin


def test_sld_performance_metrics_exposes_viewport_property_and_application_refresh():
    plugin = CanvasPlugin()
    viewport_metrics = {
        "paint": {"count": 4, "p50_ms": 2.0, "p95_ms": 4.0, "max_ms": 4.0},
        "input_dispatch": {
            "mouse_move": {
                "count": 3,
                "p50_ms": 0.5,
                "p95_ms": 1.0,
                "max_ms": 1.0,
            }
        },
    }
    plugin._composition = SimpleNamespace(
        sld_canvas_projection=None,
        view=SimpleNamespace(last_view_metrics=viewport_metrics),
    )
    refresh_metrics = {
        "event_type": "NetworkChanged",
        "duration_seconds": 0.012,
        "succeeded": True,
    }
    plugin.bind_application_refresh_metrics_provider(lambda: dict(refresh_metrics))

    event_delivery_metrics = {"received_count": 2, "delivered_count": 1, "pending_count": 1}
    plugin.bind_ui_event_delivery_metrics_provider(lambda: dict(event_delivery_metrics))

    metrics = plugin.sld_performance_metrics

    assert metrics["viewport"] == viewport_metrics
    assert metrics["application_refresh"] == refresh_metrics
    assert metrics["ui_event_delivery"] == event_delivery_metrics


def test_application_refresh_metrics_provider_must_be_callable():
    plugin = CanvasPlugin()

    with pytest.raises(TypeError):
        plugin.bind_application_refresh_metrics_provider(object())


def test_ui_event_delivery_metrics_provider_must_be_callable():
    plugin = CanvasPlugin()

    with pytest.raises(TypeError):
        plugin.bind_ui_event_delivery_metrics_provider(object())
