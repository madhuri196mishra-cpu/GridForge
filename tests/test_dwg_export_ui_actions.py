from __future__ import annotations

import pytest

from ui.core.action_router import UIActionRouter
from ui.plugins.dwg_export_actions import (
    DWG_EXPORT_ACTION_ID,
    register_dwg_export_action,
)


def test_dwg_export_action_registers_with_canonical_tools_menu_metadata() -> None:
    router = UIActionRouter()
    opened: list[str] = []

    action_id = register_dwg_export_action(router, lambda: opened.append("dialog"))

    assert action_id == DWG_EXPORT_ACTION_ID
    assert router.has(DWG_EXPORT_ACTION_ID)
    definition = router.definition(DWG_EXPORT_ACTION_ID)
    assert definition.title == "CAD / DWG Export…"
    assert definition.category == "CAD Export"
    assert definition.metadata["plugin_id"] == "gridforge.plugin.dwg_export"

    router.dispatch(DWG_EXPORT_ACTION_ID)
    assert opened == ["dialog"]


def test_dwg_export_action_rejects_invalid_dependencies() -> None:
    router = UIActionRouter()

    with pytest.raises(TypeError):
        register_dwg_export_action(object(), lambda: None)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        register_dwg_export_action(router, None)  # type: ignore[arg-type]


def test_dwg_export_request_validates_separate_outputs(tmp_path) -> None:
    from ui.plugins.dwg_export_dialog import DWGExportRequest

    request = DWGExportRequest(
        drawing_types=("control", "sld"),
        symbol_profile="ansi_ieee",
        output_directory=tmp_path,
        file_stem="plant_A",
    )
    assert request.drawing_types == ("sld", "control")
    assert request.output_directory == tmp_path


def test_dwg_export_request_rejects_unsupported_protection_output(tmp_path) -> None:
    from ui.plugins.dwg_export_dialog import DWGExportRequest

    with pytest.raises(ValueError, match="Select SLD, Control"):
        DWGExportRequest(
            drawing_types=("protection",),
            symbol_profile="ansi_ieee",
            output_directory=tmp_path,
            file_stem="plant_A",
        )


def test_dwg_export_request_rejects_invalid_directory(tmp_path) -> None:
    from ui.plugins.dwg_export_dialog import DWGExportRequest

    with pytest.raises(ValueError, match="output directory"):
        DWGExportRequest(
            drawing_types=("sld",),
            symbol_profile="ansi_ieee",
            output_directory=tmp_path / "missing",
            file_stem="plant_A",
        )


def test_dwg_export_request_dispatches_to_workflow_with_separate_plan_options(tmp_path) -> None:
    from ui.plugins.dwg_export_dialog import DWGExportRequest
    from ui.plugins.dwg_export_actions import execute_dwg_export_request

    class Workflow:
        def __init__(self) -> None:
            self.kwargs = None

        def execute(self, **kwargs):
            self.kwargs = kwargs
            return "exported"

    workflow = Workflow()
    request = DWGExportRequest(
        drawing_types=("sld", "control"),
        symbol_profile="iec_60617",
        output_directory=tmp_path,
        file_stem="plant_A",
    )

    assert execute_dwg_export_request(workflow, request) == "exported"
    assert workflow.kwargs == {
        "drawing_types": ("sld", "control"),
        "symbol_profile": "iec_60617",
        "output_directory": tmp_path,
        "file_stem": "plant_A",
    }


def test_dwg_export_workflow_action_registers_in_canonical_router() -> None:
    from ui.plugins.dwg_export_actions import register_dwg_export_workflow_action

    class Workflow:
        def execute(self, **kwargs):
            return kwargs

    router = UIActionRouter()
    action_id = register_dwg_export_workflow_action(router, Workflow())

    assert action_id == DWG_EXPORT_ACTION_ID
    assert router.has(action_id)
    assert router.definition(action_id).metadata["workflow"] == "cad_export"
