# ============================================================
# GridForge V2 — Command Palette and Getting Started
# ============================================================
"""Searchable UIActionRouter command discovery and first-run guidance."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from typing import Any

from ui.core.action_router import UIActionRouter
from ui.styling import resolve_style_tokens
from ui.core.qt import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    Qt,
    Signal,
    QWidget,
)


class _CommandSearchLineEdit(QLineEdit):
    """Keep arrow navigation and Escape predictable while the query has focus."""

    navigate = Signal(int)
    dismiss = Signal()

    def keyPressEvent(self, event: Any) -> None:
        if event.key() == Qt.Key.Key_Down:
            self.navigate.emit(1)
            event.accept()
            return
        if event.key() == Qt.Key.Key_Up:
            self.navigate.emit(-1)
            event.accept()
            return
        if event.key() == Qt.Key.Key_Escape:
            self.dismiss.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class CommandPaletteDialog(QDialog):
    """Search canonical action metadata and dispatch through UIActionRouter."""

    def __init__(
        self,
        action_router: UIActionRouter,
        *,
        parent: QWidget | None = None,
        equipment_search: Callable[[str], Iterable[Mapping[str, object]]] | None = None,
        on_equipment_selected: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__(parent)
        if not isinstance(action_router, UIActionRouter):
            raise TypeError("action_router must be a UIActionRouter.")
        if equipment_search is not None and not callable(equipment_search):
            raise TypeError("equipment_search must be callable or None.")
        if on_equipment_selected is not None and not callable(on_equipment_selected):
            raise TypeError("on_equipment_selected must be callable or None.")
        self._router = action_router
        self._equipment_search = equipment_search
        self._on_equipment_selected = on_equipment_selected
        self.setObjectName("GridForgeCommandPalette")
        self.setWindowTitle("Command Palette")
        self.setMinimumWidth(resolve_style_tokens().command_palette_min_width_px)
        self.resize(760, 500)
        self.setModal(True)
        self.setAccessibleName("GridForge command palette")
        self.setAccessibleDescription("Search and dispatch canonical application commands, tools and workspaces.")
        self.setFocusPolicy(Qt.StrongFocus)

        title = QLabel("Search commands, tools and workspaces", self)
        self._search = _CommandSearchLineEdit(self)
        self._search.setObjectName("GridForgeCommandSearch")
        self._search.setAccessibleName("Search commands")
        self._search.setAccessibleDescription("Filter available commands by action, tool, workspace, category or shortcut.")
        self._search.setFocusPolicy(Qt.StrongFocus)
        self._search.setPlaceholderText("Type an action, tool, category or shortcut…")
        self._results = QListWidget(self)
        self._results.setObjectName("GridForgeCommandResults")
        self._results.setAccessibleName("Available commands")
        self._results.setAccessibleDescription("Matching canonical actions. Use Up and Down to move and Enter to dispatch the selected action.")
        self._results.setFocusPolicy(Qt.StrongFocus)
        self._empty = QLabel("No matching actions.", self)
        self._empty.setAccessibleName("Command search status")
        self._empty.setVisible(False)
        hint = QLabel("Enter: run selected action    ↑/↓: navigate    Esc: close", self)
        hint.setAccessibleName("Command palette keyboard instructions")
        hint.setAccessibleDescription("Keyboard instructions for selecting, dispatching and closing commands.")
        self._search.navigate.connect(self._move_selection)
        self._search.dismiss.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(title)
        layout.addWidget(self._search)
        layout.addWidget(self._results, 1)
        layout.addWidget(self._empty)
        layout.addWidget(hint)
        QWidget.setTabOrder(self._search, self._results)

        self._search.textChanged.connect(self._refresh_results)
        self._search.returnPressed.connect(self._dispatch_current)
        self._results.itemActivated.connect(self._dispatch_item)
        self._refresh_results("")
        self._search.setFocus()

    def _refresh_results(self, query: str) -> None:
        terms = tuple(part for part in str(query).casefold().split() if part)
        ranked: list[tuple[int, str, Any]] = []
        for definition in self._router.definitions.values():
            if definition.action_id == "help.command_palette":
                continue
            corpus = " ".join(
                (
                    definition.title,
                    definition.description,
                    definition.category,
                    definition.scope,
                    definition.action_id,
                    definition.shortcut or "",
                )
            ).casefold()
            if terms and not all(term in corpus for term in terms):
                continue
            title = definition.title.casefold()
            score = (
                0 if not terms or title.startswith(" ".join(terms))
                else 1 if terms and all(term in title for term in terms)
                else 2
            )
            ranked.append((score, title, definition))

        ranked.sort(
            key=lambda value: (
                value[0],
                value[2].category.casefold(),
                value[1],
                value[2].action_id,
            )
        )
        self._results.clear()
        first_enabled_row: int | None = None
        for _score, _title, definition in ranked:
            enabled = self._router.is_enabled(definition.action_id)
            details = [definition.category.replace("_", " ").title(), definition.scope.title()]
            if definition.shortcut:
                details.append(definition.shortcut)
            if not enabled:
                details.append("Unavailable here")
            item = QListWidgetItem(
                f"{definition.title}    ·    {'  ·  '.join(details)}"
            )
            item.setData(Qt.ItemDataRole.UserRole, definition.action_id)
            item.setToolTip(
                f"{definition.description}\nAction: {definition.action_id}"
                + ("" if enabled else "\nUnavailable in the current workspace or selection.")
            )
            flags = item.flags()
            if enabled:
                flags |= Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
                if first_enabled_row is None:
                    first_enabled_row = self._results.count()
            else:
                flags &= ~Qt.ItemFlag.ItemIsEnabled
            item.setFlags(flags)
            self._results.addItem(item)

        if terms and self._equipment_search is not None:
            try:
                equipment_rows = tuple(self._equipment_search(" ".join(terms)))
            except (RuntimeError, ValueError, TypeError):
                equipment_rows = ()
            for row in equipment_rows:
                if not isinstance(row, Mapping):
                    continue
                equipment_id = row.get("id")
                name = row.get("name")
                element_type = row.get("type")
                if not all(isinstance(value, str) and value.strip() for value in (equipment_id, name, element_type)):
                    continue
                item = QListWidgetItem(
                    f"{name}    ·    Equipment    ·    {element_type}    ·    {equipment_id}"
                )
                item.setData(Qt.ItemDataRole.UserRole, "equipment")
                item.setData(Qt.ItemDataRole.UserRole + 1, equipment_id)
                item.setToolTip(f"Find {name} in the SLD workspace.\nEquipment ID: {equipment_id}")
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                self._results.addItem(item)

        has_results = self._results.count() > 0
        self._results.setVisible(has_results)
        self._empty.setVisible(not has_results)
        if has_results:
            self._results.setCurrentRow(
                first_enabled_row if first_enabled_row is not None else 0
            )

    def _move_selection(self, direction: int) -> None:
        count = self._results.count()
        if count <= 0:
            return
        current = self._results.currentRow()
        start = current if current >= 0 else (-1 if direction > 0 else count)
        for offset in range(1, count + 1):
            row = (start + direction * offset) % count
            item = self._results.item(row)
            if item is not None and item.flags() & Qt.ItemFlag.ItemIsEnabled:
                self._results.setCurrentRow(row)
                return

    def _dispatch_current(self) -> None:
        self._dispatch_item(self._results.currentItem())

    def _dispatch_item(self, item: QListWidgetItem | None) -> None:
        if item is None or not (item.flags() & Qt.ItemFlag.ItemIsEnabled):
            return
        result_kind = item.data(Qt.ItemDataRole.UserRole)
        if result_kind == "equipment":
            equipment_id = item.data(Qt.ItemDataRole.UserRole + 1)
            if not isinstance(equipment_id, str) or not equipment_id.strip():
                return
            if self._on_equipment_selected is None:
                return
            self._on_equipment_selected(equipment_id)
            self.accept()
            return
        action_id = result_kind
        if not isinstance(action_id, str) or not action_id.strip():
            return
        if not self._router.is_enabled(action_id):
            return
        self._router.dispatch(action_id)
        self.accept()


class GettingStartedDialog(QDialog):
    """Concise first-run engineering workflow using existing routed actions."""

    def __init__(
        self,
        action_router: UIActionRouter,
        *,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        if not isinstance(action_router, UIActionRouter):
            raise TypeError("action_router must be a UIActionRouter.")
        self._router = action_router
        self.setObjectName("GridForgeGettingStarted")
        self.setWindowTitle("Getting Started with GridForge")
        self.setMinimumWidth(resolve_style_tokens().getting_started_min_width_px)
        self.resize(760, 520)
        self.setModal(True)
        self.setAccessibleName("GridForge getting started guide")
        self.setAccessibleDescription("First-run guide to creating a project, building an SLD, configuring engineering workspaces and reviewing study results.")
        self.setFocusPolicy(Qt.StrongFocus)

        heading = QLabel("Start an electrical engineering project", self)
        heading.setObjectName("GridForgeGettingStartedHeading")
        guide = QLabel(
            "1. Create or open a project from File.\n\n"
            "2. In the SLD workspace, use the Equipment tab to find buses, sources, "
            "transformers, switchgear, loads and measurement devices. Place them on "
            "the one-line diagram using the Tool Shelf.\n\n"
            "3. Connect verified electrical terminals with Wire. Use the Layers tab "
            "to organize the drawing and the Properties Inspector to inspect and "
            "configure the selected object.\n\n"
            "4. Continue the engineering lifecycle in the Instrumentation, "
            "Protection and Control workspaces. Keep physical wiring and logical "
            "signals traceable to their canonical project objects.\n\n"
            "5. Open Study Cases, configure an applicable study, run it and review "
            "the published results in the Study workspace.\n\n"
            "6. Review Messages and study results, then use File → Save Project "
            "to preserve the engineering project package.",
            self,
        )
        guide.setWordWrap(True)
        guide.setAlignment(Qt.AlignmentFlag.AlignTop)
        guide.setObjectName("GridForgeGettingStartedGuide")
        guide.setAccessibleName("GridForge engineering workflow guide")
        guide.setAccessibleDescription("Six-step guide to project creation, SLD equipment and wiring, instrumentation, Protection, Control, Study Cases, diagnostics and saving.")

        actions = QHBoxLayout()
        action_buttons: list[QPushButton] = []
        for label, action_id in (
            ("New Project", "project.new"),
            ("Equipment Browser", "view.equipment_browser"),
            ("Study Cases", "study.cases"),
        ):
            button = QPushButton(label, self)
            button.setEnabled(self._router.is_enabled(action_id))
            button.setAccessibleName(label)
            button.setAccessibleDescription(f"Dispatch the {label} action through the canonical application action router.")
            button.setFocusPolicy(Qt.StrongFocus)
            button.clicked.connect(
                lambda _checked=False, selected=action_id: self._dispatch_and_close(selected)
            )
            actions.addWidget(button)
            action_buttons.append(button)
        actions.addStretch(1)
        close_button = QPushButton("Close", self)
        close_button.setAccessibleName("Close getting started guide")
        close_button.setAccessibleDescription("Close this guide without dispatching an application action.")
        close_button.setFocusPolicy(Qt.StrongFocus)
        close_button.clicked.connect(self.reject)
        actions.addWidget(close_button)
        focus_sequence = (*action_buttons, close_button)
        for previous, current in zip(focus_sequence, focus_sequence[1:]):
            QWidget.setTabOrder(previous, current)

        layout = QVBoxLayout(self)
        layout.addWidget(heading)
        layout.addWidget(guide, 1)
        layout.addLayout(actions)

    def _dispatch_and_close(self, action_id: str) -> None:
        if self._router.is_enabled(action_id):
            self._router.dispatch(action_id)
            self.accept()


__all__ = ["CommandPaletteDialog", "GettingStartedDialog"]
