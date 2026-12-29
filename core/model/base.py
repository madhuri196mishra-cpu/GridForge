# ============================================================
# File: core/model/base.py
# GridForge V2 — Electrical Object Identity Model
# Author: Subhendu Mishra
# ============================================================

"""Common identity and validation contract for GridForge model objects."""

from __future__ import annotations

from abc import ABC
from typing import Any
from uuid import UUID, uuid4


_UNSET_INCARNATION = object()


class ElectricalObject(ABC):
    """Root Core identity contract for physical engineering objects.

    ``id`` is stable, ``name`` is mutable, ``TYPE`` is canonical, and
    ``validate()`` is the public Core validation entry point.
    """

    TYPE = "ELECTRICAL_OBJECT"

    def __init__(self, id: str, name: str = "", *, incarnation_id: UUID | str | None | object = _UNSET_INCARNATION) -> None:
        if id is None: raise ValueError("Object ID cannot be None.")
        if not isinstance(id, str): raise TypeError("Object ID must be a string.")
        normalized_id = id.strip()
        if not normalized_id: raise ValueError("Object ID cannot be empty.")
        if name is None: name = ""
        if not isinstance(name, str): raise TypeError("Object name must be a string.")
        if incarnation_id is _UNSET_INCARNATION:
            normalized_incarnation = uuid4()
        elif incarnation_id is None:
            normalized_incarnation = None
        elif isinstance(incarnation_id, UUID):
            normalized_incarnation = incarnation_id
        elif isinstance(incarnation_id, str):
            try:
                normalized_incarnation = UUID(incarnation_id)
            except (ValueError, AttributeError) as exc:
                raise ValueError("Equipment incarnation ID must be a valid UUID.") from exc
        else:
            raise TypeError("Equipment incarnation ID must be a UUID, UUID string, or None.")
        object.__setattr__(self, "_id", normalized_id)
        object.__setattr__(self, "_incarnation_id", normalized_incarnation)
        self.name = name.strip() or normalized_id

    @property
    def id(self) -> str:
        return self._id

    @id.setter
    def id(self, value: str) -> None:
        raise AttributeError("ElectricalObject.id is immutable after construction.")

    @property
    def incarnation_id(self) -> UUID | None:
        """Durable identity of this equipment incarnation; None means legacy-unqualified."""
        return self._incarnation_id

    @incarnation_id.setter
    def incarnation_id(self, value: UUID | str | None) -> None:
        raise AttributeError("ElectricalObject.incarnation_id is immutable after construction.")

    @property
    def identity_qualified(self) -> bool:
        return isinstance(self._incarnation_id, UUID)

    @property
    def element_type(self) -> str:
        model_type = getattr(self.__class__, "TYPE", None)
        if not isinstance(model_type, str): return self.__class__.__name__
        model_type = model_type.strip()
        return model_type or self.__class__.__name__

    def validate_parameters(self) -> bool:
        if not isinstance(self._id, str) or not self._id.strip(): raise ValueError("Object ID cannot be empty.")
        if not isinstance(self.name, str) or not self.name.strip(): raise ValueError("Object name cannot be empty.")
        if self._incarnation_id is not None and not isinstance(self._incarnation_id, UUID):
            raise ValueError("Equipment incarnation identity must be a UUID or legacy-unqualified None.")
        return True

    def validate(self) -> bool:
        self.validate_parameters()
        terminals = getattr(self, "terminals", None)
        if terminals is not None:
            roles: list[str] = []
            for terminal in tuple(terminals):
                if getattr(terminal, "owner", None) is not self:
                    raise ValueError("Core Terminal owner must be its owning equipment.")
                role = getattr(terminal, "role", None)
                if not isinstance(role, str) or not role.strip():
                    raise ValueError("Core Terminal role must be a non-empty string.")
                if role in roles:
                    raise ValueError(
                        f"Duplicate Core terminal role {role!r} on equipment {self.id!r}."
                    )
                roles.append(role)
        return True

    def __eq__(self, other: object) -> bool:
        if self is other: return True
        if other is None: return NotImplemented
        if type(self) is not type(other): return NotImplemented
        return self.id == other.id  # type: ignore[attr-defined]

    def __hash__(self) -> int:
        return hash((type(self), self.id))

    def summary(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.name, "type": self.element_type}

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} id={self.id}>"


__all__ = ["ElectricalObject"]
