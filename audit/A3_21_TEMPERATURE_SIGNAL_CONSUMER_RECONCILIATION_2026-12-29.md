# A3.21 — Temperature sensor to MeasurementChannel and consumer reconciliation

Date: 2026-12-29  
Status: IMPLEMENTED — SOURCE ONLY; ENGINEERING ACCEPTANCE PENDING  
Baseline: current PR #2022 head da02267d6b50feab07d7897e2c216503f367cdf6

## Scope delivered
- Added a read-only Application projection joining TemperatureInstrumentInventory, canonical RTD/Thermocouple terminal and route-health read models, MeasurementChannel configuration/live sample snapshots, and the existing Control/Protection signal-endpoint resolver.
- Direct-sensor mode requires the MeasurementChannel source equipment and exact source terminal to match the declared sensor. Interface modes require the configured interface identity and declared output terminal. Signal type must be TEMPERATURE and the explicit channel unit must match the instrument/interface output unit.
- Each consumer is matched by the exact MeasurementChannel ID and the existing endpoint resolver's canonical ControlSignalMapping or Protection measurement binding, compatibility checks and physical route result. No alternate channel is guessed or substituted.
- Reports configuration reconciliation separately from live sample availability/validity. A matched configuration does not imply valid live telemetry.
- Inspector presents channel/source status, signal/unit, sample validity, route health and each Control/Protection consumer endpoint with diagnostics.
- Projection is project/activation scoped and read-only; it creates no MeasurementChannel, binding, Control component, RelayInput, signal definition or physical route.

## Status semantics
- Channel source: MATCHED, NOT_BOUND, CHANNEL_MISSING, SOURCE_MISMATCH, SIGNAL_TYPE_MISMATCH or UNIT_MISMATCH.
- Consumer set: RESOLVED, UNRESOLVED, AMBIGUOUS or UNBOUND.
- Overall status reports the first blocking source/route/consumer condition, or RECONCILED when all configured consumers resolve and sensor route evidence is healthy.

## Ownership
- Core owns sensor equipment identity, incarnation and terminals.
- InstrumentationWiringService owns physical carrier continuity.
- MeasurementChannelService owns logical channel identity and sample validity.
- ControlSignalMapping and ProtectionProjectConfiguration own their respective consumer bindings.
- The Application composes detached read evidence; the Inspector only displays it.

## Verification boundary
Only GitHub source fetch-back and static source inspection were performed. No tests, imports, compilation, CI/workflows, startup, runtime, GUI, keyboard/accessibility or numerical checks were run. Save/reopen, project-switch, stale-activation, and engineer acceptance remain pending.
