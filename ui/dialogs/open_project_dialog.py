# ============================================================
# GridForge V2 — Open Project Dialog
# ============================================================
"""Native project-file selection dialogue."""

from __future__ import annotations

from ui.core.qt import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class OpenProjectDialog(QDialog):
    """Select a GridForge project file without performing the transition."""

    def __init__(self, *, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("GridForgeOpenProjectDialog")
        self.setWindowTitle("Open GridForge Project")
        self.setModal(True)
        self.setMinimumWidth(560)
        self.setAccessibleName("Open GridForge project")
        self.setAccessibleDescription(
            "Choose a saved GridForge project file. The project is opened only "
            "after you confirm this dialogue."
        )

        heading = QLabel("Open an engineering project", self)
        heading.setObjectName("GridForgeOpenProjectHeading")
        guidance = QLabel(
            "Select a saved .gridforge project. Unsaved changes in the active "
            "project will be handled by the shared transition decision workflow.",
            self,
        )
        guidance.setWordWrap(True)

        self._path = QLineEdit(self)
        self._path.setObjectName("GridForgeProjectPath")
        self._path.setAccessibleName("Project file path")
        self._path.setAccessibleDescription("Path to the saved GridForge project file.")
        self._path.setPlaceholderText("Select a .gridforge project file…")
        self._path.textChanged.connect(self._refresh_validity)

        browse = QPushButton("Browse…", self)
        browse.setAccessibleName("Browse for GridForge project")
        browse.clicked.connect(self._browse)

        path_row = QHBoxLayout()
        path_row.addWidget(self._path, 1)
        path_row.addWidget(browse)

        self._validation = QLabel("Select a project file to continue.", self)
        self._validation.setObjectName("GridForgeOpenProjectValidation")
        self._validation.setWordWrap(True)

        self._buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Open
            | QDialogButtonBox.StandardButton.Cancel,
            parent=self,
        )
        self._buttons.accepted.connect(self.accept)
        self._buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(heading)
        layout.addWidget(guidance)
        layout.addLayout(path_row)
        layout.addWidget(self._validation)
        layout.addWidget(self._buttons)

        self._refresh_validity("")
        self._path.setFocus()

    @property
    def project_path(self) -> str:
        """Return the selected path without surrounding whitespace."""
        return self._path.text().strip()

    def _browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select GridForge Project",
            self.project_path,
            "GridForge Project (*.gridforge);;All Files (*)",
        )
        if path:
            self._path.setText(path)

    def _refresh_validity(self, value: str) -> None:
        valid = bool(value.strip())
        self._buttons.button(QDialogButtonBox.StandardButton.Open).setEnabled(valid)
        self._validation.setText(
            "" if valid else "Select a project file to continue."
        )

    def accept(self) -> None:
        """Do not dispatch an empty path."""
        if not self.project_path:
            self._refresh_validity(self._path.text())
            self._path.setFocus()
            return
        super().accept()


__all__ = ["OpenProjectDialog"]
