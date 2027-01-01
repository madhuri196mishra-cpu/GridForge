# ============================================================
# File: ui/core/selection_manager.py
# GridForge V2 — Selection Manager
# ============================================================
"""Central transient UI selection authority and graphics projection."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterable, Iterator, Mapping, Optional

from ui.core.qt import QGraphicsScene, QObject, Signal


class SelectionManager(QObject):
    """Own transient UI selection state and project it to graphics.

    Selection is UI interaction state. The electrical Core is not involved.
    ``selection_state_changed`` is the authoritative domain-aware observation point.
    ``selection_changed`` remains a flattened compatibility signal and emits only
    when the flattened identity tuple changes.
    """

    selection_changed = Signal(object)
    selection_state_changed = Signal(object)
    selection_cleared = Signal()

    NODE = "node"
    CONNECTION = "connection"
    TERMINAL = "terminal"
    CONTROL = "control.component"
    PROTECTION = "protection.object"

    def __init__(self, scene: Optional[QGraphicsScene] = None, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._selected_ids_by_domain: dict[str, list[Any]] = {"default": []}
        self.scene = scene
        # Renderer-maintained identity lookup for realized graphics wrappers.
        self._items_by_object_id: dict[Any, dict[int, Any]] = {}
        # Reverse lookup lets renderer teardown unregister an exact wrapper
        # by Python identity without dereferencing a possibly-deleted Qt object.
        self._object_id_by_item_key: dict[int, Any] = {}

    @staticmethod
    def _require_domain(domain: str) -> str:
        if not isinstance(domain, str) or not domain:
            raise ValueError("domain must be a non-empty string.")
        return domain

    def get_selected_ids(self, domain: Optional[str] = None) -> tuple[Any, ...]:
        if domain is not None:
            domain = self._require_domain(domain)
            return tuple(self._selected_ids_by_domain.get(domain, ()))
        selected: list[Any] = []
        for ids in self._selected_ids_by_domain.values():
            selected.extend(ids)
        return tuple(selected)

    @property
    def selected_ids(self) -> tuple[Any, ...]:
        return self.get_selected_ids()

    def snapshot_selection(self) -> dict[str, tuple[Any, ...]]:
        """Return a detached snapshot of every transient selection domain."""
        return {domain: tuple(ids) for domain, ids in self._selected_ids_by_domain.items()}

    def restore_selection(self, snapshot: dict[str, tuple[Any, ...]]) -> None:
        """Restore a previously captured selection without losing domain ownership."""
        if not isinstance(snapshot, dict):
            raise TypeError("selection snapshot must be a dict.")
        restored: dict[str, list[Any]] = {}
        for domain, ids in snapshot.items():
            self._require_domain(domain)
            values = tuple(ids)
            if any(value is None for value in values) or len(set(values)) != len(values):
                raise ValueError("selection snapshot contains invalid or duplicate identities.")
            restored[domain] = list(values)
        previous = self.snapshot_selection()
        self._selected_ids_by_domain = restored or {"default": []}
        self._emit_if_changed(previous)

    @contextmanager
    def temporary_single_selection(self, object_id: Any, *, domain: str = "default") -> Iterator[None]:
        """Temporarily expose one identity to a projection without changing graphics selection."""
        if object_id is None:
            raise ValueError("object_id must not be None.")
        domain = self._require_domain(domain)
        snapshot = self.snapshot_selection()
        try:
            for ids in self._selected_ids_by_domain.values():
                ids.clear()
            self._selected_ids_by_domain[domain] = [object_id]
            yield
        finally:
            self._selected_ids_by_domain = {
                key: list(values) for key, values in snapshot.items()
            } or {"default": []}

    def has_selection(self, domain: Optional[str] = None) -> bool:
        return bool(self.get_selected_ids(domain=domain))

    def is_selected(self, object_id: Any, domain: Optional[str] = None) -> bool:
        if object_id is None:
            return False
        return any(selected_id == object_id for selected_id in self.get_selected_ids(domain=domain))

    def select(self, object_id: Any, multi: bool = False, *, domain: str = "default") -> None:
        if object_id is None:
            raise ValueError("object_id must not be None.")
        if not isinstance(multi, bool):
            raise TypeError("multi must be a bool.")
        domain = self._require_domain(domain)
        previous = self.snapshot_selection()
        selected_ids = self._selected_ids_by_domain.setdefault(domain, [])
        if multi:
            if not self.is_selected(object_id, domain=domain):
                selected_ids.append(object_id)
        else:
            # A non-additive selection is globally single-selection, even
            # when the selected object belongs to a typed presentation
            # domain. This prevents a connection ID from coexisting with a
            # node ID unless the caller explicitly requests additive
            # selection.
            for ids in self._selected_ids_by_domain.values():
                ids.clear()
            self._selected_ids_by_domain[domain] = [object_id]
        self._emit_if_changed(previous)

    def select_single(self, object_id: Any, *, domain: str = "default") -> None:
        self.select(object_id, multi=False, domain=domain)

    def select_linked_identities(
        self, identities_by_domain: Mapping[str, Any]
    ) -> None:
        """Atomically select explicitly associated identities across domains.

        Each presentation domain may carry a different canonical identity,
        such as an SLD breaker and its linked Protection relay. The caller
        must supply the explicit association.
        """
        if not isinstance(identities_by_domain, Mapping) or not identities_by_domain:
            raise ValueError("identities_by_domain must be a non-empty mapping.")
        normalized: dict[str, Any] = {}
        for domain, identity in identities_by_domain.items():
            key = self._require_domain(domain)
            if identity is None:
                raise ValueError("linked selection identities must not be None.")
            normalized[key] = identity
        previous = self.snapshot_selection()
        ordered_domains = tuple(dict.fromkeys((*previous.keys(), *normalized.keys())))
        self._selected_ids_by_domain = {
            domain: ([normalized[domain]] if domain in normalized else [])
            for domain in ordered_domains
        }
        self._emit_if_changed(previous)

    def select_across_domains(
        self, object_id: Any, *, domains: Iterable[str]
    ) -> None:
        """Atomically select one canonical identity in multiple presentation domains.

        This is used when a linked engineering view has one shared equipment
        identity but distinct SLD and discipline-specific selection projections.
        Existing selections are replaced once and observers receive one update.
        """
        if object_id is None:
            raise ValueError("object_id must not be None.")
        if isinstance(domains, (str, bytes)):
            raise TypeError("domains must be an iterable of domain names.")
        normalized = tuple(dict.fromkeys(self._require_domain(item) for item in domains))
        if not normalized:
            raise ValueError("at least one selection domain is required.")
        previous = self.snapshot_selection()
        ordered_domains = tuple(dict.fromkeys((*previous.keys(), *normalized)))
        self._selected_ids_by_domain = {
            domain: ([object_id] if domain in normalized else [])
            for domain in ordered_domains
        }
        self._emit_if_changed(previous)

    def add_to_selection(self, object_id: Any, *, domain: str = "default") -> None:
        self.select(object_id, multi=True, domain=domain)

    def toggle_selection(self, object_id: Any, *, domain: str = "default") -> None:
        if object_id is None:
            raise ValueError("object_id must not be None.")
        domain = self._require_domain(domain)
        previous = self.snapshot_selection()
        selected_ids = self._selected_ids_by_domain.setdefault(domain, [])
        if self.is_selected(object_id, domain=domain):
            self._selected_ids_by_domain[domain] = [selected_id for selected_id in selected_ids if selected_id != object_id]
        else:
            selected_ids.append(object_id)
        self._emit_if_changed(previous)

    def deselect(self, object_id: Any, *, domain: Optional[str] = None) -> None:
        """Remove one identity from transient selection without disturbing other domains."""
        if object_id is None:
            return
        previous = self.snapshot_selection()
        domains = (self._require_domain(domain),) if domain is not None else tuple(self._selected_ids_by_domain)
        for selected_domain in domains:
            selected = self._selected_ids_by_domain.get(selected_domain, [])
            self._selected_ids_by_domain[selected_domain] = [
                value for value in selected if value != object_id
            ]
        self._emit_if_changed(previous)

    def clear(self, *, domain: Optional[str] = None) -> None:
        """Clear one discipline domain or all selections when no domain is supplied."""
        previous = self.snapshot_selection()
        domains = (
            (self._require_domain(domain),)
            if domain is not None
            else tuple(self._selected_ids_by_domain)
        )
        if not any(previous.get(selected_domain, ()) for selected_domain in domains):
            return
        for selected_domain in domains:
            self._selected_ids_by_domain.setdefault(selected_domain, []).clear()
        self._emit_if_changed(previous)

    def _emit_if_changed(self, previous: dict[str, tuple[Any, ...]]) -> None:
        """Publish both flattened selection and its discipline ownership."""
        current_state = self.snapshot_selection()
        if current_state == previous:
            return
        previous_ids = tuple(value for ids in previous.values() for value in ids)
        current_ids = self.get_selected_ids()
        self.sync_graphics()
        self.selection_state_changed.emit(current_state)
        if current_ids != previous_ids:
            self.selection_changed.emit(current_ids)
        if previous_ids and not current_ids:
            self.selection_cleared.emit()

    def sync_graphics(self, scene: Optional[QGraphicsScene] = None) -> None:
        """Project semantic selection using the indexed presentation registry."""
        target_scene = scene if scene is not None else self.scene
        if target_scene is None:
            return
        # This manager's graphics scene is the SLD canvas. Only SLD-owned
        # domains (plus the legacy default domain) may project into it;
        # Control/Protection identities remain in their own canvas scenes.
        selected_ids = tuple(
            value
            for domain in ("node", "connection", "default")
            for value in self.get_selected_ids(domain=domain)
        )
        clear_selection = getattr(target_scene, "clearSelection", None)
        if callable(clear_selection):
            # Qt tracks selected items internally, so clearing the current
            # selection avoids traversing every graphics item. Resolve selected
            # wrappers through the renderer-maintained identity index.
            selected_items = self.get_items_for_ids(selected_ids, scene=target_scene)
            selected_getter = getattr(target_scene, "selectedItems", None)
            previously_selected = (
                tuple(selected_getter()) if callable(selected_getter) else ()
            )
            clear_selection()
            for item in selected_items:
                set_selected = getattr(item, "setSelected", None)
                if callable(set_selected):
                    set_selected(True)
            for item in {id(value): value for value in (*previously_selected, *selected_items)}.values():
                refresh_pen = getattr(item, "_refresh_pen", None)
                if callable(refresh_pen):
                    refresh_pen()
            return
        items_method = getattr(target_scene, "items", None)
        if not callable(items_method):
            raise TypeError("scene must provide items().")
        # Compatibility for lightweight scene adapters without Qt's clearSelection.
        for item in tuple(items_method()):
            set_selected = getattr(item, "setSelected", None)
            if not callable(set_selected):
                continue
            object_id = getattr(item, "object_id", None)
            set_selected(object_id is not None and any(selected_id == object_id for selected_id in selected_ids))
            refresh_pen = getattr(item, "_refresh_pen", None)
            if callable(refresh_pen):
                refresh_pen()

    def reconcile(self, scene: Optional[QGraphicsScene] = None) -> None:
        self.sync_graphics(scene=scene)

    def register_item(self, item: Any) -> None:
        """Register a realized graphics item for identity lookup."""
        if item is None:
            raise ValueError("item must not be None.")
        object_id = getattr(item, "object_id", None)
        if object_id is None:
            return
        try:
            hash(object_id)
        except TypeError:
            return
        item_key = id(item)
        previous_object_id = self._object_id_by_item_key.get(item_key)
        if previous_object_id is not None and previous_object_id != object_id:
            previous_entries = self._items_by_object_id.get(previous_object_id)
            if previous_entries is not None:
                previous_entries.pop(item_key, None)
                if not previous_entries:
                    self._items_by_object_id.pop(previous_object_id, None)
        self._items_by_object_id.setdefault(object_id, {})[item_key] = item
        self._object_id_by_item_key[item_key] = object_id

    def unregister_item(self, item: Any) -> None:
        """Remove one exact graphics wrapper without reading its Qt properties.

        Qt may already have destroyed the underlying C++ item by the time
        renderer teardown reaches this method. The reverse index is populated
        while the wrapper is live, so removal only needs Python object identity.
        """
        if item is None:
            return
        item_key = id(item)
        object_id = self._object_id_by_item_key.pop(item_key, None)
        if object_id is None:
            return
        entries = self._items_by_object_id.get(object_id)
        if not entries:
            return
        entries.pop(item_key, None)
        if not entries:
            self._items_by_object_id.pop(object_id, None)

    def _indexed_items_for_id(self, object_id: Any, scene: Any) -> tuple[Any, ...]:
        try:
            entries = self._items_by_object_id.get(object_id, {})
        except TypeError:
            return ()
        active = []
        stale = []
        for item_key, item in tuple(entries.items()):
            try:
                attached = item.scene() is scene
            except (AttributeError, RuntimeError, ReferenceError):
                attached = False
            if attached:
                active.append(item)
            else:
                stale.append(item_key)
        for item_key in stale:
            entries.pop(item_key, None)
            self._object_id_by_item_key.pop(item_key, None)
        if not entries:
            self._items_by_object_id.pop(object_id, None)
        return tuple(active)

    def get_item_for_id(self, object_id: Any, scene: Optional[QGraphicsScene] = None) -> Optional[Any]:
        if object_id is None:
            return None
        target_scene = scene if scene is not None else self.scene
        if target_scene is None:
            return None
        indexed = self._indexed_items_for_id(object_id, target_scene)
        if indexed:
            return indexed[0]
        items_method = getattr(target_scene, "items", None)
        if not callable(items_method):
            raise TypeError("scene must provide items().")
        # Compatibility path for graphics items created outside the renderer.
        for item in tuple(items_method()):
            if getattr(item, "object_id", None) == object_id:
                self.register_item(item)
                return item
        return None

    def get_items_for_ids(self, object_ids: Iterable[Any], scene: Optional[QGraphicsScene] = None) -> tuple[Any, ...]:
        if object_ids is None:
            raise ValueError("object_ids must not be None.")
        requested_ids = tuple(dict.fromkeys(value for value in object_ids if value is not None))
        if not requested_ids:
            return ()
        target_scene = scene if scene is not None else self.scene
        if target_scene is None:
            return ()
        indexed = []
        missing = []
        for object_id in requested_ids:
            matches = self._indexed_items_for_id(object_id, target_scene)
            if matches:
                indexed.extend(matches)
            else:
                missing.append(object_id)
        if missing:
            items_method = getattr(target_scene, "items", None)
            if not callable(items_method):
                raise TypeError("scene must provide items().")
            missing_set = set()
            for object_id in missing:
                try:
                    hash(object_id)
                except TypeError:
                    continue
                missing_set.add(object_id)
            for item in tuple(items_method()):
                object_id = getattr(item, "object_id", None)
                try:
                    is_missing = object_id in missing_set
                except TypeError:
                    is_missing = False
                if is_missing:
                    self.register_item(item)
                    indexed.append(item)
        order = {object_id: index for index, object_id in enumerate(requested_ids)}
        unique = {id(item): item for item in indexed}
        return tuple(sorted(
            unique.values(),
            key=lambda item: order.get(getattr(item, "object_id", None), len(order)),
        ))

    def get_selected_items(self, scene: Optional[QGraphicsScene] = None) -> tuple[Any, ...]:
        return self.get_items_for_ids(self.get_selected_ids(), scene=scene)

    def set_scene(self, scene: Optional[QGraphicsScene]) -> None:
        self.scene = scene
        self.sync_graphics(scene=scene)

    def get_scene(self) -> Optional[QGraphicsScene]:
        return self.scene

    def reset_graphics(self, scene: Optional[QGraphicsScene] = None) -> None:
        target_scene = scene if scene is not None else self.scene
        if target_scene is None:
            return
        items_method = getattr(target_scene, "items", None)
        if not callable(items_method):
            raise TypeError("scene must provide items().")
        for item in tuple(items_method()):
            set_selected = getattr(item, "setSelected", None)
            if callable(set_selected):
                set_selected(False)

    def get_state(self) -> dict[str, Any]:
        selected_ids = self.get_selected_ids()
        return {
            "selected_count": len(selected_ids),
            "selected_ids": selected_ids,
            "has_selection": bool(selected_ids),
            "has_scene": self.scene is not None,
        }

    def __repr__(self) -> str:
        return f"SelectionManager(selected={len(self.get_selected_ids())}, scene={self.scene is not None})"


__all__ = ["SelectionManager"]
