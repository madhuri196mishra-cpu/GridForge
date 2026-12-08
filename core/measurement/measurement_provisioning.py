# Author: Subhendu Mishra
"""Canonical measurement-channel provisioning boundary.

Application resolves physical secondary terminals. Core validates ownership,
terminal identity and complementary PT/CVT voltage-input pairing before
constructing the logical MeasurementChannel.
"""
from __future__ import annotations

from typing import Any

from core.model import EndpointReference
from core.measurement.measurement_channel import MeasurementChannel, MeasurementSignalType


_SECONDARY_TERMINAL_ROLES = {
    "CT": frozenset({"S1", "S2"}),
    "PT": frozenset({"secondary_a", "secondary_b"}),
    "CVT": frozenset({"X1", "X2"}),
}


class MeasurementProvisioning:
    """Create logical channels from explicitly configured instrument terminals."""

    @staticmethod
    def provision_channel(
        *,
        source: Any,
        source_terminal: Any,
        source_terminal_reference: EndpointReference,
        channel_id: str,
        signal_type: MeasurementSignalType,
        name: str = "",
        secondary_terminal: Any | None = None,
        secondary_terminal_reference: EndpointReference | None = None,
        **channel_kwargs: Any,
    ) -> MeasurementChannel:
        """Provision one channel from an authoritative physical secondary terminal."""
        if not isinstance(source_terminal_reference, EndpointReference):
            raise TypeError("source_terminal_reference must be an EndpointReference.")
        if not source_terminal_reference.is_terminal:
            raise ValueError("source_terminal_reference must identify a terminal.")
        if source is None or not hasattr(source, "id"):
            raise TypeError("source must expose a stable id.")
        source_id = getattr(source, "id")
        if not isinstance(source_id, str) or not source_id.strip():
            raise ValueError("source.id must be a non-empty string.")
        if source_terminal_reference.equipment_id != source_id.strip():
            raise ValueError("source_terminal_reference equipment identity must match source.id.")
        if source_terminal is None:
            raise TypeError("source_terminal must be an authoritative Core Terminal.")
        if getattr(source_terminal, "owner", None) is not source:
            raise ValueError("source_terminal does not belong to the supplied source equipment.")
        terminal_role = getattr(source_terminal, "role", None)
        if terminal_role != source_terminal_reference.terminal_role:
            raise ValueError("source_terminal role must match source_terminal_reference.terminal_role.")

        source_type = str(getattr(source, "element_type", type(source).__name__)).strip().upper()
        expected_roles = _SECONDARY_TERMINAL_ROLES.get(source_type)
        if expected_roles is not None and terminal_role not in expected_roles:
            raise ValueError(
                f"{source_type} measurement channels must be provisioned from a secondary terminal; "
                f"received {terminal_role!r}."
            )

        if (secondary_terminal is None) != (secondary_terminal_reference is None):
            raise ValueError("secondary_terminal and secondary_terminal_reference must be supplied together.")
        if secondary_terminal_reference is not None:
            if source_type not in {"PT", "CVT"}:
                raise ValueError("A paired secondary terminal is supported only for PT/CVT voltage channels.")
            if not isinstance(secondary_terminal_reference, EndpointReference) or not secondary_terminal_reference.is_terminal:
                raise TypeError("secondary_terminal_reference must be a canonical terminal EndpointReference.")
            if secondary_terminal_reference.equipment_id != source_id.strip():
                raise ValueError("Both PT/CVT secondary terminal references must identify the same source.")
            if secondary_terminal_reference.equipment_type != source_terminal_reference.equipment_type:
                raise ValueError("Both PT/CVT secondary terminal references must use the same equipment type.")
            if secondary_terminal_reference.terminal_role == source_terminal_reference.terminal_role:
                raise ValueError("PT/CVT voltage input terminals must be distinct.")
            if getattr(secondary_terminal, "owner", None) is not source:
                raise ValueError("secondary_terminal does not belong to the supplied source equipment.")
            if getattr(secondary_terminal, "role", None) != secondary_terminal_reference.terminal_role:
                raise ValueError("secondary_terminal role must match its canonical reference.")
            expected_pair = {"PT": {"secondary_a", "secondary_b"}, "CVT": {"X1", "X2"}}[source_type]
            if {source_terminal_reference.terminal_role, secondary_terminal_reference.terminal_role} != expected_pair:
                raise ValueError("PT/CVT voltage channel must bind the complete complementary secondary terminal pair.")

        return MeasurementChannel(
            id=channel_id,
            signal_type=signal_type,
            name=name,
            source=source,
            source_terminal=source_terminal_reference,
            secondary_terminal=secondary_terminal_reference,
            **channel_kwargs,
        )


__all__ = ["MeasurementProvisioning"]
