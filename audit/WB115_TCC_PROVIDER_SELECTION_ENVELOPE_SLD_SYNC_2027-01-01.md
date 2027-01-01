# WB-115 — provider selection, tolerance envelopes and SLD↔TCC synchronization — 2027-01-01

## Baseline and preservation

- Target continuation: `SubhenduMishra29/GridForge` PR #2022, branch `balance/engineering-workbench-continuation-2026-12-25`.
- Baseline fetched for this batch: `6f24c0a9764678e7a350c0089c59049629e530e1`.
- Implementation branch: `integration/tcc-ui-completion-20270101-r5` in `madhuri196mishra-cpu/GridForge`.
- Existing Application-owned `TCCProviderRegistry`, provider result/evidence contracts, manufacturer catalogue and Protection Study grading authority are reused. No second registry, curve engine or grading authority is introduced.
- Earlier concurrent #2022 commits were reconciled before replay. The #2022 changes in this interval concerned other UI/register work; the six implementation paths were replayed onto the latest fetched head.

## Implemented source changes

### Registry-driven provider selection and calculation

- The existing Protection TCC panel exposes registered provider descriptors from the Application registry and allows explicit selection of available providers that declare overcurrent-relay support.
- The multi-device Protection Study coordination panel has its own explicit provider selector. It does not create a synthetic `gridforge.protection.iec-ieee` provider result.
- Provider requests carry project ID, activation generation in a deterministic settings fingerprint, exact Protection relay/function identity, ANSI function code, curve standard/family, pickup current and time dial. Explicit Protection action-target metadata is passed as the SLD equipment identity when present.
- Provider results are obtained through `TCCProviderRegistry.calculate`, which enforces registered provider identity/version and result contract. A selected-provider refusal is reported and does not silently fall back to a different curve.
- `TCCTextInput` adds validated textual attributes to the existing immutable provider request without lossy numeric encoding. The optional field is backward-compatible with existing request construction.

### Manufacturer/provider tolerance envelopes

- Provider-returned `TCCOperatingBand` samples are rendered as `QAreaSeries` envelopes on the TCC log-current/log-time plot and on the multi-device Study coordination plot.
- The Protection TCC sample table, CSV export and HTML report expose minimum and maximum operating-time bounds alongside nominal samples.
- Provider evidence IDs are shown with curve labels. No curve, band, manufacturer model, tolerance or source evidence is fabricated. Envelopes are displayed only when a selected registered provider returns validated aligned bands.

### SLD↔TCC linked selection

- `SelectionManager.select_across_domains` publishes one shared identity to SLD NODE and Protection domains atomically; `select_linked_identities` supports explicit different identities for linked domains.
- SLD selection resolves a Protection relay only through an exact relay identity match or an explicit configured action target (`action_target_type` + `action_target_id`). No fuzzy name, topology-neighbour or guessed mapping is used.
- Selecting a TCC curve selects the exact Protection relay in the Protection domain and its explicit SLD trip-device identity in the NODE domain. When no explicit target exists, exact shared identity is the only fallback.
- `TCCDeviceCurve` now retains the optional explicit SLD `equipment_id`; multiple functions on one Protection relay are uniquely identified by the device/function pair.

## Remaining boundaries

- The current UI provider request path is for overcurrent-relay functions (ANSI 51/51N). Other registered device families are not yet wired to family-specific equipment editors/validated inputs.
- SLD cross-highlighting for a relay with no explicit action-target mapping works only when the SLD and Protection identities are exactly equal. General equipment-to-relay association for other protected-object relationships remains a separate engineering data contract.
- Manufacturer envelopes depend on a registered provider returning validated bands and source evidence. The catalogue contract does not itself ingest or authenticate manufacturer publications; real manufacturer data and provider implementations must be supplied/validated independently.
- Source evidence IDs are traceability labels, not proof of authenticity or commissioning acceptance. Protection Study grades remain the only coordination grading authority.
- Runtime/GUI/visual/numerical acceptance and tests remain open.

## Verification boundary

- Changed files were fetched back from the implementation branch after writes.
- No tests, imports, compilation, lint/type checks, CI/workflows, startup, runtime, GUI/event-loop, visual, numerical or engineering acceptance checks were run.
- Status: **implemented in source / acceptance pending**.
