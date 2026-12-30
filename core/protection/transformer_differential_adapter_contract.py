"""Typed evidence contracts for a future transformer ANSI 87T adapter.

This module records explicit compensation and supervision evidence. It does
not calculate compensation, evaluate differential current, or authorize trips.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class TransformerDifferentialPhaseSequence(str, Enum):
    ABC = "ABC"
    ACB = "ACB"


class TransformerDifferentialCurrentBasis(str, Enum):
    PRIMARY_AMPS = "PRIMARY_AMPS"


class TransformerDifferentialCTPolarityTreatment(str, Enum):
    APPLY_FROM_ASSOCIATION = "APPLY_FROM_ASSOCIATION"
    ALREADY_APPLIED_TO_INPUT = "ALREADY_APPLIED_TO_INPUT"


class TransformerDifferentialZeroSequenceTreatment(str, Enum):
    PRESERVE = "PRESERVE"
    REMOVE = "REMOVE"
    RETAIN_AND_COMPENSATE = "RETAIN_AND_COMPENSATE"


class TransformerDifferentialSupervisionStatus(str, Enum):
    CONFIGURED = "CONFIGURED"
    REQUIRED_MISSING = "REQUIRED_MISSING"
    NOT_APPLICABLE_APPROVED = "NOT_APPLICABLE_APPROVED"
    UNQUALIFIED = "UNQUALIFIED"


def _required_text(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty evidence reference or value.")
    return value.strip()


@dataclass(frozen=True, slots=True)
class TransformerDifferentialCompensationConvention:
    """Versioned, explicit mathematical reference convention; no defaults."""

    convention_id: str
    schema_version: int
    transformer_id: str
    transformer_incarnation_id: str
    winding_order: tuple[str, str]
    phase_sequence: TransformerDifferentialPhaseSequence | str
    current_basis: TransformerDifferentialCurrentBasis | str
    zone_positive_direction: str
    ct_polarity_treatment: TransformerDifferentialCTPolarityTreatment | str
    phase_shift_sign_convention: str
    ratio_normalization_convention: str
    zero_sequence_treatment: TransformerDifferentialZeroSequenceTreatment | str
    vector_group_evidence_ref: str
    solver_current_reference_evidence_ref: str
    winding_connection_evidence_ref: str
    grounding_evidence_ref: str

    def __post_init__(self) -> None:
        for name in (
            "convention_id", "transformer_id", "transformer_incarnation_id",
            "zone_positive_direction", "phase_shift_sign_convention",
            "ratio_normalization_convention", "vector_group_evidence_ref",
            "solver_current_reference_evidence_ref", "winding_connection_evidence_ref",
            "grounding_evidence_ref",
        ):
            object.__setattr__(self, name, _required_text(getattr(self, name), name))
        if isinstance(self.schema_version, bool) or not isinstance(self.schema_version, int) or self.schema_version != 1:
            raise ValueError("Only transformer differential compensation schema_version=1 is supported.")
        order = tuple(str(side).strip().upper() for side in self.winding_order)
        if len(order) != 2 or set(order) != {"HV", "LV"}:
            raise ValueError("winding_order must explicitly contain HV and LV exactly once.")
        object.__setattr__(self, "winding_order", order)
        try:
            object.__setattr__(self, "phase_sequence", TransformerDifferentialPhaseSequence(self.phase_sequence))
            object.__setattr__(self, "current_basis", TransformerDifferentialCurrentBasis(self.current_basis))
            object.__setattr__(self, "ct_polarity_treatment", TransformerDifferentialCTPolarityTreatment(self.ct_polarity_treatment))
            object.__setattr__(self, "zero_sequence_treatment", TransformerDifferentialZeroSequenceTreatment(self.zero_sequence_treatment))
        except (TypeError, ValueError) as exc:
            raise ValueError("Unsupported transformer differential compensation convention enum value.") from exc
        direction = self.zone_positive_direction.upper()
        if direction not in {"INTO_ZONE", "OUT_OF_ZONE"}:
            raise ValueError("zone_positive_direction must explicitly be INTO_ZONE or OUT_OF_ZONE.")
        object.__setattr__(self, "zone_positive_direction", direction)


@dataclass(frozen=True, slots=True)
class TransformerDifferentialSupervisionEvidence:
    """Evidence state for one relay-specific supervision function.

    Settings remain opaque references: this contract invents no thresholds,
    harmonic percentages, timers, algorithms or vendor defaults.
    """

    function: str
    status: TransformerDifferentialSupervisionStatus | str
    settings_profile_ref: str | None = None
    vendor_document_ref: str | None = None
    profile_revision: str | None = None
    approval_evidence_ref: str | None = None
    rationale: str | None = None

    def __post_init__(self) -> None:
        function = _required_text(self.function, "function").upper()
        if function not in {"INRUSH", "OVEREXCITATION", "CT_SATURATION"}:
            raise ValueError("Unsupported transformer differential supervision function.")
        object.__setattr__(self, "function", function)
        try:
            status = TransformerDifferentialSupervisionStatus(self.status)
        except (TypeError, ValueError) as exc:
            raise ValueError("Unsupported supervision evidence status.") from exc
        object.__setattr__(self, "status", status)
        for name in (
            "settings_profile_ref", "vendor_document_ref", "profile_revision",
            "approval_evidence_ref", "rationale",
        ):
            value = getattr(self, name)
            if value is not None:
                object.__setattr__(self, name, _required_text(value, name))
        if status is TransformerDifferentialSupervisionStatus.CONFIGURED:
            if not all((self.settings_profile_ref, self.vendor_document_ref, self.profile_revision)):
                raise ValueError("CONFIGURED supervision requires settings profile, vendor evidence and profile revision.")
            if self.approval_evidence_ref is not None:
                raise ValueError("CONFIGURED supervision must not carry not-applicable approval evidence.")
        elif status is TransformerDifferentialSupervisionStatus.NOT_APPLICABLE_APPROVED:
            if not self.approval_evidence_ref or not self.rationale:
                raise ValueError("NOT_APPLICABLE_APPROVED requires approval evidence and an explicit rationale.")
            if any((self.settings_profile_ref, self.vendor_document_ref, self.profile_revision)):
                raise ValueError("Approved not-applicable supervision must not masquerade as a configured profile.")
        elif any((self.settings_profile_ref, self.vendor_document_ref, self.profile_revision, self.approval_evidence_ref)):
            raise ValueError("MISSING/UNQUALIFIED supervision cannot carry execution-qualified profile evidence.")


@dataclass(frozen=True, slots=True)
class TransformerDifferentialAdapterEvidenceContract:
    """Complete evidence bundle; completeness is not permission to execute."""

    contract_id: str
    transformer_id: str
    transformer_incarnation_id: str
    scheme_id: str
    scheme_revision: int
    compensation: TransformerDifferentialCompensationConvention
    supervision: tuple[TransformerDifferentialSupervisionEvidence, ...]
    source_configuration_revision: str
    approval_record_ref: str

    def __post_init__(self) -> None:
        for name in (
            "contract_id", "transformer_id", "transformer_incarnation_id",
            "scheme_id", "source_configuration_revision", "approval_record_ref",
        ):
            object.__setattr__(self, name, _required_text(getattr(self, name), name))
        if isinstance(self.scheme_revision, bool) or not isinstance(self.scheme_revision, int) or self.scheme_revision < 0:
            raise ValueError("scheme_revision must be a non-negative integer.")
        if not isinstance(self.compensation, TransformerDifferentialCompensationConvention):
            raise TypeError("compensation must be TransformerDifferentialCompensationConvention.")
        if (self.compensation.transformer_id, self.compensation.transformer_incarnation_id) != (
            self.transformer_id, self.transformer_incarnation_id
        ):
            raise ValueError("Compensation convention transformer identity does not match the adapter contract.")
        if not isinstance(self.supervision, (tuple, list)):
            raise TypeError("supervision must be a tuple or list.")
        items = tuple(self.supervision)
        expected = {"INRUSH", "OVEREXCITATION", "CT_SATURATION"}
        if any(not isinstance(item, TransformerDifferentialSupervisionEvidence) for item in items):
            raise TypeError("Every supervision item must be TransformerDifferentialSupervisionEvidence.")
        if len(items) != 3 or {item.function for item in items} != expected:
            raise ValueError("Exactly one evidence record is required for inrush, overexcitation and CT saturation.")
        object.__setattr__(self, "supervision", tuple(sorted(items, key=lambda item: item.function)))

    @property
    def evidence_complete(self) -> bool:
        """Whether contract evidence is populated; never an execution-ready flag."""
        return all(
            item.status in {
                TransformerDifferentialSupervisionStatus.CONFIGURED,
                TransformerDifferentialSupervisionStatus.NOT_APPLICABLE_APPROVED,
            }
            for item in self.supervision
        )
