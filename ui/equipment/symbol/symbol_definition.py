# ============================================================
# File: ui/equipment/symbol/symbol_definition.py
# GridForge V2 — Symbol Definition
# ============================================================
"""
Immutable logical definition of an SLD equipment symbol.

This module contains renderer-neutral symbol metadata only.

Architecture
------------
    SymbolDefinition
          │
          ▼
    SymbolRegistry
          │
          ▼
    SymbolFactory
          │
          ▼
      SymbolBase
          │
          ▼
       Renderer

The definition contains no Qt objects, graphics items, scene
state, or rendering behavior.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from types import MappingProxyType
from typing import Any, Mapping


@dataclass(frozen=True, slots=True)
class SymbolDefinition:
    """
    Immutable renderer-neutral definition of an SLD symbol.

    Parameters
    ----------
    symbol_id:
        Stable symbol-definition identity.

    display_name:
        Human-readable symbol name.

    width:
        Logical symbol width.

    height:
        Logical symbol height.

    terminal_anchors:
        Mapping from terminal name to local symbol coordinates.

    primitives:
        Renderer-neutral primitive descriptions.

    renderer_id:
        Identifier of the renderer responsible for drawing the
        symbol.
    """

    symbol_id: str
    display_name: str
    width: float
    height: float
    terminal_anchors: Mapping[str, tuple[float, float]]
    primitives: tuple[Mapping[str, Any], ...]
    renderer_id: str = "default"
    symbol_family_id: str = ""
    standard_id: str = "unspecified"
    variant_id: str = "default"
    standard_reference_id: str = ""
    review_status: str = "unreviewed"
    geometry_reviewed: bool = False
    terminal_anchors_reviewed: bool = False
    geometry_review_reference_id: str = ""
    terminal_anchor_review_reference_id: str = ""
    source_document_title: str = ""
    source_document_revision: str = ""
    source_use_status: str = "unverified"
    source_use_scope: str = "unverified"

    def __post_init__(self) -> None:
        """Validate and defensively freeze nested state."""

        if (
            not isinstance(self.symbol_id, str)
            or not self.symbol_id.strip()
        ):
            raise ValueError(
                "symbol_id must be a non-empty string."
            )

        if (
            not isinstance(self.display_name, str)
            or not self.display_name.strip()
        ):
            raise ValueError(
                "display_name must be a non-empty string."
            )

        if not isfinite(float(self.width)) or self.width <= 0:
            raise ValueError(
                "width must be finite and greater than zero."
            )

        if not isfinite(float(self.height)) or self.height <= 0:
            raise ValueError(
                "height must be finite and greater than zero."
            )

        if (
            not isinstance(self.renderer_id, str)
            or not self.renderer_id.strip()
        ):
            raise ValueError(
                "renderer_id must be a non-empty string."
            )

        if not isinstance(self.standard_reference_id, str):
            raise TypeError("standard_reference_id must be a string.")
        object.__setattr__(self, "standard_reference_id", self.standard_reference_id.strip())
        family_id = self.symbol_family_id or self.symbol_id
        for field_name, value in (("symbol_family_id", family_id), ("standard_id", self.standard_id), ("variant_id", self.variant_id)):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} must be a non-empty string.")
            object.__setattr__(self, field_name, value.strip().lower())

        review_status = self.review_status.strip().lower() if isinstance(self.review_status, str) else ""
        if review_status not in {"unreviewed", "in_review", "approved", "rejected"}:
            raise ValueError("review_status must be unreviewed, in_review, approved, or rejected.")
        if not isinstance(self.geometry_reviewed, bool) or not isinstance(self.terminal_anchors_reviewed, bool):
            raise TypeError("geometry_reviewed and terminal_anchors_reviewed must be booleans.")
        for field_name in ("geometry_review_reference_id", "terminal_anchor_review_reference_id"):
            value = getattr(self, field_name)
            if not isinstance(value, str):
                raise TypeError(f"{field_name} must be a string.")
            object.__setattr__(self, field_name, value.strip())
        for field_name in ("source_document_title", "source_document_revision"):
            value = getattr(self, field_name)
            if not isinstance(value, str):
                raise TypeError(f"{field_name} must be a string.")
            object.__setattr__(self, field_name, value.strip())
        source_use_status = self.source_use_status.strip().lower() if isinstance(self.source_use_status, str) else ""
        if source_use_status not in {"unverified", "licensed", "permission_granted", "public_domain", "prohibited"}:
            raise ValueError("source_use_status must be unverified, licensed, permission_granted, public_domain, or prohibited.")
        object.__setattr__(self, "source_use_status", source_use_status)
        source_use_scope = self.source_use_scope.strip().lower() if isinstance(self.source_use_scope, str) else ""
        if source_use_scope not in {
            "unverified",
            "reference_only",
            "internal_use",
            "equipment_application",
            "software_distribution",
            "public_domain",
            "prohibited",
        }:
            raise ValueError(
                "source_use_scope must be unverified, reference_only, internal_use, "
                "equipment_application, software_distribution, public_domain, or prohibited."
            )
        object.__setattr__(self, "source_use_scope", source_use_scope)
        if review_status == "approved" and (
            not self.standard_reference_id
            or self.standard_id.strip().lower() == "unspecified"
            or not self.geometry_reviewed
            or not self.terminal_anchors_reviewed
            or not self.geometry_review_reference_id
            or not self.terminal_anchor_review_reference_id
            or not self.source_document_title
            or not self.source_document_revision
            or self.source_use_status not in {"licensed", "permission_granted", "public_domain"}
            or self.source_use_scope not in {"software_distribution", "public_domain"}
            or (self.source_use_scope == "public_domain" and self.source_use_status != "public_domain")
        ):
            raise ValueError("Approved symbols require a specific standard reference and reviewed geometry and terminal anchors.")
        object.__setattr__(self, "review_status", review_status)

        # ----------------------------------------------------
        # Terminal anchors
        # ----------------------------------------------------

        anchors: dict[str, tuple[float, float]] = {}

        for name, position in dict(
            self.terminal_anchors
        ).items():

            if (
                not isinstance(name, str)
                or not name.strip()
            ):
                raise ValueError(
                    "terminal anchor names must be "
                    "non-empty strings."
                )

            if not isinstance(position, (tuple, list)):
                raise TypeError(
                    "terminal anchor positions must be "
                    "two-element sequences."
                )

            if len(position) != 2:
                raise ValueError(
                    "terminal anchor positions must contain "
                    "exactly two values."
                )

            anchor_x = float(position[0])
            anchor_y = float(position[1])
            if not isfinite(anchor_x) or not isfinite(anchor_y):
                raise ValueError(
                    f"terminal anchor {name!r} coordinates must be finite."
                )
            anchors[name] = (anchor_x, anchor_y)

        # ----------------------------------------------------
        # Renderer-neutral primitives
        # ----------------------------------------------------

        frozen_primitives: list[Mapping[str, Any]] = []

        for primitive in self.primitives:

            if not isinstance(primitive, Mapping):
                raise TypeError(
                    "each primitive must be a mapping."
                )

            primitive_copy = dict(primitive)
            for key, value in primitive_copy.items():
                # Renderer-neutral geometry values must be finite before
                # they can reach QPainter or terminal/snap calculations.
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    if not isfinite(float(value)):
                        raise ValueError(
                            f"primitive {key!r} numeric value must be finite."
                        )
            frozen_primitives.append(
                MappingProxyType(primitive_copy)
            )

        object.__setattr__(
            self,
            "terminal_anchors",
            MappingProxyType(anchors),
        )

        object.__setattr__(
            self,
            "primitives",
            tuple(frozen_primitives),
        )

    @property
    def local_bounds(self) -> tuple[float, float, float, float]:
        """Return one conservative local rectangle for paint, hit and indexing.

        The declared width/height are the logical design frame, not a
        guarantee that primitive strokes stop at its edge. Union that frame
        with every supported primitive's paint extent and the committed
        renderer's line-hit envelope. Preview, committed graphics, palette
        fitting and scene collision/index bounds can therefore share one
        catalogue-owned coordinate contract.
        """
        left = -float(self.width) / 2.0
        top = -float(self.height) / 2.0
        right = float(self.width) / 2.0
        bottom = float(self.height) / 2.0
        found_geometry = False

        for index, primitive in enumerate(self.primitives):
            kind = primitive.get("kind")
            if kind not in {"line", "rect", "circle", "text"}:
                continue

            def number(field: str) -> float:
                value = primitive.get(field)
                if isinstance(value, bool):
                    raise TypeError(
                        f"Symbol {self.symbol_id!r} primitive {index} field {field!r} must be numeric."
                    )
                try:
                    result = float(value)
                except (TypeError, ValueError, OverflowError) as exc:
                    raise TypeError(
                        f"Symbol {self.symbol_id!r} primitive {index} field {field!r} must be numeric."
                    ) from exc
                if not isfinite(result):
                    raise ValueError(
                        f"Symbol {self.symbol_id!r} primitive {index} field {field!r} must be finite."
                    )
                return result

            if kind == "line":
                x_values = (number("x1"), number("x2"))
                y_values = (number("y1"), number("y2"))
                stroke_width = number("stroke_width") if "stroke_width" in primitive else 1.8
                if stroke_width <= 0.0:
                    raise ValueError(
                        f"Symbol {self.symbol_id!r} primitive {index} stroke_width must be positive."
                    )
                # Match EquipmentItem's QPainterPathStroker selection width
                # and include a half-pixel antialias allowance.
                margin = max(4.0, stroke_width + 2.0) / 2.0 + 0.5
            elif kind == "rect":
                x = number("x")
                y = number("y")
                width = number("width")
                height = number("height")
                x_values = (x, x + width)
                y_values = (y, y + height)
                margin = 1.8 / 2.0 + 0.5
            elif kind == "circle":
                cx = number("cx")
                cy = number("cy")
                radius = number("r")
                x_values = (cx - radius, cx + radius)
                y_values = (cy - radius, cy + radius)
                margin = 1.8 / 2.0 + 0.5
            else:
                x = number("x")
                y = number("y")
                width = number("width")
                height = number("height")
                x_values = (x, x + width)
                y_values = (y, y + height)
                margin = 1.8 / 2.0 + 0.5

            if kind in {"rect", "circle"} and (
                (kind == "rect" and (width <= 0.0 or height <= 0.0))
                or (kind == "circle" and radius <= 0.0)
            ):
                raise ValueError(
                    f"Symbol {self.symbol_id!r} primitive {index} dimensions must be positive."
                )
            if kind == "text" and (width <= 0.0 or height <= 0.0):
                raise ValueError(
                    f"Symbol {self.symbol_id!r} primitive {index} text bounds must be positive."
                )

            left = min(left, min(x_values) - margin)
            top = min(top, min(y_values) - margin)
            right = max(right, max(x_values) + margin)
            bottom = max(bottom, max(y_values) + margin)
            found_geometry = True

        if not found_geometry:
            # Retain the committed renderer's historical empty-symbol safety
            # inset while giving preview and committed items identical bounds.
            left -= 2.0
            top -= 2.0
            right += 2.0
            bottom += 2.0

        return (left, top, right - left, bottom - top)

    # ========================================================
    # TERMINALS
    # ========================================================

    def has_terminal_anchor(
        self,
        terminal_name: str,
    ) -> bool:
        """Return whether an anchor exists for a terminal."""

        return terminal_name in self.terminal_anchors

    # --------------------------------------------------------

    def get_terminal_anchor(
        self,
        terminal_name: str,
    ) -> tuple[float, float]:
        """Return the local position of a terminal anchor."""

        try:
            return self.terminal_anchors[
                terminal_name
            ]
        except KeyError as exc:
            raise KeyError(
                f"Unknown terminal anchor: "
                f"{terminal_name!r}"
            ) from exc

    # ========================================================
    # SERIALIZATION
    # ========================================================

    def to_dict(self) -> dict[str, Any]:
        """
        Serialize to ordinary mutable Python structures.

        MappingProxyType is deliberately removed from the
        serialized representation.
        """

        return {
            "symbol_id": self.symbol_id,
            "display_name": self.display_name,
            "width": self.width,
            "height": self.height,
            "terminal_anchors": {
                name: tuple(position)
                for name, position
                in self.terminal_anchors.items()
            },
            "primitives": [
                dict(primitive)
                for primitive in self.primitives
            ],
            "renderer_id": self.renderer_id,
            "symbol_family_id": self.symbol_family_id,
            "standard_id": self.standard_id,
            "variant_id": self.variant_id,
            "standard_reference_id": self.standard_reference_id,
            "review_status": self.review_status,
            "geometry_reviewed": self.geometry_reviewed,
            "terminal_anchors_reviewed": self.terminal_anchors_reviewed,
            "geometry_review_reference_id": self.geometry_review_reference_id,
            "terminal_anchor_review_reference_id": self.terminal_anchor_review_reference_id,
            "source_document_title": self.source_document_title,
            "source_document_revision": self.source_document_revision,
            "source_use_status": self.source_use_status,
            "source_use_scope": self.source_use_scope,
        }

    # --------------------------------------------------------

    @classmethod
    def from_dict(
        cls,
        data: Mapping[str, Any],
    ) -> "SymbolDefinition":
        """
        Construct a SymbolDefinition from serialized data.
        """

        if not isinstance(data, Mapping):
            raise TypeError(
                "data must be a mapping."
            )

        return cls(
            symbol_id=data["symbol_id"],
            display_name=data["display_name"],
            width=float(data["width"]),
            height=float(data["height"]),
            terminal_anchors=data.get(
                "terminal_anchors",
                {},
            ),
            primitives=tuple(
                data.get(
                    "primitives",
                    (),
                )
            ),
            renderer_id=data.get(
                "renderer_id",
                "default",
            ),
            symbol_family_id=data.get("symbol_family_id", data["symbol_id"]),
            standard_id=data.get("standard_id", "unspecified"),
            variant_id=data.get("variant_id", "default"),
            standard_reference_id=data.get("standard_reference_id", ""),
            review_status=data.get("review_status", "unreviewed"),
            geometry_reviewed=data.get("geometry_reviewed", False),
            terminal_anchors_reviewed=data.get("terminal_anchors_reviewed", False),
            geometry_review_reference_id=data.get("geometry_review_reference_id", ""),
            terminal_anchor_review_reference_id=data.get("terminal_anchor_review_reference_id", ""),
            source_document_title=data.get("source_document_title", ""),
            source_document_revision=data.get("source_document_revision", ""),
            source_use_status=data.get("source_use_status", "unverified"),
            source_use_scope=data.get("source_use_scope", "unverified"),
        )


__all__ = [
    "SymbolDefinition",
]
