"""Transactional Application lifecycle for physical temperature sensors.

Sensor identity and terminals remain Core-owned. Acquisition, calibration and
TemperatureInstrument inventory remain separate Application capabilities.
"""
from __future__ import annotations

from core.application.errors import DomainError
from core.application.results import ApplicationResult
from core.application.services._model_service_support import ModelServiceSupport
from core.application.transaction import Transaction
from core.model.bus import Bus
from core.model.temperature_sensor import RTD, Thermocouple, RTDWiringConfiguration, ThermocoupleType
from core.model.terminal import Terminal
from core.network.network import Network


class TemperatureSensorModelService(ModelServiceSupport):
    """Own create/update/delete use cases for RTD and Thermocouple Core objects."""

    def __init__(self, network: Network) -> None:
        if not isinstance(network, Network):
            raise TypeError("network must be a Network.")
        self._network = network

    @property
    def network(self) -> Network:
        return self._network

    def create_rtd(
        self, *, rtd_id: str, name: str = "",
        wiring_configuration: RTDWiringConfiguration | str = RTDWiringConfiguration.THREE_WIRE,
        in_service: bool = True, endpoints: dict[str, Bus | Terminal] | None = None,
        equipment_incarnation_id: str | None | object = ..., transaction: Transaction,
    ) -> ApplicationResult[RTD]:
        self._require_transaction(transaction)
        self._require_id(rtd_id, "rtd_id")
        resolved = dict(endpoints or {})
        for role, endpoint in resolved.items():
            self._validate_endpoint(endpoint, f"endpoints[{role!r}]")
        self._ensure_not_exists("rtd", rtd_id, "RTD")
        sensor = RTD(
            id=rtd_id, name=name, wiring_configuration=wiring_configuration,
            in_service=in_service, endpoints=resolved,
            equipment_incarnation_id=equipment_incarnation_id,
        )
        self._network.add_rtd(sensor)
        transaction.record_undo(lambda sensor=sensor: self._network.remove_rtd(sensor))
        return self._success(sensor, "rtd", rtd_id, f"RTD created: {rtd_id}")

    def update_rtd(
        self, *, rtd_id: str, name: str | None = None,
        in_service: bool | None = None, transaction: Transaction,
    ) -> ApplicationResult[RTD]:
        self._require_transaction(transaction)
        self._require_id(rtd_id, "rtd_id")
        sensor = self._get_required("rtd", rtd_id, "RTD")
        self._require_type(sensor, RTD, rtd_id, "RTD")
        if name is None and in_service is None:
            raise DomainError(code="NO_RTD_UPDATE", message="Specify name or in_service for an RTD update.", details={"rtd_id": rtd_id})
        old_name, old_service = sensor.name, sensor.in_service
        try:
            if name is not None:
                sensor.name = name.strip() if isinstance(name, str) else name
            if in_service is not None:
                sensor.in_service = in_service
            sensor.validate()
        except Exception:
            sensor.name, sensor.in_service = old_name, old_service
            raise
        def restore() -> None:
            sensor.name, sensor.in_service = old_name, old_service
            sensor.validate()
        transaction.record_undo(restore)
        return self._success(sensor, "rtd", rtd_id, f"RTD updated: {rtd_id}")

    def delete_rtd(self, *, rtd_id: str, transaction: Transaction) -> ApplicationResult[RTD]:
        self._require_transaction(transaction)
        self._require_id(rtd_id, "rtd_id")
        sensor = self._get_required("rtd", rtd_id, "RTD")
        self._require_type(sensor, RTD, rtd_id, "RTD")
        self._network.remove_rtd(sensor)
        transaction.record_undo(lambda sensor=sensor: self._network.add_rtd(sensor))
        return self._success(sensor, "rtd", rtd_id, f"RTD deleted: {rtd_id}")

    def create_thermocouple(
        self, *, thermocouple_id: str, name: str = "",
        thermocouple_type: ThermocoupleType | str = ThermocoupleType.K,
        in_service: bool = True, positive_endpoint: Bus | Terminal | None = None,
        negative_endpoint: Bus | Terminal | None = None,
        equipment_incarnation_id: str | None | object = ..., transaction: Transaction,
    ) -> ApplicationResult[Thermocouple]:
        self._require_transaction(transaction)
        self._require_id(thermocouple_id, "thermocouple_id")
        for field, endpoint in (("positive_endpoint", positive_endpoint), ("negative_endpoint", negative_endpoint)):
            if endpoint is not None:
                self._validate_endpoint(endpoint, field)
        self._ensure_not_exists("thermocouple", thermocouple_id, "Thermocouple")
        sensor = Thermocouple(
            id=thermocouple_id, name=name, thermocouple_type=thermocouple_type,
            in_service=in_service, positive_endpoint=positive_endpoint,
            negative_endpoint=negative_endpoint,
            equipment_incarnation_id=equipment_incarnation_id,
        )
        self._network.add_thermocouple(sensor)
        transaction.record_undo(lambda sensor=sensor: self._network.remove_thermocouple(sensor))
        return self._success(sensor, "thermocouple", thermocouple_id, f"Thermocouple created: {thermocouple_id}")

    def update_thermocouple(
        self, *, thermocouple_id: str, name: str | None = None,
        in_service: bool | None = None, transaction: Transaction,
    ) -> ApplicationResult[Thermocouple]:
        self._require_transaction(transaction)
        self._require_id(thermocouple_id, "thermocouple_id")
        sensor = self._get_required("thermocouple", thermocouple_id, "Thermocouple")
        self._require_type(sensor, Thermocouple, thermocouple_id, "Thermocouple")
        if name is None and in_service is None:
            raise DomainError(code="NO_THERMOCOUPLE_UPDATE", message="Specify name or in_service for a Thermocouple update.", details={"thermocouple_id": thermocouple_id})
        old_name, old_service = sensor.name, sensor.in_service
        try:
            if name is not None:
                sensor.name = name.strip() if isinstance(name, str) else name
            if in_service is not None:
                sensor.in_service = in_service
            sensor.validate()
        except Exception:
            sensor.name, sensor.in_service = old_name, old_service
            raise
        def restore() -> None:
            sensor.name, sensor.in_service = old_name, old_service
            sensor.validate()
        transaction.record_undo(restore)
        return self._success(sensor, "thermocouple", thermocouple_id, f"Thermocouple updated: {thermocouple_id}")

    def delete_thermocouple(self, *, thermocouple_id: str, transaction: Transaction) -> ApplicationResult[Thermocouple]:
        self._require_transaction(transaction)
        self._require_id(thermocouple_id, "thermocouple_id")
        sensor = self._get_required("thermocouple", thermocouple_id, "Thermocouple")
        self._require_type(sensor, Thermocouple, thermocouple_id, "Thermocouple")
        self._network.remove_thermocouple(sensor)
        transaction.record_undo(lambda sensor=sensor: self._network.add_thermocouple(sensor))
        return self._success(sensor, "thermocouple", thermocouple_id, f"Thermocouple deleted: {thermocouple_id}")


__all__ = ["TemperatureSensorModelService"]
