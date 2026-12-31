# ============================================================
# GridForge V2 — SLD Document Tabs
# ============================================================
"""Presentation-only SLD document tab strip.

The tab strip never owns SLD documents. It displays the canonical
ProjectWorkspaceLifecycle/DocumentManager registry and emits user intent
through injected callbacks.
"""

from __future__ import annotations

from typing import Any, Callable

from ui.styling import resolve_style_tokens
from ui.core.qt import QHBoxLayout, QTabBar, QToolButton, QWidget, Qt


class SLDDocumentTabs(QWidget):
    """Dedicated SLD document-tab presentation over the canonical registry."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._document_manager: Any | None = None
        self._activate_callback: Callable[[str], Any] | None = None
        self._new_callback: Callable[[], Any] | None = None
        self._close_callback: Callable[[str], Any] | None = None
        self._disposed = False
        self._reordering = False

        self._tabs = QTabBar(self)
        self._tabs.setAccessibleName("Open SLD documents")
        self._tabs.setAccessibleDescription(
            "Switch between open SLD documents with Left and Right arrows. "
            "Use the tab close control to request document closure."
        )
        self._tabs.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._tabs.setMovable(True)
        self._tabs.setTabsClosable(True)
        self._tabs.setDocumentMode(True)
        self._current_changed_callback = self._on_current_tab_changed
        self._tab_close_callback = self._on_tab_close_requested
        self._tab_moved_callback = self._on_tab_moved
        self._tabs.currentChanged.connect(self._current_changed_callback)
        self._tabs.tabCloseRequested.connect(self._tab_close_callback)
        self._tabs.tabMoved.connect(self._tab_moved_callback)

        self._new_button = QToolButton(self)
        self._new_button.setText("+")
        self._new_button.setAccessibleName("New SLD document")
        self._new_button.setAccessibleDescription("Create a new SLD document in the active project.")
        self._new_button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._new_button.setToolTip("New SLD Document")
        self._new_button.setAutoRaise(True)
        self._new_clicked_callback = self._on_new_clicked
        self._new_button.clicked.connect(self._new_clicked_callback)

        tokens = resolve_style_tokens()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(tokens.space_xs_px, tokens.space_compact_px, tokens.space_xs_px, tokens.space_compact_px)
        layout.setSpacing(tokens.space_compact_px)
        layout.addWidget(self._tabs, 1)
        layout.addWidget(self._new_button, 0)
        QWidget.setTabOrder(self._tabs, self._new_button)

        self.setObjectName("SLDDocumentTabs")
        self.setAccessibleName("SLD document navigation")
        self.setAccessibleDescription("Open document tabs and the command to create a new SLD document.")

    @property
    def tab_bar(self) -> QTabBar:
        return self._tabs

    @property
    def is_disposed(self) -> bool:
        return self._disposed

    def bind(
        self,
        document_manager: Any,
        *,
        activate: Callable[[str], Any],
        new_document: Callable[[], Any],
        close_document: Callable[[str], Any],
    ) -> None:
        if self._disposed:
            raise RuntimeError("Cannot bind a disposed SLDDocumentTabs widget.")
        if document_manager is None:
            raise TypeError("document_manager is required.")
        for callback in (activate, new_document, close_document):
            if not callable(callback):
                raise TypeError("SLD document tab callbacks must be callable.")
        self.unbind()
        self._document_manager = document_manager
        self._activate_callback = activate
        self._new_callback = new_document
        self._close_callback = close_document
        self.refresh()

    def unbind(
        self,
        *,
        document_manager: Any | None = None,
        activate: Callable[[str], Any] | None = None,
        new_document: Callable[[], Any] | None = None,
        close_document: Callable[[str], Any] | None = None,
    ) -> bool:
        """Clear only the exact document manager/callback binding still installed."""
        if self._disposed or self._document_manager is None:
            return False
        expected = (document_manager, activate, new_document, close_document)
        current = (
            self._document_manager,
            self._activate_callback,
            self._new_callback,
            self._close_callback,
        )
        if any(value is not None and value is not actual for value, actual in zip(expected, current)):
            return False
        self._document_manager = None
        self._activate_callback = None
        self._new_callback = None
        self._close_callback = None
        previous = self._tabs.blockSignals(True)
        try:
            self._remove_all_tabs()
        finally:
            self._tabs.blockSignals(previous)
        return True

    def dispose(self) -> None:
        """Idempotently release document manager and external command callbacks."""
        if self._disposed:
            return
        self._disposed = True
        for signal, callback in (
            (self._tabs.currentChanged, self._current_changed_callback),
            (self._tabs.tabCloseRequested, self._tab_close_callback),
            (self._tabs.tabMoved, self._tab_moved_callback),
            (self._new_button.clicked, self._new_clicked_callback),
        ):
            try:
                signal.disconnect(callback)
            except (RuntimeError, TypeError):
                pass
        self._document_manager = None
        self._activate_callback = None
        self._new_callback = None
        self._close_callback = None
        self._remove_all_tabs()

    def _remove_all_tabs(self) -> None:
        """Remove presentation tabs using the supported QTabBar API."""
        while self._tabs.count() > 0:
            self._tabs.removeTab(self._tabs.count() - 1)

    def refresh(self) -> None:
        if self._disposed:
            return
        manager = self._document_manager
        previous_reordering = self._reordering
        previous_blocked = self._tabs.blockSignals(True)
        self._reordering = True
        try:
            self._remove_all_tabs()
            if manager is None:
                return

            active_id = getattr(manager, "active_document_id", None)
            documents = tuple(manager.documents())
            active_index = -1
            for document in documents:
                document_id = str(document.document_id)
                label = str(getattr(document, "name", "Untitled SLD"))
                is_dirty = getattr(manager, "is_dirty", None)
                if callable(is_dirty) and bool(is_dirty(document.document_id)):
                    label += " *"
                index = self._tabs.addTab(label)
                self._tabs.setTabData(index, document_id)
                self._tabs.setTabToolTip(index, f"{label} — document ID: {document_id}")
                self._tabs.setTabWhatsThis(
                    index,
                    f"SLD document {label}; document ID {document_id}; "
                    f"{'unsaved changes' if label.endswith(' *') else 'no dirty marker reported'}. "
                    "Select this tab to activate the document through the workspace lifecycle."
                )
                if document.document_id == active_id:
                    active_index = index

            # Do not implicitly select the first document when the manager
            # has no active document or its active ID is absent from the list.
            self._tabs.setCurrentIndex(active_index)
        finally:
            self._tabs.blockSignals(previous_blocked)
            self._reordering = previous_reordering

    def _document_id_at(self, index: int) -> str | None:
        if isinstance(index, bool) or not isinstance(index, int):
            return None
        if index < 0 or index >= self._tabs.count():
            return None
        data = self._tabs.tabData(index)
        if not isinstance(data, str) or not data.strip():
            return None
        return data.strip()

    def _on_current_tab_changed(self, index: int) -> None:
        """Route mouse and keyboard tab changes through the same lifecycle callback."""
        if self._disposed or self._reordering:
            return
        manager = self._document_manager
        callback = self._activate_callback
        document_id = self._document_id_at(index)
        if manager is None or callback is None or document_id is None:
            return
        # Ignore stale tab payloads and already-active selections. Refresh and
        # reorder paths preserve manager authority and must not reactivate it.
        documents = tuple(manager.documents())
        if not any(str(document.document_id) == document_id for document in documents):
            return
        if document_id == getattr(manager, "active_document_id", None):
            return
        callback(document_id)

    def _on_new_clicked(self) -> None:
        if not self._disposed and self._new_callback is not None:
            self._new_callback()

    def _on_tab_close_requested(self, index: int) -> None:
        if self._disposed:
            return
        document_id = self._document_id_at(index)
        if document_id is not None and self._close_callback is not None:
            self._close_callback(document_id)

    def _on_tab_moved(self, from_index: int, to_index: int) -> None:
        if self._disposed or self._reordering or self._document_manager is None:
            return
        document_id = self._document_id_at(to_index)
        if document_id is None:
            return
        self._document_manager.move(document_id, to_index)
        self.refresh()


__all__ = ["SLDDocumentTabs"]
