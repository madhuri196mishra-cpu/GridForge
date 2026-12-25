from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.application.errors import ValidationError
from core.application.services.electrical_insertion_service import ElectricalInsertionService
from core.model import Bus
from core.model.endpoint_reference import EndpointReference, EquipmentType


def _reference(equipment_type: EquipmentType, equipment_id: str, role: str) -> EndpointReference:
    return EndpointReference.terminal(
        equipment_type=equipment_type,
        equipment_id=equipment_id,
        terminal_role=role,
    )


@pytest.mark.parametrize("role", ("P1", "P2"))
@pytest.mark.parametrize("endpoint", (None, Bus("BUS-STACKED-CT")))
def test_series_ct_target_requires_exact_registered_primary_terminal(role, endpoint):
    reference = _reference(EquipmentType.CURRENTTRANSFORMER, "CT-1", role)
    terminal = SimpleNamespace(role=role, endpoint=endpoint)
    equipment = SimpleNamespace(id="CT-1", terminals=(terminal,))
    network = SimpleNamespace(get_by_identity=lambda identity: equipment if identity == "CT-1" else None)

    resolved = ElectricalInsertionService._resolve_series_ct_targets(network, (reference,))

    assert resolved == {reference: terminal}


@pytest.mark.parametrize(
    "equipment_type,role",
    (
        (EquipmentType.PT, "primary_a"),
        (EquipmentType.CVT, "H1"),
        (EquipmentType.CURRENTTRANSFORMER, "S1"),
    ),
)
def test_series_insertion_rejects_shunt_primary_and_measurement_secondary_targets(equipment_type, role):
    reference = _reference(equipment_type, "INSTRUMENT-1", role)
    network = SimpleNamespace(
        get_by_identity=lambda _identity: pytest.fail("Unsupported terminal family must fail before lookup.")
    )

    with pytest.raises(ValidationError) as error:
        ElectricalInsertionService._resolve_series_ct_targets(network, (reference,))

    assert error.value.code == "INSERTION_TERMINAL_ENDPOINT_UNSUPPORTED"


def test_series_ct_target_rejects_non_bus_existing_terminal_endpoint():
    reference = _reference(EquipmentType.CURRENTTRANSFORMER, "CT-1", "P1")
    terminal = SimpleNamespace(role="P1", endpoint=object())
    network = SimpleNamespace(
        get_by_identity=lambda _identity: SimpleNamespace(id="CT-1", terminals=(terminal,))
    )

    with pytest.raises(ValidationError) as error:
        ElectricalInsertionService._resolve_series_ct_targets(network, (reference,))

    assert error.value.code == "INSERTION_CT_PRIMARY_TARGET_ENDPOINT_UNSUPPORTED"


def test_series_ct_target_rejects_missing_primary_terminal_role():
    reference = _reference(EquipmentType.CURRENTTRANSFORMER, "CT-1", "P2")
    network = SimpleNamespace(
        get_by_identity=lambda _identity: SimpleNamespace(id="CT-1", terminals=())
    )

    with pytest.raises(ValidationError) as error:
        ElectricalInsertionService._resolve_series_ct_targets(network, (reference,))

    assert error.value.code == "INSERTION_CT_PRIMARY_TARGET_INVALID"


def test_non_instrument_equipment_terminal_keeps_existing_insertion_resolution():
    reference = _reference(EquipmentType.GENERATOR, "GEN-1", "terminal")
    network = SimpleNamespace(
        get_by_identity=lambda _identity: pytest.fail("Ordinary equipment terminal must not be treated as a CT stack.")
    )

    assert ElectricalInsertionService._resolve_series_ct_targets(network, (reference,)) == {}


def test_non_ct_inserted_equipment_cannot_be_stacked_on_ct_primary():
    reference = _reference(EquipmentType.CURRENTTRANSFORMER, "CT-1", "P1")
    terminal = SimpleNamespace(role="P1", endpoint=None)
    network = SimpleNamespace(
        get_by_identity=lambda _identity: SimpleNamespace(id="CT-1", terminals=(terminal,))
    )

    with pytest.raises(ValidationError) as error:
        ElectricalInsertionService._resolve_series_ct_targets(
            network, (reference,), inserting_equipment_type="breaker"
        )

    assert error.value.code == "INSERTION_CT_STACKING_REQUIRES_CT"

@pytest.mark.parametrize("target_endpoint_index", (0, 1))
@pytest.mark.parametrize("target_role", ("P1", "P2"))
def test_stacked_ct_target_resolution_covers_both_endpoint_orientations(
    target_endpoint_index, target_role
):
    """The existing CT may occupy either selected-wire endpoint and either primary role."""
    target_reference = _reference(
        EquipmentType.CURRENTTRANSFORMER, "CT-ORIENTED", target_role
    )
    other_reference = EndpointReference.bus(
        "BUS-OTHER", "attachment-0"
    )
    terminal = SimpleNamespace(role=target_role, endpoint=None)
    equipment = SimpleNamespace(id="CT-ORIENTED", terminals=(terminal,))
    network = SimpleNamespace(
        get_by_identity=lambda identity: equipment
        if identity == "CT-ORIENTED"
        else pytest.fail(f"Unexpected equipment lookup: {identity!r}")
    )
    endpoints = [other_reference, other_reference]
    endpoints[target_endpoint_index] = target_reference

    resolved = ElectricalInsertionService._resolve_series_ct_targets(
        network, tuple(endpoints)
    )

    assert resolved == {target_reference: terminal}
    assert endpoints[target_endpoint_index] in resolved
    assert endpoints[1 - target_endpoint_index] not in resolved



@pytest.mark.parametrize(
    "target_endpoint_index,target_role,expected_mapping",
    (
        (0, "P1", ("P2", "P1")),
        (0, "P2", ("P1", "P2")),
        (1, "P1", ("P1", "P2")),
        (1, "P2", ("P2", "P1")),
    ),
)
def test_stacked_ct_insertion_resolves_full_endpoint_and_polarity_matrix(
    target_endpoint_index, target_role, expected_mapping
):
    """Every P1/P2 target at endpoint A/B gets the opposite inserted role."""
    target_reference = _reference(
        EquipmentType.CURRENTTRANSFORMER, "CT-ORIENTATION-MATRIX", target_role
    )
    bus_reference = EndpointReference.bus("BUS-ORIENTATION-MATRIX", "attachment-0")
    endpoints = [bus_reference, bus_reference]
    endpoints[target_endpoint_index] = target_reference
    target_terminal = SimpleNamespace(role=target_role)

    resolved_targets = ElectricalInsertionService._resolve_series_ct_targets(
        SimpleNamespace(
            get_by_identity=lambda identity: SimpleNamespace(
                id="CT-ORIENTATION-MATRIX", terminals=(target_terminal,)
            )
        ),
        tuple(endpoints),
    )
    mapping = ElectricalInsertionService._resolve_ct_insertion_terminal_mapping(
        ("P1", "P2"), tuple(endpoints), resolved_targets
    )

    assert mapping == expected_mapping
    assert mapping[target_endpoint_index] != target_role


@pytest.mark.parametrize(
    "endpoint_a_role,endpoint_b_role,expected_mapping",
    (
        ("P1", "P2", ("P2", "P1")),
        ("P2", "P1", ("P1", "P2")),
    ),
)
def test_stacked_ct_insertion_between_two_cts_requires_opposite_polarity_pair(
    endpoint_a_role, endpoint_b_role, expected_mapping
):
    reference_a = _reference(
        EquipmentType.CURRENTTRANSFORMER, "CT-LEFT", endpoint_a_role
    )
    reference_b = _reference(
        EquipmentType.CURRENTTRANSFORMER, "CT-RIGHT", endpoint_b_role
    )
    terminal_a = SimpleNamespace(role=endpoint_a_role)
    terminal_b = SimpleNamespace(role=endpoint_b_role)
    network = SimpleNamespace(
        get_by_identity=lambda identity: {
            "CT-LEFT": SimpleNamespace(id="CT-LEFT", terminals=(terminal_a,)),
            "CT-RIGHT": SimpleNamespace(id="CT-RIGHT", terminals=(terminal_b,)),
        }[identity]
    )
    targets = ElectricalInsertionService._resolve_series_ct_targets(
        network, (reference_a, reference_b)
    )

    assert ElectricalInsertionService._resolve_ct_insertion_terminal_mapping(
        ("P1", "P2"), (reference_a, reference_b), targets
    ) == expected_mapping


@pytest.mark.parametrize("target_role", ("P1", "P2"))
def test_stacked_ct_insertion_rejects_equal_polarity_ct_to_ct_lead(target_role):
    opposite_endpoint_role = target_role
    reference_a = _reference(
        EquipmentType.CURRENTTRANSFORMER, "CT-LEFT-CONFLICT", target_role
    )
    reference_b = _reference(
        EquipmentType.CURRENTTRANSFORMER, "CT-RIGHT-CONFLICT", opposite_endpoint_role
    )
    terminal_a = SimpleNamespace(role=target_role)
    terminal_b = SimpleNamespace(role=opposite_endpoint_role)
    network = SimpleNamespace(
        get_by_identity=lambda identity: {
            "CT-LEFT-CONFLICT": SimpleNamespace(id="CT-LEFT-CONFLICT", terminals=(terminal_a,)),
            "CT-RIGHT-CONFLICT": SimpleNamespace(id="CT-RIGHT-CONFLICT", terminals=(terminal_b,)),
        }[identity]
    )
    targets = ElectricalInsertionService._resolve_series_ct_targets(
        network, (reference_a, reference_b)
    )

    with pytest.raises(ValidationError) as error:
        ElectricalInsertionService._resolve_ct_insertion_terminal_mapping(
            ("P1", "P2"), (reference_a, reference_b), targets
        )

    assert error.value.code == "INSERTION_CT_PRIMARY_ORIENTATION_CONFLICT"


def test_non_ct_insertion_terminal_mapping_is_unchanged_without_stacked_ct_targets():
    assert ElectricalInsertionService._resolve_ct_insertion_terminal_mapping(
        ("from", "to"),
        (
            EndpointReference.bus("BUS-LEFT", "attachment-0"),
            EndpointReference.bus("BUS-RIGHT", "attachment-0"),
        ),
        {},
    ) == ("from", "to")
