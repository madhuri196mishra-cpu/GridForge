# ============================================================
# GridForge V2 — Messages / Events Panel
# Author: Subhendu Mishra
# ============================================================
from __future__ import annotations

import re
from typing import Any, Callable, Iterable

from ui.styling.presentation_style import resolve_style_tokens, token_color

from ui.core.qt import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
    Qt,
)


class MessagesPanelWidget(QWidget):
    """Project-scoped event and diagnostic surface with searchable, bounded history."""

    _MAX_EVENT_ROWS = 500
    _MAX_ROUTED_ROWS_PER_SOURCE = 250
    _MAX_TARGETED_ROWS = 250
    _ROLE_SEVERITY = Qt.ItemDataRole.UserRole + 1
    _ROLE_STREAM = Qt.ItemDataRole.UserRole + 2
    _ROLE_SOURCE = Qt.ItemDataRole.UserRole + 3
    _ROLE_OBJECT = Qt.ItemDataRole.UserRole + 4
    _ROLE_CODE = Qt.ItemDataRole.UserRole + 5

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("GridForgePanel_messages")
        self.setAccessibleName("Messages and diagnostics panel")
        self.setAccessibleDescription("Search, filter and navigate project-scoped application messages and engineering diagnostics.")
        self._validation: tuple[str, ...] = ()
        self._validation_targets: dict[
            int, tuple[Any, str, str | None, str | None, int | None]
        ] = {}
        self._events: tuple[str, ...] = ()
        self._targeted_diagnostics: tuple[tuple[str, Any, str], ...] = ()
        self._selection_manager: Any | None = None
        self._diagnostic_locator: Callable[[Any, str], bool] | None = None
        self._diagnostic_document_activator: Callable[[str, str, int], bool] | None = None
        self._diagnostic_router: Any | None = None
        self._routed_diagnostic_handlers: dict[str, Callable[[dict[str, Any]], Any]] = {}
        self._routed_diagnostics: dict[str, tuple[dict[str, Any], ...]] = {}
        self._disposed = False

        self._search = QLineEdit(self)
        self._search.setObjectName("MessagesSearch")
        self._search.setPlaceholderText("Search message, source, object or diagnostic code")
        self._search.setAccessibleName("Search messages and diagnostics")
        self._search.setAccessibleDescription(
            "Search visible message text and diagnostic source, object identity or code."
        )
        self._search.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._search.textChanged.connect(self._apply_filters)

        self._severity_filter = QComboBox(self)
        self._severity_filter.setObjectName("MessagesSeverityFilter")
        self._severity_filter.setAccessibleName("Filter messages by severity")
        self._severity_filter.setAccessibleDescription("Filter messages by diagnostic severity from debug through critical, or include unspecified severity.")
        self._severity_filter.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._severity_filter.addItems(
            ["All severities", "DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL", "UNSPECIFIED"]
        )
        self._severity_filter.currentTextChanged.connect(self._apply_filters)

        self._stream_filter = QComboBox(self)
        self._stream_filter.setObjectName("MessagesStreamFilter")
        self._stream_filter.setAccessibleName("Filter messages by stream")
        self._stream_filter.setAccessibleDescription("Filter messages by validation, application event, Control, Protection or legacy diagnostic stream.")
        self._stream_filter.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._stream_filter.addItem("All streams", "all")
        self._stream_filter.addItem("Validation", "validation")
        self._stream_filter.addItem("Application events", "event")
        self._stream_filter.addItem("Control", "control")
        self._stream_filter.addItem("Protection", "protection")
        self._stream_filter.addItem("Legacy targeted", "targeted_diagnostic")
        self._stream_filter.currentIndexChanged.connect(self._apply_filters)

        self._source_filter = QComboBox(self)
        self._source_filter.setObjectName("MessagesSourceFilter")
        self._source_filter.setAccessibleName("Filter messages by source")
        self._source_filter.setAccessibleDescription("Filter messages by the originating subsystem or source.")
        self._source_filter.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._source_filter.addItem("All sources", "all")
        self._source_filter.currentIndexChanged.connect(self._apply_filters)

        self._list = QListWidget(self)
        self._list.setObjectName("MessagesEventsList")
        self._list.setAccessibleName("Messages and diagnostics")
        self._list.setAccessibleDescription(
            "Project-scoped Application events and engineering diagnostics. Filter by severity, "
            "stream or source; search also matches subsystem, object identity and diagnostic code. "
            "Activate an SLD, Control or Protection diagnostic to navigate to its exact current target."
        )
        self._list.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._list.setWordWrap(True)
        self._list.setAlternatingRowColors(True)
        self._list.setUniformItemSizes(False)
        self._list.setSpacing(resolve_style_tokens().space_xs_px)
        self._list.itemClicked.connect(self._navigate_diagnostic)
        self._list.itemActivated.connect(self._navigate_diagnostic)

        self._navigate_button = QPushButton("Navigate to selected diagnostic", self)
        self._navigate_button.setObjectName("NavigateSelectedDiagnostic")
        self._navigate_button.setAccessibleName("Navigate to selected diagnostic")
        self._navigate_button.setAccessibleDescription(
            "Activate the selected diagnostic's exact current SLD, Control or Protection target. "
            "Unavailable or stale targets remain non-navigable."
        )
        self._navigate_button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._navigate_button.setEnabled(False)
        self._navigate_button.clicked.connect(self._navigate_selected_diagnostic)
        self._list.currentItemChanged.connect(self._on_current_item_changed)

        self._navigation_feedback = QLabel("No diagnostic navigation feedback.", self)
        self._navigation_feedback.setObjectName("MessagesNavigationFeedback")
        self._navigation_feedback.setAccessibleName("Diagnostic navigation feedback")
        self._navigation_feedback.setAccessibleDescription(
            "Reports whether the selected diagnostic target was reached or why navigation was rejected. "
            "When focus moves here, review the message before choosing another diagnostic."
        )
        self._navigation_feedback.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._navigation_feedback.setWordWrap(True)
        self._navigation_feedback.setProperty("role", "status")

        self._selection_context = QLabel("Select a message to review its diagnostic context.", self)
        self._selection_context.setObjectName("MessagesSelectionContext")
        self._selection_context.setWordWrap(True)
        self._selection_context.setAccessibleName("Selected diagnostic context")
        self._selection_context.setAccessibleDescription(
            "Shows the selected message severity, source, affected object and diagnostic code."
        )

        self._count = QLabel("0 messages", self)
        self._count.setObjectName("MessagesResultCount")
        self._count.setAccessibleName("Visible message count")

        tokens = resolve_style_tokens()
        root = QVBoxLayout(self)
        root.setContentsMargins(
            tokens.space_sm_px,
            tokens.space_sm_px,
            tokens.space_sm_px,
            tokens.space_sm_px,
        )
        root.setSpacing(tokens.space_sm_px)
        title = QLabel("Messages / Events", self)
        title.setProperty("role", "panelTitle")
        title.setAccessibleName("Messages and Events")
        title.setAccessibleDescription("Project-scoped engineering messages, events and actionable diagnostics.")
        root.addWidget(title)
        root.addWidget(self._search)
        filters = QVBoxLayout()
        filters.setSpacing(tokens.space_xs_px)
        filter_row = QHBoxLayout()
        filter_row.setSpacing(tokens.space_xs_px)
        filter_row.addWidget(self._severity_filter, 1)
        filter_row.addWidget(self._stream_filter, 2)
        filters.addLayout(filter_row)
        filters.addWidget(self._source_filter)
        root.addLayout(filters)
        root.addWidget(self._list)
        root.addWidget(self._selection_context)
        root.addWidget(self._navigate_button)
        root.addWidget(self._navigation_feedback)
        root.addWidget(self._count)
        self._count.setAccessibleDescription(
            "Shows the number of matching messages and the visible critical, error and warning totals after all active filters."
        )
        for previous, current in zip(
            (self._search, self._severity_filter, self._stream_filter, self._source_filter),
            (self._severity_filter, self._stream_filter, self._source_filter, self._list),
        ):
            QWidget.setTabOrder(previous, current)
        QWidget.setTabOrder(self._list, self._navigate_button)
        QWidget.setTabOrder(self._navigate_button, self._navigation_feedback)
        QWidget.setTabOrder(self._navigation_feedback, self._count)

    def set_messages(self, messages: Iterable[str]) -> None:
        self.set_validation_messages(messages)

    def set_validation_messages(
        self,
        messages: Iterable[str],
        targets: Iterable[tuple[Any, ...]] = (),
    ) -> None:
        """Replace current validation rows and attach canonical navigation targets by row index."""
        self._validation = tuple(str(message) for message in messages)
        resolved: dict[
            int, tuple[Any, str, str | None, str | None, int | None]
        ] = {}
        for target in targets:
            if not isinstance(target, tuple) or len(target) not in {3, 4, 6}:
                raise ValueError(
                    "validation targets must contain index, identity, domain, and "
                    "optional document ID plus project ID and activation generation."
                )
            index, identity, domain = target[:3]
            document_id = target[3] if len(target) >= 4 else None
            project_id = target[4] if len(target) == 6 else None
            activation_generation = target[5] if len(target) == 6 else None
            if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(self._validation):
                raise ValueError("validation target index must identify an existing message row.")
            if identity is None or not isinstance(domain, str) or not domain.strip():
                raise ValueError("validation target identity and domain are required.")
            if document_id is not None and (not isinstance(document_id, str) or not document_id.strip()):
                raise ValueError("validation target document ID must be non-empty when supplied.")
            if len(target) == 6 and (
                not isinstance(project_id, str)
                or not project_id.strip()
                or isinstance(activation_generation, bool)
                or not isinstance(activation_generation, int)
                or activation_generation < 1
            ):
                raise ValueError("document navigation provenance must include project ID and positive activation generation.")
            resolved[index] = (
                identity,
                domain.strip(),
                document_id.strip() if isinstance(document_id, str) else None,
                project_id.strip() if isinstance(project_id, str) else None,
                activation_generation if isinstance(activation_generation, int) else None,
            )
        self._validation_targets = resolved
        self._render()

    def set_event_messages(self, messages: Iterable[str]) -> None:
        """Retain the newest bounded event history for the active project activation."""
        self._events = tuple(str(message) for message in messages)[-self._MAX_EVENT_ROWS:]
        self._render()

    @property
    def is_disposed(self) -> bool:
        return self._disposed

    def _require_active(self) -> None:
        if self._disposed:
            raise RuntimeError("MessagesPanelWidget has been disposed.")

    def bind_diagnostic_navigation(
        self,
        selection_manager: Any,
        locator: Callable[[Any, str], bool],
        *,
        document_activator: Callable[[str, str, int], bool] | None = None,
    ) -> None:
        self._require_active()
        if selection_manager is None or not callable(getattr(selection_manager, "select_single", None)):
            raise TypeError("selection_manager must provide select_single().")
        if not callable(locator):
            raise TypeError("diagnostic locator must be callable.")
        if document_activator is not None and not callable(document_activator):
            raise TypeError("document_activator must be callable or None.")
        self._selection_manager = selection_manager
        self._diagnostic_locator = locator
        self._diagnostic_document_activator = document_activator
        self._update_navigation_action_state()

    def bind_diagnostic_navigation_router(self, router: Any) -> None:
        self._require_active()
        if router is None or not callable(getattr(router, "navigate", None)):
            raise TypeError("diagnostic router must provide navigate().")
        self._diagnostic_router = router
        self._update_navigation_action_state()

    def bind_routed_diagnostic_handler(self, workspace_id: str, handler: Callable[[dict[str, Any]], Any]) -> None:
        self._require_active()
        if workspace_id not in {"control", "protection"} or not callable(handler):
            raise ValueError("routed diagnostic handler must target Control or Protection.")
        self._routed_diagnostic_handlers[workspace_id] = handler
        self._update_navigation_action_state()

    def unbind_diagnostic_navigation(
        self,
        *,
        selection_manager: Any | None = None,
        locator: Callable[[Any, str], bool] | None = None,
        document_activator: Callable[[str, str, int], bool] | None = None,
    ) -> bool:
        """Release navigation callbacks only while all supplied owner identities match."""
        if self._disposed:
            return False
        expected = (selection_manager, locator, document_activator)
        current = (
            self._selection_manager,
            self._diagnostic_locator,
            self._diagnostic_document_activator,
        )
        if any(value is not None and value is not actual for value, actual in zip(expected, current)):
            return False
        self._selection_manager = None
        self._diagnostic_locator = None
        self._diagnostic_document_activator = None
        self._update_navigation_action_state()
        return True

    def unbind_diagnostic_navigation_router(self, router: Any | None = None) -> bool:
        if self._disposed or self._diagnostic_router is None:
            return False
        if router is not None and self._diagnostic_router is not router:
            return False
        self._diagnostic_router = None
        self._update_navigation_action_state()
        return True

    def unbind_routed_diagnostic_handler(
        self,
        workspace_id: str,
        handler: Callable[[dict[str, Any]], Any] | None = None,
    ) -> bool:
        if self._disposed:
            return False
        current = self._routed_diagnostic_handlers.get(workspace_id)
        if current is None or (handler is not None and current is not handler):
            return False
        del self._routed_diagnostic_handlers[workspace_id]
        self._update_navigation_action_state()
        return True

    def dispose(self) -> None:
        """Idempotently release external navigation bindings; never mutate engineering state."""
        if self._disposed:
            return
        self._disposed = True
        self._selection_manager = None
        self._diagnostic_locator = None
        self._diagnostic_document_activator = None
        self._diagnostic_router = None
        self._routed_diagnostic_handlers.clear()
        self._routed_diagnostics.clear()
        self._validation_targets.clear()
        self._targeted_diagnostics = ()
        self._navigate_button.setEnabled(False)
        self._navigate_button.setToolTip("This Messages panel has been disposed.")
        self._navigation_feedback.setText(
            "Messages panel disposed; diagnostic navigation is unavailable."
        )

    def set_routed_diagnostics(self, source: str, entries: Iterable[dict[str, Any]]) -> None:
        self._require_active()
        if not isinstance(source, str) or not source.strip():
            raise ValueError("diagnostic source must be non-empty.")
        normalized = []
        for entry in entries:
            if not isinstance(entry, dict):
                raise TypeError("routed diagnostic entries must be dictionaries.")
            workspace_id = entry.get("workspace_id")
            project_id = entry.get("project_id")
            generation = entry.get("activation_generation")
            if (
                workspace_id not in {"control", "protection"}
                or not isinstance(project_id, str) or not project_id.strip()
                or isinstance(generation, bool) or not isinstance(generation, int) or generation < 1
            ):
                continue
            normalized.append(dict(entry))
        self._routed_diagnostics[source.strip()] = tuple(normalized[-self._MAX_ROUTED_ROWS_PER_SOURCE:])
        self._render()

    def append_message(self, message: str) -> None:
        self._events = (*self._events, str(message))[-self._MAX_EVENT_ROWS:]
        self._render()

    def clear_targeted_diagnostics(self) -> None:
        """Discard navigation targets owned by the outgoing project/document."""
        if not self._targeted_diagnostics:
            return
        self._targeted_diagnostics = ()
        self._render()

    def append_targeted_diagnostic(self, message: str, identity: Any, domain: str) -> None:
        if not isinstance(message, str) or not message.strip():
            raise ValueError("diagnostic message must be non-empty.")
        if identity is None or not isinstance(domain, str) or not domain.strip():
            raise ValueError("diagnostic target identity and domain are required.")
        self._targeted_diagnostics = (
            *self._targeted_diagnostics,
            (message.strip(), identity, domain.strip()),
        )[-self._MAX_TARGETED_ROWS:]
        self._render()

    def _has_actionable_navigation_target(self, item: QListWidgetItem | None) -> bool:
        if self._disposed or item is None:
            return False
        target = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(target, dict):
            workspace_id = target.get("workspace_id")
            generation = target.get("activation_generation")
            return (
                workspace_id in {"control", "protection"}
                and self._diagnostic_router is not None
                and workspace_id in self._routed_diagnostic_handlers
                and isinstance(target.get("project_id"), str)
                and bool(target.get("project_id", "").strip())
                and isinstance(generation, int)
                and not isinstance(generation, bool)
                and generation >= 1
            )
        if not isinstance(target, tuple) or len(target) != 5:
            return False
        identity, domain, document_id, project_id, generation = target
        return (
            identity is not None
            and isinstance(domain, str) and bool(domain.strip())
            and isinstance(document_id, str) and bool(document_id.strip())
            and isinstance(project_id, str) and bool(project_id.strip())
            and isinstance(generation, int) and not isinstance(generation, bool)
            and generation >= 1
            and self._selection_manager is not None
            and self._diagnostic_locator is not None
            and self._diagnostic_document_activator is not None
        )

    def _on_current_item_changed(
        self, current: QListWidgetItem | None, _previous: QListWidgetItem | None
    ) -> None:
        self._update_navigation_action_state()
        if current is None:
            self._selection_context.setText("Select a message to review its diagnostic context.")
            return
        severity = str(current.data(self._ROLE_SEVERITY) or "UNSPECIFIED")
        source = str(current.data(self._ROLE_SOURCE) or "Unattributed")
        object_id = str(current.data(self._ROLE_OBJECT) or "Not recorded")
        code = str(current.data(self._ROLE_CODE) or "Not recorded")
        self._selection_context.setText(
            f"{severity}  |  {source}  |  Affected object: {object_id}  |  Code: {code}"
        )

    def _update_navigation_action_state(self) -> None:
        item = self._list.currentItem()
        actionable = self._has_actionable_navigation_target(item)
        self._navigate_button.setEnabled(actionable)
        self._navigate_button.setToolTip(
            "Navigate to the selected diagnostic's current workspace target."
            if actionable else
            "This message has no complete, current navigation target."
        )

    def _navigate_selected_diagnostic(self) -> None:
        item = self._list.currentItem()
        if item is None:
            self._report_navigation_failure("Select a diagnostic before requesting navigation.")
            return
        if not self._has_actionable_navigation_target(item):
            self._report_navigation_failure(
                "The selected diagnostic has no complete current navigation target."
            )
            return
        self._navigate_diagnostic(item)

    def _navigate_diagnostic(self, item: QListWidgetItem) -> None:
        if self._disposed:
            return
        target = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(target, dict):
            workspace_id = target.get("workspace_id")
            handler = self._routed_diagnostic_handlers.get(workspace_id)
            router = self._diagnostic_router
            if router is None or handler is None:
                self._report_navigation_failure("No shared diagnostic handler is registered for this workspace.")
                return
            success, message = router.navigate(
                workspace_id,
                target.get("project_id"),
                target.get("activation_generation"),
                lambda: handler(target),
            )
            if not success:
                self._report_navigation_failure(message)
            else:
                self._report_navigation_success(message or "Diagnostic target reached.")
            return
        if not isinstance(target, tuple) or len(target) != 5:
            self._navigate_sld_diagnostic(item)
            return
        _identity, _domain, _document_id, project_id, generation = target
        router = self._diagnostic_router
        if router is None:
            self._navigate_sld_diagnostic(item)
            return
        success, message = router.navigate(
            "sld",
            project_id,
            generation,
            lambda: self._navigate_sld_diagnostic(item),
        )
        if not success:
            self._report_navigation_failure(message)
        else:
            self._report_navigation_success(message or "Diagnostic target reached.")

    def _report_navigation_success(self, message: str) -> None:
        normalized = str(message).strip() or "Diagnostic target reached."
        self._navigation_feedback.setText(f"Navigation successful: {normalized}")

    def _report_navigation_failure(self, message: str) -> None:
        """Expose stale-target feedback and return keyboard focus to its explanation."""
        normalized = str(message).strip() or "Diagnostic navigation was rejected."
        self._navigation_feedback.setText(normalized)
        self.append_message(normalized)
        self._navigation_feedback.setFocus()

    def _navigate_sld_diagnostic(self, item: QListWidgetItem) -> bool:
        target = item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(target, tuple) or len(target) != 5:
            self._report_navigation_failure(
                "Diagnostic target has no complete document/project provenance; navigation was rejected."
            )
            return False
        identity, domain, document_id, project_id, activation_generation = target
        manager = self._selection_manager
        locator = self._diagnostic_locator
        if manager is None or locator is None:
            return False
        activate_document = self._diagnostic_document_activator
        if (
            not isinstance(document_id, str)
            or not document_id.strip()
            or not isinstance(project_id, str)
            or not project_id.strip()
            or isinstance(activation_generation, bool)
            or not isinstance(activation_generation, int)
            or activation_generation < 1
            or activate_document is None
            or activate_document(document_id, project_id, activation_generation) is not True
        ):
            self._report_navigation_failure(
                "Diagnostic document is stale, unavailable, or belongs to another project activation."
            )
            return False
        resolved = locator(identity, domain)
        if resolved is False or resolved is None:
            self._report_navigation_failure(
                "Diagnostic target is no longer visible in the active SLD document."
            )
            return False
        if isinstance(resolved, tuple):
            if len(resolved) != 2 or resolved[0] is None or not isinstance(resolved[1], str) or not resolved[1].strip():
                self._report_navigation_failure("Diagnostic target could not be resolved to a selectable SLD object.")
                return False
            selection_identity, selection_domain = resolved
        else:
            selection_identity, selection_domain = identity, domain
        allowed_domains = {
            str(getattr(manager, "NODE", "node")),
            str(getattr(manager, "CONNECTION", "connection")),
            str(getattr(manager, "TERMINAL", "terminal")),
        }
        if not isinstance(selection_domain, str) or selection_domain not in allowed_domains:
            self._report_navigation_failure(
                "Diagnostic target resolved outside the SLD selection domains; navigation was rejected."
            )
            return False
        manager.select_single(selection_identity, domain=selection_domain)
        self._report_navigation_success(
            f"SLD target {selection_identity} selected in domain {selection_domain}."
        )
        return True

    @staticmethod
    def _severity_for_message(message: str) -> str:
        """Normalize severity from authored structured display formats."""
        text = str(message).lstrip()
        candidate = text.split(None, 1)[0].upper() if text else ""
        if candidate in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            return candidate
        parts = text.split(" | ", 2)
        if len(parts) == 3 and parts[1].strip().upper() in {
            "DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"
        }:
            return parts[1].strip().upper()
        return "INFO"

    @staticmethod
    def _message_metadata(
        message: str,
        *,
        stream: str,
        source_hint: str | None = None,
        target: dict[str, Any] | None = None,
    ) -> tuple[str, str, str]:
        source = ""
        object_id = ""
        diagnostic_code = ""
        if target is not None:
            for key in ("subsystem", "source", "producer", "service", "workspace_id"):
                value = target.get(key)
                if isinstance(value, str) and value.strip():
                    source = value.strip()
                    break
            for key in ("object_id", "element_id", "relay_id", "connection_id", "equipment_id"):
                value = target.get(key)
                if isinstance(value, str) and value.strip():
                    object_id = value.strip()
                    break
            for key in ("diagnostic_code", "code", "function_code"):
                value = target.get(key)
                if isinstance(value, str) and value.strip():
                    diagnostic_code = value.strip()
                    break
        validation_match = re.search(r"\[([A-Za-z_][A-Za-z0-9_]*):([^\]]+)\]", message)
        if validation_match:
            object_id = object_id or validation_match.group(2).strip()
        code_match = re.search(r"\] ([A-Z][A-Z0-9_]+)(?:\s|$)", message)
        if code_match:
            diagnostic_code = diagnostic_code or code_match.group(1)
        for key, pattern in (
            ("source", r"(?:^|[;\[])(?:source|producer|subsystem|service)=([^;\]]+)"),
            ("object", r"(?:^|[;\[])(?:identity|object_id|element_id)=([^;\]]+)"),
        ):
            match = re.search(pattern, message, flags=re.IGNORECASE)
            if match:
                value = match.group(1).strip()
                if key == "source":
                    source = source or value
                else:
                    object_id = object_id or value
        return source or source_hint or "Unattributed", object_id, diagnostic_code

    def _add_item(
        self,
        message: str,
        *,
        stream: str,
        source_hint: str | None = None,
        target: Any = None,
        tooltip: str | None = None,
        severity_override: str | None = None,
    ) -> None:
        severity = severity_override or self._severity_for_message(message)
        item = QListWidgetItem(message)
        item.setData(Qt.ItemDataRole.UserRole, target)
        item.setData(self._ROLE_SEVERITY, severity)
        item.setData(self._ROLE_STREAM, stream)
        source, object_id, code = self._message_metadata(
            message,
            stream=stream,
            source_hint=source_hint,
            target=target if isinstance(target, dict) else None,
        )
        item.setData(self._ROLE_SOURCE, source)
        item.setData(self._ROLE_OBJECT, object_id)
        item.setData(self._ROLE_CODE, code)
        object_label = object_id or "Object not recorded"
        item.setText(
            f"{severity}  |  {source}  |  {object_label}\n{message}"
        )
        severity_token = {
            "DEBUG": "text_muted",
            "INFO": "state_info",
            "WARNING": "state_warning",
            "ERROR": "state_invalid",
            "CRITICAL": "state_conflict",
            "UNSPECIFIED": "text_muted",
        }.get(severity, "text_muted")
        item.setForeground(token_color(severity_token))
        workspace = target.get("workspace_id") if isinstance(target, dict) else None
        project_id = target.get("project_id") if isinstance(target, dict) else None
        generation = target.get("activation_generation") if isinstance(target, dict) else None
        navigation = (
            f"Workspace: {workspace}; project: {project_id}; activation generation: {generation}."
            if workspace and project_id and isinstance(generation, int)
            else "Navigation target is not available or does not carry complete project activation provenance."
        )
        severity = severity_override or self._severity_for_message(message)
        description = (
            f"Severity: {severity}; stream: {stream}; source: {source}; "
            f"affected object: {object_id or 'not recorded'}; "
            f"diagnostic code: {code or 'not recorded'}. {navigation}"
        )
        item.setData(Qt.ItemDataRole.AccessibleTextRole, message)
        item.setData(Qt.ItemDataRole.AccessibleDescriptionRole, description)
        item.setToolTip(f"{tooltip or ''} {description}".strip())
        self._list.addItem(item)

    def _refresh_source_filter(self) -> None:
        selected = self._source_filter.currentData()
        sources = sorted({
            str(self._list.item(index).data(self._ROLE_SOURCE))
            for index in range(self._list.count())
            if self._list.item(index).data(self._ROLE_SOURCE)
        }, key=str.casefold)
        self._source_filter.blockSignals(True)
        self._source_filter.clear()
        self._source_filter.addItem("All sources", "all")
        for source in sources:
            self._source_filter.addItem(source, source)
        selected_index = self._source_filter.findData(selected)
        self._source_filter.setCurrentIndex(selected_index if selected_index >= 0 else 0)
        self._source_filter.blockSignals(False)

    def _apply_filters(self, *_args: Any) -> None:
        query = self._search.text().strip().casefold()
        severity = self._severity_filter.currentText()
        stream = self._stream_filter.currentData()
        source = self._source_filter.currentData()
        visible = 0
        severity_counts = {
            "CRITICAL": 0,
            "ERROR": 0,
            "WARNING": 0,
        }
        total = self._list.count()
        for index in range(total):
            item = self._list.item(index)
            haystack = " ".join((
                item.text(),
                str(item.data(self._ROLE_SOURCE) or ""),
                str(item.data(self._ROLE_OBJECT) or ""),
                str(item.data(self._ROLE_CODE) or ""),
            )).casefold()
            matches = (
                (not query or query in haystack)
                and (severity == "All severities" or item.data(self._ROLE_SEVERITY) == severity)
                and (stream == "all" or item.data(self._ROLE_STREAM) == stream)
                and (source == "all" or item.data(self._ROLE_SOURCE) == source)
            )
            item.setHidden(not matches)
            if matches:
                visible += 1
                item_severity = item.data(self._ROLE_SEVERITY)
                if item_severity in severity_counts:
                    severity_counts[item_severity] += 1
        self._count.setText(
            f"Showing {visible} of {total}  |  "
            f"Critical {severity_counts['CRITICAL']}  ·  "
            f"Errors {severity_counts['ERROR']}  ·  "
            f"Warnings {severity_counts['WARNING']}"
        )

    def _render(self) -> None:
        self._list.clear()
        for index, message in enumerate(self._validation):
            target = self._validation_targets.get(index)
            item_target = None
            tooltip = "Validation diagnostic; no navigation target is available."
            if target is not None:
                identity, domain, document_id, project_id, activation_generation = target
                if document_id is not None and project_id is not None and activation_generation is not None:
                    item_target = (
                        identity,
                        domain,
                        document_id,
                        project_id,
                        activation_generation,
                    )
                    tooltip = "Open the originating SLD document and focus the affected object."
                else:
                    tooltip = "Visible diagnostic only: complete document/project provenance is unavailable."
            self._add_item(message, stream="validation", source_hint="Application Validation", target=item_target, tooltip=tooltip)
        for message in self._events:
            self._add_item(message, stream="event", source_hint="Application Event")
        for source, entries in self._routed_diagnostics.items():
            for target in entries:
                workspace_id = str(target.get("workspace_id"))
                self._add_item(
                    str(target.get("message", "Engineering diagnostic")),
                    stream=workspace_id,
                    source_hint=source,
                    target=target,
                    tooltip="Activate to navigate to the exact workspace diagnostic target in its originating project activation.",
                )
        for message, identity, domain in self._targeted_diagnostics:
            self._add_item(
                message,
                stream="targeted_diagnostic",
                source_hint="Legacy targeted diagnostic",
                target=(identity, domain),
                tooltip="Visible diagnostic only: this legacy targeted diagnostic has no document/project provenance.",
                severity_override="UNSPECIFIED",
            )
        self._refresh_source_filter()
        self._apply_filters()


__all__ = ["MessagesPanelWidget"]
