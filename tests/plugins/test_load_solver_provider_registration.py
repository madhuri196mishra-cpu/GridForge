from __future__ import annotations

import math

import pytest

from core.application.solver_provider import (
    ElectricalExchangeFrame,
    MultiPluginSolverOrchestrator,
    SolverBackend,
    SolverProviderRegistry,
    SolverProviderRegistrationError,
)
from core.plugin_sdk import EngineeringPluginHost
from plugins.load_dynamics.catalog import (
    LoadConnection,
    LoadDemandProfile,
    LoadFamily,
    LoadNameplate,
    LoadProfilePoint,
    ZIPLoadModel,
)
from plugins.load_dynamics.solver_plugin import LoadSolverProviderPlugin
from plugins.load_dynamics.solver_provider import (
    LOAD_SOLVER_PROVIDER_ID,
    LoadZIPSolverPlugin,
    register_load_solver_provider,
)


class FakeApplication:
    def __init__(self) -> None:
        self.solver_provider_registry = SolverProviderRegistry()
        self.multi_plugin_solver_orchestrator = MultiPluginSolverOrchestrator(
            self.solver_provider_registry
        )
        self.multi_plugin_solver_orchestrator.bind_project_scope_provider(
            lambda: ("test-project", 1)
        )


def _nameplate() -> LoadNameplate:
    return LoadNameplate(
        family=LoadFamily.RESISTIVE,
        rated_active_power_kw=100.0,
        rated_voltage_kv=11.0,
        connection=LoadConnection.THREE_PHASE_STAR,
        rated_power_factor=0.8,
        phase_count=3,
    )


def _zip_model() -> ZIPLoadModel:
    return ZIPLoadModel(
        active_z=0.2,
        active_i=0.3,
        active_p=0.5,
        reactive_z=0.1,
        reactive_i=0.2,
        reactive_p=0.7,
    )


def _profile() -> LoadDemandProfile:
    return LoadDemandProfile((
        LoadProfilePoint(0.0, 1.0, 1.0),
        LoadProfilePoint(10.0, 0.5, 0.75),
    ))


def _initial_frame(*, voltage: complex = 0.9 + 0.0j) -> ElectricalExchangeFrame:
    return ElectricalExchangeFrame(
        epoch=0,
        time=0.0,
        bus_voltages_pu={"BUS-1": voltage},
        voltage_base_kv_by_bus={"BUS-1": 11.0},
        phase_ids_by_bus={"BUS-1": ("A", "B", "C")},
    )


def _configuration() -> dict:
    return {
        "load_id": "LOAD-1",
        "bus_id": "BUS-1",
        "nameplate": _nameplate(),
        "zip_model": _zip_model(),
        "demand_profile": _profile(),
        "reactive_power_sign": "lagging",
    }


def test_zip_load_provider_calculates_profiled_voltage_dependent_demand():
    application = FakeApplication()
    unregister = register_load_solver_provider(application)
    application.multi_plugin_solver_orchestrator.bind_initial_exchange_frame(_initial_frame())
    application.multi_plugin_solver_orchestrator.add_solver(
        instance_id="load-instance-1",
        provider_id=LOAD_SOLVER_PROVIDER_ID,
        backend=SolverBackend.CPU,
        configuration=_configuration(),
    )

    frame = application.multi_plugin_solver_orchestrator.advance_to(5.0)
    exchange = frame.exchanges[0]
    payload = exchange.payload

    p0 = 100.0 * 0.75
    q0 = p0 * math.tan(math.acos(0.8)) * 0.875
    expected_p = p0 * (0.2 * 0.9**2 + 0.3 * 0.9 + 0.5)
    expected_q = q0 * (0.1 * 0.9**2 + 0.2 * 0.9 + 0.7)
    assert exchange.channel == "load.zip_demand"
    assert payload["load_id"] == "LOAD-1"
    assert payload["bus_id"] == "BUS-1"
    assert payload["phase_ids"] == ("A", "B", "C")
    assert payload["power_sign_convention"] == "positive_consumption"
    assert payload["current_injection_published"] is False
    assert payload["sample_time_s"] == 5.0
    assert payload["input_frame_time_s"] == 0.0
    assert payload["active_demand_kw"] == pytest.approx(expected_p)
    assert payload["reactive_demand_kvar"] == pytest.approx(expected_q)

    checkpoint = application.multi_plugin_solver_orchestrator.checkpoint()
    application.multi_plugin_solver_orchestrator.advance_to(7.5)
    application.multi_plugin_solver_orchestrator.restore(checkpoint)
    assert application.multi_plugin_solver_orchestrator.exchange_frame.time == 5.0

    application.multi_plugin_solver_orchestrator.remove_solver("load-instance-1")
    unregister()


def test_zip_load_provider_fails_closed_without_explicit_bus_phase_and_voltage_bases():
    application = FakeApplication()
    unregister = register_load_solver_provider(application)
    application.multi_plugin_solver_orchestrator.bind_initial_exchange_frame(
        ElectricalExchangeFrame(
            epoch=0,
            time=0.0,
            bus_voltages_pu={"BUS-1": 1.0 + 0.0j},
        )
    )
    application.multi_plugin_solver_orchestrator.add_solver(
        instance_id="load-instance-1",
        provider_id=LOAD_SOLVER_PROVIDER_ID,
        backend=SolverBackend.CPU,
        configuration=_configuration(),
    )

    with pytest.raises(ValueError, match="voltage base"):
        application.multi_plugin_solver_orchestrator.advance_to(0.01)

    assert application.multi_plugin_solver_orchestrator.exchange_frame.time == 0.0
    application.multi_plugin_solver_orchestrator.remove_solver("load-instance-1")
    unregister()


def test_load_provider_plugin_lifecycle_retries_teardown_after_active_solver_stops():
    application = FakeApplication()
    host = EngineeringPluginHost(application)
    plugin = LoadSolverProviderPlugin()
    host.activate(plugin, services={})

    application.multi_plugin_solver_orchestrator.bind_initial_exchange_frame(_initial_frame())
    application.multi_plugin_solver_orchestrator.add_solver(
        instance_id="load-instance-1",
        provider_id=LOAD_SOLVER_PROVIDER_ID,
        backend=SolverBackend.CPU,
        configuration=_configuration(),
    )
    with pytest.raises(RuntimeError, match="shutdown incomplete"):
        host.shutdown_all()

    assert host.active_plugin_ids == ("gridforge.plugin.load_dynamics",)
    application.multi_plugin_solver_orchestrator.remove_solver("load-instance-1")
    host.shutdown_all()
    assert host.active_plugin_ids == ()


def test_load_provider_rejects_gpu_and_npu_without_validated_implementations():
    application = FakeApplication()
    register_load_solver_provider(application)

    with pytest.raises(SolverProviderRegistrationError, match="does not support backend"):
        application.multi_plugin_solver_orchestrator.add_solver(
            instance_id="load-gpu",
            provider_id=LOAD_SOLVER_PROVIDER_ID,
            backend=SolverBackend.GPU,
            configuration=_configuration(),
        )
    with pytest.raises(SolverProviderRegistrationError, match="does not support backend"):
        application.multi_plugin_solver_orchestrator.add_solver(
            instance_id="load-npu",
            provider_id=LOAD_SOLVER_PROVIDER_ID,
            backend=SolverBackend.NPU,
            configuration=_configuration(),
        )



def test_zip_load_provider_fails_closed_without_explicit_phase_identity():
    application = FakeApplication()
    unregister = register_load_solver_provider(application)
    application.multi_plugin_solver_orchestrator.bind_initial_exchange_frame(
        ElectricalExchangeFrame(
            epoch=0,
            time=0.0,
            bus_voltages_pu={"BUS-1": 1.0 + 0.0j},
            voltage_base_kv_by_bus={"BUS-1": 11.0},
        )
    )
    application.multi_plugin_solver_orchestrator.add_solver(
        instance_id="load-instance-1",
        provider_id=LOAD_SOLVER_PROVIDER_ID,
        backend=SolverBackend.CPU,
        configuration=_configuration(),
    )

    with pytest.raises(ValueError, match="phase identities"):
        application.multi_plugin_solver_orchestrator.advance_to(0.01)

    assert application.multi_plugin_solver_orchestrator.exchange_frame.time == 0.0
    application.multi_plugin_solver_orchestrator.remove_solver("load-instance-1")
    unregister()



def test_zip_load_provider_rejects_motor_family_instead_of_substituting_static_zip_physics():
    application = FakeApplication()
    unregister = register_load_solver_provider(application)
    invalid = _configuration()
    invalid["nameplate"] = LoadNameplate(
        family=LoadFamily.INDUCTION_MOTOR,
        rated_active_power_kw=100.0,
        rated_voltage_kv=11.0,
        connection=LoadConnection.THREE_PHASE_STAR,
        rated_power_factor=0.8,
        phase_count=3,
    )

    with pytest.raises(ValueError, match="requires its own numerical adapter"):
        application.multi_plugin_solver_orchestrator.add_solver(
            instance_id="motor-load-as-zip",
            provider_id=LOAD_SOLVER_PROVIDER_ID,
            backend=SolverBackend.CPU,
            configuration=invalid,
        )

    assert application.multi_plugin_solver_orchestrator.instance_ids == ()
    unregister()



def test_zip_load_provider_rejects_single_phase_until_phase_specific_model_exists():
    application = FakeApplication()
    unregister = register_load_solver_provider(application)
    invalid = _configuration()
    invalid["nameplate"] = LoadNameplate(
        family=LoadFamily.RESISTIVE,
        rated_active_power_kw=10.0,
        rated_voltage_kv=0.23,
        connection=LoadConnection.SINGLE_PHASE_LN,
        rated_power_factor=1.0,
        phase_count=1,
    )

    with pytest.raises(ValueError, match="balanced three-phase"):
        application.multi_plugin_solver_orchestrator.add_solver(
            instance_id="single-phase-load",
            provider_id=LOAD_SOLVER_PROVIDER_ID,
            backend=SolverBackend.CPU,
            configuration=invalid,
        )

    assert application.multi_plugin_solver_orchestrator.instance_ids == ()
    unregister()
