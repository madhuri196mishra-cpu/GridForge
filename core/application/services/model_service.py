"""Thin Application compatibility facade over domain-specific model services."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Callable

from core.application.results import ApplicationResult
from core.application.services._model_service_support import ModelServiceSupport
from core.application.services.battery_model_service import BatteryModelService
from core.application.services.branch_model_service import BranchModelService
from core.application.services.bus_model_service import BusModelService
from core.application.services.cable_model_service import CableModelService
from core.application.services.generator_model_service import GeneratorModelService
from core.application.services.grid_model_service import GridModelService
from core.application.services.line_model_service import LineModelService
from core.application.services.load_model_service import LoadModelService
from core.application.services.measurement_model_service import MeasurementModelService
from core.application.services.motor_model_service import MotorModelService
from core.application.services.pt_model_service import PTModelService
from core.application.services.reactor_model_service import ReactorModelService
from core.application.services.shunt_model_service import ShuntModelService
from core.application.services.solar_model_service import SolarModelService
from core.application.services.synchronous_machine_model_service import SynchronousMachineModelService
from core.application.services.switching_model_service import SwitchingModelService
from core.application.services.transformer_model_service import TransformerModelService
from core.application.services.temperature_sensor_model_service import TemperatureSensorModelService
from core.application.transaction import Transaction
from core.model.breaker import Breaker
from core.model.breaker import Breaker
from core.model.bus import Bus
from core.model.terminal import Terminal
from core.network.network import Network


class ModelService(ModelServiceSupport):
    """Compatibility facade; all mutation logic remains in domain services."""

    def __init__(
        self,
        network: Network,
        *,
        breaker_close_authorizer: Callable[[Breaker, str], bool] | None = None,
    ) -> None:
        if not isinstance(network, Network): raise TypeError("network must be a Network.")
        self._network = network
        self._bus_service = BusModelService(network)
        self._grid_service = GridModelService(network)
        self._generator_service = GeneratorModelService(network)
        self._synchronous_machine_service = SynchronousMachineModelService(network)
        self._load_service = LoadModelService(network)
        self._motor_service = MotorModelService(network)
        self._shunt_service = ShuntModelService(network)
        self._reactor_service = ReactorModelService(network)
        self._solar_service = SolarModelService(network)
        self._line_service = LineModelService(network)
        self._transformer_service = TransformerModelService(network)
        self._cable_service = CableModelService(network)
        self._branch_model_service = BranchModelService(network)
        self._switching_service = SwitchingModelService(
            network,
            breaker_close_authorizer=breaker_close_authorizer,
        )
        self._measurement_service = MeasurementModelService(network)
        self._pt_service = PTModelService(network)
        self._battery_service = BatteryModelService(network)
        self._temperature_sensor_service = TemperatureSensorModelService(network)

    @property
    def bus_service(self): return self._bus_service
    @property
    def grid_service(self): return self._grid_service
    @property
    def generator_service(self): return self._generator_service
    @property
    def synchronous_machine_service(self): return self._synchronous_machine_service
    @property
    def load_service(self): return self._load_service
    @property
    def motor_service(self): return self._motor_service
    @property
    def shunt_service(self): return self._shunt_service
    @property
    def reactor_service(self): return self._reactor_service
    @property
    def solar_service(self): return self._solar_service
    @property
    def measurement_service(self): return self._measurement_service
    @property
    def pt_service(self): return self._pt_service
    @property
    def battery_service(self): return self._battery_service
    @property
    def temperature_sensor_service(self): return self._temperature_sensor_service
    @property
    def line_service(self): return self._line_service
    @property
    def transformer_service(self): return self._transformer_service
    @property
    def cable_service(self): return self._cable_service
    @property
    def switching_service(self): return self._switching_service

    def create_bus(self, **kwargs): return self._bus_service.create_bus(**kwargs)
    def update_bus(self, **kwargs): return self._bus_service.update_bus(**kwargs)
    def delete_bus(self, **kwargs): return self._bus_service.delete_bus(**kwargs)
    def create_grid(self, **kwargs): return self._grid_service.create_grid(**kwargs)
    def update_grid(self, **kwargs): return self._grid_service.update_grid(**kwargs)
    def delete_grid(self, **kwargs): return self._grid_service.delete_grid(**kwargs)
    def create_generator(self, **kwargs): return self._generator_service.create_generator(**kwargs)
    def update_generator(self, **kwargs): return self._generator_service.update_generator(**kwargs)
    def delete_generator(self, **kwargs): return self._generator_service.delete_generator(**kwargs)
    def create_synchronous_machine(self, **kwargs): return self._synchronous_machine_service.create_synchronous_machine(**kwargs)
    def update_synchronous_machine(self, **kwargs): return self._synchronous_machine_service.update_synchronous_machine(**kwargs)
    def delete_synchronous_machine(self, **kwargs): return self._synchronous_machine_service.delete_synchronous_machine(**kwargs)
    def create_load(self, **kwargs): return self._load_service.create_load(**kwargs)
    def update_load(self, **kwargs): return self._load_service.update_load(**kwargs)
    def delete_load(self, **kwargs): return self._load_service.delete_load(**kwargs)
    def create_motor(self, **kwargs): return self._motor_service.create_motor(**kwargs)
    def update_motor(self, **kwargs): return self._motor_service.update_motor(**kwargs)
    def delete_motor(self, **kwargs): return self._motor_service.delete_motor(**kwargs)
    def create_shunt(self, **kwargs): return self._shunt_service.create_shunt(**kwargs)
    def update_shunt(self, **kwargs): return self._shunt_service.update_shunt(**kwargs)
    def delete_shunt(self, **kwargs): return self._shunt_service.delete_shunt(**kwargs)
    def create_reactor(self, **kwargs): return self._reactor_service.create_reactor(**kwargs)
    def update_reactor(self, **kwargs): return self._reactor_service.update_reactor(**kwargs)
    def delete_reactor(self, **kwargs): return self._reactor_service.delete_reactor(**kwargs)
    def create_solar(self, **kwargs): return self._solar_service.create_solar(**kwargs)
    def update_solar(self, **kwargs): return self._solar_service.update_solar(**kwargs)
    def delete_solar(self, **kwargs): return self._solar_service.delete_solar(**kwargs)
    def create_capacitor(self, **kwargs): return self._shunt_service.create_capacitor(**kwargs)
    def update_capacitor(self, **kwargs): return self._shunt_service.update_capacitor(**kwargs)
    def delete_capacitor(self, **kwargs): return self._shunt_service.delete_capacitor(**kwargs)
    def put_capacitor_in_service(self, **kwargs): return self._shunt_service.put_capacitor_in_service(**kwargs)
    def take_capacitor_out_of_service(self, **kwargs): return self._shunt_service.take_capacitor_out_of_service(**kwargs)
    def replace_branch_model(self, **kwargs): return self._branch_model_service.replace_branch_model(**kwargs)
    def create_line(self, **kwargs): return self._line_service.create_line(**kwargs)
    def update_line(self, **kwargs): return self._line_service.update_line(**kwargs)
    def delete_line(self, **kwargs): return self._line_service.delete_line(**kwargs)
    def create_transformer(self, **kwargs): return self._transformer_service.create_transformer(**kwargs)
    def update_transformer(self, **kwargs): return self._transformer_service.update_transformer(**kwargs)
    def delete_transformer(self, **kwargs): return self._transformer_service.delete_transformer(**kwargs)
    def create_cable(self, **kwargs): return self._cable_service.create_cable(**kwargs)
    def update_cable(self, **kwargs): return self._cable_service.update_cable(**kwargs)
    def delete_cable(self, **kwargs): return self._cable_service.delete_cable(**kwargs)
    def create_pt(self, **kwargs): return self._pt_service.create_pt(**kwargs)
    def update_pt(self, **kwargs): return self._pt_service.update_pt(**kwargs)
    def delete_pt(self, **kwargs): return self._pt_service.delete_pt(**kwargs)
    def put_pt_in_service(self, **kwargs): return self._pt_service.put_pt_in_service(**kwargs)
    def take_pt_out_of_service(self, **kwargs): return self._pt_service.take_pt_out_of_service(**kwargs)

    def create_switch(self, **kwargs): return self._switching_service.create_switch(**kwargs)
    def update_switch(self, **kwargs): return self._switching_service.update_switch(**kwargs)
    def delete_switch(self, **kwargs): return self._switching_service.delete_switch(**kwargs)
    def open_switch(self, **kwargs): return self._switching_service.open_switch(**kwargs)
    def close_switch(self, **kwargs): return self._switching_service.close_switch(**kwargs)
    def put_switch_in_service(self, **kwargs): return self._switching_service.put_switch_in_service(**kwargs)
    def take_switch_out_of_service(self, **kwargs): return self._switching_service.take_switch_out_of_service(**kwargs)

    def create_breaker(self, *, breaker_id: str, endpoint_from: Bus | Terminal | None = None, endpoint_to: Bus | Terminal | None = None, name: str = "", in_service: bool = True, closed: bool = True, failed: bool = False, voltage_kv: float | None = None, current_a: float | None = None, interrupting_ka: float | None = None, phase_domain_pole_states: Mapping[str, bool] | None = None, equipment_incarnation_id: str | None | object = ..., transaction: Transaction) -> ApplicationResult[Breaker]:
        return self._switching_service.create_breaker(breaker_id=breaker_id, endpoint_from=endpoint_from, endpoint_to=endpoint_to, name=name, in_service=in_service, closed=closed, failed=failed, voltage_kv=voltage_kv, current_a=current_a, interrupting_ka=interrupting_ka, phase_domain_pole_states=phase_domain_pole_states, equipment_incarnation_id=equipment_incarnation_id, transaction=transaction)
    def update_breaker(self, *, breaker_id: str, name: str | None = None, in_service: bool | None = None, closed: bool | None = None, failed: bool | None = None, voltage_kv: float | None = None, current_a: float | None = None, interrupting_ka: float | None = None, transaction: Transaction) -> ApplicationResult[Breaker]:
        return self._switching_service.update_breaker(breaker_id=breaker_id, name=name, in_service=in_service, closed=closed, failed=failed, voltage_kv=voltage_kv, current_a=current_a, interrupting_ka=interrupting_ka, transaction=transaction)
    def delete_breaker(self, *, breaker_id: str, transaction: Transaction) -> ApplicationResult[Breaker]: return self._switching_service.delete_breaker(breaker_id=breaker_id, transaction=transaction)
    def open_breaker(self, *, breaker_id: str, transaction: Transaction) -> ApplicationResult[Breaker]: return self._switching_service.open_breaker(breaker_id=breaker_id, transaction=transaction)
    def close_breaker(self, *, breaker_id: str, transaction: Transaction) -> ApplicationResult[Breaker]: return self._switching_service.close_breaker(breaker_id=breaker_id, transaction=transaction)
    def put_breaker_in_service(self, *, breaker_id: str, transaction: Transaction) -> ApplicationResult[Breaker]: return self._switching_service.put_breaker_in_service(breaker_id=breaker_id, transaction=transaction)
    def take_breaker_out_of_service(self, *, breaker_id: str, transaction: Transaction) -> ApplicationResult[Breaker]: return self._switching_service.take_breaker_out_of_service(breaker_id=breaker_id, transaction=transaction)
    def trip_breaker(self, *, breaker_id: str, transaction: Transaction) -> ApplicationResult[Breaker]: return self._switching_service.trip_breaker(breaker_id=breaker_id, transaction=transaction)

    def create_disconnector(self, **kwargs): return self._switching_service.create_disconnector(**kwargs)
    def update_disconnector(self, **kwargs): return self._switching_service.update_disconnector(**kwargs)
    def delete_disconnector(self, **kwargs): return self._switching_service.delete_disconnector(**kwargs)
    def open_disconnector(self, **kwargs): return self._switching_service.open_disconnector(**kwargs)
    def close_disconnector(self, **kwargs): return self._switching_service.close_disconnector(**kwargs)
    def put_disconnector_in_service(self, **kwargs): return self._switching_service.put_disconnector_in_service(**kwargs)
    def take_disconnector_out_of_service(self, **kwargs): return self._switching_service.take_disconnector_out_of_service(**kwargs)
    def create_fuse(self, **kwargs): return self._switching_service.create_fuse(**kwargs)
    def update_fuse(self, **kwargs): return self._switching_service.update_fuse(**kwargs)
    def delete_fuse(self, **kwargs): return self._switching_service.delete_fuse(**kwargs)
    def blow_fuse(self, **kwargs): return self._switching_service.blow_fuse(**kwargs)
    def reset_fuse(self, **kwargs): return self._switching_service.reset_fuse(**kwargs)
    def put_fuse_in_service(self, **kwargs): return self._switching_service.put_fuse_in_service(**kwargs)
    def take_fuse_out_of_service(self, **kwargs): return self._switching_service.take_fuse_out_of_service(**kwargs)
    def create_battery(self, **kwargs): return self._battery_service.create_battery(**kwargs)
    def update_battery(self, **kwargs): return self._battery_service.update_battery(**kwargs)
    def delete_battery(self, **kwargs): return self._battery_service.delete_battery(**kwargs)
    def put_battery_in_service(self, **kwargs): return self._battery_service.put_battery_in_service(**kwargs)
    def take_battery_out_of_service(self, **kwargs): return self._battery_service.take_battery_out_of_service(**kwargs)

    def create_rtd(self, **kwargs): return self._temperature_sensor_service.create_rtd(**kwargs)
    def update_rtd(self, **kwargs): return self._temperature_sensor_service.update_rtd(**kwargs)
    def delete_rtd(self, **kwargs): return self._temperature_sensor_service.delete_rtd(**kwargs)
    def create_thermocouple(self, **kwargs): return self._temperature_sensor_service.create_thermocouple(**kwargs)
    def update_thermocouple(self, **kwargs): return self._temperature_sensor_service.update_thermocouple(**kwargs)
    def delete_thermocouple(self, **kwargs): return self._temperature_sensor_service.delete_thermocouple(**kwargs)


__all__ = ["ModelService"]
