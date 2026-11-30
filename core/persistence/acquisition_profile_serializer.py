"""Strict persistence codec for project-scoped acquisition profiles.

Only declarative configuration is persisted. Hardware handles, live adapters,
callbacks, open connections and prepared samples are deliberately excluded.
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from copy import deepcopy
from typing import Any

ACQUISITION_PROFILE_SCHEMA_VERSION = 1
_PROFILE_KINDS = frozenset({"ANALOG", "RTD", "THERMOCOUPLE"})


class AcquisitionProfileSerializationError(ValueError):
    """Raised when acquisition profile data is not canonical or durable."""


def _json_value(value: Any, path: str) -> None:
    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise AcquisitionProfileSerializationError(f"{path} must be finite.")
        return
    if isinstance(value, Mapping):
        for key, item in value.items():
            if not isinstance(key, str) or not key:
                raise AcquisitionProfileSerializationError(f"{path} contains a non-string/empty key.")
            _json_value(item, f"{path}.{key}")
        return
    if isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _json_value(item, f"{path}[{index}]")
        return
    raise AcquisitionProfileSerializationError(
        f"{path} contains non-serializable runtime value {type(value).__name__}."
    )


def serialize_acquisition_profiles(profiles: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return deserialize_acquisition_profiles({
        "schema": ACQUISITION_PROFILE_SCHEMA_VERSION,
        "profiles": [deepcopy(dict(item)) for item in profiles],
    })


def deserialize_acquisition_profiles(data: Mapping[str, Any] | None) -> dict[str, Any]:
    if data is None:
        data = {"schema": ACQUISITION_PROFILE_SCHEMA_VERSION, "profiles": []}
    if not isinstance(data, Mapping) or set(data) != {"schema", "profiles"}:
        raise AcquisitionProfileSerializationError("Acquisition profile inventory has non-canonical fields.")
    if isinstance(data.get("schema"), bool) or data.get("schema") != ACQUISITION_PROFILE_SCHEMA_VERSION:
        raise AcquisitionProfileSerializationError("Unsupported acquisition profile inventory schema.")
    profiles = data.get("profiles")
    if not isinstance(profiles, list):
        raise AcquisitionProfileSerializationError("Acquisition profiles must be an array.")
    normalized = []
    ids: set[str] = set()
    source_keys: set[tuple[str, str]] = set()
    for index, raw in enumerate(profiles):
        label = f"acquisition_profiles[{index}]"
        if not isinstance(raw, Mapping) or set(raw) != {
            "profile_id", "profile_kind", "source_id", "channel_id", "configuration"
        }:
            raise AcquisitionProfileSerializationError(f"{label} has missing or unknown fields.")
        profile = deepcopy(dict(raw))
        for field in ("profile_id", "profile_kind", "source_id", "channel_id"):
            value = profile[field]
            if not isinstance(value, str) or not value.strip():
                raise AcquisitionProfileSerializationError(f"{label}.{field} must be non-empty.")
            profile[field] = value.strip()
        kind = profile["profile_kind"].upper()
        if kind not in _PROFILE_KINDS:
            raise AcquisitionProfileSerializationError(f"{label}.profile_kind is unsupported.")
        profile["profile_kind"] = kind
        if not isinstance(profile["configuration"], Mapping) or not profile["configuration"]:
            raise AcquisitionProfileSerializationError(f"{label}.configuration must be a non-empty object.")
        _json_value(profile["configuration"], f"{label}.configuration")
        if profile["profile_id"] in ids:
            raise AcquisitionProfileSerializationError(f"Duplicate acquisition profile ID {profile['profile_id']!r}.")
        source_key = (kind, profile["source_id"])
        if source_key in source_keys:
            raise AcquisitionProfileSerializationError(f"Duplicate {kind} profile for source {profile['source_id']!r}.")
        ids.add(profile["profile_id"])
        source_keys.add(source_key)
        normalized.append(profile)
    return {"schema": ACQUISITION_PROFILE_SCHEMA_VERSION, "profiles": normalized}


__all__ = [
    "ACQUISITION_PROFILE_SCHEMA_VERSION", "AcquisitionProfileSerializationError",
    "serialize_acquisition_profiles", "deserialize_acquisition_profiles",
]
