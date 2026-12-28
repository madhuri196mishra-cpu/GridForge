# ============================================================
# File: ui/controllers/study_case_controller.py
# GridForge V2 — Study Case Interaction Boundary
# Author: Subhendu Mishra
# ============================================================

"""UI interaction boundary for creating and running Application-owned Study Cases."""

from __future__ import annotations

from collections.abc import Callable, Iterable
import json
import math
from uuid import UUID
from threading import RLock
from typing import Any

from core.analysis.power_flow_configuration import PowerFlowStudyConfiguration
from core.analysis.short_circuit_configuration import ShortCircuitStudyConfiguration
from core.analysis.transient_stability import TransientStabilityStudyConfiguration
from core.application.protection_study import (
    ProtectionCoordinationPairConfiguration,
    ProtectionFaultScenario,
    ProtectionStudyConfiguration,
)
from core.solver.short_circuit.fault_types import FaultType
from core.solver.short_circuit.phase_domain_solver import PhaseDomainFaultConnection


class StudyCaseController:
    """Translate Study Case UI intent into the Application study boundary."""

    def __init__(self, *, application: Any, error_handler: Callable[[BaseException], object] | None = None) -> None:
        if application is None:
            raise ValueError("application is required.")
        if not callable(getattr(application, "study_case", None)):
            raise TypeError("application must expose study_case().")
        if not callable(getattr(application, "submit_study_case", None)):
            raise TypeError("application must expose submit_study_case().")
        self._application = application
        self._error_handler = error_handler
        self._active_scopes: dict[UUID, tuple[str, int, object]] = {}
        self._scope_lock = RLock()

    def read_phase_domain_conductor_nodes(self) -> tuple[Any, ...]:
        """Return the active project's immutable physical-conductor node catalog."""
        reader = getattr(self._application, "read_phase_domain_conductor_graph", None)
        if not callable(reader):
            raise RuntimeError("Application phase-domain conductor graph read service is unavailable.")
        graph = reader()
        return tuple(getattr(graph, "nodes", ()) or ())

    def read_protection_authoring_catalog(self) -> tuple[tuple[Any, ...], tuple[Any, ...]]:
        """Return detached Protection function and measurement-binding choices from Application."""
        read_functions = getattr(self._application, "read_protection_function_configurations", None)
        read_bindings = getattr(self._application, "read_protection_measurement_bindings", None)
        if not callable(read_functions) or not callable(read_bindings):
            raise RuntimeError("Application Protection authoring read models are unavailable.")
        return tuple(read_functions()), tuple(read_bindings())

    def read_study_case(self, study_id: UUID) -> object:
        """Return the canonical Application-owned Study Case definition for Inspector editing."""
        if not isinstance(study_id, UUID):
            try:
                study_id = UUID(str(study_id))
            except (TypeError, ValueError) as exc:
                raise ValueError("Selected Study Case identity is invalid.") from exc
        return self._application.study_case(study_id)

    def update_study_case(self, study_id: UUID, *args: Any, **kwargs: Any) -> object | None:
        """Rebuild and validate the selected typed configuration before Application update."""
        if not isinstance(study_id, UUID):
            try:
                study_id = UUID(str(study_id))
            except (TypeError, ValueError) as exc:
                return self._handle_error(ValueError("Selected Study Case identity is invalid."), cause=exc)
        with self._scope_lock:
            if study_id in self._active_scopes:
                return self._handle_error(RuntimeError("A running Study Case cannot be edited."))
        try:
            current = self._application.study_case(study_id)
            current_configuration = getattr(current, "configuration", {})
            current_typed = current_configuration.get("configuration") if hasattr(current_configuration, "get") else None
            if getattr(current, "study_type", "") == "short_circuit" and any((
                getattr(current_typed, "phase_domain_case", None) is not None,
                bool(getattr(current_typed, "phase_domain_sources", ())),
                bool(getattr(current_typed, "phase_domain_faults", ())),
            )):
                raise ValueError("This phase-domain Short-Circuit configuration contains fields not exposed by the current editor; edit is blocked to prevent data loss.")
            if getattr(current, "study_type", "") == "protection":
                if any((
                    getattr(current_typed, "event_id", None) is not None,
                    str(getattr(current_typed, "event_type", "STUDY")) != "STUDY",
                    getattr(current_typed, "scenario_id", None) is not None,
                    bool(getattr(current_typed, "supervision", {})),
                    bool(getattr(current_typed, "metadata", {})),
                )):
                    raise ValueError("This Protection Study has event/supervision metadata not exposed by the current editor; edit is blocked to prevent data loss.")
                protection_scenarios = tuple(getattr(current_typed, "fault_scenarios", ()) or ())
                scenario_bases = {
                    float(getattr(getattr(scenario, "configuration", None), "base_mva", 100.0) or 100.0)
                    for scenario in protection_scenarios
                }
                if len(scenario_bases) > 1:
                    raise ValueError("Protection scenarios use different system bases; the current shared-base editor cannot safely re-author them.")
                for scenario in protection_scenarios:
                    scenario_configuration = getattr(scenario, "configuration", None)
                    if any((
                        bool(getattr(scenario, "coordination_timing_envelopes", ())),
                        bool(getattr(scenario, "transient_current_traces", ())),
                        bool(getattr(scenario, "transient_dynamic_evidence", ())),
                        getattr(scenario_configuration, "phase_domain_case", None) is not None,
                        bool(getattr(scenario_configuration, "phase_domain_sources", ())),
                        bool(getattr(scenario_configuration, "phase_domain_faults", ())),
                    )):
                        raise ValueError("This Protection Study contains advanced scenario evidence not exposed by the current editor; edit is blocked to prevent data loss.")
            if "study_id" in kwargs:
                raise ValueError("Study Case identity is supplied by the edit operation.")
            updated = self.create_study_case(*args, **kwargs, study_id=study_id, existing_case=current)
            if updated is None:
                return None
            if getattr(updated, "study_id", None) != current.study_id:
                raise RuntimeError("Application changed the Study Case identity during re-authoring.")
            return updated
        except Exception as exc:
            return self._handle_error(exc)

    def run_study(self, study_id: UUID) -> object | None:
        """Run the selected structured Study Case through Application only."""
        if not isinstance(study_id, UUID):
            try:
                study_id = UUID(str(study_id))
            except (TypeError, ValueError) as exc:
                return self._handle_error(ValueError("Selected Study Case identity is invalid."), cause=exc)
        run_token = object()
        try:
            case = self._application.study_case(study_id)
            scope = (case.project_id, case.activation_generation, run_token)
            with self._scope_lock:
                if study_id in self._active_scopes:
                    raise RuntimeError("This Study Case already has an active execution.")
                self._active_scopes[study_id] = scope
            try:
                future = self._application.submit_study_case(study_id)
            except Exception:
                with self._scope_lock:
                    if self._active_scopes.get(study_id) == scope:
                        self._active_scopes.pop(study_id, None)
                raise

            def _release_scope(_completed: object) -> None:
                with self._scope_lock:
                    if self._active_scopes.get(study_id) == scope:
                        self._active_scopes.pop(study_id, None)

            future.add_done_callback(_release_scope)
            return future
        except Exception as exc:
            return self._handle_error(exc)

    def run_draft_study(self, study_id: UUID) -> object | None:
        """Run Power Flow/Short-Circuit on the active SLD document's detached draft snapshot."""
        if not isinstance(study_id, UUID):
            try:
                study_id = UUID(str(study_id))
            except (TypeError, ValueError) as exc:
                return self._handle_error(ValueError("Selected Study Case identity is invalid."), cause=exc)
        run_token = object()
        try:
            case = self._application.study_case(study_id)
            if case.study_type not in {"power_flow", "short_circuit"}:
                raise ValueError("Draft studies support Power Flow and Short-Circuit only.")
            submit = getattr(self._application, "submit_draft_study_case", None)
            if not callable(submit):
                raise RuntimeError("Application draft-study execution is not configured.")
            scope = (case.project_id, case.activation_generation, run_token)
            with self._scope_lock:
                if study_id in self._active_scopes:
                    raise RuntimeError("This Study Case already has an active execution.")
                self._active_scopes[study_id] = scope
            try:
                future = submit(study_id)
            except Exception:
                with self._scope_lock:
                    if self._active_scopes.get(study_id) == scope:
                        self._active_scopes.pop(study_id, None)
                raise

            def _release_scope(_completed: object) -> None:
                with self._scope_lock:
                    if self._active_scopes.get(study_id) == scope:
                        self._active_scopes.pop(study_id, None)

            future.add_done_callback(_release_scope)
            return future
        except Exception as exc:
            return self._handle_error(exc)

    def cancel_study(self, study_id: UUID) -> bool:
        """Cancel using the exact project activation captured at submission."""
        with self._scope_lock:
            scope = self._active_scopes.get(study_id)
        if scope is None:
            return False
        project_id, activation_generation, _run_token = scope
        try:
            return bool(self._application.cancel_study(
                study_id, project_id=project_id,
                activation_generation=activation_generation,
            ))
        except Exception as exc:
            self._handle_error(exc)
            return False

    def handle_async_error(self, error: BaseException) -> None:
        """Surface worker failures from the panel's Qt-thread Future poll."""
        if self._error_handler is not None:
            self._error_handler(error)

    def export_study_comparison(
        self, left_source: str, left_record_id: UUID | str,
        right_source: str, right_record_id: UUID | str,
    ) -> str:
        """Request a live/archive Study comparison export through Application."""
        try:
            left_id = left_record_id if isinstance(left_record_id, UUID) else UUID(str(left_record_id))
            right_id = right_record_id if isinstance(right_record_id, UUID) else UUID(str(right_record_id))
        except (TypeError, ValueError) as exc:
            return self._handle_error(ValueError("Selected Study execution identity is invalid."), cause=exc)
        if (
            not isinstance(left_source, str) or left_source not in {"live", "archive"}
            or not isinstance(right_source, str) or right_source not in {"live", "archive"}
        ):
            return self._handle_error(ValueError("Selected Study execution source is invalid."))
        try:
            export = getattr(self._application, "export_study_comparison", None)
            if not callable(export):
                raise RuntimeError("Application unified Study comparison export is unavailable.")
            payload = export(left_source, left_id, right_source, right_id)
            if not isinstance(payload, str) or not payload:
                raise RuntimeError("Application returned an empty Study comparison export.")
            return payload
        except Exception as exc:
            return self._handle_error(exc)

    def export_study_result(self, study_id: UUID | str) -> str:
        """Request a lossless typed export of the selected current Study Result."""
        try:
            identity = study_id if isinstance(study_id, UUID) else UUID(str(study_id))
            export = getattr(self._application, "export_study_result", None)
            if not callable(export):
                raise RuntimeError("Application typed Study Result export is unavailable.")
            payload = export(identity)
            if not isinstance(payload, str) or not payload:
                raise RuntimeError("Application returned an empty Study Result export.")
            return payload
        except Exception as exc:
            return self._handle_error(exc)

    def export_contingency_result(self, study_id: UUID | str) -> str:
        """Request one current contingency result export through Application."""
        try:
            identity = study_id if isinstance(study_id, UUID) else UUID(str(study_id))
            export = getattr(self._application, "export_contingency_study_result", None)
            if not callable(export):
                raise RuntimeError("Application contingency result export is unavailable.")
            payload = export(identity)
            if not isinstance(payload, str) or not payload:
                raise RuntimeError("Application returned an empty contingency result export.")
            return payload
        except Exception as exc:
            return self._handle_error(exc)

    def available_bus_ids(self) -> tuple[str, ...]:
        """Return canonical Bus identities from the Application read model."""
        read_network = getattr(self._application, "read_network", None)
        if not callable(read_network):
            raise TypeError("application must expose read_network().")
        snapshot = read_network()
        return tuple(sorted(
            str(element.object_id)
            for element in getattr(snapshot, "elements", ())
            if str(getattr(element, "element_type", "")).strip().lower() == "bus"
            and str(getattr(element, "object_id", "")).strip()
        ))

    @staticmethod
    def _positive_finite(value: object, label: str) -> float:
        try:
            parsed = float(str(value).strip())
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{label} must be entered as a number.") from exc
        if not math.isfinite(parsed) or parsed <= 0.0:
            raise ValueError(f"{label} must be finite and greater than zero.")
        return parsed

    def create_study_case(
        self,
        study_type: str,
        display_name: str,
        slack_bus_id: str,
        pv_bus_ids: Iterable[str],
        base_mva_text: str,
        fault_bus_id: str,
        fault_type: str,
        fault_resistance_text: str,
        fault_reactance_text: str,
        end_time_text: str,
        dt_text: str,
        contingency_elements_text: str = "",
        contingency_type: str = "N-1",
        voltage_min_text: str = "0.95",
        voltage_max_text: str = "1.05",
        thermal_limit_text: str = "100.0",
        contingency_element_types_text: str = "",
        transient_events_text: str = "[]",
        protection_evaluation_time_text: str = "0.0",
        protection_timestep_text: str = "",
        protection_scenario_id_text: str = "",
        protection_scenario_rows: Iterable[tuple[str, str, str, str, str]] = (),
        protection_coordination_rows: Iterable[tuple[str, str, str, str, str, str, str]] = (),
        *,
        phase_domain_fault_rows: Iterable[tuple[str, str, str, str, str]] = (),
        study_id: UUID | None = None,
        existing_case: object | None = None,
    ) -> object | None:
        """Validate typed configuration and create or re-author through Application."""
        try:
            study_type = str(study_type).strip().lower()
            bus_ids = self.available_bus_ids()
            if not bus_ids:
                raise ValueError("The active network has no Bus objects.")
            bus_set = set(bus_ids)
            existing_configuration = getattr(existing_case, "configuration", {})
            existing_typed = (
                existing_configuration.get("configuration")
                if isinstance(existing_configuration, dict) or hasattr(existing_configuration, "get")
                else None
            )
            def power_flow_configuration(bus_types: dict[str, str], base_mva: float, template: object | None = None) -> PowerFlowStudyConfiguration:
                return PowerFlowStudyConfiguration.from_mapping(
                    bus_types,
                    base_mva=base_mva,
                    tolerance=getattr(template, "tolerance", 1e-8),
                    max_iterations=getattr(template, "max_iterations", 50),
                    voltage_bases_kv={key: value for key, value in dict(getattr(template, "voltage_bases_kv", {}) or {}).items() if key in bus_types},
                    numerical_options=getattr(template, "numerical_options", None),
                )
            if study_type == "protection":
                evaluation_time = self._nonnegative_finite(
                    protection_evaluation_time_text, "Protection evaluation time"
                )
                timestep = (
                    self._nonnegative_finite(protection_timestep_text, "Protection evaluation time step")
                    if str(protection_timestep_text).strip() else None
                )
                scenario_id = str(protection_scenario_id_text).strip()
                scenarios: tuple[ProtectionFaultScenario, ...] = ()
                existing_scenarios = {
                    str(getattr(item, "scenario_id", "")): item
                    for item in tuple(getattr(existing_typed, "fault_scenarios", ()) or ())
                }
                scenario_rows = tuple(protection_scenario_rows)
                if scenario_rows and scenario_id:
                    raise ValueError("Add the current fault scenario to the scenario list before creating the Study Case.")
                for row in scenario_rows:
                    if not isinstance(row, (tuple, list)) or len(row) != 5:
                        raise TypeError("Each Protection fault scenario row must contain ID, Bus, fault type, resistance and reactance.")
                    row_id, row_bus, row_type, row_r_text, row_x_text = row
                    row_id = str(row_id).strip()
                    row_bus = str(row_bus).strip()
                    if not row_id or row_bus not in bus_set:
                        raise ValueError("Each Protection scenario requires a unique ID and a valid active-network Bus.")
                    try:
                        row_r, row_x = float(str(row_r_text).strip()), float(str(row_x_text).strip())
                    except (TypeError, ValueError) as exc:
                        raise ValueError(f"Protection scenario {row_id!r} impedance must be numeric.") from exc
                    if not math.isfinite(row_r) or not math.isfinite(row_x) or row_r < 0.0:
                        raise ValueError(f"Protection scenario {row_id!r} impedance must be finite with non-negative resistance.")
                    existing_scenario = existing_scenarios.get(row_id)
                    existing_fault = getattr(existing_scenario, "configuration", None)
                    scenarios += (ProtectionFaultScenario(
                        scenario_id=row_id,
                        configuration=ShortCircuitStudyConfiguration(
                            fault_type=FaultType.from_value(row_type),
                            fault_bus_id=row_bus,
                            fault_impedance=complex(row_r, row_x),
                            base_mva=self._positive_finite(base_mva_text, "Protection scenario system base MVA"),
                            element_ids=getattr(existing_fault, "element_ids", ()),
                            metadata=getattr(existing_fault, "metadata", {}),
                        ),
                    ),)
                coordination_pairs: tuple[ProtectionCoordinationPairConfiguration, ...] = ()
                for row in tuple(protection_coordination_rows):
                    if not isinstance(row, (tuple, list)) or len(row) != 7:
                        raise TypeError("Each Protection coordination row must contain downstream function/binding, upstream function/binding, nominal and optional maximum clearing time, and CTI.")
                    down_id, down_binding, up_id, up_binding, clearing_text, cti_text, maximum_clearing_text = row
                    coordination_pairs += (ProtectionCoordinationPairConfiguration(
                        downstream_element_id=str(down_id).strip(),
                        upstream_element_id=str(up_id).strip(),
                        downstream_binding_id=str(down_binding).strip(),
                        upstream_binding_id=str(up_binding).strip(),
                        downstream_breaker_clearing_time_s=self._nonnegative_finite(clearing_text, "Downstream breaker clearing time"),
                        required_cti_s=self._nonnegative_finite(cti_text, "Required CTI"),
                        downstream_breaker_clearing_time_max_s=(
                            self._nonnegative_finite(maximum_clearing_text, "Maximum downstream breaker clearing time")
                            if str(maximum_clearing_text).strip() else None
                        ),
                    ),)
                if scenario_id:
                    fault_bus = str(fault_bus_id).strip()
                    if fault_bus not in bus_set:
                        raise ValueError("Select a valid Bus for the Protection fault scenario.")
                    try:
                        resistance = float(str(fault_resistance_text).strip())
                        reactance = float(str(fault_reactance_text).strip())
                    except (TypeError, ValueError) as exc:
                        raise ValueError("Protection fault resistance and reactance must be numeric.") from exc
                    if not math.isfinite(resistance) or not math.isfinite(reactance) or resistance < 0.0:
                        raise ValueError("Protection fault impedance must be finite with non-negative resistance.")
                    short_circuit = ShortCircuitStudyConfiguration(
                        fault_type=FaultType.from_value(fault_type),
                        fault_bus_id=fault_bus,
                        fault_impedance=complex(resistance, reactance),
                        base_mva=self._positive_finite(base_mva_text, "Protection scenario system base MVA"),
                    )
                    scenarios = (ProtectionFaultScenario(scenario_id=scenario_id, configuration=short_circuit),)
                return self.create_protection_study_case(
                    display_name=display_name,
                    evaluation_time=evaluation_time,
                    timestep=timestep,
                    fault_scenarios=scenarios,
                    coordination_pairs=coordination_pairs,
                    study_id=study_id,
                )
            if study_type == "power_flow":
                slack_id, pv_ids = self._operating_point(bus_set, slack_bus_id, pv_bus_ids)
                configuration = power_flow_configuration(
                    {bus_id: "SLACK" if bus_id == slack_id else "PV" if bus_id in pv_ids else "PQ" for bus_id in bus_ids},
                    self._positive_finite(base_mva_text, "System base MVA"),
                    existing_typed if isinstance(existing_typed, PowerFlowStudyConfiguration) else None,
                )
            elif study_type == "short_circuit":
                fault_bus = str(fault_bus_id).strip()
                if fault_bus not in bus_set:
                    raise ValueError("Select a valid fault Bus from the active network.")
                try:
                    resistance = float(str(fault_resistance_text).strip())
                    reactance = float(str(fault_reactance_text).strip())
                except (TypeError, ValueError) as exc:
                    raise ValueError("Fault resistance and reactance must be numbers.") from exc
                if not math.isfinite(resistance) or not math.isfinite(reactance):
                    raise ValueError("Fault resistance and reactance must be finite.")
                if resistance < 0.0:
                    raise ValueError("Fault resistance cannot be negative.")
                phase_domain_rows = tuple(phase_domain_fault_rows)
                phase_domain_nodes = (
                    {str(getattr(node, "node_id", "")) for node in self.read_phase_domain_conductor_nodes()}
                    if phase_domain_rows else set()
                )
                phase_domain_faults: list[PhaseDomainFaultConnection] = []
                seen_fault_connection_ids: set[str] = set()
                for row in phase_domain_rows:
                    if not isinstance(row, (tuple, list)) or len(row) != 5:
                        raise TypeError("Each phase-domain fault leg must contain connection ID, from node, to node, resistance and reactance.")
                    connection_id, from_node_id, to_node_id, resistance_text, reactance_text = row
                    connection_id = str(connection_id).strip()
                    from_node_id = str(from_node_id).strip()
                    to_node_id = str(to_node_id).strip()
                    if not connection_id or connection_id in seen_fault_connection_ids:
                        raise ValueError("Phase-domain fault connection IDs must be non-empty and unique.")
                    seen_fault_connection_ids.add(connection_id)
                    if from_node_id not in phase_domain_nodes or to_node_id not in phase_domain_nodes:
                        raise ValueError(f"Phase-domain fault connection {connection_id!r} references a node outside the active project's conductor graph.")
                    try:
                        fault_resistance = float(str(resistance_text).strip())
                        fault_reactance = float(str(reactance_text).strip())
                    except (TypeError, ValueError) as exc:
                        raise ValueError(f"Phase-domain fault connection {connection_id!r} impedance must be numeric.") from exc
                    if not math.isfinite(fault_resistance) or not math.isfinite(fault_reactance) or fault_resistance < 0.0:
                        raise ValueError(f"Phase-domain fault connection {connection_id!r} impedance must be finite with non-negative resistance.")
                    phase_domain_faults.append(PhaseDomainFaultConnection(
                        connection_id=connection_id,
                        from_node_id=from_node_id,
                        to_node_id=to_node_id,
                        impedance_ohm=complex(fault_resistance, fault_reactance),
                    ))
                # Reactance is signed; negative values represent capacitive fault impedance.
                configuration = ShortCircuitStudyConfiguration(
                    fault_type=FaultType.from_value(fault_type),
                    fault_bus_id=fault_bus,
                    fault_impedance=complex(resistance, reactance),
                    base_mva=self._positive_finite(base_mva_text, "System base MVA"),
                    phase_domain_faults=tuple(phase_domain_faults),
                    element_ids=getattr(existing_typed, "element_ids", ()),
                    metadata=getattr(existing_typed, "metadata", {}),
                )
            elif study_type == "transient_stability":
                slack_id, pv_ids = self._operating_point(bus_set, slack_bus_id, pv_bus_ids)
                initial_pf_template = getattr(existing_typed, "power_flow_configuration", None)
                initial_pf = power_flow_configuration(
                    {bus_id: "SLACK" if bus_id == slack_id else "PV" if bus_id in pv_ids else "PQ" for bus_id in bus_ids},
                    self._positive_finite(base_mva_text, "Initial Power Flow system base MVA"),
                    initial_pf_template,
                )
                try:
                    end_time = float(str(end_time_text).strip())
                    dt = float(str(dt_text).strip())
                except (TypeError, ValueError) as exc:
                    raise ValueError("Transient end time and time step must be numbers.") from exc
                if not math.isfinite(end_time) or end_time <= 0.0:
                    raise ValueError("Transient end time must be finite and greater than zero.")
                if not math.isfinite(dt) or dt <= 0.0 or dt > end_time:
                    raise ValueError("Transient time step must be finite, positive, and no greater than end time.")
                try:
                    raw_events = json.loads(str(transient_events_text or "[]"))
                except (TypeError, ValueError) as exc:
                    raise ValueError("Transient event scenario must be valid JSON.") from exc
                if not isinstance(raw_events, list):
                    raise ValueError("Transient event scenario must be a JSON array.")
                events = []
                event_ids = set()
                supported_events = {"breaker_open", "breaker_close", "equipment_state", "fault_apply", "fault_clear"}
                for index, raw_event in enumerate(raw_events):
                    if not isinstance(raw_event, dict):
                        raise ValueError(f"Transient event {index + 1} must be a JSON object.")
                    event_id = str(raw_event.get("event_id", "")).strip()
                    kind = str(raw_event.get("type", "")).strip().lower()
                    if not event_id or event_id in event_ids:
                        raise ValueError(f"Transient event {index + 1} requires a unique event_id.")
                    event_ids.add(event_id)
                    if kind not in supported_events:
                        raise ValueError(f"Unsupported transient event type {kind!r}.")
                    raw_time = raw_event.get("time")
                    if isinstance(raw_time, bool):
                        raise ValueError(f"Transient event {event_id!r} requires a numeric time.")
                    try:
                        event_time = float(raw_time)
                    except (TypeError, ValueError, OverflowError) as exc:
                        raise ValueError(f"Transient event {event_id!r} requires a numeric time.") from exc
                    if not math.isfinite(event_time) or not 0.0 <= event_time <= end_time:
                        raise ValueError(f"Transient event {event_id!r} time must be within [0, {end_time}] seconds.")
                    priority = raw_event.get("priority", 0)
                    if isinstance(priority, bool) or not isinstance(priority, int):
                        raise ValueError(f"Transient event {event_id!r} priority must be an integer.")
                    normalized = dict(raw_event)
                    normalized.update({"event_id": event_id, "type": kind, "time": event_time, "priority": priority})
                    if kind in {"breaker_open", "breaker_close"}:
                        breaker_id = normalized.get("breaker_id")
                        affected = normalized.get("affected_equipment_ids")
                        if not isinstance(breaker_id, str) or not breaker_id.strip():
                            raise ValueError(f"Transient event {event_id!r} requires breaker_id.")
                        if not isinstance(affected, list) or not affected or any(not isinstance(x, str) or not x.strip() for x in affected):
                            raise ValueError(f"Transient event {event_id!r} requires non-empty affected_equipment_ids.")
                        normalized["breaker_id"] = breaker_id.strip()
                        normalized_ids = tuple(x.strip() for x in affected)
                        if len(normalized_ids) != len(set(normalized_ids)):
                            raise ValueError(f"Transient event {event_id!r} has duplicate affected equipment IDs.")
                        normalized["affected_equipment_ids"] = normalized_ids
                    elif kind == "equipment_state":
                        equipment_id = normalized.get("equipment_id")
                        if not isinstance(equipment_id, str) or not equipment_id.strip():
                            raise ValueError(f"Transient event {event_id!r} requires equipment_id.")
                        normalized["equipment_id"] = equipment_id.strip()
                        if type(normalized.get("conducting")) is not bool:
                            raise ValueError(f"Transient event {event_id!r} requires boolean conducting.")
                    elif kind == "fault_apply":
                        bus_id = normalized.get("bus_id")
                        if not isinstance(bus_id, str) or not bus_id.strip() or bus_id.strip() not in bus_set:
                            raise ValueError(f"Transient fault event {event_id!r} references an unknown Bus.")
                        normalized["bus_id"] = bus_id.strip()
                        FaultType.from_value(normalized.get("fault_type"))
                        impedance = normalized.get("impedance", 0.0)
                        if isinstance(impedance, bool) or not isinstance(impedance, (int, float)):
                            raise ValueError(f"Transient event {event_id!r} impedance must be finite and non-negative.")
                        impedance = float(impedance)
                        if not math.isfinite(impedance) or impedance < 0.0:
                            raise ValueError(f"Transient event {event_id!r} impedance must be finite and non-negative.")
                        normalized["impedance"] = impedance
                    events.append(normalized)
                configuration = TransientStabilityStudyConfiguration(
                    start_time=0.0, end_time=end_time, dt=dt,
                    power_flow_configuration=initial_pf,
                    metadata={**dict(getattr(existing_typed, "metadata", {}) or {}), "events": tuple(events)},
                    event_scenario=getattr(existing_typed, "event_scenario", None) or TransientStabilityStudyConfiguration().event_scenario,
                    thermal_environment=getattr(existing_typed, "thermal_environment", None),
                )
            elif study_type == "contingency":
                slack_id, pv_ids = self._operating_point(bus_set, slack_bus_id, pv_bus_ids)
                configuration = power_flow_configuration(
                    {bus_id: "SLACK" if bus_id == slack_id else "PV" if bus_id in pv_ids else "PQ" for bus_id in bus_ids},
                    self._positive_finite(base_mva_text, "Contingency Power Flow system base MVA"),
                    existing_typed if isinstance(existing_typed, PowerFlowStudyConfiguration) else None,
                )
                normalized_order = str(contingency_type).strip().upper().replace(" ", "")
                if not normalized_order.startswith("N-") or not normalized_order[2:].isdigit() or int(normalized_order[2:]) < 1:
                    raise ValueError("Contingency order must be N-1 or a positive N-k value.")
                elements = tuple(item.strip() for item in str(contingency_elements_text).split(",") if item.strip())
                if len(elements) != len(set(elements)):
                    raise ValueError("Duplicate contingency element IDs are not permitted.")
                read_network = getattr(self._application, "read_network", None)
                if not callable(read_network):
                    raise TypeError("Application must expose read_network() to validate contingency candidates.")
                network_snapshot = read_network()
                network_elements = tuple(getattr(network_snapshot, "elements", ()))
                def canonical_candidate_type(item: object) -> str:
                    attributes = getattr(item, "attributes", {})
                    value = str(attributes.get("canonical_equipment_type", "")).strip().lower()
                    if not value:
                        raise ValueError("Contingency candidate validation requires canonical_equipment_type from Application.")
                    return value

                available_types = {canonical_candidate_type(item) for item in network_elements}
                element_types = tuple(
                    item.strip().lower()
                    for item in str(contingency_element_types_text).split(",")
                    if item.strip()
                )
                if len(element_types) != len(set(element_types)):
                    raise ValueError("Duplicate contingency element types are not permitted.")
                unknown_types = tuple(item for item in element_types if item not in available_types)
                if unknown_types:
                    raise ValueError("Unsupported contingency element type(s): " + ", ".join(unknown_types))
                eligible_elements = tuple(
                    item for item in network_elements
                    if bool(getattr(item, "attributes", {}).get("in_service", True))
                    and (
                        not element_types
                        or canonical_candidate_type(item) in element_types
                    )
                )
                available_ids = {
                    str(getattr(item, "object_id", "")).strip()
                    for item in eligible_elements
                    if str(getattr(item, "object_id", "")).strip()
                }
                unknown = tuple(item for item in elements if item not in available_ids)
                if unknown:
                    raise ValueError(
                        "Contingency outage element IDs must identify in-service equipment in the active project: "
                        + ", ".join(unknown)
                    )
                candidate_count = len(elements) if elements else len(available_ids)
                contingency_order = int(normalized_order[2:])
                if candidate_count < contingency_order:
                    raise ValueError(
                        f"{normalized_order} requires at least {contingency_order} eligible in-service outage candidates; "
                        f"only {candidate_count} are available."
                    )
                try:
                    voltage_min = float(str(voltage_min_text).strip())
                    voltage_max = float(str(voltage_max_text).strip())
                    thermal_limit = float(str(thermal_limit_text).strip())
                except (TypeError, ValueError) as exc:
                    raise ValueError("Contingency voltage and thermal limits must be numeric.") from exc
                if not all(math.isfinite(value) for value in (voltage_min, voltage_max, thermal_limit)):
                    raise ValueError("Contingency voltage and thermal limits must be finite.")
                if voltage_min < 0.0 or voltage_max <= voltage_min or thermal_limit < 0.0:
                    raise ValueError("Contingency limits require 0 <= Vmin < Vmax and thermal limit >= 0.")
            else:
                raise ValueError(f"Unsupported Study Case type: {study_type!r}.")
            create = getattr(self._application, "create_study_case", None)
            if not callable(create):
                raise TypeError("Application must expose create_study_case().")
            study_configuration = {"configuration": configuration}
            if study_type == "contingency":
                study_configuration.update({
                    "elements": elements or None,
                    "element_types": element_types or None,
                    "contingency_type": normalized_order,
                    "voltage_min": voltage_min,
                    "voltage_max": voltage_max,
                    "thermal_limit": thermal_limit,
                })
            if study_id is not None:
                update = getattr(self._application, "update_study_case", None)
                if not callable(update):
                    raise RuntimeError("Application Study Case update service is unavailable.")
                return update(
                    study_id,
                    study_type=study_type,
                    configuration=study_configuration,
                    display_name=str(display_name).strip(),
                )
            return create(
                study_type=study_type,
                configuration=study_configuration,
                display_name=str(display_name).strip(),
            )
        except Exception as exc:
            return self._handle_error(exc)

    @staticmethod
    def _nonnegative_finite(value: object, label: str) -> float:
        try:
            parsed = float(str(value).strip())
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{label} must be entered as a number.") from exc
        if not math.isfinite(parsed) or parsed < 0.0:
            raise ValueError(f"{label} must be finite and non-negative.")
        return parsed

    def create_protection_study_case(
        self,
        *,
        display_name: str = "",
        evaluation_time: object = 0.0,
        timestep: object | None = None,
        fault_scenarios: Iterable[ProtectionFaultScenario] = (),
        coordination_pairs: Iterable[ProtectionCoordinationPairConfiguration] = (),
        study_id: UUID | None = None,
    ) -> object:
        """Register a non-operating Protection Study Case through Application authority."""
        evaluation = self._nonnegative_finite(evaluation_time, "Protection evaluation time")
        step = None if timestep is None or not str(timestep).strip() else self._nonnegative_finite(
            timestep, "Protection evaluation time step"
        )
        scenarios = tuple(fault_scenarios)
        pairs = tuple(coordination_pairs)
        if any(not isinstance(item, ProtectionFaultScenario) for item in scenarios):
            raise TypeError("Protection fault scenarios must use ProtectionFaultScenario contracts.")
        if any(not isinstance(item, ProtectionCoordinationPairConfiguration) for item in pairs):
            raise TypeError("Protection coordination pairs must use typed coordination contracts.")
        if len({item.scenario_id for item in scenarios}) != len(scenarios):
            raise ValueError("Protection fault scenario IDs must be unique.")
        if pairs and not scenarios:
            raise ValueError("Protection coordination pairs require at least one explicit fault scenario.")
        bus_ids = set(self.available_bus_ids())
        if scenarios and any(item.configuration.fault_bus_id not in bus_ids for item in scenarios):
            raise ValueError("Every Protection fault scenario must reference a Bus in the active network.")
        build = getattr(self._application, "build_protection_study_configuration", None)
        create = getattr(self._application, "create_study_case", None)
        if not callable(build) or not callable(create):
            raise RuntimeError("Application Protection Study authoring services are unavailable.")
        configuration = build(
            evaluation_time=evaluation,
            timestep=step,
            fault_scenarios=scenarios,
            coordination_pairs=pairs,
        )
        if not isinstance(configuration, ProtectionStudyConfiguration):
            raise TypeError("Application returned an invalid ProtectionStudyConfiguration.")
        protection_data = configuration.protection_configuration
        configured_functions = {
            str(item.get("element_id", "")).strip()
            for item in protection_data.get("elements", ())
            if isinstance(item, dict)
        }
        configured_bindings = {
            str(item.get("binding_id", "")).strip(): item
            for item in protection_data.get("measurement_bindings", ())
            if isinstance(item, dict)
        }
        for pair in pairs:
            if pair.downstream_element_id not in configured_functions or pair.upstream_element_id not in configured_functions:
                raise ValueError("Protection coordination pairs must reference configured Protection functions.")
            downstream_binding = configured_bindings.get(pair.downstream_binding_id)
            upstream_binding = configured_bindings.get(pair.upstream_binding_id)
            if not isinstance(downstream_binding, dict) or str(downstream_binding.get("protection_element_id", "")).strip() != pair.downstream_element_id:
                raise ValueError("Downstream coordination binding must belong to its configured Protection function.")
            if not isinstance(upstream_binding, dict) or str(upstream_binding.get("protection_element_id", "")).strip() != pair.upstream_element_id:
                raise ValueError("Upstream coordination binding must belong to its configured Protection function.")
            for label, binding in (("Downstream", downstream_binding), ("Upstream", upstream_binding)):
                if str(binding.get("measurement_type", "")).strip().lower() != "current":
                    raise ValueError(
                        f"{label} coordination binding must be a current measurement; "
                        "Protection coordination grading consumes CT current samples."
                    )
        study_configuration = {"configuration": configuration}
        if study_id is not None:
            update = getattr(self._application, "update_study_case", None)
            if not callable(update):
                raise RuntimeError("Application Study Case update service is unavailable.")
            return update(
                study_id,
                study_type="protection",
                configuration=study_configuration,
                display_name=str(display_name).strip(),
            )
        return create(
            study_type="protection",
            configuration=study_configuration,
            display_name=str(display_name).strip(),
        )

    @staticmethod
    def _operating_point(bus_set: set[str], slack_bus_id: str, pv_bus_ids: Iterable[str]) -> tuple[str, set[str]]:
        slack_id = str(slack_bus_id).strip()
        if slack_id not in bus_set:
            raise ValueError("Select a valid Slack Bus from the active network.")
        pv_ids = {str(bus_id).strip() for bus_id in pv_bus_ids if str(bus_id).strip()}
        unknown = sorted(pv_ids - bus_set)
        if unknown:
            raise ValueError("Unknown PV Bus ID(s): " + ", ".join(unknown))
        if slack_id in pv_ids:
            raise ValueError("The Slack Bus cannot also be classified as PV.")
        return slack_id, pv_ids

    def _handle_error(self, error: Exception, *, cause: BaseException | None = None) -> None:
        if self._error_handler is not None:
            self._error_handler(error)
            return None
        if cause is not None:
            raise error from cause
        raise error


__all__ = ["StudyCaseController"]
