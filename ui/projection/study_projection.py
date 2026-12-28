# ============================================================
# GridForge V2 — Study Projection
# ============================================================
# Author: Subhendu Mishra
# ============================================================

from __future__ import annotations

from collections.abc import Mapping
import logging
import math
from dataclasses import dataclass, fields, is_dataclass
from typing import Any, Callable
from uuid import UUID

from core.application.revision import ProjectRevision

_LOGGER = logging.getLogger(__name__)

from core.application.events import (
    ElementCreated,
    ElementRemoved,
    ElementUpdated,
    NetworkCommitted,
    NetworkChanged,
    ProtectionChanged,
    ProjectClosed,
    ProjectLoaded,
    SLDPresentationChanged,
    TopologyChanged,
    StudyCancelled,
    StudyCaseCreated,
    StudyCaseUpdated,
    StudyCompleted,
    StudyFailed,
    StudyQueued,
    StudyStarted,
)


@dataclass(frozen=True, slots=True)
class StudyCaseRow:
    """Immutable presentation row retaining Study Case identity separately from display text."""

    study_id: UUID
    display_name: str
    study_type: str
    status: str
    current: bool = True
    message: str = ""
    details: tuple[str, ...] = ()


def _flatten_result_value(
    value: Any,
    *,
    prefix: str = "value",
    depth: int = 0,
    max_depth: int = 4,
    budget: list[int] | None = None,
) -> list[str]:
    """Format bounded result data for display without changing its engineering value."""
    if budget is None:
        budget = [80]
    if budget[0] <= 0:
        return []
    budget[0] -= 1

    if value is None or isinstance(value, (bool, int, float, complex, str)):
        rendered = repr(value) if isinstance(value, str) else str(value)
        return [f"{prefix}: {rendered}"]

    # Array summaries must inspect metadata and a tiny CPU preview only. Calling
    # ndarray.tolist() first materializes the entire numerical matrix as nested
    # Python objects, even though the recursive formatter later truncates output.
    shape = getattr(value, "shape", None)
    dtype = getattr(value, "dtype", None)
    size = getattr(value, "size", None)
    if shape is not None and dtype is not None and size is not None:
        try:
            normalized_shape = tuple(int(dimension) for dimension in shape)
            normalized_size = int(size)
            if normalized_size < 0 or any(dimension < 0 for dimension in normalized_shape):
                raise ValueError("array shape/size cannot be negative")
            summary = (
                f"{prefix}: array shape={normalized_shape}, dtype={dtype}, "
                f"size={normalized_size}"
            )
            device = getattr(value, "device", None)
            device_type = getattr(device, "type", None)
            # Never index a non-CPU device array: scalar conversion can itself
            # trigger a device-to-host transfer.
            if normalized_size and (device is None or device_type == "cpu"):
                flat = getattr(value, "flat", None)
                if flat is not None:
                    preview_count = min(normalized_size, 6)
                    preview = tuple(str(flat[index]) for index in range(preview_count))
                    summary += f", preview={preview}"
                    if normalized_size > preview_count:
                        summary += ", …"
            return [summary]
        except (TypeError, ValueError, OverflowError, IndexError):
            return [f"{prefix}: numerical array (metadata unavailable)"]

    if depth >= max_depth:
        return [f"{prefix}: {type(value).__name__} (depth limit)"]

    if isinstance(value, Mapping):
        if not value:
            return [f"{prefix}: {{}}"]
        output: list[str] = []
        for key, item in value.items():
            output.extend(_flatten_result_value(
                item, prefix=f"{prefix}.{key}", depth=depth + 1,
                max_depth=max_depth, budget=budget,
            ))
            if budget[0] <= 0:
                break
        return output

    if is_dataclass(value) and not isinstance(value, type):
        output = []
        for item in fields(value):
            try:
                field_value = getattr(value, item.name)
            except Exception:
                continue
            output.extend(_flatten_result_value(
                field_value, prefix=f"{prefix}.{item.name}", depth=depth + 1,
                max_depth=max_depth, budget=budget,
            ))
            if budget[0] <= 0:
                break
        return output or [f"{prefix}: {type(value).__name__} (no fields)"]

    if isinstance(value, (tuple, list, set, frozenset)):
        item_count = len(value)
        if item_count == 0:
            return [f"{prefix}: []"]
        if isinstance(value, (tuple, list)):
            selected = ((index, value[index]) for index in range(min(item_count, 20)))
        else:
            selected = enumerate(item for _, item in zip(range(20), iter(value)))
        output = []
        for index, item in selected:
            output.extend(_flatten_result_value(
                item, prefix=f"{prefix}[{index}]", depth=depth + 1,
                max_depth=max_depth, budget=budget,
            ))
            if budget[0] <= 0:
                break
        if item_count > 20:
            output.append(f"{prefix}: … {item_count - 20} additional items omitted")
        return output

    # Unknown array-like objects are described without coercion. In particular,
    # do not call tolist(), numpy.asarray(), item(), or implicit scalar casts here.
    if callable(getattr(value, "tolist", None)):
        return [f"{prefix}: array-like value (conversion intentionally omitted)"]

    return [f"{prefix}: {value!r}"]


def _result_record_field(value: Any, name: str, default: Any = None) -> Any:
    """Read live dataclass fields and detached archive dataclass mappings uniformly."""
    if isinstance(value, Mapping):
        archived_fields = value.get("fields")
        if isinstance(archived_fields, Mapping):
            return archived_fields.get(name, default)
        return value.get(name, default)
    return getattr(value, name, default)

def _protection_result_lines(value: Any) -> tuple[str, ...]:
    """Present live and archived Protection evidence without reinterpreting samples."""
    lines = ["Protection engineering detail:"]
    engineering_status = _result_record_field(value, "status")
    if engineering_status is None:
        engineering_status = _result_record_field(value, "evaluation_status")
    lines.append(
        "Protection evaluation status: "
        f"{engineering_status if engineering_status is not None else 'unavailable in this archived record'}"
    )
    evaluation_scope = _result_record_field(value, "evaluation_scope")
    if evaluation_scope is not None:
        lines.append(f"Protection evaluation scope: {evaluation_scope} (non-operating; no trip dispatch)")
    dependency_status = _result_record_field(value, "dependency_snapshot_status")
    lines.append(f"Protection dependency snapshot status: {dependency_status or 'unavailable'}")
    dependency_fingerprints = _result_record_field(value, "dependency_fingerprints", {}) or {}
    if isinstance(dependency_fingerprints, Mapping) and dependency_fingerprints:
        lines.append(f"Protection dependency fingerprints: {len(dependency_fingerprints)}")
        for element_id, fingerprint in sorted(dependency_fingerprints.items()):
            lines.append(f"  {element_id}: {fingerprint}")

    execution = _result_record_field(value, "execution")
    decisions = tuple(_result_record_field(execution, "decisions", ()) or ())
    lines.append(f"Measurement-snapshot decisions: {len(decisions)}")
    for index, decision in enumerate(decisions):
        lines.extend(_flatten_result_value(
            decision,
            prefix=f"protection.execution.decisions[{index}]",
            max_depth=6,
            budget=[40],
        ))

    diagnostics = tuple(_result_record_field(value, "diagnostics", ()) or ())
    if not diagnostics:
        # Archived generic dataclass records retain fields, not computed
        # properties; surface dependency reasons from the persisted field.
        diagnostics = tuple(
            f"dependency: {item}"
            for item in (_result_record_field(value, "dependency_diagnostics", ()) or ())
        )
    lines.append(f"Protection diagnostics: {len(diagnostics)}")
    lines.extend(f"protection.diagnostic: {item}" for item in diagnostics[:40])

    scenarios = tuple(_result_record_field(value, "fault_scenarios", ()) or ())
    lines.append(f"Fault scenarios: {len(scenarios)}")
    for index, scenario in enumerate(scenarios):
        prefix = f"protection.fault_scenarios[{index}]"
        scenario_id = _result_record_field(scenario, "scenario_id", "unknown")
        lines.append(f"{prefix}.scenario_id: {scenario_id}")
        scenario_configuration = _result_record_field(scenario, "configuration")
        lines.append(
            f"{prefix}.fault_bus_id: "
            f"{_result_record_field(scenario_configuration, 'fault_bus_id', 'unknown')}"
        )
        lines.append(
            f"{prefix}.fault_type: "
            f"{_result_record_field(scenario_configuration, 'fault_type', 'unknown')}"
        )
        short_circuit_result = _result_record_field(scenario, "short_circuit_result")
        lines.append(
            f"{prefix}.short_circuit_status: "
            f"{_result_record_field(short_circuit_result, 'status', 'unknown')}"
        )
        lines.append(
            f"{prefix}.short_circuit_success: "
            f"{_result_record_field(short_circuit_result, 'success', 'unknown')}"
        )

        # Samples are the immutable calculated CT/PT/CVT evidence. Keep every
        # binding identity and provenance field visible for both live and archive
        # records; do not label calculated scenario values as live telemetry.
        samples = tuple(_result_record_field(scenario, "measurement_samples", ()) or ())
        lines.append(f"{prefix}.calculated_measurement_samples: {len(samples)}")
        if not samples:
            lines.append(
                f"{prefix}.measurement_evidence_status: no calculated scenario samples recorded"
            )
        for sample_index, sample in enumerate(samples):
            lines.extend(_flatten_result_value(
                sample,
                prefix=f"{prefix}.measurement_samples[{sample_index}]",
                max_depth=5,
                budget=[32],
            ))

        scenario_execution = _result_record_field(scenario, "execution")
        scenario_decisions = tuple(
            _result_record_field(scenario_execution, "decisions", ()) or ()
        )
        lines.append(f"{prefix}.relay_decisions: {len(scenario_decisions)}")
        if not scenario_decisions:
            lines.append(
                f"{prefix}.relay_evidence_status: no relay decisions recorded for this scenario"
            )
        for decision_index, decision in enumerate(scenario_decisions):
            lines.extend(_flatten_result_value(
                decision,
                prefix=f"{prefix}.relay_decisions[{decision_index}]",
                max_depth=6,
                budget=[48],
            ))

        scenario_diagnostics = tuple(
            _result_record_field(scenario, "diagnostics", ()) or ()
        ) + tuple(_result_record_field(scenario_execution, "diagnostics", ()) or ())
        lines.append(f"{prefix}.diagnostics_count: {len(scenario_diagnostics)}")
        lines.extend(f"{prefix}.diagnostic: {item}" for item in scenario_diagnostics[:30])

        for field_name, label in (
            ("coordination_report", "static_coordination"),
            ("transient_coordination_report", "transient_coordination"),
        ):
            report = _result_record_field(scenario, field_name)
            if report is None:
                lines.append(f"{prefix}.{label}: not produced")
            else:
                lines.append(f"{prefix}.{label}: report available")
                lines.extend(_flatten_result_value(
                    report,
                    prefix=f"{prefix}.{label}",
                    max_depth=6,
                    budget=[100],
                ))
        for field_name, label in (
            ("coordination_diagnostics", "coordination_diagnostic"),
            ("transient_coordination_diagnostics", "transient_diagnostic"),
        ):
            report_diagnostics = tuple(_result_record_field(scenario, field_name, ()) or ())
            lines.extend(f"{prefix}.{label}: {item}" for item in report_diagnostics[:30])

    return tuple(lines)
def _power_flow_result_lines(value: Any) -> tuple[str, ...]:
    """Present canonical Power Flow solver, Bus quantities and voltage envelope."""
    numerical = getattr(value, "numerical_result", value)
    lines = [
        "Power Flow engineering summary:",
        f"Solver success: {getattr(numerical, 'success', 'unknown')}",
        f"Iterations: {getattr(numerical, 'iterations', 'unknown')}",
        f"Final solver error: {getattr(numerical, 'error', 'unknown')}",
    ]
    snapshot_id = getattr(numerical, "snapshot_id", None)
    if snapshot_id is not None:
        lines.append(f"Numerical input snapshot: {snapshot_id}")
    message = getattr(numerical, "message", "")
    if message:
        lines.append(f"Solver message: {message}")

    buses = getattr(value, "buses", ())
    try:
        bus_rows = tuple(buses)
    except TypeError:
        bus_rows = ()
    if not bus_rows:
        lines.append("Per-Bus engineering quantities: unavailable in this result payload")
        lines.extend(_flatten_result_value(value, prefix="power_flow", budget=[48]))
        return tuple(lines)

    voltage_values: list[tuple[float, str]] = []
    unavailable_voltage_count = 0
    for index, bus in enumerate(bus_rows):
        raw_voltage = getattr(bus, "voltage_pu", None)
        bus_id = str(getattr(bus, "bus_id", f"row-{index + 1}"))
        if isinstance(raw_voltage, bool) or not isinstance(raw_voltage, (int, float)):
            unavailable_voltage_count += 1
            continue
        voltage = float(raw_voltage)
        if not math.isfinite(voltage):
            unavailable_voltage_count += 1
            continue
        voltage_values.append((voltage, bus_id))

    lines.append(f"Per-Bus voltage results: {len(bus_rows)}")
    lines.append(
        f"Bus voltage values available: {len(voltage_values)}; "
        f"missing or non-finite: {unavailable_voltage_count}"
    )
    if voltage_values:
        minimum = min(voltage_values, key=lambda item: (item[0], item[1]))
        maximum = max(voltage_values, key=lambda item: (item[0], item[1]))
        lines.append(
            f"Observed voltage envelope: {minimum[0]:.6g}–{maximum[0]:.6g} pu"
        )
        lines.append(
            f"Minimum voltage: {minimum[0]:.6g} pu at Bus {minimum[1]}"
        )
        lines.append(
            f"Maximum voltage: {maximum[0]:.6g} pu at Bus {maximum[1]}"
        )
        lines.append(
            f"Observed voltage spread: {maximum[0] - minimum[0]:.6g} pu"
        )
        lines.append(
            "Voltage envelope is descriptive only; no acceptance band or "
            "violation status is inferred by the presentation layer."
        )
    else:
        lines.append("Observed voltage envelope: unavailable (no finite per-unit values)")

    base_mva = getattr(value, "base_mva", None)
    branches = tuple(getattr(value, "branches", ()) or ())
    transformers = tuple(getattr(value, "transformers", ()) or ())
    if base_mva is not None:
        lines.append(f"Published engineering flow base: {base_mva} MVA")
        lines.append(f"Line/cable branch-flow records: {len(branches)}")
        lines.append("Branch | Service state | From → To | Pfrom/Qfrom (MW/Mvar) | Pto/Qto (MW/Mvar) | Ifrom/Ito magnitude (kA) | Ploss (MW) | Loading")
        for branch in branches[:100]:
            branch_loading = getattr(branch, "loading_percent", None)
            branch_rating = getattr(branch, "rating_mva", None)
            branch_loading_text = (
                f"{branch_loading:.2f}% of {branch_rating:.6g} MVA"
                if branch_loading is not None and branch_rating is not None
                else "unavailable (no explicit MVA rating or out of service)"
            )
            lines.append(
                f"{getattr(branch, 'branch_id', 'unknown')} | "
                f"{'IN SERVICE' if getattr(branch, 'in_service', False) else 'OUT OF SERVICE'} | "
                f"{getattr(branch, 'from_bus_id', 'unknown')} → {getattr(branch, 'to_bus_id', 'unknown')} | "
                f"{getattr(branch, 'p_from_mw', 'n/a')}/{getattr(branch, 'q_from_mvar', 'n/a')} | "
                f"{getattr(branch, 'p_to_mw', 'n/a')}/{getattr(branch, 'q_to_mvar', 'n/a')} | "
                f"{getattr(branch, 'current_from_ka', 'n/a')}/{getattr(branch, 'current_to_ka', 'n/a')} | "
                f"{getattr(branch, 'p_loss_mw', 'n/a')} | {branch_loading_text}"
            )
        if len(branches) > 100:
            lines.append(f"{len(branches) - 100} additional branch-flow rows omitted")
        lines.append(f"Transformer-flow records: {len(transformers)}")
        lines.append("Transformer | Service state | From → To | Pfrom/Qfrom (MW/Mvar) | Pto/Qto (MW/Mvar) | Ifrom/Ito magnitude (kA) | Sfrom/Sto (MVA) | Loading")
        for transformer in transformers[:100]:
            loading = getattr(transformer, "loading_percent", None)
            rating = getattr(transformer, "rating_mva", None)
            loading_text = f"{loading:.2f}% of {rating:.6g} MVA" if loading is not None and rating is not None else "unavailable (no explicit MVA rating or out of service)"
            lines.append(
                f"{getattr(transformer, 'transformer_id', 'unknown')} | "
                f"{'IN SERVICE' if getattr(transformer, 'in_service', False) else 'OUT OF SERVICE'} | "
                f"{getattr(transformer, 'from_bus_id', 'unknown')} → {getattr(transformer, 'to_bus_id', 'unknown')} | "
                f"{getattr(transformer, 'p_from_mw', 'n/a')}/{getattr(transformer, 'q_from_mvar', 'n/a')} | "
                f"{getattr(transformer, 'p_to_mw', 'n/a')}/{getattr(transformer, 'q_to_mvar', 'n/a')} | "
                f"{getattr(transformer, 'current_from_ka', 'n/a')}/{getattr(transformer, 'current_to_ka', 'n/a')} | "
                f"{getattr(transformer, 's_from_mva', 'n/a')}/{getattr(transformer, 's_to_mva', 'n/a')} | "
                f"{loading_text}"
            )
        if len(transformers) > 100:
            lines.append(f"{len(transformers) - 100} additional transformer-flow rows omitted")
        lines.append(
            "MVA loading is calculated only where an explicit equipment MVA rating "
            "is present in the prepared snapshot. Thermal temperature, emergency "
            "rating, and pass/fail limit status are not inferred by this projection."
        )
    else:
        lines.append(
            "Branch-flow records are unavailable in this StudyResult payload; "
            "the presentation layer does not calculate or infer electrical flows."
        )
    lines.append("Bus ID | Voltage (pu) | Voltage (kV) | Angle (deg)")
    for bus in bus_rows[:100]:
        lines.append(
            f"{getattr(bus, 'bus_id', 'unknown')} | "
            f"{getattr(bus, 'voltage_pu', 'unknown')} | "
            f"{getattr(bus, 'voltage_kv', 'unknown')} | "
            f"{getattr(bus, 'angle_deg', 'unknown')}"
        )
    if len(bus_rows) > 100:
        lines.append(f"{len(bus_rows) - 100} additional Bus rows omitted")
    return tuple(lines)


def _contingency_result_lines(value: Any) -> tuple[str, ...]:
    """Present bounded N-k case outcomes and engineering violations explicitly."""
    cases = tuple(getattr(value, "cases", ()) or ())
    failed = tuple(case for case in cases if not bool(getattr(case, "success", False)))
    violated = tuple(
        case for case in cases
        if bool(getattr(case, "success", False))
        and bool(getattr(case, "violations", ()) or ())
    )
    lines = [
        "Contingency analysis summary:",
        f"Overall success: {getattr(value, 'success', 'unknown')}",
        f"Overall convergence: {getattr(value, 'converged', 'unknown')}",
        f"Cases evaluated: {len(cases)}",
        f"Failed cases: {len(failed)}",
        f"Cases with engineering violations: {len(violated)}",
    ]
    critical_cases = tuple(getattr(value, "critical_cases", ()) or ())
    lines.append(f"Critical case identities: {len(critical_cases)}")
    lines.extend(f"  Critical case: {case_id}" for case_id in critical_cases[:50])
    critical_violations = tuple(getattr(value, "critical_violations", ()) or ())
    lines.append(f"Critical violations: {len(critical_violations)}")
    for violation in critical_violations[:50]:
        lines.append(
            "  "
            f"{getattr(violation, 'category', 'unknown')} on "
            f"{getattr(violation, 'element_id', 'unknown')}: "
            f"value={getattr(violation, 'value', None)}, "
            f"limit={getattr(violation, 'limit', None)}, "
            f"severity={getattr(violation, 'severity', None)}"
        )
    for index, case in enumerate(cases[:50]):
        case_id = getattr(case, "case_id", f"case-{index + 1}")
        outages = tuple(getattr(case, "outages", ()) or ())
        lines.extend((
            f"Case {index + 1}: {case_id}",
            f"  Outage elements: {', '.join(str(item) for item in outages) if outages else 'none reported'}",
            f"  Success: {getattr(case, 'success', 'unknown')}",
            f"  Converged: {getattr(case, 'converged', 'unknown')}",
        ))
        error = getattr(case, "error", None)
        if error:
            lines.append(f"  Failure detail: {error}")
        violations = tuple(getattr(case, "violations", ()) or ())
        lines.append(f"  Engineering violations: {len(violations)}")
        for violation in violations[:20]:
            lines.append(
                "    "
                f"{getattr(violation, 'category', 'unknown')} on "
                f"{getattr(violation, 'element_id', 'unknown')}: "
                f"value={getattr(violation, 'value', None)}, "
                f"limit={getattr(violation, 'limit', None)}, "
                f"severity={getattr(violation, 'severity', None)}"
            )
        if len(violations) > 20:
            lines.append(f"    {len(violations) - 20} additional violations omitted")
    if len(cases) > 50:
        lines.append(f"{len(cases) - 50} additional contingency cases omitted")
    return tuple(lines)


def _result_lines(result: Any) -> tuple[str, ...]:
    """Build a bounded read-only summary for the selected Study Result."""
    lines = [
        f"Study type: {result.study_type}",
        f"Status: {result.status}",
        f"Freshness: {'CURRENT' if result.current else 'STALE'}",
        f"Project: {result.project_id}",
        f"Source revision: {result.source_revision}",
    ]
    if getattr(result, "draft_snapshot_id", None) is not None:
        lines.append(
            "Source scope: SLD document "
            f"{result.draft_document_id}, draft {result.draft_snapshot_id}, "
            f"revision {result.draft_revision}"
        )
    else:
        lines.append("Source scope: committed project snapshot")
    if result.message:
        lines.append(f"Message: {result.message}")
    if result.metadata:
        lines.extend(_flatten_result_value(result.metadata, prefix="metadata"))
    if result.value is None:
        lines.append("value: no numerical payload was published")
    elif str(result.study_type).strip().lower() == "protection":
        lines.extend(_protection_result_lines(result.value))
    elif str(result.study_type).strip().lower() == "power_flow":
        lines.extend(_power_flow_result_lines(result.value))
    elif str(result.study_type).strip().lower() in {"short_circuit", "short-circuit"}:
        lines.extend(_short_circuit_result_lines(result.value))
    elif str(result.study_type).strip().lower() == "contingency":
        lines.extend(_contingency_result_lines(result.value))
    else:
        lines.extend(_flatten_result_value(result.value))
    return tuple(lines)

def _active_study_project_scope(application: Any) -> tuple[str, int] | None:
    """Return the active project identity used to fence Study projections."""
    try:
        lifecycle = application.project_lifecycle
        context = lifecycle.context
        if not lifecycle.has_project or lifecycle.state != "ACTIVE" or context is None:
            return None
        generation = lifecycle.activation_generation
        if (
            isinstance(generation, bool)
            or not isinstance(generation, int)
            or generation <= 0
        ):
            return None
        project_id = context.project_id
        if not isinstance(project_id, str) or not project_id.strip():
            return None
        return project_id.strip(), generation
    except (AttributeError, RuntimeError, TypeError, ValueError):
        return None


def _study_result_matches_scope(result: Any, project_scope: tuple[str, int]) -> bool:
    """Require live Study results to retain the project activation that produced them."""
    result_project_id = getattr(result, "project_id", None)
    result_generation = getattr(result, "activation_generation", None)
    return (
        isinstance(result_project_id, str)
        and result_project_id.strip() == project_scope[0]
        and isinstance(result_generation, int)
        and not isinstance(result_generation, bool)
        and result_generation > 0
        and result_generation == project_scope[1]
    )


def _study_event_matches_active_project(application: Any, payload: Any) -> bool:
    """Reject lifecycle events emitted by a different project activation."""
    if not hasattr(payload, "get"):
        return False
    project_id = payload.get("project_id")
    generation = payload.get("activation_generation")
    if (
        not isinstance(project_id, str)
        or not project_id.strip()
        or isinstance(generation, bool)
        or not isinstance(generation, int)
        or generation <= 0
    ):
        return False
    try:
        lifecycle = application.project_lifecycle
        context = lifecycle.context
        active = (
            lifecycle.state == "ACTIVE"
            and lifecycle.has_project
            and context is not None
        )
        live_project_id = getattr(context, "project_id", None)
        live_generation = lifecycle.activation_generation
        return bool(
            active
            and isinstance(live_project_id, str)
            and project_id.strip() == live_project_id.strip()
            and isinstance(live_generation, int)
            and not isinstance(live_generation, bool)
            and live_generation > 0
            and generation == live_generation
        )
    except (AttributeError, RuntimeError, TypeError, ValueError):
        return False

def _short_circuit_result_lines(value: Any) -> tuple[str, ...]:
    """Present bounded Short-Circuit fault, contribution and provenance data."""
    lines = [
        "Short-Circuit fault summary:",
        f"Calculation success: {getattr(value, 'success', 'unknown')}",
        f"Calculation status: {getattr(value, 'status', 'unknown')}",
        f"Fault type: {getattr(value, 'fault_type', 'unknown')}",
        f"Faulted Bus: {getattr(value, 'fault_bus_id', 'unknown')}",
        f"Fault Bus index: {getattr(value, 'fault_bus_index', 'unknown')}",
    ]
    magnitude = getattr(value, "fault_current_magnitude", None)
    angle = getattr(value, "fault_current_angle_deg", None)
    current = getattr(value, "fault_current", None)
    if magnitude is not None:
        lines.append(f"Fault current magnitude: {magnitude}")
    elif current is not None:
        lines.append(f"Fault current (complex): {current}")
    if angle is not None:
        lines.append(f"Fault current angle (deg): {angle}")
    ground_magnitude = getattr(value, "ground_current_magnitude", None)
    if ground_magnitude is not None:
        lines.append(f"Ground current magnitude: {ground_magnitude}")
    elif getattr(value, "ground_current", None) is not None:
        lines.append(f"Ground current (complex): {value.ground_current}")

    for title, attribute, status_attribute, diagnostics_attribute in (
        ("Source contributions", "source_contributions", "contribution_status", "diagnostics"),
        ("Terminal currents", "terminal_currents", "terminal_current_status", "terminal_current_diagnostics"),
        ("Physical conductor currents", "conductor_currents", "conductor_current_status", "conductor_current_diagnostics"),
    ):
        records = getattr(value, attribute, {}) or {}
        lines.append(f"{title}: {len(records)}")
        lines.append(f"{title} status: {getattr(value, status_attribute, 'unknown')}")
        for key, record in tuple(records.items())[:50]:
            identity = (
                getattr(record, "source_id", None)
                or getattr(record, "equipment_id", None)
                or getattr(record, "record_id", None)
                or key
            )
            bus_id = getattr(record, "bus_id", None)
            magnitude_value = getattr(record, "magnitude", None)
            angle_value = getattr(record, "angle_deg", None)
            details = [f"id={identity}"]
            if bus_id is not None:
                details.append(f"bus={bus_id}")
            if magnitude_value is not None:
                details.append(f"|I|={magnitude_value}")
            if angle_value is not None:
                details.append(f"angle={angle_value} deg")
            lines.append("  " + ", ".join(details))
        if len(records) > 50:
            lines.append(f"  {len(records) - 50} additional records omitted")
        diagnostics = getattr(value, diagnostics_attribute, ()) or ()
        for diagnostic in tuple(diagnostics)[:20]:
            lines.append(f"  Diagnostic: {diagnostic}")

    branches = getattr(value, "branch_currents", {}) or {}
    lines.append(f"Branch current records: {len(branches)}")
    for key, record in tuple(branches.items())[:50]:
        lines.append(
            f"  {getattr(record, 'branch_id', key)}: "
            f"{getattr(record, 'from_bus_id', '?')} -> {getattr(record, 'to_bus_id', '?')}, "
            f"|I|={getattr(record, 'magnitude', 'unknown')}, "
            f"angle={getattr(record, 'angle_deg', 'unknown')} deg"
        )
    if len(branches) > 50:
        lines.append(f"  {len(branches) - 50} additional branch records omitted")

    for label, mapping_name in (
        ("Sequence currents", "sequence_currents"),
        ("Phase currents", "phase_currents"),
    ):
        currents = getattr(value, mapping_name, {}) or {}
        lines.append(f"{label}:")
        for key, item in tuple(currents.items())[:12]:
            lines.append(f"  {key}: {item}")
        if len(currents) > 12:
            lines.append(f"  {len(currents) - 12} additional entries omitted")

    earth_return_records = _result_record_field(value, "transformer_earth_return", {}) or {}
    lines.append(f"Transformer neutral earth-return windings: {len(earth_return_records)}")
    if isinstance(earth_return_records, Mapping):
        for winding_id, record in sorted(earth_return_records.items(), key=lambda item: str(item[0]))[:40]:
            transformer_id = _result_record_field(record, "transformer_id", "unknown")
            winding = _result_record_field(record, "winding", "unknown")
            lines.append(
                f"  Transformer {transformer_id} / winding {winding} "
                f"[{winding_id}]: {_result_record_field(record, 'status', 'unknown')}"
            )
            lines.append(
                "    Neutral terminal/node: "
                f"{_result_record_field(record, 'neutral_terminal_label', 'unknown')} / "
                f"{_result_record_field(record, 'neutral_node_id', 'unknown')}; "
                f"local earth node: {_result_record_field(record, 'earth_node_id', 'unknown')}"
            )
            electrode = _result_record_field(record, "electrode", {}) or {}
            if isinstance(electrode, Mapping):
                lines.append(
                    "    Ground electrode: "
                    f"connection={_result_record_field(electrode, 'connection_id', 'unknown')}; "
                    f"source={_result_record_field(electrode, 'source_reference', 'unknown')}; "
                    f"Z={_result_record_field(electrode, 'impedance_ohm', 'unknown')} ohm; "
                    f"I={_result_record_field(electrode, 'current_leaving_neutral_a', 'unknown')} A; "
                    f"drop={_result_record_field(electrode, 'voltage_drop_v', 'unknown')} V; "
                    f"drop residual={_result_record_field(electrode, 'voltage_drop_residual_v', 'unknown')} V"
                )
            earth_return = _result_record_field(record, "earth_return", {}) or {}
            segments = _result_record_field(earth_return, "earth_return_segments", ()) or ()
            lines.append(
                "    Earth-return path: "
                f"{_result_record_field(earth_return, 'status', 'unknown')}; "
                f"series voltage drop={_result_record_field(earth_return, 'voltage_drop_v', 'unknown')} V; "
                f"impedance drop={_result_record_field(earth_return, 'impedance_drop_v', 'unknown')} V; "
                f"drop residual={_result_record_field(earth_return, 'voltage_drop_residual_v', 'unknown')} V"
            )
            for segment in tuple(segments)[:40]:
                lines.append(
                    "      Segment "
                    f"{_result_record_field(segment, 'connection_id', 'unknown')}: "
                    f"{_result_record_field(segment, 'from_node_id', '?')} -> "
                    f"{_result_record_field(segment, 'to_node_id', '?')}; "
                    f"source={_result_record_field(segment, 'source_reference', 'unknown')}; "
                    f"Z={_result_record_field(segment, 'impedance_ohm', 'unknown')} ohm; "
                    f"I={_result_record_field(segment, 'current_a', 'unknown')} A; "
                    f"drop={_result_record_field(segment, 'voltage_drop_v', 'unknown')} V; "
                    f"Z·I residual={_result_record_field(segment, 'voltage_drop_residual_v', 'unknown')} V"
                )
            if len(segments) > 40:
                lines.append(f"      {len(segments) - 40} additional earth-return segments omitted")
            for field_name, label in (
                ("neutral_electrode_residual_a", "neutral/electrode current residual"),
                ("earth_return_current_residual_a", "electrode/return current residual"),
                ("current_reconciliation_residual_a", "winding current reconciliation residual"),
            ):
                lines.append(f"    {label}: {_result_record_field(record, field_name, 'unknown')} A")
            lines.append(
                "    Local earth-node KCL: "
                f"{_result_record_field(record, 'earth_node_kcl', 'not separately published')}"
            )
            lines.append(f"    Current tolerance: {_result_record_field(record, 'tolerance_a', 'unknown')} A")
        if len(earth_return_records) > 40:
            lines.append(f"  {len(earth_return_records) - 40} additional transformer winding records omitted")
    else:
        lines.append("Transformer earth-return evidence: unavailable (result payload is not a mapping)")

    diagnostics = tuple(getattr(value, "diagnostics", ()) or ())
    for diagnostic in diagnostics[:20]:
        lines.append(f"Diagnostic: {diagnostic}")
    provenance = getattr(value, "provenance", {}) or {}
    if provenance:
        lines.extend(_flatten_result_value(provenance, prefix="provenance", budget=[24]))
    return tuple(lines)


def _result_lines(result: Any) -> tuple[str, ...]:
    """Build a bounded read-only summary for the selected Study Result."""
    lines = [
        f"Study type: {result.study_type}",
        f"Status: {result.status}",
        f"Freshness: {'CURRENT' if result.current else 'STALE'}",
        f"Project: {result.project_id}",
        f"Source revision: {result.source_revision}",
    ]
    if getattr(result, "draft_snapshot_id", None) is not None:
        lines.append(
            "Source scope: SLD document "
            f"{result.draft_document_id}, draft {result.draft_snapshot_id}, "
            f"revision {result.draft_revision}"
        )
    else:
        lines.append("Source scope: committed project snapshot")
    if result.message:
        lines.append(f"Message: {result.message}")
    if result.metadata:
        lines.extend(_flatten_result_value(result.metadata, prefix="metadata"))
    if result.value is None:
        lines.append("value: no numerical payload was published")
    elif str(result.study_type).strip().lower() == "protection":
        lines.extend(_protection_result_lines(result.value))
    elif str(result.study_type).strip().lower() == "power_flow":
        lines.extend(_power_flow_result_lines(result.value))
    elif str(result.study_type).strip().lower() in {"short_circuit", "short-circuit"}:
        lines.extend(_short_circuit_result_lines(result.value))
    elif str(result.study_type).strip().lower() == "contingency":
        lines.extend(_contingency_result_lines(result.value))
    else:
        lines.extend(_flatten_result_value(result.value))
    return tuple(lines)


def study_result_detail_lines(result: Any) -> tuple[str, ...]:
    """Return the bounded, read-only engineering summary used by Study views."""
    return _result_lines(result)


class StudyProjection:
    """Project Application-owned study lifecycle and results into the Study Cases UI."""

    event_types = (
        ProjectLoaded,
        ProjectClosed,
        ElementCreated,
        ElementRemoved,
        ElementUpdated,
        NetworkCommitted,
        StudyQueued,
        StudyStarted,
        StudyCompleted,
        StudyFailed,
        StudyCancelled,
        StudyCaseCreated,
        StudyCaseUpdated,
        NetworkChanged,
        TopologyChanged,
        ProtectionChanged,
        SLDPresentationChanged,
    )

    def __init__(
        self,
        *,
        application: Any,
        panel: Any,
        result_changed: Callable[[Any | None], object] | None = None,
        results_changed: Callable[[], object] | None = None,
    ) -> None:
        if application is None or not callable(getattr(application, "read_study_result", None)):
            raise TypeError("application must provide read_study_result().")
        if panel is None or not callable(getattr(panel, "set_cases", None)):
            raise TypeError("panel must provide set_cases().")
        if result_changed is not None and not callable(result_changed):
            raise TypeError("result_changed must be callable or None.")
        if results_changed is not None and not callable(results_changed):
            raise TypeError("results_changed must be callable or None.")
        self._application = application
        self._panel = panel
        self._result_changed = result_changed
        self._results_changed = results_changed
        self._cases: tuple[StudyCaseRow, ...] = ()
        self._active: dict[str, dict[str, str]] = {}
        self._results: dict[UUID, Any] = {}
        # Retain the latest terminal execution separately while a rerun is active.
        self._last_results: dict[UUID, Any] = {}
        self._selected_study_id: UUID | None = None
        self._disposing = False
        self._disposed = False
        self._dispose_pending_steps: list[tuple[str, Callable[[], None]]] | None = None
        bind_selection = getattr(panel, "set_result_selection_handler", None)
        if callable(bind_selection):
            bind_selection(self.select_result)
        bind_archive_selection = getattr(panel, "set_archive_selection_handler", None)
        if callable(bind_archive_selection):
            bind_archive_selection(self.select_archived_result)
        bind_archive_comparison = getattr(panel, "set_archive_comparison_handler", None)
        if callable(bind_archive_comparison):
            bind_archive_comparison(self.compare_archived_results)
        bind_archive_search = getattr(panel, "set_archive_search_handler", None)
        if callable(bind_archive_search):
            bind_archive_search(self.search_archived_results)
        self._refresh_all_results()
        self._render()

    def _notify_results_changed(self) -> None:
        if self._results_changed is not None:
            self._results_changed()

    @property
    def cases(self) -> tuple[StudyCaseRow, ...]:
        return self._cases

    def refresh(self, event: Any) -> None:
        if self._disposed or self._disposing:
            return
        if isinstance(event, ProjectClosed):
            # A delayed close notification from the previous activation must
            # not erase the Study Cases belonging to a newly active project.
            if _active_study_project_scope(self._application) is not None:
                return
            self._active.clear()
            self._results.clear()
            self._last_results.clear()
            self._cases = ()
            self._selected_study_id = None
            self._panel.set_cases(())
            clear_archived_results = getattr(self._panel, "set_archived_results", None)
            if callable(clear_archived_results):
                clear_archived_results(())
            clear_archive_verification = getattr(self._panel, "set_archive_verification", None)
            if callable(clear_archive_verification):
                clear_archive_verification(None)
            self._show_empty_result()
            self._notify_results_changed()
            return

        if isinstance(event, ProjectLoaded):
            if not _study_event_matches_active_project(
                self._application, getattr(event, "payload", {})
            ):
                return
            self._active.clear()
            self._results.clear()
            self._last_results.clear()
            self._selected_study_id = None
            self._refresh_all_results()
            self._render()
            if not self._cases:
                self._show_empty_result()
            self._notify_results_changed()
            return

        if isinstance(event, (StudyCaseCreated, StudyCaseUpdated)):
            payload = getattr(event, "payload", {})
            if not _study_event_matches_active_project(self._application, payload):
                return
            self._refresh_all_results()
            self._render()
            payload = getattr(event, "payload", {})
            study_id = payload.get("study_id") if hasattr(payload, "get") else None
            try:
                case_id = UUID(str(study_id))
            except (TypeError, ValueError):
                return
            if isinstance(event, StudyCaseCreated):
                select_case = getattr(self._panel, "select_case", None)
                if callable(select_case):
                    select_case(case_id)
            return

        if isinstance(event, (
            ElementCreated,
            ElementRemoved,
            ElementUpdated,
            NetworkCommitted,
            NetworkChanged,
            TopologyChanged,
            ProtectionChanged,
            SLDPresentationChanged,
        )):
            if not _study_event_matches_active_project(
                self._application, getattr(event, "payload", {})
            ):
                return
            # Invalidate the selected result projection on both granular Core
            # mutation events and aggregate revision events. Event families can
            # differ by command path; relying on NetworkChanged alone can leave
            # a formerly-current result overlay visible after a committed edit.
            self._refresh_all_results()
            self._render()
            if self._selected_study_id is not None:
                # Refreshing the cache alone is insufficient: the canvas owns
                # only a projection of the last callback payload. Re-select the
                # same result identity so current/stale status is re-evaluated
                # and the SLD overlay is explicitly replaced or cleared.
                self.select_result(self._selected_study_id)
            elif not self._cases:
                self._show_empty_result()
            return

        if not isinstance(event, (StudyQueued, StudyStarted, StudyCompleted, StudyFailed, StudyCancelled)):
            return
        payload = getattr(event, "payload", {})
        if not _study_event_matches_active_project(self._application, payload):
            return
        event_project_scope = (
            str(payload.get("project_id")).strip(),
            payload.get("activation_generation"),
        )
        if _active_study_project_scope(self._application) != event_project_scope:
            return
        study_id = payload.get("study_id") if hasattr(payload, "get") else None
        study_type = payload.get("study_type") if hasattr(payload, "get") else None
        if study_id is None:
            return

        status = event.event_type.rsplit(".", 1)[-1]
        entry = {
            "study_id": str(study_id),
            "study_type": str(study_type or "study"),
            "status": status,
        }
        if status in {"queued", "started"}:
            # Do not leave a previous successful run projected while a rerun
            # is in progress. The stored historical result may remain readable,
            # but it must not be presented as the output of this execution.
            try:
                started_id = UUID(str(study_id))
            except (TypeError, ValueError):
                return
            self._results.pop(started_id, None)
        if status in {"completed", "failed", "cancelled"}:
            try:
                result = self._application.read_study_result(UUID(str(study_id)))
            except (TypeError, ValueError, RuntimeError):
                result = None
            # A worker may finish under one activation while the project is
            # switched before this queued UI callback runs. Recheck both the
            # live activation and the result's immutable provenance after the
            # read; never cache a stale/foreign result under the new project.
            if _active_study_project_scope(self._application) != event_project_scope:
                return
            if result is not None and _study_result_matches_scope(result, event_project_scope):
                result_id = result.study_id
                self._results[result_id] = result
                self._last_results[result_id] = result
                entry["study_type"] = str(result.study_type)
                entry["status"] = str(result.status)
                entry["current"] = "true" if bool(getattr(result, "current", False)) else "false"
                if getattr(result, "message", ""):
                    entry["message"] = str(result.message)
        if _active_study_project_scope(self._application) != event_project_scope:
            return
        self._active[str(study_id)] = entry
        if status in {"completed", "failed", "cancelled"}:
            self._refresh_archive_projection()
        self._render()
        self._notify_results_changed()
        if status in {"queued", "started"} and self._selected_study_id == UUID(str(study_id)):
            self.select_result(self._selected_study_id)
            return
        # A completed run is immediately inspectable, while subsequent selection
        # remains authoritative for which result is shown.
        if status in {"completed", "failed", "cancelled"} and self._selected_study_id is None:
            try:
                self.select_result(UUID(str(study_id)))
            except (TypeError, ValueError):
                self._show_empty_result()

    def _refresh_archive_projection(self) -> None:
        """Refresh archive history only while one active project remains current."""
        project_scope = _active_study_project_scope(self._application)
        archive_reader = getattr(self._application, "read_archived_study_results", None)
        archive_setter = getattr(self._panel, "set_archived_results", None)
        verification_setter = getattr(self._panel, "set_archive_verification", None)
        verification_reader = getattr(self._application, "verify_archived_study_results", None)
        records = None
        report = None
        try:
            if project_scope is not None and callable(archive_reader):
                records = tuple(archive_reader())
            if project_scope is not None and callable(verification_reader):
                report = verification_reader()
        except Exception as exc:
            _LOGGER.exception("Archived Study Result history/integrity refresh failed")
            if _active_study_project_scope(self._application) == project_scope:
                if callable(archive_setter):
                    archive_setter(())
                if callable(verification_setter):
                    verification_setter(None, error=str(exc))
            return
        if project_scope is None or _active_study_project_scope(self._application) != project_scope:
            return
        if records is not None and callable(archive_setter):
            archive_setter(tuple(record for record in records if str(getattr(record, "project_id", "")) == project_scope[0]))
        if report is not None and callable(verification_setter):
            if str(getattr(report, "project_id", "")) == project_scope[0]:
                verification_setter(report)
            else:
                verification_setter(None, error="Archive verification belongs to another project.")

    def _refresh_all_results(self) -> None:
        """Reload Study Cases only when every read belongs to one activation."""
        project_scope = _active_study_project_scope(self._application)
        if project_scope is None:
            self._active.clear()
            self._results.clear()
            self._last_results.clear()
            return

        read_network = getattr(self._application, "read_network", None)
        network = None
        if callable(read_network):
            try:
                network = read_network()
            except Exception:
                _LOGGER.exception("Study Case Bus choices could not be refreshed")

        try:
            cases = tuple(getattr(self._application, "study_cases", ()))
            revision = getattr(self._application, "revision", None)
        except Exception:
            _LOGGER.exception("Study Case read-model refresh failed")
            return

        reader = getattr(self._application, "read_study_results", None)
        if not callable(reader):
            return
        try:
            results = tuple(reader())
        except Exception:
            _LOGGER.exception("Study result read-model refresh failed")
            return

        # Stage all derived rows locally. No UI/cache mutation is allowed until
        # the same project activation is still authoritative after every read.
        if _active_study_project_scope(self._application) != project_scope:
            return

        active_updates: dict[str, dict[str, str]] = {}
        for case in cases:
            case_id = getattr(case, "study_id", None)
            if not isinstance(case_id, UUID):
                continue
            source_revision = getattr(case, "source_revision", None)
            current = (
                isinstance(source_revision, ProjectRevision)
                and source_revision.matches_study_state(revision)
            )
            existing = self._active.get(str(case_id), {})
            status = "started" if existing.get("status") == "started" else "ready"
            active_updates[str(case_id)] = {
                "study_id": str(case_id),
                "study_type": str(getattr(case, "study_type", "study")),
                "status": status,
                "current": "true" if current else "false",
                "message": (
                    "Study Case configuration was created against an earlier project revision."
                    if not current else ""
                ),
            }

        result_updates: dict[UUID, Any] = {}
        for result in results:
            result_id = getattr(result, "study_id", None)
            if not isinstance(result_id, UUID):
                continue
            result_updates[result_id] = result
            existing = self._active.get(str(result_id), {})
            if existing.get("status") == "started":
                continue
            active_updates[str(result_id)] = {
                "study_id": str(result_id),
                "study_type": str(getattr(result, "study_type", "study")),
                "status": str(getattr(result, "status", "unknown")),
                "current": "true" if bool(getattr(result, "current", False)) else "false",
                "message": str(getattr(result, "message", "") or ""),
            }

        if _active_study_project_scope(self._application) != project_scope:
            return
        self._active = active_updates
        self._results = result_updates
        self._last_results.update(result_updates)
        set_available_buses = getattr(self._panel, "set_available_buses", None)
        if network is not None and callable(set_available_buses):
            set_available_buses(
                element.object_id
                for element in getattr(network, "elements", ())
                if str(getattr(element, "element_type", "")).strip().lower() == "bus"
            )
        self._refresh_archive_projection()
        if _active_study_project_scope(self._application) != project_scope:
            return
        self._notify_results_changed()

    def search_archived_results(self, query: str) -> None:
        """Search archive history without publishing across project activations."""
        project_scope = _active_study_project_scope(self._application)
        reader = getattr(self._application, "read_archived_study_results", None)
        setter = getattr(self._panel, "set_archived_results", None)
        if project_scope is None or not callable(reader) or not callable(setter):
            return
        try:
            records = tuple(reader(search=str(query)))
        except Exception:
            _LOGGER.exception("Archived Study Result search failed")
            if _active_study_project_scope(self._application) == project_scope:
                setter(())
            return
        if _active_study_project_scope(self._application) != project_scope:
            return
        setter(tuple(record for record in records if str(getattr(record, "project_id", "")) == project_scope[0]))

    def compare_archived_results(self, record_ids: tuple[UUID, ...]) -> None:
        """Render a provenance-aware comparison of exactly two archive records."""
        if len(record_ids) != 2:
            self._set_result_details(
                "Study Result Comparison",
                ("Select exactly two archived executions, then choose Compare Selected Executions.",),
            )
            self._notify_result_changed(None)
            return
        project_scope = _active_study_project_scope(self._application)
        if project_scope is None:
            self._set_result_details("Study Result Comparison", ("No active project; archive comparison was withheld.",))
            self._notify_result_changed(None)
            return
        compare = getattr(self._application, "compare_archived_study_results", None)
        if not callable(compare):
            self._set_result_details("Study Result Comparison", ("Archive comparison is unavailable.",))
            self._notify_result_changed(None)
            return
        try:
            result = compare(record_ids[0], record_ids[1])
        except Exception:
            _LOGGER.exception("Archived Study Result comparison failed")
            self._set_result_details("Study Result Comparison", ("The selected executions could not be compared.",))
            self._notify_result_changed(None)
            return
        if _active_study_project_scope(self._application) != project_scope:
            self._set_result_details("Study Result Comparison", ("Project activation changed; archive comparison was withheld.",))
            self._notify_result_changed(None)
            return
        lines = [
            f"Compatibility: {'COMPATIBLE' if result.compatible else 'INCOMPATIBLE'}",
            result.compatibility_message,
            f"Same source revision: {result.same_source_revision}",
            f"Same activation generation: {result.same_activation_generation}",
            f"Numerical comparison: {result.numeric_comparison_status}",
        ]
        if result.numeric_deltas:
            lines.append("Base-compatible electrical value deltas (RIGHT - LEFT):")
            for delta in result.numeric_deltas:
                lines.append(
                    f"{delta.path}: {delta.left_value} -> {delta.right_value}; "
                    f"Δ={delta.delta} {delta.unit}; bases={delta.base}"
                )
        else:
            lines.append(
                "No numeric values were compared: canonical units and identical "
                "engineering bases were not available for matching result fields."
            )
        if getattr(result, "transformer_earth_return_deltas", ()):
            lines.append("Transformer earth-return comparison (RIGHT - LEFT; winding identity and exact connection/provenance/impedance basis required):")
            for winding in result.transformer_earth_return_deltas:
                lines.append(
                    f"  {winding.get('winding_id')}: {winding.get('status')}; "
                    f"transformer={winding.get('transformer_id')}; winding={winding.get('winding')}; "
                    f"evidence={winding.get('evidence_disposition', 'LEGACY_OR_UNCLASSIFIED')}; "
                    f"left_key={winding.get('left_winding_key')}; "
                    f"right_key={winding.get('right_winding_key')}; "
                    f"physical_identity_complete={winding.get('physical_identity_complete', False)}"
                )
                for side_label in ("left", "right"):
                    source = winding.get(side_label)
                    if not isinstance(source, Mapping):
                        lines.append(f"    {side_label.upper()} winding evidence: MISSING")
                        continue
                    lines.append(f"    {side_label.upper()} physical evidence:")
                    electrode = source.get("electrode")
                    if isinstance(electrode, Mapping):
                        lines.extend(_flatten_result_value(electrode, prefix=f"{side_label}.electrode"))
                    earth_return = source.get("earth_return")
                    if isinstance(earth_return, Mapping):
                        lines.extend(_flatten_result_value(
                            earth_return, prefix=f"{side_label}.earth_return",
                        ))
                lines.append(
                    "    Structural comparison: "
                    f"{winding.get('configuration_status')}; "
                    f"electrode configuration changed={winding.get('electrode_configuration_changed')}; "
                    f"return topology changed={winding.get('return_topology_changed')}; "
                    f"return-path configuration changed={winding.get('return_path_configuration_changed')}"
                )
                if winding.get("operating_values_comparable"):
                    lines.append("    Operating-point values are comparable on an unchanged physical basis.")
                    for field_name, label in (
                        ("electrode_current_delta_a", "electrode current delta"),
                        ("electrode_voltage_drop_delta_v", "electrode voltage-drop delta"),
                        ("earth_return_voltage_drop_delta_v", "earth-return voltage-drop delta"),
                    ):
                        lines.append(f"    {label}: {winding.get(field_name)}")
                    for segment in winding.get("segment_deltas", ()):
                        lines.append(
                            f"    Segment {segment.get('connection_id')}: "
                            f"ΔI={segment.get('current_delta_a')} A; "
                            f"ΔV={segment.get('voltage_drop_delta_v')} V; "
                            f"left/right voltage residual="
                            f"{segment.get('left_voltage_drop_residual_v')} / "
                            f"{segment.get('right_voltage_drop_residual_v')} V"
                        )
                else:
                    lines.append("    Operating-point deltas withheld: structural configuration/topology differs, evidence is unreconciled, or execution is ineligible.")
                lines.append(
                    f"    Left/right current reconciliation residual: "
                    f"{winding.get('left_current_residual_a')} / {winding.get('right_current_residual_a')} A"
                )
                lines.append(
                    f"    Left/right earth-node KCL evidence: "
                    f"{winding.get('left_earth_node_kcl')} / {winding.get('right_earth_node_kcl')}"
                )
        for label, row in (("LEFT", result.left), ("RIGHT", result.right)):
            lines.extend((
                f"--- {label} EXECUTION ---",
                f"Record: {row.record_id}",
                f"Saved at (UTC): {row.saved_at}",
                f"Study Case: {row.study_id}",
                f"Project: {row.project_id}",
                f"Activation generation: {row.activation_generation}",
                f"Source revision: {row.source_revision}",
                f"Study type/status: {row.study_type} / {row.status}",
            ))
            if str(getattr(row, "study_type", "")).strip().lower() == "transient_stability":
                lines.append(
                    "Complete time-series, event timeline and pre/post discontinuity sides are available by selecting this archive record; "
                    "the comparison text view does not truncate or flatten transient samples."
                )
            else:
                lines.extend(_flatten_result_value(row.value, prefix=f"{label.lower()}.value"))
            delta_loops = getattr(row, "transformer_delta_loop_currents", ())
            if delta_loops:
                lines.append(f"{label} internal delta-loop currents (diagnostic only; not CT/CBCT measurements):")
                lines.extend(_flatten_result_value(delta_loops, prefix=f"{label.lower()}.delta_loop"))
        structured_setter = getattr(self._panel, "set_archive_comparison_result", None)
        if callable(structured_setter):
            structured_setter(result)
        else:
            self._set_result_details("Study Result Comparison", tuple(lines))
        self._notify_result_changed(None)

    def select_archived_result(self, record_id: UUID | None) -> bool:
        """Inspect a durable execution without projecting it as live SLD data."""
        project_scope = _active_study_project_scope(self._application)
        if project_scope is None:
            return False
        if record_id is None:
            export_setter = getattr(self._panel, "set_export_result", None)
            if callable(export_setter):
                export_setter(None)
            self._set_result_details("Archived Study Result", ("No archived execution is selected.",))
            self._notify_result_changed(None)
            return False

        reader = getattr(self._application, "read_archived_study_result", None)
        if not callable(reader):
            self._set_result_details("Archived Study Result", ("Archive read service is unavailable.",))
            self._notify_result_changed(None)
            return False
        try:
            record = reader(record_id)
        except Exception:
            _LOGGER.exception("Archived Study Result could not be loaded")
            self._set_result_details("Archived Study Result", ("The selected archive record could not be loaded.",))
            self._notify_result_changed(None)
            return False

        if (
            _active_study_project_scope(self._application) != project_scope
            or str(getattr(record, "project_id", "")) != project_scope[0]
        ):
            self._set_result_details("Archived Study Result", ("The selected archive record belongs to another project or superseded activation; it was withheld.",))
            self._notify_result_changed(None)
            return False
        export_setter = getattr(self._panel, "set_export_result", None)
        if callable(export_setter):
            export_setter(record)
        if str(getattr(record, "study_type", "")).strip().lower() == "transient_stability":
            presentation_reader = getattr(self._application, "read_archived_transient_study_result", None)
            setter = getattr(self._panel, "set_transient_result", None)
            if callable(presentation_reader) and callable(setter):
                try:
                    presentation = presentation_reader(
                        record_id,
                        activation_generation=getattr(record, "activation_generation", None),
                    )
                except Exception:
                    _LOGGER.exception("Archived transient result presentation could not be loaded")
                    presentation = None
                if (
                    _active_study_project_scope(self._application) == project_scope
                    and presentation is not None
                    and bool(getattr(presentation, "historical", False))
                    and str(getattr(presentation, "project_id", "")) == project_scope[0]
                    and str(getattr(presentation, "record_id", "")) == str(record_id)
                    and str(getattr(presentation, "study_id", "")) == str(getattr(record, "study_id", ""))
                ):
                    setter(presentation)
                    self._notify_result_changed(None)
                    return True
            self._set_result_details(
                "Archived Transient Stability Result",
                ("The complete transient presentation read model is unavailable; raw samples were not sent through the bounded text formatter.",),
            )
            self._notify_result_changed(None)
            return False

        if str(getattr(record, "study_type", "")).strip().lower() == "contingency":
            contingency_setter = getattr(self._panel, "set_contingency_result", None)
            if callable(contingency_setter):
                contingency_setter(record.value, provenance=record, historical=True)
            else:
                self._set_result_details(
                    "Archived Contingency Result",
                    (
                        f"Archive record: {record.record_id}",
                        f"Saved at (UTC): {record.saved_at}",
                        f"Source revision: {record.source_revision}",
                        "Contingency detail inspector is unavailable.",
                    ),
                )
            self._notify_result_changed(None)
            return True

        lines = (
            f"Archive record: {record.record_id}",
            f"Saved at (UTC): {record.saved_at}",
            f"Study Case: {record.study_id}",
            f"Project: {record.project_id}",
            f"Activation generation: {record.activation_generation}",
            f"Source revision: {record.source_revision}",
            f"Study type: {record.study_type}",
            f"Status: {record.status}",
        )
        details = list(lines)
        if record.message:
            details.append(f"Message: {record.message}")
        details.extend(_flatten_result_value(record.metadata, prefix="metadata"))
        if record.value is None:
            details.append("value: no numerical payload was published")
        else:
            details.extend(_flatten_result_value(record.value))
        delta_loops = getattr(record, "transformer_delta_loop_currents", ())
        if delta_loops:
            details.append("Internal transformer delta-loop currents (diagnostic only; not CT/CBCT measurements):")
            details.extend(_flatten_result_value(delta_loops, prefix="transformer_delta_loop_currents"))
        self._set_structured_result_details(f"Archived {record.study_type.replace('_', ' ').title()} Result", tuple(details))
        # Historical archive values are inspectable, but are never sent to SLD
        # overlays or treated as current solver output.
        self._notify_result_changed(None)
        return True

    def select_result(self, study_id: UUID | None) -> None:
        """Display the result associated with the selected Study Case identity."""
        self._selected_study_id = study_id
        export_setter = getattr(self._panel, "set_export_result", None)
        if callable(export_setter):
            export_setter(None)
        if study_id is None:
            self._show_empty_result()
            return
        active_entry = self._active.get(str(study_id), {})
        if active_entry.get("status") in {"queued", "started"}:
            queued = active_entry.get("status") == "queued"
            self._set_result_details(
                "Study Queued" if queued else "Study In Progress",
                (
                    f"Study type: {active_entry.get('study_type', 'study')}",
                    "Waiting for an Application scheduler worker." if queued else "A new execution is running; the previous numerical result is not current for this run.",
                ),
            )
            self._notify_result_changed(None)
            return
        project_scope = _active_study_project_scope(self._application)
        if project_scope is None:
            self._show_empty_result()
            return
        result = self._results.get(study_id)
        if result is None:
            try:
                result = self._application.read_study_result(study_id)
            except (TypeError, ValueError):
                result = None
        if (
            _active_study_project_scope(self._application) != project_scope
            or result is not None and not _study_result_matches_scope(result, project_scope)
        ):
            self._results.pop(study_id, None)
            self._set_result_details(
                "Study Result",
                ("The selected result belongs to a different or superseded project activation; it was withheld.",),
            )
            self._notify_result_changed(None)
            return
        if result is None:
            self._set_result_details("Study Result", ("No result has been published for this study.",))
            self._notify_result_changed(None)
            return
        self._results[study_id] = result
        if callable(export_setter):
            export_setter(result)
        if str(getattr(result, "study_type", "")).strip().lower() == "transient_stability":
            presentation_reader = getattr(self._application, "read_transient_study_result", None)
            setter = getattr(self._panel, "set_transient_result", None)
            if callable(presentation_reader) and callable(setter):
                try:
                    presentation = presentation_reader(study_id)
                except Exception:
                    _LOGGER.exception("Live transient result presentation could not be loaded")
                    presentation = None
                if (
                    _active_study_project_scope(self._application) != project_scope
                    or presentation is not None and not _study_result_matches_scope(presentation, project_scope)
                ):
                    self._set_result_details(
                        "Transient Stability Result",
                        ("The transient presentation belongs to a different or superseded project activation; it was withheld.",),
                    )
                    self._notify_result_changed(None)
                    return
                if presentation is not None:
                    setter(presentation)
                else:
                    self._set_result_details(
                        "Transient Stability Result",
                        ("The complete transient presentation read model is unavailable; raw samples were not sent through the bounded text formatter.",),
                    )
            else:
                self._set_result_details(
                    "Transient Stability Result",
                    ("The dedicated transient presentation view is unavailable; raw samples were not sent through the bounded text formatter.",),
                )
        elif str(getattr(result, "study_type", "")).strip().lower() == "protection":
            protection_setter = getattr(self._panel, "set_protection_study_result", None)
            if callable(protection_setter):
                protection_setter(result)
            else:
                self._set_structured_result_details(
                    "Protection Study Result", _result_lines(result)
                )
        else:
            title = f"{result.study_type.replace('_', ' ').title()} Result"
            lines = _result_lines(result)
            self._set_structured_result_details(title, lines)
            if str(getattr(result, "study_type", "")).strip().lower() == "contingency":
                contingency_setter = getattr(self._panel, "set_contingency_result", None)
                if callable(contingency_setter):
                    contingency_setter(result.value, provenance=result, historical=False)
        # Numerical overlays are valid only for a completed, current result whose
        # solver explicitly reports success when that contract is available.
        # Keep historical result details inspectable, but never project failed,
        # cancelled, stale, or explicitly non-converged numerical values onto SLD.
        solver_success = getattr(result.value, "success", None)
        protection_result = str(getattr(result, "study_type", "")).strip().lower() == "protection"
        # Protection decisions are not confirmed breaker-state transitions.
        # The generic numerical SLD overlay has no typed protection annotation
        # contract, so keep those details in the Study Result panel only.
        overlay_result = (
            result
            if not protection_result
            and str(getattr(result, "status", "")).strip().lower() == "completed"
            and bool(getattr(result, "current", False))
            and solver_success is not False
            else None
        )
        self._notify_result_changed(overlay_result)

    def _set_structured_result_details(self, title: str, lines: tuple[str, ...]) -> None:
        setter = getattr(self._panel, "set_structured_result_details", None)
        if callable(setter):
            setter(title, lines)
            return
        self._set_result_details(title, lines)

    def _set_result_details(self, title: str, lines: tuple[str, ...]) -> None:
        setter = getattr(self._panel, "set_result_details", None)
        if callable(setter):
            setter(title, lines)

    def _show_empty_result(self) -> None:
        self._set_result_details("Study Results", ("Select a completed study to inspect its results.",))
        self._notify_result_changed(None)

    def _notify_result_changed(self, result: Any | None) -> None:
        if self._result_changed is None:
            return
        try:
            self._result_changed(result)
        except Exception:
            # SLD overlay refresh is an independent projection. A rendering
            # failure must not hide the result details already shown in-panel.
            _LOGGER.exception("Study result overlay refresh failed")

    def _last_execution_detail_lines(self, result: Any | None) -> tuple[str, ...]:
        """Return bounded provenance for the latest terminal execution of a case."""
        if result is None:
            return (
                "last_execution.status: no completed execution recorded",
                "last_execution.numerical_result_available: not available",
            )
        value = getattr(result, "value", None)
        lines = [
            f"last_execution.status: {getattr(result, 'status', 'unknown')}",
            f"last_execution.project_id: {getattr(result, 'project_id', 'unknown')}",
            f"last_execution.activation_generation: {getattr(result, 'activation_generation', 'unknown')}",
            f"last_execution.numerical_result_available: {'yes' if value is not None else 'no'}",
            f"last_execution.evidence_eligible: {'yes' if bool(getattr(result, 'evidence_eligible', False)) else 'no'}",
        ]
        reasons = tuple(getattr(result, "eligibility_reasons", ()) or ())
        if reasons:
            lines.append("last_execution.eligibility_reasons: " + ", ".join(str(item) for item in reasons))
        for name in ("case_revision", "case_fingerprint"):
            item = getattr(result, name, None)
            if item is not None:
                lines.append(f"last_execution.{name}: {item}")
        lines.extend(_flatten_result_value(
            getattr(result, "source_revision", None),
            prefix="last_execution.source_revision",
            max_depth=3,
            budget=[16],
        ))
        for name in ("draft_document_id", "draft_snapshot_id", "draft_revision"):
            item = getattr(result, name, None)
            if item is not None:
                lines.append(f"last_execution.{name}: {item}")

        # Publish solver/convergence evidence only when the immutable result
        # contract actually supplies it; never infer convergence from status.
        for owner, prefix in ((result, "last_execution.solver"), (value, "last_execution.solver")):
            if owner is None:
                continue
            for name in (
                "converged", "solver_converged", "solver_status", "iterations",
                "residual_norm", "normalized_residual", "solver_message",
            ):
                item = getattr(owner, name, None)
                if item is not None:
                    lines.extend(_flatten_result_value(
                        item, prefix=f"{prefix}.{name}", max_depth=2, budget=[8]
                    ))
        solver = getattr(value, "solver", None) if value is not None else None
        if solver is not None:
            lines.extend(_flatten_result_value(
                solver, prefix="last_execution.solver", max_depth=3, budget=[24]
            ))
        if value is not None and str(getattr(result, "study_type", "")).strip().lower() == "protection":
            evaluation_status = getattr(value, "status", None)
            if evaluation_status is not None:
                lines.append(
                    f"last_execution.protection.evaluation_status: {evaluation_status}"
                )
            for name in (
                "evaluation_scope", "dependency_snapshot_status",
                "measurement_snapshot_evaluated",
            ):
                item = getattr(value, name, None)
                if item is not None:
                    lines.append(f"last_execution.protection.{name}: {item}")
            fingerprints = getattr(value, "dependency_fingerprints", {}) or {}
            lines.append(
                f"last_execution.protection.dependency_fingerprint_count: {len(fingerprints)}"
            )
        diagnostics = tuple(getattr(value, "diagnostics", ()) or ()) if value is not None else ()
        for diagnostic in diagnostics[:12]:
            lines.append(f"last_execution.diagnostic: {diagnostic}")
        message = str(getattr(result, "message", "") or "").strip()
        if message:
            lines.append(f"last_execution.message: {message}")
        return tuple(lines)

    def _render(self) -> None:
        rows: list[StudyCaseRow] = []
        for entry in self._active.values():
            study_id = UUID(str(entry["study_id"]))
            study_type = str(entry["study_type"])
            display_name = f"{study_type.replace('_', ' ').title()} Study"
            try:
                case = self._application.study_case(study_id)
            except (KeyError, TypeError, ValueError):
                case = None
            if case is not None:
                display_name = case.display_name
                study_type = case.study_type
            rows.append(
                StudyCaseRow(
                    study_id=study_id,
                    display_name=display_name,
                    study_type=study_type,
                    status=str(entry["status"]),
                    current=entry.get("current", "true") == "true",
                    message=str(entry.get("message") or ""),
                    details=(
                        (
                            tuple(_flatten_result_value(
                                case.configuration,
                                prefix="configuration",
                                max_depth=5,
                                budget=[32],
                            ))
                            + tuple(_flatten_result_value(
                                case.source_revision,
                                prefix="case_source_revision",
                                max_depth=3,
                                budget=[16],
                            ))
                            if case is not None else ()
                        )
                        + self._last_execution_detail_lines(self._last_results.get(study_id))
                    ),
                )
            )
        self._cases = tuple(rows)
        self._panel.set_cases(self._cases)

    def dispose(self) -> None:
        """Detach panel callbacks and clear the projection with retryable cleanup."""
        if self._disposed:
            return
        self._disposing = True
        if self._dispose_pending_steps is None:
            self._dispose_pending_steps = [
                (
                    "Study result selection callback",
                    lambda: self._panel.set_result_selection_handler(None),
                ),
                (
                    "Study archive selection callback",
                    lambda: self._panel.set_archive_selection_handler(None),
                ),
                (
                    "Study archive comparison callback",
                    lambda: self._panel.set_archive_comparison_handler(None),
                ),
                (
                    "Study archive search callback",
                    lambda: self._panel.set_archive_search_handler(None),
                ),
                ("Study projection state", self._clear_projection_state),
            ]
        failures: list[Exception] = []
        failure_details: list[str] = []
        remaining: list[tuple[str, Callable[[], None]]] = []
        for context, cleanup in tuple(self._dispose_pending_steps):
            try:
                cleanup()
            except Exception as exc:
                failures.append(exc)
                failure_details.append(f"{context}: {exc!r}")
                remaining.append((context, cleanup))
        self._dispose_pending_steps = remaining
        if failures:
            raise ExceptionGroup(
                "StudyProjection disposal remains incomplete: "
                + "; ".join(failure_details),
                failures,
            )
        self._dispose_pending_steps = []
        self._disposing = False
        self._disposed = True

    def _clear_projection_state(self) -> None:
        self._active.clear()
        self._results.clear()
        self._last_results.clear()
        self._cases = ()
        self._selected_study_id = None
        self._panel.set_cases(())
        self._show_empty_result()


__all__ = ["StudyCaseRow", "StudyProjection", "study_result_detail_lines"]
