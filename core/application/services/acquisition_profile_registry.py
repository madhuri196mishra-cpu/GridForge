"""Project-scoped typed registry for declarative acquisition profiles.

The registry is Application-owned. It resolves persisted profile declarations
against the candidate project's physical Network and MeasurementChannels before
publishing a new active registry. Runtime drivers and producer attestations are
never stored here or persisted.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass
from threading import RLock
from typing import Any

from core.measurement.measurement_channel import MeasurementSignalType
from core.model.temperature_sensor import (
    RTD, RTDWiringConfiguration, Thermocouple, ThermocoupleType,
)
from .analog_acquisition_service import (
    AnalogCalibration, AnalogInputConfiguration, AnalogInputKind,
)
from .temperature_acquisition_service import (
    RTDAcquisitionConfiguration, TemperatureCalibration,
    ThermocoupleAcquisitionConfiguration,
)


@dataclass(frozen=True, slots=True)
class RegisteredAcquisitionProfile:
    profile_id: str
    profile_kind: str
    source_id: str
    channel_id: str
    configuration: AnalogInputConfiguration | RTDAcquisitionConfiguration | ThermocoupleAcquisitionConfiguration


class AcquisitionProfileRegistryError(ValueError):
    """Raised when project acquisition profiles cannot be safely activated."""


class AcquisitionProfileRegistry:
    """Atomically resolve and own typed acquisition configurations per project."""

    def __init__(self) -> None:
        self._lock = RLock()
        self._project_id: str | None = None
        self._profiles: dict[str, RegisteredAcquisitionProfile] = {}
        self._definitions: tuple[dict[str, Any], ...] = ()

    @property
    def project_id(self) -> str | None:
        with self._lock:
            return self._project_id

    @property
    def profiles(self) -> Mapping[str, RegisteredAcquisitionProfile]:
        with self._lock:
            return dict(self._profiles)

    def require(self, profile_id: str) -> RegisteredAcquisitionProfile:
        key = self._identity(profile_id, "profile_id")
        with self._lock:
            try:
                return self._profiles[key]
            except KeyError as exc:
                raise KeyError(f"ACQUISITION_PROFILE_NOT_FOUND: {key}") from exc

    def for_source(self, source_id: str) -> RegisteredAcquisitionProfile:
        key = self._identity(source_id, "source_id")
        with self._lock:
            matches = [item for item in self._profiles.values() if item.source_id == key]
        if len(matches) != 1:
            raise KeyError(f"Expected one active acquisition profile for source {key!r}; found {len(matches)}.")
        return matches[0]

    @property
    def definitions(self) -> tuple[Mapping[str, Any], ...]:
        """Return detached declarative records suitable for project persistence."""
        with self._lock:
            return tuple(deepcopy(item) for item in self._definitions)

    def serialize_definitions(self) -> tuple[dict[str, Any], ...]:
        """Return the active project's declarative acquisition profile inventory."""
        return tuple(dict(item) for item in self.definitions)

    def upsert_profile(
        self, profile: Mapping[str, Any], *, network: Any, channels: Mapping[str, Any],
    ) -> RegisteredAcquisitionProfile:
        """Create or replace one profile after validating the complete candidate set."""
        if not isinstance(profile, Mapping):
            raise TypeError("profile must be a declarative mapping.")
        with self._lock:
            project_id = self._project_id
            if project_id is None:
                raise AcquisitionProfileRegistryError("No active project; acquisition profiles cannot be authored.")
            profile_id = self._identity(profile.get("profile_id"), "profile_id")
            candidate = [deepcopy(item) for item in self._definitions if item.get("profile_id") != profile_id]
            candidate.append(deepcopy(dict(profile)))
            # RLock keeps the read/validate/replace sequence serializable across
            # concurrent authoring calls; activate commits only after full validation.
            self.activate(project_id=project_id, profiles=candidate, network=network, channels=channels)
            return self.require(profile_id)

    def remove_profile(
        self, profile_id: str, *, network: Any, channels: Mapping[str, Any],
    ) -> None:
        """Remove one profile after validating and atomically installing the remainder."""
        key = self._identity(profile_id, "profile_id")
        with self._lock:
            project_id = self._project_id
            if project_id is None:
                raise AcquisitionProfileRegistryError("No active project; acquisition profiles cannot be edited.")
            candidate = [deepcopy(item) for item in self._definitions if item["profile_id"] != key]
            if len(candidate) == len(self._definitions):
                raise KeyError(f"ACQUISITION_PROFILE_NOT_FOUND: {key}")
            self.activate(project_id=project_id, profiles=candidate, network=network, channels=channels)

    def deactivate(self) -> None:
        with self._lock:
            self._project_id = None
            self._profiles = {}
            self._definitions = ()

    def snapshot_state(self) -> tuple[Any, ...]:
        with self._lock:
            return (
                self._project_id, dict(self._profiles),
                tuple(deepcopy(item) for item in self._definitions),
            )

    def restore_state(self, state: tuple[Any, ...]) -> None:
        if not isinstance(state, tuple) or len(state) != 3 or not isinstance(state[1], Mapping):
            raise TypeError("Acquisition registry snapshot is invalid.")
        with self._lock:
            self._project_id = state[0]
            self._profiles = dict(state[1])
            self._definitions = tuple(deepcopy(item) for item in state[2])

    def activate(
        self, *, project_id: str | None, profiles: Sequence[Mapping[str, Any]],
        network: Any, channels: Mapping[str, Any],
    ) -> None:
        """Validate every typed profile before atomically replacing active state."""
        if not isinstance(project_id, str) or not project_id.strip():
            raise AcquisitionProfileRegistryError("A project identity is required to activate acquisition profiles.")
        if network is None or not callable(getattr(network, "get_by_identity", None)):
            raise TypeError("Candidate Network must expose get_by_identity().")
        if not isinstance(channels, Mapping):
            raise TypeError("Candidate MeasurementChannels must be a mapping.")
        candidate: dict[str, RegisteredAcquisitionProfile] = {}
        source_keys: set[tuple[str, str]] = set()
        for index, raw in enumerate(profiles):
            if not isinstance(raw, Mapping):
                raise AcquisitionProfileRegistryError(f"Profile {index} must be an object.")
            try:
                profile_id = self._identity(raw["profile_id"], "profile_id")
                kind = str(raw["profile_kind"]).strip().upper()
                source_id = self._identity(raw["source_id"], "source_id")
                channel_id = self._identity(raw["channel_id"], "channel_id")
                data = raw["configuration"]
                if not isinstance(data, Mapping):
                    raise TypeError("configuration must be an object.")
                if profile_id in candidate:
                    raise ValueError(f"Duplicate profile identity {profile_id!r}.")
                source_key = (kind, source_id)
                if source_key in source_keys:
                    raise ValueError(f"Duplicate {kind} profile for source {source_id!r}.")
                if channel_id not in channels:
                    raise ValueError(f"Profile {profile_id!r} references missing MeasurementChannel {channel_id!r}.")
                typed = self._build_typed(kind, source_id, data, network)
                self._validate_channel(kind, typed, channels[channel_id])
                candidate[profile_id] = RegisteredAcquisitionProfile(
                    profile_id, kind, source_id, channel_id, typed
                )
                source_keys.add(source_key)
            except (KeyError, TypeError, ValueError, AttributeError) as exc:
                raise AcquisitionProfileRegistryError(f"Invalid acquisition profile at index {index}: {exc}") from exc
        with self._lock:
            self._project_id = project_id.strip()
            self._profiles = candidate
            self._definitions = tuple(deepcopy(dict(item)) for item in profiles)

    @staticmethod
    def _identity(value: Any, field: str) -> str:
        if not isinstance(value, str) or not value.strip() or value != value.strip():
            raise ValueError(f"{field} must be a canonical non-empty string.")
        return value

    @staticmethod
    def _calibration(data: Any, *, temperature: bool) -> Any:
        if data is None:
            return None
        if not isinstance(data, Mapping):
            raise TypeError("calibration must be an object.")
        if temperature:
            return TemperatureCalibration(
                calibration_id=data["calibration_id"], revision=data["revision"],
                gain=data.get("gain", 1.0), offset_c=data.get("offset_c", 0.0),
                valid_min_c=data.get("valid_min_c", -273.15),
                valid_max_c=data.get("valid_max_c", 2000.0),
            )
        return AnalogCalibration(
            calibration_id=data["calibration_id"], revision=data["revision"],
            gain=data.get("gain", 1.0), offset=data.get("offset", 0.0),
            valid_min=data.get("valid_min", -1.0e12),
            valid_max=data.get("valid_max", 1.0e12),
        )

    @classmethod
    def _build_typed(cls, kind: str, source_id: str, data: Mapping[str, Any], network: Any) -> Any:
        if kind == "ANALOG":
            return AnalogInputConfiguration(
                input_id=source_id, kind=AnalogInputKind(data["kind"]),
                signal_type=MeasurementSignalType(data["signal_type"]),
                raw_unit=data["raw_unit"], engineering_unit=data["engineering_unit"],
                raw_min=data["raw_min"], raw_max=data["raw_max"],
                engineering_min=data["engineering_min"], engineering_max=data["engineering_max"],
                calibration=cls._calibration(data.get("calibration"), temperature=False),
                overrange_tolerance=data.get("overrange_tolerance", 0.0),
            )
        try:
            equipment = network.get_by_identity(source_id)
        except (KeyError, LookupError) as exc:
            raise ValueError(f"Physical sensor {source_id!r} is not present in the candidate Network.") from exc
        if kind == "RTD":
            if not isinstance(equipment, RTD):
                raise TypeError(f"Source {source_id!r} is not a Core RTD.")
            wiring = RTDWiringConfiguration(data["wiring"])
            if equipment.wiring_configuration is not wiring:
                raise ValueError(f"RTD profile wiring does not match Core sensor {source_id!r}.")
            return RTDAcquisitionConfiguration(
                sensor_id=source_id, wiring=wiring,
                nominal_resistance_ohm=data["nominal_resistance_ohm"],
                coefficient_a=data["coefficient_a"], coefficient_b=data["coefficient_b"],
                coefficient_c=data.get("coefficient_c", 0.0),
                lead_resistance_correction_ohm=data.get("lead_resistance_correction_ohm"),
                minimum_temperature_c=data.get("minimum_temperature_c", -200.0),
                maximum_temperature_c=data.get("maximum_temperature_c", 850.0),
                calibration=cls._calibration(data.get("calibration"), temperature=True),
            )
        if kind == "THERMOCOUPLE":
            if not isinstance(equipment, Thermocouple):
                raise TypeError(f"Source {source_id!r} is not a Core Thermocouple.")
            thermocouple_type = ThermocoupleType(data["thermocouple_type"])
            if equipment.thermocouple_type is not thermocouple_type:
                raise ValueError(f"Thermocouple profile type does not match Core sensor {source_id!r}.")
            return ThermocoupleAcquisitionConfiguration(
                sensor_id=source_id, thermocouple_type=thermocouple_type,
                emf_to_temperature_coefficients=tuple(data["emf_to_temperature_coefficients"]),
                temperature_to_emf_coefficients=tuple(data["temperature_to_emf_coefficients"]),
                calibration=cls._calibration(data.get("calibration"), temperature=True),
                minimum_temperature_c=data.get("minimum_temperature_c", -200.0),
                maximum_temperature_c=data.get("maximum_temperature_c", 1800.0),
            )
        raise ValueError(f"Unsupported profile kind {kind!r}.")

    @staticmethod
    def _validate_channel(kind: str, configuration: Any, channel: Any) -> None:
        if kind in {"RTD", "THERMOCOUPLE"}:
            if channel.signal_type is not MeasurementSignalType.TEMPERATURE:
                raise ValueError("RTD/thermocouple profiles require a TEMPERATURE MeasurementChannel.")
            if channel.unit not in ("degC", "°C", "C"):
                raise ValueError("RTD/thermocouple profiles currently require a Celsius MeasurementChannel.")
        else:
            if channel.signal_type is not configuration.signal_type:
                raise ValueError("Analog profile signal type does not match its MeasurementChannel.")
            if channel.unit != configuration.engineering_unit:
                raise ValueError("Analog profile engineering unit does not match its MeasurementChannel.")
