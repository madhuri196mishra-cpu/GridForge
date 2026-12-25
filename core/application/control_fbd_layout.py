# ============================================================
# GridForge V2 — Project-Owned FBD Presentation Layout
# ============================================================

"""Detached project-persisted canvas placement for Control FBD documents."""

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
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_name} must be a finite number.") from exc
    if not isfinite(result):
        raise ValueError(f"{field_name} must be a finite number.")
    return result


@dataclass(frozen=True, slots=True)
class ControlFBDLayout:
    """Immutable positions keyed by stable (page_id, node_id) identity."""

    document_id: str | None = None
    positions: Mapping[tuple[str, str], tuple[float, float]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        document_id = None if self.document_id is None else _identity(self.document_id, "document_id")
        normalized: dict[tuple[str, str], tuple[float, float]] = {}
        for key, value in self.positions.items():
            if not isinstance(key, tuple) or len(key) != 2:
                raise ValueError("FBD layout keys must be (page_id, node_id) pairs.")
            identity = (_identity(key[0], "page_id"), _identity(key[1], "node_id"))
            if identity in normalized:
                raise ValueError(f"Duplicate FBD layout identity: {identity!r}.")
            if not isinstance(value, (tuple, list)) or len(value) != 2:
                raise ValueError("FBD layout positions must contain exactly two coordinates.")
            normalized[identity] = (_coordinate(value[0], "x"), _coordinate(value[1], "y"))
        object.__setattr__(self, "document_id", document_id)
        object.__setattr__(self, "positions", MappingProxyType(normalized))

    def position(
        self, page_id: str, node_id: str, *, default: tuple[float, float] = (0.0, 0.0)
    ) -> tuple[float, float]:
        key = (_identity(page_id, "page_id"), _identity(node_id, "node_id"))
        if key in self.positions:
            return self.positions[key]
        return (_coordinate(default[0], "default x"), _coordinate(default[1], "default y"))

    def with_position(self, page_id: str, node_id: str, x: float, y: float) -> "ControlFBDLayout":
        updated = dict(self.positions)
        updated[(_identity(page_id, "page_id"), _identity(node_id, "node_id"))] = (
            _coordinate(x, "x"), _coordinate(y, "y")
        )
        return ControlFBDLayout(self.document_id, updated)

    def without_node(self, page_id: str, node_id: str) -> "ControlFBDLayout":
        key = (_identity(page_id, "page_id"), _identity(node_id, "node_id"))
        return ControlFBDLayout(
            self.document_id,
            {identity: point for identity, point in self.positions.items() if identity != key},
        )

    def validate_for_control_data(self, control_data: Mapping[str, Any] | None) -> None:
        document = control_data.get("fbd_document") if isinstance(control_data, Mapping) else None
        if document is None:
            if self.document_id is not None or self.positions:
                raise ValueError("FBD layout cannot reference a missing FBD document.")
            return
        if not isinstance(document, Mapping):
            raise ValueError("Control FBD document must be an object.")
        document_id = _identity(document.get("document_id"), "FBD document_id")
        if self.document_id != document_id:
            raise ValueError("FBD layout document identity does not match Control FBD document.")
        pages = document.get("pages", [])
        if not isinstance(pages, (list, tuple)):
            raise ValueError("Control FBD pages must be an array.")
        valid: set[tuple[str, str]] = set()
        for page in pages:
            if not isinstance(page, Mapping):
                raise ValueError("Control FBD page must be an object.")
            page_id = _identity(page.get("page_id"), "page_id")
            nodes = page.get("nodes", [])
            if not isinstance(nodes, (list, tuple)):
                raise ValueError("Control FBD nodes must be an array.")
            for node in nodes:
                if not isinstance(node, Mapping):
                    raise ValueError("Control FBD node must be an object.")
                valid.add((page_id, _identity(node.get("node_id"), "node_id")))
        orphaned = set(self.positions) - valid
        if orphaned:
            raise ValueError(f"FBD layout references an unknown page/node: {sorted(orphaned)[0]!r}.")

    def without_page(self, page_id: str) -> "ControlFBDLayout":
        normalized_page_id = _identity(page_id, "page_id")
        return ControlFBDLayout(
            self.document_id,
            {identity: point for identity, point in self.positions.items() if identity[0] != normalized_page_id},
        )

    def for_document(self, document_id: str | None) -> "ControlFBDLayout":
        normalized = None if document_id is None else _identity(document_id, "document_id")
        if normalized == self.document_id:
            return self
        return ControlFBDLayout(document_id=normalized)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": FBD_LAYOUT_SCHEMA_VERSION,
            "document_id": self.document_id,
            "positions": [
                {"page_id": page_id, "node_id": node_id, "x": point[0], "y": point[1]}
                for (page_id, node_id), point in sorted(self.positions.items())
            ],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ControlFBDLayout":
        if not isinstance(data, Mapping):
            raise TypeError("Control FBD layout must be an object.")
        if data.get("schema") != FBD_LAYOUT_SCHEMA_VERSION:
            raise ValueError(f"Unsupported Control FBD layout schema: {data.get('schema')!r}.")
        unknown = set(data) - {"schema", "document_id", "positions"}
        if unknown:
            raise ValueError("Unknown Control FBD layout fields: " + ", ".join(sorted(map(str, unknown))))
        raw = data.get("positions", [])
        if not isinstance(raw, (list, tuple)):
            raise ValueError("Control FBD layout positions must be an array.")
        positions: dict[tuple[str, str], tuple[float, float]] = {}
        for index, item in enumerate(raw):
            if not isinstance(item, Mapping) or set(item) != {"page_id", "node_id", "x", "y"}:
                raise ValueError(f"Control FBD layout position {index} has an invalid shape.")
            key = (_identity(item["page_id"], "page_id"), _identity(item["node_id"], "node_id"))
            if key in positions:
                raise ValueError(f"Duplicate Control FBD layout position: {key!r}.")
            positions[key] = (_coordinate(item["x"], "x"), _coordinate(item["y"], "y"))
        return cls(data.get("document_id"), positions)

    @classmethod
    def from_legacy_control_data(cls, control_data: Mapping[str, Any] | None) -> "ControlFBDLayout":
        if control_data is None:
            return cls()
        if not isinstance(control_data, Mapping):
            raise TypeError("Legacy Control configuration must be an object.")
        document = control_data.get("fbd_document")
        if document is None:
            return cls()
        if not isinstance(document, Mapping):
            raise ValueError("Legacy Control FBD document must be an object.")
        document_id = _identity(document.get("document_id"), "document_id")
        pages = document.get("pages", [])
        if not isinstance(pages, (list, tuple)):
            raise ValueError("Legacy Control FBD pages must be an array.")
        positions: dict[tuple[str, str], tuple[float, float]] = {}
        for page in pages:
            if not isinstance(page, Mapping):
                raise ValueError("Legacy Control FBD page must be an object.")
            page_id = _identity(page.get("page_id"), "page_id")
            nodes = page.get("nodes", [])
            if not isinstance(nodes, (list, tuple)):
                raise ValueError("Legacy Control FBD nodes must be an array.")
            for node in nodes:
                if not isinstance(node, Mapping):
                    raise ValueError("Legacy Control FBD node must be an object.")
                node_id = _identity(node.get("node_id"), "node_id")
                positions[(page_id, node_id)] = (
                    _coordinate(node.get("x", 0.0), "legacy x"),
                    _coordinate(node.get("y", 0.0), "legacy y"),
                )
        return cls(document_id, positions)


__all__ = ["ControlFBDLayout", "FBD_LAYOUT_SCHEMA_VERSION"]
