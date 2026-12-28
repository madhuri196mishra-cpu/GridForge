"""External signing and independent retention contracts for Protection audit checkpoints.

Concrete implementations belong to deployment infrastructure. This module
contains no private keys, cryptographic primitive implementation, or local
trust-root configuration.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Protocol


class ProtectionAuditCheckpointSigner(Protocol):
    """External signer/verifier backed by deployment-managed identity and keys."""

    def sign_checkpoint(self, checkpoint: Mapping[str, Any]) -> Mapping[str, Any]:
        """Return a signed envelope binding the exact checkpoint payload."""
        ...

    def verify_checkpoint(self, signed_checkpoint: Mapping[str, Any]) -> bool:
        """Verify signature, key status, algorithm policy and checkpoint payload."""
        ...


class ProtectionAuditCheckpointRepository(Protocol):
    """Independent retention service, separate from the SQLite audit database."""

    def store_checkpoint(self, signed_checkpoint: Mapping[str, Any]) -> None:
        """Durably retain a signed checkpoint; conflicting IDs must be rejected."""
        ...

    def load_latest_checkpoint(self, audit_stream_id: str) -> Mapping[str, Any] | None:
        """Return the latest independently retained signed checkpoint."""
        ...


class ProtectionAuditCheckpointService:
    """Fail-closed coordinator for signing, retaining and verifying checkpoints."""

    def __init__(self, signer: ProtectionAuditCheckpointSigner,
                 repository: ProtectionAuditCheckpointRepository) -> None:
        if not callable(getattr(signer, "sign_checkpoint", None)) or not callable(
            getattr(signer, "verify_checkpoint", None)
        ):
            raise TypeError("signer must implement sign_checkpoint and verify_checkpoint.")
        if not callable(getattr(repository, "store_checkpoint", None)) or not callable(
            getattr(repository, "load_latest_checkpoint", None)
        ):
            raise TypeError("repository must implement store_checkpoint and load_latest_checkpoint.")
        self._signer = signer
        self._repository = repository

    def seal_checkpoint(self, checkpoint: Mapping[str, Any]) -> Mapping[str, Any]:
        if not isinstance(checkpoint, Mapping):
            raise TypeError("checkpoint must be a mapping.")
        if checkpoint.get("schema") != "gridforge.protection-operator-audit-checkpoint.v1":
            raise ValueError("Unsupported Protection audit checkpoint schema.")
        sequence = checkpoint.get("sequence")
        record_hash = checkpoint.get("record_hash")
        if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 0:
            raise ValueError("Checkpoint sequence must be a non-negative integer.")
        if not isinstance(record_hash, str) or not record_hash:
            raise ValueError("Checkpoint record_hash is required.")
        audit_stream_id = checkpoint.get("audit_stream_id")
        if not isinstance(audit_stream_id, str) or not audit_stream_id.strip():
            raise ValueError("Checkpoint audit_stream_id is required.")
        signed = self._signer.sign_checkpoint(dict(checkpoint))
        if not isinstance(signed, Mapping):
            raise PermissionError("Trusted checkpoint signer returned an invalid envelope.")
        envelope = dict(signed)
        payload = envelope.get("checkpoint")
        if not isinstance(payload, Mapping) or dict(payload) != dict(checkpoint):
            raise PermissionError("Signed checkpoint envelope does not bind the exact checkpoint payload.")
        if self._signer.verify_checkpoint(envelope) is not True:
            raise PermissionError("Signed Protection audit checkpoint failed independent verification.")
        self._repository.store_checkpoint(envelope)
        return envelope

    def read_verified_checkpoint(self, audit_stream_id: str) -> Mapping[str, Any] | None:
        if not isinstance(audit_stream_id, str) or not audit_stream_id.strip():
            raise ValueError("audit_stream_id is required.")
        envelope = self._repository.load_latest_checkpoint(audit_stream_id)
        if envelope is None:
            return None
        if not isinstance(envelope, Mapping) or self._signer.verify_checkpoint(envelope) is not True:
            raise PermissionError("Retained Protection audit checkpoint is invalid or unverifiable.")
        checkpoint = envelope.get("checkpoint")
        if not isinstance(checkpoint, Mapping):
            raise PermissionError("Retained Protection audit checkpoint has no payload.")
        if checkpoint.get("schema") != "gridforge.protection-operator-audit-checkpoint.v1":
            raise PermissionError("Retained Protection audit checkpoint schema is unsupported.")
        if checkpoint.get("audit_stream_id") != audit_stream_id:
            raise PermissionError("Retained Protection audit checkpoint belongs to a different audit stream.")
        return dict(checkpoint)
