"""Source regressions for typed Control port connection preflight."""

import pytest

from ui.control.ladder.ladder_interaction import LadderInteraction
from ui.items.control_items import ControlPortDirection, ControlPortPresentation


def _port(component, name, direction, signal_type):
    return ControlPortPresentation(
        component_id=component,
        port_name=name,
        direction=direction,
        signal_type=signal_type,
        scene_position=(0.0, 0.0),
    )


@pytest.mark.parametrize(
    ("source_type", "target_type", "expected"),
    [
        ("bool", "bool", True),
        ("int", "float", True),
        ("float", "int", True),
        ("bool", "int", False),
        ("int", "bool", False),
        ("unknown", "unknown", False),
        ("str", "str", False),
    ],
)
def test_connection_preflight_accepts_only_supported_typed_pairs(
    source_type, target_type, expected
):
    source = _port("source", "OUT", ControlPortDirection.OUTPUT, source_type)
    target = _port("target", "IN", ControlPortDirection.INPUT, target_type)

    valid, _reason = LadderInteraction._validate_connection(
        None, source, target
    )

    assert valid is expected


def test_connection_preflight_rejects_wrong_port_directions():
    source = _port("source", "IN", ControlPortDirection.INPUT, "bool")
    target = _port("target", "OUT", ControlPortDirection.OUTPUT, "bool")

    valid, reason = LadderInteraction._validate_connection(
        None, source, target
    )

    assert valid is False
    assert "OUTPUT" in reason


def test_connection_preflight_rejects_same_component():
    source = _port("same", "OUT", ControlPortDirection.OUTPUT, "bool")
    target = _port("same", "IN", ControlPortDirection.INPUT, "bool")

    valid, reason = LadderInteraction._validate_connection(
        None, source, target
    )

    assert valid is False
    assert "self-connections" in reason


class _CurrentReadModelApplication:
    def __init__(self, components):
        self._model = type("ControlReadModel", (), {"components": tuple(components)})()

    def read_control(self):
        return self._model


def _read_component(component_id, *, inputs=("IN",), outputs=("OUT",),
                    input_types=None, output_types=None):
    return type(
        "ControlComponent",
        (),
        {
            "component_id": component_id,
            "inputs": tuple(inputs),
            "outputs": tuple(outputs),
            "input_signal_types": dict(input_types or {"IN": "bool"}),
            "output_signal_types": dict(output_types or {"OUT": "bool"}),
        },
    )()


@pytest.mark.parametrize(
    ("components", "expected_fragment"),
    [
        ((_read_component("target"),), "source component"),
        ((_read_component("source"),), "target component"),
        (
            (
                _read_component("source", output_types={"OUT": "float"}),
                _read_component("target"),
            ),
            "source port contract changed",
        ),
        (
            (
                _read_component("source"),
                _read_component("target", input_types={"IN": "float"}),
            ),
            "target port contract changed",
        ),
        (
            (
                _read_component("source", outputs=()),
                _read_component("target"),
            ),
            "source port",
        ),
        (
            (
                _read_component("source"),
                _read_component("target", inputs=()),
            ),
            "target port",
        ),
    ],
)
def test_connection_commit_rejects_stale_component_or_port_snapshot(
    components, expected_fragment
):
    interaction = LadderInteraction.__new__(LadderInteraction)
    interaction._application = _CurrentReadModelApplication(components)
    source = _port("source", "OUT", ControlPortDirection.OUTPUT, "bool")
    target = _port("target", "IN", ControlPortDirection.INPUT, "bool")

    valid, reason = interaction._validate_current_connection(source, target)

    assert valid is False
    assert expected_fragment in reason


def test_connection_commit_accepts_snapshot_matching_current_read_model():
    interaction = LadderInteraction.__new__(LadderInteraction)
    interaction._application = _CurrentReadModelApplication(
        (_read_component("source"), _read_component("target"))
    )
    source = _port("source", "OUT", ControlPortDirection.OUTPUT, "bool")
    target = _port("target", "IN", ControlPortDirection.INPUT, "bool")

    valid, reason = interaction._validate_current_connection(source, target)

    assert valid is True
    assert reason == ""
