"""R3 project lifecycle integration tests."""

import pytest

from core.application.bootstrap import create_application
from core.application.project_presentation import ProjectPresentationCollection
from core.application.commands.sld_commands import SetSLDNodePositionCommand
from core.application.commands.simple_wire_commands import CreateSimpleWireConnectionCommand, ReconnectSimpleWireConnectionCommand
from core.application.services.sld_service import SLDService
from core.model.bus import Bus
from core.network import Network
from core.network.topology_endpoint_reference import TopologyEndpointReference
from ui.sld.sld_document import SLDDocument


def _network() -> Network:
    network = Network()
    network.add_bus(Bus("BUS-001", name="Bus 1", nominal_voltage_kv=132.0))
    network.add_bus(Bus("BUS-002", name="Bus 2", nominal_voltage_kv=33.0))
    return network


def _presentation(project_id: str = "PROJECT-001") -> SLDDocument:
    document = SLDDocument(document_id="SLD-001", name="Main SLD", project_id=project_id)
    document.model.create_node("SLD-NODE-001", "BUS-001", 100.0, 200.0)
    document.model.create_node("SLD-NODE-002", "BUS-002", 400.0, 300.0)
    return document


def _serializer(document: SLDDocument) -> dict:
    # Modified/dirty is transient lifecycle state, not canonical SLD data.
    return document.to_dict()


def _deserializer(data: dict) -> SLDDocument:
    return SLDDocument.from_dict(data)


def _serialize_collection(collection: ProjectPresentationCollection) -> dict:
    return {
        "schema": 1,
        "documents": [document.to_dict() for document in collection.documents],
        "active_document_id": collection.active_document_id,
    }


def _deserialize_collection(data: dict) -> ProjectPresentationCollection:
    documents = tuple(SLDDocument.from_dict(item) for item in data["documents"])
    return ProjectPresentationCollection.ordered(
        documents,
        data["active_document_id"],
    )


def _configure_collection_persistence(application, presentation: SLDDocument) -> None:
    lifecycle = application.project_lifecycle
    lifecycle.configure_presentation_collection_contract(
        serializer=_serialize_collection,
        deserializer=_deserialize_collection,
        activator=lambda _context, _collection: None,
    )
    lifecycle.configure_presentation_collection_snapshot_provider(
        lambda: ProjectPresentationCollection.single(presentation)
    )


def test_save_open_restores_sld_and_reopens_clean(tmp_path):
    application = create_application(_network())
    presentation = _presentation(application.project_lifecycle.context.project_id)
    application.attach_sld_service(SLDService(presentation))
    application.configure_project_presentation(
        presentation=presentation,
        serializer=_serializer,
        deserializer=_deserializer,
    )
    _configure_collection_persistence(application, presentation)

    path = tmp_path / "lifecycle.gridforge"
    application.save_project_as(str(path))
    assert application.is_dirty is False

    result = application.execute(SetSLDNodePositionCommand(node_id="SLD-NODE-001", x=777.0, y=888.0))
    assert result.success is True
    assert application.is_dirty is True

    application.save_project()
    assert application.is_dirty is False
    application.close_project()
    assert application.project_lifecycle.has_project is False

    application.open_project(str(path))
    restored = application.presentation
    assert isinstance(restored, SLDDocument)
    assert restored.model.get_node("SLD-NODE-001").equipment_id == "BUS-001"
    assert restored.model.get_node("SLD-NODE-001").position == (777.0, 888.0)
    assert application.is_dirty is False


def test_failed_presentation_serialization_does_not_mark_project_clean(tmp_path):
    application = create_application(_network())
    presentation = _presentation(application.project_lifecycle.context.project_id)
    application.attach_sld_service(SLDService(presentation))
    application.configure_project_presentation(
        presentation=presentation,
        serializer=_serializer,
        deserializer=_deserializer,
    )
    _configure_collection_persistence(application, presentation)
    path = tmp_path / "lifecycle.gridforge"
    application.save_project_as(str(path))

    result = application.execute(SetSLDNodePositionCommand(node_id="SLD-NODE-001", x=901.0, y=902.0))
    assert result.success is True
    assert application.is_dirty is True

    def failing_serializer(_document: SLDDocument) -> dict:
        raise RuntimeError("serialization failure")

    application.project_lifecycle.configure_presentation_collection_contract(
        serializer=lambda _collection: failing_serializer(_document=presentation),
        deserializer=_deserialize_collection,
        activator=lambda _context, _collection: None,
    )
    with pytest.raises(RuntimeError, match="serialization failure"):
        application.save_project()
    assert application.is_dirty is True


def test_reconnected_wire_route_and_identity_survive_project_save_close_and_reopen(tmp_path):
    network = _network()
    network.add_bus(Bus("BUS-003", name="Bus 3", nominal_voltage_kv=132.0))
    application = create_application(network)
    presentation = _presentation(application.project_lifecycle.context.project_id)
    presentation.model.create_node("SLD-NODE-003", "BUS-003", 700.0, 200.0)
    application.attach_sld_service(SLDService(presentation))
    application.configure_project_presentation(
        presentation=presentation,
        serializer=_serializer,
        deserializer=_deserializer,
    )
    _configure_collection_persistence(application, presentation)

    original_a = TopologyEndpointReference.bus("BUS-001", "attachment-0")
    original_b = TopologyEndpointReference.bus("BUS-002", "attachment-0")
    replacement = TopologyEndpointReference.bus("BUS-003", "attachment-0")
    route_points = ((160.0, 200.0), (160.0, 260.0), (340.0, 260.0))
    application.execute(CreateSimpleWireConnectionCommand(
        connection_id="WIRE-RECONNECT-PERSIST",
        endpoint_a=original_a,
        endpoint_b=original_b,
        presentation_route={
            "routing_mode": "orthogonal",
            "ownership": "engineer",
            "points": [list(point) for point in route_points],
        },
    ))
    application.clear_history()

    lifecycle = application.project_lifecycle
    application.execute(ReconnectSimpleWireConnectionCommand(
        connection_id="WIRE-RECONNECT-PERSIST",
        expected_endpoint_a=original_a,
        expected_endpoint_b=original_b,
        replacement_endpoint=replacement,
        end="target",
        project_id=lifecycle.context.project_id,
        activation_generation=lifecycle.activation_generation,
        document_id=presentation.document_id,
    ))
    application.save_project_as(str(tmp_path / "reconnected-engineer-journey.gridforge"))
    application.close_project()
    application.open_project(str(tmp_path / "reconnected-engineer-journey.gridforge"))

    restored_wire = application.project_lifecycle.network.get_simple_wire_connection(
        "WIRE-RECONNECT-PERSIST"
    )
    restored_document = application.presentation
    restored_connection = restored_document.model.get_connection(
        "sld-wire-WIRE-RECONNECT-PERSIST"
    )
    assert restored_wire.endpoint_a == original_a
    assert restored_wire.endpoint_b == replacement
    assert restored_connection.properties["core_connection_id"] == "WIRE-RECONNECT-PERSIST"
    assert restored_connection.source_node_id == "SLD-NODE-001"
    assert restored_connection.target_node_id == "SLD-NODE-003"
    assert restored_connection.route.points == route_points
    assert restored_connection.route.routing_mode == "orthogonal"
    assert restored_connection.route.ownership == "engineer"
    assert application.is_dirty is False
