"""Deterministic, provenance-checked cross-discipline report packages.

The package builder consumes immutable Application report documents. It never
executes engineering workflows or recalculates discipline results.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import hashlib
import json
import math
from types import MappingProxyType
from typing import Any

from .revision import ProjectRevision


_PACKAGE_SCHEMA = "gridforge.engineering-report-package"
_PACKAGE_SCHEMA_VERSION = 2
_REQUIRED_DISCIPLINES = ("sld", "control", "protection", "studies")
_ENGINEERING_REVISION_FIELDS = (
    "model_revision",
    "topology_revision",
    "instrumentation_revision",
    "protection_equipment_revision",
    "protection_configuration_revision",
)
_ALL_REVISION_FIELDS = (
    "model_revision",
    "topology_revision",
    "presentation_revision",
    "persisted_revision",
    "instrumentation_revision",
    "protection_equipment_revision",
    "protection_configuration_revision",
)


def _revision_payload(revision: ProjectRevision) -> dict[str, int]:
    return {name: getattr(revision, name) for name in _ALL_REVISION_FIELDS}


def _revision_basis(revision: ProjectRevision) -> dict[str, int]:
    # Presentation and persistence counters are retained per report but do not
    # alter the shared engineering input basis for cross-discipline evidence.
    return {name: getattr(revision, name) for name in _ENGINEERING_REVISION_FIELDS}


def _freeze(value: Any) -> Any:
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("Report package values must not contain non-finite floats.")
        return value
    if isinstance(value, Mapping):
        if any(not isinstance(key, str) or not key for key in value):
            raise ValueError("Report package mapping keys must be non-empty strings.")
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, (tuple, list)):
        return tuple(_freeze(item) for item in value)
    raise TypeError(
        f"Unsupported report package value type: "
        f"{type(value).__module__}.{type(value).__qualname__}."
    )


def _plain(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_plain(item) for item in value]
    return value


def _snapshot_document(document: Any) -> tuple[dict[str, Any], ProjectRevision]:
    """Detach and validate one immutable Application report document."""
    to_dict = getattr(document, "to_dict", None)
    if not callable(to_dict):
        raise TypeError("Every package item must expose an Application report to_dict() contract.")
    payload = to_dict()
    if not isinstance(payload, Mapping):
        raise TypeError("Report document to_dict() must return a mapping.")

    discipline = getattr(document, "discipline", None)
    title = getattr(document, "title", None)
    project_id = getattr(document, "project_id", None)
    generation = getattr(document, "activation_generation", None)
    source_identity = getattr(document, "source_identity", None)
    revision = getattr(document, "source_revision", None)

    for name, value in (
        ("discipline", discipline),
        ("title", title),
        ("project_id", project_id),
        ("source_identity", source_identity),
    ):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Report document {name} must be a non-empty string.")
    if isinstance(generation, bool) or not isinstance(generation, int) or generation < 1:
        raise ValueError("Report document activation_generation must be a positive integer.")
    if not isinstance(revision, ProjectRevision):
        raise ValueError("Cross-discipline packages require exact ProjectRevision provenance.")

    if payload.get("schema") != "gridforge.engineering-report":
        raise ValueError("Unsupported or missing engineering report schema.")
    if payload.get("schema_version") != 1:
        raise ValueError("Unsupported engineering report schema version.")
    expected = {
        "discipline": discipline,
        "title": title,
        "project_id": project_id,
        "activation_generation": generation,
        "source_identity": source_identity,
        "source_revision": _revision_payload(revision),
    }
    for name, value in expected.items():
        if payload.get(name) != value:
            raise ValueError(f"Report document {name} differs from its immutable source metadata.")
    if not isinstance(payload.get("sections"), (tuple, list)) or not payload.get("sections"):
        raise ValueError("Report document must contain at least one section.")

    snapshot = _freeze(dict(payload))
    # Ensure the detached snapshot is canonical-JSON compatible now, not only
    # when a downstream exporter eventually serializes the package.
    json.dumps(_plain(snapshot), sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return _plain(snapshot), revision


@dataclass(frozen=True, slots=True)
class EngineeringReportPackage:
    """Immutable, deterministic package of compatible discipline reports."""

    package_id: str
    title: str
    project_id: str
    activation_generation: int
    revision_basis: Mapping[str, int]
    disciplines: tuple[str, ...]
    missing_disciplines: tuple[str, ...]
    documents: tuple[Mapping[str, Any], ...]
    lineage: Mapping[str, Any]
    status: str
    schema: str = _PACKAGE_SCHEMA
    schema_version: int = _PACKAGE_SCHEMA_VERSION

    def __post_init__(self) -> None:
        for name in ("package_id", "title", "project_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string.")
        if isinstance(self.activation_generation, bool) or not isinstance(self.activation_generation, int) or self.activation_generation < 1:
            raise ValueError("activation_generation must be a positive integer.")
        if self.status not in {"complete", "partial"}:
            raise ValueError("status must be 'complete' or 'partial'.")
        if self.schema != _PACKAGE_SCHEMA or self.schema_version != _PACKAGE_SCHEMA_VERSION:
            raise ValueError("Unsupported report package schema.")
        object.__setattr__(self, "revision_basis", _freeze(self.revision_basis))
        object.__setattr__(self, "disciplines", tuple(self.disciplines))
        object.__setattr__(self, "missing_disciplines", tuple(self.missing_disciplines))
        object.__setattr__(self, "documents", tuple(_freeze(item) for item in self.documents))
        if not isinstance(self.lineage, Mapping):
            raise TypeError("lineage must be a mapping.")
        object.__setattr__(self, "lineage", _freeze(self.lineage))

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "schema_version": self.schema_version,
            "package_id": self.package_id,
            "title": self.title,
            "status": self.status,
            "project_id": self.project_id,
            "activation_generation": self.activation_generation,
            "revision_basis": _plain(self.revision_basis),
            "coverage": {
                "required_disciplines": list(_REQUIRED_DISCIPLINES),
                "included_disciplines": list(self.disciplines),
                "missing_disciplines": list(self.missing_disciplines),
                "status": self.status,
            },
            "compatibility": {
                "status": "compatible",
                "revision_basis": _plain(self.revision_basis),
                "presentation_and_persistence_revisions": "preserved per source document; excluded from shared engineering-basis equality",
            },
            "document_count": len(self.documents),
            "documents": [_plain(item) for item in self.documents],
            "lineage": _plain(self.lineage),
        }

    def to_json(self) -> str:
        """Return stable canonical JSON for repeatable package export."""
        try:
            return json.dumps(
                self.to_dict(),
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
                allow_nan=False,
            )
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Engineering report package is not canonical JSON: {exc}") from exc


class EngineeringReportPackageBuilder:
    """Assemble a reproducible package from already-built discipline reports."""

    @classmethod
    def build(
        cls,
        documents: tuple[Any, ...] | list[Any],
        *,
        title: str = "Engineering Evidence Package",
        allow_partial: bool = False,
    ) -> EngineeringReportPackage:
        if not isinstance(title, str) or not title.strip():
            raise ValueError("Package title must be a non-empty string.")
        if not isinstance(allow_partial, bool):
            raise TypeError("allow_partial must be a boolean.")
        if not isinstance(documents, (tuple, list)) or len(documents) < 2:
            raise ValueError("A cross-discipline package requires at least two report documents.")

        snapshots_and_revisions = tuple(_snapshot_document(item) for item in documents)
        snapshots = [item[0] for item in snapshots_and_revisions]
        revisions = [item[1] for item in snapshots_and_revisions]

        project_ids = {item["project_id"] for item in snapshots}
        generations = {item["activation_generation"] for item in snapshots}
        if len(project_ids) != 1:
            raise ValueError("Report package cannot combine different project identities.")
        if len(generations) != 1:
            raise ValueError("Report package cannot combine different activation generations.")

        source_identities = [item["source_identity"] for item in snapshots]
        if len(set(source_identities)) != len(source_identities):
            raise ValueError("Report package contains duplicate source identities.")

        bases = [_revision_basis(item) for item in revisions]
        canonical_basis = bases[0]
        if any(item != canonical_basis for item in bases[1:]):
            raise ValueError(
                "Report package source revisions are incompatible: model, topology, "
                "instrumentation or protection revisions differ."
            )

        included = tuple(sorted({item["discipline"] for item in snapshots}))
        unknown = tuple(item for item in included if item not in _REQUIRED_DISCIPLINES)
        if unknown:
            raise ValueError(f"Unsupported report disciplines: {', '.join(unknown)}.")
        missing = tuple(item for item in _REQUIRED_DISCIPLINES if item not in included)
        if missing and not allow_partial:
            raise ValueError(
                "Complete engineering package is missing discipline reports: "
                + ", ".join(missing)
                + ". Set allow_partial=True only when a clearly marked partial package is intended."
            )

        ordered = tuple(sorted(snapshots, key=lambda item: (item["discipline"], item["source_identity"])))
        source_documents: list[dict[str, Any]] = []
        study_archive_records: list[dict[str, Any]] = []
        study_execution_records: list[dict[str, Any]] = []
        for item in ordered:
            canonical_document = json.dumps(
                item, sort_keys=True, separators=(",", ":"),
                ensure_ascii=False, allow_nan=False,
            )
            source_documents.append({
                "discipline": item["discipline"],
                "source_identity": item["source_identity"],
                "source_revision": item["source_revision"],
                "document_sha256": hashlib.sha256(canonical_document.encode("utf-8")).hexdigest(),
            })
            if item["discipline"] != "studies":
                continue
            for section in item.get("sections", ()):
                if not isinstance(section, Mapping):
                    continue
                for record in section.get("records", ()):
                    if not isinstance(record, Mapping):
                        continue
                    source = record.get("source")
                    if source not in {"live", "archive"}:
                        continue
                    execution_id = record.get("execution_record_id")
                    if source == "archive" and not execution_id:
                        execution_id = record.get("record_id")
                    if not isinstance(execution_id, str) or not execution_id.strip():
                        raise ValueError("Study report lineage requires an exact execution_record_id.")
                    execution = {
                        "source": source,
                        "execution_record_id": execution_id,
                        "study_id": record.get("study_id"),
                        "project_id": record.get("project_id"),
                        "activation_generation": record.get("activation_generation"),
                        "saved_at": record.get("saved_at"),
                        "source_identity": item["source_identity"],
                    }
                    study_execution_records.append(execution)
                    if source == "archive":
                        archive_id = record.get("record_id")
                        saved_at = record.get("saved_at")
                        if not isinstance(archive_id, str) or not archive_id.strip():
                            raise ValueError("Archived Study report lineage requires its exact archive record ID.")
                        if not isinstance(saved_at, str) or not saved_at.strip():
                            raise ValueError("Archived Study report lineage requires the archive saved_at timestamp.")
                        study_archive_records.append({
                            **execution,
                            "archive_record_id": archive_id,
                            "archive_integrity_status": record.get("archive_integrity_status", "unverified"),
                            "archive_integrity_message": record.get("archive_integrity_message", ""),
                            "evidence_eligible": record.get("evidence_eligible", False),
                            "eligibility_reasons": record.get("eligibility_reasons", ()),
                        })
        lineage = {
            "schema": "gridforge.engineering-report-lineage",
            "schema_version": 1,
            "source_documents": source_documents,
            "study_execution_records": sorted(
                study_execution_records,
                key=lambda item: (item["source"], item["execution_record_id"], item["source_identity"]),
            ),
            "study_archive_records": sorted(
                study_archive_records,
                key=lambda item: (item["archive_record_id"], item["source_identity"]),
            ),
        }
        project_id = next(iter(project_ids))
        generation = next(iter(generations))
        identity_material = {
            "project_id": project_id,
            "activation_generation": generation,
            "revision_basis": canonical_basis,
            "documents": ordered,
            "lineage": lineage,
        }
        canonical = json.dumps(
            identity_material,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        package_id = f"engineering-report-package:{project_id}:{generation}:{digest}"
        status = "complete" if not missing else "partial"
        return EngineeringReportPackage(
            package_id=package_id,
            title=title.strip(),
            project_id=project_id,
            activation_generation=generation,
            revision_basis=canonical_basis,
            disciplines=included,
            missing_disciplines=missing,
            documents=ordered,
            lineage=lineage,
            status=status,
        )


def build_engineering_report_package(
    documents: tuple[Any, ...] | list[Any],
    *,
    title: str = "Engineering Evidence Package",
    allow_partial: bool = False,
) -> EngineeringReportPackage:
    """Convenience entry point for deterministic report package assembly."""
    return EngineeringReportPackageBuilder.build(
        documents,
        title=title,
        allow_partial=allow_partial,
    )


__all__ = [
    "EngineeringReportPackage",
    "EngineeringReportPackageBuilder",
    "build_engineering_report_package",
]
