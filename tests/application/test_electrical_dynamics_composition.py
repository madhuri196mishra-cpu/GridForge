from dataclasses import dataclass

import pytest

from core.application.electrical_dynamics_composition import (
    DynamicsCompositionError,
    ElectricalDynamicsComposition,
    ElectricalExchange,
    StaleTopologyError,
)
from plugins.dynamics.solver_provider import SolverDescriptor, SolverProviderRegistry, SolverRequest


class _Solver:
    def __init__(self, plugin_id, fail=False):
        self.plugin_id = plugin_id
        self.fail = fail
        self.state = 0
        self.initialized = False
        self.closed = False
        self.last_exchange = None

    def initialize(self, configuration):
        self.initialized = True

    def evaluate(self, exchange, time_s):
        assert exchange.time_s == time_s
        return {"observed_time": time_s, "state": self.state, "current_injections_pu": {"bus-1": 0.1 + 0j}}

    def checkpoint(self):
        return self.state

    def restore(self, checkpoint):
        self.state = checkpoint

    def advance(self, exchange, time_s, step_s):
        assert exchange.time_s == time_s
        assert set(exchange.plugin_outputs) == {"generator.plugin", "motor.plugin"}
        self.last_exchange = exchange
        self.state += 1
        if self.fail:
            raise RuntimeError("injected plugin failure")
        return {"state": self.state, "end_time": time_s + step_s}

    def close(self):
        self.closed = True


@dataclass
class _Provider:
    descriptor: SolverDescriptor
    solver: _Solver

    def create_solver(self, configuration):
        if configuration == "factory-failure":
            raise RuntimeError("factory failure")
        return self.solver


def _provider(plugin_id, backend="cpu", *, fail=False):
    solver = _Solver(plugin_id, fail=fail)
    return _Provider(
        SolverDescriptor(
            plugin_id=plugin_id,
            solver_id=f"{plugin_id}.reference",
            version="1.0.0",
            backend=backend,
            workloads=frozenset({"ode"}),
            coupling_modes=frozenset({"partitioned", "co_simulation"}),
            supports_checkpoint=True,
            supports_rollback=True,
        ),
        solver,
    )


def _request(plugin_id, backend="auto"):
    return SolverRequest(
        plugin_id=plugin_id,
        workload="ode",
        coupling_mode="partitioned",
        requested_backend=backend,
    )


def _exchange(time_s=0.0):
    return ElectricalExchange(
        time_s=time_s,
        bus_voltages_pu={"bus-1": 1 + 0j},
        current_injections_pu={"bus-1": 0.1 + 0j},
        channels={"measurement.current": 0.1},
        plugin_outputs={},
    )


def test_contract_version_is_explicit_and_registry_filters_it():
    registry = SolverProviderRegistry()
    provider = _provider("motor.plugin")
    registry.register(provider)
    assert provider.descriptor.contract_version == "1.0"
    with pytest.raises(LookupError):
        registry.resolve(SolverRequest(
            plugin_id="motor.plugin",
            workload="ode",
            contract_version="2.0",
        ))


def test_multiple_plugin_solvers_share_clock_and_exchange_without_shared_integrator():
    registry = SolverProviderRegistry()
    generator = _provider("generator.plugin", "cpu")
    motor = _provider("motor.plugin", "gpu")
    registry.register(generator)
    registry.register(motor)
    composition = ElectricalDynamicsComposition(registry)

    resolutions = composition.configure(
        {
            "generator.plugin": (_request("generator.plugin"), {"machine": "G1"}),
            "motor.plugin": (_request("motor.plugin"), {"machine": "M1"}),
        },
        start_time_s=0.0,
        topology_revision=12,
    )

    assert set(resolutions) == {"generator.plugin", "motor.plugin"}
    assert generator.solver.initialized and motor.solver.initialized
    assert generator.solver is not motor.solver

    network_calls = []
    def solve_network(exchange):
        network_calls.append(dict(exchange.current_injections_pu))
        assert exchange.current_injections_pu["bus-1"] == pytest.approx(0.3 + 0j)
        return {"bus-1": 0.98 + 0j}

    result = composition.advance_step(
        _exchange(), step_s=0.01, topology_revision=12, network_solver=solve_network
    )
    assert result.start_time_s == 0.0
    assert result.end_time_s == pytest.approx(0.01)
    assert result.coupling_mode == "partitioned"
    assert composition.clock_s == pytest.approx(0.01)
    assert result.outputs["generator.plugin"].backend == "cpu"
    assert result.outputs["motor.plugin"].backend == "gpu"
    assert generator.solver.state == motor.solver.state == 1
    assert len(network_calls) == 1
    assert generator.solver.last_exchange.bus_voltages_pu["bus-1"] == pytest.approx(0.98 + 0j)
    assert motor.solver.last_exchange.current_injections_pu["bus-1"] == pytest.approx(0.3 + 0j)


def test_plugin_failure_rolls_back_every_solver_and_does_not_advance_clock():
    registry = SolverProviderRegistry()
    generator = _provider("generator.plugin")
    motor = _provider("motor.plugin", fail=True)
    registry.register(generator)
    registry.register(motor)
    composition = ElectricalDynamicsComposition(registry)
    composition.configure(
        {
            "generator.plugin": (_request("generator.plugin"), {}),
            "motor.plugin": (_request("motor.plugin"), {}),
        },
        start_time_s=2.0,
        topology_revision=3,
    )

    with pytest.raises(RuntimeError, match="injected plugin failure"):
        composition.advance_step(_exchange(2.0), step_s=0.1, topology_revision=3)

    assert generator.solver.state == motor.solver.state == 0
    assert composition.clock_s == 2.0


def test_topology_revision_change_invalidates_existing_terminal_bindings():
    registry = SolverProviderRegistry()
    provider = _provider("motor.plugin")
    registry.register(provider)
    composition = ElectricalDynamicsComposition(registry)
    composition.configure(
        {"motor.plugin": (_request("motor.plugin"), {})},
        start_time_s=0.0,
        topology_revision=5,
    )

    with pytest.raises(StaleTopologyError, match="topology changed"):
        composition.advance_step(_exchange(), step_s=0.01, topology_revision=6)
    assert composition.clock_s == 0.0


def test_solver_factory_failure_does_not_publish_partial_composition():
    registry = SolverProviderRegistry()
    first = _provider("generator.plugin")
    second = _provider("motor.plugin")
    registry.register(first)
    registry.register(second)
    composition = ElectricalDynamicsComposition(registry)

    with pytest.raises(RuntimeError, match="factory failure"):
        composition.configure(
            {
                "generator.plugin": (_request("generator.plugin"), {}),
                "motor.plugin": (_request("motor.plugin"), "factory-failure"),
            },
            start_time_s=0.0,
            topology_revision=1,
        )

    assert composition.plugin_ids == ()
    assert not first.solver.initialized
    assert first.solver.closed


def test_step_requires_checkpoint_and_rollback_capabilities():
    registry = SolverProviderRegistry()
    solver = _Solver("motor.plugin")
    provider = _Provider(
        SolverDescriptor(
            plugin_id="motor.plugin",
            solver_id="motor.no-rollback",
            version="1.0",
            backend="cpu",
            workloads=frozenset({"ode"}),
        ),
        solver,
    )
    registry.register(provider)
    composition = ElectricalDynamicsComposition(registry)

    with pytest.raises(DynamicsCompositionError, match="checkpoint and rollback"):
        composition.configure(
            {"motor.plugin": (_request("motor.plugin"), {})},
            start_time_s=0.0,
            topology_revision=1,
        )
    assert composition.clock_s is None
    assert composition.plugin_ids == ()



def test_composition_rejects_a_provider_reusing_one_solver_instance():
    shared = _Solver("shared")
    registry = SolverProviderRegistry()
    generator = _Provider(
        SolverDescriptor(
            plugin_id="generator.plugin",
            solver_id="generator.shared",
            version="1.0",
            backend="cpu",
            workloads=frozenset({"ode"}),
            supports_checkpoint=True,
            supports_rollback=True,
        ),
        shared,
    )
    motor = _Provider(
        SolverDescriptor(
            plugin_id="motor.plugin",
            solver_id="motor.shared",
            version="1.0",
            backend="cpu",
            workloads=frozenset({"ode"}),
            supports_checkpoint=True,
            supports_rollback=True,
        ),
        shared,
    )
    registry.register(generator)
    registry.register(motor)
    composition = ElectricalDynamicsComposition(registry)

    with pytest.raises(DynamicsCompositionError, match="independent solver instance"):
        composition.configure(
            {
                "generator.plugin": (_request("generator.plugin"), {}),
                "motor.plugin": (_request("motor.plugin"), {}),
            },
            start_time_s=0.0,
            topology_revision=1,
        )
    assert composition.plugin_ids == ()



def test_monolithic_coupling_is_rejected_without_a_shared_residual_contract():
    registry = SolverProviderRegistry()
    solver = _Solver("motor.plugin")
    provider = _Provider(
        SolverDescriptor(
            plugin_id="motor.plugin",
            solver_id="motor.monolithic",
            version="1.0",
            backend="cpu",
            workloads=frozenset({"dae"}),
            coupling_modes=frozenset({"monolithic"}),
            supports_checkpoint=True,
            supports_rollback=True,
        ),
        solver,
    )
    registry.register(provider)
    composition = ElectricalDynamicsComposition(registry)

    with pytest.raises(DynamicsCompositionError, match="shared residual/Jacobian"):
        composition.configure(
            {
                "motor.plugin": (
                    SolverRequest(
                        plugin_id="motor.plugin",
                        workload="dae",
                        coupling_mode="monolithic",
                    ),
                    {},
                )
            },
            start_time_s=0.0,
            topology_revision=1,
        )



def test_close_releases_all_plugin_solvers_and_clears_clock():
    registry = SolverProviderRegistry()
    generator = _provider("generator.plugin")
    motor = _provider("motor.plugin")
    registry.register(generator)
    registry.register(motor)
    composition = ElectricalDynamicsComposition(registry)
    composition.configure(
        {
            "generator.plugin": (_request("generator.plugin"), {}),
            "motor.plugin": (_request("motor.plugin"), {}),
        },
        start_time_s=0.0,
        topology_revision=1,
    )

    composition.close()

    assert generator.solver.closed and motor.solver.closed
    assert composition.plugin_ids == ()
    assert composition.clock_s is None
    assert composition.topology_revision is None
    assert composition.coupling_mode is None
