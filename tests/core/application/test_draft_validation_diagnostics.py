from __future__ import annotations

from core.application.bootstrap import create_application
from core.application.draft.diagnostics import (
    DraftNetworkValidationError,
    DraftValidationDiagnostic,
)
from core.application.draft.network import DraftEquipment, DraftNetwork
from core.network import Network


def _required_terminal_draft() -> DraftNetwork:
    draft = DraftNetwork("diagnostic-project", 1)
    draft.add_equipment(DraftEquipment(
        draft_id="draft-breaker-17",
        equipment_type="breaker",
        display_name="Breaker 17",
        terminal_contract=("A", "B"),
        command_type="model.create_breaker",
        id_field="breaker_id",
        required_connection_terminals=("A", "B"),
    ))
    return draft


def test_required_terminal_diagnostics_are_typed_scoped_and_non_mutating():
    draft = _required_terminal_draft()
    revision = draft.revision
    snapshot_id = draft.snapshot_id

    diagnostics = draft.required_connection_diagnostics(document_id="sld-diagnostic")

    assert len(diagnostics) == 2
    assert all(isinstance(item, DraftValidationDiagnostic) for item in diagnostics)
    first = diagnostics[0]
    assert first.code == "terminal.required_missing"
    assert first.document_id == "sld-diagnostic"
    assert first.project_id == "diagnostic-project"
    assert first.activation_generation == 1
    assert first.draft_revision == revision
    assert first.snapshot_id == snapshot_id
    assert first.target_identity == ("draft-breaker-17", "DRAFT_TERMINAL", "A")
    assert first.target_domain == "terminal"
    assert first.corrective_action
    assert draft.revision == revision


def test_structural_diagnostics_preserve_equipment_navigation_identity():
    draft = _required_terminal_draft()

    diagnostics = draft.validation_diagnostics(document_id="sld-diagnostic")

    assert len(diagnostics) == 1
    diagnostic = diagnostics[0]
    assert diagnostic.code == "equipment.placement_missing"
    assert diagnostic.target_identity == "draft-breaker-17"
    assert diagnostic.target_domain == "node"


def test_application_exposes_document_scoped_draft_diagnostics():
    application = create_application(Network())
    draft = _required_terminal_draft()
    application.set_draft_network(draft)

    diagnostics = application.read_draft_validation_diagnostics()

    assert len(diagnostics) == 3
    assert all(isinstance(item, DraftValidationDiagnostic) for item in diagnostics)
    assert {item.code for item in diagnostics} == {
        "equipment.placement_missing",
        "terminal.required_missing",
    }


def test_typed_validation_error_requires_and_retains_immutable_diagnostics():
    diagnostic = DraftValidationDiagnostic(
        code="connection.endpoint_invalid",
        message="Wire endpoint is no longer available.",
        connection_id="draft-wire-1",
        target_kind="connection",
        corrective_action="Reconnect the wire to a valid endpoint.",
    )

    error = DraftNetworkValidationError((diagnostic,))

    assert error.diagnostics == (diagnostic,)
    assert str(error).startswith("Draft validation failed:")
    assert diagnostic.target_identity == "draft-wire-1"
    assert diagnostic.target_domain == "connection"
