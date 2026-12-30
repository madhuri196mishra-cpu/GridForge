"""Lifecycle and read-only readiness projection for transformer 87T adapter evidence.

Evidence completeness is not execution authorization. This module does not
calculate compensation, evaluate differential current, or operate protection.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from hashlib import sha256
import json
from typing import Any, Mapping


class TransformerDifferentialAdapterEvidenceLifecycleStatus(str, Enum):
    ACTIVE = "ACTIVE"
    INVALIDATED = "INVALIDATED"


class TransformerDifferentialAdapterEvidenceReadiness(str, Enum):
    MISSING = "MISSING"
    STALE = "STALE"
    INVALIDATED = "INVALIDATED"
    UNQUALIFIED = "UNQUALIFIED"
    EVIDENCE_COMPLETE = "EVIDENCE_COMPLETE"


def _required_text(value: str, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be non-empty.")
    return value.strip()


def _canonical_fingerprint(payload: Mapping[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class TransformerDifferentialAdapterEvidenceLifecycleRecord:
    """Immutable persisted lifecycle pointer to one exact evidence contract."""

    contract_id: str
    scheme_id: str
    transformer_id: str
    transformer_incarnation_id: str
    scheme_revision: int
    lifecycle_revision: int
    status: TransformerDifferentialAdapterEvidenceLifecycleStatus | str
    contract_fingerprint: str
    scheme_configuration_fingerprint: str | None = None
    invalidation_reason: str | None = None

    def __post_init__(self) -> None:
        for name in ("contract_id", "scheme_id", "transformer_id", "transformer_incarnation_id", "contract_fingerprint"):
            object.__setattr__(self, name, _required_text(getattr(self, name), name))
        for name in ("scheme_revision", "lifecycle_revision"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer.")
        try:
            status = TransformerDifferentialAdapterEvidenceLifecycleStatus(self.status)
        except (TypeError, ValueError) as exc:
            raise ValueError("Unsupported adapter evidence lifecycle status.") from exc
        object.__setattr__(self, "status", status)
        if self.scheme_configuration_fingerprint is not None:
            object.__setattr__(self, "scheme_configuration_fingerprint", _required_text(self.scheme_configuration_fingerprint, "scheme_configuration_fingerprint"))
        if self.invalidation_reason is not None:
            object.__setattr__(self, "invalidation_reason", _required_text(self.invalidation_reason, "invalidation_reason"))
        if status is TransformerDifferentialAdapterEvidenceLifecycleStatus.ACTIVE and self.invalidation_reason is not None:
            raise ValueError("ACTIVE evidence lifecycle cannot carry an invalidation reason.")
        if status is TransformerDifferentialAdapterEvidenceLifecycleStatus.INVALIDATED and not self.invalidation_reason:
            raise ValueError("INVALIDATED evidence lifecycle requires an explicit reason.")

    def invalidate(self, reason: str) -> "TransformerDifferentialAdapterEvidenceLifecycleRecord":
        return TransformerDifferentialAdapterEvidenceLifecycleRecord(
            contract_id=self.contract_id,
            scheme_id=self.scheme_id,
            transformer_id=self.transformer_id,
            transformer_incarnation_id=self.transformer_incarnation_id,
            scheme_revision=self.scheme_revision,
            lifecycle_revision=self.lifecycle_revision + 1,
            status=TransformerDifferentialAdapterEvidenceLifecycleStatus.INVALIDATED,
            contract_fingerprint=self.contract_fingerprint,
            scheme_configuration_fingerprint=self.scheme_configuration_fingerprint,
            invalidation_reason=_required_text(reason, "reason"),
        )


@dataclass(frozen=True, slots=True)
class TransformerDifferentialAdapterEvidenceReadinessProjection:
    """Read-only status for one contract; never enables numerical execution."""

    scheme_id: str
    status: TransformerDifferentialAdapterEvidenceReadiness
    diagnostics: tuple[str, ...]
    contract_id: str | None
    lifecycle_revision: int | None
    evidence_complete: bool
    execution_authorized: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "scheme_id", _required_text(self.scheme_id, "scheme_id"))
        object.__setattr__(self, "diagnostics", tuple(str(item) for item in self.diagnostics))
        if self.execution_authorized:
            raise ValueError("Transformer 87T adapter evidence projection cannot authorize execution.")


def project_transformer_differential_adapter_evidence_readiness(
    *,
    scheme_id: str,
    contract: Any | None,
    lifecycle: TransformerDifferentialAdapterEvidenceLifecycleRecord | None,
    live_transformer_id: str | None,
    live_transformer_incarnation_id: str | None,
    live_scheme_revision: int | None,
    live_scheme_configuration_fingerprint: str | None = None,
) -> TransformerDifferentialAdapterEvidenceReadinessProjection:
    """Project contract/lifecycle consistency without mutation or inference."""
    scheme_id = _required_text(scheme_id, "scheme_id")
    if contract is None or lifecycle is None:
        return TransformerDifferentialAdapterEvidenceReadinessProjection(
            scheme_id, TransformerDifferentialAdapterEvidenceReadiness.MISSING,
            ("Typed contract or lifecycle record is absent.",),
            getattr(contract, "contract_id", None), getattr(lifecycle, "lifecycle_revision", None), False,
        )
    if lifecycle.status is TransformerDifferentialAdapterEvidenceLifecycleStatus.INVALIDATED:
        return TransformerDifferentialAdapterEvidenceReadinessProjection(
            scheme_id, TransformerDifferentialAdapterEvidenceReadiness.INVALIDATED,
            (lifecycle.invalidation_reason or "Lifecycle explicitly invalidated.",),
            lifecycle.contract_id, lifecycle.lifecycle_revision, False,
        )
    identity = (
        getattr(contract, "scheme_id", None) == scheme_id == lifecycle.scheme_id
        and getattr(contract, "contract_id", None) == lifecycle.contract_id
        and getattr(contract, "transformer_id", None) == lifecycle.transformer_id
        and getattr(contract, "transformer_incarnation_id", None) == lifecycle.transformer_incarnation_id
        and live_transformer_id == lifecycle.transformer_id
        and live_transformer_incarnation_id == lifecycle.transformer_incarnation_id
        and lifecycle.scheme_configuration_fingerprint is not None
        and live_scheme_configuration_fingerprint == lifecycle.scheme_configuration_fingerprint
    )
    if not identity or live_scheme_revision != lifecycle.scheme_revision or getattr(contract, "scheme_revision", None) != lifecycle.scheme_revision:
        return TransformerDifferentialAdapterEvidenceReadinessProjection(
            scheme_id, TransformerDifferentialAdapterEvidenceReadiness.STALE,
            ("Contract, lifecycle, live transformer incarnation or scheme revision do not match.",),
            lifecycle.contract_id, lifecycle.lifecycle_revision, False,
        )
    evidence_complete = bool(getattr(contract, "evidence_complete", False))
    status = (
        TransformerDifferentialAdapterEvidenceReadiness.EVIDENCE_COMPLETE
        if evidence_complete else TransformerDifferentialAdapterEvidenceReadiness.UNQUALIFIED
    )
    diagnostics = () if evidence_complete else ("One or more supervision evidence records remain missing or unqualified.",)
    return TransformerDifferentialAdapterEvidenceReadinessProjection(
        scheme_id, status, diagnostics, lifecycle.contract_id,
        lifecycle.lifecycle_revision, evidence_complete, False,
    )
