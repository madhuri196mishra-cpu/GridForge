from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.application.services.acquisition_profile_registry import (
    AcquisitionProfileRegistry, AcquisitionProfileRegistryError,
)
from core.measurement.measurement_channel import MeasurementSignalType
from core.model.temperature_sensor import RTD, RTDWiringConfiguration, Thermocouple, ThermocoupleType


class _Network:
    def __init__(self, *equipment):
        self._items = {item.id: item for item in equipment}

    def get_by_identity(self, identity):
        return self._items[identity]


def _analog_profile():
    return {
        "profile_id": "AP-01",
        "profile_kind": "ANALOG",
        "source_id": "AI-01",
        "channel_id": "CH-01",
        "configuration": {
            "kind": "4-20mA",
            "signal_type": "CUSTOM",
            "raw_unit": "mA",
            "engineering_unit": "bar",
            "raw_min": 4.0,
            "raw_max": 20.0,
            "engineering_min": 0.0,
            "engineering_max": 16.0,
        },
    }


def test_registry_activates_typed_analog_profile_and_snapshots():
    registry = AcquisitionProfileRegistry()
    channel = SimpleNamespace(signal_type=MeasurementSignalType.CUSTOM, unit="bar")
    registry.activate(
        project_id="P-01", profiles=[_analog_profile()],
        network=_Network(), channels={"CH-01": channel},
    )
    profile = registry.require("AP-01")
    assert profile.configuration.input_id == "AI-01"
    assert profile.configuration.raw_min == 4.0
    snapshot = registry.snapshot_state()
    registry.deactivate()
    assert registry.profiles == {}
    registry.restore_state(snapshot)
    assert registry.require("AP-01") == profile


def test_registry_rejects_analog_channel_mismatch():
    registry = AcquisitionProfileRegistry()
    channel = SimpleNamespace(signal_type=MeasurementSignalType.CURRENT, unit="A")
    with pytest.raises(AcquisitionProfileRegistryError, match="signal type"):
        registry.activate(
            project_id="P-01", profiles=[_analog_profile()],
            network=_Network(), channels={"CH-01": channel},
        )
    assert registry.profiles == {}


def test_registry_requires_matching_core_rtd_identity_and_wiring():
    sensor = RTD("RTD-01", wiring_configuration=RTDWiringConfiguration.THREE_WIRE)
    profile = {
        "profile_id": "RTDP-01", "profile_kind": "RTD",
        "source_id": "RTD-01", "channel_id": "TEMP-01",
        "configuration": {
            "wiring": "3_WIRE", "nominal_resistance_ohm": 100.0,
            "coefficient_a": 0.0039083, "coefficient_b": -0.0000005775,
            "coefficient_c": 0.0, "lead_resistance_correction_ohm": 0.1,
        },
    }
    channel = SimpleNamespace(signal_type=MeasurementSignalType.TEMPERATURE, unit="degC")
    registry = AcquisitionProfileRegistry()
    registry.activate(project_id="P-01", profiles=[profile], network=_Network(sensor), channels={"TEMP-01": channel})
    assert registry.require("RTDP-01").configuration.sensor_id == sensor.id

    invalid = {**profile, "configuration": {**profile["configuration"], "wiring": "2_WIRE"}}
    with pytest.raises(AcquisitionProfileRegistryError, match="does not match Core sensor"):
        registry.activate(project_id="P-02", profiles=[invalid], network=_Network(sensor), channels={"TEMP-01": channel})
    assert registry.project_id == "P-01"


def test_registry_rejects_wrong_physical_thermocouple_type():
    sensor = Thermocouple("TC-01", thermocouple_type=ThermocoupleType.K)
    profile = {
        "profile_id": "TCP-01", "profile_kind": "THERMOCOUPLE",
        "source_id": "TC-01", "channel_id": "TEMP-01",
        "configuration": {
            "thermocouple_type": "J",
            "emf_to_temperature_coefficients": [0.0, 1.0],
            "temperature_to_emf_coefficients": [0.0, 1.0],
        },
    }
    channel = SimpleNamespace(signal_type=MeasurementSignalType.TEMPERATURE, unit="degC")
    with pytest.raises(AcquisitionProfileRegistryError, match="does not match Core sensor"):
        AcquisitionProfileRegistry().activate(
            project_id="P-01", profiles=[profile], network=_Network(sensor), channels={"TEMP-01": channel}
        )


def test_core_temperature_sensors_are_network_members_and_round_trip():
    from core.network import Network
    from core.persistence.network_serializer import deserialize_network, serialize_network

    network = Network()
    rtd = RTD("RTD-PERSIST", wiring_configuration=RTDWiringConfiguration.FOUR_WIRE)
    thermocouple = Thermocouple("TC-PERSIST", thermocouple_type=ThermocoupleType.K)
    network.add_rtd(rtd)
    network.add_thermocouple(thermocouple)
    payload = serialize_network(network)
    restored = deserialize_network(payload)
    assert restored.get_by_identity("RTD-PERSIST").wiring_configuration is RTDWiringConfiguration.FOUR_WIRE
    assert restored.get_by_identity("TC-PERSIST").thermocouple_type is ThermocoupleType.K
    assert len(restored.rtds) == 1
    assert len(restored.thermocouples) == 1


def test_registry_upsert_and_remove_keep_declarative_inventory_in_sync():
    registry = AcquisitionProfileRegistry()
    channel = SimpleNamespace(signal_type=MeasurementSignalType.CUSTOM, unit="bar")
    network = _Network()
    registry.activate(
        project_id="P-01", profiles=[_analog_profile()],
        network=network, channels={"CH-01": channel},
    )
    replacement = _analog_profile()
    replacement["configuration"] = {
        **replacement["configuration"],
        "engineering_min": 1.0,
        "engineering_max": 21.0,
    }
    registered = registry.upsert_profile(
        replacement, network=network, channels={"CH-01": channel},
    )
    assert registered.configuration.engineering_min == 1.0
    assert registry.serialize_definitions()[0]["configuration"]["engineering_min"] == 1.0

    registry.remove_profile("AP-01", network=network, channels={"CH-01": channel})
    assert registry.profiles == {}
    assert registry.serialize_definitions() == ()


def test_registry_failed_upsert_preserves_active_profile_and_definitions():
    registry = AcquisitionProfileRegistry()
    channel = SimpleNamespace(signal_type=MeasurementSignalType.CUSTOM, unit="bar")
    network = _Network()
    registry.activate(
        project_id="P-01", profiles=[_analog_profile()],
        network=network, channels={"CH-01": channel},
    )
    before = registry.serialize_definitions()
    invalid = _analog_profile()
    invalid["configuration"] = {**invalid["configuration"], "engineering_unit": "psi"}
    with pytest.raises(AcquisitionProfileRegistryError, match="unit"):
        registry.upsert_profile(invalid, network=network, channels={"CH-01": channel})
    assert registry.serialize_definitions() == before
    assert registry.require("AP-01").configuration.engineering_unit == "bar"


def test_registry_profile_authoring_requires_an_active_project():
    registry = AcquisitionProfileRegistry()
    with pytest.raises(AcquisitionProfileRegistryError, match="No active project"):
        registry.upsert_profile(_analog_profile(), network=_Network(), channels={})
