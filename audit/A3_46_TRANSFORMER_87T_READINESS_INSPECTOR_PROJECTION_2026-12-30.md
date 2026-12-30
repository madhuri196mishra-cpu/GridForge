# A3.46 — Transformer 87T readiness and Inspector projection

Date: 2026-12-30
Canonical baseline: PR #2022 latest head `d3437f838475f826b14e6a365927f58d11275beb`.
Prerequisites: A3.43–A3.45 transformer 87T commissioning evidence, approval persistence and live evidence provider, selectively reconstructed onto this baseline.

## Read-only projection

- Added immutable `TransformerDifferentialCommissioningReadModel` and `TransformerDifferentialCommissioningReadService`.
- Projects three separate state dimensions:
  - `association_status`: exact winding-to-CT association readiness;
  - `live_evidence_status`: whether the authoritative live transformer/topology/CT/compensation/supervision snapshot can be built;
  - `approval_status`: current approval/revocation status verified against the trusted provider, or `NOT_CONFIGURED` if the organisational authorization provider is not supplied.
- Includes evidence revision/fingerprint and exact transformer/incarnation/topology identity when a complete live snapshot is available. Missing or stale evidence is surfaced as diagnostics rather than inferred.
- Every read model explicitly carries `execution_authorized=False`. It is not a relay decision, trip permit, breaker command, or operational readiness claim.

## Application and composition

- Added `Application.read_transformer_differential_commissioning(scheme_id)`.
- Added `Application.read_transformer_differential_commissioning_schemes()`, returning a project-scoped immutable projection for each transformer differential scheme and rechecking project activation identity before returning.
- The composition root exposes association lifecycle projection even without an approval authorization provider.
- Live evidence projection is independently available only when an explicit authoritative transformer revision provider is supplied. Approval/revocation commands remain registered only when both transformer revision and trusted organisational identity providers are supplied.
- The explicit transformer revision provider is forwarded through project recovery.

## UI

- Protection Inspector now displays the project-wide transformer 87T association, live-evidence and approval statuses, including diagnostics.
- Protection Diagnostics includes the same distinct status dimensions.
- The status is read-only; no new edit, commission, approve, trip or breaker action is presented.
- Existing Protection relay/element selection and settings editor remain unchanged.

## Reconciliation and verification

- Refetched canonical PR #2022. Its head advanced from the previous A3.45 baseline `6cdafafee392d83a33446561250a45143b964a8d` to `20c2f6e4420d0cd2ff4ff9b6b1d0dd1235f5568d` (refreshed twice during the work batch; the final contribution branch is based on the latest fetched head).
- A3.43–A3.45 unique modules were selectively reconstructed on the new head; shared Application/bootstrap files were patched against current source rather than wholesale copied.
- Source fetch-back and Git compare only. No tests, imports, compilation, lint, CI, workflows, startup, runtime, GUI, persistence round-trip, numerical checks or protection execution were run.
- Draft contribution; engineering review and acceptance remain pending.
