from __future__ import annotations

from core.application.events import ProjectClosed
from ui.projection.study_projection import StudyProjection


class _Application:
    def read_study_result(self, _study_id):
        return None

    def read_study_results(self):
        return ()

    @property
    def study_cases(self):
        return ()


class _Panel:
    def __init__(self):
        self.archive_rows = ("previous-project-record",)
        self.archive_verification = object()
        self.cases = ("previous-project-case",)

    def set_cases(self, rows):
        self.cases = tuple(rows)

    def set_archived_results(self, rows):
        self.archive_rows = tuple(rows)

    def set_archive_verification(self, report, *, error=None):
        self.archive_verification = report
        self.archive_error = error


def test_project_close_clears_project_scoped_archive_rows_and_integrity():
    panel = _Panel()
    projection = StudyProjection(application=_Application(), panel=panel)

    assert panel.archive_rows == ()
    assert panel.archive_verification is None

    panel.archive_rows = ("project-a-record",)
    panel.archive_verification = object()
    projection.refresh(ProjectClosed())

    assert panel.archive_rows == ()
    assert panel.archive_verification is None
    assert panel.cases == ()
    projection.dispose()
