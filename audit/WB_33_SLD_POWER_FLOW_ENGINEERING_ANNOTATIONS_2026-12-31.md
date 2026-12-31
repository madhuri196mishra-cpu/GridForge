# WB-33 — SLD Power Flow engineering annotations (2026-12-31)

## Baseline and scope

- Canonical continuation PR: `SubhenduMishra29/GridForge#2022`
- Baseline head at branch creation: `7bfc23efbd33ba17ed2d1b838005cbed7e741ea3`
- Scope: extend the existing SLD canvas projection of current successful Power Flow results.
- No new Core/Application result authority, live measurement service, annotation store, or renderer was introduced.

## Source findings

1. `StudyResultReadModel` is the Application read-side envelope and carries study identity, project/activation scope, source revision, status and current/staleness state. The existing canvas overlay already rejects absent, non-completed, stale/non-current, non-Power-Flow and unsuccessful results.
2. `EngineeringPowerFlowResult` already carries structured bus results, line/cable branch results and transformer results. Branch/transformer rows expose terminal MW, Mvar, kA, rating MVA and loading percent when the corresponding rating is present.
3. The existing SLD canvas projection displayed only bus voltage in pu and angle. It did not project the already-prepared branch/transformer flow rows.
4. The Application element read model exposes authored engineering attributes and unit-bearing engineering parameters. Authored annotation blocks can display those values, but they are equipment configuration/nameplate data—not live measurements or study results.
5. The inspected Power Flow result contract does not expose a solved system-frequency value or a live measurement observation envelope. No frequency or live measurement values are synthesized by this change.
6. Existing CT/PT/CVT and commissioning contracts remain authoritative. This change does not reinterpret legacy-unqualified measurements, infer ratios, or turn configured ratings into operational observations.

## Implementation

- Extended the existing `SLDCanvasProjection._project_study_result_annotations` path.
- Bus annotations now show converted kV as well as pu when the structured engineering bus result supplies finite kV; otherwise they retain pu-only output. Voltage angle remains explicit in degrees.
- In-service line/branch and transformer results are matched by canonical equipment identity to the corresponding projected SLD node.
- Available terminal P/Q/current values are displayed with explicit MW/Mvar/kA units. Loading percentage is shown only when the structured result provides a finite value; no rating or percentage is inferred.
- Each overlay remains keyed to the selected Study ID and is gated by the existing current successful Power Flow result checks. No values are calculated from SLD geometry, drawing labels or graphics.
- Missing, non-finite, out-of-service or unmatched result rows are omitted rather than guessed.

## Remaining gaps

- Live measurement annotations require a dedicated authoritative measurement read projection carrying channel/instrument identity, unit, quality/status, timestamp and commissioning/validation provenance.
- Frequency requires a clearly defined source and semantics (nominal configuration, live observation, or study output); these must not be conflated.
- Nameplate/configuration annotations remain available through existing authored read-model fields and should be labelled as ratings/configuration in their presentation.
- GUI placement, overlap, visual hierarchy and user selection of annotation profiles still require interactive acceptance.

## Verification

Static source fetch-back and source-level reconciliation only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI, screenshot comparison, numerical validation or engineering acceptance checks were run. Acceptance remains pending.
