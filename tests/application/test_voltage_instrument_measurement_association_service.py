from pathlib import Path

import pytest

from core.application.project import ProjectContext
from core.application.services import voltage_instrument_measurement_association_service as service_module
from core.application.services.voltage_instrument_measurement_association_service import (
    VoltageInstrumentMeasurementAssociationService,
)
from core.network import Network


def _project_context():
    return ProjectContext(project_id="PROJECT-1", name="Test Project", path=Path("project.gridforge"))


def test_association_service_uses_separate_project_context_and_network(monkeypatch):
    network = Network()
    calls = []

    class RecordingResolver:
        def __init__(self, supplied_network):
            assert supplied_network is network

        def resolve(self, instrument_id):
            calls.append(instrument_id)
            return instrument_id

    monkeypatch.setattr(
        service_module,
        "VoltageInstrumentMeasurementAssociationResolver",
        RecordingResolver,
    )

    result = VoltageInstrumentMeasurementAssociationService().resolve(
        _project_context(), network, " VT-1 "
    )

    assert result == "VT-1"
    assert calls == ["VT-1"]


def test_association_service_rejects_missing_or_wrong_project_scope():
    service = VoltageInstrumentMeasurementAssociationService()
    network = Network()

    with pytest.raises(TypeError, match="ProjectContext"):
        service.resolve(object(), network, "VT-1")

    with pytest.raises(TypeError, match="Network"):
        service.resolve(_project_context(), object(), "VT-1")

    with pytest.raises(ValueError, match="instrument_id"):
        service.resolve(_project_context(), network, " ")


def test_resolve_all_returns_empty_tuple_for_project_without_voltage_instruments():
    result = VoltageInstrumentMeasurementAssociationService().resolve_all(
        _project_context(), Network()
    )

    assert result == ()
