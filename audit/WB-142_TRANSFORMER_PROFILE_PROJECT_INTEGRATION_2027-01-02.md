# WB-142 — Transformer profile project integration

Date: 2027-01-02

## Baseline and preservation

- Implementation branch was created in the Madhuri fork from the then-current #2022 continuation head: `b5c0194036a96596f53bdd494d3906b71b9ac322`.
- The existing serializer work from unmerged PR #2273 was reapplied as source; #2273 remains independently open and unmerged.
- No root `main` changes, merges, resets or branch rewrites were performed.

## Source implemented

- Strict schema-v1 `TransformerProfile.to_mapping()/from_mapping()` and exact Core Transformer plus ordered winding identity checks.
- Application-owned immutable `TransformerProfileRecord` and `TransformerProfileCollection`, with project identity, activation-generation fencing, optimistic expected-revision checks, and monotonic per-transformer revision high-water marks that survive profile removal.
- Immutable Application put/remove commands and transaction-backed handlers. Undo restores the exact prior collection only while the same project, activation generation and Network remain active.
- Canonical project schema 14-to-15 migration, schema constant update, strict project-field validation, save/load serialization and LoadedProject restoration.
- Project lifecycle activation rebinds loaded profile records to the new activation generation; activation compensation restores the previous aggregate.
- Project duplication uses the existing canonical recursive project-identity rebind, including profile aggregate and record project IDs.
- Transformer telemetry ingress now requires the active project's authored profile and validates the snapshot catalogue against the profile's canonical winding set before the existing atomic Application MeasurementChannel publication path.

## Ownership and safety

- Core Transformer and winding identities remain authoritative; profile data does not create or duplicate equipment.
- Application owns project/profile revisions and command transactions.
- Plugin owns transformer-specific construction and telemetry contracts.
- Physical sensor installations and CT/PT/CVT channels continue to resolve through the existing canonical project instrumentation and MeasurementChannel services.
- Profile activation generation is runtime-only and is rebound on load; persisted profile revisions and their high-water marks remain stable across project activation.

## Remaining acceptance / scope

This source tranche closes the profile aggregate, authoring command, canonical persistence/migration and active-profile telemetry-ingress gaps. It does **not** claim complete transformer monitoring acceptance. The following remain separate open work:
- persisted first-class TransformerMeasurementBinding authoring/lifecycle and consumer dependency invalidation;
- dedicated adapter/provider registry, health/diagnostics and lifecycle;
- formal commissioning/qualification workflow for every transformer sensor class and its MeasurementChannel;
- monitoring UI, Inspector, alarms, trend/history and engineering report surfaces;
- end-to-end tests, package save/reopen, undo/redo, runtime and engineering acceptance.

WB-142 therefore remains **PARTIAL** until these remaining monitoring and acceptance surfaces are implemented. This PR is the consolidated source implementation of the profile/persistence/authoring tranche, not a declaration that all transformer monitoring is complete.

## Verification boundary

Source fetch-back and textual contract inspection only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI, numerical or package save/reopen checks were run.
