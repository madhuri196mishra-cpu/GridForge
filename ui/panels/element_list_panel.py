# ============================================================
# GridForge V2 — Element List Panel
# Author: Subhendu Mishra
# ============================================================
from __future__ import annotations

from typing import Any, Callable, Iterable, Mapping

from ui.styling import resolve_style_tokens
from ui.core.qt import QLabel, QLineEdit, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, Qt


class ElementListPanelWidget(QWidget):
    """Read-only element projection synchronized with canonical selection."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("GridForgePanel_element_list")
        self.setAccessibleName("SLD Element List panel")
        self.setAccessibleDescription("Searchable read-only list of active-project electrical equipment. Selecting a row synchronizes the canonical SLD selection and Inspector after exact document activation.")
        self._rows: tuple[Mapping[str, Any], ...] = ()
        self._visible_rows: tuple[Mapping[str, Any], ...] = ()
        self._selection_manager: Any | None = None
        self._updating_selection = False

        self._search = QLineEdit(self)
        self._search.setObjectName("ElementListSearch")
        self._search.setAccessibleName("Search SLD equipment")
        self._search.setAccessibleDescription("Filter equipment by identity, name, type or status. Results remain read-only.")
        self._search.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._search.setPlaceholderText("Search equipment by ID, name, type or status…")
        self._search.setClearButtonEnabled(True)
        self._search.textChanged.connect(self._apply_filter)

        self._empty_state = QLabel("No equipment is available in this view.", self)
        self._empty_state.setObjectName("ElementListEmptyState")
        self._empty_state.setProperty("role", "emptyState")
        self._empty_state.setWordWrap(True)
        self._empty_state.setAccessibleName("Element List empty state")
        self._empty_state.setAccessibleDescription("Explains when the current equipment list is empty or no rows match the search.")

        self._table = QTableWidget(self)
        self._table.setObjectName("ElementListTable")
        self._table.setAccessibleName("SLD electrical equipment table")
        self._table.setAccessibleDescription("Read-only equipment rows with identity, name, type, nominal voltage and operating status. Use arrow keys to select a row.")
        self._table.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._table.setColumnCount(5)
        self._table.setHorizontalHeaderLabels(
            ("ID", "Name", "Type", "Nominal Voltage", "Status")
        )
        for column, description in enumerate((
            "Stable Core equipment identity.",
            "Engineering equipment name.",
            "Canonical equipment type.",
            "Nominal operating voltage with the read-model unit.",
            "Current operating status from the read model.",
        )):
            header = self._table.horizontalHeaderItem(column)
            if header is not None:
                header.setData(Qt.ItemDataRole.AccessibleDescriptionRole, description)
        self._table.setAlternatingRowColors(True)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self._table.itemSelectionChanged.connect(self._on_row_selected)

        tokens = resolve_style_tokens()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(tokens.space_sm_px, tokens.space_sm_px, tokens.space_sm_px, tokens.space_sm_px)
        title = QLabel("Element List", self)
        title.setProperty("role", "panelTitle")
        title.setAccessibleName("Element List heading")
        layout.addWidget(title)
        layout.addWidget(self._search)
        layout.addWidget(self._empty_state)
        layout.addWidget(self._table)
        self._update_empty_state()

    def bind_selection_manager(self, selection_manager: Any) -> None:
        if selection_manager is None or not callable(
            getattr(selection_manager, "select_single", None)
        ):
            raise TypeError("selection_manager must provide select_single().")
        signal = getattr(selection_manager, "selection_state_changed", None)
        if signal is None or not callable(getattr(signal, "connect", None)):
            raise TypeError("selection_manager must expose selection_state_changed().")
        self._selection_domain = getattr(selection_manager, "NODE", "node")
        if self._selection_manager is selection_manager:
            self._sync_selection_from_manager()
            return
        previous = self._selection_manager
        previous_signal = getattr(previous, "selection_state_changed", None)
        disconnect = getattr(previous_signal, "disconnect", None)
        if callable(disconnect):
            try:
                disconnect(self._on_selection_changed)
            except (RuntimeError, TypeError):
                pass
        self._selection_manager = selection_manager
        signal.connect(self._on_selection_changed)
        self._sync_selection_from_manager()

    def bind_document_activator(
        self,
        activator: Callable[[str, str, int], bool],
    ) -> None:
        """Bind row navigation to the canonical project/document activation boundary."""
        if not callable(activator):
            raise TypeError("document activator must be callable.")
        self._document_activator = activator

    def unbind_document_activator(self) -> None:
        self._document_activator = None

    def set_rows(self, rows: Iterable[Mapping[str, Any]]) -> None:
        self._rows = tuple(rows)
        self._apply_filter(self._search.text())

    def _row_values(self, row: Mapping[str, Any]) -> tuple[str, ...]:
        values = (
            row.get("id", row.get("element_id", "")),
            row.get("name", row.get("type", "Element")),
            row.get("type", ""),
            row.get("nominal_voltage", row.get("nominalVoltage", "")),
            row.get("status", "Normal"),
        )
        return tuple(str(value) for value in values)

    def _apply_filter(self, query: str = "") -> None:
        tokens = tuple(token.casefold() for token in str(query).split() if token)
        if tokens:
            filtered = tuple(
                row for row in self._rows
                if all(token in " ".join(self._row_values(row)).casefold() for token in tokens)
            )
        else:
            filtered = self._rows
        self._visible_rows = filtered
        self._updating_selection = True
        try:
            self._table.setRowCount(len(filtered))
            for index, row in enumerate(filtered):
                values = self._row_values(row)
                object_id = str(row.get("id", row.get("element_id", "")))
                document_id = str(row.get("document_id", ""))
                project_id = str(row.get("project_id", ""))
                generation = row.get("activation_generation")
                for column, value in enumerate(values):
                    item = QTableWidgetItem(value)
                    item.setData(Qt.ItemDataRole.AccessibleTextRole, value)
                    item.setData(
                        Qt.ItemDataRole.AccessibleDescriptionRole,
                        f"Equipment {object_id}; column {self._table.horizontalHeaderItem(column).text()}; "
                        f"document {document_id}; project {project_id}; activation generation {generation}. "
                        "Select the row to navigate to this exact equipment identity.",
                    )
                    self._table.setItem(index, column, item)
        finally:
            self._updating_selection = False
        self._update_empty_state()
        self._sync_selection_from_manager()

    def _update_empty_state(self) -> None:
        has_rows = bool(self._visible_rows)
        if has_rows:
            self._empty_state.setText("")
            self._empty_state.hide()
            self._table.show()
        else:
            self._empty_state.setText(
                "No equipment matches your search."
                if self._rows and self._search.text().strip()
                else "No equipment is available in this view."
            )
            self._empty_state.show()
            self._table.hide()

    def _on_selection_changed(self, *_args: Any) -> None:
        self._sync_selection_from_manager()

    def _sync_selection_from_manager(self) -> None:
        manager = self._selection_manager
        if manager is None:
            return
        getter = getattr(manager, "get_selected_ids", None)
        if not callable(getter):
            return
        selected = {str(identity) for identity in getter(domain=self._selection_domain)}
        matching_row = next(
            (
                index
                for index, row in enumerate(self._visible_rows)
                if str(row.get("id", row.get("element_id", ""))) in selected
            ),
            None,
        )
        self._updating_selection = True
        try:
            self._table.clearSelection()
            if matching_row is not None:
                self._table.selectRow(matching_row)
        finally:
            self._updating_selection = False

    def _on_row_selected(self) -> None:
        if self._updating_selection or self._selection_manager is None:
            return
        rows = self._table.selectionModel().selectedRows()
        if not rows:
            return
        row_index = rows[0].row()
        if 0 <= row_index < len(self._visible_rows):
            object_id = self._visible_rows[row_index].get(
                "id", self._visible_rows[row_index].get("element_id")
            )
            if object_id is not None:
                row = self._visible_rows[row_index]
                document_id = row.get("document_id")
                project_id = row.get("project_id")
                generation = row.get("activation_generation")
                activator = self._document_activator
                if (
                    activator is None
                    or not isinstance(document_id, str) or not document_id.strip()
                    or not isinstance(project_id, str) or not project_id.strip()
                    or isinstance(generation, bool) or not isinstance(generation, int)
                    or generation < 1
                    or activator(document_id, project_id, generation) is not True
                ):
                    self._sync_selection_from_manager()
                    return
                self._selection_manager.select_single(str(object_id), domain=self._selection_domain)


__all__ = ["ElementListPanelWidget"]
