"""Immutable Application commands for Logic Control and Ladder editing.

Author: Subhendu Mishra
"""

from __future__ import annotations

from typing import Any, Mapping
from uuid import UUID, uuid4

from ..command import Command

ADD_CONTROL_COMPONENT = "control.add_component"
REMOVE_CONTROL_COMPONENT = "control.remove_component"
CONNECT_CONTROL_SIGNALS = "control.connect_signals"
DISCONNECT_CONTROL_SIGNALS = "control.disconnect_signals"
ADD_LOGIC_DEPENDENCY = "control.add_dependency"
REMOVE_LOGIC_DEPENDENCY = "control.remove_dependency"
ADD_LADDER_RUNG = "control.add_rung"
REMOVE_LADDER_RUNG = "control.remove_rung"
MOVE_LADDER_ELEMENT = "control.move_element"
UPDATE_CONTROL_COMPONENT = "control.update_component"
SET_LADDER_RUNG_ENABLED = "control.set_rung_enabled"
MOVE_LADDER_RUNG = "control.move_rung"
ADD_CONTROL_ACTION_BINDING = "control.add_action_binding"
REMOVE_CONTROL_ACTION_BINDING = "control.remove_action_binding"
ADD_CONTROL_INTERLOCK = "control.add_interlock"
REMOVE_CONTROL_INTERLOCK = "control.remove_interlock"
ADD_DYNAMIC_CONTROL_ASSOCIATION = "control.add_dynamic_association"
REMOVE_DYNAMIC_CONTROL_ASSOCIATION = "control.remove_dynamic_association"
SET_CONTROL_SIGNAL_MAPPING = "control.set_signal_mapping"


def _envelope(command_type: str, payload: Mapping[str, Any], *, command_id: UUID | None,
              correlation_id: UUID | None, causation_id: UUID | None) -> dict[str, Any]:
    return {
        "command_type": command_type,
        "payload": dict(payload),
        "command_id": command_id or uuid4(),
        "correlation_id": correlation_id,
        "causation_id": causation_id,
    }


class AddControlComponent(Command):
    def __init__(self, *, component_id: str, component_type: str, rung_id: str,
                 configuration: Mapping[str, Any] | None = None, position: int | None = None,
                 command_id: UUID | None = None, correlation_id: UUID | None = None,
                 causation_id: UUID | None = None) -> None:
        if not str(component_id).strip() or not str(component_type).strip() or not str(rung_id).strip():
            raise ValueError("component_id, component_type and rung_id are required.")
        payload = {"component_id": component_id, "component_type": component_type,
                   "rung_id": rung_id, "configuration": dict(configuration or {})}
        if position is not None:
            payload["position"] = int(position)
        super().__init__(**_envelope(ADD_CONTROL_COMPONENT, payload,
                                     command_id=command_id, correlation_id=correlation_id,
                                     causation_id=causation_id))


class RemoveControlComponent(Command):
    def __init__(self, *, component_id: str, command_id: UUID | None = None,
                 correlation_id: UUID | None = None, causation_id: UUID | None = None) -> None:
        super().__init__(**_envelope(REMOVE_CONTROL_COMPONENT, {"component_id": component_id},
                                     command_id=command_id, correlation_id=correlation_id,
                                     causation_id=causation_id))


class ConnectControlSignals(Command):
    def __init__(self, *, source_component: str, source_output: str, target_component: str,
                 target_input: str, command_id: UUID | None = None, correlation_id: UUID | None = None,
                 causation_id: UUID | None = None) -> None:
        payload = {"source_component": source_component, "source_output": source_output,
                   "target_component": target_component, "target_input": target_input}
        super().__init__(**_envelope(CONNECT_CONTROL_SIGNALS, payload,
                                     command_id=command_id, correlation_id=correlation_id,
                                     causation_id=causation_id))


class DisconnectControlSignals(Command):
    def __init__(self, *, source_component: str, source_output: str, target_component: str, target_input: str, command_id: UUID | None = None, correlation_id: UUID | None = None, causation_id: UUID | None = None) -> None:
        payload = {"source_component": source_component, "source_output": source_output, "target_component": target_component, "target_input": target_input}
        super().__init__(**_envelope(DISCONNECT_CONTROL_SIGNALS, payload, command_id=command_id, correlation_id=correlation_id, causation_id=causation_id))


class AddLogicDependency(Command):
    def __init__(self, *, source_component: str, target_component: str,
                 command_id: UUID | None = None, correlation_id: UUID | None = None,
                 causation_id: UUID | None = None) -> None:
        super().__init__(**_envelope(ADD_LOGIC_DEPENDENCY,
                                     {"source_component": source_component, "target_component": target_component},
                                     command_id=command_id, correlation_id=correlation_id,
                                     causation_id=causation_id))


class RemoveLogicDependency(Command):
    def __init__(self, *, source_component: str, target_component: str, command_id: UUID | None = None, correlation_id: UUID | None = None, causation_id: UUID | None = None) -> None:
        super().__init__(**_envelope(REMOVE_LOGIC_DEPENDENCY, {"source_component": source_component, "target_component": target_component}, command_id=command_id, correlation_id=correlation_id, causation_id=causation_id))


class AddLadderRung(Command):
    def __init__(self, *, rung_id: str, order: int | None = None, enabled: bool = True,
                 command_id: UUID | None = None, correlation_id: UUID | None = None,
                 causation_id: UUID | None = None) -> None:
        payload: dict[str, Any] = {"rung_id": rung_id, "enabled": enabled}
        if order is not None:
            payload["order"] = int(order)
        super().__init__(**_envelope(ADD_LADDER_RUNG, payload,
                                     command_id=command_id, correlation_id=correlation_id,
                                     causation_id=causation_id))


class RemoveLadderRung(Command):
    def __init__(self, *, rung_id: str, command_id: UUID | None = None,
                 correlation_id: UUID | None = None, causation_id: UUID | None = None) -> None:
        super().__init__(**_envelope(REMOVE_LADDER_RUNG, {"rung_id": rung_id},
                                     command_id=command_id, correlation_id=correlation_id,
                                     causation_id=causation_id))


class MoveLadderElement(Command):
    def __init__(self, *, component_id: str, rung_id: str, position: int,
                 command_id: UUID | None = None, correlation_id: UUID | None = None,
                 causation_id: UUID | None = None) -> None:
        super().__init__(**_envelope(MOVE_LADDER_ELEMENT,
                                     {"component_id": component_id, "rung_id": rung_id, "position": int(position)},
                                     command_id=command_id, correlation_id=correlation_id,
                                     causation_id=causation_id))


class UpdateControlComponent(Command):
    def __init__(self, *, component_id: str, component_type: str,
                 configuration: Mapping[str, Any] | None = None,
                 command_id: UUID | None = None, correlation_id: UUID | None = None,
                 causation_id: UUID | None = None) -> None:
        payload = {
            "component_id": str(component_id),
            "component_type": str(component_type),
            "configuration": dict(configuration or {}),
        }
        super().__init__(**_envelope(UPDATE_CONTROL_COMPONENT, payload,
                                     command_id=command_id, correlation_id=correlation_id,
                                     causation_id=causation_id))


class SetLadderRungEnabled(Command):
    def __init__(self, *, rung_id: str, enabled: bool,
                 command_id: UUID | None = None, correlation_id: UUID | None = None,
                 causation_id: UUID | None = None) -> None:
        super().__init__(**_envelope(SET_LADDER_RUNG_ENABLED,
                                     {"rung_id": str(rung_id), "enabled": bool(enabled)},
                                     command_id=command_id, correlation_id=correlation_id,
                                     causation_id=causation_id))


class MoveLadderRung(Command):
    def __init__(self, *, rung_id: str, order: int,
                 command_id: UUID | None = None, correlation_id: UUID | None = None,
                 causation_id: UUID | None = None) -> None:
        super().__init__(**_envelope(MOVE_LADDER_RUNG,
                                     {"rung_id": str(rung_id), "order": int(order)},
                                     command_id=command_id, correlation_id=correlation_id,
                                     causation_id=causation_id))


class AddControlActionBinding(Command):
    def __init__(self, *, binding: Mapping[str, Any], command_id: UUID | None = None, correlation_id: UUID | None = None, causation_id: UUID | None = None) -> None:
        super().__init__(**_envelope(ADD_CONTROL_ACTION_BINDING, {"binding": dict(binding)}, command_id=command_id, correlation_id=correlation_id, causation_id=causation_id))

class RemoveControlActionBinding(Command):
    def __init__(self, *, binding_id: str, command_id: UUID | None = None, correlation_id: UUID | None = None, causation_id: UUID | None = None) -> None:
        super().__init__(**_envelope(REMOVE_CONTROL_ACTION_BINDING, {"binding_id": str(binding_id)}, command_id=command_id, correlation_id=correlation_id, causation_id=causation_id))

class AddControlInterlock(Command):
    def __init__(self, *, configuration: Mapping[str, Any], command_id: UUID | None = None, correlation_id: UUID | None = None, causation_id: UUID | None = None) -> None:
        super().__init__(**_envelope(ADD_CONTROL_INTERLOCK, {"configuration": dict(configuration)}, command_id=command_id, correlation_id=correlation_id, causation_id=causation_id))

class RemoveControlInterlock(Command):
    def __init__(self, *, interlock_id: str, command_id: UUID | None = None, correlation_id: UUID | None = None, causation_id: UUID | None = None) -> None:
        super().__init__(**_envelope(REMOVE_CONTROL_INTERLOCK, {"interlock_id": str(interlock_id)}, command_id=command_id, correlation_id=correlation_id, causation_id=causation_id))

class AddDynamicControlAssociation(Command):
    def __init__(self, *, association: Mapping[str, Any], command_id: UUID | None = None, correlation_id: UUID | None = None, causation_id: UUID | None = None) -> None:
        super().__init__(**_envelope(ADD_DYNAMIC_CONTROL_ASSOCIATION, {"association": dict(association)}, command_id=command_id, correlation_id=correlation_id, causation_id=causation_id))

class RemoveDynamicControlAssociation(Command):
    def __init__(self, *, association_id: str, command_id: UUID | None = None, correlation_id: UUID | None = None, causation_id: UUID | None = None) -> None:
        super().__init__(**_envelope(REMOVE_DYNAMIC_CONTROL_ASSOCIATION, {"association_id": str(association_id)}, command_id=command_id, correlation_id=correlation_id, causation_id=causation_id))


class SetControlSignalMapping(Command):
    """Replace project engineering-signal bindings as one undoable configuration command."""

    def __init__(self, *, mapping: Mapping[str, Any], command_id: UUID | None = None,
                 correlation_id: UUID | None = None, causation_id: UUID | None = None) -> None:
        if not isinstance(mapping, Mapping):
            raise TypeError("mapping must be a serialized ControlSignalMapping mapping.")
        super().__init__(**_envelope(
            SET_CONTROL_SIGNAL_MAPPING, {"mapping": dict(mapping)},
            command_id=command_id, correlation_id=correlation_id, causation_id=causation_id,
        ))


SET_FBD_DOCUMENT = "control.set_fbd_document"


class SetFBDDocument(Command):
    """Atomically replace the project-owned FBD document as one undoable command."""

    def __init__(self, *, document: Mapping[str, Any] | None,
                 command_id: UUID | None = None, correlation_id: UUID | None = None,
                 causation_id: UUID | None = None) -> None:
        if document is not None and not isinstance(document, Mapping):
            raise TypeError("document must be a serialized FBDDocument mapping or None.")
        super().__init__(**_envelope(
            SET_FBD_DOCUMENT, {"document": dict(document) if document is not None else None},
            command_id=command_id, correlation_id=correlation_id, causation_id=causation_id,
        ))


ADD_FBD_PAGE = "control.add_fbd_page"
REMOVE_FBD_PAGE = "control.remove_fbd_page"
UPSERT_FBD_NODE = "control.upsert_fbd_node"
REMOVE_FBD_NODE = "control.remove_fbd_node"
CONNECT_FBD_PORTS = "control.connect_fbd_ports"
DISCONNECT_FBD_PORTS = "control.disconnect_fbd_ports"
UPSERT_FBD_VARIABLE = "control.upsert_fbd_variable"
REMOVE_FBD_VARIABLE = "control.remove_fbd_variable"
SET_FBD_NODE_POSITION = "control.set_fbd_node_position"


class _FBDCommand(Command):
    def __init__(self, command_type: str, payload: Mapping[str, Any], *,
                 command_id: UUID | None = None, correlation_id: UUID | None = None,
                 causation_id: UUID | None = None) -> None:
        super().__init__(**_envelope(
            command_type, payload, command_id=command_id,
            correlation_id=correlation_id, causation_id=causation_id,
        ))


class AddFBDPage(_FBDCommand):
    def __init__(self, *, page: Mapping[str, Any], command_id: UUID | None = None,
                 correlation_id: UUID | None = None, causation_id: UUID | None = None) -> None:
        if not isinstance(page, Mapping):
            raise TypeError("page must be a serialized FBDPage mapping.")
        super().__init__(ADD_FBD_PAGE, {"page": dict(page)}, command_id=command_id,
                         correlation_id=correlation_id, causation_id=causation_id)


class RemoveFBDPage(_FBDCommand):
    def __init__(self, *, page_id: str, command_id: UUID | None = None,
                 correlation_id: UUID | None = None, causation_id: UUID | None = None) -> None:
        super().__init__(REMOVE_FBD_PAGE, {"page_id": str(page_id)}, command_id=command_id,
                         correlation_id=correlation_id, causation_id=causation_id)


class UpsertFBDNode(_FBDCommand):
    def __init__(self, *, page_id: str, node: Mapping[str, Any],
                 command_id: UUID | None = None, correlation_id: UUID | None = None,
                 causation_id: UUID | None = None) -> None:
        if not isinstance(node, Mapping):
            raise TypeError("node must be a serialized FBDNode mapping.")
        super().__init__(UPSERT_FBD_NODE, {"page_id": str(page_id), "node": dict(node)},
                         command_id=command_id, correlation_id=correlation_id,
                         causation_id=causation_id)


class RemoveFBDNode(_FBDCommand):
    def __init__(self, *, page_id: str, node_id: str,
                 command_id: UUID | None = None, correlation_id: UUID | None = None,
                 causation_id: UUID | None = None) -> None:
        super().__init__(REMOVE_FBD_NODE, {"page_id": str(page_id), "node_id": str(node_id)},
                         command_id=command_id, correlation_id=correlation_id,
                         causation_id=causation_id)


class SetFBDNodePosition(_FBDCommand):
    """Move one FBD node in project-owned presentation state."""

    def __init__(
        self, *, document_id: str, page_id: str, node_id: str, x: float, y: float,
        command_id: UUID | None = None, correlation_id: UUID | None = None,
        causation_id: UUID | None = None,
    ) -> None:
        from math import isfinite

        identities = (("document_id", document_id), ("page_id", page_id), ("node_id", node_id))
        for name, value in identities:
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string.")
        coordinates = []
        for name, value in (("x", x), ("y", y)):
            if isinstance(value, bool):
                raise ValueError(f"{name} must be a finite number.")
            try:
                number = float(value)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"{name} must be a finite number.") from exc
            if not isfinite(number):
                raise ValueError(f"{name} must be a finite number.")
            coordinates.append(number)
        super().__init__(
            SET_FBD_NODE_POSITION,
            {
                "document_id": document_id.strip(),
                "page_id": page_id.strip(),
                "node_id": node_id.strip(),
                "x": coordinates[0],
                "y": coordinates[1],
            },
            command_id=command_id, correlation_id=correlation_id,
            causation_id=causation_id,
        )


class ConnectFBDPorts(_FBDCommand):
    def __init__(self, *, page_id: str, connection: Mapping[str, Any],
                 command_id: UUID | None = None, correlation_id: UUID | None = None,
                 causation_id: UUID | None = None) -> None:
        if not isinstance(connection, Mapping):
            raise TypeError("connection must be a serialized FBDConnection mapping.")
        super().__init__(CONNECT_FBD_PORTS, {"page_id": str(page_id), "connection": dict(connection)},
                         command_id=command_id, correlation_id=correlation_id,
                         causation_id=causation_id)


class DisconnectFBDPorts(_FBDCommand):
    def __init__(self, *, page_id: str, source_node_id: str, source_port: str,
                 target_node_id: str, target_port: str,
                 command_id: UUID | None = None, correlation_id: UUID | None = None,
                 causation_id: UUID | None = None) -> None:
        payload = {"page_id": str(page_id), "source_node_id": str(source_node_id),
                   "source_port": str(source_port), "target_node_id": str(target_node_id),
                   "target_port": str(target_port)}
        super().__init__(DISCONNECT_FBD_PORTS, payload, command_id=command_id,
                         correlation_id=correlation_id, causation_id=causation_id)


class UpsertFBDVariable(_FBDCommand):
    def __init__(self, *, variable: Mapping[str, Any], command_id: UUID | None = None,
                 correlation_id: UUID | None = None, causation_id: UUID | None = None) -> None:
        if not isinstance(variable, Mapping):
            raise TypeError("variable must be a serialized FBDVariable mapping.")
        super().__init__(UPSERT_FBD_VARIABLE, {"variable": dict(variable)},
                         command_id=command_id, correlation_id=correlation_id,
                         causation_id=causation_id)


class RemoveFBDVariable(_FBDCommand):
    def __init__(self, *, variable_id: str, command_id: UUID | None = None,
                 correlation_id: UUID | None = None, causation_id: UUID | None = None) -> None:
        super().__init__(REMOVE_FBD_VARIABLE, {"variable_id": str(variable_id)},
                         command_id=command_id, correlation_id=correlation_id,
                         causation_id=causation_id)


__all__ = [name for name in globals() if name.isupper() or name in {
    "AddControlComponent", "RemoveControlComponent", "ConnectControlSignals",
    "DisconnectControlSignals", "AddLogicDependency", "RemoveLogicDependency",
    "AddLadderRung", "RemoveLadderRung", "MoveLadderElement",
    "UpdateControlComponent", "SetLadderRungEnabled", "MoveLadderRung",
    "SetControlSignalMapping", "SetFBDDocument", "AddFBDPage", "RemoveFBDPage",
    "UpsertFBDNode", "RemoveFBDNode", "ConnectFBDPorts", "DisconnectFBDPorts",
    "UpsertFBDVariable", "RemoveFBDVariable",
}]
