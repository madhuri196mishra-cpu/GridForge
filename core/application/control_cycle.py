"""Application-owned lifecycle orchestration for one Control cycle.

Author: Subhendu Mishra
"""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Any, Mapping
from threading import Event
from uuid import UUID, uuid4

from core.control.context import ControlExecutionContext
from core.control.engine import ControlEngine, ControlEvaluationResult
from core.control.logic.engine import LogicEvaluationCancelled

from .control_execution import ControlExecutionResult, ControlExecutionService
from .control_signal_mapping import ControlSignalMapping
from .read_service import ReadService
from .revision import ProjectRevision


@dataclass(frozen=True, slots=True)
class ControlDiagnostic:
    """Structured diagnostic retaining its Control-cycle provenance."""

    stage: str
    message: str
    control_id: str | None = None
    interlock_id: str | None = None
    input_names: tuple[str, ...] = ()
    quality: str | None = None
    source_identities: tuple[tuple[str, str, str, str], ...] = ()

    def __post_init__(self) -> None:
        if self.stage not in {"evaluation", "blocked", "execution"}:
            raise ValueError("stage must be evaluation, blocked, or execution.")
        if not self.message:
            raise ValueError("message must not be empty.")
        if self.control_id is not None and not self.control_id:
            raise ValueError("control_id must not be empty when provided.")
        if self.interlock_id is not None and not self.interlock_id:
            raise ValueError("interlock_id must be non-empty when provided.")
        names = tuple(str(name).strip() for name in self.input_names)
        if any(not name for name in names) or len(set(names)) != len(names):
            raise ValueError("input_names must contain unique non-empty names.")
        object.__setattr__(self, "input_names", names)
        if self.quality is not None and not str(self.quality).strip():
            raise ValueError("quality must be non-empty when provided.")
        identities = tuple(tuple(str(part).strip() for part in item) for item in self.source_identities)
        if any(len(item) != 4 or any(not part for part in item) for item in identities):
            raise ValueError("source_identities must contain four-part non-empty source identities.")
        object.__setattr__(self, "source_identities", identities)


@dataclass(frozen=True, slots=True)
class ControlCycleResult:
    """Immutable combined report for one evaluate-and-execute cycle."""

    evaluation: ControlEvaluationResult
    execution: ControlExecutionResult
    project_id: str | None = None
    activation_generation: int | None = None
    feedback_not_before: float | None = None
    feedback_timestamp_domain: str | None = None
    control_runtime_generation: int | None = None
    source_revision: ProjectRevision | None = None
    cycle_id: UUID | None = None

    def __post_init__(self) -> None:
        if (self.project_id is None) != (self.activation_generation is None):
            raise ValueError("Control cycle project_id and activation_generation must be provided together.")
        if self.project_id is not None and (
            not isinstance(self.project_id, str) or not self.project_id.strip()
            or self.project_id != self.project_id.strip()
        ):
            raise ValueError("Control cycle project_id must be a canonical non-empty string.")
        if self.activation_generation is not None and (
            isinstance(self.activation_generation, bool)
            or not isinstance(self.activation_generation, int)
            or self.activation_generation < 1
        ):
            raise ValueError("Control cycle activation_generation must be a positive integer.")
        if (self.feedback_not_before is None) != (self.feedback_timestamp_domain is None):
            raise ValueError("Control feedback time fence and timestamp domain must be provided together.")
        if self.feedback_not_before is not None and (
            isinstance(self.feedback_not_before, bool)
            or not isinstance(self.feedback_not_before, (int, float))
            or not isfinite(self.feedback_not_before)
        ):
            raise ValueError("Control feedback time fence must be finite.")
        if self.feedback_timestamp_domain is not None and (
            not isinstance(self.feedback_timestamp_domain, str)
            or not self.feedback_timestamp_domain.strip()
            or self.feedback_timestamp_domain != self.feedback_timestamp_domain.strip()
        ):
            raise ValueError("Control feedback timestamp domain must be canonical.")
        if self.control_runtime_generation is not None and (
            isinstance(self.control_runtime_generation, bool)
            or not isinstance(self.control_runtime_generation, int)
            or self.control_runtime_generation < 1
        ):
            raise ValueError("control_runtime_generation must be a positive integer or None.")
        if self.cycle_id is not None and not isinstance(self.cycle_id, UUID):
            raise TypeError("cycle_id must be a UUID or None.")
        if self.source_revision is not None and not isinstance(self.source_revision, ProjectRevision):
            raise TypeError("source_revision must be a ProjectRevision or None.")
        if not isinstance(self.evaluation, ControlEvaluationResult):
            raise TypeError("evaluation must be a ControlEvaluationResult.")
        if not isinstance(self.execution, ControlExecutionResult):
            raise TypeError("execution must be a ControlExecutionResult.")

        evaluation_by_id = {}
        for decision in (*self.evaluation.decisions, *self.evaluation.blocked_actions):
            if decision.control_id in evaluation_by_id:
                raise ValueError(f"Evaluation contains duplicate decision identity {decision.control_id!r}.")
            if decision.simulation_time != self.evaluation.simulation_time:
                raise ValueError("Evaluated decision simulation_time must match evaluation simulation_time.")
            evaluation_by_id[decision.control_id] = decision

        outcome_sets = (
            self.execution.executed_decisions,
            self.execution.failed_decisions,
            self.execution.invalid_decisions,
            self.execution.blocked_decisions,
        )
        seen_outcomes: dict[str, str] = {}
        outcome_names = ("executed", "failed", "invalid", "blocked")

        for name, decisions in zip(outcome_names, outcome_sets, strict=True):
            for decision in decisions:
                originating = evaluation_by_id.get(decision.control_id)
                if originating is None or originating != decision:
                    raise ValueError(f"{name} decisions must originate from evaluation.")
                if decision.simulation_time != self.evaluation.simulation_time:
                    raise ValueError("execution decision simulation_time must match evaluation simulation_time.")
                previous = seen_outcomes.get(decision.control_id)
                if previous is not None:
                    raise ValueError(
                        f"Control decision cannot appear in multiple execution outcome categories: {previous}, {name}."
                    )
                seen_outcomes[decision.control_id] = name

        expected_ids = {decision.control_id for decision in self.evaluation.decisions}
        reported_ids = {
            decision.control_id
            for category in (
                self.execution.executed_decisions,
                self.execution.failed_decisions,
                self.execution.invalid_decisions,
            )
            for decision in category
        }
        if expected_ids != reported_ids:
            missing = sorted(expected_ids - reported_ids)
            unexpected = sorted(reported_ids - expected_ids)
            raise ValueError(
                f"Execution outcomes must account for every evaluated decision; missing={missing}, unexpected={unexpected}."
            )

        if self.execution.blocked_decisions != self.evaluation.blocked_actions:
            raise ValueError("blocked_decisions must match evaluation.blocked_actions in identity, content, and order.")

        executed_by_id = {item.control_id: item for item in self.execution.executed_decisions}
        for category_name, feedback in (
            ("acknowledged", self.execution.acknowledged_decisions),
            ("mismatched", self.execution.mismatched_decisions),
        ):
            feedback_ids: set[str] = set()
            for decision in feedback:
                if decision.control_id in feedback_ids:
                    raise ValueError(f"{category_name} feedback contains duplicate decision identity {decision.control_id!r}.")
                feedback_ids.add(decision.control_id)
                if executed_by_id.get(decision.control_id) != decision:
                    raise ValueError(f"{category_name} feedback must reference the exact successfully executed decision.")
                if decision.simulation_time != self.evaluation.simulation_time:
                    raise ValueError(f"{category_name} feedback simulation_time must match evaluation simulation_time.")

    @property
    def simulation_time(self) -> float:
        return self.evaluation.simulation_time

    @property
    def evaluation_diagnostics(self) -> tuple[str, ...]:
        return self.evaluation.diagnostics

    @property
    def blocked_diagnostics(self) -> tuple[tuple[str, str], ...]:
        return tuple(
            (decision.control_id, decision.diagnostic)
            for decision in self.execution.blocked_decisions
            if decision.diagnostic
        )

    @property
    def execution_diagnostics(self) -> tuple[str, ...]:
        return self.execution.diagnostics

    @property
    def execution_failure_diagnostics(self) -> tuple[tuple[str, str], ...]:
        if self.execution.failure_diagnostics:
            return self.execution.failure_diagnostics
        # Legacy results have no structured association. Do not guess which
        # failure a free-form diagnostic belongs to by positional pairing.
        return ()

    @property
    def diagnostic_records(self) -> tuple[ControlDiagnostic, ...]:
        records = [ControlDiagnostic(stage="evaluation", message=message) for message in self.evaluation.diagnostics]
        records.extend(
            ControlDiagnostic(
                stage="blocked",
                control_id=decision.control_id,
                interlock_id=decision.interlock_id,
                input_names=decision.interlock_input_names,
                quality=decision.interlock_quality,
                source_identities=decision.interlock_sources,
                message=decision.diagnostic or "Control action blocked.",
            )
            for decision in self.execution.blocked_decisions
            if decision.diagnostic
        )
        records.extend(
            ControlDiagnostic(stage="execution", control_id=control_id, message=message)
            for control_id, message in self.execution_failure_diagnostics
        )
        return tuple(records)

    @property
    def diagnostics(self) -> tuple[str, ...]:
        return self.evaluation.diagnostics + self.execution.diagnostics


class ControlCycleCancelled(RuntimeError):
    """Raised when cancellation is observed before the LogicEngine evaluation commit."""


class ControlCycleService:
    """Coordinate Application signal resolution, Control evaluation, and command execution."""

    def __init__(
        self,
        control_engine: ControlEngine,
        execution_service: ControlExecutionService,
        *,
        signal_mapping: ControlSignalMapping | None = None,
        read_service: ReadService | None = None,
        measurement_read_service: Any | None = None,
    ) -> None:
        if not isinstance(control_engine, ControlEngine):
            raise TypeError("control_engine must be a ControlEngine.")
        if not isinstance(execution_service, ControlExecutionService):
            raise TypeError("execution_service must be a ControlExecutionService.")
        if signal_mapping is not None and not isinstance(signal_mapping, ControlSignalMapping):
            raise TypeError("signal_mapping must be a ControlSignalMapping or None.")
        if signal_mapping is not None and not isinstance(read_service, ReadService):
            raise TypeError("read_service is required when signal_mapping is configured.")
        self._control_engine = control_engine
        self._execution_service = execution_service
        self._signal_mapping = signal_mapping
        self._read_service = read_service
        if measurement_read_service is not None and not callable(getattr(measurement_read_service, "channel", None)):
            raise TypeError("measurement_read_service must provide channel(channel_id).")
        self._measurement_read_service = measurement_read_service

    @property
    def control_engine(self) -> ControlEngine:
        return self._control_engine

    @property
    def execution_service(self) -> ControlExecutionService:
        return self._execution_service

    @property
    def signal_mapping(self) -> ControlSignalMapping | None:
        return self._signal_mapping

    def execute(
        self,
        *,
        simulation_time: float | None = None,
        external_inputs: Mapping[str, Mapping[str, Any]] | None = None,
        context: ControlExecutionContext | None = None,
        interlock_inputs: Mapping[str, Mapping[str, Mapping[str, Any]]] | None = None,
        timestamp_domain: str | None = None,
        cancellation_event: Event | None = None,
    ) -> ControlCycleResult:
        """Resolve engineering inputs when configured, then evaluate and execute Control intent."""
        if cancellation_event is not None and cancellation_event.is_set():
            raise ControlCycleCancelled("Control cycle cancelled before signal resolution; no equipment commands were issued.")
        if self._signal_mapping is not None:
            if context is not None or external_inputs is not None:
                raise ValueError("signal_mapping cannot be combined with context or external_inputs.")
            if simulation_time is None:
                raise ValueError("simulation_time is required when signal_mapping is configured.")
            resolved = self._signal_mapping.resolve(
                self._read_service,  # type: ignore[arg-type]
                measurement_read_service=self._measurement_read_service,
                current_time=simulation_time,
                timestamp_domain=timestamp_domain,
            )
            context = ControlExecutionContext(
                simulation_time=simulation_time,
                external_inputs=resolved.external_inputs,
                metadata={
                    "control_signal_bindings": resolved.bindings,
                    "control_interlock_inputs": resolved.interlock_inputs,
                    "timestamp_domain": timestamp_domain,
                },
            )
            # Keep ordinary logic inputs and freshness-bearing interlock inputs
            # separate. Route only mapped envelopes to the interlocks attached
            # to the corresponding action binding.
            if interlock_inputs is not None:
                raise ValueError("interlock_inputs cannot be combined with signal_mapping.")
            mapped = resolved.interlock_inputs
            interlock_inputs = {}
            for binding in self._control_engine.bindings:
                if binding.interlock_id is None:
                    continue
                values = mapped.get(binding.control_id, {})
                interlock_inputs.setdefault(binding.interlock_id, {}).update(values)

        if context is not None:
            # Context owns simulation time and ordinary inputs. Do not pass
            # mutually exclusive legacy arguments alongside it.
            try:
                evaluation = self._control_engine.evaluate(
                    context=context,
                    interlock_inputs=interlock_inputs,
                    cancellation_event=cancellation_event,
                )
            except LogicEvaluationCancelled as exc:
                raise ControlCycleCancelled(
                    "Control cycle cancelled during logic evaluation; no equipment commands were issued."
                ) from exc
        else:
            # Preserve the legacy path for callers without an explicit context.
            try:
                evaluation = self._control_engine.evaluate(
                    simulation_time=simulation_time,
                    external_inputs=external_inputs,
                    interlock_inputs=interlock_inputs,
                    cancellation_event=cancellation_event,
                )
            except LogicEvaluationCancelled as exc:
                raise ControlCycleCancelled(
                    "Control cycle cancelled during logic evaluation; no equipment commands were issued."
                ) from exc
        # LogicEngine checks cancellation immediately before committing its
        # evaluation snapshot. Once that boundary has passed, finish this cycle's
        # command dispatch atomically; a later Stop applies to the next cycle.
        execution = self._execution_service.execute(evaluation)
        return ControlCycleResult(evaluation=evaluation, execution=execution)


__all__ = ["ControlDiagnostic", "ControlCycleResult", "ControlCycleService", "ControlCycleCancelled"]
