# TCC integration recovery — refreshed against PR #2022 (2027-01-01)

## Authoritative baseline

- Root PR #2022 head fetched: `f89cfe2228cd5c16e9ccd9876e75306419a1c46c`.
- PR metadata: 2,589 commits; 439 changed files; Draft/open/unmerged.
- A fresh fork branch was successfully created from this exact SHA: `integration/tcc-recovery-latest-20270101`. This avoids the stale base used by the earlier audit PR #2224.
- Root main has not been merged or modified.

## TCC source reconciliation

### WB-114 / PR #2210 and #2211

- Current #2022 contains the TCC settings dialog, settings-edit path, ANSI 51/51N curve read models, and IEC-versus-IEEE dial selection.
- The relevant UI/Application file blobs differ from the older PR branches, so those files were not copied. The current continuation source is retained.
- This is source-level presence only; settings interaction and numerical curve acceptance remain unverified.

### WB-115 / PR #2212, #2213, #2216

- Current #2022 contains byte-identical `core/application/tcc_coordination.py`, `core/application/breaker_timing_commissioning.py`, and `core/persistence/project_persistence.py` to the inspected WB-115 contribution.
- `core/application/bootstrap.py` was also identical for the inspected #2212 snapshot.
- Current `core/protection/tcc_provider_contract.py` differs from the older #2212/#2213 contract snapshot and is retained because it contains the later strict evidence contract.
- No stale source file was copied.

### WB-115 UI / PR #2217 and #2219

- Current `ui/protection/protection_engineering_panels.py` is materially newer/larger than the older provider-adapter contribution (current source is 73,099 characters). It already contains the Protection Study-bound TCC projection and fail-closed diagnostics.
- The visible adapter currently constructs a fixed `gridforge.protection.iec-ieee` characteristic from canonical ANSI 51/51N Application read models. It does **not** call `Application.tcc_provider_registry`.
- Do not transplant the older panel file. A real registry-to-UI provider workflow remains open and must use explicit plugin registration, exact device identity and complete typed input evidence. No manufacturer/provider identity or device settings may be fabricated.

### WB-116 / PR #2220

- Current #2022 includes `TCCProviderRegistry` and Application composition.
- Its current registry source differs from the older contribution snapshot; retain the current stricter source.
- The registry remains an Application lifecycle/discovery API; no registered real manufacturer plugin provider is claimed.

### WB-117 / PR #2221

- Current #2022 includes detailed `TCCSourceEvidence` and the provider result evidence contract, but the current contract blob differs from the PR snapshot. Retain current source.
- Evidence metadata is traceability, not proof of publication authenticity or commissioning acceptance.

### WB-118 / PR #2222

- Current #2022 includes `TCCManufacturerCurveProfile` and exact-key `TCCManufacturerCatalogue`; current source differs from the PR snapshot. Retain current source.
- No manufacturer curves or settings were added. The catalogue only accepts source-backed exact samples and aligned tolerance bands.

## Focused test contribution added to this branch

Added six test files from the reviewed contribution branches, without copying product source:

1. `tests/core/application/test_breaker_timing_commissioning.py`
2. `tests/core/application/test_tcc_coordination.py`
3. `tests/core/protection/test_tcc_provider_contract.py`
4. `tests/core/application/test_tcc_provider_registry.py`
5. `tests/core/protection/test_tcc_source_evidence.py`
6. `tests/core/protection/test_tcc_manufacturer_catalog.py`

The tests cover timing evidence validation and undo/redo, exact Study-grade composition, fail-closed curve membership, provider contract validation, registry ambiguity/provenance, detailed source evidence, exact manufacturer/model/family/revision lookup and tolerance-band alignment.

These tests have **not** been executed. Static API/source inspection only; compatibility is not claimed as test-passed.

## Remaining TCC gaps

- Wire registered plugin providers into a real device-selection/request flow; require exact project/device/configuration identity and explicit unit-qualified inputs.
- Render validated operating/tolerance bands and source references in the TCC workspace without deriving missing manufacturer limits.
- Add explicit SLD↔TCC bidirectional selection synchronization.
- Complete fuse, breaker/trip-unit and recloser provider workflows only when validated provider implementations and manufacturer evidence exist.
- Keep Protection Study grading as the sole coordination authority; TCC remains a projection.
- Run focused tests, imports, compilation, UI and numerical acceptance only when authorized.

## Verification boundary

GitHub source fetch, blob comparison and static API inspection only. No tests, imports, compilation, lint/type checks, CI, startup, runtime, numerical or GUI checks were run. No engineering acceptance is claimed.
