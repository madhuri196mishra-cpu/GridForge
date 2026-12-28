from __future__ import annotations

import json

from core.application.study_result_export import StudyResultExportService


def _rows(payload):
    document = {
        "execution_source": "LIVE",
        "provenance": {},
        "metadata": {},
        "result": payload,
    }
    return list(StudyResultExportService._csv_rows(document))


def test_protection_csv_keeps_scenario_outcome_when_evidence_is_empty():
    rows = _rows({
        "fault_scenarios": [{
            "scenario_id": "fault-01",
            "configuration": {"fault_bus_id": "BUS-1", "fault_type": "three_phase"},
            "short_circuit_result": {"status": "failed", "success": False},
            "relay_evaluation_completed": False,
            "measurement_samples": [],
            "execution": {"decisions": [], "diagnostics": ["No compatible CT sample"]},
            "coordination_diagnostics": [],
            "transient_coordination_diagnostics": [],
            "coordination_report": None,
            "transient_coordination_report": None,
        }]
    })

    scenario_rows = [row for row in rows if row[0] == "protection_scenario"]
    assert len(scenario_rows) == 1
    assert scenario_rows[0][1] == "fault-01"
    details = json.loads(scenario_rows[0][2])
    assert details["fault_bus_id"] == "BUS-1"
    assert details["short_circuit_success"] is False
    assert details["measurement_sample_count"] == 0
    assert details["relay_decision_count"] == 0
    assert details["diagnostic_count"] == 1
    assert not any(row[0] == "protection_measurement_sample" for row in rows)


def test_protection_csv_emits_sample_decision_and_diagnostic_evidence_rows():
    rows = _rows({
        "fault_scenarios": [{
            "scenario_id": "fault-02",
            "configuration": {"fault_bus_id": "BUS-2", "fault_type": "single_line_ground"},
            "short_circuit_result": {"status": "completed", "success": True},
            "relay_evaluation_completed": True,
            "measurement_samples": [{"binding_id": "ct-binding-1", "value": 1250.0, "unit": "A"}],
            "execution": {
                "decisions": [{"element_id": "relay-element-1", "function_code": "51", "trip": True}],
                "diagnostics": [],
            },
            "coordination_diagnostics": ["CTI not graded"],
            "transient_coordination_diagnostics": [],
            "coordination_report": None,
            "transient_coordination_report": None,
        }]
    })

    types = [row[0] for row in rows]
    assert "protection_scenario" in types
    assert "protection_measurement_sample" in types
    assert "protection_decision" in types
    assert "protection_diagnostic" in types
    sample = next(row for row in rows if row[0] == "protection_measurement_sample")
    assert sample[1] == "fault-02:ct-binding-1"
    assert json.loads(sample[2])["value"] == 1250.0
