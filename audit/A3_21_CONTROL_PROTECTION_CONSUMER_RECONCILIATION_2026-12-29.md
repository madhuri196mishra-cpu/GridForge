# A3.21-C — Temperature sensor Control/Protection consumer reconciliation

Date: 2026-12-29  
Status: IMPLEMENTED — SOURCE ONLY; ENGINEERING ACCEPTANCE PENDING  
Canonical baseline: PR #2022 head `5ae1469cb0aa03673c31bdacaa01edc66f99b075`

## Canonical work preserved
- Retains canonical A3.20 sensor acquisition identity/Control bridge and A3.21 atomic RTD/Thermocouple MeasurementChannel plus acquisition-profile authoring.
- Reuses canonical `Application.read_instrumentation_acquisition_status()` for project-fenced channel, profile, adapter registration, sample validity and acquisition readiness. Does not duplicate the acquisition-profile registry join or its producer-identity guard.

## Consumer reconciliation delivered
- Added a read-only, project/activation-scoped Application projection joining TemperatureInstrumentInventory, canonical Core sensor terminal and route-health evidence, MeasurementChannel configuration/sample state, and exact Control/Protection consumer endpoint bindings.
- Direct sensor source and terminal references are checked against the declared sensor identity; interface-mode source/terminal references are checked against the declared interface output.
- Consumers are joined by exact MeasurementChannel ID using the existing ControlSignalMapping / Protection measurement-binding endpoint resolver and its compatibility/physical-route evidence. No alternate channel is inferred.
- Properties Inspector and the canonical Instrumentation workspace display channel/source, signal/unit, route health, each Control/Protection endpoint and reconciliation diagnostics alongside canonical acquisition readiness.
- Configuration reconciliation remains separate from live sample availability and canonical acquisition readiness.

## Ownership / non-mutation
Core owns sensor identity and terminals. InstrumentationWiringService owns physical continuity. MeasurementChannelService and AcquisitionProfileRegistry own their respective channel/profile state. ControlSignalMapping and ProtectionProjectConfiguration own their consumer bindings. Application composes detached read evidence; UI only displays it. No channel, profile, signal definition, component, RelayInput, consumer binding or physical route is created or modified by this projection.

## Remaining
- Canonical Control source-picker eligibility filtering to commissioned/valid channels remains a separate acceptance item.
- Engineer acceptance of sensor/interface commissioning, project switch, save/reopen and undo/redo remains pending.

## Verification boundary
Source fetch-back and static source inspection only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI, keyboard/accessibility or numerical checks were run.
