# A3.36 — Typed transformer ANSI 87T compensation and supervision evidence contract

Date: 2026-12-30
Baseline: canonical PR #2022 head `30c49567f5920dca9a1df678e030788154c14c55`.

## Source findings

- `DifferentialProtectionSchemeConfiguration` persists generic phase-compensation degrees and differential characteristic settings, but these fields do not themselves establish a transformer-specific compensation convention or its engineering provenance.
- The generic differential kernel accepts fundamental-frequency RMS complex current phasors already normalized to a common declared relay reference basis. Transformer compensation, waveform supervision and trip logic are outside that kernel.
- The Core Transformer is an authoritative two-terminal model with explicit winding connection, terminal role, grounding, vector-group and zero-sequence evidence fields. The current transformer model does not authorize tertiary winding inference.
- CT Core owns rated primary/secondary current and physical P1/P2 polarity. The association work in A3.34 supplies explicit winding-to-CT identity evidence, but does not determine relay compensation semantics.

## Implementation

Added `core/protection/transformer_differential_adapter_contract.py`.

### Compensation convention
The immutable schema-v1 contract requires:
- exact transformer identity and equipment incarnation;
- explicit HV/LV winding order;
- explicit phase sequence and zone-positive current direction;
- primary-ampere common relay basis;
- explicit CT polarity application ownership, preventing an implicit double correction;
- declared phase-shift sign and ratio-normalization conventions;
- explicit zero-sequence treatment;
- references for vector-group, solver current-reference, winding-connection and grounding evidence.

No clock-position-to-relay-sign mapping or compensation matrix is generated.

### Supervision evidence
Exactly one record is required for each of:
- inrush;
- overexcitation;
- CT saturation.

A CONFIGURED record must cite a settings profile, vendor evidence and profile revision. NOT_APPLICABLE_APPROVED must cite approval evidence and a rationale. REQUIRED_MISSING and UNQUALIFIED do not count as complete evidence. Thresholds, harmonics, timers, restraint algorithms and vendor settings remain opaque and are not invented by this contract.

### Evidence-completeness boundary
`evidence_complete` reports only whether all three supervision records are either CONFIGURED or explicitly approved not-applicable. It does not mean the adapter is validated, commissioned, execution-ready or authorized to call the generic differential kernel.

## Ownership and exclusions

- This is a pure Core contract module; it does not mutate Transformer, CT, Network, Protection scheme, bindings or breaker state.
- It does not call the generic differential kernel, compute phasors, normalize currents, perform phase compensation, simulate CT saturation, or make trip decisions.
- It does not alter the existing generic `phase_compensation_degrees` field or treat that field as validated transformer compensation.
- The transformer ANSI 87 fail-closed boundary remains unchanged.
- Physical commissioning evidence and study-model validation remain distinct.

## Verification boundary

Source inspection and fetch-back only. No tests, imports, compilation, lint, CI/workflows, startup, runtime, GUI, persistence round-trip or numerical checks were run.
