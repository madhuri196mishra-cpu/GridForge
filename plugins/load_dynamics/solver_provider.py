"""CPU ZIP-demand solver provider for independently owned load dynamics.

The plugin evaluates its own ZIP demand and demand profile from the last
committed bus-voltage frame. It publishes positive-consumption P/Q envelopes;
it does not fabricate terminal-current injections or mutate Core equipment.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from math import acos, isclose, isfinite, tan
from types import MappingProxyType
from typing import Any

from core.application.solver_provider import (
    SOLVER_PROVIDER_CONTRACT_VERSION,
    ElectricalExchange,
    ElectricalExchangeFrame,
    MultiPluginSolverOrchestrator,
    SolverAdvanceResult,
    SolverBackend,
    SolverPlugin,
    SolverProviderDescriptor,
    SolverProviderRegistry,
)
from .catalog import LoadConnection, LoadDemandProfile, LoadFamily, LoadNameplate, ZIPLoadModel

LOAD_PLUGIN_ID = "gridforge.plugin.load_dynamics"
LOAD_SOLVER_PROVIDER_ID = "gridforge.plugin.load_dynamics.zip_demand"
LOAD_SOLVER_PROVIDER_VERSION = "0.1.0"
LOAD_SOLVER_BACKENDS = frozenset({SolverBackend.CPU})
ZIP_SUPPORTED_LOAD_FAMILIES = frozenset({LoadFamily.RESISTIVE, LoadFamily.LIGHTING})
ZIP_SUPPORTED_CONNECTIONS = frozenset({LoadConnection.THREE_PHASE_STAR, LoadConnection.THREE_PHASE_DELTA})


def _finite_number(value: Any, name: str, *, positive: bool = False, nonnegative: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be a real number")
    result = float(value)
    if not isfinite(result):
        raise ValueError(f"{name} must be finite")
    if positive and result <= 0.0:
        raise ValueError(f"{name} must be positive")
    if nonnegative and result < 0.0:
        raise ValueError(f"{name} must be non-negative")
    return result


class LoadZIPSolverPlugin(SolverPlugin):
    """Incremental, checkpointable ZIP load demand evaluator."""

    def __init__(self, backend: SolverBackend = SolverBackend.CPU) -> None:
        self.backend = SolverBackend(backend)
        if self.backend is not SolverBackend.CPU:
            raise ValueError("ZIP load provider currently supports CPU only")
        self._initialized = False
        self._instance_id: str | None = None
        self._load_id: str | None = None
        self._bus_id: str | None = None
        self._nameplate: LoadNameplate | None = None
        self._zip_model: ZIPLoadModel | None = None
        self._profile: LoadDemandProfile | None = None
        self._reactive_power_sign = "lagging"
        self._time = 0.0
        self._last_output: Mapping[str, Any] | None = None

    def initialize(
        self,
        *,
        instance_id: str,
        initial_time: float,
        configuration: Mapping[str, Any],
    ) -> None:
        if self._initialized:
            raise RuntimeError("ZIP load solver is already initialized")
        if not isinstance(instance_id, str) or not instance_id.strip():
            raise ValueError("instance_id must be a non-empty string")
        if not isinstance(configuration, Mapping):
            raise TypeError("load solver configuration must be a mapping")

        load_id = configuration.get("load_id", instance_id)
        bus_id = configuration.get("bus_id")
        nameplate = configuration.get("nameplate")
        zip_model = configuration.get("zip_model")
        profile = configuration.get("demand_profile")
        reactive_sign = configuration.get("reactive_power_sign", "lagging")
        if not isinstance(load_id, str) or not load_id.strip():
            raise ValueError("load_id must be a non-empty string")
        if not isinstance(bus_id, str) or not bus_id.strip():
            raise ValueError("bus_id must be an explicit canonical Bus identity")
        if not isinstance(nameplate, LoadNameplate):
            raise TypeError("nameplate must be a LoadNameplate")
        if nameplate.family not in ZIP_SUPPORTED_LOAD_FAMILIES:
            raise ValueError(
                "ZIP demand solver supports only explicitly modelled resistive and lighting loads; "
                f"{nameplate.family.value!r} requires its own numerical adapter"
            )
        if nameplate.connection not in ZIP_SUPPORTED_CONNECTIONS or nameplate.phase_count != 3:
            raise ValueError(
                "ZIP demand solver currently supports balanced three-phase star/delta connections only"
            )
        if not isinstance(zip_model, ZIPLoadModel):
            raise TypeError("zip_model must be a ZIPLoadModel")
        if profile is not None and not isinstance(profile, LoadDemandProfile):
            raise TypeError("demand_profile must be LoadDemandProfile or None")
        if not isinstance(reactive_sign, str) or reactive_sign not in {"lagging", "leading", "none"}:
            raise ValueError("reactive_power_sign must be 'lagging', 'leading', or 'none'")

        start = _finite_number(initial_time, "initial_time", nonnegative=True)
        self._instance_id = instance_id.strip()
        self._load_id = load_id.strip()
        self._bus_id = bus_id.strip()
        self._nameplate = nameplate
        self._zip_model = zip_model
        self._profile = profile
        self._reactive_power_sign = reactive_sign
        self._time = start
        self._last_output = None
        self._initialized = True

    def advance_to(
        self,
        *,
        target_time: float,
        exchanges: ElectricalExchangeFrame,
    ) -> SolverAdvanceResult:
        if not self._initialized or self._nameplate is None or self._zip_model is None:
            raise RuntimeError("ZIP load solver is not initialized")
        target = _finite_number(target_time, "target_time", nonnegative=True)
        if target <= self._time:
            raise ValueError("target_time must advance beyond the load solver clock")
        if not isinstance(exchanges, ElectricalExchangeFrame):
            raise TypeError("exchanges must be an ElectricalExchangeFrame")
        if exchanges.time != self._time:
            raise ValueError("load solver input frame does not match its accepted clock")
        if self._bus_id not in exchanges.bus_voltages_pu:
            raise ValueError(
                f"committed exchange frame has no voltage for load Bus {self._bus_id!r}"
            )
        voltage = abs(complex(exchanges.bus_voltages_pu[self._bus_id]))
        if not isfinite(voltage) or voltage <= 0.0:
            raise ValueError("load Bus voltage magnitude must be positive and finite")
        voltage_base = exchanges.voltage_base_kv_by_bus.get(self._bus_id)
        if voltage_base is None or not isclose(
            voltage_base, self._nameplate.rated_voltage_kv, rel_tol=1e-6, abs_tol=0.0
        ):
            raise ValueError("load Bus voltage base must explicitly match the load nameplate voltage")
        phase_ids = tuple(exchanges.phase_ids_by_bus.get(self._bus_id, ()))
        if not phase_ids:
            raise ValueError("load Bus requires explicit phase identities in the committed exchange frame")
        if len(phase_ids) != 3:
            raise ValueError("balanced three-phase ZIP demand requires exactly three explicit phase identities")

        active_multiplier, reactive_multiplier = (
            (1.0, 1.0)
            if self._profile is None
            else self._profile.multipliers(target)
        )
        p0_kw = self._nameplate.rated_active_power_kw * active_multiplier
        pf = self._nameplate.rated_power_factor
        q0_kvar = (
            0.0
            if self._reactive_power_sign == "none"
            else p0_kw * tan(acos(pf)) * reactive_multiplier
        )
        if self._reactive_power_sign == "leading":
            q0_kvar = -q0_kvar
        p_kw, q_kvar = self._zip_model.demand(
            p0_kw,
            abs(q0_kvar),
            voltage,
        )
        if q0_kvar < 0.0:
            q_kvar = -q_kvar

        payload = MappingProxyType({
            "load_id": self._load_id,
            "bus_id": self._bus_id,
            "model": "zip",
            "phase_aggregation": "balanced_three_phase_total",
            "sample_time_s": target,
            "input_frame_epoch": exchanges.epoch,
            "input_frame_time_s": exchanges.time,
            "voltage_magnitude_pu": voltage,
            "voltage_base_kv": voltage_base,
            "phase_ids": phase_ids,
            "active_multiplier": active_multiplier,
            "reactive_multiplier": reactive_multiplier,
            "active_demand_kw": p_kw,
            "reactive_demand_kvar": q_kvar,
            "power_sign_convention": "positive_consumption",
            "current_injection_published": False,
        })
        self._time = target
        self._last_output = payload
        return SolverAdvanceResult(
            time=target,
            exchanges=(
                ElectricalExchange(
                    source_instance_id=self._instance_id or "",
                    channel="load.zip_demand",
                    payload=payload,
                ),
            ),
        )

    def checkpoint(self) -> tuple[float, Mapping[str, Any] | None]:
        if not self._initialized:
            raise RuntimeError("cannot checkpoint an uninitialized ZIP load solver")
        return self._time, self._last_output

    def restore(self, checkpoint: Any) -> None:
        if not self._initialized:
            raise RuntimeError("cannot restore an uninitialized ZIP load solver")
        if not isinstance(checkpoint, tuple) or len(checkpoint) != 2:
            raise TypeError("load checkpoint must be (time, last_output)")
        time = _finite_number(checkpoint[0], "checkpoint time", nonnegative=True)
        output = checkpoint[1]
        if output is not None and not isinstance(output, Mapping):
            raise TypeError("checkpoint last_output must be a mapping or None")
        self._time = time
        self._last_output = None if output is None else MappingProxyType(dict(output))

    def close(self) -> None:
        self._initialized = False
        self._nameplate = None
        self._zip_model = None
        self._profile = None
        self._last_output = None


def create_load_zip_solver(backend: SolverBackend) -> SolverPlugin:
    """Create one independent CPU ZIP-load solver instance."""
    return LoadZIPSolverPlugin(backend)


def register_load_solver_provider(
    application: object,
    *,
    solver_factory: Callable[[SolverBackend], SolverPlugin] = create_load_zip_solver,
) -> Callable[[], None]:
    """Register the load plugin's CPU ZIP-demand provider with Application."""
    if not callable(solver_factory):
        raise TypeError("solver_factory must be callable")
    registry = getattr(application, "solver_provider_registry", None)
    orchestrator = getattr(application, "multi_plugin_solver_orchestrator", None)
    if not isinstance(registry, SolverProviderRegistry):
        raise TypeError("application must expose its SolverProviderRegistry")
    if not isinstance(orchestrator, MultiPluginSolverOrchestrator):
        raise TypeError("application must expose its MultiPluginSolverOrchestrator")

    descriptor = SolverProviderDescriptor(
        provider_id=LOAD_SOLVER_PROVIDER_ID,
        plugin_id=LOAD_PLUGIN_ID,
        provider_version=LOAD_SOLVER_PROVIDER_VERSION,
        contract_version=SOLVER_PROVIDER_CONTRACT_VERSION,
        supported_backends=(SolverBackend.CPU,),
        workloads=frozenset({"algebraic"}),
        precisions=frozenset({"float64"}),
        coupling_modes=frozenset({"partitioned"}),
    )

    def create_solver(backend: SolverBackend) -> SolverPlugin:
        if backend is not SolverBackend.CPU:
            raise ValueError("ZIP load provider currently supports CPU only")
        return solver_factory(backend)

    registry.register(descriptor, create_solver)

    def unregister() -> None:
        orchestrator.unregister_provider(
            LOAD_SOLVER_PROVIDER_ID,
            expected_factory=create_solver,
        )

    return unregister


__all__ = [
    "LOAD_PLUGIN_ID",
    "LOAD_SOLVER_PROVIDER_ID",
    "LOAD_SOLVER_PROVIDER_VERSION",
    "LOAD_SOLVER_BACKENDS",
    "ZIP_SUPPORTED_LOAD_FAMILIES",
    "ZIP_SUPPORTED_CONNECTIONS",
    "LoadZIPSolverPlugin",
    "create_load_zip_solver",
    "register_load_solver_provider",
]
