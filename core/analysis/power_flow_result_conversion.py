"""
GridForge - Power Flow Result Conversion
=========================================

Converts numerical Power Flow results into immutable engineering
quantities for Analysis consumers, UI projections, and reporting.

This module is deliberately separate from the numerical result contract.
It does not create display strings and it does not retain Core model state.

Author: Subhendu Mishra
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Mapping, Sequence

from core.analysis.line_flow import LineFlowCalculator
from core.analysis.power_flow_preparation import PreparedPowerFlow
from core.analysis.transformer_flow import TransformerFlowCalculator
from core.base.per_unit import PerUnitSystem
from core.solver.power_flow.result import PowerFlowResult


@dataclass(frozen=True, slots=True)
class EngineeringPowerFlowBusResult:
    """Immutable engineering quantities for one solved bus."""

    bus_id: str
    voltage_pu: float
    voltage_kv: float
    angle_rad: float
    angle_deg: float


@dataclass(frozen=True, slots=True)
class EngineeringPowerFlowBranchResult:
    """Immutable line/cable terminal quantities on explicit system bases."""

    branch_id: str
    from_bus_id: str
    to_bus_id: str
    in_service: bool
    base_mva: float
    from_voltage_base_kv: float
    to_voltage_base_kv: float
    p_from_pu: float
    q_from_pu: float
    p_to_pu: float
    q_to_pu: float
    p_loss_pu: float
    q_balance_pu: float
    current_from_pu: float
    current_to_pu: float
    p_from_mw: float
    q_from_mvar: float
    p_to_mw: float
    q_to_mvar: float
    p_loss_mw: float
    q_balance_mvar: float
    current_from_ka: float
    current_to_ka: float
    s_from_mva: float | None = None
    s_to_mva: float | None = None
    rating_mva: float | None = None
    loading_mva: float | None = None
    loading_percent: float | None = None


@dataclass(frozen=True, slots=True)
class EngineeringPowerFlowTransformerResult:
    """Immutable transformer terminal quantities on explicit system bases."""

    transformer_id: str
    from_bus_id: str
    to_bus_id: str
    in_service: bool
    base_mva: float
    from_voltage_base_kv: float
    to_voltage_base_kv: float
    tap_ratio: float
    phase_shift_deg: float
    p_from_pu: float
    q_from_pu: float
    p_to_pu: float
    q_to_pu: float
    p_loss_pu: float
    q_loss_pu: float
    s_from_pu: float
    s_to_pu: float
    current_from_pu: float
    current_to_pu: float
    p_from_mw: float
    q_from_mvar: float
    p_to_mw: float
    q_to_mvar: float
    p_loss_mw: float
    q_loss_mvar: float
    s_from_mva: float
    s_to_mva: float
    current_from_ka: float
    current_to_ka: float
    rating_mva: float | None = None
    loading_mva: float | None = None
    loading_percent: float | None = None


@dataclass(frozen=True, slots=True)
class EngineeringPowerFlowResult:
    """Immutable structured engineering result derived from numerical PU data."""

    numerical_result: PowerFlowResult
    buses: tuple[EngineeringPowerFlowBusResult, ...]
    branches: tuple[EngineeringPowerFlowBranchResult, ...] = ()
    transformers: tuple[EngineeringPowerFlowTransformerResult, ...] = ()
    base_mva: float | None = None


class PowerFlowResultConverter:
    """Convert solved PU quantities using one detached prepared snapshot."""

    @staticmethod
    def _current_base_ka(base_mva: float, voltage_base_kv: float) -> float:
        # MVA / (sqrt(3) * kV) is kA for a three-phase system.
        return base_mva / (math.sqrt(3.0) * voltage_base_kv)

    @staticmethod
    def to_engineering(
        result: PowerFlowResult,
        bus_ids: Sequence[str],
        bus_voltage_bases: Mapping[str, float],
        *,
        expected_snapshot_id: str | None = None,
        prepared: PreparedPowerFlow | None = None,
    ) -> EngineeringPowerFlowResult:
        """Convert bus and branch quantities from the matching detached snapshot."""
        if not isinstance(result, PowerFlowResult):
            raise TypeError("result must be a PowerFlowResult instance.")
        if not result.success:
            raise ValueError("An unsuccessful Power Flow result cannot be converted to engineering quantities.")

        ids = tuple(bus_ids)
        if not result.bus_ids:
            raise ValueError("Power Flow result must identify its bus ordering before engineering conversion.")
        if result.bus_ids != ids:
            raise ValueError("Power Flow result bus ordering must match the supplied bus IDs.")
        if result.snapshot_id is None:
            raise ValueError("Power Flow result must carry its originating input snapshot identity.")
        if expected_snapshot_id is not None:
            if not isinstance(expected_snapshot_id, str) or not expected_snapshot_id.strip():
                raise ValueError("expected_snapshot_id must be a non-empty string when supplied.")
            if result.snapshot_id != expected_snapshot_id.strip():
                raise ValueError("Power Flow result snapshot identity does not match the expected prepared input snapshot.")
        if len(ids) != len(result.voltage_magnitudes) or len(result.voltage_angles) != len(ids):
            raise ValueError("Power Flow result voltage and angle counts must match the supplied bus IDs.")
        if len(set(ids)) != len(ids) or any(not isinstance(bus_id, str) or not bus_id for bus_id in ids):
            raise ValueError("Supplied bus IDs must be unique, non-empty strings.")

        try:
            bases = {str(bus_id): float(value) for bus_id, value in bus_voltage_bases.items()}
        except (TypeError, ValueError, AttributeError) as exc:
            raise TypeError("bus_voltage_bases must be a mapping of bus ID to voltage base.") from exc
        if set(bases) != set(ids):
            raise ValueError("Supplied voltage bases must match the supplied bus IDs.")
        if any(not math.isfinite(value) or value <= 0.0 for value in bases.values()):
            raise ValueError("Supplied voltage bases must be finite and positive.")

        if prepared is not None:
            if not isinstance(prepared, PreparedPowerFlow):
                raise TypeError("prepared must be a PreparedPowerFlow instance.")
            if prepared.input.bus_ids != ids:
                raise ValueError("Prepared Power Flow bus ordering does not match the numerical result.")
            if prepared.input.snapshot_id != result.snapshot_id:
                raise ValueError("Prepared Power Flow snapshot identity does not match the numerical result.")
            if dict(prepared.bus_voltage_bases) != bases:
                raise ValueError("Prepared Power Flow voltage bases do not match the supplied engineering bases.")

        per_unit = PerUnitSystem(1.0)
        converted_buses: list[EngineeringPowerFlowBusResult] = []
        for bus_id, raw_voltage_pu, raw_angle_rad in zip(ids, result.voltage_magnitudes, result.voltage_angles):
            voltage_pu = float(raw_voltage_pu)
            angle_rad = float(raw_angle_rad)
            if not math.isfinite(voltage_pu) or voltage_pu <= 0.0:
                raise ValueError(f"Power Flow result voltage for Bus '{bus_id}' must be finite and positive.")
            if not math.isfinite(angle_rad):
                raise ValueError(f"Power Flow result angle for Bus '{bus_id}' must be finite.")
            converted_buses.append(
                EngineeringPowerFlowBusResult(
                    bus_id=bus_id,
                    voltage_pu=voltage_pu,
                    voltage_kv=per_unit.from_pu_voltage(voltage_pu, bases[bus_id]),
                    angle_rad=angle_rad,
                    angle_deg=math.degrees(angle_rad),
                )
            )

        branch_rows: list[EngineeringPowerFlowBranchResult] = []
        transformer_rows: list[EngineeringPowerFlowTransformerResult] = []
        result_base_mva: float | None = None
        if prepared is not None:
            result_base_mva = float(prepared.base_mva)
            voltage_vector = tuple(
                float(vm) * complex(math.cos(float(angle)), math.sin(float(angle)))
                for vm, angle in zip(result.voltage_magnitudes, result.voltage_angles)
            )
            line_flows = LineFlowCalculator.from_prepared(prepared).calculate_all(
                voltage_vector,
                include_out_of_service=True,
            )
            for branch in prepared.branches:
                flow = line_flows[branch.branch_id]
                from_kv = bases[branch.from_bus_id]
                to_kv = bases[branch.to_bus_id]
                from_current_base = PowerFlowResultConverter._current_base_ka(result_base_mva, from_kv)
                to_current_base = PowerFlowResultConverter._current_base_ka(result_base_mva, to_kv)
                branch_rows.append(
                    EngineeringPowerFlowBranchResult(
                        branch_id=branch.branch_id,
                        from_bus_id=branch.from_bus_id,
                        to_bus_id=branch.to_bus_id,
                        in_service=bool(flow.in_service),
                        base_mva=result_base_mva,
                        from_voltage_base_kv=from_kv,
                        to_voltage_base_kv=to_kv,
                        p_from_pu=float(flow.p_from),
                        q_from_pu=float(flow.q_from),
                        p_to_pu=float(flow.p_to),
                        q_to_pu=float(flow.q_to),
                        p_loss_pu=float(flow.p_loss),
                        q_balance_pu=float(flow.q_balance),
                        current_from_pu=float(flow.current_from_magnitude),
                        current_to_pu=float(flow.current_to_magnitude),
                        p_from_mw=float(flow.p_from) * result_base_mva,
                        q_from_mvar=float(flow.q_from) * result_base_mva,
                        p_to_mw=float(flow.p_to) * result_base_mva,
                        q_to_mvar=float(flow.q_to) * result_base_mva,
                        p_loss_mw=float(flow.p_loss) * result_base_mva,
                        q_balance_mvar=float(flow.q_balance) * result_base_mva,
                        current_from_ka=float(flow.current_from_magnitude) * from_current_base,
                        current_to_ka=float(flow.current_to_magnitude) * to_current_base,
                        s_from_mva=math.hypot(float(flow.p_from), float(flow.q_from)) * result_base_mva,
                        s_to_mva=math.hypot(float(flow.p_to), float(flow.q_to)) * result_base_mva,
                        rating_mva=branch.rating_mva,
                        loading_mva=(max(math.hypot(float(flow.p_from), float(flow.q_from)), math.hypot(float(flow.p_to), float(flow.q_to))) * result_base_mva if flow.in_service and branch.rating_mva is not None else None),
                        loading_percent=(100.0 * max(math.hypot(float(flow.p_from), float(flow.q_from)), math.hypot(float(flow.p_to), float(flow.q_to))) * result_base_mva / branch.rating_mva if flow.in_service and branch.rating_mva is not None else None),
                    )
                )

            transformer_flows = TransformerFlowCalculator.from_prepared(prepared).calculate(
                result.voltage_magnitudes,
                result.voltage_angles,
                include_out_of_service=True,
            )
            for transformer in prepared.transformers:
                flow = transformer_flows[transformer.branch_id]
                from_kv = bases[transformer.from_bus_id]
                to_kv = bases[transformer.to_bus_id]
                from_current_base = PowerFlowResultConverter._current_base_ka(result_base_mva, from_kv)
                to_current_base = PowerFlowResultConverter._current_base_ka(result_base_mva, to_kv)
                transformer_rows.append(
                    EngineeringPowerFlowTransformerResult(
                        transformer_id=transformer.branch_id,
                        from_bus_id=transformer.from_bus_id,
                        to_bus_id=transformer.to_bus_id,
                        in_service=bool(flow.in_service),
                        base_mva=result_base_mva,
                        from_voltage_base_kv=from_kv,
                        to_voltage_base_kv=to_kv,
                        tap_ratio=float(flow.tap_ratio),
                        phase_shift_deg=float(flow.phase_shift_deg),
                        p_from_pu=float(flow.p_from),
                        q_from_pu=float(flow.q_from),
                        p_to_pu=float(flow.p_to),
                        q_to_pu=float(flow.q_to),
                        p_loss_pu=float(flow.p_loss),
                        q_loss_pu=float(flow.q_loss),
                        s_from_pu=float(flow.s_from_pu),
                        s_to_pu=float(flow.s_to_pu),
                        current_from_pu=float(flow.i_from_pu),
                        current_to_pu=float(flow.i_to_pu),
                        p_from_mw=float(flow.p_from) * result_base_mva,
                        q_from_mvar=float(flow.q_from) * result_base_mva,
                        p_to_mw=float(flow.p_to) * result_base_mva,
                        q_to_mvar=float(flow.q_to) * result_base_mva,
                        p_loss_mw=float(flow.p_loss) * result_base_mva,
                        q_loss_mvar=float(flow.q_loss) * result_base_mva,
                        s_from_mva=float(flow.s_from_pu) * result_base_mva,
                        s_to_mva=float(flow.s_to_pu) * result_base_mva,
                        current_from_ka=float(flow.i_from_pu) * from_current_base,
                        current_to_ka=float(flow.i_to_pu) * to_current_base,
                        rating_mva=transformer.rating_mva,
                        loading_mva=(max(float(flow.s_from_pu), float(flow.s_to_pu)) * result_base_mva if flow.in_service and transformer.rating_mva is not None else None),
                        loading_percent=(100.0 * max(float(flow.s_from_pu), float(flow.s_to_pu)) * result_base_mva / transformer.rating_mva if flow.in_service and transformer.rating_mva is not None else None),
                    )
                )

        return EngineeringPowerFlowResult(
            numerical_result=result,
            buses=tuple(converted_buses),
            branches=tuple(branch_rows),
            transformers=tuple(transformer_rows),
            base_mva=result_base_mva,
        )


__all__ = [
    "EngineeringPowerFlowBusResult",
    "EngineeringPowerFlowBranchResult",
    "EngineeringPowerFlowTransformerResult",
    "EngineeringPowerFlowResult",
    "PowerFlowResultConverter",
]
