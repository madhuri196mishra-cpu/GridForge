from __future__ import annotations

import pytest

from core.application.solver_provider import ElectricalExchangeFrame
from plugins.generator_dynamics.exchange_context import (
    GeneratorElectricalExchangeContext,
    GeneratorExchangeBindingError,
)


def make_context():
    return GeneratorElectricalExchangeContext(
        machine_bus_ids={"G1": "B1"},
        voltage_base_kv_by_bus={"B1": 13.8},
        current_base_a_by_bus={"B1": 100.0},
        phase_ids_by_bus={"B1": ("A", "B", "C")},
        power_base_mva=10.0,
        frequency_hz=50.0,
        topology_revision=12,
    )


def make_frame(**updates):
    values = {
        "epoch": 3,
        "time": 0.0,
        "bus_voltages_pu": {"B1": 0.99 + 0.01j},
        "current_injections_pu": {"B1": 0.2 - 0.1j},
        "voltage_base_kv_by_bus": {"B1": 13.8},
        "current_base_a_by_bus": {"B1": 100.0},
        "phase_ids_by_bus": {"B1": ("A", "B", "C")},
        "power_base_mva": 10.0,
        "frequency_hz": 50.0,
        "topology_revision": 12,
    }
    values.update(updates)
    return ElectricalExchangeFrame(**values)


def test_generator_exchange_context_binds_exact_machine_bus_and_pu_injections():
    context = make_context()
    frame = make_frame()
    context.bind(frame)

    assert context.machine_terminal_voltage_pu("G1") == pytest.approx(0.99 + 0.01j)
    assert context.current_injections_pu["B1"] == pytest.approx(0.2 - 0.1j)
    assert context.checkpoint() is frame


def test_generator_exchange_context_rejects_topology_base_phase_and_bus_mismatch():
    context = make_context()
    with pytest.raises(GeneratorExchangeBindingError, match="topology revision"):
        context.bind(make_frame(topology_revision=13))
    with pytest.raises(GeneratorExchangeBindingError, match="voltage base"):
        context.bind(make_frame(voltage_base_kv_by_bus={"B1": 11.0}))
    with pytest.raises(GeneratorExchangeBindingError, match="current base"):
        context.bind(make_frame(current_base_a_by_bus={"B1": 90.0}))
    with pytest.raises(GeneratorExchangeBindingError, match="phase identity"):
        context.bind(make_frame(phase_ids_by_bus={"B1": ("A", "C", "B")}))
    with pytest.raises(GeneratorExchangeBindingError, match="machine bus voltage"):
        context.bind(make_frame(bus_voltages_pu={}))
    with pytest.raises(GeneratorExchangeBindingError, match="power base"):
        context.bind(make_frame(power_base_mva=5.0))
    with pytest.raises(GeneratorExchangeBindingError, match="frequency"):
        context.bind(make_frame(frequency_hz=60.0))


def test_generator_exchange_context_rejects_unconfigured_current_injection_bus():
    context = make_context()
    frame = make_frame(
        current_injections_pu={"B2": 0.1j},
        current_base_a_by_bus={"B1": 100.0, "B2": 50.0},
        phase_ids_by_bus={"B1": ("A", "B", "C"), "B2": ("A", "B", "C")},
    )
    with pytest.raises(GeneratorExchangeBindingError, match="without configured current bases"):
        context.bind(frame)


def test_generator_exchange_context_checkpoint_restores_previous_frame():
    context = make_context()
    prior = make_frame()
    context.bind(prior)
    checkpoint = context.checkpoint()
    context.bind(make_frame(time=0.1, epoch=4))
    context.restore(checkpoint)
    assert context.frame is prior
    context.restore(None)
    assert context.frame is None


def test_generator_exchange_context_rejects_ambiguous_normalized_identities():
    with pytest.raises(ValueError, match="unique after normalization"):
        GeneratorElectricalExchangeContext(
            machine_bus_ids={"G1": "B1", " G1 ": "B1"},
            voltage_base_kv_by_bus={"B1": 13.8},
            current_base_a_by_bus={"B1": 100.0},
            phase_ids_by_bus={"B1": ("A", "B", "C")},
            power_base_mva=10.0,
            frequency_hz=50.0,
            topology_revision=12,
        )
    with pytest.raises(ValueError, match="unique after normalization"):
        GeneratorElectricalExchangeContext(
            machine_bus_ids={"G1": "B1"},
            voltage_base_kv_by_bus={" B1 ": 13.8, "B1": 13.8},
            current_base_a_by_bus={"B1": 100.0},
            phase_ids_by_bus={"B1": ("A", "B", "C")},
            power_base_mva=10.0,
            frequency_hz=50.0,
            topology_revision=12,
        )
