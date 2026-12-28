# ============================================================
# File: ui/editors/study/study_tool_runtime.py
# GridForge V2 — Study Tool Runtime
# Author: Subhendu Mishra
# ============================================================

"""Lightweight Study editor actions over Application-owned study boundaries."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ui.tools.tool_definition import ToolDefinition


class StudyToolRuntime:
    """Route Study presentation actions without becoming a second study authority."""

    TOOL_DEFINITIONS = (
        ToolDefinition(
            "run_study", "Run Study",
            "Run the selected Study Case through StudyCaseController.",
            icon_id=None, editor_types=("study",),
            capabilities=("study", "execute"), supported_modes=("select",),
            default_mode="select", category="study",
        ),
        ToolDefinition(
            "inspect_result", "Inspect Result",
            "Focus the selected Application-published Study result and its provenance.",
            icon_id=None, editor_types=("study",),
            capabilities=("result", "inspect"), supported_modes=("select",),
            default_mode="select", category="results",
        ),
        ToolDefinition(
            "compare_results", "Compare Results",
            "Compare two selected executions from Results, Transient Runs or Execution Archive through Application.",
            icon_id=None, editor_types=("study",),
            capabilities=("result", "compare"), supported_modes=("select",),
            default_mode="select", category="results",
        ),
        ToolDefinition(
            "plot", "Plot Result",
            "Plot supported channels from the selected immutable Study result.",
            icon_id=None, editor_types=("study",),
            capabilities=("result", "plot"), supported_modes=("select",),
            default_mode="select", category="results",
        ),
        ToolDefinition(
            "filter", "Filter Results",
            "Focus presentation-only filters over published Study result read models.",
            icon_id=None, editor_types=("study",),
            capabilities=("result", "filter"), supported_modes=("select",),
            default_mode="select", category="results",
        ),
        ToolDefinition(
            "export", "Export",
            "Export a selected published result or live/archive execution comparison.",
            icon_id="export", editor_types=("study",),
            capabilities=("result", "export"), supported_modes=("select",),
            default_mode="select", category="results",
        ),
    )

    def __init__(self, *, application: Any, study_case_controller: Any | None = None) -> None:
        if application is None:
            raise ValueError("application is required.")
        self._application = application
        self._study_case_controller = study_case_controller
        self._study_case_id_provider: Callable[[], object | None] | None = None
        self._reports_view: Any | None = None
        self._active_tool_id = "run_study"

    @property
    def active_tool_id(self) -> str:
        return self._active_tool_id

    @property
    def definitions(self) -> tuple[ToolDefinition, ...]:
        return self.TOOL_DEFINITIONS

    def bind_study_case_controller(self, controller: Any) -> None:
        if (
            controller is None
            or not callable(getattr(controller, "run_study", None))
            or not callable(getattr(controller, "cancel_study", None))
        ):
            raise TypeError("controller must expose run_study() and cancel_study().")
        self._study_case_controller = controller

    def bind_study_case_selection_provider(
        self, provider: Callable[[], object | None]
    ) -> None:
        if not callable(provider):
            raise TypeError("Study Case selection provider must be callable.")
        self._study_case_id_provider = provider

    def bind_reports_view(self, reports_view: Any) -> None:
        required = (
            "inspect_selected_result", "compare_selected_executions",
            "plot_selected_result", "focus_result_filters",
        )
        if reports_view is None or any(
            not callable(getattr(reports_view, name, None)) for name in required
        ):
            raise TypeError("Reports view must expose the canonical Study result actions.")
        self._reports_view = reports_view

    def activate(self, tool_id: str) -> object:
        """Activate and dispatch a concrete Study workflow through its owning boundary."""
        normalized = str(tool_id).strip()
        if normalized not in {item.tool_id for item in self.TOOL_DEFINITIONS}:
            raise KeyError(f"Unknown or deferred Study tool: {tool_id!r}")
        self._active_tool_id = normalized

        if normalized == "run_study":
            if self._study_case_controller is None:
                raise RuntimeError("StudyCaseController is not bound.")
            if self._study_case_id_provider is None:
                raise RuntimeError("Study Case selection is not bound.")
            study_id = self._study_case_id_provider()
            if study_id is None:
                raise RuntimeError("Select a Study Case before running a study.")
            return self.run_selected(study_id)

        if normalized == "export":
            # The composition-root host owns file dialogs and Application export.
            return normalized
        if self._reports_view is None:
            raise RuntimeError("ReportsWorkspaceView is not bound.")

        actions = {
            "inspect_result": self._reports_view.inspect_selected_result,
            "compare_results": self._reports_view.compare_selected_executions,
            "plot": self._reports_view.plot_selected_result,
            "filter": self._reports_view.focus_result_filters,
        }
        return actions[normalized]()

    def run_selected(self, study_id: object) -> object:
        if self._study_case_controller is None:
            raise RuntimeError("StudyCaseController is not bound.")
        return self._study_case_controller.run_study(study_id)

    def export_selected_result(self) -> str:
        """Export the selected contingency Study Case through its controller."""
        if self._study_case_controller is None:
            raise RuntimeError("StudyCaseController is not bound.")
        if self._study_case_id_provider is None:
            raise RuntimeError("Study Case selection is not bound.")
        study_id = self._study_case_id_provider()
        if study_id is None:
            raise RuntimeError("Select a Study Case before exporting its result.")
        export = getattr(self._study_case_controller, "export_contingency_result", None)
        if not callable(export):
            raise RuntimeError("StudyCaseController does not expose contingency result export.")
        payload = export(study_id)
        if not isinstance(payload, str) or not payload:
            raise RuntimeError("The selected Contingency Study Result could not be exported.")
        return payload

    def export_selected_comparison(
        self, left_source: str, left_record_id: object,
        right_source: str, right_record_id: object,
    ) -> str:
        """Export selected live/archive runs through StudyCaseController/Application."""
        if self._study_case_controller is None:
            raise RuntimeError("StudyCaseController is not bound.")
        export = getattr(self._study_case_controller, "export_study_comparison", None)
        if not callable(export):
            raise RuntimeError("StudyCaseController does not expose unified comparison export.")
        return export(left_source, left_record_id, right_source, right_record_id)

    def active_tool(self) -> ToolDefinition:
        return next(item for item in self.TOOL_DEFINITIONS if item.tool_id == self._active_tool_id)


__all__ = ["StudyToolRuntime"]
