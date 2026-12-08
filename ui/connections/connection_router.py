# ============================================================
# GridForge V2 — renderer-neutral orthogonal connection router
# Author: Subhendu Mishra
# ============================================================
"""Deterministic scene-space orthogonal routing; no electrical authority."""

from __future__ import annotations

from dataclasses import dataclass
from heapq import heappop, heappush
from itertools import count
from math import isfinite
from numbers import Real
from typing import Iterable, TypeAlias, Mapping

Point: TypeAlias = tuple[float, float]
Bounds: TypeAlias = tuple[float, float, float, float]


def _point(value: object, name: str) -> Point:
    if isinstance(value, (str, bytes)) or not isinstance(value, (tuple, list)):
        raise TypeError(f"{name} must be a two-coordinate tuple or list.")
    if len(value) != 2:
        raise ValueError(f"{name} must contain exactly two coordinates.")
    x, y = value
    if isinstance(x, bool) or not isinstance(x, Real) or isinstance(y, bool) or not isinstance(y, Real):
        raise TypeError(f"{name} coordinates must be real numbers.")
    result = float(x), float(y)
    if not all(isfinite(v) for v in result):
        raise ValueError(f"{name} coordinates must be finite.")
    return result


def _bounds(value: object, name: str) -> Bounds:
    if isinstance(value, (str, bytes)) or not isinstance(value, (tuple, list)) or len(value) != 4:
        raise TypeError(f"{name} must be (left, top, right, bottom).")
    vals = []
    for item in value:
        if isinstance(item, bool) or not isinstance(item, Real) or not isfinite(float(item)):
            raise ValueError(f"{name} coordinates must be finite real numbers.")
        vals.append(float(item))
    left, top, right, bottom = vals
    if right < left or bottom < top:
        raise ValueError(f"{name} has inverted bounds.")
    return left, top, right, bottom


@dataclass(frozen=True)
class ConnectionPath:
    """Immutable orthogonal route made of scene-space points."""

    points: tuple[Point, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.points, tuple) or len(self.points) < 2:
            raise ValueError("points must be a tuple containing at least two points.")
        pts = tuple(_point(p, f"points[{i}]") for i, p in enumerate(self.points))
        if any(a == b for a, b in zip(pts, pts[1:])):
            raise ValueError("Connection paths cannot contain zero-length segments.")
        if any(a[0] != b[0] and a[1] != b[1] for a, b in zip(pts, pts[1:])):
            raise ValueError("ConnectionPath segments must be horizontal or vertical.")
        object.__setattr__(self, "points", pts)

    @property
    def start(self) -> Point:
        return self.points[0]

    @property
    def end(self) -> Point:
        return self.points[-1]


@dataclass(frozen=True)
class ExistingRoute:
    """Existing rendered route and its canonical endpoint identities."""
    points: tuple[Point, ...]
    source_endpoint_identity: object = None
    target_endpoint_identity: object = None

    def __post_init__(self) -> None:
        if not isinstance(self.points, tuple) or len(self.points) < 2:
            raise ValueError("ExistingRoute.points must contain at least two points.")
        object.__setattr__(self, "points", tuple(_point(p, f"points[{i}]") for i, p in enumerate(self.points)))


def _endpoint_identity(value: object) -> tuple[str, ...] | None:
    """Normalize canonical Core or SLD endpoint descriptors."""
    converter = getattr(value, "to_dict", None) or getattr(value, "to_mapping", None)
    if callable(converter):
        value = converter()
    if not isinstance(value, Mapping):
        return value if isinstance(value, tuple) and value and all(isinstance(v, str) for v in value) else None
    kind = value.get("kind")
    if kind == "bus":
        bus_id = value.get("bus_id") or value.get("object_id")
        attachment_id = value.get("attachment_id")
        if not isinstance(bus_id, str) or not bus_id or not isinstance(attachment_id, str) or not attachment_id:
            return None
        return ("bus", bus_id, attachment_id)
    if kind in {"equipment", "terminal"}:
        equipment_id = value.get("equipment_id") or value.get("object_id") or value.get("node_id")
        role = value.get("terminal_role")
        if not isinstance(equipment_id, str) or not equipment_id or not isinstance(role, str) or not role:
            return None
        return ("equipment", equipment_id, role)
    return None


def _inside(p: Point, r: Bounds) -> bool:
    return r[0] < p[0] < r[2] and r[1] < p[1] < r[3]


def _blocked(a: Point, b: Point, r: Bounds) -> bool:
    left, top, right, bottom = r
    if a[1] == b[1]:
        lo, hi = sorted((a[0], b[0]))
        return top < a[1] < bottom and max(lo, left) < min(hi, right)
    lo, hi = sorted((a[1], b[1]))
    return left < a[0] < right and max(lo, top) < min(hi, bottom)


def _crosses(a: Point, b: Point, c: Point, d: Point) -> bool:
    a_horizontal = a[1] == b[1]
    c_horizontal = c[1] == d[1]
    if a_horizontal and c_horizontal:
        return a[1] == c[1] and max(min(a[0], b[0]), min(c[0], d[0])) < min(max(a[0], b[0]), max(c[0], d[0]))
    if not a_horizontal and not c_horizontal:
        return a[0] == c[0] and max(min(a[1], b[1]), min(c[1], d[1])) < min(max(a[1], b[1]), max(c[1], d[1]))
    horizontal_start, horizontal_end = (a, b) if a_horizontal else (c, d)
    vertical_start, vertical_end = (c, d) if a_horizontal else (a, b)
    x, y = vertical_start[0], horizontal_start[1]
    return (
        min(horizontal_start[0], horizontal_end[0]) <= x <= max(horizontal_start[0], horizontal_end[0])
        and min(vertical_start[1], vertical_end[1]) <= y <= max(vertical_start[1], vertical_end[1])
    )


def _route_conflicts(
    a: Point, b: Point, c: Point, d: Point, *, clearance: float,
    candidate_endpoint_identities: dict[Point, tuple[str, ...]],
    existing_endpoint_identities: dict[Point, tuple[str, ...]],
) -> bool:
    """Permit a touch only when both route endpoints share canonical identity."""
    a_horizontal = a[1] == b[1]
    c_horizontal = c[1] == d[1]
    if a_horizontal == c_horizontal and set((a, b)).intersection((c, d)):
        if a_horizontal:
            overlap = min(max(a[0], b[0]), max(c[0], d[0])) - max(min(a[0], b[0]), min(c[0], d[0]))
        else:
            overlap = min(max(a[1], b[1]), max(c[1], d[1])) - max(min(a[1], b[1]), min(c[1], d[1]))
        if overlap == 0:
            shared_point = next(iter(set((a, b)).intersection((c, d))))
            candidate_identity = candidate_endpoint_identities.get(shared_point)
            existing_identity = existing_endpoint_identities.get(shared_point)
            return candidate_identity is None or candidate_identity != existing_identity
    if _crosses(a, b, c, d):
        if a_horizontal != c_horizontal:
            horizontal_start, horizontal_end = (a, b) if a_horizontal else (c, d)
            vertical_start, vertical_end = (c, d) if a_horizontal else (a, b)
            intersection = (vertical_start[0], horizontal_start[1])
            if intersection in (a, b) and intersection in (c, d):
                candidate_identity = candidate_endpoint_identities.get(intersection)
                existing_identity = existing_endpoint_identities.get(intersection)
                if candidate_identity is not None and candidate_identity == existing_identity:
                    return False
        return True
    if a_horizontal != c_horizontal or clearance <= 0:
        return False
    if a_horizontal:
        separation = abs(a[1] - c[1])
        overlap = min(max(a[0], b[0]), max(c[0], d[0])) - max(min(a[0], b[0]), min(c[0], d[0]))
    else:
        separation = abs(a[0] - c[0])
        overlap = min(max(a[1], b[1]), max(c[1], d[1])) - max(min(a[1], b[1]), min(c[1], d[1]))
    return overlap > 0 and separation < clearance


def _simplify(points: list[Point]) -> tuple[Point, ...]:
    result: list[Point] = []
    for p in points:
        if result and result[-1] == p:
            continue
        while len(result) >= 2:
            a, b = result[-2], result[-1]
            if (a[0] == b[0] == p[0]) or (a[1] == b[1] == p[1]):
                result.pop()
            else:
                break
        result.append(p)
    return tuple(result)


class ConnectionRouter:
    """Route around axis-aligned obstacles using a rectilinear visibility grid.

    obstacles are scene-space (left, top, right, bottom) bounds. Existing
    routes may be ConnectionPath objects or iterables of scene-space points.
    Omit the endpoint-owning equipment from obstacles, or supply terminal
    anchors outside its clearance bounds. Existing-route intersections and
    parallel runs closer than route_clearance are hard constraints. The
    crossing_penalty argument remains accepted for source compatibility but
    is no longer used. Every intersection with an existing route is rejected
    because scene coordinates cannot prove canonical electrical endpoint
    identity. Route geometry never establishes electrical connectivity. A
    blocked route raises ValueError rather than silently drawing through it.
    """

    def route(
        self,
        source_position: Point,
        target_position: Point,
        *,
        obstacles: Iterable[Bounds] = (),
        existing_routes: Iterable[ExistingRoute | ConnectionPath | Iterable[Point]] = (),
        source_endpoint_identity: object = None,
        target_endpoint_identity: object = None,
        clearance: float = 8.0,
        bend_penalty: float = 12.0,
        crossing_penalty: float = 24.0,
        route_clearance: float = 8.0,
    ) -> ConnectionPath:
        source = _point(source_position, "source_position")
        target = _point(target_position, "target_position")
        for value, name in ((clearance, "clearance"), (bend_penalty, "bend_penalty"), (crossing_penalty, "crossing_penalty"), (route_clearance, "route_clearance")):
            if isinstance(value, bool) or not isinstance(value, Real) or not isfinite(float(value)) or value < 0:
                raise ValueError(f"{name} must be a finite non-negative number.")
        if source == target:
            raise ValueError("Source and target positions must be distinct.")

        rects = []
        for i, raw in enumerate(obstacles):
            l, t, r, b = _bounds(raw, f"obstacles[{i}]")
            rects.append((l - clearance, t - clearance, r + clearance, b + clearance))
        routes: list[ExistingRoute] = []
        for i, raw in enumerate(existing_routes):
            if isinstance(raw, ExistingRoute):
                points = raw.points
                source_identity = _endpoint_identity(raw.source_endpoint_identity)
                target_identity = _endpoint_identity(raw.target_endpoint_identity)
            else:
                raw_points = raw.points if isinstance(raw, ConnectionPath) else tuple(raw)
                points = tuple(_point(p, f"existing_routes[{i}]") for p in raw_points)
                source_identity = target_identity = None
            if len(points) >= 2:
                routes.append(ExistingRoute(tuple(points), source_identity, target_identity))
        candidate_source_identity = _endpoint_identity(source_endpoint_identity)
        candidate_target_identity = _endpoint_identity(target_endpoint_identity)
        if any(_inside(p, r) for p in (source, target) for r in rects):
            raise ValueError("An endpoint lies inside an obstacle clearance region.")

        xs, ys = {source[0], target[0]}, {source[1], target[1]}
        for l, t, r, b in rects:
            xs.update((l, r))
            ys.update((t, b))
        # Add visibility coordinates around existing routes as well as
        # obstacles; otherwise hard conflict rejection could disconnect the
        # graph without giving the search a corridor around a finite segment.
        route_xs: list[float] = []
        route_ys: list[float] = []
        route_margin = float(route_clearance)
        for route in routes:
            for a, b in zip(route, route[1:]):
                route_xs.extend((a[0], b[0]))
                route_ys.extend((a[1], b[1]))
                if a[1] == b[1]:
                    xs.update((min(a[0], b[0]) - route_margin, max(a[0], b[0]) + route_margin))
                    ys.update((a[1] - route_margin, a[1] + route_margin))
                else:
                    xs.update((a[0] - route_margin, a[0] + route_margin))
                    ys.update((min(a[1], b[1]) - route_margin, max(a[1], b[1]) + route_margin))
        # Include a guaranteed exterior corridor around both obstacle and
        # existing-route envelopes, even when the scene contains routes only.
        if rects or route_xs:
            min_x = min([l for l, _, _, _ in rects] + route_xs)
            max_x = max([r for _, _, r, _ in rects] + route_xs)
            min_y = min([t for _, t, _, _ in rects] + route_ys)
            max_y = max([b for _, _, _, b in rects] + route_ys)
            span = max(1.0, max_x - min_x, max_y - min_y)
            margin = span + max(1.0, float(clearance), route_margin)
            xs.update((min_x - margin, max_x + margin))
            ys.update((min_y - margin, max_y + margin))
        nodes = [(x, y) for y in sorted(ys) for x in sorted(xs) if not any(_inside((x, y), r) for r in rects)]
        index = {p: i for i, p in enumerate(nodes)}
        if source not in index or target not in index:
            raise ValueError("No route is available for the supplied endpoints.")
        adjacency: list[list[tuple[int, float, int]]] = [[] for _ in nodes]
        rows: dict[float, list[Point]] = {}
        cols: dict[float, list[Point]] = {}
        for p in nodes:
            rows.setdefault(p[1], []).append(p)
            cols.setdefault(p[0], []).append(p)

        def connect(a: Point, b: Point) -> None:
            if any(_blocked(a, b, rect) for rect in rects):
                return
            # Route conflicts are hard constraints, not finite-cost preferences:
            # no shorter path may cross or run too close to an existing circuit.
            if any(
                _route_conflicts(
                    a, b, c, d,
                    clearance=float(route_clearance),
                    candidate_endpoint_identities=candidate_endpoint_identities,
                    existing_endpoint_identities={
                        point: identity
                        for point, identity in (
                            (route.points[0], route.source_endpoint_identity),
                            (route.points[-1], route.target_endpoint_identity),
                        )
                        if identity is not None
                    },
                )
                for route in routes
                for c, d in zip(route.points, route.points[1:])
            ):
                return
            direction = 0 if a[1] == b[1] else 1
            distance = abs(a[0] - b[0]) + abs(a[1] - b[1])
            ia, ib = index[a], index[b]
            adjacency[ia].append((ib, distance, direction))
            adjacency[ib].append((ia, distance, direction))

        for row in rows.values():
            row.sort()
            for a, b in zip(row, row[1:]):
                connect(a, b)
        for col in cols.values():
            col.sort(key=lambda p: p[1])
            for a, b in zip(col, col[1:]):
                connect(a, b)

        start = (index[source], -1)
        distances = {start: 0.0}
        previous: dict[tuple[int, int], tuple[int, int] | None] = {start: None}
        queue = []
        serial = count()
        heappush(queue, (0.0, next(serial), start))
        goal = None
        while queue:
            cost, _, state = heappop(queue)
            if cost != distances.get(state):
                continue
            node, prior_direction = state
            if node == index[target]:
                goal = state
                break
            for neighbor, edge_cost, direction in adjacency[node]:
                bend = float(bend_penalty) if prior_direction not in (-1, direction) else 0.0
                nxt = (neighbor, direction)
                new_cost = cost + edge_cost + bend
                if new_cost < distances.get(nxt, float("inf")):
                    distances[nxt] = new_cost
                    previous[nxt] = state
                    heappush(queue, (new_cost, next(serial), nxt))
        if goal is None:
            raise ValueError("No orthogonal route exists around the supplied obstacles.")
        path = []
        cursor = goal
        while cursor is not None:
            path.append(nodes[cursor[0]])
            cursor = previous[cursor]
        path.reverse()
        return ConnectionPath(_simplify(path))


__all__ = ["Bounds", "ConnectionPath", "ConnectionRouter", "ExistingRoute", "Point"]
