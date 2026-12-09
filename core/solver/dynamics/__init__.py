"""
GridForge Dynamic Solver
========================

Public package exports for the current dynamic solver implementation.

Author: Subhendu Mishra
"""

from .integrator import Integrator, RK4Integrator, TrapezoidalIntegrator
from .swing_equation import SwingEquation
from .machine_models import (
    ClassicalMachineParameters,
    ClassicalSynchronousMachine,
    MachineElectricalOutput,
)
from .multimachine import MultiMachineSystem
from .events import EventBatchConflictError, EventExecution, EventManager, EventOperation, EventTransition, SimulationEvent
from .dae_solver import (
    AlgebraicNetworkSolution,
    NetworkSolver,
    MechanicalPowerMap,
    DAESolverError,
    DAEConfigurationError,
    DAEAlgebraicError,
    DAENumericalError,
    DAESolution,
    DAESolver,
)
from .transient_stability import (
    MachineFrequencyReadModel,
    TransientStabilityError,
    TransientStabilityResult,
    TransientStabilitySolver,
)

__all__ = [
    "Integrator",
    "RK4Integrator",
    "TrapezoidalIntegrator",
    "SwingEquation",
    "ClassicalMachineParameters",
    "ClassicalSynchronousMachine",
    "MachineElectricalOutput",
    "MultiMachineSystem",
    "SimulationEvent",
    "EventOperation",
    "EventBatchConflictError",
    "EventExecution",
    "EventTransition",
    "EventManager",
    "AlgebraicNetworkSolution",
    "NetworkSolver",
    "MechanicalPowerMap",
    "DAESolverError",
    "DAEConfigurationError",
    "DAEAlgebraicError",
    "DAENumericalError",
    "DAESolution",
    "DAESolver",
    "MachineFrequencyReadModel",
    "TransientStabilityError",
    "TransientStabilityResult",
    "TransientDiscontinuity",
    "TransientStabilitySolver",
]
