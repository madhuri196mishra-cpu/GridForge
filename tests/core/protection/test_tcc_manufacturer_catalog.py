from __future__ import annotations

import pytest

from core.protection.tcc_manufacturer_catalog import (
    TCCManufacturerCatalogue,
    TCCManufacturerCurveProfile,
)
from core.protection.tcc_provider_contract import (
    TCCCharacteristicPoint, TCCDeviceFamily, TCCOperatingBand, TCCSourceEvidence,
)


def _evidence(**updates):
    values = dict(
        evidence_id="doc-curve-1", manufacturer="Acme Protection",
        equipment_model="ACB-4000", document_title="Protection catalogue",
        document_revision="Rev D", page_reference="p. 44",
        curve_reference="Long-time band 1",
    )
    values.update(updates)
    return TCCSourceEvidence(**values)


def _profile(**updates):
    values = dict(
        manufacturer="Acme Protection", equipment_model="ACB-4000",
        device_family=TCCDeviceFamily.BREAKER, catalogue_revision="Rev D",
        characteristic_id="long-time-1", standard="manufacturer",
        points=(TCCCharacteristicPoint(100.0, 10.0), TCCCharacteristicPoint(1000.0, 1.0)),
        operating_band=(TCCOperatingBand(100.0, 8.0, 12.0), TCCOperatingBand(1000.0, 0.8, 1.2)),
        source_evidence=(_evidence(),),
    )
    values.update(updates)
    return TCCManufacturerCurveProfile(**values)


def test_profile_requires_aligned_manufacturer_tolerance_band():
    with pytest.raises(ValueError, match="align with every curve point"):
        _profile(operating_band=(TCCOperatingBand(100.0, 8.0, 12.0),))


def test_profile_rejects_evidence_for_another_model():
    with pytest.raises(ValueError, match="must match the profile"):
        _profile(source_evidence=(_evidence(equipment_model="ACB-2000"),))


def test_profile_projects_exact_samples_and_evidence_to_provider_result():
    result = _profile().to_characteristic_result(
        provider_id="vendor.acme.tcc", provider_version="1.0.0"
    )
    assert result.points == _profile().points
    assert result.operating_band == _profile().operating_band
    assert result.source_evidence_ids == ("doc-curve-1",)
    assert result.source_evidence == (_evidence(),)


def test_catalogue_resolves_exact_family_model_and_revision():
    profile = _profile()
    catalogue = TCCManufacturerCatalogue((profile,))
    assert catalogue.resolve(
        manufacturer="acme protection", equipment_model="acb-4000",
        device_family=TCCDeviceFamily.BREAKER,
        characteristic_id="LONG-TIME-1", catalogue_revision="rev d",
    ) is profile


def test_catalogue_does_not_guess_nearby_model_or_family():
    catalogue = TCCManufacturerCatalogue((_profile(),))
    with pytest.raises(LookupError, match="No unique"):
        catalogue.resolve(
            manufacturer="Acme Protection", equipment_model="ACB-4001",
            device_family=TCCDeviceFamily.BREAKER,
            characteristic_id="long-time-1", catalogue_revision="Rev D",
        )
    with pytest.raises(LookupError, match="No unique"):
        catalogue.resolve(
            manufacturer="Acme Protection", equipment_model="ACB-4000",
            device_family=TCCDeviceFamily.FUSE,
            characteristic_id="long-time-1", catalogue_revision="Rev D",
        )


def test_catalogue_rejects_duplicate_exact_profile_identity():
    profile = _profile()
    with pytest.raises(ValueError, match="duplicate exact"):
        TCCManufacturerCatalogue((profile, profile))


@pytest.mark.parametrize("family", list(TCCDeviceFamily))
def test_catalogue_profile_supports_each_declared_device_family(family):
    profile = _profile(device_family=family)
    assert profile.device_family is family
