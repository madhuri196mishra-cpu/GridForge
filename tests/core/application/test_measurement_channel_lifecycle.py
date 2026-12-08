from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.application.project import ProjectContext
from core.application.services.measurement_channel_service import MeasurementChannelService
from core.model import EndpointReference, EquipmentType, PT
from core.measurement.measurement_channel import MeasurementPhase
from core.network.network import Network


def _context(project_id: str) -> ProjectContext:
    return ProjectContext(project_id=project_id, name=project_id, path=None)


def test_active_measurement_registry_requires_positive_integer_generation():
    service = MeasurementChannelService()
    network = Network()

    for generation in (0, -1, True, 1.5, "2"):
        with pytest.raises(ValueError):
            service.activate(_context("project-invalid"), network, (), generation=generation)

    assert service.project_id is None
    assert service.network is None
    assert service.channels == {}


def test_failed_candidate_measurement_activation_preserves_live_registry():
    service = MeasurementChannelService()
    first_context = _context("project-first")
    first_network = Network()
    service.activate(first_context, first_network, (), generation=3)
    before = service.snapshot_state()

    with pytest.raises(ValueError):
        service.activate(
            _context("project-candidate"),
            Network(),
            ({"channel_id": "incomplete-definition"},),
            generation=4,
        )

    after = service.snapshot_state()
    assert after[0] is before[0]
    assert after[1] == before[1]
    assert after[2] == before[2]
    assert after[3] is before[3]
    assert after[4] is before[4]


def test_measurement_activation_rollback_restores_exact_previous_registry():
    service = MeasurementChannelService()
    first_context = _context("project-first")
    first_network = Network()
    service.activate(first_context, first_network, (), generation=7)
    before = service.snapshot_state()

    rollback = service.activate(
        _context("project-second"),
        Network(),
        (),
        generation=8,
    )
    assert service.project_id == "project-second"
    assert service.activation_generation == 8

    rollback()
    after = service.snapshot_state()
    assert after[0] is before[0]
    assert after[1] == before[1]
    assert after[2] == before[2]
    assert after[3] is before[3]
    assert after[4] is before[4]

    # Compensation is intentionally safe to repeat.
    rollback()
    assert service.snapshot_state()[4] is before[4]



def test_live_pt_source_withdrawal_is_rejected_before_sample_publication():
    service = MeasurementChannelService()
    context = _context("project-live-pt")
    network = Network()
    instrument = PT("VT-LIVE-WITHDRAWAL")
    network.add_potential_transformer(instrument)
    service.activate(context, network, (), generation=11)

    channel = SimpleNamespace(
        source=instrument,
        source_id=instrument.id,
        phase=MeasurementPhase.AN,
        source_terminal=EndpointReference.terminal(
            equipment_type=EquipmentType.PT,
            equipment_id=instrument.id,
            terminal_role="secondary_a",
        ),
        secondary_terminal=EndpointReference.terminal(
            equipment_type=EquipmentType.PT,
            equipment_id=instrument.id,
            terminal_role="secondary_b",
        ),
    )

    # The canonical Network membership check succeeds while the instrument is
    # registered; withdrawing it must invalidate the live measurement source.
    assert network.get_by_identity(instrument.id) is instrument
    network.remove_potential_transformer(instrument)

    with pytest.raises(PermissionError, match="no longer the canonical instrument"):
        service._validate_live_voltage_source(channel)


def test_legacy_pt_voltage_channel_definition_migrates_complementary_secondary_terminal(monkeypatch):
    from core.application.services import measurement_channel_service as service_module
    from core.measurement.measurement_channel import MeasurementSignalType

    network = Network()
    instrument = PT("PT-LEGACY-CHANNEL")
    network.add_potential_transformer(instrument)
    context = SimpleNamespace(project_id="PROJECT-LEGACY")

    def resolve_terminal(_context, reference):
        assert reference.equipment_id == instrument.id
        return getattr(instrument, reference.terminal_role)

    monkeypatch.setattr(service_module, "resolve_terminal_reference", resolve_terminal)
    selected = EndpointReference.terminal(
        equipment_type=EquipmentType.PT,
        equipment_id=instrument.id,
        terminal_role="secondary_a",
    )
    channel = MeasurementChannelService()._provision_definition(
        context,
        network,
        {
            "channel_id": "PT-LEGACY-VOLTAGE",
            "source": instrument.id,
            "source_terminal": dict(selected.to_mapping()),
            "signal_type": MeasurementSignalType.VOLTAGE.value,
            "phase": "AN",
            "unit": "V",
        },
    )

    assert channel.source_terminal.terminal_role == "secondary_a"
    assert channel.secondary_terminal is not None
    assert channel.secondary_terminal.equipment_id == instrument.id
    assert channel.secondary_terminal.terminal_role == "secondary_b"
