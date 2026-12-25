"""Application boundary for the project-owned Control configuration.

Author: Subhendu Mishra

The service is Application-owned for the lifetime of the process. Its active
ControlConfiguration is replaced transactionally when the project changes.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import Any, Mapping

from ...control.logic import LadderProgram
from ...control.fbd import FBDConnection, FBDDocument, FBDNode, FBDPage, FBDVariable
from ...control.logic.engine import LogicConnection, LogicDependency
from ...control.action import ControlActionBinding
from ...control.configuration import (
    ControlConfiguration, DynamicControlAssociation, InterlockConfiguration,
    SUPPORTED_CONTROL_COMPONENT_TYPES, _component_factory, _create_logic_component,
)
from ...control.decision import ControlActionType
from ..results import ApplicationResult
from ..transaction import Transaction


@dataclass(frozen=True, slots=True)
class ControlComponentReadModel:
    component_id: str
    component_type: str
    inputs: tuple[str, ...]
    outputs: tuple[str, ...]
    state: Mapping[str, Any]
    configuration: Mapping[str, Any]
    rung_id: str | None = None
    position: int | None = None
    input_signal_types: Mapping[str, str] = MappingProxyType({})
    output_signal_types: Mapping[str, str] = MappingProxyType({})

    def __post_init__(self) -> None:
        object.__setattr__(self, "state", MappingProxyType(dict(self.state)))
        object.__setattr__(self, "configuration", MappingProxyType(dict(self.configuration)))
        object.__setattr__(self, "input_signal_types", MappingProxyType(dict(self.input_signal_types)))
        object.__setattr__(self, "output_signal_types", MappingProxyType(dict(self.output_signal_types)))


@dataclass(frozen=True, slots=True)
class ControlFunctionBlockPortReadModel:
    name: str
    direction: str
    data_type: str
    required: bool
    role: str
    unit: str
    description: str


@dataclass(frozen=True, slots=True)
class ControlFunctionBlockDefinitionReadModel:
    function_block_type: str
    definition_version: str
    inputs: tuple[ControlFunctionBlockPortReadModel, ...]
    outputs: tuple[ControlFunctionBlockPortReadModel, ...]


@dataclass(frozen=True, slots=True)
class ControlConnectionReadModel:
    source_component: str
    source_output: str
    target_component: str
    target_input: str


@dataclass(frozen=True, slots=True)
class LadderRungReadModel:
    rung_id: str
    order: int
    enabled: bool
    component_ids: tuple[str, ...]
    positions: Mapping[str, int]

    def __post_init__(self) -> None:
        object.__setattr__(self, "positions", MappingProxyType(dict(self.positions)))


@dataclass(frozen=True, slots=True)
class ControlActionBindingReadModel:
    binding_id: str
    source_control_id: str
    source_component_id: str
    source_output: str
    target_type: str
    target_id: str
    action: str
    interlock_id: str | None

    @property
    def control_id(self) -> str:
        """Canonical Control decision/action identity used by execution and mappings.

        The current ControlActionBinding model defines binding_id as a legacy
        alias of control_id. Keep that compatibility label separate from the
        canonical field used for destination validation and decision routing.
        """
        return self.binding_id


@dataclass(frozen=True, slots=True)
class ControlInterlockReadModel:
    interlock_id: str
    required_inputs: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class DynamicControlAssociationReadModel:
    association_id: str
    machine_id: str
    controller_id: str
    controller_type: str
    plugin_type: str
    parameters: Mapping[str, Any]
    input_mappings: Mapping[str, str]
    output_mappings: Mapping[str, str]
    initialization_policy: str

    def __post_init__(self) -> None:
        for name in ("parameters", "input_mappings", "output_mappings"):
            object.__setattr__(self, name, MappingProxyType(dict(getattr(self, name))))
        object.__setattr__(self, "initialization_policy", str(self.initialization_policy))


@dataclass(frozen=True, slots=True)
class FBDVariableReadModel:
    variable_id: str
    name: str
    data_type: str
    scope: str
    scope_owner_id: str | None
    initial_value: Any
    description: str
    unit: str | None
    retain: bool
    constant: bool
    metadata: Mapping[str, Any]

    def __post_init__(self) -> None:
        object.__setattr__(self, "metadata", MappingProxyType(dict(self.metadata)))


@dataclass(frozen=True, slots=True)
class FBDNodeReadModel:
    node_id: str
    function_block_type: str
    instance_name: str
    x: float
    y: float
    parameters: Mapping[str, Any]
    input_bindings: Mapping[str, str]
    output_bindings: Mapping[str, str]
    input_ports: Mapping[str, str]
    output_ports: Mapping[str, str]
    definition_version: str
    current_definition_version: str | None
    definition_status: str
    definition_diagnostic: str | None = None

    def __post_init__(self) -> None:
        for name in ("parameters", "input_bindings", "output_bindings", "input_ports", "output_ports"):
            object.__setattr__(self, name, MappingProxyType(dict(getattr(self, name))))


@dataclass(frozen=True, slots=True)
class FBDConnectionReadModel:
    source_node_id: str
    source_port: str
    target_node_id: str
    target_port: str
    data_type: str


@dataclass(frozen=True, slots=True)
class FBDPageReadModel:
    page_id: str
    name: str
    order: int
    nodes: tuple[FBDNodeReadModel, ...]
    connections: tuple[FBDConnectionReadModel, ...]


@dataclass(frozen=True, slots=True)
class FBDDocumentReadModel:
    document_id: str
    program_id: str
    schema_version: int
    pages: tuple[FBDPageReadModel, ...]
    variables: tuple[FBDVariableReadModel, ...]
    runtime_diagnostics: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ControlProgramReadModel:
    project_id: str
    program_id: str
    schema_version: int
    rungs: tuple[LadderRungReadModel, ...]
    components: tuple[ControlComponentReadModel, ...]
    connections: tuple[ControlConnectionReadModel, ...]
    dependencies: tuple[LogicDependency, ...]
    action_bindings: tuple[ControlActionBindingReadModel, ...] = ()
    interlocks: tuple[ControlInterlockReadModel, ...] = ()
    dynamic_control_associations: tuple[DynamicControlAssociationReadModel, ...] = ()
    fbd_document: FBDDocument | None = None
    fbd_read_model: FBDDocumentReadModel | None = None


class ControlApplicationService:
    """Canonical Application owner of the active project Control configuration."""

    _FACTORIES = {
        component_type: _component_factory(component_type)
        for component_type in SUPPORTED_CONTROL_COMPONENT_TYPES
    }

    def __init__(self, configuration: ControlConfiguration) -> None:
        if not isinstance(configuration, ControlConfiguration):
            raise TypeError("configuration must be a ControlConfiguration.")
        configuration.compile_fbd_runtime()
        configuration.validate()
        self._configuration = configuration

    @property
    def configuration(self) -> ControlConfiguration:
        return self._configuration

    @property
    def supported_component_types(self) -> tuple[str, ...]:
        return tuple(sorted(self._FACTORIES))

    @property
    def program(self) -> LadderProgram:
        return self._configuration.program

    @property
    def action_bindings(self) -> tuple[ControlActionBinding, ...]:
        return self._configuration.action_bindings

    @property
    def interlocks(self):
        return self._configuration.interlocks

    @property
    def dynamic_control_associations(self) -> tuple[DynamicControlAssociation, ...]:
        return self._configuration.dynamic_control_associations

    def activate(self, configuration: ControlConfiguration) -> None:
        if not isinstance(configuration, ControlConfiguration):
            raise TypeError("configuration must be a ControlConfiguration.")
        configuration.compile_fbd_runtime()
        configuration.validate()
        self._configuration = configuration

    def describe_function_block(
        self, component_type: str, configuration: Mapping[str, Any] | None = None
    ) -> ControlFunctionBlockDefinitionReadModel:
        """Project canonical component signal contracts for FBD authoring.

        Port definitions come from the existing Core Control component
        implementations; this does not maintain a parallel symbol/type
        registry or create a second execution engine.
        """
        normalized_type = str(component_type).strip()
        if not normalized_type:
            raise ValueError("component_type must be non-empty.")
        component = self._create_component(
            "__fbd_definition__", normalized_type, dict(configuration or {})
        )

        def ports(items, direction: str):
            result = []
            for signal in items:
                value_type = signal.value_type
                data_type = {
                    bool: "BOOL",
                    int: "DINT",
                    float: "REAL",
                }.get(value_type)
                if data_type is None:
                    raise ValueError(
                        f"Unsupported Control signal value type for "
                        f"{normalized_type}.{signal.name}: {value_type!r}."
                    )
                result.append(ControlFunctionBlockPortReadModel(
                    name=signal.name,
                    direction=direction,
                    data_type=data_type,
                    required=bool(signal.required),
                    role=signal.role.value,
                    unit=str(signal.unit or ""),
                    description=str(signal.description or ""),
                ))
            return tuple(result)

        return ControlFunctionBlockDefinitionReadModel(
            function_block_type=normalized_type,
            definition_version=str(getattr(component, "version", "1")),
            inputs=ports(component.input_definition(), "input"),
            outputs=ports(component.output_definition(), "output"),
        )

    def add_component(self, transaction: Transaction, **payload: Any) -> ApplicationResult:
        component_id = str(payload["component_id"]).strip()
        component_type = str(payload["component_type"]).strip()
        rung_id = str(payload["rung_id"]).strip()
        configuration = dict(payload.get("configuration") or {})
        position = payload.get("position")
        rung_exists = rung_id in {r.rung_id for r in self.program.rungs()}
        created_rung = False
        if not rung_exists:
            self.program.add_rung(rung_id)
            created_rung = True
        try:
            component = self._create_component(component_id, component_type, configuration)
            self.program.add_component(component, rung_id=rung_id, position=position)
        except Exception:
            if created_rung and not self.program.rung(rung_id).elements:
                self.program.remove_rung(rung_id)
            raise

        def undo() -> None:
            self.program.remove_component(component_id)
            if created_rung and not self.program.rung(rung_id).elements:
                self.program.remove_rung(rung_id)

        transaction.record_undo(undo)
        return ApplicationResult.success_result(
            value=component,
            message=f"Control component '{component_id}' created.",
            metadata={"component_id": component_id, "component_type": component_type},
        )

    def remove_component(self, transaction: Transaction, **payload: Any) -> ApplicationResult:
        component_id = str(payload["component_id"]).strip()
        engine = self.program.engine
        record = next((r for r in engine.records() if r.component_id == component_id), None)
        if record is None:
            raise ValueError(f"Unknown control component '{component_id}'.")
        source_rung = next((r for r in self.program.rungs() if any(e.component_id == component_id for e in r.elements)), None)
        if source_rung is None:
            raise ValueError(f"Control component '{component_id}' is not placed in a Ladder rung.")
        position = next(e.position for e in source_rung.elements if e.component_id == component_id)
        referenced_bindings = tuple(
            binding.control_id for binding in self.action_bindings
            if binding.source_component == component_id
        )
        if referenced_bindings:
            raise ValueError(
                f"Cannot remove Control component '{component_id}'; it is referenced by "
                f"action binding(s): {', '.join(referenced_bindings)}."
            )
        affected_connections = tuple(c for c in engine.connections() if c.source_component == component_id or c.target_component == component_id)
        affected_dependencies = tuple(d for d in engine.explicit_dependencies() if d.source_component == component_id or d.target_component == component_id)
        component = record.component
        order = record.order
        previous_state = dict(engine.state(component_id))
        self.program.remove_component(component_id)

        def undo() -> None:
            self.program.restore_component(component, rung_id=source_rung.rung_id, position=position, order=order, state=previous_state)
            for c in affected_connections:
                engine.connect(c.source_component, c.source_output, c.target_component, c.target_input)
            for d in affected_dependencies:
                if d not in engine.explicit_dependencies():
                    engine.add_dependency(d.source_component, d.target_component)

        transaction.record_undo(undo)
        return ApplicationResult.success_result(value=component, message=f"Control component '{component_id}' removed.", metadata={"component_id": component_id, "component_type": component.component_type})

    def connect_signals(self, transaction: Transaction, **payload: Any) -> ApplicationResult:
        connection = self.program.engine.connect(**payload)
        transaction.record_undo(lambda: self.program.engine.disconnect(connection.source_component, connection.source_output, connection.target_component, connection.target_input))
        return ApplicationResult.success_result(value=connection, message="Control signal connection created.", metadata={"connection": connection})

    def disconnect_signals(self, transaction: Transaction, **payload: Any) -> ApplicationResult:
        existing = self.program.engine.connection_for_input(payload["target_component"], payload["target_input"])
        if existing is None or existing != LogicConnection(**payload):
            raise ValueError("Control signal connection does not exist.")
        self.program.engine.disconnect(**payload)
        transaction.record_undo(lambda: self.program.engine.connect(**payload))
        return ApplicationResult.success_result(value=existing, message="Control signal connection removed.", metadata={"connection": existing})

    def add_dependency(self, transaction: Transaction, **payload: Any) -> ApplicationResult:
        dependency = self.program.engine.add_dependency(**payload)
        transaction.record_undo(lambda: self.program.engine.remove_dependency(dependency.source_component, dependency.target_component))
        return ApplicationResult.success_result(value=dependency, message="Control execution dependency created.", metadata={"dependency": dependency})

    def remove_dependency(self, transaction: Transaction, **payload: Any) -> ApplicationResult:
        removed = self.program.engine.remove_dependency(**payload)
        if not removed:
            raise ValueError("Control execution dependency does not exist.")
        transaction.record_undo(lambda: self.program.engine.add_dependency(**payload))
        return ApplicationResult.success_result(value=None, message="Control execution dependency removed.", metadata={"source_component": payload["source_component"], "target_component": payload["target_component"]})

    def add_action_binding(self, transaction: Transaction, **payload: Any) -> ApplicationResult:
        data = dict(payload.get("binding") or {})
        binding = ControlActionBinding(
            control_id=str(data["control_id"]),
            source_component=str(data["source_component"]),
            source_output=str(data["source_output"]),
            target_equipment_id=str(data["target_equipment_id"]),
            action_type=ControlActionType(data["action_type"]),
            reason=str(data.get("reason", "Control action")),
            target_equipment_type=str(data.get("target_equipment_type", "breaker")),
            interlock_id=data.get("interlock_id"),
        )
        if any(item.control_id == binding.control_id for item in self.action_bindings):
            raise ValueError(f"Control action binding '{binding.control_id}' already exists.")
        previous = self.action_bindings
        self._configuration.action_bindings = previous + (binding,)
        try:
            self._configuration.validate()
        except Exception:
            self._configuration.action_bindings = previous
            raise
        transaction.record_undo(lambda: setattr(self._configuration, "action_bindings", previous))
        return ApplicationResult.success_result(
            value=binding,
            message=f"Control action binding '{binding.control_id}' created.",
            metadata={"binding_id": binding.control_id},
        )

    def remove_action_binding(self, transaction: Transaction, **payload: Any) -> ApplicationResult:
        binding_id = str(payload["binding_id"])
        previous = self.action_bindings
        binding = next((item for item in previous if item.control_id == binding_id), None)
        if binding is None:
            raise ValueError(f"Unknown Control action binding '{binding_id}'.")
        self._configuration.action_bindings = tuple(item for item in previous if item.control_id != binding_id)
        transaction.record_undo(lambda: setattr(self._configuration, "action_bindings", previous))
        return ApplicationResult.success_result(
            value=binding,
            message=f"Control action binding '{binding_id}' removed.",
            metadata={"binding_id": binding_id},
        )

    def add_interlock(self, transaction: Transaction, **payload: Any) -> ApplicationResult:
        data = dict(payload.get("configuration") or {})
        configuration = InterlockConfiguration.from_dict(data)
        previous = self.interlocks
        if any(item.interlock_id == configuration.interlock_id for item in previous):
            raise ValueError(f"Control interlock '{configuration.interlock_id}' already exists.")
        self._configuration.interlocks = previous + (configuration,)
        try:
            self._configuration.validate()
        except Exception:
            self._configuration.interlocks = previous
            raise
        transaction.record_undo(lambda: setattr(self._configuration, "interlocks", previous))
        return ApplicationResult.success_result(
            value=configuration,
            message=f"Control interlock '{configuration.interlock_id}' created.",
            metadata={"interlock_id": configuration.interlock_id},
        )

    def remove_interlock(self, transaction: Transaction, **payload: Any) -> ApplicationResult:
        interlock_id = str(payload["interlock_id"])
        previous = self.interlocks
        configuration = next((item for item in previous if item.interlock_id == interlock_id), None)
        if configuration is None:
            raise ValueError(f"Unknown Control interlock '{interlock_id}'.")
        if any(binding.interlock_id == interlock_id for binding in self.action_bindings):
            raise ValueError(f"Control interlock '{interlock_id}' is still referenced by an action binding.")
        self._configuration.interlocks = tuple(item for item in previous if item.interlock_id != interlock_id)
        transaction.record_undo(lambda: setattr(self._configuration, "interlocks", previous))
        return ApplicationResult.success_result(
            value=configuration,
            message=f"Control interlock '{interlock_id}' removed.",
            metadata={"interlock_id": interlock_id},
        )

    def add_dynamic_association(self, transaction: Transaction, **payload: Any) -> ApplicationResult:
        association = DynamicControlAssociation.from_dict(dict(payload.get("association") or {}))
        previous = self.dynamic_control_associations
        if any(item.association_id == association.association_id for item in previous):
            raise ValueError(f"Dynamic Control association '{association.association_id}' already exists.")
        self._configuration.dynamic_control_associations = previous + (association,)
        try:
            self._configuration.validate()
        except Exception:
            self._configuration.dynamic_control_associations = previous
            raise
        transaction.record_undo(lambda: setattr(self._configuration, "dynamic_control_associations", previous))
        return ApplicationResult.success_result(
            value=association,
            message=f"Dynamic Control association '{association.association_id}' created.",
            metadata={"association_id": association.association_id},
        )

    def remove_dynamic_association(self, transaction: Transaction, **payload: Any) -> ApplicationResult:
        association_id = str(payload["association_id"])
        previous = self.dynamic_control_associations
        association = next((item for item in previous if item.association_id == association_id), None)
        if association is None:
            raise ValueError(f"Unknown Dynamic Control association '{association_id}'.")
        self._configuration.dynamic_control_associations = tuple(item for item in previous if item.association_id != association_id)
        transaction.record_undo(lambda: setattr(self._configuration, "dynamic_control_associations", previous))
        return ApplicationResult.success_result(
            value=association,
            message=f"Dynamic Control association '{association_id}' removed.",
            metadata={"association_id": association_id},
        )

    def add_rung(self, transaction: Transaction, **payload: Any) -> ApplicationResult:
        rung = self.program.add_rung(payload["rung_id"], order=payload.get("order"), enabled=payload.get("enabled", True))
        transaction.record_undo(lambda: self.program.remove_rung(rung.rung_id))
        return ApplicationResult.success_result(value=rung, message=f"Ladder rung '{rung.rung_id}' created.", metadata={"rung_id": rung.rung_id})

    def remove_rung(self, transaction: Transaction, **payload: Any) -> ApplicationResult:
        rung = self.program.rung(payload["rung_id"])
        if rung.elements:
            raise ValueError("Cannot remove a non-empty Ladder rung; remove its components first.")
        self.program.remove_rung(payload["rung_id"])
        transaction.record_undo(lambda: self.program.add_rung(rung.rung_id, order=rung.order, enabled=rung.enabled))
        return ApplicationResult.success_result(value=rung, message=f"Ladder rung '{rung.rung_id}' removed.", metadata={"rung_id": rung.rung_id})

    def move_element(self, transaction: Transaction, **payload: Any) -> ApplicationResult:
        component_id = payload["component_id"]
        old_rung = next(r for r in self.program.rungs() if any(e.component_id == component_id for e in r.elements))
        old_position = next(e.position for e in old_rung.elements if e.component_id == component_id)
        self.program.move_component(component_id, rung_id=payload["rung_id"], position=int(payload["position"]))
        transaction.record_undo(lambda: self.program.move_component(component_id, rung_id=old_rung.rung_id, position=old_position))
        return ApplicationResult.success_result(value=None, message=f"Ladder element '{component_id}' moved.", metadata={"component_id": component_id})

    def update_component(self, transaction: Transaction, **payload: Any) -> ApplicationResult:
        component_id = str(payload["component_id"])
        record = next((r for r in self.program.engine.records() if r.component_id == component_id), None)
        if record is None:
            raise ValueError(f"Unknown control component '{component_id}'.")
        rung = next((r for r in self.program.rungs() if any(e.component_id == component_id for e in r.elements)), None)
        if rung is None:
            raise ValueError(f"Control component '{component_id}' is not placed in a Ladder rung.")
        position = next(e.position for e in rung.elements if e.component_id == component_id)
        old_component = record.component
        old_state = dict(self.program.engine.state(component_id))
        old_order = record.order
        connections = tuple(c for c in self.program.connections() if c.source_component == component_id or c.target_component == component_id)
        dependencies = tuple(d for d in self.program.engine.explicit_dependencies() if d.source_component == component_id or d.target_component == component_id)
        configuration = dict(payload.get("configuration") or {})
        component_type = str(payload.get("component_type") or old_component.component_type)
        # Construct before removing the active component: constructor/configuration
        # errors must leave the committed LadderProgram untouched.
        replacement = self._create_component(component_id, component_type, configuration)
        replacement_outputs = set(replacement.output_names)
        orphaned_bindings = tuple(
            binding.control_id for binding in self.action_bindings
            if binding.source_component == component_id
            and binding.source_output not in replacement_outputs
        )
        if orphaned_bindings:
            raise ValueError(
                f"Cannot reconfigure Control component '{component_id}'; replacement "
                f"does not provide output(s) required by action binding(s): "
                f"{', '.join(orphaned_bindings)}."
            )

        def restore(component):
            current = next(
                (item for item in self.program.engine.records()
                 if item.component_id == component_id),
                None,
            )
            if current is not None:
                self.program.remove_component(component_id)
            self.program.restore_component(
                component, rung_id=rung.rung_id, position=position,
                order=old_order, state=old_state,
            )
            for connection in connections:
                self.program.engine.connect(
                    connection.source_component, connection.source_output,
                    connection.target_component, connection.target_input,
                )
            for dependency in dependencies:
                if dependency not in self.program.engine.explicit_dependencies():
                    self.program.engine.add_dependency(
                        dependency.source_component, dependency.target_component,
                    )

        self.program.remove_component(component_id)
        try:
            self.program.restore_component(
                replacement, rung_id=rung.rung_id, position=position,
                order=old_order, state=old_state,
            )
            for connection in connections:
                self.program.engine.connect(
                    connection.source_component, connection.source_output,
                    connection.target_component, connection.target_input,
                )
            for dependency in dependencies:
                self.program.engine.add_dependency(
                    dependency.source_component, dependency.target_component,
                )
        except Exception:
            # Local recovery is required before the outer transaction has an undo.
            restore(old_component)
            raise

        transaction.record_undo(lambda: restore(old_component))
        return ApplicationResult.success_result(
            value=replacement,
            message=f"Control component '{component_id}' configured.",
            metadata={"component_id": component_id, "component_type": component_type},
        )

    def set_rung_enabled(self, transaction: Transaction, **payload: Any) -> ApplicationResult:
        rung_id = str(payload["rung_id"])
        rung = self.program.rung(rung_id)
        previous = rung.enabled
        updated = self.program.set_rung_enabled(rung_id, bool(payload["enabled"]))
        transaction.record_undo(lambda: self.program.set_rung_enabled(rung_id, previous))
        return ApplicationResult.success_result(
            value=updated,
            message=f"Ladder rung '{rung_id}' {'enabled' if updated.enabled else 'disabled'}.",
            metadata={"rung_id": rung_id, "enabled": updated.enabled},
        )

    def move_rung(self, transaction: Transaction, **payload: Any) -> ApplicationResult:
        rung_id = str(payload["rung_id"])
        rung = self.program.rung(rung_id)
        previous = rung.order
        updated = self.program.move_rung(rung_id, order=int(payload["order"]))
        transaction.record_undo(lambda: self.program.move_rung(rung_id, order=previous))
        return ApplicationResult.success_result(
            value=updated,
            message=f"Ladder rung '{rung_id}' moved.",
            metadata={"rung_id": rung_id, "order": updated.order},
        )

    def set_fbd_document(self, transaction: Transaction, **payload: Any) -> ApplicationResult:
        """Replace the FBD aggregate atomically; CommandManager owns undo/redo."""
        raw_document = payload.get("document")
        document = FBDDocument.from_dict(raw_document) if raw_document is not None else None
        if document is not None and document.program_id != self.program.program_id:
            raise ValueError(
                "FBD document program_id must match the active Control program."
            )
        previous = self._configuration.fbd_document
        if document == previous:
            return ApplicationResult.success_result(
                value=previous,
                message="FBD document is unchanged.",
                metadata={"document_id": document.document_id if document else None,
                          "changed": False},
            )
        self._configuration.fbd_document = document
        try:
            self._configuration.compile_fbd_runtime()
            self._configuration.validate()
        except Exception:
            self._configuration.fbd_document = previous
            self._configuration.compile_fbd_runtime()
            raise

        def undo_fbd_edit() -> None:
            self._configuration.fbd_document = previous
            self._configuration.compile_fbd_runtime()

        transaction.record_undo(undo_fbd_edit)
        return ApplicationResult.success_result(
            value=document,
            message="FBD document updated." if document else "FBD document removed.",
            metadata={"document_id": document.document_id if document else None,
                      "changed": True,
                      "page_count": len(document.pages) if document else 0,
                      "variable_count": len(document.variables) if document else 0},
        )

    def _commit_fbd_edit(
        self, transaction: Transaction, document: FBDDocument, *,
        message: str, metadata: Mapping[str, Any],
    ) -> ApplicationResult:
        if document.program_id != self.program.program_id:
            raise ValueError("FBD document program_id must match the active Control program.")
        previous = self._configuration.fbd_document
        if previous is None or previous.document_id != document.document_id:
            raise ValueError("FBD document identity changed during an edit.")
        if document == previous:
            return ApplicationResult.success_result(
                value=previous, message="FBD document is unchanged.",
                metadata={**dict(metadata), "changed": False},
            )
        self._configuration.fbd_document = document
        try:
            self._configuration.compile_fbd_runtime()
            self._configuration.validate()
        except Exception:
            self._configuration.fbd_document = previous
            self._configuration.compile_fbd_runtime()
            raise

        def undo_fbd_edit() -> None:
            self._configuration.fbd_document = previous
            self._configuration.compile_fbd_runtime()

        transaction.record_undo(undo_fbd_edit)
        return ApplicationResult.success_result(
            value=document, message=message,
            metadata={**dict(metadata), "document_id": document.document_id,
                      "changed": True},
        )

    def _require_fbd_document(self) -> FBDDocument:
        document = self._configuration.fbd_document
        if document is None:
            raise ValueError("Create an FBD document before editing its pages or contents.")
        return document

    def add_fbd_page(self, transaction: Transaction, **payload: Any) -> ApplicationResult:
        document = self._require_fbd_document()
        page = FBDPage.from_dict(payload["page"])
        updated = replace(document, pages=(*document.pages, page))
        return self._commit_fbd_edit(
            transaction, updated, message=f"FBD page '{page.name}' added.",
            metadata={"operation": "add_page", "page_id": page.page_id},
        )

    def remove_fbd_page(self, transaction: Transaction, **payload: Any) -> ApplicationResult:
        document = self._require_fbd_document()
        page_id = str(payload["page_id"]).strip()
        page = next((item for item in document.pages if item.page_id == page_id), None)
        if page is None:
            raise ValueError(f"Unknown FBD page '{page_id}'.")
        removed_node_ids = {node.node_id for node in page.nodes}
        remaining_variables = tuple(
            variable for variable in document.variables
            if not (
                (variable.scope == "page" and variable.scope_owner_id == page_id)
                or (variable.scope == "local" and variable.scope_owner_id in removed_node_ids)
            )
        )
        updated = replace(
            document,
            pages=tuple(item for item in document.pages if item.page_id != page_id),
            variables=remaining_variables,
        )
        return self._commit_fbd_edit(
            transaction, updated, message=f"FBD page '{page.name}' removed.",
            metadata={"operation": "remove_page", "page_id": page_id},
        )

    def upsert_fbd_node(self, transaction: Transaction, **payload: Any) -> ApplicationResult:
        document = self._require_fbd_document()
        page_id = str(payload["page_id"]).strip()
        node = FBDNode.from_dict(payload["node"])
        page = next((item for item in document.pages if item.page_id == page_id), None)
        if page is None:
            raise ValueError(f"Unknown FBD page '{page_id}'.")
        previous = next((item for item in page.nodes if item.node_id == node.node_id), None)
        nodes = tuple(node if item.node_id == node.node_id else item for item in page.nodes)
        if previous is None:
            nodes = (*nodes, node)
        updated_page = replace(page, nodes=nodes)
        updated = replace(document, pages=tuple(
            updated_page if item.page_id == page_id else item for item in document.pages
        ))
        return self._commit_fbd_edit(
            transaction, updated, message=f"FBD node '{node.instance_name}' saved.",
            metadata={"operation": "upsert_node", "page_id": page_id, "node_id": node.node_id},
        )

    def remove_fbd_node(self, transaction: Transaction, **payload: Any) -> ApplicationResult:
        document = self._require_fbd_document()
        page_id, node_id = str(payload["page_id"]).strip(), str(payload["node_id"]).strip()
        page = next((item for item in document.pages if item.page_id == page_id), None)
        if page is None:
            raise ValueError(f"Unknown FBD page '{page_id}'.")
        node = next((item for item in page.nodes if item.node_id == node_id), None)
        if node is None:
            raise ValueError(f"Unknown FBD node '{node_id}'.")
        updated_page = replace(
            page,
            nodes=tuple(item for item in page.nodes if item.node_id != node_id),
            connections=tuple(
                item for item in page.connections
                if item.source_node_id != node_id and item.target_node_id != node_id
            ),
        )
        updated = replace(
            document,
            pages=tuple(
                updated_page if item.page_id == page_id else item for item in document.pages
            ),
            variables=tuple(
                variable for variable in document.variables
                if not (variable.scope == "local" and variable.scope_owner_id == node_id)
            ),
        )
        return self._commit_fbd_edit(
            transaction, updated, message=f"FBD node '{node.instance_name}' removed.",
            metadata={"operation": "remove_node", "page_id": page_id, "node_id": node_id},
        )

    def connect_fbd_ports(self, transaction: Transaction, **payload: Any) -> ApplicationResult:
        document = self._require_fbd_document()
        page_id = str(payload["page_id"]).strip()
        connection = FBDConnection.from_dict(payload["connection"])
        page = next((item for item in document.pages if item.page_id == page_id), None)
        if page is None:
            raise ValueError(f"Unknown FBD page '{page_id}'.")
        updated_page = replace(page, connections=(*page.connections, connection))
        updated = replace(document, pages=tuple(
            updated_page if item.page_id == page_id else item for item in document.pages
        ))
        return self._commit_fbd_edit(
            transaction, updated, message="FBD signal connection created.",
            metadata={"operation": "connect_ports", "page_id": page_id,
                      "source_node_id": connection.source_node_id,
                      "target_node_id": connection.target_node_id},
        )

    def disconnect_fbd_ports(self, transaction: Transaction, **payload: Any) -> ApplicationResult:
        document = self._require_fbd_document()
        page_id = str(payload["page_id"]).strip()
        identity = (
            str(payload["source_node_id"]).strip(), str(payload["source_port"]).strip(),
            str(payload["target_node_id"]).strip(), str(payload["target_port"]).strip(),
        )
        page = next((item for item in document.pages if item.page_id == page_id), None)
        if page is None:
            raise ValueError(f"Unknown FBD page '{page_id}'.")
        connection = next((
            item for item in page.connections
            if (item.source_node_id, item.source_port, item.target_node_id, item.target_port) == identity
        ), None)
        if connection is None:
            raise ValueError("FBD signal connection does not exist.")
        updated_page = replace(page, connections=tuple(item for item in page.connections if item != connection))
        updated = replace(document, pages=tuple(
            updated_page if item.page_id == page_id else item for item in document.pages
        ))
        return self._commit_fbd_edit(
            transaction, updated, message="FBD signal connection removed.",
            metadata={"operation": "disconnect_ports", "page_id": page_id,
                      "source_node_id": connection.source_node_id,
                      "target_node_id": connection.target_node_id},
        )

    def upsert_fbd_variable(self, transaction: Transaction, **payload: Any) -> ApplicationResult:
        document = self._require_fbd_document()
        variable = FBDVariable.from_dict(payload["variable"])
        variables = tuple(
            variable if item.variable_id == variable.variable_id else item
            for item in document.variables
        )
        if not any(item.variable_id == variable.variable_id for item in document.variables):
            variables = (*variables, variable)
        updated = replace(document, variables=variables)
        return self._commit_fbd_edit(
            transaction, updated, message=f"FBD variable '{variable.name}' saved.",
            metadata={"operation": "upsert_variable", "variable_id": variable.variable_id},
        )

    def remove_fbd_variable(self, transaction: Transaction, **payload: Any) -> ApplicationResult:
        document = self._require_fbd_document()
        variable_id = str(payload["variable_id"]).strip()
        variable = next((item for item in document.variables if item.variable_id == variable_id), None)
        if variable is None:
            raise ValueError(f"Unknown FBD variable '{variable_id}'.")
        references = tuple(
            f"{node.instance_name}.{port}"
            for page in document.pages for node in page.nodes
            for port, value in (*node.input_bindings.items(), *node.output_bindings.items())
            if value == variable_id
        )
        if references:
            raise ValueError(
                f"Cannot remove FBD variable '{variable.name}'; it is still bound to "
                + ", ".join(references) + "."
            )
        updated = replace(document, variables=tuple(
            item for item in document.variables if item.variable_id != variable_id
        ))
        return self._commit_fbd_edit(
            transaction, updated, message=f"FBD variable '{variable.name}' removed.",
            metadata={"operation": "remove_variable", "variable_id": variable_id},
        )

    def _project_fbd_document(self, document: FBDDocument | None, layout: Any = None) -> FBDDocumentReadModel | None:
        if document is None:
            return None

        def project_node(node: FBDNode, page_id: str) -> FBDNodeReadModel:
            try:
                current_definition = self.describe_function_block(
                    node.function_block_type, node.parameters
                )
                current_version = current_definition.definition_version
                status = (
                    "CURRENT" if current_version == node.definition_version
                    and {port.name: port.data_type for port in current_definition.inputs} == dict(node.input_ports)
                    and {port.name: port.data_type for port in current_definition.outputs} == dict(node.output_ports)
                    else "UPDATE_AVAILABLE"
                )
                diagnostic = None
            except Exception as exc:
                current_version = None
                status = "UNAVAILABLE"
                diagnostic = str(exc)
            return FBDNodeReadModel(
                node_id=node.node_id,
                function_block_type=node.function_block_type,
                instance_name=node.instance_name,
                x=(layout.position(page_id, node.node_id, default=(node.x, node.y))[0] if layout is not None else node.x),
                y=(layout.position(page_id, node.node_id, default=(node.x, node.y))[1] if layout is not None else node.y),
                parameters=node.parameters,
                input_bindings=node.input_bindings,
                output_bindings=node.output_bindings,
                input_ports=node.input_ports,
                output_ports=node.output_ports,
                definition_version=node.definition_version,
                current_definition_version=current_version,
                definition_status=status,
                definition_diagnostic=diagnostic,
            )

        return FBDDocumentReadModel(
            document_id=document.document_id,
            program_id=document.program_id,
            schema_version=document.schema_version,
            pages=tuple(
                FBDPageReadModel(
                    page_id=page.page_id,
                    name=page.name,
                    order=page.order,
                    nodes=tuple(project_node(node, page.page_id) for node in page.nodes),
                    connections=tuple(
                        FBDConnectionReadModel(
                            source_node_id=connection.source_node_id,
                            source_port=connection.source_port,
                            target_node_id=connection.target_node_id,
                            target_port=connection.target_port,
                            data_type=connection.data_type,
                        )
                        for connection in page.connections
                    ),
                )
                for page in document.pages
            ),
            variables=tuple(
                FBDVariableReadModel(
                    variable_id=variable.variable_id,
                    name=variable.name,
                    data_type=variable.data_type,
                    scope=variable.scope,
                    scope_owner_id=variable.scope_owner_id,
                    initial_value=variable.initial_value,
                    description=variable.description,
                    unit=variable.unit,
                    retain=variable.retain,
                    constant=variable.constant,
                    metadata=variable.metadata,
                )
                for variable in document.variables
            ),
            runtime_diagnostics=self._configuration.fbd_runtime_diagnostics,
        )

    def read(self, fbd_layout: Any = None) -> ControlProgramReadModel:
        locations = {
            element.component_id: (rung.rung_id, element.position)
            for rung in self.program.rungs()
            for element in rung.elements
        }
        fbd_runtime_ids = set(self._configuration.fbd_runtime_component_ids)
        components = tuple(
            ControlComponentReadModel(
                component_id=c.component_id,
                component_type=c.component_type,
                inputs=tuple(s.name for s in c.input_definition()),
                outputs=tuple(s.name for s in c.output_definition()),
                input_signal_types={s.name: s.value_type.__name__ for s in c.input_definition()},
                output_signal_types={s.name: s.value_type.__name__ for s in c.output_definition()},
                state=self.program.engine.state(c.component_id),
                configuration=self._component_configuration(c),
                rung_id=locations.get(c.component_id, (None, None))[0],
                position=locations.get(c.component_id, (None, None))[1],
            )
            for c in self.program.engine.components()
            if c.component_id not in fbd_runtime_ids
        )
        rungs = tuple(
            LadderRungReadModel(
                r.rung_id, r.order, r.enabled,
                tuple(e.component_id for e in r.elements),
                {e.component_id: e.position for e in r.elements},
            )
            for r in self.program.rungs()
        )
        connections = tuple(
            ControlConnectionReadModel(c.source_component, c.source_output, c.target_component, c.target_input)
            for c in self.program.connections()
            if c.source_component not in fbd_runtime_ids and c.target_component not in fbd_runtime_ids
        )
        bindings = tuple(
            ControlActionBindingReadModel(
                b.control_id, b.control_id, b.source_component, b.source_output,
                b.target_equipment_type, b.target_equipment_id, b.action_type.value, b.interlock_id,
            )
            for b in self.action_bindings
        )
        interlocks = tuple(ControlInterlockReadModel(i.interlock_id, i.required_inputs) for i in self.interlocks)
        dynamic = tuple(
            DynamicControlAssociationReadModel(
                a.association_id, a.machine_id, a.controller_id, a.controller_type,
                a.plugin_id, a.parameters, a.input_mappings, a.output_mappings, a.initialization_policy,
            )
            for a in self.dynamic_control_associations
        )
        return ControlProgramReadModel(
            project_id=self._configuration.project_id,
            program_id=self.program.program_id,
            schema_version=self._configuration.schema_version,
            rungs=rungs,
            components=components,
            connections=connections,
            dependencies=tuple(
                dependency for dependency in self.program.dependencies()
                if dependency.source_component not in fbd_runtime_ids
                and dependency.target_component not in fbd_runtime_ids
            ),
            action_bindings=bindings,
            interlocks=interlocks,
            dynamic_control_associations=dynamic,
            fbd_document=self._configuration.fbd_document,
            fbd_read_model=self._project_fbd_document(self._configuration.fbd_document, fbd_layout),
        )

    def _create_component(self, component_id: str, component_type: str, configuration: Mapping[str, Any]):
        return _create_logic_component(component_id, component_type, configuration)

    @staticmethod
    def _component_configuration(component: Any) -> dict[str, Any]:
        values: dict[str, Any] = {}
        for name in ("contact_type", "mode", "preset", "condition_count", "pickup", "pickup_unit"):
            if hasattr(component, name):
                value = getattr(component, name)
                values[name] = getattr(value, "value", value)
        return values


__all__ = [
    "ControlComponentReadModel", "ControlConnectionReadModel", "LadderRungReadModel",
    "ControlActionBindingReadModel", "ControlInterlockReadModel",
    "DynamicControlAssociationReadModel", "ControlFunctionBlockPortReadModel",
    "ControlFunctionBlockDefinitionReadModel", "FBDVariableReadModel",
    "FBDNodeReadModel", "FBDConnectionReadModel", "FBDPageReadModel",
    "FBDDocumentReadModel", "ControlProgramReadModel",
    "ControlApplicationService",
]
