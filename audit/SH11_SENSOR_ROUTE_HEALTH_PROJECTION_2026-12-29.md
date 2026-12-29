# SH-11 — RTD/Thermocouple route-health projection

Date: 2026-12-29  
Status: IMPLEMENTED — SOURCE ONLY; ENGINEERING ACCEPTANCE PENDING

## Scope
- Immutable Application read models expose canonical Core RTD/Thermocouple terminal identity and active/historical route-health evidence.
- Classifies HEALTHY, DISCONNECTED, OUT_OF_SERVICE, REPLACED, MISSING, STALE and HISTORICAL.
- Incarnation mismatch, missing equipment and historical carriers remain explicit; no identity rebinding, route repair or synthetic SLD nodes.
- Properties Inspector and canonical Instrumentation workspace display physical route health separately from Core terminal attachment and acquisition readiness.

## Canonical alignment
This supplemental route-health projection preserves canonical #2022 A3.20 acquisition identity/Control bridge, A3.21 atomic channel/profile authoring, A3.22 acquisition-status join and A3.23 adapter lifecycle/producer health. It does not duplicate those authorities.

## Verification boundary
Source fetch-back and static inspection only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run. Persistence, undo/redo and engineer acceptance remain pending.
