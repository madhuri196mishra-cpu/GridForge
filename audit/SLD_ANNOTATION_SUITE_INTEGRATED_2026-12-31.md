# Integrated SLD Annotation Suite — 2026-12-31

## Baseline and reconciliation
- Canonical engineering continuation: PR #2022, head `39be5cc7f55feff3e2898608ec497776b4333cfb` at branch creation and before final PR creation.
- Integration branch: `workbench/sld-annotation-suite-integrated-20261231-r2` in the Madhuri fork.
- Consolidates the substantive source contributions from WB-105/#2192 (live measurement/nameplate projection), WB-106/#2193 (deterministic reflow), WB-107/#2194 (annotation profiles/category visibility), and WB-108/#2195 (engineering value formatting). Existing independent draft PRs remain open and unmerged; this integrated PR is the single combined review target.

## Delivered source scope
1. Live measurement projection: frequency, voltage, current, power and phase angle are projected only where configured channel identity and explicit source endpoint map to an SLD equipment node. Samples must be available, VALID, GOOD quality, and commissioning QUALIFIED or NOT_REQUIRED. Configured equipment type, timestamp domain and producer metadata are checked where present. No wall-clock freshness is guessed in the SLD layer.
2. Equipment nameplate projection: type-specific explicit rated attributes and non-derived rating/nameplate engineering parameters only. No operational value, study result or live sample is repurposed as a rating; missing fields remain absent.
3. Composition/read boundary: Application exposes its existing detached MeasurementChannelReadService. Primary and comparison SLD projections receive its configuration and channel read providers; no duplicate service or UI-to-Core access is introduced.
4. Engineering value formatting: grouped numeric presentation without unit conversion or source mutation. Nameplate and parameter values retain source-represented precision; declared units remain explicit. Live values no longer use fixed three-decimal rounding.
5. Reflow: deterministic renderer-only placement tries authored position then nearby candidates, keeps labels within viewport where possible, avoids equipment/wires/other labels, and preserves selectable terminal label drag-to-commit positions.
6. Profiles: Engineering, Operational, Study and Nameplate presets. Independent visibility state for authored, study, live measurement, nameplate and terminal categories. Default Engineering profile shows all categories.
7. Visual hierarchy and legend: study, live, nameplate and terminal labels receive distinct text colors; authored labels retain the default. A compact viewport-anchored annotation key can be shown/hidden and is cleaned up with renderer lifecycle.
8. Canvas controls: native header exposes density, profiles, independent category menu and legend toggle. Profile changes synchronize category check states; callbacks are explicitly disconnected during surface teardown.
9. Registers: Modification_Register.txt and WORKBENCH_FACILITY_REGISTER.md updated.

## Architecture and safety boundaries
- Core engineering values and Application read models are not mutated by annotation rendering.
- Projection remains renderer-neutral; renderer-only reflow and visibility are transient and do not persist diagram geometry.
- Measurement and nameplate overlays retain separate transient identity namespaces from authored and study annotations.
- No CT/PT/CVT ratio conversion, equipment rating inference, or assumption of integral transformer CT/PT/CVT is introduced.

## Verification status
- Remote source fetch-back completed for changed source/register files before PR creation.
- No tests, imports, compilation, CI/workflows, startup, runtime, GUI, screenshots, accessibility checks, numerical validation or engineer acceptance checks were run.
- Therefore this is an integrated source contribution, not a claim of runtime/engineering acceptance. The following remain acceptance items: UI layout and readability at supported viewport/zoom sizes, collision cases with dense multi-channel equipment, live-sample freshness/commissioning integration against actual providers, numerical/units validation, persistence non-regression and interactive profile/category/legend behaviour.