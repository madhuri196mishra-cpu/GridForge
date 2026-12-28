from uuid import uuid4

from core.application.read_models import StudyResultReadModel
from core.application.read_service import ArchivedStudyResultReadModel
from core.application.revision import ProjectRevision
from core.application.study_result_export import StudyResultExportService
from ui.projection.study_projection import _short_circuit_result_lines


def _earth_return_evidence():
    return {
        "TX1:HV": {
            "status": "RECONCILED",
            "transformer_id": "TX1",
            "winding": "HV",
            "neutral_terminal_label": "HV:N",
            "neutral_node_id": "TX1:HV:N",
            "earth_node_id": "TX1:HV:EARTH",
            "electrode": {
                "connection_id": "TX1-HV-ELECTRODE",
                "source_reference": "TX1",
                "impedance_ohm": 1.5 + 0.2j,
                "current_leaving_neutral_a": 12.0 + 1.0j,
                "voltage_drop_v": 18.0 + 3.0j,
                "voltage_drop_residual_v": 0.0,
            },
            "earth_return": {
                "status": "RECONCILED",
                "voltage_drop_v": 6.0 + 1.0j,
                "impedance_drop_v": 6.0 + 1.0j,
                "voltage_drop_residual_v": 0.0,
                "earth_return_segments": (
                    {
                        "connection_id": "TX1-HV-RETURN-1",
                        "from_node_id": "TX1:HV:EARTH",
                        "to_node_id": "GRID-EARTH",
                        "source_reference": "TX1",
                        "impedance_ohm": 0.5 + 0.1j,
                        "current_a": 12.0 + 1.0j,
                        "voltage_drop_v": 6.0 + 1.0j,
                        "voltage_drop_residual_v": 0.0,
                    },
                ),
            },
            "neutral_electrode_residual_a": 0.0,
            "earth_return_current_residual_a": 0.0,
            "current_reconciliation_residual_a": 0.0,
            "earth_node_kcl": {"status": "RECONCILED", "residual_a": 0.0},
            "tolerance_a": 1e-8,
        }
    }


def _read_model(value):
    return StudyResultReadModel(
        study_id=uuid4(),
        project_id="project-1",
        activation_generation=1,
        source_revision=ProjectRevision(),
        study_type="short_circuit",
        status="completed",
        value=value,
        current=True,
    )


def test_live_and_archived_study_read_models_expose_winding_earth_return_evidence():
    evidence = _earth_return_evidence()
    live = _read_model({"transformer_earth_return": evidence})
    archived = ArchivedStudyResultReadModel(
        record_id=uuid4(),
        saved_at="2026-12-17T00:00:00+00:00",
        study_id=uuid4(),
        project_id="project-1",
        activation_generation=1,
        source_revision=ProjectRevision(),
        study_type="short_circuit",
        status="completed",
        message="",
        metadata={},
        value={"$dataclass": "gridforge.ShortCircuitResult", "fields": {"transformer_earth_return": evidence}},
    )

    assert live.transformer_earth_return["TX1:HV"]["electrode"]["connection_id"] == "TX1-HV-ELECTRODE"
    assert archived.transformer_earth_return["TX1:HV"]["earth_return"]["earth_return_segments"][0]["connection_id"] == "TX1-HV-RETURN-1"


def test_short_circuit_study_detail_lines_present_winding_electrode_segment_and_residuals():
    lines = _short_circuit_result_lines({
        "success": True,
        "status": "COMPLETE",
        "fault_type": "SLG",
        "fault_bus_id": "BUS-1",
        "fault_bus_index": 0,
        "transformer_earth_return": _earth_return_evidence(),
    })

    rendered = "\n".join(lines)
    assert "Transformer TX1 / winding HV" in rendered
    assert "TX1-HV-ELECTRODE" in rendered
    assert "TX1-HV-RETURN-1" in rendered
    assert "winding current reconciliation residual" in rendered
    assert "Local earth-node KCL" in rendered


def test_study_csv_exports_transformer_winding_electrode_and_segment_records():
    document = {
        "execution_source": "LIVE",
        "provenance": {},
        "metadata": {},
        "result": {"transformer_earth_return": _earth_return_evidence()},
    }

    rows = tuple(StudyResultExportService._csv_rows(document))
    record_types = {row[0] for row in rows}
    assert "short_circuit_transformer_earth_return" in record_types
    assert "short_circuit_transformer_ground_electrode" in record_types
    assert "short_circuit_transformer_earth_return_segment" in record_types
