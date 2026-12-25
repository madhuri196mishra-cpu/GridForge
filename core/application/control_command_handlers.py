"""Application handlers for canonical Logic Control/Ladder commands.

Author: Subhendu Mishra
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Callable

from .command import Command
from .commands.control_commands import (
    ADD_CONTROL_COMPONENT, REMOVE_CONTROL_COMPONENT,
    CONNECT_CONTROL_SIGNALS, DISCONNECT_CONTROL_SIGNALS,
    ADD_LOGIC_DEPENDENCY, REMOVE_LOGIC_DEPENDENCY,
    ADD_LADDER_RUNG, REMOVE_LADDER_RUNG, MOVE_LADDER_ELEMENT,
    UPDATE_CONTROL_COMPONENT, SET_LADDER_RUNG_ENABLED, MOVE_LADDER_RUNG,
    ADD_CONTROL_ACTION_BINDING, REMOVE_CONTROL_ACTION_BINDING, ADD_CONTROL_INTERLOCK, REMOVE_CONTROL_INTERLOCK,
    ADD_DYNAMIC_CONTROL_ASSOCIATION, REMOVE_DYNAMIC_CONTROL_ASSOCIATION,
    SET_CONTROL_SIGNAL_MAPPING, SET_FBD_DOCUMENT,
    ADD_FBD_PAGE, REMOVE_FBD_PAGE, UPSERT_FBD_NODE, REMOVE_FBD_NODE,
    CONNECT_FBD_PORTS, DISCONNECT_FBD_PORTS, UPSERT_FBD_VARIABLE, REMOVE_FBD_VARIABLE,
    SET_FBD_NODE_POSITION,
)
from .control_fbd_layout import ControlFBDLayout
from .control_signal_mapping import ControlSignalMapping
from .results import ApplicationResult
from .transaction import Transaction

Handler = Callable[[Command, Any, Transaction], ApplicationResult[Any]]


class ControlCommandHandlers:
    """Handlers that keep Control mutation inside the Application boundary."""

    def __init__(
        self,
        service: Any,
        *,
        signal_mapping_getter: Callable[[], ControlSignalMapping | None] | None = None,
        signal_mapping_setter: Callable[[ControlSignalMapping | None], None] | None = None,
        signal_mapping_validator: Callable[[ControlSignalMapping], None] | None = None,
        fbd_layout_getter: Callable[[], ControlFBDLayout] | None = None,
        fbd_layout_setter: Callable[[ControlFBDLayout], None] | None = None,
    ) -> None:
        if service is None:
            raise ValueError("control service is required.")
        if (signal_mapping_getter is None) != (signal_mapping_setter is None):
            raise ValueError("signal mapping getter and setter must be configured together.")
        if signal_mapping_getter is not None and not callable(signal_mapping_getter):
            raise TypeError("signal_mapping_getter must be callable.")
        if signal_mapping_setter is not None and not callable(signal_mapping_setter):
            raise TypeError("signal_mapping_setter must be callable.")
        if signal_mapping_validator is not None and not callable(signal_mapping_validator):
            raise TypeError("signal_mapping_validator must be callable.")
        if (fbd_layout_getter is None) != (fbd_layout_setter is None):
            raise ValueError("FBD layout getter and setter must be configured together.")
        if fbd_layout_getter is not None and not callable(fbd_layout_getter):
            raise TypeError("fbd_layout_getter must be callable.")
        if fbd_layout_setter is not None and not callable(fbd_layout_setter):
            raise TypeError("fbd_layout_setter must be callable.")
        self._service = service
        self._signal_mapping_getter = signal_mapping_getter
        self._signal_mapping_setter = signal_mapping_setter
        self._signal_mapping_validator = signal_mapping_validator
        self._fbd_layout_getter = fbd_layout_getter
        self._fbd_layout_setter = fbd_layout_setter

    def handlers(self) -> Mapping[str, Handler]:
        return {
            ADD_CONTROL_COMPONENT: self.add_component,
            REMOVE_CONTROL_COMPONENT: self.remove_component,
            CONNECT_CONTROL_SIGNALS: self.connect_signals,
            DISCONNECT_CONTROL_SIGNALS: self.disconnect_signals,
            ADD_LOGIC_DEPENDENCY: self.add_dependency,
            REMOVE_LOGIC_DEPENDENCY: self.remove_dependency,
            ADD_LADDER_RUNG: self.add_rung,
            REMOVE_LADDER_RUNG: self.remove_rung,
            MOVE_LADDER_ELEMENT: self.move_element,
            UPDATE_CONTROL_COMPONENT: self.update_component,
            SET_LADDER_RUNG_ENABLED: self.set_rung_enabled,
            MOVE_LADDER_RUNG: self.move_rung,
            ADD_CONTROL_ACTION_BINDING: self.add_action_binding, REMOVE_CONTROL_ACTION_BINDING: self.remove_action_binding,
            ADD_CONTROL_INTERLOCK: self.add_interlock, REMOVE_CONTROL_INTERLOCK: self.remove_interlock,
            ADD_DYNAMIC_CONTROL_ASSOCIATION: self.add_dynamic_association, REMOVE_DYNAMIC_CONTROL_ASSOCIATION: self.remove_dynamic_association,
            SET_CONTROL_SIGNAL_MAPPING: self.set_signal_mapping,
            SET_FBD_DOCUMENT: self.set_fbd_document,
            ADD_FBD_PAGE: self.add_fbd_page,
            REMOVE_FBD_PAGE: self.remove_fbd_page,
            UPSERT_FBD_NODE: self.upsert_fbd_node,
            REMOVE_FBD_NODE: self.remove_fbd_node,
            CONNECT_FBD_PORTS: self.connect_fbd_ports,
            DISCONNECT_FBD_PORTS: self.disconnect_fbd_ports,
            UPSERT_FBD_VARIABLE: self.upsert_fbd_variable,
            REMOVE_FBD_VARIABLE: self.remove_fbd_variable,
            SET_FBD_NODE_POSITION: self.set_fbd_node_position,
        }

    def add_component(self, command, context, transaction):
        return self._service.add_component(transaction, **dict(command.payload))

    def remove_component(self, command, context, transaction):
        return self._service.remove_component(transaction, **dict(command.payload))

    def connect_signals(self, command, context, transaction):
        return self._service.connect_signals(transaction, **dict(command.payload))

    def disconnect_signals(self, command, context, transaction):
        return self._service.disconnect_signals(transaction, **dict(command.payload))

    def add_dependency(self, command, context, transaction):
        return self._service.add_dependency(transaction, **dict(command.payload))

    def remove_dependency(self, command, context, transaction):
        return self._service.remove_dependency(transaction, **dict(command.payload))

    def add_rung(self, command, context, transaction):
        return self._service.add_rung(transaction, **dict(command.payload))

    def remove_rung(self, command, context, transaction):
        return self._service.remove_rung(transaction, **dict(command.payload))

    def move_element(self, command, context, transaction):
        return self._service.move_element(transaction, **dict(command.payload))

    def update_component(self, command, context, transaction):
        return self._service.update_component(transaction, **dict(command.payload))

    def set_rung_enabled(self, command, context, transaction):
        return self._service.set_rung_enabled(transaction, **dict(command.payload))

    def move_rung(self, command, context, transaction):
        return self._service.move_rung(transaction, **dict(command.payload))

    def add_action_binding(self, command, context, transaction): return self._service.add_action_binding(transaction, **dict(command.payload))
    def remove_action_binding(self, command, context, transaction): return self._service.remove_action_binding(transaction, **dict(command.payload))
    def add_interlock(self, command, context, transaction): return self._service.add_interlock(transaction, **dict(command.payload))
    def remove_interlock(self, command, context, transaction): return self._service.remove_interlock(transaction, **dict(command.payload))
    def add_dynamic_association(self, command, context, transaction): return self._service.add_dynamic_association(transaction, **dict(command.payload))
    def remove_dynamic_association(self, command, context, transaction): return self._service.remove_dynamic_association(transaction, **dict(command.payload))

    def _replace_fbd_layout(self, transaction: Transaction, updated: ControlFBDLayout) -> None:
        if self._fbd_layout_getter is None or self._fbd_layout_setter is None:
            return
        previous = self._fbd_layout_getter()
        if not isinstance(previous, ControlFBDLayout):
            raise RuntimeError("Application FBD layout is not a validated ControlFBDLayout.")
        if updated == previous:
            return
        transaction.record_undo(lambda: self._fbd_layout_setter(previous))
        self._fbd_layout_setter(updated)

    def _layout_after_document_change(self, document: Mapping[str, Any] | None) -> ControlFBDLayout:
        current = self._fbd_layout_getter() if self._fbd_layout_getter is not None else ControlFBDLayout()
        if document is None:
            return ControlFBDLayout()
        document_id = document.get("document_id")
        if not isinstance(document_id, str) or not document_id.strip():
            raise ValueError("FBD document requires a stable document_id.")
        if current.document_id != document_id:
            return ControlFBDLayout(document_id=document_id)
        valid: set[tuple[str, str]] = set()
        for page in document.get("pages", ()):
            page_id = page.get("page_id")
            for node in page.get("nodes", ()):
                valid.add((page_id, node.get("node_id")))
        return ControlFBDLayout(
            document_id=document_id,
            positions={key: point for key, point in current.positions.items() if key in valid},
        )

    def set_fbd_document(self, command, context, transaction):
        result = self._service.set_fbd_document(transaction, **dict(command.payload))
        if getattr(result, "success", False):
            self._replace_fbd_layout(
                transaction, self._layout_after_document_change(command.payload.get("document"))
            )
        return result

    def add_fbd_page(self, command, context, transaction):
        return self._service.add_fbd_page(transaction, **dict(command.payload))

    def remove_fbd_page(self, command, context, transaction):
        result = self._service.remove_fbd_page(transaction, **dict(command.payload))
        if getattr(result, "success", False) and self._fbd_layout_getter is not None:
            page_id = str(command.payload.get("page_id", ""))
            current = self._fbd_layout_getter()
            self._replace_fbd_layout(
                transaction,
                ControlFBDLayout(
                    document_id=current.document_id,
                    positions={key: point for key, point in current.positions.items() if key[0] != page_id},
                ),
            )
        return result

    def upsert_fbd_node(self, command, context, transaction):
        return self._service.upsert_fbd_node(transaction, **dict(command.payload))

    def remove_fbd_node(self, command, context, transaction):
        result = self._service.remove_fbd_node(transaction, **dict(command.payload))
        if getattr(result, "success", False) and self._fbd_layout_getter is not None:
            page_id = str(command.payload.get("page_id", ""))
            node_id = str(command.payload.get("node_id", ""))
            current = self._fbd_layout_getter()
            self._replace_fbd_layout(transaction, current.without_node(page_id, node_id))
        return result

    def set_fbd_node_position(self, command, context, transaction):
        if self._fbd_layout_getter is None or self._fbd_layout_setter is None:
            raise RuntimeError("Application FBD layout ownership is not configured.")
        configuration = self._service.configuration
        document = getattr(configuration, "fbd_document", None)
        payload = command.payload
        if document is None or document.document_id != payload.get("document_id"):
            raise ValueError("FBD layout command does not target the active document.")
        page = next((item for item in document.pages if item.page_id == payload.get("page_id")), None)
        if page is None or not any(item.node_id == payload.get("node_id") for item in page.nodes):
            raise ValueError("FBD layout command references an unknown page or node.")
        current = self._fbd_layout_getter()
        if not isinstance(current, ControlFBDLayout) or current.document_id != document.document_id:
            raise ValueError("Active FBD layout identity does not match the engineering document.")
        updated = current.with_position(
            payload["page_id"], payload["node_id"], payload["x"], payload["y"]
        )
        self._replace_fbd_layout(transaction, updated)
        return ApplicationResult.success_result(
            value=updated,
            message="FBD node position updated.",
            metadata={
                "document_id": document.document_id,
                "page_id": payload["page_id"],
                "node_id": payload["node_id"],
            },
        )

    def connect_fbd_ports(self, command, context, transaction):
        return self._service.connect_fbd_ports(transaction, **dict(command.payload))

    def disconnect_fbd_ports(self, command, context, transaction):
        return self._service.disconnect_fbd_ports(transaction, **dict(command.payload))

    def upsert_fbd_variable(self, command, context, transaction):
        return self._service.upsert_fbd_variable(transaction, **dict(command.payload))

    def remove_fbd_variable(self, command, context, transaction):
        return self._service.remove_fbd_variable(transaction, **dict(command.payload))

    def set_signal_mapping(self, command, context, transaction):
        if self._signal_mapping_getter is None or self._signal_mapping_setter is None:
            raise RuntimeError("Application signal mapping configuration is not wired into the command boundary.")
        mapping = ControlSignalMapping.from_dict(command.payload["mapping"])
        if self._signal_mapping_validator is not None:
            self._signal_mapping_validator(mapping)
        previous = self._signal_mapping_getter()
        self._signal_mapping_setter(mapping)
        transaction.record_undo(lambda: self._signal_mapping_setter(previous))
        return ApplicationResult.success_result(
            value=mapping,
            message="Control engineering signal mapping updated.",
            metadata={"binding_count": len(mapping.bindings)},
        )


__all__ = ["ControlCommandHandlers", "Handler"]
