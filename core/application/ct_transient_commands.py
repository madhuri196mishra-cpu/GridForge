"""Application command boundary for engineer-authored CT transient configurations."""
from __future__ import annotations

from typing import Callable
from uuid import uuid4

from core.measurement.ct_saturation import CTTransientModel, CTTransientModelManager

from .command import Command
from .results import ApplicationResult
from .read_models import CTTransientExcitationPointReadModel, CTTransientModelReadModel

CONFIGURE_CT_TRANSIENT_MODEL = "measurement.configure_ct_transient_model"
REMOVE_CT_TRANSIENT_MODEL = "measurement.remove_ct_transient_model"


class CTTransientModelCommandHandler:
    """Apply revisioned CT model snapshots through the shared transaction journal."""

    def __init__(
        self,
        manager: CTTransientModelManager,
        scope_provider: Callable[[], tuple[str, int] | None],
    ) -> None:
        if not isinstance(manager, CTTransientModelManager):
            raise TypeError("manager must be a CTTransientModelManager.")
        if not callable(scope_provider):
            raise TypeError("scope_provider must be callable.")
        self._manager = manager
        self._scope_provider = scope_provider

    def __call__(self, command: Command, _context: object, transaction: object) -> ApplicationResult:
        if command.command_type not in {CONFIGURE_CT_TRANSIENT_MODEL, REMOVE_CT_TRANSIENT_MODEL}:
            raise ValueError("Unsupported CT transient model command.")
        project_id = command.payload.get("project_id")
        generation = command.payload.get("activation_generation")
        expected_scope = (project_id, generation)
        if self._scope_provider() != expected_scope:
            raise RuntimeError("CT transient command belongs to a stale project activation.")
        expected = tuple(command.payload.get("expected_current", ()))
        replacement = tuple(command.payload.get("replacement", ()))
        current = self._manager.export_models()
        if current != expected:
            raise RuntimeError("CT transient model state changed before command execution.")
        ct_id = command.payload.get("ct_id")
        if not isinstance(ct_id, str) or not ct_id.strip():
            raise ValueError("CT transient command requires a non-empty ct_id.")
        before_by_id = {item.ct_id: item for item in expected}
        after_by_id = {item.ct_id: item for item in replacement}
        changed_ids = {
            identity for identity in set(before_by_id) | set(after_by_id)
            if before_by_id.get(identity) != after_by_id.get(identity)
        }
        if changed_ids != {ct_id}:
            raise ValueError("CT transient command may change only its declared CT identity.")
        if command.command_type == CONFIGURE_CT_TRANSIENT_MODEL:
            model = after_by_id.get(ct_id)
            previous = before_by_id.get(ct_id)
            expected_revision = 1 if previous is None else previous.revision + 1
            if not isinstance(model, CTTransientModel) or model.revision != expected_revision:
                raise ValueError(
                    f"CT model {ct_id!r} configuration revision must be {expected_revision}."
                )
        else:
            if ct_id not in before_by_id or ct_id in after_by_id:
                raise ValueError("CT transient remove command must remove its declared existing model.")
        self._manager.restore_models(expected_current=expected, replacement=replacement)
        transaction.record_undo(
            lambda: self._manager.restore_models(
                expected_current=replacement,
                replacement=expected,
            )
        )
        model_id = command.payload.get("ct_id", "")
        return ApplicationResult.success_result(
            value=model_id,
            message="CT transient model configuration updated.",
            metadata={"ct_id": model_id, "project_id": project_id, "activation_generation": generation},
        )

    def handlers(self) -> dict[str, Callable]:
        return {
            CONFIGURE_CT_TRANSIENT_MODEL: self,
            REMOVE_CT_TRANSIENT_MODEL: self,
        }


class CTTransientModelApplicationService:
    """Public command-producing service; mutations always enter Application history."""

    def __init__(
        self,
        manager: CTTransientModelManager,
        execute: Callable[[Command], ApplicationResult],
        scope_provider: Callable[[], tuple[str, int] | None],
    ) -> None:
        if not isinstance(manager, CTTransientModelManager):
            raise TypeError("manager must be a CTTransientModelManager.")
        if not callable(execute) or not callable(scope_provider):
            raise TypeError("execute and scope_provider must be callable.")
        self._manager = manager
        self._execute = execute
        self._scope_provider = scope_provider

    @property
    def models(self) -> tuple[CTTransientModelReadModel, ...]:
        """Return detached Application read models, never Core manager records."""
        return tuple(
            CTTransientModelReadModel(
                ct_id=model.ct_id,
                primary_to_secondary_ratio=model.primary_to_secondary_ratio,
                total_secondary_resistance_ohm=model.total_secondary_resistance_ohm,
                total_secondary_inductance_h=model.total_secondary_inductance_h,
                initial_flux_linkage_vs=model.initial_flux_linkage_vs,
                revision=model.revision,
                excitation_curve=tuple(
                    CTTransientExcitationPointReadModel(
                        flux_linkage_vs=point.flux_linkage_vs,
                        magnetizing_current_a=point.magnetizing_current_a,
                    )
                    for point in model.excitation_curve
                ),
            )
            for model in self._manager.export_models()
        )

    def configure(self, model: CTTransientModel) -> ApplicationResult:
        if not isinstance(model, CTTransientModel):
            raise TypeError("model must be a CTTransientModel.")
        scope = self._require_scope()
        before = self._manager.export_models()
        current = next((item for item in before if item.ct_id == model.ct_id), None)
        expected_revision = 1 if current is None else current.revision + 1
        if model.revision != expected_revision:
            raise ValueError(f"CT model {model.ct_id!r} revision must be {expected_revision}.")
        after = tuple(sorted(
            tuple(item for item in before if item.ct_id != model.ct_id) + (model,),
            key=lambda item: item.ct_id,
        ))
        return self._submit(CONFIGURE_CT_TRANSIENT_MODEL, model.ct_id, before, after, scope)

    def remove(self, ct_id: str) -> ApplicationResult:
        if not isinstance(ct_id, str) or not ct_id.strip():
            raise ValueError("ct_id must be a non-empty string.")
        scope = self._require_scope()
        before = self._manager.export_models()
        if not any(item.ct_id == ct_id.strip() for item in before):
            raise KeyError(f"No transient CT model is configured for {ct_id!r}.")
        after = tuple(item for item in before if item.ct_id != ct_id.strip())
        return self._submit(REMOVE_CT_TRANSIENT_MODEL, ct_id.strip(), before, after, scope)

    def _require_scope(self) -> tuple[str, int]:
        scope = self._scope_provider()
        if (
            not isinstance(scope, tuple)
            or len(scope) != 2
            or not isinstance(scope[0], str)
            or not scope[0]
            or isinstance(scope[1], bool)
            or not isinstance(scope[1], int)
            or scope[1] < 1
        ):
            raise RuntimeError("CT transient authoring requires an active project activation.")
        return scope

    def _submit(
        self,
        command_type: str,
        ct_id: str,
        before: tuple[CTTransientModel, ...],
        after: tuple[CTTransientModel, ...],
        scope: tuple[str, int],
    ) -> ApplicationResult:
        command = Command(
            command_type=command_type,
            payload={
                "ct_id": ct_id,
                "expected_current": before,
                "replacement": after,
                "project_id": scope[0],
                "activation_generation": scope[1],
            },
            command_id=uuid4(),
        )
        return self._execute(command)


__all__ = [
    "CONFIGURE_CT_TRANSIENT_MODEL",
    "REMOVE_CT_TRANSIENT_MODEL",
    "CTTransientModelCommandHandler",
    "CTTransientModelApplicationService",
]
