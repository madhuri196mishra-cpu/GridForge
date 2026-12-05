"""Presentation-only request dialog for optional CAD/DWG export.

The dialog collects export intent. It never reads Core, constructs drawing
plans, launches ODA, or mutates the project. The composition root injects the
Application-backed workflow callback.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ui.core.qt import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


@dataclass(frozen=True, slots=True)
class DWGExportRequest:
    """Validated user intent; it contains no mutable engineering objects."""

    drawing_types: tuple[str, ...]
    symbol_profile: str
    output_directory: Path
    file_stem: str

    def __post_init__(self) -> None:
        allowed = ("sld", "control")
        types = tuple(self.drawing_types)
        if not types or len(set(types)) != len(types) or any(item not in allowed for item in types):
            raise ValueError("Select SLD, Control, or both as separate drawings.")
        if self.symbol_profile not in {"ansi_ieee", "iec_60617"}:
            raise ValueError("Unsupported CAD symbol profile.")
        directory = Path(self.output_directory)
        if not directory.is_dir():
            raise ValueError("The selected output directory does not exist.")
        stem = self.file_stem.strip() if isinstance(self.file_stem, str) else ""
        if not stem or stem in {".", ".."} or any(character in stem for character in "/\\:*?\"<>|"):
            raise ValueError("Enter a valid file name without a path or extension.")
        object.__setattr__(self, "drawing_types", tuple(item for item in allowed if item in types))
        object.__setattr__(self, "output_directory", directory)
        object.__setattr__(self, "file_stem", stem)


class DWGExportDialog(QDialog):
    """Collect a separate-file SLD/Control export request."""

    def __init__(
        self,
        on_export: Callable[[DWGExportRequest], object],
        *,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        if not callable(on_export):
            raise TypeError("on_export must be callable.")
        self._on_export = on_export
        self.setWindowTitle("CAD / DWG Export")
        self.setMinimumWidth(480)

        self._sld = QCheckBox("Single-line diagram (SLD)", self)
        self._sld.setChecked(True)
        self._control = QCheckBox("Control schematic", self)
        self._protection = QCheckBox("Protection schematic — not yet available", self)
        self._protection.setEnabled(False)
        self._profile = QComboBox(self)
        self._profile.addItem("ANSI / IEEE", "ansi_ieee")
        self._profile.addItem("IEC 60617", "iec_60617")
        self._directory = QLineEdit(self)
        self._directory.setPlaceholderText("Choose an existing output folder")
        self._browse = QPushButton("Browse…", self)
        self._stem = QLineEdit("gridforge_export", self)
        self._status = QLabel(
            "SLD and Control are exported as separate DWG files. "
            "Protection drawing support is still under development.",
            self,
        )
        self._export = QPushButton("Export DWG", self)
        self._cancel = QPushButton("Cancel", self)

        form = QFormLayout()
        form.addRow("Drawing types", self._sld)
        form.addRow("", self._control)
        form.addRow("", self._protection)
        form.addRow("Symbol convention", self._profile)
        folder_row = QHBoxLayout()
        folder_row.addWidget(self._directory)
        folder_row.addWidget(self._browse)
        form.addRow("Output folder", folder_row)
        form.addRow("File name prefix", self._stem)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self._cancel)
        buttons.addWidget(self._export)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self._status)
        layout.addLayout(buttons)

        self._browse.clicked.connect(self._choose_directory)
        self._export.clicked.connect(self._submit)
        self._cancel.clicked.connect(self.reject)

    def _choose_directory(self) -> None:
        selected = QFileDialog.getExistingDirectory(
            self,
            "Choose DWG output folder",
            self._directory.text().strip(),
        )
        if selected:
            self._directory.setText(selected)

    def _submit(self) -> None:
        selected_types = tuple(
            drawing_type
            for drawing_type, checkbox in (("sld", self._sld), ("control", self._control))
            if checkbox.isChecked()
        )
        try:
            request = DWGExportRequest(
                drawing_types=selected_types,
                symbol_profile=str(self._profile.currentData()),
                output_directory=Path(self._directory.text().strip()),
                file_stem=self._stem.text(),
            )
            self._on_export(request)
        except Exception as exc:
            QMessageBox.warning(self, "DWG export not started", str(exc))
            return
        self.accept()


__all__ = ["DWGExportDialog", "DWGExportRequest"]
