from __future__ import annotations

from types import SimpleNamespace

from ui.canvas.draft_presentation_factory import DraftPresentationFactory
from ui.canvas.draft_sld_projection import DraftSLDCanvasNode, DraftSLDProjection
from ui.core.qt import QPointF
from ui.equipment.equipment_registry import EquipmentRegistry
from ui.equipment.symbol.built_in_symbol_catalogue import register_builtin_symbols
from ui.equipment.symbol.symbol_registry import SymbolRegistry


def test_draft_projection_and_terminal_snap_anchors_share_persisted_rotation():
    equipment = EquipmentRegistry.create_default()
    symbols = SymbolRegistry()
    register_builtin_symbols(symbols)
    factory = DraftPresentationFactory(equipment, symbols)
    draft_item = {
        "draft_id": "draft-transformer-1",
        "equipment_type": "transformer",
        "display_name": "Draft Transformer",
        "terminal_contract": ("FROM", "TO"),
        "placement": (120.0, 80.0),
        "presentation": {"rotation": 90.0},
        "validation_state": {},
    }
    application = SimpleNamespace(
        presentation=SimpleNamespace(document_id="SLD-001"),
        read_draft_network=lambda document_id=None: {
            "equipment": [draft_item],
            "connections": [],
        },
    )
    projection = DraftSLDProjection(application=application)
    projected = projection.project(document_id="SLD-001")
    assert len(projected.nodes) == 1
    assert projected.nodes[0].rotation == 90.0

    item = factory.create_node(projected.nodes[0])
    anchors = item.snap_points()
    assert len(anchors) == 2
    definition_anchor = item._definition.get_terminal_anchor("FROM")
    expected = item.mapToScene(
        QPointF(float(definition_anchor[0]), float(definition_anchor[1]))
    )
    assert anchors[0]["position"] == expected

    unrotated = factory.create_node(
        DraftSLDCanvasNode(
            draft_id="draft-transformer-unrotated",
            equipment_type="transformer",
            display_name="Draft Transformer",
            x=120.0,
            y=80.0,
            rotation=0.0,
            terminal_roles=("FROM", "TO"),
            presentation={},
            validation_state={},
        )
    )
    assert anchors[0]["position"] != unrotated.snap_points()[0]["position"]
