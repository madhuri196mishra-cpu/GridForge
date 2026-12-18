from types import SimpleNamespace

import pytest

from core.model import EndpointReference, EquipmentType
from core.measurement.measurement_channel import MeasurementPhase, MeasurementSignalType
from core.protection.instrument_commissioning import ProtectionInstrumentCommissioning
from core.protection.protection_measurement_binding import ProtectionMeasurementBinding


def _record(**overrides):
    values = {
        "commissioning_id": "commissioning-ct-a",
        "schema_version": 1,
        "instrument_type": "CT",
        "instrument_id": "ct-a",
        "binding_id": "binding-a",
        "channel_id": "channel-a",
        "primary_rating": 800.0,
        "secondary_rating": 1.0,
        "ratio": 800.0,
        "polarity_convention": "P1_TO_P2",
        "phase_or_sequence": "A",
        "terminal_id": "generator-a",
        "terminal_role": "PHASE_A",
        "commissioning_revision": "rev-3",
        "metadata": {"test_certificate": "certificate-a"},
    }
    values.update(overrides)
    return ProtectionInstrumentCommissioning(**values)


def test_commissioning_record_round_trips_without_inference():
    record = _record()
    restored = ProtectionInstrumentCommissioning.from_dict(record.to_dict())
    assert restored == record
    assert restored.to_dict()["ratio"] == 800.0


@pytest.mark.parametrize("overrides", [
    {"ratio": 400.0},
    {"primary_rating": 0.0},
    {"polarity_convention": "UNKNOWN"},
    {"phase_or_sequence": ""},
    {"instrument_type": "VT"},
    {"schema_version": 2},
])
def test_commissioning_rejects_incomplete_or_inconsistent_evidence(overrides):
    with pytest.raises((TypeError, ValueError)):
        _record(**overrides)


def test_commissioning_requires_ct_specific_polarity_convention():
    with pytest.raises(ValueError, match="CT commissioning"):
        _record(polarity_convention="H1_TO_H2")


def test_binding_and_channel_provenance_must_match_exactly():
    record = _record()
    binding = ProtectionMeasurementBinding(
        binding_id="binding-a", protection_element_id="element-a",
        source_equipment_id="generator-a",
        source_endpoint_reference=EndpointReference.terminal(
            equipment_type=EquipmentType("generator"),
            equipment_id="generator-a", terminal_role="PHASE_A",
        ),
        electrical_side="GENERATOR", measurement_type="current",
        phase_or_sequence="A", result_quantity="phase_currents.Ia",
        instrument_id="ct-a", instrument_ratio=800.0,
        channel_id="channel-a", relay_input_id="phase_a_current",
        metadata={}, instrument_primary_side="P1",
        instrument_primary_component_fingerprint="ct-primary-component:v1:" + "a" * 64,
    )
    channel = SimpleNamespace(
        id="channel-a", source_id="ct-a", phase=MeasurementPhase.A,
        signal_type=MeasurementSignalType.CURRENT, unit="A", polarity=1.0,
    )
    assert record.validate_binding(binding, channel) == ()
    wrong_channel = SimpleNamespace(
        id="channel-b", source_id="ct-other", phase=MeasurementPhase.B,
        signal_type=MeasurementSignalType.VOLTAGE, unit="V", polarity=-1.0,
    )
    errors = record.validate_binding(binding, wrong_channel)
    assert len(errors) >= 5
    assert any("identity" in item for item in errors)
    assert any("source identity" in item for item in errors)
    assert any("phase/sequence" in item for item in errors)


def test_pt_and_cvt_require_voltage_transformer_polarity_convention():
    for kind in ("PT", "CVT"):
        record = _record(
            instrument_type=kind, polarity_convention="H1_TO_H2",
            phase_or_sequence="AB", primary_rating=11000.0,
            secondary_rating=110.0, ratio=100.0,
        )
        assert record.instrument_type == kind



def test_binding_persists_commissioning_evidence_in_its_metadata():
    record = _record()
    binding = ProtectionMeasurementBinding(
        binding_id="binding-a", protection_element_id="element-a",
        source_equipment_id="generator-a",
        source_endpoint_reference=EndpointReference.terminal(
            equipment_type=EquipmentType("generator"),
            equipment_id="generator-a", terminal_role="PHASE_A",
        ),
        electrical_side="GENERATOR", measurement_type="current",
        phase_or_sequence="A", result_quantity="phase_currents.Ia",
        instrument_id="ct-a", instrument_ratio=800.0,
        channel_id="channel-a", relay_input_id="phase_a_current",
        metadata={}, instrument_primary_side="P1",
        instrument_primary_component_fingerprint="ct-primary-component:v1:" + "a" * 64,
    )
    updated = binding.with_commissioning(record)
    assert binding.commissioning_record is None
    assert updated.commissioning_record == record
    assert updated.to_dict()["metadata"]["instrument_commissioning"]["commissioning_id"] == record.commissioning_id
