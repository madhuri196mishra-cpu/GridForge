# A3.22 — Temperature signal lifecycle dependency invalidation

Date: 2026-12-29  
Status: IMPLEMENTED — SOURCE ONLY; ENGINEERING ACCEPTANCE PENDING  
Canonical baseline: PR #2022 head `2a15e4555c9edaaa8706dd0f6c9e3b6489fabd40`

## Scope delivered
- Confirmed the A3.21 Application reconciliation is read-through and rebuilds its detached projection on every request; no stale reconciliation cache exists.
- Added `TemperatureInstrumentInventoryChanged`, a project/activation-scoped semantic event for inventory changes to instruments, interfaces and alarm-trip bindings.
- Application publishes the event after successful inventory commands and their undo/redo history operations, using exact before/after collection comparison and command correlation/causation.
- Extended the Instrumentation workspace refresh subscriptions to cover temperature inventory, MeasurementChannel, physical instrumentation wiring, Control component/connection/program/dependency, Protection, Core equipment/network/topology and project activation/closure changes.
- Refresh requests remain queued through the workspace Qt signal; each refresh re-reads the active Application snapshots. No consumer binding or engineering configuration is rewritten.
- Reconciled the latest canonical equipment-local terminal display-index addition by supplying its 1-based terminal order in ReadService.

## Dependency invalidation matrix
| Dependency change | Refresh event |
|---|---|
| RTD/Thermocouple identity create/update/remove or network replacement | ElementCreated / ElementUpdated / ElementRemoved / NetworkChanged / NetworkCommitted |
| Temperature instrument/interface inventory replacement | TemperatureInstrumentInventoryChanged |
| MeasurementChannel create/update/delete or source reassignment | MeasurementChannelChanged |
| Physical route/carrier/terminal change or disconnection | InstrumentationWiringChanged |
| Control mapping/component/connection changes | ControlProgramChanged / ControlComponent* / ControlConnection* |
| Protection measurement binding/configuration changes | ProtectionChanged |
| Project switch, close or failed transition rollback | ProjectLoaded / ProjectClosed / ProjectTransitionFailed |

## Ownership and safety
- The reconciliation remains a detached, read-only Application projection.
- MeasurementChannel configuration/sample validity remains owned by MeasurementChannelService.
- Physical continuity remains owned by InstrumentationWiringService.
- Control and Protection continue to own their respective consumer bindings.
- Events invalidate only the visible projection snapshot; they do not invalidate, delete or rewrite authoritative engineering data.
- Execute, undo and redo all publish the same semantic inventory event contract.

## Verification boundary
Source fetch-back and static inspection only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI, keyboard/accessibility or numerical checks were run. Event delivery under worker-thread load, save/reopen, project-switch, undo/redo and engineer acceptance remain pending.
