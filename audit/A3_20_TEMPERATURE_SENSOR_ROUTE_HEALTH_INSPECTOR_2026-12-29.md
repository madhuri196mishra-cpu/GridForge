# A3.20 — RTD/Thermocouple route-health Inspector projection

Date: 2026-12-29  
Status: IMPLEMENTED — SOURCE ONLY; ENGINEERING ACCEPTANCE PENDING  
Continuation: canonical PR #2022

## Scope delivered
- Added immutable TemperatureSensorRouteHealthReadModel and an Application-owned read-only route-health catalogue for canonical RTD/Thermocouple terminals.
- Classified route evidence as HEALTHY, DISCONNECTED, OUT_OF_SERVICE, REPLACED, MISSING, STALE or HISTORICAL.
- Active physical routes are distinguished from retired/replaced carrier history; unqualified or mismatched incarnation references are never silently rebound.
- Exposed the projection through Application and rendered it in the existing Properties Inspector.
- No route, Core object, terminal reference, MeasurementChannel or inventory record is changed by the projection.

## Verification boundary
Source fetch-back and static inspection only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run. Persistence round-trip, undo/redo, project-switch and engineer acceptance remain pending.
