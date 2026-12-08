from core.application.draft.network import DraftEndpointReference
from core.model import EquipmentType


def test_potential_transformer_endpoint_maps_to_core_pt_type():
    endpoint = DraftEndpointReference.terminal(
        draft_id="PT-1",
        equipment_type="potential_transformer",
        terminal_role="primary",
    )

    core_reference = endpoint.to_core_reference()

    assert core_reference.equipment_type is EquipmentType("pt")
    assert core_reference.object_id == "PT-1"
    assert core_reference.terminal_role == "primary"


def test_current_transformer_endpoint_maps_to_core_ct_type():
    endpoint = DraftEndpointReference.terminal(
        draft_id="CT-1",
        equipment_type="current_transformer",
        terminal_role="primary",
    )

    core_reference = endpoint.to_core_reference()

    assert core_reference.equipment_type is EquipmentType("ct")
    assert core_reference.object_id == "CT-1"
    assert core_reference.terminal_role == "primary"


def test_canonical_core_equipment_type_is_preserved():
    endpoint = DraftEndpointReference.terminal(
        draft_id="GEN-1",
        equipment_type="generator",
        terminal_role="terminal",
    )

    core_reference = endpoint.to_core_reference()

    assert core_reference.equipment_type is EquipmentType("generator")
