from core.application.draft.network import DraftEndpointReference
from core.model import EndpointReference, EquipmentType
from ui.tools.wire_tool import WireTool


def test_core_terminals_owned_by_same_equipment_are_rejected():
    source = EndpointReference.terminal(
        equipment_type=EquipmentType("generator"),
        equipment_id="GEN-1",
        terminal_role="terminal_a",
    )
    target = EndpointReference.terminal(
        equipment_type=EquipmentType("generator"),
        equipment_id="GEN-1",
        terminal_role="terminal_b",
    )

    assert WireTool._same_equipment_terminals(source, target)


def test_draft_terminals_owned_by_same_equipment_are_rejected():
    source = DraftEndpointReference.terminal(
        draft_id="GEN-DRAFT-1",
        equipment_type="generator",
        terminal_role="terminal_a",
        scope="draft",
    )
    target = DraftEndpointReference.terminal(
        draft_id="GEN-DRAFT-1",
        equipment_type="generator",
        terminal_role="terminal_b",
        scope="draft",
    )

    assert WireTool._same_equipment_terminals(source, target)


def test_equal_local_ids_in_different_equipment_families_are_not_conflated():
    source = EndpointReference.terminal(
        equipment_type=EquipmentType("generator"),
        equipment_id="EQ-1",
        terminal_role="terminal_a",
    )
    target = EndpointReference.terminal(
        equipment_type=EquipmentType("motor"),
        equipment_id="EQ-1",
        terminal_role="terminal_b",
    )

    assert not WireTool._same_equipment_terminals(source, target)


def test_bus_attachments_are_not_treated_as_equipment_terminals():
    source = EndpointReference.bus("BUS-1", "attachment-0")
    target = EndpointReference.bus("BUS-1", "attachment-1")

    assert not WireTool._same_equipment_terminals(source, target)
