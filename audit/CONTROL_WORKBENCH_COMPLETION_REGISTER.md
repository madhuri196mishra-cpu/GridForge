# Control Engineering Workbench Completion Register

**Repository:** `madhuri196mishra-cpu/GridForge`  
**Implementation branch:** `feature/control-workbench-completion`  
**Integrated workbench delivery target:** `SubhenduMishra29/GridForge` PR #1696, head branch `ui-rebuild/engineering-workbench-foundation`  
**Implementation slice:** Control Engineering Workbench components within the integrated Engineering Workbench delivered through PR #1696. SLD, Protection, Studies and shared shell integration are part of the same product workbench scope.

## 1. Branch and baseline integrity

- Branch created from Madhuri fork `main` at `9c84053affc8555beb905c84a57901846f2f0c8a`.
- At branch creation, fork main compared with authoritative main SHA `76539da18a5ad4098e88ebd2893e50825fe2e279` as **5 commits ahead and 29 commits behind**.
- The fork contains five fork-only commits. They must be preserved and reviewed; do not reset, force-push, or replace the branch.
- PR #1696 is currently based on `main` at `76539da18a5ad4098e88ebd2893e50825fe2e279` and uses head branch `ui-rebuild/engineering-workbench-foundation` in the Subhendu repository. Reconcile this feature branch with the current PR head, isolate unrelated fork-only commits, and contribute the Control slice into that PR head branch. Do not target main directly or create a separate product-delivery PR for Control.

## 2. Architecture invariants

- **Core** owns canonical Control engineering state and logic semantics; it remains independent of Qt.
- **Application** owns project lifecycle, immutable commands, transactions, execution, signal resolution, validation, events, read models and evidence.
- **UI** owns presentation and transient interaction only. No direct UI-to-Core mutation.
- Control documents/programs remain distinct from SLD documents. Cross-view links use canonical equipment, terminal, measurement-channel and signal identities; no duplicate engineering authority.
- Control execution is invoked only through the Application-owned execution boundary.
- Preserve one LogicEngine execution authority for the active LadderProgram. Do not introduce a parallel ladder evaluator.
- Preserve project identity, activation generation, revision, persistence and undo/redo boundaries.
- Shared workbench shell/navigation should be reused; do not create a parallel editor host, tool registry or action router.

## 3. Initial implementation slice — 2026-12-14

### Implemented in source; execution evidence pending

- `ControlWorkspace` now composes the existing `ControlToolbar` into its editor surface.
- The complete Control workspace widget is exposed to `ControlSurfaceHost`, so the toolbar is visible with the Ladder canvas rather than remaining an unattached widget class.
- Toolbar actions route through immutable Application commands:
  - Add Ladder Rung
  - Remove selected Ladder Rung
  - Remove selected Ladder component
  - Enable/Disable selected Ladder Rung
  - Move selected Ladder Rung Up
- Execute Cycle calls `Application.execute_control_cycle()`.
- Active-project absence disables Control toolbar actions; an attempted execution is fail-closed and reported in the Control status surface.
- Cycle feedback reports simulation time and executed, failed, invalid and blocked decision counts.
- Added Qt UI tests for editor-surface toolbar composition, fail-closed execution without an active project, dispatch of rung/component actions through immutable Application commands, and event-driven canvas/status refresh after Application commands.
- Updated `GF-MASTER-0097` to source-remediated / runtime-verification-deferred, not accepted.

### Evidence boundary

The implementation has been committed to this branch, but no test run, GUI session, interactive execution, persistence test or CI result is claimed here. The tests must be executed on the current branch before the slice can be accepted.

## 4. Full Control workbench scope

| Capability | Required outcome | Current disposition |
|---|---|---|
| Ladder Diagram (LD) | Complete graphical authoring, validation, execution, debugging and persistence | Existing foundation; full acceptance open |
| Function Block Diagram (FBD) | Native graphical function-block authoring, typed ports, wiring, validation and execution | Not established; study/implementation required |
| Continuous Function Chart (CFC) | Native continuous function-block network authoring and deterministic execution semantics | Not established; study/implementation required |
| Structured Text (ST) | Typed text editor, parser, diagnostics, semantic validation and controlled execution | Not established; study/implementation required |
| Sequential Function Chart (SFC) | Steps, transitions, actions, guards, sequencing and execution semantics | Not established; study/implementation required |
| C&I / instrumentation | Instrument tags, loops, signal schedules, source/destination identity, wiring references and cross-view navigation | Partial signal/instrumentation integration; complete discipline workflow open |
| Control execution | Engineer-facing run/step/reset/stop lifecycle, time-domain correctness, input snapshots, result inspection and failure handling | Execute Cycle first slice implemented; complete lifecycle open |
| Debugging | Live values, rung/block state, force policy if supported, breakpoints/step controls, event history and provenance | Open |
| Project lifecycle | Save/reopen, schema migration, revision binding, undo/redo and activation rollback | Open for end-to-end acceptance |
| Standards integrity | Approved editions, clause-level traceability, exact applicability, versioned rules, fail-closed verification and evidence | Open; strict requirement |
| Cross-view consistency | Canonical SLD equipment and MeasurementChannel identities, signal consumer links and Protection references | Partial foundation; full acceptance open |

The language/diagram list is a product-scope target, not a claim that every IEC 61131 language is already implemented or that each is mandatory for every project. Product support and standards applicability must be explicitly decided and versioned.

## 5. Strict standards and compliance requirement

- Maintain an approved Standards Register with issuing authority, identifier, title, edition, amendments/corrigenda, publication status, jurisdiction and applicability.
- Use authoritative or licensed standards sources. Preserve technical meaning and do not paraphrase normative requirements into weaker rules.
- Map each implemented rule to exact clause/subclause and record normative/informative status, applicability conditions, exceptions and interpretation approval.
- Keep standards content, rule definitions, validation engine version and project compliance results separately versioned.
- Do not claim compliance based on symbol presence, UI display, partial rule coverage or generic engineering heuristics.
- Missing source, unknown applicability, unsupported clause, missing input or unverified calculation must fail closed as **Not Verified / Blocked**, never Pass.
- Keep **Pass, Fail, Warning, Not Applicable, Not Verified/Blocked, and Approved Deviation** distinct.
- A deviation is not compliance. It requires justification, impact assessment, authority, approval and revision provenance.
- Every finding must identify project/model revision, standard edition, clause, rule version, affected engineering identity, actual/expected values, calculation inputs and evidence.
- No compliance certificate or overall-compliant project state while mandatory applicable requirements remain failed, blocked or unverified.

Candidate families to assess include IEC 61131, ISA-5.1, IEC 62424, IEC/ISO/BIS-adopted requirements, applicable CEA regulations and project/client specifications. This is not yet an approved standards baseline; editions, clauses, Indian adoption and legal applicability require authoritative verification.

## 6. Mandatory verification gates

1. **Source and ownership audit:** inspect all callers and preserve Core/Application/UI ownership.
2. **Command-path tests:** add/remove/move/toggle rung and all component/connection edits use Application commands and preserve undo/redo.
3. **Execution tests:** active-project gating, simulation clock, measurement input resolution, interlock behavior, action dispatch, blocked/failed/invalid outcomes and atomicity boundaries.
4. **Diagram-language tests:** parser/type checker/graph validation and deterministic execution for each supported language.
5. **Persistence tests:** save/reopen, migration, identity preservation, revision and activation rollback.
6. **Qt runtime acceptance:** visible toolbar, palette, canvas, inspector, status/diagnostics, resizing, selection, navigation and keyboard interaction.
7. **Standards verification:** clause-to-rule traceability, independent reference cases, boundary/negative tests and approved deviation behavior.
8. **Cross-view acceptance:** navigate between SLD equipment, measurement channels, Control consumers and Protection references without duplicated identities.
9. **CI and regression:** run targeted tests first, then relevant broader suites; record exact commit SHA and run URLs.
10. **Contribution review:** re-fetch PR #1696 head, inspect the exact Control-only diff, preserve fork-only work and contribute the reviewed changes into the existing #1696 head branch.

## 7. Release/acceptance policy

Source presence is not acceptance. An authored test is not a passed test. Static inspection is not runtime verification. A partial implementation is not a complete workbench. No standards-compliance claim is permitted without complete applicable clause coverage and reproducible evidence.

**Current status:** Control implementation started. Initial Ladder toolbar/execution vertical slice is source-implemented; runtime verification pending. Full Control workbench remains open.


## 2026-12-14 — delivery target corrected to PR #1696

- Product-scope decision: the Engineering Workbench is one integrated workbench. SLD, Control, Protection and Studies, plus shared navigation, tool shelves/toolbars, Explorer, Inspector, diagnostics/status, project/revision lifecycle, persistence, command routing and cross-view integration belong in PR #1696.
- The earlier PR #1696 body statement treating Control/Protection as separate follow-on contributions is superseded. Control implementation on this branch is an implementation slice to be contributed into the PR #1696 head branch, not a separate product-delivery PR.
- The Control feature branch remains a working branch in the Madhuri fork. Before contribution, reconcile its fork-specific history against the current PR #1696 head without dropping fork-only work; isolate and verify the Control diff; then contribute to the PR head branch through a reviewable cross-repository contribution. Do not directly edit Subhendu main or force-push/reset either branch.
- Existing source changes and tests remain unexecuted; CI and GUI acceptance are still pending. Integration into PR #1696 does not imply acceptance.


## 2026-12-14 — cross-view selection lifecycle correction

- Control shares the canonical UI SelectionManager with other discipline workspaces. Previously, a selection event containing only an SLD/Protection/Study identity returned without clearing the Control-local selection, leaving a stale component/rung/connection target visible in the Control Inspector.
- Updated the Control selection projection to clear its local component, rung and connection selection when the shared selection does not identify a current Control component. Canonical shared selection remains owned by SelectionManager; this does not mutate Core/Application state.
- Added a Qt regression for external-workbench selection invalidating the stale Control Inspector target. Test authored; execution/CI/GUI verification pending.


## 2026-12-14 — inactive-project cross-view selection fail-closed correction

- Updated `ui/control/control_workspace.py` so a shared selection event received while `Application.read_control()` cannot resolve an active project clears the Control canvas highlight, component/rung/connection selection and Inspector target instead of retaining the previous project's selection.
- The correction is presentation-only and remains inside the Control workspace; canonical selection ownership remains with the shared `SelectionManager`, and no Core or SLD state is mutated.
- Source commit: `e372f4e2524981f0e845af092c7dd98b9551a2ff`.
- Tests, CI, workflows, imports and GUI/runtime checks were not run, per the current code-only instruction. Verification remains pending.


## 2026-12-14 — complete Inspector project-deactivation reset

- The earlier workspace correction cleared the selected rung/component/connection and displayed an empty rung projection when the active project became unavailable. That left other project-derived Inspector fields and lists (component label, mode, signal sources/bindings, action targets, wiring provenance and locate-wiring status) capable of retaining values from the previous project.
- Added the explicit ControlInspector.clear_project_state() presentation reset and routed both the no-active-project refresh path and the shared-selection/project-unavailable path through it.
- The reset clears all project-derived lists and labels, disables editing/action controls, and removes the previous project's wiring navigation target. It does not mutate canonical selection, Control configuration, Core state or SLD state.
- Source commits: 39431debec32fec3b47423f72711b18ee1f30df8 (ui/control/control_inspector.py) and 1c1b2cd3bed549960cbde63df93442982a2c7c4f (ui/control/control_workspace.py).
- No tests, CI, workflows, imports, GUI/runtime checks or acceptance verification were run, per the current code-only instruction. Verification remains pending.


## 2026-12-14 — MeasurementChannel project and activation scope preflight for Control cycles

- Audited the feature-branch Control cycle, ControlSignalMapping resolver, MeasurementChannelReadService/read model, and Application-owned MeasurementChannelService. The service already exposes canonical active `project_id` and `activation_generation`; its project lifecycle activator receives the same generation as ProjectLifecycleService. The detached sample read model intentionally contains sample provenance (timestamp/domain/sequence/quality/producer) but does not carry project scope.
- Reconciled `Application.execute_control_cycle()` against the latest fetched Subhendu PR #1696 version before editing. The cycle method was identical at the compared heads, so the correction is a narrow addition at the existing measurement-bound preflight; no SLD or read-model changes were required.
- Before Control resolves or evaluates any MeasurementChannel input, Application now requires the MeasurementChannelService to exist and rejects a registry whose project ID or activation generation differs from the active ProjectLifecycleService. The trusted clock-domain check follows this scope fence. This prevents a stale registry from another project activation being accepted merely because its channel ID and timestamp domain look valid.
- The existing Application execution lock continues to cover the complete read/evaluate/dispatch cycle, while MeasurementChannel sample publication uses that same lock. The read boundary therefore remains stable during one cycle; this change does not create a second sample store or duplicate snapshot authority.
- Source commit: 985adc0915acff066f45597ba369a0f201318cee (`core/application/application.py`).
- No tests, CI, workflows, imports, GUI/runtime checks or acceptance verification were run, per the current code-only instruction. Verification remains pending.


## 2026-12-14 — immutable per-cycle MeasurementChannel sample capture for Control

- Audited `ControlSignalMapping.resolve()` on both Madhuri's feature branch and the current Subhendu PR #1696 head. The resolver implementation was identical at the fetched blob SHA; it previously called `MeasurementChannelReadService.channel()` once for every binding, so two Control destinations referencing one canonical channel could observe different samples if the source changed between reads.
- Added a resolver-call-local snapshot dictionary keyed by canonical MeasurementChannel ID. The first binding captures the detached immutable `MeasurementChannelReadModel`; subsequent bindings to the same channel reuse that exact sample object and its value, unit, signal type, phase, quality, availability, timestamp, clock domain, sample sequence, stale threshold, producer and validity provenance.
- The cache is created inside each `resolve()` invocation and discarded at its end. It is not global, persisted, shared across cycles or a second sample authority. Distinct channel IDs remain independently resolved. Existing Application execution-lock and project/activation preflight remain in force.
- Source commit: 756b16465753c8195b5d367c934a95e97142e5c8 (`core/application/control_signal_mapping.py`).
- No tests, CI, workflows, imports, GUI/runtime checks or acceptance verification were run, per the current code-only instruction. Source inspection only; runtime behavior remains unverified.


## 2026-12-14 — Control signal failure diagnostics qualified by exact binding identity

- Audited the Control signal resolver, ControlCycleService and Application execution-failure event boundary. Resolver failures already raise `ControlSignalResolutionError` before Control evaluation/dispatch; Application catches the exception, publishes `ControlExecutionFailed`, includes the diagnostics tuple in event metadata and re-raises the original exception.
- Identified a diagnostic usability gap: resolver messages described source/channel problems but did not consistently identify the destination Control ID, component ID and input name. This made it harder for an engineer to locate the affected binding when one MeasurementChannel feeds multiple Control inputs.
- Added one resolver-local diagnostic formatter and routed all 19 diagnostic emission paths through it. Every emitted diagnostic now carries destination Control ID, component ID, input name, source domain, source element type, canonical source/channel ID and signal name, followed by the existing reason/detail. Existing quality classification, exception type, fail-closed behavior, Application event contract and command-dispatch boundary are unchanged.
- Source commit: 907b6391529ba16f54fb3eb8b76ab6c590d2db21 (`core/application/control_signal_mapping.py`).
- No tests, CI, workflows, imports, GUI/runtime checks or acceptance verification were run, per the current code-only instruction. The updated source was fetched back for source-level inspection only.


## 2026-12-14 — visible structured diagnostics for Control cycle input failures

- Audited the Application event and UI presentation path. `Application.execute_control_cycle()` publishes `ControlExecutionFailed` with the machine-readable diagnostics tuple and re-raises `ControlSignalResolutionError`. The Control update coordinator already recognizes the failure event for projection refresh, but its refresh callback does not present event metadata. The workspace cycle handler previously reduced the exception to one ordinary status string.
- Extended the Control status presentation with a separate word-wrapped engineering-diagnostics area and explicit `set_diagnostics()` / `clear_diagnostics()` methods. Ordinary status text remains separate from the detailed binding failure list.
- Updated the Control cycle handler to catch `ControlSignalResolutionError` before its general `ValueError` handler, show a distinct blocked-cycle status, and render each binding-qualified diagnostic separately. Diagnostics are cleared when a new cycle is initiated; unrelated command/runtime errors retain their existing status handling.
- Changes: `ui/control/control_status_bar.py` (commit 43d56524224a5181bf3c276eb4b2134f46c03d6d); `ui/control/control_workspace.py` (commit c7c98f0a3bde590c0ede05d166e16789e39ee08c); this register update records both.
- The event bus remains Application-owned. No second event bus, duplicate diagnostic authority, or Core/UI mutation path was added. The coordinator continues its existing projection refresh; the direct cycle invocation displays the original exception's structured diagnostics.
- No tests, CI, workflows, imports, GUI/runtime checks or acceptance verification were run, per the current code-only instruction. This is source-only implementation; visual presentation remains unverified at runtime.


## 2026-12-14 — explicit simulation-time Control Step

- Re-audited the Application execution boundary, ControlCycleService, ControlEngine context contract, dynamic Control cycle and the latest upstream Control toolbar/workspace before changing the feature branch.
- Confirmed the Control engine does not own simulation time: `ControlExecutionContext` explicitly documents that time is externally owned; Application `execute_control_cycle` accepts a caller-supplied `simulation_time`, holds the existing execution lock, validates active project/configuration/activation generation, resolves trusted MeasurementChannel clock-domain provenance and publishes Started/Completed/Failed events. Dynamic Control input resolution also explicitly rejects implicit wall-clock/simulation-time conversion.
- Found the Control workspace's prior toolbar callback invoked `execute_control_cycle()` without a simulation time, while the engine requires an explicit time/context. Measurement-backed cycles also require an explicit time in the trusted MeasurementChannel clock domain. Thus the visible one-cycle action could not satisfy the Application contract.
- Replaced the ambiguous `Execute Cycle` action with an explicit `Step` control and a simulation-time input. The toolbar passes the selected finite numeric time to the workspace; the workspace forwards it to `Application.execute_control_cycle(simulation_time=...)`. The time value is not automatically incremented: the simulation clock remains externally owned, and each manual step uses the exact time supplied by the engineer.
- The Step control and time input follow the existing active-project editing enable/disable gate. No wall-clock timer, implicit timestep, duplicate simulation clock, autonomous loop, or fake Stop/Reset behavior was added.
- Changes: `ui/control/control_toolbar.py` (commit 1aa60d76b0b4233f30741390e633090f89baa061); `ui/control/control_workspace.py` (commit 1a2a05e54d7b7f32b958296e796bfa192757834b); this register update records both.
- Run/Stop/Reset remain open pending an Application-owned simulation clock/session contract that defines timestep, clock domain, reset semantics for logic/dynamic runtime state, and stop-at-cycle-boundary behavior. A UI timer alone is not an authoritative simulation lifecycle.
- Latest upstream at audit: `2c87fc815317a10114fbc63eb764d7ba71a864ef`; upstream Control toolbar/workspace blobs differ from Madhuri. Upstream changes were not overwritten. The changes remain on Madhuri's feature branch and are not yet contributed to PR #1696.
- No tests, CI, workflows, imports, GUI/runtime checks or acceptance verification were run, per the code-first instruction. Static fetch-back only.



## 2026-12-14 — Control simulation-session dependency audit

- Re-fetched branch heads before this audit. Madhuri implementation branch: `615cea9fca6c385fc1eff95d97109bdc91c4f08c`. Subhendu PR #1696 head: `2c87fc815317a10114fbc63eb764d7ba71a864ef`. PR #1696 remains Open, Draft and reported mergeable; 78 changed files. No contribution or merge was performed.
- Inspected the Control execution path in `core/application/application.py`, `core/application/control_cycle.py`, `core/control/context.py`, `core/control/engine.py`, `core/application/control_execution.py`, `core/application/control_events.py`, `core/application/dynamic_control_cycle.py`, `core/application/project_lifecycle.py`, and the Control workspace/toolbar.
- Confirmed the current contract is explicit-time execution: `ControlExecutionContext` states Control does not own simulation time; `Application.execute_control_cycle` accepts an explicit time; Dynamic Control requires explicit integrator time and timestamp domain for MeasurementChannel-backed inputs. Project activation generation and MeasurementChannel project scope are already guarded.
- Searched the authoritative PR branch for an existing reusable simulation clock/session/scheduler. The architecture amendment specifies an Application-owned Simulation Orchestrator/Scheduler/Time Manager, state/result buffers, checkpoint and failure recovery, and explicitly separates simulation time from wall time. It also states GUI event processing must not be the simulation scheduler. No implemented general-purpose Control simulation session/clock contract was found in the inspected execution path.
- The existing `TransientPlaybackSession` is not reusable as a Control execution session: it only advances a read-only cursor over completed immutable transient-study samples, never invokes a solver, mutates Core, or dispatches Control/Protection commands. Reusing it would violate its explicit contract.
- **Implementation decision:** do not add a Qt timer, wall-clock-driven Control loop, second scheduler, guessed timestep, or speculative Control-owned clock. Do not expose Run/Stop/Reset as if they were operational. The existing explicit-time Step remains the only defensible execution control until the canonical Application simulation orchestration contract is implemented/reconciled.
- **Blocking dependency for next code slice:** define/reuse the Application-owned simulation orchestration/time contract with authoritative time domain, timestep/integrator ownership, deterministic step barrier, stop-at-safe-boundary semantics, reset/checkpoint semantics, project/revision/activation binding, cancellation/failure behavior and result provenance. Then adapt Control Step/Run/Stop/Reset as clients of that contract; Control must not own a competing clock.
- No source implementation was made in this cycle because the required shared simulation authority is absent from the inspected code and inventing it locally would violate the approved architecture. No tests, CI, imports, workflows, runtime or GUI checks were run.


## 2026-12-14 — Application-owned explicit simulation session foundation

### Implemented on the Madhuri Control contribution branch

- Added `core/application/simulation_session.py` with an Application-layer `SimulationSessionService`, immutable `SimulationSessionSnapshot`, and explicit lifecycle states: IDLE, READY, STEPPING, STOPPED, FAILED and INVALIDATED.
- The service reuses the existing `MultiPluginSolverOrchestrator`; the committed `ElectricalExchangeFrame.time` remains the single simulation-time authority. No duplicate clock, timer, scheduler or solver method was introduced.
- Session start requires an active project identity, positive activation generation, authoritative `ProjectRevision`, at least one initialized plugin solver and a captured initial composition checkpoint.
- Each explicit `step_simulation(target_time)` advances the existing independent plugin solvers to one shared barrier. Existing orchestrator synchronization, exchange publication and rollback remain authoritative.
- Stop is synchronous and only transitions after a completed solver barrier. Reset restores the captured initial plugin composition checkpoint. Neither operation claims to reset the separate Control LogicEngine runtime.
- Every operation validates project ID, activation generation and full source revision. A mismatch invalidates the session and rejects further use.
- Project transitions and explicit solver barriers now share the Application execution lock, preventing project activation from racing an in-flight multi-plugin step. A committed project transition closes all outgoing solver instances before the new activation can start a fresh simulation session.
- Application project transitions now close outgoing plugin solver instances, invalidate the old session and re-arm only after the orchestrator reports no remaining instances. Shutdown failure is retained as a transition error and leaves the session invalidated; stale solver instances cannot be reused by a later project.
- Exposed Application facade methods: `start_simulation_session()`, `step_simulation(target_time)`, `stop_simulation_session()`, `reset_simulation_session()`, `close_simulation_session()`; status is exposed as an immutable `simulation_session_snapshot`. Exported the session types from `core.application`.
- This foundation is **not yet wired into the Control toolbar or Control MeasurementChannel/decision cycle**. Solver outputs are not yet adapted into canonical MeasurementChannel publications, and Control LogicEngine reset/checkpoint semantics remain a separate dependency. Do not represent this as complete Control Run/Stop/Reset or closed-loop simulation.
- No tests, CI, imports, syntax checks, GUI/runtime checks or acceptance verification were run, per current instruction. Source was fetched back for review only.

### Reconciliation with authoritative PR #1696

- Madhuri branch source commit for this implementation: `f13911ac4c57586aca223642ce8cf0c367da217e`.
- Authoritative PR #1696 head at the last fetch: `7aa959e2fd6de8b7ad8eb61078003c4feb963164`; PR remains Open, Draft and reported mergeable, with 78 changed files.
- The new `core/application/simulation_session.py` does not yet exist on the authoritative PR branch. The Application facade also has independently advancing changes on the PR branch. No merge, cherry-pick or contribution was performed. The session implementation must be reconciled as a narrow source diff against the latest PR head before contribution; do not overwrite the upstream Application file wholesale.

## 2026-12-14 — atomic authenticated MeasurementChannel frame ingress

- Added `MeasurementSamplePublication` and `MeasurementChannelService.publish_samples()` in `core/application/services/measurement_channel_service.py`.
- A publication frame must be non-empty, contain unique channel identities, and carry attestations sharing one project identity, activation generation, timestamp, timestamp domain and exact acquisition-frame identity.
- Every sample still passes the existing `publish_sample()` security checks: configured source verifier, trusted clock, producer/channel identity, active project activation, timestamp domain, monotonic sequence and live PT/CVT source validation.
- The batch captures each target channel's live sample state and restores every captured sample if any publication fails. It does not replace channel objects or alter channel configuration.
- Per-sample Protection callbacks are deferred until every sample in the frame has been committed. Callbacks therefore cannot observe a partially updated frame. The existing callback contract is preserved; it is invoked for each published channel after the complete frame commit.
- Trusted clock availability/validity is preflighted before mutation. The batch API requires the caller to supply the same committed frame ID already bound into every attestation; it does not fabricate producer attestations or infer solver-output-to-channel mappings.
- The current PR #1696 MeasurementChannel service blob was identical to the Madhuri baseline before this change (`db41321a6a2e7d1e4c0ccb7d870e2ceb44e7b0db`), so this change is isolated to a shared service contract rather than overwriting the advancing upstream Application facade.
- Remaining: add an Application-owned caller that constructs verified publications from an explicit producer/channel binding contract; define one Protection batch-evaluation callback to avoid repeated evaluations for multiple channels; then connect the committed frame to Control execution. Solver outputs are not yet mapped or authenticated as MeasurementChannel producers.
- Verification boundary: source was fetched back after implementation. No tests, CI, imports, syntax checks, GUI/runtime checks or acceptance runs were performed, per instruction.

## 2026-12-14 — one Protection evaluation per committed measurement frame

- Added `MeasurementChannelService.bind_sample_frame_published_handler()`. The atomic `publish_samples()` API now issues one frame-level notification after all channel updates commit, rather than invoking the legacy single-channel Protection callback repeatedly.
- Added Application handler `_on_measurement_frame_published()`, bound during MeasurementChannel lifecycle composition. It checks the active project and enabled Protection input bindings, then evaluates Protection once using the trusted MeasurementChannel clock domain and a stable `measurement-frame:<acquisition_frame_id>` event identity.
- The frame event carries acquisition-frame identity, participating channel IDs and source sample timestamp as evaluation metadata. Protection failure reporting includes the same frame context.
- The legacy `publish_sample()` single-channel notification remains unchanged for existing acquisition paths. The new atomic batch path deliberately does not fall back to repeated single-channel callbacks if no frame handler is bound.
- The Application change is confined to Madhuri's branch. Upstream `application.py` is independently advancing and has a different blob; do not overwrite it. Reconcile the narrowly scoped frame handler and lifecycle binding into PR #1696 after reviewing the latest upstream implementation.
- Remaining: define the authenticated producer/channel binding for solver outputs, construct MeasurementSampleAttestations only through the trusted acquisition/provenance authority, then sequence frame commit → one Protection evaluation → Control input resolution/execution at the same committed solver barrier.
- Verification boundary: source fetch-back only. No tests, CI, imports, syntax checks, GUI/runtime checks or acceptance runs were performed.

## 2026-12-14 — explicit solver-result to MeasurementChannel binding contract

- Added immutable `SolverMeasurementBinding` to `core/application/services/measurement_channel_service.py` and exported it from both Application service and Application package boundaries.
- The binding requires explicit binding ID, producer ID, channel ID, canonical equipment ID, source terminal role, optional secondary terminal role, signal type, phase, engineering unit and solver result quantity/member.
- Added `MeasurementChannelService.validate_solver_measurement_binding()`. It validates active project/Network ownership; configured producer identity; exact canonical equipment object identity; source/secondary terminal roles; signal type; phase; and normalized engineering unit against the existing canonical MeasurementChannel.
- This is a correspondence/validation contract only. It does not turn numerical solver outputs into authenticated live sensor samples, mint `MeasurementSampleAttestation`, bypass source verification, or infer mappings from opaque exchange-frame dictionaries. Solver-result provenance and the authority that may attest a derived measurement remain explicit dependencies.
- Changed exports: `core/application/services/__init__.py` and `core/application/__init__.py`.
- Upstream PR #1696 has advanced independently; no upstream files were overwritten and no contribution was made in this cycle.
- Remaining: define a trusted solver-result provenance envelope and authorization policy distinct from physical acquisition attestations; define atomic mapping coverage/completeness for each frame; then connect the resulting authenticated/authorized engineering result snapshot to Control and Protection at the same barrier.
- Verification boundary: source fetch-back only. No tests, CI, imports, syntax checks, GUI/runtime checks or acceptance runs were performed.

## 2026-12-14 — trusted solver-result provenance authorization boundary

- Added immutable `SolverMeasurementResultAttestation`, distinct from physical `MeasurementSampleAttestation`. Its signed envelope identifies provider, solver instance, project activation, committed frame epoch/time, topology revision, binding, producer, channel, quantity, unit, phase, payload digest and signature.
- Added immutable `AuthorizedSolverMeasurementResult` as an Application authorization result. It explicitly represents a solver-derived engineering value, not a physical sensor sample.
- `MeasurementChannelService` now accepts an optional independent `solver_result_verifier` trust adapter. The new `authorize_solver_measurement_result()` path fails closed when that verifier is absent, validates the active binding and exact project/frame/topology/result identity, checks finite numeric values, and requires the verifier to return literal `True`.
- The solver authorization path does not update MeasurementChannel sample state, does not issue physical acquisition attestations, and does not trigger Protection as if a sensor had published. No implicit trust is granted to `ElectricalExchangeFrame.channels` or `plugin_outputs`.
- Exported the new provenance and authorization types through the Application service and Application package boundaries.
- Remaining: deployment must provide and configure a cryptographic solver-result verifier; define canonical serialization/digest coverage for the signed payload and a provider/instance registry check; establish complete binding coverage and frame atomicity; only then add a separate same-barrier Control/Protection snapshot path.
- Verification boundary: source fetch-back only. No tests, CI, imports, syntax checks, GUI/runtime checks or acceptance runs were performed.

## 2026-12-14 — canonical solver-result digest and committed-frame enforcement

- Tightened `authorize_solver_measurement_result()` to require the actual immutable `ElectricalExchangeFrame`, rather than a caller-constructed mapping of frame metadata.
- The attested frame epoch/time now come directly from that committed frame, and its topology revision must match the explicitly supplied active topology revision.
- Added `solver_result_payload_digest()`, a deterministic canonical JSON/SHA-256 encoding over project activation, provider and solver-instance identities, committed frame epoch/time, topology revision, complete engineering binding identity and numeric real/imaginary value.
- Authorization independently recomputes and compares the payload digest before invoking the configured cryptographic signature verifier. The verifier remains mandatory and must authenticate the signed envelope; digest equality alone is not treated as authenticity.
- This still does not provide provider-registry membership, cryptographic key lifecycle, or frame-wide completeness. Those remain required before results can be aggregated and exposed to Control/Protection.
- Verification boundary: source fetch-back only. No tests, CI, imports, syntax checks, GUI/runtime checks or acceptance runs were performed.
## 2026-12-14 — active solver provider/instance authorization

- Added `MultiPluginSolverOrchestrator.authorizes_instance(provider_id, instance_id)` as the single source of truth for whether an exact solver instance is active under the currently registered, available provider.
- Bound that authority from the Application-owned orchestrator into the injected MeasurementChannelService; no duplicate provider or instance registry was introduced.
- Solver-derived measurement authorization now fails closed when the Application authority is absent, throws, or does not confirm the exact provider/instance pair.
- This identity check is additional to canonical frame/value digest comparison and the independent cryptographic solver-result verifier. It does not replace signature/key trust, and does not turn solver results into physical acquisition samples.
- Application project activation identity remains independently checked against the attestation. Provider/instance association is checked against the live orchestrator registry.
- Verification boundary: source fetch-back only. No tests, CI, imports, syntax checks, GUI/runtime checks or acceptance runs were performed.
## 2026-12-14 — solver instances bound to project activation

- Extended each active orchestrator solver-instance record with the owning project ID and activation generation captured at instance creation.
- Bound the Application-owned active project scope provider into the orchestrator. Solver creation now fails closed unless an active project scope is available and valid; failed scope acquisition/validation closes the newly initialized solver where possible.
- Expanded live instance authorization to require exact provider ID, solver instance ID, attested project ID and attested activation generation, and to compare them with both the captured instance scope and the currently active Application project scope.
- MeasurementChannelService forwards the attested project activation identity to the Application-bound orchestrator authority. A stale instance cannot authorize results after project replacement, even if an outgoing solver shutdown reports an error.
- Existing project transition shutdown remains in place and continues to close outgoing solver instances after a successful lifecycle transition. No duplicate project registry or lifecycle authority was added.
- Verification boundary: source fetch-back only. No tests, CI, imports, syntax checks, GUI/runtime checks or acceptance runs were performed.
