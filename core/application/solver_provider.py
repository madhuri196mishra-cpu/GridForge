"""Versioned, backend-neutral contracts for Application-owned solver orchestration.

Plugins own their physics, numerical methods and accelerator implementations.
Application owns provider discovery, solver instances, synchronization barriers,
electrical exchange publication, and transactional checkpoint/rollback.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from math import isfinite
from threading import RLock
from types import MappingProxyType
from typing import Any, Callable, Mapping, Protocol, runtime_checkable


SOLVER_PROVIDER_CONTRACT_VERSION = "1.0.0"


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
    if (
        len(parts) != 3
        or any(not part.isdigit() for part in parts)
        or any(len(part) > 1 and part.startswith("0") for part in parts)
    ):
        raise ValueError(f"{label} must use canonical MAJOR.MINOR.PATCH semantic versioning.")
    return tuple(int(part) for part in parts)  # type: ignore[return-value]


@dataclass(frozen=True, slots=True)
class SolverProviderDescriptor:
    """Stable identity and capability declaration for one plugin provider."""

    provider_id: str
    provider_version: str
    contract_version: str = SOLVER_PROVIDER_CONTRACT_VERSION
    supported_backends: tuple[SolverBackend, ...] = (SolverBackend.CPU,)
    plugin_id: str = ""
    workloads: frozenset[str] = frozenset({"ode", "dae", "algebraic", "discrete", "inference", "co_simulation"})
    precisions: frozenset[str] = frozenset({"float64"})
    coupling_modes: frozenset[str] = frozenset({"partitioned", "co_simulation"})
    numerical_contract_id: str | None = None
    numerical_equivalence_tolerance: float | None = None
    available: bool = True
    deterministic: bool = True
    supports_checkpoint: bool = True
    supports_rollback: bool = True

    def __post_init__(self) -> None:
        for name in ("provider_id", "plugin_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip() or value != value.strip():
                raise ValueError(f"Solver {name} must be a canonical non-empty string.")
        _valid_version(self.provider_version, "provider_version")
        contract_version = _valid_version(self.contract_version, "contract_version")
        supported_contract = _valid_version(SOLVER_PROVIDER_CONTRACT_VERSION, "supported contract")
        if contract_version[0] != supported_contract[0]:
            raise ValueError(
                f"Unsupported solver-provider contract major version {self.contract_version!r}; "
                f"supported contract is {SOLVER_PROVIDER_CONTRACT_VERSION}."
            )
        backends = tuple(SolverBackend(item) for item in self.supported_backends)
        if not backends or len(backends) != len(set(backends)):
            raise ValueError("A provider must declare unique supported backends.")
        object.__setattr__(self, "supported_backends", backends)

        allowed_workloads = {"ode", "dae", "algebraic", "discrete", "inference", "co_simulation"}
        allowed_coupling = {"monolithic", "partitioned", "co_simulation"}
        for name, values, allowed in (
            ("workloads", self.workloads, allowed_workloads),
            ("precisions", self.precisions, None),
            ("coupling_modes", self.coupling_modes, allowed_coupling),
        ):
            if not isinstance(values, frozenset) or not values:
                raise TypeError(f"{name} must be a non-empty frozenset.")
            if any(not isinstance(value, str) or not value.strip() for value in values):
                raise ValueError(f"{name} must contain non-empty strings.")
            if allowed is not None and not values.issubset(allowed):
                raise ValueError(f"{name} contains an unsupported capability.")

        if (self.numerical_contract_id is None) != (self.numerical_equivalence_tolerance is None):
            raise ValueError("numerical contract ID and equivalence tolerance must be declared together.")
        if self.numerical_contract_id is not None:
            if not isinstance(self.numerical_contract_id, str) or not self.numerical_contract_id.strip():
                raise ValueError("numerical_contract_id must be a non-empty string.")
            tolerance = self.numerical_equivalence_tolerance
            if isinstance(tolerance, bool) or not isinstance(tolerance, (int, float)):
                raise TypeError("numerical_equivalence_tolerance must be numeric.")
            if not isfinite(float(tolerance)) or float(tolerance) <= 0.0:
                raise ValueError("numerical_equivalence_tolerance must be positive and finite.")
            object.__setattr__(self, "numerical_equivalence_tolerance", float(tolerance))

        for name in ("available", "deterministic", "supports_checkpoint", "supports_rollback"):
            if type(getattr(self, name)) is not bool:
                raise TypeError(f"{name} must be bool.")
        if self.supports_rollback and not self.supports_checkpoint:
            raise ValueError("rollback support requires checkpoint support.")


@dataclass(frozen=True, slots=True)
class SolverRequest:
    """Capability request used to select a plugin solver/backend variant."""

    plugin_id: str
    workload: str
    precision: str = "float64"
    coupling_mode: str = "partitioned"
    requested_backend: SolverBackend | str = "auto"
    backend_preference: tuple[SolverBackend, ...] = (
        SolverBackend.GPU, SolverBackend.NPU, SolverBackend.CPU
    )
    contract_version: str = SOLVER_PROVIDER_CONTRACT_VERSION
    numerical_contract_id: str | None = None
    maximum_equivalence_tolerance: float | None = None

    def __post_init__(self) -> None:
        for name in ("plugin_id", "workload", "precision", "contract_version"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string.")
        _valid_version(self.contract_version, "contract_version")
        if self.coupling_mode not in {"monolithic", "partitioned", "co_simulation"}:
            raise ValueError("unsupported coupling_mode.")
        if self.requested_backend != "auto":
            object.__setattr__(self, "requested_backend", SolverBackend(self.requested_backend))
        preferences = tuple(SolverBackend(item) for item in self.backend_preference)
        if not preferences or len(preferences) != len(set(preferences)):
            raise ValueError("backend_preference must be non-empty and contain no duplicates.")
        object.__setattr__(self, "backend_preference", preferences)
        if (self.numerical_contract_id is None) != (self.maximum_equivalence_tolerance is None):
            raise ValueError("numerical contract ID and maximum equivalence tolerance must be declared together.")
        if self.numerical_contract_id is not None:
            if not isinstance(self.numerical_contract_id, str) or not self.numerical_contract_id.strip():
                raise ValueError("numerical_contract_id must be a non-empty string.")
            tolerance = self.maximum_equivalence_tolerance
            if isinstance(tolerance, bool) or not isinstance(tolerance, (int, float)):
                raise TypeError("maximum_equivalence_tolerance must be numeric.")
            if not isfinite(float(tolerance)) or float(tolerance) <= 0.0:
                raise ValueError("maximum_equivalence_tolerance must be positive and finite.")
            object.__setattr__(self, "maximum_equivalence_tolerance", float(tolerance))


@dataclass(frozen=True, slots=True)
class SolverResolution:
    """Resolved provider variant and explicit fallback provenance."""

    provider_id: str
    descriptor: SolverProviderDescriptor
    selected_backend: SolverBackend
    requested_backend: SolverBackend | str
    fallback_used: bool
    reason: str



class SolverResolutionRecorder:
    """Thread-safe, append-only provenance for one solver execution scope.

    The recorder is deliberately not global. Its owner must create one recorder
    per study execution and keep it with that execution's solver composition.
    """

    def __init__(self) -> None:
        self._records: list[Mapping[str, Any]] = []
        self._lock = RLock()

    def record(self, *, instance_id: str, resolution: SolverResolution) -> None:
        if not isinstance(instance_id, str) or not instance_id.strip():
            raise ValueError("solver instance_id must be a non-empty string.")
        if not isinstance(resolution, SolverResolution):
            raise TypeError("resolution must be SolverResolution.")
        descriptor = resolution.descriptor
        record = MappingProxyType({
            "instance_id": instance_id.strip(),
            "provider_id": descriptor.provider_id,
            "provider_version": descriptor.provider_version,
            "contract_version": descriptor.contract_version,
            "plugin_id": descriptor.plugin_id,
            "requested_backend": str(getattr(resolution.requested_backend, "value", resolution.requested_backend)),
            "selected_backend": resolution.selected_backend.value,
            "fallback_used": resolution.fallback_used,
            "fallback_reason": resolution.reason,
            "numerical_contract_id": descriptor.numerical_contract_id,
            "numerical_equivalence_tolerance": descriptor.numerical_equivalence_tolerance,
            "coupling_modes": tuple(sorted(descriptor.coupling_modes)),
            "workloads": tuple(sorted(descriptor.workloads)),
            "precisions": tuple(sorted(descriptor.precisions)),
        })
        with self._lock:
            if any(item["instance_id"] == instance_id for item in self._records):
                raise ValueError(f"Solver resolution already recorded for instance {instance_id!r}.")
            self._records.append(record)

    @property
    def records(self) -> tuple[Mapping[str, Any], ...]:
        with self._lock:
            return tuple(self._records)


def _freeze_exchange_value(value: Any) -> Any:
    """Freeze common container payloads without interpreting plugin-owned values."""
    if isinstance(value, Mapping):
        return MappingProxyType({key: _freeze_exchange_value(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze_exchange_value(item) for item in value)
    if isinstance(value, (set, frozenset)):
        return frozenset(_freeze_exchange_value(item) for item in value)
    return value


def _finite_complex_mapping(value: Mapping[str, Any], name: str) -> Mapping[str, complex]:
    if not isinstance(value, Mapping):
        raise TypeError(f"{name} must be a mapping.")
    prepared: dict[str, complex] = {}
    for identity, raw in value.items():
        key = str(identity).strip()
        if not key:
            raise ValueError(f"{name} keys must be non-empty identities.")
        try:
            number = complex(raw)
        except (TypeError, ValueError, OverflowError) as exc:
            raise TypeError(f"{name}[{key!r}] must be a complex numeric value.") from exc
        if not (isfinite(number.real) and isfinite(number.imag)):
            raise ValueError(f"{name}[{key!r}] must be finite.")
        prepared[key] = number
    return MappingProxyType(prepared)


@dataclass(frozen=True, slots=True)
class ElectricalExchange:
    """Opaque plugin-to-plugin electrical data envelope.

    Payload interpretation remains with the source and consuming plugins. The
    Application routes envelopes but does not interpret plugin physics.
    Mapping and sequence payloads are recursively frozen at publication.
    """

    source_instance_id: str
    channel: str
    payload: Any

    def __post_init__(self) -> None:
        if not isinstance(self.source_instance_id, str) or not self.source_instance_id.strip():
            raise ValueError("Electrical exchange source_instance_id is required.")
        if not isinstance(self.channel, str) or not self.channel.strip():
            raise ValueError("Electrical exchange channel is required.")
        object.__setattr__(self, "payload", _freeze_exchange_value(self.payload))


@dataclass(frozen=True, slots=True)
class ElectricalExchangeFrame:
    """Committed electrical snapshot shared by independent plugin solvers.

    The frame carries optional network voltage/current values in per-unit,
    explicit bases and phase metadata. Plugins own native phase/dq conversion;
    Application transports and validates the shared exchange boundary.
    """

    epoch: int
    time: float
    exchanges: tuple[ElectricalExchange, ...] = ()
    bus_voltages_pu: Mapping[str, complex] = field(default_factory=dict)
    current_injections_pu: Mapping[str, complex] = field(default_factory=dict)
    channels: Mapping[str, Any] = field(default_factory=dict)
    plugin_outputs: Mapping[str, Any] = field(default_factory=dict)
    voltage_base_kv_by_bus: Mapping[str, float] = field(default_factory=dict)
    current_base_a_by_bus: Mapping[str, float] = field(default_factory=dict)
    phase_ids_by_bus: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    power_base_mva: float | None = None
    frequency_hz: float | None = None
    topology_revision: int | None = None
    schema_version: int = 1
    current_sign_convention: str = "positive_into_network"

    def __post_init__(self) -> None:
        if isinstance(self.epoch, bool) or not isinstance(self.epoch, int) or self.epoch < 0:
            raise ValueError("Exchange frame epoch must be a non-negative integer.")
        if isinstance(self.time, bool) or not isinstance(self.time, (int, float)) or not isfinite(float(self.time)):
            raise ValueError("Exchange frame time must be finite.")
        object.__setattr__(self, "time", float(self.time))
        if isinstance(self.schema_version, bool) or self.schema_version != 1:
            raise ValueError("Unsupported electrical exchange frame schema version.")
        if self.current_sign_convention != "positive_into_network":
            raise ValueError("current_sign_convention must be positive_into_network.")
        if self.topology_revision is not None and (
            isinstance(self.topology_revision, bool)
            or not isinstance(self.topology_revision, int)
            or self.topology_revision < 0
        ):
            raise ValueError("topology_revision must be a non-negative integer when supplied.")

        items = tuple(self.exchanges)
        if any(not isinstance(item, ElectricalExchange) for item in items):
            raise TypeError("Exchange frame entries must be ElectricalExchange values.")
        keys = tuple((item.source_instance_id, item.channel) for item in items)
        if len(keys) != len(set(keys)):
            raise ValueError("Exchange frame contains duplicate source/channel identities.")
        object.__setattr__(self, "exchanges", items)
        object.__setattr__(self, "bus_voltages_pu", _finite_complex_mapping(self.bus_voltages_pu, "bus_voltages_pu"))
        object.__setattr__(self, "current_injections_pu", _finite_complex_mapping(self.current_injections_pu, "current_injections_pu"))

        for name in ("channels", "plugin_outputs"):
            value = getattr(self, name)
            if not isinstance(value, Mapping):
                raise TypeError(f"{name} must be a mapping.")
            object.__setattr__(self, name, _freeze_exchange_value(value))

        for name in ("voltage_base_kv_by_bus", "current_base_a_by_bus"):
            raw = getattr(self, name)
            if not isinstance(raw, Mapping):
                raise TypeError(f"{name} must be a mapping.")
            values = {}
            for identity, number in raw.items():
                key = str(identity).strip()
                if not key or isinstance(number, bool) or not isinstance(number, (int, float)):
                    raise ValueError(f"{name} must contain identified numeric bases.")
                numeric = float(number)
                if not isfinite(numeric) or numeric <= 0.0:
                    raise ValueError(f"{name} values must be positive and finite.")
                values[key] = numeric
            object.__setattr__(self, name, MappingProxyType(values))

        phases = {}
        if not isinstance(self.phase_ids_by_bus, Mapping):
            raise TypeError("phase_ids_by_bus must be a mapping.")
        for identity, raw_phases in self.phase_ids_by_bus.items():
            key = str(identity).strip()
            if isinstance(raw_phases, (str, bytes)):
                raise TypeError("phase_ids_by_bus values must be ordered phase collections.")
            values = tuple(str(item).strip() for item in raw_phases)
            if not key or not values or any(not item for item in values):
                raise ValueError("phase_ids_by_bus must contain non-empty bus and phase identities.")
            phases[key] = values
        object.__setattr__(self, "phase_ids_by_bus", MappingProxyType(phases))

        for name in ("power_base_mva", "frequency_hz"):
            number = getattr(self, name)
            if number is not None:
                if isinstance(number, bool) or not isinstance(number, (int, float)):
                    raise TypeError(f"{name} must be numeric or None.")
                numeric = float(number)
                if not isfinite(numeric) or numeric <= 0.0:
                    raise ValueError(f"{name} must be positive and finite.")
                object.__setattr__(self, name, numeric)

    def with_updates(self, **updates: Any) -> "ElectricalExchangeFrame":
        """Return a newly validated frame while retaining unspecified metadata."""
        values = {
            "epoch": self.epoch,
            "time": self.time,
            "exchanges": self.exchanges,
            "bus_voltages_pu": self.bus_voltages_pu,
            "current_injections_pu": self.current_injections_pu,
            "channels": self.channels,
            "plugin_outputs": self.plugin_outputs,
            "voltage_base_kv_by_bus": self.voltage_base_kv_by_bus,
            "current_base_a_by_bus": self.current_base_a_by_bus,
            "phase_ids_by_bus": self.phase_ids_by_bus,
            "power_base_mva": self.power_base_mva,
            "frequency_hz": self.frequency_hz,
            "topology_revision": self.topology_revision,
            "schema_version": self.schema_version,
            "current_sign_convention": self.current_sign_convention,
        }
        values.update(updates)
        return ElectricalExchangeFrame(**values)


@dataclass(frozen=True, slots=True)
class SolverAdvanceResult:
    """Result returned by one independently implemented plugin solver."""

    time: float
    exchanges: tuple[ElectricalExchange, ...] = ()

    def __post_init__(self) -> None:
        if isinstance(self.time, bool) or not isinstance(self.time, (int, float)) or not isfinite(float(self.time)):
            raise ValueError("Solver advance result time must be finite numeric data.")
        object.__setattr__(self, "time", float(self.time))
        object.__setattr__(self, "exchanges", tuple(self.exchanges))


@dataclass(frozen=True, slots=True)
class SolverCheckpoint:
    """Opaque plugin checkpoint wrapped with Application-owned identity."""

    instance_id: str
    provider_id: str
    time: float
    payload: Any

    def __post_init__(self) -> None:
        if not isinstance(self.instance_id, str) or not self.instance_id.strip():
            raise ValueError("checkpoint instance_id must be non-empty.")
        if not isinstance(self.provider_id, str) or not self.provider_id.strip():
            raise ValueError("checkpoint provider_id must be non-empty.")
        if isinstance(self.time, bool) or not isinstance(self.time, (int, float)) or not isfinite(float(self.time)):
            raise ValueError("checkpoint time must be finite numeric data.")
        object.__setattr__(self, "time", float(self.time))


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

    def __post_init__(self) -> None:
        if not isinstance(self.frame, ElectricalExchangeFrame):
            raise TypeError("composition checkpoint frame must be ElectricalExchangeFrame.")
        items = tuple(self.solvers)
        if any(not isinstance(item, SolverCheckpoint) for item in items):
            raise TypeError("composition checkpoint entries must be SolverCheckpoint values.")
        identities = tuple(item.instance_id for item in items)
        if len(identities) != len(set(identities)):
            raise ValueError("composition checkpoint contains duplicate solver identities.")
        object.__setattr__(self, "solvers", items)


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

    def unregister(self, provider_id: str, *, expected_factory: SolverFactory | None = None) -> None:
        """Remove a provider only when its owner still matches the registration."""
        with self._lock:
            registration = self._registrations.get(provider_id)
            if registration is None:
                raise SolverProviderRegistrationError(f"Unknown solver provider {provider_id!r}.")
            if expected_factory is not None and registration.factory is not expected_factory:
                raise SolverProviderRegistrationError(
                    f"Solver provider {provider_id!r} is owned by a different factory."
                )
            del self._registrations[provider_id]

    def descriptors(self, plugin_id: str | None = None) -> tuple[SolverProviderDescriptor, ...]:
        with self._lock:
            values = [
                item.descriptor for item in self._registrations.values()
                if plugin_id is None or item.descriptor.plugin_id == plugin_id
            ]
        return tuple(sorted(values, key=lambda item: (item.plugin_id, item.provider_id, item.provider_version)))

    def resolve(self, request: SolverRequest) -> SolverResolution:
        if not isinstance(request, SolverRequest):
            raise TypeError("request must be a SolverRequest.")
        with self._lock:
            candidates = [
                (provider_id, item.descriptor)
                for provider_id, item in self._registrations.items()
                if item.descriptor.plugin_id == request.plugin_id
                and item.descriptor.contract_version == request.contract_version
                and item.descriptor.available
                and request.workload in item.descriptor.workloads
                and request.precision in item.descriptor.precisions
                and request.coupling_mode in item.descriptor.coupling_modes
            ]
        if request.requested_backend != "auto":
            exact = sorted(
                (
                    (provider_id, descriptor)
                    for provider_id, descriptor in candidates
                    if request.requested_backend in descriptor.supported_backends
                ),
                key=lambda item: (item[0], item[1].provider_version),
            )
            if exact:
                provider_id, descriptor = exact[0]
                return SolverResolution(
                    provider_id, descriptor, request.requested_backend,
                    request.requested_backend, False, "explicit_backend_supported",
                )
            fallback = []
            for provider_id, descriptor in candidates:
                if SolverBackend.CPU not in descriptor.supported_backends:
                    continue
                if request.numerical_contract_id is None:
                    continue
                if descriptor.numerical_contract_id != request.numerical_contract_id:
                    continue
                if descriptor.numerical_equivalence_tolerance is None:
                    continue
                if descriptor.numerical_equivalence_tolerance > request.maximum_equivalence_tolerance:
                    continue
                fallback.append((provider_id, descriptor))
            if not fallback:
                raise SolverProviderRegistrationError(
                    "Requested backend is unsupported and no CPU provider declares the "
                    "requested numerical equivalence within tolerance."
                )
            provider_id, descriptor = sorted(
                fallback, key=lambda item: (item[0], item[1].provider_version)
            )[0]
            return SolverResolution(
                provider_id, descriptor, SolverBackend.CPU,
                request.requested_backend, True,
                "requested_backend_unavailable_cpu_fallback",
            )

        rank = {backend: index for index, backend in enumerate(request.backend_preference)}
        choices = []
        for provider_id, descriptor in candidates:
            for backend in descriptor.supported_backends:
                choices.append((rank.get(backend, len(rank)), provider_id, descriptor, backend))
        if not choices:
            raise SolverProviderRegistrationError("No registered solver satisfies the requested capabilities.")
        _, provider_id, descriptor, backend = sorted(
            choices, key=lambda item: (item[0], item[1], item[2].provider_version)
        )[0]
        return SolverResolution(
            provider_id, descriptor, backend, "auto", False,
            "capability_based_selection",
        )

    def create(self, provider_id: str, backend: SolverBackend) -> SolverPlugin:
        try:
            backend = SolverBackend(backend)
        except ValueError as exc:
            raise SolverProviderRegistrationError(f"Unsupported solver backend {backend!r}.") from exc
        with self._lock:
            registration = self._registrations.get(provider_id)
        if registration is None:
            raise SolverProviderRegistrationError(f"Unknown solver provider {provider_id!r}.")
        if not registration.descriptor.available:
            raise SolverProviderRegistrationError(f"Solver provider {provider_id!r} is declared unavailable.")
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
    project_id: str
    activation_generation: int


class MultiPluginSolverOrchestrator:
    """Coordinates independent plugin solvers using atomic exchange barriers.

    Every solver advances itself to the requested barrier using its own
    numerical method. All solvers receive the same previously committed
    exchange frame. New exchanges are published only after every solver
    reaches the barrier successfully; otherwise all instances are restored.
    """

    def __init__(self, registry: SolverProviderRegistry, *, resolution_recorder: SolverResolutionRecorder | None = None) -> None:
        if not isinstance(registry, SolverProviderRegistry):
            raise TypeError("registry must be a SolverProviderRegistry.")
        self._registry = registry
        if resolution_recorder is not None and not isinstance(resolution_recorder, SolverResolutionRecorder):
            raise TypeError("resolution_recorder must be a SolverResolutionRecorder or None.")
        self._resolution_recorder = resolution_recorder
        self._instances: dict[str, _SolverInstance] = {}
        self._frame = ElectricalExchangeFrame(epoch=0, time=0.0)
        self._project_scope_provider: Callable[[], tuple[str, int]] | None = None
        self._lock = RLock()

    @property
    def exchange_frame(self) -> ElectricalExchangeFrame:
        with self._lock:
            return self._frame

    @property
    def instance_ids(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(sorted(self._instances))

    def bind_project_scope_provider(self, provider: Callable[[], tuple[str, int]] | None) -> None:
        """Bind Application authority for the project activation owning solver instances."""
        if provider is not None and not callable(provider):
            raise TypeError("project scope provider must be callable or None.")
        with self._lock:
            if self._instances:
                raise SolverProviderError("Cannot change solver project scope while instances are active.")
            self._project_scope_provider = provider

    def authorizes_instance(
        self, provider_id: str, instance_id: str, project_id: str, activation_generation: int
    ) -> bool:
        """Confirm provider, instance and project activation all match live authority."""
        if not all(isinstance(value, str) and value.strip() for value in (provider_id, instance_id, project_id)):
            return False
        if isinstance(activation_generation, bool) or not isinstance(activation_generation, int) or activation_generation < 1:
            return False
        with self._lock:
            instance = self._instances.get(instance_id)
            if (
                instance is None
                or instance.descriptor.provider_id != provider_id
                or instance.project_id != project_id
                or instance.activation_generation != activation_generation
            ):
                return False
            try:
                registered = self._registry.descriptor(provider_id)
                current_scope = self._project_scope_provider() if self._project_scope_provider is not None else None
            except Exception:
                return False
            return (
                registered is instance.descriptor
                and registered.available
                and current_scope == (project_id, activation_generation)
            )

    def has_provider_instances(self, provider_id: str) -> bool:
        """Return whether an active solver instance still depends on a provider."""
        with self._lock:
            return any(item.descriptor.provider_id == provider_id for item in self._instances.values())

    def unregister_provider(
        self, provider_id: str, *, expected_factory: SolverFactory | None = None
    ) -> None:
        """Atomically prevent new instances and unregister an unused provider."""
        with self._lock:
            if self.has_provider_instances(provider_id):
                raise SolverProviderRegistrationError(
                    f"Cannot unregister solver provider {provider_id!r} while its instances are active."
                )
            self._registry.unregister(provider_id, expected_factory=expected_factory)

    def add_solver(self, *, instance_id: str, provider_id: str, backend: SolverBackend,
                   configuration: Mapping[str, Any] | None = None) -> None:
        if not instance_id or not instance_id.strip():
            raise ValueError("Solver instance_id must be non-empty.")
        with self._lock:
            if instance_id in self._instances:
                raise SolverProviderRegistrationError(f"Solver instance {instance_id!r} already exists.")
            descriptor = self._registry.descriptor(provider_id)
            if not descriptor.available:
                raise SolverProviderRegistrationError(
                    f"Solver provider {provider_id!r} is declared unavailable."
                )
            if not descriptor.supports_checkpoint or not descriptor.supports_rollback:
                raise SolverProviderRegistrationError(
                    f"Solver provider {provider_id!r} must declare checkpoint and rollback support."
                )
            try:
                selected_backend = SolverBackend(backend)
            except ValueError as exc:
                raise SolverProviderRegistrationError(f"Unsupported solver backend {backend!r}.") from exc
            solver = self._registry.create(provider_id, selected_backend)
            if any(existing.solver is solver for existing in self._instances.values()):
                raise SolverProviderRegistrationError(
                    f"Provider {provider_id!r} reused an active solver object; each plugin instance must be independent."
                )
            if configuration is not None and not isinstance(configuration, Mapping):
                raise TypeError("solver configuration must be a mapping when supplied.")
            config = MappingProxyType(dict(configuration or {}))
            try:
                solver.initialize(instance_id=instance_id, initial_time=self._frame.time, configuration=config)
            except Exception as initialization_error:
                close = getattr(solver, "close", None)
                if callable(close):
                    try:
                        close()
                    except Exception as cleanup_error:
                        raise SolverRollbackError(
                            f"Solver {instance_id!r} initialization failed and cleanup also failed."
                        ) from initialization_error
                raise
            if self._project_scope_provider is None:
                close = getattr(solver, "close", None)
                if callable(close):
                    try:
                        close()
                    except Exception:
                        pass
                raise SolverProviderError("Application project scope authority is not configured.")
            try:
                scope = self._project_scope_provider()
            except Exception as exc:
                close = getattr(solver, "close", None)
                if callable(close):
                    try:
                        close()
                    except Exception:
                        pass
                raise SolverProviderError("Cannot create a solver outside an active project scope.") from exc
            if (
                not isinstance(scope, tuple)
                or len(scope) != 2
                or not isinstance(scope[0], str)
                or not scope[0].strip()
                or isinstance(scope[1], bool)
                or not isinstance(scope[1], int)
                or scope[1] < 1
            ):
                close = getattr(solver, "close", None)
                if callable(close):
                    try:
                        close()
                    except Exception:
                        pass
                raise SolverProviderError("Application returned an invalid solver project scope.")
            project_id, activation_generation = scope
            self._instances[instance_id] = _SolverInstance(
                instance_id, descriptor, selected_backend, solver, self._frame.time,
                project_id, activation_generation
            )

    def bind_initial_exchange_frame(self, frame: ElectricalExchangeFrame) -> None:
        """Bind a detached study/network snapshot before solver instances are created."""
        if not isinstance(frame, ElectricalExchangeFrame):
            raise TypeError("frame must be an ElectricalExchangeFrame.")
        with self._lock:
            if self._instances or self._frame.epoch != 0 or self._frame.time != 0.0:
                raise SolverProviderError("Initial exchange frame can only be bound before solver activation.")
            self._frame = frame

    def remove_solver(self, instance_id: str) -> None:
        with self._lock:
            instance = self._instances.get(instance_id)
            if instance is None:
                raise SolverProviderRegistrationError(f"Unknown solver instance {instance_id!r}.")
            close = getattr(instance.solver, "close", None)
            if callable(close):
                close()
            del self._instances[instance_id]
            retained = tuple(item for item in self._frame.exchanges if item.source_instance_id != instance_id)
            self._frame = self._frame.with_updates(epoch=self._frame.epoch + 1, exchanges=retained)
    
    def close(self) -> None:
        """Close all plugin solver instances and clear the composition when successful."""
        with self._lock:
            errors: list[tuple[str, Exception]] = []
            closed: list[str] = []
            for instance_id in sorted(self._instances, reverse=True):
                solver = self._instances[instance_id].solver
                close = getattr(solver, "close", None)
                if callable(close):
                    try:
                        close()
                    except Exception as error:
                        errors.append((instance_id, error))
                        continue
                closed.append(instance_id)
            for instance_id in closed:
                del self._instances[instance_id]
            if errors:
                detail = ", ".join(instance_id for instance_id, _ in errors)
                raise SolverProviderError(f"Solver shutdown failed for: {detail}.") from errors[0][1]
            self._frame = ElectricalExchangeFrame(epoch=0, time=0.0)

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

    def add_solver_for_request(
        self,
        *,
        instance_id: str,
        request: SolverRequest,
        configuration: Mapping[str, Any] | None = None,
    ) -> SolverResolution:
        """Resolve backend capabilities and instantiate the selected plugin solver."""
        resolution = self._registry.resolve(request)
        self.add_solver(
            instance_id=instance_id,
            provider_id=resolution.provider_id,
            backend=resolution.selected_backend,
            configuration=configuration,
        )
        # Record only after provider resolution and solver initialization have
        # both succeeded; a capability match alone is not execution evidence.
        if self._resolution_recorder is not None:
            self._resolution_recorder.record(instance_id=instance_id, resolution=resolution)
        return resolution

    def advance_to(
        self,
        target_time: float,
        *,
        network_solver: Callable[[ElectricalExchangeFrame], Mapping[str, complex]] | None = None,
        topology_revision: int | None = None,
    ) -> ElectricalExchangeFrame:
        if isinstance(target_time, bool) or not isinstance(target_time, (int, float)) or not isfinite(float(target_time)):
            raise ValueError("target_time must be finite.")
        if topology_revision is not None and (
            isinstance(topology_revision, bool) or not isinstance(topology_revision, int) or topology_revision < 0
        ):
            raise ValueError("topology_revision must be a non-negative integer when supplied.")
        with self._lock:
            if topology_revision is not None and self._frame.topology_revision is not None and topology_revision != self._frame.topology_revision:
                raise SolverSynchronizationError(
                    "Electrical topology revision changed; plugin terminal bindings must be rebuilt before advancing."
                )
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
                plugin_outputs: dict[str, dict[str, Any]] = {}
                for exchange in pending:
                    plugin_outputs.setdefault(exchange.source_instance_id, {})[exchange.channel] = exchange.payload
                committed = previous_frame.with_updates(
                    epoch=previous_frame.epoch + 1,
                    time=float(target_time),
                    exchanges=tuple(sorted(pending, key=lambda item: (item.source_instance_id, item.channel))),
                    plugin_outputs=plugin_outputs,
                )
                if network_solver is not None:
                    if not callable(network_solver):
                        raise TypeError("network_solver must be callable when supplied.")
                    solved_voltages = network_solver(committed)
                    committed = committed.with_updates(bus_voltages_pu=solved_voltages)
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
