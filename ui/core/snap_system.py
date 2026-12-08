# ============================================================
# File: ui/core/snap_system.py
# GridForge V2 — Central Snap System
# Author: Subhendu Mishra
# ============================================================
"""
Centralized spatial snapping service for the GridForge UI.

Coordinate contract
-------------------
SnapSystem operates exclusively in SCENE coordinates.

    VIEWPORT
        │
        ▼
    CoordinateSystem
        │
        ▼
      SCENE
        │
        ▼
    SnapSystem
        │
        ├── GridSystem
        │
        └── scene snap candidates
        │
        ▼
    SnapResult
        │
        ▼
       Tool

Responsibilities
----------------
SnapSystem:

    - resolves grid snap candidates;
    - resolves object snap candidates;
    - applies snap tolerance;
    - applies snap priority;
    - selects a deterministic winning candidate;
    - exposes snap configuration;
    - provides diagnostic state.

SnapSystem does NOT:

    - convert viewport coordinates;
    - own CoordinateSystem;
    - own GridSystem;
    - own QGraphicsScene;
    - create graphics items;
    - own tools;
    - manage selection;
    - perform navigation;
    - modify Core state;
    - perform electrical calculations.

Ownership
---------
SnapSystem is a service owned by the UI composition layer.

The supplied GridSystem and scene are references only.

Qt boundary
-----------
All Qt dependencies must be imported through:

    ui.core.qt

No direct PySide6/PyQt imports are permitted.

Object snap contract
--------------------
A scene item may expose object snap points through either:

    snap_points()
    get_snap_points()

Each returned candidate must be either:

    QPointF-compatible

or:

    {
        "position": QPointF-compatible,
        "object_id": optional identifier,
    }

The returned position must already be in SCENE coordinates.

Snap priority
-------------
Higher priority wins.

When priorities are equal:

    1. smaller distance wins;
    2. earlier candidate order wins.

Candidate order is the deterministic discovery order supplied
by the scene and by each item's snap-point iterable.

Numerical policy
----------------
All snap coordinates and tolerance values must be finite.

Snap tolerance is measured exclusively in SCENE coordinates.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import hypot, isfinite
from typing import Any, Optional

from ui.core.qt import QPointF
from ui.items.bus_item import BusItem
from ui.items.equipment_item import EquipmentItem


# ============================================================
# SNAP TYPES
# ============================================================


class SnapType(str, Enum):
    """
    Classification of a resolved snap.
    """

    NONE = "none"
    GRID = "grid"
    OBJECT = "object"

class SnapIntent(str, Enum):
    """Explicit presentation intent controlling snap candidate policy."""

    PLACE = "place"
    MOVE = "move"
    WIRE_START = "wire_start"
    WIRE_TARGET = "wire_target"
    ROUTE_EDIT = "route_edit"


# ============================================================
# SNAP RESULT
# ============================================================


@dataclass(frozen=True)
class SnapResult:
    """
    Immutable result of a snapping operation.

    Parameters
    ----------
    position:
        Final scene-space position.

    snap_type:
        Type of snap selected.

    object_id:
        Identifier associated with an object snap, if available.

    source:
        Source object associated with an object snap, if available.

    distance:
        Scene-space distance between the requested position and
        the selected snap position.
    """

    position: QPointF
    snap_type: SnapType = SnapType.NONE
    object_id: Any = None
    source: Any = None
    terminal_id: Any = None
    terminal_name: Any = None
    bus_id: Any = None
    attachment_id: Any = None
    draft_id: Any = None
    draft_terminal_role: Any = None
    draft_equipment_type: Any = None
    distance: float = 0.0

    @property
    def snapped(self) -> bool:
        """
        Return True when an actual snap target was selected.
        """

        return self.snap_type is not SnapType.NONE

    @property
    def is_snapped(self) -> bool:
        """
        Compatibility alias for snapped.
        """

        return self.snapped


# ============================================================
# SNAP SYSTEM
# ============================================================


class SnapSystem:
    """
    Central scene-space snapping service.

    SnapSystem has no dependency on application navigation,
    interaction state, or Core-domain objects.

    The optional controller reference is retained only for
    compatibility with existing UI composition code. It is not
    used for snapping decisions and is never mutated.
    """

    # ========================================================
    # DEFAULT CONFIGURATION
    # ========================================================

    DEFAULT_TOLERANCE = 10.0

    DEFAULT_GRID_ENABLED = True
    DEFAULT_OBJECT_ENABLED = True

    DEFAULT_OBJECT_PRIORITY = 100
    DEFAULT_GRID_PRIORITY = 50

    # ========================================================
    # INITIALIZATION
    # ========================================================

    def __init__(
        self,
        controller: Any = None,
        *,
        grid_system: Any = None,
        scene: Any = None,
        tolerance: float = DEFAULT_TOLERANCE,
    ) -> None:
        """
        Initialize the SnapSystem.

        ``controller`` is retained only for compatibility with
        existing UI composition code. SnapSystem does not use it
        for snapping decisions and never mutates it.
        """

        self._validate_tolerance(
            tolerance
        )

        if grid_system is not None:
            self._validate_grid_system(
                grid_system
            )

        if scene is not None:
            self._validate_scene(
                scene
            )

        self.controller = controller

        self.grid_system = grid_system
        self.scene = scene

        self.tolerance = float(
            tolerance
        )

        self.grid_enabled = (
            self.DEFAULT_GRID_ENABLED
        )

        self.object_enabled = (
            self.DEFAULT_OBJECT_ENABLED
        )

        self.object_priority = (
            self.DEFAULT_OBJECT_PRIORITY
        )

        self.grid_priority = (
            self.DEFAULT_GRID_PRIORITY
        )

        # Canonical presentation candidate registry. The active SLD renderer
        # registers realized electrical graphics here; snapping never invents
        # candidates from unrelated scene geometry.
        self._registered_items: dict[int, Any] = {}
        self._movement_callbacks: dict[int, tuple[Any, Any]] = {}
        self._last_result: SnapResult | None = None

        self._disposed = False

    # ========================================================
    # CONFIGURATION
    # ========================================================

    def set_tolerance(
        self,
        tolerance: float,
    ) -> None:
        """
        Set the maximum scene-space snap distance.
        """

        self._ensure_active()

        self._validate_tolerance(
            tolerance
        )

        self.tolerance = float(
            tolerance
        )

    # --------------------------------------------------------

    def set_grid_enabled(
        self,
        enabled: bool,
    ) -> None:
        """
        Enable or disable grid snapping.
        """

        self._ensure_active()

        self._validate_bool(
            enabled,
            "enabled",
        )

        self.grid_enabled = enabled

    # --------------------------------------------------------

    def set_object_enabled(
        self,
        enabled: bool,
    ) -> None:
        """
        Enable or disable object snapping.
        """

        self._ensure_active()

        self._validate_bool(
            enabled,
            "enabled",
        )

        self.object_enabled = enabled

    # --------------------------------------------------------

    def set_priorities(
        self,
        *,
        object_priority: int,
        grid_priority: int,
    ) -> None:
        """
        Configure relative snap priorities.

        Higher values win.
        """

        self._ensure_active()

        self._validate_priority(
            object_priority,
            "object_priority",
        )

        self._validate_priority(
            grid_priority,
            "grid_priority",
        )

        self.object_priority = (
            object_priority
        )

        self.grid_priority = (
            grid_priority
        )

    # ========================================================
    # GRID / SCENE REFERENCES
    # ========================================================

    def set_grid_system(
        self,
        grid_system: Any,
    ) -> None:
        """
        Attach or replace the GridSystem reference.

        Passing None disables grid snapping unless another
        grid source is subsequently attached.
        """

        self._ensure_active()

        if grid_system is not None:
            self._validate_grid_system(
                grid_system
            )

        self.grid_system = grid_system

    # --------------------------------------------------------

    def get_grid_system(
        self,
    ) -> Any:
        """
        Return the attached GridSystem.
        """

        return self.grid_system

    # --------------------------------------------------------

    def set_scene(
        self,
        scene: Any,
    ) -> None:
        """
        Attach or replace the scene used for object queries.

        SnapSystem does not take ownership of the scene.
        """

        self._ensure_active()

        if scene is not None:
            self._validate_scene(
                scene
            )
        if scene is not self.scene:
            self.clear_candidates()

        self.scene = scene

    # --------------------------------------------------------

    def get_scene(
        self,
    ) -> Any:
        """
        Return the configured scene.
        """

        return self.scene

    # ========================================================
    # CANONICAL PRESENTATION CANDIDATE REGISTRY
    # ========================================================

    def register_item(self, item: Any) -> None:
        """Register one realized electrical SLD item as a snap candidate source."""
        self._ensure_active()
        if item is None:
            raise ValueError("item must not be None")
        if self.scene is not None and callable(getattr(item, "scene", None)) and item.scene() is not self.scene:
            raise ValueError("Snap candidate item must belong to the active SLD scene.")
        if not isinstance(item, (BusItem, EquipmentItem)) and not bool(getattr(item, "is_draft_presentation", False)):
            raise TypeError("Only canonical BusItem, EquipmentItem, or draft presentation items may register snap candidates.")
        if not callable(getattr(item, "snap_points", None)):
            raise TypeError("Registered snap candidate item must expose snap_points().")
        item_key = id(item)
        if item_key in self._registered_items:
            self.refresh_item(item)
            return
        self._registered_items[item_key] = item
        movement_signal = getattr(item, "position_changed", None)
        if movement_signal is not None and callable(getattr(movement_signal, "connect", None)):
            callback = lambda *_args, _item=item: self.refresh_item(_item)
            movement_signal.connect(callback)
            self._movement_callbacks[item_key] = (movement_signal, callback)

    def unregister_item(self, item: Any) -> None:
        """Remove one realized item from the canonical snap candidate registry."""
        self._ensure_active()
        if item is None:
            return
        item_key = id(item)
        callback_entry = self._movement_callbacks.pop(item_key, None)
        if callback_entry is not None:
            signal, callback = callback_entry
            disconnect = getattr(signal, "disconnect", None)
            if callable(disconnect):
                try:
                    disconnect(callback)
                except (TypeError, RuntimeError):
                    pass
        self._registered_items.pop(item_key, None)

    def refresh_item(self, item: Any) -> None:
        """Refresh one registered item after graphical movement or geometry changes."""
        self._ensure_active()
        if item is None:
            return
        if id(item) not in self._registered_items:
            self.register_item(item)
            return
        if self.scene is not None and callable(getattr(item, "scene", None)) and item.scene() is not self.scene:
            self.unregister_item(item)
            return
        # Anchor positions are read from the item at snap time, so refresh
        # deliberately updates registration identity rather than copying stale
        # coordinates into a second geometry store.
        self._registered_items[id(item)] = item

    def clear_candidates(self) -> None:
        """Clear all presentation snap candidates without touching the scene."""
        self._ensure_active()
        for item in tuple(self._registered_items.values()):
            self.unregister_item(item)
        self._movement_callbacks.clear()

    @property
    def registered_items(self) -> tuple[Any, ...]:
        """Return the current canonical presentation candidate sources."""
        return tuple(self._registered_items.values())

    # ========================================================
    # MAIN SNAP API
    # ========================================================

    def snap(
        self,
        scene_pos: Any,
        *,
        allow_grid: Optional[bool] = None,
        allow_object: Optional[bool] = None,
        intent: SnapIntent | str | None = None,
    ) -> SnapResult:
        """
        Resolve the best snap candidate for a scene position.

        Resolution is governed by:

            1. priority;
            2. distance;
            3. candidate discovery order.

        No candidate is selected outside the configured
        scene-space tolerance.
        """

        self._ensure_active()

        self._validate_point(
            scene_pos,
            "scene_pos",
        )

        if intent is None:
            resolved_intent = None
        elif isinstance(intent, SnapIntent):
            # Preserve enum identity; str(enum_member) is not its value.
            resolved_intent = intent
        elif isinstance(intent, str):
            normalized_intent = intent.strip()
            try:
                # Accept either the declared enum value or its member name.
                resolved_intent = SnapIntent(normalized_intent.lower())
            except ValueError:
                try:
                    resolved_intent = SnapIntent[normalized_intent.upper()]
                except KeyError as exc:
                    raise ValueError(
                        f"Unsupported snap intent: {intent!r}."
                    ) from exc
        else:
            raise TypeError(
                "intent must be a SnapIntent, a supported string, or None."
            )
        use_grid = self._resolve_bool_override(
            allow_grid,
            self.grid_enabled,
            "allow_grid",
        )
        use_object = self._resolve_bool_override(
            allow_object,
            self.object_enabled,
            "allow_object",
        )
        if resolved_intent in {SnapIntent.WIRE_START, SnapIntent.WIRE_TARGET}:
            use_grid = False
            use_object = True
        elif resolved_intent is SnapIntent.ROUTE_EDIT:
            use_grid = False
            use_object = True

        candidates: list[
            tuple[int, float, int, SnapResult]
        ] = []

        order = 0

        if use_object:
            object_result = (
                self._find_object_snap(
                    scene_pos
                )
            )

            if object_result is not None:
                candidates.append(
                    (
                        self.object_priority,
                        object_result.distance,
                        order,
                        object_result,
                    )
                )

                order += 1

        if use_grid:
            grid_result = (
                self._find_grid_snap(
                    scene_pos
                )
            )

            if grid_result is not None:
                candidates.append(
                    (
                        self.grid_priority,
                        grid_result.distance,
                        order,
                        grid_result,
                    )
                )

        if not candidates:
            result = self._none_result(scene_pos)
            self._last_result = result
            return result

        candidates.sort(
            key=lambda candidate: (
                -candidate[0],
                candidate[1],
                candidate[2],
            )
        )

        result = candidates[0][3]
        self._last_result = result
        return result

    # --------------------------------------------------------

    def snap_equipment_terminal(
        self,
        scene_pos: Any,
        *,
        equipment_id: str,
        terminal_role: str,
        terminal_id: str | None = None,
        object_tolerance: float | None = None,
    ) -> SnapResult | None:
        """Resolve one explicitly selected equipment terminal without nearest-point reselection.

        The canonical endpoint key is equipment_id + terminal_role. The
        presentation terminal_id, when supplied, is an additional consistency
        check only; it is never promoted into electrical endpoint identity.
        """
        self._ensure_active()
        self._validate_point(scene_pos, "scene_pos")
        if not isinstance(equipment_id, str) or not equipment_id.strip():
            raise ValueError("equipment_id must be a non-empty string.")
        if not isinstance(terminal_role, str) or not terminal_role.strip():
            raise ValueError("terminal_role must be a non-empty string.")
        if terminal_id is not None and (
            not isinstance(terminal_id, str) or not terminal_id.strip()
        ):
            raise ValueError("terminal_id must be a non-empty string when supplied.")

        tolerance = self.tolerance if object_tolerance is None else float(object_tolerance)
        self._validate_tolerance(tolerance)
        matches: list[tuple[Any, Any, str | None, str]] = []
        for item in tuple(self._registered_items.values()):
            if not isinstance(item, EquipmentItem):
                continue
            if str(getattr(item, "object_id", "")) != equipment_id:
                continue
            if not self._is_attached_to_active_scene(item):
                self.unregister_item(item)
                continue
            if not self._is_effectively_visible(item):
                continue
            for candidate in self._get_item_snap_points(item):
                (
                    position, object_id, candidate_terminal_id, candidate_role,
                    _bus_id, _attachment_id, _draft_id, _draft_role,
                    _draft_equipment_type,
                ) = self._normalize_candidate(candidate, item)
                if str(object_id) != equipment_id or str(candidate_role) != terminal_role:
                    continue
                matches.append((item, position, candidate_terminal_id, candidate_role))

        # Missing or duplicate canonical terminal declarations are not
        # resolved by registration order or presentation terminal IDs.
        if len(matches) != 1:
            return None
        item, position, candidate_terminal_id, candidate_role = matches[0]
        if terminal_id is not None and str(candidate_terminal_id) != terminal_id:
            return None
        distance = self._distance(scene_pos, position)
        if distance > tolerance:
            return None
        return SnapResult(
            position=QPointF(float(position.x()), float(position.y())),
            snap_type=SnapType.OBJECT,
            object_id=equipment_id,
            source=item,
            terminal_id=candidate_terminal_id,
            terminal_name=candidate_role,
            distance=distance,
        )


    def snap_draft_terminal(
        self,
        scene_pos: Any,
        *,
        draft_id: str,
        equipment_type: str,
        terminal_role: str,
        terminal_id: str | None = None,
        object_tolerance: float | None = None,
    ) -> SnapResult | None:
        """Resolve one exact terminal on an uncommitted DraftNetwork presentation."""
        self._ensure_active()
        self._validate_point(scene_pos, "scene_pos")
        for value, name in ((draft_id, "draft_id"), (equipment_type, "equipment_type"), (terminal_role, "terminal_role")):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string.")
        if terminal_id is not None and (not isinstance(terminal_id, str) or not terminal_id.strip()):
            raise ValueError("terminal_id must be non-empty when supplied.")
        tolerance = self.tolerance if object_tolerance is None else float(object_tolerance)
        self._validate_tolerance(tolerance)
        matches = []
        for item in tuple(self._registered_items.values()):
            if not bool(getattr(item, "is_draft_presentation", False)):
                continue
            if str(getattr(item, "object_id", "")) != draft_id:
                continue
            if str(getattr(item, "_element_type", "")).strip().lower() != equipment_type.strip().lower():
                continue
            if not self._is_attached_to_active_scene(item):
                self.unregister_item(item)
                continue
            if not self._is_effectively_visible(item):
                continue
            for candidate in self._get_item_snap_points(item):
                normalized = self._normalize_candidate(candidate, item)
                position, object_id, candidate_id, candidate_role, _bus_id, _attachment_id, candidate_draft, draft_role, draft_type = normalized
                if (
                    str(object_id) != draft_id
                    or str(candidate_draft) != draft_id
                    or str(candidate_role) != terminal_role
                    or str(draft_role) != terminal_role
                    or str(draft_type).strip().lower() != equipment_type.strip().lower()
                ):
                    continue
                if terminal_id is not None and str(candidate_id) != terminal_id:
                    continue
                matches.append((item, position, candidate_id, candidate_role))
        if len(matches) != 1:
            return None
        item, position, candidate_id, candidate_role = matches[0]
        distance = self._distance(scene_pos, position)
        if distance > tolerance:
            return None
        return SnapResult(
            position=QPointF(float(position.x()), float(position.y())),
            snap_type=SnapType.OBJECT,
            object_id=draft_id,
            source=item,
            terminal_id=candidate_id,
            terminal_name=candidate_role,
            draft_id=draft_id,
            draft_terminal_role=candidate_role,
            draft_equipment_type=equipment_type.strip().lower(),
            distance=distance,
        )


    def snap_draft_bus_attachment(
        self,
        scene_pos: Any,
        *,
        draft_id: str,
        attachment_id: str,
        object_tolerance: float | None = None,
    ) -> SnapResult | None:
        """Resolve one exact attachment on an uncommitted DraftNetwork Bus."""
        self._ensure_active()
        self._validate_point(scene_pos, "scene_pos")
        for value, name in ((draft_id, "draft_id"), (attachment_id, "attachment_id")):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string.")
        tolerance = self.tolerance if object_tolerance is None else float(object_tolerance)
        self._validate_tolerance(tolerance)
        matches = []
        for item in tuple(self._registered_items.values()):
            if not bool(getattr(item, "is_draft_presentation", False)):
                continue
            if str(getattr(item, "object_id", "")) != draft_id:
                continue
            if str(getattr(item, "_element_type", "")).strip().lower() != "bus":
                continue
            if not self._is_attached_to_active_scene(item):
                self.unregister_item(item)
                continue
            if not self._is_effectively_visible(item):
                continue
            for candidate in self._get_item_snap_points(item):
                normalized = self._normalize_candidate(candidate, item)
                position, object_id, _terminal_id, _terminal_name, bus_id, candidate_attachment, candidate_draft, _draft_role, draft_type = normalized
                if (
                    str(object_id) == draft_id
                    and str(bus_id) == draft_id
                    and str(candidate_draft) == draft_id
                    and str(candidate_attachment) == attachment_id
                    and str(draft_type).strip().lower() == "bus"
                ):
                    matches.append((item, position, candidate_attachment))
        if len(matches) != 1:
            return None
        item, position, candidate_attachment = matches[0]
        distance = self._distance(scene_pos, position)
        if distance > tolerance:
            return None
        return SnapResult(
            position=QPointF(float(position.x()), float(position.y())),
            snap_type=SnapType.OBJECT,
            object_id=draft_id,
            source=item,
            bus_id=draft_id,
            attachment_id=candidate_attachment,
            draft_id=draft_id,
            draft_equipment_type="bus",
            distance=distance,
        )

    # ========================================================
    # MAIN SNAP API
    # ========================================================


    def snap_endpoint(
        self,
        scene_pos: Any,
    ) -> SnapResult:
        """Resolve only an electrical object endpoint; grid is never eligible."""
        self._ensure_active()
        self._validate_point(scene_pos, "scene_pos")
        if not self.object_enabled:
            result = self._none_result(scene_pos)
            self._last_result = result
            return result
        result = self._find_object_snap(scene_pos)
        if result is None:
            result = self._none_result(scene_pos)
        self._last_result = result
        return result

    def snap_point(
        self,
        scene_pos: Any,
        **kwargs: Any,
    ) -> QPointF:
        """
        Return only the resolved scene-space position.
        """

        return self.snap(
            scene_pos,
            **kwargs,
        ).position

    def snap_grid_point(self, scene_pos: Any) -> Optional[QPointF]:
        """Align a scene-space translation to the grid without cursor tolerance.

        This explicit operation is for group translation and other placement
        intents that require deterministic grid alignment regardless of how
        far the pointer is from the nearest grid intersection. It remains
        governed by SnapSystem's grid-enabled setting and GridSystem reference.
        """
        self._ensure_active()
        self._validate_point(scene_pos, "scene_pos")
        if not self.grid_enabled or self.grid_system is None:
            return None
        snap_point = getattr(self.grid_system, "snap_point", None)
        if not callable(snap_point):
            raise TypeError("grid_system must provide snap_point().")
        result = snap_point(scene_pos)
        if result is None:
            return None
        self._validate_point(result, "grid snap result")
        return QPointF(float(result.x()), float(result.y()))

    # ========================================================
    # GRID SNAP
    # ========================================================

    def _find_grid_snap(
        self,
        scene_pos: Any,
    ) -> Optional[SnapResult]:
        """
        Resolve the GridSystem candidate.
        """

        if self.grid_system is None:
            return None

        snap_point = getattr(
            self.grid_system,
            "snap_point",
            None,
        )

        if not callable(
            snap_point
        ):
            raise TypeError(
                "grid_system must provide snap_point()."
            )

        result = snap_point(
            scene_pos
        )

        if result is None:
            return None

        self._validate_point(
            result,
            "grid snap result",
        )

        distance = self._distance(
            scene_pos,
            result,
        )

        if distance > self.tolerance:
            return None

        return SnapResult(
            position=QPointF(
                float(result.x()),
                float(result.y()),
            ),
            snap_type=SnapType.GRID,
            distance=distance,
        )

    # ========================================================
    # OBJECT SNAP
    # ========================================================

    def _find_object_snap(
        self,
        scene_pos: Any,
    ) -> Optional[SnapResult]:
        """
        Find the nearest valid object snap candidate.

        Candidate order is explicitly preserved so equal-distance
        candidates resolve deterministically.
        """

        if self.scene is None:
            return None

        best: Optional[tuple[float, int, SnapResult]] = None
        # Equal-distance candidates with different electrical endpoint
        # identities are ambiguous. Never let discovery order silently pick
        # a terminal/Bus attachment at a geometric midpoint.
        ambiguous_best = False
        candidate_order = 0

        # The renderer-owned registry is the sole electrical snap discovery
        # path. This keeps snapping bound to the same active SLD scene that
        # realizes the equipment and prevents hidden/duplicate snap objects.
        for item in tuple(self._registered_items.values()):
            if callable(getattr(item, "scene", None)) and item.scene() is not self.scene:
                continue
            candidates = (
                self._get_item_snap_points(
                    item
                )
            )

            for candidate in candidates:
                position, object_id, terminal_id, terminal_name, bus_id, attachment_id, draft_id, draft_terminal_role, draft_equipment_type = self._normalize_candidate(candidate, item)

                distance = self._distance(
                    scene_pos,
                    position,
                )

                if distance <= self.tolerance:
                    result = SnapResult(
                        position=QPointF(
                            float(position.x()),
                            float(position.y()),
                        ),
                        snap_type=SnapType.OBJECT,
                        object_id=object_id,
                        source=item,
                        terminal_id=terminal_id,
                        terminal_name=terminal_name,
                        bus_id=bus_id,
                        attachment_id=attachment_id,
                        draft_id=draft_id,
                        draft_terminal_role=draft_terminal_role,
                        draft_equipment_type=draft_equipment_type,
                        distance=distance,
                    )

                    candidate_key = (
                        distance,
                        candidate_order,
                    )

                    if best is None or distance < best[0] - 1e-9:
                        best = (distance, candidate_order, result)
                        ambiguous_best = False
                    elif abs(distance - best[0]) <= 1e-9:
                        previous = best[2]
                        same_endpoint = (
                            str(previous.object_id) == str(result.object_id)
                            and str(previous.terminal_id) == str(result.terminal_id)
                            and str(previous.terminal_name) == str(result.terminal_name)
                            and str(previous.bus_id) == str(result.bus_id)
                            and str(previous.attachment_id) == str(result.attachment_id)
                            and str(previous.draft_id) == str(result.draft_id)
                            and str(previous.draft_terminal_role) == str(result.draft_terminal_role)
                        )
                        if not same_endpoint:
                            ambiguous_best = True

                candidate_order += 1

        if best is None or ambiguous_best:
            return None

        return best[2]

    # --------------------------------------------------------

    @staticmethod
    def _get_item_snap_points(
        item: Any,
    ) -> tuple[Any, ...]:
        """
        Obtain snap candidates from one graphics item.

        The first supported contract is authoritative.
        """

        for method_name in (
            "snap_points",
            "get_snap_points",
        ):
            method = getattr(
                item,
                method_name,
                None,
            )

            if not callable(
                method
            ):
                continue

            result = method()

            if result is None:
                return ()

            try:
                return tuple(result)
            except TypeError as exc:
                raise TypeError(
                    f"{method_name}() must return an iterable."
                ) from exc

        return ()

    # --------------------------------------------------------

    @staticmethod
    def _normalize_candidate(
        candidate: Any,
        item: Any,
    ) -> tuple[Any, Any, Any, Any, Any, Any, Any, Any, Any]:
        """
        Normalize one object snap candidate.

        A malformed candidate is rejected explicitly rather than
        silently ignored.

        Candidate coordinates must already be in SCENE space.
        """

        object_id = getattr(item, "object_id", None)
        terminal_id = None
        terminal_name = None
        bus_id = None
        attachment_id = None
        draft_id = None
        draft_terminal_role = None
        draft_equipment_type = None

        if isinstance(candidate, dict):
            if "position" not in candidate:
                raise TypeError(
                    "Object snap candidate dictionary "
                    "must contain 'position'."
                )

            position = candidate["position"]
            object_id = candidate.get("object_id", object_id)
            terminal_id = candidate.get("terminal_id")
            terminal_name = candidate.get("terminal_name")
            bus_id = candidate.get("bus_id")
            attachment_id = candidate.get("attachment_id")
            draft_id = candidate.get("draft_id")
            draft_terminal_role = candidate.get("draft_terminal_role")
            draft_equipment_type = candidate.get("draft_equipment_type")
        else:
            position = candidate

        SnapSystem._validate_point(
            position,
            "object snap candidate position",
        )

        # Electrical object snapping is intentionally restricted to the two
        # canonical presentation target kinds. A graphics item cannot become
        # an electrical endpoint merely by exposing arbitrary geometry.
        if isinstance(item, BusItem):
            source_bus_id = getattr(item, "object_id", None)
            if terminal_id is not None or terminal_name is not None:
                raise ValueError("Bus snap candidates must not expose terminal identity.")
            if (
                object_id is None
                or bus_id is None
                or not isinstance(attachment_id, str)
                or not attachment_id.strip()
            ):
                raise ValueError("Bus snap candidates require bus_id and attachment_id.")
            if str(object_id) != str(source_bus_id) or str(bus_id) != str(source_bus_id):
                raise ValueError(
                    "Bus snap candidate identity must match its registered BusItem."
                )
        elif isinstance(item, EquipmentItem):
            if object_id is None or str(object_id) != str(getattr(item, "object_id", None)):
                raise ValueError(
                    "Equipment snap candidate identity must match its registered EquipmentItem."
                )
            if terminal_id is None or terminal_name is None:
                raise ValueError(
                    "Equipment snap candidates require terminal_id and terminal_name."
                )
        elif bool(getattr(item, "is_draft_presentation", False)):
            source_draft_id = getattr(item, "object_id", None)
            source_equipment_type = str(getattr(item, "_element_type", "")).strip().lower()
            if not isinstance(draft_id, str) or not draft_id.strip():
                raise ValueError("Draft snap candidates require a stable draft_id.")
            if not isinstance(draft_equipment_type, str) or not draft_equipment_type.strip():
                raise ValueError("Draft snap candidates require draft_equipment_type.")
            normalized_draft_type = draft_equipment_type.strip().lower()
            if (
                object_id is None
                or str(object_id) != draft_id
                or str(source_draft_id) != draft_id
            ):
                raise ValueError(
                    "Draft snap candidate object_id and draft_id must match its source item."
                )
            if not source_equipment_type or source_equipment_type != normalized_draft_type:
                raise ValueError(
                    "Draft snap candidate equipment type must match its source item."
                )
            if normalized_draft_type == "bus":
                # Draft Bus attachment points are Bus endpoints, not terminal
                # roles. Keep this contract aligned with SymbolPreviewItem and
                # WireTool._authoring_endpoint instead of forcing a fake role.
                if (
                    bus_id is None
                    or str(bus_id) != draft_id
                    or not isinstance(attachment_id, str)
                    or not attachment_id.strip()
                ):
                    raise ValueError(
                        "Draft Bus snap candidates require matching draft_id, "
                        "bus_id, and attachment_id."
                    )
                if terminal_id is not None or terminal_name is not None or draft_terminal_role is not None:
                    raise ValueError("Draft Bus snap candidates must not expose terminal identity.")
            else:
                if not isinstance(terminal_id, str) or not terminal_id.strip():
                    raise ValueError("Draft equipment snap candidates require a stable terminal_id.")
                if not isinstance(terminal_name, str) or not terminal_name.strip():
                    raise ValueError("Draft equipment snap candidates require terminal_name.")
                if (
                    not isinstance(draft_terminal_role, str)
                    or not draft_terminal_role.strip()
                    or draft_terminal_role != terminal_name
                ):
                    raise ValueError(
                        "Draft terminal role must match the candidate terminal_name."
                    )
                source_terminal_names = tuple(
                    str(role) for role in getattr(item, "_terminal_names", ())
                )
                expected_terminal_id = f"{draft_id}:{terminal_name}"
                if terminal_name not in source_terminal_names or terminal_id != expected_terminal_id:
                    raise ValueError(
                        "Draft terminal identity must match a terminal declared by its source preview item."
                    )
        else:
            raise ValueError("Unsupported electrical snap target.")

        return position, object_id, terminal_id, terminal_name, bus_id, attachment_id, draft_id, draft_terminal_role, draft_equipment_type

    # ========================================================
    # DIRECT OBJECT QUERY
    # ========================================================

    def snap_to_point(
        self,
        scene_pos: Any,
        target: Any,
        *,
        object_id: Any = None,
        source: Any = None,
    ) -> Optional[SnapResult]:
        """
        Evaluate one explicit object snap target.

        The operation is subject to the configured object-snap
        enable flag and tolerance.
        """

        self._ensure_active()

        self._validate_point(
            scene_pos,
            "scene_pos",
        )

        self._validate_point(
            target,
            "target",
        )

        if not self.object_enabled:
            return None

        distance = self._distance(
            scene_pos,
            target,
        )

        if distance > self.tolerance:
            return None

        return SnapResult(
            position=QPointF(
                float(target.x()),
                float(target.y()),
            ),
            snap_type=SnapType.OBJECT,
            object_id=object_id,
            source=source,
            distance=distance,
        )

    # ========================================================
    # GEOMETRY
    # ========================================================

    @staticmethod
    def _distance(
        first: Any,
        second: Any,
    ) -> float:
        """
        Return Euclidean distance in scene coordinates.
        """

        SnapSystem._validate_point(
            first,
            "first",
        )

        SnapSystem._validate_point(
            second,
            "second",
        )

        return hypot(
            float(second.x())
            - float(first.x()),
            float(second.y())
            - float(first.y()),
        )

    # ========================================================
    # RESULT HELPERS
    # ========================================================

    @staticmethod
    def _none_result(
        scene_pos: Any,
    ) -> SnapResult:
        """
        Construct a non-snapped result.
        """

        return SnapResult(
            position=QPointF(
                float(scene_pos.x()),
                float(scene_pos.y()),
            ),
            snap_type=SnapType.NONE,
            distance=0.0,
        )

    # ========================================================
    # VALIDATION
    # ========================================================

    @staticmethod
    def _validate_point(
        point: Any,
        name: str,
    ) -> None:
        """
        Validate a QPoint/QPointF-compatible scene point.

        Coordinates must be finite numeric values.
        """

        if point is None:
            raise ValueError(
                f"{name} must not be None."
            )

        x_method = getattr(
            point,
            "x",
            None,
        )

        if not callable(
            x_method
        ):
            raise TypeError(
                f"{name} must provide x()."
            )

        y_method = getattr(
            point,
            "y",
            None,
        )

        if not callable(
            y_method
        ):
            raise TypeError(
                f"{name} must provide y()."
            )

        try:
            x = float(
                x_method()
            )
            y = float(
                y_method()
            )
        except (
            TypeError,
            ValueError,
        ) as exc:
            raise TypeError(
                f"{name} coordinates must be numeric."
            ) from exc

        if not isfinite(x):
            raise ValueError(
                f"{name}.x must be finite."
            )

        if not isfinite(y):
            raise ValueError(
                f"{name}.y must be finite."
            )

    # --------------------------------------------------------

    @staticmethod
    def _validate_tolerance(
        tolerance: float,
    ) -> None:
        """
        Validate snap tolerance.

        Tolerance must be finite and non-negative.
        """

        if isinstance(
            tolerance,
            bool,
        ) or not isinstance(
            tolerance,
            (int, float),
        ):
            raise TypeError(
                "tolerance must be numeric."
            )

        value = float(
            tolerance
        )

        if not isfinite(value):
            raise ValueError(
                "tolerance must be finite."
            )

        if value < 0.0:
            raise ValueError(
                "tolerance must not be negative."
            )

    # --------------------------------------------------------

    @staticmethod
    def _validate_bool(
        value: bool,
        name: str,
    ) -> None:
        """
        Validate a strict boolean.
        """

        if not isinstance(
            value,
            bool,
        ):
            raise TypeError(
                f"{name} must be a bool."
            )

    # --------------------------------------------------------

    @staticmethod
    def _resolve_bool_override(
        override: Optional[bool],
        default: bool,
        name: str,
    ) -> bool:
        """
        Resolve an optional strict boolean override.
        """

        if override is None:
            return default

        SnapSystem._validate_bool(
            override,
            name,
        )

        return override

    # --------------------------------------------------------

    @staticmethod
    def _validate_priority(
        value: int,
        name: str,
    ) -> None:
        """
        Validate a priority value.
        """

        if isinstance(
            value,
            bool,
        ) or not isinstance(
            value,
            int,
        ):
            raise TypeError(
                f"{name} must be an integer."
            )

    # --------------------------------------------------------

    @staticmethod
    def _validate_grid_system(
        grid_system: Any,
    ) -> None:
        """
        Validate the minimum GridSystem contract.
        """

        if not callable(
            getattr(
                grid_system,
                "snap_point",
                None,
            )
        ):
            raise TypeError(
                "grid_system must provide snap_point()."
            )

    # --------------------------------------------------------

    @staticmethod
    def _validate_scene(
        scene: Any,
    ) -> None:
        """
        Validate the minimum scene contract.
        """

        if not callable(
            getattr(
                scene,
                "items",
                None,
            )
        ):
            raise TypeError(
                "scene must provide items()."
            )

    # --------------------------------------------------------

    def _ensure_active(
        self,
    ) -> None:
        """
        Reject service operations after disposal.
        """

        if self._disposed:
            raise RuntimeError(
                "SnapSystem has been disposed."
            )

    # ========================================================
    # DEBUG STATE
    # ========================================================

    def get_state(
        self,
    ) -> dict[str, Any]:
        """
        Return diagnostic snapping state.
        """

        return {
            "tolerance": self.tolerance,
            "grid_enabled": self.grid_enabled,
            "object_enabled": self.object_enabled,
            "grid_system": (
                self.grid_system is not None
            ),
            "scene": (
                self.scene is not None
            ),
            "object_priority": (
                self.object_priority
            ),
            "grid_priority": (
                self.grid_priority
            ),
            "supported_intents": tuple(intent.value for intent in SnapIntent),
            "registered_item_count": len(self._registered_items),
            "last_result": self._last_result,
            "disposed": self._disposed,
        }

    # ========================================================
    # CLEANUP
    # ========================================================

    def dispose(
        self,
    ) -> None:
        """
        Release transient service references.

        GridSystem and scene are not owned and are therefore
        never disposed by SnapSystem.
        """

        if self._disposed:
            return

        # Disconnect per-item movement callbacks before releasing the
        # registry. Clearing only the dictionaries leaves signal connections
        # alive on long-lived graphics items and can retain this service or
        # invoke refresh_item() after disposal.
        for item_key, callback_entry in tuple(self._movement_callbacks.items()):
            signal, callback = callback_entry
            disconnect = getattr(signal, "disconnect", None)
            if callable(disconnect):
                try:
                    disconnect(callback)
                except (TypeError, RuntimeError):
                    # A deleted Qt sender or an already-disconnected signal
                    # needs no further cleanup.
                    pass
            self._movement_callbacks.pop(item_key, None)
        self._registered_items.clear()
        self._last_result = None
        self.grid_system = None
        self.scene = None

        self._disposed = True

    # ========================================================
    # REPRESENTATION
    # ========================================================

    def __repr__(
        self,
    ) -> str:
        """
        Return a concise diagnostic representation.
        """

        return (
            "SnapSystem("
            f"tolerance={self.tolerance}, "
            f"grid_enabled={self.grid_enabled}, "
            f"object_enabled={self.object_enabled}, "
            f"disposed={self._disposed}"
            ")"
        )


# ============================================================
# PUBLIC API
# ============================================================

__all__ = [
    "SnapResult",
    "SnapSystem",
    "SnapType",
    "SnapIntent",
]