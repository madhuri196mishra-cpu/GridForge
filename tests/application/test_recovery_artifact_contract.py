from __future__ import annotations

import json

import pytest

from core.application.bootstrap import create_application
from core.application.command_manager import CommandManager
from core.application.recovery import inspect_recovery_artifact
from core.network.network import Network


def _manager_with_artifact(tmp_path):
    manager = CommandManager(context=None)
    manager.configure_recovery(
        snapshot_provider=lambda: {
            "schema": "gridforge.application-draft-recovery.v1",
            "kind": "application-draft-networks",
            "project_id": "project-recovery-contract",
            "project_path": "/projects/recovery-contract",
            "activation_generation": 7,
            "active_document_id": "document-recovery-contract",
            "draft_networks": {"documents": []},
            "draft_network": None,
        },
        recovery_directory=tmp_path,
    )
    manager._mark_degraded(RuntimeError("injected rollback failure"))
    return manager


def test_recovery_artifact_persists_project_scope_and_verified_digests(tmp_path) -> None:
    manager = _manager_with_artifact(tmp_path)
    record = manager.recovery_record

    assert record is not None
    assert record["schema"] == "gridforge.recovery-snapshot.v2"
    assert record["artifact_path"]
    assert record["snapshot_sha256"]
    assert record["artifact_sha256"]

    inspected = inspect_recovery_artifact(record["artifact_path"])
    assert inspected.verification_status == "VERIFIED"
    assert inspected.integrity_state == "DEGRADED"
    assert inspected.project_id == "project-recovery-contract"
    assert inspected.activation_generation == 7
    assert inspected.active_document_id == "document-recovery-contract"
    assert inspected.snapshot is not None
    assert inspected.snapshot["kind"] == "application-draft-networks"


def test_recovery_artifact_inspection_rejects_snapshot_tampering(tmp_path) -> None:
    manager = _manager_with_artifact(tmp_path)
    record = manager.recovery_record
    assert record is not None
    artifact_path = record["artifact_path"]

    payload = json.loads(open(artifact_path, encoding="utf-8").read())
    payload["snapshot"]["project_id"] = "different-project"
    with open(artifact_path, "w", encoding="utf-8") as stream:
        json.dump(payload, stream)

    with pytest.raises(ValueError, match="snapshot SHA-256"):
        inspect_recovery_artifact(artifact_path)


def test_legacy_recovery_artifact_is_inspectable_but_not_claimed_verified(tmp_path) -> None:
    artifact_path = tmp_path / "legacy-recovery.json"
    artifact_path.write_text(
        json.dumps({
            "schema": "gridforge.recovery-snapshot.v1",
            "captured_at": "2026-12-25T00:00:00+00:00",
            "integrity_state": "DEGRADED",
            "failure_type": "RuntimeError",
            "failure_message": "legacy rollback failure",
            "snapshot": {"kind": "application-draft-networks"},
            "artifact_path": str(artifact_path),
            "capture_error": None,
        }),
        encoding="utf-8",
    )

    inspected = inspect_recovery_artifact(artifact_path)
    assert inspected.verification_status == "LEGACY_UNVERIFIED"
    assert inspected.integrity_state == "DEGRADED"
    assert inspected.snapshot is not None


def test_recovery_artifact_inspection_never_replays_draft_state(tmp_path) -> None:
    manager = _manager_with_artifact(tmp_path)
    record = manager.recovery_record
    assert record is not None

    inspected = inspect_recovery_artifact(record["artifact_path"])

    assert inspected.project_id == "project-recovery-contract"
    assert manager.integrity_state == "DEGRADED"
    assert manager.recovery_record["snapshot"]["project_id"] == "project-recovery-contract"

def test_application_draft_recovery_snapshot_retains_project_and_document_scope() -> None:
    application = create_application(Network())
    try:
        application.new_project("Recovery Scope", project_id="project-recovery-scope")
        snapshot = application._recovery_snapshot()

        assert snapshot["schema"] == "gridforge.application-draft-recovery.v1"
        assert snapshot["project_id"] == "project-recovery-scope"
        assert snapshot["activation_generation"] == application.project_lifecycle.activation_generation
        assert snapshot["active_document_id"] is None
        assert snapshot["draft_network"] is None
    finally:
        application.shutdown(wait=False)


def test_recovery_artifact_inspection_rejects_envelope_tampering(tmp_path) -> None:
    manager = _manager_with_artifact(tmp_path)
    record = manager.recovery_record
    assert record is not None
    artifact_path = record["artifact_path"]

    with open(artifact_path, encoding="utf-8") as stream:
        payload = json.load(stream)
    payload["failure_message"] = "rewritten diagnostic"
    with open(artifact_path, "w", encoding="utf-8") as stream:
        json.dump(payload, stream)

    with pytest.raises(ValueError, match="envelope SHA-256"):
        inspect_recovery_artifact(artifact_path)
