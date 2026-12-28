# GridForge V2 — Integrated Engineering Workbench Coordination Plan

**Status:** Working implementation contract — 14 December 2026  
**Primary delivery target:** `SubhenduMishra29/GridForge`, PR #1696, branch `ui-rebuild/engineering-workbench-foundation`  
**Parallel implementation workspace:** `madhuri196mishra-cpu/GridForge`, branch `feature/control-workbench-completion`  
**Scope:** SLD, Control, Protection, Studies and their shared workbench integration.

This document is the shared coordination reference for parallel implementation. It defines intended behavior and ownership boundaries; it does not claim that every listed capability is implemented or accepted.

## 1. Product rule

GridForge is one integrated electrical engineering product with four collaborating discipline workspaces. They share one project, revision context, canonical engineering identities, Application services, event/read-model infrastructure, persistence lifecycle, navigation, diagnostics and selection coordination.

The discipline documents and editors remain distinct where their engineering semantics differ. A Control program is not an SLD document; a study case is not a live network mutation; a Protection configuration is not a second copy of the electrical network.

## 2. Frozen architecture and data ownership

- **Core:** canonical equipment, terminals, topology, connectivity, validation, control/protection domain models, study models and calculation results. No Qt, QGraphicsItem or UI scene objects.
- **Application:** commands, services, transactions, validation orchestration, execution boundaries, signal resolution, event publication, read models, project lifecycle and persistence.
- **UI:** discipline editors, transient interaction, rendering, inspectors, tool shelves, navigation and presentation projections.
- **Flow:** UI → Controller → Command → Application → Core → Event → Projection → UI.
- UI must not directly mutate Core. Control and Protection decisions must pass through Application-owned validation and command dispatch.
- SLD equipment/symbol distinction is mandatory: a symbol is a presentation object, not the equipment authority.
- Preserve one canonical project/revision and one authoritative equipment/topology model.

## 3. Discipline behavior

### 3.1 SLD — electrical-system authoring authority

SLD owns authoring and presentation of the electrical network: buses, sources, transformers, breakers, disconnectors, CTs, PTs/CVTs, lines, cables, loads, motors, generators, terminals and electrical connections.

Required workflows:
- Palette search → preview → placement → Application commit → Core equipment plus separate SLD symbol.
- Terminal-aware connection authoring with electrical validation.
- Bus–breaker–bus, bus–transformer–bus and other supported equipment insertion paths.
- Draft wire editing, endpoint reconnect, routing preview, commit/cancel and topology reconciliation.
- Equipment properties, terminal identity, diagnostics, undo/redo and project save/reopen.
- Publish canonical equipment, terminal, topology and measurement-source identities for other disciplines.

SLD remains the first engineer-facing baseline, but the current integration priority is reconciliation across shared contracts, project lifecycle, persistence, and cross-discipline workflows before adding further isolated feature slices.

### 3.2 Control — automation and operating logic

Control consumes canonical equipment and MeasurementChannel identities. It authors logic that evaluates inputs and produces decisions; it does not directly edit SLD equipment.

Initial implementation slice on the Madhuri Control branch includes Ladder toolbar actions, Application command dispatch, Execute Cycle invocation and cross-workspace selection cleanup. This is a partial vertical slice, not completion.

Required behavior:
- Ladder authoring and, where product scope is approved, FBD/CFC/ST/SFC language-specific editors and semantics.
- Bind inputs to canonical MeasurementChannels and outputs to canonical equipment/action identities.
- Resolve signal values through Application-owned services and explicit simulation/operating context.
- Evaluate through the single authoritative Control execution engine for the active program.
- Produce traceable decisions with source program, revision, input snapshot, evaluation time and outcome.
- Route output decisions through Application validation, interlocks and action arbitration before equipment commands.
- Report executed, failed, invalid and blocked decisions distinctly.
- Provide run/step/reset/stop, diagnostics, history, persistence and debugging as implementation matures.

### 3.3 Protection — fault detection and isolation

Protection consumes canonical network, equipment, terminal and CT/PT MeasurementChannel identities. It owns relay settings, protection functions, zones, coordination definitions and protection evaluation—not a duplicate electrical network.

Required behavior:
- Configure relay functions, CT/PT references, pickup/timing/curve settings and protected zones.
- Use appropriate study/simulation conditions and current model revision.
- Evaluate relay functions and produce traceable trip/decision records.
- Route trip decisions through Application command dispatch and equipment-state validation.
- Preserve decision provenance, settings revision, measurement inputs and operating result.
- Provide coordination, diagnostics, settings comparison and SLD navigation.
- Protection trip intent must not be silently overridden by ordinary Control commands.

### 3.4 Studies — calculation and engineering evidence

Studies consume a detached, revision-bound network snapshot and explicit case inputs. They do not silently mutate the live SLD network.

Required behavior:
- Author study cases and operating/fault/contingency conditions.
- Run supported Power Flow, Short Circuit, Transient Stability and other explicitly implemented studies.
- Preserve solver version, model revision, input assumptions, convergence state and result provenance.
- Publish results separately from live equipment properties.
- Support result visualization, comparison, reports, diagnostics and navigation to originating SLD equipment.
- Permit Protection evaluation to consume compatible, revision-matched study results.
- Unsupported or incomplete calculations must report Not Verified/Blocked rather than fabricated or implied success.

## 4. Cross-discipline interaction contracts

### 4.1 Canonical identity

Cross-view references use canonical Core identities:
- Equipment: canonical equipment ID.
- Electrical terminal: equipment ID plus terminal role as canonical endpoint identity; terminal IDs remain validated supporting/presentation identity, not a replacement authority.
- Measurement: canonical MeasurementChannel identity and explicit source mapping.
- Control: program/rung/component/decision identities linked to canonical equipment and measurement identities.
- Protection: relay/function/zone/decision identities linked to canonical equipment and measurement identities.
- Studies: case/run/result identities linked to a specific project and network revision.

Never create a second breaker, transformer, bus, CT or PT merely to represent it in Control, Protection or Studies.

### 4.2 Events and projections

- Application commands mutate domain state through the owning service/aggregate.
- Application publishes events after successful state transitions.
- Each workspace updates its own projection/read model from those events.
- SLD equipment-state changes caused by Control or Protection must appear through the canonical event/projection path.
- Cross-workspace selection/navigation changes presentation only; it must not mutate Core.
- When a shared selection belongs to another discipline, the previous discipline must clear stale local selection and Inspector targets.

### 4.3 Control/Protection arbitration

Define one Application-owned action arbitration policy before claiming safe integrated execution:
- Validate project activation, revision, target equipment identity, current state and command preconditions.
- Evaluate interlocks and command permissions.
- Protection trip has precedence over ordinary Control close/energize intent when both conflict.
- Reject, defer or block conflicting commands with an explicit reason and provenance; never resolve conflicts by UI tab order or race timing.
- Record the accepted/rejected decisions and resulting equipment event.
- Define reset/reclose behavior separately; do not assume a trip automatically authorizes reclose.

### 4.4 Studies and Protection dependency

- A study result is bound to a specific project/network revision, case input set and solver version.
- Protection must reject stale or incompatible results unless an explicit engineering workflow authorizes their use.
- A study run never writes calculated values back into live equipment without a separate, explicit Application command.
- Result-to-equipment navigation uses canonical identities.

### 4.5 Shared workspace shell

All four editors reuse the shared shell and lifecycle:
- Project/revision/save state and shared navigation.
- Contextual toolbar and command/equipment search.
- Explorer, tool shelf, central editor/canvas, Inspector, diagnostics and status.
- Shared selection and cross-view navigation.
- Save/discard/cancel and project activation behavior.
- Discipline-specific tools and editors remain owned by their discipline; do not create parallel shell/action-router/selection authorities.

## 5. Parallel agent ownership and coordination

| Workstream | Primary owner / location | Allowed focus | Must coordinate before changing |
|---|---|---|---|
| SLD Foundation | Primary Subhendu PR #1696 branch | SLD canvas, equipment placement, terminal geometry, connections, reconnect, Inspector and SLD lifecycle | Core/Application contracts, shared selection, shared shell |
| Control vertical slice | Madhuri `feature/control-workbench-completion` | Ladder workspace, Control commands/execution, measurement mapping, Control Inspector and Control event projection | Application command APIs, shared selection, canonical equipment/MeasurementChannel identities |
| Protection integration | Coordinated discipline workstream | Relay settings, CT/PT bindings, evaluation, trip decision and action feedback | Control arbitration, Study result contract, SLD equipment identities |
| Studies integration | Coordinated discipline workstream | Study cases, snapshots, solver orchestration, result models and result presentation | Network revision, Protection input contract, SLD result navigation |
| Shared integration | PR #1696 integration owner | Shell, lifecycle, project/revision, event/read-model wiring, diagnostics and cross-view navigation | All discipline owners |

Rules:
1. PR #1696 is the integrated product delivery target. Do not create an independent product architecture or a second workbench shell in the Madhuri repository.
2. The Madhuri Control branch is a parallel implementation workspace. Its changes must be reviewed and reconciled into the current PR #1696 head; do not wholesale merge divergent fork history.
3. Before editing a shared file or public contract, announce the exact file/API and intended change in the coordination register/commit message; avoid simultaneous edits to the same file.
4. Prefer discipline-owned modules and narrow Application interfaces. Shared contract changes require explicit reconciliation by the integration owner.
5. Preserve all valuable work in both repositories. No reset, force-push, blind cherry-pick or wholesale branch merge.
6. Keep the SLD completion priority. Parallel Control work must not destabilize SLD or claim SLD completion.
7. A source change is not acceptance. Record implementation, review and runtime/test verification as separate states.

## 6. Delivery sequence

1. Complete the SLD Foundation in PR #1696.
2. Reconcile and integrate the focused Control Ladder/execution slice from Madhuri.
3. Complete Protection end-to-end: settings → measurement inputs → evaluation → trip decision → Application command → SLD feedback.
4. Complete Studies end-to-end: case authoring → revision-bound snapshot → solver → result model → visualization/report → SLD navigation.
5. Complete shared cross-discipline selection, lifecycle, persistence, diagnostics, arbitration and revision consistency.
6. Only then assess broader language/solver/standards coverage and product acceptance.

## 7. Status and evidence ledger

| Area | Status at document creation | Evidence boundary |
|---|---|---|
| SLD | Active highest-priority implementation | Existing source changes require continued reconciliation; no new runtime acceptance implied |
| Control | Ladder toolbar/command/Execute Cycle slice source-implemented on Madhuri feature branch | Control completion register records remaining scope; no tests/GUI acceptance claimed |
| Protection | Existing models/services/workspace foundation | Full integrated decision-to-command-to-SLD behavior remains to be reconciled and accepted |
| Studies | Existing solver/preparation/result/editor foundations | Complete study authoring/result/Protection integration remains open |
| Shared integration | Partial shell/navigation/selection foundations | End-to-end lifecycle and all cross-view journeys remain open |

**Verification policy for the current implementation cycle:** user instruction is code updates only; do not run tests, CI, workflows, imports or GUI/runtime checks until explicitly authorized. Record verification as pending, never as passed.

## 8. Change log

- 2026-12-14: Initial integrated SLD/Control/Protection/Studies behavior, cross-discipline contracts, parallel ownership and delivery sequence recorded for both implementation workspaces.


## SLD-43 to SLD-45 implementation reconciliation — 2026-12-18

- **SLD-43:** committed and DraftNetwork reconnect paths already provide canonical endpoint selection, stale-context rejection and route/opposite-end preservation. The deletion path was hardened: attached engineer-owned SLD connections are now explicit deletion-batch children; node removal no longer silently cascades those connections; bootstrap preflight enforces dependency closure. Core-backed connections continue through Core/Application ownership.
- **SLD-44:** package serialization and existing regressions cover Core equipment/terminal ownership and SLD node, endpoint, transform and route state. Controller replacement/load reconciliation now resets only transient local-view dirtiness while preserving each replacement document's persistent modified state.
- **SLD-45:** main composition now requires populated Tool Shelf, Explorer, Canvas, Inspector and Diagnostics regions before SLD workspace activation. Existing canonical ToolDefinition/UIActionRouter, CanvasComposition/SLDController, Application read-model Inspector and Messages diagnostic navigation are preserved.
- Source-only regressions and fetch-back verification are authored. No tests, imports, CI, runtime, GUI or numerical checks were executed. PR #1696 remains Draft.
- **Still pending:** interactive endpoint reconnect and route preview/commit; end-to-end deletion/rollback and undo/redo; repeated local GUI save/reopen with real equipment identities; four-region visual acceptance; project/revision/save chrome, command/equipment search, accessibility and full engineer-journey acceptance.


### SLD-43 follow-up — endpoint replacement and rollback
- Source regressions now cover both committed reconnect ends, route and opposite-end preservation, stable SLD companion identity, undo/redo, and Core rollback when SLD reconciliation fails.
- Existing exact endpoint/Bus snap and stale-context checks remain in the canonical SelectTool flow. Interactive GUI acceptance remains pending.


## Integration-wide reconciliation checkpoint — 2026-12-23

- Current #1696 head after main-ancestry and LIB-05B reconciliation: `0f3fa8a189cda81e84e4361bda380c8fa074eef1`. The PR remains Open/Draft, has 311 changed paths, GitHub reports it mergeable, and the feature branch includes main head `a700b8eb8cafc039aa4f492c383262d1cf0e6f9d` as an ancestor. PR #1956 added the unified live/archive Reports Execution Catalog and merged into #1696; original contributor PR #1945 remains open on its stale base. This is a main-into-feature reconciliation only; no merge of #1696 into main is authorized.
- The branch is a broad cross-domain integration baseline. Its source inventory includes SLD/topology/instrumentation, Control execution and lifecycle, Protection settings/runtime, Studies/Results/archive, project persistence, workspace shell, events and projections. The register must distinguish source implementation, cross-layer wiring, persistence/history, and engineer acceptance rather than treating each module or closed feature PR as complete.
- Shared navigation routes are source-present: Project focuses the SLD Explorer, Libraries activates the canonical Library workspace, and Reports focuses the Study Results view in the canonical Study workspace. The prior register statement that these three destinations were disabled is stale; they remain surface aliases where noted.
- A Study archive writer/reader mismatch was found and corrected in the schema-v11 tranche: Study Case revision/fingerprint are serialized and now accepted under a strict versioned compatibility rule.
- Continue reconciliation by vertical engineer journey and authoritative identity, not by adding parallel registries, editors, result stores or event buses. The next priorities are: SLD placement/connectivity/instrumentation save-reopen; Study provider/result/archive reproducibility; Protection zones/fault/evaluation/arbitration; Control lifecycle and cross-workspace signal journeys; shared project/revision/diagnostics; Libraries/Reports and deliverable generation.
- Verification remains deferred: no tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run. Source status is not acceptance.

- LIB-05B Reports catalog source from Madhuri PR #1945 has been selectively ported to the current #1696 integration head. The original contributor PR is stale/non-mergeable and remains open; the canonical branch preserves the existing Application read/archive/compare/export authorities and does not merge the fork branch wholesale. REP-01/03/04 remain PARTIAL — SOURCE until interactive and export acceptance.
