"""Retryable ownership for Qt timer-like resources.

The registry deliberately depends only on the small stop() protocol so its
failure and retry behavior can be inspected without creating a Qt application.
"""

from __future__ import annotations

from typing import Any


class OwnedTimerRegistry:
    """Track timers and retain failed stops so composition cleanup can retry."""

    def __init__(self) -> None:
        self._timers: list[Any] = []

    @property
    def pending_count(self) -> int:
        return len(self._timers)

    def register(self, timer: Any) -> Any:
        stop = getattr(timer, "stop", None)
        if not callable(stop):
            raise TypeError("Owned timer must expose stop().")
        if not any(existing is timer for existing in self._timers):
            self._timers.append(timer)
        return timer

    def discard(self, timer: Any) -> None:
        self._timers = [existing for existing in self._timers if existing is not timer]

    def stop_all(self) -> None:
        """Stop every owned timer; failed stops remain registered for retry."""
        remaining: list[Any] = []
        errors: list[BaseException] = []
        for timer in tuple(self._timers):
            try:
                timer.stop()
            except BaseException as exc:
                remaining.append(timer)
                errors.append(exc)
        self._timers = remaining
        if errors:
            raise BaseExceptionGroup(
                "One or more owned timers failed to stop; failed timers remain retryable.",
                errors,
            )


__all__ = ["OwnedTimerRegistry"]
