from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pytest

from core.application.network_exchange import (
    TERMINAL_CURRENT_INJECTION_CHANNEL,
    TerminalCurrentInjection,
    TerminalCurrentInjectionBatch,
)
from core.application.solver_provider import ElectricalExchangeFrame, SolverBackend
from core.model.endpoint_reference import EndpointReference, EquipmentType
from core.network.topology_endpoint_reference import TopologyEndpointReference
from plugins.generator_dynamics.incremental_solver import (
    GeneratorIncrementalSolverError,
    GeneratorIncrementalSolverPlugin,
)


@dataclass
class StepResult:
    state: np.ndarray
    simulation_time_s: float
    terminal_current_injections: TerminalCurrentInjectionBatch | None = None


class FakeGeneratorStepper:
    def __init__(self) -> None:
        self.bound_frame = None
        self.fail = False
        self.terminal_current_batch = None

    def step(self, state, simulation_time_s, dt):
        if self.fail:
            raise RuntimeError("synthetic stage failure")
        return StepResult(
            np.asarray(state) + dt,
            simulation_time_s + dt,
            self.terminal_current_batch,
        )


class Harness:
    def __init__(self, topology_revision=7):
        self.adapter = FakeGeneratorStepper()
        self.exchange_token = None
        self.topology_revision = topology_revision
        self.solver = GeneratorIncrementalSolverPlugin(SolverBackend.CPU)
        self.solver.initialize(
            instance_id="gen-1",
            initial_time=0.0,
            configuration={
                "adapter_factory": lambda _config: self.adapter,
                "initial_state": [0.0, 1.0],
                "maximum_step_s": 0.1,
                "topology_revision": topology_revision,
                "exchange_frame_binder": self.bind,
                "exchange_state_checkpoint": lambda adapter: adapter.bound_frame,
                "exchange_state_restore": self.restore_exchange,
            },
        )

    def bind(self, adapter, frame):
        adapter.bound_frame = frame

    def restore_exchange(self, adapter, token):
        adapter.bound_frame = token


def frame(time=0.0, topology_revision=7):
    return ElectricalExchangeFrame(
        epoch=0,
        time=time,
        topology_revision=topology_revision,
        channels={"bus-voltage": {"bus_id": "B1", "voltage_pu": 1.0}},
    )


def test_generator_incrementally_advances_and_emits_state_only_exchange():
    harness = Harness()
    result = harness.solver.advance_to(target_time=0.25, exchanges=frame())
    assert result.time == pytest.approx(0.25)
    assert result.exchanges[0].channel == "generator.augmented_dae.state"
    assert result.exchanges[0].payload["state"] == pytest.approx((0.25, 1.25))
    assert result.exchanges[0].payload["electrical_terminal_injection_published"] is False
    assert harness.adapter.bound_frame is not None


def test_generator_checkpoint_restores_accepted_state_clock_and_exchange_context():
    harness = Harness()
    harness.solver.advance_to(target_time=0.1, exchanges=frame())
    checkpoint = harness.solver.checkpoint()
    harness.solver.advance_to(target_time=0.2, exchanges=frame(0.1))
    harness.solver.restore(checkpoint)
    restored = harness.solver.checkpoint()
    assert restored["time"] == pytest.approx(0.1)
    assert restored["state"] == pytest.approx((0.1, 1.1))
    assert harness.adapter.bound_frame.time == pytest.approx(0.0)


def test_generator_failed_step_rolls_back_state_clock_and_exchange_context():
    harness = Harness()
    prior = harness.solver.checkpoint()
    harness.adapter.fail = True
    with pytest.raises(RuntimeError, match="synthetic stage failure"):
        harness.solver.advance_to(target_time=0.1, exchanges=frame())
    after = harness.solver.checkpoint()
    assert after["time"] == prior["time"]
    assert after["state"] == prior["state"]
    assert harness.adapter.bound_frame is None


def test_generator_rejects_stale_topology_and_wrong_frame_clock():
    harness = Harness()
    with pytest.raises(GeneratorIncrementalSolverError, match="topology revision"):
        harness.solver.advance_to(target_time=0.1, exchanges=frame(topology_revision=8))
    with pytest.raises(GeneratorIncrementalSolverError, match="frame time"):
        harness.solver.advance_to(target_time=0.1, exchanges=frame(time=0.01))


def test_generator_solver_instances_have_independent_state_and_clocks():
    left = Harness()
    right = Harness()
    left.solver.advance_to(target_time=0.2, exchanges=frame())
    assert left.solver.checkpoint()["time"] == pytest.approx(0.2)
    assert right.solver.checkpoint()["time"] == pytest.approx(0.0)


def test_default_generator_provider_runs_through_application_orchestrator():
    from core.application.solver_provider import (
        MultiPluginSolverOrchestrator,
        SolverBackend,
        SolverProviderRegistry,
    )
    from plugins.generator_dynamics.solver_provider import (
        GENERATOR_SOLVER_PROVIDER_ID,
        register_generator_solver_provider,
    )

    registry = SolverProviderRegistry()
    orchestrator = MultiPluginSolverOrchestrator(registry)
    orchestrator.bind_project_scope_provider(lambda: ("test-project", 1))

    class Application:
        solver_provider_registry = registry
        multi_plugin_solver_orchestrator = orchestrator

    harness = Harness()
    unregister = register_generator_solver_provider(Application())
    orchestrator.bind_initial_exchange_frame(frame(topology_revision=7))
    orchestrator.add_solver(
        instance_id="generator-orchestrated",
        provider_id=GENERATOR_SOLVER_PROVIDER_ID,
        backend=SolverBackend.CPU,
        configuration={
            "adapter_factory": lambda _config: harness.adapter,
            "initial_state": [0.0, 1.0],
            "maximum_step_s": 0.1,
            "topology_revision": 7,
            "exchange_frame_binder": harness.bind,
            "exchange_state_checkpoint": lambda adapter: adapter.bound_frame,
            "exchange_state_restore": harness.restore_exchange,
        },
    )
    committed = orchestrator.advance_to(0.2)
    assert committed.time == pytest.approx(0.2)
    assert committed.exchanges[0].channel == "generator.augmented_dae.state"
    orchestrator.remove_solver("generator-orchestrated")
    unregister()


def test_generator_incremental_solver_accepts_validated_exchange_context():
    from plugins.generator_dynamics.exchange_context import GeneratorElectricalExchangeContext

    adapter = FakeGeneratorStepper()
    context = GeneratorElectricalExchangeContext(
        machine_bus_ids={"G1": "B1"},
        voltage_base_kv_by_bus={"B1": 13.8},
        current_base_a_by_bus={"B1": 100.0},
        phase_ids_by_bus={"B1": ("A", "B", "C")},
        power_base_mva=10.0,
        frequency_hz=50.0,
        topology_revision=7,
    )
    solver = GeneratorIncrementalSolverPlugin(SolverBackend.CPU)
    solver.initialize(
        instance_id="generator-context",
        initial_time=0.0,
        configuration={
            "adapter_factory": lambda _config: adapter,
            "initial_state": [0.0, 1.0],
            "maximum_step_s": 0.1,
            "topology_revision": 7,
            "exchange_context": context,
        },
    )
    committed_frame = ElectricalExchangeFrame(
        epoch=0,
        time=0.0,
        bus_voltages_pu={"B1": 1.0 + 0.0j},
        current_injections_pu={"B1": 0.1 + 0.0j},
        voltage_base_kv_by_bus={"B1": 13.8},
        current_base_a_by_bus={"B1": 100.0},
        phase_ids_by_bus={"B1": ("A", "B", "C")},
        power_base_mva=10.0,
        frequency_hz=50.0,
        topology_revision=7,
    )
    solver.advance_to(target_time=0.1, exchanges=committed_frame)
    assert context.frame is committed_frame


def test_generator_solver_rolls_back_exchange_context_after_failed_step():
    from plugins.generator_dynamics.exchange_context import GeneratorElectricalExchangeContext

    adapter = FakeGeneratorStepper()
    context = GeneratorElectricalExchangeContext(
        machine_bus_ids={"G1": "B1"},
        voltage_base_kv_by_bus={"B1": 13.8},
        current_base_a_by_bus={"B1": 100.0},
        phase_ids_by_bus={"B1": ("A", "B", "C")},
        power_base_mva=10.0,
        frequency_hz=50.0,
        topology_revision=7,
    )
    solver = GeneratorIncrementalSolverPlugin(SolverBackend.CPU)
    solver.initialize(
        instance_id="generator-context-rollback",
        initial_time=0.0,
        configuration={
            "adapter_factory": lambda _config: adapter,
            "initial_state": [0.0, 1.0],
            "maximum_step_s": 0.1,
            "topology_revision": 7,
            "exchange_context": context,
        },
    )

    def committed_frame(time, epoch):
        return ElectricalExchangeFrame(
            epoch=epoch,
            time=time,
            bus_voltages_pu={"B1": 1.0 + 0.0j},
            current_injections_pu={"B1": 0.1 + 0.0j},
            voltage_base_kv_by_bus={"B1": 13.8},
            current_base_a_by_bus={"B1": 100.0},
            phase_ids_by_bus={"B1": ("A", "B", "C")},
            power_base_mva=10.0,
            frequency_hz=50.0,
            topology_revision=7,
        )

    first_frame = committed_frame(0.0, 0)
    solver.advance_to(target_time=0.1, exchanges=first_frame)
    before = solver.checkpoint()
    adapter.fail = True
    with pytest.raises(RuntimeError, match="synthetic stage failure"):
        solver.advance_to(target_time=0.2, exchanges=committed_frame(0.1, 1))
    after = solver.checkpoint()
    assert after["time"] == pytest.approx(before["time"])
    assert after["state"] == pytest.approx(before["state"])
    assert context.frame is first_frame



def test_generator_adapter_publishes_only_typed_plugin_computed_terminal_currents():
    harness = Harness()
    terminal = TopologyEndpointReference.from_terminal(
        EndpointReference.terminal(
            equipment_type=EquipmentType.GENERATOR,
            equipment_id="G1",
            terminal_role="terminal",
        )
    )
    batch = TerminalCurrentInjectionBatch((
        TerminalCurrentInjection(
            terminal_reference=terminal,
            conductor_role="A",
            phase_identity="phase-A",
            current_a=120.0 - 15.0j,
        ),
    ))
    harness.adapter.terminal_current_batch = batch

    result = harness.solver.advance_to(target_time=0.1, exchanges=frame())

    assert result.exchanges[0].channel == "generator.augmented_dae.state"
    assert result.exchanges[0].payload["electrical_terminal_injection_published"] is True
    assert result.exchanges[1].channel == TERMINAL_CURRENT_INJECTION_CHANNEL
    assert result.exchanges[1].payload is batch


def test_generator_rejects_untyped_terminal_current_adapter_output_and_rolls_back():
    harness = Harness()
    harness.adapter.terminal_current_batch = {"current_a": 120.0}

    with pytest.raises(TypeError, match="TerminalCurrentInjectionBatch"):
        harness.solver.advance_to(target_time=0.1, exchanges=frame())

    assert harness.solver.checkpoint()["time"] == pytest.approx(0.0)
    assert harness.solver.checkpoint()["state"] == pytest.approx((0.0, 1.0))
