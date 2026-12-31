from __future__ import annotations

import pytest

from core.protection.tcc_provider_contract import (
    TCCCharacteristicPoint,
    TCCCharacteristicRequest,
    TCCCharacteristicResult,
    TCCDeviceFamily,
    TCCOperatingBand,
    TCCScalarInput,
)


def test_request_detaches_inputs_and_requires_explicit_units() -> None:
    inputs = [TCCScalarInput("rated_current", 400, "A")]
    request = TCCCharacteristicRequest("dev-1", "proj-1", "rev-2", TCCDeviceFamily.BREAKER, inputs)
    inputs.append(TCCScalarInput("voltage", 11, "kV"))
    assert len(request.inputs) == 1
    assert request.inputs[0].unit == "A"


def test_request_rejects_duplicate_input_names() -> None:
    with pytest.raises(ValueError, match="unique"):
        TCCCharacteristicRequest(
            "dev-1", "proj-1", "rev-2", TCCDeviceFamily.BREAKER,
            (TCCScalarInput("rating", 400, "A"), TCCScalarInput("RATING", 630, "A")),
        )


def test_operating_band_rejects_inverted_bounds() -> None:
    with pytest.raises(ValueError, match="minimum_time_s"):
        TCCOperatingBand(100, 2, 1)


def test_result_requires_increasing_current() -> None:
    with pytest.raises(ValueError, match="strictly increase"):
        TCCCharacteristicResult(
            "provider", "1.0", "IEC", "curve",
            (TCCCharacteristicPoint(200, 1), TCCCharacteristicPoint(100, 2)),
        )


def test_operating_band_must_align_with_curve_points() -> None:
    with pytest.raises(ValueError, match="one-to-one"):
        TCCCharacteristicResult(
            "provider", "1.0", "IEC", "curve",
            (TCCCharacteristicPoint(100, 2), TCCCharacteristicPoint(200, 1)),
            (TCCOperatingBand(100, 1.8, 2.2),),
        )


def test_result_preserves_provider_and_evidence_provenance() -> None:
    result = TCCCharacteristicResult(
        "provider", "2.1", "IEC", "curve",
        (TCCCharacteristicPoint(100, 2), TCCCharacteristicPoint(200, 1)),
        source_evidence_ids=("datasheet:p4",),
    )
    assert result.provider_version == "2.1"
    assert result.source_evidence_ids == ("datasheet:p4",)


def test_request_rejects_untyped_device_family() -> None:
    with pytest.raises(TypeError, match="TCCDeviceFamily"):
        TCCCharacteristicRequest("dev-1", "proj-1", "rev-2", "breaker", ())
