# GridForge V2 — Workbench Balance and Remaining-Work Register

**Baseline date:** 2026-12-18  
**Authoritative implementation branch:** ui-rebuild/engineering-workbench-foundation  
**Pull request:** https://github.com/SubhenduMishra29/GridForge/pull/1696  
**Target:** main

Purpose: master backlog for tranche-based completion of the agreed commercial engineering workbench. This register is the control list. Tasks may be marked complete only with source evidence and required acceptance evidence. Do not silently drop, merge away, or infer completion of an item.

## Status rules
- IMPLEMENTED — UNACCEPTED: source exists, required engineer journey not accepted.
- PARTIAL: some behavior exists; explicit sub-tasks remain.
- NOT IMPLEMENTED: required implementation is absent or explicitly guarded/rejected.
- UNVERIFIED: source may exist, but sufficient evidence has not been collected.
- BLOCKED: prerequisite or architecture/safety decision prevents implementation.
- COMPLETE: implementation, applicable persistence/history behavior and agreed acceptance evidence are recorded.
- Tests, imports, compilation, CI/workflows, startup, runtime, GUI and numerical checks are deferred under the current instruction. Runtime-dependent acceptance cannot be COMPLETE until later verification is authorized.

## Current balance
The branch contains a substantial SLD four-region foundation, canonical Tool Shelf/action routing, Explorer/Inspector composition and Application-backed projections; substantial Control Core/Application/UI capabilities including scheduler, feedback fencing, component capability metadata, typed signal contracts and structured interlock provenance; and selected Protection/Studies/Core/persistence work. It also contains source-only regression additions and historical CI evidence for older code heads.

**The agreed workbench is not complete, not accepted as a whole, and not merged to main.** PR #1696 was re-fetched immediately before the source correction on 2026-12-18 as Open, Draft, mergeable, base main at 46c5917915b0abf9a179cbfcffca4ee8cb922022 and head efdc10539df084fb47b23cb0a8d9b858ce35e79e. The source correction advanced the head to c934c0de378398396381c7849caeb9abca0b7e84; subsequent register-only commits advance it further. No merge or issue closure is authorized.

## Tranche 0 — Baseline, inventory and integration control
- [ ] T0-01 Re-fetch authoritative PR #1696, current branch head, base/main head, open PRs and issue links before each integration tranche.
- [ ] T0-02 Maintain contribution disposition: already present / selectively integrated / rejected as duplicate or stale / still needed / blocked. Never describe already-present work as newly merged.
- [ ] T0-03 Reconcile relevant contributor branches and PRs selectively; avoid wholesale merges of divergent branches.
- [ ] T0-04 Keep this register, Modification_Register.txt and Engineer_Journey_Functional_Traceability_Register.md synchronized for every material tranche.
- [ ] T0-05 Preserve Core → Application → UI boundaries; no Qt/scene objects in Core and no direct UI mutation of Core state.
- [ ] T0-06 Keep current instruction: source correction only; no tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks until authorized.
- [ ] T0-07 Keep PR #1696 Draft and main unchanged until merge gate is reviewed and authorized.

## Tranche 1 — Shared commercial application shell
- [ ] SH-01 Complete persistent application chrome showing project identity, revision, dirty/save state and active workspace.
- [ ] SH-02 Complete persistent top navigation: Project, SLD, Control, Protection, Studies, Libraries, Reports.
- [ ] SH-03 Ensure navigation switches workspaces within one application shell, not disconnected mini-apps or duplicate shells.
- [ ] SH-04 Complete contextual toolbar/action routing for each workspace using canonical action definitions.
- [ ] SH-05 Implement global command/equipment search with actionable results and correct workspace routing.
- [ ] SH-06 Complete shared project/document switching and active-project scoping for all workspace services and diagnostics.
- [ ] SH-07 Complete shared selection/navigation contracts; reject ambiguous or foreign-project identities.
- [ ] SH-08 Complete persistent Diagnostics/Messages access, severity, source attribution and navigation.
- [ ] SH-09 Complete explicit SAVE / DISCARD / CANCEL behavior for dirty project/workspace transitions, failed saves and cancelled transitions.
- [ ] SH-10 Complete keyboard navigation, focus order, accessible names, shortcuts and non-mouse operation.
- [ ] SH-11 Complete visual hierarchy, spacing, typography, status indicators and consistent panel/tool behavior against accepted reference pack without copying third-party branding.
- [ ] SH-12 Ensure workspace activation/deactivation, project replacement and disposal do not leak timers, subscriptions, stale selection or project-scoped services.

## Tranche 2 — Four-region workbench and panel ergonomics
- [ ] WB-01 Complete four persistent regions: Tool Shelf, Project/Equipment Explorer, dominant engineering Canvas, Engineering Inspector.
- [ ] WB-02 Ensure every region hosts its actual functional widget, not a placeholder/decorative frame.
- [ ] WB-03 Complete independent horizontal resizing of Tool Shelf, Explorer, Canvas and Inspector.
- [ ] WB-04 Complete Inspector/Overlay vertical splitter behavior and contextual placement.
- [ ] WB-05 Complete contextual Tool Settings placement and adjustable height.
- [ ] WB-06 Persist user-adjusted panel dimensions and collapsed/expanded states across workspace activation and project reopen.
- [ ] WB-07 Restore remembered dimensions safely when screen size, child minimums or panel composition changes; explicit workspace sizes take precedence without disturbing unrelated splitters.
- [ ] WB-08 Complete maximize/restore behavior and preserve prior splitter dimensions.
- [ ] WB-09 Ensure selection changes do not reset manually adjusted panel dimensions.
- [ ] WB-10 Complete empty, loading, error, no-selection and narrow-window states for every region.
- [ ] WB-11 Ensure diagnostics and overlays do not obscure or unexpectedly resize the engineering canvas.
- [ ] WB-12 Complete shared panel state/disposal lifecycle without stale subscriptions or duplicate selection authorities.

## Tranche 3 — SLD engineer journeys

### Equipment placement, topology and routing
- [ ] SLD-01 Complete palette search, category browsing, symbol preview, placement preview, cancellation and committed placement.
- [ ] SLD-02 Ensure placement creates Core equipment and a separate SLD symbol with stable distinct identities.
- [ ] SLD-03 Complete automatic Bus numbering (BUS-001 etc.), editable identity and collision handling.
- [ ] SLD-04 Complete terminal-aware snapping independent of zoom/display scale.
- [ ] SLD-05 Complete orthogonal/manual routing, route bends, endpoint anchors, route ownership and line/cable/wire/draft-wire distinctions.
- [ ] SLD-06 Complete Bus-Bus and Bus-Breaker-Bus creation, open/closed breaker topology, endpoint incidence and rendered route.
- [ ] SLD-07 Complete Line/Cable conversion/replacement, branch lead geometry, deletion dependencies and undo/reopen behavior.
- [ ] SLD-08 Complete reconnect from either endpoint: select wire, choose source/target end, snap replacement endpoint, preview, commit/cancel and preserve unaffected route geometry.
- [ ] SLD-09 Complete reconnect across supported endpoint permutations; fail closed on ambiguous/stale/foreign endpoints.
- [ ] SLD-10 Complete atomic deletion of connected equipment with explicit dependency handling; preserve engineer-owned route geometry and handle orphans clearly.
- [ ] SLD-11 Complete undo/redo for placement, connection, reconnect, insertion, deletion, route edits and grouped operations.
- [ ] SLD-12 Complete save → close → reopen for equipment, topology, SLD symbols, terminal identities, transforms, route geometry, ownership and dirty state.

### Instrumentation and conductor topology
- [ ] SLD-13 Complete CT primary series insertion at first, middle and last feeder segments, including preview, commit, topology and route continuity.
- [ ] SLD-14 Implement explicit intermediate conductor/series-node identity and terminal incidence required for stacked CT/PT/CVT insertion; current guard remains until implemented.
- [ ] SLD-15 Complete multiple instruments on one feeder, including deterministic lineage, adjacency and insertion order.
- [ ] SLD-16 Complete PT/CVT phase-neutral-earth attachment and explicit primary/secondary conductor arrangements; do not infer grounding, neutral or impedance.
- [ ] SLD-17 Complete PT/CVT shunt primary electrical projection and secondary instrumentation circuits.
- [ ] SLD-18 Complete explicit grounding/bonding variants and earth/neutral return topology with declared terminals and impedances.
- [ ] SLD-19 Complete phase-domain conductor graph projection for Simple Wire/Junction/terminal components; current Bus-level snapshot is insufficient to claim conductor-level continuity.
- [ ] SLD-20 Complete CT/PT/CVT solver/sequence equivalents only from explicit commissioned parameters; retain fail-closed guards until supported.
- [ ] SLD-21 Complete deletion dependencies, history/undo/redo and save/reopen for all instrument arrangements.
- [ ] SLD-22 Complete multiple phases, reverse endpoint permutations and multi-device feeder combinations.
- [ ] SLD-23 Complete instrument property/commissioning Inspector authoring and diagnostics navigation.

### SLD interaction and acceptance
- [ ] SLD-24 Complete synchronized Explorer ↔ Canvas ↔ Inspector selection, terminal identity and connectivity inspection.
- [ ] SLD-25 Complete contextual Tool Settings, overlay, properties editing through Application commands and validation messages.
- [ ] SLD-26 Complete diagnostic-to-equipment/terminal/route navigation with project-scoped identity resolution.
- [ ] SLD-27 Complete zoom, pan, fit, rotation, keyboard shortcuts and selection behavior without duplicate/conflicting commands.
- [ ] SLD-28 Complete all SLD engineer journeys in live UI when verification is later authorized; source tests alone do not close the task.

## Tranche 4 — Control workspace

### Workspace and component authoring
- [ ] CTL-01 Complete Control activation through shared shell and canonical Tool Shelf/action routing.
- [ ] CTL-02 Complete Control Explorer hierarchy and project-scoped program/routine/component navigation.
- [ ] CTL-03 Complete ladder canvas layout, rung authoring, insertion, move preview/commit, removal, selection and zoom.
- [ ] CTL-04 Complete palette-to-canvas journeys for NO/NC contacts, coils, set/reset, TON/TOF/TP timers, latches, logic gates, interlocks and undervoltage comparator.
- [ ] CTL-05 Complete configuration Inspector editors and validation for every capability descriptor.
- [ ] CTL-06 Complete component connection/disconnection with typed port validation and clear diagnostics.
- [ ] CTL-07 Complete action binding create/edit/remove with correct distinction between Control ID, component ID and input/output identity.
- [ ] CTL-08 Complete SnapIntent normalization, Control tool activation ownership, zoom-step caller contract, UI-boundary ExecutionError handling and unresolved icon registration audit.
- [ ] CTL-09 Complete signal mapping authoring from engineering source to exact Control destination, including signal type, phase/basis, unit, quality and timestamp-domain validation.

### Control execution, feedback and interlocks
- [ ] CTL-10 Complete project activation/bootstrap/deactivation lifecycle for Control programs, mappings, scheduler and feedback services.
- [ ] CTL-11 Complete Start/Pause/Resume/Stop/Execute Cycle operator behavior, including responsive stop/cancellation semantics for long synchronous cycles.
- [ ] CTL-12 Complete scheduler lifecycle on project switch, program mutation, reset, workspace disposal and failures; retain Application ownership of cadence/time.
- [ ] CTL-13 Complete manual/scheduled cycle arbitration, monotonic simulation time and deterministic failure reporting.
- [ ] CTL-14 Complete authenticated post-dispatch physical readback using trusted time/domain and explicit Evaluate Readback; never accept retained pre-dispatch samples.
- [ ] CTL-15 Complete interlock configuration, fail-closed evaluation, multi-input attribution, quality/freshness handling and no-dispatch guarantee.
- [ ] CTL-16 Complete provenance from engineering source/channel through mapping/interlock/blocked decision/diagnostic.
- [ ] CTL-17 Implement project-scoped diagnostic navigation resolver for Control ID, component ID, interlock ID, input name and source identity; handle unique, missing, partial and ambiguous targets explicitly. **Status: IMPLEMENTED—UNACCEPTED; static re-audit correction recorded 2026-12-18.** Source: `core/application/control_diagnostic_navigation.py`, `Application.resolve_control_diagnostic_navigation()`.
- [ ] CTL-18 Wire diagnostic navigation to validated Control Inspector/Canvas selection paths without global caches or cross-project lookup. **Status: IMPLEMENTED—UNACCEPTED; project/read-model/generation fences corrected 2026-12-18.** Source: `ui/control/control_workspace.py`; exact unique active-project targets only.
- [ ] CTL-19 Complete read-only execution report and operator navigation to responsible component, mapping and source. **Status: IMPLEMENTED—UNACCEPTED—read-only execution report and structured diagnostic list expose execution outcome, mapping/input/source provenance and exact responsible-component navigation; engineer-journey/runtime acceptance remains pending.**
- [ ] CTL-20 Complete Control persistence/save-reopen of program, component configuration, connections, mappings, interlocks and action bindings.
- [ ] CTL-21 Complete Control undo/redo for component create/configure/move/remove, wiring, mappings, interlocks and action bindings.
- [ ] CTL-22 Complete reset/restart semantics; ensure no stale runtime, scheduler, feedback or project context survives.
- [ ] CTL-23 Complete Control journey: create → configure → connect → map → evaluate → interlock → dispatch → readback → save/reopen.

## Tranche 5 — Protection workspace
- [ ] PRO-01 Complete Protection activation, navigation, Explorer, Canvas/diagram and Inspector in shared shell.
- [ ] PRO-02 Complete protection device catalog, settings editors, commissioning and explicit CT/PT/CVT association.
- [ ] PRO-03 Complete source instrument, terminal, polarity, phase and unit validation for each supported relay function.
- [ ] PRO-04 Complete protection zone/connectivity authoring with project-scoped references.
- [ ] PRO-05 Complete fault scenario authoring, fault type/phase/ground configuration and validation.
- [ ] PRO-06 Complete evaluation lifecycle, queue/cancellation/failure handling and stale dependency detection.
- [ ] PRO-07 Complete relay settings, trip logic, interlocks and Control command integration within ownership boundaries.
- [ ] PRO-08 Complete coordination/TCC grading, comparison, reports and evidence/provenance presentation.
- [ ] PRO-09 Complete currently PARTIAL ANSI functions (including ANSI 40 and ANSI 78) before presenting as activation-ready; keep unsupported functions disabled.
- [ ] PRO-10 Complete ANSI 64/64REF and ANSI 87 end-to-end settings, source, evaluation and archive/report integration where supported.
- [ ] PRO-11 Complete Protection dependency freshness/completeness and archived evaluation status.
- [ ] PRO-12 Complete Protection persistence, undo/redo, project switching and save/reopen.
- [ ] PRO-13 Complete Protection GUI engineer journeys; do not infer unsupported electrical equivalents.

## Tranche 6 — Studies workspace and evidence lifecycle
- [ ] STD-01 Complete Studies activation, navigation, Explorer, case editor, results and Inspector in shared shell.
- [ ] STD-02 Complete Study Case authoring and canonical configuration fingerprint.
- [ ] STD-03 Complete resolved provider/backend/version/options provenance and reproducible execution manifest.
- [ ] STD-04 Complete input manifest validation and source/revision binding, including transient-input reproducibility.
- [ ] STD-05 Complete lifecycle event ordering, scheduler submission failure, queue/cancellation and stale-result handling.
- [ ] STD-06 Complete Power Flow case authoring, execution, validation and results presentation.
- [ ] STD-07 Complete Short-Circuit fault authoring for supported phase/fault-leg combinations and explicit refusal for unsupported instrument equivalents.
- [ ] STD-08 Complete Transient Stability case authoring, initialization, execution and result presentation.
- [ ] STD-09 Complete result currentness, dependency freshness and revision binding.
- [ ] STD-10 Complete archive save/open, integrity validation, provenance and repeatable result reconstruction.
- [ ] STD-11 Complete archive comparison with physical identity reconciliation; suppress deltas for missing, ambiguous or mismatched evidence.
- [ ] STD-12 Complete CSV/JSON/report exports with provenance and evidence disposition.
- [ ] STD-13 Complete winding, grounding-electrode and return-segment evidence comparison only when physical bases match.
- [ ] STD-14 Complete inventory of unsupported/partial pairwise electrical combinations; never infer numerical equivalence.
- [ ] STD-15 Complete Studies GUI workflow, project switching, persistence and results navigation.

## Tranche 7 — Libraries, Reports and commercial integration
- [ ] LIB-01 Complete equipment/model libraries and searchable catalog navigation.
- [ ] LIB-02 Complete library editors, validation, versioning and project-scoped model references.
- [ ] LIB-03 Complete line/cable electrical data editors and manufacturer/nameplate data lifecycle.
- [ ] LIB-04 Complete transformer, generator, motor, instrument and protection model editors with explicit units and commissioning state.
- [ ] REP-01 Complete unified Reports workspace and report catalog.
- [ ] REP-02 Complete report generation for SLD, Control, Protection and Studies.
- [ ] REP-03 Complete comparison, diagnostics, provenance and revision/evidence traceability in reports.
- [ ] REP-04 Complete report export, archive linkage and reproducibility.
- [ ] INT-01 Complete cross-workspace links: SLD equipment ↔ instrument ↔ Control signal ↔ protection relay ↔ Study case/result.
- [ ] INT-02 Complete cross-workspace diagnostics navigation and shared selection where identities are valid.
- [ ] INT-03 Complete common dirty-state, save/reopen, revision, undo/redo and project lifecycle policies.
- [ ] INT-04 Complete consistent visual/interaction behavior across Project, SLD, Control, Protection, Studies, Libraries and Reports.

## Tranche 8 — Final acceptance and main integration (deferred until authorized)
- [ ] ACC-01 Review every task and trace it to engineer journey, issue or explicit non-goal.
- [ ] ACC-02 Obtain user-approved verification window before tests/imports/compile/CI/workflows/startup/runtime/GUI/numerical checks.
- [ ] ACC-03 Execute authorized verification plan and record exact code head, commands, results and failures without overstating coverage.
- [ ] ACC-04 Complete live visual review against agreed reference pack and four-region layout.
- [ ] ACC-05 Complete save/close/reopen and undo/redo acceptance across supported workspaces.
- [ ] ACC-06 Review architecture, API compatibility, package exports, imports, initialization and UI lifecycle after authorization.
- [ ] ACC-07 Reconcile relevant PR contributions; ensure no valuable work is lost or duplicated.
- [ ] ACC-08 Review diff hygiene, unintended docs/Markdown changes, generated files and Modification_Register.txt.
- [ ] ACC-09 Update all traceability statuses; source presence or authored regression alone never closes a task.
- [ ] ACC-10 Confirm required corrections are in authoritative main before closing their issues.
- [ ] ACC-11 Obtain explicit merge authorization; only then merge PR #1696 or reconciled successor to main.
- [ ] ACC-12 Freeze accepted baseline and publish final open-gap list; carry no unresolved task silently forward.

## Tranche execution protocol
1. Fetch current branch/main/PR and relevant task/source/register sections before each tranche.
2. Select a bounded set of related tasks; preserve all other open items unchanged.
3. Implement within existing architecture; do not replace working subsystems wholesale.
4. Fetch back every changed source file and register; reconcile contributor overlap.
5. Update statuses and evidence here and in the two existing engineering registers.
6. State exactly what changed, what remains and what was not verified.
7. Continue to the next tranche when requested. Never treat a source-only tranche as runtime acceptance.

**Completion rule:** Workbench completion requires every applicable task closed with evidence, unsupported capabilities explicitly documented, user acceptance of engineer journeys and the authorized integration/merge gate satisfied.

### 2026-12-18 — Control diagnostic navigation identity reconciliation (CTL-17 / CTL-18; CTL-19 prerequisite)

- Re-fetched PR #1696 and the active Control implementation branch before editing; reconciled the existing diagnostic-navigation contribution rather than duplicating its resolver or UI list.
- Corrected interlock resolution to require an active configured interlock and an action binding that references that exact interlock. Configured interlock required-input names are treated as input names, never as component IDs.
- Corrected action-binding fallback to use the canonical read-model `source_component_id`; mapping targets remain resolved through exact ControlSignalMapping destination/source identities.
- Added explicit `missing` outcomes alongside `resolved`, `partial`, `ambiguous` and `unavailable`; validates the Control read model's project identity and rejects stale/foreign component identities.
- Extended the UI path to accept structured component-only diagnostics, recheck the same project/read-model/activation generation immediately before SelectionManager selection, and report matched input/source identities to the operator.
- CTL-17/18/19 are IMPLEMENTED—UNACCEPTED. CTL-20 persistence, CTL-21 undo/redo, CTL-22 reset/restart and CTL-23 full journey remain open.
- Verification boundary: source inspection and GitHub fetch-back only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run. No merge or issue closure was performed.


### 2026-12-18 — CTL-19 Inspector mapping/source focus refinement

- Extended the existing structured diagnostic display to show the exact four-part engineering source identity, in addition to Control/component/interlock/input identity.
- After the existing Application resolver and project/read-model/activation-generation fences resolve one component, the workspace selects the canonical Control component and focuses exactly one signal mapping matching the component plus resolver-matched inputs/source identities.
- The Inspector selects the corresponding project mapping and exact source row when present. Multiple matches remain unselected; absent mapping/source rows are reported instead of inferred.
- CTL-19 remains IMPLEMENTED—UNACCEPTED. Operator journey and interactive acceptance remain pending; no prohibited checks were run.
