from __future__ import annotations

from ui.canvas.control_canvas import _ControlConnectionItem
from ui.control.ladder.ladder_interaction import LadderInteraction


class _Canvas:
    def __init__(self, incarnation_ids):
        self.incarnation_ids = incarnation_ids

    def connection_incarnation_identity(self, identity):
        return self.incarnation_ids.get(identity)


class _SelectionManager:
    def __init__(self):
        self.selected = []
        self.deselected = []

    def select_single(self, identity, *, domain):
        self.selected.append((identity, domain))

    def deselect(self, identity, *, domain):
        self.deselected.append((identity, domain))


def test_connection_graphics_item_retains_both_endpoint_incarnations() -> None:
    semantic = ("C-1", "OUT", "C-2", "IN")
    incarnations = ("11111111-1111-4111-8111-111111111111", "22222222-2222-4222-8222-222222222222")
    item = _ControlConnectionItem(semantic, incarnations)

    assert item.connection_identity == semantic
    assert item.incarnation_identity == incarnations
    assert item.object_id == (*semantic, *incarnations)


def test_canvas_selection_manager_identity_includes_endpoint_incarnations() -> None:
    semantic = ("C-1", "OUT", "C-2", "IN")
    incarnations = ("11111111-1111-4111-8111-111111111111", "22222222-2222-4222-8222-222222222222")
    manager = _SelectionManager()
    interaction = LadderInteraction(
        application=object(),
        canvas=_Canvas({semantic: incarnations}),
        selection_manager=manager,
    )

    interaction._select_connection(semantic)

    assert interaction.selected_connection == semantic
    assert interaction.selected_connection_instance_ids == incarnations
    assert manager.selected == [((*semantic, *incarnations), "control.connection")]


def test_stale_connection_selection_is_rejected_and_old_identity_deselected() -> None:
    semantic = ("C-1", "OUT", "C-2", "IN")
    old_ids = ("11111111-1111-4111-8111-111111111111", "22222222-2222-4222-8222-222222222222")
    manager = _SelectionManager()
    canvas = _Canvas({semantic: old_ids})
    interaction = LadderInteraction(application=object(), canvas=canvas, selection_manager=manager)

    interaction._select_connection(semantic)
    canvas.incarnation_ids.clear()
    interaction._select_connection(semantic)

    assert interaction.selected_connection is None
    assert interaction.selected_connection_instance_ids is None
    assert manager.deselected == [((*semantic, *old_ids), "control.connection")]
