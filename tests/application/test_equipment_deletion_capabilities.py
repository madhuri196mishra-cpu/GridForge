"""Regression coverage for the shared semantic equipment-delete capability registry."""

import pytest

from core.application.commands.equipment_deletion import (
    create_equipment_delete_command,
    supports_equipment_delete,
    supported_equipment_delete_types,
)
from core.application.commands.motor_commands import DeleteMotorCommand
from core.application.commands.synchronous_machine_commands import (
    DeleteSynchronousMachineCommand,
)
from core.application.commands.reactor_commands import DeleteReactorCommand
from core.application.commands.solar_commands import DeleteSolarCommand


def test_remaining_sld_palette_equipment_have_typed_delete_capabilities():
    expected = {
        "MOTOR": (DeleteMotorCommand, "motor_id"),
        "SYNCHRONOUS_MACHINE": (
            DeleteSynchronousMachineCommand,
            "synchronous_machine_id",
        ),
        "REACTOR": (DeleteReactorCommand, "reactor_id"),
        "SOLAR": (DeleteSolarCommand, "solar_id"),
    }

    supported = supported_equipment_delete_types()
    for equipment_type, (command_type, identity_field) in expected.items():
        assert equipment_type in supported
        assert supports_equipment_delete(equipment_type.lower())
        command = create_equipment_delete_command(equipment_type, "equipment-1")
        assert isinstance(command, command_type)
        assert command.payload[identity_field] == "equipment-1"


@pytest.mark.parametrize(
    "equipment_type",
    sorted(supported_equipment_delete_types()),
)
def test_selection_batch_marks_every_typed_equipment_delete_as_core_and_reconciles_sld(equipment_type, monkeypatch):
    from types import SimpleNamespace

    from core.application.application import Application
    from core.application.commands.selection_commands import DeleteSelectionBatchCommand
    from core.application.transaction import Transaction
    from core.application.revision_service import RevisionService
    import core.application.application as application_module

    class _Runtime:
        def __init__(self, network, configuration, *, activation_generation, snapshot_issuance_capability):
            self.network = network
            self.configuration = configuration
            self.activation_generation = activation_generation
            self.snapshot_issuance_capability = snapshot_issuance_capability
            self.composed_channels = None

        def compose(self, channels):
            self.composed_channels = tuple(channels)

    monkeypatch.setattr(application_module, "ProtectionRuntime", _Runtime)

    object_id = f"{equipment_type.lower()}-delete-1"
    child = create_equipment_delete_command(equipment_type, object_id)
    batch = DeleteSelectionBatchCommand(
        commands=(child,),
        document_id="sld-document-1",
    )
    assert Application._selection_batch_contains_core_mutation(batch) is True
    expected_topology_mutation = RevisionService.is_topology_command(child)
    assert (
        Application._selection_batch_contains_topology_mutation(batch)
        is expected_topology_mutation
    )
    reconciled = []
    revision_calls = []

    class _RevisionService:
        def snapshot_state(self):
            return {"revision": "before"}

        def restore_state(self, state):
            revision_calls.append(("restore", state))

        def record_selection_batch(
            self, command, *, has_core_mutation, has_topology_mutation, topology_revision
        ):
            revision_calls.append((
                "selection", has_core_mutation, has_topology_mutation, topology_revision
            ))
        is_topology_command = staticmethod(RevisionService.is_topology_command)

    application = object.__new__(Application)
    application._revision_service = _RevisionService()
    application._command_manager = SimpleNamespace(
        context=SimpleNamespace(network=SimpleNamespace(
            state=SimpleNamespace(topology_revision=17),
        ))
    )
    application._configuration_reviews = {}
    previous_runtime = object()
    application.protection_runtime = previous_runtime
    application.protection_configuration_service = SimpleNamespace(configuration=object())
    application._measurement_channel_service = SimpleNamespace(channels=("channel-1",))
    application.project_lifecycle = SimpleNamespace(activation_generation=4)
    application._directional_snapshot_issuance_capability = object()
    application._sld_service = SimpleNamespace(
        reconcile_connection_delete=lambda **kwargs: reconciled.append(
            ("connection", kwargs["connection_id"])
        ),
        reconcile_element_delete=lambda **kwargs: reconciled.append(
            ("element", kwargs["equipment_id"])
        ),
    )

    Application._coordinate_pre_commit(
        application,
        batch,
        SimpleNamespace(metadata={}),
        Transaction(),
    )

    assert revision_calls == [(
        "selection",
        True,
        expected_topology_mutation,
        17 if expected_topology_mutation else None,
    )]
    assert ("element", object_id) in reconciled
    if equipment_type in {"LINE", "CABLE"}:
        assert ("connection", object_id) in reconciled

    protection_types = {
        "CURRENT_TRANSFORMER", "POTENTIAL_TRANSFORMER", "PT",
        "CAPACITIVE_VOLTAGE_TRANSFORMER", "CVT", "RELAY",
    }
    if equipment_type in protection_types:
        assert isinstance(application.protection_runtime, _Runtime)
        assert application.protection_runtime.composed_channels == ("channel-1",)
        # Undo/redo history reconciliation must also rebuild the runtime from
        # the restored Core Network and active measurement-channel collection.
        assert Application._reconcile_protection_runtime_after_history(
            application, batch, application._command_manager.context.network
        ) is None
        assert isinstance(application.protection_runtime, _Runtime)
        assert application.protection_runtime.composed_channels == ("channel-1",)
    else:
        assert application.protection_runtime is previous_runtime


@pytest.mark.parametrize(
    ("equipment_type", "expected_instrumentation_delta", "expected_protection_delta"),
    (
        ("CURRENT_TRANSFORMER", 1, 0),
        ("PT", 1, 0),
        ("CVT", 1, 0),
        ("RELAY", 0, 1),
        ("BUS", 0, 0),
    ),
)
def test_selection_delete_advances_equipment_freshness_without_false_topology_revision(
    equipment_type, expected_instrumentation_delta, expected_protection_delta
):
    from core.application.commands.selection_commands import DeleteSelectionBatchCommand
    from core.application.revision_service import RevisionService

    child = create_equipment_delete_command(equipment_type, f"{equipment_type.lower()}-freshness")
    batch = DeleteSelectionBatchCommand(
        commands=(child,),
        document_id="sld-document-1",
    )
    topology_mutation = RevisionService.is_topology_command(child)
    service = RevisionService()
    service.record_selection_batch(
        batch,
        has_core_mutation=True,
        has_topology_mutation=topology_mutation,
        topology_revision=23 if topology_mutation else None,
    )

    assert service.revision.model_revision == 1
    assert service.revision.topology_revision == (23 if topology_mutation else 0)
    assert service.revision.instrumentation_revision == expected_instrumentation_delta
    assert service.revision.protection_equipment_revision == expected_protection_delta
