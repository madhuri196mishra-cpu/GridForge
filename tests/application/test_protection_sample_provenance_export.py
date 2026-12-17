from __future__ import annotations

import json

from core.application.study_result_export import StudyResultExportService


def _rows(payload):
    document = {
        "execution_source": "ARCHIVE",
        "provenance": {"freshness": "ARCHIVED"},
        "metadata": {},
        "result": payload,
    }
    return list(StudyResultExportService._csv_rows(document))


def test_protection_csv_preserves_scenario_without_measurement_evidence():
    rows = _rows({
        "fault_scenarios": [{
            "scenario_id": "fault-empty",
            "configuration": {"fault_bus_id": "BUS-1", "fault_type": "three_phase"},
            "short_circuit_result": {"status": "failed", "success": False},
            "relay_evaluation_completed": False,
            "measurement_samples": [],
            "execution": {"decisions": [], "diagnostics": ["No valid measurement sample"]},
            "coordination_diagnostics": [],
            "transient_coordination_diagnostics": [],
            "coordination_report": None,
            "transient_coordination_report": None,
        }]
    })

    scenario = next(row for row in rows if row[0] == "protection_scenario")
    details = json.loads(scenario[2])
    assert scenario[1] == "fault-empty"
    assert details["measurement_sample_count"] == 0
    assert details["short_circuit_success"] is False
    assert any(row[0] == "protection_diagnostic" for row in rows)
    assert not any(row[0] == "protection_measurement_provenance" for row in rows)


def test_protection_csv_exports_sample_identity_and_each_provenance_field():
    rows = _rows({
        "fault_scenarios": [{
            "scenario_id": "fault-02",
            "configuration": {"fault_bus_id": "BUS-2", "fault_type": "single_line_ground"},
            "short_circuit_result": {"status": "completed", "success": True},
            "relay_evaluation_completed": True,
            "measurement_samples": [{
                "$dataclass": "core.measurement.protection_scenario_measurement.ProtectionScenarioMeasurementSample",
                "fields": {
                    "scenario_id": "fault-02",
                    "binding_id": "binding-ct-1",
                    "protection_element_id": "relay-1",
                    "relay_input_id": "phase-a-current",
                    "channel_id": "channel-ct-1",
                    "instrument_id": "ct-1",
                    "quantity_key": "conductor_currents.phase-a",
                    "phase_or_sequence": "A",
                    "value": {"real": 125.0, "imaginary": -2.5},
                    "unit": "A",
                    "reference_basis_id": "CT_SECONDARY_A:ct-1:channel-ct-1:400",
                    "provenance": {
                        "project_id": "project-1",
                        "activation_generation": 3,
                        "topology_revision": 12,
                        "ct_primary_side": "P1_SIDE",
                    },
                },
            }],
            "execution": {"decisions": [], "diagnostics": []},
            "coordination_diagnostics": [],
            "transient_coordination_diagnostics": [],
            "coordination_report": None,
            "transient_coordination_report": None,
        }]
    })

    sample = next(row for row in rows if row[0] == "protection_measurement_sample")
    assert sample[1] == "fault-02:binding-ct-1"
    sample_details = json.loads(sample[2])
    assert sample_details["fields"]["channel_id"] == "channel-ct-1"
    assert sample_details["fields"]["value"] == {"real": 125.0, "imaginary": -2.5}

    provenance = {
        row[1].rsplit(":", 1)[-1]: json.loads(row[2])
        for row in rows
        if row[0] == "protection_measurement_provenance"
    }
    assert provenance == {
        "activation_generation": 3,
        "ct_primary_side": "P1_SIDE",
        "project_id": "project-1",
        "topology_revision": 12,
    }


def test_protection_csv_exports_nominal_and_tolerance_coordination_grade_evidence():
    rows = _rows({
        "fault_scenarios": [{
            "scenario_id": "fault-coordination",
            "configuration": {"fault_bus_id": "BUS-3", "fault_type": "three_phase"},
            "short_circuit_result": {"status": "completed", "success": True},
            "relay_evaluation_completed": True,
            "measurement_samples": [],
            "execution": {"decisions": [], "diagnostics": []},
            "coordination_diagnostics": [],
            "transient_coordination_diagnostics": [],
            "coordination_report": {
                "$dataclass": "core.protection.coordination_grading.ProtectionCoordinationReport",
                "fields": {
                    "grades": [{
                        "$dataclass": "core.protection.coordination_grading.CoordinationGrade",
                        "fields": {
                            "downstream_function_id": "relay-down",
                            "upstream_function_id": "relay-up",
                            "scenario_id": "fault-coordination",
                            "downstream_current_a": 200.0,
                            "upstream_current_a": 300.0,
                            "downstream_operating_time_s": 0.4,
                            "upstream_operating_time_s": 0.9,
                            "downstream_breaker_clearing_time_s": 0.1,
                            "available_cti_s": 0.4,
                            "required_cti_s": 0.2,
                            "status": "COORDINATED",
                            "reason": "Nominal CTI satisfied.",
                            "tolerance_available_cti_s": 0.2,
                            "tolerance_status": "COORDINATED_WITH_TOLERANCE",
                            "tolerance_reason": "Conservative CTI satisfied.",
                            "downstream_timing_envelope": {
                                "$dataclass": "core.protection.coordination_grading.RelayOperatingTimeEnvelope",
                                "fields": {
                                    "function_id": "relay-down",
                                    "current_a": 200.0,
                                    "minimum_time_s": 0.3,
                                    "maximum_time_s": 0.5,
                                    "evidence_reference": "TEST-DOWN-01",
                                },
                            },
                            "upstream_timing_envelope": {
                                "$dataclass": "core.protection.coordination_grading.RelayOperatingTimeEnvelope",
                                "fields": {
                                    "function_id": "relay-up",
                                    "current_a": 300.0,
                                    "minimum_time_s": 0.8,
                                    "maximum_time_s": 1.0,
                                    "evidence_reference": "TEST-UP-01",
                                },
                            },
                            "downstream_breaker_clearing_time_max_s": 0.2,
                        },
                    }],
                },
            },
            "transient_coordination_report": None,
        }]
    })

    scenario = next(row for row in rows if row[0] == "protection_scenario")
    assert json.loads(scenario[2])["coordination_grade_count"] == 1

    grade_row = next(row for row in rows if row[0] == "protection_coordination_grade")
    assert grade_row[1] == "fault-coordination:fault-coordination:relay-down->relay-up:0"
    grade = json.loads(grade_row[2])["fields"]
    assert grade["status"] == "COORDINATED"
    assert grade["available_cti_s"] == 0.4
    assert grade["tolerance_status"] == "COORDINATED_WITH_TOLERANCE"
    assert grade["tolerance_available_cti_s"] == 0.2
    assert grade["tolerance_reason"] == "Conservative CTI satisfied."
    assert grade["downstream_timing_envelope"]["fields"]["evidence_reference"] == "TEST-DOWN-01"
    assert grade["upstream_timing_envelope"]["fields"]["evidence_reference"] == "TEST-UP-01"
    assert grade["downstream_breaker_clearing_time_max_s"] == 0.2
