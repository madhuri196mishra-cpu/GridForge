from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

from core.application.events import StudyCompleted
from ui.projection.study_projection import StudyProjection


class _Application:
    def __init__(self):
        self.project_id = uuid4()
        self.study_id = uuid4()
        self.archive_rows = ()
        self.archive_reads = 0
        self.verification_reads = 0
        self.project_lifecycle = SimpleNamespace(
            state="ACTIVE",
            has_project=True,
            context=SimpleNamespace(project_id=self.project_id),
            activation_generation=7,
        )

    @property
    def study_cases(self):
        return ()

    def read_study_result(self, _study_id):
        return None

    def read_study_results(self):
        return ()

    def study_case(self, _study_id):
        return None

    def read_archived_study_results(self):
        self.archive_reads += 1
        return self.archive_rows

    def verify_archived_study_results(self):
        self.verification_reads += 1
        return SimpleNamespace(status="verified", scanned_count=len(self.archive_rows))


class _Panel:
    def __init__(self):
        self.archive_rows = ()
        self.archive_verification = None

    def set_cases(self, _rows):
        pass

    def set_archived_results(self, rows):
        self.archive_rows = tuple(rows)

    def set_archive_verification(self, report, *, error=None):
        self.archive_verification = report
        self.archive_error = error

    def set_result_details(self, _title, _lines):
        pass


def test_terminal_study_event_refreshes_archive_rows_and_integrity():
    application = _Application()
    panel = _Panel()
    projection = StudyProjection(application=application, panel=panel)

    # Model the archive record becoming visible after StudyCoordinator's
    # terminal persistence attempt and before its StudyCompleted event.
    application.archive_rows = ("newly-persisted-record",)
    application.archive_reads = 0
    application.verification_reads = 0

    projection.refresh(StudyCompleted(metadata={
        "study_id": str(application.study_id),
        "study_type": "protection",
        "project_id": str(application.project_id),
        "activation_generation": 7,
    }))

    assert application.archive_reads == 1
    assert application.verification_reads == 1
    assert panel.archive_rows == ("newly-persisted-record",)
    assert panel.archive_verification.status == "verified"
    projection.dispose()


def test_terminal_event_from_another_project_does_not_refresh_archive():
    application = _Application()
    panel = _Panel()
    projection = StudyProjection(application=application, panel=panel)
    application.archive_reads = 0
    application.verification_reads = 0

    projection.refresh(StudyCompleted(metadata={
        "study_id": str(application.study_id),
        "study_type": "protection",
        "project_id": str(uuid4()),
        "activation_generation": 7,
    }))

    assert application.archive_reads == 0
    assert application.verification_reads == 0
    projection.dispose()
