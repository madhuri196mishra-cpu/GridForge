"""Versioned, backend-neutral solver-provider contract for dynamic plugins.

The registry belongs to the plugin/Application integration boundary. It does
not import accelerator runtimes, instantiate solvers during discovery, or
move plugin physics into Core. A plugin may register several solver
implementations and each implementation may expose several backend variants.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Literal, Protocol, runtime_checkable

SOLVER_PROVIDER_CONTRACT_VERSION = "1.0"

BackendKind = Literal["cpu", "gpu", "npu"]
CouplingMode = Literal["monolithic", "partitioned", "co_simulation"]


@dataclass(frozen=True)
class SolverDescriptor:
    """Immutable identity and declared capabilities of one solver variant."""

    plugin_id: str
    solver_id: str
    version: str
    backend: BackendKind
    workloads: frozenset[str]
    contract_version: str = SOLVER_PROVIDER_CONTRACT_VERSION
    numerical_contract_id: str | None = None
    numerical_equivalence_tolerance: float | None = None
    available: bool = True
    precisions: frozenset[str] = frozenset({"float64"})
    coupling_modes: frozenset[CouplingMode] = frozenset({"partitioned"})
    deterministic: bool = True
    supports_checkpoint: bool = False
    supports_rollback: bool = False

    def __post_init__(self) -> None:
        for field_name in ("plugin_id", "solver_id", "version"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip() or value != value.strip():
                raise ValueError(f"{field_name} must be a canonical non-empty string")
        if not isinstance(self.contract_version, str) or not self.contract_version.strip() or self.contract_version != self.contract_version.strip():
            raise ValueError("contract_version must be a canonical non-empty version string")
        if (self.numerical_contract_id is None) != (self.numerical_equivalence_tolerance is None):
            raise ValueError("numerical contract ID and equivalence tolerance must be declared together")
        if self.numerical_contract_id is not None:
            if not isinstance(self.numerical_contract_id, str) or not self.numerical_contract_id.strip():
                raise ValueError("numerical_contract_id must be a non-empty string")
            if isinstance(self.numerical_equivalence_tolerance, bool):
                raise TypeError("numerical_equivalence_tolerance must be numeric")
            tolerance = float(self.numerical_equivalence_tolerance)
            if tolerance <= 0.0 or not math.isfinite(tolerance):
                raise ValueError("numerical_equivalence_tolerance must be positive and finite")
            object.__setattr__(self, "numerical_equivalence_tolerance", tolerance)
        if self.backend not in ("cpu", "gpu", "npu"):
            raise ValueError("backend must be cpu, gpu, or npu")
        for field_name in ("workloads", "precisions", "coupling_modes"):
            values = getattr(self, field_name)
            if not isinstance(values, frozenset) or not values:
                raise TypeError(f"{field_name} must be a non-empty frozenset")
            if any(not isinstance(value, str) or not value.strip() for value in values):
                raise ValueError(f"{field_name} must contain non-empty strings")
        if not self.workloads.issubset({"ode", "dae", "algebraic", "discrete", "inference", "co_simulation"}):
            raise ValueError("workloads contains an unsupported workload category")
        if not self.coupling_modes.issubset({"monolithic", "partitioned", "co_simulation"}):
            raise ValueError("coupling_modes contains an unsupported coupling mode")
        if not isinstance(self.available, bool):
            raise TypeError("available must be bool")
        if not isinstance(self.deterministic, bool):
            raise TypeError("deterministic must be bool")
        if not isinstance(self.supports_checkpoint, bool) or not isinstance(self.supports_rollback, bool):
            raise TypeError("checkpoint and rollback capabilities must be bool")
        if self.supports_rollback and not self.supports_checkpoint:
            raise ValueError("rollback support requires checkpoint support")


@runtime_checkable
class PluginSolver(Protocol):
    """Lifecycle expected of an instantiated plugin-owned solver.

    evaluate() must be observational/read-only because integrators and
    partitioned couplers may call it repeatedly at the same simulation time.
    advance() may mutate private plugin state.
    """

    def initialize(self, configuration: Any) -> Any: ...
    def evaluate(self, inputs: Any, time_s: float) -> Any: ...
    def advance(self, inputs: Any, time_s: float, step_s: float) -> Any: ...


@runtime_checkable
class CheckpointablePluginSolver(PluginSolver, Protocol):
    """Transactional extension required for multi-plugin accepted steps."""

    def checkpoint(self) -> Any: ...
    def restore(self, checkpoint: Any) -> None: ...


@runtime_checkable
class SolverProvider(Protocol):
    """Factory for one plugin solver/backend variant."""

    @property
    def descriptor(self) -> SolverDescriptor: ...

    def create_solver(self, configuration: Any) -> PluginSolver: ...


@dataclass(frozen=True)
class SolverRequest:
    """Requirements used by Application orchestration to resolve a variant."""

    plugin_id: str
    workload: str
    precision: str = "float64"
    coupling_mode: CouplingMode = "partitioned"
    requested_backend: str = "auto"
    backend_preference: tuple[BackendKind, ...] = ("gpu", "npu", "cpu")
    contract_version: str = SOLVER_PROVIDER_CONTRACT_VERSION
    numerical_contract_id: str | None = None
    maximum_equivalence_tolerance: float | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.plugin_id, str) or not self.plugin_id.strip():
            raise ValueError("plugin_id must be a non-empty string")
        if not isinstance(self.workload, str) or not self.workload.strip():
            raise ValueError("workload must be a non-empty string")
        if not isinstance(self.precision, str) or not self.precision.strip():
            raise ValueError("precision must be a non-empty string")
        if not isinstance(self.contract_version, str) or not self.contract_version.strip():
            raise ValueError("contract_version must be a non-empty version string")
        if (self.numerical_contract_id is None) != (self.maximum_equivalence_tolerance is None):
            raise ValueError("numerical contract ID and maximum equivalence tolerance must be declared together")
        if self.numerical_contract_id is not None:
            if not isinstance(self.numerical_contract_id, str) or not self.numerical_contract_id.strip():
                raise ValueError("numerical_contract_id must be a non-empty string")
            if isinstance(self.maximum_equivalence_tolerance, bool):
                raise TypeError("maximum_equivalence_tolerance must be numeric")
            tolerance = float(self.maximum_equivalence_tolerance)
            if tolerance <= 0.0 or not math.isfinite(tolerance):
                raise ValueError("maximum_equivalence_tolerance must be positive and finite")
            object.__setattr__(self, "maximum_equivalence_tolerance", tolerance)
        if self.requested_backend != "auto" and self.requested_backend not in ("cpu", "gpu", "npu"):
            raise ValueError("requested_backend must be auto, cpu, gpu, or npu")
        if self.coupling_mode not in ("monolithic", "partitioned", "co_simulation"):
            raise ValueError("unsupported coupling_mode")
        if not isinstance(self.backend_preference, tuple) or not self.backend_preference:
            raise TypeError("backend_preference must be a non-empty tuple")
        if any(item not in ("cpu", "gpu", "npu") for item in self.backend_preference):
            raise ValueError("backend_preference contains an unsupported backend")
        if len(set(self.backend_preference)) != len(self.backend_preference):
            raise ValueError("backend_preference cannot contain duplicates")


@dataclass(frozen=True)
class SolverResolution:
    provider: SolverProvider
    descriptor: SolverDescriptor
    requested_backend: str
    fallback_used: bool
    reason: str


class SolverProviderRegistry:
    """Application-owned registry of plugin solver implementations.

    Registration is explicit: device probing and runtime initialization belong
    to provider adapters. Registry resolution filters declarations only and
    never claims that a device is usable until provider creation succeeds.
    """

    def __init__(self) -> None:
        self._providers: dict[tuple[str, str, str, BackendKind], SolverProvider] = {}

    def register(self, provider: SolverProvider) -> None:
        descriptor = getattr(provider, "descriptor", None)
        if not isinstance(descriptor, SolverDescriptor):
            raise TypeError("provider must expose a SolverDescriptor")
        if not callable(getattr(provider, "create_solver", None)):
            raise TypeError("provider must implement create_solver(configuration)")
        key = (descriptor.plugin_id, descriptor.solver_id, descriptor.version, descriptor.backend)
        if key in self._providers:
            raise ValueError(f"solver provider already registered: {key!r}")
        self._providers[key] = provider

    def unregister(
        self,
        plugin_id: str,
        solver_id: str,
        version: str,
        backend: BackendKind,
        *,
        expected_provider: SolverProvider | None = None,
    ) -> bool:
        key = (plugin_id, solver_id, version, backend)
        current = self._providers.get(key)
        if current is None or (expected_provider is not None and current is not expected_provider):
            return False
        del self._providers[key]
        return True

    def resolve(self, request: SolverRequest) -> SolverResolution:
        candidates = [
            provider for provider in self._providers.values()
            if provider.descriptor.plugin_id == request.plugin_id
            and provider.descriptor.contract_version == request.contract_version
            and provider.descriptor.available
            and request.workload in provider.descriptor.workloads
            and request.precision in provider.descriptor.precisions
            and request.coupling_mode in provider.descriptor.coupling_modes
        ]
        if request.requested_backend != "auto":
            candidates.sort(key=lambda item: (
                item.descriptor.backend != request.requested_backend,
                item.descriptor.solver_id,
                item.descriptor.version,
            ))
            selected = next(
                (item for item in candidates if item.descriptor.backend == request.requested_backend),
                None,
            )
            if selected is not None:
                return SolverResolution(selected, selected.descriptor, request.requested_backend, False,
                                         "explicit_backend_supported")
            candidates = [
                item for item in candidates
                if item.descriptor.backend == "cpu"
                and request.numerical_contract_id is not None
                and item.descriptor.numerical_contract_id == request.numerical_contract_id
                and item.descriptor.numerical_equivalence_tolerance is not None
                and request.maximum_equivalence_tolerance is not None
                and item.descriptor.numerical_equivalence_tolerance <= request.maximum_equivalence_tolerance
            ]
            if not candidates:
                raise LookupError("requested backend is unsupported and no CPU solver declares the requested numerical equivalence within tolerance")
            selected = sorted(candidates, key=lambda item: (item.descriptor.solver_id, item.descriptor.version))[0]
            return SolverResolution(selected, selected.descriptor, request.requested_backend, True,
                                    "requested_backend_unavailable_cpu_fallback")

        rank = {backend: index for index, backend in enumerate(request.backend_preference)}
        candidates.sort(key=lambda item: (
            rank.get(item.descriptor.backend, len(rank)),
            item.descriptor.solver_id,
            item.descriptor.version,
        ))
        if not candidates:
            raise LookupError("no registered plugin solver satisfies the requested capabilities")
        selected = candidates[0]
        return SolverResolution(selected, selected.descriptor, "auto", False,
                                "capability_based_selection")

    def descriptors(self, plugin_id: str | None = None) -> tuple[SolverDescriptor, ...]:
        """Return stable metadata without exposing mutable registry storage."""
        values = [
            provider.descriptor for provider in self._providers.values()
            if plugin_id is None or provider.descriptor.plugin_id == plugin_id
        ]
        return tuple(sorted(values, key=lambda item: (
            item.plugin_id, item.solver_id, item.version, item.backend
        )))


__all__ = [
    "SOLVER_PROVIDER_CONTRACT_VERSION", "BackendKind", "CouplingMode",
    "SolverDescriptor", "PluginSolver", "CheckpointablePluginSolver",
    "SolverProvider", "SolverRequest", "SolverResolution", "SolverProviderRegistry",
]
