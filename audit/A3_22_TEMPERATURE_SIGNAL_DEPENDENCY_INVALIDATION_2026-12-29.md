# A3.22 — Temperature signal lifecycle dependency invalidation

Date: 2026-12-29  
Status: IMPLEMENTED — SOURCE ONLY; ENGINEERING ACCEPTANCE PENDING  
Canonical baseline: PR #2022 head `5ae1469cb0aa03673c31bdacaa01edc66f99b075`

## Scope delivered
- Confirmed the sensor acquisition and consumer reconciliation read models are read-through; no stale reconciliation cache exists.
- Added TemperatureInstrumentInventoryChanged, a project/activation-scoped semantic event for instrument, interface and alarm-trip inventory changes. Application publishes it for execute, undo and redo with exact before/after changed-collection evidence.
- Added AcquisitionProfileChanged for profile upsert/removal. Bootstrap publishes it only after registry mutation succeeds, with project, activation, profile, sensor source and channel identity.
- Added AcquisitionAdapterChanged for runtime adapter registration/removal. AcquisitionRuntimeService emits the callback after successful registration or removal; Bootstrap publishes the project/activation-scoped event.
- Extended the canonical Instrumentation workspace refresh subscriptions to cover Core sensor identity/network/topology, temperature inventory, acquisition profile, adapter registration, MeasurementChannel configuration, physical wiring, Control component/connection/program/dependency, Protection and project activation/closure changes.
- Each event invalidates only the visible snapshot. A queued Qt refresh re-reads the active Application authorities and verifies that equipment, acquisition, route-health and consumer projections all belong to the same project/activation generation.
- Canonical A3.21 atomic sensor-channel/profile authoring and its producer-identity guard remain unchanged. No engineering configuration, consumer binding or Core data is rewritten.

## Dependency invalidation matrix
| Dependency change | Refresh event |
|---|---|
| RTD/Thermocouple identity create/update/remove or network replacement | ElementCreated / ElementUpdated / ElementRemoved / NetworkChanged / NetworkCommitted |
| Temperature instrument/interface inventory replacement | TemperatureInstrumentInventoryChanged |
| Acquisition profile upsert/removal | AcquisitionProfileChanged |
| Runtime adapter register/unregister | AcquisitionAdapterChanged |
| MeasurementChannel create/update/delete or source reassignment | MeasurementChannelChanged |
| Physical route/carrier/terminal change or disconnection | InstrumentationWiringChanged |
| Control mapping/component/connection changes | ControlProgramChanged / ControlComponent* / ControlConnection* |
| Protection measurement binding/configuration changes | ProtectionChanged |
| Project switch, close or failed transition rollback | ProjectLoaded / ProjectClosed / ProjectTransitionFailed |

## Verification boundary
Source fetch-back and static inspection only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI, keyboard/accessibility or numerical checks were run. Event delivery under worker-thread load, sample freshness refresh cadence, save/reopen, project-switch, undo/redo and engineer acceptance remain pending.
