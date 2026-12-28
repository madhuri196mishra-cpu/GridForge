from core.application.services.bus_model_service import BusModelService
from core.application.services.generator_model_service import GeneratorModelService
from core.application.transaction import Transaction, TransactionState
from core.model.bus import Bus
from core.model.generator import Generator
from core.network.network import Network


def _fail_topology_invalidation_once(network):
    original = network.invalidate_topology
    calls = 0

    def fail_once():
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("injected topology invalidation failure")
        original()

    network.invalidate_topology = fail_once


def test_bus_update_registers_inverse_before_topology_invalidation_failure():
    network = Network()
    bus = Bus(id="BUS-ROLLBACK", nominal_voltage_kv=11.0)
    network.add_bus(bus)
    service = BusModelService(network)
    transaction = Transaction()
    _fail_topology_invalidation_once(network)

    try:
        service.update_bus(
            bus_id=bus.id,
            nominal_voltage_kv=33.0,
            in_service=False,
            transaction=transaction,
        )
    except RuntimeError as exc:
        assert "injected topology invalidation failure" in str(exc)
    else:
        raise AssertionError("expected topology invalidation failure")

    assert bus.nominal_voltage_kv == 33.0
    assert bus.in_service is False
    assert transaction.undo_count == 1
    transaction.rollback()

    assert bus.nominal_voltage_kv == 11.0
    assert bus.in_service is True
    assert transaction.state is TransactionState.ROLLED_BACK


def test_generator_update_registers_inverse_before_topology_invalidation_failure():
    network = Network()
    generator = Generator(id="GEN-ROLLBACK", p=10.0, q=2.0, V_setpoint=1.0)
    network.add_generator(generator)
    service = GeneratorModelService(network)
    transaction = Transaction()
    _fail_topology_invalidation_once(network)

    try:
        service.update_generator(
            generator_id=generator.id,
            p=25.0,
            q=5.0,
            in_service=False,
            transaction=transaction,
        )
    except RuntimeError as exc:
        assert "injected topology invalidation failure" in str(exc)
    else:
        raise AssertionError("expected topology invalidation failure")

    assert generator.p == 25.0
    assert generator.q == 5.0
    assert generator.in_service is False
    assert transaction.undo_count == 1
    transaction.rollback()

    assert generator.p == 10.0
    assert generator.q == 2.0
    assert generator.in_service is True
    assert transaction.state is TransactionState.ROLLED_BACK
