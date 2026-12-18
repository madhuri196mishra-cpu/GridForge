"""Immutable application-owned evidence for CT commissioning tests.

This record stores observed commissioning evidence; it does not infer test
results, manufacturer limits, or approval from CT nameplate/transient models.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from math import isfinite
from threading import RLock
from typing import Any, Mapping
from uuid import UUID, uuid4

from .command import Command
from .results import ApplicationResult


CT_COMMISSIONING_TEST_TYPES = frozenset({
    "ratio", "polarity", "secondary_winding_resistance", "burden", "excitation",
})
CT_COMMISSIONING_STATUSES = frozenset({"recorded", "accepted", "rejected"})


@dataclass(frozen=True, slots=True)
class CTCommissioningEvidence:
    """One traceable CT commissioning test observation and its disposition."""

    evidence_id: str
    project_id: str
    ct_id: str
    test_type: str
    observed_value: float
    unit: str
    acceptance_criteria: str
    instrument_id: str
    calibration_reference: str
    performed_at: str
    operator_id: str
    status: str = "recorded"
    reviewer_id: str | None = None
    reviewed_at: str | None = None
    project_revision: int = 0

    def __post_init__(self) -> None:
        for field in ("evidence_id", "project_id", "ct_id", "unit",
                      "acceptance_criteria", "instrument_id",
                      "calibration_reference", "operator_id"):
            value = getattr(self, field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field} must be a non-empty string.")
            object.__setattr__(self, field, value.strip())
        try:
            UUID(self.evidence_id)
        except (ValueError, AttributeError) as exc:
            raise ValueError("evidence_id must be a UUID.") from exc
        if self.test_type not in CT_COMMISSIONING_TEST_TYPES:
            raise ValueError("Unsupported CT commissioning test_type.")
        if isinstance(self.observed_value, bool):
            raise TypeError("observed_value must be a finite number.")
        try:
            observed = float(self.observed_value)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("observed_value must be a finite number.") from exc
        if not isfinite(observed):
            raise ValueError("observed_value must be finite.")
        object.__setattr__(self, "observed_value", observed)
        if self.status not in CT_COMMISSIONING_STATUSES:
            raise ValueError("Unsupported CT commissioning status.")
        if not isinstance(self.performed_at, str) or not self.performed_at.strip():
            raise ValueError("performed_at must be an ISO-8601 timestamp.")
        for field in ("performed_at", "reviewed_at"):
            value = getattr(self, field)
            if value is not None:
                if not isinstance(value, str) or not value.strip():
                    raise ValueError(f"{field} must be an ISO-8601 timestamp.")
                try:
                    datetime.fromisoformat(value.replace("Z", "+00:00"))
                except ValueError as exc:
                    raise ValueError(f"{field} must be an ISO-8601 timestamp.") from exc
        if self.status in {"accepted", "rejected"} and (
            not self.reviewer_id or not self.reviewed_at
        ):
            raise ValueError("A reviewed disposition requires reviewer_id and reviewed_at.")
        if self.reviewer_id is not None:
            if not isinstance(self.reviewer_id, str) or not self.reviewer_id.strip():
                raise ValueError("reviewer_id must be non-empty when supplied.")
            object.__setattr__(self, "reviewer_id", self.reviewer_id.strip())
        if isinstance(self.project_revision, bool) or not isinstance(self.project_revision, int) or self.project_revision < 0:
            raise ValueError("project_revision must be a non-negative integer.")

    def to_dict(self) -> dict[str, Any]:
        return {
            "evidence_id": self.evidence_id,
            "project_id": self.project_id,
            "ct_id": self.ct_id,
            "test_type": self.test_type,
            "observed_value": self.observed_value,
            "unit": self.unit,
            "acceptance_criteria": self.acceptance_criteria,
            "instrument_id": self.instrument_id,
            "calibration_reference": self.calibration_reference,
            "performed_at": self.performed_at,
            "operator_id": self.operator_id,
            "status": self.status,
            "reviewer_id": self.reviewer_id,
            "reviewed_at": self.reviewed_at,
            "project_revision": self.project_revision,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "CTCommissioningEvidence":
        if not isinstance(data, Mapping):
            raise TypeError("CT commissioning evidence must be an object.")
        allowed = {
            "evidence_id", "project_id", "ct_id", "test_type", "observed_value",
            "unit", "acceptance_criteria", "instrument_id", "calibration_reference",
            "performed_at", "operator_id", "status", "reviewer_id", "reviewed_at",
            "project_revision",
        }
        unknown = set(data) - allowed
        if unknown:
            raise ValueError(f"Unknown CT commissioning evidence fields: {sorted(unknown)}")
        required = allowed - {"status", "reviewer_id", "reviewed_at", "project_revision"}
        missing = required - set(data)
        if missing:
            raise ValueError(f"Missing CT commissioning evidence fields: {sorted(missing)}")
        return cls(**dict(data))




class CTCommissioningEvidenceManager:
    """Project-scoped immutable evidence register with transactional snapshots."""

    def __init__(self) -> None:
        self._lock = RLock()
        self._records: dict[str, CTCommissioningEvidence] = {}

    def export_records(self) -> tuple[CTCommissioningEvidence, ...]:
        with self._lock:
            return tuple(self._records[key] for key in sorted(self._records))

    def restore_records(self, *, expected_current: Iterable[CTCommissioningEvidence],
                        replacement: Iterable[CTCommissioningEvidence]) -> tuple[CTCommissioningEvidence, ...]:
        expected, candidate = tuple(expected_current), tuple(replacement)
        for label, records in (("expected_current", expected), ("replacement", candidate)):
            if any(not isinstance(item, CTCommissioningEvidence) for item in records):
                raise TypeError(f"{label} must contain CTCommissioningEvidence values.")
            ids = [item.evidence_id for item in records]
            if len(ids) != len(set(ids)):
                raise ValueError(f"{label} contains duplicate evidence identities.")
        expected_map = {item.evidence_id: item for item in expected}
        candidate_map = {item.evidence_id: item for item in candidate}
        with self._lock:
            current = tuple(self._records[key] for key in sorted(self._records))
            if current != tuple(expected_map[key] for key in sorted(expected_map)):
                raise RuntimeError("CT commissioning evidence changed; refusing stale update.")
            self._records = candidate_map
            return self.export_records()


class CTCommissioningEvidenceCommandHandler:
    """Record or revise evidence through the Application transaction journal."""

    COMMAND_TYPE = "measurement.record_ct_commissioning_evidence"

    def __init__(self, manager: CTCommissioningEvidenceManager,
                 scope_provider: Callable[[], tuple[str, int] | None]) -> None:
        self._manager, self._scope_provider = manager, scope_provider

    def __call__(self, command: Command, _context: object, transaction: object) -> ApplicationResult:
        if command.command_type != self.COMMAND_TYPE:
            raise ValueError("Unsupported CT commissioning evidence command.")
        payload = command.payload
        if self._scope_provider() != (payload.get("project_id"), payload.get("activation_generation")):
            raise RuntimeError("CT commissioning command belongs to a stale project activation.")
        expected = tuple(payload.get("expected_current", ()))
        replacement = tuple(payload.get("replacement", ()))
        record = payload.get("record")
        if not isinstance(record, CTCommissioningEvidence):
            raise TypeError("CT commissioning command requires typed evidence.")
        if record.project_id != payload.get("project_id"):
            raise ValueError("CT commissioning evidence belongs to a different project.")
        before = {item.evidence_id: item for item in expected}
        after = {item.evidence_id: item for item in replacement}
        if after.get(record.evidence_id) != record:
            raise ValueError("CT commissioning command must include its declared evidence record.")
        changed_ids = {
            identity for identity in set(before) | set(after)
            if before.get(identity) != after.get(identity)
        }
        if changed_ids - {record.evidence_id}:
            raise ValueError("CT commissioning command may change only its declared evidence identity.")
        self._manager.restore_records(expected_current=expected, replacement=replacement)
        transaction.record_undo(lambda: self._manager.restore_records(
            expected_current=replacement, replacement=expected))
        return ApplicationResult.success_result(value=record.evidence_id,
            message="CT commissioning evidence recorded.",
            metadata={"project_id": record.project_id, "ct_id": record.ct_id,
                      "evidence_id": record.evidence_id, "status": record.status})

    def handlers(self) -> dict[str, Callable]:
        return {self.COMMAND_TYPE: self}


class CTCommissioningEvidenceApplicationService:
    """Command-producing API; all writes enter Application.execute()."""

    def __init__(self, manager: CTCommissioningEvidenceManager, execute: Callable[[Command], ApplicationResult],
                 scope_provider: Callable[[], tuple[str, int] | None]) -> None:
        self._manager, self._execute, self._scope_provider = manager, execute, scope_provider

    @property
    def records(self) -> tuple[CTCommissioningEvidence, ...]:
        return self._manager.export_records()

    def record(self, evidence: CTCommissioningEvidence) -> ApplicationResult:
        if not isinstance(evidence, CTCommissioningEvidence):
            raise TypeError("evidence must be CTCommissioningEvidence.")
        scope = self._scope_provider()
        if not isinstance(scope, tuple) or len(scope) != 2 or evidence.project_id != scope[0]:
            raise RuntimeError("CT commissioning evidence requires the active matching project.")
        before = self._manager.export_records()
        existing = next((item for item in before if item.evidence_id == evidence.evidence_id), None)
        if existing is not None and evidence.project_revision < existing.project_revision:
            raise ValueError("CT commissioning evidence cannot move to an older project revision.")
        after = tuple(sorted(tuple(item for item in before if item.evidence_id != evidence.evidence_id) + (evidence,),
                             key=lambda item: item.evidence_id))
        command = Command(command_type=CTCommissioningEvidenceCommandHandler.COMMAND_TYPE,
            payload={"project_id": scope[0], "activation_generation": scope[1],
                     "record": evidence, "expected_current": before, "replacement": after},
            command_id=uuid4())
        return self._execute(command)


__all__ = [
    "CT_COMMISSIONING_TEST_TYPES",
    "CT_COMMISSIONING_STATUSES",
    "CTCommissioningEvidence",
    "CTCommissioningEvidenceManager",
    "CTCommissioningEvidenceCommandHandler",
    "CTCommissioningEvidenceApplicationService",
]
