from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.application.services.protection_configuration_service import (
    ProtectionConfigurationService,
)
from core.application.transaction import Transaction
from core.protection.project_configuration import (
    ProtectionFunctionConfiguration,
    ProtectionProjectConfiguration,
    ProtectionZoneConfiguration,
)


class _ProtectionZoneNetwork:
    def __init__(self):
        self.relays = (SimpleNamespace(id="relay-1"),)
        self.breakers = (SimpleNamespace(id="breaker-1"),)
        self._objects = {
            "bus-1": SimpleNamespace(TYPE="BUS", id="bus-1"),
            "branch-1": SimpleNamespace(TYPE="BRANCH", id="branch-1"),
        }

    def get_by_identity(self, object_id):
        return self._objects[object_id]


def _zone(*, target_type="bus", target_id="bus-1", trip_targets=("breaker-1",), metadata=None):
    return ProtectionZoneConfiguration(
        zone_id="zone-1",
        project_id="project-1",
        protected_object_type=target_type,
        protected_object_id=target_id,
        relay_ids=("relay-1",),
        protection_element_ids=("element-1",),
        measurement_binding_ids=(),
        topology_revision=3,
        trip_target_ids=trip_targets,
        enabled=False,
        commissioned=False,
        metadata=dict(metadata or {}),
    )


def _service():
    configuration = ProtectionProjectConfiguration("project-1")
    configuration.add(
        ProtectionFunctionConfiguration(
            element_id="element-1",
            relay_id="relay-1",
            function_code="50",
            settings={},
            input_channel_ids={},
            enabled=False,
        )
    )
    network = _ProtectionZoneNetwork()
    return ProtectionConfigurationService(
        configuration,
        network_provider=lambda: network,
    ), configuration


def test_protection_zone_create_update_delete_register_transaction_inverses():
    service, configuration = _service()
    create_transaction = Transaction()
    created = service.create_protection_zone(
        zone=_zone(), transaction=create_transaction
    )
    assert created.value.zone_id == "zone-1"
    assert configuration.zones == (_zone(),)
    assert create_transaction.undo_count == 1

    create_transaction.rollback()
    assert configuration.zones == ()

    create_transaction = Transaction()
    service.create_protection_zone(zone=_zone(), transaction=create_transaction)
    create_transaction.commit()

    updated_zone = _zone(metadata={"purpose": "feeder protection"})
    update_transaction = Transaction()
    updated = service.update_protection_zone(
        zone=updated_zone, transaction=update_transaction
    )
    assert updated.value.metadata["purpose"] == "feeder protection"
    update_transaction.rollback()
    assert configuration.zones == (_zone(),)

    delete_transaction = Transaction()
    deleted = service.delete_protection_zone(
        zone_id="zone-1", transaction=delete_transaction
    )
    assert deleted.value.zone_id == "zone-1"
    delete_transaction.rollback()
    assert configuration.zones == (_zone(),)


@pytest.mark.parametrize(
    ("zone", "expected_code"),
    (
        (_zone(target_type="branch", target_id="bus-1"), "PROTECTION_ZONE_TARGET_TYPE_MISMATCH"),
        (_zone(trip_targets=("missing-breaker",)), "PROTECTION_ZONE_TRIP_TARGET_NOT_FOUND"),
        (_zone(target_id="missing-bus"), "PROTECTION_ZONE_TARGET_NOT_FOUND"),
    ),
)
def test_protection_zone_rejects_unresolved_or_mismatched_core_targets(zone, expected_code):
    service, configuration = _service()
    transaction = Transaction()

    with pytest.raises(Exception) as captured:
        service.create_protection_zone(zone=zone, transaction=transaction)

    assert getattr(captured.value, "code", None) == expected_code
    assert configuration.zones == ()
    assert transaction.undo_count == 0


def test_protection_zone_accepts_generic_core_branch_target():
    service, configuration = _service()
    transaction = Transaction()

    result = service.create_protection_zone(
        zone=_zone(target_type="branch", target_id="branch-1"),
        transaction=transaction,
    )

    assert result.value.protected_object_type == "branch"
    assert configuration.zones[0].protected_object_id == "branch-1"
    assert transaction.undo_count == 1
