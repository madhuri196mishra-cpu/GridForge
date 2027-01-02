"""Project-scoped protection configuration and runtime composition state."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from functools import wraps
import hashlib
import json
import math
from threading import RLock
from types import MappingProxyType
from typing import Any, Mapping

from .protection_measurement_binding import ProtectionMeasurementBinding
from .residual_current import ResidualCurrentInputConfiguration
from core.network.topology_endpoint_reference import TopologyEndpointReference


def _synchronized(method):
    """Serialize aggregate reads/writes so snapshots cannot mix revisions."""
    @wraps(method)
    def guarded(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return guarded


def _freeze_value(value: Any) -> Any:
    """Recursively detach and freeze JSON-like configuration containers."""
    if isinstance(value, Mapping):
        return MappingProxyType({key: _freeze_value(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze_value(item) for item in value)
    return value


def _thaw_value(value: Any) -> Any:
    """Return detached plain containers suitable for persistence/serialization."""
    if isinstance(value, Mapping):
        return {key: _thaw_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_thaw_value(item) for item in value]
    return value


@dataclass(frozen=True, slots=True)
class ProtectionFunctionConfiguration:
    """Immutable project association for one configured protection function."""

    element_id: str
    relay_id: str
    function_code: str
    settings: Mapping[str, Any] = field(default_factory=dict)
    input_channel_ids: Mapping[str, str] = field(default_factory=dict)
    enabled: bool = True
    blocked: bool = False
    priority: int = 0
    name: str = ""
    metadata: Mapping[str, Any] = field(default_factory=dict)
    action_target_type: str | None = None
    action_target_id: str | None = None
    action_type: str | None = None
    residual_current_input: ResidualCurrentInputConfiguration | None = None

    def __post_init__(self) -> None:
        for field_name in ("element_id", "relay_id", "function_code"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} must be a non-empty string.")
            object.__setattr__(self, field_name, value.strip())
        object.__setattr__(self, "function_code", self.function_code.upper())
        if self.residual_current_input is not None and not isinstance(self.residual_current_input, ResidualCurrentInputConfiguration):
            raise TypeError("residual_current_input must be ResidualCurrentInputConfiguration or None.")
        if self.function_code in {"50N", "51N", "64"}:
            if self.residual_current_input is None:
                raise ValueError(f"ANSI {self.function_code} requires an explicit residual_current_input configuration.")
            if "residual_current" in self.input_channel_ids:
                raise ValueError("residual_current is a derived relay input, not a physical MeasurementChannel ID.")
            if self.function_code == "64" and self.input_channel_ids:
                raise ValueError("ANSI 64 uses only its explicit derived residual_current source configuration.")
        elif self.residual_current_input is not None:
            raise ValueError("Residual-current input configuration is valid only for ANSI 50N/51N/64 functions.")
        if not isinstance(self.enabled, bool):
            raise TypeError("enabled must be a boolean.")
        if not isinstance(self.blocked, bool):
            raise TypeError("blocked must be a boolean.")
        mapping_values = (self.action_target_type, self.action_target_id, self.action_type)
        if any(value is not None for value in mapping_values) and any(
            not isinstance(value, str) or not value.strip() for value in mapping_values
        ):
            raise ValueError("Protection action mapping requires target type, target ID, and action type together.")
        if all(value is not None for value in mapping_values):
            target_type = self.action_target_type.strip().lower()
            action_type = self.action_type.strip().lower()
            if target_type not in {"breaker", "switch", "disconnector", "fuse", "motor"}:
                raise ValueError(f"Unsupported protection action target type: {target_type!r}.")
            if action_type not in {"trip", "open", "close", "start", "stop", "blow", "reset", "put_in_service", "take_out_of_service"}:
                raise ValueError(f"Unsupported protection action type: {action_type!r}.")
            object.__setattr__(self, "action_target_type", target_type)
            object.__setattr__(self, "action_target_id", self.action_target_id.strip())
            object.__setattr__(self, "action_type", action_type)
        if isinstance(self.priority, bool) or not isinstance(self.priority, int):
            raise TypeError("priority must be an integer.")
        for field_name in ("settings", "input_channel_ids", "metadata"):
            value = getattr(self, field_name)
            if not isinstance(value, Mapping):
                raise TypeError(f"{field_name} must be a mapping.")
        def validate_setting_value(value: Any, path: str) -> None:
            if value is None or isinstance(value, (str, bool, int)):
                return
            if isinstance(value, float):
                if not math.isfinite(value):
                    raise ValueError(f"{path} must not contain NaN or infinity.")
                return
            if isinstance(value, Mapping):
                for nested_key, nested_value in value.items():
                    if not isinstance(nested_key, str) or not nested_key.strip():
                        raise ValueError(f"{path} mapping keys must be non-empty strings.")
                    validate_setting_value(nested_value, f"{path}.{nested_key}")
                return
            if isinstance(value, (list, tuple)):
                for index, nested_value in enumerate(value):
                    validate_setting_value(nested_value, f"{path}[{index}]")
                return
            raise TypeError(f"{path} contains unsupported setting value type: {type(value).__name__}.")

        for setting_name, setting_value in self.settings.items():
            if not isinstance(setting_name, str) or not setting_name.strip():
                raise ValueError("setting names must be non-empty strings.")
            validate_setting_value(setting_value, f"settings.{setting_name}")
        if self.function_code == "67":
            polarization = self.settings.get("directional_polarization")
            if polarization is not None:
                required = {
                    "schema", "current_phase", "voltage_phase_pair",
                    "characteristic", "forward_angle_deg", "operating_tolerance_deg",
                }
                if not isinstance(polarization, Mapping) or set(polarization) != required:
                    raise ValueError(
                        "ANSI 67 directional_polarization requires the complete schema-2 phase and characteristic contract."
                    )
                schema = polarization.get("schema")
                if isinstance(schema, bool) or not isinstance(schema, int) or schema != 2:
                    raise ValueError("ANSI 67 directional_polarization schema must be 2.")
                current_phase = polarization.get("current_phase")
                voltage_pair = polarization.get("voltage_phase_pair")
                characteristic = polarization.get("characteristic")
                if not all(isinstance(value, str) for value in (current_phase, voltage_pair, characteristic)):
                    raise TypeError("ANSI 67 phase identities and characteristic must be strings.")
                current_phase = current_phase.strip().upper()
                voltage_pair = voltage_pair.strip().upper()
                characteristic = characteristic.strip().upper()
                expected_pair = {"A": "BC", "B": "CA", "C": "AB"}.get(current_phase)
                if expected_pair is None or voltage_pair != expected_pair:
                    raise ValueError("ANSI 67 supports only the explicit cross-phase mappings A-BC, B-CA and C-AB.")
                if characteristic != "PHASE_ANGLE_COMPARATOR":
                    raise ValueError("Only the explicitly defined PHASE_ANGLE_COMPARATOR characteristic is supported.")
                forward_angle = polarization.get("forward_angle_deg")
                tolerance = polarization.get("operating_tolerance_deg")
                for name, value in (("forward_angle_deg", forward_angle), ("operating_tolerance_deg", tolerance)):
                    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
                        raise ValueError(f"ANSI 67 {name} must be a finite real number.")
                if not -180.0 <= float(forward_angle) < 180.0:
                    raise ValueError("ANSI 67 forward_angle_deg must be in [-180, 180).")
                if not 0.0 < float(tolerance) < 90.0:
                    raise ValueError("ANSI 67 operating_tolerance_deg must be greater than 0 and less than 90 degrees.")
                if set(self.input_channel_ids) != {"current", "voltage"}:
                    raise ValueError("Configured ANSI 67 polarization requires exactly current and voltage channel inputs.")
                object.__setattr__(self, "settings", _freeze_value({
                    **dict(self.settings),
                    "directional_polarization": {
                        "schema": 2,
                        "current_phase": current_phase,
                        "voltage_phase_pair": voltage_pair,
                        "characteristic": characteristic,
                        "forward_angle_deg": float(forward_angle),
                        "operating_tolerance_deg": float(tolerance),
                    },
                }))
        for input_name, channel_id in self.input_channel_ids.items():
            if not isinstance(input_name, str) or not input_name.strip():
                raise ValueError("input_channel_ids keys must be non-empty strings.")
            if not isinstance(channel_id, str) or not channel_id.strip():
                raise ValueError("input_channel_ids values must be non-empty strings.")
            if channel_id != channel_id.strip():
                raise ValueError("input channel IDs must not contain surrounding whitespace.")
        if self.function_code in {"50N", "51N"} and self.input_channel_ids:
            raise ValueError("ANSI 50N/51N accepts only the derived residual_current input; physical input_channel_ids must be empty.")
        for metadata_key in self.metadata:
            if not isinstance(metadata_key, str) or not metadata_key.strip():
                raise ValueError("metadata keys must be non-empty strings.")
        object.__setattr__(self, "settings", _freeze_value(self.settings))
        object.__setattr__(self, "input_channel_ids", MappingProxyType(dict(self.input_channel_ids)))
        object.__setattr__(self, "metadata", _freeze_value(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "element_id": self.element_id,
            "relay_id": self.relay_id,
            "function_code": self.function_code,
            "settings": _thaw_value(self.settings),
            "input_channel_ids": dict(self.input_channel_ids),
            "enabled": self.enabled,
            "blocked": self.blocked,
            "priority": self.priority,
            "name": self.name,
            "metadata": _thaw_value(self.metadata),
            "action_target_type": self.action_target_type,
            "action_target_id": self.action_target_id,
            "action_type": self.action_type,
            "residual_current_input": self.residual_current_input.to_dict() if self.residual_current_input is not None else None,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ProtectionFunctionConfiguration":
        if not isinstance(data, Mapping):
            raise TypeError("protection function configuration must be a mapping.")
        enabled = data.get("enabled", True)
        blocked = data.get("blocked", False)
        if not isinstance(enabled, bool):
            raise TypeError("enabled must be a boolean.")
        if not isinstance(blocked, bool):
            raise TypeError("blocked must be a boolean.")
        mapping_fields = ("settings", "input_channel_ids", "metadata")
        for field_name in mapping_fields:
            value = data.get(field_name)
            if value is not None and not isinstance(value, Mapping):
                raise TypeError(f"{field_name} must be a mapping.")
        return cls(
            element_id=data["element_id"], relay_id=data["relay_id"],
            function_code=data["function_code"], settings=dict(data.get("settings") or {}),
            input_channel_ids=dict(data.get("input_channel_ids") or {}), enabled=enabled,
            blocked=blocked, priority=data.get("priority", 0),
            name=str(data.get("name", "")), metadata=dict(data.get("metadata") or {}),
            action_target_type=data.get("action_target_type"),
            action_target_id=data.get("action_target_id"),
            action_type=data.get("action_type"),
            residual_current_input=(ResidualCurrentInputConfiguration.from_dict(data["residual_current_input"]) if data.get("residual_current_input") is not None else None),
        )


@dataclass(frozen=True, slots=True)
class DifferentialProtectionSchemeConfiguration:
    """Explicit differential-scheme membership, independent of CT placement."""

    scheme_id: str
    protection_element_id: str
    protected_object_type: str
    protected_object_id: str
    measurement_binding_ids: tuple[str, ...]
    current_directions: Mapping[str, str]
    phase_compensation_degrees: Mapping[str, float] = field(default_factory=dict)
    enabled: bool = True
    metadata: Mapping[str, Any] = field(default_factory=dict)
    differential_settings: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for name in ("scheme_id", "protection_element_id", "protected_object_type", "protected_object_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string.")
            object.__setattr__(self, name, value.strip())
        object.__setattr__(self, "protected_object_type", self.protected_object_type.lower())
        if self.protected_object_type not in {"bus", "transformer", "line", "generator", "motor", "reactor"}:
            raise ValueError("Differential scheme protected_object_type is unsupported.")
        if not isinstance(self.measurement_binding_ids, (tuple, list)):
            raise TypeError("measurement_binding_ids must be a tuple or list.")
        binding_ids = tuple(self.measurement_binding_ids)
        if len(binding_ids) < 2:
            raise ValueError("A differential scheme requires at least two explicitly configured CT measurement bindings.")
        if any(not isinstance(item, str) or not item.strip() for item in binding_ids):
            raise ValueError("Every differential measurement binding ID must be non-empty.")
        binding_ids = tuple(item.strip() for item in binding_ids)
        if len(set(binding_ids)) != len(binding_ids):
            raise ValueError("Differential scheme measurement binding IDs must be unique.")
        object.__setattr__(self, "measurement_binding_ids", binding_ids)
        if not isinstance(self.current_directions, Mapping):
            raise TypeError("current_directions must be a mapping.")
        if set(self.current_directions) != set(binding_ids):
            raise ValueError("Every differential CT measurement binding must have exactly one explicit current direction.")
        directions = {}
        for binding_id, direction in self.current_directions.items():
            normalized_direction = str(direction).strip().upper()
            if normalized_direction not in {"INTO_ZONE", "OUT_OF_ZONE"}:
                raise ValueError("Differential current direction must be INTO_ZONE or OUT_OF_ZONE.")
            directions[binding_id] = normalized_direction
        object.__setattr__(self, "current_directions", MappingProxyType(directions))
        if not isinstance(self.differential_settings, Mapping):
            raise TypeError("differential_settings must be a mapping.")
        settings = dict(self.differential_settings)
        if settings:
            required = {"pickup_current_a", "restraint_method", "slopes"}
            allowed = required | {"breakpoints_a", "high_set_pickup_a"}
            if not required.issubset(settings) or not set(settings).issubset(allowed):
                raise ValueError("Differential settings require pickup_current_a, restraint_method and slopes; unsupported keys are not allowed.")
            if settings["restraint_method"] not in {"HALF_SUM_MAGNITUDES", "SUM_MAGNITUDES", "MAX_MAGNITUDE"}:
                raise ValueError("Differential settings restraint_method is unsupported.")
            def finite_nonnegative(value: Any, name: str, *, positive: bool = False) -> float:
                if isinstance(value, bool):
                    raise TypeError(f"{name} must be numeric, not boolean.")
                try:
                    number = float(value)
                except (TypeError, ValueError) as exc:
                    raise TypeError(f"{name} must be numeric.") from exc
                if not math.isfinite(number) or number < 0.0 or (positive and number <= 0.0):
                    raise ValueError(f"{name} must be finite and {'positive' if positive else 'non-negative'}.")
                return number
            settings["pickup_current_a"] = finite_nonnegative(settings["pickup_current_a"], "pickup_current_a", positive=True)
            slopes = settings["slopes"]
            if not isinstance(slopes, (list, tuple)) or not slopes:
                raise ValueError("Differential settings require one or more slopes.")
            settings["slopes"] = tuple(finite_nonnegative(value, "slope") for value in slopes)
            breakpoints = settings.get("breakpoints_a", ())
            if not isinstance(breakpoints, (list, tuple)):
                raise TypeError("breakpoints_a must be a list or tuple.")
            settings["breakpoints_a"] = tuple(finite_nonnegative(value, "breakpoint", positive=True) for value in breakpoints)
            if len(settings["slopes"]) != len(settings["breakpoints_a"]) + 1:
                raise ValueError("Differential slope count must equal breakpoint count plus one.")
            if any(right <= left for left, right in zip(settings["breakpoints_a"], settings["breakpoints_a"][1:])):
                raise ValueError("Differential breakpoints must be strictly increasing.")
            if "high_set_pickup_a" in settings and settings["high_set_pickup_a"] is not None:
                settings["high_set_pickup_a"] = finite_nonnegative(settings["high_set_pickup_a"], "high_set_pickup_a", positive=True)
        object.__setattr__(self, "differential_settings", _freeze_value(settings))
        if not isinstance(self.enabled, bool):
            raise TypeError("enabled must be a boolean.")
        if not isinstance(self.phase_compensation_degrees, Mapping):
            raise TypeError("phase_compensation_degrees must be a mapping.")
        compensation = {}
        for binding_id, degrees in self.phase_compensation_degrees.items():
            if binding_id not in binding_ids:
                raise ValueError("Phase compensation may reference only a member measurement binding.")
            value = float(degrees)
            if not math.isfinite(value):
                raise ValueError("Phase compensation degrees must be finite.")
            compensation[binding_id] = value
        object.__setattr__(self, "phase_compensation_degrees", MappingProxyType(compensation))
        if not isinstance(self.metadata, Mapping):
            raise TypeError("metadata must be a mapping.")
        object.__setattr__(self, "metadata", _freeze_value(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "scheme_id": self.scheme_id,
            "protection_element_id": self.protection_element_id,
            "protected_object_type": self.protected_object_type,
            "protected_object_id": self.protected_object_id,
            "measurement_binding_ids": list(self.measurement_binding_ids),
            "current_directions": dict(self.current_directions),
            "differential_settings": _thaw_value(self.differential_settings),
            "phase_compensation_degrees": dict(self.phase_compensation_degrees),
            "enabled": self.enabled,
            "metadata": _thaw_value(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "DifferentialProtectionSchemeConfiguration":
        if not isinstance(data, Mapping):
            raise TypeError("differential protection scheme configuration must be a mapping.")
        return cls(
            scheme_id=data["scheme_id"],
            protection_element_id=data["protection_element_id"],
            protected_object_type=data["protected_object_type"],
            protected_object_id=data["protected_object_id"],
            measurement_binding_ids=tuple(data["measurement_binding_ids"]),
            current_directions=dict(data["current_directions"]),
            differential_settings=dict(data.get("differential_settings") or {}),
            phase_compensation_degrees=dict(data.get("phase_compensation_degrees") or {}),
            enabled=data.get("enabled", True),
            metadata=dict(data.get("metadata") or {}),
        )


@dataclass(frozen=True, slots=True)
class ProtectionZoneDirectionalGrading:
    """Evidence-backed primary/backup directional grading relationship."""
    primary_element_id: str
    backup_element_id: str
    direction: str
    scenario_id: str
    minimum_margin_s: float
    evaluated_margin_s: float
    evidence_id: str

    def __post_init__(self) -> None:
        for name in ("primary_element_id", "backup_element_id", "scenario_id", "evidence_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip() or value != value.strip():
                raise ValueError(f"{name} must be a canonical non-empty identity.")
        if self.primary_element_id == self.backup_element_id:
            raise ValueError("Primary and backup protection elements must be different.")
        direction = str(self.direction).strip().upper()
        if direction not in {"FORWARD", "REVERSE"}:
            raise ValueError("direction must be FORWARD or REVERSE.")
        object.__setattr__(self, "direction", direction)
        for name in ("minimum_margin_s", "evaluated_margin_s"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                raise ValueError(f"{name} must be finite and non-negative.")
            object.__setattr__(self, name, float(value))
        if self.evaluated_margin_s < self.minimum_margin_s:
            raise ValueError("Evaluated grading margin is below the required minimum.")

    def to_dict(self) -> dict[str, Any]:
        return {"primary_element_id": self.primary_element_id, "backup_element_id": self.backup_element_id,
                "direction": self.direction, "scenario_id": self.scenario_id,
                "minimum_margin_s": self.minimum_margin_s, "evaluated_margin_s": self.evaluated_margin_s,
                "evidence_id": self.evidence_id}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ProtectionZoneDirectionalGrading":
        if not isinstance(data, Mapping):
            raise TypeError("directional grading evidence must be a mapping.")
        return cls(**dict(data))


@dataclass(frozen=True, slots=True)
class ProtectionZoneTimeGrading:
    """Scenario-bound IEC/IEEE inverse-time primary/backup CTI evidence."""

    primary_element_id: str
    backup_element_id: str
    study_id: str
    project_id: str
    activation_generation: int
    scenario_id: str
    topology_revision: int
    required_cti_s: float
    evaluated_cti_s: float
    evidence_id: str

    def __post_init__(self) -> None:
        for name in ("primary_element_id", "backup_element_id", "study_id",
                     "project_id", "scenario_id", "evidence_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip() or value != value.strip():
                raise ValueError(f"{name} must be a canonical non-empty identity.")
        if self.primary_element_id == self.backup_element_id:
            raise ValueError("Primary and backup inverse-time functions must be different.")
        for name in ("activation_generation", "topology_revision"):
            value = getattr(self, name)
            minimum = 1 if name == "activation_generation" else 0
            if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
                raise ValueError(f"{name} must be an integer >= {minimum}.")
        for name in ("required_cti_s", "evaluated_cti_s"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                raise ValueError(f"{name} must be finite and non-negative.")
            object.__setattr__(self, name, float(value))
        if self.evaluated_cti_s < self.required_cti_s:
            raise ValueError("Evaluated CTI is below the required minimum.")

    def to_dict(self) -> dict[str, Any]:
        return {
            "primary_element_id": self.primary_element_id,
            "backup_element_id": self.backup_element_id,
            "study_id": self.study_id,
            "project_id": self.project_id,
            "activation_generation": self.activation_generation,
            "scenario_id": self.scenario_id,
            "topology_revision": self.topology_revision,
            "required_cti_s": self.required_cti_s,
            "evaluated_cti_s": self.evaluated_cti_s,
            "evidence_id": self.evidence_id,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ProtectionZoneTimeGrading":
        if not isinstance(data, Mapping):
            raise TypeError("time grading evidence must be a mapping.")
        return cls(**dict(data))


@dataclass(frozen=True, slots=True)
class ProtectionZoneDirectionalOperatingEvidence:
    """Scenario-bound ANSI 67 decision and its actual polarizing phasor proof."""
    element_id: str
    study_id: str
    project_id: str
    activation_generation: int
    scenario_id: str
    topology_revision: int
    direction: str
    current_phase: str
    voltage_phase_pair: str
    voltage_channel_id: str
    current_channel_id: str
    voltage_reference_basis_id: str
    current_reference_basis_id: str
    acquisition_frame_id: str
    sample_timestamp: float
    sample_timestamp_domain: str
    voltage_angle_deg: float
    current_angle_deg: float
    angle_difference_deg: float
    reference_difference_deg: float
    forward_angle_deg: float
    operating_tolerance_deg: float
    current_magnitude_a: float
    pickup: bool
    operate: bool
    trip_request: bool
    blocked: bool
    valid: bool
    evidence_id: str

    def __post_init__(self) -> None:
        for name in ("element_id", "study_id", "project_id", "scenario_id", "voltage_channel_id", "current_channel_id",
                     "voltage_reference_basis_id", "current_reference_basis_id", "acquisition_frame_id",
                     "sample_timestamp_domain", "evidence_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip() or value != value.strip():
                raise ValueError(f"{name} must be a canonical non-empty identity.")
        if isinstance(self.activation_generation, bool) or not isinstance(self.activation_generation, int) or self.activation_generation < 1:
            raise ValueError("activation_generation must be a positive integer.")
        if isinstance(self.topology_revision, bool) or not isinstance(self.topology_revision, int) or self.topology_revision < 0:
            raise ValueError("topology_revision must be a non-negative integer.")
        direction = str(self.direction).strip().upper()
        if direction not in {"FORWARD", "REVERSE", "INDETERMINATE"}:
            raise ValueError("ANSI 67 operating direction must be FORWARD, REVERSE or INDETERMINATE.")
        object.__setattr__(self, "direction", direction)
        phase = str(self.current_phase).strip().upper()
        pair = str(self.voltage_phase_pair).strip().upper()
        if pair != {"A": "BC", "B": "CA", "C": "AB"}.get(phase):
            raise ValueError("ANSI 67 evidence requires the canonical A-BC, B-CA or C-AB polarizing pair.")
        object.__setattr__(self, "current_phase", phase)
        object.__setattr__(self, "voltage_phase_pair", pair)
        if self.voltage_reference_basis_id == self.current_reference_basis_id:
            raise ValueError("ANSI 67 voltage and current reference bases must be distinct.")
        for name in ("sample_timestamp", "voltage_angle_deg", "current_angle_deg", "angle_difference_deg",
                     "reference_difference_deg", "forward_angle_deg", "operating_tolerance_deg", "current_magnitude_a"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
                raise ValueError(f"{name} must be finite numeric evidence.")
            object.__setattr__(self, name, float(value))
        if self.sample_timestamp < 0 or self.current_magnitude_a <= 0:
            raise ValueError("ANSI 67 sample time and current magnitude must be non-negative/positive.")
        if not -180.0 <= self.forward_angle_deg < 180.0 or not 0.0 < self.operating_tolerance_deg < 90.0:
            raise ValueError("ANSI 67 characteristic angle/tolerance is outside the supported range.")
        if any(not isinstance(getattr(self, name), bool) for name in ("pickup", "operate", "trip_request", "blocked", "valid")):
            raise TypeError("ANSI 67 decision states must be booleans.")
        if not self.valid or self.blocked:
            raise ValueError("Commissionable ANSI 67 evidence requires a valid, unblocked directional evaluation.")
        if self.direction == "FORWARD" and self.pickup and not (self.operate and self.trip_request):
            raise ValueError("Forward ANSI 67 pickup must preserve the actual operate/trip decision.")
        if (not self.pickup or self.direction != "FORWARD") and (self.operate or self.trip_request):
            raise ValueError("ANSI 67 cannot assert operation/trip without forward direction and current pickup.")

    @classmethod
    def from_decision(cls, *, decision: Any, study_id: str, project_id: str, activation_generation: int, scenario_id: str, topology_revision: int) -> "ProtectionZoneDirectionalOperatingEvidence":
        if decision is None or str(getattr(decision, "function_code", "")).strip().upper() != "67":
            raise ValueError("ANSI 67 operating evidence requires an actual directional ProtectionDecision.")
        metadata = getattr(decision, "metadata", None)
        if not isinstance(metadata, Mapping):
            raise ValueError("ANSI 67 ProtectionDecision has no immutable operating metadata.")
        if (
            metadata.get("project_id") != project_id
            or metadata.get("activation_generation") != activation_generation
            or metadata.get("scenario_id") != scenario_id
            or metadata.get("scenario_topology_revision") != topology_revision
        ):
            raise ValueError("ANSI 67 decision project/activation/scenario/topology provenance does not match the Protection Study.")
        if metadata.get("sample_timestamp_domain") != "PROTECTION_STUDY_SCENARIO":
            raise ValueError("ANSI 67 commissioning evidence must originate from a sealed calculated Protection Study scenario.")
        required = {
            "direction", "current_phase", "voltage_phase_pair", "voltage_channel_id", "current_channel_id",
            "voltage_reference_basis_id", "current_reference_basis_id", "acquisition_frame_id", "sample_timestamp",
            "sample_timestamp_domain", "voltage_angle", "current_angle", "angle_difference", "reference_difference",
            "forward_angle", "tolerance", "current_magnitude", "pickup",
        }
        missing = required - set(metadata)
        if missing:
            raise ValueError(f"ANSI 67 decision lacks required operating/polarization evidence: {sorted(missing)!r}.")
        return cls(
            element_id=str(decision.element_id), study_id=study_id, project_id=project_id,
            activation_generation=activation_generation, scenario_id=scenario_id, topology_revision=topology_revision,
            direction=metadata["direction"], current_phase=metadata["current_phase"],
            voltage_phase_pair=metadata["voltage_phase_pair"], voltage_channel_id=metadata["voltage_channel_id"],
            current_channel_id=metadata["current_channel_id"],
            voltage_reference_basis_id=metadata["voltage_reference_basis_id"],
            current_reference_basis_id=metadata["current_reference_basis_id"],
            acquisition_frame_id=metadata["acquisition_frame_id"], sample_timestamp=metadata["sample_timestamp"],
            sample_timestamp_domain=metadata["sample_timestamp_domain"], voltage_angle_deg=metadata["voltage_angle"],
            current_angle_deg=metadata["current_angle"], angle_difference_deg=metadata["angle_difference"],
            reference_difference_deg=metadata["reference_difference"], forward_angle_deg=metadata["forward_angle"],
            operating_tolerance_deg=metadata["tolerance"], current_magnitude_a=metadata["current_magnitude"],
            pickup=bool(metadata["pickup"]), operate=bool(decision.operate), trip_request=bool(decision.trip_request),
            blocked=bool(decision.blocked), valid=bool(decision.valid),
            evidence_id=f"ansi67:{study_id}:{scenario_id}:{decision.element_id}",
        )

    def to_dict(self) -> dict[str, Any]:
        return {name: getattr(self, name) for name in self.__dataclass_fields__}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ProtectionZoneDirectionalOperatingEvidence":
        if not isinstance(data, Mapping):
            raise TypeError("ANSI 67 directional operating evidence must be a mapping.")
        return cls(**dict(data))


@dataclass(frozen=True, slots=True)
class BreakerInterruptingDutyEvidence:
    """Scenario-bound breaker duty derived from exact terminal conductor currents."""
    breaker_id: str
    study_id: str
    scenario_id: str
    topology_revision: int
    voltage_kv: float
    fault_current_ka_rms: float
    interrupting_rating_ka_rms: float
    rating_basis: str
    evidence_id: str
    terminal_role: str = ""
    conductor_ids: Mapping[str, str] = field(default_factory=dict)
    phase_currents_ka_rms: Mapping[str, float] = field(default_factory=dict)
    project_id: str = ""
    activation_generation: int = 0

    def __post_init__(self) -> None:
        for name in ("breaker_id", "study_id", "scenario_id", "evidence_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip() or value != value.strip():
                raise ValueError(f"{name} must be a canonical non-empty identity.")
        if isinstance(self.topology_revision, bool) or not isinstance(self.topology_revision, int) or self.topology_revision < 0:
            raise ValueError("topology_revision must be a non-negative integer.")
        basis = str(self.rating_basis).strip().upper()
        if basis != "SYMMETRICAL_RMS":
            raise ValueError("rating_basis must be SYMMETRICAL_RMS.")
        object.__setattr__(self, "rating_basis", basis)
        for name in ("voltage_kv", "fault_current_ka_rms", "interrupting_rating_ka_rms"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be finite and positive.")
            object.__setattr__(self, name, float(value))
        if self.project_id and (not isinstance(self.project_id, str) or not self.project_id.strip() or self.project_id != self.project_id.strip()):
            raise ValueError("project_id must be canonical text when supplied.")
        if isinstance(self.activation_generation, bool) or not isinstance(self.activation_generation, int) or self.activation_generation < 0:
            raise ValueError("activation_generation must be a non-negative integer.")
        if self.fault_current_ka_rms > self.interrupting_rating_ka_rms:
            raise ValueError("Breaker interrupting rating is below declared fault duty.")
        role = str(self.terminal_role).strip()
        if role and role not in {"FROM", "TO"}:
            raise ValueError("terminal_role must be FROM or TO.")
        object.__setattr__(self, "terminal_role", role)
        if not isinstance(self.conductor_ids, Mapping) or not isinstance(self.phase_currents_ka_rms, Mapping):
            raise TypeError("conductor_ids and phase_currents_ka_rms must be mappings.")
        conductor_ids = {str(k).upper(): str(v) for k, v in self.conductor_ids.items()}
        phase_currents = {str(k).upper(): float(v) for k, v in self.phase_currents_ka_rms.items()}
        if conductor_ids or phase_currents:
            if set(conductor_ids) != {"A", "B", "C"} or set(phase_currents) != {"A", "B", "C"}:
                raise ValueError("Study-derived breaker duty requires exact A/B/C conductor identities and currents.")
            if any(not value.strip() for value in conductor_ids.values()) or len(set(conductor_ids.values())) != 3:
                raise ValueError("Breaker conductor identities must be non-empty and unique.")
            if any(not math.isfinite(value) or value <= 0 for value in phase_currents.values()):
                raise ValueError("Phase RMS currents must be finite and positive.")
            if not role:
                raise ValueError("Study-derived breaker duty requires an exact terminal role.")
            if not math.isclose(max(phase_currents.values()), self.fault_current_ka_rms, rel_tol=1e-9, abs_tol=1e-12):
                raise ValueError("Declared breaker duty must equal the maximum phase RMS current.")
        object.__setattr__(self, "conductor_ids", MappingProxyType(conductor_ids))
        object.__setattr__(self, "phase_currents_ka_rms", MappingProxyType(phase_currents))

    @property
    def study_derived(self) -> bool:
        return (
            self.terminal_role in {"FROM", "TO"}
            and set(self.conductor_ids) == {"A", "B", "C"}
            and set(self.phase_currents_ka_rms) == {"A", "B", "C"}
            and bool(self.project_id)
            and self.activation_generation > 0
        )

    @classmethod
    def from_fault_scenario(
        cls, *, breaker_id: str, terminal_role: str, conductor_ids: Mapping[str, str],
        study_result: Any, scenario: Any, interrupting_rating_ka_rms: float,
        voltage_kv: float,
    ) -> "BreakerInterruptingDutyEvidence":
        """Derive three-phase symmetrical RMS duty from exact solver conductor records."""
        from math import sqrt
        from core.solver.short_circuit.result import ContributionStatus

        if study_result is None or scenario is None:
            raise ValueError("A current Protection Study and fault scenario are required.")
        result = getattr(scenario, "short_circuit_result", None)
        if result is None or not result.success:
            raise ValueError("Breaker duty requires a successful short-circuit scenario.")
        if result.conductor_current_status in {ContributionStatus.UNAVAILABLE, ContributionStatus.FAILED}:
            raise ValueError("Breaker duty requires available, non-failed phase-domain conductor-current records; exact A/B/C Breaker terminal coverage is checked below.")
        if not any(item.scenario_id == scenario.scenario_id for item in getattr(study_result, "fault_scenarios", ())):
            raise ValueError("Fault scenario does not belong to the supplied Protection Study.")
        if result.provenance.get("project_id") != study_result.project_id or result.provenance.get("activation_generation") != study_result.activation_generation or result.provenance.get("topology_revision") != study_result.topology_revision:
            raise ValueError("Short-circuit result provenance does not match its Protection Study.")
        if result.provenance.get("calculation_domain") != "PHASE_DOMAIN":
            raise ValueError("Breaker duty requires phase-domain conductor-current evidence.")
        role = str(terminal_role).strip()
        if role not in {"FROM", "TO"}:
            raise ValueError("terminal_role must be the exact Breaker FROM or TO role.")
        normalized_ids = {str(k).upper(): str(v) for k, v in dict(conductor_ids).items()}
        if set(normalized_ids) != {"A", "B", "C"} or len(set(normalized_ids.values())) != 3:
            raise ValueError("Exact A/B/C conductor IDs are required.")
        phase_currents: dict[str, float] = {}
        bases: set[tuple[float, float]] = set()
        for phase in ("A", "B", "C"):
            record = result.get_conductor_current(
                equipment_id=breaker_id, terminal_role=role, conductor_id=normalized_ids[phase]
            )
            if record.equipment_type.casefold() != "breaker" or record.phase_or_sequence != phase:
                raise ValueError("Conductor record does not match the exact Breaker and phase identity.")
            if record.topology_revision != study_result.topology_revision or record.current_units != "per_unit":
                raise ValueError("Conductor record is stale or has an unsupported current basis.")
            if record.reference_direction != "INTO_EQUIPMENT":
                raise ValueError("Breaker conductor current must use the canonical INTO_EQUIPMENT reference direction.")
            provenance = record.provenance
            if (
                provenance.get("domain") != "PHASE_DOMAIN"
                or provenance.get("project_id") != study_result.project_id
                or provenance.get("activation_generation") != study_result.activation_generation
                or provenance.get("topology_revision") != study_result.topology_revision
                or not isinstance(provenance.get("physical_node_id"), str)
                or not isinstance(provenance.get("internal_path_connection_id"), str)
                or provenance.get("current_origin") not in {
                    "BREAKER_INTERNAL_PATH_CONSTRAINT", "BREAKER_INTERNAL_PATH_IMPEDANCE"
                }
                or not str(provenance.get("internal_path_source_reference", "")).startswith(
                    f"BREAKER-INTERNAL:{breaker_id}:"
                )
            ):
                raise ValueError("Breaker conductor record lacks exact project, activation, topology and internal-pole path provenance.")
            bases.add((record.base_mva, record.voltage_base_kv))
            current_base_a = record.base_mva * 1.0e6 / (sqrt(3.0) * record.voltage_base_kv * 1.0e3)
            phase_currents[phase] = abs(record.current) * current_base_a / 1000.0
        if len(bases) != 1:
            raise ValueError("Breaker phase conductor records do not share one consistent MVA/kV base.")
        base_voltage = next(iter(bases))[1]
        if float(voltage_kv) + max(1.0e-6, abs(base_voltage) * 1.0e-6) < base_voltage:
            raise ValueError("Live Breaker voltage rating is below the canonical Bus nominal voltage base used for duty conversion.")
        duty = max(phase_currents.values())
        if duty <= 0 or duty > float(interrupting_rating_ka_rms):
            raise ValueError("Derived symmetrical RMS breaker duty is invalid or exceeds the live rating.")
        study_id = str(study_result.study_id)
        scenario_id = str(scenario.scenario_id)
        evidence_id = f"sc-duty:{study_id}:{scenario_id}:{breaker_id}:{role}"
        return cls(
            breaker_id=breaker_id, study_id=study_id, scenario_id=scenario_id,
            topology_revision=study_result.topology_revision, voltage_kv=float(voltage_kv),
            fault_current_ka_rms=duty, interrupting_rating_ka_rms=float(interrupting_rating_ka_rms),
            rating_basis="SYMMETRICAL_RMS", evidence_id=evidence_id, terminal_role=role,
            conductor_ids=normalized_ids, phase_currents_ka_rms=phase_currents,
            project_id=str(study_result.project_id),
            activation_generation=int(study_result.activation_generation),
        )

    def to_dict(self) -> dict[str, Any]:
        return {"breaker_id": self.breaker_id, "study_id": self.study_id, "scenario_id": self.scenario_id,
                "topology_revision": self.topology_revision, "voltage_kv": self.voltage_kv,
                "fault_current_ka_rms": self.fault_current_ka_rms,
                "interrupting_rating_ka_rms": self.interrupting_rating_ka_rms,
                "rating_basis": self.rating_basis, "evidence_id": self.evidence_id,
                "terminal_role": self.terminal_role, "conductor_ids": dict(self.conductor_ids),
                "phase_currents_ka_rms": dict(self.phase_currents_ka_rms),
                "project_id": self.project_id, "activation_generation": self.activation_generation}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "BreakerInterruptingDutyEvidence":
        if not isinstance(data, Mapping):
            raise TypeError("breaker duty evidence must be a mapping.")
        return cls(**dict(data))


@dataclass(frozen=True, slots=True)
class ProtectionZoneConfiguration:
    """Project-scoped protection boundary and its explicit relay/measurement membership."""

    zone_id: str
    project_id: str
    protected_object_type: str
    protected_object_id: str
    relay_ids: tuple[str, ...]
    protection_element_ids: tuple[str, ...]
    measurement_binding_ids: tuple[str, ...]
    topology_revision: int
    trip_target_ids: tuple[str, ...] = ()
    feeder_root_endpoint: TopologyEndpointReference | None = None
    expected_ct_sequence_ids: tuple[str, ...] = ()
    directional_grading: tuple[ProtectionZoneDirectionalGrading, ...] = ()
    breaker_duty_evidence: tuple[BreakerInterruptingDutyEvidence, ...] = ()
    enabled: bool = False
    commissioned: bool = False
    metadata: Mapping[str, Any] = field(default_factory=dict)
    # Appended after the legacy positional fields to preserve constructor compatibility.
    directional_operating_evidence: tuple[ProtectionZoneDirectionalOperatingEvidence, ...] = ()
    time_grading: tuple[ProtectionZoneTimeGrading, ...] = ()

    def __post_init__(self) -> None:
        for name in ("zone_id", "project_id", "protected_object_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip() or value != value.strip():
                raise ValueError(f"{name} must be a canonical non-empty string.")
        object_type = str(self.protected_object_type).strip().lower()
        if not object_type or object_type != self.protected_object_type:
            raise ValueError("protected_object_type must be canonical lowercase text.")
        object.__setattr__(self, "protected_object_type", object_type)
        for name in ("relay_ids", "protection_element_ids", "measurement_binding_ids", "trip_target_ids"):
            values = tuple(getattr(self, name))
            if any(not isinstance(value, str) or not value.strip() or value != value.strip() for value in values):
                raise ValueError(f"{name} must contain canonical non-empty identities.")
            if len(set(values)) != len(values):
                raise ValueError(f"{name} cannot contain duplicate identities.")
            object.__setattr__(self, name, values)
        if self.feeder_root_endpoint is not None and not isinstance(self.feeder_root_endpoint, TopologyEndpointReference):
            raise TypeError("feeder_root_endpoint must be a TopologyEndpointReference or None.")
        sequence = tuple(self.expected_ct_sequence_ids)
        if any(not isinstance(value, str) or not value.strip() or value != value.strip() for value in sequence):
            raise ValueError("expected_ct_sequence_ids must contain canonical identities.")
        if len(sequence) != len(set(sequence)):
            raise ValueError("expected_ct_sequence_ids cannot contain duplicates.")
        object.__setattr__(self, "expected_ct_sequence_ids", sequence)
        grading = tuple(self.directional_grading)
        if any(not isinstance(item, ProtectionZoneDirectionalGrading) for item in grading):
            raise TypeError("directional_grading must contain ProtectionZoneDirectionalGrading records.")
        if len({(item.primary_element_id, item.backup_element_id, item.scenario_id) for item in grading}) != len(grading):
            raise ValueError("directional_grading cannot contain duplicate relationships.")
        object.__setattr__(self, "directional_grading", grading)
        operating = tuple(self.directional_operating_evidence)
        if any(not isinstance(item, ProtectionZoneDirectionalOperatingEvidence) for item in operating):
            raise TypeError("directional_operating_evidence must contain ProtectionZoneDirectionalOperatingEvidence records.")
        if len({(item.element_id, item.scenario_id) for item in operating}) != len(operating):
            raise ValueError("directional_operating_evidence cannot contain duplicate element/scenario records.")
        object.__setattr__(self, "directional_operating_evidence", operating)
        time_grading = tuple(self.time_grading)
        if any(not isinstance(item, ProtectionZoneTimeGrading) for item in time_grading):
            raise TypeError("time_grading must contain ProtectionZoneTimeGrading records.")
        if len({(item.primary_element_id, item.backup_element_id, item.scenario_id) for item in time_grading}) != len(time_grading):
            raise ValueError("time_grading cannot contain duplicate primary/backup/scenario relationships.")
        object.__setattr__(self, "time_grading", time_grading)
        duty = tuple(self.breaker_duty_evidence)
        if any(not isinstance(item, BreakerInterruptingDutyEvidence) for item in duty):
            raise TypeError("breaker_duty_evidence must contain BreakerInterruptingDutyEvidence records.")
        if len({(item.breaker_id, item.scenario_id) for item in duty}) != len(duty):
            raise ValueError("breaker_duty_evidence cannot contain duplicate breaker/scenario records.")
        object.__setattr__(self, "breaker_duty_evidence", duty)
        if self.commissioned and (self.feeder_root_endpoint is None or not sequence or not grading or not operating or not duty):
            raise ValueError("A commissioned protection zone requires feeder root, ordered CTs, directional grading, actual ANSI 67 operating evidence and breaker duty evidence.")
        if not self.relay_ids or not self.protection_element_ids:
            raise ValueError("A protection zone requires at least one relay and one configured protection element.")
        if isinstance(self.topology_revision, bool) or not isinstance(self.topology_revision, int) or self.topology_revision < 0:
            raise ValueError("topology_revision must be a non-negative integer.")
        if not isinstance(self.enabled, bool) or not isinstance(self.commissioned, bool):
            raise TypeError("enabled and commissioned must be booleans.")
        if self.commissioned and not self.measurement_binding_ids:
            raise ValueError("A protection zone cannot be commissioned without measurement boundary bindings.")
        if self.enabled and not self.commissioned:
            raise ValueError("A protection zone cannot be enabled before commissioning.")
        if not isinstance(self.metadata, Mapping):
            raise TypeError("metadata must be a mapping.")
        detached = _thaw_value(self.metadata)
        try:
            json.dumps(detached, sort_keys=True, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Protection zone metadata must be finite JSON data: {exc}") from exc
        object.__setattr__(self, "metadata", _freeze_value(detached))

    def to_dict(self) -> dict[str, Any]:
        return {
            "zone_id": self.zone_id,
            "project_id": self.project_id,
            "protected_object_type": self.protected_object_type,
            "protected_object_id": self.protected_object_id,
            "relay_ids": list(self.relay_ids),
            "protection_element_ids": list(self.protection_element_ids),
            "measurement_binding_ids": list(self.measurement_binding_ids),
            "topology_revision": self.topology_revision,
            "trip_target_ids": list(self.trip_target_ids),
            "feeder_root_endpoint": dict(self.feeder_root_endpoint.to_mapping()) if self.feeder_root_endpoint is not None else None,
            "expected_ct_sequence_ids": list(self.expected_ct_sequence_ids),
            "directional_grading": [item.to_dict() for item in self.directional_grading],
            "directional_operating_evidence": [item.to_dict() for item in self.directional_operating_evidence],
            "time_grading": [item.to_dict() for item in self.time_grading],
            "breaker_duty_evidence": [item.to_dict() for item in self.breaker_duty_evidence],
            "enabled": self.enabled,
            "commissioned": self.commissioned,
            "metadata": _thaw_value(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ProtectionZoneConfiguration":
        if not isinstance(data, Mapping):
            raise TypeError("protection zone configuration must be a mapping.")
        return cls(
            zone_id=data["zone_id"],
            project_id=data["project_id"],
            protected_object_type=data["protected_object_type"],
            protected_object_id=data["protected_object_id"],
            relay_ids=tuple(data.get("relay_ids", ())),
            protection_element_ids=tuple(data.get("protection_element_ids", ())),
            measurement_binding_ids=tuple(data.get("measurement_binding_ids", ())),
            topology_revision=data["topology_revision"],
            trip_target_ids=tuple(data.get("trip_target_ids", ())),
            feeder_root_endpoint=(TopologyEndpointReference.from_mapping(data["feeder_root_endpoint"]) if data.get("feeder_root_endpoint") is not None else None),
            expected_ct_sequence_ids=tuple(data.get("expected_ct_sequence_ids", ())),
            directional_grading=tuple(ProtectionZoneDirectionalGrading.from_dict(item) for item in data.get("directional_grading", ())),
            directional_operating_evidence=tuple(ProtectionZoneDirectionalOperatingEvidence.from_dict(item) for item in data.get("directional_operating_evidence", ())),
            time_grading=tuple(ProtectionZoneTimeGrading.from_dict(item) for item in data.get("time_grading", ())),
            breaker_duty_evidence=tuple(BreakerInterruptingDutyEvidence.from_dict(item) for item in data.get("breaker_duty_evidence", ())),
            enabled=data.get("enabled", False),
            commissioned=data.get("commissioned", False),
            metadata=dict(data.get("metadata") or {}),
        )


@dataclass(frozen=True, slots=True)
class ProtectionProjectConfigurationSnapshot:
    """Detached, immutable persistence snapshot for one project activation."""

    project_id: str
    activation_generation: int
    revision: int
    content_identity: str
    _payload: Mapping[str, Any] = field(repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.project_id, str) or not self.project_id.strip():
            raise ValueError("snapshot project_id must be a non-empty string.")
        if isinstance(self.activation_generation, bool) or not isinstance(self.activation_generation, int) or self.activation_generation < 0:
            raise ValueError("snapshot activation_generation must be a non-negative integer.")
        if isinstance(self.revision, bool) or not isinstance(self.revision, int) or self.revision < 0:
            raise ValueError("snapshot revision must be a non-negative integer.")
        if not isinstance(self.content_identity, str) or not self.content_identity.strip():
            raise ValueError("snapshot content_identity must be a non-empty string.")
        if not isinstance(self._payload, Mapping):
            raise TypeError("snapshot payload must be a mapping.")
        payload = _thaw_value(self._payload)
        if payload.get("project_id") != self.project_id:
            raise ValueError("snapshot payload project_id does not match snapshot identity.")
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        expected = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        if expected != self.content_identity:
            raise ValueError("snapshot content_identity does not match its payload.")
        object.__setattr__(self, "_payload", _freeze_value(payload))

    def to_dict(self) -> dict[str, Any]:
        """Return a detached canonical payload for persistence."""
        return _thaw_value(self._payload)


class ProtectionProjectConfiguration:
    """Project-owned configuration aggregate; it owns no physical equipment."""

    def __init__(self, project_id: str) -> None:
        if not isinstance(project_id, str) or not project_id.strip():
            raise ValueError("project_id must be a non-empty string.")
        self._project_id = project_id.strip()
        self._lock = RLock()
        self._elements: dict[str, ProtectionFunctionConfiguration] = {}
        self._bindings: dict[str, ProtectionMeasurementBinding] = {}
        self._differential_schemes: dict[str, DifferentialProtectionSchemeConfiguration] = {}
        self._zones: dict[str, ProtectionZoneConfiguration] = {}
        self._synchronism_check_configuration: Mapping[str, Any] | None = None
        self._revision = 0

    @property
    def project_id(self) -> str:
        return self._project_id

    @property
    def revision(self) -> int:
        """Monotonic in-memory content revision; undo/rollback also advances it."""
        with self._lock:
            return self._revision

    def _mark_changed(self) -> None:
        self._revision += 1

    @_synchronized
    def create_snapshot(self, activation_generation: int) -> ProtectionProjectConfigurationSnapshot:
        """Capture detached canonical content with project and activation provenance."""
        payload = self.to_dict()
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        identity = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        return ProtectionProjectConfigurationSnapshot(
            project_id=self.project_id,
            activation_generation=activation_generation,
            revision=self.revision,
            content_identity=identity,
            _payload=payload,
        )

    @property
    @_synchronized
    def synchronism_check_configuration(self) -> Mapping[str, Any] | None:
        """Detached immutable ANSI 25 policy payload persisted with protection configuration."""
        return self._synchronism_check_configuration

    @_synchronized
    def set_synchronism_check_configuration(self, configuration: Mapping[str, Any] | None) -> None:
        """Store explicit schema-2 ANSI 25 breaker policies without an Application dependency."""
        if configuration is None:
            self._synchronism_check_configuration = None
            self._mark_changed()
            return
        if not isinstance(configuration, Mapping):
            raise TypeError("ANSI 25 project configuration must be a mapping.")
        if set(configuration) != {"schema", "breakers"} or configuration.get("schema") != 2:
            raise ValueError("ANSI 25 project configuration requires exactly schema=2 and breakers.")
        breakers = configuration["breakers"]
        if not isinstance(breakers, Mapping):
            raise TypeError("ANSI 25 breaker policies must be a mapping.")
        for breaker_id, policy in breakers.items():
            if not isinstance(breaker_id, str) or not breaker_id.strip() or breaker_id != breaker_id.strip():
                raise ValueError("ANSI 25 breaker IDs must be canonical non-empty strings.")
            if not isinstance(policy, Mapping):
                raise TypeError(f"ANSI 25 policy for breaker {breaker_id!r} must be a mapping.")
        detached = _thaw_value(configuration)
        try:
            json.dumps(detached, allow_nan=False, sort_keys=True)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"ANSI 25 project configuration is not finite JSON data: {exc}") from exc
        self._synchronism_check_configuration = _freeze_value(detached)
        self._mark_changed()

    @property
    @_synchronized
    def elements(self) -> tuple[ProtectionFunctionConfiguration, ...]:
        return tuple(self._elements.values())

    @property
    @_synchronized
    def measurement_bindings(self) -> tuple[ProtectionMeasurementBinding, ...]:
        return tuple(self._bindings.values())

    @property
    @_synchronized
    def differential_schemes(self) -> tuple[DifferentialProtectionSchemeConfiguration, ...]:
        return tuple(self._differential_schemes.values())

    @property
    @_synchronized
    def zones(self) -> tuple[ProtectionZoneConfiguration, ...]:
        return tuple(self._zones.values())

    @_synchronized
    def get_zone(self, zone_id: str) -> ProtectionZoneConfiguration:
        try:
            return self._zones[zone_id]
        except KeyError as exc:
            raise KeyError(f"Protection zone is not configured: {zone_id}") from exc

    def _validate_zone_membership(self, zone: ProtectionZoneConfiguration) -> None:
        if zone.project_id != self.project_id:
            raise ValueError("Protection zone belongs to a different project.")
        elements = {element_id: self._elements.get(element_id) for element_id in zone.protection_element_ids}
        if any(element is None for element in elements.values()):
            missing = sorted(element_id for element_id, element in elements.items() if element is None)
            raise ValueError("Protection zone references unknown protection element(s): " + ", ".join(missing))
        configured_relays = {element.relay_id for element in elements.values() if element is not None}
        if set(zone.relay_ids) != configured_relays:
            raise ValueError("Protection zone relay membership must exactly match its configured Protection elements.")
        for binding_id in zone.measurement_binding_ids:
            binding = self._bindings.get(binding_id)
            if binding is None:
                raise ValueError(f"Protection zone references unknown measurement binding {binding_id!r}.")
            if binding.protection_element_id not in zone.protection_element_ids:
                raise ValueError(
                    f"Protection zone measurement binding {binding_id!r} belongs to an element outside the zone."
                )

    @_synchronized
    def add_zone(self, zone: ProtectionZoneConfiguration) -> None:
        if not isinstance(zone, ProtectionZoneConfiguration):
            raise TypeError("zone must be ProtectionZoneConfiguration.")
        if zone.zone_id in self._zones:
            raise ValueError(f"Protection zone already exists: {zone.zone_id}")
        self._validate_zone_membership(zone)
        self._zones[zone.zone_id] = zone
        self._mark_changed()

    @_synchronized
    def replace_zone(self, zone: ProtectionZoneConfiguration) -> None:
        if not isinstance(zone, ProtectionZoneConfiguration):
            raise TypeError("zone must be ProtectionZoneConfiguration.")
        if zone.zone_id not in self._zones:
            raise KeyError(zone.zone_id)
        self._validate_zone_membership(zone)
        self._zones[zone.zone_id] = zone
        self._mark_changed()

    @_synchronized
    def remove_zone(self, zone_id: str) -> ProtectionZoneConfiguration:
        try:
            zone = self._zones.pop(zone_id)
        except KeyError as exc:
            raise KeyError(f"Protection zone is not configured: {zone_id}") from exc
        self._mark_changed()
        return zone

    @_synchronized
    def add(self, configuration: ProtectionFunctionConfiguration) -> None:
        if not isinstance(configuration, ProtectionFunctionConfiguration):
            raise TypeError("configuration must be ProtectionFunctionConfiguration.")
        if configuration.element_id in self._elements:
            raise ValueError(f"Protection element already configured: {configuration.element_id}")
        self._elements[configuration.element_id] = configuration
        self._mark_changed()

    @staticmethod
    def _residual_binding_ids(configuration: ProtectionFunctionConfiguration) -> frozenset[str]:
        residual = configuration.residual_current_input
        if residual is None:
            return frozenset()
        if residual.mode == "THREE_PHASE_SUM":
            return frozenset((residual.phase_binding_ids or {}).values())
        return frozenset((residual.direct_binding_id,))

    @classmethod
    def _binding_matches_configured_input(
        cls, configuration: ProtectionFunctionConfiguration, binding: ProtectionMeasurementBinding
    ) -> bool:
        if configuration.function_code in {"50N", "51N"} and binding.relay_input_id == "residual_current":
            return binding.binding_id in cls._residual_binding_ids(configuration)
        return configuration.input_channel_ids.get(binding.relay_input_id) == binding.channel_id

    @_synchronized
    def replace(self, configuration: ProtectionFunctionConfiguration) -> None:
        if not isinstance(configuration, ProtectionFunctionConfiguration):
            raise TypeError("configuration must be ProtectionFunctionConfiguration.")
        if configuration.element_id not in self._elements:
            raise KeyError(configuration.element_id)
        for binding in self._bindings.values():
            if binding.protection_element_id == configuration.element_id:
                if not self._binding_matches_configured_input(configuration, binding):
                    raise ValueError(
                        "Cannot change an input association while a canonical measurement binding references it."
                    )
        for zone in self._zones.values():
            if configuration.element_id in zone.protection_element_ids and configuration.relay_id not in zone.relay_ids:
                raise ValueError("Cannot move a Protection element to another relay while a protection zone references it.")
        referenced = {
            binding_id for binding_id in self._residual_binding_ids(configuration)
        }
        existing = {
            binding.binding_id for binding in self._bindings.values()
            if binding.protection_element_id == configuration.element_id
            and binding.relay_input_id == "residual_current"
        }
        if existing - referenced:
            raise ValueError("Cannot remove a configured residual-current source while its measurement binding remains.")
        self._elements[configuration.element_id] = configuration
        self._mark_changed()

    @_synchronized
    def remove(self, element_id: str) -> ProtectionFunctionConfiguration:
        if any(binding.protection_element_id == element_id for binding in self._bindings.values()):
            raise ValueError(
                f"Cannot remove protection element {element_id!r} while measurement bindings reference it."
            )
        if any(scheme.protection_element_id == element_id for scheme in self._differential_schemes.values()):
            raise ValueError(
                f"Cannot remove protection element {element_id!r} while a differential scheme is owned by it."
            )
        if any(element_id in zone.protection_element_ids for zone in self._zones.values()):
            raise ValueError(
                f"Cannot remove protection element {element_id!r} while a protection zone references it."
            )
        try:
            value = self._elements.pop(element_id)
        except KeyError as exc:
            raise KeyError(f"Protection element is not configured: {element_id}") from exc
        self._mark_changed()
        return value

    @_synchronized
    def get(self, element_id: str) -> ProtectionFunctionConfiguration:
        try: return self._elements[element_id]
        except KeyError as exc: raise KeyError(f"Protection element is not configured: {element_id}") from exc

    @_synchronized
    def add_measurement_binding(self, binding: ProtectionMeasurementBinding) -> None:
        if not isinstance(binding, ProtectionMeasurementBinding):
            raise TypeError("binding must be ProtectionMeasurementBinding.")
        if binding.binding_id in self._bindings:
            raise ValueError(f"Protection measurement binding already exists: {binding.binding_id}")
        configuration = self.get(binding.protection_element_id)
        residual_source = (
            configuration.function_code in {"50N", "51N"}
            and binding.relay_input_id == "residual_current"
            and binding.binding_id in self._residual_binding_ids(configuration)
        )
        if not self._binding_matches_configured_input(configuration, binding):
            raise ValueError(
                "Protection measurement binding must match a configured physical input or an explicitly declared residual-current source binding."
            )
        existing_for_input = [
            existing for existing in self._bindings.values()
            if existing.protection_element_id == binding.protection_element_id
            and existing.relay_input_id == binding.relay_input_id
        ]
        if not residual_source and existing_for_input:
            raise ValueError(
                "A physical protection element input may have only one canonical measurement binding."
            )
        if residual_source and any(existing.binding_id not in self._residual_binding_ids(configuration) for existing in existing_for_input):
            raise ValueError("Residual-current input contains an unconfigured source binding.")
        self._bindings[binding.binding_id] = binding
        self._mark_changed()

    @_synchronized
    def replace_measurement_binding(self, binding: ProtectionMeasurementBinding) -> None:
        if not isinstance(binding, ProtectionMeasurementBinding):
            raise TypeError("binding must be ProtectionMeasurementBinding.")
        if binding.binding_id not in self._bindings:
            raise KeyError(binding.binding_id)
        if (
            binding.measurement_type.strip().lower() != "current"
            and any(binding.binding_id in scheme.measurement_binding_ids for scheme in self._differential_schemes.values())
        ):
            raise ValueError("A differential scheme member must remain a current measurement binding.")
        if any(
            binding.binding_id in zone.measurement_binding_ids
            and binding.protection_element_id not in zone.protection_element_ids
            for zone in self._zones.values()
        ):
            raise ValueError("Cannot reassign a measurement binding outside its protection zone membership.")
        configuration = self.get(binding.protection_element_id)
        residual_source = (
            configuration.function_code in {"50N", "51N"}
            and binding.relay_input_id == "residual_current"
            and binding.binding_id in self._residual_binding_ids(configuration)
        )
        if not self._binding_matches_configured_input(configuration, binding):
            raise ValueError(
                "Protection measurement binding must match a configured physical input or an explicitly declared residual-current source binding."
            )
        existing_for_input = [
            existing for key, existing in self._bindings.items()
            if key != binding.binding_id
            and existing.protection_element_id == binding.protection_element_id
            and existing.relay_input_id == binding.relay_input_id
        ]
        if not residual_source and existing_for_input:
            raise ValueError("A physical protection element input may have only one canonical measurement binding.")
        if residual_source and any(existing.binding_id not in self._residual_binding_ids(configuration) for existing in existing_for_input):
            raise ValueError("Residual-current input contains an unconfigured source binding.")
        self._bindings[binding.binding_id] = binding
        self._mark_changed()

    @_synchronized
    def get_measurement_binding(self, binding_id: str) -> ProtectionMeasurementBinding:
        try:
            return self._bindings[binding_id]
        except KeyError as exc:
            raise KeyError(f"Protection measurement binding not found: {binding_id}") from exc

    @_synchronized
    def add_differential_scheme(self, scheme: DifferentialProtectionSchemeConfiguration) -> None:
        if not isinstance(scheme, DifferentialProtectionSchemeConfiguration):
            raise TypeError("scheme must be DifferentialProtectionSchemeConfiguration.")
        if scheme.scheme_id in self._differential_schemes:
            raise ValueError(f"Differential scheme already exists: {scheme.scheme_id}")
        self.get(scheme.protection_element_id)
        for binding_id in scheme.measurement_binding_ids:
            binding = self.get_measurement_binding(binding_id)
            if binding.protection_element_id != scheme.protection_element_id:
                raise ValueError(
                    f"Differential scheme member {binding_id!r} belongs to Protection element "
                    f"{binding.protection_element_id!r}, not {scheme.protection_element_id!r}."
                )
            if binding.measurement_type.strip().lower() != "current":
                raise ValueError(f"Differential scheme member {binding_id!r} must be a current measurement binding.")
        self._differential_schemes[scheme.scheme_id] = scheme
        self._mark_changed()

    @_synchronized
    def replace_differential_scheme(self, scheme: DifferentialProtectionSchemeConfiguration) -> None:
        if not isinstance(scheme, DifferentialProtectionSchemeConfiguration):
            raise TypeError("scheme must be DifferentialProtectionSchemeConfiguration.")
        if scheme.scheme_id not in self._differential_schemes:
            raise KeyError(scheme.scheme_id)
        self.get(scheme.protection_element_id)
        for binding_id in scheme.measurement_binding_ids:
            binding = self.get_measurement_binding(binding_id)
            if binding.protection_element_id != scheme.protection_element_id:
                raise ValueError(
                    f"Differential scheme member {binding_id!r} belongs to Protection element "
                    f"{binding.protection_element_id!r}, not {scheme.protection_element_id!r}."
                )
            if binding.measurement_type.strip().lower() != "current":
                raise ValueError("Differential scheme members must be current measurement bindings.")
        self._differential_schemes[scheme.scheme_id] = scheme
        self._mark_changed()

    @_synchronized
    def get_differential_scheme(self, scheme_id: str) -> DifferentialProtectionSchemeConfiguration:
        try:
            return self._differential_schemes[scheme_id]
        except KeyError as exc:
            raise KeyError(f"Differential protection scheme not found: {scheme_id}") from exc

    @_synchronized
    def remove_differential_scheme(self, scheme_id: str) -> DifferentialProtectionSchemeConfiguration:
        try:
            value = self._differential_schemes.pop(scheme_id)
        except KeyError as exc:
            raise KeyError(f"Differential protection scheme not found: {scheme_id}") from exc
        self._mark_changed()
        return value

    @_synchronized
    def remove_measurement_binding(self, binding_id: str) -> ProtectionMeasurementBinding:
        if any(binding_id in zone.measurement_binding_ids for zone in self._zones.values()):
            raise ValueError(f"Cannot remove measurement binding {binding_id!r} while a protection zone references it.")
        if any(binding_id in scheme.measurement_binding_ids for scheme in self._differential_schemes.values()):
            raise ValueError(f"Cannot remove measurement binding {binding_id!r} while a differential scheme references it.")
        for configuration in self._elements.values():
            if binding_id in self._residual_binding_ids(configuration):
                raise ValueError(
                    f"Cannot remove residual-current source binding {binding_id!r} while its function configuration references it."
                )
        try:
            value = self._bindings.pop(binding_id)
        except KeyError as exc:
            raise KeyError(f"Protection measurement binding not found: {binding_id}") from exc
        self._mark_changed()
        return value

    @_synchronized
    def to_dict(self) -> dict[str, Any]:
        payload = {
            "project_id": self.project_id,
            "elements": [item.to_dict() for item in self.elements],
            "measurement_bindings": [item.to_dict() for item in self.measurement_bindings],
            "differential_schemes": [item.to_dict() for item in self.differential_schemes],
            "zones": [item.to_dict() for item in self.zones],
        }
        if self._synchronism_check_configuration is not None:
            payload["synchronism_check_configuration"] = _thaw_value(self._synchronism_check_configuration)
        return payload

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ProtectionProjectConfiguration":
        if not isinstance(data, Mapping):
            raise TypeError("protection project configuration must be a mapping.")
        project_id = data["project_id"]
        elements = data.get("elements", ())
        if not isinstance(elements, (list, tuple)):
            raise TypeError("protection configuration elements must be a list or tuple.")
        result = cls(project_id)
        if data.get("synchronism_check_configuration") is not None:
            result.set_synchronism_check_configuration(data["synchronism_check_configuration"])
        for item in elements:
            result.add(ProtectionFunctionConfiguration.from_dict(item))
        bindings = data.get("measurement_bindings", ())
        if not isinstance(bindings, (list, tuple)):
            raise TypeError("protection measurement bindings must be a list or tuple.")
        for item in bindings:
            result.add_measurement_binding(ProtectionMeasurementBinding.from_dict(item))
        schemes = data.get("differential_schemes", ())
        if not isinstance(schemes, (list, tuple)):
            raise TypeError("differential_schemes must be a list or tuple.")
        for item in schemes:
            result.add_differential_scheme(DifferentialProtectionSchemeConfiguration.from_dict(item))
        zones = data.get("zones", ())
        if not isinstance(zones, (list, tuple)):
            raise TypeError("protection zones must be a list or tuple.")
        for item in zones:
            result.add_zone(ProtectionZoneConfiguration.from_dict(item))
        return result


__all__ = ["ProtectionFunctionConfiguration", "DifferentialProtectionSchemeConfiguration", "ProtectionZoneDirectionalGrading", "ProtectionZoneDirectionalOperatingEvidence", "ProtectionZoneTimeGrading", "BreakerInterruptingDutyEvidence", "ProtectionZoneConfiguration", "ProtectionProjectConfiguration", "ProtectionProjectConfigurationSnapshot"]
