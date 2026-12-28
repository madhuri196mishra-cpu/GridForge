# ============================================================
# File: core/application/protection_execution.py
# GridForge V2 — Protection Application Orchestration
# Author: Subhendu Mishra
# ============================================================

"""Application-owned orchestration for protection output intent."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
from typing import Callable, Iterable

from core.application.command import Command
from core.application.control_dispatch import (
    ControlCommandDispatcher,
    ControlCommandTranslator,
    InvalidApplicationResultError,
)
from core.application.results import ApplicationResult
from core.control.decision import ControlDecision
from core.protection.decision import ProtectionDecision

from .revision import ProjectRevision


class StaleProtectionExecutionError(RuntimeError):
    """Active project/configuration provenance changed before command dispatch."""


class ProtectionTargetUnavailableError(ValueError):
    """Explicit action target is absent from the active Core network."""


class StaleProtectionDecisionError(RuntimeError):
    """One decision's dependency token is stale or incomplete; peers may remain valid."""


class PostconditionStatus(str, Enum):
    MATCHED = "matched"
    MISMATCHED = "mismatched"
    UNAVAILABLE_UNSUPPORTED = "unavailable/unsupported"


class ProtectionElementCycleStatus(str, Enum):
    INPUT_INVALID = "input_invalid"
    READY_NOT_EVALUATED_CYCLE_ABORTED = "ready_not_evaluated_cycle_aborted"
    EVALUATED_NO_OPERATION = "evaluated_no_operation"
    STUDY_EVALUATED_NO_DISPATCH = "study_evaluated_no_dispatch"
    DECISION_PENDING_DISPATCH = "decision_pending_dispatch"
    DISPATCH_BLOCKED = "dispatch_blocked"
    DISPATCHED = "dispatched"
    APPLICATION_COMMAND_FAILED = "application_command_failed"
    DISPATCH_FAILED = "dispatch_failed"


@dataclass(frozen=True, slots=True)
class ProtectionElementCycleOutcome:
    """Immutable per-element outcome across validation, evaluation and dispatch."""

    element_id: str
    relay_id: str | None
    function_code: str
    status: ProtectionElementCycleStatus
    diagnostics: tuple[str, ...]
    cycle_abort_reason: str
    project_id: str
    activation_generation: int
    configuration_revision: int
    evaluation_time: float
    timestamp_domain: str
    failure_category: str = "none"

    def __post_init__(self) -> None:
        for name in ("element_id", "function_code", "cycle_abort_reason", "project_id", "timestamp_domain"):
            if not isinstance(getattr(self, name), str) or not getattr(self, name).strip():
                raise ValueError(f"{name} must be a non-empty string.")
        if self.relay_id is not None and (not isinstance(self.relay_id, str) or not self.relay_id.strip()):
            raise ValueError("relay_id must be a non-empty string or None.")
        if not isinstance(self.status, ProtectionElementCycleStatus):
            object.__setattr__(self, "status", ProtectionElementCycleStatus(self.status))
        values = tuple(self.diagnostics)
        if any(not isinstance(value, str) or not value for value in values):
            raise ValueError("diagnostics must contain non-empty strings.")
        object.__setattr__(self, "diagnostics", values)
        if isinstance(self.activation_generation, bool) or not isinstance(self.activation_generation, int) or self.activation_generation < 1:
            raise ValueError("activation_generation must be a positive integer.")
        if isinstance(self.configuration_revision, bool) or not isinstance(self.configuration_revision, int) or self.configuration_revision < 0:
            raise ValueError("configuration_revision must be a non-negative integer.")
        if isinstance(self.evaluation_time, bool) or not isinstance(self.evaluation_time, (int, float)) or not math.isfinite(self.evaluation_time):
            raise ValueError("evaluation_time must be finite.")
        if self.failure_category not in {"none", "measurement_input", "directional_coherence", "cycle_integrity", "dispatch", "application_command"}:
            raise ValueError("failure_category is not a supported Protection cycle failure category.")


@dataclass(frozen=True, slots=True)
class ProtectionPostconditionVerification:
    """Typed Core-state postcondition correlated to one dispatched command.

    This records an in-memory Core observation only; it is not physical-device
    acknowledgement and does not cause retries or compensating operations.
    """

    command_id: str
    target_equipment_type: str
    target_equipment_id: str
    action_type: str
    status: PostconditionStatus
    expected_state: str | None = None
    observed_state: str | None = None
    diagnostic: str = ""
    observed_at: float | None = None
    timestamp_domain: str = "protection_evaluation"

    def __post_init__(self) -> None:
        for name in ("command_id", "target_equipment_type", "target_equipment_id", "action_type"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string.")
        if not isinstance(self.status, PostconditionStatus):
            object.__setattr__(self, "status", PostconditionStatus(self.status))
        if not isinstance(self.diagnostic, str):
            raise TypeError("diagnostic must be a string.")
        if self.observed_at is not None and (
            isinstance(self.observed_at, bool)
            or not isinstance(self.observed_at, (int, float))
            or not math.isfinite(self.observed_at)
        ):
            raise ValueError("observed_at must be a finite timestamp or None.")
        if not isinstance(self.timestamp_domain, str) or not self.timestamp_domain.strip():
            raise ValueError("timestamp_domain must be a non-empty string.")


@dataclass(frozen=True, slots=True)
class ProtectionActionOutcome:
    """Correlated outcome for one protection decision; feedback is not inferred."""

    protection_decision: ProtectionDecision
    control_decision: ControlDecision | None
    command: Command | None
    application_result: ApplicationResult | None
    status: str
    diagnostic: str = ""
    core_state_observation: str = "unknown/unavailable"
    physical_acknowledgement: str = "unknown/unavailable"
    postcondition_verification: ProtectionPostconditionVerification | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.protection_decision, ProtectionDecision):
            raise TypeError("protection_decision must be a ProtectionDecision.")
        if self.control_decision is not None and not isinstance(self.control_decision, ControlDecision):
            raise TypeError("control_decision must be a ControlDecision or None.")
        if self.command is not None and not isinstance(self.command, Command):
            raise TypeError("command must be a Command or None.")
        if self.application_result is not None and not isinstance(self.application_result, ApplicationResult):
            raise TypeError("application_result must be an ApplicationResult or None.")
        if not isinstance(self.status, str) or not self.status:
            raise ValueError("status must be a non-empty string.")
        if not isinstance(self.diagnostic, str):
            raise TypeError("diagnostic must be a string.")
        if self.postcondition_verification is not None and not isinstance(self.postcondition_verification, ProtectionPostconditionVerification):
            raise TypeError("postcondition_verification must be ProtectionPostconditionVerification or None.")


@dataclass(frozen=True, slots=True)
class ProtectionExecutionResult:
    """Immutable result of one Application-side protection execution."""

    decisions: tuple[ProtectionDecision, ...] = ()
    control_decisions: tuple[ControlDecision, ...] = ()
    commands: tuple[Command, ...] = ()
    application_results: tuple[ApplicationResult, ...] = ()
    diagnostics: tuple[str, ...] = ()
    outcomes: tuple[ProtectionActionOutcome, ...] = ()
    element_cycle_outcomes: tuple[ProtectionElementCycleOutcome, ...] = ()
    cycle_id: str | None = None
    audit_persistence_status: str = "not_configured"
    project_id: str | None = None
    activation_generation: int | None = None
    source_revision: ProjectRevision | None = None
    evaluation_time: float | None = None
    timestamp_domain: str | None = None
    configuration_revision: int | None = None
    configuration_content_identity: str | None = None

    def __post_init__(self) -> None:
        sequence_fields = (
            ("decisions", ProtectionDecision),
            ("control_decisions", ControlDecision),
            ("commands", Command),
            ("application_results", ApplicationResult),
            ("outcomes", ProtectionActionOutcome),
            ("element_cycle_outcomes", ProtectionElementCycleOutcome),
        )
        for name, expected_type in sequence_fields:
            values = getattr(self, name)
            if isinstance(values, (str, bytes)) or not isinstance(values, Iterable):
                raise TypeError(f"{name} must be a sequence of {expected_type.__name__} values.")
            normalized = tuple(values)
            if any(not isinstance(value, expected_type) for value in normalized):
                raise TypeError(f"{name} must contain only {expected_type.__name__} values.")
            object.__setattr__(self, name, normalized)
        diagnostics = self.diagnostics
        if isinstance(diagnostics, (str, bytes)) or not isinstance(diagnostics, Iterable):
            raise TypeError("diagnostics must be a sequence of strings.")
        normalized_diagnostics = tuple(diagnostics)
        if any(not isinstance(value, str) for value in normalized_diagnostics):
            raise TypeError("diagnostics must contain only strings.")
        object.__setattr__(self, "diagnostics", normalized_diagnostics)
        if self.cycle_id is not None and (not isinstance(self.cycle_id, str) or not self.cycle_id.strip()):
            raise ValueError("cycle_id must be a non-empty string or None.")
        if not isinstance(self.audit_persistence_status, str) or not self.audit_persistence_status.strip():
            raise ValueError("audit_persistence_status must be a non-empty string.")
        if (self.project_id is None) != (self.activation_generation is None):
            raise ValueError("Protection result project_id and activation_generation must be provided together.")
        if self.project_id is not None and (
            not isinstance(self.project_id, str)
            or not self.project_id.strip()
            or self.project_id != self.project_id.strip()
        ):
            raise ValueError("project_id must be a canonical non-empty string.")
        if self.activation_generation is not None and (
            isinstance(self.activation_generation, bool)
            or not isinstance(self.activation_generation, int)
            or self.activation_generation < 1
        ):
            raise ValueError("activation_generation must be a positive integer.")
        if self.source_revision is not None and not isinstance(self.source_revision, ProjectRevision):
            raise TypeError("source_revision must be a ProjectRevision or None.")
        if (self.evaluation_time is None) != (self.timestamp_domain is None):
            raise ValueError("evaluation_time and timestamp_domain must be provided together.")
        if self.evaluation_time is not None and (
            isinstance(self.evaluation_time, bool)
            or not isinstance(self.evaluation_time, (int, float))
            or not math.isfinite(self.evaluation_time)
            or self.evaluation_time < 0
        ):
            raise ValueError("evaluation_time must be finite and non-negative.")
        if self.timestamp_domain is not None and (
            not isinstance(self.timestamp_domain, str)
            or not self.timestamp_domain.strip()
            or self.timestamp_domain != self.timestamp_domain.strip()
        ):
            raise ValueError("timestamp_domain must be a canonical non-empty string.")
        if self.configuration_revision is not None and (
            isinstance(self.configuration_revision, bool)
            or not isinstance(self.configuration_revision, int)
            or self.configuration_revision < 0
        ):
            raise ValueError("configuration_revision must be a non-negative integer.")
        if self.configuration_content_identity is not None and (
            not isinstance(self.configuration_content_identity, str)
            or not self.configuration_content_identity.strip()
        ):
            raise ValueError("configuration_content_identity must be a non-empty string or None.")


class ProtectionExecutionService:
    """Dispatch actionable protection decisions through Control and Application.

    Protection remains an intent producer. The resolver is the explicit
    Application-owned binding from protection identity to a target and action.
    """

    def __init__(
        self,
        dispatcher: ControlCommandDispatcher,
        *,
        action_resolver: Callable[[ProtectionDecision], ControlDecision | None],
        pre_dispatch_guard: Callable[[], None] | None = None,
        decision_guard: Callable[[ProtectionDecision, ControlDecision | None], None] | None = None,
        state_observer: Callable[[ControlDecision, Command, ApplicationResult], ProtectionPostconditionVerification | str] | None = None,
        dispatch_observer: Callable[[ProtectionDecision, ControlDecision, Command], None] | None = None,
    ) -> None:
        if not isinstance(dispatcher, ControlCommandDispatcher):
            raise TypeError("dispatcher must be a ControlCommandDispatcher.")
        if not callable(action_resolver):
            raise TypeError("action_resolver must be callable.")
        self._dispatcher = dispatcher
        if pre_dispatch_guard is not None and not callable(pre_dispatch_guard):
            raise TypeError("pre_dispatch_guard must be callable or None.")
        self._action_resolver = action_resolver
        self._pre_dispatch_guard = pre_dispatch_guard
        if decision_guard is not None and not callable(decision_guard):
            raise TypeError("decision_guard must be callable or None.")
        self._decision_guard = decision_guard
        if state_observer is not None and not callable(state_observer):
            raise TypeError("state_observer must be callable or None.")
        self._state_observer = state_observer
        if dispatch_observer is not None and not callable(dispatch_observer):
            raise TypeError("dispatch_observer must be callable or None.")
        self._dispatch_observer = dispatch_observer

    @property
    def dispatcher(self) -> ControlCommandDispatcher:
        return self._dispatcher

    def execute(self, decisions: Iterable[ProtectionDecision]) -> ProtectionExecutionResult:
        """Resolve and dispatch decisions with batch-wide and per-element freshness fences."""
        decision_tuple = tuple(decisions)
        for decision in decision_tuple:
            if not isinstance(decision, ProtectionDecision):
                raise TypeError("decisions must contain ProtectionDecision values.")

        control_decisions: list[ControlDecision] = []
        commands: list[Command] = []
        results: list[ApplicationResult] = []
        diagnostics: list[str] = []
        outcomes: list[ProtectionActionOutcome] = []
        dispatched_targets: set[tuple[str, str]] = set()

        def append_batch_rejection(
            start_index: int,
            message: str,
            *,
            current_control_decision: ControlDecision | None = None,
            current_command: Command | None = None,
        ) -> None:
            diagnostics.append(message)
            for pending_index in range(start_index, len(decision_tuple)):
                pending = decision_tuple[pending_index]
                outcomes.append(ProtectionActionOutcome(
                    pending,
                    current_control_decision if pending_index == start_index else None,
                    current_command if pending_index == start_index else None,
                    None,
                    "batch_stale_rejected",
                    message,
                ))

        for index, protection_decision in enumerate(decision_tuple):
            # Batch-wide fences abort the remainder of this execution batch.
            if self._pre_dispatch_guard is not None:
                try:
                    self._pre_dispatch_guard()
                except StaleProtectionExecutionError as exc:
                    append_batch_rejection(
                        index,
                        f"Protection batch aborted before resolution: {exc}",
                    )
                    break

            if self._decision_guard is not None:
                try:
                    self._decision_guard(protection_decision, None)
                except StaleProtectionDecisionError as exc:
                    message = (
                        f"Protection decision rejected for '{protection_decision.element_id}' "
                        f"because its dependency token is stale or unavailable: {exc}"
                    )
                    diagnostics.append(message)
                    outcomes.append(ProtectionActionOutcome(
                        protection_decision, None, None, None,
                        "stale_dependency_rejected", message
                    ))
                    continue
                except StaleProtectionExecutionError as exc:
                    append_batch_rejection(
                        index,
                        f"Protection batch aborted because dependency provenance is unclassifiable: {exc}",
                    )
                    break
                except Exception as exc:
                    append_batch_rejection(
                        index,
                        f"Protection batch aborted because the decision guard failed unexpectedly: {type(exc).__name__}: {exc}",
                    )
                    break

            if not protection_decision.actionable:
                outcomes.append(ProtectionActionOutcome(
                    protection_decision, None, None, None, "not_actionable"
                ))
                continue

            try:
                control_decision = self._action_resolver(protection_decision)
            except ProtectionTargetUnavailableError as exc:
                message = f"Protection target unavailable for '{protection_decision.element_id}': {exc}"
                diagnostics.append(message)
                outcomes.append(ProtectionActionOutcome(
                    protection_decision, None, None, None, "target_unavailable", message
                ))
                continue
            except StaleProtectionExecutionError as exc:
                append_batch_rejection(
                    index,
                    f"Protection batch aborted during action resolution: {exc}",
                )
                break
            except Exception as exc:
                message = (
                    f"Protection action resolution failed for "
                    f"'{protection_decision.element_id}': {exc}"
                )
                diagnostics.append(message)
                outcomes.append(ProtectionActionOutcome(
                    protection_decision, None, None, None, "resolution_failed", message
                ))
                continue

            if control_decision is None:
                message = (
                    f"Protection decision '{protection_decision.element_id}' "
                    "has no configured action target."
                )
                diagnostics.append(message)
                outcomes.append(ProtectionActionOutcome(
                    protection_decision, None, None, None, "target_unavailable", message
                ))
                continue
            if not isinstance(control_decision, ControlDecision):
                raise TypeError("action_resolver must return ControlDecision or None.")

            if self._decision_guard is not None:
                try:
                    self._decision_guard(protection_decision, control_decision)
                except StaleProtectionDecisionError as exc:
                    message = (
                        f"Protection decision rejected after action resolution for "
                        f"'{protection_decision.element_id}': {exc}"
                    )
                    diagnostics.append(message)
                    outcomes.append(ProtectionActionOutcome(
                        protection_decision, control_decision, None, None,
                        "stale_dependency_rejected", message
                    ))
                    continue
                except StaleProtectionExecutionError as exc:
                    append_batch_rejection(
                        index,
                        f"Protection batch aborted after action resolution: {exc}",
                        current_control_decision=control_decision,
                    )
                    break
                except Exception as exc:
                    append_batch_rejection(
                        index,
                        f"Protection batch aborted because the post-resolution decision guard failed unexpectedly: {type(exc).__name__}: {exc}",
                        current_control_decision=control_decision,
                    )
                    break

            target_key = (
                str(control_decision.target_equipment_type).strip().lower(),
                str(control_decision.target_equipment_id).strip(),
            )
            if target_key in dispatched_targets:
                message = (
                    f"Protection action rejected because target "
                    f"'{target_key[0]}:{target_key[1]}' already received an action in this batch."
                )
                diagnostics.append(message)
                outcomes.append(ProtectionActionOutcome(
                    protection_decision, control_decision, None, None,
                    "target_conflict_rejected", message
                ))
                continue

            if self._pre_dispatch_guard is not None:
                try:
                    self._pre_dispatch_guard()
                except StaleProtectionExecutionError as exc:
                    append_batch_rejection(
                        index,
                        f"Protection batch aborted before command translation: {exc}",
                        current_control_decision=control_decision,
                    )
                    break

            try:
                command = ControlCommandTranslator.to_command(control_decision)
            except (TypeError, ValueError) as exc:
                message = (
                    f"Protection command translation failed for "
                    f"'{control_decision.target_equipment_type}:"
                    f"{control_decision.target_equipment_id}': {exc}"
                )
                diagnostics.append(message)
                outcomes.append(ProtectionActionOutcome(
                    protection_decision, control_decision, None, None,
                    "translation_failed", message
                ))
                continue

            if self._decision_guard is not None:
                try:
                    self._decision_guard(protection_decision, control_decision)
                except StaleProtectionDecisionError as exc:
                    message = (
                        f"Protection decision rejected immediately before dispatch for "
                        f"'{protection_decision.element_id}': {exc}"
                    )
                    diagnostics.append(message)
                    outcomes.append(ProtectionActionOutcome(
                        protection_decision, control_decision, command, None,
                        "stale_dependency_rejected", message
                    ))
                    continue
                except StaleProtectionExecutionError as exc:
                    append_batch_rejection(
                        index,
                        f"Protection batch aborted immediately before dispatch: {exc}",
                        current_control_decision=control_decision,
                        current_command=command,
                    )
                    break
                except Exception as exc:
                    append_batch_rejection(
                        index,
                        f"Protection batch aborted because the pre-dispatch decision guard failed unexpectedly: {type(exc).__name__}: {exc}",
                        current_control_decision=control_decision,
                        current_command=command,
                    )
                    break

            if self._pre_dispatch_guard is not None:
                try:
                    self._pre_dispatch_guard()
                except StaleProtectionExecutionError as exc:
                    append_batch_rejection(
                        index,
                        f"Protection batch aborted before dispatch: {exc}",
                        current_control_decision=control_decision,
                        current_command=command,
                    )
                    break

            # Once dispatch is attempted, treat this target as consumed even if
            # the outcome is indeterminate; a second action could conflict with
            # a command that crossed the commit boundary.
            dispatched_targets.add(target_key)
            if self._dispatch_observer is not None:
                try:
                    self._dispatch_observer(protection_decision, control_decision, command)
                except Exception as exc:
                    diagnostics.append(
                        f"Protection dispatch audit observer failed for command "
                        f"'{command.command_id}': {type(exc).__name__}: {exc}"
                    )
            try:
                result = self._dispatcher.execute_command(command)
            except StaleProtectionExecutionError as exc:
                append_batch_rejection(
                    index,
                    f"Protection batch aborted during dispatch: {exc}",
                    current_control_decision=control_decision,
                    current_command=command,
                )
                break
            except InvalidApplicationResultError as exc:
                message = f"Invalid Application result for command '{command.command_id}': {exc}"
                diagnostics.append(message)
                outcomes.append(ProtectionActionOutcome(
                    protection_decision, control_decision, command, None,
                    "invalid_application_result", message
                ))
                continue
            except Exception as exc:
                message = (
                    f"Protection command dispatch failed for command "
                    f"'{command.command_id}' targeting "
                    f"'{control_decision.target_equipment_type}:"
                    f"{control_decision.target_equipment_id}': {exc}"
                )
                diagnostics.append(message)
                outcomes.append(ProtectionActionOutcome(
                    protection_decision, control_decision, command, None,
                    "dispatch_failed_or_indeterminate", message
                ))
                continue

            if not isinstance(result, ApplicationResult):
                message = (
                    f"Dispatcher returned invalid result type "
                    f"{type(result).__name__} for command '{command.command_id}'."
                )
                diagnostics.append(message)
                outcomes.append(ProtectionActionOutcome(
                    protection_decision, control_decision, command, None,
                    "invalid_application_result", message
                ))
                continue

            control_decisions.append(control_decision)
            commands.append(command)
            results.append(result)
            if result.success:
                status = "application_command_succeeded"
                message = ""
            else:
                status = "application_command_failed"
                message = (
                    f"Protection command '{command.command_id}' returned an "
                    f"unsuccessful ApplicationResult: "
                    f"{result.message or 'no failure message supplied'}"
                )
                diagnostics.append(message)

            core_state_observation = "unknown/unavailable"
            postcondition_verification = None
            if result.success and self._state_observer is not None:
                try:
                    observation = self._state_observer(control_decision, command, result)
                    if isinstance(observation, ProtectionPostconditionVerification):
                        postcondition_verification = observation
                        core_state_observation = (
                            f"{observation.status.value}: {observation.target_equipment_type}:"
                            f"{observation.target_equipment_id}; expected={observation.expected_state!r}; "
                            f"observed={observation.observed_state!r}; {observation.diagnostic}"
                        ).rstrip("; ")
                    elif isinstance(observation, str) and observation.strip():
                        core_state_observation = observation
                    else:
                        core_state_observation = "unknown/unavailable: observer returned no authoritative observation"
                except Exception as exc:
                    core_state_observation = f"unknown/unavailable: readback failed ({type(exc).__name__}: {exc})"

            if result.success:
                if postcondition_verification is None:
                    status = "command_accepted"
                    message = (
                        "Application command succeeded; typed Core postcondition "
                        "verification is unavailable."
                    )
                elif postcondition_verification.status is PostconditionStatus.MATCHED:
                    status = "core_postcondition_matched"
                    message = postcondition_verification.diagnostic
                elif postcondition_verification.status is PostconditionStatus.MISMATCHED:
                    status = "core_postcondition_mismatched"
                    message = postcondition_verification.diagnostic or (
                        "Application command succeeded but the authoritative Core "
                        "postcondition does not match the requested action."
                    )
                    diagnostics.append(message)
                else:
                    status = "postcondition_unavailable_unsupported"
                    message = postcondition_verification.diagnostic or (
                        "Application command succeeded but the requested Core "
                        "postcondition is unavailable or unsupported."
                    )
                    diagnostics.append(message)

            if self._decision_guard is not None:
                try:
                    self._decision_guard(protection_decision, control_decision)
                except (StaleProtectionDecisionError, StaleProtectionExecutionError) as exc:
                    diagnostics.append(
                        f"Post-dispatch dependency changed for element "
                        f"'{protection_decision.element_id}': {exc}"
                    )
                except Exception as exc:
                    diagnostics.append(
                        f"Post-dispatch dependency guard failed for element "
                        f"'{protection_decision.element_id}': {type(exc).__name__}: {exc}"
                    )

            outcomes.append(ProtectionActionOutcome(
                protection_decision, control_decision, command, result, status, message,
                core_state_observation=core_state_observation,
                postcondition_verification=postcondition_verification,
            ))

        return ProtectionExecutionResult(
            decisions=decision_tuple,
            control_decisions=tuple(control_decisions),
            commands=tuple(commands),
            application_results=tuple(results),
            diagnostics=tuple(diagnostics),
            outcomes=tuple(outcomes),
        )


__all__ = [
    "StaleProtectionExecutionError",
    "StaleProtectionDecisionError",
    "ProtectionTargetUnavailableError",
    "PostconditionStatus",
    "ProtectionElementCycleOutcome",
    "ProtectionElementCycleStatus",
    "ProtectionPostconditionVerification",
    "ProtectionActionOutcome",
    "ProtectionExecutionResult",
    "ProtectionExecutionService",
]
