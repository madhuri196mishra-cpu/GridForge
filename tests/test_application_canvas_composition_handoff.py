"""GridForge V2 application/bootstrap Canvas composition tests."""

import inspect

from main import _build_application_impl, build_application


def test_application_bootstrap_hands_canvas_composition_to_plugin() -> None:
    source = inspect.getsource(_build_application_impl)
    assert "CanvasComposer" in source
    assert "canvas_composer.prepare" in source
    assert "canvas_composition" in source
    assert "set_composition" in source
    assert source.index("CanvasComposer") < source.index("initialize_all")
    assert source.index("set_composition") < source.index("initialize_all")


def test_application_bootstrap_binds_controller_to_canonical_application() -> None:
    source = inspect.getsource(_build_application_impl)
    assert "Controller(" in source
    assert "application=gridforge_application" in source
    assert "controller.gridforge_application" not in source


def test_application_bootstrap_constructs_tool_manager_with_canvas_dependencies() -> None:
    source = inspect.getsource(_build_application_impl)
    assert "ToolManager(" in source
    assert "application=gridforge_application" in source
    assert "selection_manager=canvas_preparation.selection_manager" in source
    assert "snap_system=canvas_preparation.snap_system" in source


def test_application_bootstrap_uses_current_canvas_composer_contract() -> None:
    from ui.canvas.canvas_composition import CanvasComposer

    signature = inspect.signature(CanvasComposer.compose)
    assert "command_manager" not in signature.parameters
    assert "preparation" in signature.parameters
    source = inspect.getsource(CanvasComposer.compose)
    assert "command_manager" not in source


def test_application_bootstrap_has_no_legacy_ui_command_manager_path() -> None:
    source = inspect.getsource(build_application)
    assert "UICommandManager" not in source
    assert "command_manager" not in source


def test_canvas_composition_does_not_construct_legacy_renderer_stack() -> None:
    from ui.canvas.canvas_composition import CanvasComposer

    source = inspect.getsource(CanvasComposer.compose)
    assert "SLDCanvasRenderSystem(" not in source
    assert "RendererRegistry" not in source


def test_default_tool_factories_do_not_depend_on_legacy_renderer_registry() -> None:
    from ui.tools.default_tool_registry import create_default_tool_factories

    signature = inspect.signature(create_default_tool_factories)
    assert "renderer_registry" not in signature.parameters


def test_tool_base_has_no_legacy_renderer_registry_contract() -> None:
    from ui.tools.tool_base import ToolBase

    signature = inspect.signature(ToolBase.__init__)
    assert "renderer_registry" not in signature.parameters
    assert not hasattr(ToolBase, "get_renderer_registry")


def test_dwg_host_composition_receives_canonical_workspace_sources_after_construction() -> None:
    source = inspect.getsource(_build_application_impl)
    projection = source.index("sld_canvas_projection = SLDCanvasProjection(")
    lifecycle = source.index("project_workspace_lifecycle = ProjectWorkspaceLifecycle(")
    host_factory = source.index("dwg_host_composition_factory(")
    assert projection < lifecycle < host_factory
    assert "project_workspace_lifecycle.documents" in source
    assert "sld_canvas_projection" in source
    assert "resources[\"dwg_export_workflow\"] = dwg_export_workflow" in source


def test_dwg_host_composition_callback_is_preserved_across_application_recovery() -> None:
    source = inspect.getsource(_build_application_impl)
    assert 'current_resources.get("dwg_host_composition_factory")' in source
    assert "dwg_host_composition_factory=dwg_host_composition_factory" in source
    assert "dwg_host_composition_factory=current_resources.get" in source


def test_dwg_plan_builder_transaction_is_scoped_to_one_workflow_execution() -> None:
    from plugins.dwg_export.workflow import DWGExportWorkflow
    source = inspect.getsource(DWGExportWorkflow.execute)
    assert "begin_export(profile)" in source
    assert "end_export()" in source
    assert "finally:" in source
