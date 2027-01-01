"""Application-owned multi-device TCC coordination projection.

This module composes validated provider characteristics with existing
Protection Study coordination grades and separately typed breaker timing
commissioning evidence. It performs no relay arithmetic, breaker operation,
CT scaling, curve interpolation, persistence, or UI work.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Iterable
from uuid import UUID

from core.application.breaker_timing_commissioning import BreakerTimingEvidence
from core.application.protection_study import ProtectionStudyResult
from core.protection.coordination_grading import CoordinationGrade
from core.protection.tcc_provider_contract import TCCCharacteristicResult, TCCDeviceFamily


def _text(value: str, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string.")
    return value.strip()


@dataclass(frozen=True, slots=True)
class TCCDeviceCurve:
    """One provider curve bound to a Protection device/function and optional SLD equipment identity."""

    device_id: str
    device_family: TCCDeviceFamily
    characteristic: TCCCharacteristicResult
    function_id: str | None = None
    breaker_id: str | None = None
    equipment_id: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "device_id", _text(self.device_id, "device_id"))
        if not isinstance(self.device_family, TCCDeviceFamily):
            raise TypeError("device_family must be a TCCDeviceFamily.")
        if not isinstance(self.characteristic, TCCCharacteristicResult):
            raise TypeError("characteristic must be a validated TCCCharacteristicResult.")
        if self.function_id is not None:
            object.__setattr__(self, "function_id", _text(self.function_id, "function_id"))
        if self.breaker_id is not None:
            object.__setattr__(self, "breaker_id", _text(self.breaker_id, "breaker_id"))
        if self.equipment_id is not None:
            object.__setattr__(self, "equipment_id", _text(self.equipment_id, "equipment_id"))
        if self.device_family in {TCCDeviceFamily.OVERCURRENT_RELAY, TCCDeviceFamily.TRIP_UNIT} and not self.function_id:
            raise ValueError("Relay and trip-unit curves require an exact Protection function identity.")


@dataclass(frozen=True, slots=True)
class TCCStudyBinding:
    """Immutable binding to the exact completed Protection Study result revision."""

    study_id: UUID
    project_id: str
    model_revision: int
    topology_revision: int

    def __post_init__(self) -> None:
        if not isinstance(self.study_id, UUID):
            raise TypeError("study_id must be a UUID.")
        object.__setattr__(self, "project_id", _text(self.project_id, "project_id"))
        for name in ("model_revision", "topology_revision"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer.")


@dataclass(frozen=True, slots=True)
class TCCCoordinationSnapshot:
    """Detached render-ready curves, Study grades and associated breaker evidence."""

    binding: TCCStudyBinding
    curves: tuple[TCCDeviceCurve, ...]
    grades: tuple[CoordinationGrade, ...]
    current_min_a: float
    current_max_a: float
    time_min_s: float
    time_max_s: float
    breaker_timing_evidence: tuple[BreakerTimingEvidence, ...] = ()
    diagnostics: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.binding, TCCStudyBinding):
            raise TypeError("binding must be a TCCStudyBinding.")
        curves = tuple(self.curves)
        grades = tuple(self.grades)
        evidence = tuple(self.breaker_timing_evidence)
        if not curves or any(not isinstance(item, TCCDeviceCurve) for item in curves):
            raise ValueError("At least one validated device curve is required.")
        if any(not isinstance(item, CoordinationGrade) for item in grades):
            raise TypeError("grades must contain CoordinationGrade values.")
        if any(not isinstance(item, BreakerTimingEvidence) for item in evidence):
            raise TypeError("breaker_timing_evidence must contain typed evidence records.")
        curve_identities = [(item.device_id, item.function_id) for item in curves]
        if len(curve_identities) != len(set(curve_identities)):
            raise ValueError("TCC curves must have unique device/function identities.")
        function_ids = [item.function_id for item in curves if item.function_id is not None]
        if len(function_ids) != len(set(function_ids)):
            raise ValueError("A Protection function may have only one displayed characteristic.")
        evidence_ids = [item.evidence_id for item in evidence]
        if len(evidence_ids) != len(set(evidence_ids)):
            raise ValueError("Breaker timing evidence identities must be unique.")
        for name in ("current_min_a", "current_max_a", "time_min_s", "time_max_s"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise TypeError(f"{name} must be numeric.")
            number = float(value)
            if not isfinite(number) or number <= 0.0:
                raise ValueError(f"{name} must be finite and positive.")
            object.__setattr__(self, name, number)
        if self.current_max_a <= self.current_min_a or self.time_max_s <= self.time_min_s:
            raise ValueError("TCC log-axis bounds must be strictly increasing.")
        if any(item.project_id != self.binding.project_id for item in evidence):
            raise ValueError("Breaker timing evidence belongs to a different project.")
        object.__setattr__(self, "curves", curves)
        object.__setattr__(self, "grades", grades)
        object.__setattr__(self, "breaker_timing_evidence", evidence)
        object.__setattr__(self, "diagnostics", tuple(_text(item, "diagnostic") for item in self.diagnostics))


class TCCCoordinationEngine:
    """Compose provider curves, Protection Study grades and breaker evidence."""

    @staticmethod
    def build(
        study: ProtectionStudyResult,
        curves: Iterable[TCCDeviceCurve],
        breaker_timing_evidence: Iterable[BreakerTimingEvidence] = (),
    ) -> TCCCoordinationSnapshot:
        if not isinstance(study, ProtectionStudyResult):
            raise TypeError("study must be an authoritative ProtectionStudyResult.")
        if study.status not in {"evaluated", "fault_scenarios_calculated", "partial"}:
            raise ValueError(f"Protection Study status {study.status!r} cannot supply a TCC projection.")
        curve_items = tuple(curves)
        if not curve_items or any(not isinstance(item, TCCDeviceCurve) for item in curve_items):
            raise ValueError("At least one typed TCCDeviceCurve is required.")
        evidence_items = tuple(breaker_timing_evidence)
        if any(not isinstance(item, BreakerTimingEvidence) for item in evidence_items):
            raise TypeError("breaker_timing_evidence must contain BreakerTimingEvidence values.")
        if study.measurement_snapshot_evaluated:
            raise ValueError("TCC coordination requires explicit fault-scenario Protection Study evidence.")
        reports = tuple(
            scenario.coordination_report
            for scenario in study.fault_scenarios
            if scenario.coordination_report is not None
        )
        grades = tuple(grade for report in reports for grade in report.grades)
        if not grades:
            raise ValueError("Protection Study has no completed coordination grades to project.")
        curve_functions = {item.function_id for item in curve_items if item.function_id is not None}
        grade_functions = {
            function_id for grade in grades
            for function_id in (grade.downstream_function_id, grade.upstream_function_id)
        }
        missing = grade_functions - curve_functions
        if missing:
            raise ValueError(
                "TCC projection is missing validated curves for graded Protection functions: "
                + ", ".join(sorted(missing))
            )
        breaker_ids = {item.breaker_id for item in curve_items if item.breaker_id is not None}
        matching_evidence = tuple(
            item for item in evidence_items
            if item.project_id == study.project_id and item.breaker_id in breaker_ids
        )
        evidence_keys = {
            (item.breaker_id, item.protection_function_id)
            for item in matching_evidence
            if item.test_type == "trip_to_full_clearing" and item.status == "accepted"
        }
        diagnostics: list[str] = []
        for curve in curve_items:
            if curve.breaker_id is None:
                continue
            if (curve.breaker_id, curve.function_id) not in evidence_keys and (
                curve.breaker_id, None
            ) not in evidence_keys:
                diagnostics.append(
                    f"Breaker {curve.breaker_id!r} has no accepted trip-to-full-clearing timing evidence "
                    f"for function {curve.function_id!r}; configured clearing time is not commissioning proof."
                )
        if study.dependency_snapshot_status != "complete":
            diagnostics.append("Protection dependency snapshot is incomplete; displayed grades remain partial.")
        if any(grade.status == "NOT_EVALUABLE" for grade in grades):
            diagnostics.append("One or more fault scenarios are not evaluable; no coordination pass is implied.")
        if any(grade.tolerance_status == "NOT_ASSESSED" for grade in grades):
            diagnostics.append("Manufacturer/test timing-envelope tolerance assessment is not complete for every grade.")
        all_points = tuple(point for curve in curve_items for point in curve.characteristic.points)
        current_values = [point.current_a for point in all_points]
        time_values = [point.operating_time_s for point in all_points]
        return TCCCoordinationSnapshot(
            binding=TCCStudyBinding(
                study_id=study.study_id,
                project_id=study.project_id,
                model_revision=study.source_revision.model_revision,
                topology_revision=study.topology_revision,
            ),
            curves=curve_items,
            grades=grades,
            current_min_a=min(current_values),
            current_max_a=max(current_values),
            time_min_s=min(time_values),
            time_max_s=max(time_values),
            breaker_timing_evidence=matching_evidence,
            diagnostics=tuple(diagnostics),
        )


class TCCCoordinationApplicationService:
    """Build a live TCC projection using evidence from the active project register."""

    def __init__(self, breaker_timing_evidence_service) -> None:
        if not hasattr(breaker_timing_evidence_service, "records"):
            raise TypeError("A project-scoped breaker timing evidence service is required.")
        self._evidence_service = breaker_timing_evidence_service

    def build(self, study: ProtectionStudyResult, curves: Iterable[TCCDeviceCurve]) -> TCCCoordinationSnapshot:
        """Compose validated provider curves with active-project breaker evidence."""
        return TCCCoordinationEngine.build(
            study, curves, breaker_timing_evidence=self._evidence_service.records
        )


__all__ = [
    "TCCDeviceCurve",
    "TCCStudyBinding",
    "TCCCoordinationSnapshot",
    "TCCCoordinationEngine",
    "TCCCoordinationApplicationService",
]
