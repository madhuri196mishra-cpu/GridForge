"""Typed recovery state and durable artifact inspection contracts.

Recovery artifacts are diagnostic snapshots of volatile Application authoring
state. They are never replayed as Core state and cannot replace the canonical
project package during recovery.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Callable, Mapping

if TYPE_CHECKING:
    from .application import Application
    from .project import ProjectContext


def recovery_payload_sha256(value: Any) -> str:
    """Return a stable SHA-256 over canonical JSON-compatible recovery data."""
    encoded = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True, slots=True)
class RecoveryArtifactInspection:
    """Detached, read-only inspection of a persisted recovery artifact."""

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
    snapshot_sha256: str | None
    artifact_sha256: str | None
    snapshot: Mapping[str, Any] | None


def inspect_recovery_artifact(path: str | Path) -> RecoveryArtifactInspection:
    """Read and verify a recovery artifact without replaying or mutating it.

    Version-1 artifacts predate checksums and are explicitly classified as
    LEGACY_UNVERIFIED. Version-2 artifacts require both snapshot and envelope
    digests. This function never activates a project or applies draft data.
    """
    source = Path(path).expanduser()
    if not source.is_file():
        raise FileNotFoundError(f"GridForge recovery artifact does not exist: {source}")
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"GridForge recovery artifact cannot be read as JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError("GridForge recovery artifact root must be a JSON object.")

    schema = payload.get("schema")
    if schema not in {"gridforge.recovery-snapshot.v1", "gridforge.recovery-snapshot.v2"}:
        raise ValueError(f"Unsupported GridForge recovery artifact schema: {schema!r}.")
    if payload.get("integrity_state") != "DEGRADED":
        raise ValueError("Recovery artifact does not record a DEGRADED command boundary.")

    snapshot = payload.get("snapshot")
    if snapshot is not None and not isinstance(snapshot, dict):
        raise ValueError("Recovery artifact snapshot must be an object or null.")

    snapshot_digest = payload.get("snapshot_sha256")
    artifact_digest = payload.get("artifact_sha256")
    if schema.endswith(".v2"):
        if snapshot is None:
            if snapshot_digest is not None:
                raise ValueError("Recovery artifact has a snapshot digest but no snapshot.")
        elif snapshot_digest != recovery_payload_sha256(snapshot):
            raise ValueError("Recovery artifact snapshot SHA-256 does not match its contents.")
        unsigned = dict(payload)
        unsigned.pop("artifact_sha256", None)
        if not isinstance(artifact_digest, str) or artifact_digest != recovery_payload_sha256(unsigned):
            raise ValueError("Recovery artifact envelope SHA-256 does not match its contents.")
        verification_status = "VERIFIED"
    else:
        verification_status = "LEGACY_UNVERIFIED"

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

    detached_snapshot = None if snapshot is None else MappingProxyType(deepcopy(snapshot))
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
        snapshot_sha256=snapshot_digest if isinstance(snapshot_digest, str) else None,
        artifact_sha256=artifact_digest if isinstance(artifact_digest, str) else None,
        snapshot=detached_snapshot,
    )


@dataclass(frozen=True, slots=True)
class ApplicationRecoveryStatus:
    """Immutable summary of command and project-lifecycle recovery state."""

    command_integrity_state: str
    project_lifecycle_state: str
    project_id: str | None
    activation_generation: int
    recovery_artifact_available: bool
    recovery_required: bool

    @property
    def recovery_reason(self) -> str | None:
        """Return a stable, non-sensitive reason code for UI presentation."""
        if self.command_integrity_state == "DEGRADED":
            return "COMMAND_BOUNDARY_DEGRADED"
        if self.project_lifecycle_state == "ROLLBACK_FAILED":
            return "PROJECT_ACTIVATION_ROLLBACK_FAILED"
        return None


@dataclass(frozen=True, slots=True)
class ApplicationRecoveryComposition:
    """Composition-owner hooks for restoring and validating a replacement.

    The configure callback runs on the fresh Application before the canonical
    package is opened. It must install the complete presentation persistence
    and activation contracts, including the collection contract and the fresh
    workspace/SLD activation dependencies.

    The synchronize callback publishes the committed workspace transition to
    candidate-shell projections after Application activation. The validate
    callback then verifies that the workspace adopted the restored collection
    and persisted active-document identity. The commit callback publishes the
    candidate shell only after all recovery checks pass. The dispose callback
    tears down all candidate UI resources if configuration, activation,
    validation, or commit fails. UI-specific lifecycle management stays
    outside Core.
    """

    configure_replacement: Callable[["Application"], None]
    synchronize_replacement: Callable[["Application", "ProjectContext"], None]
    validate_replacement: Callable[["Application", "ProjectContext"], None]
    commit_replacement: Callable[["Application"], None]
    dispose_replacement: Callable[["Application"], None]

    def __post_init__(self) -> None:
        if not callable(self.configure_replacement):
            raise TypeError("configure_replacement must be callable.")
        if not callable(self.synchronize_replacement):
            raise TypeError("synchronize_replacement must be callable.")
        if not callable(self.validate_replacement):
            raise TypeError("validate_replacement must be callable.")
        if not callable(self.commit_replacement):
            raise TypeError("commit_replacement must be callable.")
        if not callable(self.dispose_replacement):
            raise TypeError("dispose_replacement must be callable.")


__all__ = [
    "ApplicationRecoveryStatus",
    "ApplicationRecoveryComposition",
    "RecoveryArtifactInspection",
    "inspect_recovery_artifact",
    "recovery_payload_sha256",
]
