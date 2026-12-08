from __future__ import annotations

import pytest

from core.application.errors import ValidationError
from core.application.services.sld_endpoint_geometry import (
    transform_local_anchor,
    transform_presentation_anchor,
)
from core.application.services.sld_service import SLDService


@pytest.mark.parametrize(
    ("rotation", "scale", "mirror_x", "mirror_y", "expected"),
    [
        (0.0, 1.0, False, False, (110.0, 220.0)),
        (90.0, 1.0, False, False, (80.0, 210.0)),
        (0.0, 2.0, False, False, (120.0, 240.0)),
        (0.0, 1.0, True, False, (90.0, 220.0)),
        (0.0, 1.0, False, True, (110.0, 180.0)),
        (90.0, 2.0, True, False, (60.0, 180.0)),
    ],
)
def test_transform_local_anchor_matches_persisted_symbol_transform(
    rotation, scale, mirror_x, mirror_y, expected
):
    assert transform_local_anchor(
        (100.0, 200.0),
        (10.0, 20.0),
        rotation_deg=rotation,
        scale=scale,
        mirror_x=mirror_x,
        mirror_y=mirror_y,
    ) == pytest.approx(expected)


class _Node:
    def __init__(self, node_id):
        self.node_id = node_id


class _Endpoint:
    pass


@pytest.mark.parametrize(
    ("captured", "current", "reason"),
    [
        (((10.0, 20.0), (90.0, 20.0)), ((11.0, 20.0), (90.0, 20.0)), "source_moved"),
        (((10.0, 20.0), (90.0, 20.0)), ((10.0, 20.0), (91.0, 20.0)), "target_moved"),
    ],
)
def test_insertion_rejects_changed_live_endpoint_anchor(captured, current, reason):
    service = object.__new__(SLDService)
    service._endpoint_anchor_resolver = lambda node, endpoint: (
        current[0] if node.node_id == "source" else current[1]
    )
    route_geometry = {"source": captured[0], "target": captured[1]}

    with pytest.raises(ValidationError) as error:
        service._validate_endpoint_geometry_snapshot(
            connection_id="wire-1",
            presentation_id="sld-wire-1",
            route_geometry=route_geometry,
            source_node=_Node("source"),
            target_node=_Node("target"),
            source_endpoint=_Endpoint(),
            target_endpoint=_Endpoint(),
        )

    assert error.value.code == "INSERTION_ENDPOINT_GEOMETRY_STALE"
    assert error.value.details["connection_id"] == "wire-1"


def test_insertion_accepts_unchanged_live_endpoint_anchors():
    service = object.__new__(SLDService)
    service._endpoint_anchor_resolver = lambda node, endpoint: (
        (10.0, 20.0) if node.node_id == "source" else (90.0, 20.0)
    )

    assert service._validate_endpoint_geometry_snapshot(
        connection_id="wire-1",
        presentation_id="sld-wire-1",
        route_geometry={"source": (10.0, 20.0), "target": (90.0, 20.0)},
        source_node=_Node("source"),
        target_node=_Node("target"),
        source_endpoint=_Endpoint(),
        target_endpoint=_Endpoint(),
    ) is None



def test_insertion_fails_closed_when_endpoint_anchor_resolver_is_unavailable():
    service = object.__new__(SLDService)
    service._endpoint_anchor_resolver = None

    with pytest.raises(ValidationError) as error:
        service._validate_endpoint_geometry_snapshot(
            connection_id="wire-1",
            presentation_id="sld-wire-1",
            route_geometry={
                "source": (10.0, 20.0),
                "target": (90.0, 20.0),
            },
            source_node=_Node("source"),
            target_node=_Node("target"),
            source_endpoint=_Endpoint(),
            target_endpoint=_Endpoint(),
        )

    assert error.value.code == "INSERTION_ENDPOINT_GEOMETRY_STALE"
    assert error.value.details["reason"] == "current_endpoint_anchor_unavailable"



def test_reconcile_insertion_rejects_before_transaction_or_sld_mutation_without_resolver():
    from types import SimpleNamespace

    class _EndpointRef:
        def __init__(self, node_id):
            self.node_id = node_id

        def to_dict(self):
            return {"kind": "equipment", "node_id": self.node_id}

    class _Route:
        def to_dict(self):
            return {"routing_mode": "direct", "ownership": "auto", "points": []}

    class _Connection:
        connection_id = "sld-wire-core-wire"
        source_node_id = "source"
        target_node_id = "target"
        source_endpoint = _EndpointRef("source")
        target_endpoint = _EndpointRef("target")
        route = _Route()
        layer_id = "default"
        properties = {
            "connection_kind": "SIMPLE_WIRE",
            "core_connection_id": "core-wire",
        }

        def to_dict(self):
            return {
                "connection_id": self.connection_id,
                "source_node_id": self.source_node_id,
                "target_node_id": self.target_node_id,
                "properties": dict(self.properties),
            }

    class _Model:
        def __init__(self):
            self.old = _Connection()
            self.mutations = []

        @property
        def connections(self):
            return (self.old,)

        def get_connection_optional(self, connection_id):
            return self.old if connection_id == self.old.connection_id else None

        def get_node_by_equipment_id_optional(self, equipment_id):
            return None

        def get_node_optional(self, node_id):
            return None

        def get_node(self, node_id):
            return _Node(node_id)

        def remove_connection(self, connection_id):
            self.mutations.append(("remove_connection", connection_id))

        def create_node(self, **kwargs):
            self.mutations.append(("create_node", kwargs))

        def create_connection(self, **kwargs):
            self.mutations.append(("create_connection", kwargs))

    class _Transaction:
        def __init__(self):
            self.undo_count = 0

        def record_undo(self, callback):
            self.undo_count += 1

    model = _Model()
    document = SimpleNamespace(model=model, modified=False)
    service = SLDService(document, endpoint_anchor_resolver=None)
    transaction = _Transaction()
    route_geometry = {
        "presentation_id": "sld-wire-core-wire",
        "core_connection_id": "core-wire",
        "source_endpoint": model.old.source_endpoint.to_dict(),
        "target_endpoint": model.old.target_endpoint.to_dict(),
        "source": (10.0, 20.0),
        "target": (90.0, 20.0),
        "points": (),
        "route_ownership": "auto",
    }

    with pytest.raises(ValidationError) as error:
        service.reconcile_insertion(
            connection_id="core-wire",
            equipment_id="new-breaker",
            equipment_type="BREAKER",
            insertion_position=(50.0, 20.0),
            orientation=0.0,
            segment_index=0,
            input_endpoint={"kind": "terminal", "object_id": "new-breaker", "terminal_role": "A"},
            output_endpoint={"kind": "terminal", "object_id": "new-breaker", "terminal_role": "B"},
            replacement_connection_ids=("core-wire-a", "core-wire-b"),
            transaction=transaction,
            route_geometry=route_geometry,
        )

    assert error.value.code == "INSERTION_ENDPOINT_GEOMETRY_STALE"
    assert transaction.undo_count == 0
    assert model.mutations == []
    assert model.old.connection_id == "sld-wire-core-wire"
    assert document.modified is False



def test_bootstrap_resolves_equipment_anchor_from_persisted_symbol_transform():
    from types import SimpleNamespace

    from ui.bootstrap.presentation_bootstrap import PresentationBootstrap
    from ui.sld.sld_model import SLDEndpoint, SLDEndpointKind

    definition = SimpleNamespace(
        get_terminal_anchor=lambda role: (10.0, 20.0) if role == "A" else None
    )
    bootstrap = SimpleNamespace(
        symbol_registry=SimpleNamespace(require=lambda symbol_id: definition)
    )
    node = SimpleNamespace(
        node_id="node-1",
        equipment_id="breaker-1",
        position=(100.0, 200.0),
        properties={},
        presentation=SimpleNamespace(
            symbol_id="breaker",
            rotation=90.0,
            scale=2.0,
            properties={"mirror_x": True},
        ),
    )
    endpoint = SLDEndpoint(
        kind=SLDEndpointKind.EQUIPMENT,
        node_id="node-1",
        equipment_id="breaker-1",
        terminal_role="A",
    )

    actual = PresentationBootstrap.resolve_sld_endpoint_anchor(
        bootstrap, node, endpoint
    )

    assert actual == pytest.approx(
        transform_local_anchor(
            (100.0, 200.0),
            (10.0, 20.0),
            rotation_deg=90.0,
            scale=2.0,
            mirror_x=True,
        )
    )


def test_bootstrap_resolves_bus_attachment_after_bus_and_symbol_transforms():
    from types import SimpleNamespace

    from ui.bootstrap.presentation_bootstrap import PresentationBootstrap
    from ui.sld.bus_presentation import SLDBusPresentationDefinition
    from ui.sld.sld_model import SLDEndpoint, SLDEndpointKind

    bootstrap = SimpleNamespace()
    node = SimpleNamespace(
        node_id="bus-node",
        equipment_id="BUS-001",
        position=(50.0, 75.0),
        properties={
            "half_length": 100.0,
            "attachment_count": 5,
            "orientation": 30.0,
        },
        presentation=SimpleNamespace(
            rotation=90.0,
            scale=1.5,
            properties={"mirror_y": True},
        ),
    )
    endpoint = SLDEndpoint(
        kind=SLDEndpointKind.BUS,
        node_id="bus-node",
        bus_id="BUS-001",
        attachment_id="attachment-1",
    )

    actual = PresentationBootstrap.resolve_sld_endpoint_anchor(
        bootstrap, node, endpoint
    )
    local = SLDBusPresentationDefinition.from_mapping(
        node.properties
    ).attachment_position("attachment-1")

    assert actual == pytest.approx(
        transform_local_anchor(
            node.position,
            local,
            rotation_deg=90.0,
            scale=1.5,
            mirror_y=True,
        )
    )


def test_bootstrap_rejects_endpoint_from_another_sld_node():
    from types import SimpleNamespace

    from ui.bootstrap.presentation_bootstrap import PresentationBootstrap
    from ui.sld.sld_model import SLDEndpoint, SLDEndpointKind

    bootstrap = SimpleNamespace()
    node = SimpleNamespace(
        node_id="node-1",
        equipment_id="breaker-1",
        position=(0.0, 0.0),
        properties={},
        presentation=None,
    )
    endpoint = SLDEndpoint(
        kind=SLDEndpointKind.BUS,
        node_id="node-2",
        bus_id="BUS-001",
        attachment_id="attachment-0",
    )

    with pytest.raises(ValueError, match="node identity"):
        PresentationBootstrap.resolve_sld_endpoint_anchor(
            bootstrap, node, endpoint
        )


@pytest.mark.parametrize(
    ("rotation", "scale", "properties", "expected"),
    [
        (90.0, 2.0, {"mirror_x": True}, (60.0, 180.0)),
        (0.0, 1.5, {"mirror_y": True}, (115.0, 170.0)),
        (180.0, 0.5, {}, (95.0, 190.0)),
    ],
)
def test_insertion_anchor_uses_persisted_symbol_transform(
    rotation, scale, properties, expected
):
    presentation = {
        "rotation": rotation,
        "scale": scale,
        "properties": properties,
    }

    assert transform_presentation_anchor(
        (100.0, 200.0),
        (10.0, 20.0),
        presentation,
    ) == pytest.approx(expected)
