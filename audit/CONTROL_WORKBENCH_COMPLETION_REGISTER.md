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


### Control cycle execution — explicit simulation time (2026-12-17)

- **Source present:** ControlWorkspace now exposes a numeric simulation-time input and passes the finite, non-negative value to the Application-owned `execute_control_cycle(simulation_time=...)` operation.
- **Validation boundary:** the UI rejects empty, non-finite and negative values; the Application still validates active project, signal mapping and configured MeasurementChannel clock domain.
- **Report correctness:** removed acknowledged/mismatched-feedback categories from the cycle report because this operation does not evaluate physical readback. The explicit not-evaluated statement remains.
- **Preserved integration:** the existing foundation coordinator already handles project/program/cycle runtime invalidation and cross-workspace history/state refresh; no duplicate or stale coordinator hunk was applied.
- **Still open:** Application-owned clock advancement/scheduling, authenticated feedback binding/evaluation, targeted regressions, Qt runtime and interactive Control-workbench acceptance.
- **Verification:** static source/fetch-back only; no tests, imports, CI, runtime or GUI checks were run.


### Control cycle UI boundary cleanup — 2026-12-18

- Removed duplicate cycle execution/report/reset method definitions from `ControlWorkspace`; one canonical handler now owns each operation.
- Narrowed operator-facing exception handling to `ApplicationError`, `RuntimeError` and `ValueError`. Unexpected exceptions propagate for diagnosis instead of being misreported as expected Control cycle rejection.
- Preserved the Application-owned cycle API, finite non-negative simulation-time input, read-only detached report and explicit non-acknowledgement of physical readback.
- **Verification:** source inspection and fetch-back only. No tests, imports, compile, CI/workflows, startup, runtime or GUI checks were run. Interactive cycle acceptance remains pending.


### Application-owned Control clock — 2026-12-18

- **Implemented:** project/runtime/configuration-scoped ephemeral clock in `Application`; read-only current-time property; finite positive `advance_control_cycle(time_step=...)` API; serialized stepping under the existing Application execution lock; backward-time fence for direct explicit-time calls; reset to t=0 on runtime reset and new scope.
- **UI integration:** ControlWorkspace's time field is now a positive cycle step (default 0.01 s), and each operator cycle advances through the Application API. The UI no longer supplies an absolute simulation timestamp.
- **Failure semantics:** a raised cycle call does not advance the Application clock. A completed evaluation whose individual command dispatches fail still advances time, because the logic evaluation occurred. Project files do not persist a live runtime clock.
- **Not yet implemented:** autonomous periodic scheduler, pause/resume, deterministic batch stepping, wall-clock/real-time synchronization, and an operator-visible clock/step history.
- **Verification:** source inspection and fetch-back only. No tests, imports, compile, CI/workflows, startup, runtime, GUI or numerical checks were run.


### Control periodic scheduler and operator controls — 2026-12-18

- **Implemented:** Application-owned scheduler state and monotonic deadlines; `start_control_scheduler`, `pause_control_scheduler`, `resume_control_scheduler`, `stop_control_scheduler`, `control_scheduler_snapshot` and `poll_control_scheduler` APIs.
- **Scheduling policy:** Separate positive simulation `time_step` and wall-clock `period_seconds`; at most one due cycle per poll; skip missed wall periods rather than replaying catch-up bursts; reject manual stepping while periodic scheduling is active; serialize with project transitions and command dispatch under the Application execution lock.
- **Invalidation/failure:** stop on Control program semantic changes, runtime reset, project/runtime scope mismatch and Control workspace disposal. Cycle exceptions set failed state and suppress future cycles. Project/runtime mismatch is detected on the next poll.
- **UI:** Start/Pause/Resume/Stop controls; 20 ms Qt timer serves only as a wake-up poll, while Application owns due-time decisions and simulation clock. Execution is synchronous on the UI thread to preserve Qt/event-bus thread affinity; long cycles delay subsequent polls and missed periods are skipped. UI period minimum is 20 ms.
- **Not yet implemented/verified:** interactive acceptance; immediate stop/pause interruption during a long synchronous cycle; high-resolution real-time guarantees; hardware I/O scheduling; deterministic multi-cycle batch mode. This is an operator-driven periodic simulation scheduler, not a hard real-time PLC runtime.
- **Verification:** source inspection and fetch-back only. No tests, imports, compile, CI/workflows, startup, runtime, GUI or numerical checks were run.


### Authenticated post-dispatch Control feedback — 2026-12-18

- **Implemented:** trusted clock snapshot from MeasurementChannelService; optional post-dispatch timestamp/domain fence on immutable ControlCycleResult; fail-closed behavior when the trusted clock is unavailable.
- **Acknowledgement rule:** ControlFeedbackEvaluator requires matching project generation and trusted timestamp domain, plus a sample timestamp strictly later than the Application's post-dispatch completion fence. A retained sample from before the command cannot acknowledge it.
- **Operator workflow:** ControlWorkspace exposes Evaluate Readback for the most recent cycle. Only successfully executed decisions with configured feedback bindings are evaluated. No automatic evaluation occurs at dispatch completion, preventing a prior sample from being misrepresented as readback acknowledgement.
- **Trust boundary preserved:** MeasurementChannel sample ingress still requires signed attestation verified by the configured deployment source verifier; provenance labels alone do not authenticate a source. Missing verifier/clock authority fails closed.
- **Verification:** source inspection and fetch-back only. No tests, imports, compile, CI/workflows, startup, runtime, GUI or numerical checks were run. End-to-end hardware adapter authentication and interactive acceptance remain open.


### Canonical component capability coverage — Issue #1032 (2026-12-18)

- **Implemented:** headless capability registry in `core/control/component_capabilities.py`; exact Core input/output port introspection; configuration schema and factory; persistence/execution flags; palette metadata; presentation keys; Inspector editor metadata; commissioning marker; immutable capability matrix API.
- **Integrated:** Core configuration serialization/reconstruction/validation; Application Control service supported types and construction; `Application.supports_control_component`; Control palette component descriptors; canvas capability/presentation resolution; Inspector editor affordances; `core.control` public exports.
- **Comparator lifecycle:** existing UndervoltageComparator remains available only with explicit pickup and unit configuration. The existing Application signal mapping enforces VOLTAGE type, explicit phase/basis and exact unit agreement; TRIP is a Boolean output available for action binding. It is marked commissioning-required in the canonical contract.
- **Additional preservation:** contact type identity and generic latch SR/RS priority are persisted/restored; explicit TON/TOF/TP aliases resolve to their matching implementations.
- **Acceptance artifact:** `audit/CONTROL_COMPONENT_CAPABILITY_MATRIX.md`; dynamic exact port/schema matrix via `control_component_capability_matrix()`.
- **Verification:** source inspection and fetch-back only. No tests, imports, compile, CI/workflows, startup, runtime, GUI or numerical checks were run. Full create/configure/connect/evaluate/save/reload acceptance remains open.


### Control diagnostic navigation — identity and project-scope correction (2026-12-18)

- Re-audited the existing CTL-17/CTL-18 implementation on PR #1696. The initial source was present but had material gaps: action-binding fallback used a non-canonical component field; interlock IDs were not matched to the action binding; configured interlock input names could be mistaken for component IDs; and the resolver did not validate the read-model project identity.
- Corrected the Application resolver to validate active lifecycle state and read-model project identity under the Application execution lock. The pure resolver now validates action/control/interlock relationships, exact component IDs, configured/observed input names and exact four-part source identities, and distinguishes resolved, missing, partial, ambiguous and unavailable results.
- Corrected the UI to enable navigation for any structured target identity, pass component IDs when present, revalidate project ID/read-model identity/activation generation before canonical SelectionManager selection, and expose matched inputs/sources in operator status.
- CTL-17/18 remain IMPLEMENTED—UNACCEPTED. CTL-19 remains PARTIAL; no engineer-journey or GUI acceptance is claimed.
- Verification: source inspection and fetch-back only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run.


### CTL-19 — read-only execution report and operator navigation (2026-12-18)

- Source implementation is present for read-only executed/failed/invalid/blocked outcome reporting, decision reason/diagnostic display, explicit non-acknowledgement of physical readback, and structured interlock/input/quality/source provenance.
- Operator navigation uses the corrected project-scoped resolver and canonical Control selection path; matched input names and source identities are presented after a unique target is selected.
- CTL-19 status: IMPLEMENTED—UNACCEPTED. Runtime/GUI engineer-journey acceptance remains deferred. CTL-20 persistence, CTL-21 undo/redo, CTL-22 reset/restart and CTL-23 full journey remain open.
- No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run.


### CTL-19 — Inspector mapping/source focus refinement (2026-12-18)

- **Implemented — unaccepted:** the structured diagnostic row exposes exact source identity. After the Application resolver returns one unique active-project component, ControlWorkspace selects it through the canonical SelectionManager and focuses exactly one matching signal mapping in ControlInspector.
- The Inspector selects the exact source row when present. Duplicate mapping candidates remain unselected; missing mapping/source projections are reported explicitly and never inferred.
- The read-only report, project/read-model/activation-generation fencing and Core → Application → UI ownership boundary are preserved.
- **Acceptance pending:** engineer-journey and interactive navigation across component, mapping and source, including missing/ambiguous targets and project-switch cases. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run.
