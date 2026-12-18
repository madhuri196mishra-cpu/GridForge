import pytest
from types import SimpleNamespace

from core.measurement.measurement_channel import (MeasurementChannel, MeasurementPhase, MeasurementQuality, MeasurementSignalType)
from core.protection.differential import DifferentialCurrentSample
from core.protection.earth_fault_64 import ANSI64Settings, ANSI64REFSettings, ANSI64Relay, ANSI64REFRelay
from core.protection.relay_input import RelayInput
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


def _current_relay_input(name, channel_id, phase, value):
    channel = MeasurementChannel(
        id=channel_id,
        signal_type=MeasurementSignalType.CURRENT,
        name=name,
        phase=phase,
        unit="A",
        raw_value=value,
        quality=MeasurementQuality.GOOD,
        timestamp=0.0,
        timestamp_domain="protection-test",
        sample_sequence=1,
        stale_after=5.0,
    )
    return RelayInput(name, channel)


def test_ansi_64_uses_explicit_residual_current_pickup():
    relay = SimpleNamespace(id="relay-64", operational=True)
    element = ANSI64Relay(
        relay,
        element_id="element-64",
        relay_inputs={"residual_current": _current_relay_input(
            "residual_current", "channel-64", MeasurementPhase.N, 8.0,
        )},
        settings=ANSI64Settings(pickup_a=5.0),
    )
    decision = element.evaluate()
    assert decision.valid is True
    assert decision.pickup is True
    assert decision.trip_request is True
    assert decision.metadata["residual_current_a"] == pytest.approx(8.0)


def test_ansi_64ref_restrains_external_fault_and_operates_internal_fault():
    relay = SimpleNamespace(id="relay-64ref", operational=True)
    external = ANSI64REFRelay(
        relay,
        element_id="element-64ref",
        relay_inputs={
            "phase_residual_current": _current_relay_input(
                "phase_residual_current", "channel-phase", MeasurementPhase.ZERO_SEQUENCE, 10.0,
            ),
            "neutral_current": _current_relay_input(
                "neutral_current", "channel-neutral", MeasurementPhase.N, -10.0,
            ),
        },
        settings=ANSI64REFSettings(
            pickup_a=5.0,
            restraint_slope=0.2,
            phase_residual_direction="INTO_ZONE",
            neutral_current_direction="INTO_ZONE",
        ),
    )
    external_decision = external.evaluate()
    assert external_decision.valid is True
    assert external_decision.trip_request is False
    assert external_decision.metadata["operate_current_a"] == pytest.approx(0.0)

    internal = ANSI64REFRelay(
        relay,
        element_id="element-64ref-internal",
        relay_inputs={
            "phase_residual_current": _current_relay_input(
                "phase_residual_current", "channel-phase-internal", MeasurementPhase.ZERO_SEQUENCE, 10.0,
            ),
            "neutral_current": _current_relay_input(
                "neutral_current", "channel-neutral-internal", MeasurementPhase.N, 10.0,
            ),
        },
        settings=ANSI64REFSettings(
            pickup_a=5.0,
            restraint_slope=0.2,
            phase_residual_direction="INTO_ZONE",
            neutral_current_direction="INTO_ZONE",
        ),
    )
    internal_decision = internal.evaluate()
    assert internal_decision.valid is True
    assert internal_decision.trip_request is True


from core.protection.project_configuration import ProtectionFunctionConfiguration
from core.protection.residual_current import ResidualCurrentInputConfiguration


def test_ansi_64_persists_only_its_derived_residual_source_contract():
    residual_source = ResidualCurrentInputConfiguration(
        mode="THREE_PHASE_SUM",
        measurement_point_id="measurement-point-a",
        phase_binding_ids={"A": "binding-a", "B": "binding-b", "C": "binding-c"},
    )
    configuration = ProtectionFunctionConfiguration(
        element_id="element-64",
        relay_id="relay-64",
        function_code="64",
        settings={"pickup_a": 5.0},
        residual_current_input=residual_source,
        enabled=False,
    )
    assert configuration.residual_current_input == residual_source
    with pytest.raises(ValueError, match="only its explicit derived residual_current"):
        ProtectionFunctionConfiguration(
            element_id="element-64-invalid",
            relay_id="relay-64",
            function_code="64",
            settings={"pickup_a": 5.0},
            input_channel_ids={"unexpected": "channel-x"},
            residual_current_input=residual_source,
            enabled=False,
        )
