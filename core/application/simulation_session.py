"""Application-owned lifecycle for deterministic multi-plugin simulation sessions.

The committed ElectricalExchangeFrame is the simulation-time authority. This
service adds project/revision scoping and explicit session controls around the
existing solver orchestrator; it does not create a second clock or scheduler.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from threading import RLock
from typing import Callable

from .revision import ProjectRevision
from .solver_provider import (
    ElectricalExchangeFrame,
    MultiPluginSolverOrchestrator,
    SolverCompositionCheckpoint,
)


class SimulationSessionError(RuntimeError):
    """Raised when a simulation-session operation violates its lifecycle."""


class SimulationSessionState(str, Enum):
    IDLE = "idle"
    READY = "ready"
    STEPPING = "stepping"
    STOPPED = "stopped"
    FAILED = "failed"
    INVALIDATED = "invalidated"


@dataclass(frozen=True, slots=True)
class SimulationSessionSnapshot:
    """Immutable session status bound to one project activation and revision."""

    state: SimulationSessionState
    project_id: str | None
    activation_generation: int | None
    source_revision: ProjectRevision | None
    simulation_time: float | None
    exchange_epoch: int | None
    solver_instance_ids: tuple[str, ...]
    failure_reason: str | None = None


SimulationScopeProvider = Callable[[], tuple[str, int, ProjectRevision]]


class SimulationSessionService:
    """Coordinate explicit solver steps, stop-at-barrier and checkpoint reset.

    The service deliberately has no automatic Run loop. A caller supplies each
    target simulation time. Solver synchronization, electrical exchange
    publication and rollback remain owned by MultiPluginSolverOrchestrator.
    """

    def __init__(
        self,
        orchestrator: MultiPluginSolverOrchestrator,
        scope_provider: SimulationScopeProvider,
    ) -> None:
        if not isinstance(orchestrator, MultiPluginSolverOrchestrator):
            raise TypeError("orchestrator must be a MultiPluginSolverOrchestrator.")
        if not callable(scope_provider):
            raise TypeError("scope_provider must be callable.")
        self._orchestrator = orchestrator
        self._scope_provider = scope_provider
        self._lock = RLock()
        self._state = SimulationSessionState.IDLE
        self._project_id: str | None = None
        self._activation_generation: int | None = None
        self._source_revision: ProjectRevision | None = None
        self._topology_revision: int | None = None
        self._initial_checkpoint: SolverCompositionCheckpoint | None = None
        self._failure_reason: str | None = None

    def _current_scope(self) -> tuple[str, int, ProjectRevision]:
        scope = self._scope_provider()
        if not isinstance(scope, tuple) or len(scope) != 3:
            raise SimulationSessionError("Application did not provide a complete simulation project scope.")
        project_id, generation, revision = scope
        if not isinstance(project_id, str) or not project_id.strip():
            raise SimulationSessionError("Simulation requires an active project identity.")
        if isinstance(generation, bool) or not isinstance(generation, int) or generation < 1:
            raise SimulationSessionError("Simulation requires a positive project activation generation.")
        if not isinstance(revision, ProjectRevision):
            raise SimulationSessionError("Simulation requires an authoritative ProjectRevision.")
        return project_id, generation, revision

    def _assert_scope(self) -> None:
        if self._project_id is None or self._activation_generation is None or self._source_revision is None:
            raise SimulationSessionError("No simulation session is active.")
        current = self._current_scope()
        expected = (self._project_id, self._activation_generation, self._source_revision)
        if current != expected:
            self._state = SimulationSessionState.INVALIDATED
            self._initial_checkpoint = None
            self._failure_reason = (
                "Project identity, activation generation or engineering revision changed; "
                "the simulation session is invalidated."
            )
            raise SimulationSessionError(self._failure_reason)

    def _snapshot(self) -> SimulationSessionSnapshot:
        frame: ElectricalExchangeFrame | None = None
        if self._state in {
            SimulationSessionState.READY,
            SimulationSessionState.STEPPING,
            SimulationSessionState.STOPPED,
            SimulationSessionState.FAILED,
        }:
            try:
                frame = self._orchestrator.exchange_frame
            except Exception:
                frame = None
        return SimulationSessionSnapshot(
            state=self._state,
            project_id=self._project_id,
            activation_generation=self._activation_generation,
            source_revision=self._source_revision,
            simulation_time=frame.time if frame is not None else None,
            exchange_epoch=frame.epoch if frame is not None else None,
            solver_instance_ids=self._orchestrator.instance_ids,
            failure_reason=self._failure_reason,
        )

    @property
    def snapshot(self) -> SimulationSessionSnapshot:
        with self._lock:
            if self._state in {
                SimulationSessionState.READY,
                SimulationSessionState.STOPPED,
            }:
                try:
                    self._assert_scope()
                except SimulationSessionError:
                    pass
            return self._snapshot()

    @property
    def exchange_frame(self) -> ElectricalExchangeFrame:
        with self._lock:
            self._assert_scope()
            if self._state not in {
                SimulationSessionState.READY,
                SimulationSessionState.STEPPING,
                SimulationSessionState.STOPPED,
            }:
                raise SimulationSessionError(
                    f"Simulation frame is unavailable while session state is {self._state.value!r}."
                )
            return self._orchestrator.exchange_frame

    def start(self) -> SimulationSessionSnapshot:
        with self._lock:
            if self._state not in {
                SimulationSessionState.IDLE,
                SimulationSessionState.INVALIDATED,
            }:
                raise SimulationSessionError(
                    f"Cannot start a simulation session from state {self._state.value!r}."
                )
            if self._state is SimulationSessionState.INVALIDATED and self._orchestrator.instance_ids:
                raise SimulationSessionError(
                    "Outgoing project solver instances were not fully closed; refusing to reuse them."
                )
            if self._orchestrator.instance_ids == ():
                raise SimulationSessionError(
                    "Simulation requires at least one registered and initialized plugin solver."
                )
            project_id, generation, revision = self._current_scope()
            checkpoint = self._orchestrator.checkpoint()
            self._project_id = project_id
            self._activation_generation = generation
            self._source_revision = revision
            self._topology_revision = checkpoint.frame.topology_revision
            self._initial_checkpoint = checkpoint
            self._failure_reason = None
            self._state = SimulationSessionState.READY
            return self._snapshot()

    def step_to(self, target_time: float) -> ElectricalExchangeFrame:
        with self._lock:
            self._assert_scope()
            if self._state is not SimulationSessionState.READY:
                raise SimulationSessionError(
                    f"Cannot step a simulation session from state {self._state.value!r}."
                )
            self._state = SimulationSessionState.STEPPING
            try:
                assert self._source_revision is not None
                frame = self._orchestrator.advance_to(
                    target_time,
                    topology_revision=self._topology_revision,
                )
                self._assert_scope()
                if frame.time != float(target_time):
                    raise SimulationSessionError(
                        "Solver orchestrator did not commit the requested simulation-time barrier."
                    )
                self._state = SimulationSessionState.READY
                return frame
            except Exception as exc:
                if self._state is not SimulationSessionState.INVALIDATED:
                    self._state = SimulationSessionState.FAILED
                    self._failure_reason = str(exc).strip() or type(exc).__name__
                raise

    def stop(self) -> SimulationSessionSnapshot:
        """Stop after the current synchronous solver barrier has completed."""
        with self._lock:
            self._assert_scope()
            if self._state is SimulationSessionState.STOPPED:
                return self._snapshot()
            if self._state is not SimulationSessionState.READY:
                raise SimulationSessionError(
                    f"Cannot stop a simulation session from state {self._state.value!r}."
                )
            self._state = SimulationSessionState.STOPPED
            return self._snapshot()

    def reset(self) -> SimulationSessionSnapshot:
        """Restore the exact initial solver checkpoint for this project session."""
        with self._lock:
            self._assert_scope()
            if self._state not in {
                SimulationSessionState.READY,
                SimulationSessionState.STOPPED,
                SimulationSessionState.FAILED,
            }:
                raise SimulationSessionError(
                    f"Cannot reset a simulation session from state {self._state.value!r}."
                )
            if self._initial_checkpoint is None:
                raise SimulationSessionError("The initial solver checkpoint is unavailable.")
            try:
                self._orchestrator.restore(self._initial_checkpoint)
            except Exception as exc:
                self._state = SimulationSessionState.FAILED
                self._failure_reason = f"Simulation reset failed: {str(exc).strip() or type(exc).__name__}"
                raise
            self._failure_reason = None
            self._state = SimulationSessionState.READY
            return self._snapshot()

    def invalidate(self, reason: str = "Project lifecycle changed.") -> None:
        """Invalidate a session after Application commits a project transition."""
        with self._lock:
            self._initial_checkpoint = None
            self._project_id = None
            self._activation_generation = None
            self._source_revision = None
            self._topology_revision = None
            self._failure_reason = reason
            self._state = SimulationSessionState.INVALIDATED

    def prepare_for_new_project(self) -> None:
        """Re-arm only after Application has closed every outgoing solver instance."""
        with self._lock:
            if self._state is not SimulationSessionState.INVALIDATED:
                raise SimulationSessionError("Only an invalidated session can be re-armed.")
            if self._orchestrator.instance_ids:
                raise SimulationSessionError(
                    "Outgoing project solver instances must be closed before a new session can start."
                )
            self._failure_reason = None
            self._state = SimulationSessionState.IDLE


__all__ = [
    "SimulationSessionError",
    "SimulationSessionState",
    "SimulationSessionSnapshot",
    "SimulationSessionService",
]
