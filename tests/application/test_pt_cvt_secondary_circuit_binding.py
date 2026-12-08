from types import SimpleNamespace

import pytest

from core.application.services.measurement_channel_service import MeasurementChannelService


def _channel():
    return SimpleNamespace(
        id="VOLT-CH-1",
        source_id="VT-1",
        source=SimpleNamespace(element_type="PT"),
        phase=SimpleNamespace(value="A"),
        source_terminal=SimpleNamespace(
            equipment_id="VT-1", terminal_role="secondary_a"
        ),
        secondary_terminal=SimpleNamespace(
            equipment_id="VT-1", terminal_role="secondary_b"
        ),
    )


def _circuit(*, state="IN_SERVICE", phase="A", transformer_id="VT-1",
             transformer_kind="PT", first_role="secondary_a", second_role="secondary_b"):
    return SimpleNamespace(
        id="VT-1-SEC-A",
        transformer_id=transformer_id,
        transformer_kind=SimpleNamespace(value=transformer_kind),
        phase=phase,
        state=SimpleNamespace(value=state),
        secondary_a_terminal=SimpleNamespace(
            equipment_id="VT-1", terminal_role=first_role
        ),
        secondary_b_terminal=SimpleNamespace(
            equipment_id="VT-1", terminal_role=second_role
        ),
    )


def test_voltage_channel_requires_one_matching_in_service_physical_circuit():
    service = MeasurementChannelService()
    channel = _channel()
    circuit = _circuit()
    service.bind_instrumentation_wiring_provider(
        lambda: SimpleNamespace(voltage_transformer_secondary_circuits=(circuit,))
    )

    assert service._require_voltage_secondary_circuit(channel) is circuit


@pytest.mark.parametrize(
    "channel_source_role,channel_return_role",
    [
        ("secondary_b", "secondary_a"),
        ("secondary_a", "secondary_b"),
    ],
)
def test_voltage_channel_requires_ordered_secondary_polarity_pair(
    channel_source_role, channel_return_role
):
    service = MeasurementChannelService()
    channel = _channel()
    channel.source_terminal.terminal_role = channel_source_role
    channel.secondary_terminal.terminal_role = channel_return_role
    circuit = _circuit()
    service.bind_instrumentation_wiring_provider(
        lambda: SimpleNamespace(voltage_transformer_secondary_circuits=(circuit,))
    )

    if channel_source_role == "secondary_a":
        assert service._require_voltage_secondary_circuit(channel) is circuit
    else:
        with pytest.raises(ValueError, match="terminal pair"):
            service._require_voltage_secondary_circuit(channel)


def test_voltage_channel_rejects_secondary_circuit_terminals_owned_by_another_instrument():
    service = MeasurementChannelService()
    channel = _channel()
    circuit = _circuit()
    circuit.secondary_a_terminal.equipment_id = "OTHER-VT"
    service.bind_instrumentation_wiring_provider(
        lambda: SimpleNamespace(voltage_transformer_secondary_circuits=(circuit,))
    )

    with pytest.raises(ValueError, match="terminal pair"):
        service._require_voltage_secondary_circuit(channel)


def test_cvt_voltage_channel_requires_ordered_x1_x2_secondary_pair():
    service = MeasurementChannelService()
    channel = _channel()
    channel.source.element_type = "CVT"
    channel.source_terminal.terminal_role = "X1"
    channel.secondary_terminal.terminal_role = "X2"
    circuit = _circuit(
        transformer_kind="CVT",
        first_role="X1",
        second_role="X2",
    )
    service.bind_instrumentation_wiring_provider(
        lambda: SimpleNamespace(voltage_transformer_secondary_circuits=(circuit,))
    )

    assert service._require_voltage_secondary_circuit(channel) is circuit


def test_cvt_voltage_channel_rejects_reversed_x1_x2_secondary_pair():
    service = MeasurementChannelService()
    channel = _channel()
    channel.source.element_type = "CVT"
    channel.source_terminal.terminal_role = "X2"
    channel.secondary_terminal.terminal_role = "X1"
    circuit = _circuit(
        transformer_kind="CVT",
        first_role="X1",
        second_role="X2",
    )
    service.bind_instrumentation_wiring_provider(
        lambda: SimpleNamespace(voltage_transformer_secondary_circuits=(circuit,))
    )

    with pytest.raises(ValueError, match="terminal pair"):
        service._require_voltage_secondary_circuit(channel)


@pytest.mark.parametrize(
    "circuits",
    [
        (),
        (_circuit(state="OUT_OF_SERVICE"),),
        (_circuit(phase="B"),),
        (_circuit(first_role="secondary_a", second_role="secondary_a"),),
        (_circuit(), _circuit()),
    ],
)
def test_voltage_channel_rejects_missing_ambiguous_or_incompatible_physical_circuit(circuits):
    service = MeasurementChannelService()
    service.bind_instrumentation_wiring_provider(
        lambda: SimpleNamespace(voltage_transformer_secondary_circuits=circuits)
    )

    with pytest.raises(ValueError):
        service._require_voltage_secondary_circuit(_channel())


def test_wiring_inventory_cannot_orphan_an_existing_voltage_channel():
    service = MeasurementChannelService()
    channel = _channel()
    service._channels = {channel.id: channel}

    with pytest.raises(ValueError, match="requires exactly one physical secondary circuit"):
        service.validate_instrumentation_wiring_inventory(
            SimpleNamespace(voltage_transformer_secondary_circuits=())
        )


def test_wiring_inventory_accepts_the_channel_matching_in_service_circuit():
    service = MeasurementChannelService()
    channel = _channel()
    service._channels = {channel.id: channel}

    service.validate_instrumentation_wiring_inventory(
        SimpleNamespace(voltage_transformer_secondary_circuits=(_circuit(),))
    )


def test_wiring_inventory_rejects_reversed_secondary_polarity_pair():
    service = MeasurementChannelService()
    channel = _channel()
    service._channels = {channel.id: channel}
    reversed_circuit = _circuit(
        first_role="secondary_b",
        second_role="secondary_a",
    )

    with pytest.raises(ValueError, match="terminal pair does not match"):
        service.validate_instrumentation_wiring_inventory(
            SimpleNamespace(voltage_transformer_secondary_circuits=(reversed_circuit,))
        )


def test_wiring_inventory_rejects_duplicate_matching_secondary_circuits():
    service = MeasurementChannelService()
    channel = _channel()
    service._channels = {channel.id: channel}
    circuit = _circuit()

    with pytest.raises(ValueError, match="exactly one"):
        service.validate_instrumentation_wiring_inventory(
            SimpleNamespace(voltage_transformer_secondary_circuits=(circuit, circuit))
        )


def test_wiring_inventory_rejects_matching_isolated_duplicate_even_when_active_circuit_exists():
    service = MeasurementChannelService()
    channel = _channel()
    service._channels = {channel.id: channel}

    with pytest.raises(ValueError, match="requires exactly one physical secondary circuit"):
        service.validate_instrumentation_wiring_inventory(
            SimpleNamespace(
                voltage_transformer_secondary_circuits=(
                    _circuit(state="IN_SERVICE"),
                    _circuit(state="ISOLATED"),
                )
            )
        )


def test_live_voltage_sample_validation_rechecks_physical_secondary_inventory(monkeypatch):
    from core.application.services import measurement_channel_service as module

    from core.model.endpoint_reference import EndpointReference, EquipmentType

    channel = _channel()
    source = channel.source
    channel.source_terminal = EndpointReference.terminal(
        equipment_type=EquipmentType.PT,
        equipment_id="VT-1",
        terminal_role="secondary_a",
    )
    channel.secondary_terminal = EndpointReference.terminal(
        equipment_type=EquipmentType.PT,
        equipment_id="VT-1",
        terminal_role="secondary_b",
    )
    service = MeasurementChannelService()

    class _FakeNetwork:
        def get_by_identity(self, source_id):
            return source if source_id == "VT-1" else None

    service._network = _FakeNetwork()
    service.bind_instrumentation_wiring_provider(
        lambda: SimpleNamespace(voltage_transformer_secondary_circuits=())
    )

    class _AssociationResolver:
        def __init__(self, network):
            self.network = network

        def resolve(self, resolved_source):
            assert resolved_source is source
            return SimpleNamespace(in_service=True)

    monkeypatch.setattr(module, "Network", _FakeNetwork)
    monkeypatch.setattr(
        module, "VoltageInstrumentMeasurementAssociationResolver", _AssociationResolver
    )
    monkeypatch.setattr(module, "_validate_voltage_phase_binding", lambda association, phase: None)

    with pytest.raises(PermissionError, match="requires exactly one physical secondary circuit"):
        service._validate_live_voltage_source(channel)
