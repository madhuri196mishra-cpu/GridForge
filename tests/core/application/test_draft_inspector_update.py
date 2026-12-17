# ============================================================
# GridForge V2
# File: tests/core/application/test_draft_inspector_update.py
# Author: Subhendu Mishra
# ============================================================

from __future__ import annotations

from types import SimpleNamespace

from core.application import create_application
from core.application.commands.draft_commands import (
    AddDraftEquipmentCommand,
    UpdateDraftEquipmentCommand,
)
from core.application.draft.network import DraftEquipment, DraftNetwork
from core.application.events import DraftChanged
from core.application.services.sld_service import SLDService
from core.network.network import Network
from ui.sld.sld_document import SLDDocument


def _application_with_transformer_draft():
    application = create_application(Network())
    initial = SLDDocument("project-test:initial", project_id="project-test")
    application.attach_sld_service(SLDService(
        initial,
        symbol_presentation_factory=lambda element_type: {
            "symbol_id": f"test-symbol-{element_type}",
            "definition_id": f"test-definition-{element_type}",
        },
    ))
    application.configure_project_presentation_contract(
        factory=lambda context: SLDDocument(
            f"{context.project_id}:sld", project_id=context.project_id
        ),
        serializer=lambda value: value.to_dict(),
        deserializer=lambda data: SLDDocument.from_dict(data),
    )
    application.new_project("Draft inspector regression", project_id="project-test")
    document_id = application.presentation.document_id
    application.set_draft_network(
        DraftNetwork.empty(
            "project-test",
            application.project_lifecycle.activation_generation,
        )
    )
    equipment = DraftEquipment(
        draft_id="transformer-draft-1",
        equipment_type="transformer",
        display_name="Transformer",
        terminal_contract=("HV", "LV"),
        engineering_data={"r": 0.01, "x": 0.05, "rate_mva": 10.0},
        placement=(120.0, 80.0),
        command_type="model.create_transformer",
        id_field="transformer_id",
    )
    application.execute(AddDraftEquipmentCommand(
        equipment=equipment.to_dict(),
        document_id=document_id,
    ))
    return application


def test_draft_engineering_intent_becomes_update_draft_command():
    application = _application_with_transformer_draft()
    intent = SimpleNamespace(
        identity_kind="draft",
        element_type="transformer",
        element_id="transformer-draft-1",
        values={"rate_mva": 25.0},
    )

    command = application.prepare_draft_engineering_update(intent)

    assert isinstance(command, UpdateDraftEquipmentCommand)
    assert command.payload["draft_id"] == "transformer-draft-1"
    assert dict(command.payload["changes"]["engineering_data"]) == {
        "r": 0.01,
        "x": 0.05,
        "rate_mva": 25.0,
    }


def test_draft_engineering_update_reaches_draft_network_and_emits_event():
    application = _application_with_transformer_draft()
    events = []
    application.event_bus.subscribe(DraftChanged, events.append)
    before_revision = application.revision

    command = application.prepare_draft_engineering_update(
        SimpleNamespace(
            identity_kind="draft",
            element_type="transformer",
            element_id="transformer-draft-1",
            values={"rate_mva": 25.0},
        )
    )
    result = application.execute(command)

    assert result.success
    updated = application.draft_network.require_equipment("transformer-draft-1")
    assert updated.engineering_data["rate_mva"] == 25.0
    assert updated.placement == (120.0, 80.0)
    assert updated.draft_id == "transformer-draft-1"
    assert application.read_network().elements == ()
    assert len(events) == 1
    assert events[0].payload["operation"] == "execute"
    # DraftNetwork is persisted inside the project package, so authoring
    # mutations advance project dirty-state revision without changing the
    # committed electrical topology or SLD presentation revision.
    assert application.revision.model_revision == before_revision.model_revision + 1
    assert application.revision.topology_revision == before_revision.topology_revision
    assert application.revision.presentation_revision == before_revision.presentation_revision


def test_draft_engineering_update_rejects_wrong_identity_scope():
    application = _application_with_transformer_draft()

    try:
        application.prepare_draft_engineering_update(
            SimpleNamespace(
                identity_kind="element",
                element_type="transformer",
                element_id="transformer-draft-1",
                values={"rate_mva": 25.0},
            )
        )
    except ValueError as exc:
        assert "draft projection identity" in str(exc)
    else:
        raise AssertionError("Expected draft identity scope validation to fail")


def test_draft_presentation_rotation_update_is_undoable_and_redoable():
    application = _application_with_transformer_draft()
    document_id = application.presentation.document_id

    result = application.execute(UpdateDraftEquipmentCommand(
        draft_id="transformer-draft-1",
        changes={"presentation": {"rotation": 90.0, "symbol_id": "transformer"}},
        document_id=document_id,
    ))
    assert result.success
    assert application.draft_network.require_equipment(
        "transformer-draft-1"
    ).presentation["rotation"] == 90.0

    undone = application.undo()
    assert undone is not None and undone.success
    restored = application.draft_network.require_equipment("transformer-draft-1")
    assert "rotation" not in restored.presentation

    redone = application.redo()
    assert redone is not None and redone.success
    assert application.draft_network.require_equipment(
        "transformer-draft-1"
    ).presentation["rotation"] == 90.0
