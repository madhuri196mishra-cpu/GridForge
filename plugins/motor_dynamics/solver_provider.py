"""Application registration and incremental solver adapter for motor dynamics.

The induction-motor adapter reuses the motor plugin's existing derivative and
GridForge's headless ODE primitive. It owns its state and step size, exposes
checkpoint/restore, and can resolve each interval's electrical inputs from the
committed exchange frame. The per-instance provider is CPU-only: the existing
CUDA implementation is batch-oriented and NPU remains inference-only.
"""
from __future__ import annotations

from math import isfinite, pi
from typing import Any, Callable, Mapping

import numpy as np

from core.application.solver_provider import (
    SOLVER_PROVIDER_CONTRACT_VERSION,
    ElectricalExchange,
    ElectricalExchangeFrame,
    MultiPluginSolverOrchestrator,
    SolverAdvanceResult,
    SolverBackend,
    SolverPlugin,
    SolverProviderDescriptor,
    SolverProviderRegistry,
)
from core.numerics.ode import NumericalProblem, solve_numerical_problem
from .transient_solver import (
    MotorParameters,
    _OMEGA_M,
    _STATE_COUNT,
    _STATE_NAMES,
    _TEMP_C,
    _derivative,
)

MOTOR_SOLVER_PROVIDER_ID = "gridforge.plugin.motor_dynamics.induction_dq"
MOTOR_PLUGIN_ID = "gridforge.plugin.motor_dynamics"
MOTOR_SOLVER_PROVIDER_VERSION = "2.0.0"
MOTOR_SOLVER_BACKENDS = frozenset({SolverBackend.CPU})

MotorSolverFactory = Callable[[SolverBackend], SolverPlugin]


def _finite_number(value: Any, name: str, *, nonnegative: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(float(value)):
        raise ValueError(f"{name} must be finite numeric data.")
    result = float(value)
    if nonnegative and result < 0.0:
        raise ValueError(f"{name} must be non-negative.")
    return result


class InductionMotorSolverPlugin:
    """Incremental, checkpointable adapter around the motor plugin's dq model."""

    def __init__(self, backend: SolverBackend = SolverBackend.CPU) -> None:
        self.backend = SolverBackend(backend)
        if self.backend is not SolverBackend.CPU:
            raise ValueError("induction motor per-instance solver currently supports CPU only")
        self._initialized = False
        self._instance_id: str | None = None
        self._motor_id: str | None = None
        self._parameters: MotorParameters | None = None
        self._state: np.ndarray | None = None
        self._time = 0.0
        self._maximum_step_s = 0.001
        self._stator_voltage_d_v = 0.0
        self._stator_voltage_q_v = 0.0
        self._electrical_frequency_hz = 50.0
        self._load_torque_nm = 0.0
        self._input_resolver: Callable[[ElectricalExchangeFrame, float], Mapping[str, Any]] | None = None

    def initialize(
        self,
        *,
        instance_id: str,
        initial_time: float,
        configuration: Mapping[str, Any],
    ) -> None:
        if self._initialized:
            raise RuntimeError("induction motor solver is already initialized")
        if not isinstance(instance_id, str) or not instance_id.strip():
            raise ValueError("instance_id must be a non-empty string")
        if not isinstance(configuration, Mapping):
            raise TypeError("motor solver configuration must be a mapping")
        start = _finite_number(initial_time, "initial_time", nonnegative=True)
        motor_id = configuration.get("motor_id", instance_id)
        if not isinstance(motor_id, str) or not motor_id.strip():
            raise ValueError("motor_id must be a non-empty string")
        raw_parameters = configuration.get("parameters")
        if isinstance(raw_parameters, MotorParameters):
            parameters = raw_parameters
        elif isinstance(raw_parameters, Mapping):
            parameters = MotorParameters(**dict(raw_parameters))
        else:
            raise TypeError("parameters must be MotorParameters or a mapping of MotorParameters fields")

        self._maximum_step_s = _finite_number(
            configuration.get("maximum_step_s", 0.001), "maximum_step_s"
        )
        if self._maximum_step_s <= 0.0:
            raise ValueError("maximum_step_s must be positive")
        self._stator_voltage_d_v = _finite_number(
            configuration.get("stator_voltage_d_v", 0.0), "stator_voltage_d_v"
        )
        self._stator_voltage_q_v = _finite_number(
            configuration.get("stator_voltage_q_v", 0.0), "stator_voltage_q_v"
        )
        self._electrical_frequency_hz = _finite_number(
            configuration.get("electrical_frequency_hz", 50.0),
            "electrical_frequency_hz",
            nonnegative=True,
        )
        self._load_torque_nm = _finite_number(
            configuration.get("load_torque_nm", 0.0), "load_torque_nm"
        )
        resolver = configuration.get("input_resolver")
        if resolver is not None and not callable(resolver):
            raise TypeError("input_resolver must be callable when supplied")

        state = np.zeros(_STATE_COUNT, dtype=np.float64)
        state[_OMEGA_M] = parameters.initial_speed_rad_s
        state[_TEMP_C] = parameters.initial_temperature_c
        if not np.isfinite(state).all():
            raise ValueError("motor initial state must be finite")

        self._instance_id = instance_id.strip()
        self._motor_id = motor_id.strip()
        self._parameters = parameters
        self._state = state
        self._time = start
        self._input_resolver = resolver
        self._initialized = True

    def _resolve_inputs(self, exchanges: ElectricalExchangeFrame, target_time: float) -> tuple[float, float, float, float]:
        values: Mapping[str, Any] = {}
        if self._input_resolver is not None:
            resolved = self._input_resolver(exchanges, target_time)
            if not isinstance(resolved, Mapping):
                raise TypeError("motor input_resolver must return a mapping")
            values = resolved
        vd = _finite_number(values.get("stator_voltage_d_v", self._stator_voltage_d_v), "stator_voltage_d_v")
        vq = _finite_number(values.get("stator_voltage_q_v", self._stator_voltage_q_v), "stator_voltage_q_v")
        frequency = _finite_number(
            values.get("electrical_frequency_hz", self._electrical_frequency_hz),
            "electrical_frequency_hz",
            nonnegative=True,
        )
        torque = _finite_number(values.get("load_torque_nm", self._load_torque_nm), "load_torque_nm")
        return vd, vq, frequency, torque

    def advance_to(
        self,
        *,
        target_time: float,
        exchanges: ElectricalExchangeFrame,
    ) -> SolverAdvanceResult:
        if not self._initialized or self._state is None or self._parameters is None:
            raise RuntimeError("induction motor solver is not initialized")
        target = _finite_number(target_time, "target_time", nonnegative=True)
        if target <= self._time:
            raise ValueError("target_time must be greater than the motor solver clock")
        if not isinstance(exchanges, ElectricalExchangeFrame):
            raise TypeError("exchanges must be ElectricalExchangeFrame")
        if exchanges.time != self._time:
            raise ValueError("motor solver input exchange frame is not at its current simulation time")

        vd, vq, frequency, torque = self._resolve_inputs(exchanges, target)
        duration = target - self._time
        omega_e = 2.0 * pi * frequency
        problem = NumericalProblem(
            problem_id=self._motor_id or self._instance_id or "motor",
            workload="motor_transient_single",
            derivative=lambda state, voltage: _derivative(
                state, self._parameters, voltage[0], voltage[1], omega_e, torque
            ),
            initial_state=self._state,
            duration_s=duration,
            maximum_step_s=self._maximum_step_s,
            input_at=lambda _index, _time: (vd, vq),
            precision="float64",
        )
        solution = solve_numerical_problem(problem)
        next_state = np.asarray(solution.states()[-1], dtype=np.float64).copy()
        if next_state.shape != (_STATE_COUNT,) or not np.isfinite(next_state).all():
            raise RuntimeError("motor solver produced an invalid accepted state")
        self._state = next_state
        self._time = target
        payload = {
            "motor_id": self._motor_id,
            "state": {name: float(next_state[index]) for index, name in enumerate(_STATE_NAMES)},
            "electrical_frequency_hz": frequency,
            "load_torque_nm": torque,
            "solver": "motor-plugin-induction-dq-cpu-rk4",
        }
        return SolverAdvanceResult(
            time=target,
            exchanges=(
                ElectricalExchange(
                    source_instance_id=self._instance_id or "",
                    channel="motor.induction_dq.state",
                    payload=payload,
                ),
            ),
        )

    def checkpoint(self) -> tuple[float, tuple[float, ...]]:
        if not self._initialized or self._state is None:
            raise RuntimeError("cannot checkpoint an uninitialized motor solver")
        return self._time, tuple(float(value) for value in self._state)

    def restore(self, checkpoint: Any) -> None:
        if not self._initialized:
            raise RuntimeError("cannot restore an uninitialized motor solver")
        if not isinstance(checkpoint, tuple) or len(checkpoint) != 2:
            raise TypeError("motor checkpoint must be (time, state)")
        time = _finite_number(checkpoint[0], "checkpoint time", nonnegative=True)
        try:
            state = np.asarray(checkpoint[1], dtype=np.float64)
        except (TypeError, ValueError, OverflowError) as exc:
            raise TypeError("motor checkpoint state must be numeric") from exc
        if state.shape != (_STATE_COUNT,) or not np.isfinite(state).all():
            raise ValueError("motor checkpoint state must match the finite induction-motor state layout")
        self._time = time
        self._state = state.copy()

    def close(self) -> None:
        self._state = None
        self._parameters = None
        self._input_resolver = None
        self._initialized = False


def create_induction_motor_solver(backend: SolverBackend) -> SolverPlugin:
    """Create one independent induction-motor solver instance."""
    return InductionMotorSolverPlugin(backend)


def register_motor_solver_provider(
    application: object,
    *,
    solver_factory: MotorSolverFactory = create_induction_motor_solver,
) -> Callable[[], None]:
    """Register the motor plugin's independent induction-motor solver provider."""
    if not callable(solver_factory):
        raise TypeError("solver_factory must be callable")

    registry = getattr(application, "solver_provider_registry", None)
    orchestrator = getattr(application, "multi_plugin_solver_orchestrator", None)
    if not isinstance(registry, SolverProviderRegistry):
        raise TypeError("application must expose its SolverProviderRegistry")
    if not isinstance(orchestrator, MultiPluginSolverOrchestrator):
        raise TypeError("application must expose its MultiPluginSolverOrchestrator")

    descriptor = SolverProviderDescriptor(
        provider_id=MOTOR_SOLVER_PROVIDER_ID,
        plugin_id=MOTOR_PLUGIN_ID,
        provider_version=MOTOR_SOLVER_PROVIDER_VERSION,
        contract_version=SOLVER_PROVIDER_CONTRACT_VERSION,
        supported_backends=(SolverBackend.CPU,),
        workloads=frozenset({"ode"}),
        precisions=frozenset({"float64"}),
        coupling_modes=frozenset({"partitioned"}),
    )

    def create_solver(backend: SolverBackend) -> SolverPlugin:
        if backend is not SolverBackend.CPU:
            raise ValueError("motor induction per-instance provider currently supports CPU only")
        return solver_factory(backend)

    registry.register(descriptor, create_solver)

    def unregister() -> None:
        orchestrator.unregister_provider(
            MOTOR_SOLVER_PROVIDER_ID,
            expected_factory=create_solver,
        )

    return unregister


__all__ = [
    "MOTOR_SOLVER_PROVIDER_ID",
    "MOTOR_PLUGIN_ID",
    "MOTOR_SOLVER_PROVIDER_VERSION",
    "MOTOR_SOLVER_BACKENDS",
    "InductionMotorSolverPlugin",
    "create_induction_motor_solver",
    "register_motor_solver_provider",
]
