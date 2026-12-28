from __future__ import annotations

import pytest

from core.application.solver_provider import (
    ElectricalExchange,
    ElectricalExchangeFrame,
    MultiPluginSolverOrchestrator,
    SolverAdvanceResult,
    SolverBackend,
    SolverProviderRegistry,
    SolverProviderRegistrationError,
)
from plugins.motor_dynamics.solver_provider import (
    MOTOR_SOLVER_BACKENDS,
    MOTOR_SOLVER_PROVIDER_ID,
    InductionMotorSolverPlugin,
    register_motor_solver_provider,
)
from plugins.motor_dynamics.transient_solver import MotorParameters


class FakeMotorSolver:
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
            (ElectricalExchange(self.instance_id, "motor-current", {"rms_a": 42.0}),),
        )

    def checkpoint(self):
        return self.time, self.steps

    def restore(self, checkpoint):
        self.time, self.steps = checkpoint


class FakeApplication:
    def __init__(self) -> None:
        self.solver_provider_registry = SolverProviderRegistry()
        self.multi_plugin_solver_orchestrator = MultiPluginSolverOrchestrator(
            self.solver_provider_registry
        )
        self.multi_plugin_solver_orchestrator.bind_project_scope_provider(
            lambda: ("test-project", 1)
        )


def test_motor_provider_registers_independent_cpu_solver_instances():
    application = FakeApplication()
    created = []

    def factory(backend):
        solver = FakeMotorSolver(backend)
        created.append(solver)
        return solver

    unregister = register_motor_solver_provider(application, solver_factory=factory)
    descriptor = application.solver_provider_registry.descriptor(MOTOR_SOLVER_PROVIDER_ID)

    assert descriptor.plugin_id == "gridforge.plugin.motor_dynamics"
    assert descriptor.supported_backends == (SolverBackend.CPU,)
    assert MOTOR_SOLVER_BACKENDS == frozenset({SolverBackend.CPU})

    for instance_id in ("motor-1", "motor-2"):
        application.multi_plugin_solver_orchestrator.add_solver(
            instance_id=instance_id,
            provider_id=MOTOR_SOLVER_PROVIDER_ID,
            backend=SolverBackend.CPU,
        )

    assert created[0] is not created[1]
    frame = application.multi_plugin_solver_orchestrator.advance_to(0.02)
    assert frame.time == 0.02
    assert {item.source_instance_id for item in frame.exchanges} == {"motor-1", "motor-2"}
    application.multi_plugin_solver_orchestrator.remove_solver("motor-1")
    application.multi_plugin_solver_orchestrator.remove_solver("motor-2")
    unregister()


def test_motor_provider_teardown_waits_for_active_motor_instances():
    application = FakeApplication()
    unregister = register_motor_solver_provider(
        application,
        solver_factory=lambda backend: FakeMotorSolver(backend),
    )
    application.multi_plugin_solver_orchestrator.add_solver(
        instance_id="motor-1",
        provider_id=MOTOR_SOLVER_PROVIDER_ID,
        backend=SolverBackend.CPU,
    )

    with pytest.raises(SolverProviderRegistrationError, match="active"):
        unregister()

    application.multi_plugin_solver_orchestrator.remove_solver("motor-1")
    unregister()

    with pytest.raises(SolverProviderRegistrationError, match="Unknown solver provider"):
        application.solver_provider_registry.descriptor(MOTOR_SOLVER_PROVIDER_ID)


def test_motor_provider_rejects_gpu_and_npu_until_batch_contract_exists():
    application = FakeApplication()
    register_motor_solver_provider(
        application,
        solver_factory=lambda backend: FakeMotorSolver(backend),
    )

    with pytest.raises(SolverProviderRegistrationError, match="does not support backend"):
        application.multi_plugin_solver_orchestrator.add_solver(
            instance_id="motor-gpu",
            provider_id=MOTOR_SOLVER_PROVIDER_ID,
            backend=SolverBackend.GPU,
        )

    with pytest.raises(SolverProviderRegistrationError, match="does not support backend"):
        application.multi_plugin_solver_orchestrator.add_solver(
            instance_id="motor-npu",
            provider_id=MOTOR_SOLVER_PROVIDER_ID,
            backend=SolverBackend.NPU,
        )


def test_motor_provider_rejects_duplicate_registration():
    application = FakeApplication()
    factory = lambda backend: FakeMotorSolver(backend)
    register_motor_solver_provider(application, solver_factory=factory)

    with pytest.raises(SolverProviderRegistrationError, match="already registered"):
        register_motor_solver_provider(application, solver_factory=factory)


def _induction_motor_parameters():
    return MotorParameters(
        stator_resistance_ohm=0.435,
        rotor_resistance_ohm=0.816,
        stator_leakage_inductance_h=0.002,
        rotor_leakage_inductance_h=0.002,
        magnetizing_inductance_h=0.0693,
        pole_pairs=2,
        inertia_kg_m2=0.089,
        thermal_capacity_j_k=12000.0,
        thermal_conductance_w_k=35.0,
    )


def test_default_motor_provider_runs_incremental_induction_solver_with_checkpoint_restore():
    application = FakeApplication()
    unregister = register_motor_solver_provider(application)
    application.multi_plugin_solver_orchestrator.add_solver(
        instance_id="induction-1",
        provider_id=MOTOR_SOLVER_PROVIDER_ID,
        backend=SolverBackend.CPU,
        configuration={
            "motor_id": "MTR-1",
            "parameters": _induction_motor_parameters(),
            "stator_voltage_d_v": 0.0,
            "stator_voltage_q_v": 230.0,
            "electrical_frequency_hz": 50.0,
            "load_torque_nm": 0.5,
            "maximum_step_s": 0.001,
        },
    )

    first = application.multi_plugin_solver_orchestrator.advance_to(0.005)
    assert first.time == 0.005
    assert len(first.exchanges) == 1
    state = first.exchanges[0].payload["state"]
    assert state["winding_temperature_c"] >= 25.0
    assert first.exchanges[0].channel == "motor.induction_dq.state"

    checkpoint = application.multi_plugin_solver_orchestrator.checkpoint()
    second = application.multi_plugin_solver_orchestrator.advance_to(0.01)
    assert second.time == 0.01
    application.multi_plugin_solver_orchestrator.restore(checkpoint)
    assert application.multi_plugin_solver_orchestrator.exchange_frame.time == 0.005

    application.multi_plugin_solver_orchestrator.remove_solver("induction-1")
    unregister()


def test_motor_solver_resolves_inputs_from_committed_electrical_exchange_channels():
    application = FakeApplication()
    unregister = register_motor_solver_provider(application)
    frame = ElectricalExchangeFrame(
        epoch=0,
        time=0.0,
        channels={
            "motor_inputs": {
                "MTR-2": {
                    "stator_voltage_d_v": 0.0,
                    "stator_voltage_q_v": 180.0,
                    "electrical_frequency_hz": 50.0,
                    "load_torque_nm": 0.2,
                }
            }
        },
    )
    application.multi_plugin_solver_orchestrator.bind_initial_exchange_frame(frame)

    def resolve_motor_inputs(exchange_frame, target_time):
        assert target_time == 0.002
        return exchange_frame.channels["motor_inputs"]["MTR-2"]

    application.multi_plugin_solver_orchestrator.add_solver(
        instance_id="induction-2",
        provider_id=MOTOR_SOLVER_PROVIDER_ID,
        backend=SolverBackend.CPU,
        configuration={
            "motor_id": "MTR-2",
            "parameters": _induction_motor_parameters(),
            "input_resolver": resolve_motor_inputs,
            "maximum_step_s": 0.001,
        },
    )
    result = application.multi_plugin_solver_orchestrator.advance_to(0.002)

    assert result.time == 0.002
    payload = result.exchanges[0].payload
    assert payload["electrical_frequency_hz"] == 50.0
    assert payload["load_torque_nm"] == 0.2

    application.multi_plugin_solver_orchestrator.remove_solver("induction-2")
    unregister()
