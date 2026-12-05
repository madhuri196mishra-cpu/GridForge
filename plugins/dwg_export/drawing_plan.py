"""Immutable backend-neutral drawing-plan DTOs; never engineering authority."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import json
import math
from types import MappingProxyType
from typing import Any, Mapping


class SymbolProfile(str, Enum):
    ANSI_IEEE = "ansi_ieee"
    IEC_60617 = "iec_60617"


def _freeze_json(value: Any, *, path: str) -> Any:
    """Freeze JSON-compatible values and reject unsupported objects."""
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"{path} contains a non-finite number")
        return value
    if isinstance(value, Mapping):
        frozen: dict[str, Any] = {}
        for key, item in value.items():
            if not isinstance(key, str) or not key:
                raise TypeError(f"{path} mapping keys must be non-empty strings")
            frozen[key] = _freeze_json(item, path=f"{path}.{key}")
        return MappingProxyType(frozen)
    if isinstance(value, (tuple, list)):
        return tuple(_freeze_json(item, path=f"{path}[{index}]") for index, item in enumerate(value))
    raise TypeError(f"{path} contains unsupported value type: {type(value).__name__}")


def _plain_json(value: Any) -> Any:
    """Return a deterministic JSON-compatible copy of frozen DTO values."""
    if isinstance(value, Mapping):
        return {key: _plain_json(value[key]) for key in sorted(value)}
    if isinstance(value, (tuple, list)):
        return [_plain_json(item) for item in value]
    if isinstance(value, Enum):
        return value.value
    return value


@dataclass(frozen=True, slots=True)
class DrawingDocumentMetadata:
    """Immutable document identity and title-block inputs captured for one drawing."""

    project_name: str
    project_id: str
    drawing_number: str
    title: str
    discipline: str = "Electrical"
    revision: str = "A"
    status: str = "Preliminary"
    sheet_size: str = "A3"
    scale: str = "NTS"

    def __post_init__(self) -> None:
        for name in ("project_name", "project_id", "drawing_number", "title",
                     "discipline", "revision", "status", "sheet_size", "scale"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string")
            object.__setattr__(self, name, value.strip())
        if self.status not in {"Preliminary", "For Review", "Approved", "As Built"}:
            raise ValueError("Unsupported drawing issue status")
        if self.sheet_size not in {"A0", "A1", "A2", "A3", "A4"}:
            raise ValueError("Unsupported drawing sheet size")


@dataclass(frozen=True, slots=True)
class DrawingEntity:
    """One CAD-neutral primitive with a stable GridForge identity."""
    entity_id: str
    kind: str
    layer: str
    geometry: Mapping[str, Any]
    metadata: Mapping[str, Any]

    def __post_init__(self) -> None:
        for name in ("entity_id", "kind", "layer"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string")
            object.__setattr__(self, name, value.strip())
        object.__setattr__(self, "kind", self.kind.upper())
        if not isinstance(self.geometry, Mapping) or not isinstance(self.metadata, Mapping):
            raise TypeError("geometry and metadata must be mappings")
        object.__setattr__(self, "geometry", _freeze_json(self.geometry, path="geometry"))
        object.__setattr__(self, "metadata", _freeze_json(self.metadata, path="metadata"))


@dataclass(frozen=True, slots=True)
class DrawingPlan:
    """Versioned immutable snapshot consumed by CAD export backends."""
    project_id: str
    export_id: str
    source_revision: str
    symbol_profile: SymbolProfile
    drawing_types: tuple[str, ...]
    entities: tuple[DrawingEntity, ...]
    units: str = "mm"
    schema_version: int = 1
    coordinate_system: str = "world"
    source_kind: str | None = None
    source_id: str | None = None
    source_document_id: str | None = None
    document_metadata: DrawingDocumentMetadata | None = None

    def __post_init__(self) -> None:
        for name in ("project_id", "export_id", "source_revision", "units", "coordinate_system"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string")
            object.__setattr__(self, name, value.strip())
        for name in ("source_kind", "source_id", "source_document_id"):
            value = getattr(self, name)
            if value is not None:
                if not isinstance(value, str) or not value.strip():
                    raise ValueError(f"{name} must be a non-empty string when supplied")
                object.__setattr__(self, name, value.strip())
        if self.source_kind == "sld_export_snapshot":
            if self.source_document_id is None:
                raise ValueError("SLD export plans require source_document_id")
            if self.source_id is not None and self.source_id != self.source_document_id:
                raise ValueError("SLD source_id must match source_document_id")
        if self.source_kind == "control_program_read_model":
            if self.source_id is None:
                raise ValueError("Control export plans require source_id as the program identity")
            if self.source_document_id is not None:
                raise ValueError("Control export plans must not carry an SLD document identity")
        if isinstance(self.schema_version, bool) or not isinstance(self.schema_version, int) or self.schema_version not in {1, 2}:
            raise ValueError("schema_version must be 1 or 2")
        if self.document_metadata is not None:
            if not isinstance(self.document_metadata, DrawingDocumentMetadata):
                raise TypeError("document_metadata must be DrawingDocumentMetadata")
            if self.document_metadata.project_id != self.project_id:
                raise ValueError("drawing metadata project_id must match the drawing plan")
            if self.schema_version < 2:
                raise ValueError("document metadata requires drawing plan schema_version 2")
        if not isinstance(self.symbol_profile, SymbolProfile):
            try:
                object.__setattr__(self, "symbol_profile", SymbolProfile(self.symbol_profile))
            except (TypeError, ValueError) as exc:
                raise ValueError("symbol_profile must be ansi_ieee or iec_60617") from exc
        drawing_types = tuple(self.drawing_types)
        if not drawing_types or any(not isinstance(item, str) or not item.strip() for item in drawing_types):
            raise ValueError("drawing_types must contain non-empty names")
        normalized_types = tuple(sorted({item.strip() for item in drawing_types}))
        if len(normalized_types) != len(drawing_types):
            raise ValueError("drawing_types must not contain duplicates")
        if len(normalized_types) != 1:
            raise ValueError(
                "each DrawingPlan must represent exactly one drawing type; "
                "SLD and Control require separate plans and output drawings"
            )
        if self.source_kind == "sld_export_snapshot" and normalized_types != ("sld",):
            raise ValueError("SLD export snapshots must produce an SLD-only drawing plan")
        if self.source_kind == "control_program_read_model" and normalized_types != ("control",):
            raise ValueError("Control program snapshots must produce a Control-only drawing plan")
        entities = tuple(self.entities)
        if any(not isinstance(item, DrawingEntity) for item in entities):
            raise TypeError("entities must contain only DrawingEntity values")
        object.__setattr__(self, "drawing_types", normalized_types)
        # Canonical order is independent of the caller's collection order.
        object.__setattr__(self, "entities", tuple(sorted(entities, key=lambda item: item.entity_id)))


def drawing_plan_to_dict(plan: DrawingPlan) -> dict[str, Any]:
    """Return the canonical, stable representation of a validated plan."""
    if not isinstance(plan, DrawingPlan):
        raise TypeError("plan must be a DrawingPlan")
    return {
        "schema_version": plan.schema_version,
        "project_id": plan.project_id,
        "export_id": plan.export_id,
        "source_revision": plan.source_revision,
        "source_kind": plan.source_kind,
        "source_id": plan.source_id,
        "source_document_id": plan.source_document_id,
        "document_metadata": (
            {
                "project_name": plan.document_metadata.project_name,
                "project_id": plan.document_metadata.project_id,
                "drawing_number": plan.document_metadata.drawing_number,
                "title": plan.document_metadata.title,
                "discipline": plan.document_metadata.discipline,
                "revision": plan.document_metadata.revision,
                "status": plan.document_metadata.status,
                "sheet_size": plan.document_metadata.sheet_size,
                "scale": plan.document_metadata.scale,
            } if plan.document_metadata is not None else None
        ),
        "symbol_profile": plan.symbol_profile.value,
        "drawing_types": list(plan.drawing_types),
        "coordinate_system": plan.coordinate_system,
        "units": plan.units,
        "entities": [
            {
                "entity_id": entity.entity_id,
                "kind": entity.kind,
                "layer": entity.layer,
                "geometry": _plain_json(entity.geometry),
                "metadata": _plain_json(entity.metadata),
            }
            for entity in plan.entities
        ],
    }


def serialize_drawing_plan(plan: DrawingPlan) -> str:
    """Serialize a plan deterministically for hashing, review or interchange."""
    return json.dumps(
        drawing_plan_to_dict(plan),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


__all__ = [
    "DrawingDocumentMetadata", "DrawingEntity", "DrawingPlan", "SymbolProfile",
    "drawing_plan_to_dict", "serialize_drawing_plan",
]
