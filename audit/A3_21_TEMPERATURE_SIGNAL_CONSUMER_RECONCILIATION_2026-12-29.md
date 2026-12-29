# A3.21 — Temperature sensor to MeasurementChannel and consumer reconciliation

Date: 2026-12-29  
Status: IMPLEMENTED — SOURCE ONLY; ENGINEERING ACCEPTANCE PENDING  
Canonical baseline: PR #2022 head `62460924507c48d9a069d29d20a4faae0d166409`

## Scope delivered
- Added an immutable, project/activation-scoped Application projection joining TemperatureInstrumentInventory, canonical Core sensor terminal and route-health evidence, MeasurementChannel configuration/live sample, acquisition profile registry, producer health and exact Control/Protection consumer endpoints.
- Direct sensor channels must match the sensor equipment and exact declared terminal. Interface-mode channel source must match the configured interface output terminal; the acquisition profile and producer identity remain tied to the exact Core sensor identity.
- Preserves canonical PR #2022 A3.20 guard: RTD/Thermocouple acquisition profile source and MeasurementChannel producer_id must match the Core sensor identity before the registry activates the profile.
- Reconciliation checks exact acquisition profile source, profile kind, MeasurementChannel association and configuration sensor identity. It separately reports producer identity and trusted producer health (validity, quality, availability, sample age and freshness ceiling).
- Requires TEMPERATURE signal type and explicit unit agreement with the instrument/interface output.
- Joins consumers by exact MeasurementChannel ID and uses the existing ControlSignalMapping / Protection measurement binding resolver, compatibility diagnostics and physical route result. No alternate channel is guessed or substituted.
- Separates static configuration reconciliation from live sample availability/validity and acquisition producer health. A matched configuration does not imply valid current telemetry.
- Properties Inspector and canonical Instrumentation workspace display channel/source, signal/unit, route, acquisition profile, producer identity/health, live sample and Control/Protection consumer evidence.

## Ownership / non-mutation
- Core owns sensor equipment identity, incarnation and terminals.
- InstrumentationWiringService owns physical carrier continuity.
- MeasurementChannelService owns logical channel identity and sample validity.
- AcquisitionProfileRegistry owns typed acquisition profile configuration; AcquisitionHealthService owns producer freshness/diagnostics.
- ControlSignalMapping and ProtectionProjectConfiguration own their consumer bindings.
- Application composes detached read evidence; UI only displays it.
- No MeasurementChannel, acquisition profile, signal definition, Control component, RelayInput, Protection binding, physical route or Core object is automatically created or modified.

## Verification boundary
Only GitHub source fetch-back and static source inspection were performed. No tests, imports, compilation, CI/workflows, startup, runtime, GUI, keyboard/accessibility or numerical checks were run. Save/reopen, project-switch, stale-activation, acquisition-profile authoring and engineer acceptance remain pending.
