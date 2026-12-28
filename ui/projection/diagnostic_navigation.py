from __future__ import annotations

from typing import Any


def _is_visible(item: Any) -> bool:
    visible_to = getattr(item, "isVisibleTo", None)
    if callable(visible_to):
        try:
            return bool(visible_to(None))
        except TypeError:
            pass
        except (RuntimeError, ReferenceError):
            return False
    is_visible = getattr(item, "isVisible", None)
    if not callable(is_visible):
        return True
    try:
        return bool(is_visible())
    except (RuntimeError, ReferenceError):
        return False


def focus_sld_diagnostic_target(
    identity: Any,
    domain: str,
    *,
    selection_manager: Any,
    scene: Any,
    view: Any,
) -> bool | tuple[str, str]:
    """Focus a canonical SLD node or its exact electrical endpoint anchor.

    Endpoint diagnostics resolve to the owning selectable node only after the
    exact terminal/Bus attachment anchor has been found in the active scene.
    The returned pair tells MessagesPanel which canonical SLD node/domain to
    select; ordinary node/connection diagnostics retain their boolean path.
    """
    if selection_manager is None or scene is None or view is None:
        return False

    if domain == "bus_attachment":
        from core.model import EndpointReference

        if not isinstance(identity, EndpointReference) or not identity.is_bus:
            return False
        item = selection_manager.get_item_for_id(identity.object_id, scene=scene)
        if item is None or not _is_visible(item):
            return False
        attachment_position = getattr(item, "attachment_position", None)
        if not callable(attachment_position):
            return False
        try:
            anchor = attachment_position(identity.attachment_id)
        except (TypeError, ValueError, RuntimeError, ReferenceError):
            return False
        if anchor is None:
            return False
        view.centerOn(anchor)
        view.setFocus()
        return identity.object_id, "node"

    if domain == "terminal":
        if not isinstance(identity, tuple) or len(identity) != 2:
            return False
        equipment_id, terminal_role = identity
        if not all(isinstance(value, str) and value.strip() for value in identity):
            return False
        item = selection_manager.get_item_for_id(equipment_id.strip(), scene=scene)
        if item is None or not _is_visible(item):
            return False
        snap_points = getattr(item, "snap_points", None)
        if not callable(snap_points):
            return False
        try:
            matches = tuple(
                candidate for candidate in snap_points()
                if isinstance(candidate, dict)
                and str(candidate.get("object_id")) == equipment_id.strip()
                and str(candidate.get("terminal_name")) == terminal_role.strip()
                and candidate.get("position") is not None
            )
        except (TypeError, ValueError, RuntimeError, ReferenceError):
            return False
        if len(matches) != 1:
            return False
        view.centerOn(matches[0]["position"])
        view.setFocus()
        return equipment_id.strip(), "node"

    items = selection_manager.get_items_for_ids((identity,), scene=scene)
    if not items:
        return False
    item = items[0]
    if not _is_visible(item):
        return False
    view.centerOn(item)
    view.setFocus()
    return True



class DiagnosticNavigationRouter:
    """One project-activation-fenced route boundary for engineering diagnostics.

    Discipline workspaces retain ownership of their exact target resolvers and
    selection domains. This router owns only workspace activation and the
    before/after project identity fence shared by SLD, Control and Protection.
    """

    def __init__(self, *, application: Any, activate_workspace: Any) -> None:
        if application is None or not callable(activate_workspace):
            raise TypeError("application and activate_workspace callback are required.")
        self._application = application
        self._activate_workspace = activate_workspace

    def _active_scope(self) -> tuple[str, int] | None:
        try:
            lifecycle = self._application.project_lifecycle
            context = lifecycle.context
            project_id = getattr(context, "project_id", None)
            generation = lifecycle.activation_generation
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
            return project_id.strip(), generation
        except (AttributeError, RuntimeError, TypeError, ValueError):
            return None

    def navigate(
        self,
        workspace_id: str,
        project_id: str,
        activation_generation: int,
        action: Any,
    ) -> tuple[bool, str]:
        """Activate one workspace and execute its resolver only in the same project activation."""
        if (
            not isinstance(workspace_id, str)
            or workspace_id.strip() not in {"sld", "control", "protection"}
            or not isinstance(project_id, str)
            or not project_id.strip()
            or isinstance(activation_generation, bool)
            or not isinstance(activation_generation, int)
            or activation_generation < 1
            or not callable(action)
        ):
            return False, "Diagnostic navigation request is incomplete or unsupported."
        expected = (project_id.strip(), activation_generation)
        if self._active_scope() != expected:
            return False, "Diagnostic belongs to a stale or different project activation."
        try:
            self._activate_workspace(workspace_id.strip(), workspace_id.strip())
        except Exception as exc:
            return False, f"Could not activate the {workspace_id} workspace: {exc}"
        if self._active_scope() != expected:
            return False, "Project activation changed while opening the diagnostic workspace."
        try:
            outcome = action()
        except Exception as exc:
            return False, f"Diagnostic target resolution failed closed: {exc}"
        if self._active_scope() != expected:
            return False, "Project activation changed during diagnostic navigation; no selection is trusted."
        if outcome is False or outcome is None:
            return False, "The diagnostic target is stale, ambiguous, or no longer available."
        return True, str(outcome) if isinstance(outcome, str) else "Diagnostic target located."


__all__ = ["focus_sld_diagnostic_target", "DiagnosticNavigationRouter"]
