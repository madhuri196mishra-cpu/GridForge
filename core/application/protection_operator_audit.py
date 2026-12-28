"""Trusted append-only audit sink contract for Protection operator authorizations.

The implementation is supplied by the deployment's durable audit backend.
This protocol does not claim durability or tamper resistance by itself.
"""
from __future__ import annotations

from collections.abc import Mapping
import hashlib
import json
import math
from pathlib import Path
import sqlite3
from threading import RLock
from typing import Any, Protocol


class ProtectionOperatorAuthorizationAuditSink(Protocol):
    """Deployment-owned sink for authorization issuance evidence."""

    def append_authorization_record(self, record: Mapping[str, Any]) -> None:
        """Durably append one idempotent, immutable authorization audit record.

        Implementations must reject conflicting reuse of authorization_id and
        preserve the supplied payload digest and record identity.
        """
        ...


class ProtectionOperatorAuthorizationAuditStore:
    """SQLite-backed append-only sink for signed Protection authorization evidence.

    The database path is deployment-owned. Integrity is hash-chained within
    this database; operators must still protect the database and its backups.
    """

    def __init__(self, database_path: str) -> None:
        if not isinstance(database_path, str) or not database_path.strip():
            raise ValueError("database_path must be a non-empty string.")
        self.database_path = database_path
        self._lock = RLock()

    @staticmethod
    def _canonical(value: Any) -> str:
        def plain(item: Any) -> Any:
            if isinstance(item, Mapping):
                return {str(key): plain(value) for key, value in item.items()}
            if isinstance(item, (tuple, list)):
                return [plain(value) for value in item]
            if item is None or isinstance(item, (str, int, bool)):
                return item
            if isinstance(item, float) and math.isfinite(item):
                return item
            raise TypeError("Authorization audit records must contain finite JSON values only.")
        return json.dumps(plain(value), sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)

    def _connect(self) -> sqlite3.Connection:
        path = Path(self.database_path).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(path, timeout=2.0)
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA synchronous=FULL")
        connection.execute("PRAGMA busy_timeout=2000")
        connection.execute(
            "CREATE TABLE IF NOT EXISTS protection_operator_authorization_audit ("
            "sequence INTEGER PRIMARY KEY AUTOINCREMENT, authorization_id TEXT NOT NULL UNIQUE, "
            "signed_payload_digest TEXT NOT NULL, record_json TEXT NOT NULL, "
            "previous_hash TEXT NOT NULL, record_hash TEXT NOT NULL)"
        )
        connection.execute(
            "CREATE TRIGGER IF NOT EXISTS protection_operator_audit_no_update "
            "BEFORE UPDATE ON protection_operator_authorization_audit "
            "BEGIN SELECT RAISE(ABORT, 'Protection operator audit records are append-only'); END"
        )
        connection.execute(
            "CREATE TRIGGER IF NOT EXISTS protection_operator_audit_no_delete "
            "BEFORE DELETE ON protection_operator_authorization_audit "
            "BEGIN SELECT RAISE(ABORT, 'Protection operator audit records are append-only'); END"
        )
        return connection

    def append_authorization_record(self, record: Mapping[str, Any]) -> None:
        if not isinstance(record, Mapping):
            raise TypeError("record must be a mapping.")
        authorization_id = record.get("authorization_id")
        payload_digest = record.get("signed_payload_digest")
        payload = record.get("signed_payload")
        if not isinstance(authorization_id, str) or not authorization_id.strip():
            raise ValueError("authorization_id is required.")
        if not isinstance(payload_digest, str) or len(payload_digest) != 64:
            raise ValueError("signed_payload_digest must be a SHA-256 digest.")
        canonical_payload = self._canonical(payload)
        actual_digest = hashlib.sha256(canonical_payload.encode("utf-8")).hexdigest()
        if actual_digest != payload_digest:
            raise ValueError("Authorization audit payload digest does not match the signed payload.")
        record_json = self._canonical(record)
        with self._lock:
            connection = self._connect()
            try:
                connection.execute("BEGIN IMMEDIATE")
                existing = connection.execute(
                    "SELECT record_json FROM protection_operator_authorization_audit WHERE authorization_id=?",
                    (authorization_id,),
                ).fetchone()
                if existing is not None:
                    if existing[0] != record_json:
                        raise ValueError("Conflicting reuse of Protection authorization_id is rejected.")
                    connection.commit()
                    return
                prior = connection.execute(
                    "SELECT record_hash FROM protection_operator_authorization_audit ORDER BY sequence DESC LIMIT 1"
                ).fetchone()
                previous_hash = prior[0] if prior else "GENESIS"
                sequence = connection.execute(
                    "SELECT COALESCE(MAX(sequence), 0) + 1 FROM protection_operator_authorization_audit"
                ).fetchone()[0]
                hash_input = self._canonical({
                    "sequence": sequence,
                    "authorization_id": authorization_id,
                    "signed_payload_digest": payload_digest,
                    "record_json": record_json,
                    "previous_hash": previous_hash,
                })
                record_hash = hashlib.sha256(hash_input.encode("utf-8")).hexdigest()
                connection.execute(
                    "INSERT INTO protection_operator_authorization_audit "
                    "(sequence, authorization_id, signed_payload_digest, record_json, previous_hash, record_hash) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (sequence, authorization_id, payload_digest, record_json, previous_hash, record_hash),
                )
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            finally:
                connection.close()


    def _connect_readonly(self) -> sqlite3.Connection:
        """Open an existing audit database without schema or journal mutations."""
        path = Path(self.database_path).expanduser().resolve()
        connection = sqlite3.connect(
            f"file:{path.as_posix()}?mode=ro", uri=True, timeout=2.0,
        )
        connection.execute("PRAGMA query_only=ON")
        connection.execute("PRAGMA busy_timeout=2000")
        return connection

    def verify_integrity(
        self, trusted_checkpoint: Mapping[str, Any] | None = None,
        *, audit_stream_id: str | None = None,
    ) -> Mapping[str, Any]:
        """Verify every stored row and optionally anchor the chain to an external checkpoint.

        A checkpoint is trusted only when its authenticity is verified by a
        deployment-owned signer/verifier outside this store. This method checks
        its exact sequence/hash binding; it does not authenticate the signer.
        """
        if audit_stream_id is not None and (not isinstance(audit_stream_id, str) or not audit_stream_id.strip()):
            raise ValueError("audit_stream_id must be a non-empty project identity.")
        if trusted_checkpoint is not None:
            if not isinstance(trusted_checkpoint, Mapping):
                raise TypeError("trusted_checkpoint must be a mapping.")
            checkpoint_sequence = trusted_checkpoint.get("sequence")
            checkpoint_hash = trusted_checkpoint.get("record_hash")
            checkpoint_stream_id = trusted_checkpoint.get("audit_stream_id")
            if not isinstance(checkpoint_stream_id, str) or not checkpoint_stream_id.strip():
                raise ValueError("Trusted checkpoint must identify its audit stream.")
            if audit_stream_id is not None and checkpoint_stream_id != audit_stream_id:
                raise ValueError("Trusted checkpoint belongs to a different audit stream.")
            if isinstance(checkpoint_sequence, bool) or not isinstance(checkpoint_sequence, int) or checkpoint_sequence < 0:
                raise ValueError("Checkpoint sequence must be a non-negative integer.")
            if not isinstance(checkpoint_hash, str) or (
                checkpoint_hash != "GENESIS" and (
                    len(checkpoint_hash) != 64
                    or any(character not in "0123456789abcdef" for character in checkpoint_hash)
                )
            ):
                raise ValueError("Checkpoint record_hash must be GENESIS or a lowercase SHA-256 digest.")
        else:
            checkpoint_sequence = None
            checkpoint_hash = None

        with self._lock:
            connection = self._connect_readonly()
            try:
                rows = connection.execute(
                    "SELECT sequence, authorization_id, signed_payload_digest, record_json, "
                    "previous_hash, record_hash FROM protection_operator_authorization_audit "
                    "ORDER BY sequence ASC"
                ).fetchall()
            finally:
                connection.close()

        previous_hash = "GENESIS"
        verified = 0
        checkpoint_found = checkpoint_sequence == 0 and checkpoint_hash == "GENESIS"
        for row in rows:
            sequence, authorization_id, payload_digest, record_json, stored_previous, stored_hash = row
            expected_sequence = verified + 1
            if sequence != expected_sequence:
                raise ValueError(
                    f"Protection authorization audit sequence gap: expected {expected_sequence}, found {sequence}."
                )
            if stored_previous != previous_hash:
                raise ValueError(f"Protection authorization audit previous-hash mismatch at sequence {sequence}.")
            try:
                record = json.loads(record_json)
                payload = record.get("signed_payload")
                actual_payload_digest = hashlib.sha256(
                    self._canonical(payload).encode("utf-8")
                ).hexdigest()
            except (TypeError, ValueError, json.JSONDecodeError) as error:
                raise ValueError(f"Malformed Protection authorization audit record at sequence {sequence}.") from error
            if audit_stream_id is not None and record.get("project_id") != audit_stream_id:
                raise ValueError("Protection authorization audit database contains a record from another project stream.")
            if (
                record.get("authorization_id") != authorization_id
                or record.get("signed_payload_digest") != payload_digest
                or actual_payload_digest != payload_digest
            ):
                raise ValueError(f"Protection authorization audit payload identity mismatch at sequence {sequence}.")
            hash_input = self._canonical({
                "sequence": sequence,
                "authorization_id": authorization_id,
                "signed_payload_digest": payload_digest,
                "record_json": record_json,
                "previous_hash": stored_previous,
            })
            expected_hash = hashlib.sha256(hash_input.encode("utf-8")).hexdigest()
            if stored_hash != expected_hash:
                raise ValueError(f"Protection authorization audit record hash mismatch at sequence {sequence}.")
            previous_hash = stored_hash
            verified += 1
            if sequence == checkpoint_sequence:
                checkpoint_found = stored_hash == checkpoint_hash
                if not checkpoint_found:
                    raise ValueError("Protection authorization audit does not match the trusted checkpoint.")

        if checkpoint_sequence is not None and not checkpoint_found:
            raise ValueError("Trusted checkpoint is ahead of or absent from the stored audit chain.")
        return {
            "valid": True,
            "verified_records": verified,
            "last_sequence": verified,
            "last_record_hash": previous_hash,
            "checkpoint_verified": checkpoint_sequence is not None,
        }

    def create_integrity_checkpoint(self, audit_stream_id: str) -> Mapping[str, Any]:
        """Return an unsigned project-bound chain anchor for an external signer."""
        if not isinstance(audit_stream_id, str) or not audit_stream_id.strip():
            raise ValueError("audit_stream_id must be a non-empty project identity.")
        self.verify_integrity(audit_stream_id=audit_stream_id)
        with self._lock:
            connection = self._connect_readonly()
            try:
                row = connection.execute(
                    "SELECT sequence, record_hash FROM protection_operator_authorization_audit "
                    "ORDER BY sequence DESC LIMIT 1"
                ).fetchone()
            finally:
                connection.close()
        sequence, record_hash = row if row is not None else (0, "GENESIS")
        return {
            "schema": "gridforge.protection-operator-audit-checkpoint.v1",
            "audit_stream_id": audit_stream_id,
            "sequence": sequence,
            "record_hash": record_hash,
        }
