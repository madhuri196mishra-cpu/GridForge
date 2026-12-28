from __future__ import annotations

import pytest

from core.plugin_sdk import EngineeringPluginHost
from plugins.generator_dynamics.solver_plugin import GeneratorSolverProviderPlugin

from plugins.motor_dynamics.solver_provider import (
    MOTOR_SOLVER_PROVIDER_ID,
    register_motor_solver_provider,
)

from core.application.solver_provider import (
    ElectricalExchange,
    ElectricalExchangeFrame,
    MultiPluginSolverOrchestrator,
    SolverAdvanceResult,
    SolverBackend,
    SolverProviderRegistry,
    SolverProviderRegistrationError,
)
from plugins.generator_dynamics.solver_provider import (
    GENERATOR_SOLVER_PROVIDER_ID,
    register_generator_solver_provider,
)

from plugins.load_dynamics.catalog import LoadConnection, LoadFamily, LoadNameplate, ZIPLoadModel
from plugins.load_dynamics.solver_provider import (
    LOAD_SOLVER_PROVIDER_ID,
    register_load_solver_provider,
)


class FakeGeneratorSolver:
    def __init__(self, backend: SolverBackend) -> None:
        self.backend = backend
        self.time = 0.0
        self.steps = 0

    def initialize(self, *, instance_id, initial_time, configuration):
        self.instance_id = instance_id
        self.time = initial_time

    def advance_to(self, *, target_time, exchanges):
        self.time = target_time
        self.steps += 1
        return SolverAdvanceResult(
            target_time,
            (ElectricalExchange(self.instance_id, "generator-state", {"state": [1.0]}),),
        )

    def checkpoint(self):
        return self.time, self.steps

    def restore(self, checkpoint):
        self.time, self.steps = checkpoint


class FakeMotorSolver(FakeGeneratorSolver):
    def advance_to(self, *, target_time, exchanges):
        self.time = target_time
        self.steps += 1
        return SolverAdvanceResult(
            target_time,
            (ElectricalExchange(self.instance_id, "motor-current", {"rms_a": 42.0}),),
        )


class FakeApplication:
    def __init__(self) -> None:
        self.solver_provider_registry = SolverProviderRegistry()
        self.multi_plugin_solver_orchestrator = MultiPluginSolverOrchestrator(
            self.solver_provider_registry
        )
        self.multi_plugin_solver_orchestrator.bind_project_scope_provider(
            lambda: ("test-project", 1)
        )


def test_generator_provider_registers_independent_cpu_solver_instances():
    application = FakeApplication()
    created = []

    def factory(backend):
        solver = FakeGeneratorSolver(backend)
        created.append(solver)
        return solver

    unregister = register_generator_solver_provider(application, solver_factory=factory)
    descriptor = application.solver_provider_registry.descriptor(GENERATOR_SOLVER_PROVIDER_ID)
    assert descriptor.plugin_id == "gridforge.plugin.generator_dynamics"
    assert descriptor.supported_backends == (SolverBackend.CPU,)

    application.multi_plugin_solver_orchestrator.add_solver(
        instance_id="generator-1",
        provider_id=GENERATOR_SOLVER_PROVIDER_ID,
        backend=SolverBackend.CPU,
    )
    application.multi_plugin_solver_orchestrator.add_solver(
        instance_id="generator-2",
        provider_id=GENERATOR_SOLVER_PROVIDER_ID,
        backend=SolverBackend.CPU,
    )
    assert created[0] is not created[1]
    frame = application.multi_plugin_solver_orchestrator.advance_to(0.01)
    assert frame.time == 0.01
    assert {item.source_instance_id for item in frame.exchanges} == {
        "generator-1",
        "generator-2",
    }
    application.multi_plugin_solver_orchestrator.remove_solver("generator-1")
    application.multi_plugin_solver_orchestrator.remove_solver("generator-2")
    unregister()


def test_generator_provider_teardown_is_blocked_until_instances_are_removed():
    application = FakeApplication()
    unregister = register_generator_solver_provider(
        application,
        solver_factory=lambda backend: FakeGeneratorSolver(backend),
    )
    application.multi_plugin_solver_orchestrator.add_solver(
        instance_id="generator-1",
        provider_id=GENERATOR_SOLVER_PROVIDER_ID,
        backend=SolverBackend.CPU,
    )

    with pytest.raises(SolverProviderRegistrationError, match="active"):
        unregister()

    application.multi_plugin_solver_orchestrator.remove_solver("generator-1")
    unregister()

    with pytest.raises(SolverProviderRegistrationError, match="Unknown solver provider"):
        application.solver_provider_registry.descriptor(GENERATOR_SOLVER_PROVIDER_ID)


def test_generator_provider_does_not_advertise_unverified_gpu_or_npu():
    application = FakeApplication()
    factory = lambda backend: FakeGeneratorSolver(backend)

    for backend in (SolverBackend.GPU, SolverBackend.NPU):
        with pytest.raises(ValueError, match="no executable backend"):
            register_generator_solver_provider(
                application,
                solver_factory=factory,
                supported_backends=(SolverBackend.CPU, backend),
            )


def test_generator_provider_rejects_duplicate_registration():
    application = FakeApplication()
    factory = lambda backend: FakeGeneratorSolver(backend)
    register_generator_solver_provider(application, solver_factory=factory)

    with pytest.raises(SolverProviderRegistrationError, match="already registered"):
        register_generator_solver_provider(application, solver_factory=factory)



def test_generator_provider_plugin_lifecycle_retries_shutdown_after_active_instances_stop():
    application = FakeApplication()
    host = EngineeringPluginHost(application)
    plugin = GeneratorSolverProviderPlugin(
        solver_factory=lambda backend: FakeGeneratorSolver(backend)
    )

    host.activate(plugin, services={})
    assert host.active_plugin_ids == ("gridforge.plugin.generator_dynamics",)
    assert application.solver_provider_registry.descriptor(
        GENERATOR_SOLVER_PROVIDER_ID
    ).plugin_id == "gridforge.plugin.generator_dynamics"

    application.multi_plugin_solver_orchestrator.add_solver(
        instance_id="generator-live",
        provider_id=GENERATOR_SOLVER_PROVIDER_ID,
        backend=SolverBackend.CPU,
    )
    with pytest.raises(RuntimeError, match="shutdown incomplete"):
        host.shutdown_all()

    # Failed teardown retains both plugin ownership and its unregister handle.
    assert host.active_plugin_ids == ("gridforge.plugin.generator_dynamics",)
    application.multi_plugin_solver_orchestrator.remove_solver("generator-live")
    host.shutdown_all()
    assert host.active_plugin_ids == ()
    with pytest.raises(SolverProviderRegistrationError, match="Unknown solver provider"):
        application.solver_provider_registry.descriptor(GENERATOR_SOLVER_PROVIDER_ID)


def test_generator_provider_plugin_duplicate_registration_rolls_back_cleanly():
    application = FakeApplication()
    existing_unhook = register_generator_solver_provider(application)
    host = EngineeringPluginHost(application)
    plugin = GeneratorSolverProviderPlugin()

    with pytest.raises(SolverProviderRegistrationError, match="already registered"):
        host.activate(plugin, services={})

    assert host.active_plugin_ids == ()
    existing_unhook()
    host.activate(plugin, services={})
    host.shutdown_all()



def test_generator_motor_and_load_providers_share_one_application_barrier_independently():
    application = FakeApplication()
    application.multi_plugin_solver_orchestrator.bind_initial_exchange_frame(
        ElectricalExchangeFrame(
            epoch=0,
            time=0.0,
            bus_voltages_pu={"BUS-LOAD": 1.0 + 0.0j},
            voltage_base_kv_by_bus={"BUS-LOAD": 11.0},
            phase_ids_by_bus={"BUS-LOAD": ("A", "B", "C")},
        )
    )
    generator_unhook = register_generator_solver_provider(
        application,
        solver_factory=lambda backend: FakeGeneratorSolver(backend),
    )
    motor_unhook = register_motor_solver_provider(
        application,
        solver_factory=lambda backend: FakeMotorSolver(backend),
    )
    load_unhook = register_load_solver_provider(application)

    application.multi_plugin_solver_orchestrator.add_solver(
        instance_id="generator-unit-1",
        provider_id=GENERATOR_SOLVER_PROVIDER_ID,
        backend=SolverBackend.CPU,
    )
    application.multi_plugin_solver_orchestrator.add_solver(
        instance_id="motor-unit-1",
        provider_id=MOTOR_SOLVER_PROVIDER_ID,
        backend=SolverBackend.CPU,
    )
    application.multi_plugin_solver_orchestrator.add_solver(
        instance_id="load-unit-1",
        provider_id=LOAD_SOLVER_PROVIDER_ID,
        backend=SolverBackend.CPU,
        configuration={
            "load_id": "LOAD-1",
            "bus_id": "BUS-LOAD",
            "nameplate": LoadNameplate(
                family=LoadFamily.RESISTIVE,
                rated_active_power_kw=50.0,
                rated_voltage_kv=11.0,
                connection=LoadConnection.THREE_PHASE_STAR,
                rated_power_factor=1.0,
            ),
            "zip_model": ZIPLoadModel(
                active_z=0.0, active_i=0.0, active_p=1.0,
                reactive_z=0.0, reactive_i=0.0, reactive_p=1.0,
            ),
            "reactive_power_sign": "none",
        },
    )

    frame = application.multi_plugin_solver_orchestrator.advance_to(0.01)
    assert frame.time == 0.01
    assert {item.source_instance_id for item in frame.exchanges} == {
        "generator-unit-1",
        "motor-unit-1",
        "load-unit-1",
    }
    assert {
        item.channel for item in frame.exchanges
    } == {"generator-state", "motor-current", "load.zip_demand"}

    application.multi_plugin_solver_orchestrator.remove_solver("generator-unit-1")
    application.multi_plugin_solver_orchestrator.remove_solver("motor-unit-1")
    application.multi_plugin_solver_orchestrator.remove_solver("load-unit-1")
    generator_unhook()
    motor_unhook()
    load_unhook()
