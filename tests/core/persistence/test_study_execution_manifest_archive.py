from uuid import uuid4

from core.application.revision import ProjectRevision
from core.application.study import StudyExecutionManifest, StudyResult
from core.persistence.study_result_archive import StudyResultArchive


def test_study_execution_manifest_round_trips_with_archive(tmp_path):
    study_id = uuid4()
    revision = ProjectRevision(
        model_revision=4,
        topology_revision=7,
        presentation_revision=2,
        persisted_revision=3,
        instrumentation_revision=1,
        protection_equipment_revision=2,
        protection_configuration_revision=5,
    )
    manifest = StudyExecutionManifest(
        study_id=study_id,
        project_id="manifest-archive-project",
        activation_generation=2,
        study_type="transient_stability",
        source_revision=revision,
        topology_revision=7,
        solver_provenance_status="not_reported",
    )
    result = StudyResult(
        study_id=study_id,
        project_id="manifest-archive-project",
        activation_generation=2,
        source_revision=revision,
        study_type="transient_stability",
        status="completed",
        value={"samples": (1.0, 2.0)},
        execution_manifest=manifest,
    )

    archive = StudyResultArchive(tmp_path)
    archive.save(result)
    restored = archive.load_latest("manifest-archive-project", 2, study_id)

    assert restored is not None
    assert restored.result.execution_manifest == manifest
    assert restored.result.execution_manifest.solver_provenance_status == "not_reported"


def test_study_execution_manifest_rejects_result_identity_mismatch():
    revision = ProjectRevision(model_revision=1, topology_revision=3)
    manifest = StudyExecutionManifest(
        study_id=uuid4(),
        project_id="manifest-mismatch-project",
        activation_generation=1,
        study_type="power_flow",
        source_revision=revision,
        topology_revision=3,
    )

    try:
        StudyResult(
            study_id=uuid4(),
            project_id="manifest-mismatch-project",
            activation_generation=1,
            source_revision=revision,
            study_type="power_flow",
            status="completed",
            execution_manifest=manifest,
        )
    except ValueError as exc:
        assert "identity does not match" in str(exc)
    else:
        raise AssertionError("mismatched execution manifest identity must be rejected")
