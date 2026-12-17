from __future__ import annotations

from uuid import uuid4

from core.application.revision import ProjectRevision
from core.application.study import StudyResult
from core.application.study_result_export import StudyResultExportService
from core.measurement.protection_scenario_measurement import ProtectionScenarioMeasurementSample
from core.persistence.study_result_archive import StudyResultArchive


def test_protection_sample_json_export_has_live_archive_payload_parity(tmp_path):
    sample = ProtectionScenarioMeasurementSample(
        scenario_id="fault-01",
        binding_id="ct-binding-a",
        protection_element_id="relay-a",
        relay_input_id="phase-a-current",
        channel_id="channel-a",
        instrument_id="ct-a",
        quantity_key="conductor_currents.phase-a",
        phase_or_sequence="A",
        value=125.0 - 2.5j,
        unit="A",
        reference_basis_id="CT_SECONDARY_A:ct-a:channel-a:400",
        provenance={
            "project_id": "project-1",
            "activation_generation": 2,
            "topology_revision": 9,
            "instrument_association_id": "association-a",
        },
    )
    result = StudyResult(
        study_id=uuid4(),
        project_id="project-1",
        activation_generation=2,
        source_revision=ProjectRevision(
            model_revision=4,
            topology_revision=9,
            instrumentation_revision=3,
            protection_configuration_revision=5,
        ),
        study_type="protection",
        status="completed",
        value={
            "fault_scenarios": [{
                "scenario_id": "fault-01",
                "measurement_samples": (sample,),
                "execution": {"decisions": (), "diagnostics": ()},
            }]
        },
        metadata={"scenario_count": 1},
    )

    live_document = StudyResultExportService.build_document(result)
    archive = StudyResultArchive(tmp_path)
    archive.save(result)
    restored = archive.load_all("project-1", activation_generation=2, study_id=result.study_id)
    assert len(restored) == 1
    archived_document = StudyResultExportService.build_document(restored[0])

    # Execution evidence must not change merely because it crossed the archive
    # boundary. Only the outer source/freshness envelope is expected to differ.
    assert archived_document["result"] == live_document["result"]
    assert archived_document["metadata"] == live_document["metadata"]
    assert archived_document["provenance"]["study_id"] == live_document["provenance"]["study_id"]
    assert archived_document["provenance"]["source_revision"] == live_document["provenance"]["source_revision"]
    assert live_document["execution_source"] == "LIVE"
    assert archived_document["execution_source"] == "ARCHIVE"
    assert archived_document["provenance"]["freshness"] == "ARCHIVED"


def test_live_dataclass_export_retains_archive_type_identity():
    sample = ProtectionScenarioMeasurementSample(
        scenario_id="fault-02",
        binding_id="ct-binding-b",
        protection_element_id="relay-b",
        relay_input_id="phase-b-current",
        channel_id="channel-b",
        instrument_id="ct-b",
        quantity_key="conductor_currents.phase-b",
        phase_or_sequence="B",
        value=80.0,
        unit="A",
        reference_basis_id="CT_SECONDARY_B:ct-b:channel-b:200",
        provenance={"project_id": "project-2", "activation_generation": 1},
    )

    document = StudyResultExportService.build_document(
        StudyResult(
            study_id=uuid4(),
            project_id="project-2",
            activation_generation=1,
            source_revision=ProjectRevision(),
            study_type="protection",
            status="completed",
            value={"measurement_samples": (sample,)},
        )
    )
    encoded_sample = document["result"]["measurement_samples"][0]
    assert encoded_sample["$dataclass"].endswith("ProtectionScenarioMeasurementSample")
    assert encoded_sample["fields"]["binding_id"] == "ct-binding-b"
    assert encoded_sample["fields"]["provenance"]["project_id"] == "project-2"
