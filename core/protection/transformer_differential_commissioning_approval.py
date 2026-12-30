"""Provider-authorized Transformer 87T commissioning approval evidence.

This module records approval/revocation evidence; it does not calculate
transformer differential compensation, validate CT wiring, or enable a relay.
Those remain owned by the authoritative protection and topology services.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
import hashlib
import json
from typing import Any, Mapping



def _required_text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string.")
    return value.strip()


def _positive_revision(value: object, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{field} must be a positive integer.")
    return value


def _fingerprint(value: object, field: str) -> str:
    text = _required_text(value, field).lower()
    if len(text) != 64 or any(char not in "0123456789abcdef" for char in text):
        raise ValueError(f"{field} must be a SHA-256 hexadecimal digest.")
    return text


def _timestamp(value: object, field: str) -> str:
    text = _required_text(value, field)
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} must be an ISO-8601 timestamp.") from exc
    if parsed.utcoffset() is None:
        raise ValueError(f"{field} must include an explicit UTC offset.")
    return text


def _canonical_fingerprint(payload: Mapping[str, Any]) -> str:
    encoded = json.dumps(
        dict(payload), sort_keys=True, separators=(",", ":"),
        ensure_ascii=True, allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True, slots=True)
class TransformerDifferentialCommissioningSnapshot:
    """Exact 87T evidence boundary requiring commissioning approval."""

    project_id: str
    activation_generation: int
    scheme_id: str
    transformer_id: str
    transformer_incarnation_id: str
    scheme_configuration_fingerprint: str
    transformer_revision: int
    topology_revision: int
    association_id: str
    association_fingerprint: str
    high_voltage_winding_id: str
    low_voltage_winding_id: str
    measurement_binding_ids: tuple[str, ...]
    ct_commissioning_ids: tuple[str, ...]
    ct_evidence_snapshot_fingerprint: str
    compensation_contract_id: str
    compensation_fingerprint: str
    supervision_contract_id: str
    supervision_fingerprint: str
    evidence_revision: int

    def __post_init__(self) -> None:
        for field in (
            "project_id", "scheme_id", "transformer_id", "transformer_incarnation_id", "association_id",
            "high_voltage_winding_id", "low_voltage_winding_id",
            "compensation_contract_id", "supervision_contract_id",
        ):
            object.__setattr__(self, field, _required_text(getattr(self, field), field))
        for field in (
            "activation_generation", "transformer_revision", "topology_revision",
            "evidence_revision",
        ):
            object.__setattr__(self, field, _positive_revision(getattr(self, field), field))
        for field in (
            "association_fingerprint", "scheme_configuration_fingerprint", "ct_evidence_snapshot_fingerprint", "compensation_fingerprint",
            "supervision_fingerprint",
        ):
            object.__setattr__(self, field, _fingerprint(getattr(self, field), field))
        if self.high_voltage_winding_id == self.low_voltage_winding_id:
            raise ValueError("87T high- and low-voltage winding identities must be distinct.")
        for field in ("measurement_binding_ids", "ct_commissioning_ids"):
            values = tuple(getattr(self, field))
            if not values or any(not isinstance(item, str) or not item.strip() for item in values):
                raise ValueError(f"{field} must contain explicit non-empty identities.")
            normalized = tuple(item.strip() for item in values)
            if len(set(normalized)) != len(normalized):
                raise ValueError(f"{field} must not contain duplicate identities.")
            object.__setattr__(self, field, normalized)
        if len(self.measurement_binding_ids) != len(self.ct_commissioning_ids):
            raise ValueError(
                "Every 87T CT measurement binding must have one explicit CT commissioning identity."
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_id": self.project_id,
            "activation_generation": self.activation_generation,
            "scheme_id": self.scheme_id,
            "transformer_id": self.transformer_id,
            "transformer_incarnation_id": self.transformer_incarnation_id,
            "scheme_configuration_fingerprint": self.scheme_configuration_fingerprint,
            "transformer_revision": self.transformer_revision,
            "topology_revision": self.topology_revision,
            "association_id": self.association_id,
            "association_fingerprint": self.association_fingerprint,
            "high_voltage_winding_id": self.high_voltage_winding_id,
            "low_voltage_winding_id": self.low_voltage_winding_id,
            "measurement_binding_ids": list(self.measurement_binding_ids),
            "ct_commissioning_ids": list(self.ct_commissioning_ids),
            "ct_evidence_snapshot_fingerprint": self.ct_evidence_snapshot_fingerprint,
            "compensation_contract_id": self.compensation_contract_id,
            "compensation_fingerprint": self.compensation_fingerprint,
            "supervision_contract_id": self.supervision_contract_id,
            "supervision_fingerprint": self.supervision_fingerprint,
            "evidence_revision": self.evidence_revision,
        }

    @property
    def evidence_fingerprint(self) -> str:
        return _canonical_fingerprint(self.to_dict())

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "TransformerDifferentialCommissioningSnapshot":
        if not isinstance(value, Mapping):
            raise TypeError("87T commissioning snapshot must be a mapping.")
        expected = {
            "project_id", "activation_generation", "scheme_id", "transformer_id",
            "transformer_incarnation_id", "scheme_configuration_fingerprint", "transformer_revision", "topology_revision", "association_id",
            "association_fingerprint", "high_voltage_winding_id",
            "low_voltage_winding_id", "measurement_binding_ids",
            "ct_commissioning_ids", "ct_evidence_snapshot_fingerprint", "compensation_contract_id",
            "compensation_fingerprint", "supervision_contract_id",
            "supervision_fingerprint", "evidence_revision",
        }
        if set(value) != expected:
            raise ValueError(
                "87T commissioning snapshot fields are not canonical; "
                f"missing={sorted(expected - set(value))}, unknown={sorted(set(value) - expected)}."
            )
        return cls(**dict(value))


class TransformerDifferentialCommissioningAction(str, Enum):
    APPROVED = "APPROVED"
    REVOKED = "REVOKED"


@dataclass(frozen=True, slots=True)
class TransformerDifferentialCommissioningRecord:
    """Immutable approval/revocation event tied to one exact 87T snapshot."""

    record_id: str
    action: TransformerDifferentialCommissioningAction
    project_id: str
    activation_generation: int
    scheme_id: str
    evidence_revision: int
    evidence_fingerprint: str
    authorization_id: str
    provider_reference: str
    policy_id: str
    authenticated_principal_id: str
    prepared_by: str | None
    verified_by: str | None
    approved_by: str | None
    recorded_at: str
    reason: str | None = None

    def __post_init__(self) -> None:
        for field in (
            "record_id", "project_id", "scheme_id", "authorization_id",
            "provider_reference", "policy_id", "authenticated_principal_id",
        ):
            object.__setattr__(self, field, _required_text(getattr(self, field), field))
        try:
            action = TransformerDifferentialCommissioningAction(self.action)
        except ValueError as exc:
            raise ValueError("87T commissioning action must be APPROVED or REVOKED.") from exc
        object.__setattr__(self, "action", action)
        for field in ("activation_generation", "evidence_revision"):
            object.__setattr__(self, field, _positive_revision(getattr(self, field), field))
        object.__setattr__(self, "evidence_fingerprint", _fingerprint(self.evidence_fingerprint, "evidence_fingerprint"))
        object.__setattr__(self, "recorded_at", _timestamp(self.recorded_at, "recorded_at"))
        for field in ("prepared_by", "verified_by", "approved_by", "reason"):
            value = getattr(self, field)
            if value is not None:
                object.__setattr__(self, field, _required_text(value, field))
        if action is TransformerDifferentialCommissioningAction.APPROVED:
            if not all((self.prepared_by, self.verified_by, self.approved_by)):
                raise ValueError("87T approval requires prepared_by, verified_by and approved_by identities.")
            if self.approved_by != self.authenticated_principal_id:
                raise ValueError("87T approving actor must match the authenticated principal.")
        elif not self.reason:
            raise ValueError("87T commissioning revocation requires an explicit reason.")

    @classmethod
    def from_authorization(
        cls,
        snapshot: TransformerDifferentialCommissioningSnapshot,
        authorization: Any,
        *,
        record_id: str,
        recorded_at: str,
        reason: str | None = None,
    ) -> "TransformerDifferentialCommissioningRecord":
        """Accept only provider authorization for this exact project/scheme/evidence."""
        if not isinstance(snapshot, TransformerDifferentialCommissioningSnapshot):
            raise TypeError("snapshot must be a TransformerDifferentialCommissioningSnapshot.")
        required_authorization_fields = (
            "action", "project_id", "activation_generation", "scope_type", "scope_id",
            "evidence_revision", "evidence_fingerprint", "authorization_id", "provider_reference", "policy_id",
            "authenticated_principal_id", "prepared_by", "verified_by", "approved_by", "issued_at",
        )
        if any(not hasattr(authorization, field) for field in required_authorization_fields):
            raise TypeError("authorization must expose the provider-issued commissioning authorization fields.")
        expected_action = "APPROVE" if authorization.action == "APPROVE" else "REVOKE"
        expected = (
            snapshot.project_id, snapshot.activation_generation, "transformer_87t",
            snapshot.scheme_id, snapshot.evidence_revision, snapshot.evidence_fingerprint,
        )
        actual = (
            authorization.project_id, authorization.activation_generation,
            authorization.scope_type, authorization.scope_id,
            authorization.evidence_revision, authorization.evidence_fingerprint,
        )
        if actual != expected:
            raise ValueError("Organisational authorization does not match the exact 87T snapshot.")
        if authorization.action not in {"APPROVE", "REVOKE"}:
            raise ValueError("Unsupported commissioning authorization action.")
        return cls(
            record_id=record_id,
            action=(
                TransformerDifferentialCommissioningAction.APPROVED
                if expected_action == "APPROVE"
                else TransformerDifferentialCommissioningAction.REVOKED
            ),
            project_id=snapshot.project_id,
            activation_generation=snapshot.activation_generation,
            scheme_id=snapshot.scheme_id,
            evidence_revision=snapshot.evidence_revision,
            evidence_fingerprint=snapshot.evidence_fingerprint,
            authorization_id=authorization.authorization_id,
            provider_reference=authorization.provider_reference,
            policy_id=authorization.policy_id,
            authenticated_principal_id=authorization.authenticated_principal_id,
            prepared_by=authorization.prepared_by,
            verified_by=authorization.verified_by,
            approved_by=authorization.approved_by,
            recorded_at=recorded_at,
            reason=reason,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "action": self.action.value,
            "project_id": self.project_id,
            "activation_generation": self.activation_generation,
            "scheme_id": self.scheme_id,
            "evidence_revision": self.evidence_revision,
            "evidence_fingerprint": self.evidence_fingerprint,
            "authorization_id": self.authorization_id,
            "provider_reference": self.provider_reference,
            "policy_id": self.policy_id,
            "authenticated_principal_id": self.authenticated_principal_id,
            "prepared_by": self.prepared_by,
            "verified_by": self.verified_by,
            "approved_by": self.approved_by,
            "recorded_at": self.recorded_at,
            "reason": self.reason,
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "TransformerDifferentialCommissioningRecord":
        if not isinstance(value, Mapping):
            raise TypeError("87T commissioning record must be a mapping.")
        expected = {
            "record_id", "action", "project_id", "activation_generation", "scheme_id",
            "evidence_revision", "evidence_fingerprint", "authorization_id", "provider_reference", "policy_id",
            "authenticated_principal_id", "prepared_by", "verified_by", "approved_by",
            "recorded_at", "reason",
        }
        if set(value) != expected:
            raise ValueError(
                "87T commissioning record fields are not canonical; "
                f"missing={sorted(expected - set(value))}, unknown={sorted(set(value) - expected)}."
            )
        return cls(**dict(value))


def transformer_differential_commissioning_status(
    snapshot: TransformerDifferentialCommissioningSnapshot,
    records: tuple[TransformerDifferentialCommissioningRecord, ...],
) -> str:
    """Return evidence status only; this is not relay operational readiness."""
    if not isinstance(snapshot, TransformerDifferentialCommissioningSnapshot):
        raise TypeError("snapshot must be a TransformerDifferentialCommissioningSnapshot.")
    history = tuple(records)
    if any(not isinstance(item, TransformerDifferentialCommissioningRecord) for item in history):
        raise TypeError("records must contain only TransformerDifferentialCommissioningRecord values.")
    matching = tuple(
        item for item in history
        if item.project_id == snapshot.project_id
        and item.activation_generation == snapshot.activation_generation
        and item.scheme_id == snapshot.scheme_id
    )
    if not matching:
        return "MISSING"
    # The caller supplies the append-only event sequence; the final matching
    # event is authoritative. A decision for an older snapshot is stale even
    # when that historical decision was a revocation.
    latest = matching[-1]
    if (
        latest.evidence_revision != snapshot.evidence_revision
        or latest.evidence_fingerprint != snapshot.evidence_fingerprint
    ):
        return "STALE"
    if latest.action is TransformerDifferentialCommissioningAction.REVOKED:
        return "REVOKED"
    return "APPROVED"


__all__ = [
    "TransformerDifferentialCommissioningSnapshot",
    "TransformerDifferentialCommissioningAction",
    "TransformerDifferentialCommissioningRecord",
    "transformer_differential_commissioning_status",
]
