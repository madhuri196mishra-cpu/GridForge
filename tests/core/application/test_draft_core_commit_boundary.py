from __future__ import annotations

import pytest

from core.application.bootstrap import create_application
from core.application.commands.draft_commands import (
    AddDraftEquipmentCommand,
    CommitNetworkCommand,
    ReplaceDraftConnectionWithBranchCommand,
)
from core.application.creation import CreationCommitIntent, CreationCommandPreparer
from core.application.creation_schema import creation_contracts_from_definitions

_CANONICAL_CREATION_CONTRACTS = creation_contracts_from_definitions()
from core.application.draft.diagnostics import DraftNetworkValidationError
from core.application.draft.handlers import DraftCommandHandlers
from core.application.draft.network import (
    DraftConnection,
    DraftEndpointReference,
    DraftEquipment,
    DraftNetwork,
)
from core.network import Network
from core.application.project import ProjectContext
from core.persistence.project_persistence import ProjectPersistenceService
from core.application.services.sld_service import SLDService
from ui.sld.sld_document import SLDDocument


def _equipment(
    *,
    draft_id: str,
    equipment_type: str,
    command_type: str,
    id_field: str,
    terminal_contract: tuple[str, ...],
    values: dict,
    parameter_mapping: dict[str, str],
    endpoint_mapping: dict[str, str] | None = None,
    placement: tuple[float, float] = (10.0, 20.0),
    endpoints: dict[str, DraftEndpointReference] | None = None,
) -> DraftEquipment:
    contract = _CANONICAL_CREATION_CONTRACTS[equipment_type]
    if tuple(terminal_contract) != tuple(contract["terminal_contract"]):
        raise ValueError(f"{equipment_type}: test fixture terminal inventory is not canonical.")
    if command_type != contract["command_type"] or id_field != contract["id_field"]:
        raise ValueError(f"{equipment_type}: test fixture command identity is not canonical.")
    if dict(parameter_mapping) != dict(contract["parameter_mapping"]):
        raise ValueError(f"{equipment_type}: test fixture parameter mapping is not canonical.")
    if dict(endpoint_mapping or {}) != dict(contract["endpoint_mapping"]):
        raise ValueError(f"{equipment_type}: test fixture endpoint mapping is not canonical.")
    return DraftEquipment(
        draft_id=draft_id,
        equipment_type=equipment_type,
        display_name=equipment_type.title(),
        terminal_contract=tuple(contract["terminal_contract"]),
        engineering_data=values,
        endpoints=endpoints or {},
        placement=placement,
        command_type=command_type,
        id_field=id_field,
        parameter_mapping=parameter_mapping,
        endpoint_mapping=endpoint_mapping or {},
        required_connection_terminals=tuple(contract["required_connection_terminals"]),
        parameter_contract=tuple(contract["parameter_contract"]),
        conditional_requirements=tuple(contract["conditional_requirements"]),
    )


def _bus(draft_id: str) -> DraftEquipment:
    return _equipment(
        draft_id=draft_id,
        equipment_type="bus",
        command_type="model.create_bus",
        id_field="bus_id",
        terminal_contract=("bus",),
        values={
            "nominal_voltage_kv": 132.0,
            "frequency_hz": 50.0,
            "in_service": True,
        },
        parameter_mapping={
            "nominal_voltage_kv": "nominal_voltage_kv",
            "frequency_hz": "frequency_hz",
            "in_service": "in_service",
        },
    )


def _transformer(draft_id: str) -> DraftEquipment:
    return _equipment(
        draft_id=draft_id,
        equipment_type="transformer",
        command_type="model.create_transformer",
        id_field="transformer_id",
        terminal_contract=("FROM", "TO"),
        values={
            "r": 0.01,
            "x": 0.05,
            "b": 0.0,
            "impedance_basis": "engineering",
            "impedance_base_voltage_kv": 132.0,
            "rate_mva": 10.0,
            "tap": 1.0,
            "shift": 0.0,
            "name": "Transformer T1",
        },
        parameter_mapping={
            "r": "r",
            "x": "x",
            "b": "b",
            "impedance_basis": "impedance_basis",
            "impedance_base_voltage_kv": "impedance_base_voltage_kv",
            "impedance_base_mva": "impedance_base_mva",
            "rate_mva": "rate_mva",
            "tap": "tap",
            "shift": "shift",
            "name": "name",
        },
        endpoint_mapping={"FROM": "endpoint_from", "TO": "endpoint_to"},
        placement=(40.0, 50.0),
    )


def _breaker(draft_id: str) -> DraftEquipment:
    return _equipment(
        draft_id=draft_id,
        equipment_type="breaker",
        command_type="model.create_breaker",
        id_field="breaker_id",
        terminal_contract=("from", "to"),
        values={
            "voltage_kv": 132.0,
            "current_a": 1000.0,
            "interrupting_ka": 25.0,
            "closed": True,
            "in_service": True,
        },
        parameter_mapping={
            "voltage_kv": "voltage_kv",
            "current_a": "current_a",
            "interrupting_ka": "interrupting_ka",
            "closed": "closed",
            "in_service": "in_service",
        },
        endpoint_mapping={"from": "endpoint_from", "to": "endpoint_to"},
    )


def _application_for_project(project_id: str, *, symbol_factory=None):
    """Build an Application with an active, document-scoped SLD project."""
    app = create_application(Network())
    initial = SLDDocument(f"{project_id}:initial", project_id=project_id)
    app.attach_sld_service(SLDService(
        initial,
        symbol_presentation_factory=symbol_factory or (
            lambda element_type: {
                "symbol_id": f"test-symbol-{element_type}",
                "definition_id": f"test-definition-{element_type}",
            }
        ),
    ))
    app.configure_project_presentation_contract(
        factory=lambda context: SLDDocument(
            f"{context.project_id}:sld", project_id=context.project_id
        ),
        serializer=lambda value: value.to_dict(),
        deserializer=lambda data: SLDDocument.from_dict(data),
    )
    app.new_project("Draft commit regression", project_id=project_id)
    return app


def _commit(app, draft: DraftNetwork):
    app.set_draft_network(draft)
    document_id = app.presentation.document_id
    active_draft = app.capture_draft_network_snapshot(document_id)
    return app.execute(
        CommitNetworkCommand(
            project_id=active_draft.project_id,
            activation_generation=active_draft.activation_generation,
            draft_network=active_draft.to_dict(),
            document_id=document_id,
        )
    )




def _connect_terminal(
    draft: DraftNetwork,
    *,
    connection_id: str,
    bus_id: str,
    attachment_id: str,
    equipment_id: str,
    equipment_type: str,
    terminal_role: str,
    route: dict | None = None,
) -> None:
    """Connect one required equipment terminal to a canonical Bus attachment."""
    connection_fields = {
        "connection_id": connection_id,
        "source": DraftEndpointReference.bus(
            bus_id=bus_id, attachment_id=attachment_id, scope="draft"
        ),
        "target": DraftEndpointReference.terminal(
            draft_id=equipment_id,
            equipment_type=equipment_type,
            terminal_role=terminal_role,
        ),
    }
    if route is not None:
        connection_fields["route"] = route
    draft.add_connection(DraftConnection(**connection_fields))


def test_creation_intent_matches_canonical_preparer_for_bus_transformer_breaker():
    preparer = CreationCommandPreparer()
    canonical_contracts = creation_contracts_from_definitions()

    intents = (
        CreationCommitIntent(
            command_type="model.create_bus",
            id_field="bus_id",
            object_id="bus-b1",
            parameter_mapping=_bus("b1").parameter_mapping,
            endpoint_mapping={},
            values=dict(_bus("b1").engineering_data),
            endpoints={},
            position=(1.0, 2.0),
            parameter_contract=tuple(canonical_contracts["bus"]["parameter_contract"]),
            conditional_requirements=tuple(canonical_contracts["bus"]["conditional_requirements"]),
            equipment_type="bus",
        ),
        CreationCommitIntent(
            command_type="model.create_transformer",
            id_field="transformer_id",
            object_id="transformer-t1",
            parameter_mapping=_transformer("t1").parameter_mapping,
            endpoint_mapping=dict(_transformer("t1").endpoint_mapping),
            values=dict(_transformer("t1").engineering_data),
            endpoints={},
            position=(3.0, 4.0),
            parameter_contract=tuple(canonical_contracts["transformer"]["parameter_contract"]),
            conditional_requirements=tuple(canonical_contracts["transformer"]["conditional_requirements"]),
            equipment_type="transformer",
        ),
        CreationCommitIntent(
            command_type="model.create_breaker",
            id_field="breaker_id",
            object_id="breaker-k1",
            parameter_mapping=_breaker("k1").parameter_mapping,
            endpoint_mapping=dict(_breaker("k1").endpoint_mapping),
            values=dict(_breaker("k1").engineering_data),
            endpoints={},
            position=(5.0, 6.0),
            parameter_contract=tuple(canonical_contracts["breaker"]["parameter_contract"]),
            conditional_requirements=tuple(canonical_contracts["breaker"]["conditional_requirements"]),
            equipment_type="breaker",
        ),
    )

    commands = tuple(
        preparer.prepare(intent, canonical_contract=canonical_contracts[intent.equipment_type])
        for intent in intents
    )

    assert [command.command_type for command in commands] == [
        "model.create_bus",
        "model.create_transformer",
        "model.create_breaker",
    ]
    assert commands[0].payload["bus_id"] == "bus-b1"
    assert commands[1].payload["transformer_id"] == "transformer-t1"
    assert commands[2].payload["breaker_id"] == "breaker-k1"


def test_commit_prepares_multiple_equipment_deterministically_and_clears_draft():
    app = _application_for_project("project-1")
    draft = DraftNetwork("project-1", app.project_lifecycle.activation_generation)
    draft.add_equipment(_transformer("t2"))
    draft.add_equipment(_bus("b1"))
    draft.add_equipment(_bus("b2"))
    draft.add_equipment(_bus("b3"))
    draft.add_equipment(_breaker("k1"))
    _connect_terminal(draft, connection_id="wire-t2-from", bus_id="b1", attachment_id="attachment-0", equipment_id="t2", equipment_type="transformer", terminal_role="FROM")
    _connect_terminal(draft, connection_id="wire-t2-to", bus_id="b2", attachment_id="attachment-0", equipment_id="t2", equipment_type="transformer", terminal_role="TO")
    _connect_terminal(draft, connection_id="wire-k1-from", bus_id="b2", attachment_id="attachment-1", equipment_id="k1", equipment_type="breaker", terminal_role="from")
    _connect_terminal(draft, connection_id="wire-k1-to", bus_id="b3", attachment_id="attachment-0", equipment_id="k1", equipment_type="breaker", terminal_role="to")

    result = _commit(app, draft)

    assert result.success
    assert not app.draft_network.equipment
    ids = {element.object_id for element in app.read_network().elements}
    assert "bus-b1" in ids
    assert "breaker-k1" in ids
    assert "transformer-t2" in ids


def test_bus_breaker_bus_commit_projects_core_connections_and_supports_undo_redo():
    draft = DraftNetwork("project-bus-breaker-bus", 1)
    draft.add_equipment(_bus("a"))
    draft.add_equipment(_bus("b"))
    draft.add_equipment(_breaker("breaker-main"))
    _connect_terminal(
        draft,
        connection_id="wire-bus-a-breaker",
        bus_id="a",
        attachment_id="attachment-0",
        equipment_id="breaker-main",
        equipment_type="breaker",
        terminal_role="from",
        route=_route(),
    )
    _connect_terminal(
        draft,
        connection_id="wire-breaker-bus-b",
        bus_id="b",
        attachment_id="attachment-1",
        equipment_id="breaker-main",
        equipment_type="breaker",
        terminal_role="to",
    )

    app, result, document = _commit_with_sld(draft)

    assert result.success
    network = app.read_network()
    assert {item.object_id for item in network.elements} >= {
        "bus-a",
        "bus-b",
        "breaker-breaker-main",
    }
    wires = {item.connection_id: item for item in network.simple_wires}
    assert set(wires) == {"wire-bus-a-breaker", "wire-breaker-bus-b"}
    def endpoint_identity(endpoint):
        # Core Simple Wire read models carry a discriminator-led topology
        # reference; Bus/terminal identity is nested under "endpoint".
        reference = endpoint.get("endpoint", endpoint)
        return reference["object_id"]

    assert endpoint_identity(wires["wire-bus-a-breaker"].endpoint_a) == "bus-a"
    assert endpoint_identity(wires["wire-bus-a-breaker"].endpoint_b) == "breaker-breaker-main"
    assert endpoint_identity(wires["wire-breaker-bus-b"].endpoint_a) == "bus-b"
    assert endpoint_identity(wires["wire-breaker-bus-b"].endpoint_b) == "breaker-breaker-main"
    assert document.model.get_connection("sld-wire-wire-bus-a-breaker") is not None
    assert document.model.get_connection("sld-wire-wire-breaker-bus-b") is not None

    assert app.undo(scope_kind="project").success
    assert app.read_network().simple_wires == ()
    assert document.model.get_connection_optional("sld-wire-wire-bus-a-breaker") is None
    assert document.model.get_connection_optional("sld-wire-wire-breaker-bus-b") is None
    assert len(app.draft_network.equipment) == 3

    assert app.redo(scope_kind="project").success
    assert {item.connection_id for item in app.read_network().simple_wires} == {
        "wire-bus-a-breaker",
        "wire-breaker-bus-b",
    }
    assert document.model.get_connection("sld-wire-wire-bus-a-breaker") is not None
    assert document.model.get_connection("sld-wire-wire-breaker-bus-b") is not None


def test_commit_rejects_missing_required_engineering_data_before_core_mutation():
    app = _application_for_project("project-2")
    draft = DraftNetwork("project-2", app.project_lifecycle.activation_generation)
    invalid = _transformer("t-invalid")
    invalid = DraftEquipment(
        **{
            **{name: getattr(invalid, name) for name in (
                "draft_id", "equipment_type", "display_name", "terminal_contract",
                "endpoints", "placement", "presentation", "validation_state",
                "command_type", "id_field", "parameter_mapping", "endpoint_mapping",
            )},
            "engineering_data": {"r": 0.01, "x": 0.05},
        }
    )
    draft.add_equipment(invalid)

    with pytest.raises(Exception):
        _commit(app, draft)

    assert app.read_network().elements == ()
    assert len(app.draft_network.equipment) == 1


def test_commit_rejects_core_identity_collision_before_mutation():
    app = _application_for_project("project-3")
    draft = DraftNetwork("project-3", app.project_lifecycle.activation_generation)
    draft.add_equipment(_bus("b1"))

    # Establish the exact deterministic Core identity expected from the
    # Application commit mapping without using a UI-created Core object.
    app.execute(
        __import__("core.application.commands.model_commands", fromlist=["CreateBusCommand"]).CreateBusCommand(
            bus_id="bus-b1",
            nominal_voltage_kv=132.0,
            frequency_hz=50.0,
        )
    )

    with pytest.raises(Exception):
        _commit(app, draft)

    assert len(app.draft_network.equipment) == 1
    assert len(app.read_network().elements) == 1


def test_draft_endpoint_translation_maps_draft_bus_and_terminal_to_core_identity():
    resolver = __import__(
        "core.application.draft.handlers",
        fromlist=["DraftConnectivityResolver"],
    ).DraftConnectivityResolver()

    bus_endpoint = DraftEndpointReference.bus(
        bus_id="b1",
        attachment_id="attachment-0",
    )
    terminal_endpoint = DraftEndpointReference.terminal(
        draft_id="t1",
        equipment_type="transformer",
        terminal_role="FROM",
    )

    bus_ref = resolver._to_core_endpoint(bus_endpoint, {"b1": "bus-b1", "t1": "transformer-t1"})
    terminal_ref = resolver._to_core_endpoint(
        terminal_endpoint,
        {"b1": "bus-b1", "t1": "transformer-t1"},
    )

    assert bus_ref.to_mapping()["object_id"] == "bus-b1"
    assert terminal_ref.to_mapping()["object_id"] == "transformer-t1"
    assert terminal_ref.to_mapping()["terminal_role"] == "FROM"


def test_commit_undo_restores_draft_and_redo_recommits():
    app = _application_for_project("project-undo")
    draft = DraftNetwork("project-undo", app.project_lifecycle.activation_generation)
    draft.add_equipment(_bus("b1"))

    assert _commit(app, draft).success
    assert not app.draft_network.equipment
    assert any(element.object_id == "bus-b1" for element in app.read_network().elements)

    assert app.undo(scope_kind="project").success
    assert len(app.draft_network.equipment) == 1
    assert not app.read_network().elements

    assert app.redo(scope_kind="project").success
    assert not app.draft_network.equipment
    assert any(element.object_id == "bus-b1" for element in app.read_network().elements)


def _route() -> dict:
    return {
        "routing_mode": "orthogonal",
        "ownership": "engineer",
        "points": [
            [100.0, 200.0],
            [150.0, 200.0],
            [150.0, 300.0],
        ],
    }


def _commit_with_sld(draft: DraftNetwork):
    app = _application_for_project(
        draft.project_id,
        symbol_factory=lambda element_type: {
            "symbol_id": f"test-symbol-{element_type}",
            "definition_id": f"test-definition-{element_type}",
        },
    )
    document = app.presentation
    if draft.activation_generation != app.project_lifecycle.activation_generation:
        draft = DraftNetwork.from_dict(
            draft.to_dict(),
            project_id=draft.project_id,
            activation_generation=app.project_lifecycle.activation_generation,
        )
    app.set_draft_network(draft)
    active_draft = app.capture_draft_network_snapshot(document.document_id)
    result = app.execute(CommitNetworkCommand(
        project_id=active_draft.project_id,
        activation_generation=active_draft.activation_generation,
        draft_network=active_draft.to_dict(),
        document_id=document.document_id,
    ))
    return app, result, document

def test_valid_draft_connection_commits_as_core_simple_wire():
    app = _application_for_project("project-4")
    draft = DraftNetwork("project-4", app.project_lifecycle.activation_generation)
    bus = _bus("b1")
    transformer = _transformer("t1")
    draft.add_equipment(bus)
    draft.add_equipment(_bus("b2"))
    draft.add_equipment(transformer)
    _connect_terminal(draft, connection_id="wire-1", bus_id="b1", attachment_id="attachment-0", equipment_id="t1", equipment_type="transformer", terminal_role="FROM")
    _connect_terminal(draft, connection_id="wire-2", bus_id="b2", attachment_id="attachment-1", equipment_id="t1", equipment_type="transformer", terminal_role="TO")

    result = _commit(app, draft)

    assert result.success
    network = app.read_network()
    assert any(
        str(connection.connection_id) == "wire-1"
        for connection in network.simple_wires
    )
    assert not app.draft_network.connections



def test_commit_without_authored_route_points_projects_complete_default_sld_route():
    draft = DraftNetwork("project-default-route", 1)
    draft.add_equipment(_bus("route-source"))
    draft.add_equipment(_bus("route-target"))
    draft.add_equipment(_transformer("route-transformer"))
    _connect_terminal(
        draft,
        connection_id="wire-default-route",
        bus_id="route-source",
        attachment_id="attachment-0",
        equipment_id="route-transformer",
        equipment_type="transformer",
        terminal_role="FROM",
    )
    _connect_terminal(
        draft,
        connection_id="wire-default-route-to",
        bus_id="route-target",
        attachment_id="attachment-0",
        equipment_id="route-transformer",
        equipment_type="transformer",
        terminal_role="TO",
    )

    app, result, document = _commit_with_sld(draft)

    assert result.success
    connection = document.model.get_connection("sld-wire-wire-default-route")
    assert connection.route.to_dict() == {
        "routing_mode": "orthogonal",
        "ownership": "auto",
        "points": [],
    }


def test_commit_persists_engineer_authored_draft_route_structurally():
    draft = DraftNetwork("project-route", 1)
    draft.add_equipment(_bus("b1"))
    draft.add_equipment(_bus("b2"))
    draft.add_equipment(_transformer("t1"))
    authored_route = _route()
    _connect_terminal(draft, connection_id="wire-route", bus_id="b1", attachment_id="attachment-0", equipment_id="t1", equipment_type="transformer", terminal_role="FROM", route=authored_route)
    _connect_terminal(draft, connection_id="wire-route-to", bus_id="b2", attachment_id="attachment-0", equipment_id="t1", equipment_type="transformer", terminal_role="TO")

    app, result, document = _commit_with_sld(draft)

    assert result.success
    connection = document.model.get_connection("sld-wire-wire-route")
    assert connection.route.to_dict() == authored_route
    assert connection.properties["route_owner"] == "engineer"


def test_commit_route_is_not_replaced_by_generated_routing():
    draft = DraftNetwork("project-route-generated", 1)
    draft.add_equipment(_bus("b1"))
    draft.add_equipment(_bus("b2"))
    draft.add_equipment(_transformer("t1"))
    authored_route = {"routing_mode": "orthogonal", "ownership": "engineer", "points": [[901.0, 902.0], [903.0, 904.0], [905.0, 906.0]]}
    _connect_terminal(draft, connection_id="wire-distinctive", bus_id="b1", attachment_id="attachment-0", equipment_id="t1", equipment_type="transformer", terminal_role="FROM", route=authored_route)
    _connect_terminal(draft, connection_id="wire-distinctive-to", bus_id="b2", attachment_id="attachment-0", equipment_id="t1", equipment_type="transformer", terminal_role="TO")

    app, result, document = _commit_with_sld(draft)

    assert result.success
    assert document.model.get_connection("sld-wire-wire-distinctive").route.to_dict() == authored_route


def test_commit_route_undo_redo_restores_the_same_persistent_sld_route():
    draft = DraftNetwork("project-route-history", 1)
    draft.add_equipment(_bus("b1"))
    draft.add_equipment(_bus("b2"))
    draft.add_equipment(_transformer("t1"))
    authored_route = _route()
    _connect_terminal(draft, connection_id="wire-history", bus_id="b1", attachment_id="attachment-0", equipment_id="t1", equipment_type="transformer", terminal_role="FROM", route=authored_route)
    _connect_terminal(draft, connection_id="wire-history-to", bus_id="b2", attachment_id="attachment-0", equipment_id="t1", equipment_type="transformer", terminal_role="TO")

    app, result, document = _commit_with_sld(draft)
    assert result.success
    assert document.model.get_connection("sld-wire-wire-history").route.to_dict() == authored_route

    assert app.undo(scope_kind="project").success
    assert document.model.get_connection_optional("sld-wire-wire-history") is None

    assert app.redo(scope_kind="project").success
    assert document.model.get_connection("sld-wire-wire-history").route.to_dict() == authored_route



@pytest.mark.parametrize("equipment_type", ("line", "cable"))

@pytest.mark.parametrize("equipment_type", ("line", "cable"))
def test_draft_branch_commit_rolls_back_after_second_sld_lead_is_inserted(
    equipment_type, monkeypatch
):
    project_id = f"project-branch-rollback-{equipment_type}"
    draft = DraftNetwork(project_id, 1)
    draft.add_equipment(_bus("branch-rollback-source"))
    draft.add_equipment(_bus("branch-rollback-target"))
    branch = _branch_equipment(
        f"branch-rollback-{equipment_type}", equipment_type, {}
    )
    draft.add_equipment(branch)
    _connect_terminal(
        draft,
        connection_id=f"wire-rollback-{equipment_type}-from",
        bus_id="branch-rollback-source",
        attachment_id="attachment-0",
        equipment_id=branch.draft_id,
        equipment_type=equipment_type,
        terminal_role="FROM",
        route={"points": [[31.0, 32.0]]},
    )
    _connect_terminal(
        draft,
        connection_id=f"wire-rollback-{equipment_type}-to",
        bus_id="branch-rollback-target",
        attachment_id="attachment-0",
        equipment_id=branch.draft_id,
        equipment_type=equipment_type,
        terminal_role="TO",
        route={"points": [[41.0, 42.0]]},
    )
    app, document = _application_for_project(project_id), None
    document = app.presentation
    app.set_draft_network(draft)
    captured = app.capture_draft_network_snapshot(document.document_id)
    captured_payload = captured.to_dict()
    model = document.model
    original_create_connection = model.create_connection
    failed_connection_id = f"sld-wire-wire-rollback-{equipment_type}-to"
    calls = []

    def insert_then_fail_on_second_lead(*args, **kwargs):
        connection_id = kwargs.get("connection_id")
        created = original_create_connection(*args, **kwargs)
        calls.append(connection_id)
        if connection_id == failed_connection_id:
            raise RuntimeError("simulated failure after second SLD lead insertion")
        return created

    monkeypatch.setattr(model, "create_connection", insert_then_fail_on_second_lead)

    with pytest.raises(Exception):
        app.execute(CommitNetworkCommand(
            project_id=captured.project_id,
            activation_generation=captured.activation_generation,
            draft_network=captured_payload,
            document_id=document.document_id,
        ))

    network = app.read_network()
    branch_id = f"{equipment_type}-{branch.draft_id}"
    assert calls == [
        f"sld-wire-wire-rollback-{equipment_type}-from",
        failed_connection_id,
    ]
    assert network.get_by_identity(branch_id) is None
    assert network.elements == ()
    assert network.simple_wires == ()
    assert document.model.get_node_optional(f"sld-branch-{branch_id}") is None
    assert document.model.get_connection_optional(
        f"sld-wire-wire-rollback-{equipment_type}-from"
    ) is None
    assert document.model.get_connection_optional(failed_connection_id) is None
    assert app.draft_network.to_dict() == captured_payload
    assert app.undo_count() == 0
    assert app.redo_count() == 0
    assert app._command_manager.integrity_state == "CLEAN"



def test_draft_branch_commit_save_reload_preserves_core_and_sld_identity(
    equipment_type, tmp_path
):
    project_id = f"project-branch-roundtrip-{equipment_type}"
    draft = DraftNetwork(project_id, 1)
    draft.add_equipment(_bus("branch-roundtrip-source"))
    draft.add_equipment(_bus("branch-roundtrip-target"))
    branch = _branch_equipment(
        f"branch-roundtrip-{equipment_type}", equipment_type, {}
    )
    draft.add_equipment(branch)
    from_route = {
        "routing_mode": "orthogonal",
        "ownership": "engineer",
        "points": [[111.0, 112.0], [113.0, 114.0]],
    }
    to_route = {
        "routing_mode": "manual",
        "ownership": "engineer",
        "points": [[211.0, 212.0], [213.0, 214.0]],
    }
    _connect_terminal(
        draft,
        connection_id=f"wire-roundtrip-{equipment_type}-from",
        bus_id="branch-roundtrip-source",
        attachment_id="attachment-0",
        equipment_id=branch.draft_id,
        equipment_type=equipment_type,
        terminal_role="FROM",
        route=from_route,
    )
    _connect_terminal(
        draft,
        connection_id=f"wire-roundtrip-{equipment_type}-to",
        bus_id="branch-roundtrip-target",
        attachment_id="attachment-0",
        equipment_id=branch.draft_id,
        equipment_type=equipment_type,
        terminal_role="TO",
        route=to_route,
    )

    app, result, document = _commit_with_sld(draft)
    assert result.success
    branch_id = f"{equipment_type}-{branch.draft_id}"
    branch_node_id = f"sld-branch-{branch_id}"
    from_sld_id = f"sld-wire-wire-roundtrip-{equipment_type}-from"
    to_sld_id = f"sld-wire-wire-roundtrip-{equipment_type}-to"
    assert app.read_network().get_by_identity(branch_id) is not None
    assert document.model.get_node_optional(branch_node_id) is not None
    assert document.model.get_connection(from_sld_id).route.to_dict() == from_route
    assert document.model.get_connection(to_sld_id).route.to_dict() == to_route

    package_path = tmp_path / f"{equipment_type}-branch-roundtrip.gridforge"
    context = ProjectContext(project_id, "Branch round-trip", None)
    ProjectPersistenceService().save(
        context,
        app._command_manager.context.network,
        document.to_dict(),
        package_path,
    )
    loaded = ProjectPersistenceService().load(package_path)
    restored = SLDDocument.from_dict(loaded.presentation)

    assert loaded.network.get_by_identity(branch_id) is not None
    assert restored.model.get_node_optional(branch_node_id) is not None
    assert restored.model.get_connection(from_sld_id).route.to_dict() == from_route
    assert restored.model.get_connection(to_sld_id).route.to_dict() == to_route
    assert restored.model.get_connection(from_sld_id).properties["core_connection_id"] == (
        f"wire-roundtrip-{equipment_type}-from"
    )
    assert restored.model.get_connection(to_sld_id).properties["core_connection_id"] == (
        f"wire-roundtrip-{equipment_type}-to"
    )


def test_commit_route_save_reload_preserves_persistent_sld_route(tmp_path):
    draft = DraftNetwork("project-route-persistence", 1)
    draft.add_equipment(_bus("b1"))
    draft.add_equipment(_bus("b2"))
    draft.add_equipment(_transformer("t1"))
    authored_route = _route()
    _connect_terminal(draft, connection_id="wire-persist", bus_id="b1", attachment_id="attachment-0", equipment_id="t1", equipment_type="transformer", terminal_role="FROM", route=authored_route)
    _connect_terminal(draft, connection_id="wire-persist-to", bus_id="b2", attachment_id="attachment-0", equipment_id="t1", equipment_type="transformer", terminal_role="TO")

    app, result, document = _commit_with_sld(draft)
    assert result.success

    path = tmp_path / "route-roundtrip.gridforge"
    context = ProjectContext(draft.project_id, "Route Persistence", None)
    ProjectPersistenceService().save(context, app._command_manager.context.network, document.to_dict(), path)
    loaded = ProjectPersistenceService().load(path)
    restored = SLDDocument.from_dict(loaded.presentation)

    assert restored.model.get_connection("sld-wire-wire-persist").route.to_dict() == authored_route


def test_commit_rejects_stale_snapshot_without_discarding_newer_draft_changes():
    app = _application_for_project("project-stale-snapshot")
    draft = DraftNetwork("project-stale-snapshot", app.project_lifecycle.activation_generation)
    draft.add_equipment(_bus("b1"))
    app.set_draft_network(draft)
    stale_payload = draft.to_dict()

    # Model a later, valid Application-owned authoring command after the
    # original commit snapshot was captured.
    app.execute(AddDraftEquipmentCommand(
        equipment=_bus("b2").to_dict(),
        document_id=app.presentation.document_id,
    ))

    with pytest.raises(DraftNetworkValidationError, match="current active DraftNetwork snapshot"):
        app.execute(
            CommitNetworkCommand(
                project_id=draft.project_id,
                activation_generation=draft.activation_generation,
                draft_network=stale_payload,
                document_id=app.presentation.document_id,
            )
        )

    assert app.read_network().elements == ()
    assert {item.draft_id for item in app.draft_network.equipment} == {"b1", "b2"}


def test_application_draft_network_exposes_only_detached_snapshots():
    app = _application_for_project("project-detached-draft")
    supplied = DraftNetwork("project-detached-draft", app.project_lifecycle.activation_generation)
    supplied.add_equipment(_bus("b1"))
    app.set_draft_network(supplied)

    # Mutating the caller-owned object after installation must not mutate the
    # Application-owned authoring state.
    supplied.add_equipment(_bus("b2"))

    # The compatibility property is a detached value snapshot, not a live
    # mutation handle into the Application.
    exposed = app.draft_network
    exposed.add_equipment(_bus("b3"))
    assert {item.draft_id for item in app.draft_network.equipment} == {"b1"}

    # Active authoring changes remain available through Application commands.
    app.execute(AddDraftEquipmentCommand(
        equipment=_bus("b2").to_dict(),
        document_id=app.presentation.document_id,
    ))
    assert {item.draft_id for item in app.draft_network.equipment} == {"b1", "b2"}


def test_empty_draft_commit_is_rejected_and_retained():
    app = _application_for_project("project-5")
    draft = DraftNetwork("project-5", app.project_lifecycle.activation_generation)

    with pytest.raises(Exception):
        _commit(app, draft)

    assert not app.read_network().elements
    assert not draft.equipment
    assert not draft.connections


def test_draft_equipment_persists_presentation_layer_without_changing_core_contract():
    equipment = _bus("layered-bus")
    layered = DraftEquipment.from_dict({**equipment.to_dict(), "layer_id": "protection"})
    restored = DraftEquipment.from_dict(layered.to_dict())
    assert restored.layer_id == "protection"

    draft = DraftNetwork("project-layered", 1)
    draft.add_equipment(restored)
    updated = draft.update_equipment("layered-bus", layer_id="control")
    assert updated.layer_id == "control"
    assert DraftNetwork.from_dict(
        draft.to_dict(),
        project_id="project-layered",
        activation_generation=1,
    ).require_equipment("layered-bus").layer_id == "control"


def test_draft_connection_presentation_layer_round_trips_and_survives_route_update():
    # This test is about presentation-layer persistence. Use explicit draft
    # Bus equipment so endpoint membership is self-contained and does not
    # depend on a separately injected active Core Network.
    draft = DraftNetwork("project-layer-wire", 1)
    draft.add_equipment(_bus("layered-source"))
    draft.add_equipment(_bus("layered-target"))
    source = DraftEndpointReference.bus(
        bus_id="layered-source", attachment_id="attachment-0"
    )
    target = DraftEndpointReference.bus(
        bus_id="layered-target", attachment_id="attachment-0"
    )
    connection = DraftConnection(
        connection_id="layered-wire",
        source=source,
        target=target,
        route={"points": [(10.0, 20.0)]},
        layer_id="protection",
    )

    legacy_payload = connection.to_dict()
    restored = DraftConnection.from_dict(legacy_payload)
    assert restored.layer_id == "protection"
    assert DraftConnection.from_dict({
        key: value for key, value in legacy_payload.items() if key != "layer_id"
    }).layer_id == "default"

    draft.add_connection(restored)
    updated = draft.update_connection_route(
        "layered-wire",
        {"points": [(30.0, 40.0)]},
    )
    assert updated.layer_id == "protection"
    assert DraftNetwork.from_dict(
        draft.to_dict(),
        project_id="project-layer-wire",
        activation_generation=1,
    ).connections[0].layer_id == "protection"



def test_commit_network_command_requires_captured_document_identity():
    from core.application.commands.draft_commands import CommitNetworkCommand

    with pytest.raises(TypeError):
        CommitNetworkCommand(
            project_id="project-command-contract",
            activation_generation=1,
            draft_network={"equipment": [], "connections": []},
        )

    with pytest.raises(ValueError, match="captured, non-empty document_id"):
        CommitNetworkCommand(
            project_id="project-command-contract",
            activation_generation=1,
            draft_network={"equipment": [], "connections": []},
            document_id="   ",
        )


class _DraftUndoRecorder:
    def __init__(self):
        self.callbacks = []

    def record_undo(self, callback):
        self.callbacks.append(callback)


def _branch_equipment(
    draft_id: str, equipment_type: str, route: dict,
    *, connection_id: str = "wire-original", layer_id: str = "default",
) -> DraftEquipment:
    contract = _CANONICAL_CREATION_CONTRACTS[equipment_type]
    values = (
        {
            "resistance_ohm": 0.05,
            "reactance_ohm": 0.4,
            "rate_mva": 100.0,
            "shunt_susceptance_siemens": 0.0,
            "name": "L-Branch",
        }
        if equipment_type == "line"
        else {
            "length_km": 0.2,
            "r1_ohm_per_km": 0.1,
            "x1_ohm_per_km": 0.08,
            "b1_us_per_km": 0.0,
            "conductor_count": 1,
            "name": "C-Branch",
        }
    )
    item = _equipment(
        draft_id=draft_id,
        equipment_type=equipment_type,
        command_type=contract["command_type"],
        id_field=contract["id_field"],
        terminal_contract=tuple(contract["terminal_contract"]),
        values=values,
        parameter_mapping=dict(contract["parameter_mapping"]),
        endpoint_mapping=dict(contract["endpoint_mapping"]),
    )
    data = item.to_dict()
    data["presentation"] = {
        "branch_replacement": {
            "connection_id": connection_id,
            "route": route,
            "layer_id": layer_id,
        }
    }
    return DraftEquipment.from_dict(data)


@pytest.mark.parametrize("equipment_type", ("line", "cable"))
def test_draft_branch_replacement_is_atomic_and_reversible(equipment_type):
    draft = DraftNetwork("project-branch-replacement", 1)
    draft.add_equipment(_bus("bus-source"))
    draft.add_equipment(_bus("bus-target"))
    original = DraftConnection(
        connection_id="wire-original",
        source=DraftEndpointReference.bus(bus_id="bus-source", attachment_id="attachment-0"),
        target=DraftEndpointReference.bus(bus_id="bus-target", attachment_id="attachment-0"),
        route={"points": ((10.0, 10.0), (20.0, 10.0))},
        layer_id="default",
    )
    draft.add_connection(original)
    equipment = _branch_equipment("branch-1", equipment_type, dict(original.route))
    from_ref = DraftEndpointReference.terminal(
        draft_id="branch-1", equipment_type=equipment_type, terminal_role="FROM"
    )
    to_ref = DraftEndpointReference.terminal(
        draft_id="branch-1", equipment_type=equipment_type, terminal_role="TO"
    )
    leads = (
        DraftConnection(
            connection_id="wire-source-branch",
            source=original.source,
            target=from_ref,
            layer_id="default",
        ),
        DraftConnection(
            connection_id="wire-branch-target",
            source=to_ref,
            target=original.target,
            layer_id="default",
        ),
    )
    command = ReplaceDraftConnectionWithBranchCommand(
        connection_id=original.connection_id,
        equipment=equipment.to_dict(),
        connections=tuple(item.to_dict() for item in leads),
        expected_snapshot_id=draft.snapshot_id,
        expected_revision=draft.revision,
        expected_draft_snapshot=draft.to_dict(),
        document_id="sld-document",
    )
    transaction = _DraftUndoRecorder()
    handlers = DraftCommandHandlers(lambda document_id: draft)

    result = handlers.replace_connection_with_branch(
        command, type("Context", (), {"network": None})(), transaction
    )

    assert result.success
    assert len(transaction.callbacks) == 1
    assert draft.require_equipment("branch-1").equipment_type == equipment_type
    assert {item.connection_id for item in draft.connections} == {
        "wire-source-branch", "wire-branch-target"
    }
    transaction.callbacks[0]()
    assert draft.require_equipment("bus-source").equipment_type == "bus"
    assert draft.require_equipment("bus-target").equipment_type == "bus"
    assert {item.connection_id for item in draft.connections} == {"wire-original"}
    assert draft.connections[0].to_dict() == original.to_dict()


def test_draft_branch_replacement_rejects_invalid_second_lead_without_mutation():
    draft = DraftNetwork("project-branch-replacement-invalid", 1)
    draft.add_equipment(_bus("bus-source"))
    draft.add_equipment(_bus("bus-target"))
    draft.add_equipment(_bus("bus-wrong-target"))
    original = DraftConnection(
        connection_id="wire-original",
        source=DraftEndpointReference.bus(bus_id="bus-source", attachment_id="attachment-0"),
        target=DraftEndpointReference.bus(bus_id="bus-target", attachment_id="attachment-0"),
        route={"points": ((10.0, 10.0),)},
        layer_id="default",
    )
    draft.add_connection(original)
    equipment = _branch_equipment("branch-1", "line", dict(original.route))
    from_ref = DraftEndpointReference.terminal(
        draft_id="branch-1", equipment_type="line", terminal_role="FROM"
    )
    to_ref = DraftEndpointReference.terminal(
        draft_id="branch-1", equipment_type="line", terminal_role="TO"
    )
    leads = (
        DraftConnection("wire-source-branch", original.source, from_ref),
        DraftConnection(
            "wire-branch-target",
            to_ref,
            DraftEndpointReference.bus(bus_id="bus-wrong-target", attachment_id="attachment-0"),
        ),
    )
    command = ReplaceDraftConnectionWithBranchCommand(
        connection_id=original.connection_id,
        equipment=equipment.to_dict(),
        connections=tuple(item.to_dict() for item in leads),
        expected_snapshot_id=draft.snapshot_id,
        expected_revision=draft.revision,
        expected_draft_snapshot=draft.to_dict(),
        document_id="sld-document",
    )
    transaction = _DraftUndoRecorder()
    handlers = DraftCommandHandlers(lambda document_id: draft)

    with pytest.raises(ValueError, match="preserve source"):
        handlers.replace_connection_with_branch(
            command, type("Context", (), {"network": None})(), transaction
        )

    assert transaction.callbacks == []
    assert draft.connections == (original,)
    assert all(item.draft_id != "branch-1" for item in draft.equipment)


def test_draft_branch_replacement_rejects_authoring_graph_change_after_capture():
    draft = DraftNetwork("project-branch-stale", 1)
    draft.add_equipment(_bus("bus-source"))
    draft.add_equipment(_bus("bus-target"))
    original = DraftConnection(
        connection_id="wire-stale-original",
        source=DraftEndpointReference.bus(bus_id="bus-source", attachment_id="attachment-0"),
        target=DraftEndpointReference.bus(bus_id="bus-target", attachment_id="attachment-0"),
    )
    draft.add_connection(original)
    equipment = _branch_equipment("branch-stale", "line", {})
    from_ref = DraftEndpointReference.terminal(
        draft_id="branch-stale", equipment_type="line", terminal_role="FROM"
    )
    to_ref = DraftEndpointReference.terminal(
        draft_id="branch-stale", equipment_type="line", terminal_role="TO"
    )
    leads = (
        DraftConnection("wire-stale-from", original.source, from_ref),
        DraftConnection("wire-stale-to", to_ref, original.target),
    )
    command = ReplaceDraftConnectionWithBranchCommand(
        connection_id=original.connection_id,
        equipment=equipment.to_dict(),
        connections=tuple(item.to_dict() for item in leads),
        expected_snapshot_id=draft.snapshot_id,
        expected_revision=draft.revision,
        expected_draft_snapshot=draft.to_dict(),
        document_id="sld-document",
    )
    draft.add_equipment(_bus("bus-added-after-capture"))
    transaction = _DraftUndoRecorder()
    handlers = DraftCommandHandlers(lambda document_id: draft)

    with pytest.raises(ValueError, match="authoring graph differs"):
        handlers.replace_connection_with_branch(
            command, type("Context", (), {"network": None})(), transaction
        )

    assert transaction.callbacks == []
    assert draft.connections == (original,)
    assert all(item.draft_id != "branch-stale" for item in draft.equipment)


def test_application_branch_replacement_undo_redo_restores_exact_draft_wire():
    project_id = "project-branch-executor"
    app = _application_for_project(project_id)
    document = app.presentation
    draft = DraftNetwork(project_id, app.project_lifecycle.activation_generation)
    draft.add_equipment(_bus("bus-source"))
    draft.add_equipment(_bus("bus-target"))
    original = DraftConnection(
        connection_id="wire-original",
        source=DraftEndpointReference.bus(bus_id="bus-source", attachment_id="attachment-0"),
        target=DraftEndpointReference.bus(bus_id="bus-target", attachment_id="attachment-0"),
        route={"points": ((10.0, 10.0), (20.0, 10.0))},
        layer_id="default",
    )
    draft.add_connection(original)
    app.set_draft_network(draft)
    snapshot = app.capture_draft_network_snapshot(document.document_id)
    equipment = _branch_equipment("branch-executor", "line", dict(original.route))
    from_ref = DraftEndpointReference.terminal(
        draft_id="branch-executor", equipment_type="line", terminal_role="FROM"
    )
    to_ref = DraftEndpointReference.terminal(
        draft_id="branch-executor", equipment_type="line", terminal_role="TO"
    )
    leads = (
        DraftConnection("wire-executor-from", original.source, from_ref, layer_id=original.layer_id),
        DraftConnection("wire-executor-to", to_ref, original.target, layer_id=original.layer_id),
    )
    command = ReplaceDraftConnectionWithBranchCommand(
        connection_id=original.connection_id,
        equipment=equipment.to_dict(),
        connections=tuple(item.to_dict() for item in leads),
        expected_snapshot_id=snapshot.snapshot_id,
        expected_revision=snapshot.revision,
        expected_draft_snapshot=snapshot.to_dict(),
        document_id=document.document_id,
    )

    assert app.execute(command).success
    assert {item.connection_id for item in app.draft_network.connections} == {
        "wire-executor-from", "wire-executor-to"
    }
    assert app.undo().success
    assert app.draft_network.connections == (original,)
    assert all(item.draft_id != "branch-executor" for item in app.draft_network.equipment)

    assert app.redo().success
    assert {item.connection_id for item in app.draft_network.connections} == {
        "wire-executor-from", "wire-executor-to"
    }
    assert app.draft_network.require_equipment("branch-executor").equipment_type == "line"


def test_draft_equipment_recursively_freezes_nested_payloads_and_thaws_for_serialization():
    item = _branch_equipment(
        "branch-nested-freeze",
        "line",
        {"routing_mode": "orthogonal", "ownership": "engineer", "points": [[1.0, 2.0]]},
    )

    nested_route = item.presentation["branch_replacement"]["route"]
    with pytest.raises(TypeError):
        nested_route["points"][0][0] = 99.0

    payload = item.to_dict()
    points = payload["presentation"]["branch_replacement"]["route"]["points"]
    assert points == [[1.0, 2.0]]
    points[0][0] = 99.0
    assert item.presentation["branch_replacement"]["route"]["points"][0][0] == 1.0

    restored = DraftEquipment.from_dict(item.to_dict())
    assert restored.to_dict() == item.to_dict()


def test_model_placement_requires_exact_draft_simple_wire_hit_for_line_cable():
    from types import SimpleNamespace
    from ui.canvas.canvas_hit import CanvasHitKind, CanvasHitTarget
    from ui.tools.model_placement_tool import ModelPlacementTool

    wire = SimpleNamespace(
        kind=CanvasHitKind.SIMPLE_WIRE_SEGMENT,
        draft_connection_id="draft-wire-9",
    )
    assert ModelPlacementTool._draft_wire_connection_id(
        SimpleNamespace(presentation_hit=wire)
    ) == "draft-wire-9"
    assert ModelPlacementTool._draft_wire_connection_id(
        {"presentation_hit": wire}
    ) == "draft-wire-9"
    core_connection_hit = CanvasHitTarget.connection("core-connection")
    assert core_connection_hit.kind is CanvasHitKind.CONNECTION
    assert core_connection_hit.core_connection_id == "core-connection"
    assert core_connection_hit.draft_connection_id is None
    assert ModelPlacementTool._draft_wire_connection_id(
        SimpleNamespace(presentation_hit=core_connection_hit)
    ) is None
    assert CanvasHitTarget.connection("") == CanvasHitTarget.none()
    assert ModelPlacementTool._draft_wire_connection_id(
        SimpleNamespace(presentation_hit=SimpleNamespace(
            kind=CanvasHitKind.SIMPLE_WIRE_SEGMENT,
            draft_connection_id=None,
        ))
    ) is None
    ambiguous = CanvasHitTarget.ambiguous_terminals((
        CanvasHitTarget.terminal(
            ("equipment-a", "FROM"), "equipment_terminal",
            equipment_id="equipment-a", terminal_role="FROM",
        ),
        CanvasHitTarget.terminal(
            ("equipment-b", "TO"), "equipment_terminal",
            equipment_id="equipment-b", terminal_role="TO",
        ),
    ))
    assert ambiguous.kind is CanvasHitKind.AMBIGUOUS_TERMINALS
    assert ModelPlacementTool._draft_wire_connection_id(
        SimpleNamespace(presentation_hit=ambiguous)
    ) is None


def test_application_connection_preflight_accepts_candidate_without_mutating_draft():
    app = _application_for_project("project-preflight")
    draft = DraftNetwork("project-preflight", app.project_lifecycle.activation_generation)
    draft.add_equipment(_bus("b1"))
    draft.add_equipment(_transformer("t1"))
    app.set_draft_network(draft)
    document_id = app.presentation.document_id
    before = app.capture_draft_network_snapshot(document_id)

    result = app.preflight_connection_candidate(
        document_id=document_id,
        source=DraftEndpointReference.bus(bus_id="b1", attachment_id="attachment-0"),
        target=DraftEndpointReference.terminal(
            draft_id="t1", equipment_type="transformer", terminal_role="FROM"
        ),
    )

    after = app.capture_draft_network_snapshot(document_id)
    assert result.accepted
    assert result.findings == ()
    assert result.document_id == document_id
    assert result.draft_snapshot_id == before.snapshot_id
    assert result.draft_revision == before.revision
    assert after.snapshot_id == before.snapshot_id
    assert after.revision == before.revision
    assert after.connections == ()


def test_application_connection_preflight_rejects_stale_document_and_draft_tokens():
    app = _application_for_project("project-preflight-stale")
    draft = DraftNetwork("project-preflight-stale", app.project_lifecycle.activation_generation)
    draft.add_equipment(_bus("b1"))
    draft.add_equipment(_transformer("t1"))
    app.set_draft_network(draft)
    document_id = app.presentation.document_id
    snapshot = app.capture_draft_network_snapshot(document_id)
    source = DraftEndpointReference.bus(bus_id="b1", attachment_id="attachment-0")
    target = DraftEndpointReference.terminal(
        draft_id="t1", equipment_type="transformer", terminal_role="FROM"
    )

    stale_document = app.preflight_connection_candidate(
        document_id="another-document",
        source=source,
        target=target,
    )
    stale_snapshot = app.preflight_connection_candidate(
        document_id=document_id,
        source=source,
        target=target,
        expected_snapshot_id="old-snapshot",
        expected_revision=snapshot.revision,
    )

    assert not stale_document.accepted
    assert stale_document.findings[0].code == "stale_document"
    assert not stale_snapshot.accepted
    assert stale_snapshot.findings[0].code == "stale_draft_snapshot"
    assert app.capture_draft_network_snapshot(document_id).revision == snapshot.revision


@pytest.mark.parametrize("equipment_type", ("line", "cable"))
def test_branch_replacement_commits_as_core_branch_with_both_leads_and_sld_projection(
    equipment_type,
):
    project_id = f"project-branch-core-{equipment_type}"
    draft = DraftNetwork(project_id, 1)
    draft.add_equipment(_bus("branch-source"))
    draft.add_equipment(_bus("branch-target"))
    original = DraftConnection(
        connection_id="wire-before-branch",
        source=DraftEndpointReference.bus(
            bus_id="branch-source", attachment_id="attachment-0", scope="draft"
        ),
        target=DraftEndpointReference.bus(
            bus_id="branch-target", attachment_id="attachment-1", scope="draft"
        ),
        route={"points": ((10.0, 20.0), (30.0, 20.0))},
        layer_id="default",
    )
    draft.add_connection(original)
    equipment = _branch_equipment(
        f"branch-{equipment_type}", equipment_type, dict(original.route),
        connection_id=original.connection_id, layer_id=original.layer_id,
    )
    from_ref = DraftEndpointReference.terminal(
        draft_id=equipment.draft_id,
        equipment_type=equipment_type,
        terminal_role="FROM",
    )
    to_ref = DraftEndpointReference.terminal(
        draft_id=equipment.draft_id,
        equipment_type=equipment_type,
        terminal_role="TO",
    )
    leads = (
        DraftConnection(
            connection_id=f"wire-{equipment_type}-from",
            source=original.source,
            target=from_ref,
            route={"points": ((15.0, 20.0),)},
            layer_id=original.layer_id,
        ),
        DraftConnection(
            connection_id=f"wire-{equipment_type}-to",
            source=to_ref,
            target=original.target,
            route={"points": ((25.0, 20.0),)},
            layer_id=original.layer_id,
        ),
    )
    replacement = ReplaceDraftConnectionWithBranchCommand(
        connection_id=original.connection_id,
        equipment=equipment.to_dict(),
        connections=tuple(item.to_dict() for item in leads),
        expected_snapshot_id=draft.snapshot_id,
        expected_revision=draft.revision,
        expected_draft_snapshot=draft.to_dict(),
        document_id="sld-document",
    )
    replacement_transaction = _DraftUndoRecorder()
    replacement_result = DraftCommandHandlers(
        lambda document_id: draft
    ).replace_connection_with_branch(
        replacement,
        type("Context", (), {"network": None})(),
        replacement_transaction,
    )
    assert replacement_result.success
    assert {item.connection_id for item in draft.connections} == {
        f"wire-{equipment_type}-from",
        f"wire-{equipment_type}-to",
    }

    app, commit_result, document = _commit_with_sld(draft)

    assert commit_result.success
    network = app.read_network()
    elements = {item.object_id: item for item in network.elements}
    branch_id = f"{equipment_type}-{equipment.draft_id}"
    assert branch_id in elements
    assert {"bus-branch-source", "bus-branch-target"}.issubset(elements)
    assert {item.connection_id for item in network.simple_wires} == {
        f"wire-{equipment_type}-from",
        f"wire-{equipment_type}-to",
    }
    wires = {item.connection_id: item for item in network.simple_wires}
    def endpoint_identity(endpoint):
        reference = endpoint.get("endpoint", endpoint)
        return reference["object_id"]

    assert {
        endpoint_identity(wires[f"wire-{equipment_type}-from"].endpoint_a),
        endpoint_identity(wires[f"wire-{equipment_type}-from"].endpoint_b),
    } == {"bus-branch-source", branch_id}
    assert {
        endpoint_identity(wires[f"wire-{equipment_type}-to"].endpoint_a),
        endpoint_identity(wires[f"wire-{equipment_type}-to"].endpoint_b),
    } == {"bus-branch-target", branch_id}
    assert document.model.get_node_optional(f"sld-branch-{branch_id}") is not None
    created_branch = next(
        item for item in commit_result.metadata["created_elements"]
        if item["core_id"] == branch_id
    )
    assert created_branch["sld_node_id"] == f"sld-branch-{branch_id}"
    assert document.model.get_connection_optional(
        f"sld-wire-wire-{equipment_type}-from"
    ) is not None
    assert document.model.get_connection_optional(
        f"sld-wire-wire-{equipment_type}-to"
    ) is not None
    for connection_id, expected_point in (
        (f"sld-wire-wire-{equipment_type}-from", [15.0, 20.0]),
        (f"sld-wire-wire-{equipment_type}-to", [25.0, 20.0]),
    ):
        committed_route = document.model.get_connection_optional(connection_id).route.to_dict()
        assert committed_route == {
            "routing_mode": "orthogonal",
            "ownership": "auto",
            "points": [expected_point],
        }
    assert document.model.get_connection_optional(
        "sld-wire-wire-before-branch"
    ) is None

    assert app.undo(scope_kind="project").success
    undone_network = app.read_network()
    assert {item.connection_id for item in undone_network.simple_wires} == set()
    assert undone_network.get_by_identity(branch_id) is None
    assert document.model.get_node_optional(f"sld-branch-{branch_id}") is None
    assert document.model.get_connection_optional(
        f"sld-wire-wire-{equipment_type}-from"
    ) is None
    assert document.model.get_connection_optional(
        f"sld-wire-wire-{equipment_type}-to"
    ) is None

    assert app.redo(scope_kind="project").success
    redone_network = app.read_network()
    assert redone_network.get_by_identity(branch_id) is not None
    assert {item.connection_id for item in redone_network.simple_wires} == {
        f"wire-{equipment_type}-from",
        f"wire-{equipment_type}-to",
    }
    assert document.model.get_node_optional(f"sld-branch-{branch_id}") is not None
    assert document.model.get_connection(
        f"sld-wire-wire-{equipment_type}-from"
    ).route.to_dict() == {
        "routing_mode": "orthogonal",
        "ownership": "auto",
        "points": [[15.0, 20.0]],
    }
    assert document.model.get_connection(
        f"sld-wire-wire-{equipment_type}-to"
    ).route.to_dict() == {
        "routing_mode": "orthogonal",
        "ownership": "auto",
        "points": [[25.0, 20.0]],
    }


@pytest.mark.parametrize("branch_type", ("line", "cable"))
def test_line_cable_series_terminals_connect_to_transformer_and_switchgear_primary_domain(
    branch_type,
):
    draft = DraftNetwork(f"project-series-domain-{branch_type}", 1)
    branch = _branch_equipment(f"{branch_type}-series", branch_type, {})
    other_branch_type = "cable" if branch_type == "line" else "line"
    other_branch = _branch_equipment(f"{other_branch_type}-series", other_branch_type, {})
    transformer = _transformer("transformer-series")
    breaker = _breaker("breaker-series")
    for equipment in (branch, other_branch, transformer, breaker):
        draft.add_equipment(equipment)

    branch_from = DraftEndpointReference.terminal(
        draft_id=branch.draft_id,
        equipment_type=branch_type,
        terminal_role="FROM",
    )
    transformer_from = DraftEndpointReference.terminal(
        draft_id=transformer.draft_id,
        equipment_type="transformer",
        terminal_role="FROM",
    )
    branch_to = DraftEndpointReference.terminal(
        draft_id=branch.draft_id,
        equipment_type=branch_type,
        terminal_role="TO",
    )
    breaker_from = DraftEndpointReference.terminal(
        draft_id=breaker.draft_id,
        equipment_type="breaker",
        terminal_role="from",
    )
    draft.add_connection(
        DraftConnection("wire-branch-transformer", branch_from, transformer_from)
    )
    draft.add_connection(
        DraftConnection("wire-branch-breaker", branch_to, breaker_from)
    )

    # A terminal is a single-connection endpoint; a second lead must be
    # rejected without changing the already accepted authoring graph.
    duplicate = DraftConnection(
        "wire-duplicate-branch-terminal",
        branch_from,
        DraftEndpointReference.terminal(
            draft_id=other_branch.draft_id,
            equipment_type=other_branch_type,
            terminal_role="FROM",
        ),
    )
    with pytest.raises(ValueError, match="already participates"):
        draft.add_connection(duplicate)

    assert {item.connection_id for item in draft.connections} == {
        "wire-branch-transformer",
        "wire-branch-breaker",
    }


@pytest.mark.parametrize(
    ("first_type", "second_type"),
    (
        ("generator", "line"),
        ("grid", "transformer"),
        ("motor", "breaker"),
        ("load", "cable"),
        ("shunt", "capacitor"),
        ("reactor", "solar"),
        ("battery", "synchronous_machine"),
    ),
)
def test_single_terminal_power_equipment_connects_directly_on_primary_domain(
    first_type, second_type
):
    from core.model import EndpointReference, EquipmentType
    from core.network.electrical_boundary import EndpointCompatibility

    first = EndpointReference.terminal(
        equipment_type=EquipmentType(first_type),
        equipment_id=f"{first_type.upper()}-PRIMARY-DOMAIN-A",
        terminal_role="terminal",
    )
    second_role = "FROM" if second_type in {"line", "cable", "transformer"} else (
        "from" if second_type in {"breaker", "switch", "disconnector", "fuse"} else "terminal"
    )
    second = EndpointReference.terminal(
        equipment_type=EquipmentType(second_type),
        equipment_id=f"{second_type.upper()}-PRIMARY-DOMAIN-B",
        terminal_role=second_role,
    )

    EndpointCompatibility.validate_pair(first, second)



@pytest.mark.parametrize(
    ("equipment_type", "terminal_role"),
    (
        ("rtd", "A"),
        ("rtd", "B"),
        ("thermocouple", "POSITIVE"),
        ("thermocouple", "NEGATIVE"),
    ),
)
@pytest.mark.parametrize("topology_kind", ("bus", "junction", "signal_terminal"))
def test_instrumentation_signal_terminals_are_not_ordinary_power_simple_wire_endpoints(
    equipment_type, terminal_role, topology_kind
):
    from core.model import EndpointReference, EquipmentType
    from core.network import TopologyEndpointReference
    from core.network.electrical_boundary import (
        EndpointCompatibility,
        EndpointCompatibilityError,
    )

    signal = EndpointReference.terminal(
        equipment_type=EquipmentType(equipment_type),
        equipment_id=f"{equipment_type.upper()}-SIGNAL-ENDPOINT",
        terminal_role=terminal_role,
    )
    if topology_kind == "bus":
        other = TopologyEndpointReference.from_bus(
            EndpointReference.bus(
                bus_id="BUS-SIGNAL-ISOLATION",
                attachment_id="attachment-0",
            )
        )
    elif topology_kind == "junction":
        other = TopologyEndpointReference.from_junction("JUNCTION-SIGNAL-ISOLATION")
    else:
        other_role = "B" if equipment_type == "rtd" and terminal_role == "A" else (
            "A" if equipment_type == "rtd" else (
                "NEGATIVE" if terminal_role == "POSITIVE" else "POSITIVE"
            )
        )
        other_type = equipment_type
        other = TopologyEndpointReference.from_terminal(
            EndpointReference.terminal(
                equipment_type=EquipmentType(other_type),
                equipment_id=f"{equipment_type.upper()}-OTHER-SIGNAL-ENDPOINT",
                terminal_role=other_role,
            )
        )

    with pytest.raises(EndpointCompatibilityError, match="dedicated Signal/Measurement"):
        EndpointCompatibility.validate_topology_pair(
            TopologyEndpointReference.from_terminal(signal),
            other,
        )



@pytest.mark.parametrize(
    ("secondary_type", "secondary_role", "power_type"),
    (
        ("ct", "S1", "generator"),
        ("pt", "secondary_a", "load"),
        ("cvt", "X1", "motor"),
    ),
)

def test_measurement_secondary_stays_incompatible_with_single_terminal_power_equipment(
    secondary_type, secondary_role, power_type
):
    from core.model import EndpointReference, EquipmentType
    from core.network.electrical_boundary import (
        EndpointCompatibility,
        EndpointCompatibilityError,
    )

    secondary = EndpointReference.terminal(
        equipment_type=EquipmentType(secondary_type),
        equipment_id=f"{secondary_type.upper()}-SECONDARY-PAIR",
        terminal_role=secondary_role,
    )
    power_terminal = EndpointReference.terminal(
        equipment_type=EquipmentType(power_type),
        equipment_id=f"{power_type.upper()}-PRIMARY-PAIR",
        terminal_role="terminal",
    )

    with pytest.raises(EndpointCompatibilityError, match="Measurement-secondary"):
        EndpointCompatibility.validate_pair(secondary, power_terminal)


def test_distinct_line_and_cable_branch_terminals_share_primary_topology_domain():
    from core.model import EndpointReference, EquipmentType
    from core.network.electrical_boundary import EndpointCompatibility

    line_to = EndpointReference.terminal(
        equipment_type=EquipmentType("line"),
        equipment_id="LINE-BRANCH-TOPOLOGY-A",
        terminal_role="TO",
    )
    cable_from = EndpointReference.terminal(
        equipment_type=EquipmentType("cable"),
        equipment_id="CABLE-BRANCH-TOPOLOGY-B",
        terminal_role="FROM",
    )

    # Two distinct branch assets may be joined in series by a Simple Wire.
    EndpointCompatibility.validate_pair(line_to, cable_from)


def test_one_branch_cannot_be_short_circuited_between_its_own_terminals():
    from core.model import EndpointReference, EquipmentType
    from core.network.electrical_boundary import (
        EndpointCompatibility,
        EndpointCompatibilityError,
    )

    branch_from = EndpointReference.terminal(
        equipment_type=EquipmentType("line"),
        equipment_id="LINE-SAME-BRANCH-TOPOLOGY",
        terminal_role="FROM",
    )
    branch_to = EndpointReference.terminal(
        equipment_type=EquipmentType("line"),
        equipment_id="LINE-SAME-BRANCH-TOPOLOGY",
        terminal_role="TO",
    )

    with pytest.raises(EndpointCompatibilityError, match="same equipment"):
        EndpointCompatibility.validate_pair(branch_from, branch_to)
