"""Lifecycle adapter for the Application-owned generator solver provider.

This deliberately registers only the incremental solver provider. The legacy
GeneratorDynamicsPlugin StudyService adapter is not activated until the host
supplies its canonical transient solver and validated project adapter factory.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any, ClassVar

from core.plugin_sdk import (
    SUPPORTED_PLUGIN_API_VERSION,
    GridForgePlugin,
    HostPluginContext,
    PluginDescriptor,
)
from .solver_provider import create_generator_incremental_solver, register_generator_solver_provider


PLUGIN_DESCRIPTOR = PluginDescriptor(
    plugin_id="gridforge.plugin.generator_dynamics",
    version="0.2.0",
    api_version=SUPPORTED_PLUGIN_API_VERSION,
    display_name="Generator Dynamics Solver Provider",
    capabilities=frozenset({
        "versioned_solver_provider",
        "incremental_generator_solver",
        "cpu_transient_simulation",
        "checkpoint_restore",
        "application_multi_plugin_orchestration",
    }),
)


class GeneratorSolverProviderPlugin(GridForgePlugin):
    """Register and reversibly release the generator's independent solver."""

    descriptor: ClassVar[PluginDescriptor] = PLUGIN_DESCRIPTOR

    @property
    def plugin_id(self) -> str:
        return PLUGIN_DESCRIPTOR.plugin_id

    def __init__(
        self,
        *,
        solver_factory: Callable[[Any], Any] = create_generator_incremental_solver,
    ) -> None:
        if not callable(solver_factory):
            raise TypeError("solver_factory must be callable")
        self._solver_factory = solver_factory
        self._unregister: Any | None = None

    def initialize(self, context: HostPluginContext) -> None:
        if self._unregister is not None:
            raise RuntimeError("Generator solver provider is already active or awaiting cleanup")
        application = getattr(context, "application", None)
        if application is None:
            raise TypeError("Generator solver provider requires the canonical Application")
        unregister = register_generator_solver_provider(
            application, solver_factory=self._solver_factory
        )
        if not callable(unregister):
            raise TypeError("generator solver provider registration must return a callable teardown")
        self._unregister = unregister

    def shutdown(self) -> None:
        """Keep teardown retryable if the Application still owns live instances."""
        unregister = self._unregister
        if unregister is None:
            return
        unregister()
        self._unregister = None


__all__ = ["GeneratorSolverProviderPlugin", "PLUGIN_DESCRIPTOR"]
