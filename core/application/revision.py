# ============================================================
# File: core/application/revision.py
# GridForge V2 — Immutable Project Revision Snapshot
# Author: Subhendu Mishra
# ============================================================

"""Immutable revision state exposed by the Application layer."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping


@dataclass(frozen=True, slots=True)
class ProjectRevision:
    """Immutable revision counters for one active project state."""

    model_revision: int = 0
    topology_revision: int = 0
    presentation_revision: int = 0
    persisted_revision: int = 0
    instrumentation_revision: int = 0
    protection_equipment_revision: int = 0
    protection_configuration_revision: int = 0

    def matches_study_state(self, other: object) -> bool:
        """Whether two snapshots describe the same numerical study input state.

        Persistence bookkeeping and SLD presentation revisions are deliberately
        excluded: neither changes the committed electrical model/topology consumed
        by numerical study preparation. Project identity and activation generation
        are checked by the Application read boundary alongside this comparison.
        """
        return (
            isinstance(other, ProjectRevision)
            and self.model_revision == other.model_revision
            and self.topology_revision == other.topology_revision
        )

    def __post_init__(self) -> None:
        for name in (
            "model_revision",
            "topology_revision",
            "presentation_revision",
            "persisted_revision",
            "instrumentation_revision",
            "protection_equipment_revision",
            "protection_configuration_revision",
        ):
            value = getattr(self, name)
            if not isinstance(value, int) or isinstance(value, bool):
                raise TypeError(f"{name} must be an integer.")
            if value < 0:
                raise ValueError(f"{name} must not be negative.")

@dataclass(frozen=True, slots=True)
class DocumentRevision:
    """Monotonic revision counters for one persistent SLD document."""

    document_revision: int = 0
    engineering_revision: int = 0
    presentation_revision: int = 0

    def __post_init__(self) -> None:
        for name in ("document_revision", "engineering_revision", "presentation_revision"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"{name} must be an integer.")
            if value < 0:
                raise ValueError(f"{name} must not be negative.")

    def to_dict(self) -> dict[str, int]:
        return {
            "document_revision": self.document_revision,
            "engineering_revision": self.engineering_revision,
            "presentation_revision": self.presentation_revision,
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "DocumentRevision":
        if not isinstance(value, Mapping):
            raise TypeError("Document revision metadata must be a mapping.")
        expected = {"document_revision", "engineering_revision", "presentation_revision"}
        if set(value) != expected:
            raise ValueError("Document revision metadata has an invalid field set.")
        return cls(
            document_revision=value["document_revision"],
            engineering_revision=value["engineering_revision"],
            presentation_revision=value["presentation_revision"],
        )


__all__ = ["ProjectRevision", "DocumentRevision"]
