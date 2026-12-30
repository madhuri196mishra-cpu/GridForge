# ============================================================
# File: ui/editors/common/tool_shelf.py
# GridForge V2 — Editor Tool Shelf
# Author: Subhendu Mishra
# ============================================================

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any
import logging

from ui.core.qt import QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QFrame, QIcon, QLabel, QLineEdit, QScrollArea, QToolButton, QVBoxLayout, QWidget, Qt, QSize
from ui.core.action_router import UIActionRouter
from ui.tools.tool_definition import ToolDefinition
from ui.tools.tool_settings import ToolSettings
from ui.styling.presentation_style import resolve_style_tokens

_LOG = logging.getLogger(__name__)


class ToolShelf(QWidget):
    """Presentation surface over canonical ToolDefinitions and ActionRouter."""

    def __init__(
        self,
        *,
        definitions: Iterable[ToolDefinition] = (),
        activate: Callable[[str], object] | None = None,
        action_router: UIActionRouter | None = None,
        editor_type: str | None = None,
        icon_provider: Callable[[ToolDefinition], QIcon | None] | None = None,
        active_tool_provider: Callable[[], str | None] | None = None,
        compact_mode: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        tokens = resolve_style_tokens()
        self._activate = activate
        self._action_router = action_router
        self._editor_type = editor_type
        self._icon_provider = icon_provider
        self._active_tool_provider = active_tool_provider
        self._compact_mode = bool(compact_mode)
        self._definitions: dict[str, ToolDefinition] = {}
        self._buttons: dict[str, QToolButton] = {}
        self.setObjectName("GridForgeToolShelf")
        # The search control must remain usable even when tool buttons are
        # rendered in compact icon-only mode. Keep the shelf wide enough for
        # a visible search affordance; compact mode applies to tool buttons,
        # not to the engineering command/equipment search field.
        self.setMinimumWidth(tokens.tool_shelf_min_width_px)
        # Search filters the canonical definitions only; it never creates or
        # owns tool identities and never bypasses UIActionRouter activation.
        self._search_edit = QLineEdit(self)
        self._search_edit.setObjectName("GridForgeToolShelfSearch")
        self._search_edit.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._search_edit.setPlaceholderText("Search tools and symbols")
        self._search_edit.setMinimumWidth(tokens.tool_shelf_search_min_width_px)
        self._search_edit.setToolTip("Filter the canonical engineering tools and electrical symbols.")
        self._search_edit.setAccessibleName("Search electrical symbols and engineering tools")
        self._search_edit.setClearButtonEnabled(True)
        self._search_edit.textChanged.connect(self._rebuild)
        self._scroll_area = QScrollArea(self)
        self._scroll_area.setObjectName("GridForgeToolShelfScrollArea")
        self._scroll_area.setWidgetResizable(True)
        self._scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._content_widget = QWidget(self._scroll_area)
        self._content_widget.setObjectName("GridForgeToolShelfContent")
        self._layout = QVBoxLayout(self._content_widget)
        self._layout.setContentsMargins(
            tokens.space_xs_px,
            tokens.space_xs_px,
            tokens.space_xs_px,
            tokens.space_xs_px,
        )
        self._layout.setSpacing(tokens.space_xs_px)
        self._scroll_area.setWidget(self._content_widget)
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(tokens.space_xs_px)
        root_layout.addWidget(self._search_edit)
        root_layout.addWidget(self._scroll_area, 1)
        self.set_action_router(action_router)
        self.set_definitions(definitions)

    def resizeEvent(self, event) -> None:
        """Adapt shelf labels to the width actually available to the dock."""
        super().resizeEvent(event)
        # A narrow rail prioritizes symbol recognition; a wider dock exposes
        # full tool names beside their canonical icons without a user toggle.
        compact = self.width() < 176
        if compact != self._compact_mode:
            self._compact_mode = compact
            self._rebuild()

    @property
    def definitions(self) -> tuple[ToolDefinition, ...]:
        return tuple(self._definitions.values())

    def set_action_router(self, router: UIActionRouter | None) -> None:
        if router is not None and not isinstance(router, UIActionRouter):
            raise TypeError("action_router must be a UIActionRouter or None.")
        self._action_router = router
        self.refresh_runtime_state()

    def set_activate_handler(self, activate: Callable[[str], object] | None) -> None:
        self._activate = activate

    def set_active_tool_provider(self, provider: Callable[[], str | None] | None) -> None:
        self._active_tool_provider = provider
        self.refresh_runtime_state()

    def refresh_runtime_state(self) -> None:
        tool_id = self._active_tool_provider() if self._active_tool_provider is not None else None
        self.set_active_tool(tool_id)
        router = self._action_router
        for definition in self._definitions.values():
            action_id = self._action_id_for_tool(definition.tool_id)
            button = self._buttons.get(definition.tool_id)
            if button is None:
                continue
            if router is not None:
                # An installed router is authoritative: a missing canonical
                # route must not fall through to a callback that bypasses
                # editor ownership and enabled-state checks.
                button.setEnabled(router.has(action_id) and router.is_enabled(action_id))
            elif self._activate is not None:
                # Standalone compatibility shelves may use a callback only
                # when no canonical router was supplied.
                button.setEnabled(True)
            else:
                # Never present an apparently actionable control without a
                # route. In particular, standalone fallback shelves must not
                # silently swallow clicks or create their own tool lifecycle.
                button.setEnabled(False)
                _LOG.warning(
                    "TOOL_SHELF_TOOL_INACTIVE tool_id=%s editor=%s reason=no_activation_route",
                    definition.tool_id,
                    self._editor_type or "unknown",
                )

    def set_definitions(self, definitions: Iterable[ToolDefinition]) -> None:
        values = tuple(definitions)
        for definition in values:
            if not isinstance(definition, ToolDefinition):
                raise TypeError("ToolShelf definitions must contain ToolDefinition objects.")
        self._definitions = {
            definition.tool_id: definition
            for definition in values
            if self._editor_type is None or definition.supports_editor(self._editor_type)
        }
        self._rebuild()

    def _rebuild(self) -> None:
        while self._layout.count():
            item = self._layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._buttons.clear()
        query = self._search_edit.text().strip().casefold()
        definitions = tuple(
            definition
            for definition in self._definitions.values()
            if not query or self._matches_search(definition, query)
        )
        if not definitions:
            empty = QLabel("No matching symbols or tools", self._content_widget)
            empty.setObjectName("GridForgeToolShelfEmpty")
            empty.setWordWrap(True)
            self._layout.addWidget(empty)
        previous_category = None
        for definition in definitions:
            if definition.category != previous_category:
                if previous_category is not None:
                    separator = QFrame(self._content_widget)
                    separator.setFrameShape(QFrame.Shape.HLine)
                    separator.setFrameShadow(QFrame.Shadow.Plain)
                    separator.setObjectName("GridForgeToolShelfSeparator")
                    self._layout.addWidget(separator)
                category_label = QLabel(definition.category.title(), self._content_widget)
                category_label.setObjectName("GridForgeToolShelfCategory")
                self._layout.addWidget(category_label)
            previous_category = definition.category

            button = QToolButton(self._content_widget)
            button.setObjectName(f"GridForgeTool_{definition.tool_id}")
            button.setAccessibleName(definition.display_name)
            shortcut_text = ", ".join(definition.shortcuts)
            accessible_description = f"{definition.category}. {definition.description}".strip()
            if shortcut_text:
                accessible_description = f"{accessible_description} Keyboard shortcut: {shortcut_text}."
            button.setAccessibleDescription(accessible_description)
            button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            button.setToolTip(
                f"{definition.display_name} · {definition.category}"
                + (f"  [{definition.shortcuts[0]}]" if definition.shortcuts else "")
                + (f" — {definition.description}" if definition.description else "")
            )
            button.setStatusTip(button.toolTip())
            button.setText("" if self._compact_mode else definition.display_name)
            button.setCheckable(True)
            button.setAutoRaise(True)
            # Match the canonical 72:52 symbol artwork aspect ratio instead
            # of squeezing electrical symbols into square interaction glyphs.
            # The larger rail footprint improves recognition while retaining
            # the compact, icon-first Tool Shelf presentation.
            button.setIconSize(QSize(28, 20))
            button.setToolButtonStyle(
                Qt.ToolButtonStyle.ToolButtonIconOnly
                if self._compact_mode
                else Qt.ToolButtonStyle.ToolButtonTextBesideIcon
            )
            icon = None
            if self._icon_provider is not None:
                try:
                    icon = self._icon_provider(definition)
                except Exception as exc:
                    # A broken presentation provider must be visible in logs,
                    # but must never leave a compact icon-only button blank.
                    _LOG.warning(
                        "TOOL_ICON_RESOLUTION_FAILED tool_id=%s icon_id=%s editor=%s error=%s",
                        definition.tool_id,
                        definition.icon_id,
                        self._editor_type or "unknown",
                        exc,
                    )
            if icon is not None and not icon.isNull():
                button.setIcon(icon)
            else:
                # A missing provider/icon is not permission to show an empty
                # control. Use an ID-derived label, never an unrelated symbol.
                glyph = self._fallback_glyph(definition)
                button.setText(glyph if self._compact_mode else definition.display_name)
                if self._compact_mode:
                    button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
                _LOG.warning(
                    "TOOL_ICON_FALLBACK_GLYPH tool_id=%s icon_id=%s editor=%s provider_available=%s",
                    definition.tool_id,
                    definition.icon_id,
                    self._editor_type or "unknown",
                    self._icon_provider is not None,
                )
            button.clicked.connect(lambda _checked=False, tool_id=definition.tool_id: self._activate_tool(tool_id))
            self._layout.addWidget(button)
            self._buttons[definition.tool_id] = button
        self._layout.addStretch(1)
        self.refresh_runtime_state()

    @staticmethod
    def _matches_search(definition: ToolDefinition, query: str) -> bool:
        """Match every query token against canonical tool metadata."""
        searchable_text = " ".join(
            (
                definition.display_name,
                definition.tool_id,
                definition.category,
                definition.description,
                *definition.shortcuts,
                *definition.capabilities,
            )
        ).casefold()
        return all(token in searchable_text for token in query.split())

    @staticmethod
    def _fallback_glyph(definition: ToolDefinition) -> str:
        """Return a legible, tool-specific fallback without inventing artwork."""
        value = definition.tool_id.replace("_", " ").replace(".", " ").strip()
        return value[:2].upper() if value else "?"

    def _action_id_for_tool(self, tool_id: str) -> str:
        """Resolve tool actions in the shelf editor namespace."""
        if self._editor_type:
            return f"tool.{self._editor_type}.{tool_id}"
        return f"tool.{tool_id}"

    def _activate_tool(self, tool_id: str) -> None:
        action_router = self._action_router
        action_id = self._action_id_for_tool(tool_id)
        try:
            if action_router is not None:
                if not action_router.has(action_id):
                    return
                action_router.dispatch(action_id)
            elif self._activate is not None:
                # Compatibility only for standalone shelves without a router.
                self._activate(tool_id)
        finally:
            # Button state is never authoritative; always reconcile from the
            # canonical ToolManager/Controller state after success or failure.
            self.refresh_runtime_state()

    @property
    def compact_mode(self) -> bool:
        return self._compact_mode

    def set_compact_mode(self, compact: bool) -> None:
        compact = bool(compact)
        if self._compact_mode == compact:
            return
        self._compact_mode = compact
        # Compact mode changes button presentation only. The search field
        # remains fully visible and usable in the narrowest supported shelf.
        tokens = resolve_style_tokens()
        self.setMinimumWidth(tokens.tool_shelf_compact_min_width_px)
        self._rebuild()

    def set_active_tool(self, tool_id: str | None) -> None:
        for current_id, button in self._buttons.items():
            button.setChecked(current_id == tool_id)


class ToolSettingsPanel(QWidget):
    """Editable typed settings routed to the canonical active tool instance."""

    def __init__(self, *, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._title = QLabel("No active tool", self)
        self._form = QFormLayout()
        self._context: object | None = None
        self._settings: ToolSettings | None = None
        self._updating = False
        layout = QVBoxLayout(self)
        layout.addWidget(self._title)
        layout.addLayout(self._form)
        self.setObjectName("GridForgeToolSettings")

    def set_context(self, context: object | None) -> None:
        self._context = context
        self._settings = getattr(context, "tool_settings", None) if context is not None else None
        while self._form.rowCount():
            self._form.removeRow(0)
        tool_id = getattr(context, "active_tool", None) if context is not None else None
        self._title.setText(f"Tool: {tool_id or 'None'}")
        self.setVisible(bool(tool_id and self._settings and self._settings.definitions))
        if self._settings is None:
            return
        for key, definition in sorted(self._settings.definitions.items()):
            value = self._settings.get(key, definition.default)
            if not definition.editable:
                control = QLabel(str(value), self)
            elif definition.value_type == "bool":
                control = QCheckBox(self)
                control.setChecked(bool(value))
                control.toggled.connect(lambda checked, setting_id=key: self._commit(setting_id, checked))
            elif definition.value_type in {"int", "float"}:
                control = QDoubleSpinBox(self)
                control.setDecimals(0 if definition.value_type == "int" else 3)
                control.setRange(
                    float(definition.minimum if definition.minimum is not None else (-1_000_000_000)),
                    float(definition.maximum if definition.maximum is not None else 1_000_000_000),
                )
                control.setSingleStep(float(definition.step or (1 if definition.value_type == "int" else 0.1)))
                control.setValue(float(value))
                control.valueChanged.connect(
                    lambda changed, setting_id=key, kind=definition.value_type:
                    self._commit(setting_id, int(changed) if kind == "int" else float(changed))
                )
            elif definition.value_type == "choice":
                control = QComboBox(self)
                for choice in definition.choices:
                    control.addItem(str(choice), choice)
                index = next((i for i in range(control.count()) if type(control.itemData(i)) is type(value) and control.itemData(i) == value), -1)
                control.setCurrentIndex(index)
                control.currentIndexChanged.connect(
                    lambda index, widget=control, setting_id=key:
                    self._commit(setting_id, widget.itemData(index)) if index >= 0 else None
                )
            else:
                control = QLineEdit(str(value), self)
                control.editingFinished.connect(
                    lambda widget=control, setting_id=key: self._commit(setting_id, widget.text())
                )
            suffix = f" ({definition.unit})" if definition.unit else ""
            read_only = " (read-only)" if not definition.editable else ""
            self._form.addRow(f"{definition.label}{suffix}{read_only}", control)

    def _commit(self, setting_id: str, value: object) -> None:
        if self._updating or self._settings is None:
            return
        try:
            updated = self._settings.with_updates(**{setting_id: value})
            presentation = getattr(self._context, "presentation_state", {}) or {}
            apply_settings = presentation.get("apply_tool_settings") if hasattr(presentation, "get") else None
            if not callable(apply_settings):
                raise RuntimeError("No canonical tool-settings update route is available.")
            apply_settings(updated)
            self._settings = updated
        except Exception as exc:
            _LOG.warning("TOOL_SETTINGS_UPDATE_REJECTED: %s", exc)
            self.set_context(self._context)




__all__ = ["ToolShelf", "ToolSettingsPanel"]
