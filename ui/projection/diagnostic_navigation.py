from __future__ import annotations

from typing import Any


def _is_visible(item: Any) -> bool:
    visible_to = getattr(item, "isVisibleTo", None)
    if callable(visible_to):
        try:
            return bool(visible_to(None))
        except TypeError:
            pass
    is_visible = getattr(item, "isVisible", None)
    return bool(is_visible()) if callable(is_visible) else True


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
        except (TypeError, ValueError, RuntimeError):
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
        except (TypeError, ValueError, RuntimeError):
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


__all__ = ["focus_sld_diagnostic_target"]
