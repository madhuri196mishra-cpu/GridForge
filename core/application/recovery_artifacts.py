"""Operator-facing catalog and lifecycle for volatile recovery artifacts.

Artifacts are diagnostic evidence only. This module never applies a snapshot to
Core and never participates in canonical project-package recovery.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import tempfile
from types import MappingProxyType
from typing import Any, Mapping


_SUPPORTED_SCHEMAS = frozenset({
    "gridforge.recovery-snapshot.v1",
    "gridforge.recovery-snapshot.v2",
})


def _canonical_sha256(value: Any) -> str:
    encoded = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _freeze(value: Any) -> Any:
    if isinstance(value, dict):
        return MappingProxyType({str(key): _freeze(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze(item) for item in value)
    return value


@dataclass(frozen=True, slots=True)
class RecoveryArtifactInspection:
    """Detached, read-only evidence extracted from one persisted artifact."""

    source_path: str
    schema: str
    verification_status: str
    captured_at: str
    integrity_state: str
    failure_type: str
    failure_message: str
    project_id: str | None
    activation_generation: int | None
    active_document_id: str | None
    snapshot: Mapping[str, Any] | None
    size_bytes: int


@dataclass(frozen=True, slots=True)
class RecoveryArtifactCatalogEntry:
    """One artifact row suitable for an operator-facing recovery catalog."""

    path: str
    captured_at: str
    modified_at: str
    size_bytes: int
    project_id: str | None
    verification_status: str
    schema: str | None
    failure_type: str
    inspection_error: str | None = None


@dataclass(frozen=True, slots=True)
class RecoveryArtifactMaintenanceResult:
    """Explicit result of an export, discard, or retention preview/action."""

    operation: str
    affected_paths: tuple[str, ...]
    dry_run: bool


def inspect_recovery_artifact(path: str | Path) -> RecoveryArtifactInspection:
    """Inspect a v1/v2 artifact without replaying, mutating, or activating it."""
    source = Path(path).expanduser()
    if source.is_symlink() or not source.is_file():
        raise FileNotFoundError(f"GridForge recovery artifact is not a regular file: {source}")
    try:
        raw = source.read_text(encoding="utf-8")
        payload = json.loads(raw)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"GridForge recovery artifact cannot be read: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError("GridForge recovery artifact root must be a JSON object.")
    schema = payload.get("schema")
    if schema not in _SUPPORTED_SCHEMAS:
        raise ValueError(f"Unsupported GridForge recovery artifact schema: {schema!r}.")
    if payload.get("integrity_state") != "DEGRADED":
        raise ValueError("Recovery artifact does not record a DEGRADED command boundary.")
    snapshot = payload.get("snapshot")
    if snapshot is not None and not isinstance(snapshot, dict):
        raise ValueError("Recovery artifact snapshot must be an object or null.")

    verification_status = "LEGACY_UNVERIFIED"
    if schema.endswith(".v2"):
        snapshot_digest = payload.get("snapshot_sha256")
        artifact_digest = payload.get("artifact_sha256")
        if snapshot is None:
            if snapshot_digest is not None:
                raise ValueError("Recovery artifact has a snapshot digest but no snapshot.")
        elif snapshot_digest != _canonical_sha256(snapshot):
            raise ValueError("Recovery artifact snapshot SHA-256 does not match its contents.")
        unsigned = dict(payload)
        unsigned.pop("artifact_sha256", None)
        if not isinstance(artifact_digest, str) or artifact_digest != _canonical_sha256(unsigned):
            raise ValueError("Recovery artifact envelope SHA-256 does not match its contents.")
        verification_status = "VERIFIED"

    project_id = snapshot.get("project_id") if isinstance(snapshot, dict) else None
    generation = snapshot.get("activation_generation") if isinstance(snapshot, dict) else None
    document_id = snapshot.get("active_document_id") if isinstance(snapshot, dict) else None
    if project_id is not None and (not isinstance(project_id, str) or not project_id.strip()):
        raise ValueError("Recovery artifact project_id must be a non-empty string or null.")
    if generation is not None and (
        isinstance(generation, bool) or not isinstance(generation, int) or generation < 0
    ):
        raise ValueError("Recovery artifact activation_generation must be a non-negative integer or null.")
    if document_id is not None and (not isinstance(document_id, str) or not document_id.strip()):
        raise ValueError("Recovery artifact active_document_id must be a non-empty string or null.")

    stat = source.stat()
    return RecoveryArtifactInspection(
        source_path=str(source.resolve()),
        schema=schema,
        verification_status=verification_status,
        captured_at=str(payload.get("captured_at", "")),
        integrity_state="DEGRADED",
        failure_type=str(payload.get("failure_type", "")),
        failure_message=str(payload.get("failure_message", "")),
        project_id=project_id,
        activation_generation=generation,
        active_document_id=document_id,
        snapshot=None if snapshot is None else _freeze(snapshot),
        size_bytes=stat.st_size,
    )


class RecoveryArtifactStore:
    """Discover, inspect, export, discard and prune artifacts under one directory.

    Discard requires an explicit confirmation flag. Retention cleanup is a
    preview by default and only removes artifacts that pass inspection. Invalid
    or legacy evidence is never silently deleted by a retention pass.
    """

    def __init__(
        self,
        directory: str | Path,
        *,
        max_age_days: int = 30,
        max_artifacts: int = 100,
    ) -> None:
        if isinstance(max_age_days, bool) or not isinstance(max_age_days, int) or max_age_days < 1:
            raise ValueError("max_age_days must be a positive integer.")
        if isinstance(max_artifacts, bool) or not isinstance(max_artifacts, int) or max_artifacts < 1:
            raise ValueError("max_artifacts must be a positive integer.")
        self._directory = Path(directory).expanduser()
        self._max_age_days = max_age_days
        self._max_artifacts = max_artifacts

    @property
    def directory(self) -> Path:
        return self._directory

    def _root(self) -> Path:
        self._directory.mkdir(parents=True, exist_ok=True)
        return self._directory.resolve()

    def _managed_file(self, path: str | Path) -> Path:
        root = self._root()
        candidate = Path(path).expanduser()
        if not candidate.is_absolute():
            candidate = root / candidate
        if candidate.is_symlink():
            raise ValueError("Recovery artifact operations do not follow symbolic links.")
        resolved = candidate.resolve(strict=True)
        if resolved.parent != root or not resolved.is_file() or resolved.suffix.lower() != ".json":
            raise ValueError("Path is not a managed GridForge recovery artifact.")
        return resolved

    def list_artifacts(self) -> tuple[RecoveryArtifactCatalogEntry, ...]:
        """List regular JSON artifacts, retaining unreadable entries as visible evidence."""
        root = self._root()
        entries: list[RecoveryArtifactCatalogEntry] = []
        for candidate in root.iterdir():
            if candidate.is_symlink() or not candidate.is_file() or candidate.suffix.lower() != ".json":
                continue
            stat = candidate.stat()
            modified = datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat()
            try:
                inspected = inspect_recovery_artifact(candidate)
                entries.append(RecoveryArtifactCatalogEntry(
                    path=str(candidate.resolve()),
                    captured_at=inspected.captured_at,
                    modified_at=modified,
                    size_bytes=stat.st_size,
                    project_id=inspected.project_id,
                    verification_status=inspected.verification_status,
                    schema=inspected.schema,
                    failure_type=inspected.failure_type,
                ))
            except (OSError, ValueError) as exc:
                entries.append(RecoveryArtifactCatalogEntry(
                    path=str(candidate.resolve()),
                    captured_at="",
                    modified_at=modified,
                    size_bytes=stat.st_size,
                    project_id=None,
                    verification_status="UNREADABLE",
                    schema=None,
                    failure_type="",
                    inspection_error=f"{type(exc).__name__}: {exc}",
                ))
        entries.sort(key=lambda item: (item.modified_at, item.path), reverse=True)
        return tuple(entries)

    def inspect(self, path: str | Path) -> RecoveryArtifactInspection:
        """Inspect one catalogued artifact; inspection never applies its snapshot."""
        return inspect_recovery_artifact(self._managed_file(path))

    def export(self, source: str | Path, destination: str | Path) -> Path:
        """Copy one inspected artifact to a new destination without overwriting."""
        managed = self._managed_file(source)
        inspect_recovery_artifact(managed)
        target = Path(destination).expanduser()
        if target.exists() or target.is_symlink():
            raise FileExistsError(f"Recovery artifact export destination already exists: {target}")
        parent = target.parent.resolve()
        if not parent.is_dir():
            raise FileNotFoundError(f"Recovery artifact export directory does not exist: {parent}")
        root = self._root()
        if parent == root or root in parent.parents:
            raise ValueError("Recovery artifact exports must be outside the managed recovery directory.")
        data = managed.read_bytes()
        temporary_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb", dir=parent, prefix=".gridforge-export-", suffix=".tmp", delete=False
            ) as stream:
                temporary_path = stream.name
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            # Verify the exact staged bytes, not merely the source path inspected
            # above; this also rechecks v2 checksums after a concurrent source edit.
            inspect_recovery_artifact(temporary_path)
            # link() is exclusive: a destination created concurrently is never replaced.
            os.link(temporary_path, target)
            os.unlink(temporary_path)
            temporary_path = None
        finally:
            if temporary_path is not None:
                try:
                    os.unlink(temporary_path)
                except OSError:
                    pass
        return target

    def discard(self, path: str | Path, *, confirmed: bool = False) -> RecoveryArtifactMaintenanceResult:
        """Delete exactly one managed artifact after an explicit operator confirmation."""
        if confirmed is not True:
            raise PermissionError("Discard requires confirmed=True after operator review.")
        managed = self._managed_file(path)
        managed.unlink()
        return RecoveryArtifactMaintenanceResult("discard", (str(managed),), False)

    def prune(
        self,
        *,
        now: datetime | None = None,
        dry_run: bool = True,
    ) -> RecoveryArtifactMaintenanceResult:
        """Preview or execute retention cleanup; unreadable artifacts are preserved."""
        if not isinstance(dry_run, bool):
            raise TypeError("dry_run must be a boolean.")
        reference = now or datetime.now(timezone.utc)
        if reference.tzinfo is None:
            raise ValueError("now must be timezone-aware.")
        root = self._root()
        valid: list[tuple[Path, datetime]] = []
        for candidate in root.iterdir():
            if candidate.is_symlink() or not candidate.is_file() or candidate.suffix.lower() != ".json":
                continue
            try:
                inspect_recovery_artifact(candidate)
            except (OSError, ValueError):
                continue
            modified = datetime.fromtimestamp(candidate.stat().st_mtime, timezone.utc)
            valid.append((candidate, modified))
        valid.sort(key=lambda item: (item[1], item[0].name), reverse=True)
        cutoff = reference.astimezone(timezone.utc) - timedelta(days=self._max_age_days)
        keep = {path for path, modified in valid[:self._max_artifacts] if modified >= cutoff}
        # Retain newest in-limit items; items outside the age window or count cap
        # are eligible. A malformed artifact is deliberately not in this set.
        eligible = tuple(path for path, _ in valid if path not in keep)
        if not dry_run:
            for path in eligible:
                path.unlink(missing_ok=True)
        return RecoveryArtifactMaintenanceResult(
            "retention_prune",
            tuple(str(path.resolve()) for path in eligible),
            dry_run,
        )


__all__ = [
    "RecoveryArtifactInspection",
    "RecoveryArtifactCatalogEntry",
    "RecoveryArtifactMaintenanceResult",
    "RecoveryArtifactStore",
    "inspect_recovery_artifact",
]
