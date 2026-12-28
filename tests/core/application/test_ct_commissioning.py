from uuid import UUID, uuid4

import pytest

from core.application.ct_commissioning import (
    CTCommissioningEvidence,
    CTCommissioningEvidenceManager,
    CTCommissioningEvidenceApplicationService,
    CTCommissioningEvidenceCommandHandler,
)
from core.application.application import Application
from core.application.command import Command
from core.application.command_manager import CommandManager
from core.application.project import ProjectContext
from core.model.bus import Bus
from core.network import Network
from core.persistence.project_persistence import (
    ProjectPersistenceError,
    ProjectPersistenceService,
)


def evidence(**overrides):
    values = {
        "evidence_id": str(uuid4()),
        "project_id": "project-a",
        "ct_id": "CT-01",
        "test_type": "ratio",
        "observed_value": 100.0,
        "unit": "A/A",
        "acceptance_criteria": "100:1 ± 0.5%",
        "instrument_id": "TEST-SET-01",
        "calibration_reference": "CAL-2026-001",
        "performed_at": "2026-12-18T09:00:00+05:30",
        "operator_id": "operator-1",
    }
    values.update(overrides)
    return CTCommissioningEvidence(**values)


def test_ct_commissioning_evidence_round_trips_strictly():
    record = evidence()
    restored = CTCommissioningEvidence.from_dict(record.to_dict())
    assert restored == record
    with pytest.raises(ValueError, match="Unknown"):
        CTCommissioningEvidence.from_dict({**record.to_dict(), "unrecognized": True})


def test_reviewed_disposition_requires_reviewer_and_timestamp():
    with pytest.raises(ValueError, match="reviewer_id"):
        evidence(status="accepted")
    reviewed = evidence(status="accepted", reviewer_id="reviewer-1",
                        reviewed_at="2026-12-18T10:00:00+05:30")
    assert reviewed.status == "accepted"


def test_evidence_manager_compare_and_swap_rejects_stale_snapshot():
    manager = CTCommissioningEvidenceManager()
    first = evidence()
    assert manager.restore_records(expected_current=(), replacement=(first,)) == (first,)
    with pytest.raises(RuntimeError, match="changed"):
        manager.restore_records(expected_current=(), replacement=())


def test_project_persistence_codec_enforces_project_and_duplicate_identity():
    record = evidence()
    encoded = [record.to_dict()]
    assert ProjectPersistenceService._deserialize_ct_commissioning_evidence(
        encoded, "project-a"
    ) == (record,)
    with pytest.raises(ProjectPersistenceError, match="different project"):
        ProjectPersistenceService._deserialize_ct_commissioning_evidence(encoded, "project-b")
    with pytest.raises(ProjectPersistenceError, match="duplicate"):
        ProjectPersistenceService._deserialize_ct_commissioning_evidence(
            [record.to_dict(), record.to_dict()], "project-a"
        )



def test_record_service_emits_command_with_required_identity():
    manager = CTCommissioningEvidenceManager()
    submitted = []
    service = CTCommissioningEvidenceApplicationService(
        manager,
        execute=lambda command: submitted.append(command),
        scope_provider=lambda: ("project-a", 3),
    )
    service.record(evidence())
    assert len(submitted) == 1
    assert isinstance(submitted[0].command_id, UUID)


def test_evidence_command_rejects_unrelated_snapshot_mutation():
    manager = CTCommissioningEvidenceManager()
    declared = evidence()
    unrelated = evidence()
    manager.restore_records(expected_current=(), replacement=(unrelated,))
    changed_unrelated = evidence(
        evidence_id=unrelated.evidence_id,
        ct_id="CT-OTHER",
    )
    replacement = (declared, changed_unrelated)
    command = Command(
        command_type=CTCommissioningEvidenceCommandHandler.COMMAND_TYPE,
        payload={
            "project_id": "project-a",
            "activation_generation": 2,
            "record": declared,
            "expected_current": (unrelated,),
            "replacement": replacement,
        },
        command_id=uuid4(),
    )

    class Transaction:
        def record_undo(self, callback):
            self.callback = callback

    handler = CTCommissioningEvidenceCommandHandler(manager, lambda: ("project-a", 2))
    with pytest.raises(ValueError, match="only its declared evidence identity"):
        handler(command, None, Transaction())


def test_performed_timestamp_is_required():
    with pytest.raises(ValueError, match="performed_at"):
        evidence(performed_at=None)



def test_evidence_command_registers_undo_and_restores_prior_snapshot():
    manager = CTCommissioningEvidenceManager()
    record = evidence()

    class Transaction:
        def record_undo(self, callback):
            self.callback = callback

    transaction = Transaction()
    command = Command(
        command_type=CTCommissioningEvidenceCommandHandler.COMMAND_TYPE,
        payload={
            "project_id": "project-a",
            "activation_generation": 4,
            "record": record,
            "expected_current": (),
            "replacement": (record,),
        },
        command_id=uuid4(),
    )
    handler = CTCommissioningEvidenceCommandHandler(
        manager, lambda: ("project-a", 4)
    )

    result = handler(command, None, transaction)
    assert result.success
    assert manager.export_records() == (record,)

    transaction.callback()
    assert manager.export_records() == ()



def test_project_package_round_trips_ct_commissioning_evidence(tmp_path):
    context = ProjectContext("project-a", "CT commissioning round trip", None)
    network = Network()
    network.add_bus(Bus("BUS-01", name="Bus 1", nominal_voltage_kv=11.0))
    path = tmp_path / "ct-commissioning.gridforge"
    record = evidence()

    persistence = ProjectPersistenceService()
    persistence.save(
        context,
        network,
        None,
        path,
        ct_commissioning_evidence=(record,),
    )
    loaded = persistence.load(path)

    assert loaded.context.project_id == "project-a"
    assert loaded.ct_commissioning_evidence == (record,)



def test_application_project_history_undoes_and_redoes_ct_evidence():
    manager = CTCommissioningEvidenceManager()
    handler = CTCommissioningEvidenceCommandHandler(
        manager, lambda: ("project-a", 0)
    )
    command_manager = CommandManager(
        context=object(),
        handlers=handler.handlers(),
    )
    application = Application(command_manager=command_manager)
    service = CTCommissioningEvidenceApplicationService(
        manager,
        execute=application.execute,
        scope_provider=lambda: ("project-a", 0),
    )
    record = evidence()

    result = service.record(record)
    assert result.success
    assert manager.export_records() == (record,)
    assert application.can_undo_project() is True

    undone = application.undo_project()
    assert undone is not None and undone.success
    assert manager.export_records() == ()
    assert application.can_redo_project() is True

    redone = application.redo_project()
    assert redone is not None and redone.success
    assert manager.export_records() == (record,)
