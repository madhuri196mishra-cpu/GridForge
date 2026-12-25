# ============================================================
# File: core/application/control_fbd_layout.py
# GridForge V2 — Project-Owned FBD Presentation Layout
# ============================================================

"""Detached, project-persisted layout state for Control FBD documents.

Engineering identities and typed graph data remain in Core FBD contracts.
This value object owns only page/node canvas coordinates.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite
from types import MappingProxyType
from typing import Any, Mapping


FBD_LAYOUT_SCHEMA_VERSION = 1


def _identity(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string.")
    return value.strip()


def _coordinate(value: Any, field_name: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{field_name} must be a finite number.")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_name} must be a finite number.") from exc
    if not isfinite(number):
        raise ValueError(f"{field_name} must be a finite number.")
    return number


@dataclass(frozen=True, slots=True)
class ControlFBDLayout:
    """Immutable FBD layout keyed by stable page and node identities."""

    document_id: str | None = None
    positions: Mapping[tuple[str, str], tuple[float, float]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        document_id = self.document_id
        if document_id is not None:
            document_id = _identity(document_id, "document_id")
        normalized: dict[tuple[str, str], tuple[float, float]] = {}
        for key, value in self.positions.items():
            if not isinstance(key, tuple) or len(key) != 2:
                raise ValueError("FBD layout position keys must be (page_id, node_id) pairs.")
            page_id = _identity(key[0], "page_id")
            node_id = _identity(key[1], "node_id")
            if (page_id, node_id) in normalized:
                raise ValueError(f"Duplicate FBD layout position for {page_id!r}/{node_id!r}.")
            if not isinstance(value, (tuple, list)) or len(value) != 2:
                raise ValueError("FBD layout positions must contain exactly two coordinates.")
            normalized[(page_id, node_id)] = (
                _coordinate(value[0], "x"),
                _coordinate(value[1], "y"),
            )
        object.__setattr__(self, "document_id", document_id)
        object.__setattr__(self, "positions", MappingProxyType(normalized))

    def position(self, page_id: str, node_id: str, *, default: tuple[float, float] = (80.0, 80.0)) -> tuple[float, float]:
        key = (_identity(page_id, "page_id"), _identity(node_id, "node_id"))
        if key in self.positions:
            return self.positions[key]
        return (_coordinate(default[0], "default x"), _coordinate(default[1], "default y"))

    def with_position(self, page_id: str, node_id: str, x: float, y: float) -> "ControlFBDLayout":
        updated = dict(self.positions)
        updated[(_identity(page_id, "page_id"), _identity(node_id, "node_id"))] = (
            _coordinate(x, "x"), _coordinate(y, "y")
        )
        return ControlFBDLayout(document_id=self.document_id, positions=updated)

    def without_node(self, page_id: str, node_id: str) -> "ControlFBDLayout":
        key = (_identity(page_id, "page_id"), _identity(node_id, "node_id"))
        updated = {item: value for item, value in self.positions.items() if item != key}
        return ControlFBDLayout(document_id=self.document_id, positions=updated)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": FBD_LAYOUT_SCHEMA_VERSION,
            "document_id": self.document_id,
            "positions": [
                {"page_id": page_id, "node_id": node_id, "x": x, "y": y}
                for (page_id, node_id), (x, y) in sorted(self.positions.items())
            ],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ControlFBDLayout":
        if not isinstance(data, Mapping):
            raise TypeError("Control FBD layout must be a mapping.")
        if data.get("schema") != FBD_LAYOUT_SCHEMA_VERSION:
            raise ValueError(
                f"Unsupported Control FBD layout schema {data.get('schema')!r}; "
                f"expected {FBD_LAYOUT_SCHEMA_VERSION}."
            )
        allowed = {"schema", "document_id", "positions"}
        unknown = set(data) - allowed
        if unknown:
            raise ValueError("Unknown Control FBD layout fields: " + ", ".join(sorted(map(str, unknown))))
        raw_positions = data.get("positions", [])
        if not isinstance(raw_positions, (list, tuple)):
            raise ValueError("Control FBD layout positions must be an array.")
        positions: dict[tuple[str, str], tuple[float, float]] = {}
        for index, item in enumerate(raw_positions):
            if not isinstance(item, Mapping):
                raise ValueError(f"Control FBD layout position {index} must be an object.")
            if set(item) != {"page_id", "node_id", "x", "y"}:
                raise ValueError(f"Control FBD layout position {index} has an invalid shape.")
            key = (_identity(item["page_id"], "page_id"), _identity(item["node_id"], "node_id"))
            if key in positions:
                raise ValueError(f"Duplicate Control FBD layout position {key!r}.")
            positions[key] = (_coordinate(item["x"], "x"), _coordinate(item["y"], "y"))
        return cls(document_id=data.get("document_id"), positions=positions)

    def validate_for_control_data(self, control_data: Mapping[str, Any] | None) -> None:
        """Reject layout identities that do not belong to the persisted FBD document."""
        document = control_data.get("fbd_document") if isinstance(control_data, Mapping) else None
        if document is None:
            if self.document_id is not None or self.positions:
                raise ValueError("FBD layout cannot reference a missing Control FBD document.")
            return
        if not isinstance(document, Mapping):
            raise ValueError("Control FBD document must be an object.")
        document_id = _identity(document.get("document_id"), "FBD document_id")
        if self.document_id != document_id:
            raise ValueError("FBD layout document_id does not match Control FBD document identity.")
        pages = document.get("pages", [])
        if not isinstance(pages, (list, tuple)):
            raise ValueError("Control FBD pages must be an array.")
        valid: set[tuple[str, str]] = set()
        for page in pages:
            if not isinstance(page, Mapping):
                raise ValueError("Control FBD page must be an object.")
            page_id = _identity(page.get("page_id"), "FBD page_id")
            nodes = page.get("nodes", [])
            if not isinstance(nodes, (list, tuple)):
                raise ValueError("Control FBD nodes must be an array.")
            for node in nodes:
                if not isinstance(node, Mapping):
                    raise ValueError("Control FBD node must be an object.")
                valid.add((page_id, _identity(node.get("node_id"), "FBD node_id")))
        unknown = set(self.positions) - valid
        if unknown:
            page_id, node_id = sorted(unknown)[0]
            raise ValueError(
                f"FBD layout position references unknown node {page_id!r}/{node_id!r}."
            )

    @classmethod
    def from_legacy_control_data(cls, control_data: Mapping[str, Any] | None) -> "ControlFBDLayout":
        """Extract pre-separation FBD node coordinates without changing evidence."""
        if control_data is None:
            return cls()
        if not isinstance(control_data, Mapping):
            raise TypeError("Legacy Control configuration must be a mapping.")
        document = control_data.get("fbd_document")
        if document is None:
            return cls()
        if not isinstance(document, Mapping):
            raise ValueError("Legacy FBD document must be an object.")
        document_id = _identity(document.get("document_id"), "FBD document_id")
        pages = document.get("pages", [])
        if not isinstance(pages, (list, tuple)):
            raise ValueError("Legacy FBD pages must be an array.")
        positions: dict[tuple[str, str], tuple[float, float]] = {}
        for page_index, page in enumerate(pages):
            if not isinstance(page, Mapping):
                raise ValueError(f"Legacy FBD page {page_index} must be an object.")
            page_id = _identity(page.get("page_id"), "FBD page_id")
            nodes = page.get("nodes", [])
            if not isinstance(nodes, (list, tuple)):
                raise ValueError(f"Legacy FBD nodes on page {page_id!r} must be an array.")
            for node_index, node in enumerate(nodes):
                if not isinstance(node, Mapping):
                    raise ValueError(f"Legacy FBD node {node_index} on page {page_id!r} must be an object.")
                node_id = _identity(node.get("node_id"), "FBD node_id")
                positions[(page_id, node_id)] = (
                    _coordinate(node.get("x", 0.0), "legacy x"),
                    _coordinate(node.get("y", 0.0), "legacy y"),
                )
        return cls(document_id=document_id, positions=positions)


__all__ = ["ControlFBDLayout", "FBD_LAYOUT_SCHEMA_VERSION"]
