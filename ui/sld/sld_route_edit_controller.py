# ============================================================
# GridForge V2 — SLD route edit controller
# ============================================================
"""Presentation-only route-bend editing orchestration."""

from __future__ import annotations

from typing import Any, Mapping
import math

from core.application.commands.draft_commands import UpdateDraftConnectionRouteCommand


class SLDRouteEditController:
    """Collect bend edits and commit them through the existing SLDController."""

    def __init__(self, sld_controller: Any, refresh_callback: Any | None = None) -> None:
        if sld_controller is None or not callable(getattr(sld_controller, "set_connection_route", None)):
            raise TypeError("sld_controller must expose set_connection_route()")
        self._controller = sld_controller
        self._refresh_callback = refresh_callback
        self._connection_id: str | None = None
        self._core_connection_id: str | None = None
        self._points: list[tuple[float, float]] = []
        self._routing_mode = "manual"
        self._source_point: tuple[float, float] | None = None
        self._target_point: tuple[float, float] | None = None

    def bind_refresh_callback(self, callback: Any) -> None:
        if not callable(callback):
            raise TypeError("refresh callback must be callable.")
        self._refresh_callback = callback

    def _refresh_after_edit(self) -> None:
        if self._refresh_callback is not None:
            self._refresh_callback()

    @staticmethod
    def _validate_route_geometry(points: Any, *, source_point: Any, target_point: Any, routing_mode: str) -> tuple[tuple[float, float], ...]:
        if routing_mode not in {"direct", "orthogonal", "manual"}:
            raise ValueError(f"Unsupported route mode: {routing_mode!r}")
        if not isinstance(points, (tuple, list)):
            raise TypeError("route points must be a sequence.")

        def point(value: Any, name: str) -> tuple[float, float]:
            if not isinstance(value, (tuple, list)) or len(value) != 2:
                raise TypeError(f"{name} must contain exactly two coordinates.")
            try:
                x, y = float(value[0]), float(value[1])
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError(f"{name} coordinates must be finite numbers.") from exc
            if not math.isfinite(x) or not math.isfinite(y):
                raise ValueError(f"{name} coordinates must be finite numbers.")
            return x, y

        normalized = tuple(point(item, f"route point {index}") for index, item in enumerate(points))
        source = None if source_point is None else point(source_point, "source endpoint")
        target = None if target_point is None else point(target_point, "target endpoint")
        if any(left == right for left, right in zip(normalized, normalized[1:])):
            raise ValueError("Route contains a zero-length segment between consecutive bends.")
        if source is not None and normalized and source == normalized[0]:
            raise ValueError("Route begins with a zero-length segment.")
        if target is not None and normalized and target == normalized[-1]:
            raise ValueError("Route ends with a zero-length segment.")
        if routing_mode == "direct":
            if normalized:
                raise ValueError("Direct routes cannot contain intermediate bends.")
            if source is not None and target is not None and source == target:
                raise ValueError("Direct route endpoints must be distinct.")
            return normalized
        if routing_mode != "orthogonal":
            return normalized
        if source is None or target is None:
            raise ValueError("Orthogonal route editing requires resolved source and target anchors.")
        polyline = (source, *normalized, target)
        for start, end in zip(polyline, polyline[1:]):
            if start == end:
                raise ValueError("Orthogonal route contains a zero-length segment.")
            if start[0] != end[0] and start[1] != end[1]:
                raise ValueError("Orthogonal route rejected: every source, bend and target segment must be horizontal or vertical.")
        return normalized
    def begin(
        self,
        connection_id: str,
        points: tuple[tuple[float, float], ...] | list[tuple[float, float]],
        *,
        core_connection_id: str | None = None,
        routing_mode: str = "manual",
        source_point: Any = None,
        target_point: Any = None,
    ) -> None:
        if not isinstance(connection_id, str) or not connection_id:
            raise ValueError("connection_id must be a non-empty presentation identity")
        if core_connection_id is not None and (
            not isinstance(core_connection_id, str) or not core_connection_id
        ):
            raise ValueError("core_connection_id must be a non-empty string when provided")
        normalized = self._validate_route_geometry(
            points,
            source_point=source_point,
            target_point=target_point,
            routing_mode=routing_mode,
        )
        self._connection_id = connection_id
        self._core_connection_id = core_connection_id
        self._points = list(normalized)
        self._routing_mode = routing_mode
        self._source_point = None if source_point is None else (float(source_point[0]), float(source_point[1]))
        self._target_point = None if target_point is None else (float(target_point[0]), float(target_point[1]))

    def move_bend(self, index: int, x: float, y: float) -> None:
        if self._connection_id is None:
            raise RuntimeError("No SLD route edit is active")
        if index < 0 or index >= len(self._points):
            raise IndexError(index)
        candidate = (float(x), float(y))
        if not math.isfinite(candidate[0]) or not math.isfinite(candidate[1]):
            raise ValueError("Route bend coordinates must be finite.")
        self._points[index] = candidate

    def handle_route_edit_request(self, request: Any) -> None:
        """Commit one graphics-item route edit through SLDController/Application."""
        if not isinstance(request, dict):
            raise TypeError("route edit request must be a mapping")
        if request.get("instrumentation_wiring") is True:
            if request.get("core_connection_id") is not None:
                raise ValueError("Physical wiring route edits must not carry a Core connection identity.")
            carrier_kind = request.get("carrier_kind")
            carrier_id = request.get("carrier_id")
            segment_index = request.get("segment_index")
            points = request.get("points")
            if not isinstance(carrier_kind, str) or not carrier_kind:
                raise ValueError("Physical wiring route edit requires carrier_kind.")
            if not isinstance(carrier_id, str) or not carrier_id:
                raise ValueError("Physical wiring route edit requires carrier_id.")
            if isinstance(segment_index, bool) or not isinstance(segment_index, int) or segment_index < 1:
                raise ValueError("Physical wiring route edit requires a positive segment_index.")
            if not isinstance(points, (tuple, list)):
                raise TypeError("Physical wiring route edit requires route points.")
            if request.get("clear_route") is True:
                clearer = getattr(self._controller, "clear_instrumentation_wiring_route", None)
                if not callable(clearer):
                    raise RuntimeError("SLDController does not expose physical wiring route reset.")
                clearer(carrier_kind, carrier_id, segment_index)
                self._refresh_after_edit()
                return
            routing_mode = str(request.get("routing_mode", "manual"))
            points = self._validate_route_geometry(
                points,
                source_point=request.get("source_point"),
                target_point=request.get("target_point"),
                routing_mode=routing_mode,
            )
            setter = getattr(self._controller, "set_instrumentation_wiring_route", None)
            if not callable(setter):
                raise RuntimeError("SLDController does not expose physical wiring route persistence.")
            setter(carrier_kind, carrier_id, segment_index, tuple(points))
            self._refresh_after_edit()
            return
        draft_connection_id = request.get("draft_connection_id")
        if isinstance(draft_connection_id, str) and draft_connection_id:
            application = getattr(self._controller, "application", None)
            reader = getattr(application, "read_draft_network", None)
            executor = getattr(application, "execute", None)
            if not callable(reader) or not callable(executor):
                raise RuntimeError("Draft route editing requires the active Application draft boundary.")
            snapshot = reader()
            if not isinstance(snapshot, Mapping):
                raise RuntimeError("No active DraftNetwork is available for route editing.")
            points = request.get("points")
            routing_mode = str(request.get("routing_mode", "manual"))
            points = self._validate_route_geometry(
                points,
                source_point=request.get("source_point"),
                target_point=request.get("target_point"),
                routing_mode=routing_mode,
            )
            result = executor(UpdateDraftConnectionRouteCommand(
                project_id=str(snapshot.get("project_id", "")),
                activation_generation=snapshot.get("activation_generation"),
                connection_id=draft_connection_id,
                route={"routing_mode": routing_mode, "ownership": "engineer", "points": [list(point) for point in points]},
                document_id=getattr(
                    getattr(self._controller, "active_document", None),
                    "document_id",
                    None,
                ),
            ))
            if not getattr(result, "success", False):
                raise RuntimeError(getattr(result, "message", "Draft route update was rejected."))
            # DraftNetwork route edits update the authoritative draft snapshot,
            # but the canvas is a projection and must be explicitly reconciled
            # after the command succeeds. Without this refresh the accepted
            # bend is persisted while the visible route remains stale until an
            # unrelated document refresh occurs.
            self._refresh_after_edit()
            return
        # Persistent SLD route geometry remains separate from DraftNetwork
        # route metadata. The Core ID verifies the existing SLD binding.
        presentation_connection_id = request.get("connection_id")
        core_connection_id = request.get("core_connection_id")
        points = request.get("points")
        if not isinstance(presentation_connection_id, str) or not presentation_connection_id:
            raise ValueError("route edit request requires presentation connection_id")
        if not isinstance(core_connection_id, str) or not core_connection_id:
            raise ValueError("route edit request requires explicit core_connection_id")
        if not isinstance(points, (tuple, list)):
            raise TypeError("route edit request requires route points")
        routing_mode = str(request.get("routing_mode", "manual"))
        points = self._validate_route_geometry(
            points,
            source_point=request.get("source_point"),
            target_point=request.get("target_point"),
            routing_mode=routing_mode,
        )
        self.begin(
            presentation_connection_id,
            points,
            core_connection_id=core_connection_id,
            routing_mode=routing_mode,
            source_point=request.get("source_point"),
            target_point=request.get("target_point"),
        )
        self.commit()

    def commit(self) -> None:
        if self._connection_id is None:
            raise RuntimeError("No SLD route edit is active")
        try:
            points = self._validate_route_geometry(
                self._points,
                source_point=self._source_point,
                target_point=self._target_point,
                routing_mode=self._routing_mode,
            )
            # The controller/Application command is the only persistence
            # boundary.  Do not update graphics here; a successful command
            # causes the canonical SLD projection to be refreshed.
            self._controller.set_connection_route(
                self._connection_id,
                tuple(points),
                routing_mode=self._routing_mode,
                core_connection_id=self._core_connection_id,
            )
            # set_connection_route persists and marks the document dirty; it
            # does not itself rebuild the canvas projection. Refresh only after
            # the Application command has succeeded, so rejected edits leave
            # the last accepted graphics snapshot untouched.
            self._refresh_after_edit()
        finally:
            # Proposed route state is interaction-local.  It must not survive
            # either acceptance or rejection of the command.
            self.cancel()

    def cancel(self) -> None:
        self._connection_id = None
        self._core_connection_id = None
        self._points = []
        self._routing_mode = "manual"
        self._source_point = None
        self._target_point = None


__all__ = ["SLDRouteEditController"]
