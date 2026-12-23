"""Application-owned immutable engineering report documents.

Reports are detached snapshots of authoritative Application results. They do
not calculate engineering values or retain mutable Core/UI objects.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import json
from types import MappingProxyType
from typing import Any, Mapping
import math

from .control_cycle import ControlCycleResult
from .protection_execution import ProtectionExecutionResult
from .revision import ProjectRevision


_REPORT_SCHEMA = "gridforge.engineering-report"
_REPORT_SCHEMA_VERSION = 1
_REPORT_STATUSES = {"available", "empty", "partial", "unavailable"}


def _freeze_value(value: Any) -> Any:
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Mapping):
        if any(not isinstance(key, str) or not key for key in value):
            raise ValueError("Report record mapping keys must be non-empty strings.")
        return MappingProxyType({key: _freeze_value(item) for key, item in value.items()})
    if isinstance(value, (tuple, list)):
        return tuple(_freeze_value(item) for item in value)
    raise TypeError(f"Unsupported report value type: {type(value).__module__}.{type(value).__qualname__}.")


def _report_float(value: float | None) -> Any:
    if value is None or math.isfinite(value):
        return value
    label = "nan" if math.isnan(value) else (
        "positive_infinity" if value > 0 else "negative_infinity"
    )
    return {"$type": "non_finite_float", "value": label}


def _plain_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _plain_value(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_plain_value(item) for item in value]
    return value


@dataclass(frozen=True, slots=True)
class ReportSection:
    """One discipline report section with explicit availability and records."""

    section_id: str
    title: str
    status: str
    diagnostics: tuple[str, ...] = ()
    records: tuple[Mapping[str, Any], ...] = ()

    def __post_init__(self) -> None:
        for name in ("section_id", "title"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string.")
        if self.status not in _REPORT_STATUSES:
            raise ValueError(f"status must be one of {sorted(_REPORT_STATUSES)}.")
        diagnostics = tuple(self.diagnostics)
        if any(not isinstance(item, str) or not item.strip() for item in diagnostics):
            raise ValueError("section diagnostics must contain non-empty strings.")
        records = tuple(_freeze_value(record) for record in self.records)
        if any(not isinstance(record, Mapping) for record in records):
            raise TypeError("section records must be mappings.")
        if self.status == "empty" and records:
            raise ValueError("empty report sections cannot contain records.")
        if self.status == "available" and not records:
            raise ValueError("available report sections must contain records.")
        object.__setattr__(self, "diagnostics", diagnostics)
        object.__setattr__(self, "records", records)


@dataclass(frozen=True, slots=True)
class EngineeringReportDocument:
    """Versioned, immutable report envelope shared by engineering disciplines."""

    discipline: str
    title: str
    project_id: str
    activation_generation: int
    source_identity: str
    source_revision: ProjectRevision | None
    sections: tuple[ReportSection, ...]
    schema: str = _REPORT_SCHEMA
    schema_version: int = _REPORT_SCHEMA_VERSION

    def __post_init__(self) -> None:
        for name in ("discipline", "title", "project_id", "source_identity"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string.")
        if isinstance(self.activation_generation, bool) or not isinstance(self.activation_generation, int) or self.activation_generation < 1:
            raise ValueError("activation_generation must be a positive integer.")
        if self.source_revision is not None and not isinstance(self.source_revision, ProjectRevision):
            raise TypeError("source_revision must be a ProjectRevision or None.")
        if self.schema != _REPORT_SCHEMA or self.schema_version != _REPORT_SCHEMA_VERSION:
            raise ValueError("Unsupported engineering report schema.")
        sections = tuple(self.sections)
        if not sections or any(not isinstance(item, ReportSection) for item in sections):
            raise ValueError("sections must contain at least one ReportSection.")
        ids = tuple(item.section_id for item in sections)
        if len(set(ids)) != len(ids):
            raise ValueError("report section IDs must be unique.")
        object.__setattr__(self, "sections", sections)

    def to_dict(self) -> dict[str, Any]:
        revision = None
        if self.source_revision is not None:
            revision = {
                "model_revision": self.source_revision.model_revision,
                "topology_revision": self.source_revision.topology_revision,
                "presentation_revision": self.source_revision.presentation_revision,
                "persisted_revision": self.source_revision.persisted_revision,
                "instrumentation_revision": self.source_revision.instrumentation_revision,
                "protection_equipment_revision": self.source_revision.protection_equipment_revision,
                "protection_configuration_revision": self.source_revision.protection_configuration_revision,
            }
        return {
            "schema": self.schema,
            "schema_version": self.schema_version,
            "discipline": self.discipline,
            "title": self.title,
            "project_id": self.project_id,
            "activation_generation": self.activation_generation,
            "source_identity": self.source_identity,
            "source_revision": revision,
            "sections": [
                {
                    "section_id": section.section_id,
                    "title": section.title,
                    "status": section.status,
                    "diagnostics": list(section.diagnostics),
                    "records": [_plain_value(record) for record in section.records],
                }
                for section in self.sections
            ],
        }

    def to_json(self) -> str:
        """Return canonical JSON without silently stringifying unsupported values."""
        try:
            return json.dumps(
                self.to_dict(),
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
                allow_nan=False,
            )
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Engineering report is not canonical JSON: {exc}") from exc


def build_control_cycle_report(result: ControlCycleResult) -> EngineeringReportDocument:
    """Build a detached Control report from one project-scoped Application cycle."""
    if not isinstance(result, ControlCycleResult):
        raise TypeError("result must be a ControlCycleResult.")
    if result.project_id is None or result.activation_generation is None:
        raise ValueError("Control report generation requires project and activation identity.")
    if result.cycle_id is None:
        raise ValueError("Control report generation requires an Application-assigned cycle identity.")
    if result.source_revision is None:
        raise ValueError("Control report generation requires the captured input ProjectRevision.")

    outcome_by_id: dict[str, str] = {}
    for outcome_name, decisions in (
        ("executed", result.execution.executed_decisions),
        ("failed", result.execution.failed_decisions),
        ("invalid", result.execution.invalid_decisions),
        ("blocked", result.execution.blocked_decisions),
    ):
        for decision in decisions:
            outcome_by_id[decision.control_id] = outcome_name

    decision_records = []
    for decision in (*result.evaluation.decisions, *result.evaluation.blocked_actions):
        decision_records.append({
            "control_id": decision.control_id,
            "outcome": outcome_by_id.get(decision.control_id, "unclassified"),
            "action_type": decision.action_type.value,
            "target_equipment_type": decision.target_equipment_type,
            "target_equipment_id": decision.target_equipment_id,
            "reason": decision.reason,
            "simulation_time": decision.simulation_time,
            "triggered_by": decision.triggered_by,
            "valid": decision.valid,
            "diagnostic": decision.diagnostic,
            "interlock_id": decision.interlock_id,
            "interlock_input_names": decision.interlock_input_names,
            "interlock_quality": decision.interlock_quality,
            "interlock_sources": decision.interlock_sources,
        })

    execution_record = {
        "cycle_id": str(result.cycle_id),
        "simulation_time": result.simulation_time,
        "executed_control_ids": tuple(item.control_id for item in result.execution.executed_decisions),
        "failed_control_ids": tuple(item.control_id for item in result.execution.failed_decisions),
        "invalid_control_ids": tuple(item.control_id for item in result.execution.invalid_decisions),
        "blocked_control_ids": tuple(item.control_id for item in result.execution.blocked_decisions),
        "feedback_acknowledged_control_ids": tuple(item.control_id for item in result.execution.acknowledged_decisions),
        "feedback_mismatched_control_ids": tuple(item.control_id for item in result.execution.mismatched_decisions),
        "application_result_count": len(result.execution.application_results),
        "feedback_not_before": result.feedback_not_before,
        "feedback_timestamp_domain": result.feedback_timestamp_domain,
        "control_runtime_generation": result.control_runtime_generation,
    }

    diagnostic_records = tuple({
        "stage": item.stage,
        "message": item.message,
        "control_id": item.control_id,
        "interlock_id": item.interlock_id,
        "input_names": item.input_names,
        "quality": item.quality,
        "source_identities": item.source_identities,
    } for item in result.diagnostic_records)
    represented_diagnostics = {item["message"] for item in diagnostic_records}
    diagnostic_records += tuple({
        "stage": "execution",
        "message": message,
        "control_id": None,
        "interlock_id": None,
        "input_names": (),
        "quality": None,
        "source_identities": (),
    } for message in result.execution.diagnostics if message not in represented_diagnostics)

    sections = (
        ReportSection(
            section_id="cycle_summary",
            title="Control cycle summary",
            status="available",
            records=({
                "simulation_time": result.simulation_time,
                "evaluated_decision_count": len(result.evaluation.decisions),
                "blocked_action_count": len(result.evaluation.blocked_actions),
                "executed_count": len(result.execution.executed_decisions),
                "failed_count": len(result.execution.failed_decisions),
                "invalid_count": len(result.execution.invalid_decisions),
                "evaluation_diagnostic_count": len(result.evaluation.diagnostics),
                "execution_diagnostic_count": len(result.execution.diagnostics),
            },),
        ),
        ReportSection(
            section_id="decisions",
            title="Control decisions and outcomes",
            status="available" if decision_records else "empty",
            records=tuple(decision_records),
        ),
        ReportSection(
            section_id="execution",
            title="Execution and feedback evidence",
            status="available",
            records=(execution_record,),
        ),
        ReportSection(
            section_id="diagnostics",
            title="Control diagnostics",
            status="available" if diagnostic_records else "empty",
            records=diagnostic_records,
        ),
    )
    source_identity = f"control-cycle:{result.cycle_id}"
    return EngineeringReportDocument(
        discipline="control",
        title="Control execution report",
        project_id=result.project_id,
        activation_generation=result.activation_generation,
        source_identity=source_identity,
        source_revision=result.source_revision,
        sections=sections,
    )


def build_protection_cycle_report(
    result: ProtectionExecutionResult,
    *,
    audit_records: tuple[Any, ...] = (),
    audit_integrity_status: str = "unavailable",
    audit_integrity_diagnostics: tuple[str, ...] = (),
) -> EngineeringReportDocument:
    """Build a detached Protection report from one Application-scoped cycle."""
    if not isinstance(result, ProtectionExecutionResult):
        raise TypeError("result must be a ProtectionExecutionResult.")
    if (
        result.project_id is None
        or result.activation_generation is None
        or result.cycle_id is None
        or result.evaluation_time is None
        or result.timestamp_domain is None
        or result.source_revision is None
    ):
        raise ValueError("Protection report generation requires complete Application cycle identity, time and revision provenance.")
    if not isinstance(audit_integrity_status, str) or not audit_integrity_status.strip():
        raise ValueError("audit_integrity_status must be a non-empty string.")

    decision_records = tuple({
        "relay_id": str(item.relay_id),
        "element_id": str(item.element_id),
        "function_code": item.function_code,
        "pickup": item.pickup,
        "operate": item.operate,
        "trip_request": item.trip_request,
        "blocked": item.blocked,
        "valid": item.valid,
        "operating_time_seconds": _report_float(item.operating_time),
        "timestamp": item.timestamp,
        "reason": item.reason,
    } for item in result.decisions)

    element_records = tuple({
        "element_id": item.element_id,
        "relay_id": item.relay_id,
        "function_code": item.function_code,
        "status": item.status.value,
        "diagnostics": item.diagnostics,
        "cycle_abort_reason": item.cycle_abort_reason,
        "project_id": item.project_id,
        "activation_generation": item.activation_generation,
        "configuration_revision": item.configuration_revision,
        "evaluation_time": item.evaluation_time,
        "timestamp_domain": item.timestamp_domain,
        "failure_category": item.failure_category,
    } for item in result.element_cycle_outcomes)

    dispatch_records = []
    for item in result.outcomes:
        decision = item.protection_decision
        control = item.control_decision
        command = item.command
        application_result = item.application_result
        verification = item.postcondition_verification
        dispatch_records.append({
            "relay_id": str(decision.relay_id),
            "element_id": str(decision.element_id),
            "function_code": decision.function_code,
            "protection_actionable": decision.actionable,
            "control_decision": None if control is None else {
                "control_id": control.control_id,
                "action_type": control.action_type.value,
                "target_equipment_type": control.target_equipment_type,
                "target_equipment_id": control.target_equipment_id,
                "reason": control.reason,
                "simulation_time": control.simulation_time,
                "valid": control.valid,
            },
            "command": None if command is None else {
                "command_id": str(command.command_id),
                "command_type": command.command_type,
            },
            "application_result": None if application_result is None else {
                "success": application_result.success,
                "message": application_result.message,
            },
            "status": item.status,
            "diagnostic": item.diagnostic,
            "core_state_observation": item.core_state_observation,
            "physical_acknowledgement": item.physical_acknowledgement,
            "postcondition_verification": None if verification is None else {
                "status": verification.status.value,
                "expected_state": verification.expected_state,
                "observed_state": verification.observed_state,
                "diagnostic": verification.diagnostic,
                "observed_at": verification.observed_at,
                "timestamp_domain": verification.timestamp_domain,
            },
        })

    supplied_audit_records = tuple(audit_records)
    matching_audit_records = tuple(
        item for item in supplied_audit_records
        if (
            getattr(item, "project_id", None) == result.project_id
            and getattr(item, "activation_generation", None) == result.activation_generation
            and getattr(item, "cycle_id", None) == result.cycle_id
        )
    )
    excluded_audit_count = len(supplied_audit_records) - len(matching_audit_records)
    effective_audit_diagnostics = tuple(audit_integrity_diagnostics)
    if excluded_audit_count:
        effective_audit_diagnostics += (
            f"Excluded {excluded_audit_count} audit record(s) with mismatched project, activation or cycle identity.",
        )

    audit_payloads = []
    for item in sorted(matching_audit_records, key=lambda record: getattr(record, "sequence", 0)):
        audit_payloads.append({
            "sequence": item.sequence,
            "project_id": item.project_id,
            "activation_generation": item.activation_generation,
            "cycle_id": item.cycle_id,
            "record_type": item.record_type,
            "record_key": item.record_key,
            "occurred_at": item.occurred_at,
            "timestamp_domain": item.timestamp_domain,
            "recorded_at": item.recorded_at,
            "relay_id": item.relay_id,
            "element_id": item.element_id,
            "function_code": item.function_code,
            "command_id": item.command_id,
            "target_type": item.target_type,
            "target_id": item.target_id,
            "status": item.status,
            "payload": item.payload,
            "previous_hash": item.previous_hash,
            "record_hash": item.record_hash,
        })

    audit_record = {
        "persistence_status": result.audit_persistence_status,
        "store_hash_chain_integrity_status": audit_integrity_status,
        "integrity_diagnostics": effective_audit_diagnostics,
        "persisted_record_count": len(audit_payloads),
        "configuration_revision": result.configuration_revision,
        "configuration_content_identity": result.configuration_content_identity,
    }
    cycle_diagnostics = tuple({
        "message": message,
        "stage": "protection_cycle",
    } for message in result.diagnostics)
    audit_section_status = (
        "available"
        if audit_payloads
        and audit_integrity_status == "verified"
        and result.audit_persistence_status == "persisted"
        else "partial"
        if audit_payloads or audit_integrity_status in {"verified", "failed"}
        else "unavailable"
    )

    sections = (
        ReportSection(
            section_id="cycle_summary",
            title="Protection cycle summary",
            status="available",
            records=({
                "cycle_id": result.cycle_id,
                "evaluation_time": result.evaluation_time,
                "timestamp_domain": result.timestamp_domain,
                "decision_count": len(result.decisions),
                "element_outcome_count": len(result.element_cycle_outcomes),
                "dispatch_outcome_count": len(result.outcomes),
                "command_count": len(result.commands),
                "control_decision_count": len(result.control_decisions),
                "application_result_count": len(result.application_results),
                "audit_persistence_status": result.audit_persistence_status,
                "configuration_revision": result.configuration_revision,
                "configuration_content_identity": result.configuration_content_identity,
            },),
        ),
        ReportSection(
            section_id="decisions",
            title="Protection decisions",
            status="available" if decision_records else "empty",
            records=decision_records,
        ),
        ReportSection(
            section_id="element_outcomes",
            title="Per-element evaluation and dispatch outcomes",
            status="available" if element_records else "empty",
            records=element_records,
        ),
        ReportSection(
            section_id="dispatch_outcomes",
            title="Application dispatch and postcondition evidence",
            status="available" if dispatch_records else "empty",
            records=tuple(dispatch_records),
        ),
        ReportSection(
            section_id="audit_evidence",
            title="Durable Protection audit evidence",
            status=audit_section_status,
            diagnostics=effective_audit_diagnostics,
            records=({"summary": audit_record}, *tuple(audit_payloads)),
        ),
        ReportSection(
            section_id="diagnostics",
            title="Protection cycle diagnostics",
            status="available" if cycle_diagnostics else "empty",
            records=cycle_diagnostics,
        ),
    )
    return EngineeringReportDocument(
        discipline="protection",
        title="Protection execution report",
        project_id=result.project_id,
        activation_generation=result.activation_generation,
        source_identity=f"protection-cycle:{result.project_id}:{result.activation_generation}:{result.cycle_id}",
        source_revision=result.source_revision,
        sections=sections,
    )


__all__ = [
    "ReportSection",
    "EngineeringReportDocument",
    "build_control_cycle_report",
    "build_protection_cycle_report",
]
