from __future__ import annotations

from core.control.component_capabilities import CONTROL_COMPONENT_CAPABILITIES
from core.control.logic.engine import LogicConnectionError, LogicEngine
from ui.control.ladder.ladder_interaction import LadderInteraction
from ui.items.control_items import ControlPortDirection, ControlPortPresentation


def _presentation(component_id, signal, direction):
    return ControlPortPresentation(
        component_id=component_id,
        port_name=signal.name,
        direction=direction,
        signal_type=signal.value_type.__name__,
        scene_position=(0.0, 0.0),
    )


def test_ui_typed_port_preflight_matches_core_for_every_component_family_port_pair():
    checked_pairs = 0

    for source_capability in CONTROL_COMPONENT_CAPABILITIES.values():
        source_id = f"source-{source_capability.component_type}"
        source_component = source_capability.create(
            source_id, source_capability.probe_configuration,
        )
        source_outputs = tuple(source_component.output_definition())

        for target_capability in CONTROL_COMPONENT_CAPABILITIES.values():
            target_id = f"target-{target_capability.component_type}"
            target_component = target_capability.create(
                target_id, target_capability.probe_configuration,
            )
            target_inputs = tuple(target_component.input_definition())

            for source_signal in source_outputs:
                for target_signal in target_inputs:
                    source_port = _presentation(
                        source_id, source_signal, ControlPortDirection.OUTPUT,
                    )
                    target_port = _presentation(
                        target_id, target_signal, ControlPortDirection.INPUT,
                    )
                    ui_valid, _reason = LadderInteraction._validate_connection(
                        None, source_port, target_port,
                    )

                    engine = LogicEngine([source_component, target_component])
                    try:
                        engine.connect(
                            source_component=source_id,
                            source_output=source_signal.name,
                            target_component=target_id,
                            target_input=target_signal.name,
                        )
                    except LogicConnectionError:
                        core_valid = False
                    else:
                        core_valid = True

                    assert ui_valid is core_valid, (
                        f"UI/Core port contract mismatch: "
                        f"{source_capability.component_type}.{source_signal.name}"
                        f" ({source_signal.value_type.__name__}) -> "
                        f"{target_capability.component_type}.{target_signal.name}"
                        f" ({target_signal.value_type.__name__})"
                    )
                    checked_pairs += 1

    assert checked_pairs > 0
