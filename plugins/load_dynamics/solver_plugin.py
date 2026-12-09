"""Lifecycle adapter for the Application-owned ZIP load solver provider."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any, ClassVar

from core.plugin_sdk import (
    SUPPORTED_PLUGIN_API_VERSION,
    GridForgePlugin,
    HostPluginContext,
    PluginDescriptor,
)
from core.application.solver_provider import SolverBackend, SolverPlugin
from .solver_provider import create_load_zip_solver, register_load_solver_provider


PLUGIN_DESCRIPTOR = PluginDescriptor(
    plugin_id="gridforge.plugin.load_dynamics",
    version="0.1.0",
    api_version=SUPPORTED_PLUGIN_API_VERSION,
    display_name="Load Dynamics ZIP Solver Provider",
    capabilities=frozenset({
        "versioned_solver_provider",
        "zip_voltage_dependency",
        "demand_profiles",
        "cpu_algebraic_load_demand",
        "checkpoint_restore",
        "application_multi_plugin_orchestration",
    }),
)


class LoadSolverProviderPlugin(GridForgePlugin):
    """Register and reversibly release the load plugin's ZIP demand solver."""

    descriptor: ClassVar[PluginDescriptor] = PLUGIN_DESCRIPTOR

    @property
    def plugin_id(self) -> str:
        return PLUGIN_DESCRIPTOR.plugin_id

    def __init__(
        self,
        *,
        solver_factory: Callable[[SolverBackend], SolverPlugin] = create_load_zip_solver,
    ) -> None:
        if not callable(solver_factory):
            raise TypeError("solver_factory must be callable")
        self._solver_factory = solver_factory
        self._unregister: Any | None = None

    def initialize(self, context: HostPluginContext) -> None:
        if self._unregister is not None:
            raise RuntimeError("Load solver provider is already active or awaiting cleanup")
        application = getattr(context, "application", None)
        if application is None:
            raise TypeError("load solver provider requires the canonical Application")
        unregister = register_load_solver_provider(
            application,
            solver_factory=self._solver_factory,
        )
        if not callable(unregister):
            raise TypeError("load solver provider registration must return a callable teardown")
        self._unregister = unregister

    def shutdown(self) -> None:
        """Keep teardown retryable while any load solver instance remains active."""
        unregister = self._unregister
        if unregister is None:
            return
        unregister()
        self._unregister = None


__all__ = ["LoadSolverProviderPlugin", "PLUGIN_DESCRIPTOR"]
