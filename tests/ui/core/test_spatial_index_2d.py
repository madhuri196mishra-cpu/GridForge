from __future__ import annotations

import pytest

from ui.core.spatial_index_2d import UniformGridSpatialIndex2D


def test_uniform_grid_returns_only_intersecting_local_bounds():
    index = UniformGridSpatialIndex2D(cell_size=100.0)
    index.insert(1, (-10.0, -10.0, 20.0, 20.0))
    index.insert(2, (500.0, 500.0, 20.0, 20.0))

    assert index.query((-5.0, -5.0, 10.0, 10.0)) == {1}
    assert index.query((490.0, 490.0, 40.0, 40.0)) == {2}
    assert index.query((1000.0, 1000.0, 10.0, 10.0)) == set()


def test_uniform_grid_handles_negative_coordinates_and_cell_boundaries():
    index = UniformGridSpatialIndex2D(cell_size=64.0)
    index.insert(1, (-64.0, -64.0, 0.0, 0.0))
    index.insert(2, (0.0, 0.0, 64.0, 64.0))

    assert index.query((-64.0, -64.0, 0.0, 0.0)) == {1}
    assert index.query((64.0, 64.0, 0.0, 0.0)) == {2}


def test_uniform_grid_replaces_and_removes_item_bounds():
    index = UniformGridSpatialIndex2D(cell_size=32.0)
    index.insert(7, (0.0, 0.0, 10.0, 10.0))
    index.insert(7, (200.0, 200.0, 10.0, 10.0))

    assert index.query((0.0, 0.0, 10.0, 10.0)) == set()
    assert index.query((200.0, 200.0, 10.0, 10.0)) == {7}
    index.remove(7)
    assert index.item_count == 0
    assert index.query((200.0, 200.0, 10.0, 10.0)) == set()


def test_uniform_grid_keeps_very_large_bounds_in_overflow_set():
    index = UniformGridSpatialIndex2D(cell_size=1.0)
    index.insert(9, (-10000.0, -10000.0, 20000.0, 20000.0))

    assert index.query((123.0, 456.0, 1.0, 1.0)) == {9}
    assert index.query((50000.0, 50000.0, 1.0, 1.0)) == set()


@pytest.mark.parametrize(
    "bounds",
    [
        (0.0, 0.0, -1.0, 1.0),
        (0.0, 0.0, 1.0, float("inf")),
        (0.0, 0.0, float("nan"), 1.0),
    ],
)
def test_uniform_grid_rejects_invalid_bounds(bounds):
    index = UniformGridSpatialIndex2D()
    with pytest.raises(ValueError):
        index.insert(1, bounds)


def test_snap_system_refreshes_bus_index_after_rotation(qapp):
    from ui.core.qt import QGraphicsScene, QPointF
    from ui.core.snap_system import SnapSystem, SnapType
    from ui.items.bus_item import BusItem

    scene = QGraphicsScene()
    bus = BusItem(
        "BUS-001",
        position=QPointF(0.0, 0.0),
        start=QPointF(-50.0, 0.0),
        end=QPointF(50.0, 0.0),
        attachment_count=3,
    )
    scene.addItem(bus)
    snap = SnapSystem(scene=scene, tolerance=5.0)
    snap.register_item(bus)

    old_anchor = bus.attachment_position("attachment-2")
    old_result = snap.snap(old_anchor, allow_grid=False)
    assert old_result.snap_type is SnapType.OBJECT
    assert old_result.object_id == "BUS-001"

    bus.set_orientation(90.0)
    new_anchor = bus.attachment_position("attachment-2")
    new_result = snap.snap(new_anchor, allow_grid=False)
    assert new_result.snap_type is SnapType.OBJECT
    assert new_result.object_id == "BUS-001"

    stale_result = snap.snap(old_anchor, allow_grid=False)
    assert stale_result.snap_type is SnapType.NONE

    snap.dispose()
    scene.removeItem(bus)
