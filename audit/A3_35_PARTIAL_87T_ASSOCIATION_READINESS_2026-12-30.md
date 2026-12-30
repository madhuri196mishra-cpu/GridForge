# A3.35 — Partial transformer 87T association readiness

Date: 2026-12-30

## Problem corrected

A3.34's service-level readiness projection called the strict transformer winding-to-CT resolver before invoking the read-only projector. A missing configured ProtectionMeasurementBinding therefore raised an exception and prevented the projector from reporting its defined MISSING state for that member.

## Implementation

- Added an explicit `allow_incomplete` keyword to `resolve_transformer_differential_ct_associations()`; its default is `False`, preserving strict complete-zone behavior for existing callers.
- In partial mode, only absent binding records are skipped. Present records continue through the existing identity, transformer terminal, explicit association metadata, CT incarnation, service-state, ratio, polarity, phase and current-direction validation.
- The strict HV/LV presence and phase-set equality checks remain enabled by default and are bypassed only in partial diagnostic mode.
- `ProtectionConfigurationService.resolve_transformer_differential_ct_associations()` exposes the same opt-in keyword.
- The read-only readiness service opts into partial mode and sends the actual available associations and bindings to the readiness projector. It does not synthesize missing bindings or association evidence.
- The register records this correction.

## Safety boundary

This change improves diagnostic visibility only. It does not weaken strict resolver defaults, validate incomplete zones, write lifecycle records, repair associations, qualify commissioning evidence or enable transformer ANSI 87 evaluation. Invalid evidence on a present binding remains fail-closed. Physical commissioning and study-model validation remain distinct.

## Verification boundary

Source fetch-back only. No tests, imports, compilation, lint, CI/workflows, startup, runtime, GUI, persistence round-trip or numerical checks were run.
