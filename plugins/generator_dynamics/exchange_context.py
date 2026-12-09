"""Validated generator-side view of the committed electrical exchange frame.

The Application transports the frame without interpreting electrical meaning.
This plugin-owned context validates the project-specific bus identities,
phase sets, per-unit bases, frequency, power base, topology revision and current
sign convention before exposing the committed network inputs to a generator
network-stage callback. It does not calculate generator physics or injections.
"""
from __future__ import annotations

from collections.abc import Mapping
from math import isclose, isfinite
from types import MappingProxyType
from typing import Any

from core.application.solver_provider import ElectricalExchangeFrame


class GeneratorExchangeBindingError(ValueError):
    """Raised when an exchange frame cannot be bound to a generator study."""


def _positive_number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be numeric")
    result = float(value)
    if not isfinite(result) or result <= 0.0:
        raise ValueError(f"{name} must be positive and finite")
    return result


class GeneratorElectricalExchangeContext:
    """Study-scoped, rollbackable exchange-frame context for generator physics.

    The host constructs this object from the active project's canonical
    topology and base data, then passes it to the augmented adapter's network
    stage closure. The closure reads this context after the solver binds each
    committed frame. No bus/phase/base identity is inferred from labels.
    """

    def __init__(
        self,
        *,
        machine_bus_ids: Mapping[str, str],
        voltage_base_kv_by_bus: Mapping[str, float],
        current_base_a_by_bus: Mapping[str, float],
        phase_ids_by_bus: Mapping[str, tuple[str, ...]],
        power_base_mva: float,
        frequency_hz: float,
        topology_revision: int,
        numeric_tolerance: float = 1e-9,
    ) -> None:
        if not isinstance(machine_bus_ids, Mapping) or not machine_bus_ids:
            raise TypeError("machine_bus_ids must be a non-empty mapping")
        machines = {}
        for machine_id, bus_id in machine_bus_ids.items():
            if not isinstance(machine_id, str) or not machine_id.strip():
                raise ValueError("machine identities must be non-empty strings")
            if not isinstance(bus_id, str) or not bus_id.strip():
                raise ValueError("machine bus identities must be non-empty strings")
            normalized_machine = machine_id.strip()
            if normalized_machine in machines:
                raise ValueError("machine identities must be unique after normalization")
            machines[normalized_machine] = bus_id.strip()
        if not isinstance(voltage_base_kv_by_bus, Mapping) or not voltage_base_kv_by_bus:
            raise TypeError("voltage_base_kv_by_bus must be a non-empty mapping")
        if not isinstance(current_base_a_by_bus, Mapping) or not current_base_a_by_bus:
            raise TypeError("current_base_a_by_bus must be a non-empty mapping")
        if not isinstance(phase_ids_by_bus, Mapping) or not phase_ids_by_bus:
            raise TypeError("phase_ids_by_bus must be a non-empty mapping")

        def normalize_base_map(source: Mapping[str, float], name: str) -> dict[str, float]:
            result: dict[str, float] = {}
            for bus, value in source.items():
                if not isinstance(bus, str) or not bus.strip():
                    raise ValueError(f"{name} keys must be non-empty bus identities")
                normalized_bus = bus.strip()
                if normalized_bus in result:
                    raise ValueError(f"{name} keys must be unique after normalization")
                result[normalized_bus] = _positive_number(value, f"{name}[{normalized_bus}]")
            return result

        voltage_bases = normalize_base_map(voltage_base_kv_by_bus, "voltage_base_kv_by_bus")
        current_bases = normalize_base_map(current_base_a_by_bus, "current_base_a_by_bus")
        phases = {}
        for bus, values in phase_ids_by_bus.items():
            if not isinstance(bus, str) or not bus.strip():
                raise ValueError("phase bus identities must be non-empty strings")
            if isinstance(values, (str, bytes)):
                raise TypeError("phase IDs must be ordered collections")
            phase_ids = tuple(str(item).strip() for item in values)
            if not phase_ids or any(not item for item in phase_ids) or len(set(phase_ids)) != len(phase_ids):
                raise ValueError(f"phase IDs for bus {bus!r} must be unique and non-empty")
            phases[bus] = phase_ids

        required_buses = set(machines.values())
        if required_buses - set(voltage_bases) or required_buses - set(current_bases) or required_buses - set(phases):
            raise GeneratorExchangeBindingError(
                "every generator machine bus requires voltage/current bases and explicit phase identities"
            )
        if isinstance(topology_revision, bool) or not isinstance(topology_revision, int) or topology_revision < 0:
            raise ValueError("topology_revision must be a non-negative integer")
        tolerance = _positive_number(numeric_tolerance, "numeric_tolerance")

        self.machine_bus_ids = MappingProxyType(machines)
        self.voltage_base_kv_by_bus = MappingProxyType(voltage_bases)
        self.current_base_a_by_bus = MappingProxyType(current_bases)
        self.phase_ids_by_bus = MappingProxyType(phases)
        self.power_base_mva = _positive_number(power_base_mva, "power_base_mva")
        self.frequency_hz = _positive_number(frequency_hz, "frequency_hz")
        self.topology_revision = topology_revision
        self.numeric_tolerance = tolerance
        self._frame: ElectricalExchangeFrame | None = None

    @property
    def frame(self) -> ElectricalExchangeFrame | None:
        return self._frame

    def bind(self, frame: ElectricalExchangeFrame) -> None:
        """Validate and bind one committed frame; failed validation changes nothing."""
        if not isinstance(frame, ElectricalExchangeFrame):
            raise TypeError("frame must be an ElectricalExchangeFrame")
        if frame.topology_revision != self.topology_revision:
            raise GeneratorExchangeBindingError("exchange topology revision does not match generator study")
        if frame.current_sign_convention != "positive_into_network":
            raise GeneratorExchangeBindingError("unsupported current injection sign convention")
        if frame.power_base_mva is None or not isclose(
            frame.power_base_mva, self.power_base_mva, rel_tol=self.numeric_tolerance, abs_tol=0.0
        ):
            raise GeneratorExchangeBindingError("exchange power base does not match generator study base")
        if frame.frequency_hz is None or not isclose(
            frame.frequency_hz, self.frequency_hz, rel_tol=self.numeric_tolerance, abs_tol=0.0
        ):
            raise GeneratorExchangeBindingError("exchange frequency does not match generator study frequency")

        required_buses = set(self.machine_bus_ids.values())
        if required_buses - set(frame.bus_voltages_pu):
            raise GeneratorExchangeBindingError("exchange frame is missing a generator machine bus voltage")
        for bus in required_buses:
            voltage_base = frame.voltage_base_kv_by_bus.get(bus)
            current_base = frame.current_base_a_by_bus.get(bus)
            if voltage_base is None or not isclose(
                voltage_base, self.voltage_base_kv_by_bus[bus],
                rel_tol=self.numeric_tolerance, abs_tol=0.0
            ):
                raise GeneratorExchangeBindingError(f"voltage base mismatch for generator bus {bus!r}")
            if current_base is None or not isclose(
                current_base, self.current_base_a_by_bus[bus],
                rel_tol=self.numeric_tolerance, abs_tol=0.0
            ):
                raise GeneratorExchangeBindingError(f"current base mismatch for generator bus {bus!r}")
            if tuple(frame.phase_ids_by_bus.get(bus, ())) != self.phase_ids_by_bus[bus]:
                raise GeneratorExchangeBindingError(f"phase identity mismatch for generator bus {bus!r}")

        unknown_current_buses = set(frame.current_injections_pu) - set(self.current_base_a_by_bus)
        if unknown_current_buses:
            raise GeneratorExchangeBindingError(
                "exchange frame contains current injections for buses without configured current bases"
            )
        for bus in frame.current_injections_pu:
            if bus not in frame.phase_ids_by_bus or bus not in self.phase_ids_by_bus:
                raise GeneratorExchangeBindingError(
                    f"current injection bus {bus!r} has no configured phase identity"
                )
            if tuple(frame.phase_ids_by_bus[bus]) != self.phase_ids_by_bus[bus]:
                raise GeneratorExchangeBindingError(f"phase identity mismatch for current injection bus {bus!r}")
            if not isclose(
                frame.current_base_a_by_bus[bus], self.current_base_a_by_bus[bus],
                rel_tol=self.numeric_tolerance, abs_tol=0.0
            ):
                raise GeneratorExchangeBindingError(f"current base mismatch for current injection bus {bus!r}")
        self._frame = frame

    def checkpoint(self) -> ElectricalExchangeFrame | None:
        """Return the currently bound immutable frame for transactional rollback."""
        return self._frame

    def restore(self, checkpoint: Any) -> None:
        """Restore a previously bound frame or the unbound initial state."""
        if checkpoint is not None and not isinstance(checkpoint, ElectricalExchangeFrame):
            raise TypeError("exchange context checkpoint must be an ElectricalExchangeFrame or None")
        if checkpoint is not None:
            # Revalidate identity and bases before restoring external context.
            self.bind(checkpoint)
        else:
            self._frame = None

    def machine_terminal_voltage_pu(self, machine_id: str) -> complex:
        """Return the committed per-unit bus voltage for one exact machine identity."""
        if self._frame is None:
            raise RuntimeError("generator exchange context has no bound frame")
        try:
            bus_id = self.machine_bus_ids[machine_id]
            return self._frame.bus_voltages_pu[bus_id]
        except KeyError as exc:
            raise GeneratorExchangeBindingError(
                f"unknown machine or unbound bus voltage identity {machine_id!r}"
            ) from exc

    @property
    def current_injections_pu(self) -> Mapping[str, complex]:
        if self._frame is None:
            raise RuntimeError("generator exchange context has no bound frame")
        return self._frame.current_injections_pu


__all__ = ["GeneratorExchangeBindingError", "GeneratorElectricalExchangeContext"]
