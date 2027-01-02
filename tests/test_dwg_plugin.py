from types import SimpleNamespace

import pytest

from core.plugin_sdk import SUPPORTED_PLUGIN_API_VERSION, EngineeringPluginHost
from plugins.dwg_export import (
    DWGExportConfiguration, DWGExportPlugin, PLUGIN_DESCRIPTOR, SymbolRegistry,
    DrawingEntity, SymbolDefinition, SymbolProfile, compose_dwg_export_workflow,
)


def test_dwg_export_plugin_has_stable_engineering_plugin_descriptor():
    assert PLUGIN_DESCRIPTOR.plugin_id == "gridforge.plugin.dwg_export"
    assert PLUGIN_DESCRIPTOR.api_version == SUPPORTED_PLUGIN_API_VERSION
    assert "dwg_export" in PLUGIN_DESCRIPTOR.capabilities


def test_dwg_export_configuration_requires_explicit_symbol_registry():
    with pytest.raises(TypeError, match="SymbolRegistry"):
        DWGExportConfiguration(executable="oda-file-converter", symbol_registry=object())


def test_dwg_export_plugin_fails_closed_without_host_configuration():
    application = object()
    plugin = DWGExportPlugin()
    host = EngineeringPluginHost(application)

    with pytest.raises(RuntimeError, match="dwg_export_configuration"):
        host.activate(plugin, services={})

    assert host.active_plugin_ids == ()
    assert plugin.plugin_id == "gridforge.plugin.dwg_export"
    with pytest.raises(RuntimeError, match="not active"):
        _ = plugin.export_service


def test_dwg_export_plugin_rejects_incompatible_host_api_before_backend_setup():
    plugin = DWGExportPlugin()
    context = SimpleNamespace(
        application=object(),
        services={},
        metadata={"host_supported_plugin_api_versions": frozenset({"V1.0"})},
    )

    with pytest.raises(RuntimeError, match="requires SDK API"):
        plugin.initialize(context)


def test_dwg_export_plugin_shutdown_is_safe_before_activation():
    plugin = DWGExportPlugin()
    plugin.shutdown()
    with pytest.raises(RuntimeError, match="not active"):
        _ = plugin.export_service


def test_dwg_export_plugin_uses_canonical_host_activation_and_teardown(tmp_path):
    executable = tmp_path / "oda-file-converter"
    executable.write_text("configured test executable", encoding="utf-8")
    executable.chmod(0o755)
    registry = SymbolRegistry()
    plugin = DWGExportPlugin()
    host = EngineeringPluginHost(object())

    host.activate(
        plugin,
        services={
            "dwg_export_configuration": DWGExportConfiguration(
                executable=executable,
                symbol_registry=registry,
            )
        },
    )

    assert host.active_plugin_ids == (plugin.plugin_id,)
    assert plugin.configuration.symbol_registry is registry
    assert plugin.export_service is not None

    host.shutdown_all()

    assert host.active_plugin_ids == ()
    with pytest.raises(RuntimeError, match="not active"):
        _ = plugin.export_service


def test_dwg_host_readiness_reports_missing_inputs_without_activation(tmp_path):
    from plugins.dwg_export import inspect_dwg_host_readiness

    missing = inspect_dwg_host_readiness(None, None)
    assert missing.ready is False
    assert missing.blockers == (
        "dwg.configuration.missing",
        "dwg.plan_builder_factory.missing",
    )

    executable = tmp_path / "oda-file-converter"
    executable.write_text("test fixture", encoding="utf-8")
    executable.chmod(0o755)
    reviewed = SymbolDefinition(
        symbol_id="test.breaker",
        profile=SymbolProfile.ANSI_IEEE,
        primitives=(DrawingEntity(
            entity_id="test.breaker.line", kind="LINE", layer="SYMBOL",
            geometry={"start": (0.0, 0.0), "end": (10.0, 0.0)},
        ),),
        review_status="reviewed",
        reviewer="CAD review fixture",
        reviewed_on="2027-01-02",
        review_reference="TEST-CAD-REVIEW-001",
        standard_reference="Test drawing convention",
    )
    configuration = DWGExportConfiguration(
        executable=executable,
        symbol_registry=SymbolRegistry((reviewed,)),
    )
    ready = inspect_dwg_host_readiness(configuration, lambda _application: lambda *_args: None)
    assert ready.ready is True
    assert ready.blockers == ()


def test_dwg_host_composition_rejects_empty_registry_before_plugin_activation(tmp_path):
    executable = tmp_path / "oda-file-converter"
    executable.write_text("configured test executable", encoding="utf-8")
    executable.chmod(0o755)
    application = object()
    host = EngineeringPluginHost(application)
    configuration = DWGExportConfiguration(executable=executable, symbol_registry=SymbolRegistry())

    with pytest.raises(ValueError, match="non-empty reviewed SymbolRegistry"):
        compose_dwg_export_workflow(
            host, application=application, configuration=configuration,
            plan_builder_factory=lambda _application: lambda _drawing_type, _profile: None,
        )
    assert host.active_plugin_ids == ()


def test_dwg_host_composition_rejects_unreviewed_registry_before_plugin_activation(tmp_path):
    executable = tmp_path / "oda-file-converter"
    executable.write_text("configured test executable", encoding="utf-8")
    executable.chmod(0o755)
    definition = SymbolDefinition(
        symbol_id="test.breaker", profile=SymbolProfile.ANSI_IEEE,
        primitives=(DrawingEntity(
            entity_id="test.breaker.line", kind="LINE", layer="SYMBOL",
            geometry={"start": (0.0, 0.0), "end": (10.0, 0.0)},
        ),),
        review_status="unreviewed",
    )
    application = object()
    host = EngineeringPluginHost(application)
    configuration = DWGExportConfiguration(
        executable=executable, symbol_registry=SymbolRegistry((definition,)),
    )
    with pytest.raises(ValueError, match="unreviewed symbols"):
        compose_dwg_export_workflow(
            host, application=application, configuration=configuration,
            plan_builder_factory=lambda _application: lambda _drawing_type, _profile: None,
        )
    assert host.active_plugin_ids == ()
