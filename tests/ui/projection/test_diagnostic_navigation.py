from __future__ import annotations

from core.model import EndpointReference
from ui.projection.diagnostic_navigation import focus_sld_diagnostic_target


class FakeItem:
    def __init__(self, object_id, points=(), attachments=None, visible=True):
        self.object_id = object_id
        self._points = tuple(points)
        self._attachments = dict(attachments or {})
        self._visible = visible

    def snap_points(self):
        return self._points

    def attachment_position(self, attachment_id):
        if attachment_id not in self._attachments:
            raise ValueError("unknown attachment")
        return self._attachments[attachment_id]

    def isVisible(self):
        return self._visible


class FakeSelectionManager:
    def __init__(self, items):
        self.items = dict(items)

    def get_item_for_id(self, identity, scene=None):
        return self.items.get(identity)

    def get_items_for_ids(self, identities, scene=None):
        return tuple(self.items[value] for value in identities if value in self.items)


class FakeView:
    def __init__(self):
        self.centered = []
        self.focused = 0

    def centerOn(self, target):
        self.centered.append(target)

    def setFocus(self):
        self.focused += 1


def test_bus_diagnostic_focuses_exact_attachment_and_resolves_bus_node():
    anchor = object()
    item = FakeItem("BUS-1", attachments={"attachment-2": anchor})
    view = FakeView()

    result = focus_sld_diagnostic_target(
        EndpointReference.bus("BUS-1", "attachment-2"),
        "bus_attachment",
        selection_manager=FakeSelectionManager({"BUS-1": item}),
        scene=object(),
        view=view,
    )

    assert result == ("BUS-1", "node")
    assert view.centered == [anchor]
    assert view.focused == 1


def test_terminal_diagnostic_focuses_matching_terminal_anchor_and_resolves_equipment_node():
    anchor = object()
    item = FakeItem(
        "PT-1",
        points=(
            {"object_id": "PT-1", "terminal_name": "H1", "position": anchor},
            {"object_id": "PT-1", "terminal_name": "H2", "position": object()},
        ),
    )
    view = FakeView()

    result = focus_sld_diagnostic_target(
        ("PT-1", "H1"),
        "terminal",
        selection_manager=FakeSelectionManager({"PT-1": item}),
        scene=object(),
        view=view,
    )

    assert result == ("PT-1", "node")
    assert view.centered == [anchor]
    assert view.focused == 1


def test_terminal_diagnostic_fails_closed_for_missing_or_ambiguous_terminal_anchor():
    item = FakeItem(
        "PT-1",
        points=(
            {"object_id": "PT-1", "terminal_name": "H1", "position": object()},
            {"object_id": "PT-1", "terminal_name": "H1", "position": object()},
        ),
    )
    view = FakeView()

    result = focus_sld_diagnostic_target(
        ("PT-1", "H1"),
        "terminal",
        selection_manager=FakeSelectionManager({"PT-1": item}),
        scene=object(),
        view=view,
    )

    assert result is False
    assert view.centered == []
    assert view.focused == 0


def test_terminal_diagnostic_fails_closed_for_hidden_equipment():
    item = FakeItem(
        "PT-1",
        points=({"object_id": "PT-1", "terminal_name": "H1", "position": object()},),
        visible=False,
    )
    view = FakeView()

    result = focus_sld_diagnostic_target(
        ("PT-1", "H1"),
        "terminal",
        selection_manager=FakeSelectionManager({"PT-1": item}),
        scene=object(),
        view=view,
    )

    assert result is False
    assert view.centered == []
    assert view.focused == 0


def test_terminal_diagnostic_fails_closed_when_graphics_item_is_disposed():
    class DisposedItem(FakeItem):
        def isVisible(self):
            raise RuntimeError("wrapped C++ object has been deleted")

    item = DisposedItem(
        "PT-1",
        points=({"object_id": "PT-1", "terminal_name": "H1", "position": object()},),
    )
    view = FakeView()

    result = focus_sld_diagnostic_target(
        ("PT-1", "H1"),
        "terminal",
        selection_manager=FakeSelectionManager({"PT-1": item}),
        scene=object(),
        view=view,
    )

    assert result is False
    assert view.centered == []
    assert view.focused == 0
