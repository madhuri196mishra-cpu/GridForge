# ============================================================
# GridForge V2 — New Project Dialog
# ============================================================
"""Validated project identity entry for the native workbench."""

from __future__ import annotations

from ui.core.qt import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)


class NewProjectDialog(QDialog):
    """Collect a project name before requesting the Application transition."""

    def __init__(self, *, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("GridForgeNewProjectDialog")
        self.setWindowTitle("New GridForge Project")
        self.setModal(True)
        self.setMinimumWidth(440)
        self.setAccessibleName("New GridForge project")
        self.setAccessibleDescription(
            "Enter a project name. The Application will create the project "
            "through the existing lifecycle and transition safeguards."
        )

        heading = QLabel("Create an engineering project", self)
        heading.setObjectName("GridForgeNewProjectHeading")
        guidance = QLabel(
            "Choose a clear project name. You can configure and save the project "
            "location after creation.",
            self,
        )
        guidance.setWordWrap(True)

        self._name = QLineEdit("Untitled Project", self)
        self._name.setObjectName("GridForgeProjectName")
        self._name.setAccessibleName("Project name")
        self._name.setAccessibleDescription(
            "Required project name. Leading and trailing whitespace is ignored."
        )
        self._name.setMaxLength(120)
        self._name.textChanged.connect(self._refresh_validity)

        self._validation = QLabel(" ", self)
        self._validation.setObjectName("GridForgeProjectNameValidation")
        self._validation.setWordWrap(True)

        form = QFormLayout()
        form.addRow("Project name", self._name)

        self._buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel,
            parent=self,
        )
        self._buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Create Project")
        self._buttons.accepted.connect(self.accept)
        self._buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(heading)
        layout.addWidget(guidance)
        layout.addLayout(form)
        layout.addWidget(self._validation)
        layout.addWidget(self._buttons)

        self._refresh_validity(self._name.text())
        self._name.selectAll()
        self._name.setFocus()

    @property
    def project_name(self) -> str:
        """Return the validated, normalized project name."""
        return self._name.text().strip()

    def _refresh_validity(self, value: str) -> None:
        valid = bool(value.strip())
        button = self._buttons.button(QDialogButtonBox.StandardButton.Ok)
        button.setEnabled(valid)
        self._validation.setText(
            "" if valid else "Enter a project name to continue."
        )

    def accept(self) -> None:
        """Reject empty names even if acceptance is invoked programmatically."""
        name = self.project_name
        if not name:
            self._refresh_validity(self._name.text())
            self._name.setFocus()
            return
        super().accept()


__all__ = ["NewProjectDialog"]
