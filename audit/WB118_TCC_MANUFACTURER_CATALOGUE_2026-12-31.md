# WB-118 — manufacturer-backed TCC family catalogue contract

Date: 2026-12-31

## Baseline and reconciliation
- Started from the freshly fetched PR #2022 head `c9d64a0c685f8ed6399cb85580733fce5adc86e5`.
- Rechecked open TCC drafts #2218–#2221. #2221 carries the WB-116 provider registry and WB-117 detailed source-evidence contract but remains based on the older #2022 head `665dac69e0660134f321cb90d1e17ff902d178b1`; it is not treated as integrated or silently merged.
- Current #2022 already has the TCC coordination engine, breaker timing evidence, device-family enum (fuse, breaker, trip unit, overcurrent relay, recloser, motor protection, transformer protection), and aligned operating-band primitives.
- This batch therefore adds a focused manufacturer catalogue contract without transplanting stale Application facade changes or duplicating the coordination engine.

## Implemented
- Added immutable `TCCManufacturerCurveProfile` and exact-key `TCCManufacturerCatalogue`.
- Profiles require manufacturer, exact equipment model, device family, catalogue revision, characteristic identity, standard, at least two increasing current samples, one-to-one operating tolerance bands, and source evidence.
- Source evidence manufacturer/model must match the profile; evidence identities must be unique.
- Provider-result projection preserves curve samples, tolerance bands and detailed evidence IDs verbatim.
- Catalogue lookup is exact across manufacturer/model/family/characteristic/revision. No fuzzy matching or fallback is permitted.
- Added tests for band alignment, evidence identity/model mismatch, exact projection, exact lookup, duplicate profiles, and all declared device families.

## Engineering boundaries
- No manufacturer curve data, settings, fuse data, breaker timings, recloser curves, or tolerance values were fabricated. Test values are synthetic fixtures only.
- The profile is a validated data contract, not a plugin implementation, catalogue of real devices, source authenticity attestation, commissioning approval, or protection grading authority.
- Plugins must populate records from verified manufacturer publications and supply exact model/family/revision. Existing Application provider registry, TCC coordination engine, Protection Study grades and breaker commissioning evidence remain the respective authorities.
- Full plugin-family provider implementations, real catalogue ingestion, UI provider selection, SLD↔TCC identity synchronization, and manufacturer-data verification remain open.

## Verification
- Source and tests committed through GitHub contents API and fetched back.
- No tests, imports, compilation, lint/type checks, CI, numerical acceptance, runtime, or GUI checks were run.
