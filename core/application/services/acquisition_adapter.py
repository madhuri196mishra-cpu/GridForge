"""Hardware-independent acquisition adapter contracts and channel health.

Concrete OPC UA, Modbus, fieldbus or DAQ drivers live outside this module.
Adapters return raw, timestamped readings and an attestation minted by the
configured trusted edge/security boundary; they never publish directly to Core.
"""
from __future__ import annotations

from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass
import hashlib
import json
import math
from types import MappingProxyType
from threading import RLock
from typing import Any, Callable, Protocol, runtime_checkable

from core.measurement.measurement_channel import (
    MeasurementQuality, MeasurementValidity,
)
from .measurement_channel_service import (
    MeasurementSampleAttestation,
    MeasurementSamplePublication,
    MeasurementFrameNotificationFailure,
)

def acquisition_payload_digest(raw_values: Mapping[str, float]) -> str:
    """SHA-256 digest of canonical named raw quantities signed by the edge envelope."""
    if not isinstance(raw_values, Mapping):
        raise TypeError("raw_values must be a mapping.")
    canonical: dict[str, float] = {}
    for name, value in raw_values.items():
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Raw quantity names must be non-empty strings.")
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(f"Raw quantity {name!r} must be finite.")
        canonical[name] = float(value)
    payload = json.dumps(canonical, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class AcquisitionReading:
    """One adapter result; raw values remain in their declared instrument units."""

    raw_values: Mapping[str, float]
    attestation: MeasurementSampleAttestation
    quality: MeasurementQuality
    available: bool
    diagnostic_code: str | None = None
    diagnostic_message: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.raw_values, Mapping):
            raise TypeError("raw_values must be a mapping of named raw quantities.")
        snapshot = dict(self.raw_values)
        object.__setattr__(self, "raw_values", MappingProxyType(snapshot))
        for name, value in snapshot.items():
            if not isinstance(name, str) or not name.strip():
                raise ValueError("Raw quantity names must be non-empty strings.")
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"Raw quantity {name!r} must be finite.")
        if not isinstance(self.quality, MeasurementQuality):
            raise TypeError("quality must be MeasurementQuality.")
        if not isinstance(self.available, bool):
            raise TypeError("available must be bool.")
        if self.available and not self.raw_values:
            raise ValueError("An available acquisition reading must contain raw quantities.")
        if not self.available and self.raw_values:
            raise ValueError("An unavailable reading must not carry substitute numeric values.")
        if (self.diagnostic_code is None) != (self.diagnostic_message is None):
            raise ValueError("Diagnostic code and message must be supplied together.")
        if self.diagnostic_code is not None:
            for field, value in (("diagnostic_code", self.diagnostic_code),
                                 ("diagnostic_message", self.diagnostic_message)):
                if not isinstance(value, str) or not value.strip() or value != value.strip():
                    raise ValueError(f"{field} must be a canonical non-empty string.")
        if not isinstance(self.attestation, MeasurementSampleAttestation):
            raise TypeError("attestation must be a MeasurementSampleAttestation from the trusted edge boundary.")
        if self.attestation.quality is not self.quality:
            raise ValueError("Reading quality must match its signed attestation.")
        if self.attestation.available is not self.available:
            raise ValueError("Reading availability must match its signed attestation.")
        if self.attestation.payload_digest != acquisition_payload_digest(self.raw_values):
            raise ValueError("Raw acquisition payload does not match the signed payload digest.")


@runtime_checkable
class AcquisitionAdapter(Protocol):
    """Protocol boundary for a hardware/protocol-specific acquisition driver."""

    @property
    def adapter_id(self) -> str: ...

    def acquire(self, profile: Any) -> AcquisitionReading:
        """Read one profile and return its authenticated edge reading."""
        ...


@dataclass(frozen=True, slots=True)
class AcquisitionDiagnostic:
    profile_id: str
    channel_id: str
    code: str
    message: str
    timestamp: float
    severity: str = "WARNING"

    def __post_init__(self) -> None:
        for name in ("profile_id", "channel_id", "code", "message"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip() or value != value.strip():
                raise ValueError(f"{name} must be a canonical non-empty string.")
        if self.severity not in ("INFO", "WARNING", "ERROR", "CRITICAL"):
            raise ValueError("Unsupported acquisition diagnostic severity.")
        if isinstance(self.timestamp, bool) or not isinstance(self.timestamp, (int, float)) or not math.isfinite(self.timestamp):
            raise ValueError("Diagnostic timestamp must be finite.")


@dataclass(frozen=True, slots=True)
class MeasurementChannelHealth:
    channel_id: str
    validity: MeasurementValidity
    quality: MeasurementQuality
    available: bool
    timestamp: float | None
    age_seconds: float | None
    stale_after_seconds: float | None


class AcquisitionHealthService:
    """Evaluate freshness on demand and retain bounded adapter diagnostics.

    No background timer is started. The Application scheduler/host calls
    evaluate_channels at its configured cadence using the trusted clock.
    """

    def __init__(self, measurement_channel_service: Any, *, clock: Any, diagnostic_limit: int = 500) -> None:
        if not callable(getattr(measurement_channel_service, "require", None)):
            raise TypeError("measurement_channel_service must expose require().")
        if not callable(clock):
            raise TypeError("clock must be callable.")
        if isinstance(diagnostic_limit, bool) or not isinstance(diagnostic_limit, int) or diagnostic_limit < 1:
            raise ValueError("diagnostic_limit must be a positive integer.")
        self._channels = measurement_channel_service
        self._clock = clock
        self._diagnostics: deque[AcquisitionDiagnostic] = deque(maxlen=diagnostic_limit)
        self._lock = RLock()

    def evaluate_channels(self) -> tuple[MeasurementChannelHealth, ...]:
        now = self._clock()
        if isinstance(now, bool) or not isinstance(now, (int, float)) or not math.isfinite(now):
            raise ValueError("Trusted acquisition health clock returned a non-finite timestamp.")
        channels = self._channels.channels
        result: list[MeasurementChannelHealth] = []
        for channel_id, channel in channels.items():
            timestamp = channel.timestamp
            age = None if timestamp is None else max(0.0, float(now) - float(timestamp))
            result.append(MeasurementChannelHealth(
                channel_id=channel_id,
                validity=channel.validity(current_time=float(now)),
                quality=channel.quality,
                available=channel.available,
                timestamp=timestamp,
                age_seconds=age,
                stale_after_seconds=channel.stale_after,
            ))
        return tuple(sorted(result, key=lambda item: item.channel_id))

    def record_diagnostic(
        self, *, profile_id: str, channel_id: str, code: str, message: str,
        severity: str = "WARNING",
    ) -> AcquisitionDiagnostic:
        now = self._clock()
        diagnostic = AcquisitionDiagnostic(
            profile_id=profile_id, channel_id=channel_id, code=code,
            message=message, timestamp=now, severity=severity,
        )
        # Do not invent or mutate a MeasurementChannel value when an adapter fails.
        with self._lock:
            self._diagnostics.append(diagnostic)
        return diagnostic

    @property
    def diagnostics(self) -> tuple[AcquisitionDiagnostic, ...]:
        with self._lock:
            return tuple(self._diagnostics)

    def clear_diagnostics(self, *, profile_id: str | None = None) -> None:
        with self._lock:
            if profile_id is None:
                self._diagnostics.clear()
            else:
                self._diagnostics = deque(
                    (item for item in self._diagnostics if item.profile_id != profile_id),
                    maxlen=self._diagnostics.maxlen,
                )



@dataclass(frozen=True, slots=True)
class AcquisitionCycleResult:
    profile_id: str
    channel_id: str
    published: bool
    diagnostic_code: str | None = None
    diagnostic_message: str | None = None


class AcquisitionRuntimeService:
    """Route signed adapter payloads through typed conversion and trusted ingress."""

    def __init__(
        self, *, registry: Any, analog_service: Any, temperature_service: Any,
        measurement_channel_service: Any, health_service: AcquisitionHealthService,
        sensor_resolver: Any | None = None,
        on_adapter_changed: Callable[[str, str, bool, str, int], None] | None = None,
    ) -> None:
        for name, value in (("registry", registry), ("analog_service", analog_service),
                            ("temperature_service", temperature_service),
                            ("measurement_channel_service", measurement_channel_service),
                            ("health_service", health_service)):
            if value is None:
                raise TypeError(f"{name} is required.")
        self._registry = registry
        self._analog = analog_service
        self._temperature = temperature_service
        self._channels = measurement_channel_service
        self._health = health_service
        self._sensor_resolver = sensor_resolver
        if on_adapter_changed is not None and not callable(on_adapter_changed):
            raise TypeError("on_adapter_changed must be callable or None.")
        self._on_adapter_changed = on_adapter_changed
        self._adapters: dict[str, tuple[str, int, AcquisitionAdapter]] = {}
        self._lock = RLock()

    def bind_sensor_resolver(self, resolver: Any) -> None:
        if not callable(resolver):
            raise TypeError("sensor resolver must be callable.")
        self._sensor_resolver = resolver

    def register_adapter(self, source_id: str, adapter: AcquisitionAdapter) -> None:
        if not isinstance(source_id, str) or not source_id.strip() or source_id != source_id.strip():
            raise ValueError("source_id must be a canonical non-empty string.")
        if not isinstance(adapter, AcquisitionAdapter):
            raise TypeError("adapter must implement adapter_id and acquire(profile).")
        adapter_id = adapter.adapter_id
        if not isinstance(adapter_id, str) or not adapter_id.strip() or adapter_id != adapter_id.strip():
            raise ValueError("adapter_id must be a canonical non-empty string.")
        project_id = self._registry.project_id
        generation = self._registry.activation_generation
        if not isinstance(project_id, str) or not project_id.strip() or generation < 1:
            raise RuntimeError("Acquisition adapter registration requires an active project generation.")
        source_profiles = tuple(
            profile for profile in self._registry.profiles.values()
            if profile.source_id == source_id
        )
        unqualified_profiles = tuple(
            profile.profile_id for profile in source_profiles
            if profile.profile_kind in {"RTD", "THERMOCOUPLE"} and profile.adapter_id is None
        )
        if unqualified_profiles:
            raise PermissionError(
                "Legacy sensor acquisition profile(s) require explicit adapter identity recommissioning: "
                + ", ".join(sorted(unqualified_profiles))
            )
        declared_profiles = tuple(
            profile for profile in source_profiles if profile.adapter_id is not None
        )
        mismatches = tuple(
            profile.profile_id for profile in declared_profiles
            if profile.adapter_id != adapter_id
        )
        if mismatches:
            raise ValueError(
                f"Adapter {adapter_id!r} does not match the declared adapter identity "
                f"for acquisition profile(s): {', '.join(sorted(mismatches))}."
            )
        with self._lock:
            self._adapters[source_id] = (project_id, generation, adapter)
        if self._on_adapter_changed is not None:
            self._on_adapter_changed(source_id, adapter_id, True, project_id, generation)

    def registered_adapter_id(self, source_id: str) -> str | None:
        """Return the registered adapter identity without exposing the adapter object."""
        if not isinstance(source_id, str) or not source_id.strip() or source_id != source_id.strip():
            raise ValueError("source_id must be a canonical non-empty string.")
        project_id = self._registry.project_id
        generation = self._registry.activation_generation
        with self._lock:
            entry = self._adapters.get(source_id)
            if entry is None or entry[0] != project_id or entry[1] != generation:
                return None
            return entry[2].adapter_id

    def unregister_adapter(self, source_id: str) -> None:
        with self._lock:
            entry = self._adapters.pop(source_id, None)
        if entry is not None and self._on_adapter_changed is not None:
            project_id, generation, adapter = entry
            self._on_adapter_changed(source_id, adapter.adapter_id, False, project_id, generation)

    def run_profile(self, profile_id: str) -> AcquisitionCycleResult:
        profile = self._registry.require(profile_id)
        channel_id = profile.channel_id
        try:
            project_id = self._registry.project_id
            generation = self._registry.activation_generation
            with self._lock:
                entry = self._adapters.get(profile.source_id)
            if (
                entry is None
                or entry[0] != project_id
                or entry[1] != generation
            ):
                raise LookupError(
                    f"No acquisition adapter registered for source {profile.source_id!r} "
                    "in the active project generation."
                )
            adapter = entry[2]
            reading = adapter.acquire(profile)
            if not isinstance(reading, AcquisitionReading):
                raise TypeError("Acquisition adapter must return AcquisitionReading.")
            attestation = reading.attestation
            if attestation.channel_id != profile.channel_id or attestation.producer_id != profile.source_id:
                raise PermissionError("Signed acquisition envelope does not match the profile source/channel identity.")
            if not reading.available:
                self._channels.publish_unavailable(
                    profile.channel_id, attestation=attestation, quality=reading.quality,
                )
                code = reading.diagnostic_code or "SOURCE_UNAVAILABLE"
                message = reading.diagnostic_message or "Acquisition source reported unavailable."
                self._health.record_diagnostic(
                    profile_id=profile.profile_id, channel_id=profile.channel_id,
                    code=code, message=message, severity="WARNING",
                )
                return AcquisitionCycleResult(profile.profile_id, profile.channel_id, True, code, message)
            if profile.profile_kind == "ANALOG":
                configuration = profile.configuration
                raw_key = configuration.input_id
                if set(reading.raw_values) != {raw_key}:
                    raise ValueError(f"ANALOG payload must contain exactly {raw_key!r}.")
                prepared = self._analog.prepare_registered(
                    registry=self._registry, profile_id=profile.profile_id,
                    raw_value=reading.raw_values[raw_key], quality=reading.quality,
                )
                self._analog.publish(prepared, attestation=attestation)
            elif profile.profile_kind == "RTD":
                if self._sensor_resolver is None:
                    raise RuntimeError("RTD/thermocouple acquisition requires an explicit Core sensor resolver.")
                if set(reading.raw_values) != {"resistance_ohm"}:
                    raise ValueError("RTD payload must contain exactly 'resistance_ohm'.")
                sensor = self._sensor_resolver(profile.configuration.sensor_id)
                prepared = self._temperature.prepare_registered_rtd(
                    registry=self._registry, profile_id=profile.profile_id, sensor=sensor,
                    resistance_ohm=reading.raw_values["resistance_ohm"], quality=reading.quality,
                )
                self._temperature.publish(prepared, attestation=attestation)
            elif profile.profile_kind == "THERMOCOUPLE":
                if self._sensor_resolver is None:
                    raise RuntimeError("RTD/thermocouple acquisition requires an explicit Core sensor resolver.")
                required = {"measured_emf_mv", "cold_junction_temperature_c"}
                if set(reading.raw_values) != required:
                    raise ValueError("Thermocouple payload must contain measured_emf_mv and cold_junction_temperature_c only.")
                sensor = self._sensor_resolver(profile.configuration.sensor_id)
                prepared = self._temperature.prepare_registered_thermocouple(
                    registry=self._registry, profile_id=profile.profile_id, sensor=sensor,
                    measured_emf_mv=reading.raw_values["measured_emf_mv"],
                    cold_junction_temperature_c=reading.raw_values["cold_junction_temperature_c"],
                    quality=reading.quality,
                )
                self._temperature.publish(prepared, attestation=attestation)
            else:
                raise ValueError(f"Unsupported acquisition profile kind {profile.profile_kind!r}.")
            if reading.diagnostic_code is not None:
                self._health.record_diagnostic(
                    profile_id=profile.profile_id, channel_id=profile.channel_id,
                    code=reading.diagnostic_code, message=reading.diagnostic_message or "Adapter diagnostic",
                    severity="WARNING",
                )
            return AcquisitionCycleResult(profile.profile_id, profile.channel_id, True)
        except Exception as exc:
            code = "ACQUISITION_CYCLE_FAILED"
            message = str(exc) or exc.__class__.__name__
            try:
                self._health.record_diagnostic(
                    profile_id=profile.profile_id, channel_id=profile.channel_id,
                    code=code, message=message, severity="ERROR",
                )
            except Exception:
                pass
            return AcquisitionCycleResult(profile.profile_id, channel_id, False, code, message)

    def run_all(self) -> tuple[AcquisitionCycleResult, ...]:
        """Acquire all configured profiles, then atomically publish each signed frame."""
        pending: dict[str, list[tuple[Any, MeasurementSamplePublication]]] = {}
        results: dict[str, AcquisitionCycleResult] = {}
        for profile_id in sorted(self._registry.profiles):
            profile = self._registry.require(profile_id)
            channel_id = profile.channel_id
            try:
                with self._lock:
                    adapter = self._adapters.get(profile.source_id)
                if adapter is None:
                    raise LookupError(f"No acquisition adapter registered for source {profile.source_id!r}.")
                reading = adapter.acquire(profile)
                if not isinstance(reading, AcquisitionReading):
                    raise TypeError("Acquisition adapter must return AcquisitionReading.")
                attestation = reading.attestation
                if attestation.channel_id != channel_id or attestation.producer_id != profile.source_id:
                    raise PermissionError("Signed acquisition envelope does not match the profile source/channel identity.")
                if attestation.acquisition_frame_id is None:
                    raise PermissionError("Atomic acquisition requires a signed acquisition_frame_id.")
                channel = self._channels.require(channel_id)
                if not reading.available:
                    if reading.quality not in (MeasurementQuality.UNKNOWN, MeasurementQuality.INVALID):
                        raise ValueError("Unavailable acquisition readings require UNKNOWN or INVALID quality.")
                    publication_value = channel.raw_value
                elif profile.profile_kind == "ANALOG":
                    configuration = profile.configuration
                    raw_key = configuration.input_id
                    if set(reading.raw_values) != {raw_key}:
                        raise ValueError(f"ANALOG payload must contain exactly {raw_key!r}.")
                    prepared = self._analog.prepare_registered(
                        registry=self._registry, profile_id=profile_id,
                        raw_value=reading.raw_values[raw_key], quality=reading.quality,
                    )
                    factor = channel.scale * channel.polarity
                    if not math.isfinite(factor) or abs(factor) < 1e-15:
                        raise ValueError("Target channel scale/polarity must have a finite non-zero product.")
                    publication_value = prepared.engineering_value / factor
                elif profile.profile_kind in ("RTD", "THERMOCOUPLE"):
                    if self._sensor_resolver is None:
                        raise RuntimeError("RTD/thermocouple acquisition requires an explicit Core sensor resolver.")
                    sensor = self._sensor_resolver(profile.configuration.sensor_id)
                    if profile.profile_kind == "RTD":
                        if set(reading.raw_values) != {"resistance_ohm"}:
                            raise ValueError("RTD payload must contain exactly 'resistance_ohm'.")
                        prepared = self._temperature.prepare_registered_rtd(
                            registry=self._registry, profile_id=profile_id, sensor=sensor,
                            resistance_ohm=reading.raw_values["resistance_ohm"], quality=reading.quality,
                        )
                    else:
                        required = {"measured_emf_mv", "cold_junction_temperature_c"}
                        if set(reading.raw_values) != required:
                            raise ValueError("Thermocouple payload must contain measured_emf_mv and cold_junction_temperature_c only.")
                        prepared = self._temperature.prepare_registered_thermocouple(
                            registry=self._registry, profile_id=profile_id, sensor=sensor,
                            measured_emf_mv=reading.raw_values["measured_emf_mv"],
                            cold_junction_temperature_c=reading.raw_values["cold_junction_temperature_c"],
                            quality=reading.quality,
                        )
                    factor = channel.scale * channel.polarity
                    if not math.isfinite(factor) or abs(factor) < 1e-15:
                        raise ValueError("Target channel scale/polarity must have a finite non-zero product.")
                    publication_value = prepared.engineering_value_c / factor
                else:
                    raise ValueError(f"Unsupported acquisition profile kind {profile.profile_kind!r}.")

                publication = MeasurementSamplePublication(
                    channel_id=channel_id, value=publication_value,
                    attestation=attestation, quality=reading.quality,
                    available=reading.available,
                )
                pending.setdefault(attestation.acquisition_frame_id, []).append((profile, publication))
                results[profile_id] = AcquisitionCycleResult(profile_id, channel_id, False)
                if reading.diagnostic_code is not None:
                    self._health.record_diagnostic(
                        profile_id=profile_id, channel_id=channel_id,
                        code=reading.diagnostic_code, message=reading.diagnostic_message or "Adapter diagnostic",
                        severity="WARNING",
                    )
            except Exception as exc:
                code = "ACQUISITION_CYCLE_FAILED"
                message = str(exc) or exc.__class__.__name__
                results[profile_id] = AcquisitionCycleResult(profile_id, channel_id, False, code, message)
                try:
                    self._health.record_diagnostic(
                        profile_id=profile_id, channel_id=channel_id,
                        code=code, message=message, severity="ERROR",
                    )
                except Exception:
                    pass

        for frame_id, entries in pending.items():
            try:
                notifications = self._channels.publish_samples(
                    tuple(publication for _, publication in entries),
                    acquisition_frame_id=frame_id,
                )
                failures = {
                    item.channel_id: item
                    for item in notifications
                    if isinstance(item, MeasurementFrameNotificationFailure)
                }
                for profile, _ in entries:
                    failure = failures.get(profile.channel_id)
                    results[profile.profile_id] = AcquisitionCycleResult(
                        profile.profile_id, profile.channel_id, True,
                        "PROTECTION_NOTIFICATION_FAILED" if failure else None,
                        failure.message if failure else None,
                    )
                    if failure is not None:
                        self._health.record_diagnostic(
                            profile_id=profile.profile_id, channel_id=profile.channel_id,
                            code="PROTECTION_NOTIFICATION_FAILED", message=failure.message,
                            severity="ERROR",
                        )
            except Exception as exc:
                code = "ACQUISITION_FRAME_COMMIT_FAILED"
                message = str(exc) or exc.__class__.__name__
                for profile, _ in entries:
                    results[profile.profile_id] = AcquisitionCycleResult(
                        profile.profile_id, profile.channel_id, False, code, message,
                    )
                    try:
                        self._health.record_diagnostic(
                            profile_id=profile.profile_id, channel_id=profile.channel_id,
                            code=code, message=message, severity="ERROR",
                        )
                    except Exception:
                        pass
        return tuple(results[profile_id] for profile_id in sorted(results))


__all__ = [
    "acquisition_payload_digest", "AcquisitionReading", "AcquisitionAdapter",
    "AcquisitionDiagnostic", "MeasurementChannelHealth", "AcquisitionHealthService",
    "AcquisitionCycleResult", "AcquisitionRuntimeService",
]
