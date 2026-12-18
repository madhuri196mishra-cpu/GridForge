from types import SimpleNamespace

import pytest

from core.protection.instrument_commissioning import ProtectionInstrumentCommissioning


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
        "terminal_id": "generator-a-terminal",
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
    binding = SimpleNamespace(
        binding_id="binding-a", instrument_id="ct-a",
        channel_id="channel-a", instrument_ratio=800.0,
    )
    channel = SimpleNamespace(
        id="channel-a", source_id="ct-a", phase=SimpleNamespace(value="A"),
    )
    assert record.validate_binding(binding, channel) == ()
    wrong_channel = SimpleNamespace(
        id="channel-b", source_id="ct-other", phase=SimpleNamespace(value="B"),
    )
    errors = record.validate_binding(binding, wrong_channel)
    assert len(errors) == 3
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
