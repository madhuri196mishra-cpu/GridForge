# ============================================================
# GridForge V2 — Draft Validation Diagnostics
# ============================================================
"""Immutable, UI-neutral diagnostics for DraftNetwork validation."""

from __future__ import annotations

from dataclasses import dataclass

from ..errors import ValidationError
from typing import Any


@dataclass(frozen=True, slots=True)
class DraftValidationDiagnostic:
    """One actionable DraftNetwork validation finding with captured scope."""

    code: str
    message: str
    severity: str = "error"
    document_id: str | None = None
    project_id: str | None = None
    activation_generation: int | None = None
    draft_revision: int | None = None
    snapshot_id: str | None = None
    equipment_id: str | None = None
    connection_id: str | None = None
    endpoint_side: str | None = None
    endpoint_scope: str | None = None
    endpoint_kind: str | None = None
    terminal_role: str | None = None
    attachment_id: str | None = None
    target_kind: str | None = None
    corrective_action: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.code, str) or not self.code.strip():
            raise ValueError("Draft validation diagnostic code must be non-empty.")
        if not isinstance(self.message, str) or not self.message.strip():
            raise ValueError("Draft validation diagnostic message must be non-empty.")
        if self.severity not in {"error", "warning", "info"}:
            raise ValueError("Draft validation diagnostic severity must be error, warning or info.")
        if self.endpoint_side not in {None, "source", "target"}:
            raise ValueError("Draft validation endpoint_side must be source, target or None.")
        if self.endpoint_scope not in {None, "draft", "core"}:
            raise ValueError("Draft validation endpoint_scope must be draft, core or None.")
        if self.target_kind not in {None, "terminal", "connection", "equipment"}:
            raise ValueError("Draft validation target_kind is unsupported.")

    @property
    def target_identity(self) -> Any | None:
        """Return the exact SelectionManager identity, if the target is unambiguous."""
        target_kind = self.target_kind
        if target_kind == "terminal":
            if self.equipment_id and self.terminal_role:
                if self.endpoint_scope == "core":
                    return (self.equipment_id, self.terminal_role)
                return (self.equipment_id, "DRAFT_TERMINAL", self.terminal_role)
            if self.equipment_id and self.attachment_id:
                marker_kind = (
                    "BUS_ATTACHMENT"
                    if self.endpoint_scope == "core"
                    else "DRAFT_BUS_ATTACHMENT"
                )
                return (self.equipment_id, marker_kind, self.attachment_id)
            return None
        if target_kind == "connection":
            return self.connection_id
        if target_kind == "equipment":
            return self.equipment_id
        if self.terminal_role and self.equipment_id:
            return (
                (self.equipment_id, self.terminal_role)
                if self.endpoint_scope == "core"
                else (self.equipment_id, "DRAFT_TERMINAL", self.terminal_role)
            )
        if self.connection_id:
            return self.connection_id
        return self.equipment_id

    @property
    def target_domain(self) -> str | None:
        """Return the typed SelectionManager domain for target_identity."""
        if self.target_kind == "terminal" or (
            self.target_kind is None and self.terminal_role and self.equipment_id
        ):
            return "terminal" if self.target_identity is not None else None
        if self.target_kind == "connection" or (
            self.target_kind is None and self.connection_id
        ):
            return "connection" if self.target_identity is not None else None
        if self.target_kind == "equipment" or (
            self.target_kind is None and self.equipment_id
        ):
            return "node" if self.target_identity is not None else None
        return None


class DraftNetworkValidationError(ValidationError):
    """Expected commit-preflight failure carrying structured Application diagnostics."""

    def __init__(self, diagnostics: tuple[DraftValidationDiagnostic, ...] | list[DraftValidationDiagnostic]):
        normalized = tuple(diagnostics)
        if not normalized:
            raise ValueError("DraftNetworkValidationError requires at least one diagnostic.")
        if any(not isinstance(item, DraftValidationDiagnostic) for item in normalized):
            raise TypeError("DraftNetworkValidationError diagnostics must be DraftValidationDiagnostic values.")
        self.diagnostics = normalized
        summary = "; ".join(item.message for item in normalized)
        super().__init__(
            "DRAFT_NETWORK_VALIDATION_FAILED",
            f"Draft validation failed: {summary}",
            details={
                "diagnostics": tuple({
                    "code": item.code,
                    "message": item.message,
                    "severity": item.severity,
                    "corrective_action": item.corrective_action,
                } for item in normalized),
            },
        )


__all__ = ["DraftValidationDiagnostic", "DraftNetworkValidationError"]
