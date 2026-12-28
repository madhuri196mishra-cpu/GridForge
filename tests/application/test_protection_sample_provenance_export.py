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
    assert sample_details["fields"]["reference_basis_id"] == "CT_SECONDARY_A:ct-1:channel-ct-1:400"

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



def test_protection_csv_exports_coordination_grade_cti_and_evidence():
    rows = _rows({"fault_scenarios": [{
        "scenario_id": "fault-coordination",
        "configuration": {"fault_bus_id": "BUS-3", "fault_type": "three_phase"},
        "short_circuit_result": {"status": "completed", "success": True},
        "relay_evaluation_completed": True, "measurement_samples": [],
        "execution": {"decisions": [], "diagnostics": []},
        "coordination_diagnostics": [], "transient_coordination_diagnostics": [],
        "coordination_report": {"$dataclass": "ProtectionCoordinationReport", "fields": {
            "grades": [{"$dataclass": "CoordinationGrade", "fields": {
                "downstream_function_id": "relay-down", "upstream_function_id": "relay-up",
                "scenario_id": "fault-coordination", "available_cti_s": 0.4,
                "required_cti_s": 0.2, "status": "COORDINATED",
                "reason": "Nominal CTI satisfied.", "tolerance_available_cti_s": 0.2,
                "tolerance_status": "COORDINATED_WITH_TOLERANCE",
                "tolerance_reason": "Conservative CTI satisfied.",
                "downstream_timing_envelope": {"$dataclass": "Envelope", "fields": {"evidence_reference": "TEST-DOWN-01"}},
                "upstream_timing_envelope": {"$dataclass": "Envelope", "fields": {"evidence_reference": "TEST-UP-01"}},
                "downstream_breaker_clearing_time_max_s": 0.2,
            }}],
        }},
        "transient_coordination_report": None,
    }]})
    scenario = next(row for row in rows if row[0] == "protection_scenario")
    assert json.loads(scenario[2])["coordination_grade_count"] == 1
    row = next(row for row in rows if row[0] == "protection_coordination_grade")
    assert row[1] == "fault-coordination:fault-coordination:relay-down->relay-up:0"
    grade = json.loads(row[2])["fields"]
    assert grade["status"] == "COORDINATED" and grade["available_cti_s"] == 0.4
    assert grade["tolerance_status"] == "COORDINATED_WITH_TOLERANCE"
    assert grade["tolerance_available_cti_s"] == 0.2
    assert grade["tolerance_reason"] == "Conservative CTI satisfied."
    assert grade["downstream_timing_envelope"]["fields"]["evidence_reference"] == "TEST-DOWN-01"
    assert grade["upstream_timing_envelope"]["fields"]["evidence_reference"] == "TEST-UP-01"
    assert grade["downstream_breaker_clearing_time_max_s"] == 0.2


def test_protection_csv_exports_relay_input_evidence_and_presented_provenance():
    rows = _rows({"fault_scenarios": [{
        "scenario_id": "fault-03",
        "configuration": {"fault_bus_id": "BUS-3", "fault_type": "single_line_ground"},
        "short_circuit_result": {"status": "completed", "success": True},
        "relay_evaluation_completed": True, "measurement_samples": [],
        "execution": {"decisions": [{
            "$dataclass": "core.protection.decision.ProtectionDecision",
            "fields": {"element_id": "relay-function-3", "metadata": {
                "scenario_input_evidence": {"phase_a_current": {
                    "scenario_id": "fault-03", "relay_input_id": "phase_a_current",
                    "binding_ids": ["binding-ct-a"], "channel_ids": ["channel-ct-a"],
                    "instrument_ids": ["ct-a"],
                    "sample_values": [{"real": 12.0, "imaginary": -0.5}],
                    "sample_units": ["A"],
                    "sample_provenance": [{"project_id": "project-1", "topology_revision": 18, "ct_id": "ct-a"}],
                    "presented_value": {"real": 12.0, "imaginary": -0.5},
                    "presented_provenance": {
                        "project_id": "project-1", "activation_generation": 4,
                        "topology_revision": 18, "binding_id": "binding-ct-a",
                    },
                    "presented_value_unit": "A",
                }},
            }},
        }], "diagnostics": []},
        "coordination_diagnostics": [], "transient_coordination_diagnostics": [],
        "coordination_report": None, "transient_coordination_report": None,
    }]})
    decision = next(row for row in rows if row[0] == "protection_decision")
    assert decision[1] == "fault-03:relay-function-3"
    input_evidence = next(row for row in rows if row[0] == "protection_relay_input_evidence")
    assert input_evidence[1] == "fault-03:relay-function-3:phase_a_current"
    evidence = json.loads(input_evidence[2])
    assert evidence["binding_ids"] == ["binding-ct-a"]
    assert evidence["channel_ids"] == ["channel-ct-a"]
    assert evidence["presented_value_unit"] == "A"
    provenance = {
        row[1].rsplit(":", 1)[-1]: json.loads(row[2])
        for row in rows if row[0] == "protection_relay_input_provenance"
    }
    assert provenance == {
        "activation_generation": 4, "binding_id": "binding-ct-a",
        "project_id": "project-1", "topology_revision": 18,
    }
    sample_provenance = {
        row[1].rsplit(":", 1)[-1]: json.loads(row[2])
        for row in rows if row[0] == "protection_relay_input_sample_provenance"
    }
    assert sample_provenance == {
        "ct_id": "ct-a", "project_id": "project-1", "topology_revision": 18,
    }
