from __future__ import annotations

import pytest

from ui.sld.sld_route_edit_controller import SLDRouteEditController


def test_direct_route_rejects_intermediate_bends():
    with pytest.raises(ValueError, match="Direct routes"):
        SLDRouteEditController._validate_route_geometry(
            ((10.0, 20.0),),
            source_point=(0.0, 0.0),
            target_point=(30.0, 20.0),
            routing_mode="direct",
        )


def test_orthogonal_route_accepts_only_horizontal_and_vertical_segments():
    assert SLDRouteEditController._validate_route_geometry(
        ((0.0, 20.0), (30.0, 20.0)),
        source_point=(0.0, 0.0),
        target_point=(30.0, 40.0),
        routing_mode="orthogonal",
    ) == ((0.0, 20.0), (30.0, 20.0))


def test_orthogonal_route_rejects_diagonal_segments():
    with pytest.raises(ValueError, match="horizontal or vertical"):
        SLDRouteEditController._validate_route_geometry(
            ((10.0, 10.0),),
            source_point=(0.0, 0.0),
            target_point=(30.0, 20.0),
            routing_mode="orthogonal",
        )


@pytest.mark.parametrize("points", [
    ((float("nan"), 1.0),),
    ((1.0, float("inf")),),
    ((1.0, 1.0), (1.0, 1.0)),
])
def test_route_geometry_rejects_nonfinite_and_duplicate_bends(points):
    with pytest.raises(ValueError):
        SLDRouteEditController._validate_route_geometry(
            points,
            source_point=(0.0, 0.0),
            target_point=(30.0, 20.0),
            routing_mode="manual",
        )


@pytest.mark.parametrize("source_point,target_point", [
    ((float("nan"), 0.0), (30.0, 20.0)),
    ((0.0, 0.0), (30.0, float("inf"))),
])
def test_manual_route_rejects_nonfinite_resolved_endpoints(source_point, target_point):
    with pytest.raises(ValueError, match="finite"):
        SLDRouteEditController._validate_route_geometry(
            ((10.0, 10.0),),
            source_point=source_point,
            target_point=target_point,
            routing_mode="manual",
        )
