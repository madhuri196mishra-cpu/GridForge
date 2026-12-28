from types import SimpleNamespace

import pytest

from core.application.errors import ValidationError
from core.application.services.sld_service import SLDService


def _old_connection():
    return SimpleNamespace(
        properties={"connection_kind": "SIMPLE_WIRE"},
        route=SimpleNamespace(points=((50.0, 0.0),)),
    )


def _nodes():
    # The SLD node centres are deliberately different from the rendered
    # terminal-anchor endpoints carried by the insertion hit snapshot.
    return (
        SimpleNamespace(x=0.0, y=0.0),
        SimpleNamespace(x=100.0, y=0.0),
    )


def _rendered_route():
    return {
        "source": (0.0, 20.0),
        "target": (100.0, 20.0),
        "points": ((50.0, 20.0),),
    }


def test_insertion_validation_uses_the_exact_rendered_route_snapshot():
    source_node, target_node = _nodes()

    position = SLDService._validate_insertion_geometry(
        connection_id="wire-1",
        old_connection=_old_connection(),
        source_node=source_node,
        target_node=target_node,
        insertion_position=(25.0, 20.0),
        segment_index=0,
        route_geometry=_rendered_route(),
    )

    assert position == (25.0, 20.0)


def test_insertion_validation_rejects_a_segment_index_from_another_route():
    source_node, target_node = _nodes()

    with pytest.raises(ValidationError):
        SLDService._validate_insertion_geometry(
            connection_id="wire-1",
            old_connection=_old_connection(),
            source_node=source_node,
            target_node=target_node,
            insertion_position=(25.0, 20.0),
            segment_index=1,
            route_geometry=_rendered_route(),
        )


@pytest.mark.parametrize(
    ("segment_index", "insertion_position"),
    (
        (0, (20.0, 0.0)),
        (1, (40.0, 20.0)),
        (2, (80.0, 40.0)),
    ),
    ids=("first-segment", "middle-segment", "last-segment"),
)
def test_insertion_geometry_accepts_first_middle_and_last_route_segments(
    segment_index, insertion_position
):
    source_node, target_node = _nodes()
    route_geometry = {
        "source": (0.0, 0.0),
        "target": (100.0, 40.0),
        "points": ((40.0, 0.0), (40.0, 40.0)),
    }

    position = SLDService._validate_insertion_geometry(
        connection_id="wire-three-segments",
        old_connection=_old_connection(),
        source_node=source_node,
        target_node=target_node,
        insertion_position=insertion_position,
        segment_index=segment_index,
        route_geometry=route_geometry,
    )

    assert position == insertion_position


@pytest.mark.parametrize(
    ("segment_index", "input_anchor", "output_anchor", "expected_first", "expected_second"),
    (
        (
            0, (20.0, 0.0), (30.0, 0.0),
            [(0.0, 0.0), (20.0, 0.0)],
            [(30.0, 0.0), (40.0, 0.0), (40.0, 40.0), (100.0, 40.0)],
        ),
        (
            1, (40.0, 15.0), (40.0, 25.0),
            [(0.0, 0.0), (40.0, 0.0), (40.0, 15.0)],
            [(40.0, 25.0), (40.0, 40.0), (100.0, 40.0)],
        ),
        (
            2, (70.0, 40.0), (80.0, 40.0),
            [(0.0, 0.0), (40.0, 0.0), (40.0, 40.0), (70.0, 40.0)],
            [(80.0, 40.0), (100.0, 40.0)],
        ),
    ),
    ids=("first-segment", "middle-segment", "last-segment"),
)
def test_insertion_route_split_preserves_unselected_prefix_and_suffix(
    segment_index, input_anchor, output_anchor, expected_first, expected_second
):
    polyline = [
        (0.0, 0.0),
        (40.0, 0.0),
        (40.0, 40.0),
        (100.0, 40.0),
    ]

    first, second = SLDService._split_insertion_route(
        polyline=polyline,
        segment_index=segment_index,
        input_anchor=input_anchor,
        output_anchor=output_anchor,
    )

    assert first == expected_first
    assert second == expected_second
    assert first[0] == polyline[0]
    assert second[-1] == polyline[-1]
