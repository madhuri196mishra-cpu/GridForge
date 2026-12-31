from uuid import UUID, uuid4

import pytest

from core.application.application import Application
from core.application.breaker_timing_commissioning import (
    BreakerTimingEvidence,
    BreakerTimingEvidenceApplicationService,
    BreakerTimingEvidenceCommandHandler,
    BreakerTimingEvidenceManager,
)
from core.application.command import Command
from core.application.command_manager import CommandManager


def evidence(**overrides):
    values = {
        "evidence_id": str(uuid4()),
        "project_id": "project-a",
        "breaker_id": "CB-01",
        "test_type": "trip_to_full_clearing",
        "measured_time_s": 0.085,
        "acceptance_min_s": 0.060,
        "acceptance_max_s": 0.110,
        "pole": "ALL",
        "test_instrument_id": "BREAKER-ANALYZER-01",
        "calibration_reference": "CAL-2026-001",
        "performed_at": "2026-12-31T09:00:00+05:30",
        "operator_id": "operator-1",
        "protection_function_id": "OC-51",
        "trip_circuit_reference": "TRIP-CKT-01",
        "project_revision": 12,
    }
    values.update(overrides)
    return BreakerTimingEvidence(**values)


def test_evidence_round_trips_strictly():
    record = evidence()
    assert BreakerTimingEvidence.from_dict(record.to_dict()) == record
    with pytest.raises(ValueError, match="Unknown"):
        BreakerTimingEvidence.from_dict({**record.to_dict(), "unknown": True})


def test_reviewed_disposition_requires_reviewer_and_timestamp():
    with pytest.raises(ValueError, match="reviewer_id"):
        evidence(status="accepted")
    accepted = evidence(
        status="accepted",
        reviewer_id="reviewer-1",
        reviewed_at="2026-12-31T10:00:00+05:30",
    )
    assert accepted.status == "accepted"


def test_recorded_limits_are_not_approval():
    record = evidence(measured_time_s=0.2)
    assert record.within_recorded_acceptance_limits is False
    assert record.status == "recorded"


def test_invalid_timing_and_acceptance_ranges_are_rejected():
    with pytest.raises(ValueError, match="finite and positive"):
        evidence(measured_time_s=0.0)
    with pytest.raises(ValueError, match="below"):
        evidence(acceptance_min_s=0.12, acceptance_max_s=0.10)


def test_manager_compare_and_swap_rejects_stale_snapshot():
    manager = BreakerTimingEvidenceManager()
    record = evidence()
    assert manager.restore_records(expected_current=(), replacement=(record,)) == (record,)
    with pytest.raises(RuntimeError, match="changed"):
        manager.restore_records(expected_current=(), replacement=())


def test_application_service_emits_scoped_command():
    manager = BreakerTimingEvidenceManager()
    submitted = []
    service = BreakerTimingEvidenceApplicationService(
        manager,
        execute=lambda command: submitted.append(command),
        scope_provider=lambda: ("project-a", 4),
    )
    service.record(evidence())
    assert len(submitted) == 1
    assert isinstance(submitted[0].command_id, UUID)
    assert submitted[0].payload["activation_generation"] == 4


def test_command_undo_restores_prior_snapshot():
    manager = BreakerTimingEvidenceManager()
    record = evidence()

    class Transaction:
        def record_undo(self, callback):
            self.callback = callback

    transaction = Transaction()
    command = Command(
        command_type=BreakerTimingEvidenceCommandHandler.COMMAND_TYPE,
        payload={
            "project_id": "project-a",
            "activation_generation": 3,
            "record": record,
            "expected_current": (),
            "replacement": (record,),
        },
        command_id=uuid4(),
    )
    handler = BreakerTimingEvidenceCommandHandler(
        manager, lambda: ("project-a", 3)
    )
    result = handler(command, None, transaction)
    assert result.success
    assert manager.export_records() == (record,)
    transaction.callback()
    assert manager.export_records() == ()


def test_stale_activation_and_cross_project_records_are_rejected():
    manager = BreakerTimingEvidenceManager()
    record = evidence()

    class Transaction:
        def record_undo(self, callback):
            self.callback = callback

    command = Command(
        command_type=BreakerTimingEvidenceCommandHandler.COMMAND_TYPE,
        payload={
            "project_id": "project-a",
            "activation_generation": 2,
            "record": record,
            "expected_current": (),
            "replacement": (record,),
        },
        command_id=uuid4(),
    )
    handler = BreakerTimingEvidenceCommandHandler(
        manager, lambda: ("project-a", 3)
    )
    with pytest.raises(RuntimeError, match="stale project activation"):
        handler(command, None, Transaction())
    with pytest.raises(RuntimeError, match="active matching project"):
        BreakerTimingEvidenceApplicationService(
            manager, lambda command: None, lambda: ("project-b", 1)
        ).record(record)


def test_application_project_history_undoes_and_redoes_evidence():
    manager = BreakerTimingEvidenceManager()
    handler = BreakerTimingEvidenceCommandHandler(manager, lambda: ("project-a", 0))
    command_manager = CommandManager(context=object(), handlers=handler.handlers())
    application = Application(command_manager=command_manager)
    service = BreakerTimingEvidenceApplicationService(
        manager, application.execute, lambda: ("project-a", 0)
    )
    record = evidence()
    assert service.record(record).success
    assert manager.export_records() == (record,)
    assert application.can_undo_project()
    assert application.undo_project().success
    assert manager.export_records() == ()
    assert application.redo_project().success
    assert manager.export_records() == (record,)
