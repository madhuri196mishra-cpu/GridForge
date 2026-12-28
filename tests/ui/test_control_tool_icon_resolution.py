from __future__ import annotations

import os

import pytest

from ui.core.qt import QApplication
from ui.editors.common.tool_icon_adapter import ToolIconAdapter
from ui.tools.tool_definition import ToolDefinition


@pytest.fixture(scope="session")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    return app if app is not None else QApplication([])


@pytest.mark.parametrize(
    ("tool_id", "icon_id"),
    (
        ("normally_open_contact", "contact.no"),
        ("normally_closed_contact", "contact.nc"),
        ("set_coil", "set"),
        ("reset_coil", "reset"),
        ("ton_timer", "timer.ton"),
        ("tof_timer", "timer.tof"),
        ("tp_timer", "timer.tp"),
        ("sr_latch", "latch.sr"),
        ("rs_latch", "latch.rs"),
        ("interlock", "logic.interlock"),
        ("undervoltage_comparator", "comparator.undervoltage"),
    ),
)
def test_control_capability_icon_resolves_declared_generic_glyph(
    qapp, tool_id: str, icon_id: str
) -> None:
    adapter = ToolIconAdapter.__new__(ToolIconAdapter)
    symbol_lookups: list[str] = []
    adapter._symbol_icon = lambda symbol_id: symbol_lookups.append(symbol_id) or None
    definition = ToolDefinition(
        tool_id=tool_id,
        display_name=tool_id,
        icon_id=icon_id,
        editor_types=("control",),
    )

    icon = adapter.icon_for(definition)

    assert not icon.isNull()
    assert symbol_lookups == []
