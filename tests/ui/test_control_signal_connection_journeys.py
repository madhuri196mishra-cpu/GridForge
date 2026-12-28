"""Source regressions for interactive Control connect/disconnect journeys."""

from types import SimpleNamespace

from core.application.commands.control_commands import (
    ConnectControlSignals,
    DisconnectControlSignals,
)
from ui.control.control_tool_palette import ControlToolDescriptor
from ui.control.ladder.ladder_interaction import LadderInteraction
from ui.items.control_items import ControlPortDirection, ControlPortPresentation


CONNECTION = ("source", "OUT", "target", "IN")
SOURCE_ID = "11111111-1111-4111-8111-111111111111"
TARGET_ID = "22222222-2222-4222-8222-222222222222"
CONNECTION_IDS = (SOURCE_ID, TARGET_ID)


def _port(component_id, name, direction, signal_type="bool"):
    return ControlPortPresentation(
        component_id=component_id,
        port_name=name,
        direction=direction,
        signal_type=signal_type,
        scene_position=(0.0, 0.0),
    )


class _Canvas:
    def __init__(self):
        self.ports = {}
        self.connection = None
        self.connection_exists = False
        self.connection_incarnations = CONNECTION_IDS
        self.cleared = False

    def port_at(self, _x, _y, *, direction):
        return self.ports.get(direction)

    def connection_at(self, _x, _y):
        return self.connection

    def connection_identity_exists(self, identity):
        return self.connection_exists and identity == self.connection

    def connection_incarnation_identity(self, identity):
        return self.connection_incarnations if identity == self.connection else None

    def clear_transient_preview(self):
        self.cleared = True


class _Application:
    def __init__(self):
        self.components = [
            SimpleNamespace(
                component_id="source", component_instance_id=SOURCE_ID, rung_id="rung-1",
                inputs=(), outputs=("OUT",),
                input_signal_types={}, output_signal_types={"OUT": "bool"},
            ),
            SimpleNamespace(
                component_id="target", component_instance_id=TARGET_ID, rung_id="rung-1",
                inputs=("IN",), outputs=(),
                input_signal_types={"IN": "bool"}, output_signal_types={},
            ),
        ]
        self.commands = []
        self.connections = ()

    def read_control(self):
        return SimpleNamespace(
            components=tuple(self.components),
            connections=tuple(self.connections),
        )

    def execute(self, command):
        self.commands.append(command)
        return SimpleNamespace(success=True)


def _journey():
    application = _Application()
    canvas = _Canvas()
    source = _port("source", "OUT", ControlPortDirection.OUTPUT)
    target = _port("target", "IN", ControlPortDirection.INPUT)
    canvas.ports = {
        ControlPortDirection.OUTPUT: source,
        ControlPortDirection.INPUT: target,
    }
    statuses = []
    interaction = LadderInteraction(
        application=application, canvas=canvas, on_status=statuses.append,
    )
    return interaction, application, canvas, source, target, statuses


def _tool(tool_id, name, command_type):
    return ControlToolDescriptor(tool_id, name, "Control", "", command_type)


def test_connect_signal_two_click_journey_dispatches_exact_application_command():
    interaction, application, canvas, _source, _target, _statuses = _journey()
    interaction.activate(_tool("signal.connect", "Connect Signal", "control.connect_signals"))

    assert interaction.place(10.0, 10.0) is None
    assert interaction._signal_source.component_id == "source"
    assert application.commands == []

    result = interaction.place(20.0, 20.0)

    assert result.success is True
    assert len(application.commands) == 1
    command = application.commands[0]
    assert isinstance(command, ConnectControlSignals)
    assert (
        command.source_component, command.source_output,
        command.target_component, command.target_input,
) == CONNECTION
    assert command.payload["source_component_instance_id"] == SOURCE_ID
    assert command.payload["target_component_instance_id"] == TARGET_ID
    assert interaction._signal_source is None
    assert interaction.active_tool is None
    assert canvas.cleared is True


def test_connect_journey_revalidates_target_contract_before_dispatch():
    interaction, application, _canvas, _source, _target, statuses = _journey()
    interaction.activate(_tool("signal.connect", "Connect Signal", "control.connect_signals"))
    interaction.place(10.0, 10.0)

    target = next(item for item in application.components if item.component_id == "target")
    target.input_signal_types = {"IN": "float"}

    result = interaction.place(20.0, 20.0)

    assert result is None
    assert application.commands == []
    assert interaction._signal_source is None
    assert interaction.active_tool is None
    assert any("target port contract changed" in message for message in statuses)


def test_disconnect_journey_dispatches_exact_existing_connection_identity():
    interaction, application, canvas, _source, _target, _statuses = _journey()
    canvas.connection = CONNECTION
    canvas.connection_exists = True
    application.connections = (SimpleNamespace(
        source_component="source", source_output="OUT",
        target_component="target", target_input="IN",
        source_component_instance_id=SOURCE_ID,
        target_component_instance_id=TARGET_ID,
    ),)
    canvas.connection_incarnations = CONNECTION_IDS
    interaction.activate(_tool(
        "signal.disconnect", "Disconnect Signal", "control.disconnect_signals",
    ))

    result = interaction.place(30.0, 30.0)

    assert result.success is True
    assert len(application.commands) == 1
    command = application.commands[0]
    assert isinstance(command, DisconnectControlSignals)
    assert (
        command.source_component, command.source_output,
        command.target_component, command.target_input,
) == CONNECTION
    assert command.payload["source_component_instance_id"] == SOURCE_ID
    assert command.payload["target_component_instance_id"] == TARGET_ID
    assert interaction.active_tool is None
    assert canvas.cleared is True


def test_disconnect_journey_rejects_stale_canvas_connection_identity():
    interaction, application, _canvas, _source, _target, statuses = _journey()
    interaction._canvas.connection = CONNECTION
    interaction._canvas.connection_exists = False
    interaction.activate(_tool(
        "signal.disconnect", "Disconnect Signal", "control.disconnect_signals",
    ))

    result = interaction.place(30.0, 30.0)

    assert result is None
    assert application.commands == []
    assert any("Select an existing Control connection" in message for message in statuses)
