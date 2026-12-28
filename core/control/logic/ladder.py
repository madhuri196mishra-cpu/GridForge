"""Semantic Ladder Logic program structure for GridForge V2.

Author: Subhendu Mishra

The model is deliberately headless. It describes program/rung membership while
LogicEngine remains the single execution authority for component semantics,
signals, dependencies, state and evaluation.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping, Any

from .base import LogicControlComponent
from .engine import LogicConnection, LogicDependency, LogicEngine


class LadderModelError(ValueError):
    """Invalid Ladder program structure."""


@dataclass(frozen=True, slots=True)
class LadderElementRef:
    """Reference to one Core logic component placed in a rung."""

    component_id: str
    position: int
    component_instance_id: str | None = None

    def __post_init__(self) -> None:
        component_id = str(self.component_id).strip()
        if not component_id:
            raise LadderModelError("component_id cannot be empty.")
        if int(self.position) < 0:
            raise LadderModelError("position cannot be negative.")
        object.__setattr__(self, "component_id", component_id)
        object.__setattr__(self, "position", int(self.position))
        if self.component_instance_id is not None:
            from uuid import UUID
            try:
                instance_id = str(UUID(str(self.component_instance_id)))
            except (TypeError, ValueError, AttributeError) as exc:
                raise LadderModelError("component_instance_id must be a valid UUID.") from exc
            object.__setattr__(self, "component_instance_id", instance_id)


@dataclass(frozen=True, slots=True)
class LadderRung:
    """Ordered Ladder rung containing component references only."""

    rung_id: str
    order: int
    elements: tuple[LadderElementRef, ...] = ()
    enabled: bool = True

    def __post_init__(self) -> None:
        rung_id = str(self.rung_id).strip()
        if not rung_id:
            raise LadderModelError("rung_id cannot be empty.")
        if int(self.order) < 0:
            raise LadderModelError("rung order cannot be negative.")
        elements = tuple(self.elements)
        seen: set[str] = set()
        for element in elements:
            if not isinstance(element, LadderElementRef):
                raise LadderModelError("rung elements must be LadderElementRef instances.")
            if element.component_id in seen:
                raise LadderModelError(f"Component '{element.component_id}' appears twice in rung '{rung_id}'.")
            seen.add(element.component_id)
        object.__setattr__(self, "rung_id", rung_id)
        object.__setattr__(self, "order", int(self.order))
        object.__setattr__(self, "elements", elements)
        object.__setattr__(self, "enabled", bool(self.enabled))


class LadderProgram:
    """Single semantic Ladder program backed by the existing LogicEngine."""

    def __init__(self, program_id: str, *, engine: LogicEngine | None = None) -> None:
        program_id = str(program_id).strip()
        if not program_id:
            raise LadderModelError("program_id cannot be empty.")
        self._program_id = program_id
        self._engine = engine if engine is not None else LogicEngine()
        self._rungs: dict[str, LadderRung] = {}

    @property
    def program_id(self) -> str:
        return self._program_id

    @property
    def engine(self) -> LogicEngine:
        """Return the sole execution engine owned by this program."""
        return self._engine

    def add_rung(self, rung_id: str, *, order: int | None = None, enabled: bool = True) -> LadderRung:
        rung_id = str(rung_id).strip()
        if not rung_id:
            raise LadderModelError("rung_id cannot be empty.")
        if rung_id in self._rungs:
            raise LadderModelError(f"Rung '{rung_id}' already exists.")
        if order is None:
            order = len(self._rungs)
        order = int(order)
        if order < 0 or any(r.order == order for r in self._rungs.values()):
            raise LadderModelError(f"Invalid or occupied rung order: {order}.")
        rung = LadderRung(rung_id=rung_id, order=order, enabled=enabled)
        self._rungs[rung_id] = rung
        return rung

    def remove_rung(self, rung_id: str) -> LadderRung:
        rung_id = str(rung_id).strip()
        try: rung = self._rungs[rung_id]
        except KeyError as exc: raise LadderModelError(f"Unknown rung '{rung_id}'.") from exc
        if rung.elements: raise LadderModelError(f"Cannot remove non-empty rung '{rung_id}'; remove contained components first.")
        del self._rungs[rung_id]
        return rung

    def rung(self, rung_id: str) -> LadderRung:
        try:
            return self._rungs[str(rung_id).strip()]
        except KeyError as exc:
            raise LadderModelError(f"Unknown rung '{rung_id}'.") from exc

    def rungs(self) -> tuple[LadderRung, ...]:
        return tuple(sorted(self._rungs.values(), key=lambda rung: (rung.order, rung.rung_id)))

    def add_component(self, component: LogicControlComponent, *, rung_id: str, position: int | None = None, component_instance_id: str | None = None) -> None:
        rung = self.rung(rung_id)
        if self._engine.contains(component.component_id):
            raise LadderModelError(f"Component '{component.component_id}' already exists.")
        if any(e.component_id == component.component_id for r in self._rungs.values() for e in r.elements):
            raise LadderModelError(f"Component '{component.component_id}' is already placed in the program.")
        if position is None:
            position = len(rung.elements)
        position = int(position)
        if position < 0 or position > len(rung.elements):
            raise LadderModelError("Component position is outside the rung.")
        self._engine.register(component, component_instance_id=component_instance_id)
        self._engine.set_component_enabled(component.component_id, rung.enabled)
        elements = list(rung.elements)
        elements.insert(position, LadderElementRef(component.component_id, position, self._engine.component_instance_id(component.component_id)))
        self._replace_rung(rung, elements)

    def restore_component(
        self,
        component: LogicControlComponent,
        *,
        rung_id: str,
        position: int,
        order: int,
        state: Mapping[str, Any],
        component_instance_id: str | None = None,
    ) -> None:
        """Restore one component with its original execution order and state."""
        rung = self.rung(rung_id)
        if self._engine.contains(component.component_id):
            raise LadderModelError(f"Component '{component.component_id}' already exists.")
        if any(e.component_id == component.component_id for r in self._rungs.values() for e in r.elements):
            raise LadderModelError(f"Component '{component.component_id}' is already placed in the program.")
        position = int(position)
        if position < 0 or position > len(rung.elements):
            raise LadderModelError("Component position is outside the rung.")
        self._engine.register(component, order=int(order), initial_state=dict(state), component_instance_id=component_instance_id)
        self._engine.set_component_enabled(component.component_id, rung.enabled)
        elements = list(rung.elements)
        elements.insert(position, LadderElementRef(component.component_id, position, self._engine.component_instance_id(component.component_id)))
        self._replace_rung(rung, elements)

    def remove_component(self, component_id: str) -> LogicControlComponent:
        component_id = str(component_id).strip()
        component = self._engine.unregister(component_id)
        for rung in tuple(self._rungs.values()):
            if any(e.component_id == component_id for e in rung.elements):
                elements = [e for e in rung.elements if e.component_id != component_id]
                self._replace_rung(rung, elements)
                break
        return component

    def move_rung(self, rung_id: str, *, order: int) -> LadderRung:
        rung = self.rung(rung_id)
        target = int(order)
        if target < 0:
            raise LadderModelError("rung order cannot be negative.")
        ordered = list(self.rungs())
        ordered.remove(rung)
        target = min(target, len(ordered))
        ordered.insert(target, rung)
        for index, current in enumerate(ordered):
            self._rungs[current.rung_id] = LadderRung(
                rung_id=current.rung_id,
                order=index,
                elements=current.elements,
                enabled=current.enabled,
            )
        return self._rungs[rung_id]

    def set_rung_enabled(self, rung_id: str, enabled: bool) -> LadderRung:
        rung = self.rung(rung_id)
        updated = LadderRung(rung_id=rung.rung_id, order=rung.order, elements=rung.elements, enabled=bool(enabled))
        self._rungs[rung_id] = updated
        for element in updated.elements:
            self._engine.set_component_enabled(element.component_id, updated.enabled)
        return updated

    def move_component(self, component_id: str, *, rung_id: str, position: int) -> None:
        """Move a placed component without changing its semantic identity.

        Position is the insertion index after removing the source component.
        For same-rung moves, use the post-removal elements rather than a stale
        pre-move rung snapshot.
        """
        component_id = str(component_id).strip()
        rung_id = str(rung_id).strip()
        target_rung = self.rung(rung_id)
        if not self._engine.contains(component_id):
            raise LadderModelError(f"Unknown component '{component_id}'.")
        source_rung = next(
            (r for r in self._rungs.values()
             if any(e.component_id == component_id for e in r.elements)),
            None,
        )
        if source_rung is None:
            raise LadderModelError(
                f"Component '{component_id}' is registered but not placed in a Ladder rung."
            )
        position = int(position)
        if position < 0:
            raise LadderModelError("Component position cannot be negative.")

        source_elements = [
            element for element in source_rung.elements
            if element.component_id != component_id
        ]
        if source_rung.rung_id == target_rung.rung_id:
            if position > len(source_elements):
                raise LadderModelError("Component position is outside the rung.")
            source_elements.insert(position, LadderElementRef(component_id, position))
            self._replace_rung(source_rung, source_elements)
        else:
            if position > len(target_rung.elements):
                raise LadderModelError("Component position is outside the rung.")
            self._replace_rung(source_rung, source_elements)
            target_elements = list(target_rung.elements)
            target_elements.insert(position, LadderElementRef(component_id, position))
            self._replace_rung(target_rung, target_elements)

        self._engine.set_component_enabled(component_id, target_rung.enabled)

    def connections(self) -> tuple[LogicConnection, ...]:
        return self._engine.connections()

    def dependencies(self) -> tuple[LogicDependency, ...]:
        return self._engine.dependencies()

    def _replace_rung(self, rung: LadderRung, elements: Iterable[LadderElementRef]) -> None:
        normalized = tuple(
            LadderElementRef(element.component_id, index, self._engine.component_instance_id(element.component_id))
            for index, element in enumerate(elements)
        )
        self._rungs[rung.rung_id] = LadderRung(
            rung_id=rung.rung_id,
            order=rung.order,
            elements=normalized,
            enabled=rung.enabled,
        )


__all__ = ["LadderModelError", "LadderElementRef", "LadderRung", "LadderProgram"]
