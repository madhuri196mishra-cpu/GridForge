from dataclasses import replace
from uuid import uuid4

import pytest

from core.application.read_models import (
    TransientEventReadModel,
    TransientResultPresentationReadModel,
    TransientSignalReadModel,
)
from core.application.revision import ProjectRevision
from core.application.transient_playback import TransientPlaybackSession


def make_model(*, current=True, historical=False, status="completed", events=()):
    return TransientResultPresentationReadModel(
        study_id=uuid4(),
        project_id="project-1",
        activation_generation=3,
        source_revision=ProjectRevision(model_revision=4, topology_revision=5),
        study_type="transient_stability",
        status=status,
        message="",
        current=current,
        historical=historical,
        record_id=uuid4() if historical else None,
        saved_at="2026-12-01T00:00:00Z" if historical else None,
        time_s=(0.0, 0.1, 0.4),
        signals=(
            TransientSignalReadModel(
                signal_id="bus:B1:voltage",
                label="Bus B1 voltage",
                quantity="voltage",
                unit="pu",
                values=(1.0, 0.98, 0.95),
                source_indices=(0, 1, 2),
                bus_id="B1",
            ),
        ),
        events=tuple(events),
    )


def make_event(event_id, time_s=0.1):
    return TransientEventReadModel(
        event_id=event_id,
        event_type="breaker_open",
        scheduled_time=time_s,
        dispatch_time=time_s,
        priority=10,
        description="Recorded breaker transition",
        status="succeeded",
    )


def test_playback_uses_exact_recorded_samples_without_interpolation():
    session = TransientPlaybackSession(make_model())
    first = session.play(now_s=100.0)
    assert first.sample_index == 0
    assert first.simulation_time_s == 0.0
    assert first.signals[0].value == 1.0

    middle = session.tick(now_s=100.25)
    assert middle.sample_index == 1
    assert middle.simulation_time_s == 0.1
    assert middle.signals[0].value == 0.98
    assert middle.signals[0].source_index == 1

    final = session.tick(now_s=100.5)
    assert final.sample_index == 2
    assert final.simulation_time_s == 0.4
    assert final.signals[0].value == 0.95
    assert final.playback_state == "completed"


def test_pause_resume_and_rate_change_preserve_simulation_cursor():
    session = TransientPlaybackSession(make_model())
    session.play(now_s=10.0)
    paused = session.pause(now_s=10.15)
    assert paused.playback_state == "paused"
    assert paused.sample_index == 1

    session.play(now_s=10.15)
    session.set_rate(2.0, now_s=10.15)
    advanced = session.tick(now_s=10.31)
    assert advanced.sample_index == 2
    assert advanced.playback_state == "completed"


def test_seek_step_and_stop_operate_on_sample_indices():
    session = TransientPlaybackSession(make_model())
    stepped = session.step(1)
    assert stepped.sample_index == 1
    assert stepped.playback_state == "paused"

    sought = session.seek_sample(2)
    assert sought.sample_index == 2
    assert sought.simulation_time_s == 0.4

    stopped = session.stop()
    assert stopped.sample_index == 0
    assert stopped.playback_state == "stopped"


def test_simultaneous_events_are_grouped_at_the_exact_recorded_sample():
    model = make_model(events=(make_event("event-a"), make_event("event-b")))
    session = TransientPlaybackSession(model)
    session.seek_sample(1)
    frame = session.frame
    assert tuple(event.event_id for event in frame.events_reached) == ("event-a", "event-b")


@pytest.mark.parametrize(
    "kwargs",
    (
        {"current": False},
        {"historical": True, "current": False},
        {"status": "cancelled"},
        {"status": "failed"},
    ),
)
def test_playback_rejects_stale_historical_or_incomplete_results(kwargs):
    with pytest.raises(ValueError):
        TransientPlaybackSession(make_model(**kwargs))


def test_playback_rate_is_bounded():
    with pytest.raises(ValueError, match="between"):
        TransientPlaybackSession(make_model(), playback_rate=32.0)
    session = TransientPlaybackSession(make_model())
    with pytest.raises(ValueError, match="between"):
        session.set_rate(0.01)


def test_wall_clock_must_be_monotonic():
    session = TransientPlaybackSession(make_model())
    session.play(now_s=5.0)
    with pytest.raises(ValueError, match="monotonic"):
        session.tick(now_s=4.0)


def test_invalidation_prevents_further_frame_access():
    session = TransientPlaybackSession(make_model())
    session.invalidate("project activation changed")
    with pytest.raises(RuntimeError, match="activation changed"):
        _ = session.frame


def test_events_between_solver_samples_are_not_dropped():
    model = make_model(events=(make_event("between-samples", time_s=0.25),))
    session = TransientPlaybackSession(model)
    session.seek_sample(1)
    assert session.frame.events_reached == ()
    session.seek_sample(2)
    assert tuple(event.event_id for event in session.frame.events_reached) == ("between-samples",)
    assert session.frame.events_reached[0].marker_time == 0.25


def test_rate_change_preserves_fractional_simulation_time():
    session = TransientPlaybackSession(make_model())
    session.play(now_s=10.0)
    session.set_rate(2.0, now_s=10.05)
    frame = session.tick(now_s=10.09)
    assert frame.sample_index == 1
    assert frame.simulation_time_s == 0.1


def test_playback_rejects_bounded_or_downsampled_presentation():
    full = make_model()
    signal = replace(
        full.signals[0],
        values=(1.0, 0.95),
        source_indices=(0, 2),
    )
    bounded = replace(
        full,
        time_s=(0.0, 0.4),
        signals=(signal,),
        source_indices=(0, 2),
        source_sample_count=3,
        display_policy="deterministic_downsample",
    )
    with pytest.raises(ValueError, match="full authoritative source trajectory"):
        TransientPlaybackSession(bounded)
