from __future__ import annotations

import os
from threading import Thread, get_ident

import pytest

from core.application.event_bus import ApplicationEventBus
from core.application.events import NetworkChanged
from ui.core.qt import QApplication
from ui.events.update_boundary import UIUpdateBoundary
from ui.projection.ui_projection_coordinator import UIProjectionCoordinator


@pytest.fixture(scope="session")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    return app if app is not None else QApplication([])


class RecordingProjection:
    event_types = (NetworkChanged,)

    def __init__(self):
        self.events = []

    def refresh(self, event):
        self.events.append(event)


def test_queued_boundary_reports_backlog_and_queue_wait(qapp):
    bus = ApplicationEventBus()
    projection = RecordingProjection()
    coordinator = UIProjectionCoordinator(projections=(projection,))
    boundary = UIUpdateBoundary(
        event_bus=bus,
        projection_coordinator=coordinator,
        queued=True,
    )
    boundary.subscribe()

    main_thread_id = get_ident()
    publisher = Thread(
        target=lambda: (
            bus.publish(NetworkChanged(operation="model.create_bus")),
            bus.publish(NetworkChanged(operation="model.update_bus")),
        )
    )
    publisher.start()
    publisher.join()

    pending = boundary.delivery_metrics
    assert pending["received_count"] == 2
    assert pending["delivered_count"] == 0
    assert pending["pending_count"] == 2
    assert pending["max_pending_count"] == 2
    assert pending["received_by_event_type"] == {"NetworkChanged": 2}

    qapp.processEvents()

    delivered = boundary.delivery_metrics
    assert delivered["received_count"] == 2
    assert delivered["delivered_count"] == 2
    assert delivered["pending_count"] == 0
    assert delivered["max_pending_count"] == 2
    assert delivered["queue_wait"]["count"] == 2
    assert delivered["delivery"]["count"] == 2
    assert delivered["last_event_type"] == "NetworkChanged"
    assert delivered["last_delivery_succeeded"] is True
    assert delivered["last_publisher_thread_id"] != main_thread_id
    assert delivered["last_delivery_thread_id"] == main_thread_id
    assert len(projection.events) == 2
    assert projection.events[0].operation == "model.create_bus"
    assert projection.events[1].operation == "model.update_bus"

    boundary.dispose()


def test_synchronous_boundary_reports_delivery_without_queue_wait():
    bus = ApplicationEventBus()
    projection = RecordingProjection()
    coordinator = UIProjectionCoordinator(projections=(projection,))
    boundary = UIUpdateBoundary(
        event_bus=bus,
        projection_coordinator=coordinator,
        queued=False,
    )
    boundary.subscribe()

    bus.publish(NetworkChanged(operation="model.create_bus"))

    metrics = boundary.delivery_metrics
    assert metrics["queued"] is False
    assert metrics["received_count"] == 1
    assert metrics["delivered_count"] == 1
    assert metrics["pending_count"] == 0
    assert metrics["queue_wait"]["count"] == 0
    assert metrics["delivery"]["count"] == 1
    assert len(projection.events) == 1

    boundary.dispose()


def test_delivery_metrics_are_defensive_snapshots():
    bus = ApplicationEventBus()
    projection = RecordingProjection()
    boundary = UIUpdateBoundary(
        event_bus=bus,
        projection_coordinator=UIProjectionCoordinator(projections=(projection,)),
    )

    metrics = boundary.delivery_metrics
    metrics["received_by_event_type"]["InjectedEvent"] = 99
    assert "InjectedEvent" not in boundary.delivery_metrics["received_by_event_type"]

    boundary.dispose()
