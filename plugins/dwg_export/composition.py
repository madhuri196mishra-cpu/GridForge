"""Explicit composition of the trusted DWG plugin and its immutable-plan workflow."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core.plugin_sdk import EngineeringPluginHost

from .drawing_plan import DrawingPlan, SymbolProfile
from .plugin import DWGExportConfiguration, DWGExportPlugin
from .workflow import DWGExportWorkflow


@dataclass(frozen=True, slots=True)
class DWGHostReadiness:
    """Non-mutating production readiness assessment for DWG host inputs."""

    ready: bool
    blockers: tuple[str, ...]


def inspect_dwg_host_readiness(
    configuration: DWGExportConfiguration | None,
    plan_builder_factory: object,
) -> DWGHostReadiness:
    """Report missing deployment inputs without activating plugins or probing ODA."""
    blockers: list[str] = []
    if not isinstance(configuration, DWGExportConfiguration):
        blockers.append("dwg.configuration.missing")
    else:
        if not Path(configuration.executable).is_file():
            blockers.append("dwg.oda.executable_not_found")
        definitions = configuration.symbol_registry.definitions()
        if not definitions:
            blockers.append("dwg.symbol_registry.empty")
        if any(item.review_status != "reviewed" for item in definitions):
            blockers.append("dwg.symbol_registry.unreviewed_definitions")
    if not callable(plan_builder_factory):
        blockers.append("dwg.plan_builder_factory.missing")
    return DWGHostReadiness(not blockers, tuple(blockers))


PlanBuilderFactory = Callable[[Any], Callable[[str, SymbolProfile], DrawingPlan]]


def compose_dwg_export_workflow(
    host: EngineeringPluginHost,
    *,
    application: Any,
    configuration: DWGExportConfiguration,
    plan_builder_factory: PlanBuilderFactory,
) -> tuple[DWGExportPlugin, DWGExportWorkflow]:
    """Activate DWG export only from explicit host-approved configuration.

    The caller owns the Application and the plan-builder factory. The factory
    must bind approved SLD/Control snapshot providers, coordinate transforms,
    and entity builders to that Application; this function never infers them.
    If workflow composition fails after plugin activation, activation is
    compensated through the same canonical EngineeringPluginHost.
    """
    if not isinstance(host, EngineeringPluginHost):
        raise TypeError("host must be the canonical EngineeringPluginHost")
    if application is None:
        raise TypeError("application is required")
    if host.application is not application:
        raise ValueError("DWG plan-builder Application must be the exact Application owned by the plugin host")
    if not isinstance(configuration, DWGExportConfiguration):
        raise TypeError("configuration must be DWGExportConfiguration")
    if not callable(plan_builder_factory):
        raise TypeError("plan_builder_factory must be callable")

    # Reject incomplete catalogues before acquiring the plugin lifecycle slot
    # or constructing the ODA backend.
    definitions = configuration.symbol_registry.definitions()
    if not definitions:
        raise ValueError("production DWG export requires a non-empty reviewed SymbolRegistry")
    unreviewed = tuple(
        f"{item.profile.value}:{item.symbol_id}@{item.definition_version}"
        for item in definitions
        if item.review_status != "reviewed"
    )
    if unreviewed:
        raise ValueError(
            "production DWG export cannot activate with unreviewed symbols: "
            + ", ".join(unreviewed)
        )

    plugin = DWGExportPlugin()
    host.activate(
        plugin,
        services={"dwg_export_configuration": configuration},
    )
    try:
        plan_builder = plan_builder_factory(application)
        if not callable(plan_builder):
            raise TypeError("plan_builder_factory must return a callable plan builder")
        workflow = DWGExportWorkflow(
            plan_builder,
            plugin.export_service.export,
        )
    except BaseException as composition_error:
        try:
            host.deactivate(plugin.plugin_id)
        except BaseException as cleanup_error:
            raise BaseExceptionGroup(
                "DWG export workflow composition and plugin rollback both failed",
                [composition_error, cleanup_error],
            ) from composition_error
        raise
    return plugin, workflow


__all__ = ["DWGHostReadiness", "PlanBuilderFactory", "compose_dwg_export_workflow", "inspect_dwg_host_readiness"]
