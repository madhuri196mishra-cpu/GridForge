"""Project-linked Drawing Manager for optional CAD/DWG export.

The manager reads project identity from the Application lifecycle context.
It collects only drawing-specific document fields; it does not invent client,
approval, signature, or engineering data and never mutates the project.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from core.application.drawing_register import DrawingRevision
from typing import Callable

from ui.core.qt import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout,
    QLabel, QLineEdit, QMessageBox, QPushButton, QVBoxLayout, QWidget,
)
from plugins.dwg_export.drawing_plan import DrawingDocumentMetadata


@dataclass(frozen=True, slots=True)
class DWGExportRequest:
    """Validated drawing-manager output and immutable export intent."""

    drawing_types: tuple[str, ...]
    symbol_profile: str
    output_directory: Path
    file_stem: str
    document_metadata: DrawingDocumentMetadata | None = None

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
        if not stem or stem in {".", ".."} or any(character in stem for character in '/\\:*?"<>|'):
            raise ValueError("Enter a valid file name without a path or extension.")
        if self.document_metadata is not None and not isinstance(self.document_metadata, DrawingDocumentMetadata):
            raise TypeError("document_metadata must be DrawingDocumentMetadata when supplied.")
        object.__setattr__(self, "drawing_types", tuple(item for item in allowed if item in types))
        object.__setattr__(self, "output_directory", directory)
        object.__setattr__(self, "file_stem", stem)


class DWGExportDialog(QDialog):
    """Collect project-linked drawing metadata before starting CAD export."""

    def __init__(
        self,
        on_export: Callable[[DWGExportRequest], object],
        *,
        application: object | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        if not callable(on_export):
            raise TypeError("on_export must be callable")
        self._on_export = on_export
        self._application = application
        self.setWindowTitle("Drawing Manager — CAD / DWG Export")
        self.setMinimumWidth(620)

        context = None
        if application is not None:
            lifecycle = getattr(application, "project_lifecycle", None)
            context = getattr(lifecycle, "context", None)
        self._project_id = str(getattr(context, "project_id", "") or "").strip()
        self._project_name = str(getattr(context, "name", "") or "").strip()
        if not self._project_id or not self._project_name:
            self._project_id = ""
            self._project_name = ""

        self._project_name_field = QLineEdit(self._project_name, self)
        self._project_name_field.setReadOnly(True)
        self._project_id_field = QLineEdit(self._project_id, self)
        self._project_id_field.setReadOnly(True)
        self._project_status = QLabel(
            "Project identity is read from the active Application project."
            if self._project_id else
            "No active project context was supplied. Open a project before exporting.",
            self,
        )

        self._sld = QCheckBox("Single-line diagram (SLD)", self)
        self._sld.setChecked(True)
        self._control = QCheckBox("Control schematic", self)
        self._protection = QCheckBox("Protection schematic — not yet available", self)
        self._protection.setEnabled(False)
        self._profile = QComboBox(self)
        self._profile.addItem("ANSI / IEEE (combined convention)", "ansi_ieee")
        self._profile.addItem("IEC 60617", "iec_60617")

        self._drawing_number = QLineEdit(self)
        self._drawing_number.setPlaceholderText("Required — enter the controlled drawing number")
        self._title = QLineEdit(self)
        self._title.setPlaceholderText("Required — enter the drawing title")
        self._discipline = QLineEdit("Electrical", self)
        self._revision = QLineEdit("A", self)
        self._status = QComboBox(self)
        for value in ("Preliminary", "For Review", "Approved", "As Built"):
            self._status.addItem(value, value)
        self._sheet = QComboBox(self)
        for value in ("A0", "A1", "A2", "A3", "A4"):
            self._sheet.addItem(value, value)
        self._sheet.setCurrentText("A3")
        self._scale = QLineEdit("NTS", self)

        self._directory = QLineEdit(self)
        self._directory.setPlaceholderText("Choose an existing output folder")
        self._browse = QPushButton("Browse…", self)
        self._stem = QLineEdit("gridforge_export", self)
        self._export = QPushButton("Prepare and Export DWG", self)
        self._cancel = QPushButton("Cancel", self)

        form = QFormLayout()
        form.addRow("Project", self._project_name_field)
        form.addRow("Project ID", self._project_id_field)
        form.addRow("Project source", self._project_status)
        form.addRow("Drawing types", self._sld)
        form.addRow("", self._control)
        form.addRow("", self._protection)
        form.addRow("Drawing number", self._drawing_number)
        form.addRow("Drawing title", self._title)
        form.addRow("Discipline", self._discipline)
        form.addRow("Revision", self._revision)
        form.addRow("Issue status", self._status)
        form.addRow("Sheet size", self._sheet)
        form.addRow("Scale", self._scale)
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
        layout.addWidget(QLabel(
            "Project identity is imported automatically. Complete the drawing-specific fields; "
            "approval names, signatures, client details and issue dates are not fabricated.",
            self,
        ))
        layout.addLayout(form)
        layout.addLayout(buttons)

        self._export.setEnabled(bool(self._project_id))
        self._browse.clicked.connect(self._choose_directory)
        self._export.clicked.connect(self._submit)
        self._cancel.clicked.connect(self.reject)

    def _choose_directory(self) -> None:
        selected = QFileDialog.getExistingDirectory(
            self, "Choose DWG output folder", self._directory.text().strip()
        )
        if selected:
            self._directory.setText(selected)

    def _submit(self) -> None:
        selected_types = tuple(
            drawing_type for drawing_type, checkbox in
            (("sld", self._sld), ("control", self._control)) if checkbox.isChecked()
        )
        try:
            if len(selected_types) != 1:
                raise ValueError(
                    "Select one drawing type per export. SLD and Control drawings "
                    "have separate drawing numbers and revision histories."
                )
            metadata = DrawingDocumentMetadata(
                project_name=self._project_name,
                project_id=self._project_id,
                drawing_number=self._drawing_number.text(),
                title=self._title.text(),
                discipline=self._discipline.text(),
                revision=self._revision.text(),
                status=str(self._status.currentData()),
                sheet_size=str(self._sheet.currentData()),
                scale=self._scale.text(),
            )
            if self._application is None:
                raise RuntimeError("Drawing Register requires the active Application service.")
            register = getattr(self._application, "drawing_register", None)
            if register is None or register.project_id != self._project_id:
                raise RuntimeError("The active project's Drawing Register is unavailable.")
            drawing_type = "SLD" if selected_types[0] == "sld" else "CONTROL"
            normalized_number = " ".join(metadata.drawing_number.split()).casefold()
            existing = next(
                (item for item in register.records
                 if " ".join(item.drawing_number.split()).casefold() == normalized_number),
                None,
            )
            register_status = {
                "Preliminary": "DRAFT",
                "For Review": "FOR_REVIEW",
                "Approved": "ISSUED",
                "As Built": "ISSUED",
            }[metadata.status]
            revision = DrawingRevision(
                revision=metadata.revision,
                title=metadata.title,
                discipline=metadata.discipline,
                status=register_status,
                sheet_size=metadata.sheet_size,
                scale=metadata.scale,
            )
            if existing is not None:
                if existing.drawing_type != drawing_type:
                    raise ValueError(
                        f"Drawing number {metadata.drawing_number!r} is already assigned "
                        f"to {existing.drawing_type}; drawing numbers are project-unique."
                    )
                if metadata.revision.casefold() in {
                    item.revision.casefold() for item in existing.revisions
                }:
                    raise ValueError(
                        f"Revision {metadata.revision!r} already exists for this drawing."
                    )
            request = DWGExportRequest(
                drawing_types=selected_types,
                symbol_profile=str(self._profile.currentData()),
                output_directory=Path(self._directory.text().strip()),
                file_stem=self._stem.text(),
                document_metadata=metadata,
            )
            self._on_export(request)
            if existing is not None:
                self._application.append_drawing_revision(existing.drawing_id, revision)
            else:
                self._application.create_drawing_record(
                    drawing_id=str(uuid4()),
                    drawing_type=drawing_type,
                    drawing_number=metadata.drawing_number,
                    initial_revision=revision,
                )
        except Exception as exc:
            QMessageBox.warning(self, "DWG export not started", str(exc))
            return
        self.accept()


__all__ = ["DWGExportDialog", "DWGExportRequest"]
