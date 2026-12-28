from __future__ import annotations

import pytest

from core.application.solver_provider import (
    SolverBackend,
    SolverProviderDescriptor,
    SolverProviderError,
    SolverProviderRegistry,
    SolverRequest,
)
from core.application.study_solver_runtime import StudySolverComposition, StudySolverScope


class FakeSolver:
    def initialize(self, *, instance_id, initial_time, configuration):
        self.instance_id = instance_id

    def checkpoint(self):
        return None

    def restore(self, checkpoint):
        return None


def _registry():
    registry = SolverProviderRegistry()
    registry.register(
        SolverProviderDescriptor(
            provider_id="vendor.generator",
            plugin_id="generator",
            provider_version="2.1.0",
            supported_backends=(SolverBackend.CPU,),
        ),
        lambda backend: FakeSolver(),
    )
    return registry


def test_each_study_owns_an_independent_recorder_and_orchestrator():
    registry = _registry()
    active_scope = ("project-A", 4)
    authority = lambda: active_scope
    first = StudySolverComposition(
        registry,
        scope=StudySolverScope("project-A", 4),
        active_scope_provider=authority,
    )
    second = StudySolverComposition(
        registry,
        scope=StudySolverScope("project-A", 4),
        active_scope_provider=authority,
    )

    request = SolverRequest(
        plugin_id="generator",
        workload="dae",
        requested_backend=SolverBackend.CPU,
    )
    first.add_solver_for_request(
        instance_id="study-1-generator",
        request=request,
    )

    assert first.orchestrator is not second.orchestrator
    assert len(first.resolution_records) == 1
    assert second.resolution_records == ()
    assert first.resolution_records[0]["provider_id"] == "vendor.generator"
    assert first.resolution_records[0]["selected_backend"] == "cpu"

    first.close()
    second.close()


def test_study_solver_composition_rejects_stale_activation_before_creation():
    registry = _registry()
    active_scope = ("project-A", 4)
    composition = StudySolverComposition(
        registry,
        scope=StudySolverScope("project-A", 4),
        active_scope_provider=lambda: active_scope,
    )
    active_scope = ("project-A", 5)

    with pytest.raises(SolverProviderError, match="stale or inactive"):
        composition.add_solver_for_request(
            instance_id="stale-generator",
            request=SolverRequest(
                plugin_id="generator",
                workload="dae",
                requested_backend=SolverBackend.CPU,
            ),
        )
    assert composition.resolution_records == ()
    composition.close()


def test_study_solver_scope_validates_project_and_generation():
    with pytest.raises(ValueError):
        StudySolverScope("", 1)
    with pytest.raises(ValueError):
        StudySolverScope("project-A", 0)
