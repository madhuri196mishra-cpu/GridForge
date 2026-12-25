"""Project-owned Control engineering configuration.

Author: Subhendu Mishra

The configuration is the persistence authority for Control. Runtime engines are
reconstructed from this object and never persist their own database/state.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Callable, Mapping

from .action import ControlActionBinding
from .decision import ControlActionType
from .interlock import (
    ControlInterlock,
    SUPPORTED_INTERLOCK_CONDITIONS,
    SUPPORTED_INTERLOCK_QUALITY_POLICIES,
)
from .logic import LadderProgram
from .fbd import FBDDocument
from .logic.contacts import NormallyClosedContact, NormallyOpenContact
from .logic.comparators import UndervoltageComparator
from .logic.coils import LogicCoil, LogicResetCoil, LogicSetCoil
from .logic.gates.and_gate import ANDGate
from .logic.gates.not_gate import NOTGate
from .logic.gates.or_gate import ORGate
from .logic.gates.xor_gate import XORGate
from .logic.interlocks import LogicInterlock
from .logic.latches import LogicLatch, LogicRSLatch, LogicSRLatch
from .logic.timers import LogicTOFTimer, LogicTONTimer, LogicTPTimer

@dataclass(frozen=True, slots=True)
class InterlockConfiguration:
    """Persistable project definition of an action interlock."""
    interlock_id: str
    required_inputs: tuple[str, ...] = ()
    condition: str = "all_required_inputs_true"
    quality_policy: str = "require_valid_fresh"
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        ident = str(self.interlock_id).strip()
        if not ident:
            raise ValueError("interlock_id must be non-empty.")
        inputs = tuple(str(item).strip() for item in self.required_inputs)
        if any(not item for item in inputs):
            raise ValueError("required_inputs cannot contain empty identities.")
        condition = str(self.condition).strip()
        quality_policy = str(self.quality_policy).strip()
        if condition not in SUPPORTED_INTERLOCK_CONDITIONS:
            raise ValueError(
                f"Unsupported interlock condition {condition!r}; supported values: "
                f"{', '.join(sorted(SUPPORTED_INTERLOCK_CONDITIONS))}."
            )
        if quality_policy not in SUPPORTED_INTERLOCK_QUALITY_POLICIES:
            raise ValueError(
                f"Unsupported interlock quality_policy {quality_policy!r}; supported values: "
                f"{', '.join(sorted(SUPPORTED_INTERLOCK_QUALITY_POLICIES))}."
            )
        object.__setattr__(self, "interlock_id", ident)
        object.__setattr__(self, "required_inputs", inputs)
        object.__setattr__(self, "condition", condition)
        object.__setattr__(self, "quality_policy", quality_policy)
        object.__setattr__(self, "metadata", MappingProxyType(dict(self.metadata)))

    def to_dict(self) -> dict[str, Any]:
        return {"interlock_id": self.interlock_id, "required_inputs": list(self.required_inputs), "condition": self.condition, "quality_policy": self.quality_policy, "metadata": dict(self.metadata)}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "InterlockConfiguration":
        return cls(interlock_id=str(data["interlock_id"]), required_inputs=tuple(data.get("required_inputs", ())), condition=str(data.get("condition", "all_required_inputs_true")), quality_policy=str(data.get("quality_policy", "require_valid_fresh")), metadata=dict(data.get("metadata") or {}))

    def runtime(self) -> ControlInterlock:
        return ControlInterlock(
            self.interlock_id,
            required_inputs=self.required_inputs,
            condition=self.condition,
            quality_policy=self.quality_policy,
        )

@dataclass(frozen=True, slots=True)
class DynamicControlAssociation:
    """Persistable identifier-only association between a machine and a controller."""
    association_id: str
    machine_id: str
    controller_id: str
    controller_type: str
    plugin_id: str
    plugin_version: str | None = None
    parameters: Mapping[str, Any] = field(default_factory=dict)
    input_mappings: Mapping[str, str] = field(default_factory=dict)
    output_mappings: Mapping[str, str] = field(default_factory=dict)
    initialization_policy: str = "operating_point"
    schema_version: int = 1

    def __post_init__(self) -> None:
        for name in ("association_id", "machine_id", "controller_id", "controller_type", "plugin_id"):
            value = str(getattr(self, name)).strip()
            if not value:
                raise ValueError(f"{name} must be non-empty.")
            object.__setattr__(self, name, value)
        if self.plugin_version is not None:
            object.__setattr__(self, "plugin_version", str(self.plugin_version).strip() or None)
        object.__setattr__(self, "parameters", MappingProxyType(dict(self.parameters)))
        object.__setattr__(self, "input_mappings", MappingProxyType({str(k): str(v) for k, v in self.input_mappings.items()}))
        object.__setattr__(self, "output_mappings", MappingProxyType({str(k): str(v) for k, v in self.output_mappings.items()}))
        object.__setattr__(self, "initialization_policy", str(self.initialization_policy).strip())
        version = int(self.schema_version)
        if version < 1:
            raise ValueError("schema_version must be positive.")
        object.__setattr__(self, "schema_version", version)

    def to_dict(self) -> dict[str, Any]:
        return {"association_id": self.association_id, "machine_id": self.machine_id, "controller_id": self.controller_id, "controller_type": self.controller_type, "plugin_id": self.plugin_id, "plugin_version": self.plugin_version, "parameters": dict(self.parameters), "input_mappings": dict(self.input_mappings), "output_mappings": dict(self.output_mappings), "initialization_policy": self.initialization_policy, "schema_version": self.schema_version}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "DynamicControlAssociation":
        return cls(association_id=str(data["association_id"]), machine_id=str(data["machine_id"]), controller_id=str(data["controller_id"]), controller_type=str(data["controller_type"]), plugin_id=str(data["plugin_id"]), plugin_version=data.get("plugin_version"), parameters=dict(data.get("parameters") or {}), input_mappings=dict(data.get("input_mappings") or {}), output_mappings=dict(data.get("output_mappings") or {}), initialization_policy=str(data.get("initialization_policy", "operating_point")), schema_version=int(data.get("schema_version", 1)))

def _component_configuration(component: Any) -> dict[str, Any]:
    values: dict[str, Any] = {}
    for name in ("contact_type", "mode", "preset", "condition_count", "pickup", "pickup_unit"):
        if hasattr(component, name):
            value = getattr(component, name)
            values[name] = getattr(value, "value", value)
    return values

_COMPONENT_FACTORIES: Mapping[str, Callable[..., Any]] = MappingProxyType({
    "normally_open_contact": NormallyOpenContact,
    "normally_closed_contact": NormallyClosedContact,
    "and_gate": ANDGate, "or_gate": ORGate, "not_gate": NOTGate, "xor_gate": XORGate,
    "coil": LogicCoil, "set_coil": LogicSetCoil, "reset_coil": LogicResetCoil,
    "timer": LogicTONTimer, "ton_timer": LogicTONTimer,
    "tof_timer": LogicTOFTimer, "tp_timer": LogicTPTimer,
    "latch": LogicLatch, "sr_latch": LogicSRLatch, "rs_latch": LogicRSLatch,
    "interlock": LogicInterlock, "undervoltage_comparator": UndervoltageComparator,
})
SUPPORTED_CONTROL_COMPONENT_TYPES = tuple(sorted(_COMPONENT_FACTORIES))


def _component_factory(component_type: str) -> Callable[..., Any] | None:
    return _COMPONENT_FACTORIES.get(str(component_type).strip())

def _create_logic_component(component_id: str, component_type: str, configuration: Mapping[str, Any]):
    normalized_type = str(component_type).strip()
    if normalized_type in {"timer", "ton_timer", "tof_timer", "tp_timer"}:
        default_mode = {"tof_timer": "tof", "tp_timer": "tp"}.get(normalized_type, "ton")
        mode = str(configuration.get("mode", default_mode)).lower()
        timer_factory = {"ton": LogicTONTimer, "tof": LogicTOFTimer, "tp": LogicTPTimer}.get(mode)
        if timer_factory is None:
            raise ValueError(f"Unsupported timer mode: {mode!r}.")
        return timer_factory(component_id, preset=float(configuration.get("preset", 1.0)))
    factory = _component_factory(normalized_type)
    if factory is None:
        raise ValueError(f"Unsupported Control component type: {normalized_type!r}.")
    if factory is LogicInterlock:
        return factory(component_id, condition_count=int(configuration.get("condition_count", 1)))
    if factory is UndervoltageComparator:
        if "pickup" not in configuration or not str(configuration.get("pickup_unit", "")).strip():
            raise ValueError("undervoltage_comparator requires explicit pickup and pickup_unit configuration.")
        return factory(component_id, pickup=float(configuration["pickup"]), pickup_unit=str(configuration["pickup_unit"]))
    return factory(component_id)

@dataclass
class ControlConfiguration:
    """Single project-owned Control aggregate."""
    project_id: str
    program: LadderProgram
    action_bindings: tuple[ControlActionBinding, ...] = ()
    interlocks: tuple[InterlockConfiguration, ...] = ()
    dynamic_control_associations: tuple[DynamicControlAssociation, ...] = ()
    schema_version: int = 1
    fbd_document: FBDDocument | None = None

    def __post_init__(self) -> None:
        project_id = str(self.project_id).strip()
        if not project_id:
            raise ValueError("project_id must be non-empty.")
        if not isinstance(self.program, LadderProgram):
            raise TypeError("program must be a LadderProgram.")
        self.project_id = project_id
        if self.fbd_document is not None and not isinstance(self.fbd_document, FBDDocument):
            raise TypeError("fbd_document must be an FBDDocument or None.")
        self.action_bindings = tuple(self.action_bindings)
        self.interlocks = tuple(self.interlocks)
        self.dynamic_control_associations = tuple(self.dynamic_control_associations)
        self.validate()
        self._fbd_runtime_component_ids: tuple[str, ...] = ()
        self._fbd_runtime_diagnostics: tuple[str, ...] = ()

    @classmethod
    def empty(cls, project_id: str) -> "ControlConfiguration":
        return cls(project_id=project_id, program=LadderProgram("control"))

    @staticmethod
    def fbd_runtime_component_id(document_id: str, node_id: str) -> str:
        return f"__gridforge_fbd__{document_id}__{node_id}"

    @property
    def fbd_runtime_component_ids(self) -> tuple[str, ...]:
        if self.fbd_document is None:
            return ()
        return tuple(
            self.fbd_runtime_component_id(self.fbd_document.document_id, node.node_id)
            for page in self.fbd_document.pages for node in page.nodes
        )

    @property
    def fbd_runtime_diagnostics(self) -> tuple[str, ...]:
        return tuple(self._fbd_runtime_diagnostics)

    def compile_fbd_runtime(self) -> None:
        """Compile the FBD graph into the program's one canonical LogicEngine."""
        engine = self.program.engine
        old_ids = tuple(self._fbd_runtime_component_ids)
        old_connections = tuple(
            connection for connection in engine.connections()
            if connection.source_component in old_ids or connection.target_component in old_ids
        )
        old_records = {}
        for component_id in old_ids:
            if engine.contains(component_id):
                record = next(item for item in engine.records() if item.component_id == component_id)
                old_records[component_id] = (
                    record.component, dict(engine.state(component_id)),
                    engine.component_enabled(component_id),
                )

        for connection in old_connections:
            engine.disconnect(
                connection.source_component, connection.source_output,
                connection.target_component, connection.target_input,
            )
        for component_id in old_ids:
            if engine.contains(component_id):
                engine.unregister(component_id)

        new_ids: list[str] = []
        try:
            document = self.fbd_document
            self._fbd_runtime_diagnostics = ()
            if document is not None:
                nodes = tuple(node for page in document.pages for node in page.nodes)
                components_by_node: dict[str, Any] = {}
                definition_diagnostics: list[str] = []

                def port_types(signals):
                    type_names = {bool: "BOOL", int: "DINT", float: "REAL"}
                    return {
                        signal.name: type_names[signal.value_type]
                        for signal in signals
                        if signal.value_type in type_names
                    }

                for node in nodes:
                    component_id = self.fbd_runtime_component_id(document.document_id, node.node_id)
                    if engine.contains(component_id):
                        raise ValueError(
                            f"FBD runtime identity {component_id!r} collides with an existing Control component."
                        )
                    try:
                        component = _create_logic_component(
                            component_id, node.function_block_type, node.parameters
                        )
                        actual_inputs = port_types(component.input_definition())
                        actual_outputs = port_types(component.output_definition())
                        version = str(getattr(component, "version", "1"))
                        if (
                            version != node.definition_version
                            or actual_inputs != dict(node.input_ports)
                            or actual_outputs != dict(node.output_ports)
                        ):
                            definition_diagnostics.append(
                                f"{node.instance_name}: saved function-block definition is stale; "
                                "refresh the node before execution."
                            )
                            continue
                        components_by_node[node.node_id] = component
                    except Exception as exc:
                        definition_diagnostics.append(
                            f"{node.instance_name}: function-block definition is unavailable: {exc}"
                        )
                if definition_diagnostics:
                    self._fbd_runtime_component_ids = ()
                    self._fbd_runtime_diagnostics = tuple(definition_diagnostics)
                    return

                for node in nodes:
                    component_id = self.fbd_runtime_component_id(document.document_id, node.node_id)
                    component = components_by_node[node.node_id]
                    engine.register(component)
                    new_ids.append(component_id)
                    previous = old_records.get(component_id)
                    if previous is not None and previous[0].component_type == component.component_type:
                        try:
                            engine.set_state(component_id, previous[1])
                        except Exception:
                            # A changed function-block definition may invalidate
                            # prior state; retain its canonical initial state.
                            pass
                        engine.set_component_enabled(component_id, previous[2])

                node_ids = {
                    node.node_id: self.fbd_runtime_component_id(document.document_id, node.node_id)
                    for node in nodes
                }
                for page in document.pages:
                    for connection in page.connections:
                        engine.connect(
                            node_ids[connection.source_node_id], connection.source_port,
                            node_ids[connection.target_node_id], connection.target_port,
                        )

                variable_drivers: dict[str, tuple[str, str]] = {}
                for node in nodes:
                    for port, variable_id in node.output_bindings.items():
                        if variable_id in variable_drivers:
                            raise ValueError(
                                f"FBD variable {variable_id!r} has more than one output driver."
                            )
                        variable_drivers[variable_id] = (node_ids[node.node_id], port)
                for node in nodes:
                    for port, variable_id in node.input_bindings.items():
                        driver = variable_drivers.get(variable_id)
                        if driver is not None:
                            engine.connect(driver[0], driver[1], node_ids[node.node_id], port)
            self._fbd_runtime_component_ids = tuple(new_ids)
        except Exception as exc:
            for connection in tuple(engine.connections()):
                if connection.source_component in new_ids or connection.target_component in new_ids:
                    engine.disconnect(
                        connection.source_component, connection.source_output,
                        connection.target_component, connection.target_input,
                    )
            for component_id in reversed(new_ids):
                if engine.contains(component_id):
                    engine.unregister(component_id)
            # The persisted FBD document remains editable. Do not retain a
            # runtime compiled from a previous document after the candidate
            # graph fails to compile; disable FBD execution and expose a
            # diagnostic while leaving the independent Ladder graph intact.
            self._fbd_runtime_component_ids = ()
            self._fbd_runtime_diagnostics = (
                f"FBD runtime compilation failed: {exc}",
            )

    def fbd_external_inputs_with_values(
        self,
        variable_values: Mapping[str, Any] | None = None,
        *,
        retained_values: Mapping[str, Any] | None = None,
    ) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
        """Resolve FBD inputs and return the effective values used this scan.

        Explicit values take precedence, followed by the current runtime's
        retained values, then the authored initial value. Retained values are
        runtime state and are never written back into the FBD document.
        """
        document = self.fbd_document
        if document is None:
            if variable_values or retained_values:
                raise ValueError("FBD variable values were supplied without an FBD document.")
            return {}, {}
        if self._fbd_runtime_diagnostics:
            if variable_values or retained_values:
                raise RuntimeError(
                    "FBD runtime is unavailable until definition snapshots are refreshed: "
                    + "; ".join(self._fbd_runtime_diagnostics)
                )
            return {}, {}
        supplied = dict(variable_values or {})
        retained = dict(retained_values or {})
        variables = {item.variable_id: item for item in document.variables}
        unknown = set(supplied) - set(variables)
        if unknown:
            raise ValueError(f"Unknown FBD variable input(s): {', '.join(sorted(unknown))}.")
        input_variable_ids = {
            variable_id
            for page in document.pages for node in page.nodes
            for variable_id in node.input_bindings.values()
        }
        unused = set(supplied) - input_variable_ids
        if unused:
            raise ValueError(
                "FBD variable input(s) are not bound to an input port: "
                + ", ".join(sorted(unused)) + "."
            )
        drivers = {
            variable_id
            for page in document.pages for node in page.nodes
            for variable_id in node.output_bindings.values()
        }
        conflicting = set(supplied) & drivers
        if conflicting:
            raise ValueError(
                "Externally supplied FBD variable(s) already have function-block output drivers: "
                + ", ".join(sorted(conflicting)) + "."
            )
        effective_values: dict[str, Any] = {}
        for variable_id in input_variable_ids - drivers:
            variable = variables[variable_id]
            if variable.constant and variable_id in supplied:
                raise ValueError(
                    f"Constant FBD variable {variable.name!r} cannot be overridden at runtime."
                )
            if variable_id in supplied:
                value = supplied[variable_id]
            elif variable.retain and not variable.constant and variable_id in retained:
                value = retained[variable_id]
            else:
                value = variable.initial_value
            if value is not None:
                effective_values[variable_id] = variable.validate_value(
                    value, field_name=f"runtime input for {variable.name}"
                )

        result: dict[str, dict[str, Any]] = {}
        for page in document.pages:
            for node in page.nodes:
                component_id = self.fbd_runtime_component_id(document.document_id, node.node_id)
                for port, variable_id in node.input_bindings.items():
                    if variable_id in drivers:
                        continue
                    value = effective_values.get(variable_id)
                    if value is not None:
                        result.setdefault(component_id, {})[port] = value
        return result, effective_values

    def fbd_external_inputs(
        self,
        variable_values: Mapping[str, Any] | None = None,
        *,
        retained_values: Mapping[str, Any] | None = None,
    ) -> dict[str, dict[str, Any]]:
        """Resolve un-driven FBD input variables into LogicEngine inputs."""
        result, _ = self.fbd_external_inputs_with_values(
            variable_values, retained_values=retained_values
        )
        return result

    def fbd_variable_outputs(self, logic_result: Any) -> dict[str, Any]:
        """Project driven FBD variable values from one completed LogicEngine cycle."""
        document = self.fbd_document
        if document is None or self._fbd_runtime_diagnostics:
            return {}
        outputs: dict[str, Any] = {}
        variables = {item.variable_id: item for item in document.variables}
        for page in document.pages:
            for node in page.nodes:
                component_id = self.fbd_runtime_component_id(document.document_id, node.node_id)
                signals = logic_result.signals.get(component_id, {})
                for port, variable_id in node.output_bindings.items():
                    if port not in signals:
                        raise ValueError(
                            f"FBD output {node.instance_name}.{port} was not produced by the LogicEngine."
                        )
                    variable = variables[variable_id]
                    outputs[variable_id] = variable.validate_value(
                        signals[port], field_name=f"runtime output for {variable.name}"
                    )
        return outputs

    def validate(self) -> None:
        if self.fbd_document is not None and self.fbd_document.program_id != self.program.program_id:
            raise ValueError("FBD document program_id must match the active Control program.")
        if len({item.control_id for item in self.action_bindings}) != len(self.action_bindings):
            raise ValueError("Control binding IDs must be unique.")
        if len({item.interlock_id for item in self.interlocks}) != len(self.interlocks):
            raise ValueError("Control interlock IDs must be unique.")
        if len({item.association_id for item in self.dynamic_control_associations}) != len(self.dynamic_control_associations):
            raise ValueError("Dynamic Control association IDs must be unique.")
        component_ids = {record.component_id for record in self.program.engine.records()}
        fbd_nodes = {
            self.fbd_runtime_component_id(self.fbd_document.document_id, node.node_id): node
            for page in self.fbd_document.pages for node in page.nodes
        } if self.fbd_document is not None else {}
        interlock_ids = {item.interlock_id for item in self.interlocks}
        for binding in self.action_bindings:
            if binding.source_component in fbd_nodes:
                available_outputs = set(fbd_nodes[binding.source_component].output_ports)
            elif binding.source_component in component_ids:
                source_component = self.program.engine.get(binding.source_component)
                available_outputs = set(source_component.output_names)
            else:
                raise ValueError(f"Action binding {binding.control_id!r} references a missing source component.")
            if binding.source_output not in available_outputs:
                raise ValueError(
                    f"Action binding {binding.control_id!r} references missing output "
                    f"{binding.source_component}.{binding.source_output}."
                )
            if binding.interlock_id is not None and binding.interlock_id not in interlock_ids:
                raise ValueError(f"Action binding {binding.control_id!r} references missing interlock {binding.interlock_id!r}.")
        for rung in self.program.rungs():
            for element in rung.elements:
                if element.component_id not in component_ids:
                    raise ValueError(f"Rung {rung.rung_id!r} references missing component {element.component_id!r}.")

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        fbd_ids = set(self.fbd_runtime_component_ids)
        ladder_ids = {
            element.component_id for rung in self.program.rungs() for element in rung.elements
        }
        components = [{"component_id": record.component_id, "component_type": record.component_type, "order": record.order, "configuration": _component_configuration(record.component)} for record in self.program.engine.records() if record.component_id in ladder_ids and record.component_id not in fbd_ids]
        rungs = [{"rung_id": rung.rung_id, "order": rung.order, "enabled": rung.enabled, "elements": [{"component_id": e.component_id, "position": e.position} for e in rung.elements]} for rung in self.program.rungs()]
        return {"schema_version": self.schema_version, "project_id": self.project_id, "program": {"program_id": self.program.program_id, "rungs": rungs, "components": components, "connections": [{"source_component": c.source_component, "source_output": c.source_output, "target_component": c.target_component, "target_input": c.target_input} for c in self.program.connections() if c.source_component in ladder_ids and c.target_component in ladder_ids], "dependencies": [{"source_component": d.source_component, "target_component": d.target_component} for d in self.program.engine.explicit_dependencies() if d.source_component in ladder_ids and d.target_component in ladder_ids]}, "action_bindings": [{"control_id": b.control_id, "source_component": b.source_component, "source_output": b.source_output, "target_equipment_id": b.target_equipment_id, "action_type": b.action_type.value, "reason": b.reason, "target_equipment_type": b.target_equipment_type, "interlock_id": b.interlock_id} for b in self.action_bindings], "interlocks": [item.to_dict() for item in self.interlocks], "dynamic_control_associations": [item.to_dict() for item in self.dynamic_control_associations], "fbd_document": self.fbd_document.to_dict() if self.fbd_document is not None else None}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ControlConfiguration":
        project_id = str(data["project_id"]).strip()
        program_data = dict(data.get("program") or {})
        program = LadderProgram(str(program_data.get("program_id", "control")))
        rung_data = tuple(program_data.get("rungs", ()))
        for rung in sorted(rung_data, key=lambda item: (int(item["order"]), str(item["rung_id"]))):
            program.add_rung(str(rung["rung_id"]), order=int(rung["order"]), enabled=bool(rung.get("enabled", True)))
        for item in sorted(program_data.get("components", ()), key=lambda item: (int(item.get("order", 0)), str(item["component_id"]))):
            component_id = str(item["component_id"])
            component_type = str(item["component_type"])
            configuration = dict(item.get("configuration") or {})
            component = _create_logic_component(component_id, component_type, configuration)
            rung = next((r for r in rung_data if any(str(e["component_id"]) == component_id for e in r.get("elements", ()))), None)
            if rung is None:
                raise ValueError(f"Persisted Control component {component_id!r} is not placed in a rung.")
            element = next(e for e in rung.get("elements", ()) if str(e["component_id"]) == component_id)
            program.restore_component(component, rung_id=str(rung["rung_id"]), position=int(element["position"]), order=int(item.get("order", 0)), state=component.initial_state())
        for connection in program_data.get("connections", ()):
            program.engine.connect(**dict(connection))
        for dependency in program_data.get("dependencies", ()):
            program.engine.add_dependency(**dict(dependency))
        bindings = tuple(ControlActionBinding(control_id=str(item["control_id"]), source_component=str(item["source_component"]), source_output=str(item["source_output"]), target_equipment_id=str(item["target_equipment_id"]), action_type=ControlActionType(item["action_type"]), reason=str(item.get("reason", "Control action")), target_equipment_type=str(item.get("target_equipment_type", "breaker")), interlock_id=item.get("interlock_id")) for item in data.get("action_bindings", ()))
        interlocks = tuple(InterlockConfiguration.from_dict(item) for item in data.get("interlocks", ()))
        associations = tuple(DynamicControlAssociation.from_dict(item) for item in data.get("dynamic_control_associations", ()))
        fbd_data = data.get("fbd_document")
        fbd_document = FBDDocument.from_dict(fbd_data) if fbd_data else None
        return cls(project_id=project_id, program=program, fbd_document=fbd_document, action_bindings=bindings, interlocks=interlocks, dynamic_control_associations=associations, schema_version=int(data.get("schema_version", 1)))

__all__ = ["ControlConfiguration", "InterlockConfiguration", "DynamicControlAssociation", "SUPPORTED_CONTROL_COMPONENT_TYPES"]