# A3.34 — Transformer ANSI 87T association integration

Date: 2026-12-30

## Baseline and reconciliation

This contribution was reconstructed on the current canonical Engineering Workbench continuation head:

- PR #2022 head at source inspection: `75c3ff937be906fe1c06be161581cf17244e64da`
- Target branch: `balance/engineering-workbench-continuation-2026-12-25`
- New Madhuri implementation branch: `protection/ansi-87t-integrated-reconciliation-2026-12-30`

The older A3.30/A3.31/A3.33 PR branches were not merged wholesale. Their narrowly scoped source was selectively carried onto the current continuation baseline, avoiding stale branch-history reconciliation and preserving the newer canonical service and binding source.

## Integrated source

1. `core/protection/transformer_differential_association.py`
   - Explicit, immutable HV/LV winding-to-CT association resolution.
   - Requires exact transformer and CT incarnation, winding terminal role, CT P1/P2 side and polarity, phase membership, ratio and current direction.
   - Does not infer associations or perform compensation.

2. `core/protection/transformer_differential_association_lifecycle.py`
   - Immutable schema-v1 persisted lifecycle record.
   - ACTIVE/INVALIDATED status, monotonic revision, explicit invalidation reason and SHA-256 snapshot fingerprint.

3. `core/protection/protection_measurement_binding.py`
   - Binding-owned lifecycle persistence, retained history, restoration and explicit invalidation helpers.
   - Uses immutable binding replacement; prior records remain in metadata history.

4. `core/application/services/protection_configuration_service.py`
   - Integrates the A3.30 resolver against the authoritative Core Network and Protection binding registry.
   - Integrates A3.31 record, reconcile and explicit invalidation operations.
   - Exposes `project_transformer_differential_association_readiness()`, combining live resolver output, persisted lifecycle records and the active scheme's current-direction evidence.

5. `core/protection/transformer_differential_association_readiness.py`
   - Read-only per-binding and scheme-level projection with READY, MISSING, STALE, INVALIDATED, AMBIGUOUS and UNQUALIFIED states.
   - Checks exact identities/incarnations, winding and CT side, polarity, phase membership, ratio, current direction and lifecycle fingerprint.
   - Does not write or invalidate lifecycle records.

## Safety boundary

The existing fail-closed transformer ANSI 87 evaluator boundary remains in force. Association readiness is not a transformer differential compensation adapter and does not authorize evaluation. Vector-group/phase compensation, winding ratio normalization, zero-sequence treatment, inrush/overexcitation/CT-saturation supervision, vendor-specific settings, trip logic and breaker operation remain outside this contribution. No transformer compensation sign or matrix is inferred from vector-group clock notation.

Physical commissioning and study-model validation remain distinct. A READY association projection is necessary association evidence only, not proof that the transformer differential scheme is fully validated or operationally commissioned.

## Verification boundary

Source fetch-back only. No tests, imports, compilation, lint, CI/workflows, startup, runtime, GUI, persistence round-trip or numerical checks were run. End-to-end behavior and engineering acceptance remain pending.
