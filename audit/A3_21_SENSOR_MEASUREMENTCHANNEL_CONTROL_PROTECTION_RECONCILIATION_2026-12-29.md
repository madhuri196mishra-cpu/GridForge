# A3.21 — Sensor-to-MeasurementChannel and Control/Protection consumer reconciliation

Date: 2026-12-29  
Status: IMPLEMENTED — SOURCE ONLY; ENGINEERING ACCEPTANCE PENDING  
Canonical baseline: PR #2022 head `e9c35c2efd461c47fb26ab7f2fade8ea8433a584`

## Canonical work preserved
- Retained PR #2022's existing `InstrumentationAcquisitionStatusReadModel`, `read_instrumentation_acquisition_status()`, acquisition-profile registry, producer identity guard, runtime adapter status, live channel health, physical instrumentation interface validation and diagnostics.
- Retained canonical `SignalEndpointResolutionReadModel` and `resolve_instrumentation_signal_endpoints()` as the sole Control/Protection consumer resolver. No parallel consumer registry or duplicate Control/Protection mapping was introduced.

## Reconciliation delivered
- Acquisition status now joins exact existing Control/Protection consumer endpoint resolutions to each sensor through the exact MeasurementChannel ID only.
- Consumer records preserve endpoint kind, endpoint ID, owner ID, port, binding/signal identity, status, physical route and diagnostics from the canonical resolver.
- Consumer summary distinguishes NO_CONSUMERS, RESOLVED, UNRESOLVED, AMBIGUOUS and MIXED; it does not infer consumers from equipment names, labels, Control graph geometry or list order.
- For Core-terminal MeasurementChannel sources, the read projection verifies the exact source owner ID, declared equipment type and terminal role against the existing RTD/Thermocouple Core terminal inventory. A mismatch blocks ACQUISITION_READY.
- Interface-based source channels remain separately validated by the existing physical instrumentation source/interface/installation contract; they are not forced into a Core-terminal source model.
- Instrumentation workspace shows the channel, acquisition, exact source terminal, Control/Protection consumers and consumer reconciliation state. Consumer diagnostics are available as cell tooltips.

## Ownership and non-mutation
- Core remains authoritative for sensor equipment identity and terminal roles.
- MeasurementChannelService owns logical channel configuration and sample validity.
- AcquisitionProfileRegistry and AcquisitionRuntimeService own profile and adapter identity.
- The existing signal endpoint resolver reads Control/Protection owners and physical route evidence.
- Application composes detached read-side evidence; UI only presents it.
- No channel, acquisition profile, adapter, signal, Control component, Protection binding, terminal, route or Core object is automatically created, repaired or rebound.

## Verification boundary
Only GitHub source fetch-back and static source inspection were performed. No tests, imports, compilation, CI/workflows, startup, runtime, GUI, keyboard/accessibility or numerical checks were run. Engineer acceptance, save/reopen, project-switch and live consumer lifecycle acceptance remain pending.
