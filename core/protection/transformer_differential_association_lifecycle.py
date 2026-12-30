"""Persisted lifecycle evidence for transformer differential CT associations.

This record captures explicit association identity and revision state. It is
not a transformer compensation model and cannot enable ANSI 87T evaluation.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from hashlib import sha256
import json
from math import isfinite
from typing import Any, Mapping


@dataclass(frozen=True, slots=True)
class TransformerDifferentialAssociationLifecycle:
    """Immutable, revisioned association evidence for one scheme binding."""

    binding_id: str
    scheme_id: str
    transformer_id: str
    transformer_incarnation_id: str
    ct_id: str
    ct_incarnation_id: str
    winding_side: str
    winding_terminal_role: str
    ct_primary_side: str
    ct_polarity: str
    ct_primary_component_fingerprint: str
    phase_or_sequence: str
    ct_primary_rated_current_a: float
    ct_secondary_rated_current_a: float
    revision: int
    status: str = "ACTIVE"
    invalidation_reason: str | None = None
    snapshot_fingerprint: str = ""

    def __post_init__(self) -> None:
        for name in (
            "binding_id", "scheme_id", "transformer_id",
            "transformer_incarnation_id", "ct_id", "ct_incarnation_id",
            "winding_terminal_role", "ct_primary_component_fingerprint",
            "phase_or_sequence",
        ):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string.")
            object.__setattr__(self, name, value.strip())
        for name, allowed in (
            ("winding_side", {"HV", "LV"}),
            ("ct_primary_side", {"P1", "P2"}),
            ("ct_polarity", {"P1_P2", "P2_P1"}),
            ("status", {"ACTIVE", "INVALIDATED"}),
        ):
            value = getattr(self, name)
            if not isinstance(value, str) or value.strip().upper() not in allowed:
                raise ValueError(f"{name} must be one of {sorted(allowed)}.")
            object.__setattr__(self, name, value.strip().upper())
        if isinstance(self.revision, bool) or not isinstance(self.revision, int) or self.revision < 1:
            raise ValueError("revision must be a positive integer.")
        for name in ("ct_primary_rated_current_a", "ct_secondary_rated_current_a"):
            value = float(getattr(self, name))
            if not isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be finite and positive.")
            object.__setattr__(self, name, value)
        if self.status == "ACTIVE" and self.invalidation_reason is not None:
            raise ValueError("An ACTIVE association cannot carry an invalidation reason.")
        if self.status == "INVALIDATED" and (
            not isinstance(self.invalidation_reason, str) or not self.invalidation_reason.strip()
        ):
            raise ValueError("An INVALIDATED association requires an explicit reason.")
        expected = self.compute_snapshot_fingerprint()
        if self.snapshot_fingerprint and self.snapshot_fingerprint != expected:
            raise ValueError("snapshot_fingerprint does not match the persisted association snapshot.")
        object.__setattr__(self, "snapshot_fingerprint", expected)

    def _snapshot_payload(self) -> dict[str, Any]:
        return {
            "binding_id": self.binding_id,
            "scheme_id": self.scheme_id,
            "transformer_id": self.transformer_id,
            "transformer_incarnation_id": self.transformer_incarnation_id,
            "ct_id": self.ct_id,
            "ct_incarnation_id": self.ct_incarnation_id,
            "winding_side": self.winding_side,
            "winding_terminal_role": self.winding_terminal_role,
            "ct_primary_side": self.ct_primary_side,
            "ct_polarity": self.ct_polarity,
            "ct_primary_component_fingerprint": self.ct_primary_component_fingerprint,
            "phase_or_sequence": self.phase_or_sequence,
            "ct_primary_rated_current_a": self.ct_primary_rated_current_a,
            "ct_secondary_rated_current_a": self.ct_secondary_rated_current_a,
        }

    def compute_snapshot_fingerprint(self) -> str:
        payload = json.dumps(self._snapshot_payload(), sort_keys=True, separators=(",", ":"))
        return "transformer-87t-association:v1:" + sha256(payload.encode("utf-8")).hexdigest()

    def invalidate(self, reason: str) -> "TransformerDifferentialAssociationLifecycle":
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("Association invalidation requires a non-empty reason.")
        if self.status == "INVALIDATED":
            raise ValueError("An already invalidated association cannot be invalidated again.")
        return replace(
            self,
            revision=self.revision + 1,
            status="INVALIDATED",
            invalidation_reason=reason.strip(),
            snapshot_fingerprint="",
        )

    def supersede(
        self,
        *,
        transformer_incarnation_id: str,
        ct_incarnation_id: str,
        winding_terminal_role: str,
        ct_primary_side: str,
        ct_polarity: str,
        ct_primary_component_fingerprint: str,
        ct_primary_rated_current_a: float,
        ct_secondary_rated_current_a: float,
    ) -> "TransformerDifferentialAssociationLifecycle":
        """Create a new active revision; callers must supply freshly verified evidence."""
        return TransformerDifferentialAssociationLifecycle(
            binding_id=self.binding_id,
            scheme_id=self.scheme_id,
            transformer_id=self.transformer_id,
            transformer_incarnation_id=transformer_incarnation_id,
            ct_id=self.ct_id,
            ct_incarnation_id=ct_incarnation_id,
            winding_side=self.winding_side,
            winding_terminal_role=winding_terminal_role,
            ct_primary_side=ct_primary_side,
            ct_polarity=ct_polarity,
            ct_primary_component_fingerprint=ct_primary_component_fingerprint,
            phase_or_sequence=self.phase_or_sequence,
            ct_primary_rated_current_a=ct_primary_rated_current_a,
            ct_secondary_rated_current_a=ct_secondary_rated_current_a,
            revision=self.revision + 1,
        )

    def matches_live_snapshot(self, snapshot: Mapping[str, Any]) -> bool:
        """Return true only for an exact match to all captured physical identity evidence."""
        return self.status == "ACTIVE" and dict(snapshot) == self._snapshot_payload()

    def to_dict(self) -> dict[str, Any]:
        return {
            **self._snapshot_payload(),
            "revision": self.revision,
            "status": self.status,
            "invalidation_reason": self.invalidation_reason,
            "snapshot_fingerprint": self.snapshot_fingerprint,
            "schema_version": 1,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "TransformerDifferentialAssociationLifecycle":
        if not isinstance(data, Mapping) or data.get("schema_version") != 1:
            raise ValueError("Unsupported transformer differential association lifecycle schema.")
        fields = {
            key: data[key] for key in (
                "binding_id", "scheme_id", "transformer_id",
                "transformer_incarnation_id", "ct_id", "ct_incarnation_id",
                "winding_side", "winding_terminal_role", "ct_primary_side",
                "ct_polarity", "ct_primary_component_fingerprint",
                "phase_or_sequence", "ct_primary_rated_current_a",
                "ct_secondary_rated_current_a", "revision", "status",
                "invalidation_reason", "snapshot_fingerprint",
            )
        }
        return cls(**fields)


__all__ = ["TransformerDifferentialAssociationLifecycle"]
