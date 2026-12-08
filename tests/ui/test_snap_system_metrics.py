from __future__ import annotations

import os
from types import SimpleNamespace

import pytest

from ui.core.qt import QApplication, QGraphicsScene, QPointF
from ui.core.snap_system import SnapSystem
from ui.plugins.canvas_plugin import CanvasPlugin
from ui.items.bus_item import BusItem


@pytest.fixture(scope="session")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    return app if app is not None else QApplication([])


def test_snap_metrics_report_uniform_grid_candidate_reduction_and_latency(qapp):
    scene = QGraphicsScene()
    near_bus = BusItem(
        object_id="BUS-NEAR",
        position=QPointF(0.0, 0.0),
        start=QPointF(-20.0, 0.0),
        end=QPointF(20.0, 0.0),
        attachment_count=2,
    )
    far_bus = BusItem(
        object_id="BUS-FAR",
        position=QPointF(2000.0, 0.0),
        start=QPointF(-20.0, 0.0),
        end=QPointF(20.0, 0.0),
        attachment_count=2,
    )
    scene.addItem(near_bus)
    scene.addItem(far_bus)
    snap = SnapSystem(scene=scene)
    snap.register_item(near_bus)
    snap.register_item(far_bus)

    try:
        result = snap.snap(
            QPointF(-20.0, 0.0),
            allow_grid=False,
            allow_object=True,
            intent="PLACE",
        )

        assert result.snap_type.value == "object"
        assert result.object_id == "BUS-NEAR"
        metrics = snap.last_snap_metrics
        assert metrics["query_mode"] == "uniform_grid"
        assert metrics["registered_item_count"] == 2
        assert metrics["indexed_item_count"] == 2
        assert metrics["broad_phase_candidate_count"] == 1
        assert metrics["visible_candidate_count"] == 1
        assert metrics["unindexed_fallback_count"] == 0
        assert metrics["evaluated_terminal_count"] == 2
        assert metrics["duration_ms"] >= 0.0
        assert metrics["latency"]["count"] == 1
        assert metrics["latency"]["p50_ms"] >= 0.0
        assert metrics["latency"]["p95_ms"] >= 0.0

        metrics["registered_item_count"] = 999
        metrics["latency"]["count"] = 999
        snapshot = snap.last_snap_metrics
        assert snapshot["registered_item_count"] == 2
        assert snapshot["latency"]["count"] == 1

        plugin = CanvasPlugin()
        plugin._composition = SimpleNamespace(snap_system=snap)
        assert plugin.sld_performance_metrics["snap"] == snapshot
    finally:
        snap.dispose()
        scene.clear()


def test_wire_symbol_hit_metrics_identify_compatibility_full_scan(qapp):
    scene = QGraphicsScene()
    bus = BusItem(
        object_id="BUS-WIRE-HIT",
        position=QPointF(0.0, 0.0),
        start=QPointF(-20.0, 0.0),
        end=QPointF(20.0, 0.0),
        attachment_count=2,
    )
    scene.addItem(bus)
    snap = SnapSystem(scene=scene)
    snap.register_item(bus)

    try:
        snap.snap(
            QPointF(0.0, 0.0),
            allow_grid=False,
            allow_object=True,
            intent="WIRE_START",
        )
        metrics = snap.last_snap_metrics
        assert metrics["query_mode"] == "full_scan_symbol_hit"
        assert metrics["registered_item_count"] == 1
        assert metrics["broad_phase_candidate_count"] == 1
        assert metrics["evaluated_terminal_count"] == 2
    finally:
        snap.dispose()
        scene.clear()
