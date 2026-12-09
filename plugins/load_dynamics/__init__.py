"""GridForge load-dynamics plugin contracts and solver provider."""

from .catalog import (
    InductionMotorParameters,
    LoadConnection,
    LoadDemandProfile,
    LoadFamily,
    LoadNameplate,
    LoadProfilePoint,
    ZIPLoadModel,
)
from .solver_plugin import LoadSolverProviderPlugin
from .solver_provider import (
    LOAD_PLUGIN_ID,
    LOAD_SOLVER_PROVIDER_ID,
    LoadZIPSolverPlugin,
    register_load_solver_provider,
)

__all__ = [
    "InductionMotorParameters",
    "LoadConnection",
    "LoadDemandProfile",
    "LoadFamily",
    "LoadNameplate",
    "LoadProfilePoint",
    "ZIPLoadModel",
    "LOAD_PLUGIN_ID",
    "LOAD_SOLVER_PROVIDER_ID",
    "LoadZIPSolverPlugin",
    "LoadSolverProviderPlugin",
    "register_load_solver_provider",
]
