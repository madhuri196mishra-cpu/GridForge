# ============================================================
# GridForge V2 — Validation Projection
# ============================================================
# Author: Subhendu Mishra
# ============================================================
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from core.application.events import ProjectClosed, ProjectLoaded, ValidationChanged


# These diagnostics publish unique SLD node identities in ValidationIssue.element_id.
# Duplicate node IDs are ambiguous and Core equipment identities are not SLD node IDs.
# Both remain visible as diagnostics but do not receive navigation targets.
_SLD_NODE_IDENTITY_CODES = frozenset({
    "SLD_NODE_PROPERTIES_INVALID",
    "SLD_NODE_ORPHANED",
    "SLD_NODE_LIFECYCLE_INVALID",
    "SLD_NODE_EQUIPMENT_REFERENCE_MISSING",
})

# These diagnostics publish SLD connection identities. The shared
# SLD_WIRE_WITHOUT_CORE code is excluded because audit records can carry a
# Core connection identity instead of an SLD connection identity.
_SLD_CONNECTION_IDENTITY_CODES = frozenset({
    "SLD_CONNECTION_PROPERTIES_INVALID",
    "SLD_CONNECTION_ORPHANED",
    "SLD_CONNECTION_LIFECYCLE_INVALID",
    "SLD_ORPHAN_CONNECTION_HAS_ACTIVE_CORE_BINDING",
    "SLD_ORPHAN_CONNECTION_HAS_SEMANTIC_ENDPOINT",
    "SLD_CONNECTION_CORE_KIND_MISMATCH",
    "SLD_CORE_CONNECTION_REFERENCE_UNRESOLVED",
    "SLD_CORE_ENDPOINT_NODE_UNRESOLVED",
    "SLD_CORE_ENDPOINT_MISMATCH",
    # Application audit codes whose element_id is the persistent SLD connection_id.
    "SLD_CONNECTION_ENDPOINT_MISMATCH",
    "SLD_ENDPOINT_NODE_UNRESOLVED",
})


def _diagnostic_navigation_target(
    issue: Any,
    *,
    ambiguous_node_ids: frozenset[str] = frozenset(),
) -> tuple[str, str, str] | None:
    """Return a target only for explicitly supported SLD identity contracts.

    ValidationIssue.element_id is not a single namespace: some SLD_NODE
    diagnostics carry Core equipment IDs and connection diagnostics carry
    connection IDs. Unknown or ambiguous diagnostics remain visible without
    a clickable target.
    """
    issue_document_id = getattr(issue, "document_id", None)
    if not isinstance(issue_document_id, str) or not issue_document_id.strip():
        return None
    code = str(getattr(issue, "code", "") or "").strip()
    element_type = str(getattr(issue, "element_type", "") or "").strip().upper()
    identity = getattr(issue, "element_id", None)
    if not isinstance(identity, str) or not identity.strip():
        return None
    identity = identity.strip()

    if code in _SLD_NODE_IDENTITY_CODES and element_type == "SLD_NODE":
        if identity in ambiguous_node_ids:
            return None
        return f"phase-domain:node:{identity}", "node", issue_document_id.strip()
    if code in _SLD_CONNECTION_IDENTITY_CODES and element_type == "SLD_CONNECTION":
        return f"phase-domain:connection:{identity}", "connection", issue_document_id.strip()
    return None


class ValidationProjection:
    """Read-only Application validation projection with fail-closed SLD targets."""

    event_types = (ValidationChanged, ProjectLoaded, ProjectClosed)

    def __init__(self, *, application: Any, panel: Any) -> None:
        self._application = application
        self._panel = panel
        self._messages: tuple[str, ...] = ()
        self._disposed = False
        self._observed_project_scope = self._active_project_scope()
        self.refresh_from_application()

    @property
    def messages(self) -> tuple[str, ...]:
        return self._messages

    def _active_project_scope(self):
        try:
            lifecycle = self._application.project_lifecycle
            context = lifecycle.context
            generation = lifecycle.activation_generation
            project_id = getattr(context, "project_id", None)
            if (
                lifecycle.state != "ACTIVE"
                or not lifecycle.has_project
                or context is None
                or not isinstance(project_id, str)
                or not project_id.strip()
                or isinstance(generation, bool)
                or not isinstance(generation, int)
                or generation < 1
            ):
                return None
            presentation = lifecycle.presentation
            document_id = getattr(presentation, "document_id", None)
            if document_id is not None and (
                not isinstance(document_id, str) or not document_id.strip()
            ):
                return None
            return (
                project_id.strip(),
                generation,
                document_id.strip() if isinstance(document_id, str) else None,
            )
        except (AttributeError, RuntimeError, TypeError, ValueError):
            return None

    def _clear_messages(self) -> None:
        self._messages = ()
        self._panel.set_validation_messages(())

    def refresh(self, event: Any) -> None:
        if self._disposed:
            return
        scope = self._active_project_scope()
        if scope != self._observed_project_scope:
            # The live lifecycle is authoritative even if its queued event is
            # delayed or malformed. Clear outgoing diagnostics immediately.
            self._observed_project_scope = scope
            self._clear_messages()
            return
        if isinstance(event, ProjectClosed):
            if scope is not None:
                return
            self._clear_messages()
            return
        payload = getattr(event, "payload", None)
        if (
            scope is None
            or not isinstance(payload, Mapping)
            or not isinstance(payload.get("project_id"), str)
            or not payload.get("project_id", "").strip()
            or payload.get("project_id", "").strip() != scope[0]
            or isinstance(payload.get("activation_generation"), bool)
            or not isinstance(payload.get("activation_generation"), int)
            or payload.get("activation_generation") != scope[1]
        ):
            return
        if isinstance(event, ProjectLoaded):
            self._clear_messages()
            return
        self.refresh_from_application(expected_scope=scope)

    def refresh_from_application(self, *, expected_scope=None) -> None:
        if self._disposed:
            return
        scope = self._active_project_scope()
        lifecycle = getattr(self._application, "project_lifecycle", None)
        if lifecycle is not None and scope is None:
            self._messages = ()
            self._panel.set_validation_messages(())
            return
        if scope != self._observed_project_scope:
            self._observed_project_scope = scope
            self._clear_messages()
        if expected_scope is not None and scope != expected_scope:
            return
        if expected_scope is None and scope is not None:
            expected_scope = scope
        result = self._application.read_validation()
        if self._disposed or self._active_project_scope() != expected_scope:
            return
        if result is not None and expected_scope is not None:
            result_project_id = getattr(result, "project_id", None)
            result_generation = getattr(result, "activation_generation", None)
            if (
                result_project_id is not None
                and (
                    not isinstance(result_project_id, str)
                    or result_project_id.strip() != expected_scope[0]
                )
            ) or (
                result_generation is not None
                and (
                    isinstance(result_generation, bool)
                    or not isinstance(result_generation, int)
                    or result_generation != expected_scope[1]
                )
            ):
                self._clear_messages()
                return
        targets: list[tuple[int, str, str, str, str, int]] = []
        if result is None:
            self._messages = ()
        else:
            summary = result.summary
            rows = [
                f"Validation - errors: {summary.errors}, warnings: {summary.warnings}, info: {summary.infos}"
            ]
            ambiguous_node_ids = frozenset(
                issue.element_id.strip()
                for issue in result.issues
                if (
                    str(getattr(issue, "code", "") or "").strip() == "SLD_NODE_ID_DUPLICATE"
                    and str(getattr(issue, "element_type", "") or "").strip().upper() == "SLD_NODE"
                    and isinstance(getattr(issue, "element_id", None), str)
                    and issue.element_id.strip()
                )
            )
            for issue in result.issues:
                rows.append(
                    f"{issue.severity.value.upper()} [Application Validation] {issue.code}"
                    f" [{issue.element_type or 'element'}:{issue.element_id}]"
                    f": {issue.message}"
                )
                target = _diagnostic_navigation_target(
                    issue,
                    ambiguous_node_ids=ambiguous_node_ids,
                )
                if target is not None and expected_scope is not None:
                    targets.append((
                        len(rows) - 1,
                        target[0],
                        target[1],
                        target[2],
                        expected_scope[0],
                        expected_scope[1],
                    ))
            self._messages = tuple(rows)
        if self._disposed or self._active_project_scope() != expected_scope:
            return
        self._panel.set_validation_messages(self._messages, targets=tuple(targets))

    def dispose(self) -> None:
        if self._disposed:
            return
        self._panel.set_validation_messages(())
        self._messages = ()
        self._disposed = True


__all__ = ["ValidationProjection"]
