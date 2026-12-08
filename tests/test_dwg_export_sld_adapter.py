from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.application.read_models import ElementReadModel, NetworkReadModel
from plugins.dwg_export.application_adapter import ApplicationDrawingSnapshotAdapter
from plugins.dwg_export.coordinate_transform import SLDCoordinateTransform
from plugins.dwg_export.drawing_plan import DrawingEntity, SymbolProfile
from plugins.dwg_export.source_snapshot import DrawingPlanFactory
from plugins.dwg_export.symbol_registry import SymbolDefinition, SymbolRegistry
from ui.equipment.symbol.symbol_base import SymbolBase
from ui.plugins.dwg_export_sld_adapter import SLDDrawingSnapshotAdapter
from ui.sld.sld_document import SLDDocument
from ui.sld.sld_model import (
    SLDEndpoint,
    SLDEndpointKind,
    SLDModel,
    SLDRoute,
)


def _coordinate_transform() -> SLDCoordinateTransform:
    values = {
        "mapping_id": "test-sld-mm",
        "mapping_version": "1.0.0",
        "source_coordinate_system": "sld-document-local",
        "source_units": "mm",
        "millimetres_per_source_unit": 1.0,
        "world_origin_x_mm": 0.0,
        "world_origin_y_mm": 0.0,
        "rotation_degrees": 0.0,
        "reviewer": "GridForge test reviewer",
        "reviewed_on": "2026-12-08",
        "review_reference": "GF-DWG-COORD-TEST-001",
    }
    fingerprint = SLDCoordinateTransform.calculate_fingerprint(**values)
    return SLDCoordinateTransform(
        **values,
        reviewed_mapping_fingerprint=fingerprint,
    )


def _symbol_registry() -> SymbolRegistry:
    primitive = DrawingEntity(
        entity_id="breaker-body",
        kind="LINE",
        layer="SYMBOL",
        geometry={"start": [-4.0, 0.0], "end": [4.0, 0.0]},
        metadata={},
    )
    definition = SymbolDefinition(
        symbol_id="breaker",
        profile=SymbolProfile.ANSI_IEEE,
        primitives=(primitive,),
        base_point=(1.0, 0.0),
        review_status="reviewed",
        reviewer="GridForge test reviewer",
        reviewed_on="2026-12-08",
        review_reference="GF-DWG-SYMBOL-TEST-001",
        standard_reference="IEC 60617 / ANSI IEEE reviewed test mapping",
        terminal_anchors={"left": (-5.0, 0.0), "right": (5.0, 0.0)},
    )
    return SymbolRegistry((definition,), catalogue_version="1.0.0")


class _Application:
    def __init__(self) -> None:
        self.revision = 7
        self.project_lifecycle = SimpleNamespace(
            context=SimpleNamespace(project_id="project-01"),
            activation_generation=3,
        )
        self._network = NetworkReadModel(elements=(
            ElementReadModel(
                object_id="equipment-1",
                element_type="BREAKER",
                labels={},
                connectivity_refs=(),
                attributes={},
            ),
            ElementReadModel(
                object_id="equipment-2",
                element_type="BREAKER",
                labels={},
                connectivity_refs=(),
                attributes={},
            ),
        ))

    def read_network(self) -> NetworkReadModel:
        return self._network


def _document(*, route_ownership: str = "engineer") -> SLDDocument:
    model = SLDModel()
    model.create_node(
        "node-1",
        equipment_id="equipment-1",
        x=0.0,
        y=0.0,
        presentation=SymbolBase("breaker-instance-1", "breaker"),
    )
    model.create_node(
        "node-2",
        equipment_id="equipment-2",
        x=20.0,
        y=0.0,
        presentation=SymbolBase("breaker-instance-2", "breaker"),
    )
    model.create_connection(
        "connection-1",
        "node-1",
        "node-2",
        source_endpoint=SLDEndpoint(
            kind=SLDEndpointKind.EQUIPMENT,
            node_id="node-1",
            equipment_id="equipment-1",
            terminal_role="right",
        ),
        target_endpoint=SLDEndpoint(
            kind=SLDEndpointKind.EQUIPMENT,
            node_id="node-2",
            equipment_id="equipment-2",
            terminal_role="left",
        ),
        route=SLDRoute(
            routing_mode="direct",
            ownership=route_ownership,
            points=(),
        ),
    )
    return SLDDocument("sld-01", project_id="project-01", model=model)


def _adapter(symbol_mapping: dict[str, str] | None = None) -> SLDDrawingSnapshotAdapter:
    application_adapter = ApplicationDrawingSnapshotAdapter(
        _Application(),
        project_id="project-01",
    )
    return SLDDrawingSnapshotAdapter(
        application_adapter,
        coordinate_transform=_coordinate_transform(),
        symbol_registry=_symbol_registry(),
        symbol_id_mapping=({"breaker": "breaker"} if symbol_mapping is None else symbol_mapping),
    )


def test_sld_adapter_captures_reviewed_symbols_and_terminal_connected_routes():
    snapshot = _adapter().capture(
        _document(),
        symbol_profile=SymbolProfile.ANSI_IEEE,
    )

    assert snapshot.source_kind == "sld_export_snapshot"
    assert snapshot.source_id == "sld-01"
    assert snapshot.source_revision == "7"
    assert snapshot.drawing_types == ("sld",)
    assert len(snapshot.entities) == 3

    plan = DrawingPlanFactory.from_snapshot(snapshot)
    inserts = [item for item in plan.entities if item.kind == "INSERT"]
    route = next(item for item in plan.entities if item.kind == "LWPOLYLINE")

    assert len(inserts) == 2
    assert {item.geometry["insert"] for item in inserts} == {(1.0, 0.0), (21.0, 0.0)}
    assert route.geometry["points"] == ((5.0, 0.0), (15.0, 0.0))
    assert route.metadata["coordinate_transform"]["target_units"] == "mm"
    assert all(item.metadata["symbol_review_status"] == "reviewed" for item in inserts)
    first_insert = next(item for item in inserts if item.metadata["source_node_id"] == "node-1")
    assert first_insert.metadata["symbol_terminal_anchor_positions"]["right"] == (5.0, 0.0)


def test_sld_adapter_rejects_canvas_owned_automatic_routes():
    adapter = _adapter()
    with pytest.raises(RuntimeError, match="automatically routed"):
        adapter.capture(
            _document(route_ownership="auto"),
            symbol_profile=SymbolProfile.ANSI_IEEE,
        )


def test_sld_adapter_rejects_document_from_another_project():
    document = _document()
    foreign = SLDDocument(
        document.document_id,
        project_id="another-project",
        model=document.model,
    )
    with pytest.raises(RuntimeError, match="project does not match"):
        _adapter().capture(foreign, symbol_profile=SymbolProfile.ANSI_IEEE)

def test_sld_adapter_rejects_unmapped_presentation_symbol_definitions():
    with pytest.raises(RuntimeError, match="no explicit DWG symbol mapping"):
        _adapter({"different-definition": "breaker"}).capture(
            _document(),
            symbol_profile=SymbolProfile.ANSI_IEEE,
        )

def test_sld_adapter_requires_an_explicit_nonempty_symbol_mapping():
    with pytest.raises(TypeError, match="symbol_id_mapping"):
        _adapter({})
