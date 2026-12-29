"""Read-only Instrumentation workspace picker adapter for canonical sensor terminals.

This module contains no widgets and owns no equipment, terminal, or wiring state.
It translates the Application read model into stable selection rows and typed
WiringTerminalReference values for the existing instrumentation authoring flow.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from core.application.read_models import TemperatureSensorTerminalReadModel
from core.model.instrument_wiring import WiringTerminalReference


@dataclass(frozen=True, slots=True)
class InstrumentationTerminalChoice:
    project_id: str
    activation_generation: int
    equipment_id: str
    equipment_incarnation_id: str
    equipment_type: str
    equipment_name: str
    terminal_role: str
    terminal_order: int
    configuration: str
    in_service: bool
    connected: bool

    @property
    def canonical_identity(self) -> tuple[str, str]:
        return self.equipment_id, self.terminal_role

    @property
    def label(self) -> str:
        return f"{self.equipment_name} · {self.terminal_role}"

    @property
    def availability(self) -> str:
        return "AVAILABLE" if self.in_service else "OUT_OF_SERVICE"

    def to_reference(self) -> WiringTerminalReference:
        if not self.in_service:
            raise ValueError("Out-of-service sensor terminals cannot be selected for a new physical route.")
        return WiringTerminalReference(
            equipment_id=self.equipment_id,
            terminal_role=self.terminal_role,
            designation=f"{self.equipment_name}:{self.terminal_role}",
        )


class InstrumentationSensorTerminalPickerAdapter:
    """Project-scoped selection adapter; all identity remains Application/Core-owned."""

    def choices(
        self,
        read_models: Iterable[TemperatureSensorTerminalReadModel],
        *,
        project_id: str,
        activation_generation: int,
        include_out_of_service: bool = True,
    ) -> tuple[InstrumentationTerminalChoice, ...]:
        if not isinstance(project_id, str) or not project_id.strip():
            raise ValueError("project_id must be non-empty.")
        if isinstance(activation_generation, bool) or not isinstance(activation_generation, int) or activation_generation < 1:
            raise ValueError("activation_generation must be positive.")
        records = tuple(read_models)
        if any(not isinstance(item, TemperatureSensorTerminalReadModel) for item in records):
            raise TypeError("read_models must contain TemperatureSensorTerminalReadModel values.")
        if any(item.project_id != project_id or item.activation_generation != activation_generation for item in records):
            raise ValueError("Sensor terminal read model belongs to a different project activation; refresh before selecting.")
        identities = tuple(item.canonical_identity for item in records)
        if len(identities) != len(set(identities)):
            raise ValueError("Sensor terminal read model contains duplicate canonical identities.")
        choices = (
            InstrumentationTerminalChoice(
                project_id=item.project_id,
                activation_generation=item.activation_generation,
                equipment_id=item.equipment_id,
                equipment_incarnation_id=item.equipment_incarnation_id,
                equipment_type=item.equipment_type,
                equipment_name=item.equipment_name,
                terminal_role=item.terminal_role,
                terminal_order=item.terminal_order,
                configuration=item.configuration,
                in_service=item.in_service,
                connected=item.connected,
            )
            for item in records
            if include_out_of_service or item.in_service
        )
        return tuple(sorted(choices, key=lambda item: (item.equipment_type, item.equipment_name.casefold(), item.terminal_order, item.equipment_id)))

    def resolve_selection(
        self,
        choice: InstrumentationTerminalChoice,
        current_read_models: Iterable[TemperatureSensorTerminalReadModel],
        *,
        project_id: str,
        activation_generation: int,
    ) -> WiringTerminalReference:
        if not isinstance(choice, InstrumentationTerminalChoice):
            raise TypeError("choice must be an InstrumentationTerminalChoice.")
        if choice.project_id != project_id or choice.activation_generation != activation_generation:
            raise ValueError("Selected terminal belongs to a stale project activation; refresh the picker.")
        current = tuple(item for item in current_read_models if isinstance(item, TemperatureSensorTerminalReadModel))
        matches = tuple(
            item for item in current
            if item.project_id == project_id
            and item.activation_generation == activation_generation
            and item.equipment_id == choice.equipment_id
            and item.terminal_role == choice.terminal_role
            and item.equipment_incarnation_id == choice.equipment_incarnation_id
        )
        if len(matches) != 1:
            raise ValueError("Selected sensor terminal is missing, replaced or ambiguous; refresh before selecting.")
        current_item = matches[0]
        if not current_item.in_service:
            raise ValueError("Selected sensor is out of service; no physical route endpoint was created.")
        return WiringTerminalReference(
            equipment_id=current_item.equipment_id,
            terminal_role=current_item.terminal_role,
            designation=f"{current_item.equipment_name}:{current_item.terminal_role}",
        )


__all__ = ["InstrumentationTerminalChoice", "InstrumentationSensorTerminalPickerAdapter"]
