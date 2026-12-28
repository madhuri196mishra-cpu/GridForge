"""Application-side Control feedback and acknowledgement contract.

This module separates command lifecycle from observed physical state. It
accepts detached evidence only; it never reaches Core objects or dispatches
commands. Provenance fields identify a source but do not authenticate it.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
from types import MappingProxyType
from typing import Any, Mapping


class ControlFeedbackStatus(str, Enum):
    COMMAND_GENERATED = "command_generated"
    COMMAND_ACCEPTED = "command_accepted"
    COMMAND_EXECUTED = "command_executed"
    OBSERVED = "observed"
    INVALID = "invalid"
    STALE = "stale"
    UNAVAILABLE = "unavailable"
    MISMATCH = "mismatch"
    TIMEOUT = "timeout"
    ACKNOWLEDGED = "acknowledged"


_PHYSICAL_FEEDBACK_STATUSES = frozenset({
    ControlFeedbackStatus.OBSERVED,
    ControlFeedbackStatus.STALE,
    ControlFeedbackStatus.UNAVAILABLE,
    ControlFeedbackStatus.MISMATCH,
    ControlFeedbackStatus.TIMEOUT,
    ControlFeedbackStatus.ACKNOWLEDGED,
})


def _freeze_feedback_value(value: Any, active: set[int] | None = None) -> Any:
    """Detach and freeze supported containers, rejecting cyclic values."""
    if not isinstance(value, (Mapping, list, tuple, set, frozenset)):
        return value
    seen = set() if active is None else active
    identity = id(value)
    if identity in seen:
        raise ValueError("Control feedback values cannot be cyclic.")
    seen.add(identity)
    try:
        if isinstance(value, Mapping):
            return MappingProxyType({
                key: _freeze_feedback_value(item, seen) for key, item in value.items()
            })
        if isinstance(value, (list, tuple)):
            return tuple(_freeze_feedback_value(item, seen) for item in value)
        return frozenset(_freeze_feedback_value(item, seen) for item in value)
    finally:
        seen.remove(identity)


def _require_identity(name: str, value: Any) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise ValueError(f"{name} must be a canonical non-empty string.")
    return value


@dataclass(frozen=True, slots=True)
class ControlFeedback:
    """Immutable, project-scoped feedback evidence for one Control decision.

    The producer/source identifiers, project activation, source timestamp,
    clock domain and sequence support correlation and freshness checks. The
    Application ingress must still authenticate the producer and enforce
    active-project, generation, ordering and freshness constraints.
    """

    control_id: str
    target_id: str
    action: str
    status: ControlFeedbackStatus
    observed_state: Any = None
    expected_state: Any = None
    simulation_time: float | None = None
    diagnostic: str | None = None
    metadata: Mapping[str, Any] | None = None
    project_id: str | None = None
    activation_generation: int | None = None
    producer_id: str | None = None
    source_id: str | None = None
    observed_at: float | None = None
    timestamp_domain: str | None = None
    sample_sequence: int | None = None

    def __post_init__(self) -> None:
        _require_identity("control_id", self.control_id)
        _require_identity("target_id", self.target_id)
        _require_identity("action", self.action)
        if not isinstance(self.status, ControlFeedbackStatus):
            raise TypeError("status must be a ControlFeedbackStatus.")

        for name in ("simulation_time", "observed_at"):
            value = getattr(self, name)
            if value is not None and (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
            ):
                raise ValueError(f"{name} must be finite or None.")

        if self.activation_generation is not None and (
            isinstance(self.activation_generation, bool)
            or not isinstance(self.activation_generation, int)
            or self.activation_generation < 1
        ):
            raise ValueError("activation_generation must be a positive integer or None.")
        if self.sample_sequence is not None and (
            isinstance(self.sample_sequence, bool)
            or not isinstance(self.sample_sequence, int)
            or self.sample_sequence < 0
        ):
            raise ValueError("sample_sequence must be a non-negative integer or None.")

        provenance = (
            self.project_id, self.activation_generation, self.producer_id,
            self.source_id, self.observed_at, self.timestamp_domain,
            self.sample_sequence,
        )
        if self.status in _PHYSICAL_FEEDBACK_STATUSES and any(
            value is None for value in provenance
        ):
            raise ValueError(
                f"{self.status.value} feedback requires complete project, "
                "activation, producer, source, timestamp-domain and sequence provenance."
            )
        for name in ("project_id", "producer_id", "source_id", "timestamp_domain"):
            value = getattr(self, name)
            if value is not None:
                _require_identity(name, value)

        tolerance = 0.0
        if self.metadata is not None and "tolerance" in self.metadata:
            tolerance_value = self.metadata["tolerance"]
            if (
                isinstance(tolerance_value, bool)
                or not isinstance(tolerance_value, (int, float))
                or not math.isfinite(tolerance_value)
                or tolerance_value < 0
            ):
                raise ValueError("feedback metadata tolerance must be finite and non-negative.")
            tolerance = float(tolerance_value)

        def postcondition_matches() -> bool:
            if (
                isinstance(self.expected_state, (int, float))
                and not isinstance(self.expected_state, bool)
                and isinstance(self.observed_state, (int, float))
                and not isinstance(self.observed_state, bool)
                and math.isfinite(self.observed_state)
            ):
                return abs(float(self.observed_state) - float(self.expected_state)) <= tolerance
            return self.observed_state == self.expected_state

        if self.status == ControlFeedbackStatus.ACKNOWLEDGED:
            if self.observed_state is None or self.expected_state is None:
                raise ValueError("Acknowledged feedback requires observed and expected states.")
            if not postcondition_matches():
                raise ValueError("Acknowledged feedback must satisfy its configured postcondition.")
        if self.status == ControlFeedbackStatus.MISMATCH:
            if self.observed_state is None or self.expected_state is None:
                raise ValueError("Mismatched feedback requires observed and expected states.")
            if postcondition_matches():
                raise ValueError("Mismatched feedback must violate its configured postcondition.")

        if self.diagnostic is not None and (
            not isinstance(self.diagnostic, str) or not self.diagnostic.strip()
        ):
            raise ValueError("diagnostic must be a non-empty string or None.")
        if self.metadata is not None and not isinstance(self.metadata, Mapping):
            raise TypeError("metadata must be a mapping or None.")

        object.__setattr__(self, "observed_state", _freeze_feedback_value(self.observed_state))
        object.__setattr__(self, "expected_state", _freeze_feedback_value(self.expected_state))
        object.__setattr__(
            self, "metadata",
            _freeze_feedback_value(self.metadata if self.metadata is not None else {}),
        )


class ControlFeedbackEvaluator:
    """Evaluate one executed decision against its configured authenticated readback.

    This evaluator is deliberately pull-based and side-effect free. It does not
    acquire samples, dispatch commands, infer equipment state, or turn command
    acceptance into acknowledgement.
    """

    @staticmethod
    def evaluate(
        decision: Any,
        binding: Any,
        snapshot: Any,
        *,
        executed_decisions: tuple[Any, ...],
        project_id: str,
        activation_generation: int,
        not_before: float | None = None,
        timestamp_domain: str | None = None,
    ) -> ControlFeedback:
        from core.control.decision import ControlDecision
        from core.control.configuration import ControlFeedbackBinding
        from core.application.services.measurement_channel_service import MeasurementFeedbackSnapshot

        if not isinstance(decision, ControlDecision):
            raise TypeError("decision must be a ControlDecision.")
        if not isinstance(binding, ControlFeedbackBinding):
            raise TypeError("binding must be a ControlFeedbackBinding.")
        if not isinstance(snapshot, MeasurementFeedbackSnapshot):
            raise TypeError("snapshot must be a MeasurementFeedbackSnapshot.")
        if not isinstance(executed_decisions, tuple):
            executed_decisions = tuple(executed_decisions)

        action = str(getattr(decision.action_type, "value", decision.action_type))
        target_id = str(decision.target_equipment_id)
        metadata = {
            "measurement_channel_id": snapshot.channel_id,
            "target_equipment_type": str(decision.target_equipment_type),
            "signal": binding.signal,
            "tolerance": binding.tolerance if binding.tolerance is not None else 0.0,
        }
        common = {
            "control_id": decision.control_id,
            "target_id": target_id,
            "action": action,
            "simulation_time": decision.simulation_time,
            "project_id": snapshot.project_id,
            "activation_generation": snapshot.activation_generation,
            "producer_id": snapshot.producer_id,
            "source_id": snapshot.source_id,
            "observed_at": snapshot.timestamp,
            "timestamp_domain": snapshot.timestamp_domain,
            "sample_sequence": snapshot.sample_sequence,
            "expected_state": binding.expected_state,
            "metadata": metadata,
        }

        def outcome(status: ControlFeedbackStatus, diagnostic: str, observed: Any = None) -> ControlFeedback:
            return ControlFeedback(
                status=status,
                observed_state=observed,
                diagnostic=diagnostic,
                **common,
            )

        if not decision.valid or decision not in executed_decisions:
            return outcome(
                ControlFeedbackStatus.INVALID,
                "Feedback is only evaluable for this exact successfully executed Control decision.",
            )
        if binding.control_id != decision.control_id:
            return outcome(ControlFeedbackStatus.INVALID, "Feedback binding Control ID does not match the executed decision.")
        if binding.signal != "value":
            return outcome(ControlFeedbackStatus.INVALID, f"Unsupported MeasurementChannel feedback signal {binding.signal!r}.")
        if snapshot.channel_id != binding.measurement_channel_id:
            return outcome(ControlFeedbackStatus.INVALID, "Measurement snapshot channel does not match the persisted feedback binding.")
        if snapshot.project_id != project_id or snapshot.activation_generation != activation_generation:
            return outcome(ControlFeedbackStatus.INVALID, "Measurement feedback belongs to a different active project generation.")
        if (
            not_before is None
            or isinstance(not_before, bool)
            or not isinstance(not_before, (int, float))
            or not math.isfinite(not_before)
            or not isinstance(timestamp_domain, str)
            or not timestamp_domain.strip()
        ):
            return outcome(
                ControlFeedbackStatus.INVALID,
                "A trusted post-dispatch feedback time fence is required before acknowledgement.",
            )
        if snapshot.timestamp_domain != timestamp_domain:
            return outcome(
                ControlFeedbackStatus.INVALID,
                "Measurement feedback timestamp domain does not match the trusted post-dispatch clock.",
            )
        if snapshot.timestamp is None or snapshot.timestamp <= float(not_before):
            return outcome(
                ControlFeedbackStatus.STALE,
                "Readback sample does not postdate completion of the dispatched Control cycle.",
            )
        if snapshot.source_id != target_id:
            return outcome(ControlFeedbackStatus.INVALID, "Measurement feedback source does not match the executed decision target.")
        if not snapshot.available:
            return outcome(ControlFeedbackStatus.UNAVAILABLE, "The authenticated MeasurementChannel reports the source unavailable.")
        validity = str(snapshot.validity).strip().upper()
        if validity == "STALE":
            return outcome(ControlFeedbackStatus.STALE, "The authenticated MeasurementChannel sample is stale.")
        if validity != "VALID" or snapshot.value is None:
            return outcome(ControlFeedbackStatus.INVALID, f"Measurement feedback is not valid (validity={snapshot.validity!r}).")

        observed = snapshot.value
        expected = binding.expected_state
        if isinstance(expected, bool):
            matches = isinstance(observed, bool) and observed is expected
        elif isinstance(expected, (int, float)) and not isinstance(expected, bool):
            matches = (
                isinstance(observed, (int, float))
                and not isinstance(observed, bool)
                and math.isfinite(observed)
                and abs(float(observed) - float(expected)) <= (binding.tolerance or 0.0)
            )
        else:
            matches = isinstance(observed, str) and observed == expected
        if matches:
            return outcome(ControlFeedbackStatus.ACKNOWLEDGED, "Authenticated readback satisfies the configured postcondition.", observed)
        return outcome(ControlFeedbackStatus.MISMATCH, "Authenticated readback does not satisfy the configured postcondition.", observed)


__all__ = ["ControlFeedbackStatus", "ControlFeedback", "ControlFeedbackEvaluator"]

