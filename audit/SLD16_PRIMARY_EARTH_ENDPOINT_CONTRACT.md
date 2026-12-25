# SLD-16 — PT/CVT primary local-earth endpoint contract

**Status:** design contract proposal; implementation remains blocked pending engineering review.  
**Baseline:** PR #2022 head `fc0d9536c123018fe2bf64e1c93e280bee4ceaa1`; this document is carried on the SLD-16 register-reconciliation branch after PR #2031.  
**Scope:** PT/CVT primary phase-to-earth endpoint semantics only. This document does not enable phase-to-earth insertion or claim solver support.

## 1. Existing contracts confirmed in source

- PT/CVT insertion already requires two distinct canonical primary endpoints and explicit phase-to-phase or phase-to-neutral conductor roles.
- `VoltageInstrumentMeasurementAssociation` retains both primary terminal references, their resolved lead components, network endpoints and A/B/C/N roles.
- `InstrumentPrimaryPath` currently requires two Bus identities for PT/CVT paths and preserves distinct primary attachment components.
- The phase-domain graph already distinguishes `EARTH_NODE` from `EARTH_REFERENCE`; it rejects implicit continuity to earth and validates explicit earth-return/bond/ground-electrode semantics.
- `PhaseDomainConnection` stores complex impedance in ohms and a `source_reference` identifier.
- Connectivity schema 3 persists phase-domain nodes and connections through `network_serializer.py`.
- Application-owned create/update/remove commands and `PhaseDomainConductorNetworkService` already provide transaction rollback and reversible-command patterns for graph nodes/connections.

These existing facilities should be extended; a parallel earth graph or persistence subsystem is not justified.

## 2. Required semantic distinction

A PT/CVT primary terminal referenced to local earth is an instrument-winding endpoint association. It is not, by itself:

- a ground electrode;
- an earth-return path between two earth-domain nodes;
- a protective-equipment case bond;
- the PT/CVT secondary single-point PE link; or
- proof that a phase conductor is permanently grounded.

The model must preserve the physical primary terminal identity and the distinct local-earth identity. It must not create a direct conductive shortcut between primary-A and primary-B or between unrelated earth references.

## 3. Proposed contract boundaries (review required)

1. **Typed local-earth identity:** use a stable, project-scoped local-earth reference with explicit ownership/scope. Do not overload the global `EARTH_REFERENCE` as every instrument's local earth.
2. **Typed primary binding:** introduce a dedicated association between exactly one canonical PT/CVT primary terminal and one local-earth reference. It must retain equipment ID/type, canonical terminal role, local-earth ID and source/provenance identity. Do not encode this relationship as generic `BOND`, `GROUND_ELECTRODE` or `EARTH_RETURN`.
3. **Declared electrical evidence:** represent the applicable primary-to-local-earth impedance explicitly in ohms, including the declared basis/state (for example, solid only when explicitly commissioned), evidence/source identity, authoring/commissioning provenance and revision. Missing or ambiguous evidence must remain unqualified and fail closed; no default zero-ohm path.
4. **Topology snapshot:** extend the PT/CVT primary-side endpoint contract so each side resolves to an explicitly typed endpoint variant (existing Bus/conductor endpoint or the new local-earth binding). Keep the two canonical instrument terminals and their side identities distinct. Do not make a local-earth reference masquerade as a Bus attachment or a terminal.
5. **Phase-domain projection:** project the instrument terminal and local-earth binding with a dedicated semantic connection contract. Validate allowed endpoint kinds, role, impedance and provenance. Preserve separate earth-return/bond/electrode paths; do not infer earth reachability from a binding alone.
6. **Persistence and compatibility:** serialize the typed binding/evidence deterministically in the existing Network connectivity persistence boundary (or an explicitly versioned adjacent record). Define migration behavior for existing schema-v3 networks; legacy records must not acquire inferred earth bindings or impedance.
7. **Lifecycle and history:** route creation, edit, commissioning, deletion and restoration through immutable Application commands and transactions. Deletion must remove/reconcile dependent binding/projection records in a deterministic order; undo must restore exact snapshots and provenance. Save/reopen must preserve identities and evidence exactly.
8. **Solver boundary:** no solver/sequence equivalent is enabled merely because the topology binding exists. Solver use requires its own validated, commissioned electrical contract and explicit study projection.

## 4. Required acceptance cases before enabling the guard

- Phase-to-earth PT and CVT, with each supported primary terminal side independently selectable.
- Both primary terminal sides remain distinct; duplicate binding, cross-instrument binding and ambiguous local-earth identity are rejected.
- Missing, uncommissioned, stale-revision, malformed or unsupported impedance evidence fails closed.
- Local-earth reference does not silently become a global equipotential node; earth-return and electrode behavior remain explicit.
- Create/update/delete, rollback, undo/redo and save/reopen preserve exact binding/evidence.
- Existing phase-to-phase, phase-to-neutral and secondary PE behavior remains unchanged.
- No solver result claims until a separately validated solver contract exists.

## 5. Open engineering decisions

- Whether the local-earth reference is a reusable project-level object or a bounded local-earth domain owned by an instrument/installation.
- Whether primary-to-earth impedance belongs to the typed binding itself or to a dedicated typed phase-domain connection with a richer evidence record.
- The precise relationship between the instrument-side binding and SLD-18's physical earth-return/bonding network.
- Connectivity schema evolution and migration/versioning policy.

These decisions require review with the SLD-18 grounding/bonding owner before production implementation. Until resolved, retain the current phase-to-earth rejection.
