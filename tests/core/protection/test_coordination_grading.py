"""Headless contract tests for conservative Protection coordination grading."""

import pytest

from core.protection.coordination_grading import (
    CoordinationPair,
    CoordinationRelayCharacteristic,
    FaultCurrentScenario,
    RelayOperatingTimeEnvelope,
    grade_protection_coordination,
)


def _functions():
    return (
        CoordinationRelayCharacteristic("DOWNSTREAM", 100.0, "IEC", "SI", 1.0),
        CoordinationRelayCharacteristic("UPSTREAM", 100.0, "IEC", "SI", 2.0),
    )


def _envelopes(*, downstream_current=200.0, upstream_current=300.0):
    return {
        "DOWNSTREAM": RelayOperatingTimeEnvelope(
            "DOWNSTREAM", downstream_current, 0.30, 0.40, "TEST-DOWNSTREAM"
        ),
        "UPSTREAM": RelayOperatingTimeEnvelope(
            "UPSTREAM", upstream_current, 0.80, 0.90, "TEST-UPSTREAM"
        ),
    }


def _grade(*, envelopes=None, maximum_clearing_time=0.20):
    pair = CoordinationPair("DOWNSTREAM", "UPSTREAM", 0.10, 0.15, maximum_clearing_time)
    scenario = FaultCurrentScenario(
        "SCENARIO-1", {"DOWNSTREAM": 200.0, "UPSTREAM": 300.0},
        _envelopes() if envelopes is None else envelopes,
    )
    return grade_protection_coordination(
        functions=_functions(), pairs=(pair,), scenarios=(scenario,)
    ).grades[0]


def test_timing_envelopes_are_assessed_at_exact_scenario_currents():
    grade = _grade()
    assert grade.tolerance_status == "COORDINATED_WITH_TOLERANCE"
    assert grade.downstream_timing_envelope.current_a == grade.downstream_current_a
    assert grade.upstream_timing_envelope.current_a == grade.upstream_current_a


def test_nearby_but_not_exact_timing_envelope_current_is_not_evaluable():
    grade = _grade(envelopes=_envelopes(downstream_current=200.00000001))
    assert grade.tolerance_status == "TOLERANCE_NOT_EVALUABLE"
    assert grade.tolerance_available_cti_s is None
    assert "does not match" in grade.tolerance_reason


def test_even_sub_tolerance_current_offset_is_not_evaluable():
    grade = _grade(envelopes=_envelopes(downstream_current=200.0000000001))
    assert grade.tolerance_status == "TOLERANCE_NOT_EVALUABLE"
    assert grade.tolerance_available_cti_s is None


def test_conservative_cti_uses_maximum_downstream_breaker_clearing_time():
    grade = _grade()
    assert grade.tolerance_available_cti_s == pytest.approx(0.80 - 0.40 - 0.20)
    assert grade.tolerance_available_cti_s != pytest.approx(0.80 - 0.40 - 0.10)
    assert grade.downstream_breaker_clearing_time_max_s == pytest.approx(0.20)


@pytest.mark.parametrize(
    ("missing_evidence", "expected_max_clearing"),
    [("downstream_envelope", 0.20), ("upstream_envelope", 0.20), ("maximum_clearing_time", None)],
)
def test_missing_timing_or_breaker_evidence_is_not_assessed(missing_evidence, expected_max_clearing):
    envelopes = _envelopes()
    if missing_evidence == "downstream_envelope":
        envelopes.pop("DOWNSTREAM")
    elif missing_evidence == "upstream_envelope":
        envelopes.pop("UPSTREAM")
    grade = _grade(envelopes=envelopes, maximum_clearing_time=expected_max_clearing)
    assert grade.tolerance_status == "NOT_ASSESSED"
    assert grade.tolerance_available_cti_s is None
