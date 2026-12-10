"""Incremental, checkpointable generator solver adapter.

The adapter owns the generator instance clock and accepted augmented state.
Generator physics and stage evaluation remain in the generator package; the
Application only sees the stable SolverPlugin protocol. A host-provided frame
binder maps the committed electrical exchange frame into the generator's
terminal/network inputs and supplies matching checkpoint/restore hooks for
that bound input context.
"""
from __future__ import annotations

from collections.abc import Mapping
from math import isfinite
from typing import Any, Callable

import numpy as np

from core.application.network_exchange import (
    TERMINAL_CURRENT_INJECTION_CHANNEL,
    TerminalCurrentInjectionBatch,
)
from core.application.solver_provider import (
    ElectricalExchange,
    ElectricalExchangeFrame,
    SolverAdvanceResult,
    SolverBackend,
)


class GeneratorIncrementalSolverError(RuntimeError):
    """Raised when incremental generator state or exchange binding is invalid."""


AdapterFactory = Callable[[Mapping[str, Any]], Any]
ExchangeFrameBinder = Callable[[Any, ElectricalExchangeFrame], None]
ExchangeStateCheckpoint = Callable[[Any], Any]
ExchangeStateRestore = Callable[[Any, Any], None]


def _finite_time(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be numeric")
    result = float(value)
    if not isfinite(result) or result < 0.0:
        raise ValueError(f"{name} must be finite and non-negative")
    return result


def _finite_state(value: Any, *, expected_size: int | None = None) -> np.ndarray:
    try:
        state = np.asarray(value, dtype=np.float64)
    except (TypeError, ValueError, OverflowError) as exc:
        raise TypeError("generator accepted state must be a numeric vector") from exc
    if state.ndim != 1 or state.size == 0 or not np.isfinite(state).all():
        raise ValueError("generator accepted state must be a finite non-empty vector")
    if expected_size is not None and state.size != expected_size:
        raise ValueError("generator accepted state does not match its configured layout")
    return state.copy()


class GeneratorIncrementalSolverPlugin:
    """Plugin-owned clock/state around the generator augmented DAE stepper.

    Configuration requires:
      adapter_factory(configuration) -> object exposing step(state, time, dt)
      initial_state: finite augmented state vector
      either exchange_context exposing bind/checkpoint/restore, or the three
      explicit exchange_frame_binder / exchange_state_checkpoint /
      exchange_state_restore callbacks.

    The exchange context validates bus identity, bases, phase identity,
    frequency, topology revision and current sign convention. The host network
    stage closure reads its committed frame; this adapter never guesses or
    converts electrical identities and bases.
    """

    def __init__(self, backend: SolverBackend = SolverBackend.CPU) -> None:
        self.backend = SolverBackend(backend)
        if self.backend is not SolverBackend.CPU:
            raise ValueError("generator augmented incremental solver currently supports CPU only")
        self._initialized = False
        self._instance_id: str | None = None
        self._adapter: Any = None
        self._state: np.ndarray | None = None
        self._time = 0.0
        self._maximum_step_s = 0.001
        self._expected_topology_revision: int | None = None
        self._bind_frame: ExchangeFrameBinder | None = None
        self._checkpoint_exchange: ExchangeStateCheckpoint | None = None
        self._restore_exchange: ExchangeStateRestore | None = None

    def initialize(
        self,
        *,
        instance_id: str,
        initial_time: float,
        configuration: Mapping[str, Any],
    ) -> None:
        if self._initialized:
            raise RuntimeError("generator incremental solver is already initialized")
        if not isinstance(instance_id, str) or not instance_id.strip():
            raise ValueError("instance_id must be a non-empty string")
        if not isinstance(configuration, Mapping):
            raise TypeError("generator solver configuration must be a mapping")

        factory = configuration.get("adapter_factory")
        if not callable(factory):
            raise TypeError("adapter_factory must be callable")

        exchange_context = configuration.get("exchange_context")
        if exchange_context is not None:
            bind_context = getattr(exchange_context, "bind", None)
            checkpoint_context = getattr(exchange_context, "checkpoint", None)
            restore_context = getattr(exchange_context, "restore", None)
            if not all(callable(item) for item in (bind_context, checkpoint_context, restore_context)):
                raise TypeError(
                    "exchange_context must expose bind(frame), checkpoint() and restore(token)"
                )
            binder = lambda _adapter, frame: bind_context(frame)
            checkpoint_exchange = lambda _adapter: checkpoint_context()
            restore_exchange = lambda _adapter, token: restore_context(token)
        else:
            binder = configuration.get("exchange_frame_binder")
            checkpoint_exchange = configuration.get("exchange_state_checkpoint")
            restore_exchange = configuration.get("exchange_state_restore")
            for name, callback in (
                ("exchange_frame_binder", binder),
                ("exchange_state_checkpoint", checkpoint_exchange),
                ("exchange_state_restore", restore_exchange),
            ):
                if not callable(callback):
                    raise TypeError(f"{name} must be callable")

        maximum_step = _finite_time(configuration.get("maximum_step_s", 0.001), "maximum_step_s")
        if maximum_step <= 0.0:
            raise ValueError("maximum_step_s must be positive")
        topology = configuration.get("topology_revision")
        if isinstance(topology, bool) or not isinstance(topology, int) or topology < 0:
            raise ValueError("topology_revision must be an explicit non-negative integer")

        state = _finite_state(configuration.get("initial_state"))
        adapter = factory(configuration)
        if not callable(getattr(adapter, "step", None)):
            raise TypeError("generator adapter must expose step(state, simulation_time_s, dt)")

        self._instance_id = instance_id.strip()
        self._adapter = adapter
        self._state = state
        self._time = _finite_time(initial_time, "initial_time")
        self._maximum_step_s = maximum_step
        self._expected_topology_revision = topology
        self._bind_frame = binder
        self._checkpoint_exchange = checkpoint_exchange
        self._restore_exchange = restore_exchange
        self._initialized = True

    def advance_to(
        self,
        *,
        target_time: float,
        exchanges: ElectricalExchangeFrame,
    ) -> SolverAdvanceResult:
        self._require_initialized()
        target = _finite_time(target_time, "target_time")
        if target <= self._time:
            raise ValueError("target_time must advance beyond the generator solver clock")
        if not isinstance(exchanges, ElectricalExchangeFrame):
            raise TypeError("exchanges must be an ElectricalExchangeFrame")
        if exchanges.time != self._time:
            raise GeneratorIncrementalSolverError(
                "generator input frame time does not match its accepted solver clock"
            )
        if (
            self._expected_topology_revision is not None
            and exchanges.topology_revision != self._expected_topology_revision
        ):
            raise GeneratorIncrementalSolverError(
                "generator input frame topology revision differs from the configured study"
            )

        assert self._adapter is not None and self._state is not None
        assert self._bind_frame is not None
        assert self._checkpoint_exchange is not None and self._restore_exchange is not None
        prior_state = self._state.copy()
        prior_time = self._time
        exchange_token = self._checkpoint_exchange(self._adapter)
        candidate = prior_state
        current_time = prior_time
        terminal_current_batch: TerminalCurrentInjectionBatch | None = None
        try:
            # The binder is responsible for explicit terminal/bus identity,
            # phase, voltage/current bases and sign-convention validation.
            self._bind_frame(self._adapter, exchanges)
            while current_time < target:
                dt = min(self._maximum_step_s, target - current_time)
                result = self._adapter.step(candidate.copy(), current_time, dt)
                accepted_state = _finite_state(
                    getattr(result, "state", None), expected_size=prior_state.size
                )
                accepted_time = _finite_time(
                    getattr(result, "simulation_time_s", None), "accepted simulation time"
                )
                expected_time = current_time + dt
                if not np.isclose(accepted_time, expected_time, rtol=0.0, atol=1e-12):
                    raise GeneratorIncrementalSolverError(
                        "generator adapter accepted-step time does not match the requested interval"
                    )
                raw_terminal_batch = getattr(result, "terminal_current_injections", None)
                if raw_terminal_batch is not None and not isinstance(
                    raw_terminal_batch, TerminalCurrentInjectionBatch
                ):
                    raise TypeError(
                        "generator adapter terminal_current_injections must be a "
                        "TerminalCurrentInjectionBatch or None"
                    )
                terminal_current_batch = raw_terminal_batch
                candidate = accepted_state
                current_time = accepted_time
        except BaseException:
            self._restore_exchange(self._adapter, exchange_token)
            self._state = prior_state
            self._time = prior_time
            raise

        self._state = candidate
        self._time = current_time
        payload = {
            "schema": "gridforge.generator.incremental_state",
            "schema_version": 1,
            "simulation_time_s": current_time,
            "state": tuple(float(value) for value in candidate),
            "state_size": int(candidate.size),
            "electrical_terminal_injection_published": terminal_current_batch is not None,
        }
        exchanges = [
            ElectricalExchange(
                source_instance_id=self._instance_id or "",
                channel="generator.augmented_dae.state",
                payload=payload,
            )
        ]
        if terminal_current_batch is not None:
            exchanges.append(ElectricalExchange(
                source_instance_id=self._instance_id or "",
                channel=TERMINAL_CURRENT_INJECTION_CHANNEL,
                payload=terminal_current_batch,
            ))
        return SolverAdvanceResult(
            time=current_time,
            exchanges=tuple(exchanges),
        )

    def checkpoint(self) -> Mapping[str, Any]:
        self._require_initialized()
        assert self._state is not None and self._adapter is not None
        assert self._checkpoint_exchange is not None
        return {
            "schema": "gridforge.generator.incremental_checkpoint",
            "schema_version": 1,
            "time": self._time,
            "state": tuple(float(value) for value in self._state),
            "exchange_state": self._checkpoint_exchange(self._adapter),
            "topology_revision": self._expected_topology_revision,
        }

    def restore(self, checkpoint: Any) -> None:
        self._require_initialized()
        if not isinstance(checkpoint, Mapping):
            raise TypeError("generator checkpoint must be a mapping")
        if checkpoint.get("schema") != "gridforge.generator.incremental_checkpoint":
            raise ValueError("unsupported generator checkpoint schema")
        if checkpoint.get("schema_version") != 1:
            raise ValueError("unsupported generator checkpoint version")
        time = _finite_time(checkpoint.get("time"), "checkpoint time")
        state = _finite_state(checkpoint.get("state"), expected_size=self._state.size)
        if checkpoint.get("topology_revision") != self._expected_topology_revision:
            raise GeneratorIncrementalSolverError(
                "generator checkpoint topology revision does not match this solver instance"
            )
        assert self._adapter is not None and self._restore_exchange is not None
        self._restore_exchange(self._adapter, checkpoint.get("exchange_state"))
        self._state = state
        self._time = time

    def close(self) -> None:
        if self._adapter is not None:
            close = getattr(self._adapter, "close", None)
            if callable(close):
                close()
        self._adapter = None
        self._state = None
        self._bind_frame = None
        self._checkpoint_exchange = None
        self._restore_exchange = None
        self._instance_id = None
        self._initialized = False

    def _require_initialized(self) -> None:
        if not self._initialized:
            raise RuntimeError("generator incremental solver is not initialized")


def create_generator_incremental_solver(backend: SolverBackend) -> GeneratorIncrementalSolverPlugin:
    """Create a fresh CPU generator solver instance."""
    return GeneratorIncrementalSolverPlugin(backend)


__all__ = [
    "GeneratorIncrementalSolverError",
    "GeneratorIncrementalSolverPlugin",
    "create_generator_incremental_solver",
]
