# ============================================================
# File: ui/tools/tool_definition.py
# GridForge V2 — Canonical Tool Definition
# Author: Subhendu Mishra
# ============================================================
"""Qt-independent immutable metadata describing an editor tool."""

from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Mapping

from ui.tools.tool_settings import ToolSettingDefinition


# Explicit, Qt-independent icon policy for tools that use interaction glyphs
# rather than equipment-symbol artwork. contextual_tool_definitions derives
# generic classification from these keys so the two policies cannot drift.
def normalize_tool_id(tool_id: str) -> str:
    """Normalize an ID for metadata lookup without changing runtime identity."""
    return tool_id.strip().lower()


GENERIC_TOOL_GLYPHS: Mapping[str, str] = {
    "select": "↖", "move": "✥", "pan": "✋", "wire": "⌁", "orthogonal-routing": "⌁",
    "snap": "⊙", "delete": "×", "zoom_in": "+", "zoom_out": "−", "fit": "□",
    "electrical-insertion": "EI", "branch-replacement": "BR", "connect_measurement": "CM",
    "inspect": "I", "diagnostics": "!", "run": "▶", "run_study": "▶",
    "inspect_result": "IR", "compare_results": "⇄", "cancel": "×",
    "compare": "⇄", "plot": "∿", "filter": "▽", "export": "↓",
    "navigation": "↔", "navigate": "↔", "contact.no": "NO",
    "contact.nc": "NC", "coil": "C", "set": "S", "reset": "R",
    "timer.ton": "TON", "timer.tof": "TOF", "timer.tp": "TP",
    "latch": "L", "latch.sr": "SR", "latch.rs": "RS", "and": "&", "or": "≥1", "not": "¬", "xor": "⊕",
    "logic.interlock": "LI", "control.interlock": "CI",
    "comparator.undervoltage": "U<",
    "signal.connect": "SC", "signal.disconnect": "SD",
    "action_binding": "AB", "component.move": "CM", "component.remove": "CR",
}


@dataclass(frozen=True, slots=True)
class ToolDefinition:
    """Immutable interaction-capability metadata.

    ToolDefinition describes a tool; it never owns its runtime instance,
    lifecycle, widgets, commands, or domain state.
    """

    tool_id: str
    display_name: str
    description: str = ""
    icon_id: str | None = None
    editor_types: tuple[str, ...] = ()
    capabilities: tuple[str, ...] = ()
    supported_modes: tuple[str, ...] = ()
    default_mode: str | None = None
    shortcuts: tuple[str, ...] = ()
    settings: Mapping[str, object] = field(default_factory=dict)
    applicability: Mapping[str, object] = field(default_factory=dict)
    category: str = "general"
    metadata: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for name in ("tool_id", "display_name"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string.")
            # Validate using whitespace trimming, but retain the exact tool ID:
            # ToolManager/runtime identity must not be rewritten for presentation.
            if name == "display_name":
                object.__setattr__(self, name, value.strip())

        for name in ("description", "category"):
            value = getattr(self, name)
            if not isinstance(value, str):
                raise TypeError(f"{name} must be a string.")
            object.__setattr__(self, name, value.strip())

        if self.icon_id is not None:
            if not isinstance(self.icon_id, str) or not self.icon_id.strip():
                raise ValueError("icon_id must be None or a non-empty string.")
            object.__setattr__(self, "icon_id", self.icon_id.strip())

        for name in ("editor_types", "capabilities", "supported_modes", "shortcuts"):
            values = tuple(str(value).strip() for value in getattr(self, name))
            if any(not value for value in values):
                raise ValueError(f"{name} cannot contain empty values.")
            object.__setattr__(self, name, values)

        if self.default_mode is not None:
            if not isinstance(self.default_mode, str) or not self.default_mode.strip():
                raise ValueError("default_mode must be None or a non-empty string.")
            object.__setattr__(self, "default_mode", self.default_mode.strip())

        for name in ("settings", "applicability", "metadata"):
            value = getattr(self, name)
            if not isinstance(value, Mapping):
                raise TypeError(f"{name} must be a mapping.")
            object.__setattr__(self, name, dict(value))
        if any(not isinstance(key, str) or not key.strip() or not isinstance(item, ToolSettingDefinition) for key, item in self.settings.items()):
            raise TypeError("settings must map non-empty IDs to ToolSettingDefinition values.")
        object.__setattr__(self, "settings", MappingProxyType(dict(self.settings)))

    def supports_editor(self, editor_type: str) -> bool:
        return not self.editor_types or editor_type in self.editor_types

    def supports_mode(self, mode: str) -> bool:
        return not self.supported_modes or mode in self.supported_modes

    def to_dict(self) -> dict[str, object]:
        return {
            "tool_id": self.tool_id,
            "display_name": self.display_name,
            "description": self.description,
            "icon_id": self.icon_id,
            "editor_types": self.editor_types,
            "capabilities": self.capabilities,
            "supported_modes": self.supported_modes,
            "default_mode": self.default_mode,
            "shortcuts": self.shortcuts,
            "settings": {key: definition.to_dict() for key, definition in self.settings.items()},
            "applicability": dict(self.applicability),
            "category": self.category,
            "metadata": dict(self.metadata),
        }



_TOOL_CATEGORY_BY_ID: Mapping[str, str] = {
    "select": "Selection",
    "bus": "Drawing",
    "wire": "Drawing",
    "orthogonal-routing": "Drawing",
    "line": "Conductors",
    "cable": "Conductors",
    "switch": "Switchgear",
    "breaker": "Switchgear",
    "disconnector": "Switchgear",
    "fuse": "Switchgear",
    "transformer": "Transformers",
    "load": "Loads & Drives",
    "motor": "Loads & Drives",
    "generator": "Generation",
    "synchronous_machine": "Generation",
    "solar": "Generation",
    "shunt": "Reactive Power",
    "capacitor": "Reactive Power",
    "reactor": "Reactive Power",
    "battery": "Energy Storage",
    "grid": "Sources",
    "current_transformer": "Measurements",
    "potential_transformer": "Measurements",
    "cvt": "Measurements",
    "relay": "Protection",
    "electrical-insertion": "Placement",
}

_TOOL_CATEGORY_ORDER = (
    "Selection",
    "Drawing",
    "Conductors",
    "Switchgear",
    "Transformers",
    "Generation",
    "Loads & Drives",
    "Reactive Power",
    "Energy Storage",
    "Sources",
    "Measurements",
    "Protection",
    "Placement",
)


def contextual_tool_definitions(tool_ids: tuple[str, ...] | list[str], *, editor_type: str) -> tuple[ToolDefinition, ...]:
    """Build presentation metadata from an authoritative runtime tool-ID set.

    This is an adapter, not a catalogue: ToolManager remains the runtime
    authority and callers may replace these definitions with richer metadata.
    """
    if not isinstance(editor_type, str) or not editor_type.strip():
        raise ValueError("editor_type must be a non-empty string.")
    definitions: list[ToolDefinition] = []
    seen: set[str] = set()
    for raw_id in tool_ids:
        tool_id = str(raw_id)
        lookup_id = normalize_tool_id(tool_id)
        if not lookup_id or tool_id in seen:
            continue
        seen.add(tool_id)
        shortcut_map = {
            "select": "S", "move": "M", "pan": "H", "wire": "W", "bus": "B", "orthogonal-routing": "Shift+O",
            "snap": "N", "zoom_in": "Ctrl+=", "zoom_out": "Ctrl+-", "fit": "F",
        }
        generic_tool_ids = GENERIC_TOOL_GLYPHS.keys()
        display_names = {
            "wire": "Simple Wire (direct connection)",
            "line": "Transmission Line (asset)",
            "cable": "Power Cable (asset)",
        }
        descriptions = {
            "wire": "Direct endpoint connectivity only; no conductor impedance or physical cable/line model.",
            "line": "Modeled transmission-line branch asset with electrical parameters and terminals.",
            "cable": "Modeled power-cable branch asset with length, ratings, sequence parameters and terminals.",
        }
        definitions.append(
            ToolDefinition(
                tool_id=tool_id,
                display_name=display_names.get(lookup_id, tool_id.replace("_", " ").replace(".", " ").title()),
                description=descriptions.get(lookup_id, ""),
                icon_id=None if lookup_id in generic_tool_ids else tool_id,
                editor_types=(editor_type,),
                shortcuts=((shortcut_map[lookup_id],) if lookup_id in shortcut_map else ()),
                category=_TOOL_CATEGORY_BY_ID.get(lookup_id, "Engineering"),
                settings=({"drag_tolerance": ToolSettingDefinition(label="Drag threshold", value_type="float", default=3.0, unit="px", minimum=1.0, maximum=20.0, step=0.5)} if lookup_id == "select" and editor_type == "sld" else {}),
                metadata={"icon_kind": "tool"},
            )
        )
    category_rank = {name: index for index, name in enumerate(_TOOL_CATEGORY_ORDER)}
    definitions.sort(key=lambda item: category_rank.get(item.category, len(category_rank)))
    return tuple(definitions)


__all__ = ["ToolDefinition", "contextual_tool_definitions", "GENERIC_TOOL_GLYPHS", "normalize_tool_id"]
