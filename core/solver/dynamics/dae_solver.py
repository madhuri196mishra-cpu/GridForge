"""
GridForge Dynamic Algebraic Equation Solver
===========================================

Author:
    Subhendu Mishra

File:
    core/solver/dynamics/dae_solver.py

Purpose
-------
Low-level coordinator for differential-algebraic dynamic systems.

The DAE is represented as:

    dx/dt = f(x, V, u, t)

    0 = g(x, V, u, t)

Responsibilities
----------------
- coordinate differential and algebraic portions;
- request algebraic network solutions;
- evaluate dynamic-machine derivatives;
- perform numerical integration through Integrator;
- expose a clean low-level DAE interface.

Non-responsibilities
--------------------
- machine equations
- swing equations
- AVR / governor / PSS
- protection
- event semantics
- Y-bus construction
- power-flow formulation
- complete transient-stability study
- result storage

The complete derivative contract is:

    derivative(state, time) -> dx/dt

This contract is intentionally identical to the Integrator contract.

The DAE solver therefore preserves both state and time through every
integration stage.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Mapping
from types import MappingProxyType

import numpy as np

from .integrator import Integrator
from .multimachine import MultiMachineSystem


# ======================================================================
# TYPES
# ======================================================================

@dataclass(frozen=True, slots=True)
class AlgebraicNetworkSolution:
    """Quality-checked algebraic network solution for one DAE evaluation."""

    bus_voltages: Mapping[str, complex]
    status: str
    accepted: bool
    quality_verified: bool
    solver_name: str
    absolute_residual_norm: float | None = None
    normalized_residual: float | None = None
    residual_tolerance: float | None = None
    condition_number: float | None = None
    condition_limit: float | None = None
    bus_ids: tuple[str, ...] = ()
    topology_revision: int | None = None
    simulation_time: float | None = None
    source_ids: tuple[str, ...] = ()
    active_fault_id: str | None = None
    active_fault_bus_id: str | None = None
    active_fault_type: str | None = None
    study_provenance: Mapping[str, object] = field(default_factory=dict)
    branch_currents: Mapping[str, tuple[complex, complex]] = field(default_factory=dict)
    switch_states: Mapping[str, bool] = field(default_factory=dict)
    switch_availability_states: Mapping[str, bool] = field(default_factory=dict)
    diagnostics: tuple[str, ...] = ()
    equipment_states: Mapping[str, bool] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.branch_currents, Mapping) or not isinstance(self.switch_states, Mapping) or not isinstance(self.switch_availability_states, Mapping) or not isinstance(self.equipment_states, Mapping):
            raise TypeError("Algebraic electrical channels must be mappings.")
        voltages = {str(key): complex(value) for key, value in self.bus_voltages.items()}
        for bus_id, value in voltages.items():
            if not (np.isfinite(value.real) and np.isfinite(value.imag)):
                raise ValueError(f"Algebraic solution contains non-finite voltage at bus '{bus_id}'.")
        if self.accepted and self.status not in {"ACCEPTED", "UNVERIFIED"}:
            raise ValueError("Accepted algebraic solutions must have ACCEPTED or UNVERIFIED status.")
        if self.quality_verified and self.status == "UNVERIFIED":
            raise ValueError("UNVERIFIED algebraic solutions cannot claim verified quality.")
        known_statuses = {"ACCEPTED", "UNVERIFIED", "SINGULAR", "ILL_CONDITIONED", "RESIDUAL_REJECTED", "NON_FINITE"}
        if self.status not in known_statuses:
            raise ValueError(f"Unsupported algebraic solution status {self.status!r}.")
        if self.accepted != (self.status in {"ACCEPTED", "UNVERIFIED"}):
            raise ValueError("Algebraic acceptance flag does not match its solution status.")
        if self.quality_verified and self.status == "ACCEPTED":
            required = (
                self.absolute_residual_norm,
                self.normalized_residual,
                self.residual_tolerance,
                self.condition_number,
                self.condition_limit,
            )
            if any(value is None for value in required):
                raise ValueError("Verified ACCEPTED solutions require residual and conditioning evidence.")
            if self.normalized_residual > self.residual_tolerance:
                raise ValueError("Verified ACCEPTED solution exceeds its normalized residual tolerance.")
            if self.condition_number > self.condition_limit:
                raise ValueError("Verified ACCEPTED solution exceeds its condition-number limit.")
        if self.residual_tolerance is not None and float(self.residual_tolerance) <= 0.0:
            raise ValueError("residual_tolerance must be positive.")
        if self.condition_limit is not None and float(self.condition_limit) <= 1.0:
            raise ValueError("condition_limit must be greater than one.")
        for name in ("absolute_residual_norm", "normalized_residual", "residual_tolerance", "condition_limit"):
            value = getattr(self, name)
            if value is None:
                continue
            numeric = float(value)
            allow_infinite_residual = (
                name in {"absolute_residual_norm", "normalized_residual"}
                and self.status in {"RESIDUAL_REJECTED", "ILL_CONDITIONED"}
                and np.isinf(numeric)
            )
            if numeric < 0.0 or np.isnan(numeric) or (not np.isfinite(numeric) and not allow_infinite_residual):
                raise ValueError(f"{name} must be non-negative and finite except for rejected residual diagnostics.")
        if self.condition_number is not None:
            condition = float(self.condition_number)
            if np.isnan(condition) or condition < 0.0 or (np.isinf(condition) and self.status != "SINGULAR"):
                raise ValueError("condition_number must be non-negative and finite except for SINGULAR status.")
        if self.normalized_residual is not None and self.residual_tolerance is None:
            raise ValueError("A normalized residual requires an acceptance tolerance.")
        if self.topology_revision is not None and (not isinstance(self.topology_revision, int) or self.topology_revision < 0):
            raise ValueError("topology_revision must be a non-negative integer.")
        if self.simulation_time is not None and not np.isfinite(float(self.simulation_time)):
            raise ValueError("simulation_time must be finite.")
        object.__setattr__(self, "bus_voltages", MappingProxyType(voltages))
        object.__setattr__(self, "bus_ids", tuple(str(value) for value in self.bus_ids))
        object.__setattr__(self, "source_ids", tuple(str(value) for value in self.source_ids))
        branch_currents = {}
        for branch_id, pair in self.branch_currents.items():
            if not isinstance(pair, (tuple, list)) or len(pair) != 2:
                raise ValueError(f"Branch current '{branch_id}' must contain from-end and to-end complex currents.")
            values = (complex(pair[0]), complex(pair[1]))
            if any(not (np.isfinite(item.real) and np.isfinite(item.imag)) for item in values):
                raise ValueError(f"Branch current '{branch_id}' contains a non-finite value.")
            branch_currents[str(branch_id)] = values
        switch_states = {str(key): value for key, value in self.switch_states.items()}
        availability = {str(key): value for key, value in self.switch_availability_states.items()}
        equipment_states = {str(key): value for key, value in self.equipment_states.items()}
        if any(type(value) is not bool for value in (*switch_states.values(), *availability.values(), *equipment_states.values())):
            raise TypeError("Transient switch conduction and availability samples must be explicit booleans.")
        if set(switch_states) != set(availability):
            raise ValueError("Transient switch conduction and availability samples must cover identical identities.")
        object.__setattr__(self, "study_provenance", MappingProxyType(dict(self.study_provenance)))
        object.__setattr__(self, "branch_currents", MappingProxyType(branch_currents))
        object.__setattr__(self, "switch_states", MappingProxyType(switch_states))
        object.__setattr__(self, "switch_availability_states", MappingProxyType(availability))
        object.__setattr__(self, "equipment_states", MappingProxyType(equipment_states))
        object.__setattr__(self, "diagnostics", tuple(str(value) for value in self.diagnostics))


NetworkSolver = Callable[
    [np.ndarray, float],
    Mapping[str, complex] | AlgebraicNetworkSolution,
]

MechanicalPowerMap = Mapping[
    str,
    float,
]


# ======================================================================
# ERRORS
# ======================================================================


class DAESolverError(RuntimeError):
    """Base exception for DAE-solver errors."""


class DAEConfigurationError(DAESolverError):
    """Raised when the DAE solver is incorrectly configured."""


class DAEAlgebraicError(DAESolverError):
    """Raised when the algebraic network solution fails."""


class DAENumericalError(DAESolverError):
    """Raised when numerical evaluation or integration fails."""


# ======================================================================
# DAE SOLUTION
# ======================================================================


@dataclass(frozen=True)
class DAESolution:
    """
    Result of one complete DAE evaluation.

    Attributes
    ----------
    state:
        Global dynamic state.

    terminal_voltages:
        Algebraic network solution.

    derivatives:
        Dynamic-state derivative dx/dt.

    time:
        Simulation time.
    """

    state: np.ndarray

    terminal_voltages: dict[str, complex]

    derivatives: np.ndarray

    time: float
    algebraic_quality: AlgebraicNetworkSolution | None = None

    def __post_init__(self) -> None:
        state = np.asarray(
            self.state,
            dtype=float,
        ).copy()

        derivatives = np.asarray(
            self.derivatives,
            dtype=float,
        ).copy()

        time = float(self.time)

        if not np.isfinite(time):
            raise ValueError(
                "DAESolution time must be finite."
            )
        if self.algebraic_quality is not None and self.algebraic_quality.simulation_time is not None:
            if not np.isclose(self.algebraic_quality.simulation_time, time, rtol=0.0, atol=1e-12):
                raise ValueError("DAESolution algebraic quality time must match the DAE sample time.")

        state.setflags(write=False)
        derivatives.setflags(write=False)

        object.__setattr__(
            self,
            "state",
            state,
        )

        object.__setattr__(
            self,
            "derivatives",
            derivatives,
        )

        object.__setattr__(
            self,
            "terminal_voltages",
            dict(self.terminal_voltages),
        )

        object.__setattr__(
            self,
            "time",
            time,
        )


# ======================================================================
# DAE SOLVER
# ======================================================================


class DAESolver:
    """
    Differential-algebraic system coordinator.

    Parameters
    ----------
    machine_system:
        MultiMachineSystem containing dynamic machine models.

    network_solver:
        Algebraic network-solution callback.

        Required signature:

            network_solver(state, time)
                -> {bus_id: complex_voltage}

    mechanical_powers:
        External mechanical-power input for every machine.

    integrator:
        Numerical Integrator.

    Important
    ---------
    The DAE solver does not alter the Integrator contract.

    The Integrator owns numerical time advancement.

    The DAE solver supplies a derivative callback with the exact
    signature:

        derivative(state, time) -> dx/dt

    Consequently RK4 receives the correct intermediate times:

        t
        t + dt/2
        t + dt/2
        t + dt
    """

    def __init__(
        self,
        machine_system: MultiMachineSystem,
        network_solver: NetworkSolver,
        mechanical_powers: MechanicalPowerMap,
        *,
        integrator: Integrator,
        machine_connection_state: Callable[[str], bool] | None = None,
    ) -> None:

        if not isinstance(
            machine_system,
            MultiMachineSystem,
        ):
            raise DAEConfigurationError(
                "machine_system must be "
                "a MultiMachineSystem."
            )

        if not callable(network_solver):
            raise DAEConfigurationError(
                "network_solver must be callable."
            )

        if not isinstance(
            integrator,
            Integrator,
        ):
            raise DAEConfigurationError(
                "integrator must be "
                "an Integrator instance."
            )

        self.machine_system = machine_system
        self.network_solver = network_solver
        self.mechanical_powers = dict(
            mechanical_powers
        )
        # When network_solver is the bound TransientNetworkRuntime.solve
        # method, use the same detached event-state authority for rotor
        # electrical-power gating. An explicit callback remains available
        # for wrappers/composition roots that adapt the solver callable.
        inferred_connection_state = getattr(
            getattr(network_solver, "__self__", None),
            "is_machine_connected",
            None,
        )
        self.machine_connection_state = (
            machine_connection_state
            if machine_connection_state is not None
            else inferred_connection_state
        )
        if self.machine_connection_state is not None and not callable(self.machine_connection_state):
            raise DAEConfigurationError("machine_connection_state must be callable when supplied.")
        self.integrator = integrator

        self._validate_configuration()

    # ==================================================================
    # PROPERTIES
    # ==================================================================

    @property
    def state_size(self) -> int:
        """Return the total number of dynamic states."""

        return self.machine_system.state_size

    @property
    def machines(self):
        """Return registered dynamic machines."""

        return self.machine_system.machines

    # ==================================================================
    # ALGEBRAIC SOLUTION
    # ==================================================================

    def solve_algebraic_result(
        self,
        state: np.ndarray,
        time: float,
    ) -> AlgebraicNetworkSolution:
        """Return voltages together with the callback's algebraic quality evidence."""
        state = self.machine_system.validate_global_state(state)
        time = self._validate_time(time)
        try:
            result = self.network_solver(state, time)
        except Exception as exc:
            raise DAEAlgebraicError(
                f"Algebraic network solution failed at t={time:.12g} s: {exc}"
            ) from exc
        if isinstance(result, AlgebraicNetworkSolution):
            solution = result
            if solution.simulation_time is not None and not np.isclose(
                solution.simulation_time, time, rtol=0.0, atol=1e-12
            ):
                raise DAEAlgebraicError(
                    "Algebraic quality record time does not match the DAE evaluation time."
                )
            if not solution.accepted:
                context = (
                    f"status={solution.status}, buses={solution.bus_ids}, "
                    f"topology_revision={solution.topology_revision}, "
                    f"source_ids={solution.source_ids}, active_fault_id={solution.active_fault_id}, "
                    f"active_fault_type={solution.active_fault_type}, active_fault_bus_id={solution.active_fault_bus_id}, "
                    f"study_provenance={dict(solution.study_provenance)}, "
                    f"residual={solution.normalized_residual}, "
                    f"condition_number={solution.condition_number}"
                )
                details = "; ".join(solution.diagnostics)
                raise DAEAlgebraicError(
                    f"Algebraic network solution rejected at t={time:.12g} s ({context}). {details}"
                )
        else:
            if result is None or not isinstance(result, Mapping):
                raise DAEAlgebraicError("network_solver must return a voltage mapping or AlgebraicNetworkSolution.")
            try:
                voltages = {str(bus_id): complex(value) for bus_id, value in result.items()}
            except Exception as exc:
                raise DAEAlgebraicError("Invalid algebraic network-solver result.") from exc
            solution = AlgebraicNetworkSolution(
                bus_voltages=voltages,
                status="UNVERIFIED",
                accepted=True,
                quality_verified=False,
                solver_name=getattr(self.network_solver, "__qualname__", type(self.network_solver).__name__),
                bus_ids=tuple(voltages),
                simulation_time=time,
                diagnostics=("Legacy mapping callback supplied no assembled matrix/source residual or conditioning evidence.",),
            )
        self._validate_required_buses(dict(solution.bus_voltages))
        return solution

    def solve_algebraic(
        self,
        state: np.ndarray,
        time: float,
    ) -> dict[str, complex]:
        """Compatibility API returning only bus voltages."""
        return dict(self.solve_algebraic_result(state, time).bus_voltages)

    # ==================================================================
    # DIFFERENTIAL SOLUTION
    # ==================================================================

    def derivatives(
        self,
        state: np.ndarray,
        time: float,
    ) -> np.ndarray:
        """
        Evaluate:

            dx/dt = f(x, V, u, t)

        The algebraic network is solved first, then the resulting
        terminal voltages are supplied to MultiMachineSystem.
        """

        state = (
            self.machine_system.validate_global_state(
                state
            )
        )

        time = self._validate_time(time)

        algebraic_solution = self.solve_algebraic_result(state, time)
        voltages = dict(algebraic_solution.bus_voltages)

        try:
            derivatives = (
                self.machine_system.derivatives(
                    state=state,
                    terminal_voltages=voltages,
                    mechanical_powers=(
                        self.mechanical_powers
                    ),
                    machine_connection_states=self._machine_connection_states(),
                    time=time,
                )
            )

        except Exception as exc:
            raise DAENumericalError(
                "Dynamic derivative evaluation "
                f"failed at t={time:.12g} s."
            ) from exc

        derivatives = np.asarray(
            derivatives,
            dtype=float,
        )

        if derivatives.shape != state.shape:
            raise DAENumericalError(
                "Dynamic derivative shape does "
                "not match the dynamic state."
            )

        if not np.all(
            np.isfinite(derivatives)
        ):
            raise DAENumericalError(
                "Dynamic derivative contains "
                "non-finite values."
            )

        return derivatives

    def _machine_connection_states(self) -> dict[str, bool] | None:
        if self.machine_connection_state is None:
            return None
        return {
            machine.machine_id: bool(self.machine_connection_state(machine.machine_id))
            for machine in self.machine_system.machines
        }

    def is_machine_connected(self, machine_id: str) -> bool:
        if self.machine_connection_state is None:
            return True
        return bool(self.machine_connection_state(str(machine_id)))

    # ==================================================================
    # COMPLETE DAE EVALUATION
    # ==================================================================

    def evaluate(
        self,
        state: np.ndarray,
        time: float,
    ) -> DAESolution:
        """
        Evaluate both algebraic and differential portions of the DAE.
        """

        state = (
            self.machine_system.validate_global_state(
                state
            )
        )

        time = self._validate_time(time)

        algebraic_solution = self.solve_algebraic_result(state, time)
        voltages = dict(algebraic_solution.bus_voltages)

        try:
            derivatives = (
                self.machine_system.derivatives(
                    state=state,
                    terminal_voltages=voltages,
                    mechanical_powers=(
                        self.mechanical_powers
                    ),
                    machine_connection_states=self._machine_connection_states(),
                    time=time,
                )
            )

        except Exception as exc:
            raise DAENumericalError(
                "Dynamic derivative evaluation "
                f"failed at t={time:.12g} s."
            ) from exc

        derivatives = np.asarray(
            derivatives,
            dtype=float,
        )

        if derivatives.shape != state.shape:
            raise DAENumericalError(
                "Derivative/state dimension "
                "mismatch."
            )

        if not np.all(
            np.isfinite(derivatives)
        ):
            raise DAENumericalError(
                "Derivative vector contains "
                "non-finite values."
            )

        return DAESolution(
            state=state,
            terminal_voltages=voltages,
            derivatives=derivatives,
            time=time,
            algebraic_quality=algebraic_solution,
        )

    # ==================================================================
    # ONE INTEGRATION STEP
    # ==================================================================

    def step(
        self,
        state: np.ndarray,
        time: float,
        dt: float,
    ) -> DAESolution:
        """
        Advance the complete DAE system by one integration step.

        The Integrator contract is:

            step(
                x,
                derivative,
                t,
                dt,
                jacobian=None,
            )

        The derivative callback is:

            derivative(state, time) -> dx/dt

        The time argument is deliberately NOT captured from the
        outer scope. This is essential for RK4 and other methods that
        evaluate derivatives at intermediate times.
        """

        state = (
            self.machine_system.validate_global_state(
                state
            )
        )

        time = self._validate_time(time)
        dt = self._validate_dt(dt)

        # --------------------------------------------------------------
        # Full derivative callback.
        #
        # The Integrator supplies both state and evaluation time.
        # --------------------------------------------------------------

        def derivative(
            intermediate_state: np.ndarray,
            intermediate_time: float,
        ) -> np.ndarray:
            return self.derivatives(
                intermediate_state,
                intermediate_time,
            )

        # --------------------------------------------------------------
        # Numerical integration.
        #
        # IMPORTANT:
        # Pass BOTH time and dt.
        # --------------------------------------------------------------

        try:
            new_state = self.integrator.step(
                x=state,
                derivative=derivative,
                t=time,
                dt=dt,
            )

        except Exception as exc:
            raise DAENumericalError(
                "DAE integration failed "
                f"for interval "
                f"[{time:.12g}, "
                f"{time + dt:.12g}] s."
            ) from exc

        new_state = (
            self.machine_system.validate_global_state(
                new_state
            )
        ).copy()

        new_time = time + dt

        # --------------------------------------------------------------
        # Evaluate the algebraic system at the NEW state.
        # --------------------------------------------------------------

        return self.evaluate(
            state=new_state,
            time=new_time,
        )

    # ==================================================================
    # EXTERNAL INPUT UPDATE
    # ==================================================================

    def set_mechanical_power(
        self,
        machine_id: str,
        value: float,
    ) -> None:
        """
        Update the external mechanical-power input for one machine.

        Future governor/turbine models may use this interface.
        """

        machine_id = str(machine_id)

        machine_ids = {
            str(machine.machine_id)
            for machine
            in self.machine_system.machines
        }

        if machine_id not in machine_ids:
            raise DAEConfigurationError(
                f"Unknown machine '{machine_id}'."
            )

        try:
            numeric_value = float(value)

        except (
            TypeError,
            ValueError,
        ) as exc:
            raise DAEConfigurationError(
                "Mechanical power must be numeric."
            ) from exc

        if not np.isfinite(numeric_value):
            raise DAEConfigurationError(
                "Mechanical power must be finite."
            )

        self.mechanical_powers[
            machine_id
        ] = numeric_value

    def set_mechanical_powers(
        self,
        values: MechanicalPowerMap,
    ) -> None:
        """
        Replace all external mechanical-power inputs.
        """

        new_values = {
            str(machine_id): float(value)
            for machine_id, value
            in dict(values).items()
        }

        machine_ids = {
            str(machine.machine_id)
            for machine
            in self.machine_system.machines
        }

        missing = (
            machine_ids
            - set(new_values)
        )

        if missing:
            raise DAEConfigurationError(
                "Missing mechanical power "
                f"inputs for: {sorted(missing)}"
            )

        unknown = (
            set(new_values)
            - machine_ids
        )

        if unknown:
            raise DAEConfigurationError(
                "Unknown machine IDs in "
                f"mechanical powers: "
                f"{sorted(unknown)}"
            )

        for machine_id, value in (
            new_values.items()
        ):
            if not np.isfinite(value):
                raise DAEConfigurationError(
                    "Mechanical power must "
                    "be finite."
                )

        self.mechanical_powers = new_values

    # ==================================================================
    # CONFIGURATION VALIDATION
    # ==================================================================

    def _validate_configuration(
        self,
    ) -> None:
        """Validate the complete DAE configuration."""

        machine_ids = {
            str(machine.machine_id)
            for machine
            in self.machine_system.machines
        }

        provided_ids = {
            str(machine_id)
            for machine_id
            in self.mechanical_powers
        }

        missing = (
            machine_ids
            - provided_ids
        )

        if missing:
            raise DAEConfigurationError(
                "Missing mechanical power "
                f"inputs for: {sorted(missing)}"
            )

        unknown = (
            provided_ids
            - machine_ids
        )

        if unknown:
            raise DAEConfigurationError(
                "Unknown machine IDs in "
                f"mechanical powers: "
                f"{sorted(unknown)}"
            )

        for machine_id, value in (
            self.mechanical_powers.items()
        ):
            try:
                numeric_value = float(value)

            except (
                TypeError,
                ValueError,
            ) as exc:
                raise DAEConfigurationError(
                    "Mechanical power for "
                    f"'{machine_id}' must be "
                    "numeric."
                ) from exc

            if not np.isfinite(numeric_value):
                raise DAEConfigurationError(
                    "Mechanical power for "
                    f"'{machine_id}' must be "
                    "finite."
                )

            self.mechanical_powers[
                str(machine_id)
            ] = numeric_value

    # ==================================================================
    # REQUIRED BUS VALIDATION
    # ==================================================================

    def _validate_required_buses(
        self,
        voltages: Mapping[str, complex],
    ) -> None:
        """
        Validate that every dynamic machine's bus has an algebraic
        voltage solution.
        """

        required_buses = {
            str(machine.bus_id)
            for machine
            in self.machine_system.machines
        }

        missing = (
            required_buses
            - set(voltages)
        )

        if missing:
            raise DAEAlgebraicError(
                "Network solver did not return "
                f"required machine-bus voltages: "
                f"{sorted(missing)}"
            )

    # ==================================================================
    # VALIDATION HELPERS
    # ==================================================================

    @staticmethod
    def _validate_time(
        value: float,
    ) -> float:
        """Validate simulation time."""

        try:
            value = float(value)

        except (
            TypeError,
            ValueError,
        ) as exc:
            raise DAEConfigurationError(
                "time must be numeric."
            ) from exc

        if not np.isfinite(value):
            raise DAEConfigurationError(
                "time must be finite."
            )

        return value

    @staticmethod
    def _validate_dt(
        value: float,
    ) -> float:
        """Validate a positive integration interval."""

        try:
            value = float(value)

        except (
            TypeError,
            ValueError,
        ) as exc:
            raise DAEConfigurationError(
                "dt must be numeric."
            ) from exc

        if not np.isfinite(value):
            raise DAEConfigurationError(
                "dt must be finite."
            )

        if value <= 0.0:
            raise DAEConfigurationError(
                "dt must be greater than zero."
            )

        return value


__all__ = [
    "AlgebraicNetworkSolution",
    "NetworkSolver",
    "MechanicalPowerMap",
    "DAESolverError",
    "DAEConfigurationError",
    "DAEAlgebraicError",
    "DAENumericalError",
    "DAESolution",
    "DAESolver",
]
