"""Application lifecycle for provider-authorized transformer 87T commissioning.

All mutations are made against the Protection aggregate and the caller's
Application transaction. A trusted live-snapshot provider is mandatory: the
service never treats a caller-supplied snapshot as proof of current topology,
CT commissioning, winding association, compensation or supervision.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any
from uuid import uuid4

from core.application.command import Command
from core.application.commands.protection_configuration_commands import (
    APPROVE_TRANSFORMER_87T_COMMISSIONING,
    REVOKE_TRANSFORMER_87T_COMMISSIONING,
)
from core.application.commissioning_authorization import (
    CommissioningAuthorization,
    CommissioningAuthorizationRequest,
    OrganisationalCommissioningIdentityProvider,
    require_commissioning_authorization,
    verify_persisted_commissioning_authorization,
)
from core.application.errors import DomainError, ResourceError
from core.application.results import ApplicationResult
from core.application.transaction import Transaction
from core.protection.project_configuration import (
    DifferentialProtectionSchemeConfiguration,
    ProtectionProjectConfiguration,
)
from core.protection.transformer_differential_commissioning_approval import (
    TransformerDifferentialCommissioningAction,
    TransformerDifferentialCommissioningRecord,
    TransformerDifferentialCommissioningSnapshot,
)
from core.protection.transformer_differential_commissioning_approval_persistence import (
    project_scheme_commissioning_approval_status,
    read_scheme_approval_history,
    scheme_configuration_fingerprint,
    with_appended_approval_record,
)


LiveSnapshotProvider = Callable[[str], TransformerDifferentialCommissioningSnapshot | None]
ScopeProvider = Callable[[], tuple[str, int] | None]


class TransformerDifferentialCommissioningService:
    """Authorize, persist and project 87T commissioning approval evidence."""

    def __init__(
        self,
        *,
        configuration_provider: Callable[[], ProtectionProjectConfiguration | None],
        scope_provider: ScopeProvider,
        live_snapshot_provider: LiveSnapshotProvider,
        authorization_provider: OrganisationalCommissioningIdentityProvider | None,
    ) -> None:
        for name, callback in (
            ("configuration_provider", configuration_provider),
            ("scope_provider", scope_provider),
            ("live_snapshot_provider", live_snapshot_provider),
        ):
            if not callable(callback):
                raise TypeError(f"{name} must be callable.")
        self._configuration_provider = configuration_provider
        self._scope_provider = scope_provider
        self._live_snapshot_provider = live_snapshot_provider
        self._authorization_provider = authorization_provider

    @staticmethod
    def _require_transaction(transaction: Transaction) -> None:
        if not isinstance(transaction, Transaction) or not transaction.active:
            raise RuntimeError("Transformer 87T commissioning requires an active Application transaction.")

    def _resolve_current(
        self, snapshot: TransformerDifferentialCommissioningSnapshot
    ) -> tuple[ProtectionProjectConfiguration, DifferentialProtectionSchemeConfiguration]:
        if not isinstance(snapshot, TransformerDifferentialCommissioningSnapshot):
            raise TypeError("snapshot must be TransformerDifferentialCommissioningSnapshot.")
        scope = self._scope_provider()
        if (
            not isinstance(scope, tuple) or len(scope) != 2
            or scope != (snapshot.project_id, snapshot.activation_generation)
        ):
            raise RuntimeError("87T commissioning snapshot belongs to a stale or different project activation.")
        configuration = self._configuration_provider()
        if not isinstance(configuration, ProtectionProjectConfiguration):
            raise RuntimeError("No active Protection project configuration is available.")
        if configuration.project_id != snapshot.project_id:
            raise RuntimeError("87T commissioning snapshot belongs to a different Protection project.")
        try:
            scheme = configuration.get_differential_scheme(snapshot.scheme_id)
        except KeyError as exc:
            raise ResourceError(
                code="PROTECTION_87T_SCHEME_NOT_FOUND",
                message="Transformer 87T differential scheme is not present in the active Protection configuration.",
                details={"scheme_id": snapshot.scheme_id},
            ) from exc
        if snapshot.scheme_configuration_fingerprint != scheme_configuration_fingerprint(scheme):
            raise DomainError(
                code="PROTECTION_87T_SCHEME_CONFIGURATION_STALE",
                message="87T commissioning evidence does not match the current differential scheme configuration.",
                details={"scheme_id": scheme.scheme_id},
            )
        if (
            scheme.protected_object_type != "transformer"
            or scheme.protected_object_id != snapshot.transformer_id
        ):
            raise DomainError(
                code="PROTECTION_87T_TRANSFORMER_IDENTITY_MISMATCH",
                message="87T approval snapshot does not identify the exact transformer protected by this scheme.",
                details={"scheme_id": scheme.scheme_id, "transformer_id": snapshot.transformer_id},
            )
        live = self._live_snapshot_provider(scheme.scheme_id)
        if not isinstance(live, TransformerDifferentialCommissioningSnapshot):
            raise RuntimeError(
                "87T commissioning is blocked: authoritative live transformer, winding, CT, compensation and supervision evidence is unavailable."
            )
        if live.evidence_fingerprint != snapshot.evidence_fingerprint:
            raise DomainError(
                code="PROTECTION_87T_LIVE_EVIDENCE_CHANGED",
                message="87T commissioning snapshot does not match the current authoritative live evidence.",
                details={"scheme_id": scheme.scheme_id},
            )
        if live.project_id != configuration.project_id:
            raise DomainError(
                code="PROTECTION_87T_PROJECT_IDENTITY_MISMATCH",
                message="Live 87T commissioning evidence belongs to another project.",
                details={"scheme_id": scheme.scheme_id},
            )
        return configuration, scheme

    def _authorize(
        self,
        snapshot: TransformerDifferentialCommissioningSnapshot,
        action: str,
    ):
        request = CommissioningAuthorizationRequest(
            action=action,
            project_id=snapshot.project_id,
            activation_generation=snapshot.activation_generation,
            scope_type="transformer_87t",
            scope_id=snapshot.scheme_id,
            evidence_revision=snapshot.evidence_revision,
            evidence_fingerprint=snapshot.evidence_fingerprint,
        )
        return require_commissioning_authorization(self._authorization_provider, request)

    @staticmethod
    def _append(
        configuration: ProtectionProjectConfiguration,
        scheme: DifferentialProtectionSchemeConfiguration,
        record: TransformerDifferentialCommissioningRecord,
        transaction: Transaction,
    ) -> DifferentialProtectionSchemeConfiguration:
        previous = scheme
        updated = with_appended_approval_record(scheme, record)
        configuration.replace_differential_scheme(updated)
        try:
            transaction.record_undo(
                lambda previous=previous: configuration.replace_differential_scheme(previous)
            )
        except BaseException:
            configuration.replace_differential_scheme(previous)
            raise
        return updated

    def approve(
        self,
        *,
        snapshot: TransformerDifferentialCommissioningSnapshot,
        transaction: Transaction,
        record_id: str | None = None,
    ) -> ApplicationResult[DifferentialProtectionSchemeConfiguration]:
        self._require_transaction(transaction)
        configuration, scheme = self._resolve_current(snapshot)
        if self.project_status(scheme.scheme_id) == "APPROVED":
            raise DomainError(
                code="PROTECTION_87T_ALREADY_APPROVED",
                message="The exact current 87T commissioning evidence is already approved.",
                details={"scheme_id": scheme.scheme_id},
            )
        authorization = self._authorize(snapshot, "APPROVE")
        record = TransformerDifferentialCommissioningRecord.from_authorization(
            snapshot,
            authorization,
            record_id=record_id or str(uuid4()),
            recorded_at=authorization.issued_at,
        )
        updated = self._append(configuration, scheme, record, transaction)
        return ApplicationResult.success_result(
            value=updated,
            message=f"Transformer 87T commissioning approval recorded: {scheme.scheme_id}",
            metadata={
                "object_type": "transformer_87t_commissioning_approval",
                "scheme_id": scheme.scheme_id,
                "record_id": record.record_id,
                "evidence_revision": record.evidence_revision,
                "evidence_fingerprint": record.evidence_fingerprint,
                "approval_status": "APPROVED",
                "execution_authorized": False,
            },
        )

    def revoke(
        self,
        *,
        snapshot: TransformerDifferentialCommissioningSnapshot,
        reason: str,
        transaction: Transaction,
        record_id: str | None = None,
    ) -> ApplicationResult[DifferentialProtectionSchemeConfiguration]:
        self._require_transaction(transaction)
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("A non-empty reason is required to revoke 87T commissioning approval.")
        configuration, scheme = self._resolve_current(snapshot)
        history = read_scheme_approval_history(scheme)
        if not history or self.project_status(scheme.scheme_id) != "APPROVED":
            raise DomainError(
                code="PROTECTION_87T_APPROVAL_NOT_CURRENT",
                message="There is no current approval for this exact 87T evidence snapshot to revoke.",
                details={"scheme_id": scheme.scheme_id},
            )
        authorization = self._authorize(snapshot, "REVOKE")
        record = TransformerDifferentialCommissioningRecord.from_authorization(
            snapshot,
            authorization,
            record_id=record_id or str(uuid4()),
            recorded_at=authorization.issued_at,
            reason=reason.strip(),
        )
        updated = self._append(configuration, scheme, record, transaction)
        return ApplicationResult.success_result(
            value=updated,
            message=f"Transformer 87T commissioning approval revoked: {scheme.scheme_id}",
            metadata={
                "object_type": "transformer_87t_commissioning_approval",
                "scheme_id": scheme.scheme_id,
                "record_id": record.record_id,
                "approval_status": "REVOKED",
                "execution_authorized": False,
            },
        )

    def project_status(self, scheme_id: str) -> str:
        if not isinstance(scheme_id, str) or not scheme_id.strip():
            raise ValueError("scheme_id must be a non-empty string.")
        configuration = self._configuration_provider()
        if not isinstance(configuration, ProtectionProjectConfiguration):
            return "UNQUALIFIED"
        try:
            scheme = configuration.get_differential_scheme(scheme_id.strip())
        except KeyError:
            return "MISSING"
        try:
            snapshot = self._live_snapshot_provider(scheme.scheme_id)
        except Exception:
            return "UNQUALIFIED"
        if not isinstance(snapshot, TransformerDifferentialCommissioningSnapshot):
            return "UNQUALIFIED"
        if self._scope_provider() != (snapshot.project_id, snapshot.activation_generation):
            return "STALE"
        status = project_scheme_commissioning_approval_status(scheme, snapshot)
        if status not in {"APPROVED", "REVOKED"}:
            return status
        history = read_scheme_approval_history(scheme)
        if not history:
            return "MISSING"
        latest = history[-1]
        authorization = CommissioningAuthorization(
            authorization_id=latest.authorization_id,
            action=(
                "APPROVE"
                if latest.action is TransformerDifferentialCommissioningAction.APPROVED
                else "REVOKE"
            ),
            project_id=latest.project_id,
            activation_generation=latest.activation_generation,
            scope_type="transformer_87t",
            scope_id=latest.scheme_id,
            evidence_revision=latest.evidence_revision,
            evidence_fingerprint=latest.evidence_fingerprint,
            policy_id=latest.policy_id,
            authenticated_principal_id=latest.authenticated_principal_id,
            prepared_by=latest.prepared_by,
            verified_by=latest.verified_by,
            approved_by=latest.approved_by,
            issued_at=latest.recorded_at,
            provider_reference=latest.provider_reference,
        )
        if not verify_persisted_commissioning_authorization(
            self._authorization_provider, authorization
        ):
            return "UNQUALIFIED"
        return status




class TransformerDifferentialCommissioningCommandService:
    """Create immutable commands; all state changes still enter Application.execute()."""

    def __init__(
        self,
        *,
        execute: Callable[[Command], ApplicationResult],
        scope_provider: ScopeProvider,
        live_snapshot_provider: LiveSnapshotProvider,
    ) -> None:
        if not callable(execute) or not callable(scope_provider) or not callable(live_snapshot_provider):
            raise TypeError("execute, scope_provider and live_snapshot_provider must be callable.")
        self._execute = execute
        self._scope_provider = scope_provider
        self._live_snapshot_provider = live_snapshot_provider

    def approve(self, scheme_id: str) -> ApplicationResult:
        snapshot = self._capture(scheme_id)
        return self._execute(Command(
            command_type=APPROVE_TRANSFORMER_87T_COMMISSIONING,
            payload={"snapshot": snapshot},
            command_id=uuid4(),
        ))

    def revoke(self, scheme_id: str, reason: str) -> ApplicationResult:
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("A non-empty revocation reason is required.")
        snapshot = self._capture(scheme_id)
        return self._execute(Command(
            command_type=REVOKE_TRANSFORMER_87T_COMMISSIONING,
            payload={"snapshot": snapshot, "reason": reason.strip()},
            command_id=uuid4(),
        ))

    def _capture(self, scheme_id: str) -> TransformerDifferentialCommissioningSnapshot:
        if not isinstance(scheme_id, str) or not scheme_id.strip():
            raise ValueError("scheme_id must be a non-empty string.")
        snapshot = self._live_snapshot_provider(scheme_id.strip())
        if not isinstance(snapshot, TransformerDifferentialCommissioningSnapshot):
            raise RuntimeError("Authoritative live 87T commissioning evidence is unavailable.")
        if self._scope_provider() != (snapshot.project_id, snapshot.activation_generation):
            raise RuntimeError("87T commissioning evidence belongs to a stale project activation.")
        if snapshot.scheme_id != scheme_id.strip():
            raise ValueError("Live 87T evidence snapshot belongs to a different differential scheme.")
        return snapshot


__all__ = [
    "TransformerDifferentialCommissioningService",
    "TransformerDifferentialCommissioningCommandService",
]

