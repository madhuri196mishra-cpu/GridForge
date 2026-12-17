"""Validated, UI-owned persistence for engineering workspace preferences.

Workspace preferences are presentation state. They are intentionally stored
outside project packages, Application revisions, and Core engineering data.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
import math
from typing import Any

from ui.core.qt import QSettings

from .workspace_defaults import (
    CONTROL_WORKSPACE_ID,
    PROTECTION_WORKSPACE_ID,
    SLD_WORKSPACE_ID,
    STUDY_WORKSPACE_ID,
    get_default_workspace,
)

WORKSPACE_PREFERENCE_SCHEMA_VERSION = 1

# Splitter identifiers are stable presentation contracts, not widget names.
SUPPORTED_SPLITTERS: dict[str, frozenset[str]] = {
    SLD_WORKSPACE_ID: frozenset({"body", "center", "sidebar"}),
    CONTROL_WORKSPACE_ID: frozenset({"body", "left", "center", "sidebar", "bottom"}),
    PROTECTION_WORKSPACE_ID: frozenset({"body", "left", "center", "sidebar", "bottom"}),
    STUDY_WORKSPACE_ID: frozenset({"body", "left", "center", "sidebar", "bottom"}),
}

MAX_SPLITTER_EXTENT = 20000
MIN_SPLITTER_CHILDREN = 2


@dataclass(frozen=True, slots=True)
class WorkspacePreferences:
    """Immutable presentation preferences scoped to one canonical workspace."""

    workspace_id: str
    region_visibility: Mapping[str, bool] = field(default_factory=dict)
    splitter_sizes: Mapping[str, tuple[int, ...]] = field(default_factory=dict)
    splitter_proportions: Mapping[str, tuple[float, ...]] = field(default_factory=dict)
    schema_version: int = WORKSPACE_PREFERENCE_SCHEMA_VERSION

    def __post_init__(self) -> None:
        _validate_workspace_id(self.workspace_id)
        if type(self.schema_version) is not int or self.schema_version != WORKSPACE_PREFERENCE_SCHEMA_VERSION:
            raise ValueError("Unsupported workspace preference schema version.")
        if not isinstance(self.region_visibility, Mapping):
            raise TypeError("region_visibility must be a mapping.")
        if not isinstance(self.splitter_sizes, Mapping):
            raise TypeError("splitter_sizes must be a mapping.")
        if not isinstance(self.splitter_proportions, Mapping):
            raise TypeError("splitter_proportions must be a mapping.")

        allowed_regions = _region_ids(self.workspace_id)
        for region_id, visible in self.region_visibility.items():
            if not isinstance(region_id, str) or region_id not in allowed_regions:
                raise ValueError(f"Unsupported region {region_id!r} for {self.workspace_id!r}.")
            if not isinstance(visible, bool):
                raise TypeError(f"Visibility for region {region_id!r} must be bool.")

        allowed_splitters = SUPPORTED_SPLITTERS[self.workspace_id]
        for splitter_id, sizes in self.splitter_sizes.items():
            if not isinstance(splitter_id, str) or splitter_id not in allowed_splitters:
                raise ValueError(f"Unsupported splitter {splitter_id!r} for {self.workspace_id!r}.")
            _validate_splitter_values(splitter_id, sizes, integer=True)
        for splitter_id, proportions in self.splitter_proportions.items():
            if not isinstance(splitter_id, str) or splitter_id not in allowed_splitters:
                raise ValueError(f"Unsupported splitter {splitter_id!r} for {self.workspace_id!r}.")
            _validate_splitter_values(splitter_id, proportions, integer=False)

        object.__setattr__(self, "region_visibility", MappingProxyType(dict(self.region_visibility)))
        object.__setattr__(
            self,
            "splitter_sizes",
            MappingProxyType({key: tuple(values) for key, values in self.splitter_sizes.items()}),
        )
        object.__setattr__(
            self,
            "splitter_proportions",
            MappingProxyType({key: tuple(values) for key, values in self.splitter_proportions.items()}),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "workspace_id": self.workspace_id,
            "region_visibility": dict(self.region_visibility),
            "splitter_sizes": {key: list(value) for key, value in self.splitter_sizes.items()},
            "splitter_proportions": {key: list(value) for key, value in self.splitter_proportions.items()},
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any], *, expected_workspace_id: str) -> "WorkspacePreferences":
        if not isinstance(value, Mapping):
            raise TypeError("Workspace preferences must be a mapping.")
        _validate_workspace_id(expected_workspace_id)
        if type(value.get("schema_version")) is not int or value.get("schema_version") != WORKSPACE_PREFERENCE_SCHEMA_VERSION:
            raise ValueError("Unsupported workspace preference schema version.")
        if value.get("workspace_id") != expected_workspace_id:
            raise ValueError("Workspace preference identity does not match the requested workspace.")
        visibility = value.get("region_visibility", {})
        sizes = value.get("splitter_sizes", {})
        proportions = value.get("splitter_proportions", {})
        if not isinstance(visibility, Mapping) or not isinstance(sizes, Mapping) or not isinstance(proportions, Mapping):
            raise TypeError("Workspace preference sections must be mappings.")
        return cls(
            workspace_id=expected_workspace_id,
            region_visibility=dict(visibility),
            splitter_sizes={key: tuple(items) for key, items in sizes.items()},
            splitter_proportions={key: tuple(items) for key, items in proportions.items()},
            schema_version=value["schema_version"],
        )


class WorkspacePreferenceStore:
    """Persist one validated preference document per canonical workspace."""

    def __init__(self, settings: Any | None = None) -> None:
        self._settings = settings if settings is not None else QSettings("GridForge", "GridForge")

    def load(self, workspace_id: str) -> WorkspacePreferences | None:
        _validate_workspace_id(workspace_id)
        raw = self._settings.value(self._key(workspace_id), None)
        if raw is None:
            return None
        try:
            if not isinstance(raw, Mapping):
                return None
            return WorkspacePreferences.from_dict(dict(raw), expected_workspace_id=workspace_id)
        except (KeyError, TypeError, ValueError, OverflowError):
            # Invalid, stale, or cross-workspace preferences are ignored safely.
            return None

    def save(self, preferences: WorkspacePreferences) -> None:
        if not isinstance(preferences, WorkspacePreferences):
            raise TypeError("preferences must be WorkspacePreferences.")
        # Reconstruct to revalidate even if a caller supplied mutable mappings.
        validated = WorkspacePreferences.from_dict(
            preferences.to_dict(),
            expected_workspace_id=preferences.workspace_id,
        )
        self._settings.setValue(self._key(validated.workspace_id), validated.to_dict())

    def reset(self, workspace_id: str) -> None:
        """Remove only this workspace's overrides; canonical defaults remain authoritative."""
        _validate_workspace_id(workspace_id)
        self._settings.remove(self._key(workspace_id))

    def sync(self) -> None:
        self._settings.sync()

    @staticmethod
    def _key(workspace_id: str) -> str:
        _validate_workspace_id(workspace_id)
        return f"workspaces/preferences/{workspace_id}"


def _validate_workspace_id(workspace_id: str) -> None:
    if not isinstance(workspace_id, str) or not workspace_id.strip():
        raise ValueError("workspace_id must be a non-empty string.")
    if workspace_id not in {
        SLD_WORKSPACE_ID,
        CONTROL_WORKSPACE_ID,
        PROTECTION_WORKSPACE_ID,
        STUDY_WORKSPACE_ID,
    }:
        raise ValueError(f"Unsupported workspace identity: {workspace_id!r}")


def _region_ids(workspace_id: str) -> frozenset[str]:
    definition = get_default_workspace(workspace_id)
    # Header, canvas and status are structural editor regions, not hideable
    # user preferences; keep them visible through canonical workspace policy.
    immutable_regions = {"header", "canvas", "status"}
    return frozenset(
        region.region_id
        for area in definition.areas
        for region in area.editor.regions
        if region.region_id not in immutable_regions
    )


def _validate_splitter_values(splitter_id: str, values: Any, *, integer: bool) -> None:
    if not isinstance(values, (tuple, list)) or len(values) < MIN_SPLITTER_CHILDREN:
        raise ValueError(f"Splitter {splitter_id!r} requires at least two child values.")
    if integer:
        if any(type(value) is not int or value < 0 or value > MAX_SPLITTER_EXTENT for value in values):
            raise ValueError(f"Splitter {splitter_id!r} sizes must be bounded non-negative integers.")
        if sum(values) <= 0:
            raise ValueError(f"Splitter {splitter_id!r} sizes must have a positive total.")
    else:
        if any(type(value) not in (int, float) or not math.isfinite(value) or value < 0 for value in values):
            raise ValueError(f"Splitter {splitter_id!r} proportions must be finite and non-negative.")
        total = sum(values)
        if not math.isfinite(total) or total <= 0 or not math.isclose(total, 1.0, rel_tol=1e-5, abs_tol=1e-5):
            raise ValueError(f"Splitter {splitter_id!r} proportions must sum to one.")


__all__ = [
    "WORKSPACE_PREFERENCE_SCHEMA_VERSION",
    "WorkspacePreferences",
    "WorkspacePreferenceStore",
    "SUPPORTED_SPLITTERS",
]
