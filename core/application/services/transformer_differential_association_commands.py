"""Application command facade for transformer 87T association lifecycle."""
from __future__ import annotations

from collections.abc import Callable
from uuid import uuid4

from core.application.command import Command
from core.application.commands.protection_configuration_commands import (
    RECORD_TRANSFORMER_87T_ASSOCIATIONS,
    INVALIDATE_TRANSFORMER_87T_ASSOCIATIONS,
)


class TransformerDifferentialAssociationCommandService:
    """Create immutable commands; all association mutations enter Application.execute()."""

    def __init__(self, *, execute: Callable[[Command], object]) -> None:
        if not callable(execute):
            raise TypeError("execute must be callable.")
        self._execute = execute

    def record(self, scheme_id: str):
        if not isinstance(scheme_id, str) or not scheme_id.strip():
            raise ValueError("scheme_id must be a non-empty string.")
        return self._execute(Command(
            command_type=RECORD_TRANSFORMER_87T_ASSOCIATIONS,
            payload={"scheme_id": scheme_id.strip()},
            command_id=uuid4(),
        ))

    def invalidate(self, scheme_id: str, reason: str):
        if not isinstance(scheme_id, str) or not scheme_id.strip():
            raise ValueError("scheme_id must be a non-empty string.")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("reason must be a non-empty explicit invalidation reason.")
        return self._execute(Command(
            command_type=INVALIDATE_TRANSFORMER_87T_ASSOCIATIONS,
            payload={"scheme_id": scheme_id.strip(), "reason": reason.strip()},
            command_id=uuid4(),
        ))


__all__ = ["TransformerDifferentialAssociationCommandService"]
