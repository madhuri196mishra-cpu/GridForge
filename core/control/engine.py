"""Control orchestration over the existing deterministic LogicEngine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping

from .action import ControlActionBinding
from .configuration import ControlConfiguration
from .context import ControlExecutionContext
from .decision import ControlActionType, ControlDecision
from .interlock import ControlInterlock
from .logic.engine import LogicEngine, LogicEngineResult
from .fbd import FBD_EXTERNAL_VARIABLE_INPUTS_KEY


_ACTION_PRIORITY = {ControlActionType.TRIP:900, ControlActionType.BLOW:850, ControlActionType.OPEN:800, ControlActionType.STOP:700, ControlActionType.CLOSE:600, ControlActionType.START:550, ControlActionType.TAKE_OUT_OF_SERVICE:500, ControlActionType.RESET:400, ControlActionType.PUT_IN_SERVICE:300}


@dataclass(frozen=True, slots=True)
class ControlEvaluationResult:
    """Immutable result of one Control evaluation cycle."""

    simulation_time: float
    decisions: tuple[ControlDecision, ...] = ()
    blocked_actions: tuple[ControlDecision, ...] = ()
    diagnostics: tuple[str, ...] = ()
    logic_result: LogicEngineResult | None = None
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        simulation_time = float(self.simulation_time)
        if not __import__("math").isfinite(simulation_time):
            raise ValueError("simulation_time must be finite.")

        decisions = tuple(self.decisions)
        blocked_actions = tuple(self.blocked_actions)
        if any(not decision.valid for decision in decisions):
            raise ValueError("decisions must contain only valid ControlDecision instances.")
        if any(decision.valid for decision in blocked_actions):
            raise ValueError("blocked_actions must contain only invalid ControlDecision instances.")

        decision_ids = {decision.control_id for decision in decisions}
        blocked_ids = {decision.control_id for decision in blocked_actions}
        if decision_ids & blocked_ids:
            raise ValueError("A ControlDecision control_id cannot appear in both decisions and blocked_actions.")

        object.__setattr__(self, "simulation_time", simulation_time)
        object.__setattr__(self, "decisions", decisions)
        object.__setattr__(self, "blocked_actions", blocked_actions)
        object.__setattr__(self, "diagnostics", tuple(str(item) for item in self.diagnostics))
        object.__setattr__(self, "metadata", dict(self.metadata))


class ControlEngine:
    """Coordinate logic evaluation, interlocks, and equipment-action intents.

    Control remains intent-only: this class does not mutate Core, access
    Network, execute commands, or touch UI. Project/runtime ownership stays in
    the Application layer; this object only holds the currently committed
    Control runtime binding.
    """

    def __init__(self, logic_engine: LogicEngine | None = None, configuration: ControlConfiguration | None = None) -> None:
        if logic_engine is not None and not isinstance(logic_engine, LogicEngine):
            raise TypeError("logic_engine must be a LogicEngine or None.")
        self._logic_engine = logic_engine
        self._bindings: tuple[ControlActionBinding, ...] = ()
        self._interlocks: dict[str, ControlInterlock] = {}
        self._configuration = None
        self._activation_generation = 0
        self._fbd_retained_values: dict[str, Any] = {}
        self._fbd_retained_document_id: str | None = None
        self._fbd_retained_contracts: dict[str, tuple[str, str, str | None]] = {}
        if configuration is not None:
            self.configure(configuration)

    @property
    def configuration(self) -> ControlConfiguration | None:
        return self._configuration

    @property
    def activation_generation(self) -> int:
        return self._activation_generation

    def configure(self, configuration: ControlConfiguration, *, activation_generation: int | None = None) -> None:
        """Atomically commit a validated configuration and its canonical LogicEngine.

        Candidate bindings/interlocks are built entirely off to the side. The
        current runtime is not changed unless every validation step succeeds.
        """
        if not isinstance(configuration, ControlConfiguration):
            raise TypeError("configuration must be a ControlConfiguration.")
        if activation_generation is not None and int(activation_generation) < 1:
            raise ValueError("activation_generation must be positive when provided.")
        configuration.compile_fbd_runtime()
        configuration.validate()
        logic_engine = configuration.program.engine
        bindings: list[ControlActionBinding] = []
        interlocks: dict[str, ControlInterlock] = {}

        for item in configuration.interlocks:
            interlock = item.runtime()
            if interlock.interlock_id in interlocks and interlocks[interlock.interlock_id] != interlock:
                raise ValueError(f"Interlock '{interlock.interlock_id}' is already bound.")
            interlocks[interlock.interlock_id] = interlock

        for binding in configuration.action_bindings:
            if not isinstance(binding, ControlActionBinding):
                raise TypeError("configuration action_bindings must contain ControlActionBinding values.")
            if binding in bindings:
                continue
            component = logic_engine.get(binding.source_component)
            if binding.source_output not in set(component.output_names):
                raise ValueError(
                    f"Unknown Control output '{binding.source_component}.{binding.source_output}'."
                )
            if binding.interlock_id is not None and binding.interlock_id not in interlocks:
                raise ValueError(f"Unknown Control interlock '{binding.interlock_id}'.")
            bindings.append(binding)

        self._logic_engine = logic_engine
        self._bindings = tuple(bindings)
        self._interlocks = interlocks
        self._configuration = configuration
        self._fbd_retained_values = {}
        self._fbd_retained_document_id, self._fbd_retained_contracts = self._fbd_retained_contract(configuration)
        if activation_generation is not None:
            self._activation_generation = int(activation_generation)

    def deactivate(self) -> None:
        """Clear the committed runtime so a closed project cannot execute it."""
        self._logic_engine = None
        self._bindings = ()
        self._interlocks = {}
        self._configuration = None
        self._activation_generation = 0
        self._fbd_retained_values = {}
        self._fbd_retained_document_id = None
        self._fbd_retained_contracts = {}

    @property
    def logic_engine(self) -> LogicEngine | None:
        return self._logic_engine

    @property
    def bindings(self) -> tuple[ControlActionBinding, ...]:
        return self._bindings

    @staticmethod
    def _fbd_retained_contract(
        configuration: ControlConfiguration,
    ) -> tuple[str | None, dict[str, tuple[str, str, str | None]]]:
        document = configuration.fbd_document
        if document is None:
            return None, {}
        bound_ids = {
            variable_id
            for page in document.pages for node in page.nodes
            for variable_id in (*node.input_bindings.values(), *node.output_bindings.values())
        }
        contracts = {
            variable.variable_id: (
                variable.data_type, variable.scope, variable.scope_owner_id
            )
            for variable in document.variables
            if variable.retain and not variable.constant and variable.variable_id in bound_ids
        }
        return document.document_id, contracts

    def _reconcile_fbd_retained_contract(self) -> None:
        configuration = self._configuration
        if configuration is None:
            self._fbd_retained_values = {}
            self._fbd_retained_document_id = None
            self._fbd_retained_contracts = {}
            return
        document_id, contracts = self._fbd_retained_contract(configuration)
        if document_id != self._fbd_retained_document_id:
            self._fbd_retained_values = {}
        else:
            self._fbd_retained_values = {
                variable_id: value
                for variable_id, value in self._fbd_retained_values.items()
                if self._fbd_retained_contracts.get(variable_id) == contracts.get(variable_id)
            }
        self._fbd_retained_document_id = document_id
        self._fbd_retained_contracts = contracts

    @property
    def fbd_retained_values(self) -> Mapping[str, Any]:
        """Return a detached, contract-reconciled view of FBD RETAIN values."""
        self._reconcile_fbd_retained_contract()
        return dict(self._fbd_retained_values)

    def restore_fbd_retained_values(self, values: Mapping[str, Any]) -> None:
        """Restore validated retained values into the active FBD runtime.

        Project/package identity and durable snapshot provenance are owned by
        Application persistence; this Core boundary validates only the active
        FBD variable contract.
        """
        if not isinstance(values, Mapping):
            raise TypeError("FBD retained values must be a mapping.")
        self._reconcile_fbd_retained_contract()
        configuration = self._configuration
        document = configuration.fbd_document if configuration is not None else None
        if document is None and values:
            raise ValueError("FBD retained values cannot be restored without an active FBD document.")
        variables = {
            item.variable_id: item
            for item in document.variables
        } if document is not None else {}
        restored: dict[str, Any] = {}
        for raw_id, raw_value in values.items():
            variable_id = str(raw_id).strip()
            if variable_id not in self._fbd_retained_contracts:
                raise ValueError(f"FBD retained value references a non-RETAIN or unbound variable: {variable_id!r}.")
            variable = variables[variable_id]
            restored[variable_id] = variable.validate_value(
                raw_value, field_name=f"restored RETAIN value for {variable.name}"
            )
        self._fbd_retained_values = restored

    def bind_interlock(self, interlock: ControlInterlock) -> None:
        """Register a named headless interlock gate."""
        if not isinstance(interlock, ControlInterlock):
            raise TypeError("interlock must be a ControlInterlock.")
        existing = self._interlocks.get(interlock.interlock_id)
        if existing is not None and existing != interlock:
            raise ValueError(f"Interlock '{interlock.interlock_id}' is already bound.")
        self._interlocks[interlock.interlock_id] = interlock

    def bind_action(self, binding: ControlActionBinding) -> None:
        """Register one output-to-action binding and validate its source/interlock."""
        if not isinstance(binding, ControlActionBinding):
            raise TypeError("binding must be a ControlActionBinding.")
        if binding in self._bindings:
            return
        existing = next(
            (item for item in self._bindings if item.control_id == binding.control_id),
            None,
        )
        if existing is not None:
            raise ValueError(
                f"Control action binding ID '{binding.control_id}' is already bound "
                "to a different action."
            )
        if self._logic_engine is None:
            raise RuntimeError("Control runtime is inactive; no LogicEngine is configured.")
        component = self._logic_engine.get(binding.source_component)
        if binding.source_output not in set(component.output_names):
            raise ValueError(
                f"Unknown Control output '{binding.source_component}.{binding.source_output}'."
            )
        if binding.interlock_id is not None and binding.interlock_id not in self._interlocks:
            raise ValueError(f"Unknown Control interlock '{binding.interlock_id}'.")
        self._bindings = (*self._bindings, binding)

    def evaluate(
        self,
        *,
        simulation_time: float | None = None,
        external_inputs: Mapping[str, Mapping[str, Any]] | None = None,
        context: ControlExecutionContext | None = None,
        interlock_inputs: Mapping[str, Any] | None = None,
    ) -> ControlEvaluationResult:
        """Evaluate logic, gate asserted actions, and emit deterministic intents."""
        if self._configuration is None or self._logic_engine is None:
            raise RuntimeError("Control runtime is inactive; no project Control configuration is committed.")
        if context is not None:
            if simulation_time is not None or external_inputs is not None:
                raise ValueError("context cannot be combined with simulation_time or external_inputs.")
        else:
            if simulation_time is None:
                raise ValueError("simulation_time or context is required.")
            context = ControlExecutionContext(simulation_time=simulation_time, external_inputs=external_inputs or {})

        supplied_inputs = dict(context.external_inputs)
        supplied_fbd_variables = supplied_inputs.pop(FBD_EXTERNAL_VARIABLE_INPUTS_KEY, {})
        if not isinstance(supplied_fbd_variables, Mapping):
            raise TypeError("FBD variable inputs must be a mapping of variable_id to value.")
        self._reconcile_fbd_retained_contract()
        fbd_inputs, effective_fbd_values = self._configuration.fbd_external_inputs_with_values(
            supplied_fbd_variables,
            retained_values=self._fbd_retained_values,
        )
        for component_id, values in fbd_inputs.items():
            target = supplied_inputs.setdefault(component_id, {})
            conflicts = set(target) & set(values)
            if conflicts:
                raise ValueError(
                    "FBD variable binding conflicts with explicitly supplied component input(s): "
                    + ", ".join(sorted(conflicts)) + "."
                )
            target.update(values)
        logic_result = self._logic_engine.evaluate(
            time=context.simulation_time, external_inputs=supplied_inputs
        )
        result_metadata = dict(context.metadata)
        fbd_outputs = self._configuration.fbd_variable_outputs(logic_result)
        retained_variables = {
            item.variable_id: item
            for item in (self._configuration.fbd_document.variables if self._configuration.fbd_document is not None else ())
            if item.retain and not item.constant
        }
        next_retained_values = {
            variable_id: value
            for variable_id, value in self._fbd_retained_values.items()
            if variable_id in retained_variables
        }
        for variable_id, value in effective_fbd_values.items():
            if variable_id in retained_variables:
                next_retained_values[variable_id] = value
        for variable_id, value in fbd_outputs.items():
            if variable_id in retained_variables:
                next_retained_values[variable_id] = value
        self._fbd_retained_values = next_retained_values
        result_metadata["fbd_variable_outputs"] = fbd_outputs
        result_metadata["fbd_runtime_diagnostics"] = self._configuration.fbd_runtime_diagnostics
        candidates: list[ControlDecision] = []
        blocked: list[ControlDecision] = []
        diagnostics: list[str] = []
        supplied_interlocks = interlock_inputs

        for binding in self._bindings:
            outputs = logic_result.signals.get(binding.source_component, {})
            if outputs.get(binding.source_output) is not True:
                continue
            decision = binding.decision(simulation_time=context.simulation_time)
            if binding.interlock_id is not None:
                interlock_values: Any
                if not isinstance(supplied_interlocks, Mapping):
                    interlock_values = supplied_interlocks
                else:
                    interlock_values = supplied_interlocks.get(binding.interlock_id, {})
                result = self._interlocks[binding.interlock_id].evaluate(
                    interlock_values,
                    context.simulation_time,
                    timestamp_domain=context.metadata.get("timestamp_domain"),
                )
                if not result.allowed:
                    blocked.append(
                        ControlDecision.blocked(
                            control_id=decision.control_id,
                            action_type=decision.action_type,
                            target_equipment_id=decision.target_equipment_id,
                            reason=decision.reason,
                            simulation_time=context.simulation_time,
                            diagnostic=result.diagnostic,
                        )
                    )
                    diagnostics.append(result.diagnostic)
                    continue
            candidates.append(decision)

        decisions: list[ControlDecision] = []
        winners: dict[str, ControlDecision] = {}
        for decision in sorted(candidates, key=lambda item: (-_ACTION_PRIORITY[item.action_type], item.control_id, item.triggered_by or "")):
            current = winners.get(decision.target_equipment_id)
            if current is None:
                winners[decision.target_equipment_id] = decision
                decisions.append(decision)
                continue
            blocked.append(ControlDecision.blocked(
                control_id=decision.control_id,
                action_type=decision.action_type,
                target_equipment_id=decision.target_equipment_id,
                reason=decision.reason,
                simulation_time=context.simulation_time,
                diagnostic=f"Action conflicts with {current.control_id}; {current.action_type.value} has higher priority.",
            ))
            diagnostics.append(f"{decision.target_equipment_id}: {decision.action_type.value} blocked by {current.action_type.value} from {current.control_id}.")

        return ControlEvaluationResult(
            simulation_time=context.simulation_time,
            decisions=tuple(decisions),
            blocked_actions=tuple(blocked),
            diagnostics=tuple(diagnostics),
            logic_result=logic_result,
            metadata=result_metadata,
        )


__all__ = ["ControlEngine", "ControlEvaluationResult"]
