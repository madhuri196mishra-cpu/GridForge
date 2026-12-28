"""Read-only, project-scoped hierarchy for Control programs and Ladder objects."""

from __future__ import annotations

from typing import Any

from ui.core.qt import QTreeWidget, QTreeWidgetItem, Qt, Signal, QWidget


class ControlExplorer(QTreeWidget):
    """Project/program/rung/component projection backed only by an Application read model."""

    selection_requested = Signal(str, str)

    def __init__(self, *, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("ControlExplorer")
        self.setAccessibleName("Control project explorer")
        self.setAccessibleDescription(
            "Read-only hierarchy of the active Control project, Ladder program, rungs and components. "
            "Use the arrow keys to move through the hierarchy; activate a rung or component to inspect it."
        )
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setHeaderLabels(["Control Project"])
        self.setHeaderHidden(True)
        self.setAlternatingRowColors(True)
        self.setExpandsOnDoubleClick(True)
        self._project_id: str | None = None
        self._program_id: str | None = None
        self._synchronizing = False
        self.currentItemChanged.connect(self._on_current_item_changed)
        self.clear_project_context()

    @property
    def selected_identity(self) -> tuple[str, str] | None:
        item = self.currentItem()
        value = item.data(0, Qt.ItemDataRole.UserRole) if item is not None else None
        if not isinstance(value, tuple) or len(value) != 2:
            return None
        kind, identity = value
        if kind not in {"rung", "component"} or not isinstance(identity, str):
            return None
        return kind, identity

    def clear_project_context(self) -> None:
        """Remove every project-bound identity when no project is active."""
        self._synchronizing = True
        try:
            self.clear()
            self._project_id = None
            self._program_id = None
            empty = QTreeWidgetItem(self, ["No active Control project"])
            empty.setData(0, Qt.ItemDataRole.AccessibleTextRole, "No active Control project")
            empty.setData(
                0,
                Qt.ItemDataRole.AccessibleDescriptionRole,
                "The Control explorer is empty because no project is active.",
            )
        finally:
            self._synchronizing = False

    def refresh(self, read_model: Any) -> None:
        """Rebuild the hierarchy from one immutable Application snapshot."""
        project_id = str(getattr(read_model, "project_id", "") or "").strip()
        program_id = str(getattr(read_model, "program_id", "") or "").strip()
        if not project_id or not program_id:
            self.clear_project_context()
            return

        previous = (
            self.selected_identity
            if self._project_id == project_id and self._program_id == program_id
            else None
        )
        self._synchronizing = True
        try:
            self.clear()
            self._project_id = project_id
            self._program_id = program_id
            project_item = QTreeWidgetItem(self, [f"Project · {project_id}"])
            project_item.setToolTip(0, f"Project ID: {project_id}")
            project_item.setData(0, Qt.ItemDataRole.AccessibleTextRole, f"Project {project_id}")
            project_item.setData(0, Qt.ItemDataRole.AccessibleDescriptionRole, "Active project root; expand to inspect its Ladder program.")
            program_item = QTreeWidgetItem(project_item, [f"Ladder Program · {program_id}"])
            program_item.setToolTip(0, f"Program ID: {program_id}")
            program_item.setData(0, Qt.ItemDataRole.AccessibleTextRole, f"Ladder program {program_id}")
            program_item.setData(0, Qt.ItemDataRole.AccessibleDescriptionRole, "Ladder program containing the ordered rungs and unassigned components.")

            components_by_id = {
                str(item.component_id): item
                for item in tuple(getattr(read_model, "components", ()) or ())
                if str(getattr(item, "component_id", "")).strip()
            }
            assigned: set[str] = set()
            rungs = sorted(
                tuple(getattr(read_model, "rungs", ()) or ()),
                key=lambda item: (int(getattr(item, "order", 0)), str(getattr(item, "rung_id", ""))),
            )
            for index, rung in enumerate(rungs, start=1):
                rung_id = str(getattr(rung, "rung_id", "") or "").strip()
                if not rung_id:
                    continue
                order = int(getattr(rung, "order", index - 1))
                rung_item = QTreeWidgetItem(program_item, [f"Rung {order + 1}"])
                rung_item.setData(0, Qt.ItemDataRole.UserRole, ("rung", rung_id))
                rung_item.setToolTip(0, f"Rung ID: {rung_id}")
                rung_item.setData(0, Qt.ItemDataRole.AccessibleTextRole, f"Rung {order + 1}")
                rung_item.setData(0, Qt.ItemDataRole.AccessibleDescriptionRole, f"Rung identity {rung_id}; select to inspect this rung.")
                component_ids = tuple(getattr(rung, "component_ids", ()) or ())
                ordered_ids = sorted(
                    (str(value) for value in component_ids if str(value) in components_by_id),
                    key=lambda value: (
                        int(getattr(components_by_id[value], "position", 0) or 0),
                        value,
                    ),
                )
                for component_id in ordered_ids:
                    component = components_by_id[component_id]
                    component_type = str(getattr(component, "component_type", "component")).replace("_", " ").title()
                    component_item = QTreeWidgetItem(rung_item, [f"{component_type} · {component_id}"])
                    component_item.setData(0, Qt.ItemDataRole.UserRole, ("component", component_id))
                    component_item.setToolTip(0, f"Component ID: {component_id}")
                    component_item.setData(0, Qt.ItemDataRole.AccessibleTextRole, f"{component_type}, {component_id}")
                    component_item.setData(0, Qt.ItemDataRole.AccessibleDescriptionRole, f"Component identity {component_id}; select to inspect this component.")
                    assigned.add(component_id)

            unassigned = sorted(set(components_by_id) - assigned)
            if unassigned:
                group = QTreeWidgetItem(program_item, ["Unassigned components"])
                group.setData(0, Qt.ItemDataRole.AccessibleTextRole, "Unassigned components")
                group.setData(0, Qt.ItemDataRole.AccessibleDescriptionRole, "Components that are not currently assigned to a Ladder rung.")
                for component_id in unassigned:
                    component = components_by_id[component_id]
                    component_type = str(getattr(component, "component_type", "component")).replace("_", " ").title()
                    component_item = QTreeWidgetItem(group, [f"{component_type} · {component_id}"])
                    component_item.setData(0, Qt.ItemDataRole.UserRole, ("component", component_id))
                    component_item.setToolTip(0, f"Component ID: {component_id}")

            self.expandAll()
            self._set_current_identity(previous)
        finally:
            self._synchronizing = False

    def select_identity(self, kind: str, identity: str | None) -> None:
        """Mirror canvas/Inspector selection without emitting a second navigation request."""
        self._synchronizing = True
        try:
            self._set_current_identity((kind, identity) if identity else None)
        finally:
            self._synchronizing = False

    def _set_current_identity(self, identity: tuple[str, str] | None) -> None:
        if identity is None:
            self.setCurrentItem(None)
            return
        stack = [self.topLevelItem(index) for index in range(self.topLevelItemCount())]
        while stack:
            item = stack.pop()
            value = item.data(0, Qt.ItemDataRole.UserRole)
            if value == identity:
                self.setCurrentItem(item)
                return
            stack.extend(item.child(index) for index in range(item.childCount()))
        self.setCurrentItem(None)

    def _on_current_item_changed(self, current: QTreeWidgetItem | None, _previous: QTreeWidgetItem | None) -> None:
        if self._synchronizing or current is None:
            return
        value = current.data(0, Qt.ItemDataRole.UserRole)
        if not isinstance(value, tuple) or len(value) != 2:
            return
        kind, identity = value
        if kind in {"rung", "component"} and isinstance(identity, str) and identity:
            self.selection_requested.emit(kind, identity)


__all__ = ["ControlExplorer"]
