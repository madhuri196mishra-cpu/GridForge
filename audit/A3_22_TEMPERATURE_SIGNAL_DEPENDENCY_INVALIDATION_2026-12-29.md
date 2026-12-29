# A3.22 — Temperature signal lifecycle dependency invalidation

Date: 2026-12-29  
Status: IMPLEMENTED — SOURCE ONLY; ENGINEERING ACCEPTANCE PENDING  
Canonical baseline: PR #2022 head `62460924507c48d9a069d29d20a4faae0d166409`

## Scope delivered
- Confirmed the A3.21 reconciliation is read-through and rebuilds its detached projection on every request; no stale reconciliation cache exists.
- Added TemperatureInstrumentInventoryChanged, a project/activation-scoped semantic event for instrument, interface and alarm-trip inventory changes. Application publishes it for execute, undo and redo with exact before/after changed-collection evidence.
- Added AcquisitionProfileChanged for acquisition-profile upsert/removal. Bootstrap publishes it only after the registry mutation succeeds, with project, activation, profile, sensor source and channel identity.
- Extended the Instrumentation workspace event subscriptions to cover sensor Core identity/network/topology, temperature inventory, acquisition profiles, MeasurementChannel configuration, physical instrumentation wiring, Control component/connection/program/dependency, Protection and project activation/closure.
- Each event invalidates only the visible projection snapshot. A queued Qt refresh re-reads active Application authorities; no engineering configuration, consumer binding or Core data is rewritten.
- Joined canonical A3.20 acquisition profile and producer health evidence into A3.21, preserving the producer identity guard and keeping runtime health distinct from static configuration reconciliation.
- Preserved canonical equipment-local terminal display-index ordering and validation from the latest #2022 head.

## Dependency invalidation matrix
| Dependency change | Refresh event |
|---|---|
| RTD/Thermocouple identity create/update/remove or network replacement | ElementCreated / ElementUpdated / ElementRemoved / NetworkChanged / NetworkCommitted |
| Temperature instrument/interface inventory replacement | TemperatureInstrumentInventoryChanged |
| Acquisition profile upsert/removal | AcquisitionProfileChanged |
| MeasurementChannel create/update/delete or source reassignment | MeasurementChannelChanged |
| Physical route/carrier/terminal change or disconnection | InstrumentationWiringChanged |
| Control mapping/component/connection changes | ControlProgramChanged / ControlComponent* / ControlConnection* |
| Protection measurement binding/configuration changes | ProtectionChanged |
| Project switch, close or failed transition rollback | ProjectLoaded / ProjectClosed / ProjectTransitionFailed |

## Verification boundary
Source fetch-back and static inspection only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI, keyboard/accessibility or numerical checks were run. Event delivery under worker-thread load, acquisition freshness refresh cadence, save/reopen, project-switch, undo/redo and engineer acceptance remain pending.
