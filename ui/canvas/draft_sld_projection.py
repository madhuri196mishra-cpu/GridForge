# ============================================================
# GridForge V2 — Draft SLD Presentation Projection
# ============================================================
"""Project Application-owned DraftNetwork state into immutable SLD canvas data.

This module is presentation-only. It never creates Core objects, QGraphicsItems,
or a second canvas. DraftNetwork is read through the Application boundary.
"""

from __future__ import annotations

from dataclasses import dataclass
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

    def project(self, document_id: str | None = None) -> DraftSLDCanvasSnapshot:
        """Read and deterministically project one document without activating it."""
        if self._disposed:
            return DraftSLDCanvasSnapshot(nodes=(), connections=())
        if document_id is None:
            presentation = getattr(self._application, "presentation", None)
            target_id = getattr(presentation, "document_id", None) if presentation is not None else None
            if isinstance(target_id, str) and target_id.strip():
                self._active_document_id = target_id.strip()
            data = self._application.read_draft_network()
        else:
            if not isinstance(document_id, str) or not document_id.strip():
                raise ValueError("A persistent document_id is required.")
            target_id = document_id.strip()
            data = self._application.read_draft_network(document_id=target_id)

        if data is None:
            snapshot = DraftSLDCanvasSnapshot(nodes=(), connections=())
        else:
            equipment = tuple(sorted(
                tuple(data.get("equipment", ())),
                key=lambda item: str(item.get("draft_id", "")),
            ))
            connections = tuple(sorted(
                tuple(data.get("connections", ())),
                key=lambda item: str(item.get("connection_id", "")),
            ))

            nodes: list[DraftSLDCanvasNode] = []
            for item in equipment:
                placement = item.get("placement")
                if placement is None:
                    continue
                presentation = dict(item.get("presentation", {}))
                rotation = presentation.get("rotation", presentation.get("orientation", 0.0))
                nodes.append(DraftSLDCanvasNode(
                    draft_id=str(item["draft_id"]),
                    equipment_type=str(item["equipment_type"]),
                    display_name=str(item.get("display_name") or item["equipment_type"]),
                    x=float(placement[0]),
                    y=float(placement[1]),
                    rotation=float(rotation or 0.0),
                    terminal_roles=tuple(str(v) for v in item.get("terminal_contract", ())),
                    presentation=presentation,
                    validation_state=dict(item.get("validation_state", {})),
                    layer_id=str(item.get("layer_id", "default")),
                ))

            draft_connections: list[DraftSLDCanvasConnection] = []
            for item in connections:
                route_data = item.get("route", {})
                points = ()
                if isinstance(route_data, Mapping):
                    points = route_data.get("points", ())
                elif isinstance(route_data, (tuple, list)):
                    points = route_data
                draft_connections.append(DraftSLDCanvasConnection(
                    connection_id=str(item["connection_id"]),
                    source=DraftEndpointReference.from_value(item["source"]),
                    target=DraftEndpointReference.from_value(item["target"]),
                    connection_kind=str(item.get("connection_kind", "simple_wire")),
                    route=tuple(points),
                    validation_state=dict(item.get("validation_state", {})),
                    layer_id=str(item.get("layer_id", "default")),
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
            if key == self._active_document_id or key == active_id:
                self._active_document_id = key
                self._snapshot = snapshot
        else:
            self._snapshot = snapshot
        return snapshot

    def activate_document(self, document_id: str) -> DraftSLDCanvasSnapshot:
        """Bind the cached projection for a newly active SLD document."""
        if not isinstance(document_id, str) or not document_id.strip():
            raise ValueError("A persistent document_id is required.")
        self._active_document_id = document_id.strip()
        # Re-read the authoritative per-document DraftNetwork on activation.
        # The cache serves inactive projections; it is not the source of truth.
        snapshot = self.project(document_id=self._active_document_id)
        self._snapshot = snapshot
        return snapshot

    def retain_documents(self, document_ids: Any) -> None:
        """Release cached projections for documents removed from the project."""
        live = {str(value).strip() for value in document_ids if isinstance(value, str) and value.strip()}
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
        self._snapshots.pop(key, None)
        if self._active_document_id == key:
            self._active_document_id = None
            self._snapshot = DraftSLDCanvasSnapshot(nodes=(), connections=())

    def refresh(self, event: Any) -> None:
        if self._disposed or not isinstance(event, self.event_types):
            return
        if isinstance(event, DraftChanged):
            document_id = event.payload.get("document_id")
            if isinstance(document_id, str) and document_id.strip():
                self.project(document_id=document_id.strip())
                return
        self.project()

    def clear(self) -> None:
        self._snapshots.clear()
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
