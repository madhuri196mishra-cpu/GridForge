# Madhuri Backlog Reconciliation Register

**Tracking issue:** [#275 — Reconcile GridForge contributions and clear the backlog](https://github.com/madhuri196mishra-cpu/GridForge/issues/275)  
**Authoritative repository:** `SubhenduMishra29/GridForge`  
**Authoritative target:** `main`  
**Snapshot date:** 2026-12-14  
**Working branch:** `reconcile/issue-275-backlog-2026-12-14`

## 1. Repository baseline

| Repository/ref | Observed SHA | Status |
|---|---|---|
| Subhendu `main` | `76539da18a5ad4098e88ebd2893e50825fe2e279` | Authoritative baseline fetched for this run |
| Madhuri `main` | `9c84053affc8555beb905c84a57901846f2f0c8a` | Fork baseline |
| Madhuri `feature/control-workbench-completion` | `dc8a7654772897c3f078eb98127ee8d4b7a59186` | 76 commits ahead / 0 behind Madhuri main at snapshot |
| Madhuri `integration/control-workbench-1696-current` | `76c963a9a6179b9e6302e7fe9960b800f2ceddc7` | Control integration staging branch |
| Madhuri `contribute/1696-solver-session-foundation` | `d61a9c20a6dfdca78ea91aaaf103c71b80e084da` | Solver/session contribution branch |
| Subhendu PR #1696 branch | `4718b3d6f8c7b0909e7444c9347079b0b48e1f84` | SLD-only workbench foundation branch at snapshot |

Madhuri `main` compared with the fetched Subhendu baseline: **5 commits ahead / 29 behind**. This is a divergent fork state, not a safe merge candidate. No branch was reset, force-pushed, or deleted.

## 2. Operating constraints

- Fetch both repository heads and inspect source diffs before every reconciliation batch.
- Preserve useful Madhuri-only changes; integrate only against the current authoritative upstream.
- No tests, CI, workflows, imports, GUI, or runtime checks are to be run for this task.
- Source-level inspection and GitHub fetch-back are the permitted verification boundary.
- Do not close issues or PRs merely to reduce counts.
- Keep `Modification_Register.txt` and the audit registers aligned with actual source changes.
- Do not claim GUI acceptance, test acceptance, or engineering validation from static source inspection.
- PR #1696 remains SLD foundation only under this backlog directive. Control (#1700) and solver/session (#1701) must be coordinated as separate dependent contributions; do not silently mix Control into the SLD-only foundation.

## 3. PR inventory and preliminary disposition

| PR | Current branch / base | Observed state | Changed paths | Preliminary disposition / next action |
|---|---|---|---:|---|
| [#261](https://github.com/madhuri196mishra-cpu/GridForge/pull/261) | `fix/startup-draftnetwork-baseline-regressions-2026-12-09` → `main` | **Closed as superseded**; not merged | 5 | Application/CommandManager/DraftNetwork source corrections are present in upstream. The test-only delta is retained on the branch and was not ported or executed under the source-only/no-tests instruction. |
| [#268](https://github.com/madhuri196mishra-cpu/GridForge/pull/268) | `sync/subhendu-main-2026-12-09` → #261 branch | **Closed as superseded**; not merged | 7 | Exact duplicate of #270's seven file contents. Phase-domain builder, canvas hit factory, exports, workflow and phase-domain test are already upstream; one test-only delta remains preserved on branch. |
| [#269](https://github.com/madhuri196mishra-cpu/GridForge/pull/269) | `integration/startup-transient-fixtures-2026-12-10` → #261 branch | **Closed as superseded**; not merged | 7 | Headless SLD history scope and optional telemetry handling are present in upstream; symbol standard-reference normalization is blob-identical. Test-only deltas remain on the branch and were not ported or executed. |
| [#270](https://github.com/madhuri196mishra-cpu/GridForge/pull/270) | `integration/subhendu-phase-domain-on-startup-2026-12-10` → #269 branch | **Closed as superseded**; not merged | 7 | Phase-domain builder is byte-identical to upstream; CanvasHitTarget, network exports, workflow and phase-domain test are also identical. One test-only delta remains on branch. |
| [#272](https://github.com/madhuri196mishra-cpu/GridForge/pull/272) | `integration/full-startup-phase-domain-exchange-2026-12-10` → `main` | **Closed as superseded**; not merged | 31 | Composite source changes are present in upstream: cycle-detecting read-model freeze, CVT enum alias, DraftNetwork diagnostics, optional telemetry, phase-domain builder and exchange contracts. Test-only deltas remain on the preserved branch. |
| [#271](https://github.com/madhuri196mishra-cpu/GridForge/pull/271) | `integration/network-powerflow-exchange-mainline-2026-12-10` → `main` | **Closed as superseded**; not merged | 9 | Network/Power Flow exchange modules, generator incremental solver and three focused tests are blob-identical to upstream. Remaining differences were workflow trigger/path and register updates; workflow changes were not ported. |
| [#273](https://github.com/madhuri196mishra-cpu/GridForge/pull/273) | `feat/project-instrumentation-lifecycle-integration-2026-11-30` → `main` | **Closed as superseded**; not merged | 14 | All 14 changed paths were present in later #274's 17-path branch; that exact source head is preserved in Subhendu #1622. The specific winding-target validation correction is separately tracked in #1635. |
| [#274](https://github.com/madhuri196mishra-cpu/GridForge/pull/274) | `reconcile/physical-instrument-terminal-identity-2026-12-08` → `main` | **Closed as duplicate**; not merged | 17 | Exact head SHA `ee1ce7402a2604b069558ebedf14c298b466b22d` matches authoritative Subhendu PR #1622. Content is preserved upstream; PR #1622 discussion says the source layer is incorporated into #1628. No source content was discarded. |
| [#260](https://github.com/madhuri196mishra-cpu/GridForge/pull/260) | `feature/versioned-solver-provider-orchestrator-2026-12-09` → `main` | **Closed as superseded**; not merged | 36 | Provider/orchestrator, plugin registrations, machine-frequency read model, dynamic coupling, Power Flow frame and SLD playback capabilities are present in upstream; remaining differences are newer upstream compositions or test revisions. |
| [#262–#267](https://github.com/madhuri196mishra-cpu/GridForge/pulls) | Six focused branches → #261 branch | Open Draft; mergeable only to stacked parent | 1–2 each | Small transient/persistence fixture and read-model corrections. Verify each patch against current upstream; do not merge into stale #261 parent merely because GitHub reports mergeable. |
| [#231](https://github.com/madhuri196mishra-cpu/GridForge/pull/231) | `sync/root-main-preserve-fork-work-2026-11-30` → `main` | Open Draft, non-mergeable; 561 commits | 56 | Broad historical synchronization branch. Overlaps #232/#257 across Application, physical instrumentation, dynamics and plugin files. Do not merge wholesale; preserve only unique deltas after current-main comparison. |
| [#232](https://github.com/madhuri196mishra-cpu/GridForge/pull/232) | `fix/issue-123-phase-isolated-channel-binding` → `main` | Open Draft, non-mergeable; 516 commits | 88 | Broad protection/instrumentation branch. Overlaps #231/#257 on 44+ shared paths. Hold protection-specific edits pending Subhendu's #839 Measurement-to-Protection Phase Isolation ownership; do not duplicate. |
| [#257](https://github.com/madhuri196mishra-cpu/GridForge/pull/257) | `fix/draftnetwork-monotonic-revision-contract-2026-12-08` → `main` | Open Draft, non-mergeable; 537 commits | 100 | DraftNetwork revision/snapshot/version-token contracts are already present in upstream. Transformer winding records and MeasurementChannel physical-source/diagnostic changes differ and need hunk-level reconciliation against #1622/#1635; do not merge monolithically. |
| [#19](https://github.com/madhuri196mishra-cpu/GridForge/pull/19) | `feature/dwg-export-foundation` → `main` | Open Draft, non-mergeable; 462 commits | 41 | DWG foundation is a separate product capability; defer until startup, instrumentation, dynamics and workbench dependencies are reconciled. Keep backend-neutral and do not claim import or AutoCAD interoperability. |
| [Subhendu #1696](https://github.com/SubhenduMishra29/GridForge/pull/1696) | `ui-rebuild/engineering-workbench-foundation` → `main` | Open Draft, mergeable; 746 commits | 79 | Authoritative SLD workbench foundation. Keep SLD scope intact; GUI acceptance remains separately pending. |
| [Subhendu #1700](https://github.com/SubhenduMishra29/GridForge/pull/1700) | Madhuri Control staging → #1696 branch | Open Draft, non-mergeable; **190 ahead / 191 behind** current #1696 head | 28 | Contains ControlToolbar composition, command routing, connection selection and history/persistence changes absent from the current #1696 foundation surface. Keep separate; selectively rebase without overwriting current SLD/editor work. |
| [Subhendu #1701](https://github.com/SubhenduMishra29/GridForge/pull/1701) | Solver/session contribution → #1696 branch | Open Draft, mergeable; 5 commits | 5 | Application solver/session and MeasurementChannel provenance contribution. Not merged. Review its dependency against upstream solver/provider work before integration; do not mistake mergeability for approval or merge completion. |
| [Subhendu #1703](https://github.com/SubhenduMishra29/GridForge/pull/1703) | Control project dirty-state status → #1696 branch | Open Draft, mergeable; 2 commits | 2 | Isolated UI contribution based on #1696 head 4718b3d6. Uses Application `is_dirty`; no duplicate dirty-state authority. Not merged. |
| [Subhendu #1704](https://github.com/SubhenduMishra29/GridForge/pull/1704) | Discipline-scoped shared SelectionManager → #1696 branch | Open Draft, mergeable; 1 commit | 1 | Adds selection-state snapshots and domain-scoped clear while preserving legacy flattened signal; keeps Control/Protection selection off SLD graphics. Enables required API for #1700 workspace. Not merged. |
| [Madhuri #276](https://github.com/madhuri196mishra-cpu/GridForge/pull/276) | `reconcile/issue-275-backlog-2026-12-14` → `main` | Open Draft, mergeable; 1 file | 1 | Audit/register-only PR containing this reconciliation inventory. No product source changes; not a claim of backlog completion. |

## 4. Dependency and overlap map

1. Startup/DraftNetwork: source corrections from #261, #269 and #270 are already in upstream; their fork PRs and composite #272 were closed as superseded. #262–#267 focused branches still require source-level dispositions. The DraftNetwork monotonic revision/snapshot token from #257 is present in upstream.
2. Network/Power Flow exchange: #271 overlaps #260 and #272. Keep electrical exchange contracts separate from solver numerical implementations.
3. Physical instrumentation: Madhuri #274 is closed as a duplicate of Subhendu #1622 because both have the exact same head SHA. Upstream #1622 is coordinated into #1628; #1628 includes 16 of #1622's 17 changed paths, with target validation separately tracked in #1635. Madhuri #273 is closed as superseded.
4. Dynamics/provider: #260 and #271/#272 source features are present in upstream; their fork PRs were closed as superseded. Focused Subhendu #1621/#1623/#1628 and #1694 remain the authoritative review surfaces. Preserve independent plugin solver implementations and Application-owned orchestration.
5. Dynamics/instrumentation consolidation: Subhendu #1628 is explicitly an inventory/review surface, not a merge candidate alongside #1621–#1625. Subhendu's comments record 6/6 #1621 solver source patches, 46/46 #1623 plugin source patches, and most #1622/#1624/#1625 source patches as already present in #1628; the remaining differing files require hunk-level reconciliation. #1635 is the focused instrumentation target-validation correction. #1626/#1627 are closed unmerged and require preservation checks.
6. Workbench: #1696 is the SLD integration base; #1700 is Control; #1701 is solver/session. No duplicate editor/application authority and no monolithic merge.

## 5. First source audit completed

- Fetched Subhendu `main` at `76539da18a5ad4098e88ebd2893e50825fe2e279`.
- Confirmed #261's CommandManager history-scope property and main.py playback scene access are blob-identical to upstream. Its Application and DraftNetwork diagnostic patches are present in upstream source, although the complete files have additional upstream differences and therefore different blob SHAs.
- Confirmed #269's `ui/equipment/symbol/symbol_base.py` is blob-identical to upstream.
- Confirmed #270's `ui/canvas/canvas_hit.py` is blob-identical to upstream.
- Confirmed #273/#274 have extensive source overlap; the shared `core/persistence/project_package.py` blob is identical, while seven other inspected common source paths differ. Confirmed Madhuri #274 and Subhendu #1622 share the exact head SHA. Closed Madhuri #274 as a duplicate after confirming the authoritative PR preserves the same 17-path contribution; #1622 is coordinated into #1628.
- No source code was changed in this initial inventory batch. No tests/CI/runtime/GUI checks were run.

## 6. Prioritized remaining execution

| Priority | Work item | Owner/action | Closure evidence |
|---|---|---|---|
| P0 | Finish startup/DraftNetwork source reconciliation | Madhuri: compare #261/#269/#270 and #268/#272 against upstream; contribute only missing focused deltas | Exact source diff and fetched-back focused PR; no stale-base monolith |
| P1 | Physical instrumentation lifecycle and terminal/winding validation | Madhuri: reconcile #273/#274, select one canonical implementation and remove duplicate contributions only after preservation is proven | Application/Core/persistence source map, Modification_Register, focused contribution |
| P2 | Network/Power Flow exchange | Madhuri: isolate #271 unique source and reconcile with #260/#272 | Canonical exchange contract and focused contribution |
| P3 | Solver provider/dynamics | Madhuri + Subhendu coordination: compare #260 and #1701 with upstream #1694 and #1621–#1628; preserve independent plugin/provider implementations | Versioned provider contract, backend registry and Application orchestration source mapping |
| P4 | Control workbench | Madhuri + Subhendu: reconcile #1700 independently of SLD-only #1696 | Shared project identity/lifecycle/read models, Control command and persistence source review |
| P5 | DWG export | Madhuri: keep #19 isolated until foundational integration is reconciled | Explicit export workflow and persistence/backend scope review |

## 7. Change log

- 2026-12-14: Created this initial register on a new branch from Madhuri `main` at `9c84053affc8555beb905c84a57901846f2f0c8a`. This is an inventory checkpoint, not a claim that the backlog is cleared.

- 2026-12-14: Closed Madhuri PR #274 as a duplicate of Subhendu PR #1622 after exact head-SHA and changed-path confirmation; source history remains preserved upstream.

- 2026-12-14: Closed Madhuri PR #273 as superseded by the later #274/#1622 source lineage. No source history was deleted.
- 2026-12-14: Updated the #271 disposition: its functional exchange source and tests are already present in upstream; workflow-only changes remain deferred under the explicit no-workflow restriction.

## 8. Additional authoritative coordination

| Upstream PR | Current disposition | Relationship to Madhuri backlog |
|---|---|---|
| [#1621](https://github.com/SubhenduMishra29/GridForge/pull/1621) | Open Draft, non-mergeable | Six solver state/network-stage source patches are recorded as byte-identical in #1628; focused PR remains the review surface. |
| [#1622](https://github.com/SubhenduMishra29/GridForge/pull/1622) | Open Draft, non-mergeable | Exact head SHA matches former Madhuri #274. Source is mostly represented in #1628; target-validation test is separately tracked. |
| [#1623](https://github.com/SubhenduMishra29/GridForge/pull/1623) | Open Draft, non-mergeable | 46 shared plugin source paths are recorded as byte-identical in #1628. |
| [#1624](https://github.com/SubhenduMishra29/GridForge/pull/1624) | Open Draft, non-mergeable | Instrumentation schedule export; overlaps #1628 on 7/8 shared source files. Application hunk requires reconciliation. |
| [#1625](https://github.com/SubhenduMishra29/GridForge/pull/1625) | Open Draft, non-mergeable | Physical source/inventory foundation; #1628 shares its measurement source file, while Application instrumentation file requires reconciliation. |
| [#1628](https://github.com/SubhenduMishra29/GridForge/pull/1628) | Open Draft, non-mergeable; 78 files | Explicitly designated by Subhendu as inventory/review surface only. Do not merge with focused #1621–#1625. |
| [#1635](https://github.com/SubhenduMishra29/GridForge/pull/1635) | Open Draft, non-mergeable | Focused Core equipment / transformer winding target validation; corrects the unsupported Transformer.winding call from the earlier instrumentation branch. |
| #1630 | Closed unmerged | Its creation_schema.py source correction for breaker/disconnector phase-domain field dispositions is already blob-identical to upstream main. |
| [#1694](https://github.com/SubhenduMishra29/GridForge/pull/1694) | Open Draft, mergeable | Dynamic-component contract and classical adapter; overlaps #1628 on solver dynamics exports and component contract. Reconcile before any merge. |

## 9. Additional closure record

- 2026-12-14: Closed Madhuri #261, #268, #269 and #270 as superseded after confirming their relevant production source changes are present in authoritative upstream. Test-only differences remain preserved on their branches; no test files were ported or executed.
- 2026-12-14: Closed Madhuri #271 after confirming the Application network/power-flow exchange source and related focused tests are already blob-identical to upstream. Workflow-only differences were not ported.
- 2026-12-14: Register updated with Subhendu #1621–#1625, #1628, #1635 and #1694 coordination details.

## 10. Remaining broad branches and blockers

- #231/#232/#257 share a large common tree (including Application, physical source identity, dynamics state-layout and generator/transformer plugin paths). No one of these branches is a safe merge unit. #232's protection phase-isolation scope is held for Subhendu's #839 ownership. #257's DraftNetwork monotonic revision/snapshot/version token is already in upstream; explicit TransformerWinding and MeasurementChannel source/diagnostic deltas still need focused review against #1622/#1635.
- #1626/#1627 are closed unmerged SLD Line/Cable replacement contributions. Their principal source capabilities are present in current Subhendu main and #1696: BranchModelService/ReplaceBranchModelCommand, ReplaceDraftConnectionWithBranchCommand, BranchReplacementTool, tool registration, and selected-branch controller/panel actions. The old branch blobs differ from #1696, so preserve the current upstream implementations; full GUI/undo/save-reopen/electrical acceptance remains unverified.
- #1700 remains non-mergeable Control staging: head 76c963 is 190 ahead / 191 behind current #1696 head 4718 across 28 paths. Its Control changes are not all present in #1696; selective reconciliation is required. #1701 remains an open 5-commit solver/session draft based exactly on current #1696 head 4718. Both remain separate dependent contributions from the SLD-only #1696 scope.
- #19 DWG export remains deferred and non-mergeable; no DWG import or CAD interoperability acceptance is claimed.
- 2026-12-14: Closed Madhuri #260 and #272 as superseded after source-level comparison confirmed the solver/provider, dynamics, Power Flow exchange, phase-domain and transient-playback capabilities are present in current upstream. Remaining test-only differences were not ported or executed.

- 2026-12-14: Draft PR #276 remains mergeable against Madhuri main and contains only the reconciliation register; its branch is preserved for continued issue #275 updates.
- 2026-12-14: Inspected the closed #1626/#1627 SLD replacement branches against current main and #1696. Their principal command/service/tool/controller capabilities are present in both current main and the #1696 branch; no re-contribution is needed. GUI and engineer-journey acceptance remains pending.
- 2026-12-14: Confirmed #257 DraftNetwork revision/snapshot/version-token APIs exist in current main. Its remaining physical source, diagnostic-quality and explicit TransformerWinding deltas are not copied; they remain blocked for focused reconciliation with #1622/#1635 and the #839 protection phase-isolation owner.
- 2026-12-14: Added the exact #1700 divergence result (190 ahead / 191 behind current #1696 head) and the selective-rebase blocker. No branch update or force-push was performed.

- 2026-12-14: Created Subhendu PR #1703 from current #1696 head `4718b3d6f8c7b0909e7444c9347079b0b48e1f84`. The two-file Control project dirty-state contribution is 2 ahead / 0 behind and mergeable; no tests/CI/GUI/runtime checks were run.
- 2026-12-14: Created Subhendu PR #1704 from current #1696 head `4718b3d6f8c7b0909e7444c9347079b0b48e1f84`. One-file SelectionManager contribution is 1 ahead / 0 behind and mergeable. It provides the discipline-specific selection API required by the Control workspace without changing Core/Application state.
## 11. Live reconciliation refresh — 2026-12-14 10:27Z

### Repository baselines
- Authoritative Subhendu main: 46c5917915b0abf9a179cbfcffca4ee8cb922022.
- Madhuri main: 3c4d7a052e769c0b9dae1638e3744efe64bc0cb4.
- Madhuri main compared with the upstream main commit: 65 ahead / 6 behind (diverged).
- Madhuri feature/control-workbench-completion: dc8a7654772897c3f078eb98127ee8d4b7a59186; 76 ahead / 1 behind Madhuri main.
- Madhuri branch inventory fetched across two pages: 186 branches. This is an inventory checkpoint; not every branch has received a complete source-diff disposition.

### Current authoritative workbench contributions
| PR | Current disposition | Evidence / next action |
|---|---|---|
| Subhendu #1696 | Open Draft, non-mergeable; head 3e098822b5106f7454134283af6f70ef7b70868e, base main | 753 ahead / 36 behind from merge base 76539da18a5ad4098e88ebd2893e50825fe2e279. The 36 upstream commits are Studies-workbench UI changes in six files. |
| Subhendu #1712 | Ready for review, mergeable, not merged | Six-file upstream Studies UI reconciliation; preserves SLD diagnostic wiring. Merge attempt was rejected by connector permissions; await authorized upstream merge. |
| Subhendu #1709 | Open Draft, mergeable, not merged; head 06e079fe43c67184a68d5e49f81d5886fc2fb394 | Control snapshot equality now uses serialized value; saver snapshots use explicit keyword arguments. Fetched back. |
| Subhendu #1710 | Open Draft, mergeable, not merged | Control signal-mapping owner snapshot restoration during activation rollback. |
| Subhendu #1714 | Open Draft, mergeable, not merged | Current-head successor to #1706; Control Ladder move boundary. |
| Subhendu #1715 | Open Draft, mergeable, not merged | Current-head successor to #1707; Application-owned Control aggregate guard. |
| Subhendu #1716 | Open Draft, mergeable, not merged | Selective #1700 extraction: domain-scoped Control selection, project reset and connection Inspector identity; no duplicate toolbar. |
| Subhendu #1717 | Open Draft, mergeability pending refresh, not merged | Modification_Register traceability update for this reconciliation cycle. |

### Control and solver staging
- Subhendu #1700 head 76c963a9a6179b9e6302e7fe9960b800f2ceddc7: 190 ahead / 198 behind #1696 head 3e098822b5106f7454134283af6f70ef7b70868e; open Draft and non-mergeable. Do not merge wholesale. Eligible selection/project-reset source was extracted into #1716; duplicate ControlToolbar, protection UI and other overlapping changes remain excluded pending hunk review.
- Subhendu #1701 head d61a9c20a6dfdca78ea91aaaf103c71b80e084da: 5 ahead / 7 behind #1696 from merge base 4718b3d6f8c7b0909e7444c9347079b0b48e1f84; open Draft. Provider/session APIs are foundation only. Application project-scope binding, session lifecycle ownership/invalidation, solver teardown, MeasurementChannel verifier/authorizer wiring and result publication remain unimplemented. No operational simulation workflow is claimed.
- Older #1706/#1707 remain open Draft and are superseded by current-head successors #1714/#1715; do not merge both lineages independently.

### Remaining fork backlog
- Open Madhuri PR inventory fetched: #276, #267, #266, #265, #264, #263, #262, #257, #232, #231 and #19.
- #276's earlier register branch is 15 ahead / 1 behind current Madhuri main and non-mergeable; this refresh is prepared from the current Madhuri main head in successor PR #277.
- #232 remains held for Subhendu #839 phase-isolation ownership.
- #257's unique TransformerWinding / physical-source MeasurementChannel deltas still require focused comparison against #1622/#1635.
- #231 remains a broad root-main sync branch; no wholesale merge.
- #19 DWG remains deferred.
- PRs #262–#267 remain open Draft; their source dispositions require individual file/commit comparison before closure. Do not close them solely to reduce counts.

### Verification boundary
- Repository/branch/PR inventories and source fetches only; no tests, CI, workflows, imports, application startup, Qt runtime or GUI checks were run.
- Draft/Ready and mergeable statuses are not integration. No PR is recorded as merged unless authoritative GitHub confirms it.

## 12. Live open-PR preservation inventory — 2026-12-15 12:50 IST

### Inventory snapshot
- Madhuri fork search returned 12 open PRs: #19, #231, #232, #257, #262–#267, #276 and #277.
- Subhendu authoritative repository search returned 31 open PRs (31 returned from the current search). This includes #1696 and current workbench/Studies/Protection contributions #1736–#1743.
- Open/Draft status and GitHub mergeability do not establish review, acceptance or merge completion.

### Madhuri open-PR dispositions from source-level inspection
| Fork PR | Observed scope/status | Preservation and contribution disposition |
|---|---|---|
| #263 | 1-file Application SLD history fallback; open Draft, mergeable | Same Application-owned SLDService document-scope correction is represented in Subhendu #1742. Keep fork branch/PR until upstream #1742 is accepted; do not create a duplicate PR. |
| #277 | 1-file backlog register refresh; open Draft, mergeable | Audit-only refresh branch. Keep as the live preservation ledger; this section records the current inventory. |
| #276 | 1-file earlier backlog register; open Draft, non-mergeable | Superseded by refreshed #277 register branch. Preserve branch/history; do not submit stale register as product code. |
| #267 | Test-only Study comparison fixture/API contract updates; open Draft | No production-code delta in patch. Preserve branch; no tests/CI or test changes in this pass. |
| #266 | Test-only transient stability fixture/topology correction; open Draft | No production-code delta in patch. Preserve branch; no test execution or port in this pass. |
| #265 | Test-only transient network/event fixture updates; open Draft | No production-code delta in patch. Preserve branch; no test execution or port in this pass. |
| #264 | 1-file Application transient read-model optional telemetry handling; open Draft | Equivalent optional-channel guards already exist in Subhendu main and #1696 branch, core/application/read_service.py. Main file SHA: 2b291747f9731c5ba79a0f9c314edfd54fea2234. No duplicate contribution required. |
| #262 | Symbol standard-reference optional persistence normalization plus a test; open Draft | Production normalization already exists in Subhendu main, ui/equipment/symbol/symbol_base.py. Main file SHA: bdf05681dd66d6be28726b385c2636ced4fe1d92. Test-only addition remains on fork branch. |
| #231 | 56 changed paths / 561 commits; open Draft, non-mergeable | Broad root-main synchronization branch. Do not merge wholesale; isolate unique source deltas only after current-head comparison. |
| #232 | 88 changed paths / 516 commits; open Draft, non-mergeable | Protection CT phase-isolation branch. Hold overlapping protection behavior for authoritative Subhendu issue #839 owner; do not duplicate or merge monolithically. |
| #257 | 100 changed paths / 537 commits; open Draft, non-mergeable | DraftNetwork revision/snapshot contracts already exist upstream. Remaining physical-source, TransformerWinding and MeasurementChannel diagnostic deltas require hunk-level comparison with #1622/#1628/#1635. |
| #19 | 41 changed paths / 462 commits; open Draft | DWG export foundation is independent and broad. Preserve it; do not merge wholesale or claim DWG import/AutoCAD interoperability. |

### Authoritative upstream contribution surfaces observed
- #1696: Engineering Workbench Foundation, open Draft.
- #1736–#1739: contingency/study authoring and Studies Workbench contributions, open Draft.
- #1740: Protection dependency integrity reconciliation, open Draft.
- #1741: Application-owned Protection Study authoring, open Draft.
- #1742: headless SLD history scope correction recovered from Madhuri #263, open Draft.
- #1743: selected live/archived Study result export, open Draft.
- Earlier focused upstream work remains open in the #1621–#1635 dynamics/instrumentation family and Control/solver contributions. Reconcile by dependency and changed-file overlap, not as one batch.

### Immediate next contribution queue
1. Keep #1741 and #1742 as authoritative contribution paths for Protection authoring and SLD history; retain fork sources until upstream review/acceptance.
2. Continue the focused #257 physical-source/TransformerWinding hunk audit against #1622/#1628/#1635. Do not move its 100-file branch as a unit.
3. Preserve #265–#267 test-only work without executing tests under the current no-tests instruction; revisit when test changes/execution are authorized.
4. Preserve #19 DWG work separately; perform dependency and source audit before creating any focused upstream PR.
5. Do not close or delete any remaining fork branch solely to reduce open-PR counts. Mark a contribution complete only after the authoritative PR is fetched back and code is present in the intended upstream branch.

### Verification boundary
- Fetched fork PR metadata and patches for #262–#267; fetched metadata for #263, #276, #277, #231, #232, #257 and #19.
- Fetched Subhendu main and #1696 branch source for optional transient telemetry and symbol standard-reference normalization.
- Confirmed #264 equivalent behavior exists in Subhendu main and #1696 branch; confirmed #262 production normalization exists in Subhendu main; confirmed #263 behavior is represented by Subhendu #1742.
- No source-code changes, tests, CI, workflows, imports, runtime or GUI checks were performed in this inventory update.
## 13. Focused Madhuri #257 instrumentation/winding reconciliation — 2026-12-15

### Current PR state
- Madhuri #257 remains open Draft; current head: 21dbb192cceddfc0aefcb672a1f2b37eec833783. No merge or close action taken.
- Its patch contains 100 changed paths. It is a broad stacked branch and is not a safe contribution unit.

### Source comparison findings
- `core/application/instrumentation.py` in #257 overlaps the canonical ProjectInstrumentationCollection introduced in Subhendu #1622 and carried into #1628. The fork patch's generic `Transformer.winding(winding_id)` validation is not accepted as a contribution independently of the Core winding contract.
- `core/measurement/measurement_source.py` and physical-source identity/provisioning work overlap Subhendu #1622/#1628. They are already represented by the authoritative focused upstream contribution lineage; do not duplicate from #257.
- MeasurementChannel/application/persistence changes in #257 overlap the #1622/#1628 instrumentation lifecycle and persistence patches. The PR #257 aggregate branch combines these with unrelated DraftNetwork, solver, UI and plugin work, so it must not be merged as a unit.
- `core/model/transformer.py` in #257 proposes a new explicit `TransformerWinding` collection, including additional winding identities beyond HV/LV and a `winding()` resolver. Current Subhendu main already contains a `TransformerWinding` record (`core/model/transformer.py`, blob SHA `16a4b6b00d337a2e5c4b98b49fd87dd9744960c8`), but does not yet expose the proposed collection constructor/`configured_windings` contract.
- The focused authoritative Subhendu #1635 patch explicitly validates the current two-winding Core model and fails closed for identities other than canonical HV/LV. It also requires explicit phase-role inventory when phase-specific monitoring is requested. The broad #257 tertiary/higher-order winding expansion therefore conflicts with the current #1635 contract and cannot be ported without an explicit Core engineering decision and coordinated serializer/migration/API review.
- Subhendu #1622 and #1628 both contain the project instrumentation collection, source identity, service, and persistence lineage. #1628 remains an inventory/review surface, while focused #1622/#1635 review remains authoritative for instrumentation target behavior.

### Disposition
- **No direct source contribution from #257 in this batch.** The physical-source and project-instrumentation portions are already represented by upstream #1622/#1628; target validation is being constrained by #1635.
- Keep #257 open and preserve its branch. Do not cherry-pick the multi-winding expansion, serializer changes, or broad aggregate changes while the upstream Core contract remains HV/LV-only.
- If multi-winding support is approved later, split it into a dedicated Core Transformer contract contribution with compatible update/rollback, DTO, serializer, migration, project-package validation, and instrumentation target resolution; only then consider wiring it into Application and UI.
- Other unrelated #257 DraftNetwork, dynamics/plugin and UI deltas remain outside this focused instrumentation reconciliation and require separate source comparisons against their authoritative PRs.

### Verification boundary
- Compared all 100 fork #257 changed-file patch entries against upstream PR #1622 (17 files), #1628 (78 files), and #1635 (5 files); inspected the focused Application instrumentation, physical source, transformer model and target-validation hunks.
- Fetched current Subhendu main Transformer source and confirmed the existing `TransformerWinding` record but no explicit `windings` constructor argument or `configured_windings` API.
- No source files were modified; no tests, CI, workflows, imports, runtime or GUI checks were run.

## 14. Focused Madhuri #19 DWG export foundation audit — 2026-12-15

### Current PR state
- Madhuri #19 remains open Draft and GitHub currently reports mergeable; current head: `a75d55877b949bf8f8cd4fad79ac917acc88e759`. It reports 41 changed files, 462 commits, 8,368 additions and no deletions. Do not treat the mergeable flag as engineering approval.
- The PR description's reconciliation narrative records a 42-path tree delta and an older reconciled-head SHA; current fetched PR metadata and patch report 41 changed files and the head above. Re-fetch before any future action.

### Source inventory and architecture findings
- The patch adds an optional `plugins/dwg_export` package with immutable DrawingPlan/entity contracts, deterministic serialization, strict validation, symbol registry/catalogue review metadata, Application snapshot adapters, separate SLD and Control entity builders/projections, explicit reviewed coordinate transforms, export workflow/service, and an ODA File Converter backend.
- It adds `core/application/sld_export_snapshot.py` and `ui/canvas/sld_export_snapshot_adapter.py` as detached SLD export-boundary contracts/adapters. The current authoritative Subhendu default branch does not expose `core/application/sld_export_snapshot.py` or `plugins/dwg_export/plugin.py` at those paths (404 on direct fetch); these are not already present on that branch. The existing `pyproject.toml` already includes `plugins*` in package discovery, so the plugin package itself does not require a new package-discovery rule.
- The implementation keeps CAD backend dependencies outside Core and UI, and separates SLD and Control drawings rather than inferring a shared physical geometry. These are useful architectural boundaries, but the new Application/UI snapshot seam must be reconciled with the current #1696 project/document lifecycle and canonical read-model ownership before integration.
- Upstream #1624 is a distinct instrumentation wiring-schedule export workflow (16 changed files, open Draft); it does not provide DWG SLD/Control drawing export and is not a duplicate of #19.

### Explicit gaps / release blockers retained from PR description
- No production Drawing Manager or end-to-end GUI export action is wired.
- Protection drawings are not implemented.
- No complete standards-reviewed ANSI/IEEE and IEC 60617 industrial symbol catalogue is shipped; registry review metadata is not itself evidence that a catalogue has been independently approved.
- Site-specific coordinate mappings and ODA executable configuration must be supplied by the host/deployment.
- Same-tool conversion/round-trip checks do not establish independent AutoCAD/DWG interoperability certification.
- DWG import back into GridForge is outside this foundation.

### Disposition
- **Preserve #19 as a separate draft foundation; do not merge the 41-file/462-commit branch wholesale and do not mark it contribution-ready.** No focused upstream DWG PR is created in this audit batch.
- The detached snapshot contracts and backend-neutral plugin are potentially useful independent work, but first reconcile their Application lifecycle, SLD document authority, Control project/read-model integration and optional-dependency policy against the current #1696 head. Keep Drawing Manager/UI workflow, Protection drawings, standards catalogue completion and import as separately scoped follow-up contributions.
- Do not fold DWG export into #1624 instrumentation schedule export. Keep the outputs and domain contracts separate.

### Verification boundary
- Fetched current Madhuri #19 metadata and all 41 patch entries; inventoried every changed path and inspected the plugin README, plugin package entrypoint, Application adapter, ODA backend, Control projection/builder, SLD/Control coordinate transforms, SLD projection adapter and UI SLD snapshot adapter excerpts.
- Searched current Subhendu open PRs and fetched #1624/#1696 metadata. #1624 is a separate wiring-schedule export; #1696 remains open Draft at head `730e34885f4c673639f36eba28be175f6d78c13f` with 108 changed files.
- Confirmed `pyproject.toml` already discovers `plugins*`; confirmed the new DWG plugin and SLD export snapshot paths are absent from current authoritative default-branch contents.
- No source code changed. No tests, CI, imports, runtime, ODA conversion, CAD interoperability or GUI checks were run.
