"""Read-only readiness projection for transformer differential CT associations.
The projection does not reconcile or invalidate persisted records.
"""
from __future__ import annotations
from dataclasses import dataclass
from math import isclose
from typing import Any, Mapping, Sequence

_STATES = {"READY", "MISSING", "STALE", "INVALIDATED", "AMBIGUOUS", "UNQUALIFIED"}

@dataclass(frozen=True, slots=True)
class TransformerDifferentialAssociationReadiness:
    binding_id: str
    status: str
    diagnostics: tuple[str, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.binding_id, str) or not self.binding_id.strip():
            raise ValueError("binding_id must be non-empty.")
        if self.status not in _STATES:
            raise ValueError("Unsupported association readiness status.")
        if not isinstance(self.diagnostics, tuple):
            raise ValueError("diagnostics must be an immutable tuple.")

@dataclass(frozen=True, slots=True)
class TransformerDifferentialSchemeReadiness:
    scheme_id: str
    status: str
    associations: tuple[TransformerDifferentialAssociationReadiness, ...]
    diagnostics: tuple[str, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.scheme_id, str) or not self.scheme_id.strip():
            raise ValueError("scheme_id must be non-empty.")
        if self.status not in _STATES:
            raise ValueError("Unsupported scheme readiness status.")

def project_transformer_differential_association_readiness(
    *, scheme_id: str, required_binding_ids: Sequence[str],
    associations: Sequence[Any], bindings: Mapping[str, Any],
    current_directions: Mapping[str, str],
) -> TransformerDifferentialSchemeReadiness:
    """Project A3.30 resolver output and A3.31 records without mutation.

    Direction evidence is supplied from the active scheme. It is deliberately
    not inferred or claimed to be persisted by the A3.31 lifecycle record.
    """
    if not isinstance(scheme_id, str) or not scheme_id.strip():
        raise ValueError("scheme_id must be non-empty.")
    if not isinstance(required_binding_ids, Sequence) or isinstance(required_binding_ids, (str, bytes)):
        raise TypeError("required_binding_ids must be a sequence.")
    if not isinstance(associations, Sequence) or isinstance(associations, (str, bytes)):
        raise TypeError("associations must be a sequence.")
    if not isinstance(bindings, Mapping) or not isinstance(current_directions, Mapping):
        raise TypeError("bindings and current_directions must be mappings.")
    required = tuple(required_binding_ids)
    if not required or any(not isinstance(x, str) or not x.strip() for x in required):
        raise ValueError("The scheme must explicitly declare binding IDs.")
    if len(set(required)) != len(required):
        raise ValueError("The scheme contains duplicate binding IDs.")

    by_id: dict[str, list[Any]] = {}
    for item in associations:
        key = getattr(item, "binding_id", None)
        if isinstance(key, str):
            by_id.setdefault(key, []).append(item)

    results: list[TransformerDifferentialAssociationReadiness] = []
    for binding_id in required:
        found = by_id.get(binding_id, [])
        if len(found) > 1:
            results.append(TransformerDifferentialAssociationReadiness(
                binding_id, "AMBIGUOUS", ("multiple resolver associations identify this binding",)))
            continue
        if not found:
            results.append(TransformerDifferentialAssociationReadiness(
                binding_id, "MISSING", ("explicit winding-to-CT resolver association is missing",)))
            continue
        binding = bindings.get(binding_id)
        if binding is None:
            results.append(TransformerDifferentialAssociationReadiness(
                binding_id, "MISSING", ("active Protection measurement binding is missing",)))
            continue
        try:
            record = binding.transformer_differential_association_lifecycle
        except (TypeError, ValueError, KeyError) as exc:
            results.append(TransformerDifferentialAssociationReadiness(
                binding_id, "UNQUALIFIED", (f"persisted lifecycle record is malformed: {exc}",)))
            continue
        if record is None:
            results.append(TransformerDifferentialAssociationReadiness(
                binding_id, "MISSING", ("persisted association lifecycle evidence is missing",)))
            continue
        if record.status != "ACTIVE":
            results.append(TransformerDifferentialAssociationReadiness(
                binding_id, "INVALIDATED", (f"persisted lifecycle status is {record.status}",)))
            continue

        association = found[0]
        diagnostics: list[str] = []
        fields = (
            "transformer_id", "transformer_incarnation_id", "winding_side",
            "winding_terminal_role", "ct_id", "ct_incarnation_id",
            "ct_primary_side", "ct_polarity", "phase_or_sequence",
        )
        for name in fields:
            if getattr(association, name, None) != getattr(record, name, None):
                diagnostics.append(f"{name} differs between resolver output and lifecycle record")
        if getattr(binding, "instrument_id", None) != record.ct_id:
            diagnostics.append("binding CT identity differs from lifecycle record")
        if getattr(binding, "source_equipment_id", None) != record.transformer_id:
            diagnostics.append("binding transformer identity differs from lifecycle record")
        if record.scheme_id != scheme_id:
            diagnostics.append("lifecycle record belongs to a different differential scheme")
        if getattr(binding, "electrical_side", "").strip().upper() != record.winding_side:
            diagnostics.append("binding winding side differs from lifecycle record")
        if getattr(binding, "phase_or_sequence", "").strip().upper() != record.phase_or_sequence:
            diagnostics.append("binding phase membership differs from lifecycle record")
        if getattr(binding, "instrument_primary_side", None) != record.ct_primary_side:
            diagnostics.append("binding CT primary side differs from lifecycle record")
        if getattr(binding, "instrument_primary_component_fingerprint", None) != record.ct_primary_component_fingerprint:
            diagnostics.append("binding CT primary topology fingerprint differs from lifecycle record")
        try:
            if not isclose(float(binding.instrument_ratio), float(association.ct_ratio), rel_tol=1e-9, abs_tol=0.0):
                diagnostics.append("binding CT ratio differs from live resolver output")
        except (AttributeError, TypeError, ValueError):
            diagnostics.append("binding CT ratio is unavailable or unqualified")

        direction = current_directions.get(binding_id)
        if direction is None:
            diagnostics.append("current scheme direction evidence is missing")
        elif direction != getattr(association, "current_direction", None):
            diagnostics.append("current scheme direction differs from resolver output")
        try:
            if record.snapshot_fingerprint != record.compute_snapshot_fingerprint():
                diagnostics.append("persisted lifecycle snapshot fingerprint is invalid")
        except (AttributeError, TypeError, ValueError):
            diagnostics.append("persisted lifecycle fingerprint cannot be verified")

        results.append(TransformerDifferentialAssociationReadiness(
            binding_id, "STALE" if diagnostics else "READY", tuple(diagnostics)))

    extra = sorted(set(by_id) - set(required))
    aggregate = ((f"resolver returned associations outside the scheme: {', '.join(extra)}",)
                 if extra else ())
    statuses = {item.status for item in results}
    if aggregate or "AMBIGUOUS" in statuses:
        overall = "AMBIGUOUS"
    elif statuses == {"READY"} and len(results) == len(required):
        overall = "READY"
    elif "INVALIDATED" in statuses:
        overall = "INVALIDATED"
    elif "STALE" in statuses:
        overall = "STALE"
    elif "UNQUALIFIED" in statuses:
        overall = "UNQUALIFIED"
    else:
        overall = "MISSING"
    return TransformerDifferentialSchemeReadiness(
        scheme_id.strip(), overall, tuple(results), aggregate)

__all__ = [
    "TransformerDifferentialAssociationReadiness",
    "TransformerDifferentialSchemeReadiness",
    "project_transformer_differential_association_readiness",
]
