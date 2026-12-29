# A3.25 — Sensor route and Control/Protection consumer reconciliation

Date: 2026-12-29  
Status: IMPLEMENTED — SOURCE ONLY; ENGINEERING ACCEPTANCE PENDING  
Canonical baseline: PR #2022 head `8a9a21411df8f4cc29c83b7f4bcf32033431de75`

## Canonical foundations preserved
- A3.20 sensor acquisition identity and Control signal bridge.
- A3.21 atomic RTD/Thermocouple MeasurementChannel and typed acquisition-profile authoring.
- A3.22 project-fenced sensor acquisition status and producer-health join.
- A3.23 adapter lifecycle events, trusted-clock freshness and generation-fenced diagnostics.
- A3.24 physical source interface, installation and monitored-equipment correlation.
- Existing Instrumentation receiver reconciliation and exact signal endpoint resolver remain authoritative.

## Implementation delivered
- Added immutable Application read models and APIs for RTD/Thermocouple terminal identity and physical route health, including active and historical paths.
- Added a read-only project/activation-scoped consumer reconciliation joining TemperatureInstrumentInventory, exact Core sensor/terminal, route health, MeasurementChannel source/signal/unit/sample and Control/Protection consumer endpoints.
- Direct-sensor terminal identity is matched to the declared Core sensor terminal. Interface-mode source identity and unit are checked against canonical A3.24 physical source/interface/installation validation; the consumer projection does not recreate or infer a physical interface.
- Consumers are joined by exact MeasurementChannel ID through the existing endpoint resolver and canonical ControlSignalMapping / Protection measurement-binding compatibility and physical-route evidence.
- The reconciliation exposes canonical physical_source_status and acquisition status separately from consumer binding status, so physical source validation, producer readiness and downstream endpoint resolution cannot be mistaken for one another.
- Extended Properties Inspector and canonical Instrumentation workspace with route-health, signal/unit and Control/Protection consumer evidence alongside canonical physical source, acquisition and producer-health fields.
- Added TemperatureInstrumentInventoryChanged for inventory execute/undo/redo and AcquisitionProfileChanged for direct profile upsert/removal. Reuses canonical MeasurementChannelChanged and AcquisitionAdapterChanged events for channel and runtime-adapter changes.
- Workspace refresh subscribes to sensor Core/network/topology, temperature inventory, profile, channel, adapter, physical wiring, Control component/connection/program/dependency, Protection and project lifecycle events.
- Equipment, acquisition, route-health and consumer snapshots are checked against the same project ID and activation generation before display.

## Ownership / non-mutation
Core owns equipment and terminal identity. Physical instrumentation owns source interface and installation. InstrumentationWiringService owns carrier continuity. MeasurementChannelService and AcquisitionProfileRegistry own logical channel/profile state. AcquisitionRuntimeService owns adapter registration and AcquisitionHealthService owns producer health. ControlSignalMapping and ProtectionProjectConfiguration own consumer bindings. Application composes detached read evidence; UI only displays it. No Core object, channel, profile, signal, component, RelayInput, consumer binding or physical route is automatically created, rebound, retired or modified by this projection.

## Remaining
- Filter Control signal source pickers to only explicitly commissioned/qualified channels remains separate.
- Sample freshness remains based on the canonical trusted-clock read model and explicit/event-triggered refresh; no new polling cadence is introduced.
- Project-switch, save/reopen, undo/redo, event delivery under worker-thread load and engineer workflow acceptance remain pending.

## Verification boundary
Source fetch-back and static source inspection only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI, keyboard/accessibility or numerical checks were run.
