"""Public package boundary for the headless GridForge Control subsystem."""

from . import base as _base
from .state import ControlState

# The canonical implementation is ControlController in controller.py.
_base.ControlState = ControlState

from .signals import ControlSignal
from .limits import Limit as ControlLimits
from .controller import ControlController
from .decision import ControlActionType, ControlDecision, ControlTargetType
from .action import ControlActionBinding
from .context import ControlExecutionContext
from .engine import ControlEngine, ControlEvaluationResult
from .interlock import ControlInterlock, InterlockResult
from .measurement_input import ControlInput
from .component_capabilities import (
    ControlPortCapability,
    ControlComponentCapability,
    CONTROL_COMPONENT_CAPABILITIES,
    control_component_capability,
    create_control_component,
    supported_control_component_types,
    control_component_capability_matrix,
)

__all__ = [
    "ControlState",
    "ControlSignal",
    "ControlLimits",
    "ControlController",
    "ControlActionType",
    "ControlTargetType",
    "ControlDecision",
    "ControlActionBinding",
    "ControlExecutionContext",
    "ControlEngine",
    "ControlEvaluationResult",
    "ControlInterlock",
    "InterlockResult",
    "ControlInput",
    "ControlPortCapability",
    "ControlComponentCapability",
    "CONTROL_COMPONENT_CAPABILITIES",
    "control_component_capability",
    "create_control_component",
    "supported_control_component_types",
    "control_component_capability_matrix",
]

from .configuration import ControlConfiguration, InterlockConfiguration, DynamicControlAssociation
