"""Read-only Protection projection for transformer ANSI 87T commissioning evidence."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable


@dataclass(frozen=True, slots=True)
class TransformerDifferentialCommissioningReadModel:
    """Distinct association, evidence and approval states; never an execution permit."""

    scheme_id: str
    association_status: str
    association_diagnostics: tuple[str, ...]
    live_evidence_status: str
    live_evidence_diagnostics: tuple[str, ...]
    approval_status: str
    evidence_revision: int | None
    evidence_fingerprint: str | None
    transformer_id: str | None
    transformer_incarnation_id: str | None
    topology_revision: int | None
    execution_authorized: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.scheme_id, str) or not self.scheme_id.strip():
            raise ValueError("scheme_id must be non-empty.")
        if self.execution_authorized is not False:
            raise ValueError("Commissioning evidence projection cannot authorize protection execution.")
        if not isinstance(self.association_diagnostics, tuple) or not isinstance(self.live_evidence_diagnostics, tuple):
            raise TypeError("Read-model diagnostics must be immutable tuples.")


class TransformerDifferentialCommissioningReadService:
    """Compose existing read-only association and approval projections."""

    def __init__(
        self,
        *,
        association_service: Any,
        live_snapshot_provider: Callable[[str], Any] | None,
        commissioning_service: Any | None,
    ) -> None:
        if association_service is None or not callable(getattr(association_service, "project_readiness", None)):
            raise TypeError("association_service must provide project_readiness.")
        if live_snapshot_provider is not None and not callable(live_snapshot_provider):
            raise TypeError("live_snapshot_provider must be callable or None.")
        if commissioning_service is not None and not callable(
            getattr(commissioning_service, "project_status", None)
        ):
            raise TypeError("commissioning_service must provide project_status or be None.")
        self._association_service = association_service
        self._live_snapshot_provider = live_snapshot_provider
        self._commissioning_service = commissioning_service

    def read(self, scheme_id: str) -> TransformerDifferentialCommissioningReadModel:
        if not isinstance(scheme_id, str) or not scheme_id.strip():
            raise ValueError("scheme_id must be a non-empty string.")
        key = scheme_id.strip()
        association = self._association_service.project_readiness(key)
        snapshot = None
        evidence_diagnostics: tuple[str, ...] = ()
        if self._live_snapshot_provider is None:
            evidence_status = "UNQUALIFIED"
            evidence_diagnostics = ("Authoritative transformer revision provider is not configured.",)
        else:
            try:
                snapshot = self._live_snapshot_provider(key)
                if snapshot is None:
                    raise RuntimeError("Authoritative live 87T evidence snapshot is unavailable.")
                evidence_status = "READY"
            except Exception as exc:
                evidence_status = "UNQUALIFIED"
                evidence_diagnostics = (str(exc),)

        approval_status = (
            self._commissioning_service.project_status(key)
            if self._commissioning_service is not None
            else "NOT_CONFIGURED"
        )
        return TransformerDifferentialCommissioningReadModel(
            scheme_id=key,
            association_status=association.status,
            association_diagnostics=tuple(association.diagnostics),
            live_evidence_status=evidence_status,
            live_evidence_diagnostics=evidence_diagnostics,
            approval_status=approval_status,
            evidence_revision=getattr(snapshot, "evidence_revision", None),
            evidence_fingerprint=getattr(snapshot, "evidence_fingerprint", None),
            transformer_id=getattr(snapshot, "transformer_id", None),
            transformer_incarnation_id=getattr(snapshot, "transformer_incarnation_id", None),
            topology_revision=getattr(snapshot, "topology_revision", None),
            execution_authorized=False,
        )


__all__ = [
    "TransformerDifferentialCommissioningReadModel",
    "TransformerDifferentialCommissioningReadService",
]
