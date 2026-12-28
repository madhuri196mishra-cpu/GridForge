"""R3 canonical project persistence tests."""

import pytest

from core.application.project import ProjectContext
from core.application.revision import ProjectRevision
from core.application.study import StudyCaseDefinition
from core.application.protection_runtime_state import ProtectionRuntimeIdentity, ProtectionRuntimeStateSnapshot
from core.analysis.dynamic_model_association import DynamicMachineModelAssociation
from core.solver.dynamics.machine_models import ClassicalMachineParameters
from core.analysis.power_flow_configuration import PowerFlowStudyConfiguration
from core.solver.power_flow.input import PowerFlowBusType
from uuid import UUID
from core.protection.project_configuration import ProtectionFunctionConfiguration, ProtectionProjectConfiguration
from core.control.component_capabilities import create_control_component
from core.control.configuration import ControlConfiguration
from core.control.logic import LadderProgram
from core.model.bus import Bus
from core.model.line import Line
from core.model.relay import Relay
from core.model.synchronous_machine import SynchronousMachine
from core.network import Network
from core.persistence.project_persistence import LoadedProject, ProjectPersistenceError, ProjectPersistenceService
from core.persistence.migration import ProjectPersistenceMigration, SLDMigrationError, validate_canonical_sld
from ui.sld.sld_document import SLDDocument
from ui.sld.sld_model import SLDEndpoint, SLDEndpointKind, SLDRoute, SLDAnnotationBlock, SLDPresentationLayer
from ui.equipment.symbol.symbol_base import SymbolBase


def _network() -> Network:
    network = Network()
    bus_1 = Bus("BUS-001", name="Bus 1", nominal_voltage_kv=132.0)
    bus_2 = Bus("BUS-002", name="Bus 2", nominal_voltage_kv=33.0)
    network.add_bus(bus_1)
    network.add_bus(bus_2)
    network.add_line(Line(id="LINE-001", endpoint_from=bus_1, endpoint_to=bus_2,
                          resistance_ohm=0.12, reactance_ohm=0.45))
    network.rebuild_topology()
    return network


def _sld() -> SLDDocument:
    document = SLDDocument(document_id="SLD-001", name="Main SLD", project_id="PROJECT-001")
    document.model.create_node("SLD-NODE-001", "BUS-001", 100.0, 200.0)
    document.model.create_node("SLD-NODE-002", "BUS-002", 640.0, 320.0)
    document.model.create_connection("SLD-CONN-001", "SLD-NODE-001", "SLD-NODE-002")
    return document


def test_project_package_persists_sld_document_geometry_and_connections(tmp_path):
    service = ProjectPersistenceService()
    context = ProjectContext("PROJECT-001", "Persistence Test", None)
    path = tmp_path / "roundtrip.gridforge"
    service.save(context, _network(), _sld().to_dict(), path)
    loaded = service.load(path)

    assert isinstance(loaded, LoadedProject)
    assert loaded.presentation is not None
    restored = SLDDocument.from_dict(loaded.presentation)
    assert restored.document_id == "SLD-001"
    assert restored.project_id == "PROJECT-001"
    assert restored.model.get_node("SLD-NODE-001").equipment_id == "BUS-001"
    assert restored.model.get_node("SLD-NODE-001").position == (100.0, 200.0)
    assert restored.model.get_node("SLD-NODE-002").position == (640.0, 320.0)
    connection = restored.model.get_connection("SLD-CONN-001")
    assert connection.source_node_id == "SLD-NODE-001"
    assert connection.target_node_id == "SLD-NODE-002"


def test_project_round_trip_preserves_core_identity_terminals_and_rebuilt_topology(tmp_path):
    service = ProjectPersistenceService()
    context = ProjectContext("PROJECT-001", "Persistence Test", None)
    path = tmp_path / "roundtrip.gridforge"
    service.save(context, _network(), _sld().to_dict(), path)
    loaded = service.load(path)

    bus_1 = loaded.network.get_by_id("bus", "BUS-001")
    bus_2 = loaded.network.get_by_id("bus", "BUS-002")
    line = loaded.network.get_by_id("line", "LINE-001")
    assert bus_1.id == "BUS-001"
    assert bus_2.id == "BUS-002"
    assert line.id == "LINE-001"
    assert line.from_endpoint is bus_1
    assert line.to_endpoint is bus_2
    assert line.from_terminal.endpoint is bus_1
    assert line.to_terminal.endpoint is bus_2
    assert line.from_terminal.owner is line
    assert line.to_terminal.owner is line
    assert loaded.network.topology_valid is True


def test_project_package_without_sld_remains_loadable(tmp_path):
    service = ProjectPersistenceService()
    context = ProjectContext("PROJECT-001", "Core Only", None)
    path = tmp_path / "core-only.gridforge"
    service.save(context, _network(), None, path)
    loaded = service.load(path)
    assert loaded.presentation is None
    assert loaded.network.get_by_id("bus", "BUS-001").id == "BUS-001"


def test_failed_presentation_serialization_leaves_existing_package_untouched(tmp_path):
    service = ProjectPersistenceService()
    context = ProjectContext("PROJECT-001", "Persistence Test", None)
    path = tmp_path / "roundtrip.gridforge"
    service.save(context, _network(), _sld().to_dict(), path)

    with pytest.raises(ProjectPersistenceError):
        service.save(context, _network(), {"not_json": object()}, path)

    restored = SLDDocument.from_dict(service.load(path).presentation)
    assert restored.model.get_node("SLD-NODE-001").position == (100.0, 200.0)



def test_project_round_trip_preserves_symbol_transforms_terminal_identity_and_engineer_route(tmp_path):
    service = ProjectPersistenceService()
    context = ProjectContext("PROJECT-001", "Presentation Transform Round Trip", None)
    path = tmp_path / "transformed.gridforge"
    document = SLDDocument(
        document_id="SLD-TRANSFORM-001",
        name="Transformed SLD",
        project_id="PROJECT-001",
    )
    source_symbol = SymbolBase(
        "symbol-bus-001",
        "busbar",
        scale=1.25,
        rotation=90.0,
        properties={"mirror_x": True, "mirror_y": False},
        symbol_family_id="busbar",
        standard_id="unspecified",
        variant_id="default",
    )
    target_symbol = SymbolBase(
        "symbol-bus-002",
        "busbar",
        scale=0.9,
        rotation=270.0,
        properties={"mirror_x": False, "mirror_y": True},
        symbol_family_id="busbar",
        standard_id="unspecified",
        variant_id="default",
    )
    document.model.create_node(
        "SLD-BREAKER-001", "BUS-001", 125.0, 240.0,
        presentation=source_symbol,
    )
    document.model.create_node(
        "SLD-TRANSFORMER-001", "BUS-002", 620.0, 410.0,
        presentation=target_symbol,
    )
    source_endpoint = SLDEndpoint(
        kind=SLDEndpointKind.EQUIPMENT,
        node_id="SLD-BREAKER-001",
        equipment_id="BUS-001",
        terminal_role="LINE",
    )
    target_endpoint = SLDEndpoint(
        kind=SLDEndpointKind.EQUIPMENT,
        node_id="SLD-TRANSFORMER-001",
        equipment_id="BUS-002",
        terminal_role="HV",
    )
    authored_bends = ((260.0, 240.0), (260.0, 360.0), (540.0, 360.0))
    document.model.create_connection(
        "SLD-CONN-TRANSFORMED-001",
        "SLD-BREAKER-001",
        "SLD-TRANSFORMER-001",
        source_endpoint=source_endpoint,
        target_endpoint=target_endpoint,
        route=SLDRoute(
            routing_mode="orthogonal",
            ownership="engineer",
            points=authored_bends,
        ),
    )

    service.save(context, _network(), document.to_dict(), path)
    first_load = SLDDocument.from_dict(service.load(path).presentation)
    first_source = first_load.model.get_node("SLD-BREAKER-001")
    first_target = first_load.model.get_node("SLD-TRANSFORMER-001")
    first_connection = first_load.model.get_connection("SLD-CONN-TRANSFORMED-001")

    assert first_source.position == (125.0, 240.0)
    assert first_target.position == (620.0, 410.0)
    assert first_source.presentation.to_dict() == source_symbol.to_dict()
    assert first_target.presentation.to_dict() == target_symbol.to_dict()
    assert first_connection.source_endpoint == source_endpoint
    assert first_connection.target_endpoint == target_endpoint
    assert first_connection.route.ownership == "engineer"
    assert first_connection.route.routing_mode == "orthogonal"
    assert first_connection.route.points == authored_bends

    # Exercise a second package cycle so the assertions cover persisted state,
    # not only a one-time in-memory reconstruction.
    service.save(context, _network(), first_load.to_dict(), path)
    second_load = SLDDocument.from_dict(service.load(path).presentation)
    second_connection = second_load.model.get_connection("SLD-CONN-TRANSFORMED-001")
    assert second_load.model.get_node("SLD-BREAKER-001").presentation.to_dict() == source_symbol.to_dict()
    assert second_load.model.get_node("SLD-TRANSFORMER-001").presentation.to_dict() == target_symbol.to_dict()
    assert second_connection.source_endpoint == source_endpoint
    assert second_connection.target_endpoint == target_endpoint
    assert second_connection.route.points == authored_bends


def test_sld_schema1_migration_preserves_explicit_node_and_route_coordinates():
    legacy = _sld().to_dict()
    legacy["schema"] = 1
    legacy.pop("layers")
    for node in legacy["model"]["nodes"]:
        node.pop("layer_id")
    for connection in legacy["model"]["connections"]:
        connection.pop("layer_id")
    legacy["model"]["connections"][0]["route"] = {
        "routing_mode": "orthogonal",
        "ownership": "engineer",
        "points": [[150.25, 200.5], [300.75, 200.5]],
    }
    original = {
        "nodes": [dict(node) for node in legacy["model"]["nodes"]],
        "route": dict(legacy["model"]["connections"][0]["route"]),
    }

    migrated = ProjectPersistenceMigration()._migrate_sld(
        legacy,
        project_id="PROJECT-001",
        document_index=0,
        existing_document_ids=set(),
    )

    assert migrated["schema"] == 4
    assert [(node["x"], node["y"]) for node in migrated["model"]["nodes"]] == [
        (100.0, 200.0),
        (640.0, 320.0),
    ]
    assert migrated["model"]["connections"][0]["route"]["points"] == [
        [150.25, 200.5],
        [300.75, 200.5],
    ]
    assert migrated["model"]["connections"][0]["route"]["ownership"] == "engineer"
    assert legacy["model"]["nodes"] == original["nodes"]
    assert legacy["model"]["connections"][0]["route"] == original["route"]


def test_sld_schema1_migration_rejects_unmapped_legacy_coordinate_shapes():
    legacy = _sld().to_dict()
    legacy["schema"] = 1
    legacy.pop("layers")
    legacy["model"]["nodes"][0].pop("layer_id")
    legacy["model"]["nodes"][0].pop("x")
    legacy["model"]["nodes"][0]["position"] = {"x": 100.0, "y": 200.0}

    with pytest.raises(
        SLDMigrationError,
        match="no declared coordinate alias or transform",
    ):
        ProjectPersistenceMigration()._migrate_sld(
            legacy,
            project_id="PROJECT-001",
            document_index=0,
            existing_document_ids=set(),
        )

    # Rejection is non-mutating: migration never rewrites the source payload.
    assert legacy["model"]["nodes"][0]["position"] == {"x": 100.0, "y": 200.0}
    assert "x" not in legacy["model"]["nodes"][0]


def test_sld_schema4_layer_membership_round_trips_with_document():
    document = SLDDocument(
        document_id="SLD-LAYERS-001",
        name="Layered SLD",
        project_id="PROJECT-001",
        layers=[
            SLDPresentationLayer("default", "Default", order=0),
            SLDPresentationLayer("protection", "Protection", visible=False, locked=True, opacity=0.6, order=1),
        ],
    )
    document.model.create_node("NODE-001", "BUS-001", 10.0, 20.0, layer_id="protection")
    document.model.create_node("NODE-002", "BUS-002", 30.0, 40.0)
    document.model.create_connection("CONN-001", "NODE-001", "NODE-002", layer_id="protection")
    document.add_annotation_block(SLDAnnotationBlock(
        block_id="ANN-001", node_id="NODE-001", fields=("identity",), layer_id="protection",
    ))

    restored = SLDDocument.from_dict(document.to_dict())
    assert [layer.to_dict() for layer in restored.layers] == [layer.to_dict() for layer in document.layers]
    assert restored.model.get_node("NODE-001").layer_id == "protection"
    assert restored.model.get_connection("CONN-001").layer_id == "protection"
    assert restored.annotation_blocks[0].layer_id == "protection"


def test_sld_schema3_migration_assigns_all_legacy_content_to_default_layer():
    document = _sld()
    document.add_annotation_block(SLDAnnotationBlock(
        block_id="ANN-LEGACY-001", node_id="SLD-NODE-001", fields=("identity",),
    ))
    legacy = document.to_dict()
    legacy["schema"] = 3
    legacy.pop("layers")
    for node in legacy["model"]["nodes"]:
        node.pop("layer_id")
    for connection in legacy["model"]["connections"]:
        connection.pop("layer_id")
    for block in legacy["annotation_blocks"]:
        block.pop("layer_id")

    migrated = ProjectPersistenceMigration()._migrate_sld(
        legacy,
        project_id="PROJECT-001",
        document_index=0,
        existing_document_ids=set(),
    )
    assert migrated["schema"] == 4
    assert migrated["layers"] == [{
        "layer_id": "default", "name": "Default", "visible": True,
        "locked": False, "opacity": 1.0, "order": 0,
    }]
    assert all(node["layer_id"] == "default" for node in migrated["model"]["nodes"])
    assert all(connection["layer_id"] == "default" for connection in migrated["model"]["connections"])
    assert all(block["layer_id"] == "default" for block in migrated["annotation_blocks"])


def test_sld_schema4_validator_rejects_unknown_layer_membership():
    payload = _sld().to_dict()
    payload["model"]["nodes"][0]["layer_id"] = "missing-layer"
    with pytest.raises(SLDMigrationError, match="unknown presentation layer"):
        validate_canonical_sld(payload)

    payload = _sld().to_dict()
    payload["layers"][0]["opacity"] = 1.5
    with pytest.raises(SLDMigrationError, match="opacity"):
        validate_canonical_sld(payload)


def test_project_package_round_trip_preserves_layer_registry_and_all_memberships(tmp_path):
    service = ProjectPersistenceService()
    context = ProjectContext("PROJECT-001", "Layered SLD Persistence", None)
    path = tmp_path / "layered-roundtrip.gridforge"
    base = _sld()
    document = SLDDocument(
        document_id=base.document_id,
        name=base.name,
        project_id=base.project_id,
        model=base.model,
        layers=[
            SLDPresentationLayer("default", "Default", order=0),
            SLDPresentationLayer(
                "protection", "Protection", visible=False, locked=True,
                opacity=0.55, order=1,
            ),
        ],
    )
    document.model.get_node("SLD-NODE-001").layer_id = "protection"
    document.model.get_connection("SLD-CONN-001").layer_id = "protection"
    document.add_annotation_block(SLDAnnotationBlock(
        block_id="ANN-LAYER-001",
        node_id="SLD-NODE-001",
        fields=("identity",),
        layer_id="protection",
    ))

    service.save(context, _network(), document.to_dict(), path)
    first = SLDDocument.from_dict(service.load(path).presentation)
    assert [layer.to_dict() for layer in first.layers] == [
        layer.to_dict() for layer in document.layers
    ]
    assert first.model.get_node("SLD-NODE-001").layer_id == "protection"
    assert first.model.get_connection("SLD-CONN-001").layer_id == "protection"
    assert first.annotation_blocks[0].layer_id == "protection"

    service.save(context, _network(), first.to_dict(), path)
    second = SLDDocument.from_dict(service.load(path).presentation)
    assert second.to_dict() == first.to_dict()


@pytest.mark.parametrize(
    "payload",
    [
        '{"project_id": "PROJECT-001", "project_id": "PROJECT-002"}',
        '{"project": {"name": "Baseline", "name": "Incoming"}}',
    ],
)
def test_project_json_rejects_duplicate_object_members_with_file_context(tmp_path, payload):
    path = tmp_path / "project.json"
    path.write_text(payload, encoding="utf-8")

    with pytest.raises(
        ProjectPersistenceError,
        match=r"project\.json.*duplicate JSON object member",
    ):
        ProjectPersistenceService._read_json(path)


def test_project_json_accepts_distinct_nested_object_members(tmp_path):
    path = tmp_path / "project.json"
    path.write_text(
        '{"project": {"project_id": "PROJECT-001", "name": "Main"}, '
        '"schema_version": 1}',
        encoding="utf-8",
    )

    assert ProjectPersistenceService._read_json(path) == {
        "project": {"project_id": "PROJECT-001", "name": "Main"},
        "schema_version": 1,
    }



def test_project_package_round_trip_preserves_phase_domain_graph_and_provenance(tmp_path):
    from core.model.endpoint_reference import EndpointReference
    from core.network.phase_domain_conductor_network import (
        PhaseDomainConnection,
        PhaseDomainConnectionKind,
        PhaseDomainConductorNode,
        PhaseDomainNodeKind,
    )
    from core.network.topology_endpoint_reference import TopologyEndpointReference

    network = _network()
    bus_node = PhaseDomainConductorNode(
        node_id="node-bus-phase-a",
        kind=PhaseDomainNodeKind.BUS_CONDUCTOR,
        conductor_role="A",
        conductor_id="bus-001-phase-a",
        bus_id="BUS-001",
        source_reference="bus-schedule:BUS-001:phase-A",
        topology_reference=TopologyEndpointReference.from_bus(
            EndpointReference.bus("BUS-001", "attachment-3")
        ),
    )
    earth_node = PhaseDomainConductorNode(
        node_id="node-earth-local",
        kind=PhaseDomainNodeKind.EARTH_NODE,
        conductor_role="EARTH",
        source_reference="earthing-design:local-electrode-01",
    )
    earth_reference = PhaseDomainConductorNode(
        node_id="node-earth-reference",
        kind=PhaseDomainNodeKind.EARTH_REFERENCE,
        conductor_role="EARTH",
        source_reference="earthing-design:earth-grid-reference-01",
    )
    segment = PhaseDomainConnection(
        connection_id="segment-earth-return-01",
        kind=PhaseDomainConnectionKind.EARTH_RETURN,
        from_node_id=earth_node.node_id,
        to_node_id=earth_reference.node_id,
        impedance_ohm=0.012 + 0.034j,
        in_service=True,
        source_reference="earthing-design:earth-return-path-01",
    )
    network.add_phase_domain_node(bus_node)
    network.add_phase_domain_node(earth_node)
    network.add_phase_domain_node(earth_reference)
    network.add_phase_domain_connection(segment)

    service = ProjectPersistenceService()
    context = ProjectContext("PROJECT-001", "Phase Domain Round Trip", None)
    path = tmp_path / "phase-domain-roundtrip.gridforge"
    service.save(context, network, _sld().to_dict(), path)

    loaded = service.load(path)

    assert loaded.network.phase_domain_nodes == (bus_node, earth_node, earth_reference)
    assert loaded.network.phase_domain_connections == (segment,)
    restored_bus_node = next(
        node for node in loaded.network.phase_domain_nodes
        if node.node_id == bus_node.node_id
    )
    assert restored_bus_node.topology_reference == bus_node.topology_reference
    assert restored_bus_node.topology_reference.bus_reference.attachment_id == "attachment-3"
    assert restored_bus_node.source_reference == "bus-schedule:BUS-001:phase-A"
    restored_segment = loaded.network.phase_domain_connections[0]
    assert restored_segment.source_reference == segment.source_reference
    assert restored_segment.impedance_ohm == segment.impedance_ohm


def test_draft_equipment_rotation_survives_project_package_save_and_reopen(tmp_path):
    from core.application.draft.network import DraftEquipment, DraftNetwork

    service = ProjectPersistenceService()
    context = ProjectContext("PROJECT-001", "Draft Rotation Persistence", None)
    draft_network = DraftNetwork.empty("PROJECT-001", 1)
    draft_network.add_equipment(DraftEquipment(
        draft_id="draft-breaker-rotation-1",
        equipment_type="breaker",
        display_name="Draft Breaker",
        terminal_contract=("line", "load"),
        engineering_data={"rated_current_a": 1000.0},
        placement=(120.0, 80.0),
        presentation={"rotation": 270.0, "symbol_id": "breaker"},
        command_type="model.create_breaker",
        id_field="breaker_id",
    ))
    path = tmp_path / "draft-rotation.gridforge"

    service.save(
        context,
        _network(),
        _sld().to_dict(),
        path,
        draft_network=draft_network,
    )
    loaded = service.load(path)

    assert loaded.draft_network is not None
    restored = loaded.draft_network.require_equipment("draft-breaker-rotation-1")
    assert restored.presentation["rotation"] == 270.0
    assert restored.presentation["symbol_id"] == "breaker"
    assert restored.placement == (120.0, 80.0)


@pytest.mark.parametrize("saved_generation", [1, 2, 7])
def test_draft_network_save_reopen_rebases_runtime_generation_and_preserves_sld_draft(
    tmp_path, saved_generation
):
    from core.application.draft.network import (
        DraftConnection,
        DraftEndpointReference,
        DraftEquipment,
        DraftNetwork,
    )

    service = ProjectPersistenceService()
    context = ProjectContext("PROJECT-001", "Draft Generation Persistence", None)
    draft = DraftNetwork.empty("PROJECT-001", saved_generation)
    for draft_id, x in (("draft-bus-a", 100.0), ("draft-bus-b", 400.0)):
        draft.add_equipment(DraftEquipment(
            draft_id=draft_id,
            equipment_type="bus",
            display_name=draft_id,
            terminal_contract=("bus",),
            engineering_data={"nominal_voltage_kv": 132.0},
            placement=(x, 200.0),
            presentation={"rotation": 0.0},
            command_type="model.create_bus",
            id_field="bus_id",
        ))
    route = {
        "routing_mode": "orthogonal",
        "ownership": "engineer",
        "points": [[220.0, 200.0], [300.0, 200.0]],
    }
    draft.add_connection(DraftConnection(
        connection_id="draft-link-a-b",
        source=DraftEndpointReference.bus(
            bus_id="draft-bus-a", attachment_id="attachment-0"
        ),
        target=DraftEndpointReference.bus(
            bus_id="draft-bus-b", attachment_id="attachment-0"
        ),
        route=route,
        layer_id="default",
    ))
    path = tmp_path / f"draft-generation-{saved_generation}.gridforge"

    service.save(
        context,
        _network(),
        _sld().to_dict(),
        path,
        draft_network=draft,
    )
    loaded = service.load(path)

    assert loaded.draft_network is not None
    assert loaded.draft_network.activation_generation == 1
    assert {
        item.draft_id for item in loaded.draft_network.equipment
    } == {"draft-bus-a", "draft-bus-b"}
    restored_connection = next(
        item for item in loaded.draft_network.connections
        if item.connection_id == "draft-link-a-b"
    )
    assert restored_connection.to_dict()["route"]["points"] == route["points"]
    assert restored_connection.source == DraftEndpointReference.bus(
        bus_id="draft-bus-a", attachment_id="attachment-0"
    )
    assert restored_connection.target == DraftEndpointReference.bus(
        bus_id="draft-bus-b", attachment_id="attachment-0"
    )


def test_draft_network_collection_rebases_all_documents_and_rejects_generation_mismatch():
    from core.application.draft.collection import DraftNetworkCollection

    source = DraftNetworkCollection("PROJECT-001", 5)
    source.ensure_documents(("SLD-001", "SLD-002"))
    restored = DraftNetworkCollection.from_dict(
        source.to_dict(),
        project_id="PROJECT-001",
        activation_generation=1,
        document_ids=("SLD-001", "SLD-002"),
    )

    assert restored.activation_generation == 1
    assert restored.require("SLD-001").activation_generation == 1
    assert restored.require("SLD-002").activation_generation == 1

    malformed = source.to_dict()
    malformed["documents"][0]["draft_network"]["activation_generation"] = 4
    with pytest.raises(ValueError, match="does not match its collection metadata"):
        DraftNetworkCollection.from_dict(
            malformed,
            project_id="PROJECT-001",
            activation_generation=1,
            document_ids=("SLD-001", "SLD-002"),
        )


def test_draft_network_rejects_malformed_persisted_activation_generation():
    from core.application.draft.network import DraftNetwork

    payload = DraftNetwork.empty("PROJECT-001", 2).to_dict()
    payload["activation_generation"] = True
    with pytest.raises(ValueError, match="positive integer"):
        DraftNetwork.from_dict(
            payload,
            project_id="PROJECT-001",
            activation_generation=1,
        )


def test_repeated_project_save_reopen_preserves_endpoint_identity_and_route_geometry(tmp_path):
    service = ProjectPersistenceService()
    context = ProjectContext("PROJECT-001", "Identity and Route Round Trip", None)
    path = tmp_path / "identity-route.gridforge"
    document = SLDDocument(
        document_id="SLD-IDENTITY-001",
        name="Identity SLD",
        project_id="PROJECT-001",
    )
    document.model.create_node("NODE-BUS-A", "BUS-001", 10.0, 20.0)
    document.model.create_node("NODE-LINE", "LINE-001", 210.0, 20.0)
    document.model.create_node("NODE-BUS-B", "BUS-002", 410.0, 20.0)
    source_endpoint = SLDEndpoint(
        kind=SLDEndpointKind.EQUIPMENT,
        node_id="NODE-BUS-A",
        equipment_id="BUS-001",
        terminal_role="attachment-0",
    )
    target_endpoint = SLDEndpoint(
        kind=SLDEndpointKind.EQUIPMENT,
        node_id="NODE-LINE",
        equipment_id="LINE-001",
        terminal_role="FROM",
    )
    bends = ((80.0, 20.0), (80.0, 95.0), (170.0, 95.0))
    document.model.create_connection(
        "WIRE-IDENTITY-001",
        "NODE-BUS-A",
        "NODE-LINE",
        source_endpoint=source_endpoint,
        target_endpoint=target_endpoint,
        route=SLDRoute("orthogonal", "engineer", bends),
        properties={
            "core_connection_id": "CORE-WIRE-001",
            "connection_kind": "SIMPLE_WIRE",
            "presentation_owner": "projection",
        },
    )
    service.save(context, _network(), document.to_dict(), path)
    first = SLDDocument.from_dict(service.load(path).presentation)
    first_connection = first.model.get_connection("WIRE-IDENTITY-001")
    assert first_connection.source_endpoint == source_endpoint
    assert first_connection.target_endpoint == target_endpoint
    assert first_connection.route.points == bends
    assert first.model.get_node("NODE-BUS-A").equipment_id == "BUS-001"
    assert first.model.get_node("NODE-LINE").equipment_id == "LINE-001"

    service.save(context, _network(), first.to_dict(), path)
    second = SLDDocument.from_dict(service.load(path).presentation)
    second_connection = second.model.get_connection("WIRE-IDENTITY-001")
    assert second_connection.source_endpoint == source_endpoint
    assert second_connection.target_endpoint == target_endpoint
    assert second_connection.route.points == bends
    assert second_connection.properties["core_connection_id"] == "CORE-WIRE-001"
    assert second.model.get_node("NODE-LINE").equipment_id == "LINE-001"


def _control_configuration(project_id: str = "PROJECT-001") -> ControlConfiguration:
    program = LadderProgram("control")
    program.add_rung("r1")
    program.add_component(create_control_component("coil", "C-1", {}), rung_id="r1")
    program.add_component(create_control_component("coil", "C-2", {}), rung_id="r1")
    source_id = program.engine.component_instance_id("C-1")
    target_id = program.engine.component_instance_id("C-2")
    program.engine.connect(
        "C-1", "OUT", "C-2", "IN",
        source_component_instance_id=source_id,
        target_component_instance_id=target_id,
    )
    program.engine.add_dependency(
        "C-1", "C-2",
        source_component_instance_id=source_id,
        target_component_instance_id=target_id,
    )
    return ControlConfiguration(project_id=project_id, program=program)

def test_whole_project_clone_rebinds_project_provenance_and_preserves_control_incarnations(tmp_path):
    service = ProjectPersistenceService()
    source_path = tmp_path / "source.gridforge"
    clone_path = tmp_path / "clone.gridforge"
    source_context = ProjectContext("PROJECT-001", "Source", None)
    source_control = _control_configuration()
    source_ids = {
        item.component_id: item.component_instance_id
        for item in source_control.program.engine.records()
    }
    service.save(
        source_context, _network(), _sld().to_dict(), source_path,
        control_configuration=source_control,
    )

    cloned_context = service.duplicate_project(source_path, clone_path, mode="clone")
    cloned = service.load(clone_path)
    cloned_ids = {
        item.component_id: item.component_instance_id
        for item in cloned.control_configuration.program.engine.records()
    }

    assert cloned_context.project_id != source_context.project_id
    assert cloned.context.project_id == cloned_context.project_id
    assert cloned.context.name == "Source Copy"
    assert cloned.presentation["project_id"] == cloned_context.project_id
    assert cloned.control_configuration.project_id == cloned_context.project_id
    assert cloned_ids == source_ids
    assert cloned.control_configuration.program.connections()[0].source_component_instance_id == source_ids["C-1"]


def test_whole_project_fork_rebinds_project_provenance_and_remaps_control_references(tmp_path):
    service = ProjectPersistenceService()
    source_path = tmp_path / "source.gridforge"
    fork_path = tmp_path / "fork.gridforge"
    source_context = ProjectContext("PROJECT-001", "Source", None)
    source_control = _control_configuration()
    source_ids = {
        item.component_id: item.component_instance_id
        for item in source_control.program.engine.records()
    }
    service.save(
        source_context, _network(), _sld().to_dict(), source_path,
        control_configuration=source_control,
    )

    fork_context = service.duplicate_project(source_path, fork_path, mode="fork")
    forked = service.load(fork_path)
    fork_ids = {
        item.component_id: item.component_instance_id
        for item in forked.control_configuration.program.engine.records()
    }

    assert fork_context.project_id != source_context.project_id
    assert forked.context.project_id == fork_context.project_id
    assert forked.presentation["project_id"] == fork_context.project_id
    assert forked.control_configuration.project_id == fork_context.project_id
    assert set(fork_ids) == set(source_ids)
    assert all(source_ids[key] != fork_ids[key] for key in source_ids)
    connection = forked.control_configuration.program.connections()[0]
    dependency = forked.control_configuration.program.engine.explicit_dependencies()[0]
    assert connection.source_component_instance_id == fork_ids["C-1"]
    assert connection.target_component_instance_id == fork_ids["C-2"]
    assert dependency.source_component_instance_id == fork_ids["C-1"]
    assert dependency.target_component_instance_id == fork_ids["C-2"]


def test_project_duplication_rejects_existing_target_and_invalid_mode_without_touching_source(tmp_path):
    service = ProjectPersistenceService()
    source_path = tmp_path / "source.gridforge"
    existing_target = tmp_path / "existing.gridforge"
    service.save(ProjectContext("PROJECT-001", "Source", None), _network(), _sld().to_dict(), source_path)
    existing_target.mkdir()
    source_before = (source_path / "project.json").read_bytes()

    with pytest.raises(ProjectPersistenceError, match="target already exists"):
        service.duplicate_project(source_path, existing_target, mode="clone")
    with pytest.raises(ValueError, match="mode must be"):
        service.duplicate_project(source_path, tmp_path / "invalid.gridforge", mode="copy")

    assert (source_path / "project.json").read_bytes() == source_before


@pytest.mark.parametrize("mode", ("clone", "fork"))
def test_project_duplication_resets_source_bound_runtime_provenance(tmp_path, mode):
    service = ProjectPersistenceService()
    source_path = tmp_path / "source.gridforge"
    target_path = tmp_path / f"{mode}.gridforge"
    source_context = ProjectContext("PROJECT-001", "Source", None)

    network = _network()
    generator = SynchronousMachine(
        "GEN-001",
        name="Generator 1",
        endpoint=network.get_by_id("bus", "BUS-001"),
    )
    network.add_synchronous_machine(generator)
    network.add_relay(Relay(id="RELAY-001", relay_type="numeric", name="Relay 1"))
    network.rebuild_topology()

    dynamic_model = DynamicMachineModelAssociation(
        machine_id="GEN-001",
        bus_id="BUS-001",
        model_type="classical",
        parameters=ClassicalMachineParameters(H=3.0, Xd_prime=0.3),
        project_id=source_context.project_id,
        activation_generation=9,
    )
    protection = ProtectionProjectConfiguration(source_context.project_id)
    protection.add(ProtectionFunctionConfiguration(
        element_id="GEN-001",
        relay_id="RELAY-001",
        function_code="32",
        settings={"generator_id": "GEN-001"},
    ))
    protection_snapshot = protection.create_snapshot(activation_generation=9)
    from core.application.draft.collection import DraftNetworkCollection
    draft_collection = DraftNetworkCollection(source_context.project_id, 9)
    draft_collection.ensure_documents(("SLD-001",))
    draft_collection.require("SLD-001").validation_state = {
        "errors": ("source-project-only stale validation",),
        "valid": False,
    }
    runtime_state = ProtectionRuntimeStateSnapshot(
        identity=ProtectionRuntimeIdentity(
            project_id=source_context.project_id,
            activation_generation=9,
            configuration_revision=protection_snapshot.content_identity,
            relay_id="RELAY-001",
            element_id="GEN-001",
            function_code="32",
            generator_id="GEN-001",
        ),
        timestamp_domain="simulation",
        last_timestamp=1.0,
        sample_sequences=(1,),
        producer_clock_epochs=("epoch-1",),
        pickup_started_at=0.5,
        operated_latched=False,
    )

    service.save(
        source_context,
        network,
        _sld().to_dict(),
        source_path,
        dynamic_models=(dynamic_model,),
        protection_configuration=protection_snapshot,
        protection_runtime_state=(runtime_state.to_dict(),),
        draft_network_collection=draft_collection,
    )
    source_package_before = (source_path / "project.json").read_bytes()
    source_before = service.load(source_path)
    assert source_before.protection_runtime_state == (runtime_state.to_dict(),)
    assert source_before.dynamic_models[0].activation_generation == 9
    assert source_before.draft_network_collection.activation_generation == 1
    source_draft_package = service._read_json(source_path / "project.json")["draft_networks"]
    assert source_draft_package["activation_generation"] == 9
    assert source_draft_package["documents"][0]["draft_network"]["activation_generation"] == 9
    assert source_draft_package["documents"][0]["draft_network"]["validation_state"]["valid"] is False

    duplicate_context = service.duplicate_project(
        source_path, target_path, mode=mode
    )
    duplicated = service.load(target_path)
    source_after = service.load(source_path)

    assert duplicated.context.project_id == duplicate_context.project_id
    assert duplicated.protection_configuration is not None
    assert duplicated.protection_configuration.project_id == duplicate_context.project_id
    assert duplicated.protection_runtime_state == ()
    assert duplicated.dynamic_models[0].project_id == duplicate_context.project_id
    assert duplicated.dynamic_models[0].activation_generation == 1
    duplicated_draft_package = service._read_json(target_path / "project.json")["draft_networks"]
    assert duplicated_draft_package["project_id"] == duplicate_context.project_id
    assert duplicated_draft_package["activation_generation"] == 1
    duplicated_draft = duplicated_draft_package["documents"][0]["draft_network"]
    assert duplicated_draft["project_id"] == duplicate_context.project_id
    assert duplicated_draft["activation_generation"] == 1
    assert duplicated_draft["validation_state"] == {}
    assert duplicated.draft_network_collection.activation_generation == 1
    assert source_after.protection_runtime_state == (runtime_state.to_dict(),)
    assert source_after.dynamic_models[0].project_id == source_context.project_id
    assert source_after.dynamic_models[0].activation_generation == 9
    assert (source_path / "project.json").read_bytes() == source_package_before

@pytest.mark.parametrize("mode", ("clone", "fork"))
def test_project_duplication_rebinds_study_case_revision_provenance(tmp_path, mode):
    service = ProjectPersistenceService()
    source_path = tmp_path / "study-source.gridforge"
    target_path = tmp_path / f"study-{mode}.gridforge"
    context = ProjectContext("PROJECT-001", "Study Source", None)
    source_revision = ProjectRevision(
        model_revision=12,
        topology_revision=8,
        presentation_revision=5,
        persisted_revision=14,
        instrumentation_revision=6,
        protection_equipment_revision=3,
        protection_configuration_revision=4,
    )
    study_case = StudyCaseDefinition(
        study_id=UUID("12345678-1234-5678-1234-567812345678"),
        project_id=context.project_id,
        activation_generation=7,
        source_revision=source_revision,
        study_type="power_flow",
        configuration={
            "configuration": PowerFlowStudyConfiguration(
                bus_types={
                    "BUS-001": PowerFlowBusType.SLACK,
                    "BUS-002": PowerFlowBusType.PQ,
                },
                base_mva=100.0,
            ),
        },
        display_name="Base Power Flow",
        case_revision=3,
    )

    service.save(
        context, _network(), _sld().to_dict(), source_path,
        study_cases=(study_case,),
    )
    source_loaded = service.load(source_path)
    assert source_loaded.study_cases[0].source_revision == source_revision
    assert source_loaded.study_cases[0].case_revision == 3

    duplicate_context = service.duplicate_project(
        source_path, target_path, mode=mode,
    )
    duplicated = service.load(target_path)
    preserved_source = service.load(source_path)

    assert duplicated.context.project_id == duplicate_context.project_id
    assert len(duplicated.study_cases) == 1
    assert duplicated.study_cases[0].study_id == study_case.study_id
    assert duplicated.study_cases[0].project_id == duplicate_context.project_id
    assert duplicated.study_cases[0].activation_generation == 1
    assert duplicated.study_cases[0].source_revision == ProjectRevision()
    assert duplicated.study_cases[0].case_fingerprint == study_case.case_fingerprint
    assert duplicated.study_cases[0].case_revision == 3
    assert duplicated.presentation_collection["active_document_id"] == "SLD-001"
    duplicated_document = duplicated.presentation_collection["documents"][0]
    assert duplicated_document["document_id"] == "SLD-001"
    assert duplicated_document["project_id"] == duplicate_context.project_id
    assert preserved_source.study_cases[0].source_revision == source_revision
    assert preserved_source.study_cases[0].project_id == context.project_id
    assert preserved_source.presentation_collection["documents"][0]["project_id"] == context.project_id
