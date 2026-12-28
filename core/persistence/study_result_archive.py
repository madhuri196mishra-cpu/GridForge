"""Versioned durable archive for detached Application StudyResult values.

Study outputs are execution artifacts, not project configuration. This archive
stores them beside the user's GridForge application data, keyed by project and
activation provenance, without modifying the canonical .gridforge package.

Schema v1 remains readable with its historical generic-dataclass mapping
semantics. Schema v2 adds allowlisted transient result/event reconstruction;
schema v3 adds typed detached event-transition reconstruction, schema v4 adds
typed discontinuities, schema v5 adds typed study extensions, schema v6 adds
sample-aligned transient branch-current and switch-state channels, schema v7
adds conductor-temperature channels, and schema v8 adds per-sample equipment
service states. Each schema version has an explicit decoder compatibility rule.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import tempfile
from dataclasses import dataclass, fields, is_dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from threading import RLock
from typing import Any, Mapping
from uuid import UUID, uuid4

import numpy as np

from core.application.revision import ProjectRevision
from core.application.study import StudyExecutionManifest, StudyResult
from core.analysis.transient_scenario import (
    PowerFlowOperatingPointSnapshot,
    TransientEventScenarioItem,
)
from core.solver.power_flow.result import PowerFlowResult
from core.solver.dynamics.events import EventExecution, EventTransition
from core.solver.dynamics.dae_solver import AlgebraicNetworkSolution
from core.solver.dynamics.transient_stability import TransientDiscontinuity, TransientStabilityResult
from core.solver.short_circuit.fault_types import FaultType
from core.solver.short_circuit.result import (
    ContributionStatus,
    ShortCircuitBranchCurrent,
    ShortCircuitConductorCurrent,
    ShortCircuitEquipmentCurrent,
    ShortCircuitResult,
    ShortCircuitSourceContribution,
    ShortCircuitStatus,
    ShortCircuitTerminalCurrent,
    ShortCircuitTransformerDeltaLoopCurrent,
)


ARCHIVE_FORMAT = "GridForgeStudyResult"
ARCHIVE_SCHEMA_VERSION = 11


class StudyResultArchiveError(RuntimeError):
    """Raised when a Study Result archive cannot be written or restored."""


def _validate_saved_at(value: Any) -> str:
    """Validate the persisted ISO-8601 timestamp without coercing its JSON type.

    Naive ISO timestamps remain accepted for historical compatibility; the
    Application read projection interprets them as UTC. New writes are always
    timezone-aware UTC timestamps.
    """
    if not isinstance(value, str) or not value.strip():
        raise StudyResultArchiveError("Study Result saved_at must be a non-empty ISO-8601 timestamp string.")
    if len(value) < 19 or value[10:11] not in {"T", "t", " "}:
        raise StudyResultArchiveError("Study Result saved_at must include an ISO-8601 date and time.")
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00").replace("z", "+00:00"))
    except ValueError as exc:
        raise StudyResultArchiveError("Study Result saved_at is not a valid ISO-8601 timestamp.") from exc
    return value


class StudyResultArchiveCommitUncertain(StudyResultArchiveError):
    """The record was atomically published, but directory durability is uncertain."""

    record_committed = True
    durability_confirmed = False

    def __init__(self, record_id: UUID, saved_at: str, cause: OSError) -> None:
        self.record_id = record_id
        self.saved_at = saved_at
        super().__init__(
            f"Study Result {record_id} is visible in the archive, but directory "
            f"durability could not be confirmed: {cause}"
        )


@dataclass(frozen=True, slots=True)
class ArchivedStudyResult:
    """One durable StudyResult plus its archive record identity and timestamp."""

    record_id: UUID
    saved_at: str
    result: StudyResult

    def __post_init__(self) -> None:
        if not isinstance(self.record_id, UUID):
            raise TypeError("record_id must be a UUID.")
        _validate_saved_at(self.saved_at)
        if not isinstance(self.result, StudyResult):
            raise TypeError("result must be a StudyResult.")

@dataclass(frozen=True, slots=True)
class StudyResultArchiveVerification:
    """Read-only integrity report; corrupt records are reported, never repaired."""

    project_id: str
    scanned_count: int
    valid_record_ids: tuple[UUID, ...]
    invalid_records: tuple[tuple[str, str], ...]
    archive_present: bool = True
    scope_present: bool = True

    @property
    def is_valid(self) -> bool:
        """Missing and partially corrupt scopes are not integrity-valid."""
        return self.status in {"empty", "verified"}

    @property
    def status(self) -> str:
        """Stable lifecycle classification for the Reports integrity indicator."""
        if not self.archive_present or not self.scope_present:
            return "missing"
        if self.invalid_records:
            return "partial"
        if self.scanned_count == 0:
            return "empty"
        return "verified"


def _qualified_name(value: Any) -> str:
    cls = type(value)
    return f"{cls.__module__}.{cls.__qualname__}"


_SOLVER_RESULT_TYPES = {
    f"{cls.__module__}.{cls.__qualname__}": cls
    for cls in (
        PowerFlowResult,
        TransientStabilityResult,
        ShortCircuitResult,
        ShortCircuitSourceContribution,
        ShortCircuitBranchCurrent,
        ShortCircuitEquipmentCurrent,
        ShortCircuitTerminalCurrent,
        ShortCircuitConductorCurrent,
        ShortCircuitTransformerDeltaLoopCurrent,
    )
}
_SOLVER_EVENT_TYPES = {
    f"{EventExecution.__module__}.{EventExecution.__qualname__}": EventExecution,
}
_SOLVER_DISCONTINUITY_TYPES = {
    f"{TransientDiscontinuity.__module__}.{TransientDiscontinuity.__qualname__}": TransientDiscontinuity,
}
_SOLVER_TRANSITION_TYPES = {
    f"{EventTransition.__module__}.{EventTransition.__qualname__}": EventTransition,
}
_SOLVER_ALGEBRAIC_TYPES = {
    f"{AlgebraicNetworkSolution.__module__}.{AlgebraicNetworkSolution.__qualname__}": AlgebraicNetworkSolution,
}
_SOLVER_ENUM_TYPES = {
    f"{cls.__module__}.{cls.__qualname__}": cls
    for cls in (FaultType, ContributionStatus, ShortCircuitStatus)
}


def _validate_transient_input_manifest(provenance: Any) -> None:
    """Decode and validate transient input evidence using canonical value contracts."""
    if not isinstance(provenance, Mapping):
        raise StudyResultArchiveError("Transient result provenance must be a mapping.")
    operating_point = provenance.get("power_flow_operating_point")
    event_scenario = provenance.get("event_scenario")
    if operating_point is None and event_scenario is None:
        return  # Historical solver-only records remain readable.

    def require_number(value: Any, *, field_name: str, positive: bool = False) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise StudyResultArchiveError(f"Transient {field_name} must be numeric.")
        try:
            number = float(value)
        except (OverflowError, ValueError) as exc:
            raise StudyResultArchiveError(
                f"Transient {field_name} is outside the supported numeric range."
            ) from exc
        if not math.isfinite(number) or (positive and number <= 0.0):
            qualifier = "positive and finite" if positive else "finite"
            raise StudyResultArchiveError(f"Transient {field_name} must be {qualifier}.")
        return number

    if operating_point is not None:
        if not isinstance(operating_point, Mapping):
            raise StudyResultArchiveError("Transient Power Flow operating-point manifest must be an object.")
        required = {
            "schema_version", "snapshot_id", "project_id", "activation_generation",
            "source_revision", "topology_revision", "bus_ids", "input_data",
            "solved_voltage_magnitudes", "solved_voltage_angles", "solver_iterations",
            "solver_error", "solver_history", "pv_to_pq_transitions", "solver_message",
            "base_mva", "bus_voltage_bases_kv", "nominal_frequency_hz",
            "canonical_topology_fingerprint", "network_model", "ybus_fingerprint",
        }
        if set(operating_point) != required:
            raise StudyResultArchiveError(
                "Transient Power Flow operating-point manifest has missing or unknown fields."
            )
        schema_version = operating_point["schema_version"]
        if isinstance(schema_version, bool) or not isinstance(schema_version, int) or schema_version != 1:
            raise StudyResultArchiveError("Unsupported transient Power Flow operating-point schema.")
        try:
            # The canonical immutable input type owns the shared value contract.
            PowerFlowOperatingPointSnapshot(**{
                key: value for key, value in operating_point.items()
                if key != "schema_version"
            })
        except (TypeError, ValueError, OverflowError) as exc:
            raise StudyResultArchiveError(
                f"Transient Power Flow operating-point evidence violates its canonical contract: {exc}"
            ) from exc

    if event_scenario is not None:
        if not isinstance(event_scenario, Mapping) or set(event_scenario) != {
            "schema_version", "start_time", "end_time", "dt", "events"
        }:
            raise StudyResultArchiveError(
                "Transient event-scenario manifest has missing or unknown fields."
            )
        schema_version = event_scenario["schema_version"]
        if isinstance(schema_version, bool) or not isinstance(schema_version, int) or schema_version != 1:
            raise StudyResultArchiveError("Unsupported transient event-scenario schema.")
        start = require_number(event_scenario["start_time"], field_name="event-scenario start time")
        end = require_number(event_scenario["end_time"], field_name="event-scenario end time")
        require_number(event_scenario["dt"], field_name="event-scenario time step", positive=True)
        if start < 0.0 or end <= start:
            raise StudyResultArchiveError("Transient event-scenario simulation window is invalid.")
        events = event_scenario["events"]
        if not isinstance(events, (tuple, list)):
            raise StudyResultArchiveError("Transient event-scenario events must be an ordered sequence.")
        event_ids: list[str] = []
        ordering: list[tuple[float, int, str]] = []
        required_event = {
            "event_id", "event_type", "time", "priority", "enabled",
            "description", "metadata", "operation",
        }
        for event in events:
            if not isinstance(event, Mapping) or set(event) != required_event:
                raise StudyResultArchiveError(
                    "Transient event-scenario entry has missing or unknown fields."
                )
            try:
                item = TransientEventScenarioItem(**event)
            except (TypeError, ValueError, OverflowError) as exc:
                raise StudyResultArchiveError(
                    f"Transient event-scenario entry violates its canonical contract: {exc}"
                ) from exc
            if item.time < start or item.time > end:
                raise StudyResultArchiveError("Transient event time lies outside the simulation window.")
            event_ids.append(item.event_id)
            ordering.append((item.time, item.priority, item.event_id))
        if len(event_ids) != len(set(event_ids)) or ordering != sorted(ordering):
            raise StudyResultArchiveError(
                "Transient event-scenario identities or deterministic ordering are invalid."
            )


def _encode_value(value: Any) -> Any:
    """Encode supported result values explicitly; reject unknown runtime objects."""
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if math.isfinite(value):
            return value
        special = "nan" if math.isnan(value) else (
            "positive_infinity" if value > 0 else "negative_infinity"
        )
        return {"$type": "float", "value": special}
    if isinstance(value, ShortCircuitTransformerDeltaLoopCurrent):
        return {
            "$type": "ShortCircuitTransformerDeltaLoopCurrent",
            "value": value.to_dict(),
        }
    if isinstance(value, complex):
        if not math.isfinite(value.real) or not math.isfinite(value.imag):
            raise StudyResultArchiveError("Study Result contains a non-finite complex value.")
        return {"$type": "complex", "real": value.real, "imag": value.imag}
    if isinstance(value, UUID):
        return {"$type": "uuid", "value": str(value)}
    if isinstance(value, Enum):
        return {"$type": "enum", "class": _qualified_name(value), "value": _encode_value(value.value)}
    if isinstance(value, np.ndarray):
        if value.dtype.kind not in "biufc" or value.dtype.hasobject:
            raise StudyResultArchiveError(
                f"Study Result contains an unsupported NumPy array dtype: {value.dtype}."
            )
        return {
            "$type": "ndarray",
            "dtype": value.dtype.str,
            "shape": list(value.shape),
            "data": _encode_value(value.tolist()),
        }
    if isinstance(value, np.generic):
        return _encode_value(value.item())
    if isinstance(value, Mapping):
        encoded: dict[str, Any] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise StudyResultArchiveError("Study Result mapping keys must be strings.")
            encoded[key] = _encode_value(item)
        return encoded
    if isinstance(value, (tuple, list)):
        return [_encode_value(item) for item in value]
    if isinstance(value, (set, frozenset)):
        return sorted((_encode_value(item) for item in value), key=lambda item: json.dumps(item, sort_keys=True))
    if is_dataclass(value) and not isinstance(value, type):
        if isinstance(value, TransientStabilityResult):
            _validate_transient_input_manifest(value.provenance)
        qualified = _qualified_name(value)
        if qualified in _SOLVER_RESULT_TYPES:
            tag = "solver_result"
        elif qualified in _SOLVER_EVENT_TYPES:
            tag = "event_execution"
        elif qualified in _SOLVER_TRANSITION_TYPES:
            tag = "event_transition"
        elif qualified in _SOLVER_DISCONTINUITY_TYPES:
            tag = "transient_discontinuity"
        elif qualified in _SOLVER_ALGEBRAIC_TYPES:
            tag = "algebraic_network_solution"
        else:
            tag = "dataclass"
        return {
            "$type": tag,
            "class": qualified,
            "fields": {item.name: _encode_value(getattr(value, item.name)) for item in fields(value)},
        }
    raise StudyResultArchiveError(
        f"Study Result contains unsupported runtime value: {type(value).__name__}."
    )



def _decode_ndarray(value: Mapping[str, Any], *, schema_version: int) -> np.ndarray:
    """Rebuild an ndarray only when every decoded scalar is losslessly representable."""
    try:
        if not isinstance(value["dtype"], str) or not value["dtype"]:
            raise ValueError("array dtype must be a non-empty string")
        dtype = np.dtype(value["dtype"])
        shape_data = value["shape"]
        if dtype.kind not in "biufc" or dtype.hasobject:
            raise ValueError("unsupported numeric dtype")
        if not isinstance(shape_data, list) or any(
            isinstance(item, bool) or not isinstance(item, int) or item < 0
            for item in shape_data
        ):
            raise ValueError("invalid array shape")
        shape = tuple(shape_data)
        decoded_data = _decode_value(value["data"], schema_version=schema_version)

        def nested_shape(item: Any) -> tuple[int, ...]:
            if not isinstance(item, (tuple, list)):
                return ()
            if not item:
                return (0,)
            child_shapes = tuple(nested_shape(child) for child in item)
            if any(child_shape != child_shapes[0] for child_shape in child_shapes[1:]):
                raise ValueError("ragged ndarray data")
            return (len(item),) + child_shapes[0]

        def flatten(item: Any):
            if isinstance(item, (tuple, list)):
                for child in item:
                    yield from flatten(child)
            else:
                yield item

        expected_count = math.prod(shape)
        if expected_count == 0:
            first_zero = shape.index(0)
            expected_prefix = shape[: first_zero + 1]
            if nested_shape(decoded_data) != expected_prefix:
                raise ValueError("empty ndarray data does not match its declared shape")
            return np.empty(shape, dtype=dtype)

        if nested_shape(decoded_data) != shape:
            raise ValueError("ndarray data shape does not match its declared shape")
        scalars = tuple(flatten(decoded_data))
        if len(scalars) != expected_count:
            raise ValueError("ndarray data element count does not match its declared shape")

        if dtype.kind == "b":
            if any(type(item) is not bool for item in scalars):
                raise ValueError("boolean ndarray data must contain only boolean values")
        elif dtype.kind in "iu":
            limits = np.iinfo(dtype)
            for item in scalars:
                if isinstance(item, bool) or not isinstance(item, int):
                    raise ValueError("integer ndarray data must contain integer values")
                if item < limits.min or item > limits.max:
                    raise ValueError("integer ndarray value is outside the declared dtype range")
        elif dtype.kind == "f":
            # Float arrays preserve the archive's explicit NaN/infinity tags;
            # finite values must remain exactly representable in the declared dtype.
            for item in scalars:
                if isinstance(item, bool) or not isinstance(item, (int, float)):
                    raise ValueError("floating ndarray data must contain real numeric values")
                try:
                    converted = float(np.asarray(item, dtype=dtype).item())
                    original = float(item)
                except (OverflowError, TypeError, ValueError) as exc:
                    raise ValueError("floating ndarray value cannot be represented by its dtype") from exc
                if math.isnan(original):
                    if not math.isnan(converted):
                        raise ValueError("floating ndarray NaN value changed during conversion")
                elif converted != original:
                    raise ValueError("floating ndarray value would change during dtype conversion")
        elif dtype.kind == "c":
            for item in scalars:
                if not isinstance(item, complex):
                    raise ValueError("complex ndarray data must contain complex values")
                converted = complex(np.asarray(item, dtype=dtype).item())
                if converted.real != item.real or converted.imag != item.imag:
                    raise ValueError("complex ndarray value would change during dtype conversion")

        return np.asarray(scalars, dtype=dtype).reshape(shape)
    except StudyResultArchiveError:
        raise
    except (TypeError, ValueError, OverflowError) as exc:
        raise StudyResultArchiveError(f"Persisted NumPy ndarray payload is invalid: {exc}") from exc


def _decode_value(value: Any, *, schema_version: int = 1) -> Any:
    if isinstance(value, list):
        return tuple(_decode_value(item, schema_version=schema_version) for item in value)
    if not isinstance(value, Mapping):
        return value
    kind = value.get("$type")
    qualified_hint = value.get("class")
    transient_result_name = f"{TransientStabilityResult.__module__}.{TransientStabilityResult.__qualname__}"
    event_execution_name = f"{EventExecution.__module__}.{EventExecution.__qualname__}"
    algebraic_solution_name = f"{AlgebraicNetworkSolution.__module__}.{AlgebraicNetworkSolution.__qualname__}"
    event_transition_name = f"{EventTransition.__module__}.{EventTransition.__qualname__}"
    if schema_version >= 2 and qualified_hint in {transient_result_name, event_execution_name, algebraic_solution_name}:
        expected_kind = (
            "solver_result" if qualified_hint == transient_result_name else
            "event_execution" if qualified_hint == event_execution_name else
            "algebraic_network_solution"
        )
        if kind != expected_kind:
            raise StudyResultArchiveError(
                f"Known transient type {qualified_hint} must use the {expected_kind!r} archive tag in schema v2."
            )
    if qualified_hint == event_transition_name and (
        schema_version < 3 or kind != "event_transition"
    ):
        raise StudyResultArchiveError("Known EventTransition must use the 'event_transition' archive tag in schema v3.")
    if kind == "event_transition" and schema_version < 3:
        raise StudyResultArchiveError("EventTransition tags require Study Result archive schema v3.")
    if kind == "transient_discontinuity" and schema_version < 4:
        raise StudyResultArchiveError("TransientDiscontinuity tags require Study Result archive schema v4.")
    if kind in {"solver_result", "event_execution", "algebraic_network_solution", "event_transition", "transient_discontinuity"} and set(value) != {"$type", "class", "fields"}:
        raise StudyResultArchiveError(f"Persisted {kind} archive value has missing or unknown fields.")
    if kind == "ndarray":
        if schema_version < 2:
            raise StudyResultArchiveError("NumPy ndarray tags require Study Result archive schema v2.")
        if set(value) != {"$type", "dtype", "shape", "data"}:
            raise StudyResultArchiveError("Persisted NumPy ndarray tag contains missing or unknown fields.")
        return _decode_ndarray(value, schema_version=schema_version)
    if kind == "float" and set(value) == {"$type", "value"}:
        special = value["value"]
        if special == "nan":
            return float("nan")
        if special == "positive_infinity":
            return float("inf")
        if special == "negative_infinity":
            return float("-inf")
        raise StudyResultArchiveError("Persisted non-finite float tag is invalid.")
    if kind == "complex" and set(value) == {"$type", "real", "imag"}:
        components = (value["real"], value["imag"])
        if any(isinstance(item, bool) or not isinstance(item, (int, float)) for item in components):
            raise StudyResultArchiveError("Persisted complex components must be numeric.")
        try:
            real, imag = (float(item) for item in components)
        except (OverflowError, ValueError) as exc:
            raise StudyResultArchiveError("Persisted complex component is outside the supported numeric range.") from exc
        if not math.isfinite(real) or not math.isfinite(imag):
            raise StudyResultArchiveError("Persisted complex value is not finite.")
        return complex(real, imag)
    if kind == "uuid" and set(value) == {"$type", "value"}:
        return UUID(str(value["value"]))
    if kind == "ShortCircuitTransformerDeltaLoopCurrent" and set(value) == {"$type", "value"}:
        return ShortCircuitTransformerDeltaLoopCurrent.from_dict(value["value"])
    if kind == "enum" and set(value) == {"$type", "class", "value"}:
        qualified = value["class"]
        decoded = _decode_value(value["value"], schema_version=schema_version)
        enum_type = _SOLVER_ENUM_TYPES.get(qualified)
        if enum_type is not None:
            try:
                return enum_type(decoded)
            except (TypeError, ValueError) as exc:
                raise StudyResultArchiveError("Persisted solver enum value is invalid.") from exc
        # Unknown enums remain detached scalar values; never import archive names.
        return decoded
    if kind in {"solver_result", "event_execution", "algebraic_network_solution", "event_transition", "transient_discontinuity", "dataclass"} and set(value) == {"$type", "class", "fields"}:
        payload = value["fields"]
        if not isinstance(payload, Mapping):
            raise StudyResultArchiveError("Persisted dataclass fields must be an object.")
        decoded_fields = {key: _decode_value(item, schema_version=schema_version) for key, item in payload.items()}
        qualified = value["class"]

        if kind == "algebraic_network_solution":
            if schema_version < 2:
                raise StudyResultArchiveError("AlgebraicNetworkSolution tags require Study Result archive schema v2.")
            solution_type = _SOLVER_ALGEBRAIC_TYPES.get(qualified)
            if solution_type is None:
                raise StudyResultArchiveError("Persisted algebraic network solution type is not allowlisted.")
            allowed_fields = {item.name for item in fields(solution_type)}
            if schema_version < 6:
                decoded_fields.setdefault("branch_currents", {})
                decoded_fields.setdefault("switch_states", {})
                decoded_fields.setdefault("switch_availability_states", {})
            if set(decoded_fields) != allowed_fields:
                raise StudyResultArchiveError(
                    "Persisted AlgebraicNetworkSolution fields do not match its canonical contract."
                )
            try:
                return solution_type(**decoded_fields)
            except (TypeError, ValueError) as exc:
                raise StudyResultArchiveError(
                    f"Persisted AlgebraicNetworkSolution violates its result contract: {exc}"
                ) from exc

        if kind == "transient_discontinuity":
            if schema_version < 4:
                raise StudyResultArchiveError("TransientDiscontinuity tags require Study Result archive schema v4.")
            discontinuity_type = _SOLVER_DISCONTINUITY_TYPES.get(qualified)
            if discontinuity_type is None:
                raise StudyResultArchiveError("Persisted transient discontinuity type is not allowlisted.")
            allowed_fields = {item.name for item in fields(discontinuity_type)}
            if set(decoded_fields) != allowed_fields:
                raise StudyResultArchiveError("Persisted TransientDiscontinuity fields do not match its canonical contract.")
            try:
                return discontinuity_type(**decoded_fields)
            except (TypeError, ValueError) as exc:
                raise StudyResultArchiveError(f"Persisted TransientDiscontinuity violates its result contract: {exc}") from exc

        if kind == "event_transition":
            if schema_version < 3:
                raise StudyResultArchiveError("EventTransition tags require Study Result archive schema v3.")
            transition_type = _SOLVER_TRANSITION_TYPES.get(qualified)
            if transition_type is None:
                raise StudyResultArchiveError("Persisted event transition type is not allowlisted.")
            allowed_fields = {item.name for item in fields(transition_type)}
            if set(decoded_fields) != allowed_fields:
                raise StudyResultArchiveError("Persisted EventTransition fields do not match its canonical contract.")
            try:
                return transition_type(**decoded_fields)
            except (TypeError, ValueError) as exc:
                raise StudyResultArchiveError(f"Persisted EventTransition violates its result contract: {exc}") from exc

        if kind == "event_execution":
            if schema_version < 2:
                raise StudyResultArchiveError("EventExecution tags require Study Result archive schema v2.")
            execution_type = _SOLVER_EVENT_TYPES.get(qualified)
            if execution_type is None:
                raise StudyResultArchiveError("Persisted event execution type is not allowlisted.")
            allowed_fields = {item.name for item in fields(execution_type)}
            if schema_version < 3 and "transition" in allowed_fields:
                legacy_fields = allowed_fields - {"transition"}
                if set(decoded_fields) == legacy_fields:
                    decoded_fields["transition"] = None
                elif set(decoded_fields) != allowed_fields:
                    raise StudyResultArchiveError(
                        "Persisted EventExecution fields do not match the schema-v2 canonical contract."
                    )
            elif set(decoded_fields) != allowed_fields:
                raise StudyResultArchiveError(
                    "Persisted EventExecution fields do not match its versioned canonical contract."
                )
            try:
                return execution_type(**decoded_fields)
            except (TypeError, ValueError) as exc:
                raise StudyResultArchiveError(
                    f"Persisted EventExecution violates its result contract: {exc}"
                ) from exc

        if kind == "solver_result":
            result_type = _SOLVER_RESULT_TYPES.get(qualified)
            if result_type is None:
                raise StudyResultArchiveError("Persisted solver result type is not allowlisted.")
            allowed_fields = {item.name for item in fields(result_type)}
            if result_type is AlgebraicNetworkSolution and schema_version < 8:
                decoded_fields.setdefault("equipment_states", {})
            if result_type is TransientStabilityResult:
                if schema_version < 4:
                    decoded_fields.setdefault("discontinuities", ())
                if schema_version < 6:
                    decoded_fields.setdefault("branch_currents", ())
                    decoded_fields.setdefault("switch_states", ())
                    decoded_fields.setdefault("switch_availability_states", ())
                if schema_version < 7:
                    decoded_fields.setdefault("conductor_temperatures", ())
            if set(decoded_fields) != allowed_fields:
                raise StudyResultArchiveError(
                    f"Persisted {result_type.__name__} fields do not match its versioned canonical contract."
                )
            if result_type is TransientStabilityResult:
                algebraic_quality = decoded_fields.get("algebraic_quality")
                if not isinstance(algebraic_quality, (tuple, list)) or any(
                    not isinstance(item, AlgebraicNetworkSolution) for item in algebraic_quality
                ):
                    raise StudyResultArchiveError(
                        "Persisted TransientStabilityResult algebraic_quality must contain only "
                        "allowlisted AlgebraicNetworkSolution records."
                    )
                events = decoded_fields.get("events")
                if not isinstance(events, (tuple, list)) or any(
                    not isinstance(item, EventExecution) for item in events
                ):
                    raise StudyResultArchiveError(
                        "Persisted TransientStabilityResult events must be allowlisted EventExecution records."
                    )
                discontinuities = decoded_fields.get("discontinuities", ())
                if not isinstance(discontinuities, (tuple, list)) or any(
                    not isinstance(item, TransientDiscontinuity) for item in discontinuities
                ):
                    raise StudyResultArchiveError(
                        "Persisted TransientStabilityResult discontinuities must be allowlisted TransientDiscontinuity records."
                    )
            if result_type is TransientStabilityResult:
                _validate_transient_input_manifest(decoded_fields.get("provenance", {}))
            try:
                return result_type(**decoded_fields)
            except (TypeError, ValueError) as exc:
                raise StudyResultArchiveError(
                    f"Persisted {result_type.__name__} violates its result contract: {exc}"
                ) from exc

        if schema_version >= 2 and qualified in {
            f"{TransientStabilityResult.__module__}.{TransientStabilityResult.__qualname__}",
            f"{EventExecution.__module__}.{EventExecution.__qualname__}",
            f"{AlgebraicNetworkSolution.__module__}.{AlgebraicNetworkSolution.__qualname__}",
        }:
            raise StudyResultArchiveError(
                f"Known transient type {qualified} cannot use the generic dataclass archive tag in schema v2."
            )
        if schema_version >= 3 and qualified == event_transition_name:
            raise StudyResultArchiveError(
                "Known EventTransition cannot use the generic dataclass archive tag in schema v3."
            )
        discontinuity_name = f"{TransientDiscontinuity.__module__}.{TransientDiscontinuity.__qualname__}"
        if schema_version >= 4 and qualified == discontinuity_name:
            raise StudyResultArchiveError("Known TransientDiscontinuity cannot use the generic dataclass archive tag in schema v4.")
        return {"$dataclass": qualified, "fields": decoded_fields}
    return {key: _decode_value(item, schema_version=schema_version) for key, item in value.items()}


def _canonical_json(value: Mapping[str, Any]) -> bytes:
    try:
        return json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise StudyResultArchiveError(f"Study Result is not canonical JSON: {exc}") from exc


class StudyResultArchive:
    """Append-only, versioned persistence for detached StudyResult executions.

    The archive is deliberately outside the .gridforge project package:
    project configuration saves cannot overwrite or discard study history.
    """

    def __init__(self, root: str | Path) -> None:
        if not isinstance(root, (str, Path)) or not str(root).strip():
            raise ValueError("Study Result archive root must be a non-empty path.")
        self._root = Path(root).expanduser()
        self._lock = RLock()

    @property
    def root(self) -> Path:
        return self._root

    @staticmethod
    def _project_key(project_id: str) -> str:
        if not isinstance(project_id, str) or not project_id.strip():
            raise ValueError("project_id must be a non-empty string.")
        return hashlib.sha256(project_id.strip().encode("utf-8")).hexdigest()

    @staticmethod
    def _revision_payload(revision: ProjectRevision) -> dict[str, int]:
        return {
            "model_revision": revision.model_revision,
            "topology_revision": revision.topology_revision,
            "presentation_revision": revision.presentation_revision,
            "persisted_revision": revision.persisted_revision,
            "instrumentation_revision": revision.instrumentation_revision,
            "protection_equipment_revision": revision.protection_equipment_revision,
            "protection_configuration_revision": revision.protection_configuration_revision,
        }

    @classmethod
    def _result_payload(cls, result: StudyResult) -> dict[str, Any]:
        return {
            "study_id": str(result.study_id),
            "project_id": result.project_id,
            "activation_generation": result.activation_generation,
            "source_revision": cls._revision_payload(result.source_revision),
            "study_type": result.study_type,
            "status": result.status,
            "value": _encode_value(result.value),
            "message": result.message,
            "metadata": _encode_value(result.metadata),
            "draft_document_id": result.draft_document_id,
            "draft_snapshot_id": result.draft_snapshot_id,
            "draft_revision": result.draft_revision,
            "execution_manifest": (None if result.execution_manifest is None else {
                "manifest_version": result.execution_manifest.manifest_version,
                "study_id": str(result.execution_manifest.study_id),
                "project_id": result.execution_manifest.project_id,
                "activation_generation": result.execution_manifest.activation_generation,
                "study_type": result.execution_manifest.study_type,
                "source_revision": cls._revision_payload(result.execution_manifest.source_revision),
                "topology_revision": result.execution_manifest.topology_revision,
                "solver_provenance_status": result.execution_manifest.solver_provenance_status,
                "solver_resolutions": _encode_value(result.execution_manifest.solver_resolutions),
                "draft_document_id": result.execution_manifest.draft_document_id,
                "draft_snapshot_id": result.execution_manifest.draft_snapshot_id,
                "draft_revision": result.execution_manifest.draft_revision,
                "case_revision": result.execution_manifest.case_revision,
                "case_fingerprint": result.execution_manifest.case_fingerprint,
            }),
        }

    def save(self, result: StudyResult) -> ArchivedStudyResult:
        if not isinstance(result, StudyResult):
            raise TypeError("result must be a StudyResult.")
        record_id = uuid4()
        saved_at = datetime.now(timezone.utc).isoformat()
        payload = self._result_payload(result)
        envelope_without_digest = {
            "format": ARCHIVE_FORMAT,
            "schema_version": ARCHIVE_SCHEMA_VERSION,
            "record_id": str(record_id),
            "saved_at": saved_at,
            "payload": payload,
        }
        digest = hashlib.sha256(_canonical_json(envelope_without_digest)).hexdigest()
        envelope = {**envelope_without_digest, "record_sha256": digest}
        encoded = _canonical_json(envelope)
        directory = (
            self._root
            / self._project_key(result.project_id)
            / str(result.activation_generation)
        )
        target = directory / f"{result.study_id}.{record_id}.json"
        with self._lock:
            try:
                directory.mkdir(parents=True, exist_ok=True)
                descriptor, temporary_name = tempfile.mkstemp(
                    prefix=".study-result-", suffix=".tmp", dir=directory
                )
                try:
                    with os.fdopen(descriptor, "wb") as stream:
                        stream.write(encoded)
                        stream.flush()
                        os.fsync(stream.fileno())
                    os.replace(temporary_name, target)
                    if os.name != "nt":
                        try:
                            directory_fd = os.open(directory, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
                            try:
                                os.fsync(directory_fd)
                            finally:
                                os.close(directory_fd)
                        except OSError as durability_exc:
                            raise StudyResultArchiveCommitUncertain(
                                record_id, saved_at, durability_exc
                            ) from durability_exc
                except Exception:
                    try:
                        os.unlink(temporary_name)
                    except FileNotFoundError:
                        pass
                    raise
            except StudyResultArchiveCommitUncertain:
                raise
            except Exception as exc:
                raise StudyResultArchiveError(f"Unable to archive Study Result: {exc}") from exc
        return ArchivedStudyResult(record_id=record_id, saved_at=saved_at, result=result)

    def _read(self, path: Path, *, expected_project_id: str | None = None) -> ArchivedStudyResult:
        try:
            envelope = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(envelope, Mapping):
                raise StudyResultArchiveError("Study Result archive record must be an object.")
            if set(envelope) != {"format", "schema_version", "record_id", "saved_at", "payload", "record_sha256"}:
                raise StudyResultArchiveError("Study Result archive envelope contains missing or unknown fields.")
            if envelope.get("format") != ARCHIVE_FORMAT:
                raise StudyResultArchiveError("Unsupported Study Result archive format.")
            schema_version = envelope.get("schema_version")
            if (
                isinstance(schema_version, bool)
                or not isinstance(schema_version, int)
                or schema_version < 1
                or schema_version > ARCHIVE_SCHEMA_VERSION
            ):
                raise StudyResultArchiveError(
                    f"Unsupported Study Result archive schema: {schema_version!r}."
                )
            saved_at = _validate_saved_at(envelope.get("saved_at"))
            payload = envelope.get("payload")
            if not isinstance(payload, Mapping):
                raise StudyResultArchiveError("Study Result archive payload must be an object.")
            legacy_payload_fields = {
                "study_id", "project_id", "activation_generation", "source_revision",
                "study_type", "status", "value", "message", "metadata",
            }
            expected_payload_fields = (
                legacy_payload_fields
                if schema_version < 5
                else legacy_payload_fields | {"draft_document_id", "draft_snapshot_id", "draft_revision"}
            )
            if schema_version >= 10:
                expected_payload_fields = expected_payload_fields | {"execution_manifest"}
            if set(payload) != expected_payload_fields:
                raise StudyResultArchiveError("Study Result archive payload contains missing or unknown fields.")
            unsigned = {key: envelope[key] for key in ("format", "schema_version", "record_id", "saved_at", "payload")}
            expected_digest = hashlib.sha256(_canonical_json(unsigned)).hexdigest()
            if envelope.get("record_sha256") != expected_digest:
                raise StudyResultArchiveError("Study Result archive checksum mismatch.")
            project_id = payload["project_id"]
            if not isinstance(project_id, str) or not project_id.strip():
                raise StudyResultArchiveError("Persisted Study Result project identity is invalid.")
            if expected_project_id is not None and project_id != expected_project_id:
                raise StudyResultArchiveError("Study Result archive project identity mismatch.")
            generation = payload["activation_generation"]
            if isinstance(generation, bool) or not isinstance(generation, int) or generation < 1:
                raise StudyResultArchiveError("Persisted Study Result activation generation is invalid.")
            study_type = payload["study_type"]
            if not isinstance(study_type, str) or not study_type.strip():
                raise StudyResultArchiveError("Persisted Study Result study type must be a non-empty string.")
            status = payload["status"]
            if not isinstance(status, str) or status not in {"completed", "failed", "cancelled"}:
                raise StudyResultArchiveError("Persisted Study Result status is invalid.")
            message = payload.get("message", "")
            if not isinstance(message, str):
                raise StudyResultArchiveError("Persisted Study Result message must be a string.")
            study_id_value = payload["study_id"]
            if not isinstance(study_id_value, str) or not study_id_value.strip():
                raise StudyResultArchiveError("Persisted Study Result identity must be a UUID string.")
            try:
                study_id = UUID(study_id_value)
            except (ValueError, AttributeError) as exc:
                raise StudyResultArchiveError("Persisted Study Result identity is not a valid UUID.") from exc
            revision_data = payload["source_revision"]
            historical_revision_fields = {
                "model_revision", "topology_revision",
                "presentation_revision", "persisted_revision",
            }
            current_revision_fields = historical_revision_fields | {
                "instrumentation_revision",
                "protection_equipment_revision",
                "protection_configuration_revision",
            }
            revision_fields = (
                historical_revision_fields
                if schema_version < 9
                else current_revision_fields
            )
            if not isinstance(revision_data, Mapping) or set(revision_data) != revision_fields:
                raise StudyResultArchiveError("Persisted Study Result source revision is malformed.")
            for field_name, revision_value in revision_data.items():
                if (
                    isinstance(revision_value, bool)
                    or not isinstance(revision_value, int)
                    or revision_value < 0
                ):
                    raise StudyResultArchiveError(
                        f"Persisted Study Result {field_name} must be a non-negative integer."
                    )
            revision = ProjectRevision(
                model_revision=revision_data["model_revision"],
                topology_revision=revision_data["topology_revision"],
                presentation_revision=revision_data["presentation_revision"],
                persisted_revision=revision_data["persisted_revision"],
                instrumentation_revision=revision_data.get("instrumentation_revision", 0),
                protection_equipment_revision=revision_data.get("protection_equipment_revision", 0),
                protection_configuration_revision=revision_data.get("protection_configuration_revision", 0),
            )
            metadata = _decode_value(payload.get("metadata", {}), schema_version=schema_version)
            if not isinstance(metadata, Mapping):
                raise StudyResultArchiveError("Restored Study Result metadata must be an object.")
            manifest = None
            if schema_version >= 10 and payload.get("execution_manifest") is not None:
                manifest_data = payload["execution_manifest"]
                manifest_base_fields = {
                    "manifest_version", "study_id", "project_id", "activation_generation",
                    "study_type", "source_revision", "topology_revision",
                    "solver_provenance_status", "solver_resolutions",
                    "draft_document_id", "draft_snapshot_id", "draft_revision",
                }
                manifest_case_fields = {"case_revision", "case_fingerprint"}
                if not isinstance(manifest_data, Mapping):
                    raise StudyResultArchiveError("Persisted StudyExecutionManifest must be an object.")
                supplied_manifest_fields = set(manifest_data)
                legacy_manifest_fields = manifest_base_fields
                current_manifest_fields = manifest_base_fields | manifest_case_fields
                if schema_version >= 11:
                    valid_manifest_fields = supplied_manifest_fields == current_manifest_fields
                else:
                    # Schema 10 was emitted both before and after Study Case
                    # provenance was added to the writer. Accept either exact
                    # shape so existing records remain readable, but never
                    # accept a partial case_revision/case_fingerprint pair.
                    valid_manifest_fields = frozenset(supplied_manifest_fields) in {
                        frozenset(legacy_manifest_fields),
                        frozenset(current_manifest_fields),
                    }
                if not valid_manifest_fields:
                    raise StudyResultArchiveError("Persisted StudyExecutionManifest has missing or unknown fields.")
                manifest_revision_data = manifest_data["source_revision"]
                manifest_revision_fields = {
                    "model_revision", "topology_revision", "presentation_revision",
                    "persisted_revision", "instrumentation_revision",
                    "protection_equipment_revision", "protection_configuration_revision",
                }
                if not isinstance(manifest_revision_data, Mapping) or set(manifest_revision_data) != manifest_revision_fields:
                    raise StudyResultArchiveError("Persisted StudyExecutionManifest revision has missing or unknown fields.")
                try:
                    manifest_revision = ProjectRevision(
                        model_revision=manifest_revision_data["model_revision"],
                        topology_revision=manifest_revision_data["topology_revision"],
                        presentation_revision=manifest_revision_data["presentation_revision"],
                        persisted_revision=manifest_revision_data["persisted_revision"],
                        instrumentation_revision=manifest_revision_data["instrumentation_revision"],
                        protection_equipment_revision=manifest_revision_data["protection_equipment_revision"],
                        protection_configuration_revision=manifest_revision_data["protection_configuration_revision"],
                    )
                    raw_resolutions = _decode_value(manifest_data["solver_resolutions"], schema_version=schema_version)
                    if not isinstance(raw_resolutions, tuple) or any(not isinstance(item, Mapping) for item in raw_resolutions):
                        raise ValueError("solver_resolutions must be a sequence of objects")
                    manifest = StudyExecutionManifest(
                        manifest_version=manifest_data["manifest_version"],
                        study_id=UUID(str(manifest_data["study_id"])),
                        project_id=manifest_data["project_id"],
                        activation_generation=manifest_data["activation_generation"],
                        study_type=manifest_data["study_type"],
                        source_revision=manifest_revision,
                        topology_revision=manifest_data["topology_revision"],
                        solver_provenance_status=manifest_data["solver_provenance_status"],
                        solver_resolutions=raw_resolutions,
                        draft_document_id=manifest_data["draft_document_id"],
                        draft_snapshot_id=manifest_data["draft_snapshot_id"],
                        draft_revision=manifest_data["draft_revision"],
                        case_revision=manifest_data.get("case_revision"),
                        case_fingerprint=manifest_data.get("case_fingerprint"),
                    )
                except (KeyError, TypeError, ValueError) as exc:
                    raise StudyResultArchiveError(f"Persisted StudyExecutionManifest is invalid: {exc}") from exc
            result = StudyResult(
                study_id=study_id,
                project_id=project_id,
                activation_generation=generation,
                source_revision=revision,
                study_type=study_type,
                status=status,
                value=_decode_value(payload.get("value"), schema_version=schema_version),
                message=message,
                metadata=metadata,
                draft_document_id=payload.get("draft_document_id"),
                draft_snapshot_id=payload.get("draft_snapshot_id"),
                draft_revision=payload.get("draft_revision"),
                execution_manifest=manifest,
            )
            record_id = UUID(str(envelope["record_id"]))
            if path.name != f"{result.study_id}.{record_id}.json":
                raise StudyResultArchiveError("Study Result archive filename does not match its record identity.")
            if path.parent.name != str(result.activation_generation):
                raise StudyResultArchiveError("Study Result archive directory does not match activation provenance.")
            return ArchivedStudyResult(
                record_id=record_id,
                saved_at=saved_at,
                result=result,
            )
        except StudyResultArchiveError:
            raise
        except (OSError, UnicodeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            raise StudyResultArchiveError(f"Malformed Study Result archive record {path.name}: {exc}") from exc

    def load_all(
        self,
        project_id: str,
        *,
        activation_generation: int | None = None,
        study_id: UUID | None = None,
        skip_invalid_records: bool = False,
    ) -> tuple[ArchivedStudyResult, ...]:
        """Load scoped records; optionally omit corrupt entries for diagnostic listings.

        Exact-record retrieval remains strict. Diagnostic callers must pair a
        tolerant listing with verify() so omitted records remain visible as
        integrity findings rather than being silently treated as absent.
        """
        if not isinstance(skip_invalid_records, bool):
            raise TypeError("skip_invalid_records must be a bool.")
        project_id = project_id.strip() if isinstance(project_id, str) else project_id
        project_dir = self._root / self._project_key(project_id)
        if activation_generation is not None and (
            isinstance(activation_generation, bool)
            or not isinstance(activation_generation, int)
            or activation_generation < 1
        ):
            raise ValueError("activation_generation must be a positive integer.")
        if study_id is not None and not isinstance(study_id, UUID):
            raise TypeError("study_id must be a UUID or None.")
        if project_dir.is_symlink():
            raise StudyResultArchiveError(
                "Study Result archive project scope is a symbolic link; retrieval refuses to follow it."
            )
        if not project_dir.exists():
            return ()
        if not project_dir.is_dir():
            raise StudyResultArchiveError(
                "Study Result archive project scope exists but is not a directory."
            )
        if activation_generation is None:
            try:
                with os.scandir(project_dir) as entries:
                    generation_dirs = tuple(
                        Path(item.path) for item in entries
                        if item.is_dir(follow_symlinks=False)
                    )
            except OSError as exc:
                raise StudyResultArchiveError(
                    f"Unable to enumerate Study Result archive generations: {exc}"
                ) from exc
        else:
            generation_dir = project_dir / str(activation_generation)
            if generation_dir.is_symlink():
                raise StudyResultArchiveError(
                    "Study Result archive generation scope is a symbolic link; retrieval refuses to follow it."
                )
            generation_dirs = (generation_dir,)
        prefix = f"{study_id}." if study_id is not None else ""
        records: list[ArchivedStudyResult] = []
        for directory in generation_dirs:
            if not directory.exists():
                continue
            if directory.is_symlink():
                if skip_invalid_records:
                    continue
                raise StudyResultArchiveError(
                    f"Study Result archive generation {directory.name} is a symbolic link; retrieval refuses to follow it."
                )
            if not directory.exists():
                continue
            if not directory.is_dir():
                if skip_invalid_records:
                    continue
                raise StudyResultArchiveError(
                    f"Study Result archive generation {directory.name} exists but is not a directory."
                )
            for path in directory.glob(f"{prefix}*.json"):
                try:
                    if path.is_symlink():
                        raise StudyResultArchiveError(
                            f"Study Result archive record {path.name} is a symbolic link; retrieval refuses to follow it."
                        )
                    record = self._read(path, expected_project_id=project_id)
                    if activation_generation is not None and record.result.activation_generation != activation_generation:
                        raise StudyResultArchiveError("Study Result archive activation-generation path mismatch.")
                    if study_id is not None and record.result.study_id != study_id:
                        raise StudyResultArchiveError("Study Result archive study identity path mismatch.")
                except StudyResultArchiveError:
                    if not skip_invalid_records:
                        raise
                    continue
                records.append(record)
        return tuple(sorted(records, key=lambda item: (item.saved_at, str(item.record_id))))

    def load_record(
        self,
        project_id: str,
        record_id: UUID,
        *,
        activation_generation: int | None = None,
    ) -> ArchivedStudyResult | None:
        """Retrieve one execution record by its archive UUID after full provenance validation.

        The lookup is project-scoped and rejects ambiguous duplicate identities.
        When a generation is supplied, records outside that generation are not
        considered. A missing record returns None; a corrupt matching record
        raises StudyResultArchiveError rather than being silently skipped.
        """
        project_id = project_id.strip() if isinstance(project_id, str) else project_id
        project_dir = self._root / self._project_key(project_id)
        if not isinstance(record_id, UUID):
            raise TypeError("record_id must be a UUID.")
        if activation_generation is not None and (
            isinstance(activation_generation, bool)
            or not isinstance(activation_generation, int)
            or activation_generation < 1
        ):
            raise ValueError("activation_generation must be a positive integer.")

        if project_dir.is_symlink():
            raise StudyResultArchiveError(
                "Study Result archive project scope is a symbolic link; retrieval refuses to follow it."
            )
        if not project_dir.exists():
            return None
        if not project_dir.is_dir():
            raise StudyResultArchiveError(
                "Study Result archive project scope exists but is not a directory."
            )
        if activation_generation is None:
            try:
                with os.scandir(project_dir) as entries:
                    generation_dirs = tuple(
                        Path(entry.path) for entry in entries
                        if entry.is_dir(follow_symlinks=False)
                    )
            except FileNotFoundError:
                return None
            except OSError as exc:
                raise StudyResultArchiveError(
                    f"Unable to enumerate Study Result archive project scope: {exc}"
                ) from exc
        else:
            generation_dir = project_dir / str(activation_generation)
            if generation_dir.is_symlink():
                raise StudyResultArchiveError(
                    "Study Result archive generation scope is a symbolic link; retrieval refuses to follow it."
                )
            generation_dirs = (generation_dir,)

        matches: list[Path] = []
        for directory in generation_dirs:
            try:
                with os.scandir(directory) as entries:
                    matches.extend(
                        Path(entry.path) for entry in entries
                        if entry.name.endswith(f".{record_id}.json")
                        and entry.is_file(follow_symlinks=False)
                    )
            except FileNotFoundError:
                continue
            except OSError as exc:
                raise StudyResultArchiveError(
                    f"Unable to enumerate Study Result archive generation {directory.name}: {exc}"
                ) from exc

        if not matches:
            return None
        if len(matches) > 1:
            locations = ", ".join(
                sorted(f"{path.parent.name}/{path.name}" for path in matches)
            )
            raise StudyResultArchiveError(
                f"Study Result archive record identity {record_id} is ambiguous; "
                f"multiple archive files match: {locations}."
            )

        record = self._read(matches[0], expected_project_id=project_id)
        if record.record_id != record_id:
            raise StudyResultArchiveError(
                "Study Result archive filename does not match the requested record identity."
            )
        if activation_generation is not None and (
            record.result.activation_generation != activation_generation
        ):
            raise StudyResultArchiveError(
                "Study Result archive activation-generation path mismatch."
            )
        return record

    def load_latest(
        self, project_id: str, activation_generation: int, study_id: UUID
    ) -> ArchivedStudyResult | None:
        records = self.load_all(
            project_id, activation_generation=activation_generation, study_id=study_id
        )
        return records[-1] if records else None

    def verify(
        self, project_id: str, *, activation_generation: int | None = None
    ) -> StudyResultArchiveVerification:
        """Inspect every record in scope and report corruption without mutating it."""
        project_dir = self._root / self._project_key(project_id)
        if activation_generation is not None and (
            isinstance(activation_generation, bool)
            or not isinstance(activation_generation, int)
            or activation_generation < 1
        ):
            raise ValueError("activation_generation must be a positive integer.")

        invalid: list[tuple[str, str]] = []
        scanned = 0
        # Archive scopes are user-controlled filesystem state. Never follow a
        # symlink at the project boundary: doing so could make a verification
        # request for one project inspect records outside its hashed scope.
        if project_dir.is_symlink():
            invalid.append((
                "[project directory]",
                "Archive project scope is a symbolic link; verification refuses to follow it.",
            ))
            return StudyResultArchiveVerification(
                project_id, 0, (), tuple(invalid), archive_present=True, scope_present=True
            )
        if not project_dir.exists():
            return StudyResultArchiveVerification(
                project_id, 0, (), (), archive_present=False, scope_present=False
            )
        if not project_dir.is_dir():
            invalid.append((
                "[project directory]",
                "Archive project scope exists but is not a directory.",
            ))
            return StudyResultArchiveVerification(
                project_id, 0, (), tuple(invalid), archive_present=True, scope_present=True
            )
        if activation_generation is not None:
            generation_dir = project_dir / str(activation_generation)
            if generation_dir.is_symlink():
                invalid.append((
                    f"[generation directory] {generation_dir}",
                    "Archive activation-generation scope is a symbolic link; verification refuses to follow it.",
                ))
                return StudyResultArchiveVerification(
                    project_id, 0, (), tuple(invalid), archive_present=True, scope_present=True
                )
            try:
                generation_dir.stat()
            except FileNotFoundError:
                return StudyResultArchiveVerification(
                    project_id, 0, (), (), archive_present=True, scope_present=False
                )
            except OSError as exc:
                invalid.append((
                    f"[generation directory] {generation_dir}",
                    f"Unable to inspect archive generation directory: {exc}",
                ))
                return StudyResultArchiveVerification(
                    project_id, 0, (), tuple(invalid), archive_present=True
                )
            if not generation_dir.is_dir():
                invalid.append((
                    f"[generation directory] {generation_dir}",
                    "Archive activation-generation path exists but is not a directory.",
                ))
                return StudyResultArchiveVerification(
                    project_id, 0, (), tuple(invalid), archive_present=True
                )
            directories = (generation_dir,)
        else:
            try:
                with os.scandir(project_dir) as entries:
                    directories = tuple(
                        Path(entry.path) for entry in entries
                        if entry.is_dir(follow_symlinks=False)
                    )
            except FileNotFoundError:
                return StudyResultArchiveVerification(
                    project_id, 0, (), (), archive_present=False, scope_present=False
                )
            except OSError as exc:
                invalid.append((
                    f"[project directory] {project_dir}",
                    f"Unable to enumerate archive project directory: {exc}",
                ))
                return StudyResultArchiveVerification(project_id, 0, (), tuple(invalid))

        # Keep every successfully decoded path until the complete scope has
        # been scanned. A duplicate UUID invalidates all copies, not just the
        # later file encountered during directory iteration.
        record_paths_by_id: dict[UUID, list[Path]] = {}
        for directory in directories:
            try:
                directory_generation = int(directory.name)
            except ValueError:
                invalid.append((
                    f"[generation directory] {directory}",
                    "Archive generation directory name is not a positive integer.",
                ))
                continue
            if directory_generation < 1:
                invalid.append((
                    f"[generation directory] {directory}",
                    "Archive generation directory name is not a positive integer.",
                ))
                continue
            try:
                with os.scandir(directory) as entries:
                    json_entries = sorted(
                        (entry for entry in entries if entry.name.endswith(".json")),
                        key=lambda item: item.name,
                    )
                    paths = []
                    for entry in json_entries:
                        if entry.is_symlink() or not entry.is_file(follow_symlinks=False):
                            scanned += 1
                            kind = "symbolic link" if entry.is_symlink() else "not a regular file"
                            invalid.append((
                                entry.name,
                                f"Archive record path is {kind}; verification refuses to follow or decode it.",
                            ))
                            continue
                        paths.append(Path(entry.path))
            except FileNotFoundError:
                if activation_generation is not None:
                    return StudyResultArchiveVerification(
                        project_id, scanned, (), tuple(invalid),
                        archive_present=True, scope_present=False,
                    )
                continue
            except OSError as exc:
                invalid.append((
                    f"[generation directory] {directory}",
                    f"Unable to enumerate archive generation directory: {exc}",
                ))
                continue

            for path in paths:
                scanned += 1
                try:
                    record = self._read(path, expected_project_id=project_id)
                    if record.result.activation_generation != directory_generation:
                        raise StudyResultArchiveError(
                            "Study Result archive directory does not match activation provenance."
                        )
                    record_paths_by_id.setdefault(record.record_id, []).append(path)
                except StudyResultArchiveError as exc:
                    # Preserve filename identity even when the envelope is corrupt.
                    record_id_text = path.stem.rsplit(".", 1)[-1]
                    try:
                        record_id = UUID(record_id_text)
                    except (ValueError, AttributeError):
                        identity = "archive record ID unavailable from filename"
                    else:
                        identity = f"archive record ID {record_id}"
                    invalid.append((path.name, f"{identity}: {exc}"))

        valid: list[UUID] = []
        for record_id, paths in record_paths_by_id.items():
            if len(paths) == 1:
                valid.append(record_id)
                continue
            for path in paths:
                invalid.append((
                    path.name,
                    f"archive record ID {record_id}: duplicate execution identity "
                    f"appears in {len(paths)} archive files; every copy is invalid",
                ))

        return StudyResultArchiveVerification(
            project_id=project_id,
            scanned_count=scanned,
            valid_record_ids=tuple(sorted(valid, key=str)),
            invalid_records=tuple(invalid),
            archive_present=True,
            scope_present=True,
        )


__all__ = [
    "ARCHIVE_FORMAT",
    "ARCHIVE_SCHEMA_VERSION",
    "ArchivedStudyResult",
    "StudyResultArchiveVerification",
    "StudyResultArchive",
    "StudyResultArchiveError",
    "StudyResultArchiveCommitUncertain",
]
