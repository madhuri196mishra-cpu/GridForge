# ============================================================
# GridForge V2 — Messages / Events Panel
# Author: Subhendu Mishra
# ============================================================
from __future__ import annotations

from typing import Any, Callable, Iterable

from ui.core.qt import QLabel, QListWidget, QListWidgetItem, QVBoxLayout, QWidget, Qt


class MessagesPanelWidget(QWidget):
    """Presentation surface combining Application events and actionable diagnostics."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("GridForgePanel_messages")
        self._validation: tuple[str, ...] = ()
        self._validation_targets: dict[int, tuple[Any, str]] = {}
        self._events: tuple[str, ...] = ()
        self._targeted_diagnostics: tuple[tuple[str, Any, str], ...] = ()
        self._selection_manager: Any | None = None
        self._diagnostic_locator: Callable[[Any, str], bool] | None = None

        self._list = QListWidget(self)
        self._list.setObjectName("MessagesEventsList")
        self._list.itemClicked.connect(self._navigate_diagnostic)
        root = QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)
        title = QLabel("Messages / Events", self)
        title.setProperty("role", "panelTitle")
        root.addWidget(title)
        root.addWidget(self._list)

    def set_messages(self, messages: Iterable[str]) -> None:
        self.set_validation_messages(messages)

    def set_validation_messages(
        self,
        messages: Iterable[str],
        targets: Iterable[tuple[int, Any, str]] = (),
    ) -> None:
        """Replace validation rows and attach canonical navigation targets by row index."""
        self._validation = tuple(str(message) for message in messages)
        resolved: dict[int, tuple[Any, str]] = {}
        for index, identity, domain in targets:
            if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(self._validation):
                raise ValueError("validation target index must identify an existing message row.")
            if identity is None or not isinstance(domain, str) or not domain.strip():
                raise ValueError("validation target identity and domain are required.")
            resolved[index] = (identity, domain.strip())
        self._validation_targets = resolved
        self._render()

    def set_event_messages(self, messages: Iterable[str]) -> None:
        self._events = tuple(str(message) for message in messages)
        self._render()

    def bind_diagnostic_navigation(
        self,
        selection_manager: Any,
        locator: Callable[[Any, str], bool],
    ) -> None:
        if selection_manager is None or not callable(getattr(selection_manager, "select_single", None)):
            raise TypeError("selection_manager must provide select_single().")
        if not callable(locator):
            raise TypeError("diagnostic locator must be callable.")
        self._selection_manager = selection_manager
        self._diagnostic_locator = locator

    def append_message(self, message: str) -> None:
        self._events = (*self._events, str(message))
        self._render()

    def append_targeted_diagnostic(self, message: str, identity: Any, domain: str) -> None:
        if not isinstance(message, str) or not message.strip():
            raise ValueError("diagnostic message must be non-empty.")
        if identity is None or not isinstance(domain, str) or not domain.strip():
            raise ValueError("diagnostic target identity and domain are required.")
        self._targeted_diagnostics = (
            *self._targeted_diagnostics,
            (message.strip(), identity, domain.strip()),
        )
        self._render()

    def _navigate_diagnostic(self, item: QListWidgetItem) -> None:
        target = item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(target, tuple) or len(target) != 2:
            return
        identity, domain = target
        manager = self._selection_manager
        locator = self._diagnostic_locator
        if manager is None or locator is None:
            return
        # Resolve against the active SLD scene before changing selection. A
        # retained diagnostic from another document must not select stale data.
        resolved = locator(identity, domain)
        if resolved is False or resolved is None:
            self.append_message(
                "Diagnostic target is no longer visible in the active SLD document."
            )
            return
        # A locator may resolve a richer endpoint identity to the canonical
        # selectable SLD object. For example, a Bus attachment focuses its
        # exact anchor while the SelectionManager selects the owning Bus node.
        if isinstance(resolved, tuple):
            if len(resolved) != 2 or resolved[0] is None or not isinstance(resolved[1], str) or not resolved[1].strip():
                self.append_message("Diagnostic target could not be resolved to a selectable SLD object.")
                return
            selection_identity, selection_domain = resolved
        else:
            selection_identity, selection_domain = identity, domain
        manager.select_single(selection_identity, domain=selection_domain)

    def _render(self) -> None:
        self._list.clear()
        for index, message in enumerate(self._validation):
            item = QListWidgetItem(message)
            target = self._validation_targets.get(index)
            if target is not None:
                item.setData(Qt.ItemDataRole.UserRole, target)
                item.setToolTip("Select and focus the affected SLD object.")
            self._list.addItem(item)
        if self._events:
            self._list.addItems(self._events)
        for message, identity, domain in self._targeted_diagnostics:
            item = QListWidgetItem(message)
            item.setData(Qt.ItemDataRole.UserRole, (identity, domain))
            item.setToolTip("Select and focus the affected SLD object.")
            self._list.addItem(item)


__all__ = ["MessagesPanelWidget"]
