"""Canonical, headless capability contract for executable Control logic components.

This registry is the shared source for Core persistence, Application creation
and UI palette/projection metadata. It contains no Qt or presentation objects.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Callable, Mapping

from .logic.contacts import NormallyClosedContact, NormallyOpenContact
from .logic.comparators import UndervoltageComparator
from .logic.coils import LogicCoil, LogicResetCoil, LogicSetCoil
from .logic.gates.and_gate import ANDGate
from .logic.gates.not_gate import NOTGate
from .logic.gates.or_gate import ORGate
from .logic.gates.xor_gate import XORGate
from .logic.interlocks import LogicInterlock
from .logic.latches import LatchMode, LogicLatch, LogicRSLatch, LogicSRLatch
from .logic.timers import LogicTOFTimer, LogicTONTimer, LogicTPTimer

@dataclass(frozen=True, slots=True)
class ControlPortCapability:
    name: str
    value_type: str

@dataclass(frozen=True, slots=True)
class ControlComponentCapability:
    """Executable/persistable component contract independent of the UI toolkit."""

    component_type: str
    persistence_type: str
    factory: Callable[..., Any]
    display_name: str
    category: str
    tool_id: str
    presentation_key: str
    icon: str = ""
    configuration_fields: tuple[str, ...] = ()
    required_configuration: tuple[str, ...] = ()
    default_configuration: Mapping[str, Any] = field(default_factory=dict)
    probe_configuration: Mapping[str, Any] = field(default_factory=dict)
    inspector_editor: str | None = None
    commissioning_required: bool = False
    palette_available: bool = True
    execution_supported: bool = True
    persistence_supported: bool = True

    def __post_init__(self) -> None:
        for name in ("component_type", "persistence_type", "display_name", "category", "tool_id", "presentation_key"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip() or value != value.strip():
                raise ValueError(f"Control capability {name} must be canonical.")
        fields = tuple(self.configuration_fields)
        required = tuple(self.required_configuration)
        if len(set(fields)) != len(fields) or not set(required).issubset(fields):
            raise ValueError(f"Invalid configuration contract for {self.component_type!r}.")
        defaults = dict(self.default_configuration)
        probe = dict(self.probe_configuration)
        if not set(defaults).issubset(fields) or not set(probe).issubset(fields):
            raise ValueError(f"Default/probe configuration exceeds schema for {self.component_type!r}.")
        object.__setattr__(self, "configuration_fields", fields)
        object.__setattr__(self, "required_configuration", required)
        object.__setattr__(self, "default_configuration", MappingProxyType(defaults))
        object.__setattr__(self, "probe_configuration", MappingProxyType(probe))

    def create(self, component_id: str, configuration: Mapping[str, Any] | None = None) -> Any:
        values = dict(configuration or {})
        unknown = set(values) - set(self.configuration_fields)
        if unknown:
            raise ValueError(
                f"Unsupported configuration field(s) for {self.component_type}: {', '.join(sorted(unknown))}."
            )
        missing = set(self.required_configuration) - set(values)
        if missing:
            raise ValueError(
                f"{self.component_type} requires configuration field(s): {', '.join(sorted(missing))}."
            )
        if self.persistence_type == "timer":
            if self.component_type == "timer":
                mode = str(values.get("mode", "ton")).strip().lower()
            else:
                mode = self.component_type.removesuffix("_timer")
            timer_factory = {"ton": LogicTONTimer, "tof": LogicTOFTimer, "tp": LogicTPTimer}.get(mode)
            if timer_factory is None:
                raise ValueError(f"Unsupported timer mode {mode!r}.")
            return timer_factory(component_id, preset=float(values.get("preset", 1.0)))
        if self.component_type in {"normally_open_contact", "normally_closed_contact"}:
            expected_contact = (
                "normally_open" if self.component_type == "normally_open_contact"
                else "normally_closed"
            )
            configured_contact = values.get("contact_type")
            if configured_contact is not None and str(getattr(configured_contact, "value", configured_contact)).lower() != expected_contact:
                raise ValueError(
                    f"Contact configuration {configured_contact!r} conflicts with component type {self.component_type!r}."
                )
        if self.component_type == "latch":
            return LogicLatch(
                component_id,
                mode=LatchMode(str(values.get("mode", "sr")).lower()),
            )
        if self.component_type == "interlock":
            return LogicInterlock(component_id, condition_count=int(values.get("condition_count", 1)))
        if self.component_type == "undervoltage_comparator":
            return UndervoltageComparator(
                component_id,
                pickup=float(values["pickup"]),
                pickup_unit=str(values["pickup_unit"]),
            )
        return self.factory(component_id)

    def port_contract(self) -> tuple[tuple[ControlPortCapability, ...], tuple[ControlPortCapability, ...]]:
        component = self.create("__control_capability_probe__", self.probe_configuration)
        def ports(definitions: Any) -> tuple[ControlPortCapability, ...]:
            return tuple(
                ControlPortCapability(
                    name=str(signal.name),
                    value_type=getattr(signal.value_type, "__name__", str(signal.value_type)),
                )
                for signal in definitions
            )
        return ports(component.input_definition()), ports(component.output_definition())

    def configuration_contract(self) -> tuple[tuple[str, str, bool], ...]:
        type_names = {
            "preset": "number",
            "mode": (
                "enum:sr|rs" if self.persistence_type == "latch"
                else "enum:ton|tof|tp"
            ),
            "condition_count": "integer",
            "pickup": "number",
            "pickup_unit": "enum:V|kV|mV|pu",
            "contact_type": "enum:normally_open|normally_closed",
        }
        return tuple(
            (name, type_names.get(name, "scalar"), name in self.required_configuration)
            for name in self.configuration_fields
        )

_CAPABILITY_ITEMS = (
    ControlComponentCapability("normally_open_contact", "normally_open_contact", NormallyOpenContact, "Normally Open Contact", "Contacts", "contact.no", "normally_open_contact", configuration_fields=("contact_type",), inspector_editor="identity"),
    ControlComponentCapability("normally_closed_contact", "normally_closed_contact", NormallyClosedContact, "Normally Closed Contact", "Contacts", "contact.nc", "normally_closed_contact", configuration_fields=("contact_type",), inspector_editor="identity"),
    ControlComponentCapability("coil", "coil", LogicCoil, "Coil", "Coils", "coil", "coil"),
    ControlComponentCapability("set_coil", "set_coil", LogicSetCoil, "Set Coil", "Coils", "set", "set_coil"),
    ControlComponentCapability("reset_coil", "reset_coil", LogicResetCoil, "Reset Coil", "Coils", "reset", "reset_coil"),
    ControlComponentCapability("timer", "timer", LogicTONTimer, "Timer", "Timers", "timer.generic", "timer", configuration_fields=("mode", "preset"), default_configuration={"mode": "ton", "preset": 1.0}, probe_configuration={"mode": "ton", "preset": 1.0}, inspector_editor="timer", palette_available=False),
    ControlComponentCapability("ton_timer", "timer", LogicTONTimer, "TON Timer", "Timers", "timer.ton", "timer", configuration_fields=("preset",), default_configuration={"preset": 1.0}, probe_configuration={"preset": 1.0}, inspector_editor="timer"),
    ControlComponentCapability("tof_timer", "timer", LogicTOFTimer, "TOF Timer", "Timers", "timer.tof", "timer", configuration_fields=("preset",), default_configuration={"preset": 1.0}, probe_configuration={"preset": 1.0}, inspector_editor="timer"),
    ControlComponentCapability("tp_timer", "timer", LogicTPTimer, "TP Timer", "Timers", "timer.tp", "timer", configuration_fields=("preset",), default_configuration={"preset": 1.0}, probe_configuration={"preset": 1.0}, inspector_editor="timer"),
    ControlComponentCapability("latch", "latch", LogicLatch, "Latch / SR", "Memory", "latch", "latch", configuration_fields=("mode",), default_configuration={"mode": "sr"}, probe_configuration={"mode": "sr"}, inspector_editor="latch"),
    ControlComponentCapability("sr_latch", "latch", LogicSRLatch, "SR Latch", "Memory", "latch.sr", "latch"),
    ControlComponentCapability("rs_latch", "latch", LogicRSLatch, "RS Latch", "Memory", "latch.rs", "latch"),
    ControlComponentCapability("and_gate", "and_gate", ANDGate, "AND", "Logic", "and", "and_gate"),
    ControlComponentCapability("or_gate", "or_gate", ORGate, "OR", "Logic", "or", "or_gate"),
    ControlComponentCapability("not_gate", "not_gate", NOTGate, "NOT", "Logic", "not", "not_gate"),
    ControlComponentCapability("xor_gate", "xor_gate", XORGate, "XOR", "Logic", "xor", "xor_gate"),
    ControlComponentCapability("interlock", "interlock", LogicInterlock, "Interlock", "Protection / Interlock", "logic.interlock", "interlock", configuration_fields=("condition_count",), default_configuration={"condition_count": 1}, probe_configuration={"condition_count": 1}, inspector_editor="logic_interlock"),
    ControlComponentCapability("undervoltage_comparator", "undervoltage_comparator", UndervoltageComparator, "Undervoltage Comparator", "Comparators", "comparator.undervoltage", "undervoltage_comparator", configuration_fields=("pickup", "pickup_unit"), required_configuration=("pickup", "pickup_unit"), default_configuration={"pickup": 0.0, "pickup_unit": "V"}, probe_configuration={"pickup": 1.0, "pickup_unit": "V"}, inspector_editor="undervoltage", commissioning_required=True),
)

CONTROL_COMPONENT_CAPABILITIES: Mapping[str, ControlComponentCapability] = MappingProxyType({
    item.component_type: item for item in _CAPABILITY_ITEMS
})

def control_component_capability(component_type: str) -> ControlComponentCapability | None:
    if not isinstance(component_type, str):
        return None
    return CONTROL_COMPONENT_CAPABILITIES.get(component_type.strip())

def create_control_component(
    component_type: str, component_id: str, configuration: Mapping[str, Any] | None = None
) -> Any:
    capability = control_component_capability(component_type)
    if capability is None or not capability.execution_supported or not capability.persistence_supported:
        raise ValueError(f"Unsupported Control component type: {component_type!r}.")
    return capability.create(component_id, configuration)

def control_component_configuration(component: Any) -> dict[str, Any]:
    capability = control_component_capability(str(getattr(component, "component_type", "")))
    if capability is None:
        raise ValueError(
            f"Control component {type(component).__name__} has no canonical persistence capability."
        )
    values: dict[str, Any] = {}
    for name in capability.configuration_fields:
        if hasattr(component, name):
            value = getattr(component, name)
            values[name] = getattr(value, "value", value)
    return values

def supported_control_component_types() -> tuple[str, ...]:
    return tuple(sorted(CONTROL_COMPONENT_CAPABILITIES))

def control_component_capability_matrix() -> tuple[Mapping[str, Any], ...]:
    """Return a detached matrix of Core ports, configuration and lifecycle support."""
    rows = []
    for component_type in supported_control_component_types():
        capability = CONTROL_COMPONENT_CAPABILITIES[component_type]
        inputs, outputs = capability.port_contract()
        rows.append(MappingProxyType({
            "component_type": capability.component_type,
            "persistence_type": capability.persistence_type,
            "core_factory": capability.factory.__name__,
            "inputs": tuple((port.name, port.value_type) for port in inputs),
            "outputs": tuple((port.name, port.value_type) for port in outputs),
            "configuration": capability.configuration_contract(),
            "execution_supported": capability.execution_supported,
            "persistence_supported": capability.persistence_supported,
            "palette_available": capability.palette_available,
            "presentation_key": capability.presentation_key,
            "inspector_editor": capability.inspector_editor,
            "commissioning_required": capability.commissioning_required,
        }))
    return tuple(rows)

__all__ = [
    "ControlPortCapability", "ControlComponentCapability",
    "CONTROL_COMPONENT_CAPABILITIES", "control_component_capability",
    "create_control_component", "control_component_configuration",
    "supported_control_component_types",
    "control_component_capability_matrix",
]
