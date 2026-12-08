# ============================================================
# File: core/application/services/voltage_instrument_measurement_association_service.py
# GridForge V2 — Application PT/CVT Measurement Association Service
# ============================================================

"""Project-scoped Application facade for Core PT/CVT association resolution."""

from __future__ import annotations

from core.application.project import ProjectContext
from core.network import (
    Network,
    VoltageInstrumentMeasurementAssociation,
    VoltageInstrumentMeasurementAssociationResolver,
)


class VoltageInstrumentMeasurementAssociationService:
    """Resolve PT/CVT placement for an explicit active project and Network.

    Project identity and Core dependencies are deliberately separate in V2:
    ProjectContext owns the project_id, while the caller supplies the
    canonical Network from the Application composition/lifecycle boundary.
    """

    @staticmethod
    def _require_scope(project_context: ProjectContext, network: Network) -> None:
        if not isinstance(project_context, ProjectContext):
            raise TypeError("project_context must be the active ProjectContext.")
        if not isinstance(network, Network):
            raise TypeError("network must be the canonical Core Network.")

    def resolve(
        self,
        project_context: ProjectContext,
        network: Network,
        instrument_id: str,
    ) -> VoltageInstrumentMeasurementAssociation:
        """Resolve one registered PT/CVT in the supplied active project Network."""
        self._require_scope(project_context, network)
        if not isinstance(instrument_id, str) or not instrument_id.strip():
            raise ValueError("instrument_id must be a non-empty canonical identity.")
        return VoltageInstrumentMeasurementAssociationResolver(network).resolve(
            instrument_id.strip()
        )

    def resolve_all(
        self,
        project_context: ProjectContext,
        network: Network,
    ) -> tuple[VoltageInstrumentMeasurementAssociation, ...]:
        """Resolve all registered PT/CVT instruments in deterministic ID order."""
        self._require_scope(project_context, network)
        resolver = VoltageInstrumentMeasurementAssociationResolver(network)
        instruments = (
            *network.potential_transformers,
            *network.capacitive_voltage_transformers,
        )
        return tuple(
            resolver.resolve(item)
            for item in sorted(instruments, key=lambda value: value.id)
        )


__all__ = ["VoltageInstrumentMeasurementAssociationService"]
