"""Control workspace diagnostic/status presentation."""

from __future__ import annotations

from ui.core.qt import QLabel, QHBoxLayout, QVBoxLayout, QWidget


class ControlStatusBar(QWidget):
    def __init__(self, *, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._label = QLabel("Control: Ready", self)
        self._diagnostics = QLabel("", self)
        self._diagnostics.setWordWrap(True)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        status_row = QHBoxLayout()
        status_row.addWidget(self._label)
        status_row.addStretch(1)
        root.addLayout(status_row)
        root.addWidget(self._diagnostics)

    def set_status(self, text: str) -> None:
        self._label.setText(str(text))

    def set_diagnostics(self, title: str, diagnostics: tuple[str, ...] | list[str]) -> None:
        """Present structured engineering-input failures separately from ordinary status."""
        details = tuple(str(item) for item in diagnostics if str(item).strip())
        self._diagnostics.setText(
            str(title) + ("\n" + "\n".join(f"• {item}" for item in details) if details else "")
        )

    def clear_diagnostics(self) -> None:
        self._diagnostics.clear()


__all__ = ["ControlStatusBar"]
