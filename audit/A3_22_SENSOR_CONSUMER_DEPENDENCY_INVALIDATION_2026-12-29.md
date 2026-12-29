# A3.22 — Sensor acquisition and consumer dependency invalidation

Date: 2026-12-29  
Status: IMPLEMENTED — SOURCE ONLY; ENGINEERING ACCEPTANCE PENDING  
Canonical baseline: PR #2022 head `61a6778d5936bfdffe8b7c514c66939484893451`

## Canonical baseline preserved
- The current #2022 baseline already contains the A3.21 read-only temperature sensor / MeasurementChannel / route-health / Control-Protection consumer reconciliation.
- The Instrumentation workspace already renders that joined projection. This contribution does not duplicate its read model, route resolver or consumer resolver.
- Existing `TemperatureInstrumentInventoryChanged`, `InstrumentationWiringChanged`, `MeasurementChannelChanged`, `AcquisitionAdapterChanged`, `ProtectionChanged` and Control semantic events remain authoritative.

## Scope delivered
- Added `AcquisitionProfileChanged`, carrying exact profile, Core source, MeasurementChannel, project and activation identities.
- Bootstrap publishes the event after successful acquisition-profile upsert and removal, after verifying the registry belongs to the active project activation.
- Atomic `measurement.create_temperature_channel` command execution, undo and redo publish the same profile invalidation alongside the existing MeasurementChannelChanged event.
- Extended the Instrumentation workspace subscriptions to include physical instrumentation wiring, Protection configuration and Control component/connection/dependency/program changes, plus acquisition profile and temperature instrument inventory changes.
- Existing Core equipment/network/topology, MeasurementChannel, acquisition adapter and project lifecycle subscriptions are retained.
- Event-triggered refresh remains queued through the workspace Qt signal and rebuilds the read-only projection from current Application authorities.

## Dependency invalidation matrix
| Dependency owner | Refresh event |
|---|---|
| Core sensor identity / terminal topology | ElementCreated / ElementUpdated / ElementRemoved / NetworkChanged / NetworkCommitted / TopologyChanged |
| Temperature instrument, interface, receiver input, calibration and alarm-trip inventory | TemperatureInstrumentInventoryChanged |
| MeasurementChannel configuration / source identity | MeasurementChannelChanged |
| Typed acquisition profile upsert/removal or atomic channel-profile command history | AcquisitionProfileChanged |
| Runtime acquisition adapter registration | AcquisitionAdapterChanged |
| Physical cable-core / panel-wire / terminal / carrier changes | InstrumentationWiringChanged |
| Control components, connections, dependencies and programs | ControlComponent* / ControlConnection* / ControlDependency* / ControlProgramChanged |
| Protection configuration and measurement binding | ProtectionChanged |
| Project activation, closure and failed transition | ProjectLoaded / ProjectClosed / ProjectTransitionFailed |

## Ownership and non-mutation
- The event bus transports semantic change facts only.
- The workspace invalidates presentation and re-reads Application projections; it does not mutate sensor, channel, profile, adapter, wiring, Control or Protection records.
- Physical continuity, logical channel validity and consumer binding remain separate authorities.

## Verification boundary
Only GitHub source fetch-back and static inspection were performed. No tests, imports, compilation, CI/workflows, startup, runtime, GUI, keyboard/accessibility or numerical checks were run. Worker-thread delivery, live acquisition freshness refresh cadence, save/reopen, undo/redo, project-switch and engineer acceptance remain pending.
