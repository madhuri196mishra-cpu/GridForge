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

from .control_cycle import ControlCycleResult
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
    runtime_generation = result.control_runtime_generation or 0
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


__all__ = [
    "ReportSection",
    "EngineeringReportDocument",
    "build_control_cycle_report",
]
