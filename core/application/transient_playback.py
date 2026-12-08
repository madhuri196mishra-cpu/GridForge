"""Application-owned deterministic playback over completed transient samples.

The session consumes immutable presentation read models. It never invokes a
solver, interpolates electrical values, mutates Core state, or dispatches
protection/control commands. A UI scheduler may call tick and project the
returned exact-sample frame on its own thread.
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from math import isfinite, isclose
from threading import RLock
from time import monotonic
from typing import Callable
from uuid import UUID, uuid4

from .revision import ProjectRevision
from .read_models import (
    TransientDiscontinuityReadModel,
    TransientEventReadModel,
    TransientResultPresentationReadModel,
)


@dataclass(frozen=True, slots=True)
class TransientPlaybackSignalSample:
    """One typed signal value copied from an exact recorded source sample."""

    signal_id: str
    label: str
    quantity: str
    unit: str
    value: float
    source_index: int

    def __post_init__(self) -> None:
        for name in ("signal_id", "label", "quantity", "unit"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string.")
            object.__setattr__(self, name, value.strip())
        numeric = float(self.value)
        if not isfinite(numeric):
            raise ValueError("Playback signal value must be finite.")
        if isinstance(self.source_index, bool) or not isinstance(self.source_index, int) or self.source_index < 0:
            raise ValueError("Playback source_index must be a non-negative integer.")
        object.__setattr__(self, "value", numeric)


@dataclass(frozen=True, slots=True)
class TransientPlaybackFrame:
    """Immutable exact-sample frame for a read-only presentation consumer."""

    session_id: UUID
    study_id: UUID
    project_id: str
    activation_generation: int
    source_revision: ProjectRevision
    record_id: UUID | None
    sample_index: int
    simulation_time_s: float
    signals: tuple[TransientPlaybackSignalSample, ...]
    events_reached: tuple[TransientEventReadModel, ...]
    discontinuities_at_sample: tuple[TransientDiscontinuityReadModel, ...]
    playback_state: str

    def __post_init__(self) -> None:
        if not isinstance(self.session_id, UUID) or not isinstance(self.study_id, UUID):
            raise TypeError("Playback frame identities must be UUID values.")
        if not isinstance(self.project_id, str) or not self.project_id.strip():
            raise ValueError("Playback frame project_id must be non-empty.")
        if isinstance(self.activation_generation, bool) or not isinstance(self.activation_generation, int) or self.activation_generation < 1:
            raise ValueError("Playback frame activation_generation must be positive.")
        if not isinstance(self.source_revision, ProjectRevision):
            raise TypeError("Playback frame source_revision must be ProjectRevision.")
        if self.record_id is not None and not isinstance(self.record_id, UUID):
            raise TypeError("Playback frame record_id must be UUID or None.")
        if isinstance(self.sample_index, bool) or not isinstance(self.sample_index, int) or self.sample_index < 0:
            raise ValueError("Playback frame sample_index must be non-negative.")
        time_s = float(self.simulation_time_s)
        if not isfinite(time_s) or time_s < 0.0:
            raise ValueError("Playback frame simulation time must be finite and non-negative.")
        if self.playback_state not in {"stopped", "playing", "paused", "completed", "invalidated"}:
            raise ValueError("Unsupported transient playback state.")
        if not all(isinstance(item, TransientPlaybackSignalSample) for item in self.signals):
            raise TypeError("Playback frame signals must be typed transient signal samples.")
        if any(item.source_index != self.sample_index for item in self.signals):
            raise ValueError("Playback frame signal values must belong to the selected source sample.")
        if not all(isinstance(item, TransientEventReadModel) for item in self.events_reached):
            raise TypeError("Playback frame events must be transient event read models.")
        if not all(isinstance(item, TransientDiscontinuityReadModel) for item in self.discontinuities_at_sample):
            raise TypeError("Playback frame discontinuities must be transient discontinuity read models.")
        object.__setattr__(self, "project_id", self.project_id.strip())
        object.__setattr__(self, "simulation_time_s", time_s)
        object.__setattr__(self, "signals", tuple(self.signals))
        object.__setattr__(self, "events_reached", tuple(self.events_reached))
        object.__setattr__(self, "discontinuities_at_sample", tuple(self.discontinuities_at_sample))


class TransientPlaybackSession:
    """Bounded, deterministic playback cursor over one eligible completed result.

    tick maps wall-clock elapsed time to the latest recorded sample at or
    before the target simulation time. It never interpolates values. The clock
    is injectable so scheduling behavior can be tested deterministically.
    """

    MIN_RATE = 0.1
    MAX_RATE = 16.0

    def __init__(
        self,
        model: TransientResultPresentationReadModel,
        *,
        clock: Callable[[], float] = monotonic,
        playback_rate: float = 1.0,
    ) -> None:
        if not isinstance(model, TransientResultPresentationReadModel):
            raise TypeError("model must be TransientResultPresentationReadModel.")
        if model.status != "completed":
            raise ValueError("Only completed transient study results are eligible for playback.")
        if not model.current or model.historical:
            raise ValueError("Stale or historical results cannot be played over the active SLD.")
        if model.sample_count < 1:
            raise ValueError("Transient playback requires at least one recorded sample.")
        if not model.is_full_source_trajectory:
            raise ValueError(
                "Transient playback requires the full authoritative source trajectory; "
                "bounded windows and down-sampled display projections are not playable."
            )
        if not callable(clock):
            raise TypeError("clock must be callable.")
        self._model = model
        self._clock = clock
        self._lock = RLock()
        self._session_id = uuid4()
        self._sample_index = 0
        self._state = "stopped"
        self._rate = self._validate_rate(playback_rate)
        self._anchor_wall_s: float | None = None
        self._anchor_simulation_s: float | None = None
        self._last_wall_s: float | None = None
        self._invalidation_reason: str | None = None

    @classmethod
    def _validate_rate(cls, rate: float) -> float:
        if isinstance(rate, bool):
            raise TypeError("Playback rate must be numeric, not bool.")
        value = float(rate)
        if not isfinite(value) or not cls.MIN_RATE <= value <= cls.MAX_RATE:
            raise ValueError(f"Playback rate must be between {cls.MIN_RATE:g}x and {cls.MAX_RATE:g}x.")
        return value

    def _wall_time(self, supplied: float | None) -> float:
        raw_value = self._clock() if supplied is None else supplied
        if isinstance(raw_value, bool):
            raise TypeError("Playback wall-clock time must be numeric, not bool.")
        value = float(raw_value)
        if not isfinite(value):
            raise ValueError("Playback wall-clock time must be finite.")
        if self._last_wall_s is not None and value < self._last_wall_s:
            raise ValueError("Playback wall clock must be monotonic.")
        self._last_wall_s = value
        return value

    def _ensure_valid(self) -> None:
        if self._state == "invalidated":
            raise RuntimeError(self._invalidation_reason or "Transient playback session was invalidated.")

    @property
    def session_id(self) -> UUID:
        return self._session_id

    @property
    def state(self) -> str:
        with self._lock:
            return self._state

    @property
    def playback_rate(self) -> float:
        with self._lock:
            return self._rate

    @property
    def sample_index(self) -> int:
        with self._lock:
            return self._sample_index

    @property
    def frame(self) -> TransientPlaybackFrame:
        with self._lock:
            return self._build_frame()

    def _build_frame(self) -> TransientPlaybackFrame:
        self._ensure_valid()
        sample_index = self._sample_index
        time_s = self._model.time_s[sample_index]
        signals = tuple(
            TransientPlaybackSignalSample(
                signal_id=signal.signal_id,
                label=signal.label,
                quantity=signal.quantity,
                unit=signal.unit,
                value=signal.values[sample_index],
                source_index=signal.source_indices[sample_index],
            )
            for signal in self._model.signals
        )
        # Preserve dispatch order and expose events once the exact recorded
        # cursor has reached their recorded marker time. Events between solver
        # samples are therefore not silently skipped; their original time stays
        # on the event read model and no electrical state is inferred.
        events = tuple(
            event for event in self._model.events
            if event.marker_time <= time_s + 1e-12
        )
        discontinuities = tuple(
            item for item in self._model.discontinuities
            if isclose(item.time_s, time_s, rel_tol=0.0, abs_tol=1e-12)
        )
        return TransientPlaybackFrame(
            session_id=self._session_id,
            study_id=self._model.study_id,
            project_id=self._model.project_id,
            activation_generation=self._model.activation_generation,
            source_revision=self._model.source_revision,
            record_id=self._model.record_id,
            sample_index=sample_index,
            simulation_time_s=time_s,
            signals=signals,
            events_reached=events,
            discontinuities_at_sample=discontinuities,
            playback_state=self._state,
        )

    def play(self, *, now_s: float | None = None) -> TransientPlaybackFrame:
        with self._lock:
            self._ensure_valid()
            if self._state == "playing":
                return self._build_frame()
            now = self._wall_time(now_s)
            if self._sample_index >= self._model.sample_count - 1:
                self._sample_index = 0
            self._anchor_wall_s = now
            self._anchor_simulation_s = self._model.time_s[self._sample_index]
            self._state = "playing"
            return self._build_frame()

    def _advance_to(self, now: float) -> float:
        assert self._anchor_wall_s is not None
        assert self._anchor_simulation_s is not None
        target = self._anchor_simulation_s + max(0.0, now - self._anchor_wall_s) * self._rate
        times = self._model.time_s
        self._sample_index = max(0, min(bisect_right(times, target) - 1, len(times) - 1))
        if target >= times[-1]:
            self._sample_index = len(times) - 1
            self._state = "completed"
            self._anchor_wall_s = None
            self._anchor_simulation_s = None
        return target

    def tick(self, *, now_s: float | None = None) -> TransientPlaybackFrame:
        """Advance to an exact recorded sample; call from a bounded UI scheduler."""
        with self._lock:
            self._ensure_valid()
            if self._state != "playing":
                return self._build_frame()
            now = self._wall_time(now_s)
            self._advance_to(now)
            return self._build_frame()

    def pause(self, *, now_s: float | None = None) -> TransientPlaybackFrame:
        with self._lock:
            self._ensure_valid()
            if self._state == "playing":
                self.tick(now_s=now_s)
                if self._state == "playing":
                    self._state = "paused"
                    self._anchor_wall_s = None
                    self._anchor_simulation_s = None
            return self._build_frame()

    def stop(self) -> TransientPlaybackFrame:
        with self._lock:
            self._ensure_valid()
            self._sample_index = 0
            self._state = "stopped"
            self._anchor_wall_s = None
            self._anchor_simulation_s = None
            return self._build_frame()

    def seek_sample(self, sample_index: int, *, now_s: float | None = None) -> TransientPlaybackFrame:
        with self._lock:
            self._ensure_valid()
            if isinstance(sample_index, bool) or not isinstance(sample_index, int):
                raise TypeError("sample_index must be an integer.")
            if not 0 <= sample_index < self._model.sample_count:
                raise IndexError("sample_index is outside the recorded transient result.")
            was_playing = self._state == "playing"
            now = self._wall_time(now_s) if was_playing else None
            self._sample_index = sample_index
            if was_playing and sample_index == self._model.sample_count - 1:
                self._state = "completed"
                self._anchor_wall_s = None
                self._anchor_simulation_s = None
            elif was_playing:
                self._anchor_wall_s = now
                self._anchor_simulation_s = self._model.time_s[sample_index]
            elif self._state == "completed":
                self._state = "paused"
            return self._build_frame()

    def step(self, samples: int) -> TransientPlaybackFrame:
        with self._lock:
            self._ensure_valid()
            if isinstance(samples, bool) or not isinstance(samples, int) or samples == 0:
                raise ValueError("step requires a non-zero integer sample count.")
            if self._state == "playing":
                self.pause()
            self._sample_index = max(0, min(self._sample_index + samples, self._model.sample_count - 1))
            if self._state in {"stopped", "completed"}:
                self._state = "paused"
            return self._build_frame()

    def set_rate(self, rate: float, *, now_s: float | None = None) -> TransientPlaybackFrame:
        with self._lock:
            self._ensure_valid()
            value = self._validate_rate(rate)
            if self._state == "playing":
                now = self._wall_time(now_s)
                target = self._advance_to(now)
                if self._state == "playing":
                    # Retain the fractional simulation-time remainder when the
                    # rate changes; the visible frame still uses exact samples.
                    self._anchor_wall_s = now
                    self._anchor_simulation_s = target
            self._rate = value
            return self._build_frame()

    def invalidate(self, reason: str) -> None:
        """Stop the session when project activation/revision eligibility changes."""
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("An explicit playback invalidation reason is required.")
        with self._lock:
            self._state = "invalidated"
            self._invalidation_reason = reason.strip()
            self._anchor_wall_s = None
            self._anchor_simulation_s = None


__all__ = [
    "TransientPlaybackFrame",
    "TransientPlaybackSignalSample",
    "TransientPlaybackSession",
]
