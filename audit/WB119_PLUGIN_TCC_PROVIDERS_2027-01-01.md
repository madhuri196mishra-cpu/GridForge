# WB-119 — plugin-owned manufacturer TCC providers

Date: 2027-01-01

## Baseline and dependency reconciliation
- Continued from the open WB-118 draft branch integration/wb118-tcc-family-catalog-head-20261231, head f8c4872c77220c50bd7150c9c2eb1ff9c8752b20.
- WB-118 remains a draft and unmerged contribution against the #2022 continuation branch. WB-119 is therefore carried on the same dependent contribution branch rather than creating a misleading independently mergeable PR.
- The current #2022 authoritative PR head was re-fetched as b035007045f4e63f56934d184a832911bb158562; its continuation base branch is balance/engineering-workbench-continuation-2026-12-25.

## Implemented
- Completed the missing immutable TCCSourceEvidence contract and integrated detailed evidence into TCCCharacteristicResult, retaining the legacy evidence-ID projection.
- Added optional exact manufacturer, model, characteristic and catalogue-revision identity to TCCCharacteristicRequest. The four values are all-or-none to prevent ambiguous lookups.
- Added plugin-side ManufacturerCatalogueTCCProvider, a one-family adapter which resolves only an exact manufacturer/model/family/characteristic/revision profile and returns its source points and tolerance bands without changing them.
- Exported the shared source evidence contract through core.protection.
- Added focused tests for exact provider resolution, family/model mismatch, complete catalogue identity and source URI validation.

## Engineering boundaries
- No real manufacturer profile, curve point, operating band, rating, setting or trip time was added. All test records are synthetic fixtures.
- No interpolation, inferred values, curve fitting, CT scaling, breaker timing inference or grading logic was introduced.
- Provider instances remain plugin-owned; the existing Application TCC provider registry remains the registration/discovery authority.
- The provider adapter does not claim to authenticate a publication or certify commissioning evidence.
- UI registry selection, canonical SLD/TCC device binding and rendered tolerance envelopes remain separate follow-up integration work; no duplicate identity or grading authority is introduced.

## Verification
- Changed files were fetched back from the fork after writes.
- No tests, imports, compilation, lint/type checks, CI, numerical acceptance, runtime or GUI checks were run. No passing status or engineering acceptance is claimed.