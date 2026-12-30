"""Canonical JSON persistence for transformer ANSI 87T adapter evidence.

The typed contract and lifecycle are stored together in the existing
DifferentialProtectionSchemeConfiguration.metadata payload. This module does
not authorize numerical evaluation or protection operation.
"""
from __future__ import annotations

from dataclasses import replace
from hashlib import sha256
import json
from typing import Any, Mapping

from core.protection.transformer_differential_adapter_contract import (
    TransformerDifferentialAdapterEvidenceContract,
    TransformerDifferentialCompensationConvention,
    TransformerDifferentialSupervisionEvidence,
)
from core.protection.transformer_differential_adapter_evidence_lifecycle import (
    TransformerDifferentialAdapterEvidenceLifecycleRecord,
    TransformerDifferentialAdapterEvidenceLifecycleStatus,
    TransformerDifferentialAdapterEvidenceReadiness,
    TransformerDifferentialAdapterEvidenceReadinessProjection,
    project_transformer_differential_adapter_evidence_readiness,
)
from core.protection.project_configuration import DifferentialProtectionSchemeConfiguration


METADATA_KEY = "transformer_differential_adapter_evidence"
SCHEMA_VERSION = 1


def contract_to_dict(contract: TransformerDifferentialAdapterEvidenceContract) -> dict[str, Any]:
    if not isinstance(contract, TransformerDifferentialAdapterEvidenceContract):
        raise TypeError("contract must be TransformerDifferentialAdapterEvidenceContract.")
    compensation = contract.compensation
    return {
        "contract_id": contract.contract_id,
        "transformer_id": contract.transformer_id,
        "transformer_incarnation_id": contract.transformer_incarnation_id,
        "scheme_id": contract.scheme_id,
        "scheme_revision": contract.scheme_revision,
        "compensation": {
            "convention_id": compensation.convention_id,
            "schema_version": compensation.schema_version,
            "transformer_id": compensation.transformer_id,
            "transformer_incarnation_id": compensation.transformer_incarnation_id,
            "winding_order": list(compensation.winding_order),
            "phase_sequence": compensation.phase_sequence.value,
            "current_basis": compensation.current_basis.value,
            "zone_positive_direction": compensation.zone_positive_direction,
            "ct_polarity_treatment": compensation.ct_polarity_treatment.value,
            "phase_shift_sign_convention": compensation.phase_shift_sign_convention,
            "ratio_normalization_convention": compensation.ratio_normalization_convention,
            "zero_sequence_treatment": compensation.zero_sequence_treatment.value,
            "vector_group_evidence_ref": compensation.vector_group_evidence_ref,
            "solver_current_reference_evidence_ref": compensation.solver_current_reference_evidence_ref,
            "winding_connection_evidence_ref": compensation.winding_connection_evidence_ref,
            "grounding_evidence_ref": compensation.grounding_evidence_ref,
        },
        "supervision": [
            {
                "function": item.function,
                "status": item.status.value,
                "settings_profile_ref": item.settings_profile_ref,
                "vendor_document_ref": item.vendor_document_ref,
                "profile_revision": item.profile_revision,
                "approval_evidence_ref": item.approval_evidence_ref,
                "rationale": item.rationale,
            }
            for item in contract.supervision
        ],
        "source_configuration_revision": contract.source_configuration_revision,
        "approval_record_ref": contract.approval_record_ref,
    }


def contract_from_dict(payload: Mapping[str, Any]) -> TransformerDifferentialAdapterEvidenceContract:
    if not isinstance(payload, Mapping):
        raise TypeError("persisted transformer differential contract must be a mapping.")
    compensation_data = payload.get("compensation")
    if not isinstance(compensation_data, Mapping):
        raise ValueError("persisted transformer differential contract has no compensation mapping.")
    compensation = TransformerDifferentialCompensationConvention(
        convention_id=compensation_data["convention_id"],
        schema_version=compensation_data["schema_version"],
        transformer_id=compensation_data["transformer_id"],
        transformer_incarnation_id=compensation_data["transformer_incarnation_id"],
        winding_order=tuple(compensation_data["winding_order"]),
        phase_sequence=compensation_data["phase_sequence"],
        current_basis=compensation_data["current_basis"],
        zone_positive_direction=compensation_data["zone_positive_direction"],
        ct_polarity_treatment=compensation_data["ct_polarity_treatment"],
        phase_shift_sign_convention=compensation_data["phase_shift_sign_convention"],
        ratio_normalization_convention=compensation_data["ratio_normalization_convention"],
        zero_sequence_treatment=compensation_data["zero_sequence_treatment"],
        vector_group_evidence_ref=compensation_data["vector_group_evidence_ref"],
        solver_current_reference_evidence_ref=compensation_data["solver_current_reference_evidence_ref"],
        winding_connection_evidence_ref=compensation_data["winding_connection_evidence_ref"],
        grounding_evidence_ref=compensation_data["grounding_evidence_ref"],
    )
    supervision_data = payload.get("supervision")
    if not isinstance(supervision_data, (list, tuple)):
        raise ValueError("persisted transformer differential supervision must be a list.")
    supervision = tuple(
        TransformerDifferentialSupervisionEvidence(
            function=item["function"],
            status=item["status"],
            settings_profile_ref=item.get("settings_profile_ref"),
            vendor_document_ref=item.get("vendor_document_ref"),
            profile_revision=item.get("profile_revision"),
            approval_evidence_ref=item.get("approval_evidence_ref"),
            rationale=item.get("rationale"),
        )
        for item in supervision_data
        if isinstance(item, Mapping)
    )
    if len(supervision) != len(supervision_data):
        raise ValueError("persisted transformer differential supervision contains a non-mapping item.")
    return TransformerDifferentialAdapterEvidenceContract(
        contract_id=payload["contract_id"],
        transformer_id=payload["transformer_id"],
        transformer_incarnation_id=payload["transformer_incarnation_id"],
        scheme_id=payload["scheme_id"],
        scheme_revision=payload["scheme_revision"],
        compensation=compensation,
        supervision=supervision,
        source_configuration_revision=payload["source_configuration_revision"],
        approval_record_ref=payload["approval_record_ref"],
    )


def contract_fingerprint(contract: TransformerDifferentialAdapterEvidenceContract) -> str:
    canonical = json.dumps(
        contract_to_dict(contract), sort_keys=True, separators=(",", ":"),
        ensure_ascii=False, allow_nan=False,
    )
    return sha256(canonical.encode("utf-8")).hexdigest()


def scheme_configuration_fingerprint(
    scheme: DifferentialProtectionSchemeConfiguration,
) -> str:
    """Fingerprint scheme engineering configuration without its evidence envelope."""
    if not isinstance(scheme, DifferentialProtectionSchemeConfiguration):
        raise TypeError("scheme must be DifferentialProtectionSchemeConfiguration.")
    payload = scheme.to_dict()
    metadata = dict(payload.get("metadata") or {})
    metadata.pop(METADATA_KEY, None)
    metadata.pop("transformer_differential_commissioning_approval", None)
    payload["metadata"] = metadata
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return sha256(canonical.encode("utf-8")).hexdigest()


def lifecycle_to_dict(
    record: TransformerDifferentialAdapterEvidenceLifecycleRecord,
) -> dict[str, Any]:
    if not isinstance(record, TransformerDifferentialAdapterEvidenceLifecycleRecord):
        raise TypeError("record must be TransformerDifferentialAdapterEvidenceLifecycleRecord.")
    return {
        "contract_id": record.contract_id,
        "scheme_id": record.scheme_id,
        "transformer_id": record.transformer_id,
        "transformer_incarnation_id": record.transformer_incarnation_id,
        "scheme_revision": record.scheme_revision,
        "lifecycle_revision": record.lifecycle_revision,
        "status": record.status.value,
        "contract_fingerprint": record.contract_fingerprint,
        "scheme_configuration_fingerprint": record.scheme_configuration_fingerprint,
        "invalidation_reason": record.invalidation_reason,
    }


def lifecycle_from_dict(
    payload: Mapping[str, Any],
) -> TransformerDifferentialAdapterEvidenceLifecycleRecord:
    if not isinstance(payload, Mapping):
        raise TypeError("persisted transformer differential lifecycle must be a mapping.")
    return TransformerDifferentialAdapterEvidenceLifecycleRecord(
        contract_id=payload["contract_id"],
        scheme_id=payload["scheme_id"],
        transformer_id=payload["transformer_id"],
        transformer_incarnation_id=payload["transformer_incarnation_id"],
        scheme_revision=payload["scheme_revision"],
        lifecycle_revision=payload["lifecycle_revision"],
        status=payload["status"],
        contract_fingerprint=payload["contract_fingerprint"],
        scheme_configuration_fingerprint=payload.get("scheme_configuration_fingerprint"),
        invalidation_reason=payload.get("invalidation_reason"),
    )


def read_scheme_evidence(
    scheme: DifferentialProtectionSchemeConfiguration,
) -> tuple[TransformerDifferentialAdapterEvidenceContract, TransformerDifferentialAdapterEvidenceLifecycleRecord] | None:
    if not isinstance(scheme, DifferentialProtectionSchemeConfiguration):
        raise TypeError("scheme must be DifferentialProtectionSchemeConfiguration.")
    envelope = scheme.metadata.get(METADATA_KEY)
    if envelope is None:
        return None
    if not isinstance(envelope, Mapping) or set(envelope) != {"schema_version", "contract", "lifecycle"}:
        raise ValueError("Transformer 87T adapter evidence metadata has an unsupported envelope shape.")
    if envelope.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Unsupported transformer 87T adapter evidence metadata schema.")
    contract = contract_from_dict(envelope["contract"])
    lifecycle = lifecycle_from_dict(envelope["lifecycle"])
    if contract.scheme_id != scheme.scheme_id or lifecycle.scheme_id != scheme.scheme_id:
        raise ValueError("Persisted transformer 87T evidence belongs to a different differential scheme.")
    return contract, lifecycle


def with_scheme_evidence(
    scheme: DifferentialProtectionSchemeConfiguration,
    contract: TransformerDifferentialAdapterEvidenceContract,
    lifecycle: TransformerDifferentialAdapterEvidenceLifecycleRecord,
) -> DifferentialProtectionSchemeConfiguration:
    if contract.scheme_id != scheme.scheme_id or lifecycle.scheme_id != scheme.scheme_id:
        raise ValueError("Transformer 87T evidence identity must match its owning differential scheme.")
    metadata = dict(scheme.metadata)
    metadata[METADATA_KEY] = {
        "schema_version": SCHEMA_VERSION,
        "contract": contract_to_dict(contract),
        "lifecycle": lifecycle_to_dict(lifecycle),
    }
    return replace(scheme, metadata=metadata)


def invalidate_scheme_evidence(
    scheme: DifferentialProtectionSchemeConfiguration,
    reason: str,
) -> DifferentialProtectionSchemeConfiguration:
    evidence = read_scheme_evidence(scheme)
    if evidence is None:
        return scheme
    contract, lifecycle = evidence
    if lifecycle.status is TransformerDifferentialAdapterEvidenceLifecycleStatus.INVALIDATED:
        return scheme
    return with_scheme_evidence(scheme, contract, lifecycle.invalidate(reason))


def project_scheme_evidence_readiness(
    *,
    scheme: DifferentialProtectionSchemeConfiguration,
    live_transformer_id: str | None,
    live_transformer_incarnation_id: str | None,
    live_scheme_revision: int | None,
) -> TransformerDifferentialAdapterEvidenceReadinessProjection:
    evidence = read_scheme_evidence(scheme)
    if evidence is None:
        return TransformerDifferentialAdapterEvidenceReadinessProjection(
            scheme.scheme_id, TransformerDifferentialAdapterEvidenceReadiness.MISSING,
            ("Typed contract or lifecycle record is absent.",), None, None, False,
        )
    contract, lifecycle = evidence
    if contract_fingerprint(contract) != lifecycle.contract_fingerprint:
        return TransformerDifferentialAdapterEvidenceReadinessProjection(
            scheme.scheme_id, TransformerDifferentialAdapterEvidenceReadiness.STALE,
            ("Persisted contract fingerprint does not match its canonical typed evidence payload.",),
            lifecycle.contract_id, lifecycle.lifecycle_revision, False,
        )
    return project_transformer_differential_adapter_evidence_readiness(
        scheme_id=scheme.scheme_id,
        contract=contract,
        lifecycle=lifecycle,
        live_transformer_id=live_transformer_id,
        live_transformer_incarnation_id=live_transformer_incarnation_id,
        live_scheme_revision=live_scheme_revision,
        live_scheme_configuration_fingerprint=scheme_configuration_fingerprint(scheme),
    )


__all__ = [
    "METADATA_KEY",
    "contract_to_dict",
    "contract_from_dict",
    "contract_fingerprint",
    "scheme_configuration_fingerprint",
    "lifecycle_to_dict",
    "lifecycle_from_dict",
    "read_scheme_evidence",
    "with_scheme_evidence",
    "invalidate_scheme_evidence",
    "project_scheme_evidence_readiness",
]
