from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path

import pytest

from core.application.recovery_artifacts import (
    RecoveryArtifactStore,
    _canonical_sha256,
)


def _write_artifact(path: Path, *, schema: str = "gridforge.recovery-snapshot.v2") -> Path:
    snapshot = {
        "project_id": "project-1",
        "activation_generation": 4,
        "active_document_id": "document-1",
        "draft_network": {"equipment": []},
    }
    payload = {
        "schema": schema,
        "captured_at": "2026-12-25T00:00:00+00:00",
        "integrity_state": "DEGRADED",
        "failure_type": "ExecutionError",
        "failure_message": "transaction boundary degraded",
        "snapshot": snapshot,
    }
    if schema.endswith(".v2"):
        payload["snapshot_sha256"] = _canonical_sha256(snapshot)
        payload["artifact_sha256"] = _canonical_sha256(payload)
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_catalog_inspects_verified_and_legacy_artifacts(tmp_path: Path) -> None:
    store = RecoveryArtifactStore(tmp_path / "recovery")
    store.directory.mkdir(parents=True)
    _write_artifact(store.directory / "verified.json")
    _write_artifact(store.directory / "legacy.json", schema="gridforge.recovery-snapshot.v1")

    entries = store.list_artifacts()

    assert {entry.verification_status for entry in entries} == {"VERIFIED", "LEGACY_UNVERIFIED"}
    inspected = store.inspect("verified.json")
    assert inspected.project_id == "project-1"
    assert inspected.snapshot is not None
    with pytest.raises(TypeError):
        inspected.snapshot["project_id"] = "changed"


def test_catalog_keeps_unreadable_artifacts_visible(tmp_path: Path) -> None:
    store = RecoveryArtifactStore(tmp_path / "recovery")
    store.directory.mkdir(parents=True)
    (store.directory / "broken.json").write_text("{", encoding="utf-8")

    entries = store.list_artifacts()

    assert len(entries) == 1
    assert entries[0].verification_status == "UNREADABLE"
    assert entries[0].inspection_error


def test_export_is_explicit_and_never_overwrites(tmp_path: Path) -> None:
    store = RecoveryArtifactStore(tmp_path / "recovery")
    store.directory.mkdir(parents=True)
    source = _write_artifact(store.directory / "source.json")
    destination = tmp_path / "operator-export.json"

    exported = store.export(source, destination)

    assert exported == destination
    assert destination.read_bytes() == source.read_bytes()
    with pytest.raises(FileExistsError):
        store.export(source, destination)
    with pytest.raises(ValueError):
        store.export(source, store.directory / "duplicate.json")


def test_discard_requires_confirmation_and_only_removes_managed_artifact(tmp_path: Path) -> None:
    store = RecoveryArtifactStore(tmp_path / "recovery")
    store.directory.mkdir(parents=True)
    artifact = _write_artifact(store.directory / "discard.json")

    with pytest.raises(PermissionError):
        store.discard(artifact)
    result = store.discard(artifact, confirmed=True)

    assert result.operation == "discard"
    assert not artifact.exists()


def test_retention_preview_preserves_unreadable_evidence(tmp_path: Path) -> None:
    store = RecoveryArtifactStore(tmp_path / "recovery", max_age_days=2, max_artifacts=1)
    store.directory.mkdir(parents=True)
    old_valid = _write_artifact(store.directory / "old.json")
    newest_valid = _write_artifact(store.directory / "newest.json")
    unreadable = store.directory / "unreadable.json"
    unreadable.write_text("not-json", encoding="utf-8")
    old_timestamp = (datetime.now(timezone.utc) - timedelta(days=10)).timestamp()
    os.utime(old_valid, (old_timestamp, old_timestamp))
    os.utime(newest_valid, None)

    preview = store.prune(dry_run=True)

    assert str(old_valid.resolve()) in preview.affected_paths
    assert old_valid.exists()
    assert unreadable.exists()

    applied = store.prune(dry_run=False)

    assert not old_valid.exists()
    assert newest_valid.exists()
    assert unreadable.exists()
    assert applied.dry_run is False
