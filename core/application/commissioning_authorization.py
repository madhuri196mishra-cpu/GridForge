"""Injectable organisational identity and policy boundary for commissioning.

The deployment supplies the trusted provider. GridForge never treats a typed
actor ID, UI field, or persisted record as authentication or authorisation.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
import re


_FINGERPRINT = re.compile(r"^[0-9a-f]{64}$")


def _required_text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string.")
    return value.strip()


def _timestamp(value: object, field: str) -> str:
    text = _required_text(value, field)
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} must be an ISO-8601 timestamp.") from exc
    if parsed.utcoffset() is None:
        raise ValueError(f"{field} must include an explicit UTC offset.")
    return text


@dataclass(frozen=True, slots=True)
class CommissioningAuthorizationRequest:
    """Exact project-scoped evidence target submitted to the trusted provider."""

    action: str
    project_id: str
    activation_generation: int
    scope_type: str
    scope_id: str
    evidence_revision: int
    evidence_fingerprint: str

    def __post_init__(self) -> None:
        for field in ("action", "project_id", "scope_type", "scope_id"):
            object.__setattr__(self, field, _required_text(getattr(self, field), field))
        action = self.action.upper()
        if action not in {"APPROVE", "REVOKE"}:
            raise ValueError("Commissioning authorization action must be APPROVE or REVOKE.")
        object.__setattr__(self, "action", action)
        for field in ("activation_generation", "evidence_revision"):
            value = getattr(self, field)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{field} must be a positive integer.")
        fingerprint = _required_text(self.evidence_fingerprint, "evidence_fingerprint").lower()
        if not _FINGERPRINT.fullmatch(fingerprint):
            raise ValueError("evidence_fingerprint must be a SHA-256 hexadecimal digest.")
        object.__setattr__(self, "evidence_fingerprint", fingerprint)


@dataclass(frozen=True, slots=True)
class CommissioningAuthorization:
    """Provider-issued authorization bound to one exact commissioning request.

    A provider must return this value only after authenticating the acting
    principal and evaluating the organisation's current policy, including
    role assignment and separation-of-duties rules.
    """

    authorization_id: str
    action: str
    project_id: str
    activation_generation: int
    scope_type: str
    scope_id: str
    evidence_revision: int
    evidence_fingerprint: str
    policy_id: str
    authenticated_principal_id: str
    prepared_by: str | None
    verified_by: str | None
    approved_by: str | None
    issued_at: str
    provider_reference: str

    def __post_init__(self) -> None:
        for field in (
            "authorization_id", "action", "project_id", "scope_type", "scope_id",
            "policy_id", "authenticated_principal_id", "provider_reference",
        ):
            object.__setattr__(self, field, _required_text(getattr(self, field), field))
        action = self.action.upper()
        if action not in {"APPROVE", "REVOKE"}:
            raise ValueError("Commissioning authorization action must be APPROVE or REVOKE.")
        object.__setattr__(self, "action", action)
        for field in ("activation_generation", "evidence_revision"):
            value = getattr(self, field)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{field} must be a positive integer.")
        fingerprint = _required_text(self.evidence_fingerprint, "evidence_fingerprint").lower()
        if not _FINGERPRINT.fullmatch(fingerprint):
            raise ValueError("evidence_fingerprint must be a SHA-256 hexadecimal digest.")
        object.__setattr__(self, "evidence_fingerprint", fingerprint)
        object.__setattr__(self, "issued_at", _timestamp(self.issued_at, "issued_at"))
        for field in ("prepared_by", "verified_by", "approved_by"):
            value = getattr(self, field)
            if value is not None:
                object.__setattr__(self, field, _required_text(value, field))
        if action == "APPROVE" and not all(
            getattr(self, field) for field in ("prepared_by", "verified_by", "approved_by")
        ):
            raise ValueError("Approval requires provider-authorized prepared_by, verified_by and approved_by identities.")
        if action == "APPROVE" and self.approved_by != self.authenticated_principal_id:
            raise ValueError("The authenticated principal must be the approving actor for this authorization.")


class OrganisationalCommissioningIdentityProvider(Protocol):
    """Deployment-owned adapter to organisational authentication and policy."""

    def authorize_commissioning(
        self, request: CommissioningAuthorizationRequest
    ) -> CommissioningAuthorization:
        """Authenticate the actor and authorize this exact evidence under policy.

        Implementations must enforce current identity status, permissions,
        role assignments and separation-of-duties rules. Return only a
        provider-issued authorization for an approved request; otherwise raise
        or return no authorization. GridForge fails closed in either case.
        """
        ...


class CommissioningAuthorizationDenied(RuntimeError):
    """Commissioning cannot proceed because trusted authorization is absent or invalid."""


def require_commissioning_authorization(
    provider: OrganisationalCommissioningIdentityProvider | None,
    request: CommissioningAuthorizationRequest,
) -> CommissioningAuthorization:
    """Require a provider-issued authorization bound to the exact request."""
    if provider is None or not callable(getattr(provider, "authorize_commissioning", None)):
        raise CommissioningAuthorizationDenied(
            "Commissioning is blocked: no organisational identity and policy provider is available."
        )
    try:
        authorization = provider.authorize_commissioning(request)
    except Exception as exc:
        raise CommissioningAuthorizationDenied(
            "Commissioning is blocked: the organisational provider could not establish authorization."
        ) from exc
    if not isinstance(authorization, CommissioningAuthorization):
        raise CommissioningAuthorizationDenied(
            "Commissioning is blocked: the provider returned no valid authorization record."
        )
    expected = (
        request.action, request.project_id, request.activation_generation,
        request.scope_type, request.scope_id, request.evidence_revision,
        request.evidence_fingerprint,
    )
    actual = (
        authorization.action, authorization.project_id, authorization.activation_generation,
        authorization.scope_type, authorization.scope_id, authorization.evidence_revision,
        authorization.evidence_fingerprint,
    )
    if actual != expected:
        raise CommissioningAuthorizationDenied(
            "Commissioning is blocked: provider authorization does not match the active project and exact evidence revision."
        )
    return authorization


def verify_persisted_commissioning_authorization(
    provider: OrganisationalCommissioningIdentityProvider | None,
    authorization: CommissioningAuthorization,
) -> bool:
    """Verify a persisted provider attestation before projecting approval status."""
    if provider is None or not isinstance(authorization, CommissioningAuthorization):
        return False
    verifier = getattr(provider, "verify_commissioning_authorization", None)
    if not callable(verifier):
        return False
    try:
        return verifier(authorization) is True
    except Exception:
        return False


__all__ = [
    "CommissioningAuthorizationRequest",
    "CommissioningAuthorization",
    "OrganisationalCommissioningIdentityProvider",
    "CommissioningAuthorizationDenied",
    "require_commissioning_authorization",
    "verify_persisted_commissioning_authorization",
]
