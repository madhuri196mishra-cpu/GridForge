# WB-115 — TCC provider and Protection Study UI binding (2026-12-31)

## Dependency
- Depends on draft PR #2216 for `core.application.tcc_coordination`, typed provider contracts, breaker-timing evidence service, and Application composition.
- This UI contribution is based directly on refreshed #2022 head `9489f751342c5860cc60bd25503a859479abdec3`; it intentionally does not duplicate the #2216 core commits.

## Implemented
- The existing `ProtectionCoordinationStudyPanel` now obtains the registered Application TCC coordination service.
- It converts canonical Application IEC/IEEE 51/51N TCC read models into validated immutable provider-characteristic results. No curve equations, CT scaling, interpolation, or extrapolation are added in the UI.
- Each curve is bound to its relay and protection-function identity. A breaker identity is included only when the current Protection function configuration explicitly identifies a supported breaker action target.
- For each current, completed, evidence-eligible Protection Study result, the panel requests an Application coordination snapshot and checks exact project and Study identity.
- Provider characteristic samples are overlaid on the existing shared logarithmic coordination plot with the Study's existing operating-point grades. No second TCC panel or coordination grading authority is introduced.
- Refused curves and fail-closed coordination diagnostics remain visible in the panel status.

## Boundaries / outstanding
- This is an Application read-model adapter for existing IEC/IEEE overcurrent curves, not a plugin-provider discovery registry.
- Current canonical curve read models cover configured ANSI 51/51N functions. Fuse, recloser, trip-unit, motor and transformer characteristic providers still require their respective validated provider implementations and device-identity associations.
- Operating bands are rendered only when a provider supplies them; current 51/51N read models do not fabricate manufacturer tolerance bands.
- Breaker evidence is matched only where an explicit supported breaker action-target identity is available. Unresolved breaker association remains diagnostic/incomplete, never inferred from proximity or naming.
- Full SLD selection mirroring and multi-provider discovery remain follow-up work.

## Verification
- Source was fetched back from the fork after edits.
- Tests, imports, compilation, lint/type checks, CI, runtime, numerical acceptance, project-switch fault injection and GUI interaction checks have not been run.
- Draft / unmerged.
