# ============================================================
# File: core/application/project_lifecycle.py
# GridForge V2 — Application Project Lifecycle Service
# Author: Subhendu Mishra
# ============================================================

"""Application-owned project lifecycle coordination."""

from __future__ import annotations

from pathlib import Path
from copy import deepcopy
from dataclasses import dataclass
from typing import Any, Callable, Mapping
from uuid import uuid4

from core.persistence.project_package import normalize_package_path
from core.persistence.project_persistence import LoadedProject
from core.protection.project_configuration import ProtectionProjectConfigurationSnapshot

from .project import ProjectContext
from .project_presentation import ProjectPresentationCollection

ProjectLoader = Callable[[Path], LoadedProject]
ProjectSaver = Callable[..., None]
ProjectDuplicator = Callable[..., ProjectContext]


def _snapshot_value(value: Any) -> Any:
    """Return a stable value representation for detached persistence snapshots."""
    to_dict = getattr(value, "to_dict", None)
    if callable(to_dict):
        return _snapshot_value(to_dict())
    if isinstance(value, Mapping):
        return tuple(
            sorted(
                ((str(key), _snapshot_value(item)) for key, item in value.items()),
                key=lambda pair: pair[0],
            )
        )
    if isinstance(value, (tuple, list)):
        return tuple(_snapshot_value(item) for item in value)
    if isinstance(value, (set, frozenset)):
        return frozenset(_snapshot_value(item) for item in value)
    return value


ProtectionSnapshotProvider = Callable[[str, int], ProtectionProjectConfigurationSnapshot]
NetworkFactory = Callable[[], Any]
NetworkActivator = Callable[[Any], Callable[[], None] | None]
PresentationFactory = Callable[[ProjectContext], Any]
PresentationSerializer = Callable[[Any], Mapping[str, Any]]
PresentationDeserializer = Callable[[Mapping[str, Any]], Any]
ProjectStateActivator = Callable[
    [ProjectContext | None, LoadedProject | None, Any, int],
    Callable[[], None] | None,
]
ProjectStateValidator = Callable[[ProjectContext, LoadedProject | None, Any, Any], None]
PresentationActivator = Callable[[ProjectContext | None, Any | None], Callable[[], None] | None]
PresentationCollectionSerializer = Callable[[ProjectPresentationCollection], Mapping[str, Any]]
PresentationCollectionDeserializer = Callable[[Mapping[str, Any]], ProjectPresentationCollection]
PresentationCollectionActivator = Callable[[ProjectContext | None, ProjectPresentationCollection | None], Callable[[], None] | None]
PresentationCollectionSnapshotProvider = Callable[[], ProjectPresentationCollection]
ProtectionRuntimeSnapshotProvider = Callable[[str, int], tuple[Mapping[str, Any], ...]]

POST_NETWORK_ACTIVATION_READ_ONLY_AUDIT = "READ_ONLY_ACTIVATION_AUDIT"
PERSISTENT_RECONCILIATION_TRANSACTION = "PERSISTENT_RECONCILIATION_TRANSACTION"


@dataclass(frozen=True, slots=True)
class PresentationConfigurationSnapshot:
    factory: PresentationFactory | None
    serializer: PresentationSerializer | None
    deserializer: PresentationDeserializer | None
    activator: PresentationActivator | None
    collection_serializer: PresentationCollectionSerializer | None
    collection_deserializer: PresentationCollectionDeserializer | None
    collection_activator: PresentationCollectionActivator | None
    collection_snapshot_provider: PresentationCollectionSnapshotProvider | None


class ProjectLifecycleService:
    """Own the single Application project activation transaction boundary."""

    def __init__(
        self,
        *,
        network: Any,
        network_factory: NetworkFactory,
        activate_network: NetworkActivator,
        context: ProjectContext | None = None,
        loader: ProjectLoader | None = None,
        saver: ProjectSaver | None = None,
        project_duplicator: ProjectDuplicator | None = None,
        presentation: Any = None,
        presentation_factory: PresentationFactory | None = None,
        serialize_presentation: PresentationSerializer | None = None,
        deserialize_presentation: PresentationDeserializer | None = None,
        project_state_activator: ProjectStateActivator | None = None,
        project_state_validator: ProjectStateValidator | None = None,
        presentation_activator: PresentationActivator | None = None,
        presentation_collection_serializer: PresentationCollectionSerializer | None = None,
        presentation_collection_deserializer: PresentationCollectionDeserializer | None = None,
        presentation_collection_activator: PresentationCollectionActivator | None = None,
        presentation_collection_snapshot_provider: PresentationCollectionSnapshotProvider | None = None,
        protection_snapshot_provider: ProtectionSnapshotProvider | None = None,
        protection_runtime_snapshot_provider: ProtectionRuntimeSnapshotProvider | None = None,
    ) -> None:
        if network is None:
            raise ValueError("network is required.")
        if not callable(network_factory):
            raise TypeError("network_factory must be callable.")
        if not callable(activate_network):
            raise TypeError("activate_network must be callable.")
        if (serialize_presentation is None) != (deserialize_presentation is None):
            raise ValueError("serialize_presentation and deserialize_presentation must be configured together.")
        for name, callback in (
            ("project_state_activator", project_state_activator),
            ("project_state_validator", project_state_validator),
            ("presentation_activator", presentation_activator),
            ("project_duplicator", project_duplicator),
        ):
            if callback is not None and not callable(callback):
                raise TypeError(f"{name} must be callable.")

        self._network = network
        self._network_factory = network_factory
        self._activate_network = activate_network
        self._context = context
        self._loader = loader
        self._saver = saver
        self._project_duplicator = project_duplicator
        self._presentation = presentation
        self._presentation_factory = presentation_factory
        self._serialize_presentation = serialize_presentation
        self._deserialize_presentation = deserialize_presentation
        self._project_state_activator = project_state_activator
        self._project_state_validator = project_state_validator
        self._presentation_activator = presentation_activator
        self._presentation_collection_serializer = presentation_collection_serializer
        self._presentation_collection_deserializer = presentation_collection_deserializer
        self._presentation_collection_activator = presentation_collection_activator
        self._presentation_collection_snapshot_provider = presentation_collection_snapshot_provider
        self._protection_snapshot_provider = protection_snapshot_provider
        self._protection_runtime_snapshot_provider = protection_runtime_snapshot_provider
        self._control_snapshot_provider: Callable[[str, int], Any] | None = None
        self._protection_saved_snapshot: ProtectionProjectConfigurationSnapshot | None = None
        self._post_network_activator: Callable[[ProjectContext | None, LoadedProject | None, Any, int], Callable[[], None] | None] | None = None
        self._post_network_activation_mode = POST_NETWORK_ACTIVATION_READ_ONLY_AUDIT
        self._activation_generation = 1 if context is not None else 0
        self._state = "ACTIVE" if context is not None else "NO_PROJECT"
        self._rollback_error: Exception | None = None
        if self._protection_snapshot_provider is not None and context is not None:
            initial_protection_snapshot = self._protection_snapshot_provider(
                context.project_id, self._activation_generation
            )
            self._validate_protection_snapshot(
                initial_protection_snapshot, context.project_id, self._activation_generation
            )
            self._protection_saved_snapshot = initial_protection_snapshot

    @property
    def context(self) -> ProjectContext | None: return self._context
    @property
    def network(self) -> Any: return self._network
    @property
    def presentation(self) -> Any: return self._presentation
    def activate_presentation(self, presentation: Any | None) -> Any | None:
        """Switch the active in-project presentation without changing project identity."""
        if presentation is not None:
            if self._context is None:
                raise RuntimeError("Cannot activate a presentation without an active project.")
            project_id = getattr(presentation, "project_id", None)
            if project_id not in (None, self._context.project_id):
                raise ValueError("Presentation belongs to a different project.")
        previous = self._presentation
        self._presentation = presentation
        return previous

    @property
    def has_project(self) -> bool: return self._context is not None

    @property
    def protection_saved_snapshot(self) -> ProtectionProjectConfigurationSnapshot | None:
        return self._protection_saved_snapshot

    @property
    def protection_configuration_dirty(self) -> bool:
        if self._context is None or self._protection_snapshot_provider is None:
            return False
        current = self._protection_snapshot_provider(self._context.project_id, self._activation_generation)
        self._validate_protection_snapshot(current, self._context.project_id, self._activation_generation)
        return current != self._protection_saved_snapshot
    @property
    def activation_generation(self) -> int: return self._activation_generation
    @property
    def state(self) -> str: return self._state
    @property
    def rollback_error(self) -> Exception | None: return self._rollback_error

    @property
    def presentation_configured(self) -> bool:
        """Return whether this lifecycle has an explicit presentation contract."""
        return (
            self._presentation is not None
            or self._presentation_factory is not None
            or self._serialize_presentation is not None
        )

    def capture_presentation_configuration(self) -> PresentationConfigurationSnapshot:
        """Capture the exact presentation contract for transactional transition setup."""
        return PresentationConfigurationSnapshot(
            factory=self._presentation_factory,
            serializer=self._serialize_presentation,
            deserializer=self._deserialize_presentation,
            activator=self._presentation_activator,
            collection_serializer=self._presentation_collection_serializer,
            collection_deserializer=self._presentation_collection_deserializer,
            collection_activator=self._presentation_collection_activator,
            collection_snapshot_provider=self._presentation_collection_snapshot_provider,
        )

    def restore_presentation_configuration(self, snapshot: PresentationConfigurationSnapshot) -> None:
        """Restore a previously captured presentation contract without side effects."""
        if not isinstance(snapshot, PresentationConfigurationSnapshot):
            raise TypeError("snapshot must be a PresentationConfigurationSnapshot.")
        self._presentation_factory = snapshot.factory
        self._serialize_presentation = snapshot.serializer
        self._deserialize_presentation = snapshot.deserializer
        self._presentation_activator = snapshot.activator
        self._presentation_collection_serializer = snapshot.collection_serializer
        self._presentation_collection_deserializer = snapshot.collection_deserializer
        self._presentation_collection_activator = snapshot.collection_activator
        self._presentation_collection_snapshot_provider = snapshot.collection_snapshot_provider

    def configure_control_snapshot_provider(self, provider: Callable[[str, int], Any]) -> None:
        """Configure the detached Control aggregate snapshot captured at save entry."""
        if not callable(provider):
            raise TypeError("control snapshot provider must be callable.")
        self._control_snapshot_provider = provider

    def configure_protection_runtime_snapshot_provider(self, provider: ProtectionRuntimeSnapshotProvider) -> None:
        """Configure the typed ANSI 24/32 runtime-state save boundary."""
        if not callable(provider):
            raise TypeError("protection runtime snapshot provider must be callable.")
        self._protection_runtime_snapshot_provider = provider

    def configure_protection_snapshot_provider(self, provider: ProtectionSnapshotProvider) -> None:
        """Configure the Application-owned immutable Protection save boundary."""
        if not callable(provider):
            raise TypeError("protection snapshot provider must be callable.")
        self._protection_snapshot_provider = provider
        if self._context is not None:
            snapshot = provider(self._context.project_id, self._activation_generation)
            self._validate_protection_snapshot(snapshot, self._context.project_id, self._activation_generation)
            self._protection_saved_snapshot = snapshot
        else:
            self._protection_saved_snapshot = None

    @staticmethod
    def _validate_protection_snapshot(
        snapshot: ProtectionProjectConfigurationSnapshot,
        project_id: str,
        activation_generation: int,
    ) -> None:
        if snapshot is None:
            raise RuntimeError("An active project must provide a Protection configuration snapshot.")
        if not isinstance(snapshot, ProtectionProjectConfigurationSnapshot):
            raise TypeError("Protection snapshot provider must return ProtectionProjectConfigurationSnapshot.")
        if snapshot.project_id != project_id or snapshot.activation_generation != activation_generation:
            raise ValueError("Protection snapshot project/generation provenance does not match the active project.")

    def configure_project_duplicator(self, duplicator: ProjectDuplicator) -> None:
        """Configure the persistence-owned whole-project clone/fork boundary."""
        if not callable(duplicator):
            raise TypeError("project duplicator must be callable.")
        self._project_duplicator = duplicator

    def duplicate_project(
        self,
        source_path: str | Path,
        target_path: str | Path,
        *,
        mode: str = "clone",
        name: str | None = None,
        project_id: str | None = None,
    ) -> ProjectContext:
        """Duplicate a saved project package without activating or mutating either project."""
        if self._project_duplicator is None:
            raise RuntimeError("Project duplication is not configured.")
        if mode not in {"clone", "fork"}:
            raise ValueError("mode must be 'clone' or 'fork'.")
        result = self._project_duplicator(
            source_path, target_path, mode=mode, name=name, project_id=project_id
        )
        if not isinstance(result, ProjectContext):
            raise TypeError("Project duplicator must return a ProjectContext.")
        if result.path is None:
            raise ValueError("Project duplicator returned a context without a package path.")
        return result

    def configure_persistence(self, *, loader: ProjectLoader, saver: ProjectSaver) -> None:
        if not callable(loader) or not callable(saver):
            raise TypeError("loader and saver must be callable.")
        self._loader = loader
        self._saver = saver

    def configure_project_state_validator(self, validator: ProjectStateValidator) -> None:
        if not callable(validator):
            raise TypeError("validator must be callable.")
        self._project_state_validator = validator

    def compose_project_state_activator(self, activator: ProjectStateActivator) -> None:
        """Compose an Application-owned state activation before existing state consumers.

        The new activator publishes its candidate authority first so existing
        project-state composition (including ProtectionRuntime) consumes the
        candidate registry. Compensation runs in reverse order. If the existing
        activator fails before returning its rollback callback, this method
        immediately compensates the newly activated authority.
        """
        if not callable(activator):
            raise TypeError("activator must be callable.")
        previous = self._project_state_activator

        def composed(context: ProjectContext | None, loaded: LoadedProject | None, network: Any, generation: int):
            candidate_rollback = activator(context, loaded, network, generation)
            try:
                previous_rollback = previous(context, loaded, network, generation) if previous is not None else None
            except BaseException:
                if candidate_rollback is not None:
                    candidate_rollback()
                raise

            def rollback() -> None:
                try:
                    if previous_rollback is not None:
                        previous_rollback()
                finally:
                    if candidate_rollback is not None:
                        candidate_rollback()

            return rollback

        self._project_state_activator = composed

    def configure_presentation_factory(self, factory: PresentationFactory) -> None:
        if not callable(factory):
            raise TypeError("factory must be callable.")
        self._presentation_factory = factory

    def configure_presentation_contract(
        self,
        *,
        factory: PresentationFactory,
        serializer: PresentationSerializer,
        deserializer: PresentationDeserializer,
    ) -> None:
        if not callable(factory):
            raise TypeError("factory must be callable.")
        if not callable(serializer) or not callable(deserializer):
            raise TypeError("serializer and deserializer must be callable.")
        self._presentation_factory = factory
        self._serialize_presentation = serializer
        self._deserialize_presentation = deserializer

    def configure_post_network_activator(
        self,
        activator: Callable[[ProjectContext | None, LoadedProject | None, Any, int], Callable[[], None] | None],
        *,
        mode: str = POST_NETWORK_ACTIVATION_READ_ONLY_AUDIT,
    ) -> None:
        """Register the explicit post-network activation contract.

        Normal project opening is strictly READ_ONLY_ACTIVATION_AUDIT. A
        persistent reconciliation transaction must be explicitly selected by
        an Application-controlled operation and is never implied by activation.
        """
        if not callable(activator):
            raise TypeError("activator must be callable.")
        if mode not in {
            POST_NETWORK_ACTIVATION_READ_ONLY_AUDIT,
            PERSISTENT_RECONCILIATION_TRANSACTION,
        }:
            raise ValueError(f"Unsupported post-network activation mode: {mode!r}")
        self._post_network_activator = activator
        self._post_network_activation_mode = mode

    def configure_presentation_collection_snapshot_provider(self, provider: PresentationCollectionSnapshotProvider) -> None:
        """Configure the canonical live-document snapshot boundary used by save."""
        if not callable(provider):
            raise TypeError("presentation collection snapshot provider must be callable.")
        self._presentation_collection_snapshot_provider = provider

    def configure_presentation_collection_contract(self, *, serializer: PresentationCollectionSerializer, deserializer: PresentationCollectionDeserializer, activator: PresentationCollectionActivator) -> None:
        if not callable(serializer) or not callable(deserializer) or not callable(activator):
            raise TypeError("presentation collection serializer, deserializer, and activator must be callable.")
        self._presentation_collection_serializer = serializer
        self._presentation_collection_deserializer = deserializer
        self._presentation_collection_activator = activator

    def configure_presentation_activator(self, activator: PresentationActivator) -> None:
        if not callable(activator):
            raise TypeError("activator must be callable.")
        self._presentation_activator = activator

    def configure_presentation(
        self,
        *,
        presentation: Any,
        serializer: PresentationSerializer,
        deserializer: PresentationDeserializer,
    ) -> None:
        if presentation is None:
            raise ValueError("presentation is required.")
        if not callable(serializer) or not callable(deserializer):
            raise TypeError("serializer and deserializer must be callable.")
        self._presentation = presentation
        self._serialize_presentation = serializer
        self._deserialize_presentation = deserializer

    def new_project(self, name: str = "Untitled Project", *, project_id: str | None = None) -> ProjectContext:
        context = ProjectContext(project_id=project_id or str(uuid4()), name=name, path=None)
        network = self._network_factory()
        presentation = self._create_presentation(context)
        collection = ProjectPresentationCollection.single(presentation) if presentation is not None else None
        return self._activate_candidate(context, None, network, presentation, presentation_collection=collection)

    def open_project(self, path: str | Path) -> ProjectContext:
        target = self._normalize_path(path)
        loaded = self._load_project(target)
        presentation, collection = self._presentation_for_loaded(loaded)
        return self._activate_candidate(loaded.context, loaded, loaded.network, presentation, presentation_collection=collection)

    def discard_project_changes(self) -> ProjectContext:
        """Restore the persisted project state without manipulating command history."""
        context = self._require_context()
        if context.path is None:
            return context

        loaded = self._load_project(context.path)
        if loaded.context.project_id != context.project_id:
            raise RuntimeError("Persisted project identity does not match the active project.")
        presentation, collection = self._presentation_for_loaded(loaded)
        return self._activate_candidate(loaded.context, loaded, loaded.network, presentation, presentation_collection=collection)

    def save_project(self, path: str | Path | None = None) -> ProjectContext:
        context = self._require_context()
        starting_generation = self._activation_generation
        starting_network = self._network
        if self._saver is None:
            raise RuntimeError("Project persistence saver is not configured.")
        target = self._normalize_path(path) if path is not None else context.path
        if target is None:
            raise ValueError("A path is required to save an unnamed project.")

        presentation_data: Mapping[str, Any] | None = None
        collection_data: Mapping[str, Any] | None = None
        collection = None
        if self._presentation_collection_serializer is not None:
            if self._presentation_collection_snapshot_provider is None:
                raise RuntimeError("Presentation collection persistence requires a live collection snapshot provider.")
            collection = self._presentation_collection_snapshot_provider()
            if not isinstance(collection, ProjectPresentationCollection):
                raise TypeError("Presentation collection snapshot provider must return ProjectPresentationCollection.")
            serialized_collection = self._presentation_collection_serializer(collection)
            if not isinstance(serialized_collection, Mapping):
                raise TypeError("Presentation collection serializer must return a mapping.")
            # Detach the persisted baseline from serializer/document-owned mutable
            # objects. ProjectPresentationCollection is frozen, but its documents
            # are live mutable instances, so collection equality is not a content
            # identity contract.
            collection_data = deepcopy(dict(serialized_collection))
        elif self._presentation is not None:
            if self._serialize_presentation is None:
                raise RuntimeError("A persistent presentation is active but no presentation serializer is configured.")
            presentation_data = self._serialize_presentation(self._presentation)
            if not isinstance(presentation_data, Mapping):
                raise TypeError("Presentation serializer must return a mapping.")
            # Keep the exact serialized baseline detached from serializer-owned
            # mutable values and the live presentation document.
            presentation_data = deepcopy(dict(presentation_data))

        protection_snapshot = None
        if self._protection_snapshot_provider is not None:
            protection_snapshot = self._protection_snapshot_provider(context.project_id, starting_generation)
            self._validate_protection_snapshot(protection_snapshot, context.project_id, starting_generation)

        protection_runtime_snapshot = ()
        if self._protection_runtime_snapshot_provider is not None:
            protection_runtime_snapshot = self._protection_runtime_snapshot_provider(
                context.project_id, starting_generation
            )
            if not isinstance(protection_runtime_snapshot, tuple) or any(
                not isinstance(item, Mapping) for item in protection_runtime_snapshot
            ):
                raise TypeError("Protection runtime snapshot provider must return a tuple of mappings.")
            protection_runtime_snapshot = tuple(deepcopy(dict(item)) for item in protection_runtime_snapshot)

        control_snapshot = None
        if self._control_snapshot_provider is not None:
            control_snapshot = self._control_snapshot_provider(context.project_id, starting_generation)

        # The saver receives detached payloads so it cannot mutate the captured
        # serialized baseline through a shared nested mapping. The network and
        # activation identity are separately guarded below.
        saver_arguments = (
            context,
            starting_network,
            deepcopy(presentation_data),
            target,
            deepcopy(collection_data),
        )
        saver_snapshot_arguments = {}
        if self._protection_snapshot_provider is not None:
            saver_snapshot_arguments["protection_snapshot"] = protection_snapshot
        if self._control_snapshot_provider is not None:
            saver_snapshot_arguments["control_snapshot"] = control_snapshot
        if self._protection_runtime_snapshot_provider is not None:
            saver_snapshot_arguments["protection_runtime_snapshot"] = protection_runtime_snapshot
        self._saver(*saver_arguments, **saver_snapshot_arguments)
        # A saver/serializer may call back into Application and activate another
        # project synchronously. Never let this save clean documents or rewrite
        # the path on that newly activated project.
        if (
            self._activation_generation != starting_generation
            or self._network is not starting_network
            or self._context is None
            or self._context.project_id != context.project_id
        ):
            raise RuntimeError(
                "Project activation changed during save; the saved snapshot was not "
                "applied to the active project's baseline."
            )
        if self._control_snapshot_provider is not None:
            try:
                current_control_snapshot = self._control_snapshot_provider(
                    context.project_id, starting_generation
                )
            except Exception as error:
                raise RuntimeError(
                    "Control configuration or signal mapping could not be revalidated after save; "
                    "the persisted project baseline was not advanced."
                ) from error
            if _snapshot_value(current_control_snapshot) != _snapshot_value(control_snapshot):
                raise RuntimeError(
                    "Control configuration or signal mapping changed during save; "
                    "the persisted project baseline was not advanced."
                )

        if self._protection_runtime_snapshot_provider is not None:
            try:
                current_runtime_snapshot = self._protection_runtime_snapshot_provider(
                    context.project_id, starting_generation
                )
                if _snapshot_value(current_runtime_snapshot) != _snapshot_value(protection_runtime_snapshot):
                    raise RuntimeError("Protection runtime timing state changed during save.")
            except Exception as error:
                raise RuntimeError(
                    "Protection runtime timing state could not be revalidated after save; "
                    "the saved runtime snapshot is not accepted as the active baseline."
                ) from error

        if self._protection_snapshot_provider is not None:
            comparison_succeeded = False
            try:
                current_protection_snapshot = self._protection_snapshot_provider(
                    context.project_id, starting_generation
                )
                self._validate_protection_snapshot(
                    current_protection_snapshot, context.project_id, starting_generation
                )
                comparison_succeeded = True
            except Exception:
                current_protection_snapshot = None
            # Advance the saved baseline only when the exact revision and
            # activation that were written are still current after I/O.
            if comparison_succeeded and current_protection_snapshot == protection_snapshot:
                self._protection_saved_snapshot = protection_snapshot
        if collection is not None:
            # A save only establishes a clean baseline for the exact collection
            # snapshot that was serialized. A document may have changed while
            # the saver was writing; never clear that newer dirty state.
            try:
                current_collection = self._presentation_collection_snapshot_provider()
                if not isinstance(current_collection, ProjectPresentationCollection):
                    raise TypeError(
                        "Presentation collection snapshot provider must return ProjectPresentationCollection."
                    )
                current_data = self._presentation_collection_serializer(current_collection)
                if not isinstance(current_data, Mapping):
                    raise TypeError("Presentation collection serializer must return a mapping.")
                current_data = deepcopy(dict(current_data))
            except Exception:
                # A failed/ambiguous comparison is not evidence that the live
                # state matches the persisted snapshot. Keep every dirty flag.
                current_data = None
            if current_data is not None and current_data == collection_data:
                for document in collection.documents:
                    mark_clean = getattr(document, "mark_clean", None)
                    if callable(mark_clean):
                        mark_clean()
        else:
            # Preserve dirty state if the active presentation changed during
            # persistence. Serialization is repeated only for the comparison;
            # a comparison failure must not turn a completed file write into a
            # reported save failure.
            try:
                current_presentation_data = (
                    self._serialize_presentation(self._presentation)
                    if self._presentation is not None and self._serialize_presentation is not None
                    else None
                )
            except Exception:
                current_presentation_data = None
            if current_presentation_data == presentation_data:
                mark_clean = getattr(self._presentation, "mark_clean", None)
                if callable(mark_clean):
                    mark_clean()
        if context.path != target:
            context = ProjectContext(project_id=context.project_id, name=context.name, path=target)
            self._context = context
        return context

    def save_project_as(self, path: str | Path) -> ProjectContext:
        return self.save_project(path)

    def close_project(self) -> ProjectContext | None:
        previous = self._context
        network = self._network_factory()
        return self._activate_candidate(None, None, network, None, previous_context=previous)

    def _load_project(self, target: Path) -> LoadedProject:
        if self._loader is None:
            raise RuntimeError("Project persistence loader is not configured.")
        loaded = self._loader(target)
        if not isinstance(loaded, LoadedProject):
            raise TypeError("Project loader must return a LoadedProject.")
        if not isinstance(loaded.context, ProjectContext):
            raise TypeError("Project loader returned an invalid ProjectContext.")
        if loaded.network is None:
            raise ValueError("Project loader returned no Network.")
        return loaded

    def _presentation_for_loaded(self, loaded: LoadedProject) -> tuple[Any | None, ProjectPresentationCollection | None]:
        collection_data = getattr(loaded, "presentation_collection", None)
        if collection_data is not None and self._presentation_collection_deserializer is not None:
            collection = self._presentation_collection_deserializer(collection_data)
            if not isinstance(collection, ProjectPresentationCollection):
                raise TypeError("Presentation collection deserializer must return ProjectPresentationCollection.")
            return collection.active_document, collection
        if loaded.presentation is not None and self._deserialize_presentation is not None:
            document = self._deserialize_presentation(loaded.presentation)
            return document, ProjectPresentationCollection.single(document)
        document = self._create_presentation(loaded.context)
        return document, ProjectPresentationCollection.single(document) if document is not None else None

    def _activate_candidate(
        self,
        context: ProjectContext | None,
        loaded: LoadedProject | None,
        network: Any,
        presentation: Any | None,
        *,
        presentation_collection: ProjectPresentationCollection | None = None,
        previous_context: ProjectContext | None = None,
    ) -> ProjectContext | None:
        if self._state == "ROLLBACK_FAILED":
            raise RuntimeError(
                "Project lifecycle is in ROLLBACK_FAILED state and requires recovery before another transition."
            ) from self._rollback_error
        if context is not None:
            self._validate_candidate(
                context,
                loaded,
                network,
                presentation,
                presentation_collection=presentation_collection,
            )
        elif loaded is not None:
            raise ValueError("An empty activation cannot carry loaded project data.")

        old_context = self._context
        old_network = self._network
        old_presentation = self._presentation
        old_generation = self._activation_generation
        old_state = self._state
        old_rollback_error = self._rollback_error
        old_protection_saved_snapshot = self._protection_saved_snapshot
        next_generation = old_generation + 1

        rollback_stack: list[Callable[[], None]] = []
        try:
            # Establish the candidate presentation as the lifecycle's
            # Application-authoritative presentation before invoking any
            # presentation activator. SLDService.bind_document() deliberately
            # rejects documents that are not Application.presentation, so this
            # is the transactional authority-binding phase of activation.
            self._presentation = presentation

            rollback = self._activate_presentation_collection(context, presentation_collection)
            if rollback is not None:
                rollback_stack.append(rollback)

            rollback = self._activate_presentation(
                context,
                presentation,
                previous_presentation=old_presentation,
            )
            if rollback is not None:
                rollback_stack.append(rollback)

            rollback = self._activate_network(network)
            if rollback is not None:
                rollback_stack.append(rollback)

            if self._post_network_activator is not None:
                if self._post_network_activation_mode != POST_NETWORK_ACTIVATION_READ_ONLY_AUDIT:
                    raise RuntimeError(
                        "Project activation requires the read-only post-network audit contract; "
                        "persistent reconciliation must be invoked explicitly by Application."
                    )
                rollback = self._post_network_activator(context, loaded, network, next_generation)
                if rollback is not None:
                    rollback_stack.append(rollback)

            rollback = self._activate_project_state(context, loaded, network, next_generation)
            if rollback is not None:
                rollback_stack.append(rollback)

            candidate_protection_snapshot = None
            if context is not None and self._protection_snapshot_provider is not None:
                candidate_protection_snapshot = self._protection_snapshot_provider(
                    context.project_id, next_generation
                )
                self._validate_protection_snapshot(
                    candidate_protection_snapshot, context.project_id, next_generation
                )

            self._network = network
            self._context = context
            self._activation_generation = next_generation
            self._protection_saved_snapshot = candidate_protection_snapshot
            self._state = "ACTIVE" if context is not None else "NO_PROJECT"
            self._rollback_error = None
            return context if context is not None else previous_context
        except BaseException as activation_error:
            # Restore the previous Application presentation authority before
            # compensation callbacks run. This is required because SLDService
            # rollback itself is guarded by the same authoritative identity
            # invariant as forward binding.
            self._presentation = old_presentation

            rollback_errors: list[BaseException] = []
            for rollback in reversed(rollback_stack):
                try:
                    rollback()
                except BaseException as rollback_error:
                    rollback_errors.append(rollback_error)

            self._network = old_network
            self._context = old_context
            self._activation_generation = old_generation
            self._protection_saved_snapshot = old_protection_saved_snapshot

            if rollback_errors:
                self._state = "ROLLBACK_FAILED"
                self._rollback_error = RuntimeError("One or more project activation rollback callbacks failed.")
                self._rollback_error.__cause__ = activation_error
                raise RuntimeError(
                    "Project activation failed and rollback is incomplete; lifecycle is ROLLBACK_FAILED."
                ) from activation_error

            self._state = old_state
            self._rollback_error = old_rollback_error
            raise

    def _activate_presentation_collection(
        self,
        context: ProjectContext | None,
        collection: ProjectPresentationCollection | None,
    ) -> Callable[[], None] | None:
        if self._presentation_collection_activator is None:
            return None
        return self._presentation_collection_activator(context, collection)

    def _activate_presentation(
        self,
        context: ProjectContext | None,
        presentation: Any | None,
        *,
        previous_presentation: Any | None,
    ) -> Callable[[], None] | None:
        if self._presentation_activator is None:
            return None
        try:
            return self._presentation_activator(context, presentation)
        except BaseException:
            # An activator may fail before returning its rollback callback.
            # Restore the previous Application-authoritative presentation
            # before the activator propagates the failure so its own guarded
            # compensation can still bind the previous document.
            self._presentation = previous_presentation
            raise

    def _validate_candidate(
        self,
        context: ProjectContext,
        loaded: LoadedProject | None,
        network: Any,
        presentation: Any | None,
        *,
        presentation_collection: ProjectPresentationCollection | None = None,
    ) -> None:
        if not isinstance(context, ProjectContext):
            raise TypeError("Candidate project context must be a ProjectContext.")
        if network is None:
            raise ValueError("Candidate project must provide a Network.")
        if self.presentation_configured and presentation is None:
            raise RuntimeError("Configured project transition requires an Application-owned presentation.")

        for candidate, label in ((network, "network"), (presentation, "presentation")):
            if candidate is None:
                continue
            candidate_project_id = getattr(candidate, "project_id", None)
            if candidate_project_id is not None and candidate_project_id != context.project_id:
                raise ValueError(f"Candidate {label} project_id does not match the candidate project.")

        if loaded is not None and loaded.context.project_id != context.project_id:
            raise ValueError("Loaded project context does not match the candidate context.")

        # Validate the typed collection produced by the configured
        # deserializer. LoadedProject retains the raw persistence mapping;
        # validating that raw payload here bypasses the deserialization
        # boundary and rejects every valid persisted collection.
        if presentation_collection is not None:
            self._validate_presentation_collection(context, presentation_collection)

        if self._project_state_validator is None:
            raise RuntimeError("Application-owned candidate validator is not configured.")
        self._project_state_validator(context, loaded, network, presentation)

    def _validate_presentation_collection(
        self,
        context: ProjectContext,
        collection: ProjectPresentationCollection,
    ) -> None:
        """Validate a loaded presentation collection before workspace installation."""
        if not isinstance(collection, ProjectPresentationCollection):
            raise TypeError("Presentation collection must be a ProjectPresentationCollection.")
        documents = tuple(collection.documents)
        if not documents:
            raise ValueError("Presentation collection must contain at least one SLD document.")
        seen: set[str] = set()
        for document in documents:
            document_id = getattr(document, "document_id", None)
            if not isinstance(document_id, str) or not document_id.strip():
                raise ValueError("Presentation collection contains an invalid document_id.")
            if document_id in seen:
                raise ValueError(f"Duplicate presentation document_id: {document_id}")
            seen.add(document_id)
            if getattr(document, "document_type", None) != "sld":
                raise ValueError(f"Unsupported presentation document type: {getattr(document, 'document_type', None)!r}")
            document_project_id = getattr(document, "project_id", None)
            if document_project_id not in (None, context.project_id):
                raise ValueError(
                    f"Presentation document {document_id!r} belongs to project "
                    f"{document_project_id!r}, not {context.project_id!r}."
                )
        active_id = collection.active_document_id
        if active_id is not None and active_id not in seen:
            raise ValueError(f"Active presentation document does not exist: {active_id}")
        if active_id is None:
            raise ValueError("Presentation collection must have an active SLD document.")

    def _activate_project_state(
        self,
        context: ProjectContext | None,
        loaded: LoadedProject | None,
        network: Any,
        generation: int,
    ) -> Callable[[], None] | None:
        if self._project_state_activator is None:
            return None
        return self._project_state_activator(context, loaded, network, generation)

    def _create_presentation(self, context: ProjectContext) -> Any | None:
        if not isinstance(context, ProjectContext):
            raise TypeError("Presentation creation requires a ProjectContext.")
        if self._presentation_factory is None:
            return None
        presentation = self._presentation_factory(context)
        if presentation is None:
            raise RuntimeError("Presentation factory returned no presentation.")
        candidate_project_id = getattr(presentation, "project_id", None)
        if candidate_project_id is not None and candidate_project_id != context.project_id:
            raise ValueError("Presentation factory returned a presentation for a different project.")
        return presentation

    def _normalize_path(self, path: str | Path) -> Path:
        return normalize_package_path(path)

    def _require_context(self) -> ProjectContext:
        if self._context is None:
            raise RuntimeError("No active project.")
        return self._context


__all__ = [
    "PresentationDeserializer",
    "PresentationFactory",
    "PresentationSerializer",
    "ProjectLifecycleService",
    "ProjectLoader",
    "ProjectSaver",
    "ProjectStateActivator",
    "ProjectStateValidator",
    "PresentationActivator",
    "PresentationCollectionSerializer",
    "PresentationCollectionDeserializer",
    "PresentationCollectionActivator",
    "PresentationConfigurationSnapshot",
]
