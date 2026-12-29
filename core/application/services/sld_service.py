# ============================================================
# File: core/application/services/sld_service.py
# GridForge V2 — Application SLD presentation service
# Author: Subhendu Mishra
# ============================================================

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from collections.abc import Callable, Mapping
from typing import Any
import math

from ..command import Command
from ..errors import ExecutionError, ValidationError
from ..results import ApplicationResult
from ..transaction import Transaction
from .sld_endpoint_geometry import transform_local_anchor, transform_presentation_anchor
from ..sld_presentation_types import (
    SLDEndpoint,
    SLDEndpointKind,
    SLDPresentationLayer,
    SLDEquipmentAuthoring,
    SLDCoreEquipmentBinding,
    SLDEndpointReference,
    SLDConnectionIntent,
    SLDCoreConnectionBinding,
)


@dataclass(frozen=True, slots=True)
class SLDState:
    """Immutable snapshot of presentation-only SLD state."""
    nodes: tuple[dict[str, Any], ...] = ()
    connections: tuple[dict[str, Any], ...] = ()


class SLDService:
    """Application boundary for persistent SLD presentation state.

    The service performs presentation mutation only inside the Application
    transaction supplied by CommandManager. It never owns history or undo/redo.
    """

    INSERTION_POSITION_TOLERANCE = 5.0
    INSERTION_POSITION_TOLERANCE_SQ = INSERTION_POSITION_TOLERANCE ** 2
    EQUIPMENT_BINDING_GENERATION_METADATA_KEY = "core_equipment_binding_generation"

    COMMAND_TYPES = frozenset({
        "sld.set_node_position",
        "sld.set_node_positions",
        "sld.set_node_transforms",
        "sld.set_node_presentation",
        "sld.add_node",
        "sld.recommission_equipment_binding",
        "sld.remove_node",
        "sld.delete_selection",
        "sld.add_connection",
        "sld.remove_connection",
        "sld.set_connection_route",
        "sld.set_node_properties",
        "sld.set_ct_feeder_root",
        "sld.set_annotation_blocks",
        "sld.create_layer",
        "sld.update_layer",
        "sld.delete_layer",
        "sld.reorder_layers",
    })

    def __init__(
        self,
        document: Any,
        *,
        application: Any = None,
        symbol_presentation_factory: Callable[[str], Mapping[str, Any]] | None = None,
        endpoint_anchor_resolver: Callable[[Any, Any], tuple[float, float]] | None = None,
    ) -> None:
        self._document = None
        self._application = application
        self._symbol_presentation_factory = symbol_presentation_factory
        self._endpoint_anchor_resolver = endpoint_anchor_resolver
        self._binding_generation = 0
        if application is not None:
            self.attach_application(application)
        self.bind_document(document)

    @property
    def document(self) -> Any:
        if self._document is None:
            raise RuntimeError("SLD service has no active document.")
        return self._document

    @property
    def is_bound(self) -> bool:
        return self._document is not None

    def bind_document(self, document: Any) -> None:
        """Bind only the Application-authoritative active presentation document."""
        if document is None:
            raise TypeError("SLDService requires an SLD document.")
        if self._application is not None:
            presentation = getattr(self._application, "presentation", None)
            if presentation is not document:
                raise RuntimeError(
                    "SLDService cannot bind a document that is not the "
                    "Application-authoritative active presentation."
                )
        self._document = document
        existing_generations = [
            node.core_binding.binding_revision
            for node in document.model.nodes
            if getattr(node, "core_binding", None) is not None
            and node.core_binding.qualification == "qualified"
            and isinstance(node.core_binding.binding_revision, int)
        ]
        persisted_generation = document.get_metadata(self.EQUIPMENT_BINDING_GENERATION_METADATA_KEY, 0)
        if isinstance(persisted_generation, bool) or not isinstance(persisted_generation, int) or persisted_generation < 0:
            raise ValueError("Persisted Core equipment binding generation must be a non-negative integer.")
        self._binding_generation = max(
            self._binding_generation, persisted_generation, max(existing_generations, default=0)
        )

    def observe_document_collection(self, documents: Any) -> None:
        """Advance the allocator past every qualified binding in the project collection.

        Binding revisions are service-issued monotonic generations. Looking only
        at the active document is insufficient after reopening a multi-document
        project: an inactive document may contain a later persisted generation.
        Observation never rewrites a document or lowers the allocator.
        """
        if isinstance(documents, (str, bytes)):
            raise TypeError("documents must be an iterable of SLD documents.")
        try:
            document_values = tuple(documents)
        except TypeError as exc:
            raise TypeError("documents must be an iterable of SLD documents.") from exc
        generations: list[int] = []
        for document in document_values:
            model = getattr(document, "model", None)
            nodes = getattr(model, "nodes", None)
            if nodes is None:
                raise TypeError("Every observed SLD document must expose model.nodes.")
            for node in nodes:
                binding = getattr(node, "core_binding", None)
                if binding is None or binding.qualification != "qualified":
                    continue
                revision = binding.binding_revision
                if isinstance(revision, bool) or not isinstance(revision, int) or revision <= 0:
                    raise ValueError("Qualified SLD binding revisions must be positive integers.")
                generations.append(revision)
        if generations:
            self._binding_generation = max(self._binding_generation, *generations)

    def _next_binding_generation(self) -> int:
        self._binding_generation += 1
        self.document.set_metadata(self.EQUIPMENT_BINDING_GENERATION_METADATA_KEY, self._binding_generation)
        return self._binding_generation

    @staticmethod
    def presentation_connection_id(core_connection_id: str) -> str:
        """Return the deterministic persistent SLD presentation identity for a Core connection."""
        if not isinstance(core_connection_id, str) or not core_connection_id:
            raise ValueError("core_connection_id must be a non-empty string")
        return f"sld-wire-{core_connection_id}"

    def _audit_committed_branch_presentations(
        self,
        network: Any,
        documents: tuple[Any, ...],
    ) -> tuple[dict[str, Any], ...]:
        """Validate the persistent two-link SLD presentation for each Core Line/Cable."""
        grouped: dict[tuple[str, str, str], list[tuple[Any, Any]]] = {}
        diagnostics: list[dict[str, Any]] = []
        for document in documents:
            document_id = getattr(document, "document_id", None)
            for connection in document.model.connections:
                properties = connection.properties
                kind = str(properties.get("connection_kind", "")).upper()
                core_id = str(properties.get("core_connection_id") or "")
                if kind not in {"LINE", "CABLE"} or not core_id:
                    continue
                lifecycle = str(properties.get("lifecycle_state", "BOUND")).upper()
                if lifecycle == "ORPHANED":
                    continue
                if lifecycle != "BOUND":
                    diagnostics.append({
                        "code": "BRANCH_PRESENTATION_INVALID_LIFECYCLE",
                        "core_connection_id": core_id,
                        "connection_id": str(connection.connection_id),
                        "document_id": document_id,
                        "lifecycle_state": lifecycle,
                    })
                    continue
                grouped.setdefault((str(document_id or ""), core_id, kind), []).append((document, connection))

        for (_document_identity, core_id, kind), entries in grouped.items():
            document = entries[0][0]
            document_id = getattr(document, "document_id", None)
            expected_ids = {
                f"sld-branch-{core_id}-from",
                f"sld-branch-{core_id}-to",
            }
            actual_ids = {str(connection.connection_id) for _, connection in entries}
            if len(entries) != 2 or actual_ids != expected_ids:
                diagnostics.append({
                    "code": "BRANCH_PRESENTATION_PAIR_MISMATCH",
                    "core_connection_id": core_id,
                    "connection_ids": tuple(sorted(actual_ids)),
                    "expected_connection_ids": tuple(sorted(expected_ids)),
                    "document_id": document_id,
                })
                continue

            node_id = f"sld-branch-{core_id}"
            node = document.model.get_node_optional(node_id)
            if (
                node is None
                or str(getattr(node, "equipment_id", "")) != core_id
                or str(node.properties.get("element_type", "")).lower() != kind.lower()
                or str(node.properties.get("presentation_owner", "")).lower() != "projection"
            ):
                diagnostics.append({
                    "code": "BRANCH_PRESENTATION_NODE_MISMATCH",
                    "core_connection_id": core_id,
                    "node_id": node_id,
                    "document_id": document_id,
                })
                continue

            core_object = None
            resolver = getattr(network, "get_by_identity", None)
            if callable(resolver):
                core_object = resolver(core_id)
            expected_type = "Line" if kind == "LINE" else "Cable"
            if core_object is None or type(core_object).__name__ != expected_type:
                diagnostics.append({
                    "code": "BRANCH_PRESENTATION_WITHOUT_CORE",
                    "core_connection_id": core_id,
                    "connection_kind": kind,
                    "document_id": document_id,
                })
                continue

            by_id = {str(connection.connection_id): connection for _, connection in entries}
            from_link = by_id[f"sld-branch-{core_id}-from"]
            to_link = by_id[f"sld-branch-{core_id}-to"]
            expected_endpoints = (
                (from_link.target_endpoint, "FROM", from_link.target_node_id),
                (to_link.source_endpoint, "TO", to_link.source_node_id),
            )
            valid = True
            for endpoint, role, endpoint_node_id in expected_endpoints:
                if (
                    endpoint is None
                    or endpoint.kind is not SLDEndpointKind.EQUIPMENT
                    or str(endpoint.equipment_id) != core_id
                    or str(endpoint.terminal_role).upper() != role
                    or str(endpoint.node_id) != node_id
                    or str(endpoint_node_id) != node_id
                ):
                    valid = False
                    break
            for connection in (from_link, to_link):
                try:
                    connection.validate()
                except (TypeError, ValueError):
                    valid = False
                    break
                if (
                    str(connection.properties.get("core_connection_id") or "") != core_id
                    or str(connection.properties.get("connection_kind", "")).upper() != kind
                    or str(connection.properties.get("presentation_owner", "")).lower() != "projection"
                    or str(connection.layer_id) != str(node.layer_id)
                ):
                    valid = False
                    break
                binding = getattr(connection, "core_binding", None)
                intent = getattr(connection, "intent", None)
                if binding is None:
                    if intent is not None and intent.state == "incomplete":
                        diagnostics.append({
                            "code": "CORE_CONNECTION_BINDING_INCOMPLETE",
                            "connection_id": str(connection.connection_id),
                            "core_connection_id": core_id,
                            "document_id": document_id,
                            "intent_kind": str(intent.kind),
                            "reason": "typed_external_endpoint_identity_unavailable",
                        })
                    else:
                        diagnostics.append({
                            "code": "CORE_CONNECTION_BINDING_MISSING",
                            "connection_id": str(connection.connection_id),
                            "core_connection_id": core_id,
                            "document_id": document_id,
                        })
                else:
                    if intent is None or intent.state != "bound" or str(intent.kind).lower() != kind.lower():
                        diagnostics.append({
                            "code": "CORE_CONNECTION_INTENT_BINDING_MISMATCH",
                            "connection_id": str(connection.connection_id),
                            "core_connection_id": core_id,
                            "intent_state": None if intent is None else str(intent.state),
                            "intent_kind": None if intent is None else str(intent.kind),
                        })
                    if (
                        str(binding.connection_id) != core_id
                        or str(binding.record_type).strip().lower() != kind.lower()
                    ):
                        diagnostics.append({
                            "code": "CORE_CONNECTION_BINDING_IDENTITY_MISMATCH",
                            "connection_id": str(connection.connection_id),
                            "core_connection_id": core_id,
                            "binding_connection_id": str(binding.connection_id),
                            "binding_record_type": str(binding.record_type),
                        })
                    if (
                        connection.source_reference != binding.source_endpoint
                        or connection.target_reference != binding.target_endpoint
                    ):
                        diagnostics.append({
                            "code": "CORE_CONNECTION_BINDING_ENDPOINT_MISMATCH",
                            "connection_id": str(connection.connection_id),
                            "core_connection_id": core_id,
                        })
                    topology_revision = getattr(network, "topology_revision", None)
                    if (
                        isinstance(topology_revision, int)
                        and not isinstance(topology_revision, bool)
                        and binding.source_revision != topology_revision
                    ):
                        diagnostics.append({
                            "code": "CORE_TOPOLOGY_GENERATION_DRIFT",
                            "connection_id": str(connection.connection_id),
                            "core_connection_id": core_id,
                            "binding_source_revision": binding.source_revision,
                            "observed_topology_generation": topology_revision,
                        })
            if not valid:
                diagnostics.append({
                    "code": "BRANCH_PRESENTATION_ENDPOINT_MISMATCH",
                    "core_connection_id": core_id,
                    "document_id": document_id,
                })
        return tuple(diagnostics)

    def audit_simple_wire_projection(self, network: Any, *, document: Any | None = None, documents: tuple[Any, ...] | None = None) -> tuple[dict[str, Any], ...]:
        """Audit Core/SLD Simple-Wire consistency without mutating the document.

        This method is the activation/read-side counterpart to the mutating
        reconcile_simple_wire_projection method. It never creates, removes, or
        rewrites persistent SLD state and never marks the document modified.
        """
        if network is None or not hasattr(network, "connectivity"):
            raise TypeError("network must expose the authoritative connectivity aggregate")
        if documents is not None:
            target_documents = tuple(documents)
        else:
            target_documents = (self.document if document is None else document,)
        if not target_documents or any(
            target_document is None or not hasattr(target_document, "model")
            for target_document in target_documents
        ):
            raise TypeError("documents must contain SLD documents exposing a model")

        core_connections = tuple(network.connectivity.connections)
        core_by_id = {str(connection.connection_id): connection for connection in core_connections}
        diagnostics: list[dict[str, Any]] = []
        companions: dict[str, tuple[str | None, Any]] = {}

        for target_document in target_documents:
            document_id = getattr(target_document, "document_id", None)
            document_diagnostic_start = len(diagnostics)
            for connection in target_document.model.connections:
                properties = connection.properties
                kind = str(properties.get("connection_kind", "")).upper()
                lifecycle = str(properties.get("lifecycle_state", "BOUND")).upper()
                core_id = properties.get("core_connection_id")
                owner = str(properties.get("presentation_owner", "")).lower()

                if kind != "SIMPLE_WIRE":
                    if core_id and kind not in {"LINE", "CABLE"}:
                        diagnostics.append({
                            "code": "UNSUPPORTED_CORE_BOUND_PRESENTATION_KIND",
                            "connection_id": str(connection.connection_id),
                            "core_connection_id": str(core_id),
                            "connection_kind": kind,
                        })
                    # Line/Cable branch links are validated as a paired
                    # equipment presentation below, not as Simple Wire edges.
                    continue
                if lifecycle == "ORPHANED":
                    continue
                if lifecycle != "BOUND":
                    diagnostics.append({
                        "code": "ENDPOINT_MISMATCH",
                        "connection_id": str(connection.connection_id),
                        "reason": f"unsupported_lifecycle_state:{lifecycle}",
                    })
                    continue
                try:
                    connection.validate()
                except (TypeError, ValueError) as exc:
                    diagnostics.append({
                        "code": "ENDPOINT_MISMATCH",
                        "connection_id": str(connection.connection_id),
                        "core_connection_id": None if core_id is None else str(core_id),
                        "document_id": None if document_id is None else str(document_id),
                        "reason": f"invalid_sld_endpoint_node_identity:{exc}",
                    })
                    continue
                if not core_id:
                    diagnostics.append({
                        "code": "SLD_WIRE_WITHOUT_CORE",
                        "connection_id": str(connection.connection_id),
                    })
                    continue

                core_id = str(core_id)
                expected_presentation_id = self.presentation_connection_id(core_id)
                if str(connection.connection_id) != expected_presentation_id:
                    diagnostics.append({
                        "code": "PRESENTATION_ID_MISMATCH",
                        "connection_id": str(connection.connection_id),
                        "expected_connection_id": expected_presentation_id,
                        "core_connection_id": core_id,
                    })
                if core_id in companions:
                    diagnostics.append({
                        "code": "DUPLICATE_PRESENTATION_COMPANION",
                        "connection_id": str(connection.connection_id),
                        "core_connection_id": core_id,
                        "document_id": None if document_id is None else str(document_id),
                        "first_document_id": companions[core_id][0],
                    })
                    continue

                companions[core_id] = (
                    None if document_id is None else str(document_id),
                    connection,
                )
                if core_id not in core_by_id:
                    diagnostics.append({
                        "code": "SLD_WIRE_WITHOUT_CORE",
                        "connection_id": str(connection.connection_id),
                        "core_connection_id": core_id,
                        "presentation_owner": owner,
                    })
                    continue

                core = core_by_id[core_id]
                try:
                    expected_a = self._sld_endpoint_from_mapping(
                        core.endpoint_a.to_mapping(),
                        document=target_document,
                    )
                    expected_b = self._sld_endpoint_from_mapping(
                        core.endpoint_b.to_mapping(),
                        document=target_document,
                    )
                except (AttributeError, KeyError, TypeError, ValueError) as exc:
                    diagnostics.append({
                        "code": "SLD_ENDPOINT_NODE_UNRESOLVED",
                        "connection_id": str(connection.connection_id),
                        "core_connection_id": core_id,
                        "reason": str(exc),
                    })
                    continue
                actual_a = connection.source_endpoint.to_dict() if connection.source_endpoint is not None else None
                actual_b = connection.target_endpoint.to_dict() if connection.target_endpoint is not None else None
                if actual_a != expected_a or actual_b != expected_b:
                    diagnostics.append({
                        "code": "ENDPOINT_MISMATCH",
                        "connection_id": str(connection.connection_id),
                        "core_connection_id": core_id,
                        "presentation_owner": owner,
                    })
                # Typed Core binding is the persisted authority link. Legacy
                # core_connection_id properties remain useful for migration
                # diagnostics, but cannot substitute for the typed contract.
                binding = getattr(connection, "core_binding", None)
                if binding is None:
                    diagnostics.append({
                        "code": "CORE_CONNECTION_BINDING_MISSING",
                        "connection_id": str(connection.connection_id),
                        "core_connection_id": core_id,
                        "document_id": None if document_id is None else str(document_id),
                    })
                else:
                    if str(binding.connection_id) != core_id:
                        diagnostics.append({
                            "code": "CORE_CONNECTION_BINDING_ID_MISMATCH",
                            "connection_id": str(connection.connection_id),
                            "core_connection_id": core_id,
                            "binding_connection_id": str(binding.connection_id),
                        })
                    if str(binding.record_type).strip().lower() not in {"simple_wire", "simplewire"}:
                        diagnostics.append({
                            "code": "CORE_CONNECTION_BINDING_TYPE_MISMATCH",
                            "connection_id": str(connection.connection_id),
                            "core_connection_id": core_id,
                            "binding_record_type": str(binding.record_type),
                        })
                    if (
                        connection.source_reference != binding.source_endpoint
                        or connection.target_reference != binding.target_endpoint
                    ):
                        diagnostics.append({
                            "code": "CORE_CONNECTION_BINDING_ENDPOINT_MISMATCH",
                            "connection_id": str(connection.connection_id),
                            "core_connection_id": core_id,
                        })
                    topology_revision = getattr(network, "topology_revision", None)
                    if (
                        isinstance(topology_revision, int)
                        and not isinstance(topology_revision, bool)
                        and binding.source_revision != topology_revision
                    ):
                        diagnostics.append({
                            "code": "CORE_TOPOLOGY_GENERATION_DRIFT",
                            "connection_id": str(connection.connection_id),
                            "core_connection_id": core_id,
                            "binding_source_revision": binding.source_revision,
                            "observed_topology_generation": topology_revision,
                        })
            for diagnostic in diagnostics[document_diagnostic_start:]:
                diagnostic.setdefault(
                    "document_id",
                    None if document_id is None else str(document_id),
                )

        for core_id in core_by_id:
            if core_id not in companions:
                diagnostics.append({
                    "code": "CORE_WIRE_WITHOUT_SLD_COMPANION",
                    "connection_id": core_id,
                })
        diagnostics.extend(self._audit_committed_branch_presentations(network, target_documents))
        return tuple(diagnostics)

    def reconcile_simple_wire_projection(self, network: Any) -> Callable[[], None]:
        """Reconcile persistent projection companions against authoritative Core Simple Wires.

        This activation-boundary operation returns an identity-aware inverse.
        Only connections created or fields changed by this reconciliation are
        reverted; untouched connection objects are never removed/recreated.
        """
        if network is None or not hasattr(network, "connectivity"):
            raise TypeError("network must expose the authoritative connectivity aggregate")

        original_connections = tuple(self.document.model.connections)
        previous = {
            str(connection.connection_id): self._snapshot_connection_state(connection)
            for connection in original_connections
        }
        original_by_id = {
            str(connection.connection_id): connection
            for connection in original_connections
        }
        previous_modified = bool(self.document.modified)
        core_connections = tuple(network.connectivity.connections)
        core_by_id = {str(connection.connection_id): connection for connection in core_connections}
        created_connections = {}
        attempted_creations = {}
        changed = False

        def restore_original_fields(connection: Any, snapshot: Mapping[str, Any]) -> None:
            source = snapshot.get("source_endpoint")
            target = snapshot.get("target_endpoint")
            connection.source_endpoint = None if source is None else SLDEndpoint.from_dict(source)
            connection.target_endpoint = None if target is None else SLDEndpoint.from_dict(target)
            connection.properties.clear()
            connection.properties.update(deepcopy(dict(snapshot.get("properties", {}))))
            connection.source_reference = (
                None if snapshot.get("source_reference") is None
                else SLDEndpointReference.from_dict(snapshot["source_reference"])
            )
            connection.target_reference = (
                None if snapshot.get("target_reference") is None
                else SLDEndpointReference.from_dict(snapshot["target_reference"])
            )
            connection.intent = (
                None if snapshot.get("intent") is None
                else SLDConnectionIntent.from_dict(snapshot["intent"])
            )
            connection.core_binding = (
                None if snapshot.get("core_binding") is None
                else SLDCoreConnectionBinding.from_dict(snapshot["core_binding"])
            )

        def rollback() -> None:
            collisions = []
            # Remove only exact objects created by this reconciliation. If
            # creation raised after partial insertion, use its recorded
            # signature and remove only a matching projection-owned object.
            for connection_id, created in tuple(created_connections.items()):
                current = self.document.model.get_connection_optional(connection_id)
                if current is None:
                    continue
                if current is not created:
                    collisions.append(connection_id)
                    continue
                self.document.model.remove_connection(connection_id)

            for connection_id, expected in tuple(attempted_creations.items()):
                if connection_id in created_connections:
                    continue
                current = self.document.model.get_connection_optional(connection_id)
                if current is None:
                    continue
                source = current.source_endpoint.to_dict() if current.source_endpoint is not None else None
                target = current.target_endpoint.to_dict() if current.target_endpoint is not None else None
                current_route = (
                    current.route.to_dict()
                    if getattr(current, "route", None) is not None
                    else None
                )
                if (
                    current.properties.get("projection_source") == "core_reconciliation"
                    and str(current.properties.get("core_connection_id")) == expected["core_connection_id"]
                    and current.source_node_id == expected["source_node_id"]
                    and current.target_node_id == expected["target_node_id"]
                    and source == expected["source_endpoint"]
                    and target == expected["target_endpoint"]
                    and current_route == expected["route"]
                    and dict(current.properties) == expected["properties"]
                ):
                    self.document.model.remove_connection(connection_id)
                else:
                    collisions.append(connection_id)

            # Restore only original identities whose serialized state actually
            # changed or disappeared. Untouched engineer-owned connections keep
            # both their object identity and all externally held references.
            for connection_id, snapshot in previous.items():
                original = original_by_id[connection_id]
                current = self.document.model.get_connection_optional(connection_id)
                if current is original:
                    if self._snapshot_connection_state(current) != snapshot:
                        restore_original_fields(current, snapshot)
                elif current is None:
                    self._restore_connection_snapshot(snapshot)
                else:
                    collisions.append(connection_id)

            # Reconciliation is a projection repair. Its compensation must
            # restore the document's pre-activation dirty marker, not make an
            # otherwise clean document dirty merely because rollback ran.
            if previous_modified:
                self.document.mark_modified()
            else:
                self.document.mark_clean()
            if collisions:
                raise ValueError(
                    "SLD wire reconciliation rollback encountered conflicting identity owners: "
                    + ", ".join(sorted(set(collisions)))
                )

        companions = {}
        try:
            for connection in original_connections:
                kind = str(connection.properties.get("connection_kind", "")).upper()
                lifecycle = str(connection.properties.get("lifecycle_state", "BOUND")).upper()
                core_id = connection.properties.get("core_connection_id")

                if kind != "SIMPLE_WIRE":
                    if core_id and kind not in {"LINE", "CABLE"}:
                        raise ValueError(
                            f"SLD connection {connection.connection_id!r} has unsupported Core-bound presentation kind {kind!r}."
                        )
                    # Committed Line/Cable pairs have their own paired
                    # presentation lifecycle and must not enter wire repair.
                    continue

                # Engineer-owned orphaned artifacts are not active companions.
                if lifecycle == "ORPHANED":
                    if connection.properties.get("presentation_owner") != "engineer":
                        raise ValueError(
                            f"SLD Simple Wire {connection.connection_id!r} is ORPHANED "
                            "but is not engineer-owned."
                        )
                    if core_id is not None:
                        raise ValueError(
                            f"ORPHANED SLD Simple Wire {connection.connection_id!r} "
                            "must not retain an active Core connection binding."
                        )
                    continue

                if lifecycle != "BOUND":
                    raise ValueError(
                        f"SLD Simple Wire {connection.connection_id!r} has unsupported lifecycle state {lifecycle!r}."
                    )

                if not core_id and str(connection.connection_id).startswith("sld-wire-"):
                    core_id = str(connection.connection_id)[len("sld-wire-"):]
                    connection.properties["core_connection_id"] = core_id
                    changed = True
                if not core_id:
                    raise ValueError(
                        f"SLD Simple Wire {connection.connection_id!r} has no Core connection mapping."
                    )
                core_id = str(core_id)
                if core_id in companions:
                    raise ValueError(
                        f"Multiple SLD Simple Wire companions map to Core connection {core_id!r}."
                    )
                companions[core_id] = connection

            for core_id, core in core_by_id.items():
                if core_id in companions:
                    connection = companions[core_id]
                    expected_a = self._sld_endpoint_from_mapping(core.endpoint_a.to_mapping())
                    expected_b = self._sld_endpoint_from_mapping(core.endpoint_b.to_mapping())
                    actual_a = connection.source_endpoint.to_dict() if connection.source_endpoint is not None else None
                    actual_b = connection.target_endpoint.to_dict() if connection.target_endpoint is not None else None
                    if connection.properties.get("connection_kind") != "SIMPLE_WIRE":
                        raise ValueError(f"SLD connection {connection.connection_id!r} has an invalid connection kind.")
                    if actual_a != expected_a or actual_b != expected_b:
                        if connection.properties.get("presentation_owner") != "projection":
                            raise ValueError(
                                f"Engineer-owned SLD Simple Wire {connection.connection_id!r} conflicts with Core endpoints."
                            )
                        # Update the existing canonical connection in place.
                        # Replacing it would invalidate references held by
                        # projections and other activation participants.
                        connection.source_endpoint = SLDEndpoint.from_dict(expected_a)
                        connection.target_endpoint = SLDEndpoint.from_dict(expected_b)
                        connection.properties["core_connection_id"] = core_id
                        changed = True
                    continue

                presentation_id = self.presentation_connection_id(core_id)
                if self.document.model.get_connection_optional(presentation_id) is not None:
                    raise ValueError(
                        f"SLD connection identity collision for Core Simple Wire {core_id!r}: {presentation_id!r}."
                    )
                source = self._sld_node_for_endpoint_mapping(core.endpoint_a.to_mapping())
                target = self._sld_node_for_endpoint_mapping(core.endpoint_b.to_mapping())
                source_endpoint = self._sld_endpoint_from_mapping(core.endpoint_a.to_mapping())
                target_endpoint = self._sld_endpoint_from_mapping(core.endpoint_b.to_mapping())
                expected_properties = {
                    "connection_kind": "SIMPLE_WIRE",
                    "presentation_owner": "projection",
                    "projection_source": "core_reconciliation",
                    "core_connection_id": core_id,
                }
                attempted_creations[presentation_id] = {
                    "core_connection_id": core_id,
                    "source_node_id": source,
                    "target_node_id": target,
                    "source_endpoint": source_endpoint.to_dict(),
                    "target_endpoint": target_endpoint.to_dict(),
                    "route": {
                        "routing_mode": "orthogonal",
                        "ownership": "auto",
                        "points": [],
                    },
                    "properties": expected_properties,
                }
                self.document.model.create_connection(
                    connection_id=presentation_id,
                    source_node_id=source,
                    target_node_id=target,
                    source_endpoint=source_endpoint,
                    target_endpoint=target_endpoint,
                    properties=expected_properties,
                )
                created = self.document.model.get_connection(presentation_id)
                created_connections[presentation_id] = created
                companions[core_id] = created
                changed = True

            branch_diagnostics = self._audit_committed_branch_presentations(
                network, (self.document,)
            )
            if branch_diagnostics:
                raise ValueError(
                    "Committed Line/Cable SLD presentation reconciliation failed: "
                    + "; ".join(
                        f"{item.get('code')}:{item.get('core_connection_id')}"
                        for item in branch_diagnostics
                    )
                )

            for core_id, connection in companions.items():
                if core_id not in core_by_id:
                    raise ValueError(
                        f"SLD Simple Wire {connection.connection_id!r} has no authoritative Core connection {core_id!r}."
                    )

            if changed:
                self.document.mark_modified()
        except BaseException as primary:
            try:
                rollback()
            except BaseException as recovery_error:
                # Preserve the activation/reconciliation failure as the primary
                # exception. A compensation failure is additional diagnostic
                # evidence and must not replace the cause that triggered rollback.
                add_note = getattr(primary, "add_note", None)
                if callable(add_note):
                    add_note(
                        "SLD Simple Wire reconciliation compensation also failed: "
                        f"{type(recovery_error).__name__}: {recovery_error}"
                    )
            raise

        return rollback

    def _sld_node_for_endpoint_mapping(
        self,
        mapping: Mapping[str, Any],
        *,
        document: Any | None = None,
    ) -> str:
        object_id = str(mapping.get("object_id") or "")
        if not object_id:
            raise ValueError("Simple Wire endpoint mapping requires object_id.")
        target_document = self.document if document is None else document
        if target_document is None or not hasattr(target_document, "model"):
            raise TypeError("document must expose the SLD model for endpoint resolution.")
        nodes = tuple(
            node for node in target_document.model.nodes
            if str(getattr(node, "equipment_id", "") or "") == object_id
        )
        if len(nodes) != 1:
            raise ValueError(
                f"Expected exactly one SLD node for Core endpoint object {object_id!r}; found {len(nodes)}."
            )
        return str(nodes[0].node_id)

    def _sld_endpoint_from_mapping(self, mapping: Mapping[str, Any], *, document: Any | None = None) -> dict[str, Any]:
        """Translate a topology endpoint envelope to independent SLD node identity."""
        if not isinstance(mapping, Mapping):
            raise TypeError("Core topology endpoint mapping must be a mapping.")
        kind = str(mapping.get("kind") or "")
        if kind not in {"bus", "terminal"}:
            raise ValueError(f"Unsupported Core endpoint kind for SLD projection: {kind!r}.")
        endpoint_mapping = mapping.get("endpoint")
        if not isinstance(endpoint_mapping, Mapping):
            raise ValueError("Core topology endpoint mapping requires an endpoint object.")
        if str(endpoint_mapping.get("kind") or "") != kind:
            raise ValueError("Core topology endpoint discriminator does not match its nested endpoint.")
        object_id = str(endpoint_mapping.get("object_id") or "")
        if not object_id:
            raise ValueError("Core endpoint mapping requires a non-empty object_id.")
        node_id = self._sld_node_for_endpoint_mapping(endpoint_mapping, document=document)
        return {
            "kind": "bus" if kind == "bus" else "equipment",
            "node_id": node_id,
            "equipment_id": object_id if kind != "bus" else None,
            "terminal_role": endpoint_mapping.get("terminal_role") if kind != "bus" else None,
            "bus_id": object_id if kind == "bus" else None,
            "attachment_id": endpoint_mapping.get("attachment_id") if kind == "bus" else None,
        }

    def attach_application(self, application: Any) -> None:
        """Attach the Application whose presentation state is authoritative."""
        if application is None:
            raise TypeError("application must not be None")
        self._application = application
        if self._document is not None:
            presentation = getattr(application, "presentation", None)
            # Permit composition before the project-lifecycle presentation
            # contract is wired. Once an Application presentation exists, the
            # service remains bound to that exact authoritative document.
            if presentation is not None and presentation is not self._document:
                raise RuntimeError(
                    "Existing SLD document does not match the Application presentation."
                )

    @property
    def application(self) -> Any:
        return self._application

    def detach_application(self, application: Any) -> bool:
        """Release the Application back-reference and active document when still owned."""
        if self._application is not application:
            return False
        self._application = None
        self.detach_document()
        return True

    def detach_document(self) -> Any:
        """Detach the active document so closed projects cannot be mutated."""
        document = self._document
        self._document = None
        return document

    def supports(self, command: Command) -> bool:
        return command.command_type in self.COMMAND_TYPES

    @staticmethod
    def _annotation_record_signature(value: Mapping[str, Any]) -> tuple[Any, ...]:
        """Compare annotation semantics independently of list/tuple serialization."""
        return (
            str(value["block_id"]),
            str(value["node_id"]),
            tuple(value.get("fields", ())),
            bool(value.get("visible", True)),
            float(value.get("offset_x", 70.0)),
            float(value.get("offset_y", -20.0)),
            str(value.get("quadrant", "custom")),
            str(value.get("layer_id", "default")),
        )

    def _normalize_annotation_block_record(self, value: Mapping[str, Any]) -> dict[str, Any]:
        """Normalize immutable command payloads to the SLD document's DTO shape."""
        record = deepcopy(dict(value))
        fields = record.get("fields")
        if isinstance(fields, (tuple, list)):
            record["fields"] = list(fields)
        record.setdefault("layer_id", "default")
        return record

    def _preflight_layer_locks(self, command: Command) -> None:
        """Reject locked-layer mutations with structured, target-specific diagnostics."""
        document = self.document
        locked_ids = {layer.layer_id for layer in document.layers if layer.locked}
        if not locked_ids:
            return
        payload = command.payload
        node_ids: set[str] = set()
        connection_ids: set[str] = set()
        if command.command_type == "sld.set_node_position":
            node_ids.add(str(payload["node_id"]))
        elif command.command_type == "sld.set_node_positions":
            node_ids.update(str(item["node_id"]) for item in payload["positions"])
        elif command.command_type == "sld.set_node_transforms":
            node_ids.update(str(item["node_id"]) for item in payload["transforms"])
        elif command.command_type in {
            "sld.set_node_presentation", "sld.set_node_properties", "sld.remove_node"
        }:
            node_ids.add(str(payload["node_id"]))
        elif command.command_type == "sld.delete_selection":
            node_ids.update(str(value) for value in payload["node_ids"])
            connection_ids.update(str(value) for value in payload["connection_ids"])
        elif command.command_type in {"sld.set_connection_route", "sld.remove_connection"}:
            connection_ids.add(str(payload["connection_id"]))

        for node_id in node_ids:
            node = document.model.get_node(node_id)
            self._require_unlocked_layer(
                node.layer_id, object_kind="SLD node", object_id=node_id
            )
            if command.command_type in {"sld.remove_node", "sld.delete_selection"}:
                for connection in document.model.connections:
                    if connection.source_node_id == node_id or connection.target_node_id == node_id:
                        self._require_unlocked_layer(
                            connection.layer_id,
                            object_kind="SLD connection",
                            object_id=connection.connection_id,
                        )
                for block in document.annotation_blocks:
                    if block.node_id == node_id:
                        self._require_unlocked_layer(
                            block.layer_id,
                            object_kind="SLD annotation block",
                            object_id=block.block_id,
                        )

        for connection_id in connection_ids:
            connection = document.model.get_connection(connection_id)
            self._require_unlocked_layer(
                connection.layer_id,
                object_kind="SLD connection",
                object_id=connection_id,
            )

        if command.command_type == "sld.set_annotation_blocks":
            previous = {
                block.block_id: self._normalize_annotation_block_record(block.to_dict())
                for block in document.annotation_blocks
            }
            updated = {
                str(record["block_id"]): record
                for record in (
                    self._normalize_annotation_block_record(item)
                    for item in payload["annotation_blocks"]
                )
            }
            for block_id, old_record in previous.items():
                new_record = updated.get(block_id)
                if new_record is None or self._annotation_record_signature(old_record) != self._annotation_record_signature(new_record):
                    self._require_unlocked_layer(
                        old_record["layer_id"],
                        object_kind="SLD annotation block",
                        object_id=block_id,
                    )
            for block_id, new_record in updated.items():
                old_record = previous.get(block_id)
                if old_record is None or self._annotation_record_signature(old_record) != self._annotation_record_signature(new_record):
                    self._require_unlocked_layer(
                        str(new_record.get("layer_id", "default")),
                        object_kind="SLD annotation block",
                        object_id=block_id,
                    )

    def execute(
        self,
        command: Command,
        transaction: Transaction,
        *,
        context: Any = None,
        authoritative_value: Any = None,
    ) -> ApplicationResult:
        """Apply one SLD command inside the canonical Application transaction.

        authoritative_value is the transaction-visible result of an
        originating Core mutation when SLD binding occurs before commit.
        """
        if not isinstance(command, Command):
            raise TypeError("command must be a Command")
        if not isinstance(transaction, Transaction):
            raise TypeError("transaction must be a Transaction")
        if not self.supports(command):
            raise ValueError(f"Unsupported SLD command: {command.command_type}")
        self._preflight_layer_locks(command)
        handler = {
            "sld.set_node_position": self._set_node_position,
            "sld.set_node_positions": self._set_node_positions,
            "sld.set_node_transforms": self._set_node_transforms,
            "sld.set_node_presentation": self._set_node_presentation,
            "sld.add_node": lambda cmd, tx: self._add_node(
                cmd, tx, context=context, authoritative_value=authoritative_value
            ),
            "sld.recommission_equipment_binding": lambda cmd, tx: self._recommission_equipment_binding(
                cmd, tx, context=context
            ),
            "sld.remove_node": self._remove_node,
            "sld.delete_selection": self._remove_selection,
            "sld.add_connection": self._add_connection,
            "sld.remove_connection": lambda cmd, tx: self._remove_connection(cmd, tx, context=context),
            "sld.set_connection_route": self._set_connection_route,
            "sld.set_node_properties": self._set_node_properties,
            "sld.set_ct_feeder_root": self._set_ct_feeder_root,
            "sld.set_annotation_blocks": self._set_annotation_blocks,
            "sld.create_layer": self._mutate_layer_state,
            "sld.update_layer": self._mutate_layer_state,
            "sld.delete_layer": self._mutate_layer_state,
            "sld.reorder_layers": self._mutate_layer_state,
        }[command.command_type]
        document = self.document
        was_modified = bool(document.modified)

        def restore_dirty_state() -> None:
            if was_modified:
                document.mark_modified()
            else:
                document.mark_clean()

        # This finalizer belongs to immediate transaction rollback only. The
        # committed inverse journal still marks the document dirty on undo.
        transaction.record_rollback_finalizer(restore_dirty_state)
        return handler(command, transaction)

    def _set_node_transforms(self, command: Command, transaction: Transaction) -> ApplicationResult:
        """Apply positions and symbol orientations for a group in one transaction."""
        entries = command.payload["transforms"]
        prepared = []
        for entry in entries:
            node = self.document.model.get_node(entry["node_id"])
            self._require_unlocked_layer(node.layer_id, object_kind="SLD node", object_id=node.node_id)
            presentation = entry["presentation"]
            if not isinstance(presentation, Mapping):
                raise TypeError("group transform presentation must be a mapping")
            # Validate the complete renderer-neutral symbol DTO before any mutation.
            # SLDNode owns renderer-neutral presentation validation/normalization.
            normalized_presentation = dict(presentation)
            prepared.append({
                "node_id": str(node.node_id),
                "node": node,
                "x": float(entry["x"]),
                "y": float(entry["y"]),
                "presentation": normalized_presentation,
                "previous_position": tuple(node.position),
                "previous_presentation": None if node.presentation is None else node.presentation.to_dict(),
                "previous_properties": deepcopy(node.properties),
                # Track the exact state installed by this command. These
                # expectations advance after each individual mutation so a
                # transaction rollback can safely recover even if a later
                # setter fails part-way through one node's update.
                "expected_position": tuple(node.position),
                "expected_presentation": (
                    None if node.presentation is None else node.presentation.to_dict()
                ),
                "expected_properties": deepcopy(node.properties),
                "equipment_id": node.equipment_id,
                "layer_id": node.layer_id,
                "authoring": None if node.authoring is None else node.authoring.to_dict(),
                "core_binding": None if node.core_binding is None else node.core_binding.to_dict(),
                "identity": {
                    key: deepcopy(node.properties.get(key))
                    for key in (
                        "element_type", "terminal_ids", "terminal_connectivity",
                        "projection_source", "lifecycle_state",
                    )
                },
            })

        def restore() -> None:
            targets = []
            # Validate the complete inverse set before restoring any node so
            # an identity conflict cannot leave a partially reverted group.
            for snapshot in reversed(prepared):
                target = self.document.model.get_node_optional(snapshot["node_id"])
                if target is None:
                    raise ValueError(
                        "Cannot undo SLD group transform; node is absent: "
                        f"{snapshot['node_id']!r}."
                    )
                target_identity = {
                    key: deepcopy(target.properties.get(key))
                    for key in snapshot["identity"]
                }
                if (
                    target is not snapshot["node"]
                    or target.equipment_id != snapshot["equipment_id"]
                    or target.layer_id != snapshot["layer_id"]
                    or (None if target.authoring is None else target.authoring.to_dict()) != snapshot["authoring"]
                    or (None if target.core_binding is None else target.core_binding.to_dict()) != snapshot["core_binding"]
                    or target_identity != snapshot["identity"]
                ):
                    raise ValueError(
                        "Cannot undo SLD group transform; logical node identity changed for "
                        f"{snapshot['node_id']!r}."
                    )
                current_presentation = (
                    None if target.presentation is None else target.presentation.to_dict()
                )
                if (
                    tuple(target.position) != snapshot["expected_position"]
                    or current_presentation != snapshot["expected_presentation"]
                    or target.properties != snapshot["expected_properties"]
                ):
                    raise ValueError(
                        "Cannot undo SLD group transform; live presentation state changed for "
                        f"{snapshot['node_id']!r}."
                    )
                targets.append((snapshot, target))
            for snapshot, target in targets:
                self.document.set_node_position(
                    snapshot["node_id"], *snapshot["previous_position"]
                )
                if snapshot["previous_presentation"] is None:
                    target.clear_presentation()
                else:
                    target.set_presentation(snapshot["previous_presentation"])
                target.properties.clear()
                target.properties.update(deepcopy(snapshot["previous_properties"]))
            self.document.mark_modified()

        # One inverse journal entry makes the complete group transform atomic
        # for undo/redo and protects against partial mutation on failure.
        transaction.record_undo(restore)
        for snapshot in prepared:
            self.document.set_node_position(
                snapshot["node_id"], snapshot["x"], snapshot["y"]
            )
            snapshot["expected_position"] = (snapshot["x"], snapshot["y"])
            snapshot["node"].set_presentation(snapshot["presentation"])
            snapshot["expected_presentation"] = (
                None if snapshot["node"].presentation is None
                else snapshot["node"].presentation.to_dict()
            )
            snapshot["node"].properties["position_owner"] = "engineer"
            snapshot["node"].properties["symbol_owner"] = "engineer"
            snapshot["expected_properties"] = deepcopy(snapshot["node"].properties)
        self.document.mark_modified()
        return ApplicationResult.success_result(
            message="SLD group transform updated atomically.",
            metadata={
                "presentation_operation": "set_node_transforms",
                "node_ids": tuple(item["node_id"] for item in prepared),
            },
        )

    def _set_node_positions(self, command: Command, transaction: Transaction) -> ApplicationResult:
        """Apply all requested node positions within the caller's one transaction."""
        from ..commands.sld_commands import SetSLDNodePositionCommand

        results = []
        for position in command.payload["positions"]:
            single = SetSLDNodePositionCommand(
                node_id=position["node_id"], x=position["x"], y=position["y"]
            )
            result = self._set_node_position(single, transaction)
            if not result.success:
                return result
            results.append(position["node_id"])
        return ApplicationResult.success_result(
            message="SLD node positions updated atomically.",
            metadata={"presentation_operation": "set_node_positions", "node_ids": tuple(results)},
        )

    def _set_node_position(self, command: Command, transaction: Transaction) -> ApplicationResult:
        p = command.payload
        node = self.document.model.get_node(p["node_id"])
        self._require_unlocked_layer(node.layer_id, object_kind="SLD node", object_id=node.node_id)
        original_node = node
        original_node_equipment_id = node.equipment_id
        original_node_identity = {
            key: deepcopy(node.properties.get(key))
            for key in (
                "element_type", "terminal_ids", "terminal_connectivity",
                "projection_source", "lifecycle_state",
            )
        }
        previous = tuple(node.position)
        previous_properties = deepcopy(node.properties)
        updated = (float(p["x"]), float(p["y"]))
        updated_properties = deepcopy(previous_properties)
        updated_properties["position_owner"] = "engineer"
        if tuple(float(value) for value in previous) == updated and updated_properties == previous_properties:
            return ApplicationResult.success_result(
                message="SLD node position is unchanged.",
                metadata={"presentation_operation": "set_node_position", "node_id": p["node_id"]},
            )
        def restore() -> None:
            target = self.document.model.get_node_optional(p["node_id"])
            if target is None:
                raise ValueError(
                    f"Cannot undo SLD node position edit; node is absent: {p['node_id']!r}."
                )
            target_identity = {
                key: deepcopy(target.properties.get(key))
                for key in original_node_identity
            }
            if (
                target.equipment_id != original_node_equipment_id
                or target_identity != original_node_identity
            ):
                raise ValueError(
                    "Cannot undo SLD node position edit; the live node's logical "
                    f"identity changed for {p['node_id']!r}."
                )
            self.document.set_node_position(p["node_id"], *previous)
            target.properties.clear()
            target.properties.update(deepcopy(previous_properties))
            self.document.mark_modified()

        transaction.record_undo(restore)
        self.document.set_node_position(p["node_id"], *updated)
        node.properties.clear()
        node.properties.update(updated_properties)
        self.document.mark_modified()
        return ApplicationResult.success_result(
            message="SLD node position updated.",
            metadata={"presentation_operation": "set_node_position", "node_id": p["node_id"]},
        )

    def _set_node_presentation(self, command: Command, transaction: Transaction) -> ApplicationResult:
        p = command.payload
        node = self.document.model.get_node(p["node_id"])
        self._require_unlocked_layer(node.layer_id, object_kind="SLD node", object_id=node.node_id)
        original_node = node
        original_node_equipment_id = node.equipment_id
        original_node_identity = {
            key: deepcopy(node.properties.get(key))
            for key in (
                "element_type", "terminal_ids", "terminal_connectivity",
                "projection_source", "lifecycle_state",
            )
        }
        previous = None if node.presentation is None else node.presentation.to_dict()
        previous_properties = deepcopy(node.properties)
        # The inverse is allowed to restore only the exact state installed by
        # this command (or the unchanged pre-state if mutation failed before
        # completion). This prevents stale history from overwriting an
        # out-of-band presentation/property change.
        expected_presentation = previous
        expected_properties = deepcopy(previous_properties)

        def restore() -> None:
            target = self.document.model.get_node_optional(p["node_id"])
            if target is None:
                raise ValueError(
                    f"Cannot undo SLD node presentation edit; node is absent: {p['node_id']!r}."
                )
            target_identity = {
                key: deepcopy(target.properties.get(key))
                for key in original_node_identity
            }
            if (
                target is not original_node
                or target.equipment_id != original_node_equipment_id
                or target_identity != original_node_identity
            ):
                raise ValueError(
                    "Cannot undo SLD node presentation edit; the live node's logical "
                    f"identity changed for {p['node_id']!r}."
                )
            current_presentation = (
                None if target.presentation is None else target.presentation.to_dict()
            )
            if (
                current_presentation != expected_presentation
                or target.properties != expected_properties
            ):
                raise ValueError(
                    "Cannot undo SLD node presentation edit; the live presentation "
                    f"state changed after the command for {p['node_id']!r}."
                )
            if previous is None:
                target.clear_presentation()
            else:
                target.set_presentation(previous)
            target.properties.clear()
            target.properties.update(deepcopy(previous_properties))
            self.document.mark_modified()

        # Register before normalization/mutation so malformed presentation
        # payloads cannot leave a partially changed live node.
        transaction.record_undo(restore)
        node.set_presentation(p["presentation"])
        node.properties["symbol_owner"] = "engineer"
        node.properties.setdefault("presentation_owner", "projection" if node.properties.get("projection_source") else "engineer")
        updated = None if node.presentation is None else node.presentation.to_dict()
        expected_presentation = updated
        expected_properties = deepcopy(node.properties)
        if updated == previous and node.properties == previous_properties:
            # No state changed; the inverse is harmless and idempotent.
            return ApplicationResult.success_result(
                message="SLD node presentation is unchanged.",
                metadata={"presentation_operation": "set_node_presentation", "node_id": p["node_id"]},
            )
        self.document.mark_modified()
        return ApplicationResult.success_result(
            message="SLD node presentation updated.",
            metadata={"presentation_operation": "set_node_presentation", "node_id": p["node_id"]},
        )

    def _add_node(
        self,
        command: Command,
        transaction: Transaction,
        *,
        context: Any = None,
        authoritative_value: Any = None,
    ) -> ApplicationResult:
        p = command.payload
        layer_id = p.get("layer_id", self.document.default_layer_id)
        target_layer = next((layer for layer in self.document.layers if layer.layer_id == layer_id), None)
        if target_layer is None:
            raise ValidationError(
                code="SLD_LAYER_NOT_FOUND",
                message=f"Unknown SLD presentation layer: {layer_id!r}.",
                details={"layer_id": layer_id, "object_kind": "SLD node"},
            )
        if target_layer.locked:
            raise ValidationError(
                code="SLD_LAYER_LOCKED",
                message=f"Cannot add an SLD node to locked SLD layer {layer_id!r}.",
                details={"layer_id": layer_id, "object_kind": "SLD node"},
            )
        equipment_id = p.get("equipment_id")
        authoring = p.get("authoring")
        core_binding = p.get("core_binding")
        if core_binding is not None:
            if not isinstance(core_binding, Mapping):
                raise TypeError("core_binding must be a mapping.")
            binding_value = SLDCoreEquipmentBinding.from_dict(core_binding)
            bound_equipment_id = binding_value.equipment_id
            if equipment_id is not None and str(equipment_id) != bound_equipment_id:
                raise ValueError("legacy equipment_id conflicts with typed Core equipment binding.")
            if binding_value.qualification == "qualified" and authoritative_value is None:
                network = getattr(context, "network", None)
                getter = getattr(network, "get_by_identity", None)
                if not callable(getter):
                    raise ValueError(
                        "Qualified SLD equipment binding requires an Application Core Network context."
                    )
                try:
                    authoritative_value = getter(bound_equipment_id)
                except (KeyError, LookupError) as exc:
                    raise ValueError(
                        "Qualified SLD equipment binding does not resolve to a live Core equipment object."
                    ) from exc
                if authoritative_value is None:
                    raise ValueError(
                        "Qualified SLD equipment binding does not resolve to a live Core equipment object."
                    )
            self._validate_equipment_reference(
                bound_equipment_id,
                authoritative_value=authoritative_value,
            )
            if binding_value.qualification == "qualified":
                if authoritative_value is None:
                    raise ValueError(
                        "Qualified SLD equipment binding requires authoritative Core incarnation evidence."
                    )
                self._require_qualified_binding(binding_value, authoritative_value)
                # The service, not the caller or a restored payload, owns every
                # newly issued binding generation.
                binding_value = SLDCoreEquipmentBinding(
                    equipment_id=bound_equipment_id,
                    incarnation_id=binding_value.incarnation_id,
                    binding_revision=self._next_binding_generation(),
                )
            # Explicit legacy-unqualified bindings stay unqualified even when
            # a current Core object happens to share their logical equipment ID.
            core_binding = binding_value.to_dict()
        elif equipment_id is not None:
            self._validate_equipment_reference(
                str(equipment_id),
                authoritative_value=authoritative_value,
            )
            if authoritative_value is not None:
                incarnation_id = getattr(authoritative_value, "equipment_incarnation_id", None)
                if incarnation_id is None:
                    raise ValueError("New SLD Core binding cannot qualify legacy-unqualified equipment.")
                core_binding = SLDCoreEquipmentBinding(
                    equipment_id=str(equipment_id),
                    incarnation_id=incarnation_id,
                    binding_revision=self._next_binding_generation(),
                ).to_dict()
            else:
                core_binding = SLDCoreEquipmentBinding(
                    equipment_id=str(equipment_id),
                    incarnation_id=None,
                    binding_revision=None,
                    qualification="legacy_unqualified",
                ).to_dict()
        presentation_owner = str(p.get("presentation_owner", "engineer"))
        projection_source = p.get("projection_source")
        if presentation_owner not in {"engineer", "projection"}:
            raise ValueError("presentation_owner must be 'engineer' or 'projection'.")
        if projection_source is not None and presentation_owner != "projection":
            raise ValueError("projection_source requires presentation_owner='projection'.")
        properties = {"presentation_owner": presentation_owner}
        element_type = p.get("element_type")
        if element_type is not None:
            properties["element_type"] = str(element_type)
        if projection_source is not None:
            properties["projection_source"] = str(projection_source)
        if equipment_id is not None:
            properties["lifecycle_state"] = "BOUND"
        presentation_properties = p.get("presentation_properties", {})
        if not isinstance(presentation_properties, Mapping):
            raise TypeError("presentation_properties must be a mapping")
        properties.update(dict(presentation_properties))

        presentation = p.get("presentation")
        presentation_rotation = p.get("presentation_rotation")
        if presentation_rotation is not None:
            if isinstance(presentation_rotation, bool) or not isinstance(presentation_rotation, (int, float)):
                raise TypeError("presentation_rotation must be numeric when provided.")
            if not math.isfinite(float(presentation_rotation)):
                raise ValueError("presentation_rotation must be finite.")
        if presentation is None and equipment_id is not None:
            if self._symbol_presentation_factory is None:
                raise ValueError(
                    f"SLD equipment node {p['node_id']!r} has no symbol presentation "
                    "and no symbol presentation factory is configured."
                )
            if not isinstance(element_type, str) or not element_type.strip():
                raise ValueError(
                    "SLD equipment node creation requires its canonical element_type "
                    "when a default symbol presentation factory is configured."
                )
            presentation = self._symbol_presentation_factory(element_type)
        if presentation is not None and not isinstance(presentation, Mapping):
            raise TypeError(
                f"SLD symbol presentation for node {p['node_id']!r} must be a mapping "
                "accepted by SymbolBase.from_dict()."
            )
        if presentation is not None:
            # Copy the complete renderer-neutral representation without
            # rewriting symbol identity, rotation, geometry, or properties.
            presentation = dict(presentation)
        if presentation_rotation is not None:
            if presentation is None:
                raise ValueError("presentation_rotation requires a canonical symbol presentation.")
            # Draft orientation is a separate authoring field, not a
            # SymbolBase mapping. Apply it only after the canonical symbol
            # identity has been resolved by the configured factory.
            presentation["rotation"] = float(presentation_rotation)

        node_id = p["node_id"]
        # Reject identity collisions before registering compensation. In
        # particular, never let a failed create roll back a pre-existing node.
        if self.document.model.get_node_optional(node_id) is not None:
            raise ValueError(f"SLD node identity collision: {node_id!r}.")

        x = float(p["x"])
        y = float(p["y"])
        created_node = None
        created_node_signature = None

        def node_creation_signature(node: Any) -> tuple[Any, ...]:
            """Snapshot the complete mutable state owned by this creation."""
            node_presentation = (
                None if node.presentation is None else node.presentation.to_dict()
            )
            return (
                node.equipment_id,
                float(node.x),
                float(node.y),
                deepcopy(dict(node.properties)),
                deepcopy(node_presentation),
                node.layer_id,
                None if node.authoring is None else node.authoring.to_dict(),
                None if node.core_binding is None else node.core_binding.to_dict(),
            )

        # Capture the created object and its state after successful insertion.
        # During failed construction, compensate by ID only if the survivor
        # still matches the requested creation signature. During later undo,
        # require both the original object and its unchanged creation state.
        def undo_added_node() -> None:
            current = self.document.model.get_node_optional(node_id)
            if current is None:
                return
            if created_node is not None:
                if current is not created_node:
                    raise ValueError(
                        f"Cannot undo added SLD node; identity is now owned by another object: {node_id!r}."
                    )
                if node_creation_signature(current) != created_node_signature:
                    raise ValueError(
                        f"Cannot undo added SLD node; live state changed after creation: {node_id!r}."
                    )
            else:
                current_presentation = (
                    None if current.presentation is None else current.presentation.to_dict()
                )
                if presentation is None:
                    expected_presentation = None
                else:
                    symbol_id = presentation.get("symbol_id")
                    definition_id = presentation.get("definition_id")
                    if definition_id is None:
                        definition_id = symbol_id
                    expected_presentation = {
                        "symbol_id": symbol_id,
                        "definition_id": definition_id,
                        "representation_id": str(
                            presentation.get("representation_id", "symbol")
                        ).strip(),
                        "scale": float(presentation.get("scale", 1.0)),
                        "rotation": float(presentation.get("rotation", 0.0)),
                        "visible": bool(presentation.get("visible", True)),
                        "properties": dict(presentation.get("properties") or {}),
                    }
                if (
                    current.equipment_id != equipment_id
                    or float(current.x) != x
                    or float(current.y) != y
                    or dict(current.properties) != properties
                    or current_presentation != expected_presentation
                    or current.layer_id != layer_id
                ):
                    raise ValueError(
                        f"Cannot compensate failed SLD node creation; identity collision: {node_id!r}."
                    )
            self.document.model.remove_node(node_id)
            self.document.mark_modified()

        transaction.record_undo(undo_added_node)
        try:
            self.document.model.create_node(
                node_id=node_id,
                equipment_id=equipment_id,
                x=x,
                y=y,
                presentation=presentation,
                properties=properties,
                layer_id=layer_id,
                authoring=authoring,
                core_binding=core_binding,
            )
            created_node = self.document.model.get_node_optional(node_id)
            if created_node is not None:
                created_node_signature = node_creation_signature(created_node)
        except Exception as exc:
            raise ValueError(
                f"Could not create SLD node {node_id!r} with its symbol presentation: {exc}"
            ) from exc
        self.document.mark_modified()
        return ApplicationResult.success_result(
            message="SLD node added.",
            metadata={"presentation_operation": "add_node", "node_id": p["node_id"]},
        )

    def _recommission_equipment_binding(
        self, command: Command, transaction: Transaction, *, context: Any = None
    ) -> ApplicationResult:
        """Explicitly qualify one legacy SLD node against a confirmed live Core incarnation."""
        payload = command.payload
        node_id = payload.get("node_id")
        equipment_id = payload.get("equipment_id")
        expected_binding_data = payload.get("expected_binding")
        expected_incarnation_id = payload.get("expected_incarnation_id")
        confirmation_note = payload.get("confirmation_note")
        if payload.get("engineer_confirmed") is not True:
            raise ValueError("Engineer confirmation is required for SLD equipment recommission.")
        if not isinstance(node_id, str) or not node_id.strip():
            raise ValueError("node_id must be a non-empty string.")
        if not isinstance(equipment_id, str) or not equipment_id.strip():
            raise ValueError("equipment_id must be a non-empty string.")
        if not isinstance(confirmation_note, str) or not confirmation_note.strip():
            raise ValueError("An engineer confirmation note is required.")
        if len(confirmation_note.strip()) > 1000:
            raise ValueError("Engineer confirmation note must not exceed 1000 characters.")
        if not isinstance(expected_binding_data, Mapping):
            raise TypeError("expected_binding must contain the displayed legacy binding snapshot.")
        node = self.document.model.get_node_optional(node_id)
        if node is None:
            raise ValueError(f"Cannot recommission missing SLD node {node_id!r}.")
        if node.equipment_id != equipment_id:
            raise ValueError("Recommission must retain the SLD node's existing logical equipment ID.")
        current_binding = node.core_binding
        if isinstance(current_binding, Mapping):
            current_binding = SLDCoreEquipmentBinding.from_dict(current_binding)
        if current_binding is None:
            current_binding = SLDCoreEquipmentBinding(
                equipment_id=equipment_id, incarnation_id=None,
                binding_revision=None, qualification="legacy_unqualified",
            )
        if not isinstance(current_binding, SLDCoreEquipmentBinding):
            raise TypeError("SLD node Core binding has an unsupported representation.")
        if current_binding.qualification != "legacy_unqualified":
            raise ValueError("Only legacy-unqualified SLD equipment nodes can be recommissioned.")
        expected_binding = SLDCoreEquipmentBinding.from_dict(expected_binding_data)
        if expected_binding.qualification != "legacy_unqualified" or expected_binding.to_dict() != current_binding.to_dict():
            raise ValueError("The reviewed legacy binding changed or is not legacy-unqualified.")
        if expected_binding.equipment_id != equipment_id:
            raise ValueError("The reviewed legacy binding does not match the selected equipment ID.")
        network = getattr(context, "network", None)
        getter = getattr(network, "get_by_identity", None)
        if not callable(getter):
            raise RuntimeError("SLD recommission requires the ApplicationContext Core Network.")
        try:
            core_object = getter(equipment_id)
        except KeyError as exc:
            raise ValueError(f"Cannot recommission {equipment_id!r}: no live Core equipment resolves.") from exc
        if core_object is None:
            raise ValueError(f"Cannot recommission {equipment_id!r}: Core Network returned no object.")
        core_id = getattr(core_object, "id", None)
        incarnation_id = getattr(core_object, "equipment_incarnation_id", None)
        if core_id is None or str(core_id) != equipment_id:
            raise ValueError("Resolved Core object does not match the selected logical equipment ID.")
        if not isinstance(incarnation_id, str):
            raise ValueError("Resolved Core equipment has no qualified incarnation UUID.")
        from uuid import UUID
        try:
            canonical_incarnation_id = str(UUID(incarnation_id))
            canonical_expected_incarnation_id = str(UUID(expected_incarnation_id))
        except (TypeError, ValueError, AttributeError) as exc:
            raise ValueError("The confirmed and live Core incarnation identifiers must be UUIDs.") from exc
        if canonical_incarnation_id != incarnation_id or canonical_expected_incarnation_id != expected_incarnation_id or incarnation_id != expected_incarnation_id:
            raise ValueError("The live Core incarnation changed after engineer confirmation; review again.")
        node_kind = str(node.properties.get("element_type", "")).strip().upper()
        core_kind = str(getattr(core_object, "element_type", "")).strip().upper()
        if not node_kind or not core_kind or node_kind != core_kind:
            raise ValueError("Recommission requires matching explicit SLD and Core equipment types.")
        previous_binding = None if node.core_binding is None else (
            node.core_binding.to_dict() if isinstance(node.core_binding, SLDCoreEquipmentBinding)
            else dict(node.core_binding)
        )
        previous_properties = deepcopy(dict(node.properties))
        original_node = node
        generation = self._next_binding_generation()
        qualified_binding = SLDCoreEquipmentBinding(
            equipment_id=equipment_id, incarnation_id=incarnation_id, binding_revision=generation,
        )
        confirmation_record = {
            "operation": "engineer_confirmed_recommission", "equipment_id": equipment_id,
            "incarnation_id": incarnation_id, "binding_revision": generation,
            "confirmation_note": confirmation_note.strip(), "command_id": str(command.command_id),
        }
        expected_properties = deepcopy(previous_properties)
        expected_properties["identity_recommission"] = confirmation_record
        expected_properties["lifecycle_state"] = "BOUND"
        def restore_legacy_binding() -> None:
            target = self.document.model.get_node_optional(node_id)
            if target is not original_node:
                raise ValueError("Cannot undo SLD recommission: the original node identity changed.")
            raw_binding = target.core_binding
            current = None if raw_binding is None else (
                raw_binding.to_dict() if isinstance(raw_binding, SLDCoreEquipmentBinding)
                else SLDCoreEquipmentBinding.from_dict(raw_binding).to_dict()
            )
            if target.equipment_id != equipment_id or current != qualified_binding.to_dict() or deepcopy(dict(target.properties)) != expected_properties:
                raise ValueError("Cannot undo SLD recommission: node binding or confirmation evidence changed.")
            target.core_binding = None if previous_binding is None else SLDCoreEquipmentBinding.from_dict(previous_binding)
            target.properties.clear()
            target.properties.update(deepcopy(previous_properties))
            self.document.mark_modified()
        transaction.record_undo(restore_legacy_binding)
        node.core_binding = qualified_binding
        node.properties["identity_recommission"] = confirmation_record
        node.properties["lifecycle_state"] = "BOUND"
        self.document.mark_modified()
        return ApplicationResult.success_result(
            message="Legacy SLD equipment binding recommissioned against the confirmed Core incarnation.",
            metadata={"presentation_operation": "recommission_equipment_binding", "node_id": node_id,
                      "equipment_id": equipment_id, "incarnation_id": incarnation_id,
                      "binding_revision": generation},
        )

    @staticmethod
    def _require_qualified_binding(binding: SLDCoreEquipmentBinding, core_object: Any) -> None:
        """Require a typed SLD binding to identify this exact Core incarnation."""
        if binding.qualification != "qualified":
            raise ValueError("Legacy-unqualified SLD bindings cannot authorize Core reconciliation.")
        core_id = getattr(core_object, "id", None)
        incarnation_id = getattr(core_object, "equipment_incarnation_id", None)
        if str(core_id) != binding.equipment_id or incarnation_id != binding.incarnation_id:
            raise ValueError(
                "SLD Core binding does not match the authoritative equipment incarnation."
            )

    def _validate_equipment_reference(
        self,
        equipment_id: str,
        *,
        authoritative_value: Any = None,
    ) -> None:
        """Validate an SLD equipment association at the Application boundary.

        For an in-flight Core mutation, authoritative_value is the
        transaction-visible Core result. ReadModels remain post-commit
        projections and are not used for that binding.
        """
        if authoritative_value is not None:
            authoritative_id = getattr(authoritative_value, "id", None)
            if authoritative_id is None or str(authoritative_id) != equipment_id:
                raise ValueError(
                    f"SLD node equipment reference {equipment_id!r} does not "
                    "match the transaction-visible Core identity."
                )
            return

        if self._application is None:
            raise RuntimeError("SLDService requires an Application to validate equipment references.")
        read_model = self._application.read_network()
        if any(element.object_id == equipment_id for element in read_model.elements):
            return
        protection = self._application.read_protection()
        protection_elements = getattr(protection, "elements", None)
        if protection_elements is None:
            protection_elements = getattr(protection, "relays", ())
        if any(element.object_id == equipment_id for element in protection_elements):
            return
        raise ValueError(
            f"SLD node equipment reference {equipment_id!r} does not resolve to current Application read state."
        )

    @staticmethod
    def has_engineer_presentation_overrides(node: Any) -> bool:
        """Return whether a node contains authored presentation state."""
        properties = getattr(node, "properties", {}) or {}
        if properties.get("position_owner") == "engineer": return True
        if properties.get("symbol_owner") == "engineer": return True
        for key in ("labels_owner", "visual_properties_owner", "manual_geometry_owner", "presentation_fields_owner"):
            if properties.get(key) == "engineer": return True
        overrides = properties.get("engineer_presentation_overrides")
        if isinstance(overrides, Mapping) and bool(overrides): return True
        if properties.get("presentation_owner") == "engineer": return True
        return False

    @staticmethod
    def has_engineer_presentation_overrides_for_connection(connection: Any) -> bool:
        """Return whether a connection contains authored route/presentation state."""
        properties = getattr(connection, "properties", {}) or {}
        if properties.get("route_owner") == "engineer": return True
        route = getattr(connection, "route", None)
        if route is not None and getattr(route, "ownership", None) == "engineer": return True
        for key in ("labels_owner", "visual_properties_owner", "manual_geometry_owner", "presentation_fields_owner"):
            if properties.get(key) == "engineer": return True
        overrides = properties.get("engineer_presentation_overrides")
        if isinstance(overrides, Mapping) and bool(overrides): return True
        if properties.get("presentation_owner") == "engineer": return True
        return False

    @staticmethod
    def _set_node_lifecycle_state(node: Any, state: str) -> None:
        if state not in {"BOUND", "ORPHANED", "REMOVED"}: raise ValueError(f"Unsupported SLD node lifecycle state: {state!r}")
        node.properties["lifecycle_state"] = state

    @staticmethod
    def _set_connection_lifecycle_state(connection: Any, state: str) -> None:
        if state not in {"BOUND", "ORPHANED", "REMOVED"}: raise ValueError(f"Unsupported SLD connection lifecycle state: {state!r}")
        connection.properties["lifecycle_state"] = state
    def reconcile_element_update(
        self,
        *,
        equipment_id: str,
        element_type: str,
        core_object: Any,
        transaction: Transaction,
    ) -> None:
        """Reconcile presentation from the authoritative transaction-visible Core object.

        This is intentionally a service operation, not a second command/history
        mechanism. It is invoked by the Application pre-commit hook inside the
        transaction opened for the originating Core command. The Core object is
        the mutation result; ReadModels are never queried to establish the
        authoritative updated state.
        """
        if not isinstance(equipment_id, str) or not equipment_id:
            raise ValueError("equipment_id must be a non-empty string")
        node = self.document.model.get_node_by_equipment_id_optional(equipment_id)
        if node is None:
            return
        binding = getattr(node, "core_binding", None)
        if not isinstance(binding, SLDCoreEquipmentBinding):
            raise ValueError(
                f"SLD node for {equipment_id!r} has no typed Core incarnation binding; recommission is required."
            )
        self._require_qualified_binding(binding, core_object)
        previous = self._snapshot_node_state(node)
        # Convert the already-mutated Core object into the existing
        # presentation projection shape without querying Application
        # ReadService. The Core object remains the authoritative source.
        from ..read_service import NetworkReadService
        projected = NetworkReadService._to_read_model(element_type, core_object)
        attributes = dict(projected.attributes)
        labels = dict(projected.labels)
        connectivity = tuple(projected.connectivity_refs)

        # Prepare the complete projected property state without mutating the
        # live node. Register the inverse while the canonical node is still
        # untouched so any subsequent presentation failure is compensatable.
        projected_properties = dict(node.properties)
        projected_properties.update({
            "element_type": str(element_type),
            "labels": labels,
            "attributes": attributes,
            "terminal_ids": connectivity,
            "terminal_connectivity": tuple(attributes.get("terminal_connectivity", ())),
            "lifecycle_state": "BOUND",
        })

        original_node = node
        expected_node_equipment_id = equipment_id
        expected_node_layer_id = node.layer_id
        expected_node_authoring = None if node.authoring is None else node.authoring.to_dict()
        expected_node_core_binding = None if node.core_binding is None else node.core_binding.to_dict()
        expected_node_identity = {
            key: deepcopy(projected_properties.get(key))
            for key in (
                "element_type", "terminal_ids", "terminal_connectivity",
                "projection_source", "lifecycle_state",
            )
        }

        def restore_updated_node(snapshot=previous) -> None:
            # Undo must restore the node updated by this reconciliation, not
            # mutate an unrelated object that later reused the same node ID.
            target = self.document.model.get_node_optional(snapshot["node_id"])
            if target is None:
                raise ValueError(
                    "Cannot undo SLD element update; node is absent: "
                    f"{snapshot['node_id']!r}."
                )
            if target is not original_node:
                target_identity = {
                    key: target.properties.get(key)
                    for key in expected_node_identity
                }
                if (
                    target.equipment_id != expected_node_equipment_id
                    or target.layer_id != expected_node_layer_id
                    or (None if target.authoring is None else target.authoring.to_dict()) != expected_node_authoring
                    or (None if target.core_binding is None else target.core_binding.to_dict()) != expected_node_core_binding
                    or target_identity != expected_node_identity
                ):
                    raise ValueError(
                        "Cannot undo SLD element update; a different logical "
                        f"node owns identity {snapshot['node_id']!r}."
                    )
            target.set_position(float(snapshot.get("x", 0.0)), float(snapshot.get("y", 0.0)))
            if snapshot.get("presentation") is None:
                target.clear_presentation()
            else:
                target.set_presentation(snapshot["presentation"])
            target.properties.clear()
            target.properties.update(deepcopy(dict(snapshot.get("properties", {}))))
            target.equipment_id = snapshot.get("equipment_id")
            target.layer_id = snapshot.get("layer_id", self.document.default_layer_id)
            target.authoring = (
                None if snapshot.get("authoring") is None
                else SLDEquipmentAuthoring.from_dict(snapshot["authoring"])
            )
            target.core_binding = (
                None if snapshot.get("core_binding") is None
                else SLDCoreEquipmentBinding.from_dict(snapshot["core_binding"])
            )
            self.document.mark_modified()

        transaction.record_undo(restore_updated_node)

        # All live-node mutations follow inverse registration. Keep the
        # canonical node object/identity and preserve fields not owned by this
        # projection update.
        node.properties.clear()
        node.properties.update(projected_properties)
        node.equipment_id = equipment_id
        self.document.mark_modified()

    @staticmethod
    def _insertion_geometry_point(value: Any, *, field: str) -> tuple[float, float]:
        if not isinstance(value, (tuple, list)) or len(value) != 2:
            raise ValueError(f"{field} must contain exactly two coordinates.")
        coordinates = []
        for coordinate in value:
            if isinstance(coordinate, bool) or not isinstance(coordinate, (int, float)):
                raise ValueError(f"{field} coordinates must be numeric.")
            numeric = float(coordinate)
            if not math.isfinite(numeric):
                raise ValueError(f"{field} coordinates must be finite.")
            coordinates.append(numeric)
        return (coordinates[0], coordinates[1])

    @classmethod
    def _validate_insertion_geometry(
        cls,
        *,
        connection_id: str,
        old_connection: Any,
        source_node: Any,
        target_node: Any,
        insertion_position: tuple[float, float] | list[float],
        segment_index: int,
        route_geometry: Mapping[str, Any] | None = None,
    ) -> tuple[float, float]:
        """Validate insertion geometry against exactly the selected SLD segment.

        The SLD document is authoritative for presentation route geometry.
        Core topology geometry is intentionally not consulted here.
        """
        if str(old_connection.properties.get("connection_kind", "")).upper() != "SIMPLE_WIRE":
            raise ValidationError(
                code="INVALID_INSERTION_CONNECTION",
                message="Electrical insertion requires a Simple Wire SLD connection.",
                details={"connection_id": str(connection_id), "reason": "not_simple_wire"},
            )

        if not isinstance(segment_index, int) or isinstance(segment_index, bool):
            raise ValidationError(
                code="INVALID_INSERTION_POSITION",
                message="Insertion segment index must be an integer.",
                details={"connection_id": str(connection_id), "segment_index": segment_index, "reason": "invalid_segment_index_type"},
            )

        if not isinstance(insertion_position, (tuple, list)) or len(insertion_position) != 2:
            raise ValidationError(
                code="INVALID_INSERTION_POSITION",
                message="Insertion position must contain exactly two coordinates.",
                details={
                    "connection_id": str(connection_id),
                    "segment_index": int(segment_index),
                    "supplied_position": insertion_position,
                    "reason": "invalid_coordinate_count",
                },
            )

        try:
            px, py = float(insertion_position[0]), float(insertion_position[1])
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValidationError(
                code="INVALID_INSERTION_POSITION",
                message="Insertion position coordinates must be numeric.",
                details={
                    "connection_id": str(connection_id),
                    "segment_index": int(segment_index),
                    "supplied_position": tuple(insertion_position),
                    "reason": "non_numeric_coordinate",
                },
            ) from exc

        if not math.isfinite(px) or not math.isfinite(py):
            raise ValidationError(
                code="INVALID_INSERTION_POSITION",
                message="Insertion position coordinates must be finite.",
                details={
                    "connection_id": str(connection_id),
                    "segment_index": int(segment_index),
                    "supplied_position": (px, py),
                    "reason": "non_finite_coordinate",
                },
            )

        try:
            if route_geometry is None:
                source = (float(source_node.x), float(source_node.y))
                target = (float(target_node.x), float(target_node.y))
                route_points = tuple(
                    (float(point[0]), float(point[1]))
                    for point in old_connection.route.points
                )
            else:
                source = cls._insertion_geometry_point(
                    route_geometry.get("source"), field="route_geometry.source"
                )
                target = cls._insertion_geometry_point(
                    route_geometry.get("target"), field="route_geometry.target"
                )
                raw_points = route_geometry.get("points")
                if not isinstance(raw_points, (tuple, list)):
                    raise ValueError("route_geometry.points must be a sequence.")
                route_points = tuple(
                    cls._insertion_geometry_point(point, field=f"route_geometry.points[{index}]")
                    for index, point in enumerate(raw_points)
                )
        except (AttributeError, TypeError, ValueError, IndexError, OverflowError) as exc:
            raise ValidationError(
                code="INVALID_INSERTION_POSITION",
                message="The selected SLD connection has invalid route geometry.",
                details={
                    "connection_id": str(connection_id),
                    "segment_index": int(segment_index),
                    "supplied_position": (px, py),
                    "reason": "invalid_route_geometry",
                },
            ) from exc

        polyline = (source, *route_points, target)
        segment_count = len(polyline) - 1
        if segment_index < 0 or segment_index >= segment_count:
            raise ValidationError(
                code="INVALID_INSERTION_POSITION",
                message=(
                    f"Insertion segment index {segment_index} is outside the "
                    f"route range for connection {connection_id}."
                ),
                details={
                    "connection_id": str(connection_id),
                    "segment_index": int(segment_index),
                    "segment_count": segment_count,
                    "supplied_position": (px, py),
                    "reason": "segment_index_out_of_range",
                },
            )

        ax, ay = polyline[segment_index]
        bx, by = polyline[segment_index + 1]
        if not all(math.isfinite(value) for value in (ax, ay, bx, by)):
            raise ValidationError(
                code="INVALID_INSERTION_POSITION",
                message="The selected SLD route segment contains non-finite coordinates.",
                details={
                    "connection_id": str(connection_id),
                    "segment_index": int(segment_index),
                    "supplied_position": (px, py),
                    "reason": "non_finite_segment",
                },
            )

        dx, dy = bx - ax, by - ay
        length_sq = dx * dx + dy * dy
        if length_sq == 0.0:
            raise ValidationError(
                code="INVALID_INSERTION_POSITION",
                message="The selected SLD route segment has zero length and cannot accept equipment insertion.",
                details={
                    "connection_id": str(connection_id),
                    "segment_index": int(segment_index),
                    "supplied_position": (px, py),
                    "reason": "degenerate_route_segment",
                },
            )
        projection = ((px - ax) * dx + (py - ay) * dy) / length_sq
        projection = max(0.0, min(1.0, projection))
        closest_x = ax + projection * dx
        closest_y = ay + projection * dy
        closest_dx = px - closest_x
        closest_dy = py - closest_y
        distance_sq = closest_dx * closest_dx + closest_dy * closest_dy

        if not math.isfinite(distance_sq) or distance_sq > cls.INSERTION_POSITION_TOLERANCE_SQ:
            raise ValidationError(
                code="INVALID_INSERTION_POSITION",
                message=(
                    f"Insertion position is not on selected SLD route segment "
                    f"{segment_index} within the allowed tolerance."
                ),
                details={
                    "connection_id": str(connection_id),
                    "segment_index": int(segment_index),
                    "supplied_position": (px, py),
                    "distance_squared": float(distance_sq),
                    "tolerance": float(cls.INSERTION_POSITION_TOLERANCE),
                    "tolerance_squared": float(cls.INSERTION_POSITION_TOLERANCE_SQ),
                    "reason": "position_outside_selected_segment",
                },
            )

        # Persist the canonical point on the selected segment, not the raw
        # pointer coordinate. The tolerance permits a near-segment gesture,
        # but must not move the inserted equipment off the conductor route.
        return (closest_x, closest_y)

    def _validate_endpoint_geometry_snapshot(
        self,
        *,
        connection_id: str,
        presentation_id: str,
        route_geometry: Mapping[str, Any],
        source_node: Any,
        target_node: Any,
        source_endpoint: Any,
        target_endpoint: Any,
    ) -> None:
        """Reject a captured wire whose live terminal anchors have moved."""
        try:
            current_source = self._endpoint_anchor_resolver(source_node, source_endpoint)
            current_target = self._endpoint_anchor_resolver(target_node, target_endpoint)
            captured_source = self._insertion_geometry_point(
                route_geometry.get("source"), field="route_geometry.source"
            )
            captured_target = self._insertion_geometry_point(
                route_geometry.get("target"), field="route_geometry.target"
            )
            resolved_source = self._insertion_geometry_point(
                current_source, field="current_source_anchor"
            )
            resolved_target = self._insertion_geometry_point(
                current_target, field="current_target_anchor"
            )
        except (AttributeError, KeyError, TypeError, ValueError, IndexError, OverflowError) as exc:
            raise ValidationError(
                code="INSERTION_ENDPOINT_GEOMETRY_STALE",
                message="Current SLD endpoint geometry could not be resolved; select the wire again.",
                details={
                    "connection_id": str(connection_id),
                    "presentation_id": str(presentation_id),
                    "reason": "current_endpoint_anchor_unavailable",
                },
            ) from exc

        tolerance = 1e-6
        if any(
            not math.isclose(captured, current, rel_tol=0.0, abs_tol=tolerance)
            for captured, current in zip(
                (*captured_source, *captured_target),
                (*resolved_source, *resolved_target),
            )
        ):
            raise ValidationError(
                code="INSERTION_ENDPOINT_GEOMETRY_STALE",
                message=(
                    "An SLD endpoint moved or changed transform after the insertion target "
                    "was captured; resolve the wire again before inserting equipment."
                ),
                details={
                    "connection_id": str(connection_id),
                    "presentation_id": str(presentation_id),
                    "captured_source": captured_source,
                    "current_source": resolved_source,
                    "captured_target": captured_target,
                    "current_target": resolved_target,
                },
            )

    @classmethod
    def _validate_insertion_route_snapshot(
        cls,
        *,
        connection_id: str,
        presentation_id: str,
        route_geometry: Mapping[str, Any],
        route: Mapping[str, Any],
    ) -> None:
        """Reject insertion snapshots whose authored route bends have changed."""
        raw_snapshot_points = route_geometry.get("points")
        raw_current_points = route.get("points")
        if not isinstance(raw_snapshot_points, (tuple, list)) or not isinstance(
            raw_current_points, (tuple, list)
        ):
            raise ValidationError(
                code="INSERTION_ROUTE_GEOMETRY_STALE",
                message="Insertion route snapshot cannot be reconciled with the persisted SLD route.",
                details={
                    "connection_id": str(connection_id),
                    "presentation_id": str(presentation_id),
                    "reason": "route_points_unavailable",
                },
            )
        try:
            snapshot_points = tuple(
                cls._insertion_geometry_point(
                    point, field=f"route_geometry.points[{index}]"
                )
                for index, point in enumerate(raw_snapshot_points)
            )
            current_points = tuple(
                cls._insertion_geometry_point(
                    point, field=f"persisted_route.points[{index}]"
                )
                for index, point in enumerate(raw_current_points)
            )
        except (TypeError, ValueError, IndexError, OverflowError) as exc:
            raise ValidationError(
                code="INSERTION_ROUTE_GEOMETRY_STALE",
                message="Insertion route snapshot contains invalid or unreconcilable bend geometry.",
                details={
                    "connection_id": str(connection_id),
                    "presentation_id": str(presentation_id),
                    "reason": "invalid_route_points",
                },
            ) from exc

        if snapshot_points != current_points:
            raise ValidationError(
                code="INSERTION_ROUTE_GEOMETRY_STALE",
                message=(
                    "The SLD route changed after the insertion target was captured; "
                    "resolve the wire again before inserting equipment."
                ),
                details={
                    "connection_id": str(connection_id),
                    "presentation_id": str(presentation_id),
                    "reason": "route_points_changed",
                    "snapshot_point_count": len(snapshot_points),
                    "current_point_count": len(current_points),
                },
            )

        snapshot_routing_mode = route_geometry.get("routing_mode")
        current_routing_mode = route.get("routing_mode")
        if snapshot_routing_mode != current_routing_mode:
            raise ValidationError(
                code="INSERTION_ROUTE_GEOMETRY_STALE",
                message="The SLD routing mode changed after the insertion target was captured.",
                details={
                    "connection_id": str(connection_id),
                    "presentation_id": str(presentation_id),
                    "reason": "routing_mode_changed",
                    "snapshot_routing_mode": snapshot_routing_mode,
                    "current_routing_mode": current_routing_mode,
                },
            )

        snapshot_ownership = route_geometry.get("route_ownership")
        current_ownership = route.get("ownership")
        if snapshot_ownership != current_ownership:
            raise ValidationError(
                code="INSERTION_ROUTE_GEOMETRY_STALE",
                message="The SLD route ownership changed after the insertion target was captured.",
                details={
                    "connection_id": str(connection_id),
                    "presentation_id": str(presentation_id),
                    "reason": "route_ownership_changed",
                    "snapshot_ownership": snapshot_ownership,
                    "current_ownership": current_ownership,
                },
            )

    @classmethod
    def _resolve_insertion_terminal_anchors(
        cls,
        *,
        equipment_id: str,
        input_role: str,
        output_role: str,
        terminal_anchors: Mapping[str, Any] | None,
        position: tuple[float, float],
        orientation: float,
        presentation: Mapping[str, Any] | None,
    ) -> tuple[tuple[float, float], tuple[float, float]]:
        """Resolve both series terminals; never silently connect to symbol centre."""
        if not input_role or not output_role or input_role == output_role:
            raise ValidationError(
                code="INSERTION_TERMINAL_MAPPING_INVALID",
                message="Series insertion requires two distinct, named terminal roles.",
                details={"equipment_id": str(equipment_id), "input_role": input_role, "output_role": output_role},
            )
        if not isinstance(terminal_anchors, Mapping):
            terminal_anchors = {}
        missing = tuple(role for role in (input_role, output_role) if role not in terminal_anchors)
        if missing:
            raise ValidationError(
                code="INSERTION_TERMINAL_ANCHOR_UNAVAILABLE",
                message="The inserted symbol does not expose both required electrical terminal anchors.",
                details={"equipment_id": str(equipment_id), "missing_terminal_roles": missing},
            )

        resolved: list[tuple[float, float]] = []
        for role in (input_role, output_role):
            try:
                local = cls._insertion_geometry_point(
                    terminal_anchors[role],
                    field=f"terminal_anchors[{role!r}]",
                )
                if presentation is None:
                    anchor = transform_local_anchor(position, local, rotation_deg=float(orientation))
                else:
                    anchor = transform_presentation_anchor(position, local, presentation)
                resolved.append(cls._insertion_geometry_point(
                    anchor, field=f"transformed_terminal_anchor[{role!r}]"
                ))
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValidationError(
                    code="INSERTION_TERMINAL_ANCHOR_UNAVAILABLE",
                    message=f"Terminal anchor {role!r} is not finite, valid geometry: {exc}",
                    details={"equipment_id": str(equipment_id), "terminal_role": role},
                ) from exc
        if resolved[0] == resolved[1]:
            raise ValidationError(
                code="INSERTION_TERMINAL_ANCHORS_NOT_DISTINCT",
                message="The inserted equipment input and output terminal anchors resolve to the same point.",
                details={"equipment_id": str(equipment_id), "input_role": input_role, "output_role": output_role},
            )
        return resolved[0], resolved[1]

    @staticmethod
    def _validate_insertion_replacement_ids(
        connection_id: str,
        replacement_connection_ids: tuple[str, str],
    ) -> tuple[str, str]:
        """Reject ambiguous replacement identities before any SLD mutation."""
        if not isinstance(connection_id, str) or not connection_id.strip():
            raise ValidationError(
                code="INVALID_INSERTION_CONNECTION",
                message="Insertion requires a non-empty source Core connection identity.",
                details={"reason": "invalid_source_connection_id"},
            )
        source_id = connection_id.strip()
        if (
            not isinstance(replacement_connection_ids, (tuple, list))
            or len(replacement_connection_ids) != 2
        ):
            raise ValidationError(
                code="INVALID_INSERTION_REPLACEMENT_IDENTITIES",
                message="Insertion requires exactly two replacement Core connection identities.",
                details={"connection_id": connection_id},
            )
        normalized: list[str] = []
        for value in replacement_connection_ids:
            if not isinstance(value, str) or not value.strip():
                raise ValidationError(
                    code="INVALID_INSERTION_REPLACEMENT_IDENTITIES",
                    message="Replacement connection identities must be non-empty strings.",
                    details={"connection_id": connection_id},
                )
            normalized.append(value.strip())
        first_id, second_id = normalized
        if first_id == second_id:
            raise ValidationError(
                code="INVALID_INSERTION_REPLACEMENT_IDENTITIES",
                message="The two replacement connections must have distinct identities.",
                details={"connection_id": source_id, "replacement_connection_id": first_id},
            )
        if source_id in normalized:
            raise ValidationError(
                code="INVALID_INSERTION_REPLACEMENT_IDENTITIES",
                message="A replacement connection cannot reuse the source connection identity.",
                details={"connection_id": connection_id},
            )
        return first_id, second_id

    @staticmethod
    def _split_insertion_route(
        *,
        polyline: list[tuple[float, float]],
        segment_index: int,
        input_anchor: tuple[float, float],
        output_anchor: tuple[float, float],
    ) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
        """Split the selected wire segment at the inserted equipment terminals.

        The equipment centre is a placement coordinate, not a conductor bend.
        Each replacement route must terminate/start at the actual terminal
        anchor so neither conductor is routed through the symbol centre.
        """
        if not isinstance(polyline, list) or len(polyline) < 2:
            raise ValueError("Insertion route requires at least two endpoint coordinates.")
        if (
            isinstance(segment_index, bool)
            or not isinstance(segment_index, int)
            or segment_index < 0
            or segment_index >= len(polyline) - 1
        ):
            raise ValueError("Insertion segment index is outside the captured route.")
        first = [*polyline[: segment_index + 1], input_anchor]
        second = [output_anchor, *polyline[segment_index + 1 :]]
        return first, second

    @staticmethod
    def _resolve_insertion_lineage(
        properties: Mapping[str, Any],
        connection_id: str,
    ) -> tuple[str, tuple[str, ...], int]:
        """Resolve deterministic root-to-parent insertion ancestry for one wire."""
        raw_lineage = properties.get("insertion_lineage")
        if raw_lineage is None:
            lineage: list[str] = []
        elif (
            isinstance(raw_lineage, (tuple, list))
            and all(isinstance(item, str) and item.strip() for item in raw_lineage)
            and len({item.strip() for item in raw_lineage}) == len(raw_lineage)
        ):
            lineage = [item.strip() for item in raw_lineage]
        else:
            raise ValidationError(
                code="INSERTION_LINEAGE_INVALID",
                message="The selected SLD connection has malformed insertion ancestry.",
                details={"connection_id": str(connection_id)},
            )
        if lineage:
            stored_depth = properties.get("insertion_depth")
            if stored_depth is not None and (
                isinstance(stored_depth, bool)
                or not isinstance(stored_depth, int)
                or stored_depth != len(lineage)
            ):
                raise ValidationError(
                    code="INSERTION_LINEAGE_INVALID",
                    message="The selected SLD connection's insertion depth disagrees with its ancestry.",
                    details={
                        "connection_id": str(connection_id),
                        "stored_depth": stored_depth,
                        "lineage_depth": len(lineage),
                    },
                )
            stored_parent = properties.get("insertion_parent_connection_id")
            if stored_parent is not None and (
                not isinstance(stored_parent, str)
                or not stored_parent.strip()
                or stored_parent.strip() != lineage[-1]
            ):
                raise ValidationError(
                    code="INSERTION_LINEAGE_INVALID",
                    message="The selected SLD connection's immediate parent disagrees with its ancestry.",
                    details={
                        "connection_id": str(connection_id),
                        "stored_parent_connection_id": stored_parent,
                        "lineage_parent_connection_id": lineage[-1],
                    },
                )
        inherited_root = properties.get("insertion_root_connection_id")
        if inherited_root is not None and (
            not isinstance(inherited_root, str) or not inherited_root.strip()
        ):
            raise ValidationError(
                code="INSERTION_LINEAGE_INVALID",
                message="The selected SLD connection has an invalid insertion root identity.",
                details={"connection_id": str(connection_id)},
            )
        root = (
            inherited_root.strip()
            if isinstance(inherited_root, str)
            else (
                lineage[0]
                if lineage
                else str(properties.get("insertion_parent_connection_id") or connection_id)
            )
        )
        if lineage and lineage[0] != root:
            raise ValidationError(
                code="INSERTION_LINEAGE_INVALID",
                message="The selected SLD connection's insertion root disagrees with its ancestry.",
                details={"connection_id": str(connection_id)},
            )
        if not lineage:
            lineage.append(root)
        if lineage[-1] != str(connection_id):
            lineage.append(str(connection_id))
        return root, tuple(lineage), len(lineage)

    def reconcile_insertion(
        self,
        *,
        connection_id: str,
        equipment_id: str,
        equipment_type: str,
        insertion_position: tuple[float, float],
        orientation: float,
        segment_index: int,
        input_endpoint: Mapping[str, Any],
        output_endpoint: Mapping[str, Any],
        replacement_connection_ids: tuple[str, str],
        transaction: Transaction,
        terminal_anchors: Mapping[str, tuple[float, float]] | None = None,
        route_geometry: Mapping[str, Any] | None = None,
        endpoint_a: Mapping[str, Any] | None = None,
        endpoint_b: Mapping[str, Any] | None = None,
        source_revision: int,
    ) -> None:
        """Atomically replace one persistent SLD wire with an inserted node and two wires.

        The operation mutates only the persistent SLD presentation companion
        inside the originating Application transaction. The old connection
        snapshot is retained exactly for undo.
        """
        first_core_id, second_core_id = self._validate_insertion_replacement_ids(
            connection_id, replacement_connection_ids
        )
        old_id = self.presentation_connection_id(connection_id)
        old_connection = self.document.model.get_connection_optional(old_id)
        if old_connection is None:
            candidates = tuple(
                item
                for item in self.document.model.connections
                if str(item.properties.get("core_connection_id", "")) == str(connection_id)
            )
            if len(candidates) == 1:
                old_connection = candidates[0]
                old_id = old_connection.connection_id
            elif len(candidates) > 1:
                raise ValueError(
                    f"Multiple persistent SLD companions exist for Core connection {connection_id!r}."
                )
            else:
                raise ValidationError(
                    code="INVALID_INSERTION_CONNECTION",
                    message=(
                        f"No persistent SLD connection companion exists for "
                        f"Core connection {connection_id!r}."
                    ),
                    details={
                        "connection_id": str(connection_id),
                        "reason": "sld_connection_not_found",
                    },
                )

        first_id = self.presentation_connection_id(first_core_id)
        second_id = self.presentation_connection_id(second_core_id)
        existing_node = self.document.model.get_node_by_equipment_id_optional(equipment_id)
        node_id = str(existing_node.node_id) if existing_node is not None else f"sld-core-{equipment_id}"
        if existing_node is not None:
            attached = tuple(
                item for item in self.document.model.connections
                if item.source_node_id == existing_node.node_id or item.target_node_id == existing_node.node_id
            )
            if attached:
                raise ValueError(
                    f"Existing equipment SLD node {node_id!r} already has persistent connection companions."
                )
        elif self.document.model.get_node_optional(node_id) is not None:
            raise ValueError(f"SLD node {node_id!r} already exists.")
        if self.document.model.get_connection_optional(first_id) is not None:
            raise ValueError(f"SLD connection {first_id!r} already exists.")
        if self.document.model.get_connection_optional(second_id) is not None:
            raise ValueError(f"SLD connection {second_id!r} already exists.")

        if str(old_connection.properties.get("connection_kind", "")).upper() != "SIMPLE_WIRE":
            raise ValueError("Electrical insertion requires a Simple Wire SLD companion.")
        snapshot = self._snapshot_connection_state(old_connection)
        route = old_connection.route.to_dict()
        if not isinstance(route_geometry, Mapping):
            raise ValidationError(
                code="INSERTION_ROUTE_GEOMETRY_MISSING",
                message="Insertion requires the exact realized SLD route geometry snapshot.",
                details={"connection_id": str(connection_id), "presentation_id": str(old_id)},
            )
        if (
            str(route_geometry.get("presentation_id", "")) != str(old_id)
            or str(route_geometry.get("core_connection_id", "")) != str(connection_id)
            or str(old_connection.properties.get("core_connection_id", "")) != str(connection_id)
        ):
            raise ValidationError(
                code="INSERTION_ROUTE_GEOMETRY_IDENTITY_MISMATCH",
                message="Insertion route geometry is stale or belongs to another connection.",
                details={"connection_id": str(connection_id), "presentation_id": str(old_id)},
            )
        expected_source_endpoint = (
            old_connection.source_endpoint.to_dict()
            if old_connection.source_endpoint is not None
            else None
        )
        expected_target_endpoint = (
            old_connection.target_endpoint.to_dict()
            if old_connection.target_endpoint is not None
            else None
        )
        if (
            expected_source_endpoint is None
            or expected_target_endpoint is None
            or route_geometry.get("source_endpoint") != expected_source_endpoint
            or route_geometry.get("target_endpoint") != expected_target_endpoint
            or route_geometry.get("route_ownership") != route.get("ownership")
        ):
            raise ValidationError(
                code="INSERTION_ROUTE_GEOMETRY_STALE",
                message="Insertion route geometry no longer matches the active SLD endpoint or ownership contract.",
                details={"connection_id": str(connection_id), "presentation_id": str(old_id)},
            )

        self._validate_insertion_route_snapshot(
            connection_id=str(connection_id),
            presentation_id=str(old_id),
            route_geometry=route_geometry,
            route=route,
        )

        node_snapshot = self._snapshot_node_state(existing_node) if existing_node is not None else None
        previous_document_modified = bool(getattr(self.document, "modified", False))
        source_node = self.document.model.get_node(old_connection.source_node_id)
        target_node = self.document.model.get_node(old_connection.target_node_id)
        # Endpoint geometry validation is mandatory for inline insertion.
        # A missing resolver must fail closed in _validate_endpoint_geometry_snapshot;
        # it must never silently disable the stale-anchor guard in an alternate
        # Application composition or test harness.
        self._validate_endpoint_geometry_snapshot(
            connection_id=str(connection_id),
            presentation_id=str(old_id),
            route_geometry=route_geometry,
            source_node=source_node,
            target_node=target_node,
            source_endpoint=old_connection.source_endpoint,
            target_endpoint=old_connection.target_endpoint,
        )
        position = self._validate_insertion_geometry(
            connection_id=connection_id,
            old_connection=old_connection,
            source_node=source_node,
            target_node=target_node,
            insertion_position=insertion_position,
            segment_index=segment_index,
            route_geometry=route_geometry,
        )

        # Capture ownership/provenance before replacing the persistent
        # connection. These values belong to the authored SLD presentation and
        # must not be inferred from the insertion command itself.
        original_route_ownership = str(route.get("ownership", "auto")).lower()
        original_route_owner = old_connection.properties.get("route_owner")
        original_presentation_owner = old_connection.properties.get("presentation_owner")
        original_projection_source = old_connection.properties.get("projection_source")
        if original_presentation_owner not in (None, "engineer", "projection"):
            raise ValueError("SLD connection presentation ownership is unknown; insertion is rejected.")
        polyline = [
            self._insertion_geometry_point(route_geometry["source"], field="route_geometry.source"),
            *tuple(
                self._insertion_geometry_point(point, field=f"route_geometry.points[{index}]")
                for index, point in enumerate(route_geometry["points"])
            ),
            self._insertion_geometry_point(route_geometry["target"], field="route_geometry.target"),
        ]
        if segment_index < 0 or segment_index >= len(polyline) - 1:
            raise ValueError(
                f"Invalid insertion route segment index {segment_index} for connection {connection_id!r}."
            )
        input_role = str(input_endpoint.get("terminal_role") or "")
        output_role = str(output_endpoint.get("terminal_role") or "")

        # The terminal anchors and the rendered symbol must share one
        # persisted transform. Preserve an existing symbol's scale/mirroring,
        # apply the insertion's explicit orientation, and materialize the
        # canonical default presentation for newly inserted equipment.
        if existing_node is not None and existing_node.presentation is not None:
            presentation = existing_node.presentation.to_dict()
        else:
            presentation = None
        if presentation is None and self._symbol_presentation_factory is not None:
            presentation = dict(self._symbol_presentation_factory(equipment_type))
        elif presentation is not None:
            presentation = dict(presentation)
        if presentation is not None:
            presentation["rotation"] = float(orientation)
        elif float(orientation) != 0.0:
            raise ValidationError(
                code="INSERTION_SYMBOL_PRESENTATION_UNAVAILABLE",
                message="A persisted symbol presentation is required to apply non-zero insertion orientation.",
                details={"equipment_id": str(equipment_id), "orientation": float(orientation)},
            )

        input_anchor, output_anchor = self._resolve_insertion_terminal_anchors(
            equipment_id=str(equipment_id),
            input_role=input_role,
            output_role=output_role,
            terminal_anchors=terminal_anchors,
            position=position,
            orientation=float(orientation),
            presentation=presentation,
        )
        first_polyline, second_polyline = self._split_insertion_route(
            polyline=polyline,
            segment_index=segment_index,
            input_anchor=input_anchor,
            output_anchor=output_anchor,
        )

        def normalize_route(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
            normalized: list[tuple[float, float]] = []
            for point in points:
                value = (float(point[0]), float(point[1]))
                if normalized and value == normalized[-1]:
                    continue
                normalized.append(value)
            if str(route.get("ownership", "auto")).lower() != "engineer":
                compact: list[tuple[float, float]] = []
                for point in normalized:
                    if len(compact) >= 2:
                        ax, ay = compact[-2]
                        bx, by = compact[-1]
                        cx, cy = point
                        if abs((bx - ax) * (cy - by) - (by - ay) * (cx - bx)) <= 1e-9:
                            compact[-1] = point
                            continue
                    compact.append(point)
                normalized = compact
            return normalized

        def route_for(points: list[tuple[float, float]]) -> dict[str, Any]:
            normalized = normalize_route(points)
            return {
                "routing_mode": route["routing_mode"],
                "ownership": route["ownership"],
                "points": [list(point) for point in normalized[1:-1]],
            }

        def presentation_endpoint(reference: Mapping[str, Any]) -> dict[str, str]:
            kind = str(reference.get("kind", "")).lower()
            if kind == "terminal":
                if str(reference.get("object_id")) != str(equipment_id):
                    raise ValueError("Insertion terminal endpoint belongs to a different equipment identity.")
                return {
                    "kind": "equipment",
                    "node_id": node_id,
                    "equipment_id": str(equipment_id),
                    "terminal_role": str(reference["terminal_role"]),
                }
            raise ValueError("Inserted equipment Simple Wire endpoints must be terminal references.")

        input_presentation_endpoint = presentation_endpoint(input_endpoint)
        output_presentation_endpoint = presentation_endpoint(output_endpoint)

        def core_endpoint_payload(
            value: Mapping[str, Any] | None,
            *,
            fallback: Any | None = None,
        ) -> dict[str, Any]:
            raw = dict(value or {})
            kind = str(raw.get("kind", "")).lower()
            if not kind and fallback is not None:
                kind = "terminal" if fallback.kind.value == "equipment" else "bus"
                if kind == "terminal":
                    raw = {
                        "kind": kind,
                        "object_id": fallback.equipment_id,
                        "terminal_role": fallback.terminal_role,
                    }
                else:
                    raw = {
                        "kind": kind,
                        "object_id": fallback.bus_id,
                        "attachment_id": fallback.attachment_id,
                    }
            if kind == "terminal":
                equipment_id_value = str(raw.get("object_id") or raw.get("equipment_id") or "").strip()
                role = str(raw.get("terminal_role") or raw.get("semantic_role") or "").strip()
                if not equipment_id_value or not role:
                    raise ValidationError(
                        code="INSERTION_TYPED_ENDPOINT_INVALID",
                        message="A replacement Simple Wire requires a complete Core equipment-terminal identity.",
                        details={"endpoint": raw},
                    )
                if equipment_id_value == str(equipment_id):
                    resolved_node_id = node_id
                elif fallback is not None and (
                    fallback.kind.value == "equipment"
                    and str(fallback.equipment_id) == equipment_id_value
                    and str(fallback.terminal_role) == role
                ):
                    resolved_node_id = str(fallback.node_id)
                else:
                    resolved_node = self.document.model.get_node_by_equipment_id_optional(equipment_id_value)
                    if resolved_node is None:
                        raise ValidationError(
                            code="INSERTION_TYPED_ENDPOINT_NODE_MISSING",
                            message="The SLD node for a replacement connection terminal cannot be resolved.",
                            details={"equipment_id": equipment_id_value, "terminal_role": role},
                        )
                    resolved_node_id = str(resolved_node.node_id)
                return {
                    "kind": "core_terminal",
                    "node_id": resolved_node_id,
                    "equipment_id": equipment_id_value,
                    "semantic_role": role,
                }
            if kind == "bus":
                bus_id_value = str(raw.get("object_id") or raw.get("bus_id") or "").strip()
                attachment_id_value = str(raw.get("attachment_id") or "").strip()
                if not bus_id_value or not attachment_id_value:
                    raise ValidationError(
                        code="INSERTION_TYPED_BUS_ENDPOINT_INVALID",
                        message="A replacement Simple Wire Bus endpoint requires bus and attachment identities.",
                        details={"endpoint": raw},
                    )
                if fallback is not None and (
                    fallback.kind.value == "bus"
                    and str(fallback.bus_id) == bus_id_value
                    and str(fallback.attachment_id) == attachment_id_value
                ):
                    resolved_node_id = str(fallback.node_id)
                    terminal_point_id = fallback.terminal_point_id
                else:
                    resolved_node = self.document.model.get_node_by_equipment_id_optional(bus_id_value)
                    if resolved_node is None:
                        raise ValidationError(
                            code="INSERTION_TYPED_BUS_NODE_MISSING",
                            message="The SLD node for a replacement connection Bus attachment cannot be resolved.",
                            details={"bus_id": bus_id_value, "attachment_id": attachment_id_value},
                        )
                    resolved_node_id = str(resolved_node.node_id)
                    terminal_point_id = None
                payload = {
                    "kind": "bus_attachment",
                    "node_id": resolved_node_id,
                    "bus_id": bus_id_value,
                    "attachment_id": attachment_id_value,
                }
                if terminal_point_id:
                    payload["terminal_point_id"] = str(terminal_point_id)
                return payload
            raise ValidationError(
                code="INSERTION_TYPED_ENDPOINT_KIND_UNSUPPORTED",
                message="Only Core terminal and Bus attachment endpoints can be used for electrical insertion.",
                details={"endpoint": raw},
            )

        def require_core_presentation_match(
            value: Mapping[str, Any] | None,
            presentation_endpoint: Any | None,
            *,
            field_name: str,
        ) -> None:
            if presentation_endpoint is None or value is None:
                raise ValidationError(
                    code="INSERTION_ENDPOINT_MAPPING_MISSING",
                    message="Core insertion endpoints must match both persisted SLD wire endpoints.",
                    details={"field": field_name},
                )
            raw = dict(value)
            kind = str(raw.get("kind", "")).lower()
            if kind == "terminal":
                matches = (
                    presentation_endpoint.kind.value == "equipment"
                    and str(raw.get("object_id") or raw.get("equipment_id") or "")
                    == str(presentation_endpoint.equipment_id)
                    and str(raw.get("terminal_role") or raw.get("semantic_role") or "")
                    == str(presentation_endpoint.terminal_role)
                )
            elif kind == "bus":
                matches = (
                    presentation_endpoint.kind.value == "bus"
                    and str(raw.get("object_id") or raw.get("bus_id") or "")
                    == str(presentation_endpoint.bus_id)
                    and str(raw.get("attachment_id") or "")
                    == str(presentation_endpoint.attachment_id)
                )
            else:
                matches = False
            if not matches:
                raise ValidationError(
                    code="INSERTION_ENDPOINT_MAPPING_MISMATCH",
                    message="Core endpoint order does not match the persisted SLD route endpoint order.",
                    details={"field": field_name, "core_endpoint": raw},
                )

        require_core_presentation_match(
            endpoint_a, old_connection.source_endpoint, field_name="endpoint_a"
        )
        require_core_presentation_match(
            endpoint_b, old_connection.target_endpoint, field_name="endpoint_b"
        )
        first_source_reference = core_endpoint_payload(endpoint_a, fallback=old_connection.source_endpoint)
        first_target_reference = core_endpoint_payload(input_endpoint)
        second_source_reference = core_endpoint_payload(output_endpoint)
        second_target_reference = core_endpoint_payload(endpoint_b, fallback=old_connection.target_endpoint)
        if (
            first_source_reference["node_id"] != str(old_connection.source_node_id)
            or first_target_reference["node_id"] != str(node_id)
            or second_source_reference["node_id"] != str(node_id)
            or second_target_reference["node_id"] != str(old_connection.target_node_id)
        ):
            raise ValidationError(
                code="INSERTION_TYPED_ENDPOINT_NODE_MISMATCH",
                message="Typed replacement endpoint references do not follow the captured SLD connection direction.",
                details={"connection_id": str(connection_id)},
            )
        if isinstance(source_revision, bool) or not isinstance(source_revision, int) or source_revision < 0:
            raise ValidationError(
                code="INSERTION_SOURCE_REVISION_INVALID",
                message="A committed Core connection requires an explicit non-negative topology revision.",
                details={"source_revision": source_revision},
            )

        def connection_contract(
            connection_identity: str,
            source_reference: Mapping[str, Any],
            target_reference: Mapping[str, Any],
        ) -> tuple[dict[str, Any], dict[str, Any]]:
            provenance = {
                "operation": "series_equipment_insertion",
                "parent_connection_id": str(connection_id),
                "root_connection_id": self._resolve_insertion_lineage(old_connection.properties, str(connection_id))[0],
                "insertion_equipment_id": str(equipment_id),
                "replacement_connection_id": str(connection_identity),
            }
            intent = {
                "kind": "simple_wire",
                "state": "bound",
                "provenance": provenance,
                "validation": {"status": "validated_by_core_transaction"},
            }
            binding = {
                "record_type": "simple_wire",
                "connection_id": str(connection_identity),
                "source_revision": int(source_revision),
                "source_endpoint": dict(source_reference),
                "target_endpoint": dict(target_reference),
            }
            return intent, binding

        first_intent, first_binding = connection_contract(
            first_core_id, first_source_reference, first_target_reference
        )
        second_intent, second_binding = connection_contract(
            second_core_id, second_source_reference, second_target_reference
        )
        properties = dict(old_connection.properties)
        # Preserve the complete insertion ancestry when another instrument is
        # inserted into either replacement lead. The immediate parent remains
        # useful for local undo/reconciliation, while the root and ordered
        # lineage keep a multi-device feeder traceable to its original wire.
        insertion_root_connection_id, insertion_lineage, insertion_depth = (
            self._resolve_insertion_lineage(properties, str(connection_id))
        )
        properties["insertion_root_connection_id"] = insertion_root_connection_id
        properties["insertion_lineage"] = list(insertion_lineage)
        properties["insertion_depth"] = insertion_depth
        properties["connection_kind"] = "SIMPLE_WIRE"
        if original_presentation_owner is None:
            properties["presentation_owner"] = "projection"
        # Preserve the original presentation/provenance contract. In
        # particular, an engineer-owned route must never become projection
        # owned merely because insertion changed the Core connectivity.
        if original_projection_source is None:
            properties.pop("projection_source", None)
        else:
            properties["projection_source"] = original_projection_source
        if original_route_ownership == "engineer":
            # Engineer-authored routing explicitly carries engineer ownership
            # on both replacement companions, even if an older persisted
            # document omitted the redundant route_owner property.
            properties["route_owner"] = original_route_owner or "engineer"
        elif original_route_owner is None:
            properties.pop("route_owner", None)
        else:
            properties["route_owner"] = original_route_owner
        properties["lifecycle_state"] = "BOUND"
        properties["insertion_parent_connection_id"] = connection_id

        if existing_node is not None:
            # Start from the exact authored node metadata and change only the
            # fields explicitly owned by this insertion: current Core binding,
            # insertion provenance, position, and the explicitly supplied
            # rotation. Ownership fields such as symbol/labels/manual geometry
            # remain untouched.
            node_properties = dict(existing_node.properties)
            node_properties.update({
                "lifecycle_state": "BOUND",
                "element_type": equipment_type,
                "rotation": float(orientation),
                "insertion_parent_connection_id": connection_id,
            })
        else:
            node_properties = {
                "presentation_owner": "engineer",
                "lifecycle_state": "BOUND",
                "element_type": equipment_type,
                "position_owner": "engineer",
                "symbol_owner": "engineer",
                "rotation": float(orientation),
                "insertion_parent_connection_id": connection_id,
            }
        node_properties.update({
            "insertion_root_connection_id": insertion_root_connection_id,
            "insertion_lineage": list(insertion_lineage),
            "insertion_depth": len(insertion_lineage),
        })
        # Capture exact identities as each object is successfully inserted.
        # The inverse is registered before mutation, so signature checks are
        # limited to the narrow window where construction may have inserted an
        # object before returning it to this scope.
        created_node_ref: list[Any] = []
        created_connection_refs: dict[str, Any] = {}

        def remove_created_connection(connection_id_to_remove: str, core_id: str) -> None:
            current = self.document.model.get_connection_optional(connection_id_to_remove)
            if current is None:
                return
            expected_ref = created_connection_refs.get(connection_id_to_remove)
            if expected_ref is not None:
                if current is not expected_ref:
                    raise ValueError(
                        f"Cannot roll back SLD insertion; connection identity was reused: {connection_id_to_remove!r}."
                    )
            else:
                props = getattr(current, "properties", {})
                expected_source_node = (
                    str(old_connection.source_node_id) if connection_id_to_remove == first_id
                    else str(node_id)
                )
                expected_target_node = (
                    str(node_id) if connection_id_to_remove == first_id
                    else str(old_connection.target_node_id)
                )
                expected_source_endpoint = (
                    old_connection.source_endpoint.to_dict()
                    if connection_id_to_remove == first_id and old_connection.source_endpoint is not None
                    else output_presentation_endpoint if connection_id_to_remove == second_id
                    else None
                )
                expected_target_endpoint = (
                    input_presentation_endpoint if connection_id_to_remove == first_id
                    else old_connection.target_endpoint.to_dict()
                    if old_connection.target_endpoint is not None
                    else None
                )
                expected_route = route_for(first_polyline if connection_id_to_remove == first_id else second_polyline)
                if (
                    str(props.get("core_connection_id", "")) != str(core_id)
                    or str(props.get("connection_kind", "")).upper() != "SIMPLE_WIRE"
                    or str(current.source_node_id) != expected_source_node
                    or str(current.target_node_id) != expected_target_node
                    or (None if current.source_endpoint is None else current.source_endpoint.to_dict()) != expected_source_endpoint
                    or (None if current.target_endpoint is None else current.target_endpoint.to_dict()) != expected_target_endpoint
                    or current.route.to_dict() != expected_route
                    or str(current.layer_id) != str(old_connection.layer_id)
                    or (None if current.source_reference is None else current.source_reference.to_dict())
                        != (
                            first_source_reference if connection_id_to_remove == first_id
                            else second_source_reference
                        )
                    or (None if current.target_reference is None else current.target_reference.to_dict())
                        != (
                            first_target_reference if connection_id_to_remove == first_id
                            else second_target_reference
                        )
                    or (None if current.intent is None else current.intent.to_dict())
                        != (
                            first_intent if connection_id_to_remove == first_id
                            else second_intent
                        )
                    or (None if current.core_binding is None else current.core_binding.to_dict())
                        != (
                            first_binding if connection_id_to_remove == first_id
                            else second_binding
                        )
                ):
                    raise ValueError(
                        f"Cannot safely identify partially created SLD insertion connection {connection_id_to_remove!r}."
                    )
            self.document.model.remove_connection(connection_id_to_remove)

        def restore() -> None:
            rollback_errors: list[BaseException] = []
            # Continue restoring independent objects after a collision is
            # detected, but never remove an object whose identity is unknown.
            for replacement_id, core_id in ((first_id, first_core_id), (second_id, second_core_id)):
                try:
                    remove_created_connection(replacement_id, core_id)
                except BaseException as exc:
                    rollback_errors.append(exc)

            try:
                current_node = self.document.model.get_node_optional(node_id)
                if existing_node is None:
                    if current_node is not None:
                        if created_node_ref:
                            if current_node is not created_node_ref[0]:
                                raise ValueError(
                                    f"Cannot roll back SLD insertion; node identity was reused: {node_id!r}."
                                )
                        else:
                            props = getattr(current_node, "properties", {})
                            if (
                                str(getattr(current_node, "equipment_id", "")) != str(equipment_id)
                                or str(props.get("insertion_parent_connection_id", "")) != str(connection_id)
                                or str(props.get("element_type", "")) != str(equipment_type)
                            ):
                                raise ValueError(
                                    f"Cannot safely identify partially created SLD insertion node {node_id!r}."
                                )
                        self.document.model.remove_node(node_id)
                else:
                    if current_node is not None and current_node is not existing_node:
                        raise ValueError(
                            f"Cannot restore SLD insertion node; identity already reused: {node_id!r}."
                        )
                    if current_node is None:
                        self._restore_node_snapshot(node_snapshot or {})
                    else:
                        expected_node_properties = deepcopy(dict(node_snapshot.get("properties", {})))
                        expected_node_properties.update(node_properties)
                        expected_node_presentation = (
                            presentation if presentation is not None
                            else node_snapshot.get("presentation")
                        )
                        current_node_presentation = (
                            None if current_node.presentation is None
                            else current_node.presentation.to_dict()
                        )
                        if (
                            float(current_node.x) != float(position[0])
                            or float(current_node.y) != float(position[1])
                            or dict(current_node.properties) != expected_node_properties
                            or current_node_presentation != expected_node_presentation
                            or current_node.layer_id != node_snapshot.get("layer_id", self.document.default_layer_id)
                            or (None if current_node.authoring is None else current_node.authoring.to_dict()) != node_snapshot.get("authoring")
                            or (None if current_node.core_binding is None else current_node.core_binding.to_dict()) != node_snapshot.get("core_binding")
                        ):
                            raise ValueError(
                                f"Cannot restore SLD insertion node; its identity or typed/presentation state changed: {node_id!r}."
                            )
                        current_node.set_position(float(node_snapshot["x"]), float(node_snapshot["y"]))
                        if node_snapshot.get("presentation") is None:
                            current_node.clear_presentation()
                        else:
                            current_node.set_presentation(node_snapshot["presentation"])
                        current_node.properties.clear()
                        current_node.properties.update(dict(node_snapshot.get("properties", {})))
                        current_node.equipment_id = node_snapshot.get("equipment_id")
                    current_node.layer_id = node_snapshot.get("layer_id", self.document.default_layer_id)
                    current_node.authoring = (
                        None if node_snapshot.get("authoring") is None
                        else SLDEquipmentAuthoring.from_dict(node_snapshot["authoring"])
                    )
                    current_node.core_binding = (
                        None if node_snapshot.get("core_binding") is None
                        else SLDCoreEquipmentBinding.from_dict(node_snapshot["core_binding"])
                    )
            except BaseException as exc:
                rollback_errors.append(exc)

            try:
                current_old = self.document.model.get_connection_optional(old_id)
                if current_old is not None:
                    if current_old is not old_connection:
                        raise ValueError(
                            f"Cannot restore original SLD connection; identity already reused: {old_id!r}."
                        )
                    if self._snapshot_connection_state(current_old) != snapshot:
                        raise ValueError(
                            f"Cannot restore original SLD connection; its typed or presentation state changed: {old_id!r}."
                        )
                else:
                    self._restore_connection_snapshot(snapshot)
            except BaseException as exc:
                rollback_errors.append(exc)

            # This inverse is also retained in committed undo history.
            # Restoring the pre-operation clean flag here would incorrectly
            # make an undone, persisted document appear clean. Immediate
            # transaction rollback restores the original dirty flag through
            # apply_command's rollback finalizer after all inverses succeed.
            self.document.mark_modified()
            if rollback_errors:
                # Every independent inverse above has been attempted. Preserve
                # original exception objects, including process-level interruptions.
                raise BaseExceptionGroup(
                    "SLD insertion rollback encountered identity/restoration conflicts.",
                    rollback_errors,
                )

        # Register the inverse before mutating the presentation so any failure
        # during the multi-object replacement is rollback-safe as well.
        transaction.record_undo(restore)

        self.document.model.remove_connection(old_id)
        if existing_node is None:
            self.document.model.create_node(
                node_id=node_id,
                equipment_id=equipment_id,
                x=position[0],
                y=position[1],
                presentation=presentation,
                properties=node_properties,
            )
            created_node_ref.append(self.document.model.get_node(node_id))
        else:
            existing_node.set_position(position[0], position[1])
            if presentation is not None:
                existing_node.set_presentation(presentation)
            existing_node.properties.update(node_properties)
        self.document.model.create_connection(
            connection_id=first_id,
            source_node_id=old_connection.source_node_id,
            target_node_id=node_id,
            source_endpoint=old_connection.source_endpoint.to_dict() if old_connection.source_endpoint is not None else None,
            target_endpoint=input_presentation_endpoint,
            route=route_for(first_polyline),
            properties=dict(properties, core_connection_id=first_core_id),
            layer_id=old_connection.layer_id,
            source_reference=first_source_reference,
            target_reference=first_target_reference,
            intent=first_intent,
            core_binding=first_binding,
        )
        created_connection_refs[first_id] = self.document.model.get_connection(first_id)
        self.document.model.create_connection(
            connection_id=second_id,
            source_node_id=node_id,
            target_node_id=old_connection.target_node_id,
            source_endpoint=output_presentation_endpoint,
            target_endpoint=old_connection.target_endpoint.to_dict() if old_connection.target_endpoint is not None else None,
            route=route_for(second_polyline),
            properties=dict(properties, core_connection_id=second_core_id),
            layer_id=old_connection.layer_id,
            source_reference=second_source_reference,
            target_reference=second_target_reference,
            intent=second_intent,
            core_binding=second_binding,
        )
        created_connection_refs[second_id] = self.document.model.get_connection(second_id)
        self.document.mark_modified()

    def reconcile_element_delete(
        self,
        *,
        equipment_id: str,
        core_object: Any,
        transaction: Transaction,
    ) -> str:
        """Remove or orphan a node only when its exact Core incarnation is proven."""
        if not isinstance(equipment_id, str) or not equipment_id.strip():
            raise ValueError("equipment_id must be a non-empty canonical identity.")
        node = self.document.model.get_node_by_equipment_id_optional(equipment_id)
        if node is None:
            return "REMOVED"
        binding = getattr(node, "core_binding", None)
        if isinstance(binding, Mapping):
            binding = SLDCoreEquipmentBinding.from_dict(binding)
        if not isinstance(binding, SLDCoreEquipmentBinding):
            return "UNQUALIFIED_UNRESOLVED"
        if binding.qualification != "qualified":
            return "UNQUALIFIED_UNRESOLVED"
        if binding.equipment_id != equipment_id:
            raise ValueError(
                "SLD node logical equipment identity disagrees with its qualified Core binding."
            )
        self._require_qualified_binding(binding, core_object)
        snapshot = self._snapshot_node_state(node)
        attached = tuple(
            connection for connection in self.document.model.connections
            if connection.source_node_id == node.node_id or connection.target_node_id == node.node_id
        )
        connection_snapshots = tuple(self._snapshot_connection_state(connection) for connection in attached)
        original_connections = {connection.connection_id: connection for connection in attached}

        def restore_node_in_place(target: Any, node_snapshot: Mapping[str, Any]) -> None:
            target.set_position(
                float(node_snapshot.get("x", 0.0)),
                float(node_snapshot.get("y", 0.0)),
            )
            if node_snapshot.get("presentation") is None:
                target.clear_presentation()
            else:
                target.set_presentation(node_snapshot["presentation"])
            target.properties.clear()
            target.properties.update(deepcopy(dict(node_snapshot.get("properties", {}))))
            target.equipment_id = node_snapshot.get("equipment_id")
            target.layer_id = node_snapshot.get("layer_id", self.document.default_layer_id)
            target.authoring = (
                None if node_snapshot.get("authoring") is None
                else SLDEquipmentAuthoring.from_dict(node_snapshot["authoring"])
            )
            target.core_binding = (
                None if node_snapshot.get("core_binding") is None
                else SLDCoreEquipmentBinding.from_dict(node_snapshot["core_binding"])
            )

        def restore_connection_in_place(target: Any, connection_snapshot: Mapping[str, Any]) -> None:
            source = connection_snapshot.get("source_endpoint")
            target_endpoint = connection_snapshot.get("target_endpoint")
            target.source_endpoint = None if source is None else SLDEndpoint.from_dict(source)
            target.target_endpoint = None if target_endpoint is None else SLDEndpoint.from_dict(target_endpoint)
            target.properties.clear()
            target.properties.update(deepcopy(dict(connection_snapshot.get("properties", {}))))
            target.source_reference = (
                None if connection_snapshot.get("source_reference") is None
                else SLDEndpointReference.from_dict(connection_snapshot["source_reference"])
            )
            target.target_reference = (
                None if connection_snapshot.get("target_reference") is None
                else SLDEndpointReference.from_dict(connection_snapshot["target_reference"])
            )
            target.intent = (
                None if connection_snapshot.get("intent") is None
                else SLDConnectionIntent.from_dict(connection_snapshot["intent"])
            )
            target.core_binding = (
                None if connection_snapshot.get("core_binding") is None
                else SLDCoreConnectionBinding.from_dict(connection_snapshot["core_binding"])
            )

        def orphan_connection(connection: Any) -> None:
            former_core_connection_id = connection.properties.pop("core_connection_id", None)
            if former_core_connection_id is not None:
                connection.properties["orphaned_from_core_connection_id"] = str(
                    former_core_connection_id
                )
            connection.source_endpoint = None
            connection.target_endpoint = None
            connection.properties.pop("projection_source", None)
            self._set_connection_lifecycle_state(connection, "ORPHANED")

        def preflight_restore_identities(
            node_snapshot: Mapping[str, Any],
            original_node: Any,
            connection_snapshots: tuple[Mapping[str, Any], ...],
            original_connections: Mapping[str, Any],
        ) -> None:
            """Reject every reused identity before a multi-object restore mutates anything."""
            current_node = self.document.model.get_node_optional(node_snapshot["node_id"])
            if current_node is not None and current_node is not original_node:
                raise ValueError(
                    "Cannot restore deleted/orphaned SLD node; a different object "
                    f"owns identity {node_snapshot['node_id']!r}."
                )
            for item in connection_snapshots:
                connection_id = str(item["connection_id"])
                current = self.document.model.get_connection_optional(connection_id)
                original = original_connections[connection_id]
                if current is not None and current is not original:
                    raise ValueError(
                        "Cannot restore deleted/orphaned SLD node; a different "
                        f"connection object owns identity {connection_id!r}."
                    )

        if not self.has_engineer_presentation_overrides(node):
            annotation_snapshot = [
                block.to_dict() for block in self.document.annotation_blocks
            ]
            remaining_annotations = [
                item for item in annotation_snapshot
                if item.get("node_id") != node.node_id
            ]

            def restore(
                node_snapshot=snapshot,
                original_node=node,
                connection_snapshots=connection_snapshots,
                original_connections=original_connections,
                annotation_snapshot=annotation_snapshot,
            ) -> None:
                preflight_restore_identities(
                    node_snapshot, original_node, connection_snapshots, original_connections
                )
                current_node = self.document.model.get_node_optional(node_snapshot["node_id"])
                if current_node is None:
                    self.document.model.create_node(
                        node_id=node_snapshot["node_id"],
                        equipment_id=node_snapshot.get("equipment_id"),
                        x=node_snapshot.get("x", 0.0),
                        y=node_snapshot.get("y", 0.0),
                        presentation=node_snapshot.get("presentation"),
                        properties=node_snapshot.get("properties", {}),
                        layer_id=node_snapshot.get("layer_id", self.document.default_layer_id),
                        authoring=node_snapshot.get("authoring"),
                        core_binding=node_snapshot.get("core_binding"),
                    )
                elif current_node is not original_node:
                    raise ValueError(
                        "Cannot restore deleted SLD node; a different object now owns "
                        f"identity {node_snapshot['node_id']!r}."
                    )
                else:
                    restore_node_in_place(current_node, node_snapshot)

                for item in connection_snapshots:
                    connection_id = item["connection_id"]
                    current = self.document.model.get_connection_optional(connection_id)
                    original = original_connections[connection_id]
                    if current is None:
                        self._restore_connection_snapshot(item)
                    elif current is not original:
                        raise ValueError(
                            "Cannot restore deleted SLD node; a different connection "
                            f"object now owns identity {connection_id!r}."
                        )
                    else:
                        restore_connection_in_place(current, item)
                self.document.replace_annotation_blocks(annotation_snapshot)
                self.document.mark_modified()

            # Record the complete inverse before mutation. Restoration accepts
            # the original live objects, recreates only absent objects, and
            # fails closed on conflicting identities rather than silently
            # skipping or deleting unrelated objects with matching IDs.
            # Register the inverse before mutating any attached connection.
            # Preserve engineer-authored connections as orphans; projection-owned
            # companions are removed with the deleted projection node.
            transaction.record_undo(restore)
            preserved_connection_ids: list[str] = []
            for connection in attached:
                if self.has_engineer_presentation_overrides_for_connection(connection):
                    orphan_connection(connection)
                    preserved_connection_ids.append(connection.connection_id)

            self.document.model.remove_node(
                node.node_id,
                preserve_connection_ids=tuple(preserved_connection_ids),
            )
            self.document.replace_annotation_blocks(remaining_annotations)
            self.document.mark_modified()
            return "REMOVED"

        def restore(
            node_snapshot=snapshot,
            original_node=node,
            connection_snapshots=connection_snapshots,
            original_connections=original_connections,
        ) -> None:
            preflight_restore_identities(
                node_snapshot, original_node, connection_snapshots, original_connections
            )
            current_node = self.document.model.get_node_optional(node_snapshot["node_id"])
            if current_node is None:
                self.document.model.create_node(
                    node_id=node_snapshot["node_id"],
                    equipment_id=node_snapshot.get("equipment_id"),
                    x=node_snapshot.get("x", 0.0),
                    y=node_snapshot.get("y", 0.0),
                    presentation=node_snapshot.get("presentation"),
                    properties=node_snapshot.get("properties", {}),
                    layer_id=node_snapshot.get("layer_id", self.document.default_layer_id),
                    authoring=node_snapshot.get("authoring"),
                    core_binding=node_snapshot.get("core_binding"),
                )
            elif current_node is not original_node:
                raise ValueError(
                    "Cannot restore orphaned SLD node; a different object now owns "
                    f"identity {node_snapshot['node_id']!r}."
                )
            else:
                restore_node_in_place(current_node, node_snapshot)

            for item in connection_snapshots:
                connection_id = item["connection_id"]
                current = self.document.model.get_connection_optional(connection_id)
                original = original_connections[connection_id]
                if current is None:
                    self._restore_connection_snapshot(item)
                elif current is not original:
                    raise ValueError(
                        "Cannot restore orphaned SLD node; a different connection "
                        f"object now owns identity {connection_id!r}."
                    )
                else:
                    restore_connection_in_place(current, item)
            self.document.mark_modified()

        # Register the full inverse before touching the node or any connection.
        # The inverse restores retained objects in place, recreates absent
        # objects, and rejects identity collisions instead of replacing an
        # unrelated object that appeared during the transaction.
        transaction.record_undo(restore)

        node.equipment_id = None
        node.core_binding = None
        node.properties.pop("projection_source", None)
        node.properties["lifecycle_state"] = "ORPHANED"
        node.properties["orphaned_equipment_id"] = equipment_id

        for connection in attached:
            if self.has_engineer_presentation_overrides_for_connection(connection):
                # Authored connection presentation is independently owned from
                # the node. Retain it as an orphan even when the node itself is
                # removed or retained.
                orphan_connection(connection)
            else:
                self.document.model.remove_connection(connection.connection_id)

        self.document.mark_modified()
        return "ORPHANED"

    def rebind_orphaned_simple_wire(
        self,
        *,
        core_connection_id: str,
        source_endpoint: Mapping[str, Any],
        target_endpoint: Mapping[str, Any],
        transaction: Transaction,
    ) -> bool:
        """Rebind an authored orphan when a deleted Simple Wire is recreated.

        A delete may retain an authored SLD connection (including its route and
        presentation overrides) under the canonical presentation ID. Undo/redo
        recreates the same Core identity; reuse that exact object rather than
        colliding with it or discarding the engineer-authored presentation.
        """
        core_id = str(core_connection_id).strip()
        if not core_id:
            raise ValueError("core_connection_id must be a non-empty string.")
        presentation_id = self.presentation_connection_id(core_id)
        orphaned = tuple(
            item
            for item in self.document.model.connections
            if str(item.properties.get("lifecycle_state", "")).upper() == "ORPHANED"
            and str(item.properties.get("orphaned_from_core_connection_id", "")) == core_id
        )
        if len(orphaned) > 1:
            raise ValueError(
                f"Multiple orphaned SLD companions retain Core connection {core_id!r}."
            )
        if not orphaned:
            return False

        connection = orphaned[0]
        if str(connection.connection_id) != presentation_id:
            # Do not create a second canonical companion while a noncanonical
            # authored orphan still owns the prior relationship. Automatic ID
            # migration would mutate persistent presentation identity and needs
            # an explicit reconciliation/migration contract.
            raise ValueError(
                "Cannot rebind orphaned Simple Wire presentation: retained "
                f"identity {connection.connection_id!r} is not canonical "
                f"{presentation_id!r}."
            )
        properties = connection.properties
        raw_lineage = properties.get("insertion_lineage")
        if raw_lineage is not None:
            if (
                not isinstance(raw_lineage, (tuple, list))
                or not raw_lineage
                or not all(isinstance(item, str) and item.strip() for item in raw_lineage)
                or len({item.strip() for item in raw_lineage}) != len(raw_lineage)
            ):
                raise ValueError(
                    "Cannot rebind orphaned Simple Wire presentation: insertion ancestry is malformed."
                )
            lineage = [item.strip() for item in raw_lineage]
            root = properties.get("insertion_root_connection_id")
            depth = properties.get("insertion_depth")
            parent = properties.get("insertion_parent_connection_id")
            if (
                (root is not None and (
                    not isinstance(root, str) or not root.strip() or lineage[0] != root.strip()
                ))
                or (depth is not None and (
                    isinstance(depth, bool) or not isinstance(depth, int) or depth != len(lineage)
                ))
                or (parent is not None and (
                    not isinstance(parent, str) or not parent.strip() or parent.strip() != lineage[-1]
                ))
            ):
                raise ValueError(
                    "Cannot rebind orphaned Simple Wire presentation: insertion ancestry metadata disagrees."
                )

        source_node_id = str(source_endpoint.get("node_id", ""))
        target_node_id = str(target_endpoint.get("node_id", ""))
        expected_source = properties.get("orphaned_source_endpoint")
        expected_target = properties.get("orphaned_target_endpoint")
        actual_source = dict(source_endpoint)
        actual_target = dict(target_endpoint)
        if (
            not source_node_id
            or not target_node_id
            or str(connection.source_node_id) != source_node_id
            or str(connection.target_node_id) != target_node_id
            or not isinstance(expected_source, Mapping)
            or not isinstance(expected_target, Mapping)
            or dict(expected_source) != actual_source
            or dict(expected_target) != actual_target
        ):
            raise ValueError(
                "Cannot rebind orphaned Simple Wire presentation: full endpoint identity changed or is unavailable."
            )

        # Parse and validate both endpoint descriptors before recording undo
        # or mutating either side. A malformed target must never leave the
        # source endpoint rebound when a caller handles the exception inside
        # a larger transaction.
        rebound_source = SLDEndpoint.from_dict(actual_source)
        rebound_target = SLDEndpoint.from_dict(actual_target)
        if (
            rebound_source.node_id != source_node_id
            or rebound_target.node_id != target_node_id
            or source_node_id == target_node_id
        ):
            raise ValueError(
                "Cannot rebind orphaned Simple Wire presentation: parsed endpoint "
                "identities do not match the preserved distinct SLD node identities."
            )

        snapshot = self._snapshot_connection_state(connection)
        original = connection
        rebound_snapshot: dict[str, Any] | None = None

        def restore_orphaned_snapshot() -> None:
            current = self.document.model.get_connection_optional(presentation_id)
            if current is not original:
                raise ValueError(
                    "Cannot roll back Simple Wire rebind; canonical presentation identity changed."
                )
            if rebound_snapshot is None or self._snapshot_connection_state(current) != rebound_snapshot:
                raise ValueError(
                    "Cannot roll back Simple Wire rebind; the rebound connection state "
                    "changed after this transaction. Refusing to overwrite newer route, "
                    "endpoint, or presentation edits."
                )
            source = snapshot.get("source_endpoint")
            target = snapshot.get("target_endpoint")
            current.source_endpoint = None if source is None else SLDEndpoint.from_dict(source)
            current.target_endpoint = None if target is None else SLDEndpoint.from_dict(target)
            current.properties.clear()
            current.properties.update(dict(snapshot.get("properties", {})))
            current.source_reference = (
                None if snapshot.get("source_reference") is None
                else SLDEndpointReference.from_dict(snapshot["source_reference"])
            )
            current.target_reference = (
                None if snapshot.get("target_reference") is None
                else SLDEndpointReference.from_dict(snapshot["target_reference"])
            )
            current.intent = (
                None if snapshot.get("intent") is None
                else SLDConnectionIntent.from_dict(snapshot["intent"])
            )
            current.core_binding = (
                None if snapshot.get("core_binding") is None
                else SLDCoreConnectionBinding.from_dict(snapshot["core_binding"])
            )
            self.document.mark_modified()

        transaction.record_undo(restore_orphaned_snapshot)
        connection.source_endpoint = rebound_source
        connection.target_endpoint = rebound_target
        properties.pop("orphaned_from_core_connection_id", None)
        properties.pop("orphaned_source_endpoint", None)
        properties.pop("orphaned_target_endpoint", None)
        properties["core_connection_id"] = core_id
        properties["connection_kind"] = "SIMPLE_WIRE"
        properties["lifecycle_state"] = "BOUND"
        properties["projection_source"] = "core_transaction"
        self.document.mark_modified()
        rebound_snapshot = self._snapshot_connection_state(connection)
        return True

    def reconcile_branch_model_replacement(
        self, *, connection_id: str, expected_kind: str, replacement_kind: str,
        core_object: Any, transaction: Transaction,
    ) -> None:
        """Update branch node/lead semantics without changing its incarnation or routes."""
        branch_id = str(connection_id).strip()
        expected = str(expected_kind).strip().upper()
        replacement = str(replacement_kind).strip().upper()
        if not branch_id:
            raise ValueError("Branch identity must be a non-empty string.")
        if (expected, replacement) not in {("LINE", "CABLE"), ("CABLE", "LINE")}:
            raise ValueError("SLD branch replacement supports only LINE/CABLE conversion.")
        core_id = getattr(core_object, "id", None)
        if core_id is None or str(core_id) != branch_id:
            raise ValueError("The replacement Core branch does not match the requested branch identity.")
        core_kind = str(getattr(core_object, "element_type", "")).strip().upper()
        if core_kind != replacement:
            raise ValueError(
                f"Replacement Core branch type mismatch: expected {replacement}, found {core_kind or 'UNSPECIFIED'}."
            )

        node_matches = tuple(
            item for item in self.document.model.nodes
            if str(getattr(item, "equipment_id", "")) == branch_id
        )
        if len(node_matches) > 1:
            raise ValueError(f"Multiple SLD nodes claim Core branch identity {branch_id!r}.")
        node = node_matches[0] if node_matches else None
        branch_connections = tuple(
            item for item in self.document.model.connections
            if str(item.properties.get("core_connection_id", "")) == branch_id
        )
        direct_connection = self.document.model.get_connection_optional(branch_id)
        if node is None:
            if branch_connections or direct_connection is not None:
                raise ValueError(
                    f"SLD branch presentation for {branch_id!r} has connections but no incarnation-bound equipment node."
                )
            return

        binding = getattr(node, "core_binding", None)
        if isinstance(binding, Mapping):
            binding = SLDCoreEquipmentBinding.from_dict(binding)
        if not isinstance(binding, SLDCoreEquipmentBinding):
            raise ValueError(
                f"SLD branch node for {branch_id!r} has no typed incarnation binding; recommission is required."
            )
        self._require_qualified_binding(binding, core_object)

        node_kind = str(node.properties.get("element_type", "")).strip().upper()
        if node_kind != expected:
            raise ValueError(
                f"Stale SLD branch node kind: expected {expected}, found {node_kind or 'UNSPECIFIED'}."
            )
        if direct_connection is not None and all(direct_connection is not item for item in branch_connections):
            raise ValueError(
                f"SLD branch identity {branch_id!r} is shadowed by a non-companion connection."
            )
        if len(branch_connections) not in {0, 2}:
            raise ValueError(
                f"SLD branch {branch_id!r} must have either zero or two lead connections; "
                f"found {len(branch_connections)}."
            )
        for item in branch_connections:
            if item.source_node_id != node.node_id and item.target_node_id != node.node_id:
                raise ValueError(
                    f"SLD branch lead {item.connection_id!r} does not reference branch node {node.node_id!r}."
                )
            current_kind = str(item.properties.get("connection_kind", "")).strip().upper()
            if current_kind != expected:
                raise ValueError(
                    f"Stale SLD branch lead kind for {item.connection_id!r}: "
                    f"expected {expected}, found {current_kind or 'UNSPECIFIED'}."
                )

        node_snapshot = deepcopy(dict(node.properties))
        node_binding_snapshot = binding.to_dict()
        original_node = node
        connection_snapshots = tuple(
            (item, deepcopy(dict(item.properties)))
            for item in branch_connections
        )
        expected_node_properties = deepcopy(node_snapshot)
        expected_node_properties["element_type"] = replacement.lower()
        expected_connection_properties = []
        for item, snapshot in connection_snapshots:
            expected_properties = deepcopy(snapshot)
            expected_properties["connection_kind"] = replacement
            expected_connection_properties.append(expected_properties)

        def restore_branch_semantics() -> None:
            current_node = self.document.model.get_node_optional(original_node.node_id)
            if current_node is not original_node:
                raise ValueError("Cannot undo branch replacement: SLD node identity changed.")
            raw_current_binding = current_node.core_binding
            if isinstance(raw_current_binding, Mapping):
                current_binding = SLDCoreEquipmentBinding.from_dict(raw_current_binding).to_dict()
            elif isinstance(raw_current_binding, SLDCoreEquipmentBinding):
                current_binding = raw_current_binding.to_dict()
            else:
                current_binding = None
            if (
                current_node.equipment_id != branch_id
                or current_binding != node_binding_snapshot
                or deepcopy(dict(current_node.properties)) != expected_node_properties
            ):
                raise ValueError(
                    "Cannot undo branch replacement: SLD node identity, binding or semantic state changed."
                )
            for (original_connection, snapshot), expected_properties in zip(
                connection_snapshots, expected_connection_properties
            ):
                current = self.document.model.get_connection_optional(original_connection.connection_id)
                if current is not original_connection or deepcopy(dict(current.properties)) != expected_properties:
                    raise ValueError(
                        "Cannot undo branch replacement: SLD lead connection identity or state changed."
                    )
            current_node.properties.clear()
            current_node.properties.update(deepcopy(node_snapshot))
            for original_connection, snapshot in connection_snapshots:
                original_connection.properties.clear()
                original_connection.properties.update(deepcopy(snapshot))
            self.document.mark_modified()

        transaction.record_undo(restore_branch_semantics)
        node.properties["element_type"] = replacement.lower()
        for item in branch_connections:
            item.properties["connection_kind"] = replacement
        self.document.mark_modified()

    def reconcile_core_branch_create(
        self,
        *,
        branch_id: str,
        branch_kind: str,
        core_object: Any,
        source_endpoint: Mapping[str, Any] | None,
        target_endpoint: Mapping[str, Any] | None,
        source_node_id: str | None,
        target_node_id: str | None,
        transaction: Transaction,
        x: float | None = None,
        y: float | None = None,
        correlation_id: Any = None,
        causation_id: Any = None,
        source_reference: Mapping[str, Any] | None = None,
        target_reference: Mapping[str, Any] | None = None,
        source_revision: int | None = None,
        command_id: Any = None,
    ) -> tuple[str, str | None, str | None]:
        """Project a Core Line/Cable with independently typed FROM/TO lead bindings."""
        from ..commands.sld_commands import AddSLDNodeCommand, AddSLDConnectionCommand

        if not isinstance(branch_id, str) or not branch_id.strip():
            raise ValueError("branch_id must be a non-empty string.")
        kind = str(branch_kind).strip().lower()
        if kind not in {"line", "cable"}:
            raise ValueError("branch_kind must be 'line' or 'cable'.")
        if str(getattr(core_object, "id", "")) != branch_id:
            raise ValueError("The transaction-visible branch object does not match branch_id.")
        if str(getattr(core_object, "element_type", "")).strip().lower() != kind:
            raise ValueError("The transaction-visible branch type does not match branch_kind.")

        model = self.document.model
        node_id = f"sld-branch-{branch_id}"
        from_connection_id = f"sld-branch-{branch_id}-from"
        to_connection_id = f"sld-branch-{branch_id}-to"
        if model.get_node_optional(node_id) is not None:
            raise ValueError(f"SLD branch node identity collision: {node_id!r}.")

        complete_endpoints = (
            source_endpoint is not None and target_endpoint is not None
            and source_node_id is not None and target_node_id is not None
        )
        if (source_endpoint is None) != (target_endpoint is None):
            raise ValueError("A connected Line/Cable projection requires both canonical endpoints.")
        if complete_endpoints and source_node_id == target_node_id:
            raise ValueError("A Line/Cable branch cannot project both leads onto one SLD node.")
        if complete_endpoints and (not model.has_node(source_node_id) or not model.has_node(target_node_id)):
            raise ValueError("Line/Cable endpoint SLD nodes must exist before branch projection.")
        if complete_endpoints:
            if model.get_connection_optional(from_connection_id) is not None or model.get_connection_optional(to_connection_id) is not None:
                raise ValueError("SLD branch lead identity collision.")

        if x is None or y is None:
            if complete_endpoints:
                source_node = model.get_node(source_node_id)
                target_node = model.get_node(target_node_id)
                x = (float(source_node.position[0]) + float(target_node.position[0])) / 2.0
                y = (float(source_node.position[1]) + float(target_node.position[1])) / 2.0
            else:
                # An unplaced, disconnected Core branch remains valid; do not
                # invent a presentation location from electrical identity.
                return node_id, None, None

        node_result = self.execute(
            AddSLDNodeCommand(
                node_id=node_id,
                equipment_id=branch_id,
                x=float(x),
                y=float(y),
                presentation_owner="projection",
                projection_source="core_transaction",
                element_type=kind,
                correlation_id=correlation_id,
                causation_id=causation_id,
            ),
            transaction,
            authoritative_value=core_object,
        )
        if not node_result.success:
            raise RuntimeError(node_result.message)

        if not complete_endpoints:
            return node_id, None, None

        branch_from_endpoint = {
            "kind": "equipment", "node_id": node_id, "equipment_id": branch_id,
            "terminal_role": "FROM", "bus_id": None, "attachment_id": None,
            "terminal_point_id": None,
        }
        branch_to_endpoint = {
            "kind": "equipment", "node_id": node_id, "equipment_id": branch_id,
            "terminal_role": "TO", "bus_id": None, "attachment_id": None,
            "terminal_point_id": None,
        }
        route = {"routing_mode": "orthogonal", "ownership": "auto", "points": []}
        branch_from_reference = {
            "kind": "core_terminal",
            "node_id": node_id,
            "equipment_id": branch_id,
            "semantic_role": "FROM",
        }
        branch_to_reference = {
            "kind": "core_terminal",
            "node_id": node_id,
            "equipment_id": branch_id,
            "semantic_role": "TO",
        }
        if (source_reference is not None or target_reference is not None) and (
            isinstance(source_revision, bool)
            or not isinstance(source_revision, int)
            or source_revision < 0
        ):
            raise ValueError("Typed Line/Cable bindings require a non-negative Core topology generation.")

        lead_contracts = (
            (
                from_connection_id, source_node_id, node_id, dict(source_endpoint), branch_from_endpoint,
                source_reference, branch_from_reference, "FROM",
            ),
            (
                to_connection_id, node_id, target_node_id, branch_to_endpoint, dict(target_endpoint),
                branch_to_reference, target_reference, "TO",
            ),
        )
        for connection_id, from_node, to_node, first_endpoint, second_endpoint, first_reference, second_reference, role in lead_contracts:
            typed_first = None if first_reference is None else dict(first_reference)
            typed_second = None if second_reference is None else dict(second_reference)
            is_bound = typed_first is not None and typed_second is not None
            lead_intent = {
                "kind": kind,
                "state": "bound" if is_bound else "incomplete",
                "provenance": {
                    "source": "application_core_transaction",
                    "command_id": None if command_id is None else str(command_id),
                    "connection_id": branch_id,
                    "lead_role": role,
                    "reason": None if is_bound else "external_bus_terminal_point_identity_unavailable",
                },
                "validation": {"status": "passed" if is_bound else "pending"},
            }
            lead_binding = None if not is_bound else {
                "record_type": kind,
                "connection_id": branch_id,
                "source_revision": source_revision,
                "source_endpoint": typed_first,
                "target_endpoint": typed_second,
            }
            result = self.execute(
                AddSLDConnectionCommand(
                    connection_id=connection_id,
                    source_node_id=from_node,
                    target_node_id=to_node,
                    source_endpoint=dict(first_endpoint),
                    target_endpoint=dict(second_endpoint),
                    source_reference=typed_first,
                    target_reference=typed_second,
                    intent=lead_intent,
                    core_binding=lead_binding,
                    route=route,
                    connection_kind=kind.upper(),
                    core_connection_id=branch_id,
                    presentation_owner="projection",
                    projection_source="core_transaction",
                    correlation_id=correlation_id,
                    causation_id=causation_id,
                ),
                transaction,
            )
            if not result.success:
                raise RuntimeError(result.message)
        return node_id, from_connection_id, to_connection_id

    def reconcile_committed_branch_replacement(
        self,
        *,
        replaced_connection_id: str,
        branch_id: str,
        branch_kind: str,
        core_object: Any,
        source_endpoint: Mapping[str, Any],
        target_endpoint: Mapping[str, Any],
        source_reference: Mapping[str, Any] | None,
        target_reference: Mapping[str, Any] | None,
        source_revision: int | None,
        command_id: Any = None,
        transaction: Transaction,
        correlation_id: Any = None,
        causation_id: Any = None,
    ) -> tuple[str, str, str]:
        """Atomically replace one persistent Simple Wire companion with a typed Line/Cable projection."""
        from ..commands.sld_commands import AddSLDNodeCommand, AddSLDConnectionCommand

        if not isinstance(replaced_connection_id, str) or not replaced_connection_id.strip():
            raise ValueError("replaced_connection_id must be a non-empty string.")
        if not isinstance(branch_id, str) or not branch_id.strip():
            raise ValueError("branch_id must be a non-empty string.")
        kind = str(branch_kind).strip().lower()
        if kind not in {"line", "cable"}:
            raise ValueError("branch_kind must be 'line' or 'cable'.")
        if str(getattr(core_object, "id", "")) != branch_id:
            raise ValueError("The transaction-visible branch object does not match branch_id.")
        if str(getattr(core_object, "element_type", "")).strip().lower() != kind:
            raise ValueError("The transaction-visible branch type does not match branch_kind.")

        matches = tuple(
            item for item in self.document.model.connections
            if str(item.properties.get("core_connection_id", "")) == replaced_connection_id
            and str(item.properties.get("connection_kind", "")).upper() == "SIMPLE_WIRE"
        )
        if len(matches) != 1:
            raise ValueError(
                "Committed branch replacement requires exactly one persistent SLD Simple Wire companion; "
                f"found {len(matches)} for Core connection {replaced_connection_id!r}."
            )
        original = matches[0]
        if original.source_endpoint is None or original.target_endpoint is None:
            raise ValueError("The persistent Simple Wire companion has incomplete endpoint identities.")
        if original.source_node_id == original.target_node_id:
            raise ValueError("A committed Simple Wire cannot be replaced when both endpoints share one SLD node.")

        document_model = self.document.model
        source_node = document_model.get_node(original.source_node_id)
        target_node = document_model.get_node(original.target_node_id)
        route_snapshot = original.route.to_dict()
        route_points = tuple(
            (float(point[0]), float(point[1]))
            for point in route_snapshot.get("points", ())
        )
        source_anchor = (
            self._endpoint_anchor_resolver(source_node, original.source_endpoint)
            if callable(self._endpoint_anchor_resolver)
            else source_node.position
        )
        target_anchor = (
            self._endpoint_anchor_resolver(target_node, original.target_endpoint)
            if callable(self._endpoint_anchor_resolver)
            else target_node.position
        )
        path = [
            (float(source_anchor[0]), float(source_anchor[1])),
            *route_points,
            (float(target_anchor[0]), float(target_anchor[1])),
        ]
        segment_lengths = [
            math.hypot(path[index + 1][0] - path[index][0], path[index + 1][1] - path[index][1])
            for index in range(len(path) - 1)
        ]
        total_length = sum(segment_lengths)
        if not math.isfinite(total_length) or total_length <= 1e-9:
            raise ValueError("Cannot place a replacement branch on a zero-length SLD route.")

        half_length = total_length / 2.0
        traversed = 0.0
        split_point = None
        tangent = None
        left_points: list[tuple[float, float]] = []
        right_points: list[tuple[float, float]] = []
        for index, segment_length in enumerate(segment_lengths):
            start = path[index]
            end = path[index + 1]
            next_traversed = traversed + segment_length
            if (
                split_point is None
                and segment_length > 1e-9
                and half_length <= next_traversed + 1e-9
            ):
                ratio = (half_length - traversed) / segment_length
                ratio = min(1.0, max(0.0, ratio))
                split_point = (
                    start[0] + (end[0] - start[0]) * ratio,
                    start[1] + (end[1] - start[1]) * ratio,
                )
                tangent = (end[0] - start[0], end[1] - start[1])
            if index + 1 < len(path) - 1:
                vertex_distance = next_traversed
                if vertex_distance < half_length - 1e-9:
                    left_points.append(end)
                elif vertex_distance > half_length + 1e-9:
                    right_points.append(end)
            traversed = next_traversed
        if split_point is None or tangent is None or math.hypot(*tangent) <= 1e-9:
            raise ValueError("Unable to determine a stable insertion point and orientation on the SLD route.")

        node_id = f"sld-branch-{branch_id}"
        from_connection_id = f"sld-branch-{branch_id}-from"
        to_connection_id = f"sld-branch-{branch_id}-to"
        if document_model.get_node_optional(node_id) is not None:
            raise ValueError(f"SLD replacement node identity collision: {node_id!r}.")
        for connection_id in (from_connection_id, to_connection_id):
            if document_model.get_connection_optional(connection_id) is not None:
                raise ValueError(f"SLD replacement connection identity collision: {connection_id!r}.")

        layer_id = str(original.layer_id)
        layer = next((item for item in self.document.layers if item.layer_id == layer_id), None)
        if layer is None or layer.locked:
            raise ValueError("The original Simple Wire layer is missing or locked.")
        rotation = math.degrees(math.atan2(tangent[1], tangent[0]))
        branch_element_type = kind
        branch_connection_kind = kind.upper()
        source_endpoint = dict(source_endpoint)
        target_endpoint = dict(target_endpoint)
        if (
            source_endpoint.get("node_id") != original.source_node_id
            or target_endpoint.get("node_id") != original.target_node_id
            or source_endpoint != original.source_endpoint.to_dict()
            or target_endpoint != original.target_endpoint.to_dict()
        ):
            raise ValueError("Replacement endpoint mappings must exactly match the committed Simple Wire presentation endpoints.")
        branch_from_endpoint = {
            "kind": "equipment",
            "node_id": node_id,
            "equipment_id": branch_id,
            "terminal_role": "FROM",
            "bus_id": None,
            "attachment_id": None,
            "terminal_point_id": None,
        }
        branch_to_endpoint = {
            "kind": "equipment",
            "node_id": node_id,
            "equipment_id": branch_id,
            "terminal_role": "TO",
            "bus_id": None,
            "attachment_id": None,
            "terminal_point_id": None,
        }
        branch_from_reference = {
            "kind": "core_terminal", "node_id": node_id,
            "equipment_id": branch_id, "semantic_role": "FROM",
        }
        branch_to_reference = {
            "kind": "core_terminal", "node_id": node_id,
            "equipment_id": branch_id, "semantic_role": "TO",
        }
        if (source_reference is not None or target_reference is not None) and (
            isinstance(source_revision, bool) or not isinstance(source_revision, int) or source_revision < 0
        ):
            raise ValueError("Typed replacement leads require a non-negative Core topology generation.")
        left_route = {
            "routing_mode": route_snapshot.get("routing_mode", "orthogonal"),
            "ownership": route_snapshot.get("ownership", "auto"),
            "points": [list(point) for point in left_points],
        }
        right_route = {
            "routing_mode": route_snapshot.get("routing_mode", "orthogonal"),
            "ownership": route_snapshot.get("ownership", "auto"),
            "points": [list(point) for point in right_points],
        }

        previous_document_modified = bool(self.document.modified)

        def restore_document_dirty_state() -> None:
            if previous_document_modified:
                self.document.mark_modified()
            else:
                self.document.mark_clean()

        # This finalizer runs after the individual SLD command finalizers, so
        # a failed multi-step replacement restores the document's exact prior
        # dirty marker rather than leaving a failed operation marked modified.
        transaction.record_rollback_finalizer(restore_document_dirty_state)

        original_snapshot = self._snapshot_connection_state(original)
        original_identity = original
        original_connection_id = str(original.connection_id)

        def restore_original_connection() -> None:
            current = document_model.get_connection_optional(original_connection_id)
            if current is None:
                self._restore_connection_snapshot(original_snapshot)
            elif current is not original_identity:
                raise ValueError(
                    "Cannot restore replaced Simple Wire presentation; its identity is owned by another connection."
                )
            elif self._snapshot_connection_state(current) != original_snapshot:
                raise ValueError(
                    "Cannot restore replaced Simple Wire presentation; its state changed after replacement."
                )
            self.document.mark_modified()

        transaction.record_undo(restore_original_connection)
        document_model.remove_connection(original_connection_id)
        self.document.mark_modified()

        node_result = self.execute(
            AddSLDNodeCommand(
                node_id=node_id,
                equipment_id=branch_id,
                x=split_point[0],
                y=split_point[1],
                presentation_owner="projection",
                projection_source="core_transaction",
                element_type=branch_element_type,
                presentation_rotation=rotation,
                layer_id=layer_id,
                correlation_id=correlation_id,
                causation_id=causation_id,
            ),
            transaction,
            authoritative_value=core_object,
        )
        if not node_result.success:
            raise RuntimeError(node_result.message)

        left_result = self.execute(
            AddSLDConnectionCommand(
                connection_id=from_connection_id,
                source_node_id=original.source_node_id,
                target_node_id=node_id,
                source_endpoint=source_endpoint,
                target_endpoint=branch_from_endpoint,
                source_reference=source_reference,
                target_reference=branch_from_reference,
                intent={
                    "kind": kind,
                    "state": "bound" if source_reference is not None else "incomplete",
                    "provenance": {
                        "source": "application_core_transaction",
                        "command_id": None if command_id is None else str(command_id),
                        "connection_id": branch_id,
                        "operation": "committed_simple_wire_replacement",
                        "lead_role": "FROM",
                        "reason": None if source_reference is not None else "external_bus_terminal_point_identity_unavailable",
                    },
                    "validation": {"status": "passed" if source_reference is not None else "pending"},
                },
                core_binding=None if source_reference is None else {
                    "record_type": kind,
                    "connection_id": branch_id,
                    "source_revision": source_revision,
                    "source_endpoint": dict(source_reference),
                    "target_endpoint": branch_from_reference,
                },
                route=left_route,
                connection_kind=branch_connection_kind,
                core_connection_id=branch_id,
                presentation_owner="projection",
                projection_source="core_transaction",
                layer_id=layer_id,
                correlation_id=correlation_id,
                causation_id=causation_id,
            ),
            transaction,
        )
        if not left_result.success:
            raise RuntimeError(left_result.message)
        right_result = self.execute(
            AddSLDConnectionCommand(
                connection_id=to_connection_id,
                source_node_id=node_id,
                target_node_id=original.target_node_id,
                source_endpoint=branch_to_endpoint,
                target_endpoint=target_endpoint,
                source_reference=branch_to_reference,
                target_reference=target_reference,
                intent={
                    "kind": kind,
                    "state": "bound" if target_reference is not None else "incomplete",
                    "provenance": {
                        "source": "application_core_transaction",
                        "command_id": None if command_id is None else str(command_id),
                        "connection_id": branch_id,
                        "operation": "committed_simple_wire_replacement",
                        "lead_role": "TO",
                        "reason": None if target_reference is not None else "external_bus_terminal_point_identity_unavailable",
                    },
                    "validation": {"status": "passed" if target_reference is not None else "pending"},
                },
                core_binding=None if target_reference is None else {
                    "record_type": kind,
                    "connection_id": branch_id,
                    "source_revision": source_revision,
                    "source_endpoint": branch_to_reference,
                    "target_endpoint": dict(target_reference),
                },
                route=right_route,
                connection_kind=branch_connection_kind,
                core_connection_id=branch_id,
                presentation_owner="projection",
                projection_source="core_transaction",
                layer_id=layer_id,
                correlation_id=correlation_id,
                causation_id=causation_id,
            ),
            transaction,
        )
        if not right_result.success:
            raise RuntimeError(right_result.message)

        return node_id, from_connection_id, to_connection_id

    def reconcile_core_branch_endpoint_reconnection(
        self,
        *,
        branch_id: str,
        branch_kind: str,
        end: str,
        endpoint: Mapping[str, Any],
        external_reference: Mapping[str, Any] | None,
        source_revision: int | None,
        command_id: Any,
        transaction: Transaction,
    ) -> str:
        """Rebind one external end of a persistent Line/Cable lead atomically."""
        kind = str(branch_kind).strip().lower()
        if kind not in {"line", "cable"}:
            raise ValueError("Branch endpoint reconciliation supports only Line and Cable.")
        if end not in {"FROM", "TO"}:
            raise ValueError("Branch endpoint role must be FROM or TO.")
        if not isinstance(branch_id, str) or not branch_id.strip():
            raise ValueError("branch_id must be a non-empty string.")
        mapped = dict(endpoint)
        mapped.setdefault("terminal_point_id", None)
        expected_lead_id = f"sld-branch-{branch_id}-{'from' if end == 'FROM' else 'to'}"
        connection = self.document.model.get_connection_optional(expected_lead_id)
        if connection is None:
            raise ValueError(f"Branch {end} lead {expected_lead_id!r} is missing from the active SLD document.")
        if (
            str(connection.properties.get("core_connection_id", "")) != branch_id
            or str(connection.properties.get("connection_kind", "")).upper() != kind.upper()
            or connection.source_endpoint is None
            or connection.target_endpoint is None
        ):
            raise ValueError("Branch lead identity or Core association does not match the requested Line/Cable.")
        branch_node_id = f"sld-branch-{branch_id}"
        branch_node = self.document.model.get_node_optional(branch_node_id)
        if branch_node is None or str(getattr(branch_node, "equipment_id", "")) != branch_id:
            raise ValueError("Branch lead has no matching persistent SLD branch node.")
        branch_reference = {
            "kind": "core_terminal",
            "node_id": branch_node_id,
            "equipment_id": branch_id,
            "semantic_role": end,
        }
        if external_reference is not None and (
            isinstance(source_revision, bool)
            or not isinstance(source_revision, int)
            or source_revision < 0
        ):
            raise ValueError("Bound branch lead requires a non-negative Core topology generation.")
        expected_external_reference = (
            None if external_reference is None
            else SLDEndpointReference.from_dict(external_reference)
        )
        expected_branch_reference = SLDEndpointReference.from_dict(branch_reference)
        if end == "FROM":
            if connection.target_node_id != branch_node_id or connection.target_endpoint.node_id != branch_node_id:
                raise ValueError("Branch FROM lead no longer terminates at its canonical branch FROM node.")
            expected_source_node_id = str(mapped["node_id"])
            expected_source_endpoint = SLDEndpoint.from_dict(mapped)
            expected_source_reference = expected_external_reference
            expected_target_reference = expected_branch_reference
            intent_endpoints = (
                None if expected_external_reference is None else expected_external_reference.to_dict(),
                expected_branch_reference.to_dict(),
            )
            binding_endpoints = (
                None if expected_external_reference is None else expected_external_reference.to_dict(),
                expected_branch_reference.to_dict(),
            )
        else:
            if connection.source_node_id != branch_node_id or connection.source_endpoint.node_id != branch_node_id:
                raise ValueError("Branch TO lead no longer originates at its canonical branch TO node.")
            expected_target_node_id = str(mapped["node_id"])
            expected_target_endpoint = SLDEndpoint.from_dict(mapped)
            expected_source_reference = expected_branch_reference
            expected_target_reference = expected_external_reference
            intent_endpoints = (
                expected_branch_reference.to_dict(),
                None if expected_external_reference is None else expected_external_reference.to_dict(),
            )
            binding_endpoints = intent_endpoints

        is_bound = expected_external_reference is not None
        expected_intent = SLDConnectionIntent.from_dict({
            "kind": kind,
            "state": "bound" if is_bound else "incomplete",
            "provenance": {
                "source": "application_core_transaction",
                "command_id": str(command_id),
                "connection_id": branch_id,
                "operation": "branch_endpoint_reconnection",
                "lead_role": end,
                "reason": None if is_bound else "external_bus_terminal_point_identity_unavailable",
            },
            "validation": {"status": "passed" if is_bound else "pending"},
        })
        expected_binding = None if not is_bound else SLDCoreConnectionBinding.from_dict({
            "record_type": kind,
            "connection_id": branch_id,
            "source_revision": source_revision,
            "source_endpoint": binding_endpoints[0],
            "target_endpoint": binding_endpoints[1],
        })
        snapshot = self._snapshot_connection_state(connection)
        route_snapshot = snapshot.get("route")
        original = connection

        def restore() -> None:
            current = self.document.model.get_connection_optional(expected_lead_id)
            if current is not original:
                raise ValueError("Cannot undo branch endpoint reconciliation; lead identity was replaced.")
            current_route = current.route.to_dict() if current.route is not None else None
            if current_route != route_snapshot:
                raise ValueError("Cannot undo branch endpoint reconciliation; route geometry changed independently.")
            if (
                current.intent != expected_intent
                or current.core_binding != expected_binding
                or current.source_reference != expected_source_reference
                or current.target_reference != expected_target_reference
            ):
                raise ValueError("Cannot undo branch endpoint reconciliation; typed state changed independently.")
            if end == "FROM":
                if (
                    current.source_node_id != expected_source_node_id
                    or current.source_endpoint is None
                    or current.source_endpoint.to_dict() != mapped
                ):
                    raise ValueError("Cannot undo branch FROM endpoint reconciliation; external endpoint changed.")
            else:
                if (
                    current.target_node_id != expected_target_node_id
                    or current.target_endpoint is None
                    or current.target_endpoint.to_dict() != mapped
                ):
                    raise ValueError("Cannot undo branch TO endpoint reconciliation; external endpoint changed.")
            current.source_node_id = snapshot["source_node_id"]
            current.target_node_id = snapshot["target_node_id"]
            current.source_endpoint = SLDEndpoint.from_dict(snapshot["source_endpoint"])
            current.target_endpoint = SLDEndpoint.from_dict(snapshot["target_endpoint"])
            current.source_reference = (
                None if snapshot.get("source_reference") is None
                else SLDEndpointReference.from_dict(snapshot["source_reference"])
            )
            current.target_reference = (
                None if snapshot.get("target_reference") is None
                else SLDEndpointReference.from_dict(snapshot["target_reference"])
            )
            current.intent = (
                None if snapshot.get("intent") is None
                else SLDConnectionIntent.from_dict(snapshot["intent"])
            )
            current.core_binding = (
                None if snapshot.get("core_binding") is None
                else SLDCoreConnectionBinding.from_dict(snapshot["core_binding"])
            )
            self.document.mark_modified()

        transaction.record_undo(restore)
        if end == "FROM":
            connection.source_node_id = expected_source_node_id
            connection.source_endpoint = expected_source_endpoint
        else:
            connection.target_node_id = expected_target_node_id
            connection.target_endpoint = expected_target_endpoint
        connection.source_reference = expected_source_reference
        connection.target_reference = expected_target_reference
        connection.intent = expected_intent
        connection.core_binding = expected_binding
        self.document.mark_modified()
        return "REBOUND"

    def reconcile_simple_wire_endpoint_reconnection(
        self,
        *,
        connection_id: str,
        endpoint_a: Mapping[str, Any],
        endpoint_b: Mapping[str, Any],
        end: str,
        transaction: Transaction,
        source_reference: Mapping[str, Any] | None = None,
        target_reference: Mapping[str, Any] | None = None,
        intent: Mapping[str, Any] | None = None,
        core_binding: Mapping[str, Any] | None = None,
    ) -> str:
        """Atomically rebind one endpoint and its complete typed Core association."""
        if end not in {"source", "target"}:
            raise ValueError("SLD reconnect end must be 'source' or 'target'.")
        if core_binding is not None and intent is None:
            raise ValueError("A Core-bound SLD reconnect requires an explicit connection intent.")
        if core_binding is not None and (source_reference is None or target_reference is None):
            raise ValueError("A bound SLD reconnect requires both typed endpoint references.")
        if (source_reference is None) != (target_reference is None):
            raise ValueError("SLD reconnect endpoint references must be supplied as an ordered pair.")
        if intent is not None and intent.get("state") == "bound" and core_binding is None:
            raise ValueError("A bound SLD reconnect intent requires its Core connection binding.")
        matches = tuple(
            item for item in self.document.model.connections
            if str(item.properties.get("core_connection_id", "")) == str(connection_id)
        )
        if len(matches) > 1:
            raise ValueError(
                f"Multiple SLD presentation companions map to Core Simple Wire {connection_id!r}."
            )
        if not matches:
            raise ValueError(
                f"Committed Simple Wire {connection_id!r} has no SLD presentation companion; "
                "the Core reconnect must roll back rather than leave the active SLD document stale."
            )
        connection = matches[0]
        if str(connection.properties.get("connection_kind", "")).upper() != "SIMPLE_WIRE":
            raise ValueError(
                f"Core connection {connection_id!r} maps to a non-Simple-Wire SLD presentation."
            )

        mapped_a = self._sld_endpoint_from_mapping(endpoint_a)
        mapped_b = self._sld_endpoint_from_mapping(endpoint_b)
        mapped = mapped_a if end == "source" else mapped_b
        expected_node_id = str(mapped["node_id"])
        opposite_endpoint = connection.target_endpoint if end == "source" else connection.source_endpoint
        opposite_node_id = connection.target_node_id if end == "source" else connection.source_node_id
        expected_opposite = mapped_b if end == "source" else mapped_a
        if (
            opposite_node_id != str(expected_opposite["node_id"])
            or opposite_endpoint is None
            or opposite_endpoint.to_dict() != expected_opposite
        ):
            raise ValueError(
                "Simple Wire reconnect cannot bind typed state because the unaffected SLD endpoint "
                "does not match the authoritative Core endpoint."
            )
        snapshot = self._snapshot_connection_state(connection)
        route_snapshot = snapshot.get("route")
        original = connection
        expected_source_reference = None if source_reference is None else SLDEndpointReference.from_dict(source_reference)
        expected_target_reference = None if target_reference is None else SLDEndpointReference.from_dict(target_reference)
        expected_intent = None if intent is None else SLDConnectionIntent.from_dict(intent)
        expected_core_binding = None if core_binding is None else SLDCoreConnectionBinding.from_dict(core_binding)

        def restore() -> None:
            current = self.document.model.get_connection_optional(connection.connection_id)
            if current is not original:
                raise ValueError(
                    "Cannot undo Simple Wire SLD reconnection; presentation identity was replaced."
                )
            current_route = current.route.to_dict() if current.route is not None else None
            if current_route != route_snapshot:
                raise ValueError(
                    "Cannot undo Simple Wire SLD reconnection; route geometry changed independently."
                )
            if (
                current.source_node_id != str(mapped_a["node_id"])
                or current.target_node_id != str(mapped_b["node_id"])
                or current.source_endpoint is None
                or current.target_endpoint is None
                or current.source_endpoint.to_dict() != mapped_a
                or current.target_endpoint.to_dict() != mapped_b
                or current.source_reference != expected_source_reference
                or current.target_reference != expected_target_reference
                or current.intent != expected_intent
                or current.core_binding != expected_core_binding
            ):
                raise ValueError(
                    "Cannot undo Simple Wire SLD reconnection; endpoint or typed binding state changed independently."
                )
            if end == "source":
                current_endpoint = None if current.source_endpoint is None else current.source_endpoint.to_dict()
                if current.source_node_id != expected_node_id or current_endpoint != mapped:
                    raise ValueError("Cannot undo SLD source reconnection; the selected endpoint changed.")
            else:
                current_endpoint = None if current.target_endpoint is None else current.target_endpoint.to_dict()
                if current.target_node_id != expected_node_id or current_endpoint != mapped:
                    raise ValueError("Cannot undo SLD target reconnection; the selected endpoint changed.")

            current.source_node_id = snapshot["source_node_id"]
            current.target_node_id = snapshot["target_node_id"]
            current.source_endpoint = (
                None if snapshot.get("source_endpoint") is None
                else SLDEndpoint.from_dict(snapshot["source_endpoint"])
            )
            current.target_endpoint = (
                None if snapshot.get("target_endpoint") is None
                else SLDEndpoint.from_dict(snapshot["target_endpoint"])
            )
            current.source_reference = (
                None if snapshot.get("source_reference") is None
                else SLDEndpointReference.from_dict(snapshot["source_reference"])
            )
            current.target_reference = (
                None if snapshot.get("target_reference") is None
                else SLDEndpointReference.from_dict(snapshot["target_reference"])
            )
            current.intent = (
                None if snapshot.get("intent") is None
                else SLDConnectionIntent.from_dict(snapshot["intent"])
            )
            current.core_binding = (
                None if snapshot.get("core_binding") is None
                else SLDCoreConnectionBinding.from_dict(snapshot["core_binding"])
            )
            self.document.mark_modified()

        transaction.record_undo(restore)
        if end == "source":
            connection.source_node_id = expected_node_id
            connection.source_endpoint = SLDEndpoint.from_dict(mapped)
        else:
            connection.target_node_id = expected_node_id
            connection.target_endpoint = SLDEndpoint.from_dict(mapped)

        # The typed association describes the complete ordered Core endpoint
        # pair, so it is replaced as a unit even though only one visual end moves.
        connection.source_reference = expected_source_reference
        connection.target_reference = expected_target_reference
        connection.intent = expected_intent
        connection.core_binding = expected_core_binding
        self.document.mark_modified()
        return "REBOUND"
    def reconcile_connection_delete(
        self,
        *,
        connection_id: str,
        transaction: Transaction,
    ) -> str:
        """Remove or orphan a Core-bound SLD connection by route ownership."""
        # Resolve by authoritative Core mapping before trying a same-named
        # presentation ID. Core IDs and SLD IDs occupy separate identity
        # domains; a same-named engineer-authored or Line/Cable presentation
        # must never shadow the Simple Wire companion during deletion/undo.
        candidates = tuple(
            item
            for item in self.document.model.connections
            if str(item.properties.get("core_connection_id", "")) == str(connection_id)
            or (
                str(item.properties.get("lifecycle_state", "")).upper() == "ORPHANED"
                and str(item.properties.get("orphaned_from_core_connection_id", "")) == str(connection_id)
            )
        )
        if len(candidates) > 1:
            branch_kinds = {
                str(item.properties.get("connection_kind", "")).upper()
                for item in candidates
            }
            if len(candidates) != 2 or len(branch_kinds) != 1 or not branch_kinds.issubset({"LINE", "CABLE"}):
                raise ValueError(
                    f"Multiple SLD connection companions map to Core connection {connection_id!r}."
                )
            outcomes = []
            for branch_connection in candidates:
                presentation_id = str(branch_connection.connection_id)
                snapshot = self._snapshot_connection_state(branch_connection)
                original_connection = branch_connection
                if not self.has_engineer_presentation_overrides_for_connection(branch_connection):
                    def restore_branch_connection(
                        snapshot=snapshot,
                        original=original_connection,
                        presentation_id=presentation_id,
                    ) -> None:
                        current = self.document.model.get_connection_optional(presentation_id)
                        if current is None:
                            self._restore_connection_snapshot(snapshot)
                        elif current is not original:
                            raise ValueError(
                                "Cannot restore deleted branch presentation; connection identity was reused: "
                                f"{presentation_id!r}."
                            )
                        self.document.mark_modified()

                    transaction.record_undo(restore_branch_connection)
                    self.document.model.remove_connection(presentation_id)
                    outcomes.append("REMOVED")
                else:
                    def restore_orphaned_branch_connection(
                        snapshot=snapshot,
                        original=original_connection,
                        presentation_id=presentation_id,
                    ) -> None:
                        current = self.document.model.get_connection_optional(presentation_id)
                        if current is None:
                            self._restore_connection_snapshot(snapshot)
                        elif current is not original:
                            raise ValueError(
                                "Cannot restore orphaned branch presentation; connection identity was reused: "
                                f"{presentation_id!r}."
                            )
                        else:
                            source = snapshot.get("source_endpoint")
                            target = snapshot.get("target_endpoint")
                            current.source_endpoint = None if source is None else SLDEndpoint.from_dict(source)
                            current.target_endpoint = None if target is None else SLDEndpoint.from_dict(target)
                            current.properties.clear()
                            current.properties.update(deepcopy(dict(snapshot.get("properties", {}))))
                            current.source_reference = (
                                None if snapshot.get("source_reference") is None
                                else SLDEndpointReference.from_dict(snapshot["source_reference"])
                            )
                            current.target_reference = (
                                None if snapshot.get("target_reference") is None
                                else SLDEndpointReference.from_dict(snapshot["target_reference"])
                            )
                            current.intent = (
                                None if snapshot.get("intent") is None
                                else SLDConnectionIntent.from_dict(snapshot["intent"])
                            )
                            current.core_binding = (
                                None if snapshot.get("core_binding") is None
                                else SLDCoreConnectionBinding.from_dict(snapshot["core_binding"])
                            )
                        self.document.mark_modified()

                    transaction.record_undo(restore_orphaned_branch_connection)
                    branch_connection.properties["orphaned_source_endpoint"] = (
                        branch_connection.source_endpoint.to_dict()
                        if branch_connection.source_endpoint is not None else None
                    )
                    branch_connection.properties["orphaned_target_endpoint"] = (
                        branch_connection.target_endpoint.to_dict()
                        if branch_connection.target_endpoint is not None else None
                    )
                    branch_connection.source_endpoint = None
                    branch_connection.target_endpoint = None
                    branch_connection.properties.pop("projection_source", None)
                    branch_connection.properties.pop("core_connection_id", None)
                    branch_connection.properties["orphaned_from_core_connection_id"] = connection_id
                    branch_connection.properties["lifecycle_state"] = "ORPHANED"
                    outcomes.append("ORPHANED")
                self.document.mark_modified()
            return "ORPHANED" if "ORPHANED" in outcomes else "REMOVED"
        connection = candidates[0] if candidates else None
        if connection is None:
            # Line/Cable SLD companions may retain their Core object ID as
            # their presentation ID. Use this legacy/shared-ID path only when
            # no explicit Core-to-presentation mapping exists.
            connection = self.document.model.get_connection_optional(connection_id)
        if connection is None:
            return "REMOVED"
        presentation_id = connection.connection_id
        snapshot = self._snapshot_connection_state(connection)
        if not self.has_engineer_presentation_overrides_for_connection(connection):
            # Register an identity-aware inverse before removing the connection.
            def restore_removed_connection(snapshot=snapshot, original=connection) -> None:
                current = self.document.model.get_connection_optional(presentation_id)
                if current is None:
                    self._restore_connection_snapshot(snapshot)
                elif current is not original:
                    raise ValueError(
                        "Cannot restore deleted SLD connection; a different object "
                        f"now owns identity {presentation_id!r}."
                    )
                # If the original object is still registered, removal did not
                # complete (or the same object was reinserted); no duplicate is needed.

            transaction.record_undo(restore_removed_connection)
            self.document.model.remove_connection(presentation_id)
            self.document.mark_modified()
            return "REMOVED"

        def restore_orphaned_connection(snapshot=snapshot, original=connection) -> None:
            current = self.document.model.get_connection_optional(snapshot["connection_id"])
            if current is None:
                self._restore_connection_snapshot(snapshot)
            elif current is not original:
                raise ValueError(
                    "Cannot restore orphaned SLD connection; a different object "
                    f"now owns identity {snapshot['connection_id']!r}."
                )
            else:
                source = snapshot.get("source_endpoint")
                target = snapshot.get("target_endpoint")
                current.source_endpoint = (
                    None if source is None else SLDEndpoint.from_dict(source)
                )
                current.target_endpoint = (
                    None if target is None else SLDEndpoint.from_dict(target)
                )
                current.properties.clear()
                current.properties.update(dict(snapshot.get("properties", {})))
                current.source_reference = (
                    None if snapshot.get("source_reference") is None
                    else SLDEndpointReference.from_dict(snapshot["source_reference"])
                )
                current.target_reference = (
                    None if snapshot.get("target_reference") is None
                    else SLDEndpointReference.from_dict(snapshot["target_reference"])
                )
                current.intent = (
                    None if snapshot.get("intent") is None
                    else SLDConnectionIntent.from_dict(snapshot["intent"])
                )
                current.core_binding = (
                    None if snapshot.get("core_binding") is None
                    else SLDCoreConnectionBinding.from_dict(snapshot["core_binding"])
                )
                self.document.mark_modified()

        # The authored connection remains in the document, so undo must restore
        # it in place rather than attempting to create a duplicate identity.
        transaction.record_undo(restore_orphaned_connection)
        if connection.source_endpoint is None or connection.target_endpoint is None:
            raise ValueError(
                "Cannot orphan an authored Simple Wire presentation without both endpoint identities."
            )
        connection.properties["orphaned_source_endpoint"] = connection.source_endpoint.to_dict()
        connection.properties["orphaned_target_endpoint"] = connection.target_endpoint.to_dict()
        connection.source_endpoint = None
        connection.target_endpoint = None
        connection.properties.pop("projection_source", None)
        # Core deletion severs the binding. The authored SLD presentation
        # remains, but its old Core ID is no longer authoritative identity.
        connection.properties.pop("core_connection_id", None)
        connection.properties["orphaned_from_core_connection_id"] = connection_id
        connection.properties["lifecycle_state"] = "ORPHANED"
        self.document.mark_modified()
        return "ORPHANED"

    @staticmethod
    def _snapshot_node_state(node: Any) -> dict[str, Any]:
        """Capture legacy presentation data and every typed v5 node contract."""
        return {
            **node.to_dict(),
            "authoring": None if node.authoring is None else node.authoring.to_dict(),
            "core_binding": None if node.core_binding is None else node.core_binding.to_dict(),
        }

    @staticmethod
    def _snapshot_connection_state(connection: Any) -> dict[str, Any]:
        """Capture legacy presentation data and every typed v5 connection contract."""
        return {
            **connection.to_dict(),
            "source_reference": None if connection.source_reference is None else connection.source_reference.to_dict(),
            "target_reference": None if connection.target_reference is None else connection.target_reference.to_dict(),
            "intent": None if connection.intent is None else connection.intent.to_dict(),
            "core_binding": None if connection.core_binding is None else connection.core_binding.to_dict(),
        }

    def _restore_node_snapshot(self, snapshot: Mapping[str, Any]) -> None:
        self.document.model.create_node(
            node_id=snapshot["node_id"],
            equipment_id=snapshot.get("equipment_id"),
            x=snapshot.get("x", 0.0),
            y=snapshot.get("y", 0.0),
            presentation=snapshot.get("presentation"),
            properties=snapshot.get("properties", {}),
            layer_id=snapshot.get("layer_id", self.document.default_layer_id),
            authoring=snapshot.get("authoring"),
            core_binding=snapshot.get("core_binding"),
        )
        for item in snapshot.get("connections", ()):
            self._restore_connection_snapshot(item)
        self.document.mark_modified()

    def _restore_connection_snapshot(self, snapshot: Mapping[str, Any]) -> None:
        self.document.model.create_connection(
            connection_id=snapshot["connection_id"],
            source_node_id=snapshot["source_node_id"],
            target_node_id=snapshot["target_node_id"],
            source_endpoint=snapshot.get("source_endpoint"),
            target_endpoint=snapshot.get("target_endpoint"),
            route=snapshot.get("route"),
            properties=snapshot.get("properties", {}),
            layer_id=snapshot.get("layer_id", self.document.default_layer_id),
            source_reference=snapshot.get("source_reference"),
            target_reference=snapshot.get("target_reference"),
            intent=snapshot.get("intent"),
            core_binding=snapshot.get("core_binding"),
        )
        self.document.mark_modified()

    def _remove_selection(self, command: Command, transaction: Transaction) -> ApplicationResult:
        """Remove a typed SLD selection atomically inside the caller transaction."""
        node_ids = tuple(command.payload.get("node_ids", ()))
        connection_ids = tuple(command.payload.get("connection_ids", ()))
        if bool(node_ids) == bool(connection_ids):
            raise ValueError("SLD deletion requires exactly one non-empty selection domain.")

        if node_ids:
            nodes = tuple(self.document.model.get_node(node_id) for node_id in node_ids)
            for node in nodes:
                self._require_engineer_owned_node(node)
                attached = tuple(
                    connection for connection in self.document.model.connections
                    if connection.source_node_id == node.node_id
                    or connection.target_node_id == node.node_id
                )
                for connection in attached:
                    if (
                        connection.properties.get("core_connection_id")
                        or connection.properties.get("projection_source") is not None
                        or connection.properties.get("connection_kind") == "SIMPLE_WIRE"
                        or connection.properties.get("orphaned_from_core_connection_id")
                    ):
                        raise ValueError(
                            f"SLD node {node.node_id!r} has a Core-backed or projection-owned "
                            f"connection {connection.connection_id!r}; delete that relationship "
                            "through its owning Application command before deleting the node."
                        )
            for node_id in node_ids:
                self._remove_node(
                    Command(command_type="sld.remove_node", payload={"node_id": node_id, "projection_source": None}),
                    transaction,
                )
            return ApplicationResult.success_result(
                message="Selected SLD nodes removed atomically.",
                metadata={"presentation_operation": "delete_selection", "node_ids": node_ids},
            )

        connections = tuple(self.document.model.get_connection(connection_id) for connection_id in connection_ids)
        for connection in connections:
            if (
                connection.properties.get("core_connection_id")
                or connection.properties.get("projection_source") is not None
                or connection.properties.get("connection_kind") == "SIMPLE_WIRE"
            ):
                raise ValueError(
                    f"SLD connection {connection.connection_id!r} is Core-backed or projection-owned; "
                    "delete it through its owning Application command."
                )
            self._require_engineer_owned_connection(connection)
        for connection_id in connection_ids:
            self._remove_connection(
                Command(command_type="sld.remove_connection", payload={"connection_id": connection_id}),
                transaction,
            )
        return ApplicationResult.success_result(
            message="Selected SLD connections removed atomically.",
            metadata={"presentation_operation": "delete_selection", "connection_ids": connection_ids},
        )

    def _remove_node(self, command: Command, transaction: Transaction) -> ApplicationResult:
        node_id = command.payload["node_id"]
        node = self.document.model.get_node(node_id)
        projection_source = command.payload.get("projection_source")
        if projection_source is None:
            attached_connections = tuple(
                connection for connection in self.document.model.connections
                if connection.source_node_id == node_id or connection.target_node_id == node_id
            )
            if attached_connections:
                attached_ids = tuple(
                    sorted(connection.connection_id for connection in attached_connections)
                )
                raise ValueError(
                    f"SLD node {node_id!r} cannot be removed while connections remain attached: "
                    f"{attached_ids!r}. Remove each permitted engineer-owned connection explicitly "
                    "in the same Application deletion batch; Core-backed relationships must be "
                    "removed through their owning Core/Application command."
                )
        if projection_source is None:
            self._require_engineer_owned_node(node)
        else:
            if node.properties.get("projection_source") != projection_source:
                raise ValueError("SLD node projection ownership does not match the removal command.")
        node_snapshot = self._snapshot_node_state(node)
        node_snapshot.update({
            "authoring": None if node.authoring is None else node.authoring.to_dict(),
            "core_binding": None if node.core_binding is None else node.core_binding.to_dict(),
        })
        original_node = node
        original_connections = {
            connection.connection_id: connection
            for connection in self.document.model.connections
            if connection.source_node_id == node_id or connection.target_node_id == node_id
        }
        connection_snapshots = tuple(
            {
                **connection.to_dict(),
                "source_reference": None if connection.source_reference is None else connection.source_reference.to_dict(),
                "target_reference": None if connection.target_reference is None else connection.target_reference.to_dict(),
                "intent": None if connection.intent is None else connection.intent.to_dict(),
                "core_binding": None if connection.core_binding is None else connection.core_binding.to_dict(),
            }
            for connection in original_connections.values()
        )
        annotation_snapshot = [
            block.to_dict() for block in self.document.annotation_blocks
        ]
        remaining_annotations = [
            item for item in annotation_snapshot if item.get("node_id") != node_id
        ]
        def restore() -> None:
            rollback_errors: list[str] = []
            node_identity_safe = True

            # Preflight every still-present attached connection before restoring
            # the node. Otherwise a later connection collision can make undo
            # fail after the node has already been recreated, leaving a partial
            # graph restoration.
            identity_property_keys = (
                "core_connection_id",
                "projection_source",
                "connection_kind",
                "presentation_owner",
                "route_owner",
                "lifecycle_state",
            )
            for snapshot in connection_snapshots:
                connection_id = snapshot["connection_id"]
                current = self.document.model.get_connection_optional(connection_id)
                if current is None:
                    continue
                original = original_connections[connection_id]
                if current is not original:
                    node_identity_safe = False
                    rollback_errors.append(
                        "Cannot restore removed SLD node atomically; attached "
                        f"connection identity reused: {connection_id!r}."
                    )
                    continue
                legacy_snapshot = {
                    key: value for key, value in snapshot.items()
                    if key not in {"source_reference", "target_reference", "intent", "core_binding"}
                }
                if (
                    current.to_dict() != legacy_snapshot
                    or (None if current.source_reference is None else current.source_reference.to_dict()) != snapshot.get("source_reference")
                    or (None if current.target_reference is None else current.target_reference.to_dict()) != snapshot.get("target_reference")
                    or (None if current.intent is None else current.intent.to_dict()) != snapshot.get("intent")
                    or (None if current.core_binding is None else current.core_binding.to_dict()) != snapshot.get("core_binding")
                ):
                    node_identity_safe = False
                    rollback_errors.append(
                        "Cannot restore removed SLD node atomically; attached "
                        f"connection state changed while removed: {connection_id!r}."
                    )
                    continue
                snapshot_properties = dict(snapshot.get("properties", {}))
                source = snapshot.get("source_endpoint")
                target_endpoint = snapshot.get("target_endpoint")
                current_source = (
                    None if current.source_endpoint is None
                    else current.source_endpoint.to_dict()
                )
                current_target = (
                    None if current.target_endpoint is None
                    else current.target_endpoint.to_dict()
                )
                expected_identity_properties = {
                    key: deepcopy(snapshot_properties.get(key))
                    for key in identity_property_keys
                }
                current_identity_properties = {
                    key: deepcopy(current.properties.get(key))
                    for key in identity_property_keys
                }
                if (
                    current.source_node_id != snapshot["source_node_id"]
                    or current.target_node_id != snapshot["target_node_id"]
                    or current_source != source
                    or current_target != target_endpoint
                    or current_identity_properties != expected_identity_properties
                ):
                    node_identity_safe = False
                    rollback_errors.append(
                        "Cannot restore removed SLD node atomically; attached "
                        f"connection identity or ownership changed: {connection_id!r}."
                    )

            current_node = self.document.model.get_node_optional(node_snapshot["node_id"])
            if not node_identity_safe:
                rollback_errors.append(
                    "SLD node was not restored because attached-connection "
                    "preflight found an identity conflict."
                )
            elif current_node is None:
                try:
                    self.document.model.create_node(
                        node_id=node_snapshot["node_id"],
                        equipment_id=node_snapshot.get("equipment_id"),
                        x=node_snapshot.get("x", 0.0),
                        y=node_snapshot.get("y", 0.0),
                        presentation=node_snapshot.get("presentation"),
                        properties=node_snapshot.get("properties", {}),
                    )
                except Exception as exc:
                    node_identity_safe = False
                    rollback_errors.append(f"Cannot restore SLD node {node_snapshot['node_id']!r}: {exc}")
            elif current_node is not original_node:
                node_identity_safe = False
                rollback_errors.append(
                    f"Cannot restore removed SLD node; identity reused: {node_snapshot['node_id']!r}."
                )
            else:
                snapshot_properties = dict(node_snapshot.get("properties", {}))
                identity_keys = (
                    "element_type",
                    "terminal_ids",
                    "terminal_connectivity",
                    "projection_source",
                    "lifecycle_state",
                )
                expected_identity = {
                    key: deepcopy(snapshot_properties.get(key))
                    for key in identity_keys
                }
                current_identity = {
                    key: deepcopy(current_node.properties.get(key))
                    for key in identity_keys
                }
                if (
                    current_node.equipment_id != node_snapshot.get("equipment_id")
                    or current_identity != expected_identity
                    or (None if current_node.authoring is None else current_node.authoring.to_dict()) != node_snapshot.get("authoring")
                    or (None if current_node.core_binding is None else current_node.core_binding.to_dict()) != node_snapshot.get("core_binding")
                ):
                    node_identity_safe = False
                    rollback_errors.append(
                        "Cannot restore removed SLD node; the original object's "
                        f"logical identity changed: {node_snapshot['node_id']!r}."
                    )
                else:
                    current_node.set_position(
                        float(node_snapshot.get("x", 0.0)),
                        float(node_snapshot.get("y", 0.0)),
                    )
                    if node_snapshot.get("presentation") is None:
                        current_node.clear_presentation()
                    else:
                        current_node.set_presentation(node_snapshot["presentation"])
                    current_node.properties.clear()
                    current_node.properties.update(deepcopy(snapshot_properties))
                    current_node.equipment_id = node_snapshot.get("equipment_id")

            if not node_identity_safe:
                rollback_errors.append(
                    "Attached connections were not restored because the original node identity is unavailable."
                )
            for snapshot in (connection_snapshots if node_identity_safe else ()):
                connection_id = snapshot["connection_id"]
                current = self.document.model.get_connection_optional(connection_id)
                original = original_connections[connection_id]
                if current is None:
                    try:
                        self._restore_connection_snapshot(snapshot)
                    except Exception as exc:
                        rollback_errors.append(f"Cannot restore SLD connection {connection_id!r}: {exc}")
                elif current is not original:
                    rollback_errors.append(
                        f"Cannot restore removed SLD node; connection identity reused: {connection_id!r}."
                    )
                elif (
                    current.to_dict() != {
                        key: value for key, value in snapshot.items()
                        if key not in {"source_reference", "target_reference", "intent", "core_binding"}
                    }
                    or (None if current.source_reference is None else current.source_reference.to_dict()) != snapshot.get("source_reference")
                    or (None if current.target_reference is None else current.target_reference.to_dict()) != snapshot.get("target_reference")
                    or (None if current.intent is None else current.intent.to_dict()) != snapshot.get("intent")
                    or (None if current.core_binding is None else current.core_binding.to_dict()) != snapshot.get("core_binding")
                ):
                    rollback_errors.append(
                        "Cannot restore removed SLD node; attached connection state "
                        f"changed while removed: {connection_id!r}."
                    )
                else:
                    snapshot_properties = dict(snapshot.get("properties", {}))
                    source = snapshot.get("source_endpoint")
                    target_endpoint = snapshot.get("target_endpoint")
                    current_source = (
                        None if current.source_endpoint is None
                        else current.source_endpoint.to_dict()
                    )
                    current_target = (
                        None if current.target_endpoint is None
                        else current.target_endpoint.to_dict()
                    )
                    identity_property_keys = (
                        "core_connection_id",
                        "projection_source",
                        "connection_kind",
                        "presentation_owner",
                        "route_owner",
                        "lifecycle_state",
                    )
                    expected_identity_properties = {
                        key: deepcopy(snapshot_properties.get(key))
                        for key in identity_property_keys
                    }
                    current_identity_properties = {
                        key: deepcopy(current.properties.get(key))
                        for key in identity_property_keys
                    }
                    if (
                        current.source_node_id != snapshot["source_node_id"]
                        or current.target_node_id != snapshot["target_node_id"]
                        or current_source != source
                        or current_target != target_endpoint
                        or current_identity_properties != expected_identity_properties
                    ):
                        rollback_errors.append(
                            "Cannot restore removed SLD node; attached connection "
                            f"identity or ownership changed: {connection_id!r}."
                        )
                        continue
                    current.source_node_id = snapshot["source_node_id"]
                    current.target_node_id = snapshot["target_node_id"]
                    current.source_endpoint = None if source is None else SLDEndpoint.from_dict(source)
                    current.target_endpoint = None if target_endpoint is None else SLDEndpoint.from_dict(target_endpoint)
                    route = snapshot.get("route")
                    if route is not None:
                        current.route = current.route.__class__.from_dict(route)
                    current.properties.clear()
                    current.properties.update(deepcopy(snapshot_properties))
                    current.source_reference = (
                        None if snapshot.get("source_reference") is None
                        else SLDEndpointReference.from_dict(snapshot["source_reference"])
                    )
                    current.target_reference = (
                        None if snapshot.get("target_reference") is None
                        else SLDEndpointReference.from_dict(snapshot["target_reference"])
                    )
                    current.intent = (
                        None if snapshot.get("intent") is None
                        else SLDConnectionIntent.from_dict(snapshot["intent"])
                    )
                    current.core_binding = (
                        None if snapshot.get("core_binding") is None
                        else SLDCoreConnectionBinding.from_dict(snapshot["core_binding"])
                    )

            # Annotation blocks are a separate mutable presentation state.
            # Restore them only if the node/connections were restored safely
            # and the live list is still the exact post-removal state. Never
            # overwrite annotations edited after this removal command.
            current_annotations = [
                block.to_dict() for block in self.document.annotation_blocks
            ]
            if current_annotations == annotation_snapshot:
                pass
            elif not node_identity_safe:
                rollback_errors.append(
                    "Annotation blocks were not restored because the removed "
                    "node identity or attached connections could not be restored safely."
                )
            elif current_annotations != remaining_annotations:
                rollback_errors.append(
                    "Cannot restore removed SLD node annotations; live annotation "
                    "state changed after node removal."
                )
            else:
                self.document.replace_annotation_blocks(annotation_snapshot)
                self.document.mark_modified()

            if rollback_errors:
                raise ValueError("SLD node removal rollback conflicts: " + " | ".join(rollback_errors))

        # Record the complete inverse before removing the node, its attached
        # connections, or its annotation blocks.
        transaction.record_undo(restore)
        self.document.model.remove_node(node_id)
        self.document.replace_annotation_blocks(remaining_annotations)
        self.document.mark_modified()
        return ApplicationResult.success_result(
            message="SLD node removed.",
            metadata={"presentation_operation": "remove_node", "node_id": node_id},
        )

    def _add_connection(self, command: Command, transaction: Transaction) -> ApplicationResult:
        p = command.payload
        layer_id = p.get("layer_id", self.document.default_layer_id)
        target_layer = next((layer for layer in self.document.layers if layer.layer_id == layer_id), None)
        if target_layer is None:
            raise ValidationError(
                code="SLD_LAYER_NOT_FOUND",
                message=f"Unknown SLD presentation layer: {layer_id!r}.",
                details={"layer_id": layer_id, "object_kind": "SLD connection"},
            )
        if target_layer.locked:
            raise ValidationError(
                code="SLD_LAYER_LOCKED",
                message=f"Cannot add an SLD connection to locked SLD layer {layer_id!r}.",
                details={"layer_id": layer_id, "object_kind": "SLD connection"},
            )
        source_endpoint = p.get("source_endpoint")
        target_endpoint = p.get("target_endpoint")
        source_reference = p.get("source_reference")
        target_reference = p.get("target_reference")
        intent = p.get("intent")
        core_binding = p.get("core_binding")
        route = p.get("route")
        presentation_owner = str(p.get("presentation_owner", "engineer"))
        projection_source = p.get("projection_source")
        if presentation_owner not in {"engineer", "projection"}:
            raise ValueError("presentation_owner must be 'engineer' or 'projection'.")
        if projection_source is not None and presentation_owner != "projection":
            raise ValueError("projection_source requires presentation_owner='projection'.")
        properties = {"presentation_owner": presentation_owner}
        connection_kind = p.get("connection_kind")
        if connection_kind is not None:
            properties["connection_kind"] = str(connection_kind)
        connection_id = p["connection_id"]
        if self.document.model.get_connection_optional(connection_id) is not None:
            raise ValueError(f"SLD connection identity collision: {connection_id!r}.")
        core_connection_id = p.get("core_connection_id")
        if core_connection_id is not None:
            core_connection_id = str(core_connection_id).strip()
            if not core_connection_id:
                raise ValueError("core_connection_id must be a non-empty string when provided.")
            properties["core_connection_id"] = core_connection_id
        if projection_source is not None:
            properties["projection_source"] = str(projection_source)
        if connection_kind is not None:
            properties["lifecycle_state"] = "BOUND"
        if isinstance(route, Mapping) and route.get("ownership") == "engineer":
            properties["route_owner"] = "engineer"
        created_connection = None

        def endpoint_signature(endpoint: Any) -> dict[str, Any] | None:
            if endpoint is None:
                return None
            if isinstance(endpoint, Mapping):
                return dict(endpoint)
            serializer = getattr(endpoint, "to_dict", None)
            if callable(serializer):
                return serializer()
            raise TypeError("SLD connection endpoint must be canonical endpoint data.")

        def endpoint_topology_signature(endpoint: Any) -> dict[str, Any] | None:
            signature = endpoint_signature(endpoint)
            if signature is None:
                return None
            # Draft→Core commit remaps the equipment/Bus owner ID while retaining
            # the SLD node identity and terminal/attachment identity. Those owner
            # IDs are guarded by the corresponding SLD node's undo operation.
            signature.pop("equipment_id", None)
            signature.pop("bus_id", None)
            signature.setdefault("terminal_point_id", None)
            return signature

        if route is None:
            expected_route = {
                "routing_mode": "orthogonal",
                "ownership": "auto",
                "points": [],
            }
        elif isinstance(route, Mapping):
            expected_route = {
                "routing_mode": route.get("routing_mode", "orthogonal"),
                "ownership": route.get("ownership", "auto"),
                "points": [
                    [float(point[0]), float(point[1])]
                    for point in route.get("points", ())
                ],
            }
        else:
            serializer = getattr(route, "to_dict", None)
            if not callable(serializer):
                raise TypeError("SLD connection route must be canonical route data.")
            expected_route = serializer()

        def undo_added_connection() -> None:
            current = self.document.model.get_connection_optional(connection_id)
            if current is None:
                return
            if created_connection is not None and current is not created_connection:
                raise ValueError(
                    "Cannot undo added SLD connection; identity is now owned "
                    f"by another object: {connection_id!r}."
                )
            # Object identity alone is insufficient: the same live object may
            # have been rebound or had its route/ownership changed after add.
            # Only remove it when its complete creation signature still matches.
            changed_fields = tuple(
                name for name, changed in (
                    ("source_node_id", current.source_node_id != p["source_node_id"]),
                    ("target_node_id", current.target_node_id != p["target_node_id"]),
                    ("source_endpoint", endpoint_topology_signature(current.source_endpoint) != endpoint_topology_signature(source_endpoint)),
                    ("target_endpoint", endpoint_topology_signature(current.target_endpoint) != endpoint_topology_signature(target_endpoint)),
                    ("route", current.route.to_dict() != expected_route),
                    ("properties", dict(current.properties) != properties),
                    ("layer_id", current.layer_id != layer_id),
                    ("source_reference", (None if current.source_reference is None else current.source_reference.to_dict()) != source_reference),
                    ("target_reference", (None if current.target_reference is None else current.target_reference.to_dict()) != target_reference),
                    ("intent", (None if current.intent is None else current.intent.to_dict()) != intent),
                    ("core_binding", (None if current.core_binding is None else current.core_binding.to_dict()) != core_binding),
                ) if changed
            )
            if changed_fields:
                raise ValueError(
                    "Cannot undo added SLD connection; its structure or ownership "
                    f"changed after creation: {connection_id!r}; fields={changed_fields!r}; "
                    f"expected_source={endpoint_topology_signature(source_endpoint)!r}; "
                    f"current_source={endpoint_topology_signature(current.source_endpoint)!r}; "
                    f"expected_target={endpoint_topology_signature(target_endpoint)!r}; "
                    f"current_target={endpoint_topology_signature(current.target_endpoint)!r}."
                )
            self.document.model.remove_connection(connection_id)
            self.document.mark_modified()

        # Register compensation before the first structural mutation so a
        # failure during creation or document modification remains reversible.
        transaction.record_undo(undo_added_connection)
        self.document.model.create_connection(
            connection_id=connection_id,
            source_node_id=p["source_node_id"],
            target_node_id=p["target_node_id"],
            source_endpoint=source_endpoint,
            target_endpoint=target_endpoint,
            route=route,
            properties=properties,
            layer_id=layer_id,
            source_reference=source_reference,
            target_reference=target_reference,
            intent=intent,
            core_binding=core_binding,
        )
        created_connection = self.document.model.get_connection_optional(connection_id)
        self.document.mark_modified()
        return ApplicationResult.success_result(
            message="SLD connection added.",
            metadata={"presentation_operation": "add_connection", "connection_id": p["connection_id"]},
        )

    def _mutate_layer_state(self, command: Command, transaction: Transaction) -> ApplicationResult:
        """Apply a complete layer-registry/membership transition atomically."""
        before = self.document.layer_state_snapshot()
        layers = [dict(item) for item in before["layers"]]
        node_membership = dict(before["node_layer_ids"])
        connection_membership = dict(before["connection_layer_ids"])
        annotations = [dict(item) for item in before["annotation_blocks"]]
        layer_by_id = {item["layer_id"]: item for item in layers}
        operation = command.command_type

        if operation == "sld.create_layer":
            p = command.payload
            if p["layer_id"] in layer_by_id:
                raise ValueError("SLD presentation layer already exists: " + str(p["layer_id"]))
            layers.append(SLDPresentationLayer(
                layer_id=p["layer_id"], name=p["name"], visible=p["visible"],
                locked=p["locked"], opacity=p["opacity"], order=len(layers),
            ).to_dict())

        elif operation == "sld.update_layer":
            p = command.payload
            layer = layer_by_id.get(p["layer_id"])
            if layer is None:
                raise ValueError("Unknown SLD presentation layer: " + str(p["layer_id"]))
            updates = dict(p["updates"])
            if layer["locked"] and updates.get("locked") is not False:
                raise ValueError("Unlock the SLD layer before changing its properties.")
            layer.update(updates)
            normalized = SLDPresentationLayer.from_dict(layer)
            layer.clear()
            layer.update(normalized.to_dict())

        elif operation == "sld.delete_layer":
            p = command.payload
            layer_id, target_id = p["layer_id"], p["reassign_to"]
            layer = layer_by_id.get(layer_id)
            target = layer_by_id.get(target_id)
            if layer is None or target is None:
                raise ValueError("Both the deleted and reassignment SLD layers must exist.")
            if layer_id == "default":
                raise ValueError("The default SLD layer cannot be deleted.")
            if layer["locked"]:
                raise ValueError("Unlock the SLD layer before deleting it.")
            if target["locked"]:
                raise ValueError("Cannot reassign content to a locked SLD layer.")
            node_membership = {key: target_id if value == layer_id else value for key, value in node_membership.items()}
            connection_membership = {key: target_id if value == layer_id else value for key, value in connection_membership.items()}
            for block in annotations:
                if block["layer_id"] == layer_id:
                    block["layer_id"] = target_id
            layers = [item for item in layers if item["layer_id"] != layer_id]
            for index, item in enumerate(sorted(layers, key=lambda value: value["order"])):
                item["order"] = index

        elif operation == "sld.reorder_layers":
            ids = tuple(command.payload["layer_ids"])
            if set(ids) != set(layer_by_id) or len(ids) != len(layers):
                raise ValueError("Reorder must provide every current SLD layer exactly once.")
            layer_by_id = {item["layer_id"]: item for item in layers}
            layers = []
            for index, layer_id in enumerate(ids):
                item = dict(layer_by_id[layer_id])
                item["order"] = index
                layers.append(item)
        else:
            raise ValueError("Unsupported SLD layer operation: " + operation)

        after = {
            "layers": layers,
            "node_layer_ids": node_membership,
            "connection_layer_ids": connection_membership,
            "annotation_blocks": annotations,
        }
        if after == before:
            return ApplicationResult.success_result(
                message="SLD presentation layers are unchanged.",
                metadata={"presentation_operation": operation.rsplit(".", 1)[-1]},
            )

        installed_state = None

        def restore_layer_state() -> None:
            current = self.document.layer_state_snapshot()
            if current == before:
                return
            if installed_state is None or current != installed_state:
                raise ValueError(
                    "Cannot undo SLD layer operation; live layer registry or "
                    "membership changed after this command."
                )
            self.document.replace_layer_state(**before)

        # The inverse is registered before the atomic document replacement.
        transaction.record_undo(restore_layer_state)
        self.document.replace_layer_state(**after)
        installed_state = self.document.layer_state_snapshot()
        return ApplicationResult.success_result(
            message="SLD presentation layers updated.",
            metadata={
                "presentation_operation": operation.rsplit(".", 1)[-1],
                "layer_ids": tuple(layer.layer_id for layer in self.document.layers),
            },
        )

    def _set_annotation_blocks(self, command: Command, transaction: Transaction) -> ApplicationResult:
        """Replace SLD annotation configuration atomically and retain undo history."""
        payload = command.payload.get("annotation_blocks")
        # Command envelopes recursively freeze lists to tuples; accept both
        # mutable construction inputs and the immutable execution payload.
        if not isinstance(payload, (list, tuple)) or any(not isinstance(item, Mapping) for item in payload):
            raise TypeError("annotation_blocks must be a sequence of mappings")
        previous = [
            self._normalize_annotation_block_record(block.to_dict())
            for block in self.document.annotation_blocks
        ]
        updated = [
            self._normalize_annotation_block_record(item)
            for item in payload
        ]
        previous_by_id = {item["block_id"]: item for item in previous}
        updated_by_id = {item["block_id"]: item for item in updated}
        # A collection replacement is still subject to the layer lock contract.
        # Check both the old and destination layer whenever a block is added,
        # removed, changed or reassigned; unchanged blocks on locked layers are
        # allowed to remain in the replacement payload.
        for block_id in set(previous_by_id) | set(updated_by_id):
            old_block = previous_by_id.get(block_id)
            new_block = updated_by_id.get(block_id)
            normalized_new = None if new_block is None else {
                **new_block,
                "layer_id": new_block.get("layer_id", "default"),
            }
            if old_block is not None and (
                normalized_new is None
                or self._annotation_record_signature(normalized_new)
                != self._annotation_record_signature(old_block)
            ):
                self._require_unlocked_layer(
                    old_block.get("layer_id", "default"),
                    object_kind="SLD annotation block",
                    object_id=block_id,
                )
            if normalized_new is not None and (
                old_block is None
                or self._annotation_record_signature(normalized_new)
                != self._annotation_record_signature(old_block)
            ):
                self._require_unlocked_layer(
                    normalized_new["layer_id"],
                    object_kind="SLD annotation block",
                    object_id=block_id,
                )
        if all(
            block_id in previous_by_id
            and self._annotation_record_signature(previous_by_id[block_id])
            == self._annotation_record_signature(record)
            for block_id, record in updated_by_id.items()
        ) and len(updated_by_id) == len(previous_by_id):
            return ApplicationResult.success_result(
                message="SLD annotation blocks are unchanged.",
                metadata={"presentation_operation": "set_annotation_blocks"},
            )

        # Register the inverse before mutation so validation failures remain
        # transaction-safe. On rollback/undo, only restore over the exact state
        # this command installed; accept the original state as an idempotent
        # no-op when validation failed before mutation.
        installed_state = None

        def restore_annotation_blocks() -> None:
            current = [
                block.to_dict() for block in self.document.annotation_blocks
            ]
            if current == previous:
                return
            if installed_state is None or current != installed_state:
                raise ValueError(
                    "Cannot undo SLD annotation-block update; live annotation "
                    "state changed after this command."
                )
            self.document.replace_annotation_blocks(previous)
            self.document.mark_modified()

        transaction.record_undo(restore_annotation_blocks)
        self.document.replace_annotation_blocks(updated)
        installed_state = [
            block.to_dict() for block in self.document.annotation_blocks
        ]
        self.document.mark_modified()
        return ApplicationResult.success_result(
            message="SLD annotation blocks updated.",
            metadata={"presentation_operation": "set_annotation_blocks"},
        )

    def _set_ct_feeder_root(self, command: Command, transaction: Transaction) -> ApplicationResult:
        """Persist an explicitly authored feeder-root endpoint in SLD project metadata.

        This is an authored root designation, not an electrical graph or a
        derived direction. Core remains authoritative for validating the
        endpoint against the current topology when the sequence is resolved.
        """
        from core.network import TopologyEndpointReference

        feeder_id = str(command.payload["feeder_id"]).strip()
        raw_endpoint = command.payload.get("root_endpoint")
        roots = self.document.get_metadata("ct_feeder_roots", {})
        if not isinstance(roots, Mapping):
            raise ValueError("Persisted CT feeder-root registry is malformed.")
        previous = deepcopy(dict(roots))
        updated = deepcopy(previous)
        if raw_endpoint is None:
            updated.pop(feeder_id, None)
        else:
            endpoint = TopologyEndpointReference.from_mapping(raw_endpoint)
            updated[feeder_id] = dict(endpoint.to_mapping())
        if updated == previous:
            return ApplicationResult.success_result(
                message="CT feeder-root designation is unchanged.",
                metadata={"presentation_operation": "set_ct_feeder_root", "feeder_id": feeder_id},
            )

        installed_state: dict[str, Any] | None = None

        def restore_feeder_roots() -> None:
            current = self.document.get_metadata("ct_feeder_roots", {})
            if current == previous:
                return
            if installed_state is None or current != installed_state:
                raise ValueError(
                    "Cannot undo CT feeder-root designation; the persisted feeder-root registry changed."
                )
            self.document.set_metadata("ct_feeder_roots", previous)

        transaction.record_undo(restore_feeder_roots)
        self.document.set_metadata("ct_feeder_roots", updated)
        installed_state = self.document.get_metadata("ct_feeder_roots", {})
        return ApplicationResult.success_result(
            message="CT feeder-root designation updated.",
            metadata={"presentation_operation": "set_ct_feeder_root", "feeder_id": feeder_id},
        )

    def _set_node_properties(self, command: Command, transaction: Transaction) -> ApplicationResult:
        p = command.payload
        node = self.document.model.get_node(p["node_id"])
        self._require_unlocked_layer(node.layer_id, object_kind="SLD node", object_id=node.node_id)
        original_node = node
        original_node_identity = {
            key: deepcopy(node.properties.get(key))
            for key in (
                "element_type", "terminal_ids", "terminal_connectivity",
                "projection_source", "lifecycle_state",
            )
        }
        original_equipment_id = node.equipment_id
        previous = deepcopy(node.properties)
        properties = p["properties"]
        if not isinstance(properties, Mapping):
            raise TypeError("properties must be a mapping")
        semantic_keys = {
            "equipment_id", "element_type", "terminal_ids", "terminal_connectivity",
            "attributes", "projection_source", "lifecycle_state",
        }
        if semantic_keys.intersection(properties):
            raise ValueError("SLD semantic binding fields are Application-owned and cannot be edited as presentation properties.")
        updated_properties = deepcopy(previous)
        updated_properties.update(deepcopy(dict(properties)))
        if "labels" in properties and "labels_owner" not in properties:
            updated_properties["labels_owner"] = "engineer"
        if "visual_properties" in properties and "visual_properties_owner" not in properties:
            updated_properties["visual_properties_owner"] = "engineer"
        if "manual_geometry" in properties and "manual_geometry_owner" not in properties:
            updated_properties["manual_geometry_owner"] = "engineer"
        if updated_properties == previous:
            return ApplicationResult.success_result(
                message="SLD node presentation properties are unchanged.",
                metadata={"presentation_operation": "set_node_properties", "node_id": p["node_id"]},
            )
        def restore_properties() -> None:
            # Resolve through the live document model at undo time. A later
            # remove/restore cycle may have replaced the original node object;
            # mutating the captured object would silently leave persisted state
            # unchanged on the currently registered node.
            target = self.document.model.get_node_optional(p["node_id"])
            if target is None:
                raise ValueError(
                    f"Cannot undo SLD node property edit; node is absent: {p['node_id']!r}."
                )
            target_identity = {
                key: deepcopy(target.properties.get(key))
                for key in original_node_identity
            }
            if (
                target.equipment_id != original_equipment_id
                or target_identity != original_node_identity
            ):
                raise ValueError(
                    "Cannot undo SLD node property edit; the live node's logical "
                    f"identity changed for {p['node_id']!r}."
                )
            target.properties.clear()
            target.properties.update(deepcopy(previous))
            self.document.mark_modified()

        transaction.record_undo(restore_properties)
        node.properties.clear()
        node.properties.update(updated_properties)
        self.document.mark_modified()
        return ApplicationResult.success_result(
            message="SLD node presentation properties updated.",
            metadata={"presentation_operation": "set_node_properties", "node_id": p["node_id"]},
        )

    def _set_connection_route(self, command: Command, transaction: Transaction) -> ApplicationResult:
        p = command.payload
        connection = self.document.model.get_connection(p["connection_id"])
        self._require_unlocked_layer(
            connection.layer_id, object_kind="SLD connection", object_id=connection.connection_id
        )
        owner = connection.properties.get("presentation_owner")
        if owner not in (None, "engineer", "projection"):
            raise ValueError("SLD connection ownership is unknown; route edit is rejected.")
        original_connection = connection
        original_connection_identity = {
            "source_node_id": connection.source_node_id,
            "target_node_id": connection.target_node_id,
            "source_endpoint": None if connection.source_endpoint is None else connection.source_endpoint.to_dict(),
            "target_endpoint": None if connection.target_endpoint is None else connection.target_endpoint.to_dict(),
            "core_connection_id": connection.properties.get("core_connection_id"),
            "projection_source": connection.properties.get("projection_source"),
            "connection_kind": connection.properties.get("connection_kind"),
            "source_reference": None if connection.source_reference is None else connection.source_reference.to_dict(),
            "target_reference": None if connection.target_reference is None else connection.target_reference.to_dict(),
            "intent": None if connection.intent is None else connection.intent.to_dict(),
            "core_binding": None if connection.core_binding is None else connection.core_binding.to_dict(),
        }
        previous = connection.route
        previous_properties = deepcopy(connection.properties)
        updated = self.document.model.get_connection(p["connection_id"]).route.__class__.from_dict(p["route"])
        if updated.ownership != "engineer":
            updated = updated.__class__(routing_mode=updated.routing_mode, ownership="engineer", points=updated.points)
        updated_properties = deepcopy(previous_properties)
        updated_properties["route_owner"] = "engineer"
        updated_properties.setdefault("presentation_owner", "projection" if updated_properties.get("projection_source") else "engineer")
        expected_route_edit_identity = {
            **original_connection_identity,
            "presentation_owner": updated_properties.get("presentation_owner"),
            "route_owner": updated_properties.get("route_owner"),
        }
        if updated == previous and updated_properties == previous_properties:
            return ApplicationResult.success_result(
                message="SLD connection route is unchanged.",
                metadata={"presentation_operation": "set_connection_route", "connection_id": p["connection_id"]},
            )
        def restore_route() -> None:
            # Undo may follow a remove/restore cycle that reconstructs the
            # connection object. Restore the live model object by canonical ID,
            # not the stale instance captured by the forward handler.
            target = self.document.model.get_connection_optional(p["connection_id"])
            if target is None:
                raise ValueError(
                    f"Cannot undo SLD connection route edit; connection is absent: {p['connection_id']!r}."
                )
            target_identity = {
                "source_node_id": target.source_node_id,
                "target_node_id": target.target_node_id,
                "source_endpoint": None if target.source_endpoint is None else target.source_endpoint.to_dict(),
                "target_endpoint": None if target.target_endpoint is None else target.target_endpoint.to_dict(),
                "core_connection_id": target.properties.get("core_connection_id"),
                "projection_source": target.properties.get("projection_source"),
                "connection_kind": target.properties.get("connection_kind"),
                "source_reference": None if target.source_reference is None else target.source_reference.to_dict(),
                "target_reference": None if target.target_reference is None else target.target_reference.to_dict(),
                "intent": None if target.intent is None else target.intent.to_dict(),
                "core_binding": None if target.core_binding is None else target.core_binding.to_dict(),
                "presentation_owner": target.properties.get("presentation_owner"),
                "route_owner": target.properties.get("route_owner"),
            }
            if target_identity != expected_route_edit_identity:
                raise ValueError(
                    "Cannot undo SLD connection route edit; the live connection "
                    f"identity or ownership changed for {p['connection_id']!r}."
                )
            target.route = previous
            target.properties.clear()
            target.properties.update(deepcopy(previous_properties))
            self.document.mark_modified()

        transaction.record_undo(restore_route)
        connection.route = updated
        connection.properties.clear()
        connection.properties.update(updated_properties)
        self.document.mark_modified()
        return ApplicationResult.success_result(
            message="SLD connection route updated.",
            metadata={"presentation_operation": "set_connection_route", "connection_id": p["connection_id"]},
        )

    def _require_unlocked_layer(self, layer_id: str, *, object_kind: str, object_id: str) -> None:
        """Reject edits to content on a locked SLD layer, not only new insertions."""
        layer = next((item for item in self.document.layers if item.layer_id == layer_id), None)
        if layer is None:
            raise ValidationError(
                code="SLD_LAYER_NOT_FOUND",
                message=(
                    f"Cannot edit {object_kind} {object_id!r}; its SLD layer "
                    f"{layer_id!r} no longer exists."
                ),
                details={
                    "layer_id": layer_id,
                    "object_kind": object_kind,
                    "object_id": object_id,
                },
            )
        if layer.locked:
            raise ValidationError(
                code="SLD_LAYER_LOCKED",
                message=(
                    f"Cannot edit {object_kind} {object_id!r} on locked SLD layer "
                    f"{layer_id!r}; unlock the layer first."
                ),
                details={
                    "layer_id": layer_id,
                    "object_kind": object_kind,
                    "object_id": object_id,
                },
            )

    @staticmethod
    def _require_engineer_owned_node(node: Any) -> None:
        source = node.properties.get("projection_source")
        owner = node.properties.get("presentation_owner")
        if source in {"application_read_model", "protection_read_model"}:
            raise ValueError(
                "Projection-owned SLD nodes cannot be removed through "
                "engineer-owned presentation commands."
            )
        if source is not None or owner not in (None, "engineer"):
            raise ValueError(
                "SLD node ownership is unknown or invalid; removal is rejected."
            )

    @staticmethod
    def _require_engineer_owned_connection(connection: Any) -> None:
        source = connection.properties.get("projection_source")
        owner = connection.properties.get("presentation_owner")
        if source in {"application_read_model", "protection_read_model"}:
            raise ValueError(
                "Projection-owned SLD connections cannot be removed through "
                "engineer-owned presentation commands."
            )
        if owner != "engineer":
            raise ValueError(
                "SLD connection ownership is unknown; removal is rejected."
            )

    def _remove_connection(self, command: Command, transaction: Transaction, *, context: Any = None) -> ApplicationResult:
        connection_id = command.payload["connection_id"]
        connection = self.document.model.get_connection(connection_id)

        # Projection-owned Simple Wire presentation is not an independent
        # electrical authority. Electrical deletion must originate from the
        # Core SimpleWire command; Application pre-commit then removes the
        # persistent SLD companion in the same transaction.
        if (
            connection.properties.get("projection_source") == "application_read_model"
            and connection.properties.get("connection_kind") == "SIMPLE_WIRE"
        ):
            raise ValueError(
                "Projection-owned Simple Wire SLD connections cannot be removed "
                "through an SLD-only command; use the Application Simple Wire "
                "deletion command."
            )

        self._require_engineer_owned_connection(connection)
        snapshot = self._snapshot_connection_state(connection)
        snapshot.update({
            "source_reference": None if connection.source_reference is None else connection.source_reference.to_dict(),
            "target_reference": None if connection.target_reference is None else connection.target_reference.to_dict(),
            "intent": None if connection.intent is None else connection.intent.to_dict(),
            "core_binding": None if connection.core_binding is None else connection.core_binding.to_dict(),
        })
        original_connection = connection

        def restore() -> None:
            restored_id = snapshot["connection_id"]
            current = self.document.model.get_connection_optional(restored_id)
            if current is None:
                self.document.model.create_connection(
                    connection_id=restored_id,
                    source_node_id=snapshot["source_node_id"],
                    target_node_id=snapshot["target_node_id"],
                    source_endpoint=snapshot.get("source_endpoint"),
                    target_endpoint=snapshot.get("target_endpoint"),
                    route=snapshot.get("route"),
                    properties=deepcopy(snapshot.get("properties", {})),
                    layer_id=snapshot.get("layer_id", self.document.default_layer_id),
                    source_reference=snapshot.get("source_reference"),
                    target_reference=snapshot.get("target_reference"),
                    intent=snapshot.get("intent"),
                    core_binding=snapshot.get("core_binding"),
                )
            elif current is not original_connection:
                raise ValueError(
                    f"Cannot restore removed SLD connection; identity reused: {restored_id!r}."
                )
            else:
                snapshot_properties = dict(snapshot.get("properties", {}))
                source = snapshot.get("source_endpoint")
                target = snapshot.get("target_endpoint")
                current_source = (
                    None if current.source_endpoint is None
                    else current.source_endpoint.to_dict()
                )
                current_target = (
                    None if current.target_endpoint is None
                    else current.target_endpoint.to_dict()
                )
                identity_property_keys = (
                    "core_connection_id",
                    "projection_source",
                    "connection_kind",
                    "presentation_owner",
                    "route_owner",
                    "lifecycle_state",
                )
                expected_identity_properties = {
                    key: deepcopy(snapshot_properties.get(key))
                    for key in identity_property_keys
                }
                current_identity_properties = {
                    key: deepcopy(current.properties.get(key))
                    for key in identity_property_keys
                }
                if (
                    current.source_node_id != snapshot["source_node_id"]
                    or current.target_node_id != snapshot["target_node_id"]
                    or current_source != source
                    or current_target != target
                    or current_identity_properties != expected_identity_properties
                ):
                    raise ValueError(
                        "Cannot restore removed SLD connection; the original "
                        f"connection identity or ownership changed: {restored_id!r}."
                    )
                current.source_node_id = snapshot["source_node_id"]
                current.target_node_id = snapshot["target_node_id"]
                current.source_endpoint = None if source is None else SLDEndpoint.from_dict(source)
                current.target_endpoint = None if target is None else SLDEndpoint.from_dict(target)
                route = snapshot.get("route")
                if route is not None:
                    current.route = current.route.__class__.from_dict(route)
                current.properties.clear()
                current.properties.update(deepcopy(snapshot_properties))
                current.source_reference = (
                    None if snapshot.get("source_reference") is None
                    else SLDEndpointReference.from_dict(snapshot["source_reference"])
                )
                current.target_reference = (
                    None if snapshot.get("target_reference") is None
                    else SLDEndpointReference.from_dict(snapshot["target_reference"])
                )
                current.intent = (
                    None if snapshot.get("intent") is None
                    else SLDConnectionIntent.from_dict(snapshot["intent"])
                )
                current.core_binding = (
                    None if snapshot.get("core_binding") is None
                    else SLDCoreConnectionBinding.from_dict(snapshot["core_binding"])
                )
            self.document.mark_modified()

        # Register the inverse before removing the connection. If the removal
        # fails before changing state, rollback recognizes the original object.
        transaction.record_undo(restore)
        self.document.model.remove_connection(connection_id)
        self.document.mark_modified()
        return ApplicationResult.success_result(
            message="SLD connection removed.",
            metadata={"presentation_operation": "remove_connection", "connection_id": connection_id},
        )


__all__ = ["SLDService", "SLDState"]
