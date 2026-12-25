from __future__ import annotations

import pytest
from uuid import uuid4

from core.application.bootstrap import create_application
from core.application.command import Command
from core.network.network import Network
from core.network.phase_domain_conductor_network import PhaseDomainConductorNode, PhaseDomainNodeKind
from core.network import Junction, SimpleWireConnection, TopologyEndpointReference
from core.application.commands.simple_wire_commands import (
    CreateSimpleWireConnectionCommand,
    ReconnectSimpleWireConnectionCommand,
    RemoveSimpleWireConnectionCommand,
)
from core.model.bus import Bus
from core.application.services.sld_service import SLDService
from core.application.commands.sld_commands import AddSLDNodeCommand, AddSLDConnectionCommand, RemoveSLDNodeCommand, RemoveSLDConnectionCommand, SetSLDNodePositionCommand, SetSLDNodeTransformsCommand, CreateSLDLayerCommand, UpdateSLDLayerCommand, DeleteSLDLayerCommand, ReorderSLDLayersCommand
from core.application.commands.selection_commands import DeleteSelectionBatchCommand
from core.application.commands.model_commands import CreateBusCommand
from core.application.commands.model_commands import (
    CreateLineCommand, CreateCableCommand, DeleteLineCommand, DeleteCableCommand,
)
from core.application.commands.committed_branch_replacement_commands import ReplaceCommittedSimpleWireCommand
from core.application.commands.insertion_commands import InsertEquipmentIntoConnectionCommand
from core.application.commands.phase_domain_conductor_commands import CreatePhaseDomainNodeCommand
from core.model.endpoint_reference import EndpointReference
from core.model.line import Line
from core.model.cable import Cable
from core.persistence.project_persistence import ProjectPersistenceService
from core.application.events import SLDPresentationChanged
from core.application.errors import ExecutionError, ValidationError
from core.application.services.sld_service import SLDService
from ui.sld.sld_document import SLDDocument
from ui.sld.sld_model import SLDAnnotationBlock
from ui.equipment.symbol.symbol_base import SymbolBase


def _application():
    network = Network()
    network.add_bus(Bus("bus-1", nominal_voltage_kv=132.0))
    application = create_application(network)
    application.attach_sld_service(SLDService(SLDDocument("initial:sld", project_id="initial"), symbol_presentation_factory=lambda _element_type: SymbolBase("bus", "bus").to_dict()))
    application.configure_project_presentation_contract(
        factory=lambda context: SLDDocument(f"{context.project_id}:sld", project_id=context.project_id),
        serializer=lambda value: value.to_dict(),
        deserializer=lambda data: SLDDocument.from_dict(data),
    )
    application.new_project("Project A", project_id="project-a")
    application.execute(CreateBusCommand(bus_id="bus-1", name="Bus 1", nominal_voltage_kv=132.0, voltage_pu=1.0, angle_deg=0.0, frequency_hz=50.0, in_service=True))
    application.clear_history()
    return application, application.presentation

def test_sld_command_uses_application_history_and_undo_redo() -> None:
    application, document = _application()

    result = application.execute(AddSLDNodeCommand(node_id="bus-1", equipment_id="bus-1", element_type="BUS", x=10, y=20))

    assert result.success
    assert document.model.get_node("bus-1").position == (10.0, 20.0)
    assert application.undo_count() == 1

    application.undo()
    assert not document.model.has_node("bus-1")
    assert application.redo_count() == 1

    application.redo()
    assert document.model.get_node("bus-1").position == (10.0, 20.0)
    assert application.undo_count() == 1


def test_failed_sld_command_does_not_create_history_or_change_state() -> None:
    application, document = _application()

    with pytest.raises(ExecutionError):
        application.execute(SetSLDNodePositionCommand(node_id="missing", x=1, y=2))

    assert document.model.node_count == 0
    assert application.undo_count() == 0
    assert application.redo_count() == 0


def test_successful_sld_mutation_publishes_semantic_presentation_event() -> None:
    application, _ = _application()
    events: list[SLDPresentationChanged] = []
    application.event_bus.subscribe(SLDPresentationChanged, events.append)

    application.execute(AddSLDNodeCommand(node_id="bus-1", equipment_id="bus-1", element_type="BUS", x=10, y=20))

    assert len(events) == 1
    assert events[0].event_type == "sld.presentation.changed"
    assert events[0].payload["operation"] == "execute"
    assert events[0].payload["presentation_operation"] == "add_node"


def test_undo_and_redo_publish_presentation_events() -> None:
    application, _ = _application()
    events: list[SLDPresentationChanged] = []
    application.event_bus.subscribe(SLDPresentationChanged, events.append)

    application.execute(AddSLDNodeCommand(node_id="bus-1", x=10, y=20))
    application.undo()
    application.redo()

    assert [event.payload["operation"] for event in events] == ["execute", "undo", "redo"]



def _group_transform_fixture():
    application, document = _application()
    first = document.model.create_node(
        "bus-1", equipment_id="bus-1", x=10, y=20,
        presentation=SymbolBase(
            "symbol-1", "bus", rotation=0.0, scale=1.0,
            properties={"mirror_x": False, "mirror_y": False},
        ),
        properties={"position_owner": "core", "symbol_owner": "catalogue"},
    )
    second = document.model.create_node(
        "bus-2", equipment_id="bus-1", x=110, y=120,
        presentation=SymbolBase(
            "symbol-2", "bus", rotation=90.0, scale=1.5,
            properties={"mirror_x": True, "mirror_y": False},
        ),
        properties={"position_owner": "core", "symbol_owner": "catalogue"},
    )
    before = {
        node.node_id: {
            "position": tuple(node.position),
            "presentation": node.presentation.to_dict(),
            "properties": dict(node.properties),
        }
        for node in (first, second)
    }
    transforms = [
        {
            "node_id": "bus-1", "x": 35.0, "y": 45.0,
            "presentation": SymbolBase(
                "symbol-1", "bus", rotation=90.0, scale=1.0,
                properties={"mirror_x": False, "mirror_y": False},
            ).to_dict(),
        },
        {
            "node_id": "bus-2", "x": 135.0, "y": 145.0,
            "presentation": SymbolBase(
                "symbol-2", "bus", rotation=180.0, scale=1.5,
                properties={"mirror_x": True, "mirror_y": True},
            ).to_dict(),
        },
    ]
    return application, document, before, transforms


def _group_state(document, node_ids=("bus-1", "bus-2")):
    return {
        node_id: {
            "position": tuple(document.model.get_node(node_id).position),
            "presentation": document.model.get_node(node_id).presentation.to_dict(),
            "properties": dict(document.model.get_node(node_id).properties),
        }
        for node_id in node_ids
    }


def test_group_transform_undo_redo_restores_exact_complete_member_state() -> None:
    application, document, before, transforms = _group_transform_fixture()

    result = application.execute(SetSLDNodeTransformsCommand(transforms=transforms))
    assert result.success
    after = _group_state(document)
    assert after != before
    assert application.undo_count() == 1

    application.undo()
    assert _group_state(document) == before
    assert application.redo_count() == 1

    application.redo()
    assert _group_state(document) == after
    assert application.undo_count() == 1



def test_group_transform_rolls_back_when_later_symbol_setter_fails(monkeypatch) -> None:
    application, document, before, transforms = _group_transform_fixture()
    second = document.model.get_node("bus-2")
    original_set_presentation = second.set_presentation
    calls = 0

    def fail_once(presentation):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise ValueError("simulated late presentation mutation failure")
        original_set_presentation(presentation)

    monkeypatch.setattr(second, "set_presentation", fail_once)

    with pytest.raises(ExecutionError):
        application.execute(SetSLDNodeTransformsCommand(transforms=transforms))

    assert _group_state(document) == before
    assert application.undo_count() == 0
    assert application.redo_count() == 0


def test_group_transform_stale_member_rejects_undo_without_partial_restore() -> None:
    application, document, before, transforms = _group_transform_fixture()

    application.execute(SetSLDNodeTransformsCommand(transforms=transforms))
    after = _group_state(document)
    stale_member = document.model.get_node("bus-2")
    stale_member.set_presentation(
        SymbolBase(
            "symbol-2", "bus", rotation=225.0, scale=1.5,
            properties={"mirror_x": True, "mirror_y": True},
        ).to_dict()
    )
    externally_changed = _group_state(document)

    with pytest.raises(ExecutionError):
        application.undo()

    # The first member must not be restored if validation of the second member
    # fails: group inverse preflights the entire set before changing any member.
    assert _group_state(document) == externally_changed
    assert _group_state(document)["bus-1"] == after["bus-1"]
    assert before["bus-1"] != after["bus-1"]


def test_layer_commands_are_atomic_and_undo_redo_membership_with_content():
    application, document = _application()
    document.model.create_node("layer-node-a", "bus-1", 10, 20)
    document.model.create_node("layer-node-b", "bus-1", 30, 40)
    document.model.create_connection("layer-wire", "layer-node-a", "layer-node-b")
    document.add_annotation_block(SLDAnnotationBlock(
        block_id="layer-note", node_id="layer-node-a", fields=("identity",),
    ))
    original_ids = (
        tuple(node.node_id for node in document.model.nodes),
        tuple(connection.connection_id for connection in document.model.connections),
    )

    application.execute(CreateSLDLayerCommand(
        layer_id="details", name="Details", visible=True, opacity=0.8,
    ))
    for node in document.model.nodes:
        node.layer_id = "details"
    for connection in document.model.connections:
        connection.layer_id = "details"
    document.replace_annotation_blocks([
        {**block.to_dict(), "layer_id": "details"}
        for block in document.annotation_blocks
    ])
    application.execute(UpdateSLDLayerCommand(
        layer_id="details", name="Engineering details", visible=False, opacity=0.45,
    ))
    application.execute(ReorderSLDLayersCommand(layer_ids=("details", "default")))
    assert [layer.layer_id for layer in document.layers] == ["details", "default"]
    assert document.layers[0].visible is False
    assert document.layers[0].opacity == 0.45

    application.execute(DeleteSLDLayerCommand(layer_id="details", reassign_to="default"))
    assert [layer.layer_id for layer in document.layers] == ["default"]
    assert all(node.layer_id == "default" for node in document.model.nodes)
    assert all(connection.layer_id == "default" for connection in document.model.connections)
    assert document.annotation_blocks[0].layer_id == "default"
    assert (
        tuple(node.node_id for node in document.model.nodes),
        tuple(connection.connection_id for connection in document.model.connections),
    ) == original_ids

    application.undo()
    assert [layer.layer_id for layer in document.layers] == ["details", "default"]
    assert document.model.get_node("layer-node-a").layer_id == "details"
    assert document.model.get_connection("layer-wire").layer_id == "details"
    assert document.annotation_blocks[0].layer_id == "details"

    application.redo()
    assert [layer.layer_id for layer in document.layers] == ["default"]
    assert all(node.layer_id == "default" for node in document.model.nodes)
    assert document.annotation_blocks[0].layer_id == "default"


def test_layer_commands_reject_default_deletion_and_locked_layer_deletion():
    application, document = _application()
    with pytest.raises(ValueError, match="default"):
        DeleteSLDLayerCommand(layer_id="default")

    application.execute(CreateSLDLayerCommand(layer_id="locked", name="Locked"))
    application.execute(UpdateSLDLayerCommand(layer_id="locked", locked=True))
    before = document.layer_state_snapshot()
    history_before = application.undo_count()
    with pytest.raises(ExecutionError):
        application.execute(DeleteSLDLayerCommand(layer_id="locked"))
    assert document.layer_state_snapshot() == before
    assert application.undo_count() == history_before


def test_add_sld_objects_use_requested_layer_and_locked_layer_rejects_edits():
    application, document = _application()
    application.execute(CreateSLDLayerCommand(layer_id="detail", name="Detail"))
    application.execute(AddSLDNodeCommand(node_id="detail-a", layer_id="detail", x=1, y=2))
    application.execute(AddSLDNodeCommand(node_id="detail-b", layer_id="detail", x=3, y=4))
    application.execute(AddSLDConnectionCommand(
        connection_id="detail-wire",
        source_node_id="detail-a",
        target_node_id="detail-b",
        layer_id="detail",
    ))
    assert document.model.get_node("detail-a").layer_id == "detail"
    assert document.model.get_connection("detail-wire").layer_id == "detail"

    application.execute(UpdateSLDLayerCommand(layer_id="detail", locked=True))
    before = document.layer_state_snapshot()
    with pytest.raises(ValidationError, match="locked SLD layer") as position_error:
        application.execute(SetSLDNodePositionCommand(node_id="detail-a", x=100, y=200))
    assert position_error.value.code == "SLD_LAYER_LOCKED"
    assert position_error.value.details["layer_id"] == "detail"
    with pytest.raises(ValidationError, match="locked SLD layer") as insertion_error:
        application.execute(AddSLDNodeCommand(node_id="blocked", layer_id="detail"))
    assert insertion_error.value.code == "SLD_LAYER_LOCKED"
    assert document.layer_state_snapshot() == before
    assert not document.model.has_node("blocked")


def test_atomic_selection_batch_deletes_mixed_sld_nodes_and_connections_with_one_history_entry():
    application, document = _application()
    application.execute(AddSLDNodeCommand(node_id="selection-a"))
    application.execute(AddSLDNodeCommand(node_id="selection-b"))
    application.execute(AddSLDConnectionCommand(
        connection_id="selection-link",
        source_node_id="selection-a",
        target_node_id="selection-b",
        presentation_owner="engineer",
    ))
    application.clear_history()
    events = []
    application.event_bus.subscribe(SLDPresentationChanged, events.append)

    result = application.execute(DeleteSelectionBatchCommand(
        document_id=document.document_id,
        commands=(
            RemoveSLDNodeCommand(node_id="selection-a"),
            RemoveSLDConnectionCommand(connection_id="selection-link"),
            RemoveSLDNodeCommand(node_id="selection-b"),
        ),
    ))

    assert result.success
    assert not document.model.has_node("selection-a")
    assert not document.model.has_node("selection-b")
    assert not document.model.has_connection("selection-link")
    assert application.undo_count() == 1
    assert len(events) == 1

    application.undo()
    assert document.model.has_node("selection-a")
    assert document.model.has_node("selection-b")
    assert document.model.has_connection("selection-link")
    application.redo()
    assert not document.model.has_node("selection-a")
    assert not document.model.has_node("selection-b")
    assert not document.model.has_connection("selection-link")


def test_atomic_selection_batch_preflights_projection_owned_nodes_before_any_mutation():
    application, document = _application()
    application.execute(AddSLDNodeCommand(node_id="rollback-a"))
    application.execute(AddSLDNodeCommand(node_id="rollback-b"))
    application.execute(AddSLDNodeCommand(
        node_id="projection-owned",
        presentation_owner="projection",
        projection_source="application_read_model",
    ))
    application.execute(AddSLDConnectionCommand(
        connection_id="rollback-link",
        source_node_id="rollback-a",
        target_node_id="rollback-b",
        presentation_owner="engineer",
    ))
    application.clear_history()

    with pytest.raises(ExecutionError):
        application.execute(DeleteSelectionBatchCommand(
            document_id=document.document_id,
            commands=(
                RemoveSLDConnectionCommand(connection_id="rollback-link"),
                RemoveSLDNodeCommand(node_id="projection-owned"),
            ),
        ))

    assert document.model.has_connection("rollback-link")
    assert document.model.has_node("projection-owned")
    assert application.undo_count() == 0
    assert application.redo_count() == 0


def test_atomic_selection_batch_rejects_locked_sld_connection_layer_before_mutation():
    application, document = _application()
    application.execute(CreateSLDLayerCommand(layer_id="locked-selection", name="Locked"))
    application.execute(AddSLDNodeCommand(node_id="locked-a", layer_id="locked-selection"))
    application.execute(AddSLDNodeCommand(node_id="locked-b", layer_id="locked-selection"))
    application.execute(AddSLDConnectionCommand(
        connection_id="locked-link",
        source_node_id="locked-a",
        target_node_id="locked-b",
        layer_id="locked-selection",
        presentation_owner="engineer",
    ))
    application.execute(UpdateSLDLayerCommand(layer_id="locked-selection", locked=True))
    application.clear_history()

    with pytest.raises(ExecutionError):
        application.execute(DeleteSelectionBatchCommand(
            document_id=document.document_id,
            commands=(RemoveSLDConnectionCommand(connection_id="locked-link"),),
        ))

    assert document.model.has_connection("locked-link")
    assert application.undo_count() == 0


def test_atomic_selection_batch_rejects_cross_document_and_unknown_identities():
    application, document = _application()
    application.execute(AddSLDNodeCommand(node_id="batch-known"))
    application.clear_history()

    with pytest.raises(RuntimeError, match="does not target the active document"):
        application.execute(DeleteSelectionBatchCommand(
            document_id="another-document",
            commands=(RemoveSLDNodeCommand(node_id="batch-known"),),
        ))
    with pytest.raises(ExecutionError):
        application.execute(DeleteSelectionBatchCommand(
            document_id=document.document_id,
            commands=(RemoveSLDConnectionCommand(connection_id="missing-connection"),),
        ))

    assert document.model.has_node("batch-known")
    assert application.undo_count() == 0


def test_atomic_selection_batch_rejects_duplicate_and_unsupported_children():
    application, document = _application()
    application.execute(AddSLDNodeCommand(node_id="duplicate-a"))
    application.execute(AddSLDNodeCommand(node_id="duplicate-b"))
    application.clear_history()
    remove_a = RemoveSLDNodeCommand(node_id="duplicate-a")

    with pytest.raises(ExecutionError):
        application.execute(DeleteSelectionBatchCommand(
            document_id=document.document_id,
            commands=(remove_a, RemoveSLDNodeCommand(node_id="duplicate-a")),
        ))
    with pytest.raises(ExecutionError):
        application.execute(DeleteSelectionBatchCommand(
            document_id=document.document_id,
            commands=(remove_a, Command(command_type="connectivity.remove_junction", command_id=uuid4(), payload={"junction_id": "junction-1"})),
        ))

    assert document.model.has_node("duplicate-a")
    assert document.model.has_node("duplicate-b")
    assert application.undo_count() == 0


def test_atomic_selection_batch_rolls_back_sld_removal_when_later_core_wire_child_fails():
    application, document = _application()
    persistence = ProjectPersistenceService()

    def save_project(context, network, presentation, path, presentation_collection=None, **_snapshots):
        return persistence.save(
            context,
            network,
            presentation,
            path,
            presentation_collection=presentation_collection,
        )

    application.project_lifecycle.configure_persistence(
        loader=persistence.load,
        saver=save_project,
    )
    network = application.project_lifecycle.network
    network.add_junction(Junction("batch-junction-a"))
    network.add_junction(Junction("batch-junction-b"))
    endpoint_a = TopologyEndpointReference.junction("batch-junction-a")
    endpoint_b = TopologyEndpointReference.junction("batch-junction-b")
    network.add_simple_wire_connection(
        SimpleWireConnection("batch-core-wire", endpoint_a, endpoint_b)
    )
    application.execute(AddSLDNodeCommand(node_id="rollback-sld-a"))
    application.execute(AddSLDNodeCommand(node_id="rollback-sld-b"))
    application.execute(AddSLDConnectionCommand(
        connection_id="rollback-sld-wire",
        source_node_id="rollback-sld-a",
        target_node_id="rollback-sld-b",
        presentation_owner="engineer",
    ))
    application.clear_history()

    with pytest.raises(ValidationError):
        application.execute(DeleteSelectionBatchCommand(
            document_id=document.document_id,
            commands=(
                RemoveSLDConnectionCommand(connection_id="rollback-sld-wire"),
                RemoveSimpleWireConnectionCommand(
                    connection_id="batch-core-wire",
                    endpoint_a=endpoint_a,
                    endpoint_b=TopologyEndpointReference.junction("wrong-junction"),
                ),
            ),
        ))

    assert document.model.has_connection("rollback-sld-wire")
    assert network.get_simple_wire_connection("batch-core-wire").endpoint_b == endpoint_b
    assert application.undo_count() == 0
    assert application.redo_count() == 0


def test_insertion_rejects_stale_persisted_route_bend_snapshot_before_mutation():
    route = {"routing_mode": "orthogonal", "ownership": "engineer", "points": [[40.0, 20.0], [40.0, 80.0]]}
    stale_snapshot = {
        "routing_mode": "orthogonal",
        "route_ownership": "engineer",
        "points": ((40.0, 20.0), (55.0, 80.0)),
    }

    with pytest.raises(ValidationError) as error:
        SLDService._validate_insertion_route_snapshot(
            connection_id="core-wire-1",
            presentation_id="sld-wire-core-wire-1",
            route_geometry=stale_snapshot,
            route=route,
        )

    assert error.value.code == "INSERTION_ROUTE_GEOMETRY_STALE"
    assert error.value.details["reason"] == "route_points_changed"


def test_insertion_rejects_changed_persisted_routing_mode_before_mutation():
    route = {"routing_mode": "manual", "ownership": "engineer", "points": [[40.0, 20.0]]}
    snapshot = {
        "routing_mode": "orthogonal",
        "route_ownership": "engineer",
        "points": ((40.0, 20.0),),
    }

    with pytest.raises(ValidationError) as error:
        SLDService._validate_insertion_route_snapshot(
            connection_id="core-wire-1",
            presentation_id="sld-wire-core-wire-1",
            route_geometry=snapshot,
            route=route,
        )

    assert error.value.code == "INSERTION_ROUTE_GEOMETRY_STALE"
    assert error.value.details["reason"] == "routing_mode_changed"


def test_insertion_accepts_snapshot_when_persisted_route_bends_and_ownership_match():
    route = {"routing_mode": "orthogonal", "ownership": "engineer", "points": [[40.0, 20.0], [40.0, 80.0]]}
    snapshot = {
        "routing_mode": "orthogonal",
        "route_ownership": "engineer",
        "points": ((40.0, 20.0), (40.0, 80.0)),
    }

    assert SLDService._validate_insertion_route_snapshot(
        connection_id="core-wire-1",
        presentation_id="sld-wire-core-wire-1",
        route_geometry=snapshot,
        route=route,
    ) is None


@pytest.mark.parametrize(
    ("source_id", "replacement_ids", "reason"),
    [
        ("wire-1", ("wire-a", "wire-a"), "distinct"),
        ("wire-1", ("wire-1", "wire-b"), "reuse the source"),
        (" wire-1 ", ("wire-1", "wire-b"), "reuse the source"),
        ("wire-1", ("wire-a", ""), "non-empty strings"),
        ("", ("wire-a", "wire-b"), "source Core connection"),
        ("wire-1", ("wire-a",), "exactly two"),
    ],
)
def test_insertion_rejects_ambiguous_replacement_connection_ids_before_mutation(
    source_id, replacement_ids, reason
):
    with pytest.raises(ValidationError, match=reason):
        SLDService._validate_insertion_replacement_ids(
            source_id, replacement_ids
        )


def test_insertion_accepts_two_distinct_replacement_connection_ids():
    assert SLDService._validate_insertion_replacement_ids(
        "wire-source", ("wire-source-a", "wire-source-b")
    ) == ("wire-source-a", "wire-source-b")


@pytest.mark.parametrize(
    ("failure_stage", "expected_replacement_creations"),
    (("node", 0), ("first_connection", 1), ("second_connection", 2)),
)
def test_application_insertion_rolls_back_core_and_sld_after_partial_sld_projection_creation(
    monkeypatch, failure_stage, expected_replacement_creations
):
    from core.application.commands.insertion_commands import InsertEquipmentIntoConnectionCommand
    from core.application.commands.model_commands import CreateBusCommand
    from core.application.commands.simple_wire_commands import CreateSimpleWireConnectionCommand
    from core.model import EndpointReference
    from ui.equipment.symbol.symbol_base import SymbolBase

    application, document = _application()
    network = application.project_lifecycle.network
    service = application._sld_service
    assert service is not None
    assert service.document is document

    service._endpoint_anchor_resolver = lambda node, _endpoint: node.position
    service._symbol_presentation_factory = lambda _kind: SymbolBase(
        "ct-primary", "ct"
    ).to_dict()

    application.execute(
        CreateBusCommand(
            bus_id="bus-2",
            name="Bus 2",
            nominal_voltage_kv=132.0,
            voltage_pu=1.0,
            angle_deg=0.0,
            frequency_hz=50.0,
            in_service=True,
        )
    )
    endpoint_a = EndpointReference.bus("bus-1", "attachment-0")
    endpoint_b = EndpointReference.bus("bus-2", "attachment-0")
    application.execute(AddSLDNodeCommand(
        node_id="bus-1", equipment_id="bus-1", element_type="BUS", x=0.0, y=0.0,
    ))
    application.execute(AddSLDNodeCommand(
        node_id="bus-2", equipment_id="bus-2", element_type="BUS", x=100.0, y=0.0,
    ))
    application.execute(
        CreateSimpleWireConnectionCommand(
            connection_id="wire-insertion-rollback",
            endpoint_a=endpoint_a,
            endpoint_b=endpoint_b,
            presentation_route={"routing_mode": "direct", "ownership": "auto", "points": []},
        )
    )
    original_sld_connection = document.model.get_connection(
        "sld-wire-wire-insertion-rollback"
    )
    source_endpoint = original_sld_connection.source_endpoint
    target_endpoint = original_sld_connection.target_endpoint
    original_sld_snapshot = original_sld_connection.to_dict()
    original_document_modified = bool(document.modified)
    application.clear_history()
    original_create_node = service.document.model.create_node
    original_create_connection = service.document.model.create_connection
    replacement_creations = 0
    observed_connection_ids = []

    def create_node_then_maybe_fail(*args, **kwargs):
        created = original_create_node(*args, **kwargs)
        node_id = kwargs.get("node_id", args[0] if args else None)
        if failure_stage == "node" and node_id == "sld-core-CT-ROLLBACK":
            raise RuntimeError("simulated failure after partial SLD node creation")
        return created

    def create_connection_then_maybe_fail(*args, **kwargs):
        nonlocal replacement_creations
        connection_id = kwargs.get("connection_id", args[0] if args else None)
        observed_connection_ids.append(connection_id)
        if connection_id != original_sld_connection.connection_id:
            replacement_creations += 1
        created = original_create_connection(*args, **kwargs)
        if (
            failure_stage == "first_connection" and replacement_creations == 1
        ) or (
            failure_stage == "second_connection" and replacement_creations == 2
        ):
            raise RuntimeError(
                f"simulated failure after partial SLD {failure_stage} creation"
            )
        return created

    monkeypatch.setattr(
        service.document.model, "create_node", create_node_then_maybe_fail
    )
    monkeypatch.setattr(
        service.document.model, "create_connection", create_connection_then_maybe_fail
    )

    command = InsertEquipmentIntoConnectionCommand(
        connection_id="wire-insertion-rollback",
        equipment_type="current_transformer",
        equipment_id="CT-ROLLBACK",
        insertion_position=(50.0, 0.0),
        segment_index=0,
        terminal_anchors={"P1": (-5.0, 0.0), "P2": (5.0, 0.0)},
        route_geometry={
            "presentation_id": "sld-wire-wire-insertion-rollback",
            "core_connection_id": "wire-insertion-rollback",
            "source_endpoint": source_endpoint.to_dict(),
            "target_endpoint": target_endpoint.to_dict(),
            "source": (0.0, 0.0),
            "target": (100.0, 0.0),
            "points": (),
            "route_ownership": "auto",
            "routing_mode": "direct",
        },
    )

    with pytest.raises(ExecutionError) as execution_error:
        application.execute(command)

    assert replacement_creations == expected_replacement_creations, (
        f"Expected failure at {failure_stage}; "
        f"observed IDs={observed_connection_ids!r}; "
        f"underlying cause={execution_error.value.cause!r}"
    )
    assert network.connectivity.contains("wire-insertion-rollback")
    assert not network.connectivity.contains("wire-insertion-rollback-A")
    assert not network.connectivity.contains("wire-insertion-rollback-B")
    with pytest.raises(KeyError):
        network.get_by_identity("CT-ROLLBACK")
    assert document.model.get_connection(
        "sld-wire-wire-insertion-rollback"
    ).to_dict() == original_sld_snapshot
    assert bool(document.modified) == original_document_modified
    assert document.model.get_node_by_equipment_id_optional("CT-ROLLBACK") is None
    assert document.model.get_connection_optional(
        "sld-wire-wire-insertion-rollback-A"
    ) is None
    assert document.model.get_connection_optional(
        "sld-wire-wire-insertion-rollback-B"
    ) is None
    assert application.undo_count() == 0
    assert application.redo_count() == 0
    network.validate()



@pytest.mark.parametrize("fail_second_lead", (False, True))
def test_pt_cvt_shunt_projection_is_atomic_and_binds_both_primary_leads(
    monkeypatch, fail_second_lead
) -> None:
    from types import SimpleNamespace

    from core.application.commands.insertion_commands import (
        AttachVoltageInstrumentShuntCommand,
        PrimaryConnectionArrangement,
    )
    from core.application.results import ApplicationResult
    from core.application.transaction import Transaction
    from core.model.endpoint_reference import EndpointReference

    application, document = _application()
    network = application._command_manager.context.network
    application.execute(AddSLDNodeCommand(
        node_id="bus-1", equipment_id="bus-1", element_type="BUS", x=0.0, y=0.0,
    ))
    application.execute(
        CreateBusCommand(
            bus_id="bus-2", name="Bus 2", nominal_voltage_kv=132.0,
            voltage_pu=1.0, angle_deg=0.0, frequency_hz=50.0, in_service=True,
        )
    )
    application.execute(AddSLDNodeCommand(
        node_id="bus-2", equipment_id="bus-2", element_type="BUS", x=100.0, y=0.0,
    ))
    application.clear_history()

    instrument = SimpleNamespace(id="PT-PROJECTION")
    monkeypatch.setattr(network, "get_by_identity", lambda identity: instrument)
    command = AttachVoltageInstrumentShuntCommand(
        equipment_type="potential_transformer",
        equipment_id="PT-PROJECTION",
        primary_endpoint_a=EndpointReference.bus("bus-1", "attachment-0"),
        primary_endpoint_b=EndpointReference.bus("bus-2", "attachment-0"),
        insertion_position=(50.0, 40.0),
        creation_parameters={"primary_voltage_kv": 132.0, "secondary_voltage_v": 110.0},
        primary_connection_arrangement=PrimaryConnectionArrangement.PHASE_TO_PHASE,
        primary_conductor_role_a="A",
        primary_conductor_role_b="B",
    )
    bus_a = {
        "kind": "bus", "object_id": "bus-1", "attachment_id": "attachment-0",
    }
    bus_b = {
        "kind": "bus", "object_id": "bus-2", "attachment_id": "attachment-0",
    }
    pt_a = {
        "kind": "terminal", "object_id": "PT-PROJECTION", "terminal_role": "primary_a",
    }
    pt_b = {
        "kind": "terminal", "object_id": "PT-PROJECTION", "terminal_role": "primary_b",
    }
    metadata = {
        "equipment_id": "PT-PROJECTION",
        "sld_node_id": "sld-pt-projection",
        "equipment_type": "potential_transformer",
        "terminal_mapping": ("primary_a", "primary_b"),
        "shunt_attachment": True,
        "insertion_position": (50.0, 40.0),
        "orientation": 0.0,
        "layer_id": "default",
        "connections": (
            {
                "sld_connection_id": "sld-pt-primary-a",
                "connection_id": "core-pt-primary-a",
                "endpoint_a": bus_a,
                "endpoint_b": pt_a,
                "layer_id": "default",
            },
            {
                "sld_connection_id": "sld-pt-primary-b",
                "connection_id": "core-pt-primary-b",
                "endpoint_a": bus_b,
                "endpoint_b": pt_b,
                "layer_id": "default",
            },
        ),
    }
    result = ApplicationResult.success_result(
        value=instrument, message="PT primary attached", metadata=metadata,
    )

    if fail_second_lead:
        original_create_connection = document.model.create_connection
        attempted: list[str] = []

        def fail_before_second_lead(*args, **kwargs):
            connection_id = kwargs.get("connection_id")
            attempted.append(connection_id)
            if connection_id == "sld-pt-primary-b":
                raise RuntimeError("simulated second PT primary projection failure")
            return original_create_connection(*args, **kwargs)

        monkeypatch.setattr(document.model, "create_connection", fail_before_second_lead)

    transaction = Transaction()
    if fail_second_lead:
        with pytest.raises(RuntimeError, match="second PT primary"):
            application._coordinate_pre_commit(command, result, transaction)
        transaction.rollback()
        assert attempted == ["sld-pt-primary-a", "sld-pt-primary-b"]
        assert document.model.get_node_optional("sld-pt-projection") is None
        assert document.model.get_connection_optional("sld-pt-primary-a") is None
        assert document.model.get_connection_optional("sld-pt-primary-b") is None
        assert application.undo_count() == 0
        return

    application._coordinate_pre_commit(command, result, transaction)
    transaction.commit()
    projected_node = document.model.get_node("sld-pt-projection")
    assert projected_node.equipment_id == "PT-PROJECTION"
    assert projected_node.layer_id == "default"
    lead_a = document.model.get_connection("sld-pt-primary-a")
    lead_b = document.model.get_connection("sld-pt-primary-b")
    assert (lead_a.source_node_id, lead_a.target_node_id) == ("bus-1", "sld-pt-projection")
    assert (lead_b.source_node_id, lead_b.target_node_id) == ("bus-2", "sld-pt-projection")
    assert lead_a.properties["core_connection_id"] == "core-pt-primary-a"
    assert lead_b.properties["core_connection_id"] == "core-pt-primary-b"
    assert lead_a.layer_id == lead_b.layer_id == "default"


def test_pt_cvt_projection_rejects_incomplete_primary_lead_metadata_before_mutation():
    from core.application.commands.insertion_commands import (
        AttachVoltageInstrumentShuntCommand,
        PrimaryConnectionArrangement,
    )
    from core.application.results import ApplicationResult
    from core.application.transaction import Transaction
    from core.model.endpoint_reference import EndpointReference

    application, document = _application()
    command = AttachVoltageInstrumentShuntCommand(
        equipment_type="potential_transformer",
        equipment_id="PT-INCOMPLETE",
        primary_endpoint_a=EndpointReference.bus("bus-1", "attachment-0"),
        primary_endpoint_b=EndpointReference.bus("bus-2", "attachment-0"),
        insertion_position=(50.0, 40.0),
        creation_parameters={"primary_voltage_kv": 132.0, "secondary_voltage_v": 110.0},
        primary_connection_arrangement=PrimaryConnectionArrangement.PHASE_TO_PHASE,
        primary_conductor_role_a="A",
        primary_conductor_role_b="B",
    )
    metadata = {
        "shunt_attachment": True,
        "equipment_type": "potential_transformer",
        "equipment_id": "PT-INCOMPLETE",
        "sld_node_id": "sld-pt-incomplete",
        "terminal_mapping": ("primary_a", "primary_b"),
        "connections": ({
            "sld_connection_id": "sld-pt-only-one-lead",
            "connection_id": "core-pt-only-one-lead",
            "endpoint_a": {
                "kind": "terminal", "object_id": "PT-INCOMPLETE",
                "terminal_role": "primary_a",
            },
            "endpoint_b": {
                "kind": "bus", "object_id": "bus-1",
                "attachment_id": "attachment-0",
            },
            "layer_id": "default",
        },),
    }
    result = ApplicationResult.success_result(
        value=object(), message="incomplete shunt metadata", metadata=metadata,
    )

    with pytest.raises(ValueError, match="exactly two distinct primary terminal mappings and leads"):
        application._coordinate_pre_commit(command, result, Transaction())

    assert document.model.get_node_optional("sld-pt-incomplete") is None
    assert document.model.get_connection_optional("sld-pt-only-one-lead") is None
    assert application.undo_count() == 0


@pytest.mark.parametrize("fail_second_lead", (False, True))
@pytest.mark.parametrize(
    "equipment_type,equipment_id,creation_parameters,terminal_roles",
    (
        (
            "potential_transformer",
            "PT-END-TO-END",
            {"primary_voltage_kv": 132.0, "secondary_voltage_v": 110.0},
            ("primary_a", "primary_b"),
        ),
        (
            "cvt",
            "CVT-END-TO-END",
            {
                "rated_primary_voltage_kv": 132.0,
                "rated_secondary_voltage_v": 110.0,
                "frequency_hz": 50.0,
                "polarity": "NORMAL",
            },
            ("H1", "H2"),
        ),
    ),
)
def test_pt_cvt_shunt_application_command_commits_or_rolls_back_core_and_sld_together(
    monkeypatch, fail_second_lead, equipment_type, equipment_id,
    creation_parameters, terminal_roles
) -> None:
    from core.application.commands.insertion_commands import (
        AttachVoltageInstrumentShuntCommand,
        PrimaryConnectionArrangement,
    )
    from core.model.endpoint_reference import EndpointReference
    from core.network.phase_domain_conductor_network import (
        PhaseDomainConductorNetwork,
        PhaseDomainConductorNode,
        PhaseDomainNodeKind,
    )

    application, document = _application()
    service = application._sld_service
    assert service is not None
    assert service.document is document
    network = application._command_manager.context.network
    application.execute(AddSLDNodeCommand(
        node_id="bus-1", equipment_id="bus-1", element_type="BUS", x=0.0, y=0.0,
    ))
    application.execute(CreateBusCommand(
        bus_id="bus-2", name="Bus 2", nominal_voltage_kv=132.0,
        voltage_pu=1.0, angle_deg=0.0, frequency_hz=50.0, in_service=True,
    ))
    application.execute(AddSLDNodeCommand(
        node_id="bus-2", equipment_id="bus-2", element_type="BUS", x=100.0, y=0.0,
    ))

    endpoint_a = EndpointReference.bus("bus-1", "attachment-0")
    endpoint_b = EndpointReference.bus("bus-2", "attachment-0")
    phase_graph = PhaseDomainConductorNetwork(
        project_id="project-a",
        activation_generation=1,
        topology_revision=int(network.state.topology_revision),
        nodes=(
            PhaseDomainConductorNode(
                node_id="bus-1-A", kind=PhaseDomainNodeKind.BUS_CONDUCTOR,
                conductor_role="A", conductor_id="bus-1:A", bus_id="bus-1",
                topology_reference=TopologyEndpointReference.from_bus(endpoint_a),
            ),
            PhaseDomainConductorNode(
                node_id="bus-2-B", kind=PhaseDomainNodeKind.BUS_CONDUCTOR,
                conductor_role="B", conductor_id="bus-2:B", bus_id="bus-2",
                topology_reference=TopologyEndpointReference.from_bus(endpoint_b),
            ),
        ),
        connections=(),
    )
    monkeypatch.setattr(
        network, "build_phase_domain_conductor_snapshot", lambda: phase_graph,
    )
    # Exclude fixture Bus and SLD setup from the command-history assertions.
    application.clear_history()

    command = AttachVoltageInstrumentShuntCommand(
        equipment_type=equipment_type,
        equipment_id=equipment_id,
        primary_endpoint_a=endpoint_a,
        primary_endpoint_b=endpoint_b,
        insertion_position=(50.0, 40.0),
        creation_parameters=creation_parameters,
        primary_connection_arrangement=PrimaryConnectionArrangement.PHASE_TO_PHASE,
        primary_conductor_role_a="A",
        primary_conductor_role_b="B",
    )
    connection_ids = (
        f"SHUNT-{command.command_id.hex}-A",
        f"SHUNT-{command.command_id.hex}-B",
    )
    if fail_second_lead:
        original_create_connection = service.document.model.create_connection

        def fail_second_projection(*args, **kwargs):
            connection_id = kwargs.get("connection_id", args[0] if args else None)
            if connection_id == f"sld-wire-{connection_ids[1]}":
                raise RuntimeError("injected failure on second PT lead projection")
            return original_create_connection(*args, **kwargs)

        monkeypatch.setattr(document.model, "create_connection", fail_second_projection)
        with pytest.raises(ExecutionError):
            application.execute(command)

        with pytest.raises(KeyError):
            network.get_by_identity(equipment_id)
        assert not any(network.connectivity.contains(item) for item in connection_ids)
        assert document.model.get_node_by_equipment_id_optional(equipment_id) is None
        assert document.model.get_connection_optional(f"sld-wire-{connection_ids[0]}") is None
        assert document.model.get_connection_optional(f"sld-wire-{connection_ids[1]}") is None
        assert application.undo_count() == 0
        return

    result = application.execute(command)
    assert result.success
    instrument = network.get_by_identity(equipment_id)
    assert tuple(
        (terminal.role, terminal.endpoint is not None)
        for terminal in instrument.terminals
        if terminal.role in set(terminal_roles)
    ) == tuple((role, True) for role in terminal_roles)
    if equipment_type == "cvt":
        assert instrument.x1_terminal.endpoint is None
        assert instrument.x2_terminal.endpoint is None
        assert tuple(item.role for item in instrument.secondary_terminals) == ("X1", "X2")
    assert all(network.connectivity.contains(item) for item in connection_ids)

    projected = document.model.get_node_by_equipment_id_optional(equipment_id)
    assert projected is not None
    for connection_id in connection_ids:
        projected_lead = document.model.get_connection(f"sld-wire-{connection_id}")
        assert projected_lead.properties["core_connection_id"] == connection_id
        assert projected_lead.layer_id == "default"

    application.undo(scope_kind="project")
    with pytest.raises(KeyError):
        network.get_by_identity(equipment_id)
    assert not any(network.connectivity.contains(item) for item in connection_ids)
    assert document.model.get_node_by_equipment_id_optional(equipment_id) is None
    assert all(
        document.model.get_connection_optional(f"sld-wire-{item}") is None
        for item in connection_ids
    )

    application.redo(scope_kind="project")
    assert network.get_by_identity(equipment_id).id == instrument.id
    assert all(network.connectivity.contains(item) for item in connection_ids)
    assert document.model.get_node_by_equipment_id_optional(equipment_id) is not None



def test_sld_projected_equipment_and_electrical_insertion_use_correct_history_scope():
    from core.application.commands.insertion_commands import (
        AttachVoltageInstrumentShuntCommand,
        PrimaryConnectionArrangement,
    )
    from core.application.commands.model_commands import CreateBusCommand
    from core.application.commands.simple_wire_commands import CreateSimpleWireConnectionCommand
    from core.model.endpoint_reference import EndpointReference

    application, _document = _application()
    bus_a = EndpointReference.bus("bus-1", "attachment-0")
    bus_b = EndpointReference.bus("bus-2", "attachment-0")
    shunt = AttachVoltageInstrumentShuntCommand(
        equipment_type="potential_transformer",
        equipment_id="PT-HISTORY-SCOPE",
        primary_endpoint_a=bus_a,
        primary_endpoint_b=bus_b,
        insertion_position=(40.0, 50.0),
        creation_parameters={"primary_voltage_kv": 33.0, "secondary_voltage_v": 110.0},
        primary_connection_arrangement=PrimaryConnectionArrangement.PHASE_TO_PHASE,
        primary_conductor_role_a="A",
        primary_conductor_role_b="B",
    )
    projected_bus = CreateBusCommand(
        bus_id="BUS-PRESENTED",
        name="Presented bus",
        nominal_voltage_kv=33.0,
        presentation_x=40.0,
        presentation_y=50.0,
    )
    projected_wire = CreateSimpleWireConnectionCommand(
        connection_id="WIRE-PRESENTED",
        endpoint_a=bus_a,
        endpoint_b=bus_b,
        presentation_route={"routing_mode": "direct", "ownership": "auto", "points": []},
    )

    shunt_scope = application._command_history_scope(shunt)
    bus_scope = application._command_history_scope(projected_bus)
    wire_scope = application._command_history_scope(projected_wire)

    # PT/CVT shunt insertion changes canonical Core equipment and Network
    # topology, so its undo record is project-scoped. Presentation-only bus
    # projection and Simple Wire edits remain scoped to the active SLD document.
    assert shunt_scope["scope_kind"] == "project"
    assert bus_scope["scope_kind"] == "document"
    assert wire_scope["scope_kind"] == "document"
    assert shunt_scope["document_id"] is None
    assert bus_scope["document_id"] == application.presentation.document_id
    assert wire_scope["document_id"] == application.presentation.document_id



def test_locked_sld_layer_rejects_existing_node_and_connection_edits_atomically():
    application, document = _application()
    application.execute(CreateSLDLayerCommand(layer_id="locked-edit", name="Locked edit"))
    application.execute(AddSLDNodeCommand(node_id="locked-edit-a", layer_id="locked-edit", x=1, y=2))
    application.execute(AddSLDNodeCommand(node_id="locked-edit-b", layer_id="locked-edit", x=3, y=4))
    application.execute(AddSLDConnectionCommand(
        connection_id="locked-edit-wire",
        source_node_id="locked-edit-a",
        target_node_id="locked-edit-b",
        layer_id="locked-edit",
    ))
    application.execute(UpdateSLDLayerCommand(layer_id="locked-edit", locked=True))
    before = document.to_dict()
    history_before = application.undo_count()

    from core.application.commands.sld_commands import (
        SetSLDNodePositionCommand,
        SetSLDNodePropertiesCommand,
        SetSLDConnectionRouteCommand,
    )
    attempts = (
        SetSLDNodePositionCommand(node_id="locked-edit-a", x=90, y=80),
        SetSLDNodePropertiesCommand(node_id="locked-edit-a", properties={"labels": {"name": "Changed"}}),
        SetSLDConnectionRouteCommand(connection_id="locked-edit-wire", route={
            "routing_mode": "manual", "ownership": "engineer", "points": [[10, 10]],
        }),
    )
    for command in attempts:
        with pytest.raises(ValidationError, match="locked SLD layer"):
            application.execute(command)
        assert document.to_dict() == before
        assert application.undo_count() == history_before



def test_locked_sld_layer_rejects_annotation_block_changes_and_removal():
    application, document = _application()
    application.execute(CreateSLDLayerCommand(layer_id="locked-notes", name="Locked notes"))
    application.execute(AddSLDNodeCommand(node_id="locked-note-node", layer_id="locked-notes"))
    original = {
        "block_id": "locked-note",
        "node_id": "locked-note-node",
        "fields": ["identity"],
        "visible": True,
        "offset_x": 70.0,
        "offset_y": -20.0,
        "quadrant": "custom",
        "layer_id": "locked-notes",
    }
    from core.application.commands.sld_commands import SetSLDAnnotationBlocksCommand
    application.execute(SetSLDAnnotationBlocksCommand(annotation_blocks=[original]))
    application.execute(UpdateSLDLayerCommand(layer_id="locked-notes", locked=True))
    before = document.to_dict()
    history_before = application.undo_count()

    changed = {**original, "visible": False}
    attempts = (
        SetSLDAnnotationBlocksCommand(annotation_blocks=[changed]),
        SetSLDAnnotationBlocksCommand(annotation_blocks=[]),
    )
    for command in attempts:
        with pytest.raises(ValidationError, match="locked SLD layer"):
            application.execute(command)
        assert document.to_dict() == before
        assert application.undo_count() == history_before

    # An unchanged locked-layer block may be included in a replacement
    # initiated for other unlocked-layer annotations.
    result = application.execute(SetSLDAnnotationBlocksCommand(annotation_blocks=[original]))
    assert result.success
    assert document.to_dict() == before


def test_core_simple_wire_rejects_measurement_secondary_to_bus_or_junction():
    from core.model import CurrentTransformer, EndpointReference
    from core.model.endpoint_reference import EquipmentType

    network = Network()
    bus = Bus("BUS-SECONDARY-BOUNDARY", nominal_voltage_kv=33.0)
    ct = CurrentTransformer("CT-SECONDARY-BOUNDARY")
    network.add_bus(bus)
    network.add_current_transformer(ct)
    network.add_junction(Junction("JUNCTION-SECONDARY-BOUNDARY"))

    secondary = TopologyEndpointReference.from_terminal(
        EndpointReference.terminal(
            equipment_type=EquipmentType("ct"),
            equipment_id=ct.id,
            terminal_role="S1",
        )
    )
    bus_attachment = TopologyEndpointReference.from_bus(
        EndpointReference.bus(bus.id, "attachment-0")
    )
    junction = TopologyEndpointReference.from_junction(
        "JUNCTION-SECONDARY-BOUNDARY"
    )

    for suffix, other in (("bus", bus_attachment), ("junction", junction)):
        with pytest.raises(ValueError, match="Measurement-secondary"):
            network.add_simple_wire_connection(
                SimpleWireConnection(
                    f"wire-secondary-to-{suffix}",
                    secondary,
                    other,
                )
            )

    assert network.connectivity.connections == ()

    primary = TopologyEndpointReference.from_terminal(
        EndpointReference.terminal(
            equipment_type=EquipmentType("ct"),
            equipment_id=ct.id,
            terminal_role="P1",
        )
    )
    network.add_simple_wire_connection(
        SimpleWireConnection(
            "wire-primary-to-junction",
            primary,
            junction,
        )
    )
    assert tuple(item.connection_id for item in network.connectivity.connections) == (
        "wire-primary-to-junction",
    )


def test_draft_network_rejects_measurement_secondary_to_core_junction():
    from core.application.draft.network import (
        DraftConnection,
        DraftEndpointReference,
        DraftNetwork,
    )
    from core.model import CurrentTransformer
    from core.model.endpoint_reference import EquipmentType

    network = Network()
    ct = CurrentTransformer("CT-DRAFT-SECONDARY-BOUNDARY")
    network.add_current_transformer(ct)
    network.add_junction(Junction("JUNCTION-DRAFT-SECONDARY-BOUNDARY"))

    draft = DraftNetwork("project-secondary-boundary", 1)
    secondary = DraftEndpointReference.terminal(
        draft_id=ct.id,
        equipment_type=EquipmentType("ct").value,
        terminal_role="S1",
        scope="core",
    )
    junction = DraftEndpointReference(
        "junction",
        "JUNCTION-DRAFT-SECONDARY-BOUNDARY",
        scope="core",
    )
    connection = DraftConnection(
        "draft-wire-secondary-to-junction",
        secondary,
        junction,
    )

    with pytest.raises(ValueError, match="Measurement-secondary"):
        draft.validate_connection_candidate(connection, network=network)

    assert draft.connections == ()


@pytest.mark.parametrize(
    ("equipment_type", "secondary_role"),
    (
        ("ct", "S1"),
        ("pt", "secondary_a"),
        ("cvt", "X1"),
    ),
)
def test_topology_pair_boundary_rejects_every_measurement_secondary_family(
    equipment_type, secondary_role
):
    from core.model.endpoint_reference import EndpointReference, EquipmentType
    from core.network.electrical_boundary import (
        EndpointCompatibility,
        EndpointCompatibilityError,
    )

    secondary = TopologyEndpointReference.from_terminal(
        EndpointReference.terminal(
            equipment_type=EquipmentType(equipment_type),
            equipment_id=f"{equipment_type.upper()}-SECONDARY",
            terminal_role=secondary_role,
        )
    )
    junction = TopologyEndpointReference.from_junction("JUNCTION-SECONDARY-MATRIX")

    with pytest.raises(EndpointCompatibilityError, match="Measurement-secondary"):
        EndpointCompatibility.validate_topology_pair(secondary, junction)


def test_draft_commit_diagnostics_reject_measurement_secondary_to_core_junction():
    """Restored snapshots must not bypass the secondary-domain rule at commit."""
    from core.application.draft.network import (
        DraftConnection,
        DraftEndpointReference,
        DraftNetwork,
    )
    from core.model import CurrentTransformer
    from core.model.endpoint_reference import EquipmentType

    network = Network()
    ct = CurrentTransformer("CT-RESTORED-SECONDARY-BOUNDARY")
    network.add_current_transformer(ct)
    network.add_junction(Junction("JUNCTION-RESTORED-SECONDARY-BOUNDARY"))

    draft = DraftNetwork("project-restored-secondary-boundary", 1)
    secondary = DraftEndpointReference.terminal(
        draft_id=ct.id,
        equipment_type=EquipmentType("ct").value,
        terminal_role="S1",
        scope="core",
    )
    junction = DraftEndpointReference(
        "junction",
        "JUNCTION-RESTORED-SECONDARY-BOUNDARY",
        scope="core",
    )
    connection = DraftConnection(
        "restored-secondary-to-junction",
        secondary,
        junction,
    )

    # Simulate a deserialized/restored graph: bypass incremental authoring
    # validation and require the commit-boundary diagnostic pass to reject it.
    draft._connections[connection.connection_id] = connection
    diagnostics = draft.validation_diagnostics(network)

    assert any(
        item.code == "connection.endpoint_incompatible"
        and item.connection_id == connection.connection_id
        and "Measurement-secondary" in item.message
        for item in diagnostics
    )


@pytest.mark.parametrize("branch_kind", ("LINE", "CABLE"))
@pytest.mark.parametrize("route_owner", ("auto", "engineer"))
def test_committed_branch_delete_removes_symbol_and_both_leads_and_undo_restores_identity(
    branch_kind: str,
    route_owner: str,
) -> None:
    document = SLDDocument("branch-delete:sld", project_id="branch-delete")
    service = SLDService(document)
    branch_id = f"{branch_kind.lower()}-delete-1"
    branch_node_id = f"sld-branch-{branch_id}"
    source_node_id = "bus-source"
    target_node_id = "bus-target"
    from_connection_id = f"sld-branch-{branch_id}-from"
    to_connection_id = f"sld-branch-{branch_id}-to"

    document.model.create_node(source_node_id, equipment_id="bus-source")
    document.model.create_node(target_node_id, equipment_id="bus-target")
    branch_node = document.model.create_node(
        branch_node_id,
        equipment_id=branch_id,
        properties={"projection_source": "core_transaction"},
    )
    route = {
        "routing_mode": "orthogonal",
        "ownership": route_owner,
        "points": [[10.0, 10.0], [20.0, 10.0]],
    }
    for connection_id, source_id, target_id in (
        (from_connection_id, source_node_id, branch_node_id),
        (to_connection_id, branch_node_id, target_node_id),
    ):
        document.model.create_connection(
            connection_id,
            source_node_id=source_id,
            target_node_id=target_id,
            route=route,
            properties={
                "connection_kind": branch_kind,
                "core_connection_id": branch_id,
                "presentation_owner": "projection",
                "projection_source": "core_transaction",
            },
        )

    original_node = branch_node
    original_connection_snapshots = {
        from_connection_id: document.model.get_connection(from_connection_id).to_dict(),
        to_connection_id: document.model.get_connection(to_connection_id).to_dict(),
    }
    transaction = Transaction()

    assert service.reconcile_connection_delete(
        connection_id=branch_id,
        transaction=transaction,
    ) == ("REMOVED" if route_owner == "auto" else "ORPHANED")
    assert service.reconcile_element_delete(
        equipment_id=branch_id,
        transaction=transaction,
    ) == "REMOVED"

    assert document.model.get_node_optional(branch_node_id) is None
    if route_owner == "auto":
        assert document.model.get_connection_optional(from_connection_id) is None
        assert document.model.get_connection_optional(to_connection_id) is None
    else:
        for connection_id in (from_connection_id, to_connection_id):
            orphan = document.model.get_connection(connection_id)
            assert orphan.properties["lifecycle_state"] == "ORPHANED"
            assert orphan.source_endpoint is None
            assert orphan.target_endpoint is None

    for undo in reversed(transaction.undo_journal()):
        undo()

    restored_node = document.model.get_node(branch_node_id)
    assert restored_node.equipment_id == branch_id
    assert document.model.get_node_optional(branch_node_id) is not None
    for connection_id, snapshot in original_connection_snapshots.items():
        restored = document.model.get_connection(connection_id)
        assert restored.to_dict() == snapshot


@pytest.mark.parametrize("branch_kind", ("LINE", "CABLE"))
@pytest.mark.parametrize("route_owner", ("auto", "engineer"))
def test_application_branch_delete_undo_redo_restores_core_and_sld_as_one_history_entry(
    branch_kind: str,
    route_owner: str,
) -> None:
    network = Network()
    application = create_application(network)
    application.attach_sld_service(SLDService(
        SLDDocument("initial:branch-delete", project_id="initial"),
        symbol_presentation_factory=lambda _element_type: SymbolBase("bus", "bus").to_dict(),
    ))
    application.configure_project_presentation_contract(
        factory=lambda context: SLDDocument(
            f"{context.project_id}:sld", project_id=context.project_id,
        ),
        serializer=lambda value: value.to_dict(),
        deserializer=lambda data: SLDDocument.from_dict(data),
    )
    application.new_project("Branch deletion", project_id="branch-delete")

    application.execute(CreateBusCommand(
        bus_id="BUS-DELETE-A", name="Source", nominal_voltage_kv=11.0,
    ))
    application.execute(CreateBusCommand(
        bus_id="BUS-DELETE-B", name="Target", nominal_voltage_kv=11.0,
    ))
    source = network.get_by_identity("BUS-DELETE-A")
    target = network.get_by_identity("BUS-DELETE-B")
    branch_id = f"{branch_kind.lower()}-application-delete"
    if branch_kind == "LINE":
        branch = Line(
            id=branch_id, endpoint_from=source, endpoint_to=target,
            resistance_ohm=0.12, reactance_ohm=0.24,
        )
        network.add_line(branch)
        delete_command = DeleteLineCommand(line_id=branch_id)
    else:
        branch = Cable(
            branch_id, endpoint_from=source, endpoint_to=target,
            length_km=1.0, r1_ohm_per_km=0.1, x1_ohm_per_km=0.2,
        )
        network.add_cable(branch)
        delete_command = DeleteCableCommand(cable_id=branch_id)

    document = application.presentation
    source_node_id = "sld-core-BUS-DELETE-A"
    target_node_id = "sld-core-BUS-DELETE-B"
    branch_node_id = f"sld-branch-{branch_id}"
    from_connection_id = f"sld-branch-{branch_id}-from"
    to_connection_id = f"sld-branch-{branch_id}-to"
    document.model.create_node(source_node_id, equipment_id="BUS-DELETE-A")
    document.model.create_node(target_node_id, equipment_id="BUS-DELETE-B")
    document.model.create_node(
        branch_node_id,
        equipment_id=branch_id,
        properties={"projection_source": "core_transaction"},
    )
    route = {
        "routing_mode": "orthogonal",
        "ownership": route_owner,
        "points": [[15.0, 20.0], [35.0, 20.0]],
    }
    for connection_id, from_node, to_node in (
        (from_connection_id, source_node_id, branch_node_id),
        (to_connection_id, branch_node_id, target_node_id),
    ):
        document.model.create_connection(
            connection_id,
            source_node_id=from_node,
            target_node_id=to_node,
            route=route,
            properties={
                "connection_kind": branch_kind,
                "core_connection_id": branch_id,
                "presentation_owner": "projection",
                "projection_source": "core_transaction",
            },
        )

    original_node_snapshot = document.model.get_node(branch_node_id).to_dict()
    original_lead_snapshots = {
        connection_id: document.model.get_connection(connection_id).to_dict()
        for connection_id in (from_connection_id, to_connection_id)
    }
    application.clear_history()

    result = application.execute(delete_command)
    assert result.success
    with pytest.raises(KeyError):
        network.get_by_identity(branch_id)
    assert not document.model.has_node(branch_node_id)
    if route_owner == "auto":
        assert not document.model.has_connection(from_connection_id)
        assert not document.model.has_connection(to_connection_id)
    else:
        for connection_id in (from_connection_id, to_connection_id):
            orphan = document.model.get_connection(connection_id)
            assert orphan.properties["lifecycle_state"] == "ORPHANED"
            assert orphan.source_endpoint is None
            assert orphan.target_endpoint is None
    assert application.undo_count() == 1

    application.undo()
    assert network.get_by_identity(branch_id) is branch
    assert document.model.get_node(branch_node_id).to_dict() == original_node_snapshot
    for connection_id, snapshot in original_lead_snapshots.items():
        assert document.model.get_connection(connection_id).to_dict() == snapshot
    assert application.redo_count() == 1

    application.redo()
    with pytest.raises(KeyError):
        network.get_by_identity(branch_id)
    assert not document.model.has_node(branch_node_id)
    if route_owner == "auto":
        assert not document.model.has_connection(from_connection_id)
        assert not document.model.has_connection(to_connection_id)
    else:
        for connection_id in (from_connection_id, to_connection_id):
            orphan = document.model.get_connection(connection_id)
            assert orphan.properties["lifecycle_state"] == "ORPHANED"
            assert orphan.source_endpoint is None
            assert orphan.target_endpoint is None



def _branch_creation_application():
    network = Network()
    application = create_application(network)
    application.attach_sld_service(SLDService(
        SLDDocument("initial:branch-create", project_id="initial"),
        symbol_presentation_factory=lambda _element_type: SymbolBase("bus", "bus").to_dict(),
    ))
    application.configure_project_presentation_contract(
        factory=lambda context: SLDDocument(f"{context.project_id}:sld", project_id=context.project_id),
        serializer=lambda value: value.to_dict(),
        deserializer=lambda data: SLDDocument.from_dict(data),
    )
    application.new_project("Branch creation", project_id="branch-create")
    application.execute(CreateBusCommand(bus_id="BRANCH-SOURCE", name="Source", nominal_voltage_kv=11.0))
    application.execute(CreateBusCommand(bus_id="BRANCH-TARGET", name="Target", nominal_voltage_kv=11.0))
    document = application.presentation
    document.model.create_node("sld-source", equipment_id="BRANCH-SOURCE", x=0.0, y=0.0)
    document.model.create_node("sld-target", equipment_id="BRANCH-TARGET", x=200.0, y=40.0)
    application.clear_history()
    return network, application, document


@pytest.mark.parametrize("branch_kind", ("LINE", "CABLE"))
def test_direct_branch_creation_projects_symbol_and_two_canonical_leads_with_undo_redo(branch_kind):
    network, application, document = _branch_creation_application()
    source = EndpointReference.bus("BRANCH-SOURCE", "attachment-0")
    target = EndpointReference.bus("BRANCH-TARGET", "attachment-0")
    branch_id = f"direct-{branch_kind.lower()}"

    if branch_kind == "LINE":
        command = CreateLineCommand(
            line_id=branch_id,
            endpoint_from=source,
            endpoint_to=target,
            resistance_ohm=0.12,
            reactance_ohm=0.24,
        )
    else:
        command = CreateCableCommand(
            cable_id=branch_id,
            endpoint_from=source,
            endpoint_to=target,
            length_km=1.0,
            r1_ohm_per_km=0.1,
            x1_ohm_per_km=0.2,
        )

    result = application.execute(command)
    assert result.success
    branch_node_id = f"sld-branch-{branch_id}"
    from_id = f"sld-branch-{branch_id}-from"
    to_id = f"sld-branch-{branch_id}-to"
    branch_node = document.model.get_node(branch_node_id)
    assert branch_node.equipment_id == branch_id
    assert branch_node.position == (100.0, 20.0)

    from_lead = document.model.get_connection(from_id)
    to_lead = document.model.get_connection(to_id)
    assert from_lead.source_node_id == "sld-source"
    assert from_lead.target_node_id == branch_node_id
    assert from_lead.source_endpoint.bus_id == "BRANCH-SOURCE"
    assert from_lead.target_endpoint.terminal_role == "FROM"
    assert to_lead.source_node_id == branch_node_id
    assert to_lead.target_node_id == "sld-target"
    assert to_lead.source_endpoint.terminal_role == "TO"
    assert to_lead.target_endpoint.bus_id == "BRANCH-TARGET"
    assert from_lead.properties["core_connection_id"] == branch_id
    assert to_lead.properties["core_connection_id"] == branch_id
    assert from_lead.properties["connection_kind"] == branch_kind
    assert to_lead.properties["connection_kind"] == branch_kind
    assert branch_node.properties["element_type"] == branch_kind.lower()
    assert not any(
        connection.properties.get("connection_kind") == branch_kind
        and connection.connection_id == branch_id
        for connection in document.model.connections
    )
    assert application.undo_count() == 1

    application.undo()
    assert document.model.get_node_optional(branch_node_id) is None
    assert document.model.get_connection_optional(from_id) is None
    assert document.model.get_connection_optional(to_id) is None
    with pytest.raises(KeyError):
        network.get_by_identity(branch_id)

    application.redo()
    assert document.model.get_node(branch_node_id).equipment_id == branch_id
    assert document.model.get_connection(from_id).target_endpoint.terminal_role == "FROM"
    assert document.model.get_connection(to_id).source_endpoint.terminal_role == "TO"
    assert network.get_by_identity(branch_id).id == branch_id
    assert application._sld_service._audit_committed_branch_presentations(
        network, (document,)
    ) == ()


@pytest.mark.parametrize("branch_kind", ("LINE", "CABLE"))
def test_unconnected_branch_creation_with_placement_projects_symbol_without_leads(branch_kind):
    network = Network()
    application = create_application(network)
    application.attach_sld_service(SLDService(
        SLDDocument("initial:unconnected-branch", project_id="initial"),
        symbol_presentation_factory=lambda _element_type: SymbolBase("bus", "bus").to_dict(),
    ))
    application.configure_project_presentation_contract(
        factory=lambda context: SLDDocument(f"{context.project_id}:sld", project_id=context.project_id),
        serializer=lambda value: value.to_dict(),
        deserializer=lambda data: SLDDocument.from_dict(data),
    )
    application.new_project("Unconnected branch", project_id="unconnected-branch")
    application.clear_history()
    branch_id = f"unconnected-{branch_kind.lower()}"
    if branch_kind == "LINE":
        command = CreateLineCommand(
            line_id=branch_id, resistance_ohm=0.1, reactance_ohm=0.2,
            presentation_x=75.0, presentation_y=90.0,
        )
    else:
        command = CreateCableCommand(
            cable_id=branch_id, length_km=1.0, r1_ohm_per_km=0.1,
            x1_ohm_per_km=0.2, presentation_x=75.0, presentation_y=90.0,
        )
    result = application.execute(command)
    assert result.success
    node = application.presentation.model.get_node(f"sld-branch-{branch_id}")
    assert node.equipment_id == branch_id
    assert node.position == (75.0, 90.0)
    assert not any(
        connection.properties.get("core_connection_id") == branch_id
        for connection in application.presentation.model.connections
    )
    assert application._sld_service._audit_committed_branch_presentations(
        network, (application.presentation,)
    ) == ()


def test_sld_node_removal_rejects_implicit_attached_connection_cascade():
    application, document = _application()
    application.execute(AddSLDNodeCommand(node_id="explicit-delete-a"))
    application.execute(AddSLDNodeCommand(node_id="explicit-delete-b"))
    application.execute(AddSLDConnectionCommand(
        connection_id="explicit-delete-link",
        source_node_id="explicit-delete-a",
        target_node_id="explicit-delete-b",
        presentation_owner="engineer",
    ))
    application.clear_history()

    with pytest.raises(ExecutionError):
        application.execute(RemoveSLDNodeCommand(node_id="explicit-delete-a"))

    assert document.model.has_node("explicit-delete-a")
    assert document.model.has_node("explicit-delete-b")
    assert document.model.has_connection("explicit-delete-link")
    assert application.undo_count() == 0
    assert application.redo_count() == 0


def test_sld_selection_delete_requires_explicit_attached_connection_child():
    application, document = _application()
    application.execute(AddSLDNodeCommand(node_id="dependency-delete-a"))
    application.execute(AddSLDNodeCommand(node_id="dependency-delete-b"))
    application.execute(AddSLDConnectionCommand(
        connection_id="dependency-delete-link",
        source_node_id="dependency-delete-a",
        target_node_id="dependency-delete-b",
        presentation_owner="engineer",
    ))
    application.clear_history()

    with pytest.raises(ExecutionError, match="Include every attached connection"):
        application.execute(DeleteSelectionBatchCommand(
            document_id=document.document_id,
            commands=(RemoveSLDNodeCommand(node_id="dependency-delete-a"),),
        ))

    assert document.model.has_node("dependency-delete-a")
    assert document.model.has_connection("dependency-delete-link")
    assert application.undo_count() == 0
    assert application.redo_count() == 0


@pytest.mark.parametrize("end", ("source", "target"))
def test_committed_wire_reconnect_preserves_sld_route_and_identity_through_undo_redo(end):
    application, document = _application()
    for bus_id in ("bus-2", "bus-3"):
        application.execute(CreateBusCommand(
            bus_id=bus_id,
            name=bus_id,
            nominal_voltage_kv=132.0,
            voltage_pu=1.0,
            angle_deg=0.0,
            frequency_hz=50.0,
            in_service=True,
        ))
    for bus_id, x in (("bus-1", 0.0), ("bus-2", 200.0), ("bus-3", 400.0)):
        application.execute(AddSLDNodeCommand(
            node_id=bus_id, equipment_id=bus_id, element_type="BUS", x=x, y=0.0,
        ))

    original_a = TopologyEndpointReference.bus("bus-1", "attachment-0")
    original_b = TopologyEndpointReference.bus("bus-2", "attachment-0")
    replacement_endpoint = TopologyEndpointReference.bus("bus-3", "attachment-0")
    route_points = ((60.0, 0.0), (60.0, 80.0), (160.0, 80.0))
    application.execute(CreateSimpleWireConnectionCommand(
        connection_id="wire-reconnect-route",
        endpoint_a=original_a,
        endpoint_b=original_b,
        presentation_route={
            "routing_mode": "orthogonal",
            "ownership": "engineer",
            "points": [list(point) for point in route_points],
        },
    ))
    presentation_connection = document.model.get_connection(
        "sld-wire-wire-reconnect-route"
    )
    assert presentation_connection.route.points == route_points
    application.clear_history()

    lifecycle = application.project_lifecycle
    result = application.execute(ReconnectSimpleWireConnectionCommand(
        connection_id="wire-reconnect-route",
        expected_endpoint_a=original_a,
        expected_endpoint_b=original_b,
        replacement_endpoint=replacement_endpoint,
        end=end,
        project_id=lifecycle.context.project_id,
        activation_generation=lifecycle.activation_generation,
        document_id=document.document_id,
    ))
    assert result.success
    committed = lifecycle.network.get_simple_wire_connection("wire-reconnect-route")
    expected_a = replacement_endpoint if end == "source" else original_a
    expected_b = replacement_endpoint if end == "target" else original_b
    assert committed.endpoint_a == expected_a
    assert committed.endpoint_b == expected_b
    assert document.model.get_connection("sld-wire-wire-reconnect-route") is presentation_connection
    assert presentation_connection.source_node_id == ("bus-3" if end == "source" else "bus-1")
    assert presentation_connection.target_node_id == ("bus-3" if end == "target" else "bus-2")
    assert presentation_connection.route.points == route_points
    assert presentation_connection.route.routing_mode == "orthogonal"
    assert presentation_connection.properties["core_connection_id"] == "wire-reconnect-route"

    application.undo()
    restored = lifecycle.network.get_simple_wire_connection("wire-reconnect-route")
    assert restored.endpoint_a == original_a
    assert restored.endpoint_b == original_b
    assert document.model.get_connection("sld-wire-wire-reconnect-route") is presentation_connection
    assert presentation_connection.source_node_id == "bus-1"
    assert presentation_connection.target_node_id == "bus-2"
    assert presentation_connection.route.points == route_points

    application.redo()
    redone = lifecycle.network.get_simple_wire_connection("wire-reconnect-route")
    assert redone.endpoint_a == expected_a
    assert redone.endpoint_b == expected_b
    assert presentation_connection.source_node_id == ("bus-3" if end == "source" else "bus-1")
    assert presentation_connection.target_node_id == ("bus-3" if end == "target" else "bus-2")
    assert presentation_connection.route.points == route_points


def test_committed_wire_reconnect_rolls_back_core_when_sld_endpoint_reconciliation_fails(monkeypatch):
    application, document = _application()
    for bus_id in ("bus-2", "bus-3"):
        application.execute(CreateBusCommand(
            bus_id=bus_id, name=bus_id, nominal_voltage_kv=132.0,
            voltage_pu=1.0, angle_deg=0.0, frequency_hz=50.0, in_service=True,
        ))
    for bus_id, x in (("bus-1", 0.0), ("bus-2", 200.0), ("bus-3", 400.0)):
        application.execute(AddSLDNodeCommand(
            node_id=bus_id, equipment_id=bus_id, element_type="BUS", x=x, y=0.0,
        ))
    original_a = TopologyEndpointReference.bus("bus-1", "attachment-0")
    original_b = TopologyEndpointReference.bus("bus-2", "attachment-0")
    replacement = TopologyEndpointReference.bus("bus-3", "attachment-0")
    bends = ((50.0, 0.0), (50.0, 75.0), (150.0, 75.0))
    application.execute(CreateSimpleWireConnectionCommand(
        connection_id="wire-reconnect-rollback",
        endpoint_a=original_a,
        endpoint_b=original_b,
        presentation_route={
            "routing_mode": "orthogonal",
            "ownership": "engineer",
            "points": [list(point) for point in bends],
        },
    ))
    presentation_connection = document.model.get_connection(
        "sld-wire-wire-reconnect-rollback"
    )
    application.clear_history()
    lifecycle = application.project_lifecycle

    def fail_reconciliation(**_kwargs):
        raise RuntimeError("simulated SLD endpoint reconciliation failure")

    monkeypatch.setattr(
        application._sld_service,
        "reconcile_simple_wire_endpoint_reconnection",
        fail_reconciliation,
    )
    with pytest.raises(ExecutionError):
        application.execute(ReconnectSimpleWireConnectionCommand(
            connection_id="wire-reconnect-rollback",
            expected_endpoint_a=original_a,
            expected_endpoint_b=original_b,
            replacement_endpoint=replacement,
            end="target",
            project_id=lifecycle.context.project_id,
            activation_generation=lifecycle.activation_generation,
            document_id=document.document_id,
        ))

    restored = lifecycle.network.get_simple_wire_connection("wire-reconnect-rollback")
    assert restored.endpoint_a == original_a
    assert restored.endpoint_b == original_b
    assert document.model.get_connection("sld-wire-wire-reconnect-rollback") is presentation_connection
    assert presentation_connection.source_node_id == "bus-1"
    assert presentation_connection.target_node_id == "bus-2"
    assert presentation_connection.route.points == bends
    assert application.undo_count() == 0
    assert application.redo_count() == 0


@pytest.mark.parametrize(
    ("branch_kind", "branch_id", "parameters"),
    (
        ("line", "LINE-BUS-BUS", {"resistance_ohm": 0.12, "reactance_ohm": 0.24}),
        ("cable", "CABLE-BUS-BUS", {"length_km": 0.8, "r1_ohm_per_km": 0.08, "x1_ohm_per_km": 0.16}),
    ),
    ids=("bus-line-bus", "bus-cable-bus"),
)
def test_bus_branch_bus_replacement_is_core_and_sld_atomic(
    branch_kind, branch_id, parameters
):
    application, document = _application()
    network = application.project_lifecycle.network
    application.execute(CreateBusCommand(
        bus_id="bus-2", name="Bus 2", nominal_voltage_kv=132.0,
        voltage_pu=1.0, angle_deg=0.0, frequency_hz=50.0, in_service=True,
    ))
    application.execute(AddSLDNodeCommand(
        node_id="sld-bus-1", equipment_id="bus-1", element_type="BUS", x=0.0, y=0.0,
    ))
    application.execute(AddSLDNodeCommand(
        node_id="sld-bus-2", equipment_id="bus-2", element_type="BUS", x=200.0, y=40.0,
    ))

    endpoint_a = TopologyEndpointReference.bus("bus-1", "attachment-0")
    endpoint_b = TopologyEndpointReference.bus("bus-2", "attachment-0")
    application.execute(CreateSimpleWireConnectionCommand(
        connection_id="wire-bus-branch-bus",
        endpoint_a=endpoint_a,
        endpoint_b=endpoint_b,
        presentation_route={
            "routing_mode": "orthogonal",
            "ownership": "engineer",
            "points": [[100.0, 0.0], [100.0, 60.0]],
        },
    ))
    application.clear_history()

    result = application.execute(ReplaceCommittedSimpleWireCommand(
        connection_id="wire-bus-branch-bus",
        endpoint_a=endpoint_a,
        endpoint_b=endpoint_b,
        branch_kind=branch_kind,
        branch_id=branch_id,
        parameters=parameters,
        name=f"{branch_kind.title()} between buses",
    ))

    assert result.success
    assert not network.connectivity.contains("wire-bus-branch-bus")
    branch = network.get_by_identity(branch_id)
    assert branch.id == branch_id
    assert branch.from_endpoint is not None
    assert branch.to_endpoint is not None
    assert application._sld_service._audit_committed_branch_presentations(
        network, (document,)
    ) == ()

    branch_node = document.model.get_node(f"sld-branch-{branch_id}")
    assert branch_node.equipment_id == branch_id
    assert document.model.has_connection(f"sld-branch-{branch_id}-from")
    assert document.model.has_connection(f"sld-branch-{branch_id}-to")

    application.undo()
    assert network.connectivity.contains("wire-bus-branch-bus")
    with pytest.raises(KeyError):
        network.get_by_identity(branch_id)
    assert document.model.has_connection("sld-wire-wire-bus-branch-bus")
    assert not document.model.has_node(f"sld-branch-{branch_id}")

    application.redo()
    assert not network.connectivity.contains("wire-bus-branch-bus")
    assert network.get_by_identity(branch_id).id == branch_id
    assert application._sld_service._audit_committed_branch_presentations(
        network, (document,)
    ) == ()


@pytest.mark.parametrize(
    ("equipment_type", "equipment_id", "creation_parameters", "terminal_roles"),
    (
        (
            "breaker", "BREAKER-BUS-BUS",
            {"voltage_kv": 132.0, "current_a": 2000.0, "interrupting_ka": 31.5, "closed": True},
            ("from", "to"),
        ),
        (
            "disconnector", "DISCONNECTOR-BUS-BUS",
            {"voltage_kv": 132.0, "rated_current_a": 2000.0},
            ("from", "to"),
        ),
        (
            "transformer", "TRANSFORMER-BUS-BUS",
            {
                "r": 0.01, "x": 0.08, "impedance_basis": "engineering",
                "impedance_base_voltage_kv": 132.0, "impedance_base_mva": 100.0,
            },
            ("FROM", "TO"),
        ),
    ),
    ids=("bus-breaker-bus", "bus-disconnector-bus", "bus-transformer-bus"),
)
@pytest.mark.parametrize(
    ("segment_index", "insertion_position", "terminal_anchors"),
    (
        (0, (40.0, 0.0), {"from": (-12.0, 0.0), "to": (12.0, 0.0)}),
        (1, (80.0, 20.0), {"from": (0.0, -12.0), "to": (0.0, 12.0)}),
        (2, (140.0, 40.0), {"from": (-12.0, 0.0), "to": (12.0, 0.0)}),
    ),
    ids=("first-route-segment", "middle-route-segment", "last-route-segment"),
)
def test_bus_switching_or_transformer_bus_series_insertion_is_atomic(
    equipment_type, equipment_id, creation_parameters, terminal_roles,
    segment_index, insertion_position, terminal_anchors,
):
    application, document = _application()
    network = application.project_lifecycle.network
    service = application._sld_service
    service._endpoint_anchor_resolver = lambda node, _endpoint: tuple(node.position)
    service._symbol_presentation_factory = lambda kind: SymbolBase(
        str(kind).lower(), str(kind).lower()
    ).to_dict()

    application.execute(CreateBusCommand(
        bus_id="bus-2", name="Bus 2", nominal_voltage_kv=132.0,
        voltage_pu=1.0, angle_deg=0.0, frequency_hz=50.0, in_service=True,
    ))
    application.execute(AddSLDNodeCommand(
        node_id="sld-bus-1", equipment_id="bus-1", element_type="BUS", x=0.0, y=0.0,
    ))
    application.execute(AddSLDNodeCommand(
        node_id="sld-bus-2", equipment_id="bus-2", element_type="BUS", x=200.0, y=40.0,
    ))
    endpoint_a = TopologyEndpointReference.bus("bus-1", "attachment-0")
    endpoint_b = TopologyEndpointReference.bus("bus-2", "attachment-0")
    # Switching insertion may use only explicit physical conductor inventory.
    # A plain Bus/Simple Wire does not imply ABC construction.
    for bus_id, endpoint in (("bus-1", endpoint_a), ("bus-2", endpoint_b)):
        for role in ("A", "B", "C"):
            application.execute(CreatePhaseDomainNodeCommand(
                node=PhaseDomainConductorNode(
                    node_id=f"{bus_id}:{role}",
                    kind=PhaseDomainNodeKind.BUS_CONDUCTOR,
                    conductor_role=role,
                    conductor_id=f"{bus_id}:{role}",
                    bus_id=bus_id,
                    topology_reference=endpoint,
                )
            ))
    application.execute(CreateSimpleWireConnectionCommand(
        connection_id="wire-series-insertion",
        endpoint_a=endpoint_a,
        endpoint_b=endpoint_b,
        presentation_route={
            "routing_mode": "orthogonal",
            "ownership": "engineer",
            "points": [[80.0, 0.0], [80.0, 40.0]],
        },
    ))
    original_presentation = document.model.get_connection("sld-wire-wire-series-insertion")
    route_geometry = {
        "presentation_id": original_presentation.connection_id,
        "core_connection_id": "wire-series-insertion",
        "source_endpoint": original_presentation.source_endpoint.to_dict(),
        "target_endpoint": original_presentation.target_endpoint.to_dict(),
        "source": (0.0, 0.0),
        "target": (200.0, 40.0),
        "points": ((80.0, 0.0), (80.0, 40.0)),
        "route_ownership": "engineer",
        "routing_mode": "orthogonal",
    }
    application.clear_history()

    result = application.execute(InsertEquipmentIntoConnectionCommand(
        connection_id="wire-series-insertion",
        equipment_type=equipment_type,
        equipment_id=equipment_id,
        insertion_position=insertion_position,
        orientation=0.0,
        creation_parameters=creation_parameters,
        segment_index=segment_index,
        terminal_anchors={
            terminal_roles[0]: terminal_anchors["from"],
            terminal_roles[1]: terminal_anchors["to"],
        },
        route_geometry=route_geometry,
    ))

    assert result.success
    assert not network.connectivity.contains("wire-series-insertion")
    assert network.connectivity.contains("wire-series-insertion-A")
    assert network.connectivity.contains("wire-series-insertion-B")
    inserted = network.get_by_identity(equipment_id)
    terminals = {terminal.role: terminal for terminal in inserted.terminals}
    assert terminals[terminal_roles[0]].endpoint is network.get_by_identity("bus-1")
    assert terminals[terminal_roles[1]].endpoint is network.get_by_identity("bus-2")
    assert not document.model.has_connection("sld-wire-wire-series-insertion")
    assert document.model.has_node(f"sld-core-{equipment_id}")
    assert document.model.has_connection("sld-wire-wire-series-insertion-A")
    assert document.model.has_connection("sld-wire-wire-series-insertion-B")

    application.undo()
    assert network.connectivity.contains("wire-series-insertion")
    assert not network.connectivity.contains("wire-series-insertion-A")
    assert not network.connectivity.contains("wire-series-insertion-B")
    with pytest.raises(KeyError):
        network.get_by_identity(equipment_id)
    assert document.model.has_connection("sld-wire-wire-series-insertion")
    assert not document.model.has_node(f"sld-core-{equipment_id}")

    application.redo()
    assert not network.connectivity.contains("wire-series-insertion")
    assert network.connectivity.contains("wire-series-insertion-A")
    assert network.connectivity.contains("wire-series-insertion-B")
    assert network.get_by_identity(equipment_id).id == equipment_id
    assert document.model.has_node(f"sld-core-{equipment_id}")


def test_connected_bus_selection_delete_is_dependency_closed_and_one_project_undo_redo():
    from ui.sld.sld_controller import SLDController

    application, document = _application()
    application.execute(CreateBusCommand(
        bus_id="bus-2", name="Bus 2", nominal_voltage_kv=132.0,
        voltage_pu=1.0, angle_deg=0.0, frequency_hz=50.0, in_service=True,
    ))
    application.execute(AddSLDNodeCommand(
        node_id="bus-1", equipment_id="bus-1", element_type="BUS", x=0.0, y=0.0,
    ))
    application.execute(AddSLDNodeCommand(
        node_id="bus-2", equipment_id="bus-2", element_type="BUS", x=200.0, y=0.0,
    ))
    endpoint_a = TopologyEndpointReference.bus("bus-1", "attachment-0")
    endpoint_b = TopologyEndpointReference.bus("bus-2", "attachment-0")
    application.execute(CreateSimpleWireConnectionCommand(
        connection_id="wire-delete-connected-bus",
        endpoint_a=endpoint_a,
        endpoint_b=endpoint_b,
        presentation_route={
            "routing_mode": "orthogonal",
            "ownership": "engineer",
            "points": [[80.0, 0.0], [80.0, 40.0]],
        },
    ))
    application.clear_history()

    class _SelectionState:
        selected_node_ids = {"bus-1"}
        selected_connection_ids = set()
        dirty = False

        def clear_selection(self):
            self.selected_node_ids.clear()
            self.selected_connection_ids.clear()

        def mark_dirty(self):
            self.dirty = True

    controller = object.__new__(SLDController)
    controller._state = _SelectionState()
    controller._require_active_document = lambda: document
    controller._require_application = lambda: application

    assert controller.delete_selection() is True
    with pytest.raises(KeyError):
        application.project_lifecycle.network.get_by_id("bus", "bus-1")
    assert not application.project_lifecycle.network.connectivity.contains(
        "wire-delete-connected-bus"
    )
    assert not document.model.has_node("bus-1")
    assert document.model.get_connection_optional(
        "sld-wire-wire-delete-connected-bus"
    ) is None
    assert application._command_manager.undo_count(
        scope_key=application._history_scope_key("project")
    ) == 1

    undone = application.undo(scope_kind="project")
    assert undone is not None and undone.success
    assert application.project_lifecycle.network.get_by_id("bus", "bus-1").id == "bus-1"
    assert application.project_lifecycle.network.connectivity.contains(
        "wire-delete-connected-bus"
    )
    assert document.model.has_node("bus-1")
    restored_presentation = document.model.get_connection(
        "sld-wire-wire-delete-connected-bus"
    )
    assert restored_presentation.properties["core_connection_id"] == "wire-delete-connected-bus"
    assert restored_presentation.route.points == ((80.0, 0.0), (80.0, 40.0))

    redone = application.redo(scope_kind="project")
    assert redone is not None and redone.success
    with pytest.raises(KeyError):
        application.project_lifecycle.network.get_by_id("bus", "bus-1")
    assert not application.project_lifecycle.network.connectivity.contains(
        "wire-delete-connected-bus"
    )
    assert not document.model.has_node("bus-1")


def test_three_ct_stacked_insertion_preserves_series_identity_and_project_undo_redo(tmp_path):
    from core.application.commands.insertion_commands import InsertEquipmentIntoConnectionCommand
    from core.application.commands.model_commands import CreateBusCommand
    from core.application.commands.simple_wire_commands import CreateSimpleWireConnectionCommand
    from core.model.endpoint_reference import EndpointReference

    application, document = _application()
    network = application.project_lifecycle.network
    service = application._sld_service
    assert service is not None
    service._endpoint_anchor_resolver = lambda node, _endpoint: tuple(node.position)
    service._symbol_presentation_factory = lambda _kind: SymbolBase(
        "ct-primary", "ct"
    ).to_dict()

    application.execute(CreateBusCommand(
        bus_id="bus-2", name="Bus 2", nominal_voltage_kv=132.0,
        voltage_pu=1.0, angle_deg=0.0, frequency_hz=50.0, in_service=True,
    ))
    application.execute(AddSLDNodeCommand(
        node_id="bus-1", equipment_id="bus-1", element_type="BUS", x=0.0, y=0.0,
    ))
    application.execute(AddSLDNodeCommand(
        node_id="bus-2", equipment_id="bus-2", element_type="BUS", x=300.0, y=0.0,
    ))
    application.execute(CreateSimpleWireConnectionCommand(
        connection_id="wire-three-ct",
        endpoint_a=EndpointReference.bus("bus-1", "attachment-0"),
        endpoint_b=EndpointReference.bus("bus-2", "attachment-0"),
        presentation_route={"routing_mode": "direct", "ownership": "auto", "points": []},
    ))

    def insert_ct(connection_id, equipment_id, x):
        presentation = document.model.get_connection(f"sld-wire-{connection_id}")
        source_node = document.model.get_node(presentation.source_node_id)
        target_node = document.model.get_node(presentation.target_node_id)
        route = presentation.route
        command = InsertEquipmentIntoConnectionCommand(
            connection_id=connection_id,
            equipment_type="current_transformer",
            equipment_id=equipment_id,
            insertion_position=(x, 0.0),
            terminal_anchors={"P1": (-5.0, 0.0), "P2": (5.0, 0.0)},
            route_geometry={
                "presentation_id": presentation.connection_id,
                "core_connection_id": connection_id,
                "source_endpoint": presentation.source_endpoint.to_dict(),
                "target_endpoint": presentation.target_endpoint.to_dict(),
                "source": tuple(source_node.position),
                "target": tuple(target_node.position),
                "points": route.points,
                "route_ownership": route.ownership,
                "routing_mode": route.routing_mode,
            },
        )
        result = application.execute(command)
        assert result.success, result.message

    application.clear_history()
    insert_ct("wire-three-ct", "CT-1", 150.0)
    # The next insertion targets the first replacement lead, so the existing
    # CT primary is the second endpoint of the selected connection.
    insert_ct("wire-three-ct-A", "CT-2", 75.0)
    # The final insertion is between two CT primary terminals, exercising
    # both endpoint orientations in the same three-device series chain.
    insert_ct("wire-three-ct-A-B", "CT-3", 112.5)

    ct1 = network.get_by_identity("CT-1")
    ct2 = network.get_by_identity("CT-2")
    ct3 = network.get_by_identity("CT-3")
    terminals1 = {terminal.role: terminal for terminal in ct1.terminals}
    terminals2 = {terminal.role: terminal for terminal in ct2.terminals}
    terminals3 = {terminal.role: terminal for terminal in ct3.terminals}

    assert terminals1["P1"].endpoint is None
    assert terminals1["P2"].endpoint is network.get_by_identity("bus-2")
    assert terminals2["P1"].endpoint is network.get_by_identity("bus-1")
    assert terminals2["P2"].endpoint is None
    assert terminals3["P1"].endpoint is None
    assert terminals3["P2"].endpoint is None

    active_wire_ids = (
        "wire-three-ct-A-A",
        "wire-three-ct-A-B-A",
        "wire-three-ct-A-B-B",
        "wire-three-ct-B",
    )
    for connection_id in active_wire_ids:
        assert network.connectivity.contains(connection_id)
        assert document.model.has_connection(f"sld-wire-{connection_id}")

    expected_lineage = {
        "CT-1": ("wire-three-ct", ("wire-three-ct",), 1, "wire-three-ct"),
        "CT-2": ("wire-three-ct", ("wire-three-ct", "wire-three-ct-A"), 2, "wire-three-ct-A"),
        "CT-3": ("wire-three-ct", ("wire-three-ct", "wire-three-ct-A", "wire-three-ct-A-B"), 3, "wire-three-ct-A-B"),
    }
    for equipment_id, expected in expected_lineage.items():
        node = document.model.get_node(f"sld-core-{equipment_id}")
        assert (
            node.properties["insertion_root_connection_id"],
            tuple(node.properties["insertion_lineage"]),
            node.properties["insertion_depth"],
            node.properties["insertion_parent_connection_id"],
        ) == expected

    expected_wire_lineage = {
        "wire-three-ct-A-A": ("wire-three-ct", ("wire-three-ct", "wire-three-ct-A"), 2, "wire-three-ct-A"),
        "wire-three-ct-A-B-A": ("wire-three-ct", ("wire-three-ct", "wire-three-ct-A", "wire-three-ct-A-B"), 3, "wire-three-ct-A-B"),
        "wire-three-ct-A-B-B": ("wire-three-ct", ("wire-three-ct", "wire-three-ct-A", "wire-three-ct-A-B"), 3, "wire-three-ct-A-B"),
        "wire-three-ct-B": ("wire-three-ct", ("wire-three-ct",), 1, "wire-three-ct"),
    }
    for connection_id, expected in expected_wire_lineage.items():
        connection = document.model.get_connection(f"sld-wire-{connection_id}")
        assert (
            connection.properties["insertion_root_connection_id"],
            tuple(connection.properties["insertion_lineage"]),
            connection.properties["insertion_depth"],
            connection.properties["insertion_parent_connection_id"],
        ) == expected

    assert not network.connectivity.contains("wire-three-ct")
    assert not network.connectivity.contains("wire-three-ct-A")
    assert not network.connectivity.contains("wire-three-ct-A-B")
    assert all(document.model.has_node(f"sld-core-{equipment_id}") for equipment_id in ("CT-1", "CT-2", "CT-3"))
    network.validate()
    assert application.undo_count() == 3

    application.undo()
    assert network.connectivity.contains("wire-three-ct-A-B")
    with pytest.raises(KeyError):
        network.get_by_identity("CT-3")
    assert document.model.has_connection("sld-wire-wire-three-ct-A-B")
    assert not document.model.has_node("sld-core-CT-3")

    application.undo()
    assert network.connectivity.contains("wire-three-ct-A")
    with pytest.raises(KeyError):
        network.get_by_identity("CT-2")
    assert document.model.has_connection("sld-wire-wire-three-ct-A")
    assert not document.model.has_node("sld-core-CT-2")

    application.undo()
    assert network.connectivity.contains("wire-three-ct")
    for equipment_id in ("CT-1", "CT-2", "CT-3"):
        with pytest.raises(KeyError):
            network.get_by_identity(equipment_id)
        assert not document.model.has_node(f"sld-core-{equipment_id}")
    assert application.redo_count() == 3

    application.redo()
    application.redo()
    application.redo()
    for equipment_id in ("CT-1", "CT-2", "CT-3"):
        assert network.get_by_identity(equipment_id).id == equipment_id
        assert document.model.has_node(f"sld-core-{equipment_id}")
    for connection_id in active_wire_ids:
        assert network.connectivity.contains(connection_id)
        assert document.model.has_connection(f"sld-wire-{connection_id}")
    assert application.undo_count() == 3
    network.validate()

    package_path = tmp_path / "three-ct-series.gridforge"
    application.save_project(str(package_path))
    saved_project_id = application.project_lifecycle.context.project_id
    application.open_project(str(package_path))

    restored_network = application.project_lifecycle.network
    restored_document = application.presentation
    assert application.project_lifecycle.context.project_id == saved_project_id
    assert {restored_network.get_by_identity(equipment_id).id for equipment_id in ("CT-1", "CT-2", "CT-3")} == {
        "CT-1", "CT-2", "CT-3",
    }
    assert restored_network.connectivity.contains("wire-three-ct-A-A")
    assert restored_network.connectivity.contains("wire-three-ct-A-B-A")
    assert restored_network.connectivity.contains("wire-three-ct-A-B-B")
    assert restored_network.connectivity.contains("wire-three-ct-B")
    assert not restored_network.connectivity.contains("wire-three-ct")
    assert not restored_network.connectivity.contains("wire-three-ct-A")
    assert not restored_network.connectivity.contains("wire-three-ct-A-B")
    assert all(
        restored_document.model.has_node(f"sld-core-{equipment_id}")
        for equipment_id in ("CT-1", "CT-2", "CT-3")
    )
    for equipment_id, expected in expected_lineage.items():
        node = restored_document.model.get_node(f"sld-core-{equipment_id}")
        assert (
            node.properties["insertion_root_connection_id"],
            tuple(node.properties["insertion_lineage"]),
            node.properties["insertion_depth"],
            node.properties["insertion_parent_connection_id"],
        ) == expected
    for connection_id, expected in expected_wire_lineage.items():
        connection = restored_document.model.get_connection(f"sld-wire-{connection_id}")
        assert (
            connection.properties["insertion_root_connection_id"],
            tuple(connection.properties["insertion_lineage"]),
            connection.properties["insertion_depth"],
            connection.properties["insertion_parent_connection_id"],
        ) == expected
    for equipment_id in ("CT-1", "CT-2", "CT-3"):
        ct = restored_network.get_by_identity(equipment_id)
        assert {terminal.role for terminal in ct.terminals} >= {"P1", "P2"}
    restored_network.validate()


@pytest.mark.parametrize("failure_child_index", (1, 2, 3, 4, 5, 6))
def test_application_ct_insertion_rolls_back_at_each_core_child_command_boundary(
    monkeypatch, failure_child_index
):
    """Every failed Core child boundary must roll back all earlier insertion mutations."""
    from core.application.command_manager import CommandManager
    from core.application.commands.insertion_commands import InsertEquipmentIntoConnectionCommand
    from core.application.commands.model_commands import CreateBusCommand
    from core.application.commands.simple_wire_commands import CreateSimpleWireConnectionCommand
    from core.model import EndpointReference
    from ui.equipment.symbol.symbol_base import SymbolBase

    original_execute_in_transaction = CommandManager.execute_in_transaction
    child_command_names = []
    injection_enabled = [False]

    def fail_at_selected_child(manager, child_command, transaction):
        if injection_enabled[0]:
            child_command_names.append(type(child_command).__name__)
            if len(child_command_names) == failure_child_index:
                raise RuntimeError(
                    f"injected Core child-command failure at boundary {failure_child_index}"
                )
        return original_execute_in_transaction(manager, child_command, transaction)

    # ElectricalInsertionService captures this bound method during composition.
    # Patch the class before creating the Application so its executor uses the injector.
    monkeypatch.setattr(CommandManager, "execute_in_transaction", fail_at_selected_child)
    application, document = _application()
    network = application.project_lifecycle.network
    service = application._sld_service
    assert service is not None
    service._endpoint_anchor_resolver = lambda node, _endpoint: node.position
    service._symbol_presentation_factory = lambda _kind: SymbolBase(
        "ct-primary", "ct"
    ).to_dict()

    application.execute(
        CreateBusCommand(
            bus_id="bus-2",
            name="Bus 2",
            nominal_voltage_kv=132.0,
            voltage_pu=1.0,
            angle_deg=0.0,
            frequency_hz=50.0,
            in_service=True,
        )
    )
    endpoint_a = EndpointReference.bus("bus-1", "attachment-0")
    endpoint_b = EndpointReference.bus("bus-2", "attachment-0")
    application.execute(AddSLDNodeCommand(
        node_id="bus-1", equipment_id="bus-1", element_type="BUS", x=0.0, y=0.0,
    ))
    application.execute(AddSLDNodeCommand(
        node_id="bus-2", equipment_id="bus-2", element_type="BUS", x=100.0, y=0.0,
    ))
    application.execute(
        CreateSimpleWireConnectionCommand(
            connection_id="wire-core-child-rollback",
            endpoint_a=endpoint_a,
            endpoint_b=endpoint_b,
            presentation_route={"routing_mode": "direct", "ownership": "auto", "points": []},
        )
    )
    original_sld_connection = document.model.get_connection(
        "sld-wire-wire-core-child-rollback"
    )
    original_sld_snapshot = original_sld_connection.to_dict()
    source_endpoint = original_sld_connection.source_endpoint
    target_endpoint = original_sld_connection.target_endpoint
    application.clear_history()

    command = InsertEquipmentIntoConnectionCommand(
        connection_id="wire-core-child-rollback",
        equipment_type="current_transformer",
        equipment_id="CT-CORE-CHILD-ROLLBACK",
        insertion_position=(50.0, 0.0),
        segment_index=0,
        terminal_anchors={"P1": (-5.0, 0.0), "P2": (5.0, 0.0)},
        route_geometry={
            "presentation_id": "sld-wire-wire-core-child-rollback",
            "core_connection_id": "wire-core-child-rollback",
            "source_endpoint": source_endpoint.to_dict(),
            "target_endpoint": target_endpoint.to_dict(),
            "source": (0.0, 0.0),
            "target": (100.0, 0.0),
            "points": (),
            "route_ownership": "auto",
            "routing_mode": "direct",
        },
    )

    injection_enabled[0] = True
    with pytest.raises(ExecutionError):
        application.execute(command)

    expected_child_commands = (
        "CreateCurrentTransformerCommand",
        "ConnectTerminalCommand",
        "ConnectTerminalCommand",
        "RemoveSimpleWireConnectionCommand",
        "CreateSimpleWireConnectionCommand",
        "CreateSimpleWireConnectionCommand",
    )
    assert tuple(child_command_names) == expected_child_commands[:failure_child_index]
    assert network.connectivity.contains("wire-core-child-rollback")
    assert not network.connectivity.contains("wire-core-child-rollback-A")
    assert not network.connectivity.contains("wire-core-child-rollback-B")
    with pytest.raises(KeyError):
        network.get_by_identity("CT-CORE-CHILD-ROLLBACK")
    assert document.model.get_connection(
        "sld-wire-wire-core-child-rollback"
    ).to_dict() == original_sld_snapshot
    assert document.model.get_node_by_equipment_id_optional(
        "CT-CORE-CHILD-ROLLBACK"
    ) is None
    assert document.model.get_connection_optional(
        "sld-wire-wire-core-child-rollback-A"
    ) is None
    assert document.model.get_connection_optional(
        "sld-wire-wire-core-child-rollback-B"
    ) is None
    assert application.undo_count() == 0
    assert application.redo_count() == 0
    network.validate()


@pytest.mark.parametrize(
    "compensation_boundary",
    ("replacement_a", "replacement_a_interruption", "replacement_b", "inserted_node", "original_connection"),
)
def test_application_marks_integrity_degraded_for_each_sld_insertion_compensation_failure(
    monkeypatch, compensation_boundary
):
    """Every independent SLD inverse is attempted; any failed inverse degrades the Application."""
    from core.application.commands.insertion_commands import InsertEquipmentIntoConnectionCommand
    from core.application.commands.model_commands import CreateBusCommand
    from core.application.commands.simple_wire_commands import CreateSimpleWireConnectionCommand
    from core.model import EndpointReference
    from ui.equipment.symbol.symbol_base import SymbolBase

    application, document = _application()
    network = application.project_lifecycle.network
    service = application._sld_service
    manager = application._command_manager
    assert service is not None
    assert service.document is document

    service._endpoint_anchor_resolver = lambda node, _endpoint: node.position
    service._symbol_presentation_factory = lambda _kind: SymbolBase(
        "ct-primary", "ct"
    ).to_dict()

    application.execute(
        CreateBusCommand(
            bus_id="bus-2", name="Bus 2", nominal_voltage_kv=132.0,
            voltage_pu=1.0, angle_deg=0.0, frequency_hz=50.0, in_service=True,
        )
    )
    endpoint_a = EndpointReference.bus("bus-1", "attachment-0")
    endpoint_b = EndpointReference.bus("bus-2", "attachment-0")
    application.execute(AddSLDNodeCommand(
        node_id="bus-1", equipment_id="bus-1", element_type="BUS", x=0.0, y=0.0,
    ))
    application.execute(AddSLDNodeCommand(
        node_id="bus-2", equipment_id="bus-2", element_type="BUS", x=100.0, y=0.0,
    ))
    application.execute(
        CreateSimpleWireConnectionCommand(
            connection_id="wire-compensation-matrix",
            endpoint_a=endpoint_a,
            endpoint_b=endpoint_b,
            presentation_route={"routing_mode": "direct", "ownership": "auto", "points": []},
        )
    )
    original = document.model.get_connection("sld-wire-wire-compensation-matrix")
    source_endpoint = original.source_endpoint
    target_endpoint = original.target_endpoint
    original_snapshot = original.to_dict()
    application.clear_history()
    document.mark_clean()

    original_create_connection = document.model.create_connection
    original_remove_connection = document.model.remove_connection
    original_remove_node = document.model.remove_node
    original_restore_snapshot = service._restore_connection_snapshot
    replacement_count = 0

    def create_then_fail_after_second(*args, **kwargs):
        nonlocal replacement_count
        connection_id = kwargs.get("connection_id", args[0] if args else None)
        if connection_id != original.connection_id:
            replacement_count += 1
        created = original_create_connection(*args, **kwargs)
        if replacement_count == 2:
            raise RuntimeError("injected failure after second replacement projection")
        return created

    def fail_selected_connection_compensation(connection_id):
        if compensation_boundary == "replacement_a" and connection_id == "sld-wire-wire-compensation-matrix-A":
            raise RuntimeError("injected compensation failure removing replacement A")
        if compensation_boundary == "replacement_a_interruption" and connection_id == "sld-wire-wire-compensation-matrix-A":
            raise KeyboardInterrupt("injected interruption during replacement A compensation")
        if compensation_boundary == "replacement_b" and connection_id == "sld-wire-wire-compensation-matrix-B":
            raise RuntimeError("injected compensation failure removing replacement B")
        return original_remove_connection(connection_id)

    def fail_selected_node_compensation(node_id):
        if compensation_boundary == "inserted_node" and node_id == "CT-COMPENSATION-MATRIX":
            raise RuntimeError("injected compensation failure removing inserted CT node")
        return original_remove_node(node_id)

    def fail_selected_original_restore(snapshot):
        if (
            compensation_boundary == "original_connection"
            and snapshot.get("connection_id") == original.connection_id
        ):
            raise RuntimeError("injected compensation failure restoring original SLD connection")
        return original_restore_snapshot(snapshot)

    monkeypatch.setattr(document.model, "create_connection", create_then_fail_after_second)
    monkeypatch.setattr(document.model, "remove_connection", fail_selected_connection_compensation)
    monkeypatch.setattr(document.model, "remove_node", fail_selected_node_compensation)
    monkeypatch.setattr(service, "_restore_connection_snapshot", fail_selected_original_restore)

    command = InsertEquipmentIntoConnectionCommand(
        connection_id="wire-compensation-matrix",
        equipment_type="current_transformer",
        equipment_id="CT-COMPENSATION-MATRIX",
        insertion_position=(50.0, 0.0),
        segment_index=0,
        terminal_anchors={"P1": (-5.0, 0.0), "P2": (5.0, 0.0)},
        route_geometry={
            "presentation_id": "sld-wire-wire-compensation-matrix",
            "core_connection_id": "wire-compensation-matrix",
            "source_endpoint": source_endpoint.to_dict(),
            "target_endpoint": target_endpoint.to_dict(),
            "source": (0.0, 0.0),
            "target": (100.0, 0.0),
            "points": (),
            "route_ownership": "auto",
            "routing_mode": "direct",
        },
    )

    if compensation_boundary == "replacement_a_interruption":
        with pytest.raises(BaseExceptionGroup):
            application.execute(command)
    else:
        with pytest.raises(ExecutionError) as rollback_error:
            application.execute(command)
        assert rollback_error.value.code == "TRANSACTION_ROLLBACK_FAILED"
    assert manager.integrity_state == "DEGRADED"
    assert manager.integrity_error is not None
    assert manager.recovery_record is not None
    assert manager.recovery_record["integrity_state"] == "DEGRADED"
    assert application.is_read_only_degraded
    assert application.recovery_status.recovery_required
    # No unsaved recovery-artifact writer is configured. The diagnostic is not
    # a durable snapshot; recovery must use the last canonical saved package.
    assert not application.recovery_status.recovery_artifact_available
    assert manager.history.undo_count() == 0

    # A single failed inverse must not prevent the remaining independent
    # cleanup operations from being attempted.
    assert (
        document.model.get_connection_optional("sld-wire-wire-compensation-matrix-A") is not None
    ) == (compensation_boundary in {"replacement_a", "replacement_a_interruption"})
    assert (
        document.model.get_connection_optional("sld-wire-wire-compensation-matrix-B") is not None
    ) == (compensation_boundary == "replacement_b")
    assert (
        document.model.get_node_optional("CT-COMPENSATION-MATRIX") is not None
    ) == (compensation_boundary == "inserted_node")
    restored_original = document.model.get_connection_optional(
        "sld-wire-wire-compensation-matrix"
    )
    if compensation_boundary == "original_connection":
        assert restored_original is None
    else:
        assert restored_original.to_dict() == original_snapshot

    # Failed compensation must not run the clean-state rollback finalizer.
    assert document.modified

    with pytest.raises(ExecutionError) as blocked:
        application.execute(
            CreateBusCommand(
                bus_id="bus-after-degraded",
                name="Must remain blocked",
                nominal_voltage_kv=132.0,
                voltage_pu=1.0,
                angle_deg=0.0,
                frequency_hz=50.0,
                in_service=True,
            )
        )
    assert blocked.value.code == "COMMAND_MANAGER_DEGRADED"
    with pytest.raises(KeyError):
        network.get_by_identity("bus-after-degraded")
