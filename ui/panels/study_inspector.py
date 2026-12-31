# ============================================================
# File: ui/panels/study_inspector.py
# GridForge V2 — Contextual Study Inspector
# ============================================================

"""Contextual Study Case authoring, lifecycle commands and read-only diagnostics."""

from __future__ import annotations

from ui.core.qt import QLabel, QScrollArea, QTabWidget, QVBoxLayout, QWidget


class StudyInspectorWidget(QWidget):
    """Host the new-case editor and read-only selected-case diagnostics.

    Study definitions and execution state remain Application-owned. The
    embedded widgets are supplied by StudyCasesPanelWidget so their existing
    controller bindings and identity-preserving selection remain canonical.
    """

    def __init__(
        self,
        *,
        dashboard: QWidget | None = None,
        authoring_widget: QWidget | None = None,
        command_widget: QWidget | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("GridForgeStudyInspector")
        self.setAccessibleName("Studies and Results inspector")
        self.setAccessibleDescription(
            "Author a Study Case or review the selected case lifecycle, freshness, validation, "
            "solver convergence, result availability, configuration, provenance and diagnostics."
        )
        self._identity = QLabel("Select a Study Case in Explorer.", self)
        self._identity.setAccessibleName("Selected Study Case identity")
        self._identity.setWordWrap(True)
        self._status = QLabel("Lifecycle: —", self)
        self._status.setAccessibleName("Study lifecycle status")
        self._freshness = QLabel("Revision freshness: —", self)
        self._freshness.setAccessibleName("Study revision freshness")
        self._input_validation = QLabel("Input validation: —", self)
        self._input_validation.setAccessibleName("Study input validation")
        self._solver_convergence = QLabel("Solver convergence: —", self)
        self._solver_convergence.setAccessibleName("Study solver convergence")
        self._numerical_result = QLabel("Numerical result availability: —", self)
        self._numerical_result.setAccessibleName("Study numerical result availability")
        self._configuration = QLabel("Configuration: —", self)
        self._configuration.setAccessibleName("Study configuration")
        self._configuration.setWordWrap(True)
        self._provenance = QLabel("Source revision: —", self)
        self._provenance.setAccessibleName("Study source revision provenance")
        self._diagnostics = QLabel("Execution / solver diagnostics: —", self)
        self._diagnostics.setAccessibleName("Study execution and solver diagnostics")
        self._diagnostics.setWordWrap(True)
        self._dashboard = dashboard
        self._disposed = False
        self._owned_children = tuple(widget for widget in (dashboard, authoring_widget, command_widget) if widget is not None)
        self._dispose_pending_children: tuple[QWidget, ...] | None = None

        details_page = QWidget(self)
        details_layout = QVBoxLayout(details_page)
        for widget in (
            self._identity, self._status, self._freshness, self._input_validation,
            self._solver_convergence, self._numerical_result, self._configuration,
            self._provenance, self._diagnostics,
        ):
            details_layout.addWidget(widget)
        if dashboard is not None:
            dashboard.setParent(details_page)
            details_layout.addWidget(dashboard)
            dashboard.hide()
        details_layout.addStretch(1)

        self._tabs = QTabWidget(self)
        self._tabs.setObjectName("StudyInspectorTabs")
        self._tabs.setAccessibleName("Study Inspector pages")
        self._tabs.setAccessibleDescription("Switch between New Case authoring and Case Details.")
        self._programmatic_tab_change = False
        self._user_changed_tab = False
        self._new_case_tab_index: int | None = None
        if authoring_widget is not None:
            authoring_scroll = QScrollArea(self._tabs)
            authoring_scroll.setWidgetResizable(True)
            authoring_scroll.setWidget(authoring_widget)
            self._new_case_tab_index = self._tabs.addTab(authoring_scroll, "New Case")
        self._case_details_tab_index = self._tabs.addTab(details_page, "Case Details")
        self._tab_changed_callback = self._on_tab_changed
        self._tabs.currentChanged.connect(self._tab_changed_callback)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        if command_widget is not None:
            command_widget.setParent(self)
            layout.addWidget(command_widget)
        layout.addWidget(self._tabs, 1)

    @property
    def is_disposed(self) -> bool:
        return self._disposed

    def _on_tab_changed(self, _index: int) -> None:
        if not self._disposed and not self._programmatic_tab_change:
            self._user_changed_tab = True

    def _select_context_tab(self, index: int | None) -> None:
        if index is None or index < 0 or self._tabs.currentIndex() == index:
            return
        self._programmatic_tab_change = True
        try:
            self._tabs.setCurrentIndex(index)
        finally:
            self._programmatic_tab_change = False

    @staticmethod
    def _format_detail_lines(
        lines: tuple[str, ...], *, prefix: str, limit: int = 18
    ) -> str:
        """Render flattened read-model values as bounded, readable key/value fields."""
        rendered = []
        for line in lines[:limit]:
            key, separator, value = line.partition(":")
            if not separator:
                rendered.append(line)
                continue
            normalized = key.removeprefix(prefix).strip(". ")
            label = normalized.replace(".", " / ").replace("_", " ").strip().title()
            rendered.append(f"{label or 'Detail'}: {value.strip()}")
        if len(lines) > limit:
            rendered.append(f"… {len(lines) - limit} additional fields omitted")
        return "\n".join(rendered) if rendered else "Not published by the Study Case read model."

    @staticmethod
    def _execution_section(lines: tuple[str, ...]) -> tuple[str, ...]:
        """Prioritize published execution and solver fields without interpreting values."""
        preferred = ("last_execution.", "solver.", "result.", "execution.", "diagnostic")
        ordered = tuple(
            line for prefix in preferred for line in lines
            if line.lower().startswith(prefix)
        )
        remaining = tuple(line for line in lines if line not in ordered)
        return ordered + remaining

    def dispose(self) -> None:
        """Release adopted child lifecycle contracts and the exact tab callback."""
        self._disposed = True
        try:
            self._tabs.currentChanged.disconnect(self._tab_changed_callback)
        except (RuntimeError, TypeError):
            pass
        if self._dispose_pending_children is None:
            self._dispose_pending_children = self._owned_children
        remaining: list[QWidget] = []
        failures: list[BaseException] = []
        for widget in self._dispose_pending_children:
            dispose = getattr(widget, "dispose", None)
            if callable(dispose):
                try:
                    dispose()
                except BaseException as exc:
                    failures.append(exc)
                    remaining.append(widget)
        self._dispose_pending_children = tuple(remaining)
        if failures:
            raise BaseExceptionGroup(
                "StudyInspector child disposal incomplete; failed children remain retryable.",
                failures,
            )
        self._dashboard = None
        self._owned_children = ()

    def set_study_case(self, row: object | None) -> None:
        """Refresh from an Application read-model row; never mutate the selected case."""
        if self._disposed:
            return
        if row is None:
            if not self._user_changed_tab:
                self._select_context_tab(self._new_case_tab_index)
            self._identity.setText("No Study Case selected.")
            self._status.setText("Lifecycle: —")
            self._freshness.setText("Revision freshness: —")
            self._input_validation.setText("Input validation: —")
            self._solver_convergence.setText("Solver convergence: —")
            self._numerical_result.setText("Numerical result availability: —")
            self._configuration.setText("Configuration: —")
            self._provenance.setText("Source revision: —")
            self._diagnostics.setText("Execution / solver diagnostics: No selected case.")
            if self._dashboard is not None:
                self._dashboard.hide()
            return

        if not self._user_changed_tab:
            self._select_context_tab(self._case_details_tab_index)
        name = str(getattr(row, "display_name", "Study Case"))
        study_type = str(getattr(row, "study_type", "unknown"))
        status = str(getattr(row, "status", "unknown"))
        current = bool(getattr(row, "current", True))
        self._identity.setText(f"{name}\nType: {study_type}")
        self._status.setText(f"Lifecycle: {status}")
        self._freshness.setText(
            "Revision freshness: CURRENT" if current else "Revision freshness: STALE"
        )
        details = tuple(str(value) for value in (getattr(row, "details", ()) or ()))
        validation_lines = tuple(
            value for value in details
            if value.lower().startswith((
                "validation", "input_validation", "configuration.validation",
            ))
        )
        self._input_validation.setText(
            "Input Validation\n" + self._format_detail_lines(
                validation_lines, prefix="validation", limit=12
            )
            if validation_lines else
            "Input validation: no separate validation report is published by the Study Case read model."
        )
        numerical = next(
            (value for value in details
             if value.startswith("last_execution.numerical_result_available:")),
            None,
        )
        self._numerical_result.setText(
            "Numerical result availability: "
            + (numerical.partition(":")[2].strip() if numerical else "not reported by the result read model")
        )
        solver_lines = tuple(
            value for value in details
            if value.startswith(("last_execution.solver.", "last_execution.diagnostic:"))
        )
        self._solver_convergence.setText(
            "Solver convergence / diagnostics\n"
            + self._format_detail_lines(solver_lines, prefix="last_execution.solver", limit=12)
            if solver_lines else "Solver convergence: not reported by the selected result."
        )
        configuration = tuple(
            value for value in details if value.startswith("configuration")
        )
        provenance = tuple(
            value for value in details if value.startswith("case_source_revision")
        )
        execution = tuple(
            value for value in details
            if not value.startswith("configuration")
            and not value.startswith("case_source_revision")
            and not value.startswith("last_execution.solver.")
            and not value.startswith("last_execution.diagnostic:")
            and not value.startswith("last_execution.numerical_result_available:")
        )
        self._configuration.setText(
            "Study Configuration\n" + self._format_detail_lines(
                configuration, prefix="configuration", limit=24
            )
        )
        self._provenance.setText(
            "Source Revision / Provenance\n" + self._format_detail_lines(
                provenance, prefix="case_source_revision", limit=12
            )
        )
        message = str(getattr(row, "message", "") or "").strip()
        diagnostics = (
            (f"Lifecycle detail: {message}",) if message else ()
        ) + self._execution_section(execution)
        diagnostic_text = (
            "\n".join(diagnostics[:24])
            if diagnostics else "No execution diagnostics are published."
        )
        if len(diagnostics) > 24:
            diagnostic_text += f"\n… {len(diagnostics) - 24} additional diagnostics omitted"
        self._diagnostics.setText("Execution & Solver Diagnostics\n" + diagnostic_text)
        if self._dashboard is not None:
            self._dashboard.setVisible(study_type == "transient_stability")


__all__ = ["StudyInspectorWidget"]
