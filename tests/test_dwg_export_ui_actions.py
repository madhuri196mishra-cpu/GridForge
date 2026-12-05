from __future__ import annotations

import pytest

from ui.core.action_router import UIActionRouter
from ui.plugins.dwg_export_actions import (
    DWG_EXPORT_ACTION_ID,
    register_dwg_export_action,
)


def test_dwg_export_action_registers_with_canonical_tools_menu_metadata() -> None:
    router = UIActionRouter()
    opened: list[str] = []

    action_id = register_dwg_export_action(router, lambda: opened.append("dialog"))

    assert action_id == DWG_EXPORT_ACTION_ID
    assert router.has(DWG_EXPORT_ACTION_ID)
    definition = router.definition(DWG_EXPORT_ACTION_ID)
    assert definition.title == "CAD / DWG Export…"
    assert definition.category == "CAD Export"
    assert definition.metadata["plugin_id"] == "gridforge.plugin.dwg_export"

    router.dispatch(DWG_EXPORT_ACTION_ID)
    assert opened == ["dialog"]


def test_dwg_export_action_rejects_invalid_dependencies() -> None:
    router = UIActionRouter()

    with pytest.raises(TypeError):
        register_dwg_export_action(object(), lambda: None)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        register_dwg_export_action(router, None)  # type: ignore[arg-type]
