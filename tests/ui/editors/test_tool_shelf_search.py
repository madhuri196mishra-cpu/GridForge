from __future__ import annotations

from ui.core.qt import QLabel
from ui.core.action_router import UIActionRouter
from ui.editors.common.tool_shelf import ToolShelf
from ui.tools.tool_definition import ToolDefinition


def test_tool_shelf_search_filters_canonical_definitions_and_restores_matches(qapp):
    definitions = (
        ToolDefinition(
            tool_id="breaker",
            display_name="Circuit Breaker",
            description="Switchgear protection device",
            category="Switchgear",
            editor_types=("sld",),
        ),
        ToolDefinition(
            tool_id="power_cable",
            display_name="Power Cable",
            description="Modeled conductor asset",
            category="Conductors",
            editor_types=("sld",),
        ),
        ToolDefinition(
            tool_id="current_transformer",
            display_name="Current Transformer",
            description="Measurement instrument",
            category="Measurements",
            editor_types=("sld",),
        ),
    )
    shelf = ToolShelf(definitions=definitions, editor_type="sld", compact_mode=True)
    shelf.resize(112, 420)
    shelf.show()
    qapp.processEvents()
    assert shelf.minimumWidth() >= 112
    assert shelf._search_edit.width() >= shelf._search_edit.minimumWidth() >= 100
    assert shelf._search_edit.minimumWidth() >= 100
    assert not shelf._search_edit.isHidden()
    assert shelf._search_edit.accessibleName() == "Search electrical symbols and engineering tools"
    shelf._search_edit.setText("switchgear")

    assert tuple(shelf._buttons) == ("breaker",)
    assert shelf._buttons["breaker"].toolTip().startswith("Circuit Breaker")

    shelf._search_edit.setText("current transformer")
    assert tuple(shelf._buttons) == ("current_transformer",)

    shelf._search_edit.setText("no such equipment")
    assert not shelf._buttons
    empty_state = shelf._content_widget.findChild(QLabel, "GridForgeToolShelfEmpty")
    assert empty_state is not None

    shelf._search_edit.clear()
    assert set(shelf._buttons) == {"breaker", "power_cable", "current_transformer"}
    shelf.close()
    shelf.deleteLater()
    qapp.processEvents()


def test_tool_shelf_search_matches_tokens_in_any_order_and_shortcuts(qapp):
    definitions = (
        ToolDefinition(
            tool_id="current_transformer",
            display_name="Current Transformer",
            description="Measurement instrument",
            category="Measurements",
            shortcuts=("Ctrl+Shift+C",),
            capabilities=("measurement.source",),
            editor_types=("sld",),
        ),
        ToolDefinition(
            tool_id="bus_section",
            display_name="Bus Section",
            description="Substation busbar arrangement",
            category="Busbars",
            capabilities=("busbar.sectioning",),
            editor_types=("sld",),
        ),
    )
    shelf = ToolShelf(definitions=definitions, editor_type="sld")
    shelf._search_edit.setText("transformer current")
    assert tuple(shelf._buttons) == ("current_transformer",)

    shelf._search_edit.setText("shift ctrl")
    assert tuple(shelf._buttons) == ("current_transformer",)

    shelf._search_edit.setText("busbar sectioning")
    assert tuple(shelf._buttons) == ("bus_section",)

    # Filtering never mutates the canonical definition set.
    assert {item.tool_id for item in shelf.definitions} == {
        "current_transformer",
        "bus_section",
    }
    shelf.close()
    shelf.deleteLater()
    qapp.processEvents()


def test_tool_shelf_editor_scope_and_canonical_action_routing(qapp):
    definitions = (
        ToolDefinition(
            tool_id="breaker",
            display_name="Circuit Breaker",
            editor_types=("sld",),
        ),
        ToolDefinition(
            tool_id="contact.no",
            display_name="Normally Open Contact",
            editor_types=("control",),
        ),
    )
    active = {"tool": None, "calls": 0, "fallback": 0, "enabled": True}

    def activate_breaker():
        active["calls"] += 1
        active["tool"] = "breaker"

    router = UIActionRouter()
    router.register("tool.sld.breaker", activate_breaker)
    router.set_enabled_provider(lambda _action_id: active["enabled"])

    shelf = ToolShelf(
        definitions=definitions,
        editor_type="sld",
        action_router=router,
        activate=lambda _tool_id: active.__setitem__("fallback", active["fallback"] + 1),
        active_tool_provider=lambda: active["tool"],
    )
    assert tuple(shelf._buttons) == ("breaker",)
    assert shelf._buttons["breaker"].isEnabled()

    shelf._buttons["breaker"].click()
    assert active["calls"] == 1
    assert active["fallback"] == 0
    assert shelf._buttons["breaker"].isChecked()

    active["enabled"] = False
    shelf.refresh_runtime_state()
    assert not shelf._buttons["breaker"].isEnabled()
    shelf._buttons["breaker"].click()
    assert active["calls"] == 1

    shelf.close()
    shelf.deleteLater()
    router.dispose()
    qapp.processEvents()


def test_tool_shelf_router_does_not_fallback_when_canonical_route_is_missing(qapp):
    fallback_calls = []
    router = UIActionRouter()
    shelf = ToolShelf(
        definitions=(
            ToolDefinition(
                tool_id="power_cable",
                display_name="Power Cable",
                editor_types=("sld",),
            ),
        ),
        editor_type="sld",
        action_router=router,
        activate=fallback_calls.append,
    )
    button = shelf._buttons["power_cable"]
    assert not button.isEnabled()
    button.click()
    assert fallback_calls == []
    shelf.close()
    shelf.deleteLater()
    router.dispose()
    qapp.processEvents()
