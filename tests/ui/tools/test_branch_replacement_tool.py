from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.application.draft.network import DraftEndpointReference
from ui.tools.branch_replacement_tool import BranchReplacementTool


class FakeItem:
    def __init__(self, target):
        self.target = target

    def insertion_target(self, position):
        return dict(self.target)


class FakeApplication:
    def __init__(self):
        self.presentation = SimpleNamespace(document_id="sld-doc")
        self.snapshot_data = {
            "equipment": [],
            "connections": [
                {"connection_id": "draft-wire-7", "connection_kind": "simple_wire"}
            ],
        }
        self.snapshot = SimpleNamespace(
            snapshot_id="snapshot-1",
            revision=4,
            to_dict=lambda: self.snapshot_data,
        )

    def capture_draft_network_snapshot(self, document_id):
        assert document_id == "sld-doc"
        return self.snapshot


def make_tool(application=None):
    return BranchReplacementTool(
        controller=object(),
        application=application or FakeApplication(),
        selection_manager=object(),
        snap_system=object(),
    )


def test_branch_replacement_hit_testing_uses_draft_connection_identity():
    tool = make_tool()
    tool.begin(
        "line",
        connection_id="draft-wire-7",
        creation_parameters={
            "resistance_ohm": 0.1,
            "reactance_ohm": 0.2,
            "rate_mva": 100.0,
            "shunt_susceptance_siemens": 0.0,
        },
    )
    item = FakeItem({
        "connection_id": None,
        "draft_connection_id": "draft-wire-7",
        "route": (),
        "closest_point": (10.0, 0.0),
        "segment_index": 0,
        "source": (0.0, 0.0),
        "target": (20.0, 0.0),
        "route_geometry": {
            "source": (0.0, 0.0),
            "target": (20.0, 0.0),
        },
    })

    target = tool._target_for_item(item, (10.0, 0.0))

    assert target is not None
    assert target["draft_connection_id"] == "draft-wire-7"
    # This alias is only the geometric resolver's unique semantic key; the
    # command still consumes draft_connection_id and never a Core ID.
    assert target["connection_id"] == "draft-wire-7"


def test_branch_replacement_requires_complete_line_engineering_configuration():
    tool = make_tool()

    with pytest.raises(ValueError, match="engineering configuration is incomplete"):
        tool.begin("line", connection_id="draft-wire-7", creation_parameters={})


def test_branch_replacement_captures_document_and_draft_version_before_preview():
    tool = make_tool()
    tool.begin(
        "line",
        connection_id="draft-wire-7",
        creation_parameters={
            "resistance_ohm": 0.1,
            "reactance_ohm": 0.2,
            "rate_mva": 100.0,
            "shunt_susceptance_siemens": 0.0,
        },
    )

    assert tool._captured_document_id == "sld-doc"
    assert tool._captured_snapshot_id == "snapshot-1"
    assert tool._captured_revision == 4
    assert tool._captured_draft_snapshot == tool.application.snapshot.to_dict()


@pytest.mark.parametrize(
    ("segment", "expected_first", "expected_second"),
    [
        (0, ((15.0, 0.0),), ((15.0, 0.0), (10.0, 5.0), (20.0, 0.0))),
        (1, ((10.0, 5.0), (15.0, 0.0)), ((15.0, 0.0), (20.0, 0.0))),
        (2, ((10.0, 5.0), (20.0, 0.0), (15.0, 0.0)), ((15.0, 0.0),)),
    ],
)
def test_branch_lead_routes_partition_bends_without_routing_through_equipment_center(
    segment, expected_first, expected_second
):
    polyline = [(0.0, 0.0), (10.0, 5.0), (20.0, 0.0), (30.0, 0.0)]
    anchors = {"FROM": (-2.0, 0.0), "TO": (2.0, 0.0)}

    first, second = BranchReplacementTool._branch_lead_routes(
        polyline, segment, (15.0, 0.0), anchors
    )

    assert first == expected_first
    assert second == expected_second
    assert first.count((15.0, 0.0)) == 1
    assert second.count((15.0, 0.0)) == 1
    assert (-2.0, 0.0) not in first
    assert (2.0, 0.0) not in second


def test_branch_lead_routes_rejects_invalid_segment_and_missing_terminal():
    polyline = [(0.0, 0.0), (10.0, 0.0)]
    with pytest.raises(ValueError, match="outside the canonical route"):
        BranchReplacementTool._branch_lead_routes(
            polyline, 1, (5.0, 0.0), {"FROM": (-2.0, 0.0), "TO": (2.0, 0.0)}
        )
    with pytest.raises(ValueError, match="FROM and TO"):
        BranchReplacementTool._branch_lead_routes(
            polyline, 0, (5.0, 0.0), {"FROM": (-2.0, 0.0)}
        )



@pytest.mark.parametrize("orientation", [float("nan"), float("inf"), -float("inf")])
def test_branch_replacement_rejects_non_finite_orientation(orientation):
    tool = make_tool()
    with pytest.raises(ValueError, match="orientation must be finite"):
        tool.begin(
            "line",
            connection_id="draft-wire-7",
            creation_parameters={
                "resistance_ohm": 0.1,
                "reactance_ohm": 0.2,
                "rate_mva": 100.0,
                "shunt_susceptance_siemens": 0.0,
            },
            orientation=orientation,
        )



@pytest.mark.parametrize(
    ("orientation", "expected_from", "expected_to"),
    [
        (0.0, (90.0, 200.0), (110.0, 200.0)),
        (90.0, (100.0, 190.0), (100.0, 210.0)),
        (180.0, (110.0, 200.0), (90.0, 200.0)),
        (270.0, (100.0, 210.0), (100.0, 190.0)),
    ],
)
def test_branch_terminal_anchors_follow_symbol_rotation(
    monkeypatch, orientation, expected_from, expected_to
):
    class Definition:
        @staticmethod
        def has_terminal_anchor(role):
            return role in {"FROM", "TO"}

        @staticmethod
        def get_terminal_anchor(role):
            return {"FROM": (-10.0, 0.0), "TO": (10.0, 0.0)}[role]

    tool = make_tool()
    tool._orientation = orientation
    monkeypatch.setattr(tool, "_symbol_definition", lambda: Definition())

    anchors = tool._branch_terminal_anchors((100.0, 200.0))

    assert anchors == {"FROM": expected_from, "TO": expected_to}



def _route_endpoint_pair():
    source = DraftEndpointReference.bus(bus_id="bus-source", attachment_id="attachment-0")
    destination = DraftEndpointReference.bus(bus_id="bus-target", attachment_id="attachment-1")
    return source, destination


def test_branch_replacement_rejects_stale_rendered_endpoint_identity():
    source, destination = _route_endpoint_pair()
    geometry = {
        "source_endpoint": {
            "kind": "bus", "bus_id": "bus-source",
            "attachment_id": "attachment-0",
        },
        "target_endpoint": {
            "kind": "bus", "bus_id": "bus-wrong",
            "attachment_id": "attachment-1",
        },
    }

    with pytest.raises(ValueError, match="target endpoint identity is stale or reversed"):
        BranchReplacementTool._validate_route_endpoint_identity(
            geometry, source, destination
        )


def test_branch_replacement_rejects_reversed_rendered_endpoint_identity():
    source, destination = _route_endpoint_pair()
    geometry = {
        "source_endpoint": {
            "kind": "bus", "bus_id": "bus-target",
            "attachment_id": "attachment-1",
        },
        "target_endpoint": {
            "kind": "bus", "bus_id": "bus-source",
            "attachment_id": "attachment-0",
        },
    }

    with pytest.raises(ValueError, match="source endpoint identity is stale or reversed"):
        BranchReplacementTool._validate_route_endpoint_identity(
            geometry, source, destination
        )


def test_branch_replacement_accepts_exact_canonical_rendered_endpoint_identity():
    source, destination = _route_endpoint_pair()
    geometry = {
        "source_endpoint": {
            "kind": "bus", "bus_id": "bus-source",
            "attachment_id": "attachment-0",
        },
        "target_endpoint": {
            "kind": "bus", "bus_id": "bus-target",
            "attachment_id": "attachment-1",
        },
    }

    BranchReplacementTool._validate_route_endpoint_identity(
        geometry, source, destination
    )
