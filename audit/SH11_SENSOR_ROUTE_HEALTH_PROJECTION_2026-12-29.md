# SH-11 — RTD/Thermocouple route-health projection

Date: 2026-12-29  
Status: IMPLEMENTED — SOURCE ONLY; ENGINEERING ACCEPTANCE PENDING

## Scope
- Immutable Application read models expose canonical Core RTD/Thermocouple terminal identity and active/historical route-health evidence.
- Classifies HEALTHY, DISCONNECTED, OUT_OF_SERVICE, REPLACED, MISSING, STALE and HISTORICAL.
- Incarnation mismatch, missing equipment and historical carriers remain explicit; no identity rebinding, route repair or synthetic SLD nodes.
- Properties Inspector and Instrumentation workspace display physical route health separately from Core terminal attachment.

## Ownership
Core owns equipment and terminal identity. InstrumentationWiringService owns physical continuity. The projection is read-only and creates no engineering records.

## Naming note
This is the supplemental route-health slice. Canonical PR #2022's A3.20 is the sensor acquisition identity and Control signal bridge; this document does not replace or renumber that canonical work.

## Verification boundary
Source fetch-back and static inspection only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run. Persistence, undo/redo and engineer acceptance remain pending.
