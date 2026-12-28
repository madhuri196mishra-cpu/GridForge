# ============================================================
# File: core/application/study.py
# GridForge V2 — Application Study Boundary
# Author: Subhendu Mishra
# ============================================================
"""Application-owned study request, lifecycle, execution, and result boundary."""

from __future__ import annotations

from dataclasses import dataclass, field, fields, is_dataclass, replace
import hashlib
import json
import math
from enum import Enum
from concurrent.futures import Future, ThreadPoolExecutor
from types import MappingProxyType
from typing import Any, Callable, Mapping
from threading import Lock, RLock
from uuid import UUID, uuid4

from .event_bus import ApplicationEventBus
from .revision import ProjectRevision
from .events import StudyCancelled, StudyCompleted, StudyFailed, StudyQueued, StudyStarted
from core.analysis.power_flow_configuration import PowerFlowStudyConfiguration
from core.analysis.short_circuit_configuration import ShortCircuitStudyConfiguration
from core.analysis.transient_stability import TransientStabilityStudyConfiguration
from core.network.topology_snapshot import TopologySnapshot
from .protection_study import ProtectionStudyConfiguration


@dataclass(frozen=True, slots=True)
class StudyExecutionContext:
    """Detached execution-time study context carrying canonical topology provenance."""
    project_id: str
    activation_generation: int
    source_revision: ProjectRevision
    topology_snapshot: TopologySnapshot
    project_snapshot: Any
    draft_document_id: str | None = None
    draft_snapshot_id: str | None = None
    draft_revision: int | None = None
    draft_equipment: tuple[tuple[str, str], ...] = ()
    solver_composition: Any | None = field(default=None, compare=False, repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.source_revision, ProjectRevision): raise TypeError("source_revision must be ProjectRevision.")
        if not isinstance(self.topology_snapshot, TopologySnapshot): raise TypeError("topology_snapshot must be TopologySnapshot.")
        if self.topology_snapshot.project_id != self.project_id or self.topology_snapshot.activation_generation != self.activation_generation:
            raise ValueError("TopologySnapshot provenance does not match study execution context.")
        if self.project_snapshot is None:
            raise ValueError("project_snapshot is required.")
        if self.solver_composition is not None:
            scope = getattr(self.solver_composition, "scope", None)
            if (getattr(scope, "project_id", None) != self.project_id or getattr(scope, "activation_generation", None) != self.activation_generation):
                raise ValueError("Study solver composition scope does not match execution context.")
        draft_scope = (self.draft_document_id, self.draft_snapshot_id, self.draft_revision)
        if any(value is not None for value in draft_scope):
            if not all(value is not None for value in draft_scope):
                raise ValueError("Draft study execution context requires document, snapshot, and revision provenance together.")
            for name in ("draft_document_id", "draft_snapshot_id"):
                value = getattr(self, name)
                if not isinstance(value, str) or not value.strip():
                    raise ValueError(f"{name} must be a non-empty string.")
                object.__setattr__(self, name, value.strip())
            if isinstance(self.draft_revision, bool) or not isinstance(self.draft_revision, int) or self.draft_revision < 0:
                raise ValueError("draft_revision must be a non-negative integer.")
            candidate_network = getattr(self.project_snapshot, "network", None)
            candidate_state = getattr(candidate_network, "state", None)
            if getattr(candidate_state, "topology_revision", None) != self.topology_snapshot.topology_revision:
                raise ValueError("Draft TopologySnapshot revision does not match its isolated candidate Network.")
        elif self.topology_snapshot.topology_revision != self.source_revision.topology_revision:
            raise ValueError("TopologySnapshot revision does not match source revision.")
        normalized_equipment: list[tuple[str, str]] = []
        seen_draft_ids: set[str] = set()
        for item in self.draft_equipment:
            if not isinstance(item, tuple) or len(item) != 2:
                raise TypeError("draft_equipment entries must be (equipment_type, draft_id) tuples.")
            equipment_type, draft_id = (str(value).strip().lower() for value in item)
            if not equipment_type or not draft_id:
                raise ValueError("draft_equipment entries require non-empty equipment types and draft identities.")
            if draft_id in seen_draft_ids:
                raise ValueError(f"Duplicate draft equipment identity {draft_id!r}.")
            seen_draft_ids.add(draft_id)
            normalized_equipment.append((equipment_type, draft_id))
        if not any(value is not None for value in draft_scope) and normalized_equipment:
            raise ValueError("draft_equipment is valid only for a draft-scoped study context.")
        object.__setattr__(self, "draft_equipment", tuple(normalized_equipment))
        # Both detached inputs must describe the same activated project state.
        # Matching only the topology snapshot is insufficient: a project/network
        # snapshot from another activation or model revision could otherwise be
        # paired with this request and yield a numerically valid but mis-scoped result.
        if getattr(self.project_snapshot, "project_id", None) != self.project_id:
            raise ValueError("ProjectSnapshot project identity does not match study execution context.")
        if getattr(self.project_snapshot, "activation_generation", None) != self.activation_generation:
            raise ValueError("ProjectSnapshot activation generation does not match study execution context.")
        snapshot_revision = getattr(self.project_snapshot, "revision", None)
        if not isinstance(snapshot_revision, ProjectRevision):
            raise TypeError("ProjectSnapshot revision must be ProjectRevision.")
        if snapshot_revision != self.source_revision:
            raise ValueError("ProjectSnapshot revision does not match study execution context source revision.")

@dataclass(frozen=True, slots=True)
class StudyRequest:
    """Immutable request boundary for one Application study execution."""

    study_id: UUID = field(default_factory=uuid4)
    project_id: str = ""
    activation_generation: int = 0
    source_revision: ProjectRevision | None = None
    study_type: str = ""
    configuration: Mapping[str, Any] = field(default_factory=dict)
    draft_document_id: str | None = None
    draft_snapshot_id: str | None = None
    draft_revision: int | None = None
    execution_manifest: StudyExecutionManifest | None = None
    case_revision: int | None = None
    case_fingerprint: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.study_id, UUID):
            raise TypeError("study_id must be a UUID.")
        if not isinstance(self.project_id, str) or not self.project_id.strip():
            raise ValueError("project_id must be a non-empty string.")
        if not isinstance(self.activation_generation, int) or isinstance(self.activation_generation, bool) or self.activation_generation < 1:
            raise ValueError("activation_generation must be a positive integer.")
        if not isinstance(self.source_revision, ProjectRevision):
            raise TypeError("source_revision must be ProjectRevision.")
        if not isinstance(self.study_type, str) or not self.study_type.strip():
            raise ValueError("study_type must be a non-empty string.")
        if not isinstance(self.configuration, Mapping):
            raise TypeError("configuration must be a mapping.")
        object.__setattr__(self, "project_id", self.project_id.strip())
        object.__setattr__(self, "study_type", self.study_type.strip())
        draft_scope = (self.draft_document_id, self.draft_snapshot_id, self.draft_revision)
        if any(value is not None for value in draft_scope):
            if not all(value is not None for value in draft_scope):
                raise ValueError("Draft StudyRequest requires document, snapshot, and revision provenance together.")
            for name in ("draft_document_id", "draft_snapshot_id"):
                value = getattr(self, name)
                if not isinstance(value, str) or not value.strip():
                    raise ValueError(f"{name} must be a non-empty string.")
                object.__setattr__(self, name, value.strip())
            if isinstance(self.draft_revision, bool) or not isinstance(self.draft_revision, int) or self.draft_revision < 0:
                raise ValueError("draft_revision must be a non-negative integer.")
        object.__setattr__(self, "configuration", _freeze_study_value(self.configuration))
        if self.case_revision is not None and (isinstance(self.case_revision, bool) or not isinstance(self.case_revision, int) or self.case_revision < 1): raise ValueError("case_revision must be positive when supplied.")
        if self.case_fingerprint is not None and (not isinstance(self.case_fingerprint, str) or len(self.case_fingerprint) != 64 or any(ch not in "0123456789abcdef" for ch in self.case_fingerprint)): raise ValueError("case_fingerprint must be a lowercase SHA-256 digest when supplied.")
        if (self.case_revision is None) != (self.case_fingerprint is None): raise ValueError("Study Case revision and fingerprint provenance must be supplied together.")


def _canonical_study_value(value: Any) -> Any:
    """Convert supported authored values to deterministic JSON-safe values; fail closed otherwise."""
    active: set[int] = set()
    def convert(item: Any) -> Any:
        if item is None or isinstance(item, (str, bool, int)):
            return item
        if isinstance(item, float):
            if not math.isfinite(item): raise ValueError("Study Case configuration contains a non-finite number.")
            return {"$float": item.hex()}
        if isinstance(item, complex):
            if not math.isfinite(item.real) or not math.isfinite(item.imag): raise ValueError("Study Case configuration contains a non-finite complex number.")
            return {"$complex": [item.real.hex(), item.imag.hex()]}
        if isinstance(item, UUID): return {"$uuid": str(item)}
        if isinstance(item, Enum): return {"$enum": f"{type(item).__module__}.{type(item).__qualname__}", "value": convert(item.value)}
        identity = id(item)
        if identity in active: raise ValueError("Study Case configuration contains a cyclic value.")
        if isinstance(item, Mapping):
            if any(not isinstance(key, str) for key in item): raise TypeError("Study Case configuration mapping keys must be strings.")
            active.add(identity)
            try: return {key: convert(item[key]) for key in sorted(item)}
            finally: active.remove(identity)
        if isinstance(item, (tuple, list)):
            active.add(identity)
            try: return [convert(value) for value in item]
            finally: active.remove(identity)
        if isinstance(item, (set, frozenset)):
            active.add(identity)
            try:
                values = [convert(value) for value in item]
                return {"$set": sorted(values, key=lambda value: json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False))}
            finally: active.remove(identity)
        if is_dataclass(item) and not isinstance(item, type):
            active.add(identity)
            try: return {"$dataclass": f"{type(item).__module__}.{type(item).__qualname__}", "fields": {field.name: convert(getattr(item, field.name)) for field in fields(item)}}
            finally: active.remove(identity)
        raise TypeError(f"Unsupported Study Case configuration value: {type(item).__module__}.{type(item).__qualname__}.")
    return convert(value)


def study_case_fingerprint(study_type: str, configuration: Mapping[str, Any]) -> str:
    """Return SHA-256 over canonical authored numerical Study Case inputs."""
    if not isinstance(study_type, str) or not study_type.strip(): raise ValueError("study_type must be non-empty for fingerprinting.")
    payload = {"fingerprint_schema": "gridforge.study-case-inputs", "fingerprint_version": 1, "study_type": study_type.strip(), "configuration": _canonical_study_value(configuration)}
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _freeze_study_value(value: Any) -> Any:
    """Freeze Study Case configuration without converting typed Core/Analysis contracts."""
    if isinstance(value, Mapping):
        return MappingProxyType({key: _freeze_study_value(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze_study_value(item) for item in value)
    if isinstance(value, (set, frozenset)):
        return frozenset(_freeze_study_value(item) for item in value)
    return value


def _validate_study_case_configuration(study_type: str, configuration: Mapping[str, Any]) -> None:
    """Validate the existing typed study configuration contract at the Application boundary."""
    typed = configuration.get("configuration")
    if study_type == "power_flow" and not isinstance(typed, PowerFlowStudyConfiguration):
        raise TypeError("power_flow Study Case requires PowerFlowStudyConfiguration.")
    if study_type == "short_circuit" and not isinstance(typed, ShortCircuitStudyConfiguration):
        raise TypeError("short_circuit Study Case requires ShortCircuitStudyConfiguration.")
    if study_type == "transient_stability" and not isinstance(typed, TransientStabilityStudyConfiguration):
        raise TypeError("transient_stability Study Case requires TransientStabilityStudyConfiguration.")
    if study_type == "protection" and not isinstance(typed, ProtectionStudyConfiguration):
        raise TypeError("protection Study Case requires ProtectionStudyConfiguration.")
    if study_type == "contingency" and not isinstance(typed, PowerFlowStudyConfiguration):
        raise TypeError("contingency Study Case requires its existing PowerFlowStudyConfiguration contract.")


@dataclass(frozen=True, slots=True)
class StudyCaseDefinition:
    """Immutable Application-owned definition of a runnable Study Case."""

    study_id: UUID
    project_id: str
    activation_generation: int
    source_revision: ProjectRevision
    study_type: str
    configuration: Mapping[str, Any]
    display_name: str = ""
    case_revision: int = 1
    case_fingerprint: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.study_id, UUID):
            raise TypeError("study_id must be a UUID.")
        if not isinstance(self.project_id, str) or not self.project_id.strip():
            raise ValueError("project_id must be non-empty.")
        if not isinstance(self.activation_generation, int) or isinstance(self.activation_generation, bool) or self.activation_generation < 1:
            raise ValueError("activation_generation must be a positive integer.")
        if not isinstance(self.source_revision, ProjectRevision):
            raise TypeError("source_revision must be ProjectRevision.")
        study_type = str(self.study_type).strip()
        if not study_type:
            raise ValueError("study_type must be non-empty.")
        if not isinstance(self.configuration, Mapping):
            raise TypeError("configuration must be a mapping.")
        _validate_study_case_configuration(study_type, self.configuration)
        object.__setattr__(self, "project_id", self.project_id.strip())
        object.__setattr__(self, "study_type", study_type)
        object.__setattr__(self, "configuration", _freeze_study_value(self.configuration))
        if isinstance(self.case_revision, bool) or not isinstance(self.case_revision, int) or self.case_revision < 1: raise ValueError("Study Case revision must be positive.")
        expected_fingerprint = study_case_fingerprint(study_type, self.configuration)
        if self.case_fingerprint and self.case_fingerprint != expected_fingerprint: raise ValueError("Study Case fingerprint does not match its authored configuration.")
        object.__setattr__(self, "case_fingerprint", expected_fingerprint)
        name = str(self.display_name).strip() or f"{study_type.replace('_', ' ').title()} Study"
        object.__setattr__(self, "display_name", name)

    @classmethod
    def from_request(cls, request: "StudyRequest") -> "StudyCaseDefinition":
        return cls(
            study_id=request.study_id,
            project_id=request.project_id,
            activation_generation=request.activation_generation,
            source_revision=request.source_revision,
            study_type=request.study_type,
            configuration=request.configuration,
        )


@dataclass(frozen=True, slots=True)
class StudyExecutionManifest:
    """Immutable execution identity and solver-provenance envelope.

    Provider records are populated only by execution paths that resolve and
    instantiate providers. Built-in handlers explicitly retain not_reported.
    """
    study_id: UUID
    project_id: str
    activation_generation: int
    study_type: str
    source_revision: ProjectRevision
    topology_revision: int
    solver_provenance_status: str = "not_reported"
    solver_resolutions: tuple[Mapping[str, Any], ...] = ()
    manifest_version: int = 1
    draft_document_id: str | None = None
    draft_snapshot_id: str | None = None
    draft_revision: int | None = None
    case_revision: int | None = None
    case_fingerprint: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.study_id, UUID):
            raise TypeError("manifest study_id must be a UUID.")
        if not isinstance(self.project_id, str) or not self.project_id.strip():
            raise ValueError("manifest project_id must be non-empty.")
        if not isinstance(self.activation_generation, int) or isinstance(self.activation_generation, bool) or self.activation_generation < 1:
            raise ValueError("manifest activation_generation must be positive.")
        if not isinstance(self.study_type, str) or not self.study_type.strip():
            raise ValueError("manifest study_type must be non-empty.")
        if not isinstance(self.source_revision, ProjectRevision):
            raise TypeError("manifest source_revision must be ProjectRevision.")
        if not isinstance(self.topology_revision, int) or isinstance(self.topology_revision, bool) or self.topology_revision < 0:
            raise ValueError("manifest topology_revision must be non-negative.")
        if isinstance(self.manifest_version, bool) or not isinstance(self.manifest_version, int) or self.manifest_version != 1:
            raise ValueError("unsupported StudyExecutionManifest version.")
        if self.case_revision is not None and (isinstance(self.case_revision, bool) or not isinstance(self.case_revision, int) or self.case_revision < 1): raise ValueError("manifest case_revision must be positive when supplied.")
        if self.case_fingerprint is not None and (not isinstance(self.case_fingerprint, str) or len(self.case_fingerprint) != 64 or any(ch not in "0123456789abcdef" for ch in self.case_fingerprint)): raise ValueError("manifest case_fingerprint must be a lowercase SHA-256 digest when supplied.")
        if (self.case_revision is None) != (self.case_fingerprint is None): raise ValueError("Study Case revision and fingerprint provenance must be supplied together.")
        if self.solver_provenance_status not in {"not_reported", "recorded"}:
            raise ValueError("invalid solver provenance status.")
        if not isinstance(self.solver_resolutions, tuple):
            raise TypeError("solver_resolutions must be a tuple.")
        if any(not isinstance(item, Mapping) for item in self.solver_resolutions):
            raise TypeError("each solver resolution must be a mapping.")
        if self.solver_provenance_status == "not_reported" and self.solver_resolutions:
            raise ValueError("unreported solver provenance cannot contain resolutions.")
        if self.solver_provenance_status == "recorded" and not self.solver_resolutions:
            raise ValueError("recorded solver provenance requires resolution records.")
        object.__setattr__(self, "project_id", self.project_id.strip())
        object.__setattr__(self, "study_type", self.study_type.strip())
        object.__setattr__(self, "solver_resolutions", tuple(_freeze_study_value(item) for item in self.solver_resolutions))


@dataclass(frozen=True, slots=True)
class StudyResult:
    """Immutable Application study result registration."""

    study_id: UUID
    project_id: str
    activation_generation: int
    source_revision: ProjectRevision
    study_type: str
    status: str
    value: Any = None
    message: str = ""
    metadata: Mapping[str, Any] = field(default_factory=dict)
    draft_document_id: str | None = None
    draft_snapshot_id: str | None = None
    draft_revision: int | None = None
    execution_manifest: StudyExecutionManifest | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.study_id, UUID):
            raise TypeError("study_id must be a UUID.")
        if not isinstance(self.project_id, str) or not self.project_id.strip():
            raise ValueError("project_id must be a non-empty string.")
        if not isinstance(self.activation_generation, int) or isinstance(self.activation_generation, bool) or self.activation_generation < 1:
            raise ValueError("activation_generation must be a positive integer.")
        if not isinstance(self.source_revision, ProjectRevision):
            raise TypeError("source_revision must be ProjectRevision.")
        if not isinstance(self.study_type, str) or not self.study_type.strip():
            raise ValueError("study_type must be a non-empty string.")
        if self.status not in {"completed", "failed", "cancelled"}:
            raise ValueError("status must be completed, failed, or cancelled.")
        object.__setattr__(self, "project_id", self.project_id.strip())
        object.__setattr__(self, "study_type", self.study_type.strip())
        draft_scope = (self.draft_document_id, self.draft_snapshot_id, self.draft_revision)
        if any(value is not None for value in draft_scope):
            if not all(value is not None for value in draft_scope):
                raise ValueError("Draft StudyResult requires document, snapshot, and revision provenance together.")
            for name in ("draft_document_id", "draft_snapshot_id"):
                value = getattr(self, name)
                if not isinstance(value, str) or not value.strip():
                    raise ValueError(f"{name} must be a non-empty string.")
                object.__setattr__(self, name, value.strip())
            if isinstance(self.draft_revision, bool) or not isinstance(self.draft_revision, int) or self.draft_revision < 0:
                raise ValueError("draft_revision must be a non-negative integer.")
        if self.execution_manifest is not None:
            if not isinstance(self.execution_manifest, StudyExecutionManifest):
                raise TypeError("execution_manifest must be StudyExecutionManifest or None.")
            manifest = self.execution_manifest
            if (manifest.study_id, manifest.project_id, manifest.activation_generation, manifest.study_type, manifest.source_revision) != (self.study_id, self.project_id.strip(), self.activation_generation, self.study_type.strip(), self.source_revision):
                raise ValueError("StudyExecutionManifest identity does not match StudyResult.")
            if (manifest.draft_document_id, manifest.draft_snapshot_id, manifest.draft_revision) != (self.draft_document_id, self.draft_snapshot_id, self.draft_revision):
                raise ValueError("StudyExecutionManifest draft provenance does not match StudyResult.")
        object.__setattr__(self, "message", str(self.message))
        object.__setattr__(self, "metadata", _freeze_study_value(self.metadata))


class StudyResultPersistenceError(RuntimeError):
    """Raised when a completed study cannot be durably archived."""


class StudyCancellationToken:
    """Cooperative cancellation state supplied to long-running study handlers.

    Cancellation and completion are coordinated by StudyService under its
    lock. Once finish() has linearized the terminal outcome, cancel() refuses
    late requests instead of reporting cancellation that cannot affect result.
    """

    def __init__(self) -> None:
        self._cancelled = False
        self._finished = False
        self._lock = Lock()

    @property
    def cancelled(self) -> bool:
        with self._lock:
            return self._cancelled

    def cancel(self) -> bool:
        """Request cancellation; return False once a terminal outcome is fixed."""
        with self._lock:
            if self._finished:
                return False
            self._cancelled = True
            return True

    def finish(self) -> bool:
        """Atomically mark terminal state and return whether cancellation won."""
        with self._lock:
            self._finished = True
            return self._cancelled


StudyHandler = Callable[[StudyRequest, StudyExecutionContext, StudyCancellationToken], Any]


class StudyService:
    """Single Application-owned study execution/orchestration boundary."""

    def __init__(self, event_bus: ApplicationEventBus, *, max_workers: int = 2) -> None:
        if not isinstance(event_bus, ApplicationEventBus):
            raise TypeError("event_bus must be an ApplicationEventBus.")
        self._event_bus = event_bus
        self._handlers: dict[str, StudyHandler] = {}
        self._results: dict[tuple[str, int, UUID], StudyResult] = {}
        self._tokens: dict[tuple[str, int, UUID], StudyCancellationToken] = {}
        self._result_persister: Callable[[StudyResult], Any] | None = None
        self._result_scope_validator: Callable[[StudyRequest, StudyExecutionContext], bool] | None = None
        self._solver_composition_factory: Callable[[StudyExecutionContext], Any] | None = None
        # Counts by study type prevent teardown while any execution is active.
        self._active_study_types: dict[str, int] = {}
        self._lock = RLock()
        if not isinstance(max_workers, int) or isinstance(max_workers, bool) or max_workers < 1:
            raise ValueError("max_workers must be a positive integer.")
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="gridforge-study")
        self._shutdown = False

    @property
    def registered_study_types(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(self._handlers)

    @staticmethod
    def _event_metadata(request: StudyRequest, *, status: str | None = None, error: str | None = None) -> dict[str, Any]:
        metadata: dict[str, Any] = {
            "study_id": str(request.study_id),
            "study_type": request.study_type,
            "project_id": request.project_id,
            "activation_generation": request.activation_generation,
            "model_revision": request.source_revision.model_revision,
            "topology_revision": request.source_revision.topology_revision,
            "presentation_revision": request.source_revision.presentation_revision,
            "persisted_revision": request.source_revision.persisted_revision,
        }
        if request.case_revision is not None:
            metadata["case_revision"] = request.case_revision
            metadata["case_fingerprint"] = request.case_fingerprint
        if request.draft_snapshot_id is not None:
            metadata.update({
                "draft_document_id": request.draft_document_id,
                "draft_snapshot_id": request.draft_snapshot_id,
                "draft_revision": request.draft_revision,
            })
        if status is not None:
            metadata["status"] = status
        if error is not None:
            metadata["error"] = error
        return metadata

    def set_result_persister(self, persister: Callable[[StudyResult], Any] | None) -> None:
        """Configure durable terminal-result persistence before study execution."""
        if persister is not None and not callable(persister):
            raise TypeError("persister must be callable or None.")
        with self._lock:
            if self._tokens:
                raise RuntimeError("Cannot change Study Result persistence while studies are active.")
            self._result_persister = persister

    def set_solver_composition_factory(self, factory: Callable[[StudyExecutionContext], Any] | None) -> None:
        """Install Application authority for execution-local solver compositions."""
        if factory is not None and not callable(factory):
            raise TypeError("solver composition factory must be callable or None.")
        with self._lock:
            if self._tokens:
                raise RuntimeError("Cannot replace solver composition factory while studies are active.")
            self._solver_composition_factory = factory

    def set_result_scope_validator(
        self,
        validator: Callable[[StudyRequest, StudyExecutionContext], bool] | None,
    ) -> None:
        """Configure the fail-closed freshness guard for draft study results."""
        if validator is not None and not callable(validator):
            raise TypeError("validator must be callable or None.")
        with self._lock:
            if self._tokens:
                raise RuntimeError("Cannot change Study Result freshness validation while studies are active.")
            self._result_scope_validator = validator

    def _draft_scope_is_current(
        self,
        request: StudyRequest,
        execution_context: StudyExecutionContext,
    ) -> bool:
        if request.draft_snapshot_id is None:
            return True
        validator = self._result_scope_validator
        if validator is None:
            return False
        try:
            return validator(request, execution_context) is True
        except Exception:
            return False

    def _persist_result(self, result: StudyResult) -> None:
        persister = self._result_persister
        if persister is not None:
            persister(result)

    def register(self, study_type: str, handler: StudyHandler) -> None:
        if not isinstance(study_type, str) or not study_type.strip():
            raise ValueError("study_type must be a non-empty string.")
        if not callable(handler):
            raise TypeError("handler must be callable.")
        key = study_type.strip()
        with self._lock:
            if key in self._handlers:
                raise ValueError(f"Study type already registered: {key!r}")
            self._handlers[key] = handler

    def unregister(self, study_type: str, handler: StudyHandler | None = None) -> bool:
        """Remove an idle registration, optionally guarded by handler identity.

        A stale plugin instance cannot remove a replacement registration, and
        teardown cannot remove a handler while its study type is executing.
        """
        if not isinstance(study_type, str) or not study_type.strip():
            raise ValueError("study_type must be a non-empty string.")
        if handler is not None and not callable(handler):
            raise TypeError("handler must be callable when supplied.")
        key = study_type.strip()
        with self._lock:
            if key not in self._handlers:
                return False
            if handler is not None and self._handlers.get(key) is not handler:
                return False
            if self._active_study_types.get(key, 0):
                raise RuntimeError(f"Cannot unregister active study type: {key!r}")
            del self._handlers[key]
            return True

    def submit(self, request: StudyRequest, execution_context: StudyExecutionContext) -> Future[StudyResult]:
        """Queue a provenance-bound study on the canonical Application scheduler."""
        if not isinstance(request, StudyRequest) or not isinstance(execution_context, StudyExecutionContext):
            raise TypeError("submit requires a StudyRequest and StudyExecutionContext.")
        if (execution_context.project_id != request.project_id
                or execution_context.activation_generation != request.activation_generation
                or execution_context.source_revision != request.source_revision
                or execution_context.draft_document_id != request.draft_document_id
                or execution_context.draft_snapshot_id != request.draft_snapshot_id
                or execution_context.draft_revision != request.draft_revision):
            raise ValueError("Study execution context does not match StudyRequest provenance.")
        if request.draft_snapshot_id is not None and self._result_scope_validator is None:
            raise RuntimeError("Draft study execution requires a configured result freshness validator.")
        key = (request.project_id, request.activation_generation, request.study_id)
        token = StudyCancellationToken()
        with self._lock:
            if self._shutdown:
                raise RuntimeError("StudyService scheduler is shut down.")
            if request.study_type not in self._handlers:
                raise KeyError(f"No study handler registered for {request.study_type!r}.")
            if key in self._tokens:
                raise ValueError(f"Study is already active: {request.study_id}")
            self._tokens[key] = token
            self._active_study_types[request.study_type] = self._active_study_types.get(request.study_type, 0) + 1
            try:
                # Publish queued before scheduling so a fast worker cannot
                # overtake the lifecycle event with StudyStarted.
                self._event_bus.publish(
                    StudyQueued(metadata=self._event_metadata(request, status="queued"))
                )
                return self._executor.submit(self.execute, request, execution_context, _reserved_token=token)
            except BaseException as exc:
                self._tokens.pop(key, None)
                count = self._active_study_types.get(request.study_type, 0)
                if count <= 1:
                    self._active_study_types.pop(request.study_type, None)
                else:
                    self._active_study_types[request.study_type] = count - 1
                self._event_bus.publish(
                    StudyFailed(metadata=self._event_metadata(
                        request, status="failed", error=f"Study submission failed: {exc}"
                    ))
                )
                raise

    def execute(self, request: StudyRequest, execution_context: StudyExecutionContext, *, _reserved_token: StudyCancellationToken | None = None) -> StudyResult:
        if not isinstance(request, StudyRequest):
            raise TypeError("request must be a StudyRequest.")
        if not isinstance(execution_context, StudyExecutionContext):
            raise TypeError("execution_context must be StudyExecutionContext.")
        if execution_context.project_id != request.project_id or execution_context.activation_generation != request.activation_generation:
            raise ValueError("Study execution context does not match StudyRequest scope.")
        if execution_context.source_revision != request.source_revision:
            raise ValueError("Study execution context does not match StudyRequest revision.")
        if (
            execution_context.draft_document_id != request.draft_document_id
            or execution_context.draft_snapshot_id != request.draft_snapshot_id
            or execution_context.draft_revision != request.draft_revision
        ):
            raise ValueError("Study execution context does not match StudyRequest draft provenance.")
        if request.draft_snapshot_id is not None and self._result_scope_validator is None:
            raise RuntimeError("Draft study execution requires a configured result freshness validator.")
        key = (request.project_id, request.activation_generation, request.study_id)

        def partial_provenance(partial: object | None) -> Mapping[str, Any]:
            provenance = getattr(partial, "provenance", {})
            return provenance if isinstance(provenance, Mapping) else {}

        def last_valid_time(partial: object | None) -> float | None:
            samples = getattr(partial, "time", None)
            if samples is None:
                return None
            try:
                if len(samples) == 0:
                    return None
                return float(samples[-1])
            except (TypeError, ValueError, IndexError):
                return None

        token = _reserved_token or StudyCancellationToken()
        with self._lock:
            if self._shutdown and _reserved_token is None:
                raise RuntimeError("StudyService scheduler is shut down.")
            handler = self._handlers.get(request.study_type)
            if handler is None:
                raise KeyError(f"No study handler registered for {request.study_type!r}.")
            if _reserved_token is None:
                if key in self._tokens:
                    raise ValueError(f"Study is already active: {request.study_id}")
                self._tokens[key] = token
                self._active_study_types[request.study_type] = self._active_study_types.get(request.study_type, 0) + 1
            elif self._tokens.get(key) is not token:
                raise RuntimeError("Reserved Study cancellation token lost its active scope.")

        terminal_result_committed = False
        solver_composition = None
        composition_closed = False

        def build_execution_manifest() -> StudyExecutionManifest:
            records = solver_composition.resolution_records if solver_composition is not None else ()
            return StudyExecutionManifest(
                study_id=request.study_id,
                project_id=request.project_id,
                activation_generation=request.activation_generation,
                study_type=request.study_type,
                source_revision=request.source_revision,
                topology_revision=execution_context.topology_snapshot.topology_revision,
                solver_provenance_status="recorded" if records else "not_reported",
                solver_resolutions=tuple(records),
                draft_document_id=request.draft_document_id,
                draft_snapshot_id=request.draft_snapshot_id,
                draft_revision=request.draft_revision,
                case_revision=request.case_revision,
                case_fingerprint=request.case_fingerprint,
            )

        try:
            if request.draft_snapshot_id is not None and not self._draft_scope_is_current(request, execution_context):
                raise ValueError(
                    "DraftNetwork changed while the study was queued; refresh the active SLD draft and retry."
                )
            if token.cancelled:
                value = None
            else:
                factory = self._solver_composition_factory
                handler_context = execution_context
                if factory is not None:
                    solver_composition = factory(execution_context)
                    handler_context = replace(execution_context, solver_composition=solver_composition)
                self._event_bus.publish(StudyStarted(metadata=self._event_metadata(request, status="started")))
                value = handler(request, handler_context, token)
                if solver_composition is not None:
                    solver_composition.close()
                    composition_closed = True
            with self._lock:
                cancelled = token.finish()
            stale_draft = (
                request.draft_snapshot_id is not None
                and not self._draft_scope_is_current(request, execution_context)
            )
            retained_value = (
                value
                if partial_provenance(value).get("execution_status") in {"completed", "cancelled", "failed"}
                else None
            )
            execution_manifest = build_execution_manifest()
            result = StudyResult(
                study_id=request.study_id,
                project_id=request.project_id,
                activation_generation=request.activation_generation,
                source_revision=request.source_revision,
                study_type=request.study_type,
                status="cancelled" if cancelled else ("failed" if stale_draft else "completed"),
                # A cooperative handler may return a valid partial trajectory
                # when cancellation is observed. Keep that evidence while the
                # terminal lifecycle status remains cancelled.
                value=(
                    None if stale_draft else
                    retained_value if cancelled else value
                ),
                message=(
                    "DraftNetwork changed while the study was running; numerical and partial results were discarded."
                    if stale_draft else (
                        "Study cancelled; partial execution evidence retained."
                        if cancelled and retained_value is not None
                        else ("Study cancelled." if cancelled else "")
                    )
                ),
                metadata=(
                    {
                        "partial_result_available": retained_value is not None,
                        "execution_status": str(partial_provenance(retained_value).get("execution_status", "cancelled")),
                        "trajectory_status": str(partial_provenance(retained_value).get("trajectory_status", "interrupted")),
                        "last_valid_time": last_valid_time(retained_value),
                        "termination": (
                            dict(partial_provenance(retained_value).get("termination", {}))
                            if partial_provenance(retained_value).get("termination")
                            else {
                                "status": "cancelled",
                                "reason": "cancellation_requested",
                                "stage": "handler_return",
                                "failing_time": last_valid_time(retained_value),
                                "diagnostic_message": "Study cancelled at a committed solver boundary.",
                            }
                        ),
                        "event_schedule": tuple(partial_provenance(retained_value).get("event_schedule", ())),
                    }
                    if cancelled and not stale_draft else {}
                ) | (
                    {"draft_snapshot_stale": True, "result_discarded": True}
                    if stale_draft else {}
                ),
                draft_document_id=request.draft_document_id,
                draft_snapshot_id=request.draft_snapshot_id,
                draft_revision=request.draft_revision,
                execution_manifest=execution_manifest,
            )
            try:
                self._persist_result(result)
            except Exception as persistence_exc:
                if getattr(persistence_exc, "record_committed", False) is True:
                    # The archive entry is already atomically visible. Do not
                    # rewrite a completed electrical result as a solver failure
                    # merely because the directory fsync could not be confirmed.
                    metadata = dict(result.metadata)
                    metadata["archive_durability"] = "uncertain"
                    metadata["archive_record_id"] = str(getattr(persistence_exc, "record_id", ""))
                    metadata["archive_warning"] = str(persistence_exc)
                    result = StudyResult(
                        study_id=result.study_id,
                        project_id=result.project_id,
                        activation_generation=result.activation_generation,
                        source_revision=result.source_revision,
                        study_type=result.study_type,
                        status=result.status,
                        value=result.value,
                        message=result.message,
                        metadata=metadata,
                        draft_document_id=result.draft_document_id,
                        draft_snapshot_id=result.draft_snapshot_id,
                        draft_revision=result.draft_revision,
                        execution_manifest=result.execution_manifest,
                    )
                    with self._lock:
                        self._results[key] = result
                    terminal_result_committed = True
                    archive_metadata = {
                        **self._event_metadata(request, status=result.status),
                        "archive_durability": "uncertain",
                        "archive_record_id": str(getattr(persistence_exc, "record_id", "")),
                        "archive_warning": str(persistence_exc),
                    }
                    if result.status == "failed":
                        self._event_bus.publish(StudyFailed(metadata={**archive_metadata, "error": result.message}))
                    elif result.status == "cancelled":
                        self._event_bus.publish(StudyCancelled(metadata=archive_metadata))
                    else:
                        self._event_bus.publish(StudyCompleted(metadata=archive_metadata))
                    return result
                failure = StudyResult(
                    study_id=request.study_id,
                    project_id=request.project_id,
                    activation_generation=request.activation_generation,
                    source_revision=request.source_revision,
                    study_type=request.study_type,
                    status="failed",
                    message=f"Durable Study Result persistence failed: {type(persistence_exc).__name__}: {persistence_exc}",
                    draft_document_id=request.draft_document_id,
                    draft_snapshot_id=request.draft_snapshot_id,
                    draft_revision=request.draft_revision,
                    execution_manifest=build_execution_manifest(),
                )
                with self._lock:
                    self._results[key] = failure
                self._event_bus.publish(
                    StudyFailed(metadata=self._event_metadata(request, status="failed", error=failure.message))
                )
                raise StudyResultPersistenceError(failure.message) from persistence_exc
            with self._lock:
                self._results[key] = result
            terminal_result_committed = True
            if cancelled:
                self._event_bus.publish(StudyCancelled(metadata=self._event_metadata(request, status="cancelled")))
            elif stale_draft:
                self._event_bus.publish(
                    StudyFailed(metadata=self._event_metadata(request, status="failed", error=result.message))
                )
            else:
                self._event_bus.publish(StudyCompleted(metadata=self._event_metadata(request, status="completed")))
            return result
        except StudyResultPersistenceError:
            raise
        except Exception as exc:
            if solver_composition is not None and not composition_closed:
                try:
                    solver_composition.close()
                    composition_closed = True
                except Exception as cleanup_exc:
                    exc = RuntimeError(
                        f"{exc}; Study solver composition cleanup failed: "
                        f"{type(cleanup_exc).__name__}: {cleanup_exc}"
                    )
            if terminal_result_committed:
                # A terminal event-bus failure cannot rewrite an already
                # archived numerical outcome as a solver failure.
                raise
            # A cancellation request may race with a solver exception. Resolve
            # the terminal state atomically and persist the resulting outcome.
            with self._lock:
                cancelled = token.finish()
            stale_draft = (
                request.draft_snapshot_id is not None
                and not self._draft_scope_is_current(request, execution_context)
            )
            result = StudyResult(
                study_id=request.study_id,
                project_id=request.project_id,
                activation_generation=request.activation_generation,
                source_revision=request.source_revision,
                study_type=request.study_type,
                status="cancelled" if cancelled else "failed",
                # Preserve a solver-provided partial result even when a
                # concurrent cancellation request wins terminal linearization.
                value=None if stale_draft else getattr(exc, "partial_result", None),
                message=(
                    "DraftNetwork changed while the study was running; partial and numerical results were discarded."
                    if stale_draft else (
                        "Study cancelled after a solver/handler termination; partial execution evidence retained."
                        if cancelled and getattr(exc, "partial_result", None) is not None
                        else ("Study cancelled." if cancelled else str(exc))
                    )
                ),
                metadata=(
                    {
                        "partial_result_available": getattr(exc, "partial_result", None) is not None,
                        "execution_status": str(partial_provenance(getattr(exc, "partial_result", None)).get("execution_status", "cancelled" if cancelled else "failed")),
                        "trajectory_status": str(partial_provenance(getattr(exc, "partial_result", None)).get("trajectory_status", "interrupted" if cancelled else "incomplete")),
                        "last_valid_time": last_valid_time(getattr(exc, "partial_result", None)),
                        "event_schedule": tuple(
                            partial_provenance(getattr(exc, "partial_result", None)).get("event_schedule", ())
                        ),
                        "termination": {
                            "status": "cancelled" if cancelled else "failed",
                            "reason": "cancellation_requested" if cancelled else "handler_exception",
                            "stage": getattr(exc, "failing_stage", "handler_execution"),
                            "termination_reason": getattr(exc, "termination_reason", "handler_exception"),
                            "failing_time": getattr(exc, "failing_time", None),
                            "exception_type": getattr(exc, "cause_type", None) or type(exc).__name__,
                            "diagnostic_message": getattr(exc, "diagnostic_message", str(exc)),
                        },
                    }
                    if not stale_draft else {}
                ) | (
                    {"draft_snapshot_stale": True, "result_discarded": True}
                    if stale_draft else {}
                ),
                draft_document_id=request.draft_document_id,
                draft_snapshot_id=request.draft_snapshot_id,
                draft_revision=request.draft_revision,
                execution_manifest=build_execution_manifest(),
            )
            try:
                self._persist_result(result)
            except Exception as persistence_exc:
                result = StudyResult(
                    study_id=request.study_id,
                    project_id=request.project_id,
                    activation_generation=request.activation_generation,
                    source_revision=request.source_revision,
                    study_type=request.study_type,
                    status=result.status,
                    value=result.value,
                    message=f"{result.message} Durable archive write also failed: {type(persistence_exc).__name__}: {persistence_exc}",
                    metadata={
                        **dict(result.metadata),
                        "archive_write_failed": True,
                        "archive_failure": f"{type(persistence_exc).__name__}: {persistence_exc}",
                    },
                    draft_document_id=result.draft_document_id,
                    draft_snapshot_id=result.draft_snapshot_id,
                    draft_revision=result.draft_revision,
                    execution_manifest=result.execution_manifest,
                )
            with self._lock:
                self._results[key] = result
            if cancelled:
                self._event_bus.publish(StudyCancelled(metadata=self._event_metadata(request, status="cancelled")))
                return result
            self._event_bus.publish(
                StudyFailed(metadata=self._event_metadata(request, status="failed", error=result.message))
            )
            raise
        finally:
            with self._lock:
                self._tokens.pop(key, None)
                active_count = self._active_study_types.get(request.study_type, 0)
                if active_count <= 1:
                    self._active_study_types.pop(request.study_type, None)
                else:
                    self._active_study_types[request.study_type] = active_count - 1

    def shutdown(self, *, wait: bool = True) -> None:
        """Stop accepting work and allow repeated calls to drain the scheduler.

        A non-blocking shutdown may be followed by a blocking shutdown during
        retryable application teardown. ThreadPoolExecutor permits repeated
        shutdown calls; returning early after the first call would strand that
        later drain request while worker threads are still active.
        """
        with self._lock:
            first_shutdown = not self._shutdown
            self._shutdown = True
            tokens = tuple(self._tokens.values()) if first_shutdown else ()
        for token in tokens:
            token.cancel()
        # Always delegate: wait=True must join workers even if an earlier
        # wait=False call already closed submission.
        self._executor.shutdown(wait=wait, cancel_futures=False)

    @property
    def has_active_studies(self) -> bool:
        with self._lock:
            return bool(self._tokens)

    def ensure_no_active_studies(self) -> None:
        with self._lock:
            if self._tokens:
                scopes = ", ".join(
                    f"{project_id}:{generation}:{study_id}"
                    for project_id, generation, study_id in self._tokens
                )
                raise RuntimeError(f"Project transition blocked by active study scope(s): {scopes}")

    def cancel(self, study_id: UUID, *, project_id: str, activation_generation: int) -> bool:
        with self._lock:
            token = self._tokens.get((project_id, activation_generation, study_id))
            if token is None:
                return False
            return token.cancel()

    def get_result(self, study_id: UUID, *, project_id: str, activation_generation: int) -> StudyResult | None:
        with self._lock:
            return self._results.get((project_id, activation_generation, study_id))

    def results(self, *, project_id: str | None = None, activation_generation: int | None = None) -> tuple[StudyResult, ...]:
        with self._lock:
            values = tuple(self._results.values())
        if project_id is None and activation_generation is None:
            return values
        return tuple(result for result in values if (project_id is None or result.project_id == project_id) and (activation_generation is None or result.activation_generation == activation_generation))


__all__ = [
    "StudyExecutionContext",
    "StudyRequest",
    "StudyCaseDefinition",
    "StudyResult",
    "StudyResultPersistenceError",
    "StudyCancellationToken",
    "StudyHandler",
    "StudyService",
]
