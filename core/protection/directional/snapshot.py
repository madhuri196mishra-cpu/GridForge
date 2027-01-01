"""Opaque, immutable ANSI 67 measurement-cycle snapshot contract.

Only the active ProtectionRuntime issuance path creates accepted instances.
The issuer capability is carried by the snapshot and checked against the
capability attached to the Application-created ProtectionContext.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any

_DIRECTIONAL_SNAPSHOT_SEAL = object()


def directional_reference_basis_id(channel: Any) -> str:
    """Return a strict identity for the physical and configured channel basis."""
    source = getattr(channel, "source", None)
    source_id = getattr(source, "id", None)
    if not isinstance(source_id, str) or not source_id.strip():
        raise ValueError("Directional measurement channel requires a canonical physical source identity.")
    source_type_value = getattr(source, "TYPE", getattr(source, "element_type", type(source).__name__))
    source_type = str(getattr(source_type_value, "value", source_type_value)).strip().upper()
    signal_value = getattr(channel, "signal_type", None)
    signal_type = str(getattr(signal_value, "value", signal_value)).strip().upper()
    if signal_type == "VOLTAGE" and source_type not in {"PT", "CVT"}:
        raise ValueError("ANSI 67 voltage reference must originate from a canonical PT or CVT.")
    if signal_type == "CURRENT" and source_type != "CT":
        raise ValueError("ANSI 67 current reference must originate from a canonical CT.")
    if signal_type not in {"VOLTAGE", "CURRENT"}:
        raise ValueError("ANSI 67 reference basis supports only CT current and PT/CVT voltage channels.")
    expected_unit = "V" if signal_type == "VOLTAGE" else "A"
    if str(getattr(channel, "unit", "")).strip().upper() != expected_unit:
        raise ValueError(f"ANSI 67 {signal_type.lower()} reference must use canonical {expected_unit} units.")
    if getattr(source, "in_service", None) is not True:
        raise ValueError("ANSI 67 physical instrument must remain in service.")

    source_terminal = getattr(channel, "source_terminal", None)
    return_terminal = getattr(channel, "secondary_terminal", None)
    source_role = str(getattr(source_terminal, "terminal_role", "")).strip().upper()
    return_role = str(getattr(return_terminal, "terminal_role", "")).strip().upper() if return_terminal is not None else ""
    phase_value = getattr(channel, "phase", None)
    phase = str(getattr(phase_value, "value", phase_value)).strip().upper()
    unit = str(getattr(channel, "unit", "")).strip().upper()
    channel_id = getattr(channel, "id", None)
    if not isinstance(channel_id, str) or not channel_id.strip() or not source_role or not phase or not unit:
        raise ValueError("Directional reference basis lacks channel, terminal, phase or unit identity.")
    if signal_type == "VOLTAGE" and not return_role:
        raise ValueError("Directional PT/CVT voltage requires an ordered two-terminal secondary reference.")

    scale_value, polarity_value = getattr(channel, "scale", None), getattr(channel, "polarity", None)
    for name, value in (("channel scale", scale_value), ("channel polarity", polarity_value)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
            raise ValueError(f"Directional {name} must be an explicit finite real value.")
    scale, channel_polarity = float(scale_value), float(polarity_value)
    source_polarity_value = getattr(source, "polarity", None)
    source_polarity = str(getattr(source_polarity_value, "value", source_polarity_value) or "").strip().upper()
    ratio_value = getattr(source, "ratio", getattr(source, "voltage_ratio", None))
    if isinstance(ratio_value, bool) or not isinstance(ratio_value, (int, float)) or not math.isfinite(float(ratio_value)) or float(ratio_value) <= 0.0:
        raise ValueError("Directional physical instrument ratio must be explicit, finite and positive.")
    ratio = float(ratio_value)
    displacement_value = getattr(source, "phase_displacement_deg", None)
    displacement = None
    if source_type == "PT":
        if isinstance(displacement_value, bool) or not isinstance(displacement_value, (int, float)) or not math.isfinite(float(displacement_value)):
            raise ValueError("Directional PT requires an explicit finite signed phase-displacement setting.")
        displacement = float(displacement_value)
    if source_type == "CT" and source_polarity not in {"P1_P2", "P2_P1"}:
        raise ValueError("Directional CT requires explicit P1_P2 or P2_P1 physical polarity.")
    if source_type == "CVT" and source_polarity not in {"NORMAL", "REVERSED"}:
        raise ValueError("Directional CVT requires explicit NORMAL or REVERSED physical polarity.")
    if source_type == "CT" and source_role not in {"S1", "S2", "SECONDARY_A", "SECONDARY_B"}:
        raise ValueError("Directional CT channel must identify its physical secondary terminal.")
    if source_type == "PT" and (source_role, return_role) not in {
        ("SECONDARY_A", "SECONDARY_B"), ("SECONDARY_B", "SECONDARY_A"), ("X1", "X2"), ("X2", "X1")
    }:
        raise ValueError("Directional PT channel must identify its ordered secondary terminal pair.")
    if source_type == "CVT" and (source_role, return_role) not in {("X1", "X2"), ("X2", "X1")}:
        raise ValueError("Directional CVT channel must identify its ordered X1/X2 secondary pair.")

    endpoint_fields = (("p1_endpoint", "p2_endpoint") if source_type == "CT" else
                       ("primary_a_endpoint", "primary_b_endpoint") if source_type == "PT" else
                       ("h1_endpoint", "h2_endpoint"))
    def endpoint_identity(name: str) -> str:
        endpoint = getattr(source, name, None)
        if endpoint is None:
            raise ValueError(f"Directional {source_type} is missing physical endpoint {name}.")
        values = (getattr(endpoint, "equipment_id", None), getattr(endpoint, "terminal_role", None),
                  getattr(endpoint, "id", None), type(endpoint).__name__)
        return ":".join(str(value or "") for value in values)
    primary_identity = tuple(endpoint_identity(name) for name in endpoint_fields)
    return "|".join((source_type, source_id, channel_id, source_role, return_role, phase, unit,
                     format(scale, ".17g"), format(channel_polarity, ".17g"), source_polarity,
                     format(ratio, ".17g"), "" if displacement is None else format(displacement, ".17g"),
                     *primary_identity))


@dataclass(frozen=True, slots=True)
class _AuthoritativeDirectionalSnapshot:
    _seal: object
    _issuer: object
    element_id: str
    voltage_value: complex
    current_value: complex
    voltage_angle: float
    current_angle: float
    voltage_channel_id: str
    current_channel_id: str
    voltage_channel_identity: int
    current_channel_identity: int
    sample_timestamp: float
    sample_timestamp_domain: str
    acquisition_frame_id: str
    voltage_reference_basis_id: str
    current_reference_basis_id: str
    current_phase: str
    voltage_phase_pair: str
    characteristic: str
    forward_angle_deg: float
    operating_tolerance_deg: float
    voltage_sample_sequence: Any
    current_sample_sequence: Any
    project_id: str
    activation_generation: int
    configuration_identity: int
    runtime_identity: int
    # Present only for detached Protection Study scenario phasors. These are
    # calculated study quantities, not live telemetry/acquisition frames.
    scenario_id: str | None = None
    topology_revision: int | None = None

__all__ = []
