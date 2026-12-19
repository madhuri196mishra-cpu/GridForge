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

**The agreed workbench is not complete, not accepted as a whole, and not merged to main.

**2026-12-19 shell tranche update:**

**2026-12-19 contextual-toolbar tranche update:** canonical action definitions now drive a second persistent contextual toolbar. Toolbar actions dispatch through UIActionRouter, use router-provided enabled/checked state, and are filtered by active workspace. The current mapping includes core SLD editing/navigation/history actions and editor-scoped Control/Protection/Studies tools. SH-04 remains PARTIAL; no GUI acceptance is claimed. Latest PR head after this tranche: `6900782fd59038cf9f9309b1f77967fa33acc629`. persistent top-level navigation and project/revision/save-state chrome have been added to `MainWindow` and wired to the composition-owned `WorkspaceController` / `ProjectWorkspaceApplicationAdapter`. SLD, Control, Protection and Studies navigation have activation routes. Project, Libraries and Reports remain visible but disabled because independent canonical workspace definitions/activation routes are not yet implemented. This is source implementation only; no execution or GUI acceptance is claimed.** PR #1696 was re-fetched at the start of the 2026-12-19 Subhendu shell tranche as Open, Draft, mergeable, base main at 46c5917915b0abf9a179cbfcffca4ee8cb922022 and head 6aa848dd058cba3f0779512cb3c13949e9e8ee21. The shell implementation below has since advanced the PR head; the latest head is recorded in the tranche entry. The source/register commits remain on the Draft branch; no merge or issue closure is authorized.

## Tranche 0 — Baseline, inventory and integration control
- [ ] T0-01 Re-fetch authoritative PR #1696, current branch head, base/main head, open PRs and issue links before each integration tranche.
- [ ] T0-02 Maintain contribution disposition: already present / selectively integrated / rejected as duplicate or stale / still needed / blocked. Never describe already-present work as newly merged.
- [ ] T0-03 Reconcile relevant contributor branches and PRs selectively; avoid wholesale merges of divergent branches.
- [ ] T0-04 Keep this register, Modification_Register.txt and Engineer_Journey_Functional_Traceability_Register.md synchronized for every material tranche.
- [ ] T0-05 Preserve Core → Application → UI boundaries; no Qt/scene objects in Core and no direct UI mutation of Core state.
- [ ] T0-06 Keep current instruction: source correction only; no tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks until authorized.
- [ ] T0-07 Keep PR #1696 Draft and main unchanged until merge gate is reviewed and authorized.



**2026-12-19 global command/equipment search tranche update:** extended the existing command palette to include searchable active-project equipment results sourced from `Application.read_network()`. Selecting a result validates the current project object, activates SLD, selects its exact equipment identity and reveals Explorer. SH-05 remains PARTIAL; no GUI acceptance is claimed.

## Tranche 1 — Shared commercial application shell
- [ ] SH-01 Complete persistent application chrome showing project identity, revision, dirty/save state and active workspace. **PARTIAL —** project identity, save/dirty state and active workspace are projected in the persistent top chrome; revision displays only when exposed by ProjectContext. Revision source and complete project/revision lifecycle acceptance remain open.
- [ ] SH-02 Complete persistent top navigation: Project, SLD, Control, Protection, Studies, Libraries, Reports. **PARTIAL —** all seven entries are represented; SLD, Control, Protection and Studies are enabled; Project, Libraries and Reports are deliberately disabled until their canonical workspace routes exist.
- [ ] SH-03 Ensure navigation switches workspaces within one application shell, not disconnected mini-apps or duplicate shells. **PARTIAL —** the four enabled engineering entries activate canonical workspaces in the same shell; the three disabled entries remain outstanding.
- [ ] SH-04 Complete contextual toolbar/action routing for each workspace using canonical action definitions. **PARTIAL —** added a persistent contextual toolbar projected from canonical ActionDefinitions and routed through UIActionRouter. SLD editing/navigation/history actions and editor-scoped Control/Protection/Studies tools are included. Remaining: complete workspace-specific non-tool actions, context/selection refresh coverage, and later GUI acceptance.
- [ ] SH-05 Implement global command/equipment search with actionable results and correct workspace routing. **PARTIAL —** the existing Ctrl+K command palette now searches the active project's Application network read model as well as canonical actions/tools. Equipment results route to SLD, validate the current identity, select the exact equipment ID and reveal Explorer. Remaining: broader cross-workspace object search, result freshness/ambiguity handling and GUI acceptance.
- [ ] SH-06 Complete shared project/document switching and active-project scoping for all workspace services and diagnostics. **PARTIAL — 2026-12-19:** shared Messages/Events now tracks the active Application project ID, clears event history and targeted diagnostic navigation on ProjectLoaded/ProjectClosed, and ignores events that lack or mismatch the active project identity. Main composition supplies active ProjectContext ID and ProjectLifecycle.activation_generation. Event projection now rejects messages without matching project ID and activation generation, ignores queued ProjectLoaded notifications that do not match the live lifecycle, and ignores delayed ProjectClosed notifications while a newer project is active. Existing ProjectWorkspaceApplicationAdapter remains the canonical transactional project/document switch authority. Remaining: audit and scope every Control/Protection/Studies/SLD service and diagnostic stream; confirm non-Study event producers consistently publish project_id + activation_generation; verify document switching and stale async result rejection. Source-only; no tests/runtime/GUI checks.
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
- [ ] CTL-01 Complete Control activation through shared shell and canonical Tool Shelf/action routing. **IMPLEMENTED — UNACCEPTED (source-reviewed):** canonical Control workspace, editor-scoped ToolShelf activation and active-tool projection route through the shared WorkspaceController. Runtime/GUI acceptance pending.
- [ ] CTL-02 Complete Control Explorer hierarchy and project-scoped program/routine/component navigation. **MERGED — INTEGRATION/ACCEPTANCE PENDING (PR #1897, merge commit `11660413bc2a5db5dfc7809523aac4cad2737077`):** read-only Project → Ladder Program → Rungs → Components projection and workspace selection bridge are in the workbench branch; `ControlWorkspace.editor_explorer` is exposed. Current `ControlSurfaceHost` still constructs `ControlEditor` without injecting this widget, so visible shared-shell Explorer integration remains outstanding. Current read model has no routine collection.
- [ ] CTL-03 Complete ladder canvas layout, rung authoring, insertion, move preview/commit, removal, selection and zoom. **IN PROGRESS — Madhuri source implementation on latest canonical base `275984a4557f4ea839f58ff9cf5503d625dae7cf`:** transactional `InsertLadderRung` Application command with prior-order undo restoration; Control toolbar “Insert Before”; rung drag preview/commit via `MoveLadderRung`; existing `NavigationController` wheel/zoom-in/zoom-out/fit integration and lifecycle disposal; component-extent-based rail and scene width; source regression coverage authored. Existing append/remove/select paths retained. Source review/fetch-back pending; no tests or GUI acceptance run.
- [ ] CTL-04 Complete palette-to-canvas journeys for NO/NC contacts, coils, set/reset, TON/TOF/TP timers, latches, logic gates, interlocks and undervoltage comparator.
- [ ] CTL-05 Complete configuration Inspector editors and validation for every capability descriptor.
- [ ] CTL-06 Complete component connection/disconnection with typed port validation and clear diagnostics.
- [ ] CTL-07 Complete action binding create/edit/remove with correct distinction between Control ID, component ID and input/output identity.
- [ ] CTL-08 Complete SnapIntent normalization, Control tool activation ownership, zoom-step caller contract, UI-boundary ExecutionError handling and unresolved icon registration audit. **PARTIAL:** structured ApplicationError/ExecutionError handling for placement, removal, move and signal connect/disconnect implemented and source-reviewed; status feedback and transient-preview cleanup added. The NavigationController zoom-step contract is now wired into the Control Ladder view by the CTL-03 source batch. Remaining: SnapIntent normalization, activation ownership contract and icon-registration audit; full source review/acceptance pending.
- [ ] CTL-09 Complete signal mapping authoring from engineering source to exact Control destination, including signal type, phase/basis, unit, quality and timestamp-domain validation.

### Control execution, feedback and interlocks
- [ ] CTL-10 Complete project activation/bootstrap/deactivation lifecycle for Control programs, mappings, scheduler and feedback services.
- [ ] CTL-11 Complete Start/Pause/Resume/Stop/Execute Cycle operator behavior, including responsive stop/cancellation semantics for long synchronous cycles. **Status: IMPLEMENTED—UNACCEPTED — both periodic and manual cycles execute on the Application-owned worker; Pause/Stop requests return without waiting for the active cycle; LogicEngine cancellation checkpoints roll back partial evaluation and prevent dispatch before commit; queued UI event delivery is enforced for projection, status and Protection subscribers. Runtime/GUI acceptance remains pending; an individual component call is cooperatively cancellable only at its boundary.**
- [ ] CTL-12 Complete scheduler lifecycle on project switch, program mutation, reset, workspace disposal and failures; retain Application ownership of cadence/time. **Status: IMPLEMENTED—UNACCEPTED — project transitions fence scheduled/manual work before activation; Control mutations and runtime reset request cancellation; stale scope fails closed; disposal stops polling and cancels work; failure state prevents resubmission. Runtime/GUI lifecycle acceptance remains pending.**
- [ ] CTL-13 Complete manual/scheduled cycle arbitration, monotonic simulation time and deterministic failure reporting. **Status: IMPLEMENTED—UNACCEPTED — one outstanding manual/scheduled Future is explicitly collected before transitions; Start/Resume/manual submission reject conflicting outstanding work; Application execution lock and single worker serialize cycles; project-scoped non-decreasing simulation time and monotonic scheduler deadlines are retained; unexpected worker exceptions are rendered deterministically. Runtime race/timing/failure acceptance remains pending.**
- [ ] CTL-14 Complete authenticated post-dispatch physical readback using trusted time/domain and explicit Evaluate Readback; never accept retained pre-dispatch samples. **Status: IMPLEMENTED—UNACCEPTED — immutable cycle result carries trusted post-dispatch clock/domain; feedback requires exact executed decision and matching active project generation; authenticated snapshot enforces source/producer/domain/freshness; stale or pre-fence samples are rejected; explicit Evaluate Readback remains separate from dispatch. Hardware/producer/clock acceptance remains pending.**
- [ ] CTL-15 Complete interlock configuration, fail-closed evaluation, multi-input attribution, quality/freshness handling and no-dispatch guarantee. **Status: IMPLEMENTED—UNACCEPTED — non-empty unique inputs required; Inspector supports exact multi-port selection and action-binding attachment; mapping gaps are visible and ambiguous destinations rejected; invalid/missing/stale/future inputs block and are excluded from command dispatch. Runtime/commissioning no-dispatch acceptance remains pending.**
- [ ] CTL-16 Complete provenance from engineering source/channel through mapping/interlock/blocked decision/diagnostic. **Status: IMPLEMENTED—UNACCEPTED — source identity, quality, timestamp/domain/freshness are carried through mapping, interlock, blocked decision, immutable diagnostic and ControlWorkspace report/navigation; runtime engineer-journey acceptance remains pending.**
- [ ] CTL-17 Implement project-scoped diagnostic navigation resolver for Control ID, component ID, interlock ID, input name and source identity; handle unique, missing, partial and ambiguous targets explicitly. **Status: IMPLEMENTED—UNACCEPTED; static re-audit correction recorded 2026-12-18.** Source: `core/application/control_diagnostic_navigation.py`, `Application.resolve_control_diagnostic_navigation()`.
- [ ] CTL-18 Wire diagnostic navigation to validated Control Inspector/Canvas selection paths without global caches or cross-project lookup. **Status: IMPLEMENTED—UNACCEPTED; project/read-model/generation fences corrected 2026-12-18.** Source: `ui/control/control_workspace.py`; exact unique active-project targets only.
- [ ] CTL-19 Complete read-only execution report and operator navigation to responsible component, mapping and source. **Status: IMPLEMENTED—UNACCEPTED—read-only execution report and structured diagnostic list expose execution outcome, mapping/input/source provenance and exact responsible-component navigation; diagnostic navigation now focuses exactly one matching mapping row and source row in the Inspector, failing closed on missing/ambiguous matches; engineer-journey/runtime acceptance remains pending.**
- [ ] CTL-20 Complete Control persistence/save-reopen of program, component configuration, connections, mappings, interlocks and action bindings. **Status: IMPLEMENTED—UNACCEPTED; existing branch serialization/activation path reconciled 2026-12-18.** Save/reopen identity acceptance remains pending.
- [ ] CTL-21 Complete Control undo/redo for component create/configure/move/remove, wiring, mappings, interlocks and action bindings. **Status: IMPLEMENTED—UNACCEPTED — static re-audit confirms transaction inverses for all registered Control mutation handlers and project-scoped CommandManager undo/redo; history now requests non-blocking cycle cancellation before replay. Runtime state-equivalence/engineer acceptance remains pending.**
- [ ] CTL-22 Complete reset/restart semantics; ensure no stale runtime, scheduler, feedback or project context survives. **Status: IMPLEMENTED—UNACCEPTED — runtime generation advances on reset, mutation and project transition; cycle results carry generation; UI discards stale Futures; feedback rejects stale generations; reset fences execution, resets LogicEngine/clock/scheduler scope and publishes runtime reset state. Runtime reset/restart acceptance remains pending.**
- [ ] CTL-23 Complete Control journey: create → configure → connect → map → evaluate → interlock → dispatch → readback → save/reopen. **Status: IMPLEMENTED—UNACCEPTED — source paths reconciled across capability-generated palette, Application configuration/connection/mapping commands, interlock authoring/dispatch fence, worker execution, authenticated readback and project.json persistence/activation. End-to-end engineer journey/save-reopen acceptance remains pending.**

## Tranche 5 — Protection workspace
- [ ] PRO-01 Complete Protection activation, navigation, Explorer, Canvas/diagram and Inspector in shared shell. **Status: IMPLEMENTED—UNACCEPTED — registered in default workspace navigation; shared shell surfaces and contextual tools wired; Explorer/Canvas/Inspector/Diagnostics/Status use canonical Application and SelectionManager; queued events and disposal reconciled. GUI acceptance remains pending.**
- [ ] PRO-02 Complete protection device catalog, settings editors, commissioning and explicit CT/PT/CVT association. **Status: PARTIAL — CT current and PT/CVT voltage binding authoring, physical endpoint validation, project-scoped CT commissioning evidence record/command/persistence foundation, and catalog-driven creation/settings for supported functions are implemented. ANSI 50N/51N/64 residual-current source and multi-CT commissioning authoring remain; commissioning capture, calibration/approval policy and runtime acceptance remain pending.**
- [ ] PRO-03 Complete source instrument, terminal, polarity, phase and unit validation for each supported relay function. **Status: IMPLEMENTED—UNACCEPTED — function input contracts and Application validation enforce signal/phase/unit/quality; physical binding validates CT/PT/CVT identity, ratio, source endpoint and secondary terminal; CT topology and P1/P2 identity are persisted; commissioning validates explicit polarity and phase. Per-function field commissioning acceptance remains pending.**
- [ ] PRO-04 Complete protection zone/connectivity authoring with project-scoped references.
- [ ] PRO-05 Complete fault scenario authoring, fault type/phase/ground configuration and validation.
- [ ] PRO-06 Complete evaluation lifecycle, queue/cancellation/failure handling and stale dependency detection.
- [ ] PRO-07 Complete relay settings, trip logic, interlocks and Control command integration within ownership boundaries.
- [ ] PRO-08 Complete coordination/TCC grading, comparison, reports and evidence/provenance presentation.
- [ ] PRO-09 Complete currently PARTIAL ANSI functions (including ANSI 40 and ANSI 78) before presenting as activation-ready; keep unsupported functions disabled.
- [ ] PRO-10 Complete ANSI 64/64REF and ANSI 87 end-to-end settings, source, evaluation and archive/report integration where supported. **Source hardening added: ANSI 64 rejects mixed physical input_channel_ids when its explicit derived residual-current source is configured; authored regression remains unexecuted.**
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

### 2026-12-18 — Control project persistence reconciliation (CTL-20)

- The active PR branch already contains ControlConfiguration and ControlSignalMapping persistence; this tranche reconciled the source path rather than adding a duplicate serializer.
- ControlConfiguration round-trips program/rungs/components/configuration/connections/dependencies, action bindings, interlocks, dynamic associations and feedback bindings. ControlSignalMapping round-trips source/destination contracts and typed signal/phase/unit expectations.
- ProjectPersistenceService loads and saves both `control` and `control_signal_mapping`; Application bootstrap activates the loaded configuration/mapping and snapshots them for save with project/generation ownership checks.
- CTL-20 is IMPLEMENTED—UNACCEPTED. Save/reopen identity acceptance remains deferred. CTL-21 undo/redo, CTL-22 reset/restart and CTL-23 full journey remain open.
- No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run.

### 2026-12-18 — CTL-11 responsive cancellation architecture gap

- Static source reconciliation confirms `ControlWorkspace._poll_scheduler()` invokes `Application.poll_control_scheduler()` synchronously from the UI timer; the Application holds its execution lock through the full read/evaluate/interlock/dispatch cycle.
- `Application.stop_control_scheduler()` raises while `_control_scheduler_cycle_in_flight` is true. `LogicEngine.evaluate()` and `ControlEngine.evaluate()` have no cooperative cancellation callback.
- The ApplicationEventBus publishes synchronously and `ControlUpdateCoordinator.refresh()` directly calls canvas/UI refresh methods. Moving cycle execution to a worker without queued UI event delivery would violate the current Qt thread-affinity boundary.
- CTL-11 is PARTIAL and is the next implementation priority. The next batch must add cancellation-aware cycle execution and a safe worker/queued-projection boundary while preserving project locking and atomic evaluate-to-dispatch semantics. No speculative worker-thread rewrite was made in this batch.

### 2026-12-18 — CTL-21 Control history operator-boundary correction

- Reconciled the existing Application CommandManager history implementation and project/activation-scoped history ownership. Control edits already enter the canonical project-scoped transaction journal; no parallel Control-only history stack was introduced.
- Hardened ControlWorkspace Undo/Redo: stop and retire any active/paused/failed Control scheduler before history replay; clear the prior cycle report, diagnostic navigation targets and readback eligibility; invoke the canonical controller/Application project-history operation; report empty, rejected and successful transitions distinctly; refresh the current Control read model and undo/redo availability even after a failed transition.
- Selection remains reconciled by the existing Application-backed ControlUpdateCoordinator refresh; stale component identities are not retained as authoritative selection.
- CTL-21 remains PARTIAL: individual inverse/redo behavior for component creation/configuration/removal, connections, mappings, interlocks and action bindings still requires command-handler reconciliation and later acceptance. This source correction is not evidence that every mutation is reversible.
- Source commit: 0b6039f4f1b3187a5a905a833add9aafbae3d785 (ui/control/control_workspace.py).
- Verification: source inspection and fetch-back only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run. No merge or issue closure was performed.

### 2026-12-18 — CTL-11 cooperative stop-request dispatch fence (PARTIAL)

- Added an Application-owned threading.Event cancellation request. Stop sets the event before acquiring the Application execution lock, allowing a stop request from another thread to become visible while a scheduled cycle owns the lock.
- ControlCycleService checks the cancellation request after logic evaluation and before ControlExecutionService dispatch. A cancelled cycle raises ControlCycleCancelled and issues no equipment commands; Application.poll_control_scheduler transitions the scheduler to stopped rather than failed.
- The cancellation request is cleared only when a new scheduler run starts. Application event/project mutation boundaries remain serialized under the existing execution lock.
- This is a dispatch fence, not full responsive cancellation: LogicEngine/ControlEngine evaluation remains non-cooperative, and ControlWorkspace still invokes poll synchronously from its UI timer. The UI thread cannot process its own Stop click while evaluation blocks it. A worker execution boundary and queued UI-thread event/projection delivery remain required before CTL-11 can be complete.
- Source commits: 12284c87f6af488b17f8857c136a2c4bd23023bc (ControlCycleService), 720d5b101fd5c563d3ea6e20bc927855da2d0449 (Application scheduler cancellation).
- Verification: static source inspection and fetch-back only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run. No merge or issue closure was performed.


### 2026-12-18 — CTL-11 cooperative cancellation and worker scheduler (PARTIAL)

- LogicEngine accepts a thread-safe cancellation Event and checks it before evaluation, between each component evaluation, between propagation passes and immediately before committing the evaluation snapshot. Cancellation raises a distinct LogicEvaluationCancelled; the existing evaluation snapshot rollback restores component state, signal snapshots and last evaluation time before the exception escapes. A Stop arriving after that commit boundary lets the current cycle's command dispatch finish atomically; Stop then takes effect before the next cycle.
- ControlEngine propagates the cancellation request into LogicEngine. ControlCycleService translates cooperative cancellation into ControlCycleCancelled. Cancellation observed before the LogicEngine commit boundary rolls back partial evaluation and prevents equipment-command dispatch; after commit, the current cycle completes dispatch atomically.
- Application owns a dedicated single-worker Control scheduler executor and exposes poll_control_scheduler_async() plus advance_control_cycle_async() for manual stepping. A separate short-held Future lock protects submission/collection; the UI poll path reads atomic scheduler state/error fields and never waits for the execution lock held by the worker. The existing synchronous poll remains the worker's canonical execution entry; the Qt timer only submits work and collects completed Futures. Pause and Stop set thread-safe requests and return without waiting on the worker-held execution lock. Pause takes effect after the current cycle finishes atomically; Stop cancels before the LogicEngine commit boundary or lets a post-commit dispatch finish atomically. Application shutdown fences both scheduled and manual cycles before executor teardown.
- main.py already constructs UIUpdateBoundary with queued=True. The direct StatusPlugin ApplicationEvent subscriber and ProtectionWorkspace model/network event subscriber now detect publisher thread identity and queue worker-originated widget refreshes through Qt signals; their existing same-thread delivery remains synchronous. Other direct subscribers are limited to project lifecycle, SLD presentation, measurement-channel or instrumentation-wiring events, which are not emitted by the Control cycle dispatch path. No second event bus or worker-thread Qt dispatch was added.
- Status: IMPLEMENTED—UNACCEPTED. Both scheduled and manual Execute Cycle run on the Application-owned worker; Pause and Stop are non-blocking operator requests; cancellation is cooperative at component boundaries (a currently executing component cannot be pre-empted); a Stop racing after the evaluation commit boundary lets the current dispatch finish atomically. Live runtime/GUI acceptance remains deferred.
- Source commits: 63caf5d36ef75b445288dd8564dd64c48b01371c and e615576c80684a03708ec6d43dd5e44788faa143 (LogicEngine); b2b7b49fbfe6ade9e8b035387e7520dd5d38e9b8 and 30370e3f9989bad57d6e7ae10afd13c549b2f575 (ControlEngine); c7d5565155fd64fb66d94a91c108ee0df0ef97cd and 9ec4f841dcc90b38db89e8885148f7c7f7682f93 and 8dd761bc35e2d39461cb6cb8742f439fa9b96992 (ControlCycleService); b2b48ce3b483a65265d6ba7db91edd58cf95a41b, 86c9d977f1182571699c5388dbb0711b31196f66 and a7e501a6410489f4bd678a8e3eef980273ad6ebf (Application worker, non-blocking Future/state polling and shutdown); f74e10a047c0819dd9e8ee49b04ffc473424ef4a and b0a48ce061606dfe02bc78ad580acf27cc438747; c6891cd925a133d35bab10b6fe5b1e70662f1ff0; 711ba4b65b1b514ca7aa68f75d3b91b26ecfd768; 2bc07eddeacb284212582130ca3da09ec1b17311; c0589ffbe1a17d8c1ad418ccb46e439e9f890b96; c132c735b257f47361d827586a06aa15ab59aedc; f2440ebc09e81473f1c4ab184f7bffab9843af4a; 4e5272153a2870992401eb3ac3427e1caa4cf9ff; ad97e8744d5bc3ac4beac80d3b1c8baf8886f6e1; bcae2422f20ca20edea8d4c695317c71cf810aa7; dba329fe3e97550e9026ed189fd3fd50f2897e55; a906af86c67b73509162fba20952942a35cb214b; 14804509d5c4ce7ade3c5b507c16bbbbdd43b092; 8441191d75709eb43e373e388ac2245ca7a73577 (manual worker, non-blocking Pause/Stop, Future collection and operator-control state).
- Static source inspection and GitHub fetch-back only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run. No merge or issue closure was performed.


### 2026-12-18 — CTL-12 Application-owned scheduler lifecycle fencing

- Added `Application._fence_control_execution_for_lifecycle()` and serialized the complete lifecycle transition under the Application execution RLock. Project discard/new/open/close transitions fence scheduled/manual cancellation, wait for any already-running atomic cycle, and keep new manual submissions excluded until activation and revision reconciliation finish; queued stale Futures retain handles for UI result collection but cannot evaluate against the replacement project.
- Control program/configuration mutations, including history replay and action-binding changes routed through Control semantic events, now set both scheduled and manual cancellation Events and clear pending Pause before invalidating scheduler state. Queued manual work therefore cannot begin evaluation against a changed Control program.
- Runtime reset requests cancellation before acquiring the execution lock, then resets the engine, simulation clock and scheduler scope within the existing serialized Application boundary.
- Scheduler scope mismatch also fences both cancellation Events before reporting the stale project/runtime failure. Existing failed-state handling prevents automatic resubmission; explicit Start establishes a fresh scope and clears cancellation.
- Workspace disposal already stops the Qt timer, requests Application Stop (which fences scheduled and manual work), disconnects its canonical selection callback and disposes the projection coordinator. Existing queued event bridge and disposed poll guard prevent a late Future from being presented through the disposed workspace.
- CTL-12 source status: IMPLEMENTED—UNACCEPTED. Source/fetch-back review only; no runtime or GUI acceptance.


### 2026-12-18 — CTL-13 manual/scheduled arbitration and deterministic cycle outcomes

- Application now retains explicit ownership of one outstanding manual Future and exposes `collect_manual_control_cycle_future()`. A second manual submission is rejected until the prior result is collected; scheduled Start and Resume reject while a manual result remains outstanding. Scheduler restart rejects an uncollected scheduled Future, and manual stepping while the scheduler is paused rejects until its scheduled result has been collected.
- The existing single-worker executor and Application execution RLock serialize all accepted cycles. Manual submission is rejected while the periodic scheduler is running; Pause retains the scheduler's policy and clock while allowing a manual step only after the in-flight scheduled result has been collected. Resume cannot race an outstanding manual cycle.
- Application simulation time remains project/activation/configuration scoped and non-decreasing. Manual steps require a finite positive `time_step`; scheduler cadence uses Application-owned monotonic deadlines, skips missed wall-clock periods instead of replaying bursts, and advances simulation time only when a cycle evaluation completes. Failed/cancelled evaluation does not advance the clock; per-action dispatch failures are represented in the completed result.
- Scheduled and manual Future result handling now catches ordinary execution exceptions and renders stable `ExceptionType: message` diagnostics rather than allowing unexpected worker exceptions to escape a Qt slot. Application scheduler failures retain the same structured type/message in scheduler error state and require explicit restart.
- CTL-13 source status: IMPLEMENTED—UNACCEPTED. Static source/fetch-back only; runtime timing, race and failure-path acceptance remains pending.


### 2026-12-18 — CTL-14 authenticated post-dispatch physical readback

- Re-audited the existing Application and MeasurementChannel path. After a successful Control cycle evaluation/dispatch, Application captures `MeasurementChannelService.trusted_time()` and its configured clock domain into the immutable `ControlCycleResult.feedback_not_before` / `feedback_timestamp_domain` fence. If trusted time is unavailable, execution remains valid but acknowledgement is disabled.
- `Application.evaluate_control_feedback()` requires an active matching project/activation generation, the exact successfully executed decision and its configured feedback binding, and a non-null trusted post-dispatch fence. It obtains a detached authenticated `MeasurementFeedbackSnapshot`; the service requires configured producer verification, trusted clock/domain, source identity, sample sequence and freshness policy, and withholds values for invalid/stale/unavailable samples.
- `ControlFeedbackEvaluator` rejects wrong channel/project/generation/source/domain, missing fence, future/invalid/stale samples and samples whose timestamp is not strictly later than the post-dispatch fence. Only the explicitly invoked ControlWorkspace Evaluate Readback action calls this path; command dispatch is not represented as physical acknowledgement.
- CTL-14 status: IMPLEMENTED—UNACCEPTED. Static source review/fetchback only; authenticated producer, clock and post-dispatch sample acceptance remains pending.


### 2026-12-18 — CTL-15 fail-closed action interlock authoring and evaluation

- Core runtime and persisted `InterlockConfiguration` now reject empty or duplicate required input names; an empty interlock can no longer evaluate permissively by vacuous truth.
- Control Inspector now presents the action-interlock selector, supports multi-select of exact input ports, creates an interlock with the selected port names (not the component ID), and allows an action binding to reference the selected interlock. Action binding creation verifies that all required ports belong to the selected logic component.
- The signal-mapping list identifies interlocks with missing mapped inputs. Application mapping validation rejects ambiguous same-name interlock inputs mapped from different Control components for one action. Incomplete mappings remain authorable incrementally but the runtime fails closed until every required input is supplied.
- Existing Core evaluation requires every required input, explicit VALID quality, finite timestamp, and either exact same-cycle timestamp or a matching trusted timestamp domain plus finite bounded `stale_after`. Missing/malformed/invalid/stale/future/mismatched inputs block the action and retain input/source attribution. Only permissive candidates enter `ControlExecutionService.execute`; blocked decisions are excluded from dispatch.
- CTL-15 status: IMPLEMENTED—UNACCEPTED. Static source inspection/fetch-back only; commissioning and runtime no-dispatch acceptance remains pending.

- Inspector also exposes guarded removal of a selected interlock. Removal remains subject to the Application configuration invariant: an interlock still referenced by an action binding cannot be deleted until that binding is reconfigured/removed.


### 2026-12-18 — CTL-16 engineering source-to-diagnostic provenance

- `ControlSignalMapping.resolve()` carries the source identity tuple (domain, element type, object/channel ID, signal) into each measurement-backed interlock envelope alongside source quality, quality marker, timestamp, timestamp domain and bounded freshness metadata. Plain Core values do not acquire synthetic quality/timestamp provenance and therefore cannot satisfy a required interlock input.
- `ControlInterlock.evaluate()` retains the identities for the inputs responsible for a blocked/missing/stale/invalid outcome. `InterlockResult` carries input names, quality and source identities; `ControlEngine` copies them into immutable `ControlDecision` blocked-decision metadata.
- `ControlCycleResult.diagnostic_records` materializes structured blocked diagnostics with Control ID, interlock ID, blocking input names, quality and source identities. ControlWorkspace renders this provenance in the execution report and structured diagnostic list; missing source identity is explicitly shown as unavailable rather than inferred.
- Existing project-scoped diagnostic navigation resolves source identity through the active Control read model/mapping and activation generation, with unique/partial/ambiguous/unavailable outcomes; no global or cross-project lookup is used.
- CTL-16 status: IMPLEMENTED—UNACCEPTED. Static source/fetch-back only; full engineer journey and live source-to-diagnostic acceptance remains pending.


### 2026-12-18 — CTL-21 Control project undo/redo reconciliation

- Static re-audit covered every registered Control mutation: component create/remove/configure, signal connect/disconnect, dependency add/remove, rung add/remove/move/enable, element move, action binding add/remove, interlock add/remove, dynamic association add/remove and project signal-mapping replacement. Each Application handler records a transaction inverse; mapping replacement records the previous immutable mapping. ControlCommandHandlers wraps each mutation with aggregate configuration and current signal-mapping validation so failed mutations roll back.
- Component removal inverse restores component identity/order/position/runtime state and affected connections/dependencies. Component configuration inverse restores the prior component, state, connections and dependencies. Other configuration/list mutations restore their prior immutable tuple; wiring and ordering operations record their exact inverse.
- Application project undo/redo uses project-scoped CommandManager history, performs protection reconciliation and validation invalidation, and republishes semantic Control events so Control projection, scheduler invalidation and diagnostics refresh consistently.
- ControlWorkspace history now requests non-blocking Application Stop before invoking undo/redo; it no longer reads the lock-taking scheduler snapshot before issuing cancellation. This fences active and queued manual/scheduled cycles before history waits for the serialized Application boundary.
- CTL-21 source status: IMPLEMENTED—UNACCEPTED. Static inverse coverage review/fetch-back only; engineer journey, undo/redo state equivalence and runtime acceptance remain pending.


### 2026-12-18 — CTL-22 runtime reset/restart generation fencing

- Added an Application-owned monotonic `control_runtime_generation`. It advances under the execution lock before project lifecycle transitions, after persistent Control program/mapping mutations, and before an explicit runtime reset. A failed reset/transition still invalidates prior results, which is fail-safe.
- Every Application-executed `ControlCycleResult` carries the generation at which its evaluation and dispatch completed. The immutable result validates the generation field. UI presentation discards a result whose generation no longer matches the active Application runtime; stale worker Futures therefore cannot restore pre-reset reports or re-enable readback.
- `Application.evaluate_control_feedback()` now requires both project/activation identity and exact runtime-generation identity, in addition to the trusted post-dispatch feedback fence and exact executed decision. A pre-reset/pre-mutation result cannot acknowledge a post-reset runtime.
- Explicit reset continues to cancel queued/in-flight manual and scheduled work, reassert cancellation under the execution lock, reset the LogicEngine, stop scheduling, clear scheduler scope/deadline/error, reset the project-scoped simulation clock to zero, and publish `ControlStateChanged`. The existing queued ControlUpdateCoordinator runtime-reset path clears workspace presentation; explicit Start establishes fresh scheduler scope and cancellation state.
- CTL-22 source status: IMPLEMENTED—UNACCEPTED. Static source/fetch-back only; reset/restart, stale Future and feedback rejection acceptance remains pending.


### 2026-12-18 — CTL-23 end-to-end Control engineer journey source reconciliation

- **Create:** searchable/registered Control component tools are generated from the canonical Core capability registry; the Control interaction path commits through Application Control commands.
- **Configure:** Inspector edits supported timer and undervoltage component settings through Application commands; canonical capability metadata supplies supported editor/configuration contracts.
- **Connect:** Ladder canvas/interaction uses Application-owned Control connection commands and read-model projection; signal/dependency wiring remains headless in Core.
- **Map:** Inspector creates typed Core/MeasurementChannel source-to-Control-input mappings through `SetControlSignalMapping`; Application validates active project source, destination port, type/phase/unit and action identity contracts.
- **Interlock:** Inspector supports selecting exact required input ports, creating/removing fail-closed interlocks, attaching an interlock to an action binding and displaying missing mapped inputs. Invalid/stale/unavailable inputs block dispatch.
- **Evaluate/dispatch:** manual and scheduled cycles run on the Application-owned worker and shared execution boundary; ControlEngine evaluates logic/interlocks and ControlExecutionService dispatches only permitted decisions.
- **Readback:** explicit Evaluate Readback uses authenticated MeasurementChannel samples, trusted post-dispatch time/domain and project/runtime generation fences; dispatch is never treated as physical acknowledgement.
- **Save/reopen:** `ProjectPersistenceService` serializes `ControlConfiguration` and `ControlSignalMapping` into project.json; loader reconstructs/validates them and bootstrap activates them transactionally with project/measurement scope.
- CTL-23 source status: IMPLEMENTED—UNACCEPTED. Static source trace/fetch-back only; the complete engineer journey and save/reopen runtime acceptance remain pending.


### 2026-12-18 — PRO-01 Protection workspace activation and shared-shell integration

- `PROTECTION_WORKSPACE_ID` is registered in the canonical `default_workspaces()` set with the Protection Editor definition and shared engineering regions; WorkspaceManager/WorkspaceController/WorkspaceRealizer therefore activate it through the same shell navigation and persisted workspace layout as SLD and Control.
- Main composition root constructs one `ProtectionWorkspace` with the canonical Application and SelectionManager, exposes its Canvas as the Protection surface, and routes its Explorer, Inspector, Diagnostics and Status widgets into the shared `ControlSurfaceHost` regions. The Protection tool definitions join the shared contextual tool catalogue and activate through `ProtectionWorkspace.activate_tool_id`.
- ProtectionWorkspace owns the read-model Explorer, diagram Canvas, Relay Details/Measurement Bindings/TCC/Analysis Coverage/Coordination Study Inspector tabs, Diagnostics and Status projections. Project events refresh/reset presentation; worker-published events are queued to the Qt owner thread; selection is shared through the canonical SelectionManager.
- Disposal disconnects Application event subscriptions and queued signals, disposes Explorer/Canvas/Inspector/Status/TCC/interaction subscriptions and cancels the workspace state machine.
- PRO-01 source status: IMPLEMENTED—UNACCEPTED. Static composition/source trace only; visual layout, navigation, selection and lifecycle GUI acceptance remains pending.


### 2026-12-18 — PRO-02 CT/PT/CVT association and commissioning tranche (PARTIAL)

- Protection measurement binding authoring now includes CT current channels as well as PT/CVT voltage channels. CT ratio is read from the authoritative physical instrument `ratio`; PT/CVT ratio remains `voltage_ratio`. Channel source identity, signal type and phase are checked against the selected physical instrument. Source endpoints are offered for every equipment family with declared terminal roles, plus explicit Bus attachment endpoints.
- Corrected the binding inventory to consume detached Application read models whose `source_endpoint_reference` is a mapping, not a live EndpointReference object. It now validates source equipment/endpoint kind/role/electrical side and channel/instrument agreement, and displays commissioning state.
- Added an Inspector commissioning workflow for persisted CT/PT/CVT bindings: explicit primary/secondary ratings, exact binding ratio, phase from the configured channel, explicit P1/P2 or H1/H2 polarity, approved commissioning revision and source terminal/Bus attachment identity. Application commissioning command validates the record against the authoritative binding and MeasurementChannel. Bus attachment commissioning is represented explicitly as `BUS_ATTACHMENT:<attachment_id>`; no terminal/polarity/ratio inference is performed.
- Existing Protection Function Catalog and typed settings editors remain available for existing configurations. **Remaining PRO-02 gap:** the catalog-driven Inspector dialog now creates supported implemented functions against a selected relay, requires compatible MeasurementChannels for every declared input, and initializes/edit settings only from canonical settings contracts/defaults. ANSI 50N/51N/64 remain excluded until their dedicated residual-current source configuration and multi-CT commissioning workflow are completed. PRO-02 remains PARTIAL pending that residual-current authoring path and runtime commissioning acceptance.


### 2026-12-18 — PRO-03 source instrument, terminal, polarity, phase and unit contract audit

- Protection function input contracts declare accepted signal type, phase/sequence, numeric representation and compatible engineering units. `validate_protection_input_contracts()` is called by `ProtectionConfigurationService.validate_configuration()` for every configured function input; invalid channel IDs, signal family, phase, unit, availability or quality fail configuration validation.
- Physical measurement binding validation requires an authoritative CT for current or PT/CVT for voltage, verifies exact source equipment and endpoint family, electrical side/terminal role, configured ratio against physical instrument ratio, and the instrument's actual secondary terminal. CT primary-side association is resolved through topology and persisted as P1/P2 component identity/fingerprint; unsupported or ambiguous topology fails closed.
- Commissioning evidence additionally binds the exact instrument, measurement binding, channel, ratio, phase/sequence, terminal/Bus attachment and explicit P1/P2 or H1/H2 polarity to the authoritative channel's source, signal type and polarity sign. ANSI 87 and other instrument-dependent paths require commissioned evidence before acceptance/evaluation.
- CT/PT/CVT binding Inspector now applies matching UI filters for signal family and phase and displays physical ratio/commissioning state; Application remains the final validation authority.
- PRO-03 source status: IMPLEMENTED—UNACCEPTED. Static contract/service review only; per-function physical wiring/phase/polarity commissioning acceptance remains pending.


### SH-06 follow-up — queued Protection event and Control result activation fences (2026-12-19)

- ProtectionWorkspace now captures the active project ID and ProjectLifecycle activation generation when a worker-published non-Study Application event enters the Qt queue. Delivery is discarded if the live activation changed; optional event project/generation metadata must agree. A no-project queued event is accepted only for ProjectClosed, preventing delayed close notifications from clearing a newly opened project's Protection presentation or selection.
- ControlWorkspace now independently checks each completed ControlCycleResult project ID and activation generation against the live ProjectLifecycle before presentation, in addition to the existing control-runtime-generation check. Missing, malformed, stale or foreign activation identity fails closed and clears stale execution presentation.
- SH-06 remains PARTIAL. Remaining: audit event producers for project/generation metadata, audit other asynchronous workspace completion paths, and complete document/project transition and GUI acceptance. Source-only review/fetch-back; no tests/imports/compilation/CI/startup/runtime/GUI/numerical checks.


### SH-06 follow-up — Application async DraftNetwork commit completion fence (2026-12-19)

- `Application.complete_async_commit()` now revalidates the captured `CommitNetworkCommand` against the live ProjectLifecycle and active SLD document while holding the Application execution lock, immediately before publishing semantic events. It requires exact project ID, activation generation and document ID; missing, malformed, stale or switched-document identity fails closed. This closes the gap where a worker could finish its Core transaction, a project/document transition could occur, and the delayed UI completion could publish the old command's events using the new project's current scope metadata.
- The single-flight async commit guard is still released in `finally`, including stale completion rejection. The worker-side snapshot and pre-execution guards are preserved.
- SH-06 remains PARTIAL. Remaining: audit other asynchronous completion paths and event producers, then complete project/document transition and GUI acceptance. Source-only review/fetch-back; no tests/imports/compilation/CI/startup/runtime/GUI/numerical checks.


## Contribution reconciliation — 2026-12-19

### Selectively integrated into canonical PR #1696
- Madhuri PR #1895: Control CTL-19 exact mapping/source Inspector focus; Control completion, master and journey registers updated.
- Madhuri PR #1894: project-scoped CT commissioning evidence record, Application command/service, undo, activation rollback and strict project-package persistence; regression source added. This remains a foundation, not a complete commissioning workflow.
- Madhuri PR #1874: ANSI 64 derived-only residual-current source guard and regression source. Equivalent duplicate refreshes #1880 and #1882 were not integrated separately.
- The above contribution PRs were closed as superseded after their changes were ported to this canonical branch. Their stale branches were not merged wholesale.

### Already represented in the canonical #1696 source; no duplicate port required
- Control reset/feedback foundations from PRs #1770/#1769.
- Protection CT phase-to-channel isolation from fork PR #232.
- DraftNetwork revision/snapshot fencing from fork PR #257.
- Nullable SLD standard-reference persistence from fork PR #262.
- Headless SLD document history scope from fork PR #263.
- Optional transient telemetry channel handling from fork PR #264.
- Protection Study measurement-sample evidence and live/archive presentation from fork PR #278.
- These were checked against the current canonical source; the relevant contracts are already present.

### Deferred — retain open or reconcile later; do not merge wholesale
- PRs #1879/#1876: Protection runtime snapshot/producer-clock epoch work remains incomplete for durable project close/open continuity and activation/producer lifecycle acceptance.
- PRs #1881/#1885: duplicate ANSI 24/32 regression-only contributions; PR #1886: CT transient persistence regression-only contribution. Test execution is deferred under the current no-test instruction.
- Fork PR #231: broad 561-commit/56-path fork synchronization; divergent and unsafe to merge wholesale.
- Fork PR #232 and #257: broad 516/537-commit branches; the relevant phase-isolation and DraftNetwork revision contracts are already present, but their unrelated branch deltas are not imported.
- Fork PRs #265–#267: test-fixture-only transient/study corrections on a stacked fork baseline; defer until the verification window.
- No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run. PR #1696 remains Draft; no merge to main or issue closure is justified by this source-only reconciliation.


### 2026-12-19 — CTL-02 / CTL-08 reconciliation onto latest canonical workbench head

- Rebased the bounded Madhuri Control contribution onto canonical PR #1696 head `03d62d2836dc245a2dd16d259b11e675903d2d20`; preserved the latest canonical ControlWorkspace, LadderInteraction, shared shell and all intervening Subhendu work.
- Ported the read-only Control Explorer projection and selection bridge into the latest ControlWorkspace without editing Subhendu-owned `ControlSurfaceHost`. The existing host still needs to pass `control_workspace.editor_explorer` into the existing `ControlEditor(explorer=...)` slot.
- Reapplied CTL-08 structured `ApplicationError` feedback to the latest LadderInteraction source; authored regression coverage remains unexecuted.
- Added Explorer and interaction regression source files. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run.
- Reconciled source commit: `ab3dab70ba95e829fc245927b9e82b9d8bea350f`. CTL-02 remains **IN PROGRESS** pending shared-host injection and acceptance; CTL-08 remains **PARTIAL**, with the structured-error subtask **IMPLEMENTED — UNACCEPTED**.


### 2026-12-19 — Protection producer clock epoch fencing (partial source implementation)

- Added canonical optional runtime `producer_clock_epoch` state to MeasurementChannel sample provenance; project-managed sample updates now require a non-empty epoch and include it in the guarded sample-state fields.
- Extended signed `MeasurementSampleAttestation` with a required canonical producer clock epoch. MeasurementChannelService now binds the epoch into authenticated sample publication, rejects an epoch change within the active project activation, includes it in atomic acquisition-frame identity/rollback, and exposes it in detached Control feedback snapshots.
- RelayInput exposes the epoch to Protection. Application Protection cycle capture snapshots and rechecks the epoch for coherent sample capture. ANSI 24 requires voltage/frequency inputs to share an epoch and fences timing episodes against epoch changes; ANSI 32 uses the same timing fence.
- Runtime epoch is deliberately not serialized as channel configuration: producer restart/recovery and trusted epoch re-authorization across project save/reopen remain open. PRs #1876/#1879 are not merged wholesale; only this bounded canonical source implementation is ported. Authenticated producer verifier must include the new attestation field in its signed-envelope verification contract.
- Commits: 553cf61a6252e2a73ede9d3a8b93a1bcd6dee4bd, ea360601cc114d4e97ae73fc8af860315ef15da0, 12472e9b8b665418afba8c037eb9a0d71108eef5, d04c6cf90b3b4d378d8cdd1d554561391a224f9c, ef39caf37052673c954db0948b8a661a3799efb2, 74837106ba58a6398811ededbf0f4e164f2ab256.
- Status: IMPLEMENTED — UNACCEPTED for producer epoch propagation and in-episode fencing; PARTIAL for complete producer lifecycle/persistence. Source-only review/fetch-back; no tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks.

- Follow-up within the same tranche: MeasurementChannel.reset() now clears both timestamp-domain and producer-clock-epoch sample provenance; the attestation field is structurally required (no default), and Control feedback snapshot creation refuses samples lacking an authenticated epoch. Commits: 94805bd0dbab4da97bbbba9a8fc6acbae680efef, 7578ae6c50dc93c1724aeb3511919cf5079708d2.
- Final provenance projection within this tranche: RelayInput serialized provenance now includes timestamp domain and producer clock epoch, and ANSI 24/32 decision metadata exposes the accepted epoch. Commits: 90206e6b8685f5ef3a25a9a70f8b550eda763c58, b83cd7666970bf3e794d733c3756c512a556bae7.


### 2026-12-19 — ANSI 24/32 Protection runtime snapshot persistence and restore gate (partial)

- Added `core/application/protection_runtime_state.py`: typed schema-v2 snapshot and identity contracts, explicit capture of ANSI 24/32 accepted sample/timer/latch fields only, producer-clock-epoch validation, physical relay identity validation, and a non-mutating restore preflight. Generic `RelayBase.runtime` mappings are never serialized.
- Extended `LoadedProject` and canonical `.gridforge/project.json` persistence with a validated `protection_runtime_state` array. Unknown package fields remain rejected; snapshot records must belong to the project being loaded/saved.
- Extended `ProjectLifecycleService` with a runtime-snapshot provider. Save captures a detached snapshot and re-captures it after persistence; if the runtime timing state changed during I/O, the lifecycle refuses to treat that write as the current saved baseline.
- Bootstrap now captures only configured ANSI 24/32 runtime elements whose physical relay, element, function, generator and configuration revision identities match the active composed runtime. On project activation the loaded snapshots are retained as pending rather than restored against empty/unverified channels. Project close clears pending state; lifecycle rollback restores the prior pending state/status.
- Added `application.restore_pending_protection_runtime_state()`: it requires the active project/runtime/configuration to match, checks current authenticated input clock domains and producer epochs against every saved snapshot, preflights all snapshots before mutation, then restores the explicitly supported timer/latch state. A producer restart with a different epoch is rejected; restoration remains pending until acquisition re-authenticates the saved producer incarnation.
- Commits: 3c3437f2cedd0102a0fa982a7af5b1c8d3318d24, c5f02912dfd98a5243bd4a854e052feeb5b968d2, 805b180a927de3a50a9013552ab65f426d62867f, 2a57b132c5b4cd8c60bd3a20f4aeb00e7c77affb, 79cea914a66b49452af4b286d6161b806ad0d4f3, ca01d7ae3f1bcdbed38332ff3ea700a6c7795d8b, ad0b61a983ac733a9ada3cfbd11becf91c09580a, 16ef90336fd8614a09b61a59add6fc44312e81c6.
- Status: IMPLEMENTED — UNACCEPTED for typed persistence and explicit restore gate. PARTIAL for automatic post-acquisition restore triggering, lifecycle/operator UX and policy for retaining or discarding snapshots after a producer incarnation mismatch. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks executed.
- Follow-up hardening: project load/save now cross-checks every runtime snapshot's configuration revision, function code, physical relay ID and generator ID against the persisted Protection configuration. Restore preflight additionally requires the next consecutive sample from each input to be available/usable and within the configured sample-gap/skew envelope; all snapshots are preflighted before any relay runtime is mutated. Commits: bb85ff2848269505da6af9f01084dad165a6b174, ac47eee01fbadc7a856977821358abad0d1944a7, 8ffe90c15e4a5d74f8ec82552248bbbbaed832d0.


### 2026-12-19 — Authenticated acquisition-triggered Protection runtime restore gate

- Corrected the Application measurement callback signature to accept the four-argument contract already emitted by `MeasurementChannelService.publish_sample()` and `publish_samples()`, including the authenticated acquisition frame ID. This closes a pre-existing callback arity mismatch that otherwise prevented sample notifications from reaching Application.
- Connected the Application callback to `restore_pending_protection_runtime_state()`. For a saved runtime snapshot, Protection evaluation remains blocked while restore is pending; after a successful restore the normal Protection cycle may proceed. The callback is invoked after `publish_samples()` has committed the complete frame, so ANSI 24 voltage/frequency inputs can be checked together; individual sample publication remains fail-closed until all required inputs have advanced.
- Added a distinct `ProtectionRuntimeRestorePending` condition for expected acquisition wait states (missing authenticated clock/epoch, incomplete first sample set, or sample continuity not yet reached). Incompatible snapshot/configuration/producer identity errors mark the pending restore as `REJECTED_INCOMPATIBLE_SNAPSHOT`; subsequent samples cannot silently bypass the rejected restore and run Protection with an empty timer state.
- The restore gate requires every configured input's next consecutive sequence, authenticated producer epoch, common timestamp domain, usable/available quality and configured gap/skew envelope. All snapshots are preflighted before any relay runtime state is mutated. Producer-incarnation mismatch is rejected, not automatically adopted.
- Commits: 4d9e8c8eaefe8b641be7054923c966d588659eb7, e592b7eddf64941fe12041d3f10ca8311f45390c, 2124aca1dcdf9147460334f2da4c34897cd76c6e, c4f5b4ade36329a21e1f4044b2c15cbf99ad8443.
- Status: IMPLEMENTED — UNACCEPTED for callback integration and fail-closed restore gating. Remaining: explicit operator/commissioning path to authorize a new producer incarnation, diagnostics/UI for pending/rejected restore status, and later runtime acceptance. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks executed.


### 2026-12-19 — CTL-03 Ladder authoring and navigation (clean-base reconciliation)

- Reconciled the contribution onto current canonical PR #1696 head `275984a4557f4ea839f58ff9cf5503d625dae7cf`. The seven intervening commits since `2bf671edd849eb06ca20f258483b08dc9bb5960a` modify Application bootstrap/registration and measurement-channel service only; no CTL-03 source overlap was found. The fresh contribution branch preserves these commits and re-applies only the bounded Control source changes.
- Added immutable `InsertLadderRung` command, handler and Application service operation. Insertion is one Application command and its transaction inverse restores the previous rung order.
- Added Control toolbar Insert Before; transient rung drag destination preview with one `MoveLadderRung` commit; existing append/remove/selection paths retained.
- Integrated `NavigationController` wheel zoom, explicit Zoom In/Zoom Out/Fit actions and view lifecycle disposal. Rung/rail extents derive from projected component positions rather than a fixed 900-unit rail.
- Added source regressions for command shape, transactional insertion undo, drag preview/commit, invalid destination rejection and dynamic rail sizing. Tests remain unexecuted.
- CTL-02 PR #1897 is merged, but current `ControlSurfaceHost` still does not pass `control_workspace.editor_explorer` to `ControlEditor(explorer=...)`; shared-shell visibility/acceptance remains pending and is Subhendu-owned.
- No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run. CTL-03 remains **IN PROGRESS — source review pending**.
