"""Study-owned transient runtime adapters."""

from __future__ import annotations

import numpy as np
from typing import Callable, Mapping

from core.model.conductor import ConductorThermalEnvironment

from core.solver.dynamics.multimachine import MultiMachineSystem

from .transient_event_state import TransientEventState
from .transient_network import TransientNetworkSolver


class TransientNetworkRuntime:
    """Expose the current detached event-state network through the DAE callback."""

    def __init__(self, event_state: TransientEventState, machine_system: MultiMachineSystem, *, thermal_environment: ConductorThermalEnvironment | None = None, base_mva: float | None = None, bus_voltage_bases_kv: Mapping[str, float] | None = None, current_injection_provider: Callable[[np.ndarray, float], Mapping[str, complex]] | None = None) -> None:
        if not isinstance(event_state, TransientEventState):
            raise TypeError("event_state must be TransientEventState.")
        if not isinstance(machine_system, MultiMachineSystem):
            raise TypeError("machine_system must be MultiMachineSystem.")
        self.event_state = event_state
        self.machine_system = machine_system
        if current_injection_provider is not None and not callable(current_injection_provider):
            raise TypeError("current_injection_provider must be callable or None.")
        self.current_injection_provider = current_injection_provider
        if thermal_environment is not None and not isinstance(thermal_environment, ConductorThermalEnvironment):
            raise TypeError('thermal_environment must be ConductorThermalEnvironment or None.')
        self.thermal_environment = thermal_environment
        self.base_mva = None if base_mva is None else float(base_mva)
        if self.base_mva is not None and (not np.isfinite(self.base_mva) or self.base_mva <= 0.0):
            raise ValueError('Transient runtime base_mva must be positive and finite.')
        self.bus_voltage_bases_kv = {str(k): float(v) for k, v in (bus_voltage_bases_kv or {}).items()}
        if any(not np.isfinite(v) or v <= 0.0 for v in self.bus_voltage_bases_kv.values()):
            raise ValueError('Transient runtime voltage bases must be positive and finite.')

    def solve(self, state: np.ndarray, time: float):
        detached = self.event_state.detached_view()
        injections = None
        if self.current_injection_provider is not None:
            # The provider is an Application composition seam. It returns
            # transient values only; this runtime never owns plugin state or
            # commits plugin side effects during an integrator stage.
            candidate_state = np.asarray(state, dtype=float).copy()
            candidate_state.setflags(write=False)
            injections = self.current_injection_provider(candidate_state, float(time))
        return TransientNetworkSolver(detached, self.machine_system).solve(
            state,
            time,
            current_injections_pu=injections,
        )

    def is_machine_connected(self, machine_id: str) -> bool:
        """Expose the same detached path state used by Norton-source assembly."""
        return self.event_state.is_machine_connected(machine_id)

    @property
    def provenance(self) -> dict[str, object]:
        snapshot = self.event_state.snapshot
        return {
            "project_id": snapshot.project_id,
            "activation_generation": snapshot.activation_generation,
            "source_revision": snapshot.source_revision,
            "topology_revision_at_start": snapshot.topology_revision,
            "conductor_thermal_environment": None if self.thermal_environment is None else {
                "ambient_temperature_c": self.thermal_environment.ambient_temperature_c,
                "convective_heat_transfer_w_m2_c": self.thermal_environment.convective_heat_transfer_w_m2_c,
                "solar_irradiance_w_m2": self.thermal_environment.solar_irradiance_w_m2,
            },
            "machine_connections": {
                machine_id: {
                    "switching_path": path,
                    "disconnected_rotor_policy": snapshot.machine_rotor_policies[machine_id],
                }
                for machine_id, path in sorted(snapshot.machine_connection_paths.items())
            },
            "initial_switch_states": dict(self.event_state.breaker_states),
            "switch_availability_states": dict(snapshot.switch_available_states),
            "switch_connections": dict(snapshot.switch_connections),
        }


__all__ = ["TransientNetworkRuntime"]
