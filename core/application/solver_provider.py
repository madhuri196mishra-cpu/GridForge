"""Versioned, backend-neutral contracts for Application-owned solver orchestration.

Plugins own their physics, numerical methods and accelerator implementations.
Application owns provider discovery, solver instances, synchronization barriers,
electrical exchange publication, and transactional checkpoint/rollback.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isfinite
from threading import RLock
from types import MappingProxyType
from typing import Any, Callable, Mapping, Protocol, runtime_checkable


SOLVER_PROVIDER_CONTRACT_VERSION = "1.0"


class SolverProviderError(RuntimeError):
    """Base error for solver-provider registration and orchestration."""


class SolverProviderRegistrationError(SolverProviderError):
    """Raised when a provider cannot be registered or instantiated."""


class SolverSynchronizationError(SolverProviderError):
    """Raised when plugin solvers fail to reach a common simulation barrier."""


class SolverRollbackError(SolverProviderError):
    """Raised when a failed solver step cannot be fully rolled back."""


class SolverBackend(str, Enum):
    CPU = "cpu"
    GPU = "gpu"
    NPU = "npu"


def _valid_version(value: str, label: str) -> tuple[int, int, int]:
    if not isinstance(value, str):
        raise TypeError(f"{label} must be a semantic-version string.")
    parts = value.split(".")
    if len(parts) != 3 or any(not part.isdigit() for part in parts):
        raise ValueError(f"{label} must use MAJOR.MINOR.PATCH semantic versioning.")
    return tuple(int(part) for part in parts)  # type: ignore[return-value]


@dataclass(frozen=True, slots=True)
class SolverProviderDescriptor:
    """Stable identity and compatibility declaration for one plugin provider."""

    provider_id: str
    provider_version: str
    contract_version: str = SOLVER_PROVIDER_CONTRACT_VERSION
    supported_backends: tuple[SolverBackend, ...] = (SolverBackend.CPU,)
    plugin_id: str = ""

    def __post_init__(self) -> None:
        if not self.provider_id or not self.provider_id.strip():
            raise ValueError("Solver provider_id must be non-empty.")
        if not self.plugin_id or not self.plugin_id.strip():
            raise ValueError("Solver plugin_id must be non-empty.")
        provider_version = _valid_version(self.provider_version, "provider_version")
        contract_version = _valid_version(self.contract_version, "contract_version")
        if contract_version[0] != _valid_version(SOLVER_PROVIDER_CONTRACT_VERSION, "supported contract")[0]:
            raise ValueError(
                f"Unsupported solver-provider contract major version {self.contract_version!r}; "
                f"supported contract is {SOLVER_PROVIDER_CONTRACT_VERSION}."
            )
        del provider_version
        backends = tuple(SolverBackend(item) for item in self.supported_backends)
        if not backends or len(backends) != len(set(backends)):
            raise ValueError("A provider must declare unique supported backends.")
        object.__setattr__(self, "supported_backends", backends)


@dataclass(frozen=True, slots=True)
class ElectricalExchange:
    """Opaque, immutable plugin-to-plugin electrical data envelope.

    Payload interpretation remains with the source and consuming plugins. The
    Application routes envelopes but does not interpret electrical physics.
    """

    source_instance_id: str
    channel: str
    payload: Any

    def __post_init__(self) -> None:
        if not self.source_instance_id or not self.source_instance_id.strip():
            raise ValueError("Electrical exchange source_instance_id is required.")
        if not self.channel or not self.channel.strip():
            raise ValueError("Electrical exchange channel is required.")


@dataclass(frozen=True, slots=True)
class ElectricalExchangeFrame:
    """One committed, read-only exchange snapshot shared at a barrier."""

    epoch: int
    time: float
    exchanges: tuple[ElectricalExchange, ...] = ()

    def __post_init__(self) -> None:
        if self.epoch < 0 or not isfinite(self.time):
            raise ValueError("Exchange frame requires a non-negative epoch and finite time.")
        items = tuple(self.exchanges)
        keys = tuple((item.source_instance_id, item.channel) for item in items)
        if len(keys) != len(set(keys)):
            raise ValueError("Exchange frame contains duplicate source/channel identities.")
        object.__setattr__(self, "exchanges", items)


@dataclass(frozen=True, slots=True)
class SolverAdvanceResult:
    """Result returned by one independently implemented plugin solver."""

    time: float
    exchanges: tuple[ElectricalExchange, ...] = ()

    def __post_init__(self) -> None:
        if not isfinite(self.time):
            raise ValueError("Solver advance result time must be finite.")
        object.__setattr__(self, "exchanges", tuple(self.exchanges))


@dataclass(frozen=True, slots=True)
class SolverCheckpoint:
    """Opaque plugin checkpoint wrapped with Application-owned identity."""

    instance_id: str
    provider_id: str
    time: float
    payload: Any


@runtime_checkable
class SolverPlugin(Protocol):
    """Version 1 solver interface; no numerical method is prescribed."""

    def initialize(self, *, instance_id: str, initial_time: float,
                   configuration: Mapping[str, Any]) -> None: ...

    def advance_to(self, *, target_time: float,
                   exchanges: ElectricalExchangeFrame) -> SolverAdvanceResult: ...

    def checkpoint(self) -> Any: ...

    def restore(self, checkpoint: Any) -> None: ...


SolverFactory = Callable[[SolverBackend], SolverPlugin]


@dataclass(frozen=True, slots=True)
class SolverCompositionCheckpoint:
    """Atomic composition checkpoint, including the committed exchange snapshot."""

    frame: ElectricalExchangeFrame
    solvers: tuple[SolverCheckpoint, ...]


@dataclass(frozen=True, slots=True)
class _ProviderRegistration:
    descriptor: SolverProviderDescriptor
    factory: SolverFactory


class SolverProviderRegistry:
    """Application-owned registry for independently implemented solver plugins."""

    def __init__(self) -> None:
        self._registrations: dict[str, _ProviderRegistration] = {}
        self._lock = RLock()

    def register(self, descriptor: SolverProviderDescriptor, factory: SolverFactory) -> None:
        if not isinstance(descriptor, SolverProviderDescriptor):
            raise TypeError("descriptor must be a SolverProviderDescriptor.")
        if not callable(factory):
            raise TypeError("solver provider factory must be callable.")
        with self._lock:
            if descriptor.provider_id in self._registrations:
                raise SolverProviderRegistrationError(
                    f"Solver provider {descriptor.provider_id!r} is already registered."
                )
            self._registrations[descriptor.provider_id] = _ProviderRegistration(descriptor, factory)

    def descriptor(self, provider_id: str) -> SolverProviderDescriptor:
        with self._lock:
            try:
                return self._registrations[provider_id].descriptor
            except KeyError as exc:
                raise SolverProviderRegistrationError(
                    f"Unknown solver provider {provider_id!r}."
                ) from exc

    def create(self, provider_id: str, backend: SolverBackend) -> SolverPlugin:
        try:
            backend = SolverBackend(backend)
        except ValueError as exc:
            raise SolverProviderRegistrationError(f"Unsupported solver backend {backend!r}.") from exc
        with self._lock:
            registration = self._registrations.get(provider_id)
        if registration is None:
            raise SolverProviderRegistrationError(f"Unknown solver provider {provider_id!r}.")
        if backend not in registration.descriptor.supported_backends:
            raise SolverProviderRegistrationError(
                f"Provider {provider_id!r} does not support backend {backend.value!r}."
            )
        solver = registration.factory(backend)
        required = ("initialize", "advance_to", "checkpoint", "restore")
        missing = tuple(name for name in required if not callable(getattr(solver, name, None)))
        if missing:
            raise SolverProviderRegistrationError(
                f"Provider {provider_id!r} returned an invalid solver; missing methods: {missing!r}."
            )
        return solver


@dataclass(slots=True)
class _SolverInstance:
    instance_id: str
    descriptor: SolverProviderDescriptor
    backend: SolverBackend
    solver: SolverPlugin
    time: float


class MultiPluginSolverOrchestrator:
    """Coordinates independent plugin solvers using atomic exchange barriers.

    Every solver advances itself to the requested barrier using its own
    numerical method. All solvers receive the same previously committed
    exchange frame. New exchanges are published only after every solver
    reaches the barrier successfully; otherwise all instances are restored.
    """

    def __init__(self, registry: SolverProviderRegistry) -> None:
        if not isinstance(registry, SolverProviderRegistry):
            raise TypeError("registry must be a SolverProviderRegistry.")
        self._registry = registry
        self._instances: dict[str, _SolverInstance] = {}
        self._frame = ElectricalExchangeFrame(epoch=0, time=0.0)
        self._lock = RLock()

    @property
    def exchange_frame(self) -> ElectricalExchangeFrame:
        with self._lock:
            return self._frame

    @property
    def instance_ids(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(sorted(self._instances))

    def add_solver(self, *, instance_id: str, provider_id: str, backend: SolverBackend,
                   configuration: Mapping[str, Any] | None = None) -> None:
        if not instance_id or not instance_id.strip():
            raise ValueError("Solver instance_id must be non-empty.")
        with self._lock:
            if instance_id in self._instances:
                raise SolverProviderRegistrationError(f"Solver instance {instance_id!r} already exists.")
            descriptor = self._registry.descriptor(provider_id)
            try:
                selected_backend = SolverBackend(backend)
            except ValueError as exc:
                raise SolverProviderRegistrationError(f"Unsupported solver backend {backend!r}.") from exc
            solver = self._registry.create(provider_id, selected_backend)
            config = MappingProxyType(dict(configuration or {}))
            solver.initialize(instance_id=instance_id, initial_time=self._frame.time, configuration=config)
            self._instances[instance_id] = _SolverInstance(
                instance_id, descriptor, selected_backend, solver, self._frame.time
            )

    def remove_solver(self, instance_id: str) -> None:
        with self._lock:
            if instance_id not in self._instances:
                raise SolverProviderRegistrationError(f"Unknown solver instance {instance_id!r}.")
            del self._instances[instance_id]
            retained = tuple(item for item in self._frame.exchanges if item.source_instance_id != instance_id)
            self._frame = ElectricalExchangeFrame(self._frame.epoch + 1, self._frame.time, retained)

    def checkpoint(self) -> SolverCompositionCheckpoint:
        with self._lock:
            checkpoints = tuple(
                SolverCheckpoint(item.instance_id, item.descriptor.provider_id, item.time,
                                 item.solver.checkpoint())
                for item in sorted(self._instances.values(), key=lambda value: value.instance_id)
            )
            return SolverCompositionCheckpoint(self._frame, checkpoints)

    def restore(self, checkpoint_state: SolverCompositionCheckpoint) -> None:
        if not isinstance(checkpoint_state, SolverCompositionCheckpoint):
            raise TypeError("checkpoint_state must be a SolverCompositionCheckpoint.")
        with self._lock:
            checkpoints = checkpoint_state.solvers
            supplied = {item.instance_id: item for item in checkpoints}
            if len(supplied) != len(checkpoints) or set(supplied) != set(self._instances):
                raise SolverProviderError("Checkpoint instance set does not match the active solver set.")
            checkpoint_times = {item.time for item in checkpoints}
            if any(not isfinite(item.time) for item in checkpoints):
                raise SolverProviderError("Checkpoint contains a non-finite solver clock.")
            if len(checkpoint_times) > 1 or (
                checkpoint_times and next(iter(checkpoint_times)) != checkpoint_state.frame.time
            ):
                raise SolverSynchronizationError("Checkpoint solvers and exchange frame do not share one time.")
            for instance_id, instance in sorted(self._instances.items()):
                if supplied[instance_id].provider_id != instance.descriptor.provider_id:
                    raise SolverProviderError(f"Checkpoint provider mismatch for {instance_id!r}.")

            current = tuple(
                SolverCheckpoint(item.instance_id, item.descriptor.provider_id, item.time,
                                 item.solver.checkpoint())
                for item in sorted(self._instances.values(), key=lambda value: value.instance_id)
            )
            try:
                for instance_id, instance in sorted(self._instances.items()):
                    saved = supplied[instance_id]
                    instance.solver.restore(saved.payload)
                    instance.time = saved.time
            except Exception as error:
                rollback_errors: list[Exception] = []
                for instance_id, instance in sorted(self._instances.items()):
                    try:
                        saved = next(item for item in current if item.instance_id == instance_id)
                        instance.solver.restore(saved.payload)
                        instance.time = saved.time
                    except Exception as rollback_error:
                        rollback_errors.append(rollback_error)
                if rollback_errors:
                    raise SolverRollbackError(
                        f"Checkpoint restore failed ({error!r}) and {len(rollback_errors)} "
                        "rollback operation(s) failed."
                    ) from error
                raise
            self._frame = checkpoint_state.frame

    def advance_to(self, target_time: float) -> ElectricalExchangeFrame:
        if not isfinite(target_time):
            raise ValueError("target_time must be finite.")
        with self._lock:
            if target_time <= self._frame.time:
                raise ValueError("target_time must be greater than the committed simulation time.")
            if not self._instances:
                raise SolverSynchronizationError("Cannot advance an empty solver composition.")
            checkpoint_state = self.checkpoint()
            checkpoints = checkpoint_state.solvers
            previous_frame = self._frame
            pending: list[ElectricalExchange] = []
            try:
                for instance_id in sorted(self._instances):
                    instance = self._instances[instance_id]
                    result = instance.solver.advance_to(
                        target_time=target_time, exchanges=previous_frame
                    )
                    if not isinstance(result, SolverAdvanceResult):
                        raise SolverSynchronizationError(
                            f"Solver {instance_id!r} did not return SolverAdvanceResult."
                        )
                    if result.time != target_time:
                        raise SolverSynchronizationError(
                            f"Solver {instance_id!r} reached {result.time}, expected barrier {target_time}."
                        )
                    for exchange in result.exchanges:
                        if not isinstance(exchange, ElectricalExchange):
                            raise SolverSynchronizationError(
                                f"Solver {instance_id!r} emitted a non-ElectricalExchange value."
                            )
                        if exchange.source_instance_id != instance_id:
                            raise SolverSynchronizationError(
                                f"Solver {instance_id!r} emitted exchange for another source."
                            )
                    instance.time = result.time
                    pending.extend(result.exchanges)
                committed = ElectricalExchangeFrame(
                    epoch=previous_frame.epoch + 1, time=target_time,
                    exchanges=tuple(sorted(pending, key=lambda item: (item.source_instance_id, item.channel))),
                )
                self._frame = committed
                return committed
            except Exception as error:
                rollback_errors: list[Exception] = []
                for instance_id in sorted(self._instances):
                    try:
                        saved = next(item for item in checkpoints if item.instance_id == instance_id)
                        self._instances[instance_id].solver.restore(saved.payload)
                        self._instances[instance_id].time = saved.time
                    except Exception as rollback_error:
                        rollback_errors.append(rollback_error)
                self._frame = previous_frame
                if rollback_errors:
                    raise SolverRollbackError(
                        f"Solver barrier failed ({error!r}) and {len(rollback_errors)} rollback operation(s) failed."
                    ) from error
                raise
