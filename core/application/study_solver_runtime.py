"""Per-study solver composition and provenance ownership.

Application creates one instance for each Study execution. The runtime reuses
Application's provider registry but owns its orchestrator and recorder, so
parallel studies cannot mix solver instances or resolution evidence.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from .solver_provider import (
    MultiPluginSolverOrchestrator,
    SolverProviderError,
    SolverProviderRegistry,
    SolverRequest,
    SolverResolutionRecorder,
)


@dataclass(frozen=True, slots=True)
class StudySolverScope:
    """Immutable project activation identity for one Study execution."""

    project_id: str
    activation_generation: int

    def __post_init__(self) -> None:
        if not isinstance(self.project_id, str) or not self.project_id.strip():
            raise ValueError("Study solver project_id must be non-empty.")
        if (
            isinstance(self.activation_generation, bool)
            or not isinstance(self.activation_generation, int)
            or self.activation_generation < 1
        ):
            raise ValueError("Study solver activation_generation must be positive.")
        object.__setattr__(self, "project_id", self.project_id.strip())


class StudySolverComposition:
    """Execution-local orchestrator and recorder bound to one live project scope.

    The supplied authority must return the currently active (project_id,
    activation_generation) pair. A captured identity alone is not sufficient:
    every orchestrator scope check revalidates it against Application authority.
    """

    def __init__(
        self,
        registry: SolverProviderRegistry,
        *,
        scope: StudySolverScope,
        active_scope_provider: Callable[[], tuple[str, int] | None],
    ) -> None:
        if not isinstance(registry, SolverProviderRegistry):
            raise TypeError("registry must be a SolverProviderRegistry.")
        if not isinstance(scope, StudySolverScope):
            raise TypeError("scope must be a StudySolverScope.")
        if not callable(active_scope_provider):
            raise TypeError("active_scope_provider must be callable.")

        self._scope = scope
        self._recorder = SolverResolutionRecorder()
        self._orchestrator = MultiPluginSolverOrchestrator(
            registry,
            resolution_recorder=self._recorder,
        )
        self._closed = False

        def require_current_scope() -> tuple[str, int]:
            if self._closed:
                raise SolverProviderError("Study solver composition is closed.")
            current = active_scope_provider()
            expected = (scope.project_id, scope.activation_generation)
            if current != expected:
                raise SolverProviderError(
                    "Study solver composition belongs to a stale or inactive project activation."
                )
            return expected

        # Validate before binding so a queued/stale Study cannot create a
        # solver composition after its project activation has changed.
        require_current_scope()
        self._require_current_scope = require_current_scope
        self._orchestrator.bind_project_scope_provider(require_current_scope)

    @property
    def scope(self) -> StudySolverScope:
        return self._scope

    @property
    def orchestrator(self) -> MultiPluginSolverOrchestrator:
        if self._closed:
            raise SolverProviderError("Study solver composition is closed.")
        return self._orchestrator

    @property
    def resolution_records(self) -> tuple[dict[str, object], ...]:
        """Return detached JSON-compatible records for the execution manifest."""
        records = self._recorder.records
        return tuple(
            {
                key: list(value) if isinstance(value, tuple) else value
                for key, value in record.items()
            }
            for record in records
        )

    def add_solver_for_request(self, *, instance_id: str, request: SolverRequest, configuration=None):
        """Create a provider-backed solver only while this Study scope is current."""
        if self._closed:
            raise SolverProviderError("Study solver composition is closed.")
        # Check before provider construction/solver initialization, not merely
        # when the orchestrator later records the instance scope.
        self._require_current_scope()
        return self._orchestrator.add_solver_for_request(
            instance_id=instance_id,
            request=request,
            configuration=configuration,
        )

    @property
    def has_resolutions(self) -> bool:
        return bool(self._recorder.records)

    def close(self) -> None:
        """Close solver instances; retain recorder evidence for manifest capture."""
        if self._closed:
            return
        self._orchestrator.close()
        self._closed = True


__all__ = ["StudySolverScope", "StudySolverComposition"]
