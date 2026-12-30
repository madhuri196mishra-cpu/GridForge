"""Canonical persistence for transformer 87T commissioning approval history.

The existing DifferentialProtectionSchemeConfiguration.metadata remains the
single persistence owner. Records are append-only approval/revocation events;
this module never grants protection execution authority.
"""
from __future__ import annotations

from dataclasses import replace
from hashlib import sha256
import json
from typing import Any, Mapping

from core.protection.project_configuration import DifferentialProtectionSchemeConfiguration
from core.protection.transformer_differential_commissioning_approval import (
    TransformerDifferentialCommissioningRecord,
    TransformerDifferentialCommissioningSnapshot,
    transformer_differential_commissioning_status,
)

METADATA_KEY = "transformer_differential_commissioning_approval"
SCHEMA_VERSION = 1


def record_to_dict(record: TransformerDifferentialCommissioningRecord) -> dict[str, Any]:
    if not isinstance(record, TransformerDifferentialCommissioningRecord):
        raise TypeError("record must be TransformerDifferentialCommissioningRecord.")
    return record.to_dict()


def record_from_dict(payload: Mapping[str, Any]) -> TransformerDifferentialCommissioningRecord:
    if not isinstance(payload, Mapping):
        raise TypeError("persisted 87T commissioning approval record must be a mapping.")
    return TransformerDifferentialCommissioningRecord.from_dict(payload)


def read_scheme_approval_history(
    scheme: DifferentialProtectionSchemeConfiguration,
) -> tuple[TransformerDifferentialCommissioningRecord, ...]:
    if not isinstance(scheme, DifferentialProtectionSchemeConfiguration):
        raise TypeError("scheme must be DifferentialProtectionSchemeConfiguration.")
    envelope = scheme.metadata.get(METADATA_KEY)
    if envelope is None:
        return ()
    if not isinstance(envelope, Mapping) or set(envelope) != {"schema_version", "records"}:
        raise ValueError("Transformer 87T commissioning approval envelope has an unsupported shape.")
    if envelope.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Unsupported transformer 87T commissioning approval schema version.")
    raw_records = envelope.get("records")
    if not isinstance(raw_records, (list, tuple)):
        raise ValueError("Transformer 87T commissioning approval records must be an array.")
    records = tuple(record_from_dict(item) for item in raw_records)
    record_ids = tuple(item.record_id for item in records)
    if len(record_ids) != len(set(record_ids)):
        raise ValueError("Transformer 87T commissioning approval history contains duplicate record IDs.")
    for item in records:
        if item.scheme_id != scheme.scheme_id:
            raise ValueError("Transformer 87T commissioning approval history belongs to another scheme.")
    return records


def with_appended_approval_record(
    scheme: DifferentialProtectionSchemeConfiguration,
    record: TransformerDifferentialCommissioningRecord,
) -> DifferentialProtectionSchemeConfiguration:
    if not isinstance(scheme, DifferentialProtectionSchemeConfiguration):
        raise TypeError("scheme must be DifferentialProtectionSchemeConfiguration.")
    if not isinstance(record, TransformerDifferentialCommissioningRecord):
        raise TypeError("record must be TransformerDifferentialCommissioningRecord.")
    if record.scheme_id != scheme.scheme_id:
        raise ValueError("Commissioning approval record must match its owning differential scheme.")
    history = read_scheme_approval_history(scheme)
    if any(item.record_id == record.record_id for item in history):
        raise ValueError(f"Commissioning approval record already exists: {record.record_id}")
    if any(item.project_id != record.project_id for item in history):
        raise ValueError("Approval history cannot cross project identities.")
    metadata = dict(scheme.metadata)
    metadata[METADATA_KEY] = {
        "schema_version": SCHEMA_VERSION,
        "records": [item.to_dict() for item in (*history, record)],
    }
    return replace(scheme, metadata=metadata)


def preserve_approval_history(
    previous: DifferentialProtectionSchemeConfiguration,
    replacement: DifferentialProtectionSchemeConfiguration,
) -> DifferentialProtectionSchemeConfiguration:
    """Preserve append-only history across generic scheme edits.

    The live scheme fingerprint changes independently, so old approvals project
    as STALE. A caller cannot silently replace or erase the history envelope.
    """
    if previous.scheme_id != replacement.scheme_id:
        raise ValueError("Cannot transfer commissioning history between schemes.")
    history = read_scheme_approval_history(previous)
    if not history:
        return replacement
    metadata = dict(replacement.metadata)
    existing = metadata.get(METADATA_KEY)
    prior_envelope = previous.metadata.get(METADATA_KEY)
    if existing is not None and existing != prior_envelope:
        raise ValueError("Generic scheme edits cannot replace commissioning approval history.")
    metadata[METADATA_KEY] = prior_envelope
    return replace(replacement, metadata=metadata)


def scheme_configuration_fingerprint(
    scheme: DifferentialProtectionSchemeConfiguration,
) -> str:
    """Fingerprint authored scheme configuration without its approval history."""
    if not isinstance(scheme, DifferentialProtectionSchemeConfiguration):
        raise TypeError("scheme must be DifferentialProtectionSchemeConfiguration.")
    payload = scheme.to_dict()
    metadata = dict(payload.get("metadata") or {})
    metadata.pop(METADATA_KEY, None)
    payload["metadata"] = metadata
    canonical = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    )
    return sha256(canonical.encode("utf-8")).hexdigest()


def project_scheme_commissioning_approval_status(
    scheme: DifferentialProtectionSchemeConfiguration,
    snapshot: TransformerDifferentialCommissioningSnapshot | None,
) -> str:
    """Project approval evidence only; unavailable live evidence is UNQUALIFIED."""
    history = read_scheme_approval_history(scheme)
    if snapshot is None:
        return "UNQUALIFIED"
    if snapshot.scheme_id != scheme.scheme_id:
        return "STALE"
    if snapshot.scheme_configuration_fingerprint != scheme_configuration_fingerprint(scheme):
        return "STALE"
    return transformer_differential_commissioning_status(snapshot, history)


__all__ = [
    "METADATA_KEY",
    "SCHEMA_VERSION",
    "record_to_dict",
    "record_from_dict",
    "read_scheme_approval_history",
    "with_appended_approval_record",
    "preserve_approval_history",
    "scheme_configuration_fingerprint",
    "project_scheme_commissioning_approval_status",
]
