"""Application boundary for the project-owned Control configuration.

Author: Subhendu Mishra

The service is Application-owned for the lifetime of the process. Its active
ControlConfiguration is replaced transactionally when the project changes.
"""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Mapping

from ...control.logic import LadderProgram
from ...control.logic.contacts import NormallyClosedContact, NormallyOpenContact
from ...control.logic.comparators import UndervoltageComparator
from ...control.logic.coils import LogicCoil, LogicResetCoil, LogicSetCoil
from ...control.logic.engine import LogicConnection, LogicDependency
from ...control.logic.gates.and_gate import ANDGate
from ...control.logic.gates.not_gate import NOTGate
from ...control.logic.gates.or_gate import ORGate
from ...control.logic.gates.xor_gate import XORGate
from ...control.logic.interlocks import LogicInterlock
from ...control.logic.latches import LogicLatch, LogicRSLatch, LogicSRLatch
from ...control.logic.timers import LogicTOFTimer, LogicTONTimer, LogicTPTimer
from ...control.action import ControlActionBinding
from ...control.configuration import ControlConfiguration, DynamicControlAssociation, InterlockConfiguration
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


class ControlApplicationService:
    """Canonical Application owner of the active project Control configuration."""

    _FACTORIES = {
        "normally_open_contact": NormallyOpenContact,
        "normally_closed_contact": NormallyClosedContact,
        "and_gate": ANDGate, "or_gate": ORGate, "not_gate": NOTGate, "xor_gate": XORGate,
        "coil": LogicCoil, "set_coil": LogicSetCoil, "reset_coil": LogicResetCoil,
        "timer": LogicTONTimer, "ton_timer": LogicTONTimer, "tof_timer": LogicTOFTimer,
        "tp_timer": LogicTPTimer, "latch": LogicLatch, "sr_latch": LogicSRLatch,
        "rs_latch": LogicRSLatch, "interlock": LogicInterlock,
        "undervoltage_comparator": UndervoltageComparator,
    }

    def __init__(self, configuration: ControlConfiguration) -> None:
        if not isinstance(configuration, ControlConfiguration):
            raise TypeError("configuration must be a ControlConfiguration.")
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
        self._configuration = configuration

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

    def read(self) -> ControlProgramReadModel:
        locations = {
            element.component_id: (rung.rung_id, element.position)
            for rung in self.program.rungs()
            for element in rung.elements
        }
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
            dependencies=self.program.dependencies(),
            action_bindings=bindings,
            interlocks=interlocks,
            dynamic_control_associations=dynamic,
        )

    def _create_component(self, component_id: str, component_type: str, configuration: Mapping[str, Any]):
        normalized_type = str(component_type).strip()
        if normalized_type in {"timer", "ton_timer", "tof_timer", "tp_timer"}:
            mode = str(configuration.get("mode", "ton")).lower()
            timer_factory = {
                "ton": LogicTONTimer,
                "tof": LogicTOFTimer,
                "tp": LogicTPTimer,
            }.get(mode)
            if timer_factory is None:
                raise ValueError(f"Unsupported timer mode: '{mode}'.")
            return timer_factory(component_id, preset=float(configuration.get("preset", 1.0)))
        factory = self._FACTORIES.get(normalized_type)
        if factory is None:
            raise ValueError(f"Unsupported Control component type: '{normalized_type}'.")
        if factory is LogicLatch:
            return factory(component_id)
        if factory is LogicInterlock:
            return factory(component_id, condition_count=int(configuration.get("condition_count", 1)))
        if factory is UndervoltageComparator:
            if "pickup" not in configuration or not str(configuration.get("pickup_unit", "")).strip():
                raise ValueError("undervoltage_comparator requires explicit pickup and pickup_unit configuration.")
            return factory(component_id, pickup=float(configuration["pickup"]), pickup_unit=str(configuration["pickup_unit"]))
        return factory(component_id)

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
    "DynamicControlAssociationReadModel", "ControlProgramReadModel", "ControlApplicationService",
]
