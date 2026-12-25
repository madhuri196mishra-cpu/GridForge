"""Typed project-scoped persistence contract for FBD RETAIN runtime values.

Only explicitly RETAIN-bound FBD variable values are captured. Runtime engine
objects, function-block internals, timers and UI state are never serialized.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
from types import MappingProxyType
from typing import Any, Mapping

SCHEMA_VERSION = 1


def control_configuration_digest(configuration: Any) -> str:
    """Return the canonical SHA-256 identity of one authored Control configuration."""
    to_dict = getattr(configuration, "to_dict", None)
    if not callable(to_dict):
        raise TypeError("configuration must provide to_dict().")
    payload = json.dumps(
        to_dict(), sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class ControlRuntimeStateSnapshot:
    """Detached FBD RETAIN values tied to one project and Control definition."""

    project_id: str
    source_activation_generation: int
    configuration_digest: str
    fbd_document_id: str
    retained_values: Mapping[str, Any]
    schema_version: int = SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError("Unsupported Control runtime-state snapshot schema.")
        for name in ("project_id", "configuration_digest", "fbd_document_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip() or value != value.strip():
                raise ValueError(f"{name} must be a canonical non-empty string.")
        if (
            len(self.configuration_digest) != 64
            or any(char not in "0123456789abcdef" for char in self.configuration_digest)
        ):
            raise ValueError("configuration_digest must be a lowercase SHA-256 digest.")
        generation = self.source_activation_generation
        if isinstance(generation, bool) or not isinstance(generation, int) or generation < 1:
            raise ValueError("source_activation_generation must be a positive integer.")
        if not isinstance(self.retained_values, Mapping):
            raise TypeError("retained_values must be a mapping.")
        detached: dict[str, Any] = {}
        for raw_id, value in self.retained_values.items():
            if not isinstance(raw_id, str) or not raw_id.strip() or raw_id != raw_id.strip():
                raise ValueError("Retained variable IDs must be canonical non-empty strings.")
            if value is None or not isinstance(value, (str, bool, int, float)):
                raise ValueError(f"Retained value for {raw_id!r} must be a non-null JSON scalar.")
            if isinstance(value, float) and not math.isfinite(value):
                raise ValueError(f"Retained value for {raw_id!r} must be finite.")
            detached[raw_id] = value
        object.__setattr__(self, "retained_values", MappingProxyType(detached))

    def validate_for_configuration(self, configuration: Any, *, project_id: str) -> None:
        """Fail closed unless project, exact configuration and FBD variable contract match."""
        if self.project_id != project_id:
            raise ValueError("Control runtime snapshot belongs to a different project.")
        if control_configuration_digest(configuration) != self.configuration_digest:
            raise ValueError("Control runtime snapshot configuration digest does not match the authored Control configuration.")
        document = getattr(configuration, "fbd_document", None)
        if document is None or document.document_id != self.fbd_document_id:
            raise ValueError("Control runtime snapshot FBD document identity does not match the active configuration.")
        bound_ids = {
            variable_id
            for page in document.pages for node in page.nodes
            for variable_id in (*node.input_bindings.values(), *node.output_bindings.values())
        }
        variables = {item.variable_id: item for item in document.variables}
        for variable_id, value in self.retained_values.items():
            variable = variables.get(variable_id)
            if (
                variable is None or variable_id not in bound_ids
                or not variable.retain or variable.constant
            ):
                raise ValueError(
                    f"Control runtime snapshot contains a non-RETAIN, constant, or unbound variable {variable_id!r}."
                )
            variable.validate_value(value, field_name=f"persisted RETAIN value for {variable.name}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "project_id": self.project_id,
            "source_activation_generation": self.source_activation_generation,
            "configuration_digest": self.configuration_digest,
            "fbd_document_id": self.fbd_document_id,
            "retained_values": dict(self.retained_values),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ControlRuntimeStateSnapshot":
        if not isinstance(payload, Mapping):
            raise TypeError("Control runtime-state snapshot must be an object.")
        values = payload.get("retained_values")
        if not isinstance(values, Mapping):
            raise TypeError("Control runtime-state retained_values must be an object.")
        return cls(
            schema_version=payload.get("schema_version"),
            project_id=payload.get("project_id"),
            source_activation_generation=payload.get("source_activation_generation"),
            configuration_digest=payload.get("configuration_digest"),
            fbd_document_id=payload.get("fbd_document_id"),
            retained_values=dict(values),
        )


def capture_control_runtime_state(
    *, project_id: str, activation_generation: int, configuration: Any,
    retained_values: Mapping[str, Any],
) -> ControlRuntimeStateSnapshot | None:
    """Capture only a non-empty, contract-valid FBD RETAIN value set."""
    if not retained_values:
        return None
    document = getattr(configuration, "fbd_document", None)
    if document is None:
        raise ValueError("Cannot capture FBD RETAIN values without an FBD document.")
    snapshot = ControlRuntimeStateSnapshot(
        project_id=project_id,
        source_activation_generation=activation_generation,
        configuration_digest=control_configuration_digest(configuration),
        fbd_document_id=document.document_id,
        retained_values=dict(retained_values),
    )
    snapshot.validate_for_configuration(configuration, project_id=project_id)
    return snapshot
