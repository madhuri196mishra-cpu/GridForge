"""Application-owned orchestration for independently implemented electrical dynamics plugins.

The service coordinates lifecycle, a common simulation clock, immutable electrical
exchanges, and transactional multi-solver steps. It deliberately knows nothing
about generator, motor, or load equations and does not select a shared integrator.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
from types import MappingProxyType
from typing import Any, Callable, Mapping

from plugins.dynamics.solver_provider import (
    SolverProviderRegistry,
    SolverRequest,
    SolverResolution,
)


class DynamicsCompositionError(RuntimeError):
    """Base error for Application electrical-dynamics composition."""


class StaleTopologyError(DynamicsCompositionError):
    """Raised when a solver session is used after its topology binding changes."""


def _freeze_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return MappingProxyType({key: _freeze_value(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze_value(item) for item in value)
    if isinstance(value, (set, frozenset)):
        return frozenset(_freeze_value(item) for item in value)
    return value


def _immutable_mapping(value: Mapping[str, Any], name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise TypeError(f"{name} must be a mapping")
    prepared = {}
    for key, item in value.items():
        if not isinstance(key, str) or not key.strip():
            raise ValueError(f"{name} keys must be non-empty strings")
        prepared[key] = _freeze_value(item)
    return MappingProxyType(prepared)


@dataclass(frozen=True, slots=True)
class ElectricalExchange:
    """Neutral, immutable electrical boundary shared by dynamic plugins.

    Bus voltages and current injections use complex per-unit values, with
    positive current defined into the network. Optional bus phase identifiers,
    voltage/current bases, system MVA base and frequency make conversion context
    explicit. Plugin adapters remain responsible for native dq/phase conversion.
    """
    time_s: float
    bus_voltages_pu: Mapping[str, complex]
    current_injections_pu: Mapping[str, complex]
    channels: Mapping[str, Any]
    plugin_outputs: Mapping[str, Any]
    schema_version: int = 1
    voltage_base_kv_by_bus: Mapping[str, float] = field(default_factory=dict)
    current_base_a_by_bus: Mapping[str, float] = field(default_factory=dict)
    phase_ids_by_bus: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    power_base_mva: float | None = None
    frequency_hz: float | None = None
    current_sign_convention: str = "positive_into_network"

    def __post_init__(self) -> None:
        time_s = float(self.time_s)
        if not math.isfinite(time_s):
            raise ValueError("exchange time_s must be finite")
        object.__setattr__(self, "time_s", time_s)
        if self.schema_version != 1:
            raise ValueError("unsupported ElectricalExchange schema_version")
        if self.current_sign_convention != "positive_into_network":
            raise ValueError("current_sign_convention must be positive_into_network")
        for field_name in ("bus_voltages_pu", "current_injections_pu"):
            source = getattr(self, field_name)
            if not isinstance(source, Mapping):
                raise TypeError(f"{field_name} must be a mapping")
            values = {str(key): complex(value) for key, value in source.items()}
            if any(not (math.isfinite(value.real) and math.isfinite(value.imag)) for value in values.values()):
                raise ValueError(f"{field_name} values must be finite complex numbers")
            object.__setattr__(self, field_name, MappingProxyType(values))
        object.__setattr__(self, "channels", _immutable_mapping(self.channels, "channels"))
        object.__setattr__(self, "plugin_outputs", _immutable_mapping(self.plugin_outputs, "plugin_outputs"))
        for field_name in ("voltage_base_kv_by_bus", "current_base_a_by_bus"):
            bases = {str(key): float(value) for key, value in getattr(self, field_name).items()}
            if any(not math.isfinite(value) or value <= 0.0 for value in bases.values()):
                raise ValueError(f"{field_name} values must be positive and finite")
            object.__setattr__(self, field_name, MappingProxyType(bases))
        phases = {str(key): tuple(str(phase) for phase in values) for key, values in self.phase_ids_by_bus.items()}
        if any(not values or any(not phase for phase in values) for values in phases.values()):
            raise ValueError("phase_ids_by_bus must contain non-empty phase identifiers")
        object.__setattr__(self, "phase_ids_by_bus", MappingProxyType(phases))
        for field_name in ("power_base_mva", "frequency_hz"):
            value = getattr(self, field_name)
            if value is not None:
                numeric = float(value)
                if not math.isfinite(numeric) or numeric <= 0.0:
                    raise ValueError(f"{field_name} must be positive and finite when provided")
                object.__setattr__(self, field_name, numeric)

    def with_updates(
        self,
        *,
        bus_voltages_pu: Mapping[str, complex] | None = None,
        current_injections_pu: Mapping[str, complex] | None = None,
        plugin_outputs: Mapping[str, Any] | None = None,
    ) -> "ElectricalExchange":
        return ElectricalExchange(
            time_s=self.time_s,
            bus_voltages_pu=self.bus_voltages_pu if bus_voltages_pu is None else bus_voltages_pu,
            current_injections_pu=self.current_injections_pu if current_injections_pu is None else current_injections_pu,
            channels=self.channels,
            plugin_outputs=self.plugin_outputs if plugin_outputs is None else plugin_outputs,
            schema_version=self.schema_version,
            voltage_base_kv_by_bus=self.voltage_base_kv_by_bus,
            current_base_a_by_bus=self.current_base_a_by_bus,
            phase_ids_by_bus=self.phase_ids_by_bus,
            power_base_mva=self.power_base_mva,
            frequency_hz=self.frequency_hz,
            current_sign_convention=self.current_sign_convention,
        )


@dataclass(frozen=True, slots=True)
class PluginStepOutput:
    plugin_id: str
    solver_id: str
    backend: str
    values: Mapping[str, Any]

    def __post_init__(self) -> None:
        object.__setattr__(self, "values", _immutable_mapping(self.values, "solver output"))


@dataclass(frozen=True, slots=True)
class CompositionStepResult:
    start_time_s: float
    end_time_s: float
    topology_revision: int
    coupling_mode: str
    outputs: Mapping[str, PluginStepOutput]

    def __post_init__(self) -> None:
        object.__setattr__(self, "outputs", MappingProxyType(dict(self.outputs)))


@dataclass(slots=True)
class _SolverEntry:
    resolution: SolverResolution
    solver: Any
    configuration: Any


class ElectricalDynamicsComposition:
    """Application-owned multi-plugin solver lifecycle and step coordinator.

    Every plugin gets its own provider-created solver instance. Evaluation is a
    read-only stage; advancement is a mutating stage protected by checkpoints.
    A step is committed to the shared clock only after every plugin succeeds.
    """

    def __init__(self, registry: SolverProviderRegistry | None = None) -> None:
        self.registry = registry or SolverProviderRegistry()
        self._entries: dict[str, _SolverEntry] = {}
        self._clock_s: float | None = None
        self._topology_revision: int | None = None
        self._started = False
        self._invalidated = False
        self._coupling_mode: str | None = None

    @property
    def coupling_mode(self) -> str | None:
        return self._coupling_mode

    @property
    def clock_s(self) -> float | None:
        return self._clock_s

    @property
    def topology_revision(self) -> int | None:
        return self._topology_revision

    @property
    def plugin_ids(self) -> tuple[str, ...]:
        return tuple(sorted(self._entries))

    def configure(
        self,
        requests: Mapping[str, tuple[SolverRequest, Any]],
        *,
        start_time_s: float,
        topology_revision: int,
    ) -> Mapping[str, SolverResolution]:
        """Resolve and instantiate one independent solver for each plugin."""
        if self._started or self._entries:
            raise DynamicsCompositionError("composition is already configured; close it before reconfiguration")
        start = float(start_time_s)
        if not math.isfinite(start) or start < 0.0:
            raise ValueError("start_time_s must be finite and non-negative")
        if not isinstance(topology_revision, int) or topology_revision < 0:
            raise ValueError("topology_revision must be a non-negative integer")
        if not isinstance(requests, Mapping) or not requests:
            raise ValueError("requests must be a non-empty mapping")
        staged: dict[str, _SolverEntry] = {}
        solver_instance_ids: set[int] = set()
        selected_coupling_mode: str | None = None
        try:
            for plugin_id in sorted(requests):
                item = requests[plugin_id]
                if not isinstance(plugin_id, str) or not plugin_id.strip():
                    raise ValueError("plugin identifiers must be non-empty strings")
                if not isinstance(item, tuple) or len(item) != 2 or not isinstance(item[0], SolverRequest):
                    raise TypeError("each request entry must be (SolverRequest, configuration)")
                request, configuration = item
                if request.coupling_mode == "monolithic":
                    raise DynamicsCompositionError(
                        "monolithic coupling requires a shared residual/Jacobian contract; "
                        "this independent-solver orchestrator supports partitioned and co_simulation"
                    )
                if selected_coupling_mode is None:
                    selected_coupling_mode = request.coupling_mode
                elif request.coupling_mode != selected_coupling_mode:
                    raise DynamicsCompositionError("all plugin solvers in one composition must use the same coupling mode")
                if request.plugin_id != plugin_id:
                    raise ValueError("request plugin_id must match its composition mapping key")
                resolution = self.registry.resolve(request)
                solver = resolution.provider.create_solver(configuration)
                if solver is None:
                    raise DynamicsCompositionError(f"provider for {plugin_id!r} returned no solver")
                if id(solver) in solver_instance_ids:
                    raise DynamicsCompositionError("each plugin must receive an independent solver instance")
                solver_instance_ids.add(id(solver))
                staged[plugin_id] = _SolverEntry(resolution, solver, configuration)
                if not callable(getattr(solver, "initialize", None)) or not callable(getattr(solver, "evaluate", None)) or not callable(getattr(solver, "advance", None)):
                    raise TypeError(f"solver for {plugin_id!r} does not implement initialize/evaluate/advance")
                if not (resolution.descriptor.supports_checkpoint and resolution.descriptor.supports_rollback):
                    raise DynamicsCompositionError(
                        f"solver {plugin_id!r} must declare checkpoint and rollback support"
                    )
                if not callable(getattr(solver, "checkpoint", None)) or not callable(getattr(solver, "restore", None)):
                    raise DynamicsCompositionError(
                        f"solver {plugin_id!r} declares rollback but does not implement checkpoint()/restore()"
                    )
            for plugin_id in sorted(staged):
                entry = staged[plugin_id]
                entry.solver.initialize(entry.configuration)
        except Exception:
            for entry in reversed(list(staged.values())):
                close = getattr(entry.solver, "close", None)
                if callable(close):
                    try:
                        close()
                    except Exception:
                        pass
            raise
        self._entries = staged
        self._clock_s = start
        self._topology_revision = topology_revision
        self._started = True
        self._invalidated = False
        self._coupling_mode = selected_coupling_mode
        return MappingProxyType({key: value.resolution for key, value in staged.items()})

    def advance_step(
        self,
        exchange: ElectricalExchange,
        *,
        step_s: float,
        topology_revision: int,
        network_solver: Callable[[ElectricalExchange], Mapping[str, complex]] | None = None,
    ) -> CompositionStepResult:
        """Advance all plugin solvers atomically at one common clock interval."""
        if not self._started or self._clock_s is None:
            raise DynamicsCompositionError("composition has not been configured")
        if self._invalidated or topology_revision != self._topology_revision:
            self.invalidate_topology(topology_revision)
            raise StaleTopologyError("electrical topology changed; rebuild plugin terminal bindings and configure a new session")
        if not isinstance(exchange, ElectricalExchange):
            raise TypeError("exchange must be ElectricalExchange")
        step = float(step_s)
        if not math.isfinite(step) or step <= 0.0:
            raise ValueError("step_s must be finite and positive")
        if not math.isclose(exchange.time_s, self._clock_s, rel_tol=0.0, abs_tol=1e-12):
            raise DynamicsCompositionError("exchange time must equal the composition clock")
        end_time = self._clock_s + step

        # Evaluation may run different algorithms per plugin, but it is always
        # performed against the same immutable input snapshot and start time.
        evaluated: dict[str, Mapping[str, Any]] = {}
        for plugin_id in sorted(self._entries):
            entry = self._entries[plugin_id]
            result = entry.solver.evaluate(exchange, self._clock_s)
            if not isinstance(result, Mapping):
                raise TypeError(f"evaluate() for {plugin_id!r} must return a mapping")
            evaluated[plugin_id] = _immutable_mapping(result, f"{plugin_id} evaluation")

        # Publish namespaced peer outputs into a new immutable exchange. No
        # plugin can overwrite another plugin's namespace.
        peer_outputs = {plugin_id: evaluated[plugin_id] for plugin_id in sorted(evaluated)}
        # The reserved current_injections_pu output uses positive-into-network
        # complex per-unit values. Plugin adapters own conversion from their
        # native phase/dq conventions and declared equipment bases.
        combined_injections = dict(exchange.current_injections_pu)
        for plugin_id, values in evaluated.items():
            plugin_injections = values.get("current_injections_pu", {})
            if not isinstance(plugin_injections, Mapping):
                raise TypeError(f"{plugin_id!r} current_injections_pu output must be a mapping")
            for bus_id, current in plugin_injections.items():
                key = str(bus_id)
                value = complex(current)
                if not (math.isfinite(value.real) and math.isfinite(value.imag)):
                    raise ValueError(f"{plugin_id!r} produced a non-finite current injection")
                combined_injections[key] = combined_injections.get(key, 0j) + value

        staged_exchange = exchange.with_updates(
            current_injections_pu=combined_injections,
            plugin_outputs=peer_outputs,
        )
        if network_solver is not None:
            if not callable(network_solver):
                raise TypeError("network_solver must be callable or None")
            solved_voltages = network_solver(staged_exchange)
            if not isinstance(solved_voltages, Mapping):
                raise TypeError("network_solver must return a bus-voltage mapping")
            staged_exchange = staged_exchange.with_updates(bus_voltages_pu=solved_voltages)

        checkpoints: dict[str, Any] = {}
        for plugin_id, entry in self._entries.items():
            descriptor = entry.resolution.descriptor
            if not (descriptor.supports_checkpoint and descriptor.supports_rollback):
                raise DynamicsCompositionError(
                    f"solver {plugin_id!r} must declare checkpoint and rollback support for transactional stepping"
                )
            checkpoint = getattr(entry.solver, "checkpoint", None)
            restore = getattr(entry.solver, "restore", None)
            if not callable(checkpoint) or not callable(restore):
                raise DynamicsCompositionError(
                    f"solver {plugin_id!r} declares rollback but does not implement checkpoint()/restore()"
                )
            checkpoints[plugin_id] = checkpoint()

        advanced: dict[str, PluginStepOutput] = {}
        try:
            for plugin_id in sorted(self._entries):
                entry = self._entries[plugin_id]
                values = entry.solver.advance(staged_exchange, self._clock_s, step)
                if not isinstance(values, Mapping):
                    raise TypeError(f"advance() for {plugin_id!r} must return a mapping")
                advanced[plugin_id] = PluginStepOutput(
                    plugin_id=plugin_id,
                    solver_id=entry.resolution.descriptor.solver_id,
                    backend=entry.resolution.descriptor.backend,
                    values=values,
                )
        except Exception as error:
            rollback_errors = []
            for plugin_id in reversed(sorted(checkpoints)):
                try:
                    self._entries[plugin_id].solver.restore(checkpoints[plugin_id])
                except Exception as rollback_error:
                    rollback_errors.append((plugin_id, rollback_error))
            if rollback_errors:
                details = ", ".join(plugin_id for plugin_id, _ in rollback_errors)
                raise DynamicsCompositionError(
                    f"plugin step failed ({error!r}) and rollback failed for: {details}"
                ) from error
            raise

        result = CompositionStepResult(
            start_time_s=self._clock_s,
            end_time_s=end_time,
            topology_revision=self._topology_revision,
            coupling_mode=self._coupling_mode or "partitioned",
            outputs=advanced,
        )
        self._clock_s = end_time
        return result

    def invalidate_topology(self, new_revision: int) -> None:
        """Fail closed when topology changes; old terminal bindings cannot be reused."""
        if not isinstance(new_revision, int) or new_revision < 0:
            raise ValueError("new_revision must be a non-negative integer")
        if self._topology_revision is not None and new_revision != self._topology_revision:
            self._invalidated = True

    def close(self) -> None:
        """Close every independent solver and clear this study's runtime state."""
        errors = []
        for plugin_id in reversed(sorted(self._entries)):
            close = getattr(self._entries[plugin_id].solver, "close", None)
            if callable(close):
                try:
                    close()
                except Exception as error:
                    errors.append((plugin_id, error))
        self._entries.clear()
        self._clock_s = None
        self._topology_revision = None
        self._started = False
        self._invalidated = False
        self._coupling_mode = None
        if errors:
            raise DynamicsCompositionError(
                "solver close failed for: " + ", ".join(plugin_id for plugin_id, _ in errors)
            ) from errors[0][1]


__all__ = [
    "DynamicsCompositionError",
    "StaleTopologyError",
    "ElectricalExchange",
    "PluginStepOutput",
    "CompositionStepResult",
    "ElectricalDynamicsComposition",
]
