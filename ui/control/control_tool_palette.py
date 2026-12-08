"""Capability-driven Control/Ladder tool palette.
Author: Subhendu Mishra

The palette is presentation-only. A descriptor is shown only when its
Application command contract is registered by the existing Application.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from collections.abc import Callable, Mapping
from typing import Any

from ui.core.qt import QVBoxLayout, QPushButton, QLabel, QWidget
from ui.tools.tool_definition import ToolDefinition


@dataclass(frozen=True, slots=True)
class ControlToolDescriptor:
    tool_id: str
    display_name: str
    category: str
    icon: str
    command_type: str
    component_type: str | None = None
    configuration: Mapping[str, Any] = field(default_factory=dict)


    def to_tool_definition(self) -> ToolDefinition:
        """Expose the Control descriptor through the common tool contract."""
        return ToolDefinition(
            tool_id=self.tool_id,
            display_name=self.display_name,
            description=f"Control tool: {self.display_name}",
            icon_id=self.icon or None,
            editor_types=("control",),
            capabilities=("control", self.component_type or self.command_type),
            supported_modes=("select", "create", "edit", "connect"),
            default_mode="create",
            category=self.category,
            metadata={"command_type": self.command_type, "component_type": self.component_type, "configuration": dict(self.configuration)},
        )


class ControlToolRegistry:
    """Presentation registry for executable Control tool descriptors."""

    def __init__(self, *, application: Any) -> None:
        if application is None:
            raise ValueError("application is required.")
        self._application = application
        self._descriptors: dict[str, ControlToolDescriptor] = {}

    def register(self, descriptor: ControlToolDescriptor) -> None:
        if descriptor.tool_id in self._descriptors:
            raise ValueError(f"Control tool already registered: {descriptor.tool_id!r}")
        if descriptor.component_type is not None:
            if not callable(getattr(self._application, "supports_control_component", None)):
                return
            if not self._application.supports_control_component(descriptor.component_type):
                return
        elif not self._application.supports(descriptor.command_type):
            return
        self._descriptors[descriptor.tool_id] = descriptor

    def descriptors(self) -> tuple[ControlToolDescriptor, ...]:
        return tuple(self._descriptors.values())

    def definitions(self) -> tuple[ToolDefinition, ...]:
        """Return common ToolDefinition metadata for the palette."""
        return tuple(descriptor.to_tool_definition() for descriptor in self._descriptors.values())

    @classmethod
    def create_default(cls, *, application: Any) -> "ControlToolRegistry":
        registry = cls(application=application)
        for descriptor in cls._candidates():
            registry.register(descriptor)
        return registry

    @staticmethod
    def _candidates() -> tuple[ControlToolDescriptor, ...]:
        return (
            ControlToolDescriptor("contact.no", "Normally Open Contact", "Contacts", "", "control.add_component", "normally_open_contact"),
            ControlToolDescriptor("contact.nc", "Normally Closed Contact", "Contacts", "", "control.add_component", "normally_closed_contact"),
            ControlToolDescriptor("coil", "Coil", "Coils", "", "control.add_component", "coil"),
            ControlToolDescriptor("set", "Set Coil", "Coils", "", "control.add_component", "set_coil"),
            ControlToolDescriptor("reset", "Reset Coil", "Coils", "", "control.add_component", "reset_coil"),
            ControlToolDescriptor("timer.ton", "TON Timer", "Timers", "", "control.add_component", "ton_timer"),
            ControlToolDescriptor("timer.tof", "TOF Timer", "Timers", "", "control.add_component", "tof_timer"),
            ControlToolDescriptor("timer.tp", "TP Timer", "Timers", "", "control.add_component", "tp_timer"),
            ControlToolDescriptor("latch", "Latch / SR", "Memory", "", "control.add_component", "latch"),
            ControlToolDescriptor("and", "AND", "Logic", "", "control.add_component", "and_gate"),
            ControlToolDescriptor("or", "OR", "Logic", "", "control.add_component", "or_gate"),
            ControlToolDescriptor("not", "NOT", "Logic", "", "control.add_component", "not_gate"),
            ControlToolDescriptor("xor", "XOR", "Logic", "", "control.add_component", "xor_gate"),
            ControlToolDescriptor("logic.interlock", "Interlock", "Protection / Interlock", "", "control.add_component", "interlock"),
            ControlToolDescriptor("comparator.undervoltage", "Undervoltage Comparator", "Comparators", "", "control.add_component", "undervoltage_comparator", {"pickup": 0.0, "pickup_unit": "V"}),
            ControlToolDescriptor("control.interlock", "Control Interlock", "Control", "", "control.add_interlock"),
            ControlToolDescriptor("signal.connect", "Connect Signal", "Control", "", "control.connect_signals"),
            ControlToolDescriptor("signal.disconnect", "Disconnect Signal", "Control", "", "control.disconnect_signals"),
            ControlToolDescriptor("action_binding", "Action Binding", "Control", "", "control.add_action_binding"),
            ControlToolDescriptor("component.move", "Move Component", "Control", "", "control.move_element"),
            ControlToolDescriptor("component.remove", "Remove Component", "Control", "", "control.remove_component"),
        )


class ControlToolPalette(QWidget):
    """Register and expose only executable Control engineering tools."""

    def __init__(self, *, application: Any, on_selected: Callable[[ControlToolDescriptor], None], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("ControlToolPalette")
        if application is None:
            raise ValueError("application is required.")
        if not callable(on_selected):
            raise TypeError("on_selected must be callable.")
        self._application = application
        self._on_selected = on_selected
        self._buttons: dict[str, QPushButton] = {}
        self._registry = ControlToolRegistry.create_default(application=application)
        self._descriptors = self._registry.descriptors()
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Control Tools", self))
        categories: dict[str, list[ControlToolDescriptor]] = {}
        for descriptor in self._descriptors:
            categories.setdefault(descriptor.category, []).append(descriptor)
        for category, descriptors in categories.items():
            layout.addWidget(QLabel(category, self))
            for descriptor in descriptors:
                button = QPushButton(descriptor.display_name, self)
                button.setObjectName("ControlToolButton")
                button.setMinimumHeight(30)
                button.setToolTip(f"{descriptor.display_name} ({descriptor.icon})")
                button.clicked.connect(lambda _checked=False, d=descriptor: self._on_selected(d))
                layout.addWidget(button)
                self._buttons[descriptor.tool_id] = button
        layout.addStretch(1)

    @property
    def descriptors(self) -> tuple[ControlToolDescriptor, ...]:
        return self._descriptors




__all__ = ["ControlToolDescriptor", "ControlToolRegistry", "ControlToolPalette"]
