"""Application commands for project-owned Control FBD presentation layout."""

from __future__ import annotations

from typing import Any, Mapping
from uuid import UUID, uuid4

from ..command import Command

SET_CONTROL_FBD_NODE_POSITION = "control.fbd.set_node_position"


def _envelope(command_type: str, payload: Mapping[str, Any], command_id: UUID | None) -> dict[str, Any]:
    return {
        "command_type": command_type,
        "payload": dict(payload),
        "command_id": command_id or uuid4(),
    }


class SetControlFBDNodePosition(Command):
    """Set canvas placement without mutating the Core FBD engineering graph."""

    def __init__(
        self, *, document_id: str, page_id: str, node_id: str, x: float, y: float,
        command_id: UUID | None = None,
    ) -> None:
        for name, value in (("document_id", document_id), ("page_id", page_id), ("node_id", node_id)):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string.")
        super().__init__(**_envelope(
            SET_CONTROL_FBD_NODE_POSITION,
            {
                "document_id": document_id.strip(),
                "page_id": page_id.strip(),
                "node_id": node_id.strip(),
                "x": x,
                "y": y,
            },
            command_id,
        ))


__all__ = ["SET_CONTROL_FBD_NODE_POSITION", "SetControlFBDNodePosition"]
