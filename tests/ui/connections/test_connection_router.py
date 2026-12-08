from __future__ import annotations

from ui.connections.connection_router import _route_conflicts


def _conflict(
    candidate: tuple[tuple[float, float], tuple[float, float]],
    existing: tuple[tuple[float, float], tuple[float, float]],
    candidate_identity: tuple[str, ...] | None,
    existing_identity: tuple[str, ...] | None,
) -> bool:
    candidate_ids = {point: candidate_identity for point in candidate if candidate_identity}
    existing_ids = {point: existing_identity for point in existing if existing_identity}
    return _route_conflicts(
        *candidate,
        *existing,
        clearance=0.0,
        candidate_endpoint_identities=candidate_ids,
        existing_endpoint_identities=existing_ids,
    )


def test_shared_bus_attachment_endpoint_touch_is_permitted() -> None:
    identity = ("bus", "BUS-001", "attachment-0")
    assert not _conflict(((0.0, 0.0), (10.0, 0.0)), ((0.0, 0.0), (0.0, 10.0)), identity, identity)


def test_coincident_distinct_bus_attachments_are_blocked() -> None:
    candidate = ("bus", "BUS-001", "attachment-0")
    existing = ("bus", "BUS-001", "attachment-1")
    assert _conflict(((0.0, 0.0), (10.0, 0.0)), ((0.0, 0.0), (0.0, 10.0)), candidate, existing)


def test_t_junction_into_existing_route_interior_is_blocked() -> None:
    identity = ("bus", "BUS-001", "attachment-0")
    assert _conflict(((5.0, 0.0), (5.0, 10.0)), ((0.0, 0.0), (10.0, 0.0)), identity, identity)


def test_collinear_endpoint_touch_requires_matching_identity() -> None:
    identity = ("equipment", "BRK-001", "LINE")
    assert not _conflict(((0.0, 0.0), (10.0, 0.0)), ((10.0, 0.0), (20.0, 0.0)), identity, identity)
    other = ("equipment", "BRK-002", "LINE")
    assert _conflict(((0.0, 0.0), (10.0, 0.0)), ((10.0, 0.0), (20.0, 0.0)), identity, other)


def test_collinear_overlap_remains_blocked_even_with_shared_endpoint() -> None:
    identity = ("bus", "BUS-001", "attachment-0")
    assert _conflict(((0.0, 0.0), (12.0, 0.0)), ((0.0, 0.0), (10.0, 0.0)), identity, identity)
