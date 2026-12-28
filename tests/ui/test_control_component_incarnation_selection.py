from __future__ import annotations

from types import SimpleNamespace

from core.application.commands.control_commands import MoveLadderElement, RemoveControlComponent
from ui.control.ladder.ladder_interaction import LadderInteraction


OLD_ID = "11111111-1111-4111-8111-111111111111"
NEW_ID = "22222222-2222-4222-8222-222222222222"


class _Canvas:
    def __init__(self, component_ids):
        self.component_ids = component_ids
        self.item = SimpleNamespace(object_id="C-1")

    def component_incarnation_identity(self, component_id):
        return self.component_ids.get(component_id)

    def clear_transient_preview(self):
        pass


class _Application:
    def __init__(self, component_instance_id):
        self.component_instance_id = component_instance_id

    def read_control(self):
        return SimpleNamespace(
            components=(
                SimpleNamespace(
                    component_id="C-1",
                    component_instance_id=self.component_instance_id,
                    rung_id="R-1",
                ),
            )
        )


class _SelectionManager:
    def __init__(self):
        self.selected = []
        self.deselected = []

    def select_single(self, identity, *, domain):
        self.selected.append((identity, domain))

    def deselect(self, identity, *, domain):
        self.deselected.append((identity, domain))


def test_component_selection_identity_includes_incarnation_uuid():
    manager = _SelectionManager()
    interaction = LadderInteraction(
        application=_Application(OLD_ID),
        canvas=_Canvas({"C-1": OLD_ID}),
        selection_manager=manager,
    )

    assert interaction._select_component("C-1") is True

    assert interaction.selected_component_id == "C-1"
    assert interaction.selected_component_instance_id == OLD_ID
    assert manager.selected == [(("C-1", OLD_ID), "control.component")]


def test_replaced_component_deselects_old_incarnation_before_selecting_new():
    manager = _SelectionManager()
    canvas = _Canvas({"C-1": OLD_ID})
    interaction = LadderInteraction(
        application=_Application(OLD_ID),
        canvas=canvas,
        selection_manager=manager,
    )

    assert interaction._select_component("C-1") is True
    canvas.component_ids["C-1"] = NEW_ID
    interaction._application = _Application(NEW_ID)

    assert interaction._select_component("C-1") is True

    assert manager.deselected == [(("C-1", OLD_ID), "control.component")]
    assert manager.selected[-1] == (("C-1", NEW_ID), "control.component")
    assert interaction.selected_component_instance_id == NEW_ID


def test_component_selection_fails_closed_when_canvas_projection_is_stale():
    manager = _SelectionManager()
    interaction = LadderInteraction(
        application=_Application(OLD_ID),
        canvas=_Canvas({}),
        selection_manager=manager,
    )

    assert interaction._select_component("C-1") is False
    assert interaction.selected_component_id is None
    assert interaction.selected_component_instance_id is None
    assert manager.selected == []


def test_remove_and_move_commands_carry_expected_component_incarnation():
    remove = RemoveControlComponent(component_id="C-1", component_instance_id=OLD_ID)
    move = MoveLadderElement(
        component_id="C-1",
        rung_id="R-2",
        position=3,
        component_instance_id=OLD_ID,
    )

    assert remove.payload["component_instance_id"] == OLD_ID
    assert move.payload["component_instance_id"] == OLD_ID
