# ============================================================
# GridForge V2 — Command Palette and Getting Started
# ============================================================
"""Searchable UIActionRouter command discovery and first-run guidance."""

from __future__ import annotations

from typing import Any

from ui.core.action_router import UIActionRouter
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
    ) -> None:
        super().__init__(parent)
        if not isinstance(action_router, UIActionRouter):
            raise TypeError("action_router must be a UIActionRouter.")
        self._router = action_router
        self.setObjectName("GridForgeCommandPalette")
        self.setWindowTitle("Command Palette")
        self.setMinimumWidth(620)
        self.resize(760, 500)
        self.setModal(True)

        title = QLabel("Search commands, tools and workspaces", self)
        self._search = _CommandSearchLineEdit(self)
        self._search.setObjectName("GridForgeCommandSearch")
        self._search.setAccessibleName("Search commands")
        self._search.setPlaceholderText("Type an action, tool, category or shortcut…")
        self._results = QListWidget(self)
        self._results.setObjectName("GridForgeCommandResults")
        self._results.setAccessibleName("Available commands")
        self._empty = QLabel("No matching actions.", self)
        self._empty.setVisible(False)
        hint = QLabel("Enter: run selected action    ↑/↓: navigate    Esc: close", self)
        self._search.navigate.connect(self._move_selection)
        self._search.dismiss.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(title)
        layout.addWidget(self._search)
        layout.addWidget(self._results, 1)
        layout.addWidget(self._empty)
        layout.addWidget(hint)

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
        action_id = item.data(Qt.ItemDataRole.UserRole)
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
        self.setMinimumWidth(680)
        self.resize(760, 520)
        self.setModal(True)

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

        actions = QHBoxLayout()
        for label, action_id in (
            ("New Project", "project.new"),
            ("Equipment Browser", "view.equipment_browser"),
            ("Study Cases", "study.cases"),
        ):
            button = QPushButton(label, self)
            button.setEnabled(self._router.is_enabled(action_id))
            button.clicked.connect(
                lambda _checked=False, selected=action_id: self._dispatch_and_close(selected)
            )
            actions.addWidget(button)
        actions.addStretch(1)
        close_button = QPushButton("Close", self)
        close_button.clicked.connect(self.reject)
        actions.addWidget(close_button)

        layout = QVBoxLayout(self)
        layout.addWidget(heading)
        layout.addWidget(guide, 1)
        layout.addLayout(actions)

    def _dispatch_and_close(self, action_id: str) -> None:
        if self._router.is_enabled(action_id):
            self._router.dispatch(action_id)
            self.accept()


__all__ = ["CommandPaletteDialog", "GettingStartedDialog"]
