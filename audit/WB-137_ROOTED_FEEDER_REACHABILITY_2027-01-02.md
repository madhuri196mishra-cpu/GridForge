# WB-137 — rooted Protection Zone feeder reachability

Date: 2027-01-02

## Baseline

- Re-fetched canonical PR #2022 before implementation.
- Exact baseline: `5a98e2c94ab8184b92313516c00acab7d92f99a7`.
- Dedicated Madhuri branch: `protection/wb137-rooted-feeder-reachability-20270102`.
- Target: `balance/engineering-workbench-continuation-2026-12-25`.

## Existing WB-136 authorities preserved

- Exact phase-domain Breaker pole-current evidence and scenario-derived interrupting duty remain under WB-136.
- Actual ANSI 67 Study phasor/polarization decisions and persisted operating evidence remain under WB-136.
- Existing ordered CT feeder sequence, feeder-root identity, commissioning transaction and Core topology authority are reused.
- No alternate breaker-current estimator, Protection Zone registry, or UI mutation path was introduced.

## Implemented

- Added deterministic unique Bus-path resolution to the immutable Core `TopologySnapshot`.
- The Application commissioning validator resolves the downstream Bus boundary from the exit side of the final ordered CT step.
- Protected-object Bus boundaries are derived only from exact topology endpoint references and canonical equipment-terminal attachments.
- Commissioning requires a unique conducting path from the final CT exit to the protected object; missing routes, equally-near target ambiguity and alternate/meshed routes fail closed.
- Every declared trip Breaker must be present as a conducting Breaker edge on the same rooted path. Open, isolated and off-path trip Breakers are rejected.
- Added immutable scenario-bound ANSI 51/51N primary/backup CTI relationships and persisted them through the canonical Protection Zone configuration model.
- The Application commissioning validator now checks each time-grading relationship against the exact scenario's canonical Protection Study `CoordinationGrade`, including pair identity, actual primary/backup operating times, required and available CTI, and project/activation/study/topology provenance. Every configured inverse-time member must participate in grading, and each declared pair must be covered across all current Study fault scenarios.
- The native Protection Zone authoring panel exposes the inverse-time relationship records through the existing Application command path. ANSI 67 remains an independent instantaneous directional decision/polarization contract, never an inverse-time margin.

## Remaining work

- Actual primary/backup zone selectivity and time-current grading still require dedicated canonical evidence contracts using real Protection Study operating times and breaker clearing times.
- Focused topology/protection tests and authorized save/reopen, undo/redo, GUI, accessibility, numerical and engineering acceptance remain pending.

## Verification boundary

Source fetch-back only. No tests, imports, compilation, lint/type checks, CI/workflows, startup, runtime, GUI, save/reopen, numerical or engineering acceptance checks were run.
