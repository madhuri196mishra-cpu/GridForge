# ============================================================
# File: core/solver/dynamics/transient_stability.py
# GridForge V2 — Transient Stability Solver
# Author: Subhendu Mishra
# ============================================================
"""Solver-level transient-stability simulation over the canonical DAE API."""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from types import MappingProxyType
from typing import Callable, Mapping

import numpy as np

from .dae_solver import AlgebraicNetworkSolution, DAESolution, DAESolver
from .events import EventExecution, EventManager
from core.model.conductor import ConductorRole, ConductorThermalModel


def _freeze_provenance_value(value: object) -> object:
    """Recursively detach provenance containers before publishing a result."""
    if isinstance(value, Mapping):
        return MappingProxyType({
            key: _freeze_provenance_value(item)
            for key, item in value.items()
        })
    if isinstance(value, (tuple, list)):
        return tuple(_freeze_provenance_value(item) for item in value)
    if isinstance(value, (set, frozenset)):
        return frozenset(_freeze_provenance_value(item) for item in value)
    return value


@dataclass(frozen=True, slots=True)
class MachineFrequencyReadModel:
    """Immutable per-machine rotor-frequency samples derived from the DAE state."""

    time: np.ndarray
    samples: tuple[Mapping[str, float], ...]
    status: str
    nominal_frequency_hz: float | None
    unavailable_machines: Mapping[str, str] = field(default_factory=dict)
    coi_status: str = "UNAVAILABLE_REQUIRES_ISLAND_PARTITION_AND_MACHINE_MVA_BASES"

    def __post_init__(self) -> None:
        time = np.asarray(self.time, dtype=float).copy()
        if time.ndim != 1 or not np.all(np.isfinite(time)):
            raise ValueError("Machine-frequency time must be a finite one-dimensional array.")
        if time.size and np.any(np.diff(time) <= 0.0):
            raise ValueError("Machine-frequency time samples must be strictly increasing.")
        if self.status not in {"AVAILABLE", "PARTIAL", "UNAVAILABLE"}:
            raise ValueError("Unsupported machine-frequency read-model status.")
        nominal = self.nominal_frequency_hz
        if nominal is not None:
            if isinstance(nominal, bool):
                raise TypeError("nominal_frequency_hz must be numeric or None.")
            nominal = float(nominal)
            if not math.isfinite(nominal) or nominal <= 0.0:
                raise ValueError("nominal_frequency_hz must be positive and finite.")
        samples = tuple(self.samples)
        if len(samples) != time.size:
            raise ValueError("Machine-frequency samples must align exactly with the time trajectory.")
        frozen_samples = []
        for index, sample in enumerate(samples):
            if not isinstance(sample, Mapping):
                raise TypeError("Each machine-frequency sample must be a mapping.")
            converted = {}
            for machine_id, raw in sample.items():
                key = str(machine_id).strip()
                value = float(raw)
                if not key or not math.isfinite(value):
                    raise ValueError(f"Machine-frequency sample {index} contains an invalid identity or value.")
                converted[key] = value
            frozen_samples.append(MappingProxyType(converted))
        unavailable = {}
        for machine_id, reason in self.unavailable_machines.items():
            key, message = str(machine_id).strip(), str(reason).strip()
            if not key or not message:
                raise ValueError("Unavailable machine-frequency diagnostics require identity and reason.")
            unavailable[key] = message
        if not isinstance(self.coi_status, str) or not self.coi_status.strip():
            raise ValueError("coi_status must be a non-empty status string.")
        time.setflags(write=False)
        object.__setattr__(self, "time", time)
        object.__setattr__(self, "samples", tuple(frozen_samples))
        object.__setattr__(self, "nominal_frequency_hz", nominal)
        object.__setattr__(self, "unavailable_machines", MappingProxyType(unavailable))


class TransientStabilityError(RuntimeError):
    """Raised when a transient-stability simulation cannot proceed."""

    def __init__(
        self,
        message: str,
        *,
        partial_result: "TransientStabilityResult | None" = None,
        termination_reason: str = "solver_failure",
        failing_time: float | None = None,
        failing_stage: str = "solver",
        cause_type: str | None = None,
    ) -> None:
        super().__init__(message)
        self.partial_result = partial_result
        self.termination_reason = str(termination_reason)
        self.failing_time = None if failing_time is None else float(failing_time)
        self.failing_stage = str(failing_stage)
        self.cause_type = None if cause_type is None else str(cause_type)
        self.diagnostic_message = str(message)


@dataclass(frozen=True, slots=True)
class TransientDiscontinuity:
    """Immutable pre/post electrical sides of one effective event batch."""

    time: float
    event_ids: tuple[str, ...]
    event_executions: tuple[EventExecution, ...]
    pre_state: np.ndarray
    pre_terminal_voltages: Mapping[str, complex]
    pre_electrical_powers: Mapping[str, tuple[float, float]]
    pre_algebraic_quality: AlgebraicNetworkSolution | None
    pre_topology_revision: int | None
    post_state: np.ndarray | None
    post_terminal_voltages: Mapping[str, complex] | None
    post_electrical_powers: Mapping[str, tuple[float, float]] | None
    post_algebraic_quality: AlgebraicNetworkSolution | None
    post_topology_revision: int | None
    post_status: str

    def __post_init__(self) -> None:
        time = float(self.time)
        if not math.isfinite(time) or time < 0.0:
            raise ValueError("Discontinuity time must be finite and non-negative.")
        executions = tuple(self.event_executions)
        if not executions or any(not isinstance(item, EventExecution) for item in executions):
            raise TypeError("A discontinuity must retain its non-empty canonical event execution batch.")
        ids = tuple(str(value) for value in self.event_ids)
        if ids != tuple(item.event_id for item in executions):
            raise ValueError("Discontinuity event IDs must match ordered event executions.")
        if self.post_status not in {"succeeded", "dispatch_failed", "post_evaluation_failed"}:
            raise ValueError("Unsupported discontinuity post-state status.")
        pre_state = np.asarray(self.pre_state, dtype=float).copy()
        if pre_state.ndim != 1 or not np.all(np.isfinite(pre_state)):
            raise ValueError("Discontinuity pre-state must be a finite vector.")
        post_state = None if self.post_state is None else np.asarray(self.post_state, dtype=float).copy()
        if post_state is not None and (post_state.ndim != 1 or not np.all(np.isfinite(post_state))):
            raise ValueError("Discontinuity post-state must be a finite vector.")
        pre_quality = self.pre_algebraic_quality
        if pre_quality is not None and not isinstance(pre_quality, AlgebraicNetworkSolution):
            raise TypeError("Pre-event algebraic quality must be canonical.")
        post_quality = self.post_algebraic_quality
        if post_quality is not None and not isinstance(post_quality, AlgebraicNetworkSolution):
            raise TypeError("Post-event algebraic quality must be canonical.")
        if self.post_status == "succeeded":
            if post_state is None or self.post_terminal_voltages is None or self.post_electrical_powers is None or post_quality is None:
                raise ValueError("Successful discontinuities require a complete post-event DAE solution.")
        elif post_state is not None or self.post_terminal_voltages is not None or self.post_electrical_powers is not None or post_quality is not None:
            raise ValueError("Failed discontinuities cannot claim a post-event DAE solution.")
        for value in (pre_state, post_state):
            if value is not None:
                value.setflags(write=False)
        object.__setattr__(self, "time", time)
        object.__setattr__(self, "event_ids", ids)
        object.__setattr__(self, "event_executions", executions)
        object.__setattr__(self, "pre_state", pre_state)
        object.__setattr__(self, "pre_terminal_voltages", MappingProxyType({str(k): complex(v) for k, v in self.pre_terminal_voltages.items()}))
        object.__setattr__(self, "pre_electrical_powers", MappingProxyType({str(k): (float(v[0]), float(v[1])) for k, v in self.pre_electrical_powers.items()}))
        object.__setattr__(self, "post_state", post_state)
        if self.post_terminal_voltages is not None:
            object.__setattr__(self, "post_terminal_voltages", MappingProxyType({str(k): complex(v) for k, v in self.post_terminal_voltages.items()}))
        if self.post_electrical_powers is not None:
            object.__setattr__(self, "post_electrical_powers", MappingProxyType({str(k): (float(v[0]), float(v[1])) for k, v in self.post_electrical_powers.items()}))
        if post_state is not None and post_state.shape != pre_state.shape:
            raise ValueError("Pre/post dynamic states must have identical shapes.")
        if pre_quality is not None and (
            pre_quality.topology_revision != self.pre_topology_revision
            or pre_quality.simulation_time is None
            or not math.isclose(pre_quality.simulation_time, time, rel_tol=0.0, abs_tol=1e-12)
        ):
            raise ValueError("Pre-event algebraic quality must match its boundary time and topology revision.")
        if post_quality is not None and (
            post_quality.topology_revision != self.post_topology_revision
            or post_quality.simulation_time is None
            or not math.isclose(post_quality.simulation_time, time, rel_tol=0.0, abs_tol=1e-12)
        ):
            raise ValueError("Post-event algebraic quality must match its boundary time and topology revision.")
        for name, revision in (("pre", self.pre_topology_revision), ("post", self.post_topology_revision)):
            if revision is not None and (
                isinstance(revision, bool) or not isinstance(revision, int) or revision < 0
            ):
                raise ValueError(f"{name.title()}-event topology revision must be a non-negative integer.")


@dataclass(frozen=True, slots=True)
class TransientStabilityResult:
    """Immutable coherent time/state/output samples.

    Branch currents are complex per-unit values ordered as (from-end, to-end).
    Switch conduction and availability are exact discrete states at each
    accepted sample; conductor temperature is intentionally not represented
    until a physical conductor thermal model is available.
    """

    time: np.ndarray
    states: np.ndarray
    terminal_voltages: tuple[Mapping[str, complex], ...] = ()
    electrical_powers: tuple[Mapping[str, tuple[float, float]], ...] = ()
    events: tuple[EventExecution, ...] = ()
    provenance: Mapping[str, object] = field(default_factory=dict)
    algebraic_quality: tuple[AlgebraicNetworkSolution, ...] = ()
    discontinuities: tuple[TransientDiscontinuity, ...] = ()
    branch_currents: tuple[Mapping[str, tuple[complex, complex]], ...] = ()
    switch_states: tuple[Mapping[str, bool], ...] = ()
    switch_availability_states: tuple[Mapping[str, bool], ...] = ()
    conductor_temperatures: tuple[Mapping[str, float], ...] = ()

    def __post_init__(self) -> None:
        time = np.asarray(self.time, dtype=float).copy()
        states = np.asarray(self.states, dtype=float).copy()
        if time.ndim != 1:
            raise ValueError("Transient result time must be one-dimensional.")
        if states.ndim != 2:
            raise ValueError("Transient result states must be two-dimensional.")
        if states.shape[0] != time.shape[0]:
            raise ValueError("Every recorded time sample must have one state sample.")
        if len(self.terminal_voltages) != time.shape[0]:
            raise ValueError("Every recorded time sample must have one terminal-voltage output sample.")
        if len(self.electrical_powers) != time.shape[0]:
            raise ValueError("Every recorded time sample must have one electrical-power output sample.")
        if self.algebraic_quality and len(self.algebraic_quality) != time.shape[0]:
            raise ValueError("Every recorded time sample must have one algebraic quality record.")
        if self.algebraic_quality:
            if any(not isinstance(item, AlgebraicNetworkSolution) for item in self.algebraic_quality):
                raise TypeError("Transient algebraic quality samples must be canonical AlgebraicNetworkSolution records.")
            for sample_time, quality in zip(time, self.algebraic_quality):
                if quality.simulation_time is None or not np.isclose(
                    quality.simulation_time, sample_time, rtol=0.0, atol=1e-12
                ):
                    raise ValueError("Algebraic quality metadata must match its recorded simulation-time sample.")
        if not np.all(np.isfinite(time)) or not np.all(np.isfinite(states)):
            raise ValueError("Transient result contains non-finite time/state values.")
        if time.size and np.any(np.diff(time) <= 0.0):
            raise ValueError("Transient result time samples must be strictly increasing.")
        if any(not isinstance(sample, Mapping) for sample in self.terminal_voltages):
            raise TypeError("Transient terminal-voltage samples must be mappings.")
        if any(not isinstance(sample, Mapping) for sample in self.electrical_powers):
            raise TypeError("Transient electrical-power samples must be mappings.")
        discontinuities = tuple(self.discontinuities)
        if any(not isinstance(item, TransientDiscontinuity) for item in discontinuities):
            raise TypeError("Transient discontinuities must be canonical TransientDiscontinuity records.")
        if any(any(np.isclose(item.time, sample, rtol=0.0, atol=1e-12) for sample in time) is False for item in discontinuities):
            raise ValueError("Every discontinuity must correspond to a base-trajectory boundary time.")
        events = tuple(self.events)
        if any(not isinstance(event, EventExecution) for event in events):
            raise TypeError("Transient result events must contain canonical EventExecution records.")
        if not isinstance(self.provenance, Mapping):
            raise TypeError("Transient result provenance must be a mapping.")
        immutable_voltages = tuple(
            MappingProxyType({str(bus_id): complex(value) for bus_id, value in sample.items()})
            for sample in self.terminal_voltages
        )
        immutable_powers = tuple(
            MappingProxyType({str(machine_id): (float(values[0]), float(values[1])) for machine_id, values in sample.items()})
            for sample in self.electrical_powers
        )
        def freeze_channel_samples(samples: tuple[Mapping[str, object], ...], name: str) -> tuple[Mapping[str, object], ...]:
            if samples and len(samples) != len(time):
                raise ValueError(f"Every transient time sample must have one {name} sample.")
            if any(not isinstance(sample, Mapping) for sample in samples):
                raise TypeError(f"Transient {name} samples must be mappings.")
            frozen = tuple(MappingProxyType(dict(sample)) for sample in samples)
            if frozen:
                expected = set(frozen[0])
                for index, sample in enumerate(frozen):
                    if set(sample) != expected:
                        raise ValueError(f"Transient {name} identities changed at sample {index}.")
            return frozen
        immutable_currents = []
        for sample in freeze_channel_samples(self.branch_currents, "branch-current"):
            converted = {}
            for branch_id, pair in sample.items():
                if not isinstance(pair, (tuple, list)) or len(pair) != 2:
                    raise ValueError(f"Transient branch current '{branch_id}' must contain two terminal currents.")
                values = (complex(pair[0]), complex(pair[1]))
                if any(not (math.isfinite(value.real) and math.isfinite(value.imag)) for value in values):
                    raise ValueError(f"Transient branch current '{branch_id}' contains non-finite values.")
                converted[str(branch_id)] = values
            immutable_currents.append(MappingProxyType(converted))
        immutable_switches = freeze_channel_samples(self.switch_states, "switch-state")
        immutable_availability = freeze_channel_samples(self.switch_availability_states, "switch-availability")
        for index, sample in enumerate((*immutable_switches, *immutable_availability)):
            if any(type(value) is not bool for value in sample.values()):
                raise TypeError(f"Transient switch sample {index} must contain explicit boolean values.")
        immutable_temperatures = freeze_channel_samples(self.conductor_temperatures, "conductor-temperature")
        for index, sample in enumerate(immutable_temperatures):
            for conductor_id, raw in sample.items():
                value = float(raw)
                if not math.isfinite(value) or value <= -273.15:
                    raise ValueError(f"Transient conductor temperature {conductor_id!r} sample {index} is non-physical.")
        immutable_temperatures = tuple(MappingProxyType({str(key): float(value) for key, value in sample.items()}) for sample in immutable_temperatures)
        if bool(immutable_switches) != bool(immutable_availability):
            raise ValueError("Transient switch conduction and availability trajectories must both be present or both be absent.")
        if immutable_switches and any(set(a) != set(b) for a, b in zip(immutable_switches, immutable_availability)):
            raise ValueError("Transient switch conduction and availability identities must match at every sample.")
        time.setflags(write=False)
        states.setflags(write=False)
        object.__setattr__(self, "time", time)
        object.__setattr__(self, "states", states)
        object.__setattr__(self, "terminal_voltages", immutable_voltages)
        object.__setattr__(self, "electrical_powers", immutable_powers)
        object.__setattr__(self, "branch_currents", tuple(immutable_currents))
        object.__setattr__(self, "switch_states", immutable_switches)
        object.__setattr__(self, "switch_availability_states", immutable_availability)
        object.__setattr__(self, "conductor_temperatures", immutable_temperatures)
        object.__setattr__(self, "algebraic_quality", tuple(self.algebraic_quality))
        object.__setattr__(self, "events", events)
        object.__setattr__(self, "discontinuities", discontinuities)
        object.__setattr__(self, "provenance", _freeze_provenance_value(self.provenance))

    @property
    def machine_frequency_read_model(self) -> MachineFrequencyReadModel:
        """Return rotor-frequency traces without conflating per-machine and COI frequency."""
        metadata = self.provenance.get("machine_frequency")
        if not isinstance(metadata, Mapping):
            return MachineFrequencyReadModel(
                time=self.time, samples=tuple({} for _ in self.time), status="UNAVAILABLE",
                nominal_frequency_hz=None,
                unavailable_machines={"*": "Machine-frequency state layout is absent from result provenance."},
            )
        raw_nominal = metadata.get("nominal_frequency_hz")
        raw_layout = metadata.get("machine_state_slices", {})
        layout = raw_layout if isinstance(raw_layout, Mapping) else {}
        if not layout:
            return MachineFrequencyReadModel(
                time=self.time, samples=tuple({} for _ in self.time), status="UNAVAILABLE",
                nominal_frequency_hz=None,
                unavailable_machines={"*": "No dynamic-machine state slices were recorded."},
            )
        try:
            nominal = float(raw_nominal)
            if isinstance(raw_nominal, bool) or not math.isfinite(nominal) or nominal <= 0.0:
                raise ValueError
        except (TypeError, ValueError, OverflowError):
            return MachineFrequencyReadModel(
                time=self.time, samples=tuple({} for _ in self.time), status="UNAVAILABLE",
                nominal_frequency_hz=None,
                unavailable_machines={str(machine_id): "Authoritative nominal frequency is unavailable or invalid." for machine_id in layout},
            )
        if self.time.size == 0:
            return MachineFrequencyReadModel(
                time=self.time, samples=(), status="UNAVAILABLE", nominal_frequency_hz=nominal,
                unavailable_machines={str(machine_id): "Transient trajectory contains no accepted samples." for machine_id in layout},
            )
        columns: dict[str, np.ndarray] = {}
        unavailable: dict[str, str] = {}
        for raw_machine_id, raw_slice in layout.items():
            machine_id = str(raw_machine_id).strip()
            if not machine_id or not isinstance(raw_slice, Mapping):
                unavailable[machine_id or "<invalid>"] = "Machine state-slice metadata is malformed."
                continue
            start, stop = raw_slice.get("start"), raw_slice.get("stop")
            if (
                isinstance(start, bool) or not isinstance(start, int)
                or isinstance(stop, bool) or not isinstance(stop, int)
                or start < 0 or stop > self.states.shape[1] or stop - start != 2
            ):
                unavailable[machine_id] = "The current frequency projection requires the canonical [delta_rad, omega_pu] two-state machine layout."
                continue
            frequency = nominal * (1.0 + self.states[:, start + 1])
            if not np.all(np.isfinite(frequency)):
                unavailable[machine_id] = "Rotor-frequency derivation produced a non-finite value."
                continue
            columns[machine_id] = frequency
        samples = tuple(
            {machine_id: float(values[index]) for machine_id, values in columns.items()}
            for index in range(self.time.size)
        )
        status = "AVAILABLE" if columns and not unavailable else ("PARTIAL" if columns else "UNAVAILABLE")
        return MachineFrequencyReadModel(
            time=self.time, samples=samples, status=status, nominal_frequency_hz=nominal,
            unavailable_machines=unavailable,
        )

    @property
    def final_time(self) -> float:
        return float(self.time[-1]) if self.time.size else 0.0

    @property
    def final_state(self) -> np.ndarray:
        return self.states[-1].copy() if self.states.size else np.empty(0, dtype=float)

    @property
    def number_of_steps(self) -> int:
        return max(0, self.time.size - 1)

    @property
    def number_of_events(self) -> int:
        return len(self.events)


class TransientStabilitySolver:
    """Coordinate a transient-stability run using one configured DAESolver."""

    def __init__(
        self,
        dae_solver: DAESolver,
        *,
        start_time: float = 0.0,
        end_time: float = 10.0,
        dt: float | None = None,
        event_manager: EventManager | None = None,
        provenance: Mapping[str, object] | None = None,
    ) -> None:
        if not isinstance(dae_solver, DAESolver):
            raise TypeError("dae_solver must be DAESolver instance.")
        self.dae_solver = dae_solver
        self.start_time = float(start_time)
        self.end_time = float(end_time)
        self.dt = float(dt if dt is not None else getattr(dae_solver.integrator, "dt", 0.01))
        self.event_manager = event_manager or EventManager()
        runtime_owner = getattr(dae_solver.network_solver, "__self__", None)
        runtime_provenance = getattr(runtime_owner, "provenance", {})
        self.provenance = dict(provenance if provenance is not None else runtime_provenance)
        if not all(math.isfinite(value) for value in (self.start_time, self.end_time, self.dt)):
            raise ValueError("start_time, end_time, and dt must be finite.")
        if self.start_time < 0.0:
            raise ValueError("start_time cannot be negative.")
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be greater than start_time.")
        if self.dt <= 0.0:
            raise ValueError("dt must be greater than zero.")
        self._state: np.ndarray | None = None
        self._time = self.start_time
        self._last_step_discontinuity: TransientDiscontinuity | None = None
        self._last_due_discontinuity: TransientDiscontinuity | None = None
        self._last_due_post_solution: DAESolution | None = None

    @property
    def initialized(self) -> bool:
        return self._state is not None

    @property
    def time(self) -> float:
        return self._time

    @property
    def last_step_discontinuity(self) -> TransientDiscontinuity | None:
        return self._last_step_discontinuity

    def initialize(self, state: np.ndarray, *, time: float | None = None) -> np.ndarray:
        """Initialize from one detached dynamic state vector."""
        candidate = self.dae_solver.machine_system.validate_global_state(np.asarray(state, dtype=float)).copy()
        self._time = self.start_time if time is None else float(time)
        if not math.isfinite(self._time):
            raise ValueError("initial time must be finite.")
        if self._time < self.start_time or self._time > self.end_time:
            raise ValueError("initial time must lie within [start_time, end_time].")
        self.dae_solver.evaluate(candidate, self._time)
        self._state = candidate
        self._last_step_discontinuity = None
        self._last_due_discontinuity = None
        self._last_due_post_solution = None
        return candidate.copy()

    def run(
        self,
        *,
        record_initial: bool = True,
        should_cancel: Callable[[], bool] | None = None,
    ) -> TransientStabilityResult:
        if self._state is None:
            raise TransientStabilityError("Transient-stability solver must be initialized before run().")

        times: list[float] = []
        states: list[np.ndarray] = []
        voltages: list[dict[str, complex]] = []
        powers: list[dict[str, tuple[float, float]]] = []
        algebraic_quality: list[AlgebraicNetworkSolution] = []
        executions: list[EventExecution] = []
        discontinuities: list[TransientDiscontinuity] = []

        def failure(
            message: str,
            *,
            stage: str,
            cause: Exception | None = None,
            failing_time: float | None = None,
        ) -> TransientStabilityError:
            diagnostic = str(cause) if cause is not None else str(message)
            partial = self._build_result(
                times, states, voltages, powers, algebraic_quality,
                executions, discontinuities,
                execution_status="failed",
                termination={
                    "status": "failed",
                    "reason": stage,
                    "stage": stage,
                    "failing_time": failing_time,
                    "exception_type": type(cause).__name__ if cause is not None else None,
                    "diagnostic_message": diagnostic,
                },
            )
            return TransientStabilityError(
                message,
                partial_result=partial,
                termination_reason=stage,
                failing_time=failing_time,
                failing_stage=stage,
                cause_type=type(cause).__name__ if cause is not None else None,
            )

        if not (should_cancel is not None and should_cancel()):
            try:
                due_executions = self._process_due_events()
            except TransientStabilityError as exc:
                boundary = self._last_due_discontinuity
                if boundary is not None:
                    discontinuities.append(boundary)
                    executions.extend(boundary.event_executions)
                    self._append_discontinuity_pre_sample(boundary, times, states, voltages, powers, algebraic_quality)
                    raise failure(str(exc), stage="event_dispatch", cause=exc, failing_time=self._time) from exc
                raise failure(str(exc), stage="event_dispatch", cause=exc, failing_time=self._time) from exc
            executions.extend(due_executions)
            if self._last_due_discontinuity is not None:
                discontinuities.append(self._last_due_discontinuity)
            if record_initial or self._last_due_post_solution is not None:
                initial = self._last_due_post_solution or self.dae_solver.evaluate(self._state, self._time)
                self._record_boundary_solution(initial, times, states, voltages, powers, algebraic_quality)

        while self._time < self.end_time - self.event_manager.tolerance:
            if should_cancel is not None and should_cancel():
                break
            # Dispatch events due at the current simulation time before asking
            # the scheduler for a strictly-future event boundary. This is
            # independent of whether the caller records an initial sample.
            try:
                due_executions = self._process_due_events()
            except TransientStabilityError as exc:
                boundary = self._last_due_discontinuity
                if boundary is not None:
                    discontinuities.append(boundary)
                    executions.extend(boundary.event_executions)
                    self._append_discontinuity_pre_sample(boundary, times, states, voltages, powers, algebraic_quality)
                    raise failure(str(exc), stage="event_dispatch", cause=exc, failing_time=self._time) from exc
                raise failure(str(exc), stage="event_dispatch", cause=exc, failing_time=self._time) from exc
            executions.extend(due_executions)
            if self._last_due_discontinuity is not None:
                discontinuities.append(self._last_due_discontinuity)
                if self._last_due_post_solution is not None:
                    self._record_boundary_solution(self._last_due_post_solution, times, states, voltages, powers, algebraic_quality)
            previous_time = self._time
            next_event_time = self.event_manager.next_event_time(previous_time)
            target_time = min(previous_time + self.dt, self.end_time)
            event_boundary = (
                next_event_time is not None
                and next_event_time <= target_time + self.event_manager.tolerance
                and next_event_time <= self.end_time + self.event_manager.tolerance
            )
            if event_boundary:
                target_time = min(float(next_event_time), self.end_time)
            step_dt = target_time - previous_time
            if step_dt <= self.event_manager.tolerance:
                raise failure("Simulation failed to advance toward the next event or end time.", stage="time_advance", failing_time=previous_time)

            try:
                solution = self.dae_solver.step(self._state, previous_time, step_dt)
            except Exception as exc:
                # The last accepted boundary remains valid even when the
                # next numerical step fails. Persist that committed prefix;
                # never expose a partially computed integrator candidate.
                raise failure(
                    f"Transient-stability simulation failed during integration at t={previous_time:.12g} s.",
                    stage="dae_step", cause=exc, failing_time=previous_time,
                ) from exc

            if not math.isfinite(float(solution.time)):
                raise failure("Integrator returned a non-finite simulation time.", stage="invalid_integrator_time", failing_time=previous_time)
            if solution.time <= previous_time:
                raise failure("Simulation time failed to advance.", stage="non_advancing_integrator", failing_time=previous_time)
            if solution.time > target_time + self.event_manager.tolerance:
                raise failure("Integrator advanced beyond the requested event or end-time boundary.", stage="integrator_boundary_violation", failing_time=previous_time)
            self._state = solution.state.copy()
            self._time = float(solution.time)

            if event_boundary and next_event_time is not None and abs(self._time - next_event_time) <= self.event_manager.tolerance:
                pre_event_solution = solution
                history_start = len(self.event_manager.history)
                try:
                    event_batch = self.event_manager.process_interval(previous_time, self._time)
                except Exception as exc:
                    attempted = self.event_manager.history[history_start:]
                    executions.extend(attempted)
                    if attempted:
                        discontinuities.append(self._make_discontinuity(pre_event_solution, attempted, None, post_status="dispatch_failed"))
                    if not times or not math.isclose(times[-1], pre_event_solution.time, rel_tol=0.0, abs_tol=1e-12):
                        self._record(pre_event_solution, times, states, voltages, powers, algebraic_quality)
                    raise failure(
                        f"Event dispatch failed at t={self._time:.12g} s; partial trajectory retained.",
                        stage="event_action", cause=exc, failing_time=self._time,
                    ) from exc
                try:
                    solution = self.dae_solver.evaluate(self._state, self._time)
                except Exception as exc:
                    annotated = self.event_manager.annotate_post_event_re_evaluation(event_batch, succeeded=False, failure=exc)
                    executions.extend(annotated)
                    if event_batch:
                        discontinuities.append(self._make_discontinuity(pre_event_solution, annotated, None, post_status="post_evaluation_failed"))
                    if not times or not math.isclose(times[-1], pre_event_solution.time, rel_tol=0.0, abs_tol=1e-12):
                        self._record(pre_event_solution, times, states, voltages, powers, algebraic_quality)
                    raise failure(
                        f"Post-event algebraic re-evaluation failed at t={self._time:.12g} s; partial trajectory retained.",
                        stage="post_event_algebraic_evaluation", cause=exc, failing_time=self._time,
                    ) from exc
                if event_batch:
                    annotated = self.event_manager.annotate_post_event_re_evaluation(event_batch, succeeded=True)
                    executions.extend(annotated)
                    discontinuities.append(self._make_discontinuity(pre_event_solution, annotated, solution, post_status="succeeded"))

            self._record(solution, times, states, voltages, powers, algebraic_quality)

        cancelled = (
            should_cancel is not None
            and should_cancel()
            and self._time < self.end_time - self.event_manager.tolerance
        )
        if not cancelled and self._time < self.end_time - self.event_manager.tolerance:
            raise failure(
                f"Simulation ended at t={self._time:.12g} s before configured end_time={self.end_time:.12g} s.",
                stage="early_termination", failing_time=self._time,
            )

        result_provenance = dict(self.provenance)
        runtime_owner = getattr(self.dae_solver.network_solver, "__self__", None)
        runtime_event_state = getattr(runtime_owner, "event_state", None)
        if runtime_event_state is not None:
            result_provenance["final_detached_network_revision"] = runtime_event_state.topology_revision
            result_provenance["final_switch_states"] = dict(runtime_event_state.breaker_states)
            result_provenance["switch_availability_states"] = dict(runtime_event_state.snapshot.switch_available_states)

        return self._build_result(
            times, states, voltages, powers, algebraic_quality, executions, discontinuities,
            provenance=result_provenance,
            execution_status="cancelled" if cancelled else "completed",
            termination={
                "status": "cancelled" if cancelled else "completed",
                "reason": "cancellation_requested" if cancelled else "configured_end_time_reached",
                "stage": "cooperative_cancellation" if cancelled else "normal_completion",
                "failing_time": self._time if cancelled else None,
                "exception_type": None,
                "diagnostic_message": "Simulation cancelled at a committed boundary." if cancelled else "",
            },
        )

    def step(self, dt: float | None = None) -> DAESolution:
        if self._state is None:
            raise TransientStabilityError("Transient-stability solver must be initialized before step().")
        # Validate the public step request before clearing prior step evidence
        # or performing event/end-time boundary arithmetic. A non-finite value
        # must not be made to look valid by clipping it to the remaining horizon.
        try:
            requested_dt = self.dt if dt is None else float(dt)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("dt must be a finite number greater than zero.") from exc
        if not math.isfinite(requested_dt) or requested_dt <= 0.0:
            raise ValueError("dt must be a finite number greater than zero.")
        self._last_step_discontinuity = None
        if self._time >= self.end_time - self.event_manager.tolerance:
            raise TransientStabilityError("Simulation has reached end_time.")
        # Keep incremental stepping consistent with run(): dispatch events
        # already due (including the current-time tolerance window) first.
        try:
            self._process_due_events()
        except TransientStabilityError:
            self._last_step_discontinuity = self._last_due_discontinuity
            raise
        self._last_step_discontinuity = self._last_due_discontinuity
        previous_time = self._time
        step_end = min(previous_time + requested_dt, self.end_time)
        next_event_time = self.event_manager.next_event_time(previous_time)
        if next_event_time is not None and next_event_time <= step_end + self.event_manager.tolerance:
            step_end = min(float(next_event_time), self.end_time)
        step_dt = step_end - previous_time
        if step_dt <= self.event_manager.tolerance:
            raise TransientStabilityError("Simulation failed to advance toward the next event or end time.")
        solution = self.dae_solver.step(self._state, previous_time, step_dt)
        self._state = solution.state.copy()
        self._time = float(solution.time)
        if next_event_time is not None and abs(self._time - next_event_time) <= self.event_manager.tolerance:
            pre_event_solution = solution
            history_start = len(self.event_manager.history)
            try:
                event_batch = self.event_manager.process_interval(previous_time, self._time)
            except Exception as exc:
                attempted = self.event_manager.history[history_start:]
                if attempted:
                    self._last_step_discontinuity = self._make_discontinuity(pre_event_solution, attempted, None, post_status="dispatch_failed")
                raise TransientStabilityError(
                    f"Event dispatch failed at t={self._time:.12g} s; inspect last_step_discontinuity."
                ) from exc
            try:
                solution = self.dae_solver.evaluate(self._state, self._time)
            except Exception as exc:
                annotated = self.event_manager.annotate_post_event_re_evaluation(event_batch, succeeded=False, failure=exc)
                if event_batch:
                    self._last_step_discontinuity = self._make_discontinuity(pre_event_solution, annotated, None, post_status="post_evaluation_failed")
                raise TransientStabilityError(f"Post-event algebraic re-evaluation failed at t={self._time:.12g} s.") from exc
            if event_batch:
                annotated = self.event_manager.annotate_post_event_re_evaluation(event_batch, succeeded=True)
                self._last_step_discontinuity = self._make_discontinuity(pre_event_solution, annotated, solution, post_status="succeeded")
        return solution

    def _process_due_events(self) -> tuple[EventExecution, ...]:
        """Dispatch events due at the current time and refresh algebraic state.

        EventManager.process() owns the tolerance policy: events at or before
        current_time + tolerance are due. Calling it before future-boundary
        lookup prevents an event at the initial/current time from being skipped.
        """
        if self._state is None:
            return ()
        self._last_due_discontinuity = None
        self._last_due_post_solution = None
        due = tuple(event for event in self.event_manager.pending_events if event.time <= self._time + self.event_manager.tolerance)
        if not due:
            return ()
        pre_solution = self.dae_solver.evaluate(self._state, self._time)
        history_start = len(self.event_manager.history)
        try:
            executions = self.event_manager.process(self._time)
        except Exception as exc:
            attempted = self.event_manager.history[history_start:]
            if attempted:
                self._last_due_discontinuity = self._make_discontinuity(pre_solution, attempted, None, post_status="dispatch_failed")
            raise TransientStabilityError(f"Current-time event dispatch failed at t={self._time:.12g} s.") from exc
        try:
            post_solution = self.dae_solver.evaluate(self._state, self._time)
        except Exception as exc:
            annotated = self.event_manager.annotate_post_event_re_evaluation(executions, succeeded=False, failure=exc)
            if annotated:
                self._last_due_discontinuity = self._make_discontinuity(pre_solution, annotated, None, post_status="post_evaluation_failed")
            raise TransientStabilityError(f"Current-time post-event algebraic re-evaluation failed at t={self._time:.12g} s.") from exc
        annotated = self.event_manager.annotate_post_event_re_evaluation(executions, succeeded=True)
        if annotated:
            self._last_due_discontinuity = self._make_discontinuity(pre_solution, annotated, post_solution, post_status="succeeded")
            self._last_due_post_solution = post_solution
        return annotated

    def reset(self) -> None:
        self._state = None
        self._time = self.start_time
        self._last_step_discontinuity = None
        self._last_due_discontinuity = None
        self._last_due_post_solution = None
        self.event_manager.reset()

    def _append_discontinuity_pre_sample(
        self,
        boundary: TransientDiscontinuity,
        times: list[float],
        states: list[np.ndarray],
        voltages: list[dict[str, complex]],
        powers: list[dict[str, tuple[float, float]]],
        algebraic_quality: list[AlgebraicNetworkSolution],
    ) -> None:
        if times and math.isclose(times[-1], boundary.time, rel_tol=0.0, abs_tol=1e-12):
            return
        times.append(boundary.time)
        states.append(boundary.pre_state.copy())
        voltages.append(dict(boundary.pre_terminal_voltages))
        powers.append(dict(boundary.pre_electrical_powers))
        algebraic_quality.append(boundary.pre_algebraic_quality)

    def _record_boundary_solution(
        self,
        solution: DAESolution,
        times: list[float],
        states: list[np.ndarray],
        voltages: list[dict[str, complex]],
        powers: list[dict[str, tuple[float, float]]],
        algebraic_quality: list[AlgebraicNetworkSolution],
    ) -> None:
        if times and math.isclose(times[-1], solution.time, rel_tol=0.0, abs_tol=1e-12):
            states[-1] = np.asarray(solution.state, dtype=float).copy()
            voltages[-1] = dict(solution.terminal_voltages)
            powers[-1] = self._electrical_powers(solution.state, solution.terminal_voltages)
            algebraic_quality[-1] = self._algebraic_quality(solution)
            return
        self._record(solution, times, states, voltages, powers, algebraic_quality)

    def _algebraic_quality(self, solution: DAESolution) -> AlgebraicNetworkSolution:
        quality = solution.algebraic_quality
        if quality is None:
            return AlgebraicNetworkSolution(
                bus_voltages=solution.terminal_voltages,
                status="UNVERIFIED",
                accepted=True,
                quality_verified=False,
                solver_name="legacy-DAESolution",
                bus_ids=tuple(solution.terminal_voltages),
                simulation_time=solution.time,
                diagnostics=("DAESolution did not carry algebraic quality metadata.",),
            )
        return quality

    def _make_discontinuity(
        self,
        pre: DAESolution,
        executions: tuple[EventExecution, ...],
        post: DAESolution | None,
        *,
        post_status: str,
    ) -> TransientDiscontinuity:
        pre_quality = self._algebraic_quality(pre)
        post_quality = self._algebraic_quality(post) if post is not None else None
        return TransientDiscontinuity(
            time=float(pre.time),
            event_ids=tuple(item.event_id for item in executions),
            event_executions=executions,
            pre_state=pre.state,
            pre_terminal_voltages=pre.terminal_voltages,
            pre_electrical_powers=self._electrical_powers(pre.state, pre.terminal_voltages),
            pre_algebraic_quality=pre_quality,
            pre_topology_revision=pre_quality.topology_revision,
            post_state=post.state if post is not None else None,
            post_terminal_voltages=post.terminal_voltages if post is not None else None,
            post_electrical_powers=self._electrical_powers(post.state, post.terminal_voltages) if post is not None else None,
            post_algebraic_quality=post_quality,
            post_topology_revision=post_quality.topology_revision if post_quality is not None else (
                executions[-1].post_event_revision if executions else None
            ),
            post_status=post_status,
        )

    def _build_result(
        self,
        times: list[float],
        states: list[np.ndarray],
        voltages: list[dict[str, complex]],
        powers: list[dict[str, tuple[float, float]]],
        algebraic_quality: list[AlgebraicNetworkSolution],
        executions: list[EventExecution],
        discontinuities: list[TransientDiscontinuity],
        *,
        provenance: Mapping[str, object] | None = None,
        execution_status: str = "incomplete",
        termination: Mapping[str, object] | None = None,
    ) -> TransientStabilityResult:
        result_provenance = dict(self.provenance if provenance is None else provenance)
        result_provenance["execution_status"] = str(execution_status)
        machine_system = self.dae_solver.machine_system
        result_provenance["machine_frequency"] = {
            "schema_version": 1,
            "model": "nominal_frequency_hz * (1 + omega_pu)",
            "nominal_frequency_hz": result_provenance.get("nominal_frequency_hz"),
            "frequency_unit": "Hz",
            "speed_deviation_unit": "pu",
            "state_order": ("delta_rad", "omega_pu"),
            "machine_state_slices": {
                item.machine_id: {"start": int(item.start), "stop": int(item.stop)}
                for item in machine_system.state_layout
            },
            "coi_status": "UNAVAILABLE_REQUIRES_ISLAND_PARTITION_AND_MACHINE_MVA_BASES",
        }
        result_provenance["electrical_output_channels"] = {
            "branch_current": {"unit": "p.u.", "components": ("from_end_complex", "to_end_complex")},
            "switch_conduction_state": {"unit": "bool", "sampling": "exact_solver_sample"},
            "switch_availability_state": {"unit": "bool", "sampling": "exact_solver_sample"},
        }
        result_provenance["unavailable_physical_channels"] = {}
        result_provenance["trajectory_status"] = (
            "interrupted" if execution_status == "cancelled"
            else ("incomplete" if execution_status in {"failed", "incomplete"} else "completed")
        )
        if termination is not None:
            result_provenance["termination"] = dict(termination)
        result_provenance["last_valid_time"] = float(times[-1]) if times else None
        # Persist only detached event intent; runtime callbacks and closures
        # remain in EventManager and are never serialized.
        execution_by_id = {
            execution.event_id: execution
            for execution in self.event_manager.history
        }
        result_provenance["event_schedule"] = tuple(
            {
                "event_id": event.event_id,
                "event_type": event.event_type,
                "scheduled_time": float(event.time),
                "priority": int(event.priority),
                "description": str(event.description),
                "metadata": {str(key): value for key, value in event.metadata.items()},
                "status": (
                    execution_by_id[event.event_id].status
                    if event.triggered and event.event_id in execution_by_id
                    else (
                        "disabled" if not event.enabled
                        else (
                            "cancelled" if execution_status == "cancelled"
                            else ("skipped" if execution_status == "failed" else "pending")
                        )
                    )
                ),
                "dispatch_time": (
                    execution_by_id[event.event_id].dispatch_time
                    if event.triggered and event.event_id in execution_by_id else None
                ),
            }
            for event in self.event_manager.events
        )
        runtime_owner = getattr(self.dae_solver.network_solver, "__self__", None)
        runtime_event_state = getattr(runtime_owner, "event_state", None)
        if runtime_event_state is not None:
            result_provenance["final_detached_network_revision"] = runtime_event_state.topology_revision
            result_provenance["final_switch_states"] = dict(runtime_event_state.breaker_states)
            result_provenance["switch_availability_states"] = dict(runtime_event_state.snapshot.switch_available_states)
        conductor_temperatures, thermal_unavailable = self._conductor_temperature_trajectory(times, algebraic_quality, discontinuities)
        if thermal_unavailable:
            result_provenance["unavailable_physical_channels"]["conductor_temperature"] = dict(thermal_unavailable)
        result_provenance["unavailable_physical_channels"]["spatial_conductor_temperature_gradient"] = "The current model is lumped and uniform per branch/conductor; axial segmentation and spatially varying ambient/solar inputs are not yet modelled."
        if conductor_temperatures:
            result_provenance["thermal_output_channel"] = {
                "quantity": "conductor_temperature", "unit": "degC",
                "model": "lumped_per_metre_heat_balance",
                "temperature_representation": "uniform_per_branch_conductor; not_spatially_resolved",
                "heat_terms": ("joule_heating", "solar_gain", "convection", "thermal_radiation"),
                "current_basis": "balanced_positive_sequence_rms_phase_current",
                "coupling_mode": "one_way_electrical_current_to_thermal; temperature-adjusted resistance is used in the heat balance, but electrical network impedance is not re-solved as conductor temperature changes",
            }
        return TransientStabilityResult(
            time=np.asarray(times, dtype=float),
            states=np.vstack(states) if states else np.empty((0, self.dae_solver.state_size), dtype=float),
            terminal_voltages=tuple(voltages),
            electrical_powers=tuple(powers),
            events=tuple(executions),
            algebraic_quality=tuple(algebraic_quality),
            discontinuities=tuple(discontinuities),
            branch_currents=tuple(dict(item.branch_currents) for item in algebraic_quality),
            switch_states=tuple(dict(item.switch_states) for item in algebraic_quality),
            switch_availability_states=tuple(dict(item.switch_availability_states) for item in algebraic_quality),
            conductor_temperatures=conductor_temperatures,
            provenance=result_provenance,
        )

    def _conductor_temperature_trajectory(self, times: list[float], algebraic_quality: list[AlgebraicNetworkSolution], discontinuities: list[TransientDiscontinuity]) -> tuple[tuple[Mapping[str, float], ...], Mapping[str, str]]:
        """Integrate temperatures only where conductor data and thermal boundaries are complete."""
        runtime = getattr(self.dae_solver.network_solver, "__self__", None)
        event_state = getattr(runtime, "event_state", None)
        snapshot = getattr(event_state, "snapshot", None)
        environment = getattr(runtime, "thermal_environment", None)
        branches = tuple(getattr(snapshot, "branches", ()))
        transformers = tuple(getattr(snapshot, "transformers", ()))
        if not branches:
            reasons = {"scope": "No prepared line/cable conductor inventories are available."}
            if transformers:
                reasons["transformers"] = "Transformer winding, oil and hotspot thermal models are not implemented by this conductor heat-balance model."
            return (), MappingProxyType(reasons)
        if environment is None:
            return (), MappingProxyType({"scope": "Thermal environment is not configured; ambient temperature, convection and solar boundary conditions are required."})
        base_mva = getattr(runtime, "base_mva", None)
        voltage_bases = getattr(runtime, "bus_voltage_bases_kv", {})
        if base_mva is None or not voltage_bases:
            return (), MappingProxyType({"scope": "Power base and bus voltage bases are required to convert per-unit current to RMS amperes."})
        if len(times) != len(algebraic_quality):
            raise ValueError("Thermal integration requires exact time/current sample alignment.")
        enabled: dict[str, tuple[object, float]] = {}
        unavailable: dict[str, str] = {}
        if transformers:
            unavailable["transformers"] = "Transformer winding, oil and hotspot thermal models are not implemented by this conductor heat-balance model."
        for branch in branches:
            branch_id = str(branch.branch_id)
            system = getattr(branch, "conductor_system", None)
            if system is None:
                unavailable[branch_id] = "No explicit BranchConductorSystem is attached to this line/cable."
                continue
            voltage_base = voltage_bases.get(str(branch.from_bus_id))
            if voltage_base is None:
                unavailable[branch_id] = "FROM-bus voltage base is missing."
                continue
            current_base_a = float(base_mva) * 1.0e6 / (math.sqrt(3.0) * float(voltage_base) * 1.0e3)
            phase_conductors = tuple(item for item in system.conductors if item.role in (ConductorRole.PHASE_A, ConductorRole.PHASE_B, ConductorRole.PHASE_C))
            phase_roles = tuple(item.role for item in phase_conductors)
            if len(phase_conductors) != 3 or set(phase_roles) != {ConductorRole.PHASE_A, ConductorRole.PHASE_B, ConductorRole.PHASE_C}:
                unavailable[branch_id] = "Thermal calculation requires exactly one explicit A, B and C phase conductor; parallel bundles require a conductor-current distribution model."
                continue
            for conductor in system.conductors:
                key = f"{branch_id}:{conductor.conductor_id}"
                if conductor.role not in (ConductorRole.PHASE_A, ConductorRole.PHASE_B, ConductorRole.PHASE_C):
                    unavailable[key] = "Positive-sequence solver does not calculate neutral, PE, screen or pilot currents."
                elif conductor.thermal_parameters is None:
                    unavailable[key] = "Conductor thermal parameters and initial temperature are not configured."
                else:
                    enabled[key] = (branch, current_base_a)
        if not enabled:
            return (), MappingProxyType(unavailable or {"scope": "No phase conductor has a complete thermal parameter set."})
        if not times:
            return (), MappingProxyType({**unavailable, "scope": "No accepted electrical samples are available."})
        pre_event = {float(item.time): item.pre_algebraic_quality.branch_currents for item in discontinuities if item.pre_algebraic_quality is not None}
        required_branches = {str(branch.branch_id): branch for branch, _ in enabled.values()}
        def series_current_pu(quality: AlgebraicNetworkSolution, branch: object) -> float | None:
            branch_id = str(branch.branch_id)
            terminal_pair = quality.branch_currents.get(branch_id)
            if terminal_pair is None:
                return None
            vf = quality.bus_voltages.get(str(branch.from_bus_id))
            vt = quality.bus_voltages.get(str(branch.to_bus_id))
            if vf is None or vt is None:
                return None
            # A zero terminal-current pair is the solver's explicit out-of-service
            # representation. Otherwise use series current only, excluding the
            # nominal-pi charging current from conductor Joule heating.
            if quality.equipment_states:
                if branch_id not in quality.equipment_states:
                    return None
                if not quality.equipment_states[branch_id]:
                    return 0.0
            if not quality.equipment_states and abs(complex(terminal_pair[0])) <= 1e-15 and abs(complex(terminal_pair[1])) <= 1e-15:
                return 0.0
            impedance = complex(branch.r_pu, branch.x_pu)
            return abs((complex(vf) - complex(vt)) / impedance)
        for sample_index, quality in enumerate(algebraic_quality):
            if any(series_current_pu(quality, branch) is None for branch in required_branches.values()):
                return (), MappingProxyType({**unavailable, "scope": f"Required bus-voltage/branch-current data are incomplete at solver sample {sample_index}; no temperature trajectory is published."})
        for event_time, event_currents in pre_event.items():
            if any(math.isclose(event_time, float(sample_time), rel_tol=0.0, abs_tol=1e-12) for sample_time in times):
                boundary = next((item.pre_algebraic_quality for item in discontinuities if item.pre_algebraic_quality is not None and math.isclose(float(item.time), event_time, rel_tol=0.0, abs_tol=1e-12)), None)
                if boundary is None or any(series_current_pu(boundary, branch) is None for branch in required_branches.values()):
                    return (), MappingProxyType({**unavailable, "scope": f"Pre-event bus-voltage/branch-current data are incomplete at {event_time:g} s; no temperature trajectory is published."})
        temperatures = {key: float(branch.conductor_system.conductor(key.split(":", 1)[1]).thermal_parameters.initial_temperature_c) for key, (branch, _) in enabled.items()}
        samples: list[Mapping[str, float]] = [MappingProxyType(dict(temperatures))]
        for index in range(1, len(times)):
            duration = float(times[index] - times[index - 1])
            if duration <= 0.0:
                raise ValueError("Thermal integration requires strictly increasing sample times.")
            end_quality = algebraic_quality[index]
            for event_time in pre_event:
                if math.isclose(event_time, float(times[index]), rel_tol=0.0, abs_tol=1e-12):
                    end_quality = next(item.pre_algebraic_quality for item in discontinuities if item.pre_algebraic_quality is not None and math.isclose(float(item.time), event_time, rel_tol=0.0, abs_tol=1e-12))
                    break
            start_quality = algebraic_quality[index - 1]
            for key, (branch, current_base_a) in enabled.items():
                branch_id, conductor_id = key.split(":", 1)
                i0 = float(series_current_pu(start_quality, branch)) * current_base_a
                i1 = float(series_current_pu(end_quality, branch)) * current_base_a
                current_rms = math.sqrt(max(0.0, 0.5 * (i0 * i0 + i1 * i1)))
                parameters = branch.conductor_system.conductor(conductor_id).thermal_parameters
                temperatures[key] = ConductorThermalModel.advance_temperature(parameters, environment, temperatures[key], current_rms, duration)
            samples.append(MappingProxyType(dict(temperatures)))
        return tuple(samples), MappingProxyType(unavailable)

    def _record(
        self,
        solution: DAESolution,
        times: list[float],
        states: list[np.ndarray],
        voltages: list[dict[str, complex]],
        powers: list[dict[str, tuple[float, float]]],
        algebraic_quality: list[AlgebraicNetworkSolution],
    ) -> None:
        times.append(float(solution.time))
        states.append(np.asarray(solution.state, dtype=float).copy())
        voltages.append(dict(solution.terminal_voltages))
        powers.append(self._electrical_powers(solution.state, solution.terminal_voltages))
        quality = solution.algebraic_quality
        if quality is None:
            quality = AlgebraicNetworkSolution(
                bus_voltages=solution.terminal_voltages,
                status="UNVERIFIED",
                accepted=True,
                quality_verified=False,
                solver_name="legacy-DAESolution",
                bus_ids=tuple(solution.terminal_voltages),
                simulation_time=solution.time,
                diagnostics=("DAESolution did not carry algebraic quality metadata.",),
            )
        algebraic_quality.append(quality)

    def _electrical_powers(
        self,
        state: np.ndarray,
        voltages: Mapping[str, complex],
    ) -> dict[str, tuple[float, float]]:
        result: dict[str, tuple[float, float]] = {}
        offset = 0
        for machine in self.dae_solver.machines:
            machine_state = state[offset: offset + machine.state_size]
            offset += machine.state_size
            voltage = voltages.get(str(machine.bus_id))
            if voltage is None:
                continue
            if not self.dae_solver.is_machine_connected(machine.machine_id):
                result[str(machine.machine_id)] = (0.0, 0.0)
                continue
            output = machine.electrical_output(machine_state, voltage)
            result[str(machine.machine_id)] = (float(output.active_power), float(output.reactive_power))
        return result


__all__ = [
    "TransientStabilityError",
    "TransientStabilityResult",
    "TransientDiscontinuity",
    "TransientStabilitySolver",
]
