from __future__ import annotations

import pytest

from core.protection.tcc_provider_contract import (
    TCCCharacteristicPoint,
    TCCCharacteristicResult,
    TCCSourceEvidence,
)


def _source(evidence_id="doc-curve-17"):
    return TCCSourceEvidence(
        evidence_id=evidence_id,
        manufacturer="Example Manufacturer",
        equipment_model="Model X-100",
        document_title="Low-voltage protection device characteristics",
        document_revision="Rev C",
        page_reference="Page 42, Figure 7",
        curve_reference="Curve C-17",
        source_uri="https://manufacturer.example/catalogue.pdf",
    )


def _result(**updates):
    values = {
        "provider_id": "plugin.example.tcc",
        "provider_version": "1.0.0",
        "standard": "manufacturer",
        "characteristic_id": "curve-c17",
        "points": (
            TCCCharacteristicPoint(10.0, 10.0),
            TCCCharacteristicPoint(100.0, 0.1),
        ),
    }
    values.update(updates)
    return TCCCharacteristicResult(**values)


def test_source_evidence_is_retained_and_ids_are_derived():
    evidence = _source()
    result = _result(source_evidence=(evidence,))

    assert result.source_evidence == (evidence,)
    assert result.source_evidence_ids == ("doc-curve-17",)


def test_detailed_evidence_must_be_declared_by_legacy_identity_list():
    with pytest.raises(ValueError, match="declared in source_evidence_ids"):
        _result(
            source_evidence_ids=("different-id",),
            source_evidence=(_source(),),
        )


def test_duplicate_detailed_evidence_identity_is_rejected():
    evidence = _source()
    with pytest.raises(ValueError, match="unique identities"):
        _result(source_evidence=(evidence, evidence))


def test_evidence_requires_exact_document_and_curve_references():
    with pytest.raises(ValueError, match="page_reference"):
        TCCSourceEvidence(
            evidence_id="e1",
            manufacturer="M",
            equipment_model="Model",
            document_title="Catalogue",
            document_revision="Rev A",
            page_reference=" ",
            curve_reference="Curve 1",
        )


def test_evidence_source_uri_must_be_http_or_https():
    with pytest.raises(ValueError, match="HTTP(S) URI"):
        TCCSourceEvidence(
            evidence_id="e1",
            manufacturer="M",
            equipment_model="Model",
            document_title="Catalogue",
            document_revision="Rev A",
            page_reference="Page 2",
            curve_reference="Curve 1",
            source_uri="file:///tmp/catalogue.pdf",
        )


def test_legacy_source_evidence_ids_remain_supported():
    result = _result(source_evidence_ids=("legacy-ref-1",))
    assert result.source_evidence_ids == ("legacy-ref-1",)
    assert result.source_evidence == ()
