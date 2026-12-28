"""Source regressions for Control rung authoring and canvas navigation contracts."""

from types import SimpleNamespace

from core.application.services.control_service import ControlApplicationService

from core.application.commands.control_commands import InsertLadderRung, INSERT_LADDER_RUNG
from ui.control.ladder.ladder_geometry import LadderGeometryPolicy
from ui.control.ladder.ladder_interaction import LadderInteraction


class _Canvas:
    def __init__(self):
        self.preview_order = None
        self.preview_cleared = False

    def component_at(self, x, y):
        return None

    def connection_at(self, x, y):
        return None

    def rung_at(self, y):
        return SimpleNamespace(rung_id="rung-a", order=0)

    def update_rung_move_preview(self, order):
        self.preview_order = order

    def clear_transient_preview(self):
        self.preview_cleared = True


class _Application:
    def __init__(self):
        self.commands = []
        self.rungs = (
            SimpleNamespace(rung_id="rung-a", order=0),
            SimpleNamespace(rung_id="rung-b", order=1),
            SimpleNamespace(rung_id="rung-c", order=2),
        )

    def read_control(self):
        return SimpleNamespace(rungs=self.rungs)

    def execute(self, command):
        self.commands.append(command)
        return SimpleNamespace(success=True)


def _interaction():
    application = _Application()
    canvas = _Canvas()
    messages = []
    interaction = object.__new__(LadderInteraction)
    interaction._application = application
    interaction._canvas = canvas
    interaction._active = None
    interaction._selected_rung_id = "rung-a"
    interaction._rung_move_source = None
    interaction._rung_move_target = None
    interaction._on_status = messages.append
    return interaction, application, canvas, messages


def test_insert_ladder_rung_is_a_distinct_application_command():
    command = InsertLadderRung(rung_id="rung-new", order=1)

    assert command.command_type == INSERT_LADDER_RUNG
    assert command.payload == {
        "rung_id": "rung-new",
        "order": 1,
        "enabled": True,
    }


def test_rung_drag_previews_without_mutation_and_commits_once():
    interaction, application, canvas, messages = _interaction()

    assert interaction.begin_rung_reorder(0.0, 0.0)
    interaction.preview_rung_reorder(80.0)

    assert canvas.preview_order == 1
    assert application.commands == []

    interaction.commit_rung_reorder()

    assert len(application.commands) == 1
    assert application.commands[0].payload["rung_id"] == "rung-a"
    assert application.commands[0].payload["order"] == 1
    assert canvas.preview_cleared
    assert messages[-1] == "Rung rung-a moved to position 2."


def test_invalid_rung_drag_destination_fails_closed():
    interaction, application, canvas, _messages = _interaction()

    assert interaction.begin_rung_reorder(0.0, 0.0)
    interaction.preview_rung_reorder(1000.0)
    interaction.commit_rung_reorder()

    assert application.commands == []
    assert canvas.preview_cleared


def test_ladder_rail_width_tracks_component_extent():
    assert LadderGeometryPolicy.rail_width(-1) == 480.0
    assert LadderGeometryPolicy.rail_width(0) > LadderGeometryPolicy.rail_width(-1)
    assert LadderGeometryPolicy.rail_width(8) > LadderGeometryPolicy.rail_width(0)


class _Program:
    def __init__(self):
        self._rungs = {
            "rung-a": SimpleNamespace(rung_id="rung-a", order=0, enabled=True),
            "rung-b": SimpleNamespace(rung_id="rung-b", order=1, enabled=True),
        }

    def rungs(self):
        return tuple(sorted(self._rungs.values(), key=lambda rung: rung.order))

    def add_rung(self, rung_id, *, order=None, enabled=True):
        if order is None:
            order = max((rung.order for rung in self._rungs.values()), default=-1) + 1
        rung = SimpleNamespace(rung_id=rung_id, order=order, enabled=enabled)
        self._rungs[rung_id] = rung
        return rung

    def move_rung(self, rung_id, *, order):
        ordered = list(self.rungs())
        rung = self._rungs[rung_id]
        ordered.remove(rung)
        ordered.insert(min(int(order), len(ordered)), rung)
        self._rungs = {
            item.rung_id: SimpleNamespace(
                rung_id=item.rung_id, order=index, enabled=item.enabled
            )
            for index, item in enumerate(ordered)
        }
        return self._rungs[rung_id]

    def remove_rung(self, rung_id):
        return self._rungs.pop(rung_id)

    def rung(self, rung_id):
        return self._rungs[rung_id]


class _Transaction:
    def __init__(self):
        self.undo = []

    def record_undo(self, callback):
        self.undo.append(callback)


def test_application_insert_rung_is_one_undoable_order_transition():
    program = _Program()
    service = object.__new__(ControlApplicationService)
    service._configuration = SimpleNamespace(program=program)
    transaction = _Transaction()

    result = service.insert_rung(
        transaction,
        rung_id="rung-new",
        order=1,
        enabled=True,
    )

    assert result.success
    assert [rung.rung_id for rung in program.rungs()] == [
        "rung-a", "rung-new", "rung-b"
    ]
    assert len(transaction.undo) == 1

    transaction.undo[0]()

    assert [rung.rung_id for rung in program.rungs()] == ["rung-a", "rung-b"]
    assert [rung.order for rung in program.rungs()] == [0, 1]
