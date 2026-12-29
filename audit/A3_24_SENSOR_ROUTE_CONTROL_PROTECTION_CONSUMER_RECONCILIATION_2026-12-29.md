# A3.24 — Sensor route and Control/Protection consumer reconciliation

Date: 2026-12-29  
Status: IMPLEMENTED — SOURCE ONLY; ENGINEERING ACCEPTANCE PENDING  
Canonical baseline: PR #2022 head `748839e287e693a1175b9c454fff2f9f210dc021`

## Canonical foundations preserved
- A3.20 canonical sensor acquisition identity and Control signal bridge.
- A3.21 atomic RTD/Thermocouple MeasurementChannel and typed acquisition-profile authoring.
- A3.22 project-fenced sensor acquisition status join, including exact Core sensor, channel, profile, adapter and sample status.
- A3.23 adapter lifecycle events, trusted-clock producer health, sample age and generation-fenced diagnostic history.
- Existing Instrumentation receiver reconciliation and exact signal endpoint resolver remain authoritative.

## Implementation delivered
- Added immutable Application read models and read APIs for RTD/Thermocouple terminal identity and physical route health, including active and historical paths.
- Added a read-only project/activation-scoped consumer reconciliation joining TemperatureInstrumentInventory, exact Core sensor/terminal, physical route health, MeasurementChannel source/signal/unit/sample and Control/Protection consumer endpoint resolution.
- Direct-sensor source/terminal references must match the declared sensor identity. Interface-mode references must match the declared interface and output terminal. No alternate channel or interface is inferred.
- Consumers are joined by exact MeasurementChannel ID through the existing endpoint resolver and canonical ControlSignalMapping / Protection measurement-binding compatibility and physical-route evidence.
- Extended Properties Inspector and the canonical Instrumentation workspace with route-health, signal/unit and Control/Protection consumer evidence alongside the canonical A3.22 acquisition status and A3.23 adapter/producer health.
- Added TemperatureInstrumentInventoryChanged for inventory execute/undo/redo and AcquisitionProfileChanged for direct profile upsert/removal. Reuses canonical MeasurementChannelChanged and AcquisitionAdapterChanged events for channel and runtime-adapter changes.
- Workspace refresh now subscribes to sensor Core/network/topology, temperature inventory, profile, channel, adapter, physical wiring, Control component/connection/program/dependency, Protection and project lifecycle events.
- Equipment, acquisition, route-health and consumer snapshots are checked against the same project ID and activation generation before display.

## Ownership / non-mutation
Core owns equipment and terminal identity. InstrumentationWiringService owns physical continuity. MeasurementChannelService and AcquisitionProfileRegistry own logical channel/profile state. AcquisitionRuntimeService owns adapter registration and AcquisitionHealthService owns producer health. ControlSignalMapping and ProtectionProjectConfiguration own their consumer bindings. Application composes detached read evidence; UI only displays it. No Core object, channel, profile, signal, component, RelayInput, consumer binding or physical route is automatically created, rebound, retired or modified by this projection.

## Remaining
- Filter Control signal source pickers to only explicitly commissioned/qualified channels remains separate.
- Sample freshness remains based on the canonical trusted-clock read model and explicit/event-triggered refresh; no new polling cadence is introduced.
- Project-switch, save/reopen, undo/redo, event delivery under worker-thread load and engineer workflow acceptance remain pending.

## Verification boundary
Source fetch-back and static source inspection only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI, keyboard/accessibility or numerical checks were run.
