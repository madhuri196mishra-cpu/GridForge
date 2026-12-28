from types import SimpleNamespace

import pytest

from core.application.application import Application
from core.application.events import ProjectTransitionFailed


class _RevisionService:
    def __init__(self):
        self.restored = None

    def snapshot_state(self):
        return {"revision": 17}

    def restore_state(self, state):
        self.restored = state


class _EventBus:
    def __init__(self, *, fail_publish=False):
        self.events = []
        self.fail_publish = fail_publish

    def publish(self, event):
        if self.fail_publish:
            raise RuntimeError("event transport unavailable")
        self.events.append(event)


def _application_for_transition_failure(*, lifecycle_state="ACTIVE", context_id="project-old", generation=8,
                                        fail_publish=False):
    application = Application.__new__(Application)
    application._revision_service = _RevisionService()
    application._event_bus = _EventBus(fail_publish=fail_publish)
    application._project_lifecycle = SimpleNamespace(
        state=lifecycle_state,
        context=SimpleNamespace(project_id=context_id) if context_id else None,
        activation_generation=generation,
    )
    return application


def test_failed_project_transition_publishes_restored_project_and_rollback_metadata():
    application = _application_for_transition_failure()

    def fail_activation():
        raise ValueError("candidate activation rejected")

    with pytest.raises(ValueError, match="candidate activation rejected"):
        application._run_project_transition(fail_activation)

    assert application._revision_service.restored == {"revision": 17}
    assert len(application._event_bus.events) == 1
    event = application._event_bus.events[0]
    assert isinstance(event, ProjectTransitionFailed)
    assert event.payload["project_id"] == "project-old"
    assert event.payload["activation_generation"] == 8
    assert event.payload["lifecycle_state"] == "ACTIVE"
    assert event.payload["rollback_complete"] is True
    assert event.payload["failure_type"] == "ValueError"


def test_failed_project_transition_reports_incomplete_rollback_without_active_project():
    application = _application_for_transition_failure(
        lifecycle_state="ROLLBACK_FAILED", context_id=None, generation=8
    )

    def fail_activation():
        raise RuntimeError("rollback callback failed")

    with pytest.raises(RuntimeError, match="rollback callback failed"):
        application._run_project_transition(fail_activation)

    event = application._event_bus.events[0]
    assert event.payload["project_id"] is None
    assert event.payload["lifecycle_state"] == "ROLLBACK_FAILED"
    assert event.payload["rollback_complete"] is False


def test_transition_failure_event_transport_cannot_mask_original_activation_error():
    application = _application_for_transition_failure(fail_publish=True)

    def fail_activation():
        raise ValueError("original activation error")

    with pytest.raises(ValueError, match="original activation error"):
        application._run_project_transition(fail_activation)

    assert application._revision_service.restored == {"revision": 17}
