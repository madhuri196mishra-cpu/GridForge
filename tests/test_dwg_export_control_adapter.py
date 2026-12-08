from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.application.read_models import NetworkReadModel
from core.application.services.control_service import (
    ControlComponentReadModel,
    ControlConnectionReadModel,
    ControlProgramReadModel,
    LadderRungReadModel,
)
from plugins.dwg_export.application_adapter import ApplicationDrawingSnapshotAdapter
from plugins.dwg_export.control_coordinate_transform import ControlCoordinateTransform
from plugins.dwg_export.drawing_plan import DrawingEntity, SymbolProfile
from plugins.dwg_export.source_snapshot import DrawingPlanFactory
from plugins.dwg_export.symbol_registry import SymbolDefinition, SymbolRegistry
from ui.plugins.dwg_export_control_adapter import ControlDrawingSnapshotAdapter


def _control_transform() -> ControlCoordinateTransform:
    values = {
        "mapping_id": "test-control-mm",
        "mapping_version": "1.0.0",
        "world_origin_x_mm": 0.0,
        "world_origin_y_mm": 0.0,
        "rotation_degrees": 0.0,
        "reviewer": "GridForge test reviewer",
        "reviewed_on": "2026-12-08",
        "review_reference": "GF-DWG-CONTROL-COORD-TEST-001",
    }
    fingerprint = ControlCoordinateTransform.calculate_fingerprint(**values)
    return ControlCoordinateTransform(
        **values,
        reviewed_mapping_fingerprint=fingerprint,
    )


def _symbol_registry(*, contact_output_x: float = 90.0) -> SymbolRegistry:
    contact = SymbolDefinition(
        symbol_id="ladder-contact-no",
        profile=SymbolProfile.ANSI_IEEE,
        primitives=(
            DrawingEntity(
                entity_id="contact-body",
                kind="LINE",
                layer="SYMBOL",
                geometry={"start": [0.0, 0.0], "end": [90.0, 46.0]},
                metadata={},
            ),
        ),
        base_point=(2.0, 0.0),
        review_status="reviewed",
        reviewer="GridForge test reviewer",
        reviewed_on="2026-12-08",
        review_reference="GF-DWG-CONTROL-SYMBOL-001",
        standard_reference="IEC 60617 / ANSI IEEE reviewed test mapping",
        terminal_anchors={"input:in": (0.0, 23.0), "output:out": (contact_output_x, 23.0)},
    )
    coil = SymbolDefinition(
        symbol_id="ladder-coil",
        profile=SymbolProfile.ANSI_IEEE,
        primitives=(
            DrawingEntity(
                entity_id="coil-body",
                kind="LINE",
                layer="SYMBOL",
                geometry={"start": [0.0, 0.0], "end": [90.0, 46.0]},
                metadata={},
            ),
        ),
        base_point=(0.0, 0.0),
        review_status="reviewed",
        reviewer="GridForge test reviewer",
        reviewed_on="2026-12-08",
        review_reference="GF-DWG-CONTROL-SYMBOL-002",
        standard_reference="IEC 60617 / ANSI IEEE reviewed test mapping",
        terminal_anchors={"input:in": (0.0, 23.0)},
    )
    return SymbolRegistry((contact, coil), catalogue_version="1.0.0")


def _program() -> ControlProgramReadModel:
    rung = LadderRungReadModel(
        rung_id="rung-main",
        order=0,
        enabled=True,
        component_ids=("contact-1", "coil-1"),
        positions={"contact-1": 0, "coil-1": 2},
    )
    components = (
        ControlComponentReadModel(
            component_id="contact-1",
            component_type="normally_open_contact",
            inputs=("in",),
            outputs=("out",),
            state={},
            configuration={},
            rung_id="rung-main",
            position=0,
        ),
        ControlComponentReadModel(
            component_id="coil-1",
            component_type="coil",
            inputs=("in",),
            outputs=(),
            state={},
            configuration={},
            rung_id="rung-main",
            position=2,
        ),
    )
    connection = ControlConnectionReadModel(
        source_component="contact-1",
        source_output="out",
        target_component="coil-1",
        target_input="in",
    )
    return ControlProgramReadModel(
        project_id="project-01",
        program_id="ladder-main",
        schema_version=1,
        rungs=(rung,),
        components=components,
        connections=(connection,),
        dependencies=(),
    )


class _Application:
    def __init__(self) -> None:
        self.revision = 12
        self.project_lifecycle = SimpleNamespace(
            context=SimpleNamespace(project_id="project-01"),
            activation_generation=4,
        )
        self._program = _program()

    def read_network(self) -> NetworkReadModel:
        return NetworkReadModel(elements=())

    def read_control(self) -> ControlProgramReadModel:
        return self._program


def _adapter(
    mapping: dict[str, str] | None = None,
    *,
    contact_output_x: float = 90.0,
) -> ControlDrawingSnapshotAdapter:
    application_adapter = ApplicationDrawingSnapshotAdapter(
        _Application(),
        project_id="project-01",
    )
    return ControlDrawingSnapshotAdapter(
        application_adapter,
        coordinate_transform=_control_transform(),
        symbol_registry=_symbol_registry(contact_output_x=contact_output_x),
        component_symbol_mapping=(
            {
                "normally_open_contact": "ladder-contact-no",
                "coil": "ladder-coil",
            }
            if mapping is None
            else mapping
        ),
    )


def test_control_adapter_exports_application_positions_ports_and_rung_geometry():
    snapshot = _adapter().capture(symbol_profile=SymbolProfile.ANSI_IEEE)

    assert snapshot.source_kind == "control_program_read_model"
    assert snapshot.source_id == "ladder-main"
    assert snapshot.source_revision == "12"
    assert snapshot.drawing_types == ("control",)

    plan = DrawingPlanFactory.from_snapshot(snapshot)
    inserts = [item for item in plan.entities if item.kind == "INSERT"]
    connection = next(
        item for item in plan.entities
        if item.kind == "LINE" and item.metadata.get("source_component_id") == "contact-1"
    )

    assert len(inserts) == 2
    assert {item.geometry["insert"] for item in inserts} == {(10.0, 0.0), (248.0, 0.0)}
    assert connection.geometry["start"] == (98.0, 23.0)
    assert connection.geometry["end"] == (248.0, 23.0)
    assert connection.metadata["coordinate_transform"]["target_units"] == "mm"


def test_control_adapter_rejects_unmapped_component_types():
    with pytest.raises(RuntimeError, match="no explicit reviewed DWG symbol mapping"):
        _adapter({"coil": "ladder-coil"}).capture(
            symbol_profile=SymbolProfile.ANSI_IEEE,
        )


def test_control_adapter_rejects_missing_reviewed_port_anchor():
    with pytest.raises(RuntimeError, match="lacks port anchors"):
        _adapter({
            "normally_open_contact": "ladder-coil",
            "coil": "ladder-coil",
        }).capture(symbol_profile=SymbolProfile.ANSI_IEEE)

def test_control_adapter_rejects_port_anchors_that_disagree_with_canvas_geometry():
    with pytest.raises(RuntimeError, match="does not match canonical ControlCanvas port geometry"):
        _adapter(contact_output_x=89.0).capture(
            symbol_profile=SymbolProfile.ANSI_IEEE,
        )
