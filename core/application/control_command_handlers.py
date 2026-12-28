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
    ADD_LADDER_RUNG, INSERT_LADDER_RUNG, REMOVE_LADDER_RUNG, MOVE_LADDER_ELEMENT,
    UPDATE_CONTROL_COMPONENT, SET_LADDER_RUNG_ENABLED, MOVE_LADDER_RUNG,
    ADD_CONTROL_ACTION_BINDING, REMOVE_CONTROL_ACTION_BINDING, UPDATE_CONTROL_ACTION_BINDING, ADD_CONTROL_INTERLOCK, REMOVE_CONTROL_INTERLOCK,
    ADD_DYNAMIC_CONTROL_ASSOCIATION, REMOVE_DYNAMIC_CONTROL_ASSOCIATION,
    SET_CONTROL_SIGNAL_MAPPING,
)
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
        if signal_mapping_validator is not None and signal_mapping_getter is None:
            raise ValueError("signal_mapping_validator requires the signal mapping getter.")
        self._service = service
        self._signal_mapping_getter = signal_mapping_getter
        self._signal_mapping_setter = signal_mapping_setter
        self._signal_mapping_validator = signal_mapping_validator

    def handlers(self) -> Mapping[str, Handler]:
        # Every Control mutation crosses the same aggregate-integrity boundary.
        # If validation fails, CommandManager rolls the shared transaction back,
        # including the handler's registered inverse operations.
        return {
            ADD_CONTROL_COMPONENT: self._guard(self.add_component),
            REMOVE_CONTROL_COMPONENT: self._guard(self.remove_component),
            CONNECT_CONTROL_SIGNALS: self._guard(self.connect_signals),
            DISCONNECT_CONTROL_SIGNALS: self._guard(self.disconnect_signals),
            ADD_LOGIC_DEPENDENCY: self._guard(self.add_dependency),
            REMOVE_LOGIC_DEPENDENCY: self._guard(self.remove_dependency),
            ADD_LADDER_RUNG: self._guard(self.add_rung),
            INSERT_LADDER_RUNG: self._guard(self.insert_rung),
            REMOVE_LADDER_RUNG: self._guard(self.remove_rung),
            MOVE_LADDER_ELEMENT: self._guard(self.move_element),
            UPDATE_CONTROL_COMPONENT: self._guard(self.update_component),
            SET_LADDER_RUNG_ENABLED: self._guard(self.set_rung_enabled),
            MOVE_LADDER_RUNG: self._guard(self.move_rung),
            ADD_CONTROL_ACTION_BINDING: self._guard(self.add_action_binding),
            REMOVE_CONTROL_ACTION_BINDING: self._guard(self.remove_action_binding),
            UPDATE_CONTROL_ACTION_BINDING: self._guard(self.update_action_binding),
            ADD_CONTROL_INTERLOCK: self._guard(self.add_interlock),
            REMOVE_CONTROL_INTERLOCK: self._guard(self.remove_interlock),
            ADD_DYNAMIC_CONTROL_ASSOCIATION: self._guard(self.add_dynamic_association),
            REMOVE_DYNAMIC_CONTROL_ASSOCIATION: self._guard(self.remove_dynamic_association),
            SET_CONTROL_SIGNAL_MAPPING: self._guard(self.set_signal_mapping),
        }

    def _guard(self, handler: Handler) -> Handler:
        def execute(command: Command, context: Any, transaction: Transaction) -> ApplicationResult[Any]:
            result = handler(command, context, transaction)
            configuration = self._service.configuration
            configuration.validate()
            self._validate_current_signal_mapping()
            return result

        return execute

    def _validate_current_signal_mapping(self) -> None:
        if self._signal_mapping_getter is None or self._signal_mapping_validator is None:
            return
        mapping = self._signal_mapping_getter()
        if mapping is not None:
            self._signal_mapping_validator(mapping)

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

    def insert_rung(self, command, context, transaction):
        return self._service.insert_rung(transaction, **dict(command.payload))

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
    def update_action_binding(self, command, context, transaction): return self._service.update_action_binding(transaction, **dict(command.payload))
    def add_interlock(self, command, context, transaction): return self._service.add_interlock(transaction, **dict(command.payload))
    def remove_interlock(self, command, context, transaction): return self._service.remove_interlock(transaction, **dict(command.payload))
    def add_dynamic_association(self, command, context, transaction): return self._service.add_dynamic_association(transaction, **dict(command.payload))
    def remove_dynamic_association(self, command, context, transaction): return self._service.remove_dynamic_association(transaction, **dict(command.payload))

    def set_signal_mapping(self, command, context, transaction):
        if self._signal_mapping_getter is None or self._signal_mapping_setter is None:
            raise RuntimeError("Application signal mapping configuration is not wired into the command boundary.")
        mapping = ControlSignalMapping.from_dict(command.payload["mapping"])
        previous = self._signal_mapping_getter()
        self._signal_mapping_setter(mapping)
        transaction.record_undo(lambda: self._signal_mapping_setter(previous))
        return ApplicationResult.success_result(
            value=mapping,
            message="Control engineering signal mapping updated.",
            metadata={"binding_count": len(mapping.bindings)},
        )


__all__ = ["ControlCommandHandlers", "Handler"]
