from dataclasses import dataclass

import pytest

from plugins.dynamics.solver_provider import (
    SolverDescriptor,
    SolverProviderRegistry,
    SolverRequest,
)


@dataclass
class _Provider:
    descriptor: SolverDescriptor

    def create_solver(self, configuration):
        return object()


def _provider(backend: str, solver_id: str = "motor.rk") -> _Provider:
    return _Provider(SolverDescriptor(
        plugin_id="example.motor",
        solver_id=solver_id,
        version="1.0",
        backend=backend,
        workloads=frozenset({"ode"}),
        numerical_contract_id="example.motor.ode.v1",
        numerical_equivalence_tolerance=1e-8,
        precisions=frozenset({"float64"}),
        coupling_modes=frozenset({"partitioned"}),
    ))


def test_registry_supports_multiple_solvers_and_backends_per_plugin():
    registry = SolverProviderRegistry()
    cpu = _provider("cpu", "motor.reference")
    gpu = _provider("gpu", "motor.batch")
    npu = _provider("npu", "motor.npu")
    registry.register(cpu)
    registry.register(gpu)
    registry.register(npu)

    assert len(registry.descriptors("example.motor")) == 3
    selected = registry.resolve(SolverRequest(
        plugin_id="example.motor",
        workload="ode",
        requested_backend="gpu",
        numerical_contract_id="example.motor.ode.v1",
        maximum_equivalence_tolerance=1e-8,
    ))
    assert selected.provider is gpu
    assert selected.fallback_used is False
    npu_selected = registry.resolve(SolverRequest(
        plugin_id="example.motor",
        workload="ode",
        requested_backend="npu",
        numerical_contract_id="example.motor.ode.v1",
        maximum_equivalence_tolerance=1e-8,
    ))
    assert npu_selected.provider is npu


def test_registry_uses_cpu_when_requested_backend_has_no_compatible_solver():
    registry = SolverProviderRegistry()
    cpu = _provider("cpu")
    registry.register(cpu)

    selected = registry.resolve(SolverRequest(
        plugin_id="example.motor",
        workload="ode",
        requested_backend="gpu",
        numerical_contract_id="example.motor.ode.v1",
        maximum_equivalence_tolerance=1e-8,
    ))
    assert selected.provider is cpu
    assert selected.fallback_used is True
    assert selected.reason == "requested_backend_unavailable_cpu_fallback"


def test_registry_does_not_fallback_without_cpu_solver():
    registry = SolverProviderRegistry()
    registry.register(_provider("gpu"))

    with pytest.raises(LookupError, match="numerical equivalence"):
        registry.resolve(SolverRequest(
            plugin_id="example.motor",
            workload="ode",
            requested_backend="npu",
        ))


def test_registry_rejects_duplicate_variant_identity():
    registry = SolverProviderRegistry()
    registry.register(_provider("cpu"))
    with pytest.raises(ValueError, match="already registered"):
        registry.register(_provider("cpu"))


def test_registry_filters_by_workload_precision_and_coupling_mode():
    registry = SolverProviderRegistry()
    registry.register(_provider("cpu"))

    with pytest.raises(LookupError, match="satisfies"):
        registry.resolve(SolverRequest(
            plugin_id="example.motor",
            workload="dae",
            precision="float32",
            coupling_mode="co_simulation",
        ))



def test_unavailable_accelerator_is_not_selected():
    registry = SolverProviderRegistry()
    cpu = _provider("cpu")
    gpu = _Provider(SolverDescriptor(
        plugin_id="example.motor",
        solver_id="motor.batch",
        version="1.0",
        backend="gpu",
        available=False,
        workloads=frozenset({"ode"}),
    ))
    registry.register(cpu)
    registry.register(gpu)

    selected = registry.resolve(SolverRequest(
        plugin_id="example.motor",
        workload="ode",
        requested_backend="gpu",
        numerical_contract_id="example.motor.ode.v1",
        maximum_equivalence_tolerance=1e-8,
    ))
    assert selected.provider is cpu
    assert selected.fallback_used is True



def test_cpu_fallback_requires_explicit_numerical_equivalence_contract():
    registry = SolverProviderRegistry()
    cpu = _Provider(SolverDescriptor(
        plugin_id="example.motor",
        solver_id="motor.reference",
        version="1.0",
        backend="cpu",
        workloads=frozenset({"ode"}),
    ))
    registry.register(cpu)

    with pytest.raises(LookupError, match="numerical equivalence"):
        registry.resolve(SolverRequest(
            plugin_id="example.motor",
            workload="ode",
            requested_backend="gpu",
        ))
