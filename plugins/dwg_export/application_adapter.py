"""Adapters from the public Application read facade to detached DWG snapshots."""
from __future__ import annotations

from collections.abc import Callable
from uuid import uuid4

from core.application.read_models import NetworkReadModel
from core.application.services.control_service import ControlProgramReadModel

from .drawing_plan import DrawingEntity, SymbolProfile
from .source_snapshot import ApplicationDrawingSnapshot


class ApplicationDrawingSnapshotAdapter:
    """Capture revision-consistent, project-scoped Application read snapshots.

    This adapter never reads Core objects or mutates the Application. Presentation
    adapters may use the supplied immutable network read model to build drawing
    entities, but must preserve their own source-document identity separately.
    """

    def __init__(self, application: object, *, project_id: str) -> None:
        if application is None or not callable(getattr(application, "read_network", None)):
            raise TypeError("application must expose read_network().")
        if not isinstance(project_id, str) or not project_id.strip():
            raise ValueError("project_id must be a non-empty string.")
        if not hasattr(application, "revision"):
            raise TypeError("application must expose its revision.")
        lifecycle = getattr(application, "project_lifecycle", None)
        if lifecycle is None or not all(
            hasattr(lifecycle, name) for name in ("context", "activation_generation")
        ):
            raise TypeError("application must expose project_lifecycle context and activation_generation.")
        self._application = application
        self._project_id = project_id.strip()

    @property
    def project_id(self) -> str:
        """Return the project scope fixed when this adapter was composed."""
        return self._project_id

    def capture_network(
        self,
        *,
        source_id: str,
        drawing_types: tuple[str, ...],
        symbol_profile: SymbolProfile,
        entity_builder: Callable[[NetworkReadModel], tuple[DrawingEntity, ...]],
    ) -> ApplicationDrawingSnapshot:
        """Capture an export based directly on the Application network read model."""
        return self._capture(
            source_id=source_id,
            source_kind="network_read_model",
            drawing_types=drawing_types,
            symbol_profile=symbol_profile,
            entity_builder=entity_builder,
        )

    def capture_sld(
        self,
        *,
        document_id: str,
        drawing_types: tuple[str, ...],
        symbol_profile: SymbolProfile,
        entity_builder: Callable[[NetworkReadModel], tuple[DrawingEntity, ...]],
    ) -> ApplicationDrawingSnapshot:
        """Capture an SLD export while retaining its presentation document identity."""
        return self._capture(
            source_id=document_id,
            source_kind="sld_export_snapshot",
            drawing_types=drawing_types,
            symbol_profile=symbol_profile,
            entity_builder=entity_builder,
        )

    def capture_control(
        self,
        *,
        drawing_types: tuple[str, ...],
        symbol_profile: SymbolProfile,
        entity_builder: Callable[[ControlProgramReadModel], tuple[DrawingEntity, ...]],
    ) -> ApplicationDrawingSnapshot:
        """Capture the active Control program through Application.read_control()."""
        if not callable(entity_builder):
            raise TypeError("entity_builder must be callable.")
        read_control = getattr(self._application, "read_control", None)
        if not callable(read_control):
            raise TypeError("application must expose read_control().")

        lifecycle = self._application.project_lifecycle
        context = lifecycle.context
        if context is None or context.project_id != self._project_id:
            raise RuntimeError("requested project does not match active Application project")
        activation_generation_before = lifecycle.activation_generation
        revision_before = self._application.revision
        read_model = read_control()
        if not isinstance(read_model, ControlProgramReadModel):
            raise TypeError("Application.read_control() must return ControlProgramReadModel.")
        if read_model.project_id != self._project_id:
            raise RuntimeError("Control read model project does not match the active Application project.")
        entities = tuple(entity_builder(read_model))
        if any(not isinstance(item, DrawingEntity) for item in entities):
            raise TypeError("entity_builder must return only DrawingEntity values.")
        revision_after = self._application.revision
        if revision_before != revision_after:
            raise RuntimeError("Application revision changed during Control DWG snapshot capture; retry the export.")
        if (
            self._application.project_lifecycle is not lifecycle
            or lifecycle.context is not context
            or lifecycle.activation_generation != activation_generation_before
            or context.project_id != self._project_id
        ):
            raise RuntimeError("Application project identity or activation changed during Control DWG snapshot capture; retry the export.")
        return ApplicationDrawingSnapshot(
            project_id=self._project_id,
            export_id=str(uuid4()),
            source_revision=str(revision_before),
            source_kind="control_program_read_model",
            source_id=read_model.program_id,
            symbol_profile=symbol_profile,
            drawing_types=tuple(drawing_types),
            entities=entities,
        )

    def _capture(
        self,
        *,
        source_id: str,
        source_kind: str,
        drawing_types: tuple[str, ...],
        symbol_profile: SymbolProfile,
        entity_builder: Callable[[NetworkReadModel], tuple[DrawingEntity, ...]],
    ) -> ApplicationDrawingSnapshot:
        if not isinstance(source_id, str) or not source_id.strip():
            raise ValueError("source_id must be a non-empty string.")
        if not callable(entity_builder):
            raise TypeError("entity_builder must be callable.")

        lifecycle = self._application.project_lifecycle
        context = lifecycle.context
        if context is None or context.project_id != self._project_id:
            raise RuntimeError("requested project does not match active Application project")
        activation_generation_before = lifecycle.activation_generation
        revision_before = self._application.revision
        read_model = self._application.read_network()
        if not isinstance(read_model, NetworkReadModel):
            raise TypeError("Application.read_network() must return NetworkReadModel.")
        entities = tuple(entity_builder(read_model))
        if any(not isinstance(item, DrawingEntity) for item in entities):
            raise TypeError("entity_builder must return only DrawingEntity values.")
        revision_after = self._application.revision
        if revision_before != revision_after:
            raise RuntimeError("Application revision changed during DWG snapshot capture; retry the export.")
        if (
            self._application.project_lifecycle is not lifecycle
            or lifecycle.context is not context
            or lifecycle.activation_generation != activation_generation_before
            or context.project_id != self._project_id
        ):
            raise RuntimeError("Application project identity or activation changed during DWG snapshot capture; retry the export.")
        return ApplicationDrawingSnapshot(
            project_id=self._project_id,
            export_id=str(uuid4()),
            source_revision=str(revision_before),
            source_kind=source_kind,
            source_id=source_id.strip(),
            symbol_profile=symbol_profile,
            drawing_types=tuple(drawing_types),
            entities=entities,
        )


__all__ = ["ApplicationDrawingSnapshotAdapter"]
