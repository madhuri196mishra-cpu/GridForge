from types import SimpleNamespace
from uuid import uuid4

import pytest

from core.application.breaker_timing_commissioning import BreakerTimingEvidence
from core.application.protection_study import ProtectionStudyResult
from core.application.tcc_coordination import TCCCoordinationEngine, TCCDeviceCurve
from core.protection.coordination_grading import CoordinationGrade, ProtectionCoordinationReport
from core.protection.tcc_provider_contract import (
    TCCCharacteristicPoint,
    TCCCharacteristicResult,
    TCCDeviceFamily,
)
from core.solver.short_circuit.result import ShortCircuitStatus


def _curve(device_id, function_id, breaker_id=None, family=TCCDeviceFamily.OVERCURRENT_RELAY):
    return TCCDeviceCurve(
        device_id=device_id,
        function_id=function_id,
        breaker_id=breaker_id,
        device_family=family,
        characteristic=TCCCharacteristicResult(
            provider_id="test.provider",
            provider_version="1",
            standard="IEC",
            characteristic_id=f"curve:{device_id}",
            points=(TCCCharacteristicPoint(100.0, 10.0), TCCCharacteristicPoint(1000.0, 1.0)),
            source_evidence_ids=("approved-setting-revision",),
        ),
    )


def _breaker_evidence(**overrides):
    values = {
        "evidence_id": str(uuid4()),
        "project_id": "P1",
        "breaker_id": "CB-1",
        "test_type": "trip_to_full_clearing",
        "measured_time_s": 0.085,
        "acceptance_min_s": 0.060,
        "acceptance_max_s": 0.110,
        "pole": "ALL",
        "test_instrument_id": "BREAKER-ANALYZER-01",
        "calibration_reference": "CAL-2026-001",
        "performed_at": "2026-12-31T09:00:00+05:30",
        "operator_id": "operator-1",
        "status": "accepted",
        "reviewer_id": "reviewer-1",
        "reviewed_at": "2026-12-31T10:00:00+05:30",
        "protection_function_id": "F1",
    }
    values.update(overrides)
    return BreakerTimingEvidence(**values)


def _study(measurement_snapshot=False):
    grade = CoordinationGrade(
        downstream_function_id="F1",
        upstream_function_id="F2",
        scenario_id="FAULT-1",
        downstream_current_a=500.0,
        upstream_current_a=500.0,
        downstream_operating_time_s=2.0,
        upstream_operating_time_s=5.0,
        downstream_breaker_clearing_time_s=0.2,
        available_cti_s=2.8,
        required_cti_s=0.3,
        status="COORDINATED",
        reason="Required CTI is met.",
        tolerance_available_cti_s=2.0,
        tolerance_status="COORDINATED_WITH_TOLERANCE",
        tolerance_reason="Conservative timing bounds meet the required CTI.",
    )
    scenario = SimpleNamespace(
        coordination_report=ProtectionCoordinationReport(grades=(grade,)),
    )
    study = object.__new__(ProtectionStudyResult)
    values = {
        "study_id": uuid4(),
        "project_id": "P1",
        "source_revision": SimpleNamespace(model_revision=7),
        "topology_revision": 9,
        "fault_scenarios": () if measurement_snapshot else (scenario,),
        "measurement_snapshot_evaluated": measurement_snapshot,
        "dependency_snapshot_status": "complete",
        "status": "evaluated",
    }
    for name, value in values.items():
        object.__setattr__(study, name, value)
    return study


def test_build_projects_multiple_curves_and_exact_study_grades():
    result = TCCCoordinationEngine.build(_study(), (_curve("D1", "F1"), _curve("D2", "F2")))
    assert len(result.curves) == 2
    assert len(result.grades) == 1
    assert (result.current_min_a, result.current_max_a) == (100.0, 1000.0)
    assert (result.time_min_s, result.time_max_s) == (1.0, 10.0)
    assert result.binding.project_id == "P1"


def test_build_rejects_missing_function_curve():
    with pytest.raises(ValueError, match="missing validated curves"):
        TCCCoordinationEngine.build(_study(), (_curve("D1", "F1"),))


def test_build_rejects_measurement_only_study():
    with pytest.raises(ValueError, match="explicit fault-scenario"):
        TCCCoordinationEngine.build(
            _study(measurement_snapshot=True),
            (_curve("D1", "F1"), _curve("D2", "F2")),
        )


def test_device_curve_requires_protection_function_for_relay():
    with pytest.raises(ValueError, match="exact Protection function"):
        TCCDeviceCurve(
            device_id="D1",
            device_family=TCCDeviceFamily.OVERCURRENT_RELAY,
            characteristic=_curve("D1", "F1").characteristic,
        )


def test_accepted_breaker_timing_evidence_is_bound_to_exact_curve_and_study():
    evidence = _breaker_evidence()
    result = TCCCoordinationEngine.build(
        _study(),
        (_curve("D1", "F1", "CB-1"), _curve("D2", "F2")),
        breaker_timing_evidence=(evidence,),
    )
    assert result.breaker_timing_evidence == (evidence,)
    assert not any("no accepted trip-to-full-clearing" in item for item in result.diagnostics)


def test_missing_or_unreviewed_breaker_timing_evidence_is_diagnostic_only():
    evidence = _breaker_evidence(status="recorded", reviewer_id=None, reviewed_at=None)
    result = TCCCoordinationEngine.build(
        _study(),
        (_curve("D1", "F1", "CB-1"), _curve("D2", "F2")),
        breaker_timing_evidence=(evidence,),
    )
    assert result.breaker_timing_evidence == (evidence,)
    assert any("no accepted trip-to-full-clearing" in item for item in result.diagnostics)


def test_breaker_evidence_from_another_project_is_not_bound():
    evidence = _breaker_evidence(project_id="OTHER")
    result = TCCCoordinationEngine.build(
        _study(),
        (_curve("D1", "F1", "CB-1"), _curve("D2", "F2")),
        breaker_timing_evidence=(evidence,),
    )
    assert result.breaker_timing_evidence == ()
    assert any("no accepted trip-to-full-clearing" in item for item in result.diagnostics)
