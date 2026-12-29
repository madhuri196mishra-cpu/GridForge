# ============================================================
# File: core/application/command.py
# GridForge V2 — Application Command
# Author: Subhendu Mishra
# ============================================================

"""
GridForge V2 — Application Command
===================================

Immutable application command envelope.

Architectural responsibilities
-------------------------------

A Command represents application intent.

A Command:

    * is immutable;
    * identifies the requested application operation;
    * carries immutable value data;
    * carries command identity metadata;
    * carries optional correlation metadata;
    * carries optional causation metadata.

A Command does NOT:

    * mutate Core;
    * resolve domain objects;
    * perform topology operations;
    * perform engineering calculations;
    * access UI state;
    * execute handlers.

Command execution belongs to CommandManager and the
registered command handler.

Metadata
--------

command_id
    Unique identity of this command instance.

correlation_id
    Identifies the larger application workflow/correlation.

causation_id
    Identifies the command/event that caused this command,
    when applicable.

document_id / expected_document_revision
    Optional immutable optimistic fence for a persistent SLD document.
    Application attaches both together before dispatch; handlers never
    resolve or infer the active document identity themselves.

Lifecycle
---------

CommandManager does not clone or rewrite commands during
normal execution or redo.

Correlation and causation metadata are supplied when the
command is constructed.

There is no generic payload-reconstruction API. The explicit
``with_document_scope()`` operation is narrowly limited to adding the
Application-owned optimistic document fence; it preserves the original
specialized command class, payload and identity.

Author:
    Subhendu Mishra
"""

from __future__ import annotations

from dataclasses import dataclass
from copy import copy
from types import MappingProxyType
from typing import Any, Mapping
from uuid import UUID, uuid4


# ============================================================
# IMMUTABILITY HELPERS
# ============================================================

def _freeze_value(value: Any) -> Any:
    """
    Recursively convert supported mutable container values
    into immutable equivalents.

    Supported conversions:

        Mapping
            -> MappingProxyType

        list
            -> tuple

        tuple
            -> tuple with recursively frozen members

        set
            -> frozenset

        frozenset
            -> frozenset with recursively frozen members

    Other values are retained as-is.
    """

    if isinstance(value, Mapping):
        return MappingProxyType(
            {
                key: _freeze_value(item)
                for key, item in value.items()
            }
        )

    if isinstance(value, list):
        return tuple(
            _freeze_value(item)
            for item in value
        )

    if isinstance(value, tuple):
        return tuple(
            _freeze_value(item)
            for item in value
        )

    if isinstance(value, set):
        return frozenset(
            _freeze_value(item)
            for item in value
        )

    if isinstance(value, frozenset):
        return frozenset(
            _freeze_value(item)
            for item in value
        )

    return value


# ============================================================
# COMMAND
# ============================================================

@dataclass(frozen=True, slots=True)
class Command:
    """
    Immutable application command envelope.

    Specialized application commands inherit from this class
    and provide their own typed constructors.

    The base Command contains only the common command envelope.
    Domain meaning remains in the specialized command and Core
    application handler/service layers.
    """

    command_type: str
    payload: Mapping[str, Any]

    command_id: UUID
    correlation_id: UUID | None = None
    causation_id: UUID | None = None
    document_id: str | None = None
    expected_document_revision: int | None = None

    # ========================================================
    # POST INITIALIZATION
    # ========================================================

    def __post_init__(self) -> None:
        """
        Validate and freeze command data.

        The payload is recursively converted into immutable
        container structures so callers cannot mutate the
        command through mutable nested containers.
        """

        if not isinstance(self.command_type, str):
            raise TypeError(
                "command_type must be a string."
            )

        if not self.command_type:
            raise ValueError(
                "command_type must not be empty."
            )

        if not isinstance(self.command_id, UUID):
            raise TypeError(
                "command_id must be a UUID."
            )

        if (
            self.correlation_id is not None
            and not isinstance(self.correlation_id, UUID)
        ):
            raise TypeError(
                "correlation_id must be a UUID or None."
            )

        if (
            self.causation_id is not None
            and not isinstance(self.causation_id, UUID)
        ):
            raise TypeError(
                "causation_id must be a UUID or None."
            )
        if self.document_id is not None and (
            not isinstance(self.document_id, str) or not self.document_id.strip()
        ):
            raise ValueError("document_id must be a non-empty string or None.")
        if self.expected_document_revision is not None and (
            isinstance(self.expected_document_revision, bool)
            or not isinstance(self.expected_document_revision, int)
            or self.expected_document_revision < 0
        ):
            raise ValueError("expected_document_revision must be a non-negative integer or None.")
        if (self.document_id is None) != (self.expected_document_revision is None):
            raise ValueError("document_id and expected_document_revision must be supplied together.")

        if not isinstance(self.payload, Mapping):
            raise TypeError(
                "payload must be a mapping."
            )

        payload = dict(self.payload)
        creates_electrical_equipment = (
            self.command_type.startswith("model.create_")
            and self.command_type != "model.create_relay"
        ) or self.command_type in {
            "connectivity.insert_equipment_into_connection",
            "connectivity.attach_voltage_instrument_shunt",
        }
        if creates_electrical_equipment:
            raw_incarnation_id = payload.get("equipment_incarnation_id")
            if raw_incarnation_id is None:
                incarnation_id = str(uuid4())
            elif isinstance(raw_incarnation_id, UUID):
                incarnation_id = str(raw_incarnation_id)
            elif isinstance(raw_incarnation_id, str):
                try:
                    incarnation_id = str(UUID(raw_incarnation_id))
                except (ValueError, AttributeError) as exc:
                    raise ValueError(
                        "equipment_incarnation_id must be a canonical UUID."
                    ) from exc
                if raw_incarnation_id != incarnation_id:
                    raise ValueError(
                        "equipment_incarnation_id must use canonical lowercase UUID form."
                    )
            else:
                raise TypeError(
                    "equipment_incarnation_id must be a UUID, canonical UUID string or None."
                )
            payload["equipment_incarnation_id"] = incarnation_id

        object.__setattr__(
            self,
            "payload",
            _freeze_value(payload),
        )

    @property
    def equipment_incarnation_id(self) -> str | None:
        """Equipment incarnation carried by an equipment-creation command."""
        value = self.payload.get("equipment_incarnation_id")
        return value if isinstance(value, str) else None


    def with_document_scope(
        self, *, document_id: str, expected_document_revision: int
    ) -> "Command":
        """Return this same typed command with an immutable document revision fence.

        This explicit scope-copy operation preserves the specialized command
        class, command identity and immutable payload. It is the sole supported
        way for Application to attach the active document's optimistic fence.
        """
        if not isinstance(document_id, str) or not document_id.strip():
            raise ValueError("document_id must be a non-empty string.")
        if (
            isinstance(expected_document_revision, bool)
            or not isinstance(expected_document_revision, int)
            or expected_document_revision < 0
        ):
            raise ValueError("expected_document_revision must be a non-negative integer.")
        scoped = copy(self)
        object.__setattr__(scoped, "document_id", document_id.strip())
        object.__setattr__(scoped, "expected_document_revision", expected_document_revision)
        return scoped

    def with_equipment_incarnation_id(self, value: str) -> "Command":
        """Return an immutable command envelope carrying the supplied incarnation."""
        payload = dict(self.payload)
        payload["equipment_incarnation_id"] = value
        return Command(
            command_type=self.command_type,
            payload=payload,
            command_id=self.command_id,
            correlation_id=self.correlation_id,
            causation_id=self.causation_id,
            document_id=self.document_id,
            expected_document_revision=self.expected_document_revision,
        )


# ============================================================
# PUBLIC API
# ============================================================

__all__ = [
    "Command",
]
