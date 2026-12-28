"""Project-owned Control engineering configuration.

Author: Subhendu Mishra

The configuration is the persistence authority for Control. Runtime engines are
reconstructed from this object and never persist their own database/state.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from types import MappingProxyType
from typing import Any, Callable, Mapping
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from .action import ControlActionBinding
from .decision import ControlActionType
from .interlock import (
    ControlInterlock,
    SUPPORTED_INTERLOCK_CONDITIONS,
    SUPPORTED_INTERLOCK_QUALITY_POLICIES,
)
from .logic import LadderProgram
from .component_capabilities import (
    control_component_capability,
    control_component_configuration,
    create_control_component,
)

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
        if not inputs:
            raise ValueError("Control interlocks require at least one configured input.")
        if any(not item for item in inputs) or len(set(inputs)) != len(inputs):
            raise ValueError("required_inputs must contain unique non-empty identities.")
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

@dataclass(frozen=True, slots=True)
class ControlFeedbackBinding:
    """Persisted readback channel and expected postcondition for one action binding."""

    control_id: str
    measurement_channel_id: str
    signal: str = "value"
    expected_state: bool | int | float | str = True
    tolerance: float | None = None

    def __post_init__(self) -> None:
        import math
        for name in ("control_id", "measurement_channel_id", "signal"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip() or value != value.strip():
                raise ValueError(f"{name} must be a canonical non-empty string.")
        expected = self.expected_state
        if expected is None or not isinstance(expected, (bool, int, float, str)):
            raise TypeError("expected_state must be a Boolean, integer, finite float or string scalar.")
        if isinstance(expected, float) and not math.isfinite(expected):
            raise ValueError("expected_state must be finite.")
        if isinstance(expected, str) and not expected.strip():
            raise ValueError("expected_state string cannot be empty.")
        if self.tolerance is not None:
            if isinstance(self.tolerance, bool) or not isinstance(self.tolerance, (int, float)):
                raise TypeError("tolerance must be a finite non-negative number or None.")
            if not math.isfinite(self.tolerance) or self.tolerance < 0:
                raise ValueError("tolerance must be a finite non-negative number.")
            if not isinstance(expected, (int, float)) or isinstance(expected, bool):
                raise ValueError("tolerance is only valid for numeric expected_state values.")

    def to_dict(self) -> dict[str, Any]:
        return {"control_id": self.control_id, "measurement_channel_id": self.measurement_channel_id, "signal": self.signal, "expected_state": self.expected_state, "tolerance": self.tolerance}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ControlFeedbackBinding":
        if not isinstance(data, Mapping):
            raise TypeError("Control feedback binding data must be a mapping.")
        return cls(control_id=str(data["control_id"]), measurement_channel_id=str(data["measurement_channel_id"]), signal=str(data.get("signal", "value")), expected_state=data.get("expected_state", True), tolerance=data.get("tolerance"))



def _component_configuration(component: Any) -> dict[str, Any]:
    return control_component_configuration(component)

def _component_factory(component_type: str) -> Callable[..., Any] | None:
    capability = control_component_capability(component_type)
    return capability.factory if capability is not None else None

@dataclass
class ControlConfiguration:
    """Single project-owned Control aggregate."""
    project_id: str
    program: LadderProgram
    action_bindings: tuple[ControlActionBinding, ...] = ()
    interlocks: tuple[InterlockConfiguration, ...] = ()
    dynamic_control_associations: tuple[DynamicControlAssociation, ...] = ()
    schema_version: int = 2
    feedback_bindings: tuple[ControlFeedbackBinding, ...] = ()

    def __post_init__(self) -> None:
        project_id = str(self.project_id).strip()
        if not project_id:
            raise ValueError("project_id must be non-empty.")
        if not isinstance(self.program, LadderProgram):
            raise TypeError("program must be a LadderProgram.")
        self.project_id = project_id
        if type(self.schema_version) is not int or self.schema_version != 2:
            raise ValueError("New Control configurations must use schema_version 2.")
        normalized_bindings = []
        for binding in self.action_bindings:
            if binding.source_component_instance_id is None:
                binding = replace(binding, source_component_instance_id=self.program.engine.component_instance_id(binding.source_component))
            normalized_bindings.append(binding)
        self.action_bindings = tuple(normalized_bindings)
        self.interlocks = tuple(self.interlocks)
        self.dynamic_control_associations = tuple(self.dynamic_control_associations)
        self.feedback_bindings = tuple(self.feedback_bindings)
        self.validate()

    @classmethod
    def empty(cls, project_id: str) -> "ControlConfiguration":
        return cls(project_id=project_id, program=LadderProgram("control"))

    def clone_for_project(self, project_id: str) -> "ControlConfiguration":
        """Create a detached project clone while preserving component incarnations."""
        target_project_id = str(project_id).strip()
        if not target_project_id or target_project_id == self.project_id:
            raise ValueError("A cloned Control configuration requires a distinct non-empty project_id.")
        payload = self.to_dict()
        payload["project_id"] = target_project_id
        return type(self).from_dict(payload)

    def fork_for_project(self, project_id: str) -> "ControlConfiguration":
        """Create an independent fork with one atomic UUID remap across all Control references.

        Semantic component IDs, rung IDs, action IDs, and external equipment/channel
        identifiers are deliberately preserved. Only component incarnation UUIDs
        are regenerated, using one mapping for every Control-owned reference.
        """
        target_project_id = str(project_id).strip()
        if not target_project_id or target_project_id == self.project_id:
            raise ValueError("An independent Control fork requires a distinct non-empty project_id.")
        payload = self.to_dict()
        program_data = payload["program"]
        incarnation_map = {
            str(item["component_instance_id"]): str(uuid4())
            for item in program_data["components"]
        }
        source_component_instances = {
            str(item["component_id"]): str(item["component_instance_id"])
            for item in program_data["components"]
        }
        for component in program_data["components"]:
            component["component_instance_id"] = incarnation_map[str(component["component_instance_id"])]
        for rung in program_data["rungs"]:
            for element in rung["elements"]:
                element["component_instance_id"] = incarnation_map[str(element["component_instance_id"])]
        for connection in program_data["connections"]:
            connection["source_component_instance_id"] = incarnation_map[str(connection["source_component_instance_id"])]
            connection["target_component_instance_id"] = incarnation_map[str(connection["target_component_instance_id"])]
        for dependency in program_data["dependencies"]:
            dependency["source_component_instance_id"] = incarnation_map[str(dependency["source_component_instance_id"])]
            dependency["target_component_instance_id"] = incarnation_map[str(dependency["target_component_instance_id"])]
        for binding in payload["action_bindings"]:
            binding["source_component_instance_id"] = incarnation_map[str(binding["source_component_instance_id"])]
        for interlock in payload["interlocks"]:
            metadata = dict(interlock.get("metadata") or {})
            source_component_id = metadata.get("source_component_id")
            source_instance_id = metadata.get("source_component_instance_id")
            if source_component_id is not None or source_instance_id is not None:
                if not source_component_id or not source_instance_id:
                    raise ValueError(
                        "Source-owned Control interlocks require both source component ID and incarnation UUID."
                    )
                expected_source_instance_id = source_component_instances.get(str(source_component_id))
                if expected_source_instance_id is None or str(source_instance_id) != expected_source_instance_id:
                    raise ValueError(
                        "Control interlock metadata references a missing or stale source component incarnation."
                    )
                metadata["source_component_instance_id"] = incarnation_map[str(source_instance_id)]
                interlock["metadata"] = metadata
        payload["project_id"] = target_project_id
        # Rehydration validates the entire detached aggregate before it is returned;
        # the source configuration is never mutated if any reference is inconsistent.
        return type(self).from_dict(payload)

    def validate(self) -> None:
        if len({item.control_id for item in self.action_bindings}) != len(self.action_bindings):
            raise ValueError("Control binding IDs must be unique.")
        if len({item.interlock_id for item in self.interlocks}) != len(self.interlocks):
            raise ValueError("Control interlock IDs must be unique.")
        if len({item.association_id for item in self.dynamic_control_associations}) != len(self.dynamic_control_associations):
            raise ValueError("Dynamic Control association IDs must be unique.")
        if len({item.control_id for item in self.feedback_bindings}) != len(self.feedback_bindings):
            raise ValueError("Each Control action may have at most one feedback binding.")
        action_ids = {item.control_id for item in self.action_bindings}
        for item in self.feedback_bindings:
            if item.control_id not in action_ids:
                raise ValueError(f"Feedback binding {item.control_id!r} references no configured Control action.")
        records = tuple(self.program.engine.records())
        component_ids = {record.component_id for record in records}
        instance_ids = {record.component_instance_id for record in records}
        if len(instance_ids) != len(records):
            raise ValueError("Control component_instance_id values must be unique within a program.")
        for record in records:
            capability = control_component_capability(record.component_type)
            if (
                capability is None
                or not capability.execution_supported
                or not capability.persistence_supported
            ):
                raise ValueError(
                    f"Control component {record.component_id!r} has no canonical "
                    f"executable/persistable capability for type {record.component_type!r}."
                )
            control_component_configuration(record.component)
        interlock_ids = {item.interlock_id for item in self.interlocks}
        for interlock in self.interlocks:
            metadata = dict(interlock.metadata or {})
            source_component_id = metadata.get("source_component_id")
            source_instance_id = metadata.get("source_component_instance_id")
            if source_component_id is not None or source_instance_id is not None:
                if not source_component_id or not source_instance_id:
                    raise ValueError(
                        f"Interlock {interlock.interlock_id!r} requires both source component ID and incarnation UUID."
                    )
                if source_component_id not in component_ids:
                    raise ValueError(
                        f"Interlock {interlock.interlock_id!r} references a missing source component."
                    )
                if str(source_instance_id) != self.program.engine.component_instance_id(str(source_component_id)):
                    raise ValueError(
                        f"Interlock {interlock.interlock_id!r} references a stale source component incarnation."
                    )
        for binding in self.action_bindings:
            if binding.source_component not in component_ids:
                raise ValueError(f"Action binding {binding.control_id!r} references a missing source component.")
            source_component = self.program.engine.get(binding.source_component)
            if binding.source_output not in set(source_component.output_names):
                raise ValueError(
                    f"Action binding {binding.control_id!r} references missing output "
                    f"{binding.source_component}.{binding.source_output}."
                )
            if binding.source_component_instance_id != self.program.engine.component_instance_id(binding.source_component):
                raise ValueError(f"Action binding {binding.control_id!r} references a stale component incarnation.")
            if binding.interlock_id is not None and binding.interlock_id not in interlock_ids:
                raise ValueError(f"Action binding {binding.control_id!r} references missing interlock {binding.interlock_id!r}.")
        for dependency in self.program.engine.explicit_dependencies():
            if dependency.source_component not in component_ids or dependency.target_component not in component_ids:
                raise ValueError("Control dependency references a missing component.")
            if dependency.source_component_instance_id != self.program.engine.component_instance_id(dependency.source_component) or dependency.target_component_instance_id != self.program.engine.component_instance_id(dependency.target_component):
                raise ValueError("Control dependency references a stale component incarnation.")
        for connection in self.program.connections():
            if connection.source_component_instance_id != self.program.engine.component_instance_id(connection.source_component) or connection.target_component_instance_id != self.program.engine.component_instance_id(connection.target_component):
                raise ValueError("Control connection references a stale component incarnation.")
        for rung in self.program.rungs():
            for element in rung.elements:
                if element.component_id not in component_ids:
                    raise ValueError(f"Rung {rung.rung_id!r} references missing component {element.component_id!r}.")
                if element.component_instance_id != self.program.engine.component_instance_id(element.component_id):
                    raise ValueError(f"Rung {rung.rung_id!r} contains a stale component incarnation reference for {element.component_id!r}.")

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        components = [{"component_id": record.component_id, "component_instance_id": record.component_instance_id, "component_type": record.component_type, "order": record.order, "configuration": _component_configuration(record.component)} for record in self.program.engine.records()]
        rungs = [{"rung_id": rung.rung_id, "order": rung.order, "enabled": rung.enabled, "elements": [{"component_id": e.component_id, "component_instance_id": self.program.engine.component_instance_id(e.component_id), "position": e.position} for e in rung.elements]} for rung in self.program.rungs()]
        return {"schema_version": self.schema_version, "project_id": self.project_id, "program": {"program_id": self.program.program_id, "rungs": rungs, "components": components, "connections": [{"source_component": c.source_component, "source_output": c.source_output, "target_component": c.target_component, "target_input": c.target_input, "source_component_instance_id": c.source_component_instance_id, "target_component_instance_id": c.target_component_instance_id} for c in self.program.connections()], "dependencies": [{"source_component": d.source_component, "target_component": d.target_component, "source_component_instance_id": d.source_component_instance_id, "target_component_instance_id": d.target_component_instance_id} for d in self.program.engine.explicit_dependencies()]}, "action_bindings": [{"control_id": b.control_id, "source_component": b.source_component, "source_output": b.source_output, "target_equipment_id": b.target_equipment_id, "action_type": b.action_type.value, "reason": b.reason, "target_equipment_type": b.target_equipment_type, "interlock_id": b.interlock_id, "source_component_instance_id": b.source_component_instance_id} for b in self.action_bindings], "interlocks": [item.to_dict() for item in self.interlocks], "dynamic_control_associations": [item.to_dict() for item in self.dynamic_control_associations], "feedback_bindings": [item.to_dict() for item in self.feedback_bindings]}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ControlConfiguration":
        if not isinstance(data, Mapping):
            raise TypeError("Control configuration data must be a mapping.")
        schema_version = data.get("schema_version", 1)
        if type(schema_version) is not int or schema_version not in (1, 2):
            raise ValueError(f"Unsupported Control configuration schema_version {schema_version}; supported versions are 1 and 2.")
        project_id = str(data["project_id"]).strip()
        program_data = dict(data.get("program") or {})
        program_id = str(program_data.get("program_id", "control"))
        program = LadderProgram(program_id)
        rung_data = tuple(program_data.get("rungs", ()))
        for rung in sorted(rung_data, key=lambda item: (int(item["order"]), str(item["rung_id"]))):
            program.add_rung(str(rung["rung_id"]), order=int(rung["order"]), enabled=bool(rung.get("enabled", True)))
        for item in sorted(program_data.get("components", ()), key=lambda item: (int(item.get("order", 0)), str(item["component_id"]))):
            component_id = str(item["component_id"])
            component_type = str(item["component_type"])
            configuration = dict(item.get("configuration") or {})
            if schema_version == 1:
                component_instance_id = str(uuid5(NAMESPACE_URL, f"gridforge:control:v1:{project_id}:{program_id}:{component_id}"))
            else:
                try:
                    component_instance_id = str(UUID(str(item["component_instance_id"])))
                except (KeyError, TypeError, ValueError, AttributeError) as exc:
                    raise ValueError(f"Persisted Control component {component_id!r} has an invalid component_instance_id.") from exc
            component = create_control_component(
                component_type, component_id, configuration
            )
            rung = next((r for r in rung_data if any(str(e["component_id"]) == component_id for e in r.get("elements", ()))), None)
            if rung is None:
                raise ValueError(f"Persisted Control component {component_id!r} is not placed in a rung.")
            element = next(e for e in rung.get("elements", ()) if str(e["component_id"]) == component_id)
            if schema_version == 2 and str(element.get("component_instance_id", "")) != component_instance_id:
                raise ValueError(f"Ladder reference for {component_id!r} has a mismatched component_instance_id.")
            program.restore_component(component, rung_id=str(rung["rung_id"]), position=int(element["position"]), order=int(item.get("order", 0)), state=component.initial_state(), component_instance_id=component_instance_id)
        for connection in program_data.get("connections", ()):
            connection_data = dict(connection)
            if schema_version == 2 and any(not connection_data.get(key) for key in ("source_component_instance_id", "target_component_instance_id")):
                raise ValueError("Schema v2 Control connection is missing component incarnation identity.")
            if schema_version == 1:
                connection_data["source_component_instance_id"] = program.engine.component_instance_id(connection_data["source_component"])
                connection_data["target_component_instance_id"] = program.engine.component_instance_id(connection_data["target_component"])
            program.engine.connect(**connection_data)
        for dependency in program_data.get("dependencies", ()):
            dependency_data = dict(dependency)
            if schema_version == 2 and any(not dependency_data.get(key) for key in ("source_component_instance_id", "target_component_instance_id")):
                raise ValueError("Schema v2 Control dependency is missing component incarnation identity.")
            if schema_version == 1:
                dependency_data["source_component_instance_id"] = program.engine.component_instance_id(dependency_data["source_component"])
                dependency_data["target_component_instance_id"] = program.engine.component_instance_id(dependency_data["target_component"])
            program.engine.add_dependency(**dependency_data)
        binding_data = tuple(data.get("action_bindings", ()))
        if schema_version == 2 and any(not item.get("source_component_instance_id") for item in binding_data):
            raise ValueError("Schema v2 Control action binding is missing source component incarnation identity.")
        bindings = tuple(ControlActionBinding(control_id=str(item["control_id"]), source_component=str(item["source_component"]), source_output=str(item["source_output"]), target_equipment_id=str(item["target_equipment_id"]), action_type=ControlActionType(item["action_type"]), reason=str(item.get("reason", "Control action")), target_equipment_type=str(item.get("target_equipment_type", "breaker")), interlock_id=item.get("interlock_id"), source_component_instance_id=(program.engine.component_instance_id(str(item["source_component"])) if schema_version == 1 else item.get("source_component_instance_id"))) for item in binding_data)
        interlocks = tuple(InterlockConfiguration.from_dict(item) for item in data.get("interlocks", ()))
        associations = tuple(DynamicControlAssociation.from_dict(item) for item in data.get("dynamic_control_associations", ()))
        feedback_bindings = tuple(ControlFeedbackBinding.from_dict(item) for item in data.get("feedback_bindings", ()))
        return cls(project_id=project_id, program=program, action_bindings=bindings, interlocks=interlocks, dynamic_control_associations=associations, feedback_bindings=feedback_bindings, schema_version=2)

__all__ = ["ControlConfiguration", "InterlockConfiguration", "DynamicControlAssociation", "ControlFeedbackBinding"]