"""Source regressions for stale-safe Control action and signal bindings.

These tests exercise Inspector handlers with lightweight projections so that
identity re-resolution is covered without starting a Qt event loop.
"""

from types import SimpleNamespace

from ui.control.control_inspector import ControlInspector


class _Item:
    def __init__(self, text="", data=None):
        self._text = text
        self._data = data

    def text(self):
        return self._text

    def data(self, _role):
        return self._data


class _List:
    def __init__(self, item=None):
        self._item = item

    def currentItem(self):
        return self._item


class _Status:
    def __init__(self):
        self.value = ""

    def setText(self, value):
        self.value = value


class _Application:
    def __init__(self, component=None, elements=(), interlocks=(),
                 action_bindings=(), channels=(), mapping=None):
        self.component = component
        self.elements = tuple(elements)
        self.interlocks = tuple(interlocks)
        self.action_bindings = tuple(action_bindings)
        self.channels = tuple(channels)
        self.mapping = mapping
        self.commands = []

    def read_control(self):
        components = (self.component,) if self.component is not None else ()
        return SimpleNamespace(
            components=components,
            interlocks=self.interlocks,
            action_bindings=self.action_bindings,
        )

    def read_network(self):
        return SimpleNamespace(elements=self.elements)

    def read_measurement_channels(self):
        return self.channels

    @property
    def control_signal_mapping(self):
        return self.mapping

    def execute(self, command):
        self.commands.append(command)
        return SimpleNamespace(success=True)


def _component(*, outputs=("TRIP",), inputs=("PERMIT",),
               input_types=None):
    return SimpleNamespace(
        component_id="logic-1",
        component_type="logic",
        outputs=tuple(outputs),
        inputs=tuple(inputs),
        input_signal_types=dict(input_types or {"PERMIT": "bool"}),
        configuration={},
    )


def _equipment(object_id="breaker-1", element_type="breaker", attributes=None):
    return SimpleNamespace(
        object_id=object_id,
        element_type=element_type,
        attributes=dict(attributes or {}),
    )


def _inspector(application, *, output="TRIP", target="breaker:breaker-1",
               action="trip", interlock=None):
    inspector = SimpleNamespace(
        _selected_id="logic-1",
        _application=application,
        _outputs=_List(_Item(output)),
        _targets=_List(_Item(target)),
        _actions=_List(_Item(action)),
        _interlocks=_List(interlock),
        _signal_status=_Status(),
        _refresh_interlock_choices=lambda _model: None,
        _refresh_signal_mapping_lists=lambda *_args: None,
    )
    return inspector


def test_action_binding_rejects_removed_control_component_before_dispatch():
    application = _Application(component=None, elements=(_equipment(),))
    inspector = _inspector(application)

    ControlInspector._create_action_binding(inspector)

    assert application.commands == []
    assert "component no longer exists" in inspector._signal_status.value


def test_action_binding_rejects_stale_output_before_dispatch():
    application = _Application(
        component=_component(outputs=("START",)),
        elements=(_equipment(),),
    )
    inspector = _inspector(application, output="TRIP")

    ControlInspector._create_action_binding(inspector)

    assert application.commands == []
    assert "output is stale" in inspector._signal_status.value


def test_action_binding_rejects_replaced_equipment_target_before_dispatch():
    application = _Application(
        component=_component(),
        elements=(_equipment(object_id="replacement-breaker"),),
    )
    inspector = _inspector(application, target="breaker:breaker-1")

    ControlInspector._create_action_binding(inspector)

    assert application.commands == []
    assert "target no longer exists" in inspector._signal_status.value


def test_action_binding_rejects_action_not_supported_by_current_equipment_type():
    application = _Application(
        component=_component(),
        elements=(_equipment(element_type="motor"),),
    )
    inspector = _inspector(
        application, target="motor:breaker-1", action="trip",
    )

    ControlInspector._create_action_binding(inspector)

    assert application.commands == []
    assert "not supported" in inspector._signal_status.value


def test_action_binding_rejects_stale_interlock_identity_before_dispatch():
    application = _Application(
        component=_component(),
        elements=(_equipment(),),
        interlocks=(),
    )
    inspector = _inspector(
        application, interlock=_Item(data="removed-interlock"),
    )

    ControlInspector._create_action_binding(inspector)

    assert application.commands == []
    assert "interlock is stale" in inspector._signal_status.value


def test_action_binding_dispatches_current_source_target_action_identity():
    application = _Application(
        component=_component(),
        elements=(_equipment(),),
    )
    inspector = _inspector(application)

    ControlInspector._create_action_binding(inspector)

    assert len(application.commands) == 1
    command = application.commands[0]
    assert command.command_type == "control.add_action_binding"
    binding = command.payload["binding"]
    assert binding["source_component"] == "logic-1"
    assert binding["source_output"] == "TRIP"
    assert binding["target_equipment_id"] == "breaker-1"
    assert binding["target_equipment_type"] == "breaker"
    assert binding["action_type"] == "trip"
    assert binding["interlock_id"] is None


def _mapping_inspector(application, *, input_type="bool", source_domain="measurement",
                       source_type="instrument", source_id="channel-1",
                       signal_name="IA", expected_types=("VOLTAGE",),
                       expected_phases=("A",), accepted_units=("V",),
                       action_id="action-1"):
    source = _Item(data=(
        source_domain, source_type, source_id, signal_name,
        expected_types, expected_phases, accepted_units,
    ))
    destination = _Item(data=("logic-1", "PERMIT", input_type))
    action = _Item(data=action_id)
    return SimpleNamespace(
        _signal_sources=_List(source),
        _signal_inputs=_List(destination),
        _signal_actions=_List(action),
        _signal_status=_Status(),
        _application=application,
        _selected_id="logic-1",
        _refresh_signal_mapping_lists=lambda *_args: None,
    )


def _action_binding():
    return SimpleNamespace(
        control_id="action-1",
        source_component_id="logic-1",
        target_type="breaker",
        target_id="breaker-1",
        action="trip",
    )


def test_signal_mapping_rejects_changed_control_input_type_before_dispatch():
    application = _Application(
        component=_component(input_types={"PERMIT": "float"}),
        elements=(_equipment(),),
        action_bindings=(_action_binding(),),
    )
    inspector = _mapping_inspector(application, input_type="bool")

    ControlInspector._add_signal_binding(inspector)

    assert application.commands == []
    assert "input type changed" in inspector._signal_status.value


def test_signal_mapping_rejects_removed_action_binding_before_dispatch():
    application = _Application(
        component=_component(),
        elements=(_equipment(),),
        action_bindings=(),
    )
    inspector = _mapping_inspector(application)

    ControlInspector._add_signal_binding(inspector)

    assert application.commands == []
    assert "no longer belongs" in inspector._signal_status.value


def test_signal_mapping_rejects_changed_measurement_channel_contract_before_dispatch():
    channel = SimpleNamespace(
        channel_id="channel-1",
        signal_type="CURRENT",
        phase="A",
        unit="A",
    )
    application = _Application(
        component=_component(),
        elements=(_equipment(),),
        action_bindings=(_action_binding(),),
        channels=(channel,),
    )
    inspector = _mapping_inspector(application)

    ControlInspector._add_signal_binding(inspector)

    assert application.commands == []
    assert "signal type, phase or unit changed" in inspector._signal_status.value



def _mapping_types():
    from core.application.control_signal_mapping import (
        ControlSignalBinding, ControlSignalDestination, ControlSignalMapping,
        ControlSignalSource,
    )
    return ControlSignalBinding, ControlSignalDestination, ControlSignalMapping, ControlSignalSource


def _existing_mapping(*, control_id="action-1", source_id="channel-old"):
    Binding, Destination, Mapping, Source = _mapping_types()
    return Mapping(bindings=(Binding(
        source=Source(
            domain="measurement", element_type="instrument", object_id=source_id,
            signal="IA", expected_type=float,
        ),
        destination=Destination(
            control_id=control_id, component_id="logic-1", input_name="PERMIT",
            expected_signal_types=("VOLTAGE",), expected_phases=("A",), accepted_units=("V",),
        ),
    ),))


def test_signal_mapping_replacement_reports_exact_destination_and_action():
    application = _Application(
        component=_component(),
        elements=(_equipment(),),
        action_bindings=(_action_binding(),),
        mapping=_existing_mapping(source_id="channel-old"),
    )
    inspector = _mapping_inspector(application)

    ControlInspector._add_signal_binding(inspector)

    assert len(application.commands) == 1
    assert "Replaced the existing source mapping for logic-1.PERMIT" in inspector._signal_status.value
    assert "action action-1" in inspector._signal_status.value


def test_signal_mapping_exact_duplicate_is_idempotent():
    Binding, Destination, Mapping, Source = _mapping_types()
    exact = Mapping(bindings=(Binding(
        source=Source(
            domain="measurement", element_type="instrument", object_id="channel-1",
            signal="IA", expected_type=bool,
        ),
        destination=Destination(
            control_id="action-1", component_id="logic-1", input_name="PERMIT",
            expected_signal_types=("VOLTAGE",), expected_phases=("A",), accepted_units=("V",),
        ),
    ),))
    application = _Application(
        component=_component(),
        elements=(_equipment(),),
        action_bindings=(_action_binding(),),
        mapping=exact,
    )
    inspector = _mapping_inspector(application)

    ControlInspector._add_signal_binding(inspector)

    assert application.commands == []
    assert "exact engineering signal mapping" in inspector._signal_status.value


def test_signal_mapping_replacement_preserves_required_old_interlock_dependency():
    old_action = SimpleNamespace(
        control_id="action-old", source_component_id="logic-1",
        target_type="breaker", target_id="breaker-1", action="trip",
        interlock_id="interlock-old",
    )
    interlock = SimpleNamespace(
        interlock_id="interlock-old", required_inputs=("PERMIT",),
    )
    application = _Application(
        component=_component(),
        elements=(_equipment(),),
        interlocks=(interlock,),
        action_bindings=(old_action, _action_binding()),
        mapping=_existing_mapping(control_id="action-old"),
    )
    inspector = _mapping_inspector(application, action_id="action-1")

    ControlInspector._add_signal_binding(inspector)

    assert application.commands == []
    assert "required by interlock interlock-old" in inspector._signal_status.value
    assert "Reconfigure that interlock" in inspector._signal_status.value


def test_signal_mapping_replacement_rejects_missing_previous_action_identity():
    application = _Application(
        component=_component(),
        elements=(_equipment(),),
        action_bindings=(_action_binding(),),
        mapping=_existing_mapping(control_id="removed-action"),
    )
    inspector = _mapping_inspector(application)

    ControlInspector._add_signal_binding(inspector)

    assert application.commands == []
    assert "previous action binding removed-action is stale" in inspector._signal_status.value


def test_signal_mapping_replacement_rejects_missing_previous_interlock_identity():
    previous_action = SimpleNamespace(
        control_id="action-old", source_component_id="logic-1",
        target_type="breaker", target_id="breaker-1", action="trip",
        interlock_id="removed-interlock",
    )
    application = _Application(
        component=_component(),
        elements=(_equipment(),),
        action_bindings=(previous_action, _action_binding()),
        interlocks=(),
        mapping=_existing_mapping(control_id="action-old"),
    )
    inspector = _mapping_inspector(application)

    ControlInspector._add_signal_binding(inspector)

    assert application.commands == []
    assert "interlock removed-interlock on previous action action-old is stale" in inspector._signal_status.value
