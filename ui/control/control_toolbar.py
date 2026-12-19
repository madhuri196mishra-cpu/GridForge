"""Contextual Control engineering actions.

The toolbar delegates persistent mutations and history operations to the
existing Application/Controller boundary. It owns no project state.
"""
from __future__ import annotations

from typing import Any, Callable

from ui.core.qt import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget


class ControlToolbar(QWidget):
    """Rung editing and project-history actions for the Control editor."""

    def __init__(
        self,
        *,
        application: Any,
        on_add_rung: Callable[[], None],
        on_insert_rung: Callable[[], None] | None = None,
        on_remove_rung: Callable[[], None],
        on_toggle_rung: Callable[[], None],
        on_move_rung_up: Callable[[], None],
        on_cancel_tool: Callable[[], None],
        on_remove_component: Callable[[], None] | None = None,
        on_remove_connection: Callable[[], None] | None = None,
        on_move_rung_down: Callable[[], None] | None = None,
        on_undo_project: Callable[[], None] | None = None,
        on_redo_project: Callable[[], None] | None = None,
        on_execute_cycle: Callable[[], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        if application is None:
            raise ValueError("application is required.")
        self.setObjectName("ControlToolbar")
        self._application = application
        self._editing_widgets: list[QPushButton] = []
        self._history_widgets: dict[str, QPushButton] = {}
        root = QHBoxLayout(self)
        root.setContentsMargins(4, 2, 4, 2)
        root.setSpacing(8)

        groups = [
            ("Rung", (
                ("Add Rung", on_add_rung, "Append a new ladder rung."),
                *((("Insert Before", on_insert_rung, "Insert a new rung before the selected rung."),) if on_insert_rung is not None else ()),
                ("Remove Rung", on_remove_rung, "Remove the selected ladder rung."),
                ("Move Up", on_move_rung_up, "Move the selected rung upward."),
                ("Enable / Disable", on_toggle_rung, "Toggle the selected rung state."),
            )),
            ("Tool", (("Cancel", on_cancel_tool, "Cancel only transient Control tool state."),)),
        ]
        if on_move_rung_down is not None:
            groups[0] = (groups[0][0], groups[0][1] + (
                ("Move Down", on_move_rung_down, "Move the selected rung downward."),
            ))
        equipment_actions = []
        if on_remove_component is not None:
            equipment_actions.append(
                ("Remove Component", on_remove_component, "Remove the selected Ladder component.")
            )
        if on_remove_connection is not None:
            equipment_actions.append(
                ("Remove Connection", on_remove_connection, "Disconnect the selected Control signal connection.")
            )
        if equipment_actions:
            groups.insert(1, ("Selection", tuple(equipment_actions)))
        if on_execute_cycle is not None:
            groups.append(("Study", (("Execute Cycle", on_execute_cycle, "Execute one Control cycle using the configured simulation clock."),)))

        for title, actions in groups:
            group = QVBoxLayout()
            label = QLabel(title, self)
            label.setObjectName("ControlToolbarGroup")
            group.addWidget(label)
            for text, callback, tooltip in actions:
                button = QPushButton(text, self)
                button.setObjectName("ControlToolbarAction")
                button.setToolTip(tooltip)
                button.clicked.connect(lambda _checked=False, callback=callback: callback())
                group.addWidget(button)
                self._editing_widgets.append(button)
            root.addLayout(group)

        if on_undo_project is not None or on_redo_project is not None:
            group = QVBoxLayout()
            label = QLabel("Project History", self)
            label.setObjectName("ControlToolbarGroup")
            group.addWidget(label)
            for key, text, callback, tooltip in (
                ("undo", "Undo Project", on_undo_project, "Undo the latest project-scoped Application command."),
                ("redo", "Redo Project", on_redo_project, "Redo the latest project-scoped Application command."),
            ):
                if callback is None:
                    continue
                button = QPushButton(text, self)
                button.setObjectName("ControlToolbarHistoryAction")
                button.setToolTip(tooltip)
                button.setEnabled(False)
                button.clicked.connect(lambda _checked=False, callback=callback: callback())
                group.addWidget(button)
                self._history_widgets[key] = button
            root.addLayout(group)
        root.addStretch(1)

    def set_editing_enabled(self, enabled: bool) -> None:
        for widget in self._editing_widgets:
            widget.setEnabled(bool(enabled))

    def set_history_enabled(self, *, undo: bool, redo: bool) -> None:
        if "undo" in self._history_widgets:
            self._history_widgets["undo"].setEnabled(bool(undo))
        if "redo" in self._history_widgets:
            self._history_widgets["redo"].setEnabled(bool(redo))


__all__ = ["ControlToolbar"]
