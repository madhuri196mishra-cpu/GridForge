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

from collections import deque
from dataclasses import dataclass
from enum import Enum
from math import ceil, hypot, isfinite
from time import perf_counter
from typing import Any, Optional

from ui.core.qt import QPointF
from ui.items.bus_item import BusItem
from ui.items.equipment_item import EquipmentItem
from ui.core.spatial_index_2d import UniformGridSpatialIndex2D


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
        self._movement_callbacks: dict[int, tuple[tuple[Any, Any], ...]] = {}
        self._registration_order: dict[int, int] = {}
        self._next_registration_order = 0
        self._spatial_index = UniformGridSpatialIndex2D()
        self._spatial_indexed_keys: set[int] = set()
        self._last_result: SnapResult | None = None
        self._last_candidate_query_metrics: dict[str, object] = {}
        self._last_snap_metrics: dict[str, object] = {}
        self._snap_duration_samples: deque[float] = deque(maxlen=512)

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
        self._registration_order[item_key] = self._next_registration_order
        self._next_registration_order += 1
        self._refresh_spatial_entry(item)
        connected: list[tuple[Any, Any]] = []
        for signal_name in ("position_changed", "geometry_changed"):
            movement_signal = getattr(item, signal_name, None)
            if movement_signal is None or not callable(getattr(movement_signal, "connect", None)):
                continue
            callback = lambda *_args, _item=item: self.refresh_item(_item)
            movement_signal.connect(callback)
            connected.append((movement_signal, callback))
        if connected:
            self._movement_callbacks[item_key] = tuple(connected)

    def _is_attached_to_active_scene(self, item: Any) -> bool:
        """Return whether an item still has a live wrapper attached to this scene."""
        try:
            scene_getter = getattr(item, "scene", None)
            if not callable(scene_getter):
                return True
            return scene_getter() is self.scene
        except (ReferenceError, RuntimeError):
            # A deleted Qt wrapper may fail while resolving either the method
            # descriptor or the underlying C++ scene object.
            return False

    @staticmethod
    def _is_effectively_visible(item: Any) -> bool:
        """Return whether a registered graphics item is visible in the active scene.

        Layer visibility is presentation state. Keep hidden items registered so
        they can become eligible again when a layer is shown, but never allow
        invisible geometry to participate in electrical endpoint snapping.
        """
        visible_to = getattr(item, "isVisibleTo", None)
        if callable(visible_to):
            try:
                return bool(visible_to(None))
            except TypeError:
                # Some Qt bindings expose isVisibleTo with a stricter overload.
                pass
            except (ReferenceError, RuntimeError):
                return False
        is_visible = getattr(item, "isVisible", None)
        if callable(is_visible):
            try:
                return bool(is_visible())
            except (ReferenceError, RuntimeError):
                return False
        return True

    def unregister_item(self, item: Any) -> None:
        """Remove one realized item from the canonical snap candidate registry."""
        self._ensure_active()
        if item is None:
            return
        item_key = id(item)
        callback_entries = self._movement_callbacks.pop(item_key, ())
        for signal, callback in callback_entries:
            disconnect = getattr(signal, "disconnect", None)
            if callable(disconnect):
                try:
                    disconnect(callback)
                except (TypeError, RuntimeError):
                    pass
        self._registered_items.pop(item_key, None)
        self._registration_order.pop(item_key, None)
        self._spatial_index.remove(item_key)
        self._spatial_indexed_keys.discard(item_key)

    def refresh_item(self, item: Any) -> None:
        """Refresh one registered item after graphical movement or geometry changes."""
        self._ensure_active()
        if item is None:
            return
        if id(item) not in self._registered_items:
            self.register_item(item)
            return
        if self.scene is not None and not self._is_attached_to_active_scene(item):
            self.unregister_item(item)
            return
        self._registered_items[id(item)] = item
        self._refresh_spatial_entry(item)

    def _refresh_spatial_entry(self, item: Any) -> None:
        """Update the broad-phase bounds for a canonical Bus/equipment item."""
        item_key = id(item)
        if not isinstance(item, (BusItem, EquipmentItem)):
            self._spatial_index.remove(item_key)
            self._spatial_indexed_keys.discard(item_key)
            return
        bounds_getter = getattr(item, "sceneBoundingRect", None)
        if not callable(bounds_getter):
            self._spatial_index.remove(item_key)
            self._spatial_indexed_keys.discard(item_key)
            return
        bounds = bounds_getter()
        left = float(bounds.left())
        top = float(bounds.top())
        right = float(bounds.right())
        bottom = float(bounds.bottom())
        # Include the exact scene-space snap anchors as well as the symbol
        # bounds. Some electrical terminal anchors intentionally sit just
        # outside the painted symbol outline.
        for candidate in self._get_item_snap_points(item):
            position = candidate.get("position") if isinstance(candidate, dict) else candidate
            self._validate_point(position, "object snap candidate position")
            px, py = float(position.x()), float(position.y())
            left, top = min(left, px), min(top, py)
            right, bottom = max(right, px), max(bottom, py)
        self._spatial_index.insert(item_key, (left, top, right - left, bottom - top))
        self._spatial_indexed_keys.add(item_key)

    def _candidate_items_for_snap(self, scene_pos: Any, *, allow_item_hit: bool, tolerance: float | None = None) -> tuple[Any, ...]:
        """Return nearby candidates in their original deterministic registration order."""
        unindexed_keys: set[int] = set()
        if allow_item_hit:
            # A wire-start click inside a symbol may select its nearest terminal
            # even when that terminal lies farther than snap tolerance.
            query_mode = "full_scan_symbol_hit"
            candidate_keys = set(self._registered_items)
        else:
            query_mode = "uniform_grid"
            x, y = float(scene_pos.x()), float(scene_pos.y())
            tolerance = float(self.tolerance if tolerance is None else tolerance)
            candidate_keys = self._spatial_index.query(
                (x - tolerance, y - tolerance, tolerance * 2.0, tolerance * 2.0)
            )
            unindexed_keys = set(self._registered_items).difference(self._spatial_indexed_keys)
            candidate_keys.update(unindexed_keys)
        ordered_keys = sorted(
            (
                key for key in candidate_keys
                if key in self._registered_items
                and self._is_effectively_visible(self._registered_items[key])
            ),
            key=self._registration_order.__getitem__,
        )
        self._last_candidate_query_metrics = {
            "query_mode": query_mode,
            "registered_item_count": len(self._registered_items),
            "indexed_item_count": len(self._spatial_indexed_keys),
            "broad_phase_candidate_count": len(candidate_keys),
            "visible_candidate_count": len(ordered_keys),
            "unindexed_fallback_count": len(unindexed_keys),
            "evaluated_terminal_count": 0,
        }
        return tuple(self._registered_items[key] for key in ordered_keys)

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

    @property
    def last_snap_metrics(self) -> dict[str, object]:
        """Return the latest broad/narrow-phase snap diagnostics and bounded latency distribution."""
        values = sorted(float(value) for value in self._snap_duration_samples)
        if values:
            def percentile(fraction: float) -> float:
                index = max(0, min(len(values) - 1, ceil(fraction * len(values)) - 1))
                return values[index] * 1000.0

            latency = {
                "count": len(values),
                "p50_ms": percentile(0.50),
                "p95_ms": percentile(0.95),
                "max_ms": values[-1] * 1000.0,
            }
        else:
            latency = {"count": 0, "p50_ms": 0.0, "p95_ms": 0.0, "max_ms": 0.0}
        snapshot = dict(self._last_snap_metrics)
        snapshot["latency"] = latency
        return snapshot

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

    def snap_bus_attachment(
        self,
        scene_pos: Any,
        *,
        bus_id: str,
        attachment_id: str | None = None,
        object_tolerance: float | None = None,
    ) -> SnapResult | None:
        """Resolve an attachment on the explicitly hit Bus, never another nearby object.

        When the hit target identifies only the Bus body, the nearest attachment
        on that Bus is accepted only if it is uniquely nearest and inside the
        endpoint acquisition tolerance. A tie fails closed.
        """
        self._ensure_active()
        self._validate_point(scene_pos, "scene_pos")
        if not isinstance(bus_id, str) or not bus_id.strip():
            raise ValueError("bus_id must be a non-empty string.")
        if attachment_id is not None and (
            not isinstance(attachment_id, str) or not attachment_id.strip()
        ):
            raise ValueError("attachment_id must be a non-empty string when supplied.")
        tolerance = self.tolerance if object_tolerance is None else float(object_tolerance)
        self._validate_tolerance(tolerance)
        matches: list[tuple[float, Any, Any, str]] = []
        for item in tuple(self._registered_items.values()):
            if not isinstance(item, BusItem):
                continue
            if str(getattr(item, "object_id", "")) != bus_id:
                continue
            if not self._is_attached_to_active_scene(item):
                self.unregister_item(item)
                continue
            if not self._is_effectively_visible(item):
                continue
            for candidate in self._get_item_snap_points(item):
                position, object_id, _terminal_id, _terminal_role, candidate_bus_id, candidate_attachment_id, *_ = self._normalize_candidate(candidate, item)
                if str(object_id) != bus_id or str(candidate_bus_id) != bus_id:
                    continue
                if attachment_id is not None and str(candidate_attachment_id) != attachment_id:
                    continue
                distance = self._distance(scene_pos, position)
                if distance <= tolerance:
                    matches.append((distance, item, position, str(candidate_attachment_id)))
        if not matches:
            return None
        # An explicitly hit attachment must resolve to one visible canonical
        # candidate. Registration order is not a valid tie-breaker when stale
        # or duplicate Bus presentations expose the same attachment identity.
        if attachment_id is not None and len(matches) != 1:
            return None
        matches.sort(key=lambda item: item[0])
        if attachment_id is None and len(matches) > 1 and abs(matches[0][0] - matches[1][0]) <= 1e-6:
            return None
        distance, item, position, resolved_attachment_id = matches[0]
        return SnapResult(
            position=QPointF(float(position.x()), float(position.y())),
            snap_type=SnapType.OBJECT,
            object_id=bus_id,
            source=item,
            bus_id=bus_id,
            attachment_id=resolved_attachment_id,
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

    def snap(
        self,
        scene_pos: Any,
        *,
        allow_grid: Optional[bool] = None,
        allow_object: Optional[bool] = None,
        intent: SnapIntent | str | None = None,
        object_tolerance: float | None = None,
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
        resolved_object_tolerance = self.tolerance if object_tolerance is None else float(object_tolerance)
        self._validate_tolerance(resolved_object_tolerance)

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
                    scene_pos,
                    allow_item_hit=resolved_intent in {SnapIntent.WIRE_START, SnapIntent.WIRE_TARGET},
                    tolerance=resolved_object_tolerance,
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

    def snap_stable(
        self,
        scene_pos: Any,
        *,
        previous_result: SnapResult | None = None,
        allow_grid: Optional[bool] = None,
        allow_object: Optional[bool] = None,
        intent: SnapIntent | str | None = SnapIntent.PLACE,
        hysteresis: float | None = None,
    ) -> SnapResult:
        """Resolve a placement snap while resisting terminal-boundary chatter.

        The previous object target is retained only while that exact canonical
        endpoint is still registered, remains within the normal snap tolerance,
        and no competing target is closer by more than the hysteresis margin.
        This is presentation interaction state; it never changes endpoint IDs
        or Core connectivity.
        """
        self._ensure_active()
        self._validate_point(scene_pos, "scene_pos")
        if hysteresis is None:
            margin = min(2.0, self.tolerance * 0.2)
        else:
            self._validate_tolerance(hysteresis)
            margin = float(hysteresis)
            if margin > self.tolerance:
                raise ValueError("hysteresis must not exceed the configured snap tolerance.")

        current = self.snap(
            scene_pos,
            allow_grid=allow_grid,
            allow_object=allow_object,
            intent=intent,
        )
        is_placement_intent = (
            intent is SnapIntent.PLACE
            or isinstance(intent, str) and intent.strip().lower() == SnapIntent.PLACE.value
        )
        if (
            not is_placement_intent
            or previous_result is None
            or previous_result.snap_type is not SnapType.OBJECT
            or not self.object_enabled
            or (allow_object is False)
            or (allow_grid is not False and self.grid_priority > self.object_priority
                and current.snap_type is SnapType.GRID)
        ):
            return current

        previous = self._find_matching_registered_snap(scene_pos, previous_result)
        if previous is None or previous.distance > self.tolerance:
            return current
        if current.snap_type is SnapType.OBJECT and self._same_snap_target(current, previous):
            return current
        if current.snap_type is SnapType.OBJECT and current.distance + margin < previous.distance:
            return current

        # A NONE result includes an exact tie between distinct endpoints. Keep
        # the still-valid prior endpoint through that tie instead of dropping
        # the preview snap for a single pointer event.
        self._last_result = previous
        return previous

    def _find_matching_registered_snap(
        self,
        scene_pos: Any,
        previous_result: SnapResult,
    ) -> SnapResult | None:
        """Re-resolve a previous endpoint from its live registered source."""
        source = previous_result.source
        if source is None or self._registered_items.get(id(source)) is not source:
            return None
        if not self._is_attached_to_active_scene(source):
            self.unregister_item(source)
            return None
        if not self._is_effectively_visible(source):
            return None
        for candidate in self._get_item_snap_points(source):
            values = self._normalize_candidate(candidate, source)
            position, object_id, terminal_id, terminal_name, bus_id, attachment_id, draft_id, draft_role, draft_type = values
            resolved = SnapResult(
                position=QPointF(float(position.x()), float(position.y())),
                snap_type=SnapType.OBJECT,
                object_id=object_id,
                source=source,
                terminal_id=terminal_id,
                terminal_name=terminal_name,
                bus_id=bus_id,
                attachment_id=attachment_id,
                draft_id=draft_id,
                draft_terminal_role=draft_role,
                draft_equipment_type=draft_type,
                distance=self._distance(scene_pos, position),
            )
            if self._same_snap_target(previous_result, resolved):
                return resolved
        return None

    @staticmethod
    def _same_snap_target(left: SnapResult, right: SnapResult) -> bool:
        """Compare canonical endpoint identity, not coordinates or visual proximity."""
        return left.source is right.source and all(
            str(getattr(left, field)) == str(getattr(right, field))
            for field in (
                "object_id", "terminal_id", "terminal_name", "bus_id",
                "attachment_id", "draft_id", "draft_terminal_role",
                "draft_equipment_type",
            )
        )

    # --------------------------------------------------------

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
        *,
        allow_item_hit: bool = False,
        tolerance: float | None = None,
    ) -> Optional[SnapResult]:
        """Measure the canonical object-snap broad and narrow phases."""
        started = perf_counter()
        self._last_candidate_query_metrics = {}
        succeeded = False
        result = None
        try:
            result = self._find_object_snap_impl(
                scene_pos,
                allow_item_hit=allow_item_hit,
                tolerance=tolerance,
            )
            succeeded = True
            return result
        finally:
            duration = max(0.0, perf_counter() - started)
            self._snap_duration_samples.append(duration)
            metrics = dict(self._last_candidate_query_metrics)
            metrics.update({
                "duration_ms": duration * 1000.0,
                "result_type": (
                    getattr(getattr(result, "snap_type", None), "value", None)
                    if result is not None else "none"
                ),
                "result_distance": (
                    float(result.distance) if result is not None else None
                ),
                "succeeded": succeeded,
            })
            self._last_snap_metrics = metrics

    def _find_object_snap_impl(
        self,
        scene_pos: Any,
        *,
        allow_item_hit: bool = False,
        tolerance: float | None = None,
    ) -> Optional[SnapResult]:
        """
        Find the nearest valid object snap candidate.

        For wire authoring only, a click inside a realized electrical symbol
        may resolve to that symbol's nearest declared terminal/Bus attachment.
        The hit test is performed against the item's own presentation shape;
        it never promotes arbitrary scene geometry into an electrical endpoint.
        """
        if self.scene is None:
            return None
        effective_tolerance = self.tolerance if tolerance is None else float(tolerance)
        self._validate_tolerance(effective_tolerance)

        best: Optional[tuple[float, int, SnapResult]] = None
        ambiguous_best = False
        candidate_order = 0
        valid_candidates: list[tuple[float, int, SnapResult]] = []
        hit_fallback_candidates: list[tuple[float, int, SnapResult]] = []

        for item in self._candidate_items_for_snap(scene_pos, allow_item_hit=allow_item_hit, tolerance=effective_tolerance):
            if not self._is_attached_to_active_scene(item):
                # Do not merely skip stale snap anchors: retaining the item
                # also retains its movement callback and terminal identity.
                self.unregister_item(item)
                continue
            if not self._is_effectively_visible(item):
                continue

            item_candidates: list[tuple[float, int, SnapResult]] = []
            snap_points = self._get_item_snap_points(item)
            self._last_candidate_query_metrics["evaluated_terminal_count"] = (
                int(self._last_candidate_query_metrics.get("evaluated_terminal_count", 0))
                + len(snap_points)
            )
            for candidate in snap_points:
                position, object_id, terminal_id, terminal_name, bus_id, attachment_id, draft_id, draft_terminal_role, draft_equipment_type = self._normalize_candidate(candidate, item)
                distance = self._distance(scene_pos, position)
                result = SnapResult(
                    position=QPointF(float(position.x()), float(position.y())),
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
                item_candidates.append((distance, candidate_order, result))
                candidate_order += 1

            eligible = [entry for entry in item_candidates if entry[0] <= effective_tolerance]
            # Preserve every equally-near Bus attachment. Distinct attachment
            # identities are distinct electrical endpoints; the shared resolver
            # below must reject an equal-distance tie rather than choosing by
            # discovery order.
            valid_candidates.extend(eligible)

            if allow_item_hit and item_candidates:
                contains = getattr(item, "contains", None)
                map_from_scene = getattr(item, "mapFromScene", None)
                if callable(contains) and callable(map_from_scene):
                    local_position = map_from_scene(scene_pos)
                    try:
                        hit_shape = bool(contains(local_position))
                    except (TypeError, ValueError, RuntimeError):
                        hit_shape = False
                else:
                    hit_shape = False
            else:
                hit_shape = False

            # Clicking a symbol body remains a fallback authoring gesture,
            # not a priority override. A real Bus attachment or equipment
            # terminal inside tolerance must win when it is closer.
            if hit_shape and not eligible:
                nearest_distance = min(entry[0] for entry in item_candidates)
                nearest = [
                    entry for entry in item_candidates
                    if abs(entry[0] - nearest_distance) <= 1e-9
                ]
                # Keep all tied Bus attachment candidates visible to the
                # shared identity resolver in symbol-body fallback as well.
                hit_fallback_candidates.extend(nearest)

        # Compare all in-tolerance canonical endpoints by distance. Use a
        # symbol-body nearest-terminal fallback only when no endpoint anywhere
        # is within tolerance; this prevents overlapping breaker geometry from
        # masking a closer Bus attachment during Bus–Breaker–Bus authoring.
        selected_candidates = valid_candidates or hit_fallback_candidates
        for distance, order, result in selected_candidates:
            if best is None or distance < best[0] - 1e-9:
                best = (distance, order, result)
                ambiguous_best = False
            elif abs(distance - best[0]) <= 1e-9:
                previous = best[2]
                same_endpoint = (
                    previous.source is result.source
                    and str(previous.object_id) == str(result.object_id)
                    and str(previous.terminal_id) == str(result.terminal_id)
                    and str(previous.terminal_name) == str(result.terminal_name)
                    and str(previous.bus_id) == str(result.bus_id)
                    and str(previous.attachment_id) == str(result.attachment_id)
                    and str(previous.draft_id) == str(result.draft_id)
                    and str(previous.draft_terminal_role) == str(result.draft_terminal_role)
                )
                if not same_endpoint:
                    ambiguous_best = True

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
            if not isinstance(terminal_name, str) or not terminal_name.strip():
                raise ValueError(
                    "Equipment snap candidates require a canonical terminal_name."
                )
            if terminal_id is not None and (
                not isinstance(terminal_id, str) or not terminal_id.strip()
            ):
                raise ValueError(
                    "Optional presentation terminal_id must be a non-empty string when supplied."
                )
            equipment = getattr(item, "equipment", None)
            terminals = tuple(getattr(equipment, "terminals", ()) or ())
            terminal_matches = [
                terminal
                for terminal in terminals
                if str(getattr(terminal, "equipment_id", "")) == str(object_id)
                and getattr(terminal, "terminal_name", None) == terminal_name
                and (
                    terminal_id is None
                    or getattr(terminal, "terminal_id", None) == terminal_id
                )
            ]
            if len(terminal_matches) != 1:
                raise ValueError(
                    "Equipment snap candidate must resolve to exactly one terminal "
                    "owned by its EquipmentItem: "
                    f"equipment_id={object_id!r}, terminal_name={terminal_name!r}, "
                    f"terminal_id={terminal_id!r}, matches={len(terminal_matches)}."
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
        for item_key, callback_entries in tuple(self._movement_callbacks.items()):
            for signal, callback in callback_entries:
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
        self._registration_order.clear()
        self._spatial_index = UniformGridSpatialIndex2D()
        self._spatial_indexed_keys.clear()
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