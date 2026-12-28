from __future__ import annotations

import pytest

from core.application.solver_provider import (
    ElectricalExchange,
    ElectricalExchangeFrame,
    MultiPluginSolverOrchestrator,
    SolverAdvanceResult,
    SolverBackend,
    SolverProviderDescriptor,
    SolverProviderError,
    SolverProviderRegistrationError,
    SolverProviderRegistry,
    SolverRequest,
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


def _orchestrator(registry):
    """Compose a test orchestrator with explicit Application project authority."""
    orchestrator = MultiPluginSolverOrchestrator(registry)
    orchestrator.bind_project_scope_provider(lambda: ("test-project", 1))
    return orchestrator


def test_provider_registry_validates_version_backend_and_duplicate_identity():
    registry = _registry(lambda backend: FakeSolver(backend))
    assert registry.descriptor("vendor.generator").contract_version == "1.0.0"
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
    orchestrator = _orchestrator(registry)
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
    orchestrator = _orchestrator(registry)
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
    orchestrator = _orchestrator(registry)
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
    orchestrator = _orchestrator(registry)
    orchestrator.add_solver(instance_id="early", provider_id="vendor.generator", backend=SolverBackend.CPU)
    with pytest.raises(SolverSynchronizationError):
        orchestrator.advance_to(1.0)
    assert orchestrator.exchange_frame.time == 0.0


def test_orchestrator_rejects_provider_factory_that_reuses_solver_object():
    shared = FakeSolver(SolverBackend.CPU)
    registry = _registry(lambda backend: shared)
    orchestrator = _orchestrator(registry)
    orchestrator.add_solver(
        instance_id="first", provider_id="vendor.generator", backend=SolverBackend.CPU
    )
    with pytest.raises(SolverProviderRegistrationError, match="must be independent"):
        orchestrator.add_solver(
            instance_id="second", provider_id="vendor.generator", backend=SolverBackend.CPU
        )


def test_registry_resolves_backend_by_workload_precision_and_coupling_mode():
    registry = SolverProviderRegistry()
    registry.register(
        SolverProviderDescriptor(
            provider_id="vendor.motor.cuda",
            plugin_id="vendor.motor",
            provider_version="1.0.0",
            supported_backends=(SolverBackend.GPU,),
            workloads=frozenset({"ode"}),
            precisions=frozenset({"float64"}),
            coupling_modes=frozenset({"partitioned"}),
        ),
        lambda backend: FakeSolver(backend),
    )

    resolution = registry.resolve(
        SolverRequest(
            plugin_id="vendor.motor",
            workload="ode",
            precision="float64",
            coupling_mode="partitioned",
            requested_backend=SolverBackend.GPU,
        )
    )

    assert resolution.provider_id == "vendor.motor.cuda"
    assert resolution.selected_backend is SolverBackend.GPU
    assert resolution.fallback_used is False

    with pytest.raises(SolverProviderRegistrationError, match="No registered solver"):
        registry.resolve(
            SolverRequest(
                plugin_id="vendor.motor",
                workload="dae",
                precision="float64",
                coupling_mode="partitioned",
            )
        )


def test_registry_cpu_fallback_requires_matching_numerical_contract_and_tolerance():
    registry = SolverProviderRegistry()
    registry.register(
        SolverProviderDescriptor(
            provider_id="vendor.motor.cpu",
            plugin_id="vendor.motor",
            provider_version="1.0.0",
            supported_backends=(SolverBackend.CPU,),
            workloads=frozenset({"ode"}),
            numerical_contract_id="motor.induction.ode.v1",
            numerical_equivalence_tolerance=1e-8,
        ),
        lambda backend: FakeSolver(backend),
    )

    resolution = registry.resolve(
        SolverRequest(
            plugin_id="vendor.motor",
            workload="ode",
            requested_backend=SolverBackend.GPU,
            numerical_contract_id="motor.induction.ode.v1",
            maximum_equivalence_tolerance=1e-7,
        )
    )
    assert resolution.selected_backend is SolverBackend.CPU
    assert resolution.fallback_used is True
    assert resolution.reason == "requested_backend_unavailable_cpu_fallback"

    with pytest.raises(SolverProviderRegistrationError, match="numerical equivalence"):
        registry.resolve(
            SolverRequest(
                plugin_id="vendor.motor",
                workload="ode",
                requested_backend=SolverBackend.GPU,
            )
        )


def test_unavailable_or_non_checkpointable_provider_is_not_selected_or_instantiated():
    registry = SolverProviderRegistry()
    registry.register(
        SolverProviderDescriptor(
            provider_id="vendor.motor.gpu",
            plugin_id="vendor.motor",
            provider_version="1.0.0",
            supported_backends=(SolverBackend.GPU,),
            available=False,
        ),
        lambda backend: FakeSolver(backend),
    )
    with pytest.raises(SolverProviderRegistrationError, match="No registered solver"):
        registry.resolve(SolverRequest(plugin_id="vendor.motor", workload="ode"))

    registry.register(
        SolverProviderDescriptor(
            provider_id="vendor.motor.no-rollback",
            plugin_id="vendor.motor",
            provider_version="1.0.0",
            supported_backends=(SolverBackend.CPU,),
            supports_checkpoint=True,
            supports_rollback=False,
        ),
        lambda backend: FakeSolver(backend),
    )
    orchestrator = _orchestrator(registry)
    with pytest.raises(SolverProviderRegistrationError, match="checkpoint and rollback"):
        orchestrator.add_solver(
            instance_id="motor",
            provider_id="vendor.motor.no-rollback",
            backend=SolverBackend.CPU,
        )


def test_electrical_exchange_frame_carries_per_unit_context_and_freezes_payloads():
    payload = {"phasors": {"A": 1 + 0j}, "labels": ["phase-A"]}
    exchange = ElectricalExchange("motor-1", "terminal-state", payload)
    frame = ElectricalExchangeFrame(
        epoch=1,
        time=0.1,
        exchanges=(exchange,),
        bus_voltages_pu={"BUS-1": 1 + 0j},
        current_injections_pu={"BUS-1": 0.2 - 0.1j},
        voltage_base_kv_by_bus={"BUS-1": 11.0},
        current_base_a_by_bus={"BUS-1": 100.0},
        phase_ids_by_bus={"BUS-1": ("A", "B", "C")},
        power_base_mva=10.0,
        frequency_hz=50.0,
        topology_revision=7,
    )

    assert frame.bus_voltages_pu["BUS-1"] == 1 + 0j
    assert frame.current_injections_pu["BUS-1"] == 0.2 - 0.1j
    assert frame.topology_revision == 7
    assert frame.plugin_outputs == {}
    with pytest.raises(TypeError):
        exchange.payload["new"] = 1
    with pytest.raises(TypeError):
        exchange.payload["phasors"]["A"] = 0j


def test_network_exchange_resolution_is_part_of_atomic_solver_barrier():
    created = []
    registry = _registry(lambda backend: created.append(FakeSolver(backend)) or created[-1])
    orchestrator = _orchestrator(registry)
    orchestrator.add_solver(
        instance_id="generator-1",
        provider_id="vendor.generator",
        backend=SolverBackend.CPU,
    )

    def network_solver(frame):
        assert frame.time == 0.25
        assert frame.plugin_outputs["generator-1"]["terminal-voltage"]["value"] == 1
        return {"BUS-1": 1.01 + 0.0j}

    frame = orchestrator.advance_to(0.25, network_solver=network_solver)

    assert frame.bus_voltages_pu["BUS-1"] == 1.01 + 0.0j
    assert frame.epoch == 1
    assert created[0].time == 0.25


def test_network_solver_failure_rolls_back_plugin_state_and_exchange_frame():
    created = []
    registry = _registry(lambda backend: created.append(FakeSolver(backend)) or created[-1])
    orchestrator = _orchestrator(registry)
    orchestrator.add_solver(
        instance_id="generator-1",
        provider_id="vendor.generator",
        backend=SolverBackend.CPU,
    )
    previous = orchestrator.exchange_frame

    def failed_network_solver(frame):
        raise RuntimeError("network algebraic solve failed")

    with pytest.raises(RuntimeError, match="network algebraic solve failed"):
        orchestrator.advance_to(0.5, network_solver=failed_network_solver)

    assert orchestrator.exchange_frame == previous
    assert created[0].time == 0.0
    assert created[0].steps == 0


def test_solver_request_resolution_instantiates_selected_provider_variant():
    registry = _registry(lambda backend: FakeSolver(backend))
    orchestrator = _orchestrator(registry)

    resolution = orchestrator.add_solver_for_request(
        instance_id="generator-auto",
        request=SolverRequest(
            plugin_id="generator",
            workload="dae",
            requested_backend="auto",
            backend_preference=(SolverBackend.CPU,),
        ),
    )

    assert resolution.provider_id == "vendor.generator"
    assert resolution.selected_backend is SolverBackend.CPU
    assert orchestrator.instance_ids == ("generator-auto",)


def test_topology_revision_change_fails_closed_before_plugin_advancement():
    created = []
    registry = _registry(lambda backend: created.append(FakeSolver(backend)) or created[-1])
    orchestrator = _orchestrator(registry)
    orchestrator.bind_initial_exchange_frame(
        ElectricalExchangeFrame(epoch=0, time=0.0, topology_revision=12)
    )
    orchestrator.add_solver(
        instance_id="generator-1",
        provider_id="vendor.generator",
        backend=SolverBackend.CPU,
    )

    with pytest.raises(SolverSynchronizationError, match="topology revision changed"):
        orchestrator.advance_to(0.1, topology_revision=13)

    assert created[0].steps == 0
    assert orchestrator.exchange_frame.topology_revision == 12


def test_solver_removal_and_composition_close_preserve_or_release_lifecycle():
    class ClosableSolver(FakeSolver):
        def __init__(self, backend):
            super().__init__(backend)
            self.closed = False

        def close(self):
            self.closed = True

    created = []
    registry = _registry(lambda backend: created.append(ClosableSolver(backend)) or created[-1])
    orchestrator = _orchestrator(registry)
    orchestrator.bind_initial_exchange_frame(
        ElectricalExchangeFrame(
            epoch=0,
            time=0.0,
            bus_voltages_pu={"BUS-1": 1 + 0j},
            topology_revision=4,
        )
    )
    orchestrator.add_solver(
        instance_id="generator-1",
        provider_id="vendor.generator",
        backend=SolverBackend.CPU,
    )
    orchestrator.remove_solver("generator-1")

    assert created[0].closed is True
    assert orchestrator.exchange_frame.bus_voltages_pu["BUS-1"] == 1 + 0j
    assert orchestrator.exchange_frame.topology_revision == 4

    orchestrator.add_solver(
        instance_id="generator-2",
        provider_id="vendor.generator",
        backend=SolverBackend.CPU,
    )
    orchestrator.close()
    assert created[1].closed is True
    assert orchestrator.instance_ids == ()
    assert orchestrator.exchange_frame.time == 0.0


def test_orchestrator_rejects_solver_creation_without_application_project_authority():
    registry = _registry(lambda backend: FakeSolver(backend))
    orchestrator = MultiPluginSolverOrchestrator(registry)

    with pytest.raises(SolverProviderError, match="project scope authority is not configured"):
        orchestrator.add_solver(
            instance_id="unscoped-generator",
            provider_id="vendor.generator",
            backend=SolverBackend.CPU,
        )
    assert orchestrator.instance_ids == ()
