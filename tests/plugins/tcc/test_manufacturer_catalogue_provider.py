from __future__ import annotations

import pytest

from core.protection.tcc_manufacturer_catalog import (
    TCCManufacturerCatalogue, TCCManufacturerCurveProfile,
)
from core.protection.tcc_provider_contract import (
    TCCCharacteristicPoint, TCCCharacteristicRequest, TCCDeviceFamily,
    TCCOperatingBand, TCCScalarInput, TCCSourceEvidence,
)
from plugins.tcc.manufacturer_catalogue_provider import ManufacturerCatalogueTCCProvider


def _profile(family=TCCDeviceFamily.BREAKER):
    evidence = TCCSourceEvidence(
        evidence_id="evidence-1", manufacturer="Vendor", equipment_model="Model-X",
        document_title="Protection catalogue", document_revision="Rev 2",
        page_reference="page 12", curve_reference="curve LT-1",
        source_uri="https://vendor.example/catalogue.pdf",
    )
    return TCCManufacturerCurveProfile(
        manufacturer="Vendor", equipment_model="Model-X", device_family=family,
        catalogue_revision="Rev 2", characteristic_id="LT-1", standard="Manufacturer",
        points=(TCCCharacteristicPoint(100.0, 10.0), TCCCharacteristicPoint(1000.0, 1.0)),
        operating_band=(TCCOperatingBand(100.0, 9.0, 11.0),
                        TCCOperatingBand(1000.0, 0.9, 1.1)),
        source_evidence=(evidence,),
    )


def _request(family=TCCDeviceFamily.BREAKER, **updates):
    values = dict(
        device_id="core-device-17", project_id="project-1",
        configuration_revision="cfg-8", device_family=family,
        inputs=(TCCScalarInput("rated_current", 400.0, "A"),),
        manufacturer="Vendor", equipment_model="Model-X",
        characteristic_id="LT-1", catalogue_revision="Rev 2",
    )
    values.update(updates)
    return TCCCharacteristicRequest(**values)


def test_plugin_provider_resolves_exact_catalogue_and_preserves_evidence():
    provider = ManufacturerCatalogueTCCProvider(
        provider_id="vendor.tcc", provider_version="1.2.0",
        device_family=TCCDeviceFamily.BREAKER,
        catalogue=TCCManufacturerCatalogue((_profile(),)),
    )
    result = provider.calculate(_request())
    assert result.points == _profile().points
    assert result.operating_band == _profile().operating_band
    assert result.source_evidence[0].evidence_id == "evidence-1"
    assert result.source_evidence_ids == ("evidence-1",)


def test_provider_rejects_family_or_model_mismatch_without_fallback():
    provider = ManufacturerCatalogueTCCProvider(
        provider_id="vendor.tcc", provider_version="1.2.0",
        device_family=TCCDeviceFamily.BREAKER,
        catalogue=TCCManufacturerCatalogue((_profile(),)),
    )
    with pytest.raises(ValueError, match="does not match"):
        provider.calculate(_request(TCCDeviceFamily.FUSE))
    with pytest.raises(LookupError, match="No unique"):
        provider.calculate(_request(equipment_model="Model-Y"))


def test_provider_requires_exact_catalogue_identity():
    provider = ManufacturerCatalogueTCCProvider(
        provider_id="vendor.tcc", provider_version="1.2.0",
        device_family=TCCDeviceFamily.BREAKER,
        catalogue=TCCManufacturerCatalogue((_profile(),)),
    )
    with pytest.raises(ValueError, match="supplied together"):
        _request(catalogue_revision=None)


def test_source_evidence_rejects_non_http_uri_and_duplicate_ids():
    with pytest.raises(ValueError, match="HTTP"):
        TCCSourceEvidence(
            evidence_id="e1", manufacturer="Vendor", equipment_model="Model-X",
            document_title="Catalogue", document_revision="2", page_reference="12",
            curve_reference="LT-1", source_uri="file:///private/catalogue.pdf",
        )
