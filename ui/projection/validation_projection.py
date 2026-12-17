# ============================================================
# GridForge V2 — Validation Projection
# ============================================================
# Author: Subhendu Mishra
# ============================================================
from __future__ import annotations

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
) -> tuple[str, str] | None:
    """Return a target only for explicitly supported SLD identity contracts.

    ValidationIssue.element_id is not a single namespace: some SLD_NODE
    diagnostics carry Core equipment IDs and connection diagnostics carry
    connection IDs. Unknown or ambiguous diagnostics remain visible without
    a clickable target.
    """
    code = str(getattr(issue, "code", "") or "").strip()
    element_type = str(getattr(issue, "element_type", "") or "").strip().upper()
    identity = getattr(issue, "element_id", None)
    if not isinstance(identity, str) or not identity.strip():
        return None
    identity = identity.strip()

    if code in _SLD_NODE_IDENTITY_CODES and element_type == "SLD_NODE":
        if identity in ambiguous_node_ids:
            return None
        return f"phase-domain:node:{identity}", "node"
    if code in _SLD_CONNECTION_IDENTITY_CODES and element_type == "SLD_CONNECTION":
        return f"phase-domain:connection:{identity}", "connection"
    return None


class ValidationProjection:
    """Read-only Application validation projection with fail-closed SLD targets."""

    event_types = (ValidationChanged, ProjectLoaded, ProjectClosed)

    def __init__(self, *, application: Any, panel: Any) -> None:
        self._application = application
        self._panel = panel
        self._messages: tuple[str, ...] = ()
        self._disposed = False
        self.refresh_from_application()

    @property
    def messages(self) -> tuple[str, ...]:
        return self._messages

    def refresh(self, event: Any) -> None:
        if self._disposed:
            return
        if isinstance(event, (ProjectLoaded, ProjectClosed)):
            self._messages = ()
            self._panel.set_validation_messages(())
            return
        self.refresh_from_application()

    def refresh_from_application(self) -> None:
        if self._disposed:
            return
        result = self._application.read_validation()
        targets: list[tuple[int, str, str]] = []
        if result is None:
            self._messages = ()
        else:
            summary = result.summary
            rows = [
                f"Validation - errors: {summary.errors}, warnings: {summary.warnings}, info: {summary.infos}"
            ]
            # A duplicate identity diagnostic makes every occurrence of that
            # node ID ambiguous. Suppress navigation for all sibling issues
            # carrying the same ID, not only the duplicate warning itself.
            ambiguous_node_ids = frozenset(
                str(issue.element_id).strip()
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
                    f"{issue.severity.value.upper()} {issue.code}"
                    f" [{issue.element_type or 'element'}:{issue.element_id}]"
                    f": {issue.message}"
                )
                target = _diagnostic_navigation_target(issue, ambiguous_node_ids=ambiguous_node_ids)
                if target is not None:
                    targets.append((len(rows) - 1, target[0], target[1]))
            self._messages = tuple(rows)
        self._panel.set_validation_messages(self._messages, targets=tuple(targets))

    def dispose(self) -> None:
        if self._disposed:
            return
        self._panel.set_validation_messages(())
        self._messages = ()
        self._disposed = True


__all__ = ["ValidationProjection"]
