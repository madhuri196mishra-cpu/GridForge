from __future__ import annotations

from types import SimpleNamespace

from ui.core.qt import QPointF
from ui.core.snap_system import SnapResult, SnapSystem, SnapType


def _result(source, *, terminal_id: str, x: float, distance: float) -> SnapResult:
    return SnapResult(
        position=QPointF(x, 0.0),
        snap_type=SnapType.OBJECT,
        object_id="equipment-1",
        source=source,
        terminal_id=terminal_id,
        terminal_name=terminal_id,
        distance=distance,
    )


def _system(monkeypatch, current, previous_live):
    system = SnapSystem(scene=SimpleNamespace(items=lambda: ()))
    monkeypatch.setattr(
        system,
        "_find_object_snap",
        lambda _position, *, allow_item_hit=False, tolerance=None: current,
    )
    monkeypatch.setattr(
        system,
        "_find_matching_registered_snap",
        lambda _position, _previous: previous_live,
    )
    return system


def test_placement_snap_retains_previous_terminal_inside_hysteresis(monkeypatch):
    source = object()
    previous = _result(source, terminal_id="A", x=0.0, distance=5.5)
    challenger = _result(source, terminal_id="B", x=10.0, distance=4.5)
    system = _system(monkeypatch, challenger, previous)

    result = system.snap_stable(
        QPointF(5.5, 0.0),
        previous_result=previous,
        intent="PLACE",
        hysteresis=2.0,
    )

    assert result.terminal_id == "A"
    assert result.distance == 5.5


def test_placement_snap_switches_after_challenger_clears_hysteresis(monkeypatch):
    source = object()
    previous = _result(source, terminal_id="A", x=0.0, distance=6.25)
    challenger = _result(source, terminal_id="B", x=10.0, distance=3.75)
    system = _system(monkeypatch, challenger, previous)

    result = system.snap_stable(
        QPointF(6.25, 0.0),
        previous_result=previous,
        intent="PLACE",
        hysteresis=2.0,
    )

    assert result.terminal_id == "B"


def test_placement_snap_keeps_previous_target_through_exact_ambiguous_tie(monkeypatch):
    source = object()
    previous = _result(source, terminal_id="A", x=0.0, distance=5.0)
    system = _system(monkeypatch, None, previous)

    result = system.snap_stable(
        QPointF(5.0, 0.0),
        previous_result=previous,
        intent="PLACE",
        hysteresis=2.0,
    )

    assert result.terminal_id == "A"


def test_placement_snap_drops_previous_target_when_it_is_no_longer_live(monkeypatch):
    source = object()
    previous = _result(source, terminal_id="A", x=0.0, distance=6.0)
    challenger = _result(source, terminal_id="B", x=10.0, distance=4.0)
    system = _system(monkeypatch, challenger, None)

    result = system.snap_stable(
        QPointF(6.0, 0.0),
        previous_result=previous,
        intent="PLACE",
        hysteresis=2.0,
    )

    assert result.terminal_id == "B"


def test_snap_target_identity_includes_terminal_identity():
    source = object()
    first = _result(source, terminal_id="A", x=0.0, distance=1.0)
    second = _result(source, terminal_id="B", x=0.0, distance=1.0)

    assert not SnapSystem._same_snap_target(first, second)


def test_placement_hysteresis_cannot_exceed_snap_tolerance(monkeypatch):
    system = _system(monkeypatch, None, None)

    import pytest

    with pytest.raises(ValueError, match="must not exceed"):
        system.snap_stable(QPointF(0.0, 0.0), hysteresis=11.0)
