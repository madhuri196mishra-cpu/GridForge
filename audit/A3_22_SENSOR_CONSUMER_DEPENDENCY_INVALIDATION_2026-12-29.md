# A3.22 — Sensor acquisition and consumer dependency invalidation

Date: 2026-12-29  
Status: IMPLEMENTED — SOURCE ONLY; ENGINEERING ACCEPTANCE PENDING  
Canonical baseline: PR #2022 head `e9c35c2efd461c47fb26ab7f2fade8ea8433a584`

## Scope delivered
- Added `AcquisitionProfileChanged` with project ID, activation generation, exact profile/source/channel identities and upsert/remove operation. Bootstrap publishes it only after successful registry mutation.
- Added `TemperatureInstrumentInventoryChanged` with exact changed collections and project/activation provenance. Application publishes it for execute, undo and redo by comparing immutable before/after inventory snapshots.
- Extended Instrumentation workspace subscriptions to include sensor Core equipment/network/topology, temperature inventory, MeasurementChannel, acquisition adapter/profile, physical instrumentation wiring, Control component/connection/dependency/program, Protection and project activation/closure events.
- These events refresh the visible projection only. The joined read model is rebuilt from the active Application authorities; event handling does not mutate sensor identity, MeasurementChannel, acquisition profile, Control or Protection bindings.

## Dependency invalidation matrix
| Dependency | Refresh event |
|---|---|
| RTD/Thermocouple Core identity and terminal topology | ElementCreated / ElementUpdated / ElementRemoved / NetworkChanged / NetworkCommitted / TopologyChanged |
| Temperature instrument/interface inventory | TemperatureInstrumentInventoryChanged |
| MeasurementChannel configuration/source | MeasurementChannelChanged |
| Acquisition profile registration/removal | AcquisitionProfileChanged |
| Runtime adapter registration/removal | AcquisitionAdapterChanged |
| Physical wiring/terminal/carrier route | InstrumentationWiringChanged |
| Control components/connections/dependencies/program | ControlComponent* / ControlConnection* / ControlDependency* / ControlProgramChanged |
| Protection measurement/configuration | ProtectionChanged |
| Project activation/closure/rollback | ProjectLoaded / ProjectClosed / ProjectTransitionFailed |

## Verification boundary
Source fetch-back and static inspection only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI, keyboard/accessibility or numerical checks were run. Worker-thread event delivery, acquisition freshness refresh cadence, save/reopen, undo/redo, project-switch and engineer acceptance remain pending.
