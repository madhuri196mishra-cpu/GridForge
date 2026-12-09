from __future__ import annotations

import pytest

from core.application.solver_provider import (
    ElectricalExchange,
    MultiPluginSolverOrchestrator,
    SolverAdvanceResult,
    SolverBackend,
    SolverProviderDescriptor,
    SolverProviderRegistrationError,
    SolverProviderRegistry,
    SolverSynchronizationError,
)


class FakeSolver:
    def __init__(self, backend: SolverBackend, *, fail: bool = False) -> None:
        self.backend = backend
        self.fail = fail
        self.time = 0.0
        self.steps = 0
        self.received_frames = []

    def initialize(self, *, instance_id, initial_time, configuration):
        self.instance_id = instance_id
        self.time = initial_time
        self.configuration = dict(configuration)

    def advance_to(self, *, target_time, exchanges):
        self.received_frames.append(exchanges)
        self.time = target_time
        self.steps += 1
        if self.fail:
            raise RuntimeError("plugin numerical failure")
        return SolverAdvanceResult(
            target_time,
            (ElectricalExchange(self.instance_id, "terminal-voltage", {"value": self.steps}),),
        )

    def checkpoint(self):
        return self.time, self.steps

    def restore(self, checkpoint):
        self.time, self.steps = checkpoint


def _registry(factory):
    registry = SolverProviderRegistry()
    registry.register(
        SolverProviderDescriptor(
            provider_id="vendor.generator",
            plugin_id="generator",
            provider_version="2.1.0",
            supported_backends=(SolverBackend.CPU, SolverBackend.GPU, SolverBackend.NPU),
        ),
        factory,
    )
    return registry


def test_provider_registry_validates_version_backend_and_duplicate_identity():
    registry = _registry(lambda backend: FakeSolver(backend))
    assert registry.descriptor("vendor.generator").contract_version == "1.0"
    with pytest.raises(SolverProviderRegistrationError):
        registry.create("vendor.generator", "tpu")
    with pytest.raises(SolverProviderRegistrationError):
        registry.register(
            SolverProviderDescriptor(
                provider_id="vendor.generator",
                plugin_id="other",
                provider_version="1.0.0",
            ),
            lambda backend: FakeSolver(backend),
        )
    with pytest.raises(ValueError):
        SolverProviderDescriptor(
            provider_id="vendor.incompatible",
            plugin_id="vendor",
            provider_version="1.0.0",
            contract_version="2.0.0",
        )


def test_orchestrator_instantiates_independent_instances_and_commits_barrier_exchanges():
    created = []
    registry = _registry(lambda backend: created.append(FakeSolver(backend)) or created[-1])
    orchestrator = MultiPluginSolverOrchestrator(registry)
    orchestrator.add_solver(
        instance_id="generator-1", provider_id="vendor.generator",
        backend=SolverBackend.GPU, configuration={"machine": "G-1"},
    )
    orchestrator.add_solver(
        instance_id="motor-1", provider_id="vendor.generator",
        backend=SolverBackend.NPU, configuration={"machine": "M-1"},
    )

    assert created[0] is not created[1]
    frame = orchestrator.advance_to(0.05)

    assert frame.epoch == 1
    assert frame.time == 0.05
    assert {item.source_instance_id for item in frame.exchanges} == {"generator-1", "motor-1"}
    assert created[0].received_frames[0].epoch == 0
    assert created[1].received_frames[0].epoch == 0


def test_failed_plugin_step_rolls_back_all_solvers_and_exchange_publication():
    created = []

    def factory(backend):
        solver = FakeSolver(backend, fail=False)
        created.append(solver)
        return solver

    registry = _registry(factory)
    orchestrator = MultiPluginSolverOrchestrator(registry)
    orchestrator.add_solver(instance_id="a", provider_id="vendor.generator", backend=SolverBackend.CPU)
    orchestrator.add_solver(instance_id="b", provider_id="vendor.generator", backend=SolverBackend.CPU)
    created[1].fail = True
    before = orchestrator.exchange_frame

    with pytest.raises(RuntimeError, match="plugin numerical failure"):
        orchestrator.advance_to(1.0)

    assert orchestrator.exchange_frame == before
    assert [(solver.time, solver.steps) for solver in created] == [(0.0, 0), (0.0, 0)]


def test_checkpoint_restores_plugin_state_and_committed_exchange_frame():
    created = []
    registry = _registry(lambda backend: created.append(FakeSolver(backend)) or created[-1])
    orchestrator = MultiPluginSolverOrchestrator(registry)
    orchestrator.add_solver(instance_id="g", provider_id="vendor.generator", backend=SolverBackend.CPU)
    committed = orchestrator.advance_to(0.25)
    checkpoint = orchestrator.checkpoint()
    orchestrator.advance_to(0.5)

    orchestrator.restore(checkpoint)

    assert orchestrator.exchange_frame == committed
    assert created[0].time == 0.25
    assert created[0].steps == 1


def test_solver_must_reach_exact_common_barrier():
    class EarlySolver(FakeSolver):
        def advance_to(self, *, target_time, exchanges):
            self.time = target_time - 0.1
            return SolverAdvanceResult(self.time)

    registry = _registry(lambda backend: EarlySolver(backend))
    orchestrator = MultiPluginSolverOrchestrator(registry)
    orchestrator.add_solver(instance_id="early", provider_id="vendor.generator", backend=SolverBackend.CPU)
    with pytest.raises(SolverSynchronizationError):
        orchestrator.advance_to(1.0)
    assert orchestrator.exchange_frame.time == 0.0
