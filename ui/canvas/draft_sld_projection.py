# ============================================================
# GridForge V2 — Draft SLD Presentation Projection
# ============================================================
"""Project Application-owned DraftNetwork state into immutable SLD canvas data.

This module is presentation-only. It never creates Core objects, QGraphicsItems,
or a second canvas. DraftNetwork is read through the Application boundary.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from types import MappingProxyType
from typing import Any, Mapping

from core.application.draft.network import DraftEndpointReference
from core.application.events import DraftChanged, ProjectClosed, ProjectLoaded


def _freeze(value: Any) -> Any:
    """Recursively freeze presentation mappings and collections."""
    if isinstance(value, Mapping):
        return MappingProxyType({str(k): _freeze(v) for k, v in value.items()})
    if isinstance(value, list):
        return tuple(_freeze(v) for v in value)
    if isinstance(value, tuple):
        return tuple(_freeze(v) for v in value)
    if isinstance(value, set):
        return frozenset(_freeze(v) for v in value)
    return value


@dataclass(frozen=True, slots=True)
class DraftSLDCanvasNode:
    draft_id: str
    equipment_type: str
    display_name: str
    x: float
    y: float
    rotation: float
    terminal_roles: tuple[str, ...]
    presentation: Mapping[str, Any]
    validation_state: Mapping[str, Any]
    layer_id: str = "default"

    def __post_init__(self) -> None:
        object.__setattr__(self, "terminal_roles", tuple(str(v) for v in self.terminal_roles))
        object.__setattr__(self, "presentation", _freeze(dict(self.presentation)))
        object.__setattr__(self, "validation_state", _freeze(dict(self.validation_state)))


@dataclass(frozen=True, slots=True)
class DraftSLDCanvasConnection:
    connection_id: str
    source: DraftEndpointReference
    target: DraftEndpointReference
    connection_kind: str
    route: tuple[tuple[float, float], ...]
    validation_state: Mapping[str, Any]
    layer_id: str = "default"

    def __post_init__(self) -> None:
        object.__setattr__(self, "source", DraftEndpointReference.from_value(self.source))
        object.__setattr__(self, "target", DraftEndpointReference.from_value(self.target))
        connection_kind = str(self.connection_kind).strip().lower()
        if connection_kind != "simple_wire":
            raise ValueError(
                "Draft SLD canvas connections represent Simple Wire only; "
                "Line and Cable are equipment assets."
            )
        object.__setattr__(self, "connection_kind", connection_kind)
        object.__setattr__(
            self,
            "route",
            tuple((float(point[0]), float(point[1])) for point in self.route),
        )
        object.__setattr__(self, "validation_state", _freeze(dict(self.validation_state)))
        if not isinstance(self.layer_id, str) or not self.layer_id.strip():
            raise ValueError("Draft canvas connection requires a non-empty layer_id.")
        object.__setattr__(self, "layer_id", self.layer_id.strip())


@dataclass(frozen=True, slots=True)
class DraftSLDCanvasSnapshot:
    nodes: tuple[DraftSLDCanvasNode, ...]
    connections: tuple[DraftSLDCanvasConnection, ...]
    layers: tuple[Any, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "nodes", tuple(self.nodes))
        object.__setattr__(self, "connections", tuple(self.connections))
        object.__setattr__(self, "layers", tuple(self.layers))


class DraftSLDProjection:
    """Document-keyed UI projections of Application-owned DraftNetworks."""

    event_types = (DraftChanged, ProjectLoaded, ProjectClosed)

    def __init__(self, *, application: Any) -> None:
        if application is None or not callable(getattr(application, "read_draft_network", None)):
            raise TypeError("application must expose read_draft_network().")
        self._application = application
        self._snapshot = DraftSLDCanvasSnapshot(nodes=(), connections=())
        self._snapshots: dict[str, DraftSLDCanvasSnapshot] = {}
        self._active_document_id: str | None = None
        # Removed document IDs remain fenced until a new project boundary or
        # explicit activation proves that the identity is live again.
        self._retired_document_ids: set[str] = set()
        self._project_identity: tuple[str, int] | None = None
        self._disposed = False

    @property
    def snapshot(self) -> DraftSLDCanvasSnapshot:
        """Return the projection currently bound to the active canvas."""
        return self._snapshot

    def snapshot_for_document(self, document_id: str) -> DraftSLDCanvasSnapshot:
        """Return one document's cached projection, refreshing it if not cached."""
        if not isinstance(document_id, str) or not document_id.strip():
            raise ValueError("A persistent document_id is required.")
        key = document_id.strip()
        snapshot = self._snapshots.get(key)
        if snapshot is None:
            snapshot = self.project(document_id=key)
        return snapshot

    def _synchronize_project_identity(self) -> None:
        """Invalidate document caches when Application project ownership changes."""
        lifecycle = getattr(self._application, "project_lifecycle", None)
        context = getattr(lifecycle, "context", None) if lifecycle is not None else None
        project_id = getattr(context, "project_id", None) if context is not None else None
        generation = getattr(lifecycle, "activation_generation", None) if lifecycle is not None else None
        if (
            not isinstance(project_id, str)
            or not project_id.strip()
            or isinstance(generation, bool)
            or not isinstance(generation, int)
            or generation < 1
        ):
            return
        identity = (project_id.strip(), generation)
        if self._project_identity is not None and identity != self._project_identity:
            self._snapshots.clear()
            self._retired_document_ids.clear()
            self._active_document_id = None
            self._snapshot = DraftSLDCanvasSnapshot(nodes=(), connections=())
        self._project_identity = identity

    def project(self, document_id: str | None = None) -> DraftSLDCanvasSnapshot:
        """Read and deterministically project one document without activating it."""
        if self._disposed:
            return DraftSLDCanvasSnapshot(nodes=(), connections=())
        self._synchronize_project_identity()
        if document_id is not None and isinstance(document_id, str) and document_id.strip():
            retired_key = document_id.strip()
            if retired_key in self._retired_document_ids:
                return DraftSLDCanvasSnapshot(nodes=(), connections=())
        if document_id is None:
            presentation = getattr(self._application, "presentation", None)
            target_id = getattr(presentation, "document_id", None) if presentation is not None else None
            if not isinstance(target_id, str) or not target_id.strip():
                # No active SLD document means there is no document whose
                # draft may be projected onto the canvas. Do not leave the
                # previous document's active identity or topology visible.
                self._active_document_id = None
                self._snapshot = DraftSLDCanvasSnapshot(nodes=(), connections=())
                return self._snapshot
            target_id = target_id.strip()
            data = self._application.read_draft_network()
        else:
            if not isinstance(document_id, str) or not document_id.strip():
                raise ValueError("A persistent document_id is required.")
            target_id = document_id.strip()
            data = self._application.read_draft_network(document_id=target_id)

        if data is None:
            snapshot = DraftSLDCanvasSnapshot(nodes=(), connections=())
        else:
            if not isinstance(data, Mapping):
                raise TypeError(
                    f"Application DraftNetwork for document {target_id!r} must be a mapping."
                )
            equipment_data = data.get("equipment")
            connections_data = data.get("connections")
            if not isinstance(equipment_data, (tuple, list)):
                raise TypeError(
                    f"DraftNetwork equipment for document {target_id!r} must be a sequence."
                )
            if not isinstance(connections_data, (tuple, list)):
                raise TypeError(
                    f"DraftNetwork connections for document {target_id!r} must be a sequence."
                )
            if any(not isinstance(item, Mapping) for item in equipment_data):
                raise TypeError(
                    f"DraftNetwork equipment entries for document {target_id!r} must be mappings."
                )
            if any(not isinstance(item, Mapping) for item in connections_data):
                raise TypeError(
                    f"DraftNetwork connection entries for document {target_id!r} must be mappings."
                )
            equipment = tuple(sorted(
                equipment_data,
                key=lambda item: str(item.get("draft_id", "")),
            ))
            connections = tuple(sorted(
                connections_data,
                key=lambda item: str(item.get("connection_id", "")),
            ))

            nodes: list[DraftSLDCanvasNode] = []
            seen_draft_ids: set[str] = set()
            for item in equipment:
                draft_id = item.get("draft_id")
                equipment_type = item.get("equipment_type")
                if not isinstance(draft_id, str) or not draft_id.strip():
                    raise ValueError("Draft SLD equipment requires a non-empty draft_id.")
                if draft_id in seen_draft_ids:
                    raise ValueError(f"Duplicate Draft SLD equipment identity: {draft_id!r}.")
                seen_draft_ids.add(draft_id)
                if not isinstance(equipment_type, str) or not equipment_type.strip():
                    raise ValueError(f"Draft SLD equipment {draft_id!r} requires an equipment_type.")
                placement = item.get("placement")
                if placement is None:
                    continue
                if not isinstance(placement, (tuple, list)) or len(placement) != 2:
                    raise ValueError(f"Draft SLD equipment {draft_id!r} has invalid placement geometry.")
                coordinates = []
                for coordinate in placement:
                    if isinstance(coordinate, bool):
                        raise ValueError(f"Draft SLD equipment {draft_id!r} has non-numeric placement geometry.")
                    try:
                        numeric = float(coordinate)
                    except (TypeError, ValueError, OverflowError) as exc:
                        raise ValueError(
                            f"Draft SLD equipment {draft_id!r} has non-numeric placement geometry."
                        ) from exc
                    if not isfinite(numeric):
                        raise ValueError(f"Draft SLD equipment {draft_id!r} has non-finite placement geometry.")
                    coordinates.append(numeric)
                presentation_data = item.get("presentation", {})
                validation_data = item.get("validation_state", {})
                if not isinstance(presentation_data, Mapping) or not isinstance(validation_data, Mapping):
                    raise TypeError(f"Draft SLD equipment {draft_id!r} metadata must be mappings.")
                presentation = dict(presentation_data)
                rotation = presentation.get("rotation", presentation.get("orientation", 0.0))
                if isinstance(rotation, bool):
                    raise ValueError(f"Draft SLD equipment {draft_id!r} has invalid rotation.")
                try:
                    rotation = float(rotation or 0.0)
                except (TypeError, ValueError, OverflowError) as exc:
                    raise ValueError(f"Draft SLD equipment {draft_id!r} has invalid rotation.") from exc
                if not isfinite(rotation):
                    raise ValueError(f"Draft SLD equipment {draft_id!r} has non-finite rotation.")
                terminal_contract = item.get("terminal_contract", ())
                if not isinstance(terminal_contract, (tuple, list)) or any(
                    not isinstance(role, str) or not role.strip() for role in terminal_contract
                ):
                    raise ValueError(f"Draft SLD equipment {draft_id!r} has invalid terminal roles.")
                layer_id = item.get("layer_id", "default")
                if not isinstance(layer_id, str) or not layer_id.strip():
                    raise ValueError(f"Draft SLD equipment {draft_id!r} has invalid layer_id.")
                nodes.append(DraftSLDCanvasNode(
                    draft_id=draft_id,
                    equipment_type=equipment_type,
                    display_name=str(item.get("display_name") or equipment_type),
                    x=coordinates[0],
                    y=coordinates[1],
                    rotation=rotation,
                    terminal_roles=tuple(terminal_contract),
                    presentation=presentation,
                    validation_state=dict(validation_data),
                    layer_id=layer_id,
                ))

            draft_connections: list[DraftSLDCanvasConnection] = []
            seen_connection_ids: set[str] = set()
            for item in connections:
                connection_id = item.get("connection_id")
                if not isinstance(connection_id, str) or not connection_id.strip():
                    raise ValueError("Draft SLD connection requires a non-empty connection_id.")
                if connection_id in seen_connection_ids:
                    raise ValueError(f"Duplicate Draft SLD connection identity: {connection_id!r}.")
                seen_connection_ids.add(connection_id)
                source = DraftEndpointReference.from_value(item.get("source"))
                target = DraftEndpointReference.from_value(item.get("target"))
                if source == target:
                    raise ValueError(f"Draft SLD connection {connection_id!r} cannot connect an endpoint to itself.")
                route_data = item.get("route", {})
                if isinstance(route_data, Mapping):
                    points = route_data.get("points", ())
                elif isinstance(route_data, (tuple, list)):
                    points = route_data
                else:
                    raise TypeError(f"Draft SLD connection {connection_id!r} has invalid route metadata.")
                if not isinstance(points, (tuple, list)):
                    raise TypeError(f"Draft SLD connection {connection_id!r} route points must be a sequence.")
                normalized_points = []
                for point in points:
                    if not isinstance(point, (tuple, list)) or len(point) != 2:
                        raise ValueError(f"Draft SLD connection {connection_id!r} has invalid route geometry.")
                    normalized_point = []
                    for coordinate in point:
                        if isinstance(coordinate, bool):
                            raise ValueError(f"Draft SLD connection {connection_id!r} has non-numeric route geometry.")
                        try:
                            numeric = float(coordinate)
                        except (TypeError, ValueError, OverflowError) as exc:
                            raise ValueError(
                                f"Draft SLD connection {connection_id!r} has non-numeric route geometry."
                            ) from exc
                        if not isfinite(numeric):
                            raise ValueError(f"Draft SLD connection {connection_id!r} has non-finite route geometry.")
                        normalized_point.append(numeric)
                    normalized_points.append(tuple(normalized_point))
                connection_validation = item.get("validation_state", {})
                if not isinstance(connection_validation, Mapping):
                    raise TypeError(f"Draft SLD connection {connection_id!r} validation state must be a mapping.")
                layer_id = item.get("layer_id", "default")
                if not isinstance(layer_id, str) or not layer_id.strip():
                    raise ValueError(f"Draft SLD connection {connection_id!r} has invalid layer_id.")
                draft_connections.append(DraftSLDCanvasConnection(
                    connection_id=connection_id,
                    source=source,
                    target=target,
                    connection_kind=item.get("connection_kind", "simple_wire"),
                    route=tuple(normalized_points),
                    validation_state=dict(connection_validation),
                    layer_id=layer_id,
                ))

            snapshot = DraftSLDCanvasSnapshot(
                nodes=tuple(nodes),
                connections=tuple(draft_connections),
            )

        if isinstance(target_id, str) and target_id.strip():
            key = target_id.strip()
            self._snapshots[key] = snapshot
            active_presentation = getattr(self._application, "presentation", None)
            active_id = getattr(active_presentation, "document_id", None) if active_presentation is not None else None
            # The Application's current presentation is authoritative.
            # A delayed DraftChanged event for a formerly active document may
            # refresh that document's cache, but must never republish it over
            # the canvas after the engineer has switched documents.
            if key == active_id:
                self._active_document_id = key
                self._snapshot = snapshot
        else:
            self._snapshot = snapshot
        return snapshot

    def activate_document(self, document_id: str) -> DraftSLDCanvasSnapshot:
        """Bind the cached projection for a newly active SLD document."""
        if not isinstance(document_id, str) or not document_id.strip():
            raise ValueError("A persistent document_id is required.")
        key = document_id.strip()
        presentation = getattr(self._application, "presentation", None)
        active_id = getattr(presentation, "document_id", None) if presentation is not None else None
        if not isinstance(active_id, str) or not active_id.strip() or active_id.strip() != key:
            raise ValueError(
                "Cannot activate a DraftNetwork projection for a document that is not "
                "the Application's active SLD document."
            )
        # Explicit activation is the only operation that can revive a retired
        # identity after the owning project has confirmed it is live. Temporarily
        # permit the read, but restore retirement if projection construction fails:
        # a malformed/unavailable snapshot must not make a removed document
        # eligible for later delayed DraftChanged events.
        was_retired = key in self._retired_document_ids
        self._retired_document_ids.discard(key)
        try:
            snapshot = self.project(document_id=key)
        except Exception:
            if was_retired:
                self._retired_document_ids.add(key)
            raise
        # Build the complete projection before changing active identity. If the
        # Application snapshot is malformed or unavailable, the previously
        # active document and canvas remain intact.
        self._active_document_id = key
        self._snapshot = snapshot
        return snapshot

    def retain_documents(self, document_ids: Any) -> None:
        """Release cached projections for documents removed from the project."""
        live = {str(value).strip() for value in document_ids if isinstance(value, str) and value.strip()}
        removed = set(self._snapshots) - live
        if self._active_document_id is not None and self._active_document_id not in live:
            removed.add(self._active_document_id)
        self._retired_document_ids.update(removed)
        for document_id in tuple(self._snapshots):
            if document_id not in live:
                self._snapshots.pop(document_id, None)
        if self._active_document_id not in live:
            self._active_document_id = None
            self._snapshot = DraftSLDCanvasSnapshot(nodes=(), connections=())

    def remove_document(self, document_id: str) -> None:
        if not isinstance(document_id, str) or not document_id.strip():
            raise ValueError("A persistent document_id is required.")
        key = document_id.strip()
        self._retired_document_ids.add(key)
        self._snapshots.pop(key, None)
        if self._active_document_id == key:
            self._active_document_id = None
            self._snapshot = DraftSLDCanvasSnapshot(nodes=(), connections=())

    def refresh(self, event: Any) -> None:
        if self._disposed or not isinstance(event, self.event_types):
            return
        if isinstance(event, ProjectClosed):
            # A closed project invalidates every document-keyed projection;
            # retaining these snapshots would expose stale topology if a later
            # project reuses a document identity.
            self.clear()
            return
        if isinstance(event, ProjectLoaded):
            # ProjectLoaded establishes a new document ownership boundary.
            # Rebuild from Application state rather than reusing prior caches.
            self.clear()
            self.project()
            return
        if isinstance(event, DraftChanged):
            document_id = event.payload.get("document_id")
            if isinstance(document_id, str) and document_id.strip():
                key = document_id.strip()
                if key in self._retired_document_ids:
                    return
                self.project(document_id=key)
                return
        self.project()

    def clear(self) -> None:
        self._snapshots.clear()
        self._retired_document_ids.clear()
        self._project_identity = None
        self._active_document_id = None
        self._snapshot = DraftSLDCanvasSnapshot(nodes=(), connections=())

    def dispose(self) -> None:
        self.clear()
        self._disposed = True


__all__ = [
    "DraftSLDCanvasNode",
    "DraftSLDCanvasConnection",
    "DraftSLDCanvasSnapshot",
    "DraftSLDProjection",
]
