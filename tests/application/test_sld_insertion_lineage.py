from __future__ import annotations

import pytest

from core.application.errors import ValidationError
from core.application.services.sld_service import SLDService


def test_insertion_lineage_advances_deterministically_across_three_devices():
    properties = {}
    expected = (
        ("wire-root", ("wire-root",), 1),
        ("wire-root-left", ("wire-root", "wire-root-left"), 2),
        ("wire-root-left-left", ("wire-root", "wire-root-left", "wire-root-left-left"), 3),
    )
    for selected_connection, expected_lineage, expected_depth in expected:
        root, lineage, depth = SLDService._resolve_insertion_lineage(
            properties, selected_connection
        )
        assert (root, lineage, depth) == ("wire-root", expected_lineage, expected_depth)
        properties = {
            "insertion_root_connection_id": root,
            "insertion_lineage": list(lineage),
            "insertion_depth": depth,
            "insertion_parent_connection_id": selected_connection,
        }


@pytest.mark.parametrize(
    "properties",
    (
        {"insertion_lineage": ["wire-root", "wire-root"]},
        {
            "insertion_root_connection_id": "different-root",
            "insertion_lineage": ["wire-root", "wire-child"],
            "insertion_depth": 2,
            "insertion_parent_connection_id": "wire-child",
        },
        {
            "insertion_root_connection_id": "wire-root",
            "insertion_lineage": ["wire-root", "wire-child"],
            "insertion_depth": 1,
            "insertion_parent_connection_id": "wire-child",
        },
        {
            "insertion_root_connection_id": "wire-root",
            "insertion_lineage": ["wire-root", "wire-child"],
            "insertion_depth": 2,
            "insertion_parent_connection_id": "wrong-parent",
        },
    ),
)
def test_insertion_lineage_rejects_duplicate_or_inconsistent_provenance(properties):
    with pytest.raises(ValidationError) as error:
        SLDService._resolve_insertion_lineage(properties, "wire-child-left")

    assert error.value.code == "INSERTION_LINEAGE_INVALID"
