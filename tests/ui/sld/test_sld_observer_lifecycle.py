from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.application.events import ProjectClosed, ProjectLoaded, SLDPresentationChanged
from ui.sld.sld_controller import SLDController
from ui.sld.sld_layer_manager_widget import SLDLayerManagerWidget
from ui.sld.sld_projection_manager import SLDProjectionManager


class _EventBus:
    def __init__(self, *, fail_subscribe=None, fail_unsubscribe=None) -> None:
        self.subscriptions: list[tuple[type, object]] = []
        self.fail_subscribe = fail_subscribe
        self.fail_unsubscribe = fail_unsubscribe

    def subscribe(self, event_type: type, callback: object) -> None:
        if event_type is self.fail_subscribe:
            raise RuntimeError(f"subscribe failed: {event_type.__name__}")
        self.subscriptions.append((event_type, callback))

    def unsubscribe(self, event_type: type, callback: object) -> None:
        if event_type is self.fail_unsubscribe:
            self.fail_unsubscribe = None
            raise RuntimeError(f"unsubscribe failed: {event_type.__name__}")
        self.subscriptions.remove((event_type, callback))


def _application(bus):
    return SimpleNamespace(event_bus=bus, project_lifecycle=None)


def test_layer_manager_rolls_back_partial_observer_acquisition(qapp) -> None:
    bus = _EventBus(fail_subscribe=ProjectLoaded)
    controller = SimpleNamespace(application=_application(bus), active_document=None)

    with pytest.raises(RuntimeError, match="subscribe failed"):
        SLDLayerManagerWidget(sld_controller=controller)

    assert bus.subscriptions == []


def test_layer_manager_retries_exact_failed_observer_disconnect(qapp) -> None:
    bus = _EventBus(fail_unsubscribe=ProjectClosed)
    controller = SimpleNamespace(application=_application(bus), active_document=None)
    widget = SLDLayerManagerWidget(sld_controller=controller)

    assert [item[0] for item in bus.subscriptions] == [
        SLDPresentationChanged, ProjectLoaded, ProjectClosed,
    ]

    with pytest.raises(BaseExceptionGroup, match="cleanup remains retryable"):
        widget.dispose()

    assert [item[0] for item in bus.subscriptions] == [ProjectClosed]
    assert widget._event_subscriptions == [(ProjectClosed, widget._on_project_lifecycle_changed)]

    widget.dispose()

    assert bus.subscriptions == []
    assert widget._event_bus is None
    assert widget._disposed is True


def test_sld_controller_retries_exact_project_observer_disconnect() -> None:
    bus = _EventBus(fail_unsubscribe=ProjectClosed)
    controller = SLDController(
        projection_manager=SLDProjectionManager(),
        application=_application(bus),
    )

    with pytest.raises(BaseExceptionGroup, match="cleanup remains retryable"):
        controller.dispose()

    assert [item[0] for item in bus.subscriptions] == [ProjectClosed]
    assert controller._project_event_subscriptions == [
        (ProjectClosed, controller._on_project_closed)
    ]

    controller.dispose()

    assert bus.subscriptions == []
    assert controller._project_event_subscriptions == []
    assert controller._disposed is True


def test_sld_controller_rolls_back_partial_project_observer_acquisition() -> None:
    bus = _EventBus(fail_subscribe=ProjectClosed)

    with pytest.raises(RuntimeError, match="subscribe failed"):
        SLDController(
            projection_manager=SLDProjectionManager(),
            application=_application(bus),
        )

    assert bus.subscriptions == []
