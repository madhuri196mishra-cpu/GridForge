import pytest

from core.measurement.measurement_channel import MeasurementPhase
from core.protection.differential import DifferentialCurrentSample
from core.protection.earth_fault_64 import ANSI64Settings, ANSI64REFSettings
from core.protection.function_catalog import ProtectionFunctionStatus, get_protection_function
from core.protection.input_contracts import CONTRACT_64, CONTRACT_64REF


def test_ansi_24_and_32_are_catalogued_with_execution_contracts():
    for code in ("24", "32"):
        specification = get_protection_function(code)
        assert specification.status is ProtectionFunctionStatus.IMPLEMENTED
        assert specification.implementation is not None
        assert specification.input_contract is not None
        assert specification.settings_contract is not None


def test_ansi_87_differential_scheme_is_catalogued_as_partial():
    specification = get_protection_function("87")
    assert specification.status is ProtectionFunctionStatus.PARTIAL
    assert specification.implementation is not None
    assert specification.input_contract is None
    assert specification.settings_contract is None


def test_ansi_40_and_78_remain_partial_and_not_activation_ready():
    for code in ("40", "78"):
        specification = get_protection_function(code)
        assert specification.status is ProtectionFunctionStatus.PARTIAL
        assert specification.implementation is not None
        assert specification.settings_contract is None


def test_ansi_64_and_64ref_have_distinct_measurement_contracts():
    assert CONTRACT_64.function_code == "64"
    assert set(CONTRACT_64.inputs) == {"residual_current"}
    assert CONTRACT_64.inputs["residual_current"].phases == frozenset({
        MeasurementPhase.N, MeasurementPhase.ZERO_SEQUENCE,
    })

    assert CONTRACT_64REF.function_code == "64REF"
    assert set(CONTRACT_64REF.inputs) == {"phase_residual_current", "neutral_current"}
    assert CONTRACT_64REF.inputs["phase_residual_current"].phases == frozenset({
        MeasurementPhase.ZERO_SEQUENCE,
    })
    assert CONTRACT_64REF.inputs["neutral_current"].phases == frozenset({
        MeasurementPhase.N,
    })


def test_ansi_64_and_64ref_are_catalogued_as_separate_partial_foundations():
    earth = get_protection_function("64")
    ref = get_protection_function("64REF")
    assert earth.status is ProtectionFunctionStatus.PARTIAL
    assert ref.status is ProtectionFunctionStatus.PARTIAL
    assert earth.implementation is not ref.implementation
    assert earth.input_contract is CONTRACT_64
    assert ref.input_contract is CONTRACT_64REF


def test_differential_sample_accepts_explicit_provenance():
    sample = DifferentialCurrentSample(
        binding_id="ct-binding-a",
        reference_basis_id="PRIMARY_AMPS",
        current_phasors_a={"A": 1 + 0j, "B": -0.5 - 0.866j, "C": -0.5 + 0.866j},
        scenario_id="fault-case-1",
        topology_revision=12,
        sample_timestamp=2.5,
        instrument_id="ct-a",
        channel_id="channel-a",
        primary_current_normalized=True,
        quality="GOOD",
    )
    assert sample.scenario_id == "fault-case-1"
    assert sample.primary_current_normalized is True
    assert sample.quality == "GOOD"


@pytest.mark.parametrize("overrides", [
    {"topology_revision": -1},
    {"sample_timestamp": float("nan")},
    {"primary_current_normalized": "yes"},
    {"quality": "STALE"},
])
def test_differential_sample_rejects_invalid_provenance(overrides):
    values = {
        "binding_id": "ct-binding-a",
        "reference_basis_id": "PRIMARY_AMPS",
        "current_phasors_a": {"A": 1 + 0j, "B": 1 + 0j, "C": 1 + 0j},
    }
    values.update(overrides)
    with pytest.raises((TypeError, ValueError)):
        DifferentialCurrentSample(**values)


@pytest.mark.parametrize("value", [0.0, -1.0, float("nan")])
def test_ansi_64_requires_positive_finite_pickup(value):
    with pytest.raises((TypeError, ValueError)):
        ANSI64Settings(pickup_a=value)


def test_ansi_64ref_requires_distinct_explicit_current_directions():
    settings = ANSI64REFSettings(
        pickup_a=5.0,
        restraint_slope=0.2,
        phase_residual_direction="INTO_ZONE",
        neutral_current_direction="OUT_OF_ZONE",
    )
    assert settings.phase_residual_direction != settings.neutral_current_direction
    with pytest.raises(ValueError, match="explicitly be"):
        ANSI64REFSettings(
            pickup_a=5.0,
            restraint_slope=0.2,
            phase_residual_direction="UNKNOWN",
            neutral_current_direction="INTO_ZONE",
        )
