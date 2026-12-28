# ============================================================
# File: core/analysis/contingency.py
# GridForge V2 — Contingency Analysis
# Author: Subhendu Mishra
# ============================================================

"""Contingency analysis over isolated Network cases and prepared Power Flow results."""

from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations
from math import isfinite
from collections.abc import Callable
from typing import Any, Iterable, List, Optional, Sequence, Tuple
import copy

from core.analysis.power_flow import PowerFlowAnalysis
from core.analysis.line_flow import LineFlowCalculator
from core.analysis.transformer_flow import TransformerFlowCalculator
from core.analysis.power_flow_preparation import PowerFlowPreparation, PreparedPowerFlow
from core.solver.power_flow.study_configuration import PowerFlowStudyConfiguration


@dataclass(frozen=True, slots=True)
class ContingencyViolation:
    category: str
    element_id: Any
    value: Optional[float] = None
    limit: Optional[float] = None
    severity: Optional[float] = None


@dataclass(frozen=True, slots=True)
class ContingencyCaseResult:
    case_id: str
    outages: Tuple[Any, ...]
    success: bool = False
    converged: bool = False
    power_flow_result: Any = None
    violations: Tuple[ContingencyViolation, ...] = ()
    error: Optional[str] = None


@dataclass(frozen=True, slots=True)
class ContingencyResult:
    cases: Tuple[ContingencyCaseResult, ...] = ()
    success: bool = False
    converged: bool = False
    critical_cases: Tuple[str, ...] = ()
    critical_violations: Tuple[ContingencyViolation, ...] = ()

    @property
    def failed_cases(self) -> Tuple[ContingencyCaseResult, ...]:
        return tuple(case for case in self.cases if not case.success)

    @property
    def violated_cases(self) -> Tuple[ContingencyCaseResult, ...]:
        return tuple(case for case in self.cases if case.success and case.violations)


class ContingencyAnalysis:
    """Public N-1/N-k contingency facade using the canonical Power Flow boundary."""

    def __init__(self, network: Any, power_flow_configuration: Optional[PowerFlowStudyConfiguration] = None) -> None:
        self.network = network
        self.power_flow_configuration = power_flow_configuration
        self._validate_network()
        if power_flow_configuration is not None and not isinstance(power_flow_configuration, PowerFlowStudyConfiguration):
            raise TypeError("power_flow_configuration must be PowerFlowStudyConfiguration.")
        self._prepared_cases: List[Tuple[Any, ...]] = []
        self._result: Optional[ContingencyResult] = None

    def run(
        self,
        elements: Optional[Sequence[Any]] = None,
        *,
        contingency_type: str = "N-1",
        element_types: Optional[Sequence[str]] = None,
        power_flow_options: Optional[Any] = None,
        voltage_min: float = 0.95,
        voltage_max: float = 1.05,
        thermal_limit: float = 100.0,
        should_cancel: Callable[[], bool] | None = None,
    ) -> ContingencyResult:
        self._validate_limits(voltage_min=voltage_min, voltage_max=voltage_max, thermal_limit=thermal_limit)
        if self.power_flow_configuration is None:
            raise ValueError("ContingencyAnalysis requires a PowerFlowStudyConfiguration to execute power-flow based contingency cases.")
        if should_cancel is not None and not callable(should_cancel):
            raise TypeError("should_cancel must be callable or None.")
        if power_flow_options is None:
            from core.solver.power_flow.solver_options import SolverOptions

            power_flow_options = SolverOptions(
                tolerance=self.power_flow_configuration.tolerance,
                max_iterations=self.power_flow_configuration.max_iterations,
            )
        cases = self.prepare(elements=elements, contingency_type=contingency_type, element_types=element_types)
        case_results: list[ContingencyCaseResult] = []
        for outages in cases:
            if should_cancel is not None and should_cancel():
                break
            case_results.append(self._run_case(
                outages=outages,
                power_flow_options=power_flow_options,
                voltage_min=voltage_min,
                voltage_max=voltage_max,
                thermal_limit=thermal_limit,
                should_cancel=should_cancel,
            ))
            if should_cancel is not None and should_cancel():
                break
        result = self.post_process(case_results)
        self._result = result
        return result

    def prepare(
        self,
        *,
        elements: Optional[Sequence[Any]] = None,
        contingency_type: str = "N-1",
        element_types: Optional[Sequence[str]] = None,
    ) -> List[Tuple[Any, ...]]:
        k = self._parse_contingency_order(contingency_type)
        candidates = self._get_candidates(elements=elements, element_types=element_types)
        if len(candidates) < k:
            raise ValueError(f"N-{k} contingency analysis requires at least {k} candidate elements; only {len(candidates)} are available.")
        self._prepared_cases = list(combinations(candidates, k))
        return self._prepared_cases

    def _run_case(
        self,
        *,
        outages: Tuple[Any, ...],
        power_flow_options: Optional[Any],
        voltage_min: float,
        voltage_max: float,
        thermal_limit: float,
        should_cancel: Callable[[], bool] | None = None,
    ) -> ContingencyCaseResult:
        power_flow_result = None
        success = False
        converged = False
        violations: Tuple[ContingencyViolation, ...] = ()
        error: Optional[str] = None
        try:
            case_network = self._create_outage_case(outages)
            case_network.rebuild_topology()
            case_snapshot = case_network.topology_snapshot
            if case_snapshot is None:
                raise ValueError("Contingency case did not produce a canonical TopologySnapshot.")
            case_configuration = self._configuration_for_snapshot(case_snapshot)
            prepared = PowerFlowPreparation.prepare(
                case_network,
                case_configuration,
                topology_snapshot=case_snapshot,
            )
            power_flow = PowerFlowAnalysis(prepared.input, prepared.ybus, options=power_flow_options, prepared=prepared)
            power_flow_result = power_flow.solve(should_cancel=should_cancel)
            success = bool(power_flow_result.success)
            converged = bool(power_flow_result.success)
            if not success:
                error = str(power_flow_result.message)
            else:
                violations = self._detect_violations(
                    case_network,
                    prepared,
                    power_flow_result,
                    voltage_min=voltage_min,
                    voltage_max=voltage_max,
                    thermal_limit=thermal_limit,
                )
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
        return ContingencyCaseResult(
            case_id=self._make_case_id(outages),
            outages=tuple(outages),
            success=success,
            converged=converged,
            power_flow_result=power_flow_result,
            violations=violations,
            error=error,
        )

    def _create_outage_case(self, outages: Tuple[Any, ...]) -> Any:
        case_network = copy.deepcopy(self.network)
        for element_id in outages:
            element = self._find_element(case_network, element_id)
            if element is None:
                raise KeyError(f"Contingency element {element_id!r} was not found in the isolated case Network.")
            self._set_in_service(element, False)
        case_network.invalidate_topology()
        return case_network

    @staticmethod
    def _set_in_service(element: Any, in_service: bool) -> None:
        if not hasattr(element, "in_service"):
            raise TypeError(f"Contingency element {element!r} has no in_service state.")
        try:
            element.in_service = bool(in_service)
        except AttributeError:
            setter = getattr(element, "set_in_service", None)
            if setter is None:
                raise
            setter(bool(in_service))

    def _get_candidates(self, *, elements: Optional[Sequence[Any]], element_types: Optional[Sequence[str]]) -> List[Any]:
        normalized_types = self._normalize_element_types(element_types)
        available: List[Any] = []
        for element in self.network.registry.elements:
            element_type = str(getattr(element, "element_type", type(element).__name__)).strip().lower()
            if normalized_types is not None and element_type not in normalized_types:
                continue
            if getattr(element, "in_service", True):
                available.append(element.id)
        if elements is None:
            return available
        requested = list(elements)
        if len(requested) != len(set(requested)):
            raise ValueError("Duplicate contingency element IDs are not permitted.")
        missing = [element_id for element_id in requested if element_id not in available]
        if missing:
            raise KeyError(f"Unknown or out-of-service contingency element(s): {missing}")
        return requested

    def _normalize_element_types(self, element_types: Optional[Sequence[str]]) -> Optional[set[str]]:
        if element_types is None:
            return None
        normalized = {str(item).strip().lower() for item in element_types}
        available = {
            str(getattr(element, "element_type", type(element).__name__)).strip().lower()
            for element in self.network.registry.elements
        }
        invalid = normalized - available
        if invalid:
            raise ValueError(f"Unsupported contingency element type(s): {sorted(invalid)}")
        if not normalized:
            raise ValueError("element_types cannot be empty.")
        return normalized

    def _configuration_for_snapshot(self, snapshot: Any) -> PowerFlowStudyConfiguration:
        """Project the immutable study configuration onto the active case buses."""
        bus_ids = tuple(snapshot.bus_ids)
        configured = self.power_flow_configuration.bus_type_mapping
        if any(bus_id not in configured for bus_id in bus_ids):
            missing = sorted(set(bus_ids) - set(configured))
            raise ValueError(f"Contingency case contains unconfigured active bus(es): {missing!r}.")
        bus_types = {bus_id: configured[bus_id] for bus_id in bus_ids}
        if sum(value.value == "SLACK" for value in bus_types.values()) != 1:
            raise ValueError("Contingency case must retain exactly one configured SLACK bus; an outage removed the configured slack bus.")
        voltage_bases = {bus_id: base for bus_id, base in self.power_flow_configuration.voltage_base_mapping.items() if bus_id in bus_types}
        return PowerFlowStudyConfiguration.from_mapping(
            bus_types,
            base_mva=self.power_flow_configuration.base_mva,
            tolerance=self.power_flow_configuration.tolerance,
            max_iterations=self.power_flow_configuration.max_iterations,
            voltage_bases_kv=voltage_bases,
            numerical_options=self.power_flow_configuration.numerical_options,
        )

    @staticmethod
    def _parse_contingency_order(contingency_type: str) -> int:
        normalized = str(contingency_type).strip().upper().replace(" ", "")
        if not normalized.startswith("N-"):
            raise ValueError("Unsupported contingency type. Use 'N-1' or 'N-k', for example 'N-2'.")
        try:
            k = int(normalized[2:])
        except ValueError as exc:
            raise ValueError(f"Invalid contingency type: {contingency_type!r}.") from exc
        if k < 1:
            raise ValueError("Contingency order must be at least 1.")
        return k

    @staticmethod
    def _find_element(network: Any, element_id: Any) -> Optional[Any]:
        try:
            return network.get_by_identity(str(element_id))
        except (KeyError, TypeError, ValueError):
            return None

    def post_process(self, cases: Iterable[ContingencyCaseResult]) -> ContingencyResult:
        case_results = tuple(cases)
        if not case_results:
            return ContingencyResult()
        critical_cases: list[str] = []
        critical_violations: list[ContingencyViolation] = []
        for case in case_results:
            if case.violations:
                critical_cases.append(case.case_id)
                critical_violations.extend(case.violations)
        return ContingencyResult(
            cases=case_results,
            success=all(case.success for case in case_results),
            converged=all(case.success and case.converged for case in case_results),
            critical_cases=tuple(critical_cases),
            critical_violations=tuple(critical_violations),
        )

    def _detect_violations(
        self,
        network: Any,
        prepared: PreparedPowerFlow,
        power_flow_result: Any,
        *,
        voltage_min: float,
        voltage_max: float,
        thermal_limit: float,
    ) -> Tuple[ContingencyViolation, ...]:
        violations: List[ContingencyViolation] = []
        voltage = tuple(power_flow_result.voltage_magnitudes)
        if len(voltage) != len(prepared.bus_ids):
            raise ValueError("PowerFlowResult voltage vector does not match prepared bus identity ordering.")
        violations.extend(self._detect_voltage_violations(prepared.bus_ids, voltage, voltage_min, voltage_max))

        line_results = LineFlowCalculator.from_prepared(prepared, network=network).calculate_all(
            tuple(vm * complex(__import__("math").cos(va), __import__("math").sin(va)) for vm, va in zip(power_flow_result.voltage_magnitudes, power_flow_result.voltage_angles))
        )
        for line_id, flow in line_results.items():
            line = next((item for item in network.lines if str(item.id) == str(line_id)), None)
            if line is None or getattr(line, "rate_mva", None) is None:
                continue
            limit = float(line.rate_mva)
            if not isfinite(limit) or limit <= 0.0:
                continue
            value = max(flow.s_from_magnitude, flow.s_to_magnitude) * prepared.base_mva / limit * 100.0
            if value > thermal_limit:
                violations.append(ContingencyViolation("thermal", line.id, value, thermal_limit, value - thermal_limit))

        transformer_results = TransformerFlowCalculator.from_prepared(prepared, network=network).calculate(
            power_flow_result.voltage_magnitudes,
            power_flow_result.voltage_angles,
        )
        for transformer_id, flow in transformer_results.items():
            transformer = next((item for item in network.transformers if str(item.id) == str(transformer_id)), None)
            if transformer is None or getattr(transformer, "rate_mva", None) is None:
                continue
            limit = float(transformer.rate_mva)
            if not isfinite(limit) or limit <= 0.0:
                continue
            value = max(flow.s_from_pu, flow.s_to_pu) * prepared.base_mva / limit * 100.0
            if value > thermal_limit:
                violations.append(ContingencyViolation("transformer_thermal", transformer.id, value, thermal_limit, value - thermal_limit))
        return tuple(violations)

    @staticmethod
    def _detect_voltage_violations(bus_ids: Sequence[str], voltage: Sequence[Any], voltage_min: float, voltage_max: float) -> Tuple[ContingencyViolation, ...]:
        violations: List[ContingencyViolation] = []
        for bus_id, value in zip(bus_ids, voltage):
            numeric = float(value)
            if not isfinite(numeric):
                continue
            if numeric < voltage_min:
                violations.append(ContingencyViolation("voltage_low", bus_id, numeric, voltage_min, voltage_min - numeric))
            elif numeric > voltage_max:
                violations.append(ContingencyViolation("voltage_high", bus_id, numeric, voltage_max, numeric - voltage_max))
        return tuple(violations)

    @classmethod
    def _extract_result_value(cls, result: Any, name: str) -> Any:
        if result is None:
            return None
        if isinstance(result, dict):
            return result.get(name)
        return getattr(result, name, None)

    @classmethod
    def _result_converged(cls, result: Any) -> bool:
        success = cls._extract_result_value(result, "success")
        if success is not None:
            return bool(success)
        legacy = cls._extract_result_value(result, "converged")
        return bool(legacy) if legacy is not None else False

    @staticmethod
    def _make_case_id(outages: Tuple[Any, ...]) -> str:
        return "N-{}:{}".format(len(outages), "+".join(str(item) for item in outages))

    @staticmethod
    def _validate_limits(*, voltage_min: float, voltage_max: float, thermal_limit: float) -> None:
        try:
            v_min, v_max, thermal = float(voltage_min), float(voltage_max), float(thermal_limit)
        except (TypeError, ValueError) as exc:
            raise ValueError("Voltage and thermal limits must be numeric.") from exc
        if not all(isfinite(value) for value in (v_min, v_max, thermal)):
            raise ValueError("Voltage and thermal limits must be finite.")
        if v_min < 0.0:
            raise ValueError("voltage_min cannot be negative.")
        if v_max <= v_min:
            raise ValueError("voltage_max must be greater than voltage_min.")
        if thermal < 0.0:
            raise ValueError("thermal_limit cannot be negative.")

    def _validate_network(self) -> None:
        if self.network is None:
            raise ValueError("Contingency Analysis requires a valid Network.")
        for attribute in ("buses", "lines", "transformers", "generators", "loads", "shunts"):
            if not hasattr(self.network, attribute):
                raise ValueError(f"Network is missing required attribute or method '{attribute}'.")
        if len(self.network.buses) == 0:
            raise ValueError("Contingency Analysis requires at least one bus.")

    @property
    def result(self) -> Optional[ContingencyResult]:
        return self._result


__all__ = ["ContingencyAnalysis", "ContingencyResult", "ContingencyCaseResult", "ContingencyViolation"]
