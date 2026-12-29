
[2026-12-17 correction — SLD-BRANCH-CREATE-01 identity reconciliation] Fetch-back comparison against the existing `reconcile_committed_branch_replacement` and `audit_branch_presentation` contract showed that the canonical branch equipment node ID is `sld-branch-{id}`, not `sld-core-{id}`. Direct creation now uses `sld-branch-{id}`; deterministic FROM/TO IDs and LINE/CABLE lead kinds remain aligned with replacement and paired-branch audit. Creation and application-delete regression fixtures were updated to assert the same identity. Earlier SLD-BRANCH-CREATE-01 wording that named `sld-core-{id}` is superseded by this correction.
### SLD-BRANCH-CREATE-01 — Direct Line/Cable creation projection (2026-12-17)
- Corrected direct `CreateLineCommand` / `CreateCableCommand` presentation coordination to match the canonical branch model used by draft commit and branch replacement: one Core-bound branch symbol and two FROM/TO lead connections, rather than one LINE/CABLE connection edge between external endpoints. Explicit branch terminal roles and Core identity are persisted on both leads. Unconnected/partially connected equipment remains placeable only when explicit coordinates are supplied; no electrical endpoint is inferred. Regression source covers both branch families and Application undo/redo; no tests run.

### PROTECTION-CSV-EVIDENCE-01 — Protection scenario CSV evidence (2026-12-17)
- Consolidated #1834/#1835 into one export implementation. Scenario outcomes remain visible when measurement evidence is empty; populated samples, relay decisions, diagnostics and provenance are emitted as distinct CSV record types. Compatible with tagged live/archive dataclass payloads. Source regressions added; no tests run.

### PROTECTION-EXPORT-PARITY-01 — Live/archive evidence representation (2026-12-17)
- Aligned live dataclass serialization with the archive's tagged `$dataclass`/`fields` representation to preserve Protection sample type identity and live/archive payload parity. Regression source added; no tests run.

### ARCHIVE-INTEGRITY-01 — Non-regular Study Result archive records (2026-12-17)
- Verification no longer silently omits JSON-named symlinks or non-regular paths. It reports the invalid entry without following it, while retaining valid record identities and partial-integrity status. Regression source added; no tests run.
# GridForge V2 — SLD Foundation Closeout Register

Date: 2026-12-14  
Scope: PR #1696 — SLD Engineering Workbench only  
Branch: `ui-rebuild/engineering-workbench-foundation`  
Decision: **Closeout mode — stabilization and acceptance only**

## Closeout objective

Complete and accept the existing SLD engineer journey without expanding the product scope. Preserve the frozen Core → Application → UI ownership boundaries and the existing canonical equipment, endpoint, connection, document and selection identities.

## Change-control rules

1. No broad redesign, parallel canvas, duplicate equipment/tool registry, or new Core/UI authority.
2. No Control, Protection or Studies implementation in this PR.
3. No new feature work unless required to unblock an SLD acceptance gate or correct a demonstrated defect.
4. Preserve existing branch history and all valuable work. No reset, force-push, or unrelated cleanup.
5. Do not close issues or merge PR #1696 until the closeout gates below have evidence.
6. Per current instruction, do not run tests, imports, CI, workflows, Qt runtime or GUI checks. Record these as not executed; do not infer success.

## Closeout gates

| Gate | Required engineer workflow | Existing evidence | Remaining closeout action |
|---|---|---|---|
| C-01 Workbench composition | Open SLD; use Tool Shelf, Explorer, dominant canvas, Inspector and diagnostics; resize/show/hide regions | Four-region editor and canonical ToolShelf integration present; layout regressions authored/recorded | Local interactive layout and visual acceptance |
| C-02 Project/document lifecycle | New/open/save/reopen/switch SLD documents without stale projection | Application lifecycle and SLD persistence regression evidence recorded | Local GUI identity snapshot across reopen and document switching |
| C-03 Equipment authoring | Search, place, rotate, move and inspect supported equipment | Canonical tool routing, draft/Core lifecycle and transform implementation present | Live placement/rotation and terminal-position acceptance |
| C-04 Electrical connectivity | Draw wires using terminal/Bus attachment identities; verify Bus-Bus and Bus-Breaker-Bus | Core Bus-Breaker-Bus closed/open topology regression recorded as passing in prior CI evidence | Live GUI snapping, preview, route rendering and topology workflow |
| C-05 Inline equipment insertion | Insert supported series equipment; create PT/CVT shunt instrumentation | Insertion contracts, route geometry, terminal anchors and rollback regression evidence recorded | Live first/middle/last segment and PT/CVT workflows |
| C-06 Editing lifecycle | Reconnect draft wires; commit DraftNetwork; undo/redo edits | Application transaction, deterministic draft-to-Core identity mapping, route persistence and Bus-Breaker-Bus commit/undo/redo regressions present; Bus attachment Inspector continuity correction and commit/undo/redo regression authored — unverified | Execute the focused regressions and verify live selection, Inspector, route geometry and Bus attachment identity through commit/undo/redo |
| C-07 Inspector | Inspect ratings, terminal inventory, connectivity and instrumentation/protection associations; edit permitted parameters | Application read-model projection and association integrity work present | Live Inspector matrix and property-edit/validation feedback |
| C-08 Diagnostics | Navigate from validation/render/tool errors to affected object | Identity-bearing diagnostics and stale-target guard present | Live navigation for node, terminal and connection failures |
| C-09 Visual acceptance | Compare actual SLD workspace with approved functional reference pack | Reference pack and four-region composition documented | Side-by-side review at representative window sizes |

## Explicit unresolved engineering boundaries

- DraftNetwork connections are not interchangeable with committed Core connection identities. Series insertion must not treat a draft presentation ID as a Core connection ID.
- The DraftNetwork-to-Core commit/promotion workflow must prove that connection and endpoint identities, route geometry, selection and Inspector state reconcile without duplicates or stale draft symbols.
- Draft Bus attachment selection continuity now has a source correction and a focused commit/undo/redo regression for draft/Core Inspector identity and exact wire references. The regression is authored but unexecuted; live GUI acceptance remains open.
- Source-level implementation and authored/previously executed regressions do not establish interactive GUI acceptance.
- The latest source-only corrections in the traceability register (including draft-wire insertion messaging and asynchronous failed-result presentation) have not been runtime-verified.

## Completion decision

**Status: NOT YET ACCEPTED — closeout in progress.**

The implementation is sufficiently mature to stop broad feature development and focus on the gates above. The PR remains Draft. Closeout is complete only when each applicable gate has recorded evidence, outstanding defects are corrected, and the user authorizes final merge/closure.

## Immediate execution order

1. Execute the new Bus attachment Inspector continuity regression; then verify DraftNetwork commit/promotion and Bus attachment identity/read-model semantics in the live SLD workflow.
2. Resolve only blocking source defects discovered in that reconciliation.
3. Consolidate the local interactive acceptance run into one engineer-journey checklist.
4. Complete GUI and visual acceptance when the user authorizes runtime checks.
5. Review PR scope/history and decide merge readiness; do not merge automatically.


### WORKSPACE-PREF-01 — persisted splitter geometry compatibility (2026-12-17)
- Runtime engineering smoke at #1696 head d5108dd9 exposed a workspace activation failure when persisted `center` splitter geometry contained a positive child extent below the current editor minimum.
- SLD preference restoration now clamps positive extents to current hard minimums while preserving explicit zero/collapsed panes. Invalid splitter IDs, child counts and malformed dimensions remain rejected.
- Source correction committed; tests and live GUI acceptance remain pending.


### DRAFT-CORE-04 — Cable read-model contract alignment (2026-12-17)
- Aligned Cable read-model required fields with the Core Cable constructor. Nameplate ratings, thermal limit and zero-sequence fields are optional; length, positive-sequence data, conductor count and service state remain required.
- This corrects a read-boundary mismatch affecting valid Cable branch commits and Inspector projection. Automated verification and full branch-to-Inspector acceptance remain pending.


### DRAFT-CORE-05 — Line/Cable branch projection identity assertion (2026-12-17)
- Corrected the branch commit regression's node lookup to use canonical SLD identity `sld-core-{core_id}`. The production commit projection already creates the node and both lead connections transactionally; the test had looked up the Core ID as the SLD node ID.
- Test source only; no execution or live SLD acceptance claimed.


### DRAFT-CORE-06 — Draft-to-SLD canonical route completeness (2026-12-17)
- Automated workflow logs identified incomplete default route payloads: Draft commit supplied routing_mode and ownership but omitted required `points`. Corrected the Draft-to-SLD boundary to normalize missing bend points to `[]`, preserving authored points and ownership.
- Added source-only regression for the default route shape. No local tests/runtime checks run; wait for automatic workflow results before acceptance.


### SLD-30 — branch deletion ownership/undo regression coverage (2026-12-17)
- Added Line/Cable parameterized SLDService deletion regressions. Verifies removal of projection-owned branch leads, preservation/orphaning of engineer-owned route presentation, removal of the equipment symbol, and undo restoration of node/lead serialized state.
- Direct reconciliation boundary only. No test execution; end-to-end Core command deletion, save/reopen and redo are not claimed complete.


### SLD-31 — end-to-end Application branch deletion history (2026-12-17)
- Added parameterized Line/Cable Application delete-command coverage for auto and engineer route ownership. Verifies Core object removal, branch symbol and lead connection removal/orphaning, one history entry, undo restoration of Core object identity plus SLD node/lead snapshots, and redo deletion.
- Uses a pre-existing committed branch and SLD projection fixture; creation-path and project save/reopen acceptance remain separate. Source tests not executed.


### SLD-BRANCH-CANONICAL-AUDIT-01 — direct creation and audit convergence (2026-12-17)
- Extended Line/Cable direct-creation regressions to invoke `_audit_committed_branch_presentations`, confirming source-level consistency with the canonical branch identity contract for connected and intentionally unconnected placements.
- This adds authored regression coverage only. No tests, imports, CI, runtime or GUI checks executed. Draft-commit/replacement/save-reopen acceptance remains open.


### DRAFT-CORE-07 / SLD-BRANCH-CANONICAL-02 — Draft/Core branch identity convergence (2026-12-17)
- Corrected DraftNetwork `created_elements` metadata so Line/Cable symbols are identified as `sld-branch-{core_id}`, consistent with the branch creation/replacement/deletion lifecycle. Other equipment retains `sld-core-{core_id}`. Added regression assertions for persisted symbol and commit-result binding identity.
- No tests, imports, CI, runtime or GUI checks executed. Draft commit/replacement save-reopen acceptance remains open.


### DRAFT-CORE-08 / SLD-BRANCH-ROUNDTRIP-01 — branch commit save/reopen evidence (2026-12-17)
- Added parameterized Line/Cable DraftNetwork commit persistence regressions. The package round-trip asserts the Core branch survives under its canonical ID, the SLD branch symbol remains `sld-branch-{id}`, both FROM/TO lead connections retain their Core connection IDs, and distinct engineer-authored route mode/ownership/bend points are unchanged.
- Regression source only; no tests/imports/CI/runtime/GUI checks executed. Atomic rollback fault injection and live post-reopen selection/Inspector acceptance remain pending.

- Extended the existing branch commit undo/redo regression to assert the Core branch identity, SLD branch symbol and both lead connections disappear together on undo, then return with the same deterministic identities and exact FROM/TO route geometry on redo.


### DRAFT-CORE-09 / SLD-BRANCH-ROLLBACK-01 — second-lead projection failure compensation (2026-12-17)
- Added parameterized Line/Cable Application commit regressions that inject a failure after the second SLD lead has been structurally inserted. The regression asserts reverse compensation removes both lead presentations and the branch symbol, removes Core branch/equipment/simple-wire mutations, restores the captured DraftNetwork snapshot, records no history entry, and leaves the command boundary CLEAN.
- This exercises a failure after mutation, not merely preflight rejection. Source-only; tests, imports, CI, runtime and GUI checks were not executed.


### SLD-26 / ELECTRICAL-DOMAIN-ISOLATION-01 — instrumentation signal boundary (2026-12-17)
- Classified RTD A/B/B1/B2/A1/A2 and thermocouple POSITIVE/NEGATIVE terminals as instrumentation-signal endpoints in the canonical Core endpoint-domain policy. Ordinary power Simple Wire validation now fails closed for these terminals against Bus, Junction, and other signal terminals; it continues to permit only primary power terminals and retains the distinct CT/PT/CVT measurement-secondary rejection.
- Added parameterized topology-pair regressions for each supported RTD/thermocouple terminal role and all three bypass surfaces. This preserves the V2 boundary between electrical power topology and the dedicated Signal/Measurement circuit contract.
- Source-only; tests, imports, CI, runtime and GUI checks were not executed.


### SLD-27 / PHASE-CONTINUITY-TRANSFORMER-BOUNDARY-01 — phase continuity and transformer winding isolation (2026-12-17)
- Hardened the Core phase-domain conductor graph: CONTINUITY requires identical physical conductor roles (phase, neutral, PE, shield, pilot, etc.); this pre-existing invariant now has direct regressions for A/B, A/N and B/PE mismatch.
- Added a transformer-specific invariant: two distinct terminal identities owned by the same Transformer cannot be joined by a galvanic CONTINUITY edge, even when both nodes carry the same phase label. HV/LV coupling remains the explicit transformer multiport responsibility; no conductor edge is inferred from shared A/B/C labels.
- Added regressions for rejected HV-to-LV continuity and for independent winding terminals without an explicit coupling edge. Existing explicit neutral grounding and earth-return connection kinds are unchanged; no earth path is inferred.
- Source-only; tests, imports, CI, runtime and GUI checks were not executed.


### SLD-28 / TRANSFORMER-WINDING-ATTACHMENT-IDENTITY-01 — 2026-12-17
- Added fail-closed transformer winding identity validation in `core/network/phase_domain_conductor_network.py`: distinct HV/LV names, exclusive Core terminal ownership per winding, unique conductor roles within each winding, explicit phase-versus-neutral terminal separation, and unique canonical Bus attachment slot ownership across distinct winding terminals.
- Preserved valid multi-phase mapping (A/B/C on one winding terminal), exact Bus attachment IDs, and explicit neutral-only grounding/earth-return behavior. No implicit neutral, earth, or HV/LV conductive path is created.
- Verification boundary: source change only; tests/imports/CI/runtime/numerical/GUI checks were not run. Keep transformer physical topology acceptance open.


### SLD-29 / TRANSFORMER-WINDING-ATTACHMENT-REGRESSIONS-01 — 2026-12-17
- Authored builder-level regression cases for duplicate HV/LV canonical Bus attachment slot use, valid A/B/C phase mapping on distinct slots, missing explicit neutral Bus attachment, and explicit grounded-neutral node plus declared electrode/earth-return impedances.
- Regression source uses `TopologyEndpointReference.bus_reference` to assert canonical attachment identity and leaves magnetic coupling separate from galvanic continuity.
- Tests were not executed. Keep transformer physical topology acceptance open pending later test and solver verification.


### SLD-30 / TRANSFORMER-MULTIPORT-GRAPH-BINDING-01 — 2026-12-17
- Extracted and applied `_validate_transformer_multiport_terminal_binding` at the typed `PhaseDomainShortCircuitCase` boundary. Each matrix label must agree with its graph node conductor role; HV/LV groups must each contain A/B/C, may contain N only as an explicit graph port, and must map to distinct Core terminal roles.
- Prevents direct typed-case callers from bypassing the stricter `ShortCircuitPreparation` model-to-multiport producer with label-only or incomplete winding inventories. No transformer HV/LV galvanic continuity is introduced; graph continuity guard remains authoritative.
- Added source-only regression coverage. Tests were not executed. Keep transformer multiport numerical acceptance open pending later test and solver verification.


### DRAFT-CORE-04 — DraftNetwork endpoint dependency ordering (2026-12-17)
- Integrated the focused correction from Madhuri PR #1831: prepare all equipment commands, derive draft endpoint-owner dependencies from canonical Core endpoint mappings, and execute a deterministic topological order. Independent items retain draft-ID ordering; cycles fail closed before transaction mutation.
- Strengthened Line/Cable branch-replacement regression with committed Bus-owner assertions. Source-only integration; no tests, imports, runtime, CI or GUI checks executed. SLD commit/undo/redo/save-reopen acceptance remains open.


### SLD-31 / TRANSFORMER-NEUTRAL-EARTH-PATH-BOUNDARY-01 — 2026-12-17
- Hardened the public typed `PhaseDomainShortCircuitCase` transformer multiport binding: every declared HV/LV N port must be connected by an active explicit `GROUND_ELECTRODE` edge to a local `EARTH_NODE`, and that electrode node must reach an explicit `EARTH_REFERENCE` through active `EARTH_RETURN` edges. Missing/inactive electrode edges, isolated local earth nodes and absent/inactive return paths fail closed. No neutral or earth path is inferred and no transformer HV/LV galvanic continuity is introduced.
- Added source-only regressions for valid explicit grounding, missing electrode, missing return path and inactive grounding edges. Tests/imports/CI/runtime/numerical/GUI checks were not executed.


### SLD-32 / TRANSFORMER-EARTH-RETURN-PROVENANCE-01 — 2026-12-17
- Reconciled automatic Transformer multiport preparation with the direct typed-case neutral boundary. Neutral electrodes must be uniquely transformer-owned (`source_reference == transformer.id`); earth-return traversal now follows only active `EARTH_RETURN` edges carrying the exact `TRANSFORMER-EARTH-RETURN:{transformer_id}:{winding}` provenance. Generic bonds/continuity and another equipment/winding's earth-return edges cannot complete the path.
- Preserved construction-declared electrode and earth-return impedance equality checks in the Core-to-solver preparation path. Added direct boundary source regressions for unrelated electrode ownership and cross-winding return provenance.
- Tests/imports/CI/runtime/numerical/GUI checks were not executed; transformer numerical acceptance remains open.

### SLD-33 / TRANSFORMER-NEUTRAL-EARTH-RETURN-CURRENT-RECONCILIATION-01 — 2026-12-17
- Confirmed the explicit GROUND_ELECTRODE and EARTH_RETURN connection impedances are stamped by the canonical phase-domain admittance assembler from graph connection records; the transformer multiport terminal admittance is stamped separately. No second grounding/return impedance stamp was added.
- Added solver reconciliation for every transformer neutral: the multiport neutral terminal current must balance the transformer-owned electrode current, and each segment on the exact winding-provenance EARTH_RETURN path must carry the same signed series current to EARTH_REFERENCE.
- The path is fail-closed for missing/unresolved/ideal segments, cycles, branching, and current mismatch. Existing nodal KCL remains authoritative at each solved earth node; the local earth-node KCL includes the electrode and return segment currents.
- Added source-only regressions for a multi-segment equal-current return, segment-current mismatch, and branched path rejection. Multiple neutral windings are reconciled independently by transformer/winding provenance.
- Tests/imports/CI/runtime/numerical/GUI checks were not executed. Transformer numerical acceptance remains open.

### SLD-34 / TRANSFORMER-MULTI-NEUTRAL-EARTH-NETWORK-ISOLATION-01 — 2026-12-17
- Hardened typed transformer multiport validation so every declared neutral winding has its own distinct local EARTH_NODE; one winding cannot reuse another winding's local earth node.
- Each neutral's transformer/winding-owned EARTH_RETURN network is checked for foreign-provenance segments touching its reachable network. Cross-connected return networks cannot satisfy independent winding grounding requirements.
- Extended solver current reconciliation to reject foreign-provenance EARTH_RETURN segments attached anywhere along the winding's owned series path, in addition to existing path continuity/current equality checks.
- Added source-only regressions for valid independent dual-neutral networks, shared local earth-node rejection, cross-connected winding-return rejection, and foreign segments attached at an intermediate or local earth node.
- Tests/imports/CI/runtime/numerical/GUI checks were not executed. Electrical numerical acceptance remains open.


### SLD-43 — Connection editing and explicit deletion (2026-12-18)
- Committed and draft Simple Wire reconnect already use exact canonical terminal/Bus snaps, project/document/activation snapshot checks and Application-owned endpoint replacement; opposite endpoint and authored route are preserved.
- Fixed the node-removal cascade defect: SLD-only node deletion now requires every attached engineer-owned connection to be explicitly removed in the same Application batch. The controller composes those children; bootstrap preflight rejects omitted dependencies; Core-backed wires remain owned by Core/Application deletion.
- Added source-only fail-closed and dependency-closure regressions. No tests or runtime checks executed.

### SLD-44 — Persistence dirty-baseline and identity round trip (2026-12-18)
- Project persistence already serializes Core Network and SLD presentation separately, preserving node/equipment references, terminal endpoint identities, symbol transforms, route mode/ownership/bends, layers and document collection state.
- Corrected transient local-view dirty-state carryover on document replacement and project load without clearing persistent SLDDocument.modified state.
- Added source-only repeated package round-trip coverage for endpoint identity and route geometry. Runtime save/reopen acceptance remains pending.

### SLD-45 — Four-region workbench integration gate (2026-12-18)
- Production SLD composition now validates that Tool Shelf, Explorer, Canvas, Inspector and Diagnostics are all populated before activation.
- Added editor-layout regression source for the populated region contract. Existing canonical tool router, CanvasComposition, Application-backed Inspector and Messages diagnostic navigation are retained.
- Visual GUI acceptance, project/revision/save chrome and command/equipment search remain pending.


### SLD-43 follow-up — endpoint replacement and rollback coverage (2026-12-18)
- Added source/target committed reconnect regressions. The route and opposite endpoint must remain unchanged while Core and SLD endpoint identities move together; undo/redo must restore the exact same presentation connection and route.
- Added an injected SLD companion reconciliation failure regression requiring atomic Core rollback and zero undo/redo history.
- Existing SelectTool source covers exact terminal/Bus snapping and fail-closed ambiguous hits. No tests executed.


### SLD-42 follow-up — pairwise topology journeys and insertion route positions (2026-12-18)
- Added source-only Application/Core/SLD journeys for Bus–Breaker–Bus, Bus–Disconnector–Bus and Bus–Transformer–Bus. Each uses the canonical series insertion command, checks two replacement Simple Wires and terminal ownership, verifies the corresponding SLD equipment node/connection companions, and covers undo/redo.
- Added source-only Bus–Line–Bus and Bus–Cable–Bus branch replacement journeys, including canonical Core branch endpoints, SLD branch node and FROM/TO lead identities, branch audit and undo/redo.
- Added first, middle and last segment selection/split coverage for a three-segment route; unselected route prefix and suffix are asserted preserved.
- Tests remain unexecuted. No imports, CI/workflows, runtime, GUI or numerical checks performed.


### SLD-42 engineering constraint — explicit Bus attachment conductor inventory
- Bus–Breaker–Bus and Bus–Disconnector–Bus insertion cannot infer three-phase construction from Bus IDs or Simple Wire connectivity. The Application insertion service already fails closed unless both endpoint Bus attachments resolve to the same explicit A/B/C/N conductor-role set.
- The new switching insertion journey fixtures register explicit A/B/C PhaseDomainConductorNode records at both Bus attachment identities before insertion. This preserves the V2 rule that Core physical conductor construction is explicit and avoids inventing phase paths.
- The source journeys exercise first, middle and last route segments for Breaker, Disconnector and Transformer. No tests were executed.


### SLD-42 production correction — phase-domain Bus attachment identity reconciliation
- The phase-domain builder now seeds its Bus attachment index from explicit `BUS_CONDUCTOR` nodes and reuses those nodes when deriving Line/Cable and switching-device conductor paths. It validates exact Bus ID, attachment ID and role; duplicate claims fail closed.
- Added source-only graph-builder tests for reuse and ambiguous duplicate inventory. This closes the duplicate-vertex risk when explicit Bus phase inventory supports switching insertion. Verification remains deferred.


### SLD-43 follow-up — end-to-end reconnect persistence and typed deletion
- Added source coverage for committed wire reconnect followed by project save, close and reopen. Assertions cover the replaced endpoint, untouched endpoint, persistent SLD connection identity, route bends/mode/ownership and clean restored project state.
- Corrected Application selection-batch revision tracking and SLD reconciliation to include all typed equipment delete commands, not only Bus/Transformer/Breaker. Line/Cable retain branch-specific connection cleanup.
- Added a parameterized source regression over the full equipment deletion capability registry. Test execution and interactive GUI acceptance remain pending.


### SLD-43 follow-up — complete connected deletion and reconnect persistence
- `bootstrap.execute_selection_delete_batch` now accepts all registered `model.delete_*` commands, verifies each command matches the actual Core element type, includes every selected equipment identity in incident-wire dependency closure, and orders connection removal before equipment removal.
- `Application` and `RevisionService` now distinguish any Core equipment deletion from a conductive topology change. Project history/model revision, topology revision, validation invalidation, and semantic Network/Topology events use the appropriate boundary.
- SLD reconciliation removes/orphans the deleted equipment companion for every typed delete. Line/Cable keep their dedicated branch lead reconciliation.
- Added source regression matrix for all equipment delete capabilities and an actual connected-Bus delete/undo/redo Application journey. Added reconnect → save → close → reopen route/identity regression. Tests not executed; live Qt interaction remains open.


### SLD Workbench cross-region interaction source coverage
- Project Explorer and Inspector now have a shared-selection Qt regression covering tree selection → SelectionManager → Application read model → Inspector, plus reverse selection projection back into the tree.
- Existing source regressions cover Tool Shelf search and canonical action routing, CanvasComposition shared scene/controller/selection/snap services, and Inspector read-model/command apply behavior.
- Source only; no tests/imports/CI/runtime/GUI checks executed. Pointer interaction, visual layout and end-to-end GUI acceptance remain open.


### SLD-43 follow-up — instrumentation and protection deletion lifecycle
- CT/PT/CVT deletion through the SLD selection batch now advances instrumentation freshness and transactionally recomposes Protection runtime from the active MeasurementChannel collection. Relay deletion advances protection-equipment freshness and follows the same runtime recomposition boundary.
- If runtime composition fails against the post-delete network, the outer deletion transaction rolls back rather than leaving stale protection state. Undo/redo recognizes child equipment deletions and rebuilds runtime against the restored/reapplied network.
- Core model revision, topology revision, instrumentation revision and protection-equipment revision remain distinct. Source regressions authored, not executed.

### SLD-14/15 — stacked CT conductor identity and insertion (2026-12-23)
- Reconciled against current #1696 head `d22cade3210356015938b5bf32ca52070f0bae7e` after preserving the five intervening upstream commits.
- Core phase-domain projection now represents each in-service CT P1/P2 as explicit equipment-terminal nodes and one intermediate conductor node with exactly two continuity incidences. Simple Wire segments and role-specific Junction conductor nodes are projected from explicit physical conductor inventories; PT/CVT shunt primary terminals remain distinct and are not joined galvanically.
- Application stacked insertion is bounded to a newly created CT inserted at an existing CT P1/P2 endpoint. The old Bus attachment is disconnected through the canonical command/transaction path; the replacement Simple Wire joins old and new CT terminal identities without collapsing both sides onto a Bus. PT/CVT primary and CT secondary endpoints remain rejected. Existing ordinary equipment-terminal insertion is preserved.
- Added source regressions for a three-CT chain, insertion endpoint validation, Simple Wire/Junction projection, PT/CVT shunt separation and the solver-equivalent safety gate. Tests were not executed.
- **PARTIAL / NOT ACCEPTED:** first/middle/last interactive insertion, reverse endpoint permutations, persisted SLD-42 lineage/order through repeated 3+ insertion, rollback/undo/redo, deletion and save/reopen remain outstanding. Solver use remains blocked until explicit commissioned CT/PT/CVT equivalents are implemented.


### SLD-15 — deterministic multi-instrument insertion lineage (2026-12-23)
- Refactored the existing SLD-42 lineage validation/advancement into `SLDService._resolve_insertion_lineage`; the persisted property contract is unchanged (`insertion_root_connection_id`, ordered `insertion_lineage`, `insertion_depth`, immediate `insertion_parent_connection_id`).
- Added source regressions for deterministic three-stage lineage advancement and fail-closed duplicate/mismatched ancestry, root, depth and parent metadata.
- Source only; tests were not executed. Actual repeated 3+ instrument Core/SLD insertion, rollback/undo/redo and save/reopen remain unaccepted.


### SLD-14/15 — three-CT stacked insertion journey (2026-12-23)
- Added source-level Application acceptance coverage for a three-CT series chain, including a CT terminal selected at the second connection endpoint and a CT-to-CT segment with both ends instrument-owned.
- Added expected insertion provenance for CT-1/CT-2/CT-3 nodes and all final replacement wires; added three-step undo/redo checks.
- Not closed: save/reopen identity, full P1/P2 × endpoint-orientation matrix, and failure-injection coverage across every child command. No tests executed.


### SLD-14/15 — save/reopen identity coverage (2026-12-23)
- Three-CT series insertion acceptance now includes Application save and reopen using the canonical ProjectPersistenceService.
- Added post-reload assertions for project/equipment identity, active replacement wires, SLD projection identities, and CT/wire insertion lineage provenance.
- Not closed: full P1/P2 endpoint-orientation matrix, exhaustive child-command failure injection, and execution of acceptance checks (not run under source-only instruction).


### SLD-14/15 — CT endpoint-orientation preflight matrix (2026-12-23)
- Added a four-case source regression for existing CT P1/P2 targets at either selected Simple Wire endpoint position.
- Scope is deliberately limited to exact CT target resolution. It is not end-to-end proof that all four combinations complete insertion, preserve terminal binding, and round-trip through SLD/Core.
- Exhaustive child-command failure injection and full transaction rollback verification remain open. No tests executed.


### SLD-14/15 — Core child-command rollback matrix (2026-12-24)
- Added six Application-level failure-injection cases spanning CT creation, both primary-terminal attachments, original connection removal, and both replacement-wire creations.
- Each case asserts transaction rollback restores the original Core and SLD connection identities, removes the inserted CT and replacement connections, leaves no undo/redo entry, and retains valid Core topology.
- Source-authored only; no tests executed. This does not yet cover failures thrown after partial mutation inside an individual child handler or every SLD projection mutation boundary.


### SLD-14/15 — partial SLD projection-construction rollback (2026-12-24)
- Parameterized the Application-level insertion rollback regression to fail after the SLD inserted-node creation, first replacement-wire creation, and second replacement-wire creation have already mutated the model.
- Assertions verify the original SLD connection snapshot is restored and no inserted node or replacement presentation wires remain, alongside Core rollback and empty command history.
- Source-authored only; no tests executed. Remaining: exact document dirty-marker restoration, compensation-failure behavior, exhaustive Core/SLD failure boundary coverage, and end-to-end orientation journeys.

Added an assertion that each injected partial SLD creation failure restores the document's original dirty/clean marker.


### SLD-14/15 — compensation failure and fail-closed application state (2026-12-24)
- Added an Application-level regression that injects a projection-construction failure and then a second failure while removing a partially created SLD replacement wire during compensation.
- Asserts transaction rollback failure is surfaced, CommandManager becomes DEGRADED, Application reports read-only and recovery-required, no history entry is created, and later commands are blocked before mutation.
- Recovery limitation is explicit: no unsaved recovery-artifact writer is configured on this composition. The in-memory failure record is diagnostic only; recovery must use the last canonical saved project package through the existing replacement-Application recovery flow. Unsaved edits are not replayed.
- Source-only; tests and recovery UI workflow have not been executed/accepted.


### SLD-14/15 — 2026-12-27 source contract boundary reconciliation
- **SLD-14 source contract present:** the phase-domain graph materializes each CT's P1/P2 terminal nodes, a deterministic intermediate series-conductor node/conductor identity, and two stable terminal-specific CONTINUITY incidences. Graph validation enforces exactly two active incidences with consistent conductor roles. Three-CT ordered-incidence source coverage exists.
- **SLD-14 acceptance deferred:** graph identity stability across topology rebuild and persisted project lifecycle has not been executed/accepted. `InstrumentPrimaryPath` remains an unordered attachment-component summary by design; it must not be mistaken for an ordered conductor path.
- **SLD-15 source contract partial:** SLD presentation lineage validates root, unique ordered connection ancestry, depth and immediate parent, and propagates those properties to inserted nodes and replacement wires. Three-CT undo/redo and save/reopen source assertions exist.
- **SLD-15 unresolved:** insertion ancestry is not the physical electrical order of CTs on a feeder. Opposite-side insertion, reversed endpoints and multi-branch topology require a directed Core/topology-derived feeder traversal with explicit CT terminal incidence and deterministic branch/cycle handling.
- No source code duplicated or changed in this reconciliation. Tests were not executed.

### SLD-15 — root-anchored physical CT feeder sequence (2026-12-27)
- Added CTFeederStep and CTFeederSequence Core records and TopologySnapshot.resolve_ct_feeder_sequence(root_endpoint).
- The resolver traverses exact canonical InstrumentPrimaryPath attachment components from an explicit topology endpoint anchor. Each ordered step retains the CT equipment ID, entry/exit P1/P2 roles, and both endpoint-component identities; the sequence retains project, activation-generation and topology-revision provenance.
- Direction is never inferred from P1/P2 naming or chronological insertion ancestry. Missing or multiply matched root anchors, multi-CT branching at a shared component, and cycles/repeated CTs are rejected.
- Exported the new records through the core.network package boundary. No alternate graph store or SLD graphics dependency was introduced.
- Remaining: Application/SLD root-anchor authoring and use, persistence/reconciliation across insertions and history, regression source coverage and live engineer-journey acceptance.
- Verification: exact source fetch-back only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks.
- Added `Application.resolve_ct_feeder_sequence(root_endpoint)` as the SLD-facing read boundary. It checks active-project scope, topology freshness and snapshot provenance before delegating to Core; no UI graph traversal or inferred direction is introduced.

### SLD-15 — explicit feeder-root authoring and persistence (2026-12-27)
- Added `SetSLDCTFeederRootCommand` (`sld.set_ct_feeder_root`) with canonical topology-endpoint mapping validation and feeder-specific identity.
- Added the SLDService transactional handler. It stores the authored root in `ct_feeder_roots` document metadata and registers an identity-checked inverse, so the change participates in Application history and rollback rather than mutating the document directly from UI code.
- Exported the command and added `SLDController.set_ct_feeder_root`, `ct_feeder_root`, and `resolve_ct_feeder_sequence`. The controller persists/reads the explicit root and delegates electrical validation/order to Application/Core.
- This metadata records an explicit engineer-selected root only; it does not become a second electrical graph or assert P1 is upstream. Core validates the anchor against the active topology when resolving the sequence.
- Remaining: bind actual SLD terminal/Bus selection to the controller method, operator feedback, save/reopen and undo/redo regression coverage, stale-root handling and live CT engineer journeys.
- Verification: source fetch-back only; no tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks.


### SLD-15 — SelectTool feeder-root endpoint picking (2026-12-27)
- Added a feeder-specific, one-click root-picking mode to the canonical SelectTool. The mode is scoped to the active SLD document and reserves the next click.
- Reuses existing CanvasHitTarget and exact snap-system resolution for committed equipment terminals and Bus attachments. Converts the resulting canonical EndpointReference to TopologyEndpointReference; draft endpoints, ambiguous hits and presentation-only targets are rejected.
- Successful selection calls SLDController.set_ct_feeder_root(), preserving Application command/history ownership. Added clear operation, Escape cancellation, document-change cancellation and status feedback.
- Still open: Inspector/feeder-management entry point to choose the feeder and arm/clear this mode; ordered sequence presentation; test source and execution; undo/redo and save/reopen acceptance; complete CT insertion journeys.
- Verification: exact source fetch-back only. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks.


### SLD-15 — Inspector feeder-root workflow and sequence review (2026-12-27)
- The Properties Inspector now receives the already-composed Canvas ToolManager through CanvasComposition; it does not instantiate or own a second tool runtime.
- Added editable feeder ID, explicit root display, Pick Root on SLD, Clear Root and Resolve CT Order controls. The order display is sourced from SLDController/Application/Core and shows CT IDs, entry/exit P1/P2 roles and topology revision.
- SelectTool now routes persistence through UI Controller.get_sld_controller(), correcting the controller ownership boundary. Root picking accepts only exact committed equipment-terminal hits or committed Bus hits, resolved through exact snap methods; equipment bodies, drafts and presentation-only objects are rejected.
- Still open: stale-root remediation after topology changes, regression source/execution, undo/redo and save/reopen acceptance, and CT first/middle/last insertion journey completion.
- Verification: source fetch-back only. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks.


### SLD-13 — CT insertion journey coverage reconciliation (2026-12-27)
- Existing source coverage includes a three-CT stacked insertion lifecycle: successive replacement-lead insertion, Core and SLD wire identity preservation, insertion ancestry, three-step undo/redo and project save/reopen.
- Separate route-geometry source coverage parameterizes first/middle/last route segments and verifies unselected route prefix/suffix preservation.
- These are complementary but not yet one integrated feeder journey. The three-CT lifecycle source does not assert root-anchored CTFeederSequence order after each insertion, and the route-geometry matrix does not exercise CT polarity/topology/undo/save together.
- SLD-13 remains open until the combined root-assigned first/middle/last journey, endpoint-orientation/polarity matrix, route continuity and live rendered acceptance are covered. No tests edited or executed.


### SLD — committed insertion topology revision integrity (2026-12-29)
- SLD insertion reconciliation requires an explicit non-negative Core topology revision; absence is rejected rather than silently represented as revision zero.
- Application supplies the post-mutation Core Network topology revision through a fail-closed accessor for both replacement connection bindings.
- Remaining: define equipment binding-generation/incarnation semantics; verify each connection binding against live Core identity/endpoints/revision; complete pair-removal and branch-replacement compensation; audit all mutation, snapshot, undo and redo paths.
- Verification: source fetch-back only. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks. Engineering acceptance remains pending.


### SLD — equipment identity lifecycle contract (2026-12-29)

- Verified `ElectricalObject` logical identity is type + visible ID; `NetworkRegistry` enforces a single live registration and exact-object removal; runtime network membership token is not durable.
- Command undo executes captured inverse operations; redo re-executes the immutable command. Core persistence DTO currently carries type, visible ID, state and terminal references, but no durable equipment-incarnation token. SLD v5 `SLDCoreEquipmentBinding` carries `equipment_id` and `binding_revision` only.
- Freeze separate identities: logical equipment ID; immutable equipment-incarnation identity retained by the creation command across undo/redo and persisted/restored by Core DTOs; SLD binding generation owned by the SLD binding lifecycle and independent of project model revision.
- Deletion invalidates active binding; undo restores original object/incarnation and binding snapshot; redo replays same creation identity. Legacy records without incarnation evidence remain legacy-unqualified until controlled recommission/rebind. Never infer incarnation from visible ID or runtime network token.
- Design-only closeout: no source/schema change. Next: inventory all equipment creation command/service paths and SLD v5 persistence/migration before implementation. Source-only verification; engineering acceptance pending.

### SLD — A3.12 creation and persistence migration inventory (2026-12-29)

- Creation routes are distributed across the central model command handler and multiple command/service families: network, generation/load, rotating/renewable, switching, measurement and battery/capacitor equipment. The immutable original Command is re-executed on redo, enabling a stable command-carried incarnation token, subject to complete propagation through all creation routes.
- Core `ModelDTO` has no incarnation field; Core serialization schema is 1. Runtime `_gridforge_network_token` is deliberately excluded from persisted state and cannot serve as the durable identity.
- Internal typed SLDNode v5 representation carries `core_binding`; canonical persisted SLD schema remains 4, whose validator requires `equipment_id` and does not allow `core_binding`. This mismatch blocks safe implementation of persisted incarnation binding until the SLD persistence schema/migration path is coordinated with Core DTO migration.
- Project schema migrations and SLD schema migrations are independent versioned pipelines. Keep their version ownership separate.
- No implementation changes. Next: complete direct Core construction and service-constructor inventory; trace SLDDocument serializer/deserializer and binding reconciliation. Source-only audit; engineering acceptance pending.

### SLD — A3.13 direct construction and persistence route audit (2026-12-29)

- Active `.gridforge` SLD persistence uses `ProjectWorkspaceAdapter` collection serializer/deserializer calling `SLDDocument.to_dict()` and `SLDDocument.from_dict()`. These use SLD v4; typed v5 methods are not wired into this route.
- v4 `SLDNode.to_dict()` persists legacy `equipment_id` and omits `authoring`/`core_binding`; `from_dict()` restores only v4 fields after canonical schema-4 validation. Typed v5 bindings therefore do not round-trip through active project persistence.
- Core `deserialize_network()` is a separate reconstruction path using `object.__new__`, DTO state/terminal restoration and Network registration. Core DTO persists no incarnation token and excludes runtime `_gridforge_network_token`.
- Application equipment creation passes from command handlers through ModelService/domain services that instantiate and register concrete Core objects. Lower-level direct construction/network registration also exists for engineering/bootstrap contexts and requires classification.
- Important correction: original immutable command replay is supported, but existing create-command payloads do not currently contain an equipment incarnation token. `command_id` is not equipment identity.
- Coordinated Core + SLD schema/persistence + command/service + reconciliation changes are required. No source changes. Next: enumerate all direct construction/import/bootstrap and typed binding creation/reconciliation paths. Source-only audit; engineering acceptance pending.

### SLD — A3.14 final ownership and reconciliation audit (2026-12-29)

- Normal Core equipment creation converges on Application command handlers and domain services, which construct and register Core equipment. Current create commands carry command identity but no durable equipment-incarnation token. deserialize_network() is the separate Core restoration/import path; it reconstructs objects from DTOs and registers them.
- Active SLD persistence/restoration remains the ProjectWorkspaceAdapter v4 collection serializer/deserializer. Typed v5 SLD node bindings are not currently persisted through this active path.
- SLDCoreEquipmentBinding is caller-supplied and validated against logical equipment ID; no authoritative incarnation check or SLD binding-generation allocator is established. Application _coordinate_pre_commit orchestrates transactional reconciliation; SLDService mutates the one canonical SLD model and records inverses. Current element update/delete lookup remains logical-ID based.
- Freeze ownership: Core ElectricalObject owns immutable durable incarnation identity; immutable create command carries one stable token across redo; Core DTO/network serialization persists/restores it; NetworkRegistry owns membership only; SLDService owns binding lifecycle generation; Application pre-commit owns cross-layer transaction orchestration; SLDModel/SLDConnection remain the only node/connection/route owners.
- Required lifecycle: create binds logical ID + incarnation; update requires same incarnation; delete invalidates; undo restores original object/incarnation and SLD snapshot; redo reuses original creation token; restore loads Core before SLD and then reconciles bindings. Legacy records lacking incarnation proof remain unqualified pending explicit recommission/rebind.
- Implementation must be coordinated across all create-command families, handlers/services, Core model/DTO/network schema, canonical SLD schema validator/migrations, active workspace persistence adapter, and all SLD mutation/insertion/deletion/branch/undo/redo paths. No source/schema implementation in this audit. Source-only; engineering acceptance pending.


### SLD — A3.15.5 Core creation-family and direct-construction matrix (2026-12-29)

- Complete Core model inventory identifies ElectricalObject equipment families: Bus, Grid, Generator, SynchronousMachine, Load, Motor, Shunt, Capacitor, Reactor, Solar, Battery, Branch/Line, Cable, Transformer, Switch, Breaker, Disconnector, Fuse, CT, CVT, PT, RTD and Thermocouple. Terminal and engineering value objects are not equipment incarnation owners. Relay and TemperatureInstrument are separate domain models and need separate identity treatment.
- Creation commands and service implementations are distributed across model, battery, breaker, capacitor, motor, measurement, PT, reactor, solar and synchronous-machine families. ModelService is only a facade. Token propagation must cover each create command → handler → owning domain service → concrete constructor.
- BranchModelService replacement construction, Core DTO restoration, bootstrap/import, and direct lower-level construction require explicit route classification. Restoration preserves persisted incarnation; replacement must declare whether it preserves or creates an incarnation; trusted independent creation receives a new token.
- No source/schema implementation in this audit. Engineering acceptance pending; no tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks run.

### SLD — A3.16 implementation readiness and change-batch definition (2026-12-29)

- Current source confirms the identity/persistence gap remains: Core logical ID has no incarnation; Core DTO schema v1 has no incarnation; SLD binding has equipment_id + binding_revision only; active SLD v4 persistence omits typed binding; workspace adapter is not wired to v5.
- Seven batches frozen for planning: Core identity; create-command/factory/handler/service propagation; direct construction and replacement classification; Core DTO/network migration; SLD binding/reconciliation; canonical SLD schema and active adapter migration; lifecycle/rollback/undo-redo integration.
- Implementation remains blocked on exact legacy-unqualified v5 node representation, binding_revision field naming/semantics, exhaustive indirect creation factory propagation, and preserve/new/restore/legacy classification of direct constructors and replacements.
- No source/schema changes. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks. Engineering acceptance pending.

### SLD — A3.17 identity compatibility blockers resolved (2026-12-29)

- v5 legacy representation: v4 node equipment_id becomes a typed core_binding reference marked qualification="legacy_unqualified" with preserved logical ID and null incarnation/generation. It is not an active binding and cannot authorize Core reconciliation. Authoring-only/no-Core-reference nodes retain core_binding=null.
- Retain binding_revision name for compatibility; semantically it is SLD binding-lifecycle generation only. Qualified bindings require canonical incarnation UUID and non-negative generation; legacy-unqualified records have null generation.
- Freeze create-command owners across model, battery, breaker, capacitor, motor, measurement, PT, reactor, solar and synchronous-machine modules. B2 must exhaustively search indirect factories/call sites. Command identity remains separate from equipment incarnation; redo reuses the original command token.
- Direct construction defaults to trusted new incarnation; command path supplies command token; restore supplies persisted token; legacy import explicitly remains unqualified. Line/Cable conversion preserves incarnation because canonical branch ID and exact endpoint objects remain unchanged. Relay and TemperatureInstrument are separate identity decisions.
- No source/schema changes. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks. Engineering acceptance pending.

### SLD — A3.18 B1 Core equipment incarnation identity implemented (2026-12-29)

- Added immutable Core equipment incarnation identity to ElectricalObject. Default construction generates a canonical UUID; explicit `None` is legacy-unqualified; Ellipsis preserves the omitted/default distinction through subclass constructors; malformed/non-canonical UUIDs fail closed.
- Propagated the constructor argument through Bus, Grid, Generator, SynchronousMachine, Load, Motor, Shunt, Capacitor, Reactor, Solar, Battery, Branch/Cable/Transformer, Switch/Breaker/Disconnector/Fuse, CT/CVT/PT, RTD and Thermocouple. Logical ID equality/hash semantics are unchanged.
- Fetchback confirmed all modified source files and the constructor forwarding markers, including both RTD and Thermocouple paths. B2 command token ownership/propagation and B3–B7 remain open. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks. Engineering acceptance pending.

### SLD — A3.19 B2 command-owned equipment incarnation propagation (2026-12-29)

- Added automatic canonical UUID ownership to the immutable Command payload for all electrical equipment `model.create_*` commands except Relay, plus series-insertion and PT/CVT shunt-attachment commands. The token is separate from `command_id`, frozen with the command, and available through the command envelope. Replay of the same command retains its token.
- Forwarded the token through domain create services and Core constructors for Bus, Grid, Generator, Load, Shunt, Capacitor, Line, Transformer, Cable, Switch, Breaker, Disconnector, Fuse, Battery, Motor, CT, CVT, PT, Reactor, Solar and SynchronousMachine. ModelService forwards the Breaker token explicitly and other create calls via kwargs.
- ElectricalInsertionService now forwards the outer command token to nested create commands for series insertion and PT/CVT shunt attachment. PlaceBusCommand and CreationCommitIntent routes use the common command envelope. Compatibility re-export modules are not separate command owners. Relay and measurement-channel commands remain excluded.
- Fetchback confirmed command token injection, service parameters/forwarding and nested insertion preservation. B3–B7 remain open. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks. Engineering acceptance pending.

### SLD — A3.20 B3 direct construction and branch replacement (2026-12-29)

- BranchModelService Line↔Cable replacement now carries forward the original `equipment_incarnation_id`; canonical branch ID and endpoint object identity are retained. Undo restores the original object and redo replacement retains its incarnation.
- Trusted direct new construction uses base default UUID generation. Command-driven creation supplies its immutable command token. Historical import/restore must explicitly remain legacy-unqualified (`None`); DTO deserialization is a separate `object.__new__` path and will be wired in B4. Application bootstrap composition inspection found no direct Core equipment constructor owner.
- Branch replacement source fetched back and verified. B4 DTO/network restoration, B5 SLD binding, B6 active v5 adapter and B7 lifecycle/rollback remain. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks. Engineering acceptance pending.


### SLD — A3.21 B4 Core equipment-incarnation persistence (2026-12-29)
- Implemented explicit Core DTO persistence for `equipment_incarnation_id`, including canonical UUID validation and explicit null handling.
- Historical records without the field restore as legacy-unqualified. Restoration does not mint an identity and occurs before Network registration.
- The backing identity is excluded from generic mutable state serialization. Core serialization schema remains v1 with additive DTO compatibility.
- B5 SLD binding/reconciliation, B6 active SLD v5 persistence wiring, and B7 lifecycle/rollback remain open. Source-only fetchback; no runtime or test acceptance.


### SLD — A3.22 B5 binding qualification and update reconciliation (2026-12-29)
- Added explicit qualified/legacy-unqualified SLD Core binding semantics with incarnation UUID and nullable binding generation.
- New Core-backed projected nodes receive qualified bindings from authoritative transaction-visible Core objects. Update reconciliation checks exact logical ID and incarnation and preserves generation for same-incarnation updates.
- Older typed binding payloads are treated as legacy-unqualified and cannot authorize reconciliation.
- Remaining: delete-incarnation fencing, insertion/branch/replacement reconciliation audit, active v5 persistence wiring and undo/redo/rollback coverage. Source-only fetchback; engineering acceptance pending.


### 2026-12-29 — #2022 integration base reconciled before SLD continuation
- Rechecked root and contributor-repository open PR inventory: #2022 is the sole open PR; it remains Draft and is not merged into main. Contributor forks report no open PRs.
- Reconciled the five-commit main delta into the #2022 working branch with merge commit `1baf24c67e53043d8aa3928ef9149e502db2903e`, preserving the #2022 tree and both histories. Branch compare now reports 1277 commits ahead and zero behind main. The overlapping Drawing Manager and DWG README files retain the more complete #2022 versions (action-error scope invalidation and schema-4 extents/orientation/viewport-fit documentation); the other three paths are byte-identical.
- Related closed contribution PRs were dispositioned as already integrated, superseded or duplicate rather than merged wholesale. SLD identity lifecycle work remains on the same #2022 branch. Next implementation sequence remains B5.2 deletion-result identity handoff, then B5.3 branch replacement incarnation continuity. B5.2 is not closed until the aggregate child-result boundary is corrected.
- Source/history comparison only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks. Engineering acceptance remains pending.


### 2026-12-29 — B5.2 SLD equipment deletion incarnation fencing — SOURCE IMPLEMENTED, ACCEPTANCE OPEN
- Batch deletion retains each child ApplicationResult with command ID/type; Application validates complete child-result coverage and exact command ownership before any SLD deletion reconciliation.
- Standalone and batch model deletions pass the authoritative removed Core object. Logical equipment ID is checked against the result object; qualified SLD binding must match the same immutable incarnation UUID.
- Legacy-unqualified or missing bindings are preserved unresolved and are not mutated or removed. Qualified mismatch aborts the shared transaction. Orphaned nodes clear the active binding; undo snapshot restores the exact original binding.
- Standalone Line/Cable path no longer reconciles the equipment node twice. Source fetch-back confirmed all three changed source files.
- Remaining: B5.2 regression and undo/redo acceptance; B5.3 branch replacement continuity; active SLD v5 persistence and full engineer journeys. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks. Engineering acceptance remains pending.


### 2026-12-29 — B5.3 Line/Cable replacement incarnation continuity — SOURCE IMPLEMENTED, ACCEPTANCE OPEN
- Application supplies the authoritative replacement Core object to SLD reconciliation. Core conversion preserves equipment incarnation, branch ID and exact endpoint objects.
- SLD requires the exact qualified node binding and expected pre-conversion semantic kind. It updates the branch node kind and paired Core-mapped lead kinds without changing binding generation, route or endpoint identity. Missing/legacy binding, duplicate nodes, orphan/partial leads and stale kind fail closed.
- Undo restores semantic properties only after verifying exact node/lead object identities and expected current binding/state. New branch projection paths validate branch type and use authoritative Core identity for a fresh qualified binding.
- Source fetch-back confirmed Application, SLDService and BranchModelService. Undo/redo regression, active SLD v5 persistence and complete engineering journeys remain open. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/ODA/numerical checks. Engineering acceptance remains pending.


### 2026-12-29 — B6 active SLD v5 persistence — AUDIT COMPLETE, IMPLEMENTATION OPEN
- Active workspace persistence remains schema v4. Typed v5 serializers exist but are not active.
- V5 envelope lacks frozen revision counters; live SLD connection creation/projection paths omit explicit intent and/or typed references/binding; the v4 adapter does not yet produce legacy_unqualified node bindings; canonical and association validators remain v4-specific.
- Do not switch active persistence to v5 until all dependencies are reconciled. Preserve v4 read compatibility, legacy payload/quarantine, and project-package schema independence.
- Next: complete v5 envelope/revisions/quarantine, typed connection intent/binding propagation, v4→v5 adapter, v5 validators, then active ProjectPersistenceService/ProjectWorkspaceAdapter wiring. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks. Engineering acceptance remains pending.


### 2026-12-29 — B6.1 SLDController typed connection forwarding — SOURCE IMPLEMENTED
- Controller now forwards typed endpoint references, intent and Core connection binding, plus connection kind/ownership/projection metadata. It no longer discards typed fields present on the SLDConnection object.
- Missing typed fields are not synthesized; branch/Simple Wire projection and v4 migration remain open. Fetchback only; no tests or runtime checks. B6 acceptance remains OPEN.


### 2026-12-29 — B6.2 Core terminal identity conflict — DECISION REQUIRED
- SLD v5 requires terminal_id, but Core Terminal/EndpointReference identity is equipment ID + terminal_role and has no independent persisted terminal ID.
- No inferred or display-derived terminal IDs will be created. Recommended resolution is to align SLD v5 core_terminal references to equipment_id + semantic_role; alternative is a coordinated Core terminal-ID schema expansion. Await user approval before v5 endpoint implementation. B6 remains OPEN.

### 2026-12-29 — B6.3 Core terminal identity alignment — SOURCE IMPLEMENTED, ACCEPTANCE OPEN
- User approved alignment with Core's existing terminal identity: equipment ID + semantic role. No independent durable terminal ID will be introduced.
- SLD v5 `core_terminal` requires `node_id`, `equipment_id` and `semantic_role`; optional phase/conductor/terminal-block qualifiers are metadata only. `terminal_id` was removed from the strict typed reference contract and serializer.
- SLDService Simple Wire insertion/replacement projection no longer fabricates `equipment_id:role` as a terminal ID.
- Source fetch-back confirmed both changes. Core association validation, remaining typed intent/reference propagation, v4 migration and active v5 persistence remain open. No tests or runtime checks; engineering acceptance remains pending.

### 2026-12-29 — B6.4 typed v5 Core association validation — SOURCE IMPLEMENTED, ACCEPTANCE OPEN
- ValidationService now has a schema-v5 association path while retaining the v4 path. Qualified equipment bindings are checked against exact Core equipment ID and incarnation; legacy-unqualified bindings remain unresolved.
- `core_terminal` endpoints must match the SLD node's qualified Core binding and resolve to exactly one actual owned Core Terminal with the requested semantic role.
- Typed connection endpoint references are checked against connection node IDs and the typed Core connection binding endpoints for bound intents. Incomplete bound connections and active bindings on unbound intents are rejected.
- Remaining: verify the Core connectivity record and source revision, validate authoring/non-Core endpoint domains, complete v5 structural/envelope validation, v4 migration and active persistence wiring. No tests/runtime checks; engineering acceptance remains pending.

### 2026-12-29 — B6.5 bound Core connectivity record verification — SOURCE IMPLEMENTED, PROVENANCE LIMITATION OPEN
- Bound v5 association validation now resolves the live Core connectivity record by ID, checks record ID/type, rejects future source revisions and compares the ordered Core endpoint pair against typed SLD endpoint identities.
- Core ConnectivityStore has no per-record creation revision, so exact historical record identity cannot be proven if a connection ID is reused. Current validation checks the live record and revision upper bound only; stronger provenance requires an explicit Core invariant or durable per-record revision/incarnation evidence.
- Source fetch-back only. v5 activation and engineering acceptance remain open.

### 2026-12-29 — B6.6 authoring and Bus endpoint validation — SOURCE IMPLEMENTED, DOMAIN INTEGRATION OPEN
- Authoring terminal endpoints are validated against the SLD node's authoring terminal interface contract and are rejected once that node has a Core equipment binding.
- Bus attachment endpoints are validated through Core EndpointCompatibility and the authoritative Network.
- Control, measurement, instrumentation, protection and IEC 61850 endpoint types fail closed in the Core-only validator until their owning aggregate validators are connected. They are not coerced into Core terminal identity.
- Domain validator integration, full v5 structural envelope, v4 migration and active persistence remain open. No tests/runtime checks; acceptance pending.

### 2026-12-29 — B6.7 per-document revision ownership — DESIGN FROZEN, SOURCE IMPLEMENTED
- Revision authority remains Application/RevisionService; SLDService remains active-document scoped and transaction-bound; DocumentManager dirty state remains projection only.
- Initial audit finding (remediated by the implementation below): common SLD commands lacked target document identity and expected-revision fencing; post-handler validation was too late to prevent stale writes.
- Frozen: per-document monotonic document/engineering/presentation counters; every SLD command carries document_id + expected_document_revision; reject stale writes before handler mutation; advance once per successful outer transaction; undo/redo advance rather than rewind; activation rollback and v5 persistence carry revision state.
- Integrated source implementation now covers dispatch, outer commit, synchronous/asynchronous DraftNetwork commit, undo/redo and persistence. Verification/acceptance remains OPEN.


### 2026-12-29 — A3.8.1 SLD binding qualification and generation ownership — SOURCE IMPLEMENTED, ACCEPTANCE PENDING
- `SLDService.execute()` propagates Application command context into equipment-node creation.
- A qualified binding without a transaction-visible Core object must resolve against the Application Core Network; absent context or identity resolution fails closed.
- SLDService validates exact equipment incarnation and allocates a fresh monotonic binding generation for every newly created qualified binding. Caller-supplied generations are not reused.
- Legacy-unqualified records remain unqualified; no incarnation is inferred from equipment ID. Failed creation does not rewind the allocator.
- Source fetch-back only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks; engineering acceptance remains open.


### 2026-12-29 — A3.8.2 SLD binding lifecycle — SOURCE IMPLEMENTED, ACCEPTANCE PENDING
- Qualified `binding_revision` is now strictly positive; revision zero is rejected at the typed contract boundary.
- Qualified binding resolution fails closed when the Application Core Network cannot return the exact live object.
- Explicit legacy-unqualified bindings are not promoted by matching logical IDs or incidental Core evidence.
- Both Line/Cable creation and committed Simple Wire replacement pass transaction-visible Core objects to SLDService. Undo/rollback restores exact captured historical binding identity and does not rewind the allocator.
- Static source fetch-back only. Import/activation/persistence boundary audit and final lifecycle acceptance remain open. No tests or runtime checks.


### 2026-12-29 — A3.8.3 persistence/activation audit — BLOCKING DEFECT
- Active SLD schema remains v4; `SLDDocument.to_dict()` uses the v4 model serializer, and `SLDNode.to_dict()` omits typed `authoring`/`core_binding`. Equipment incarnation and binding generation are consequently not retained by the active save serializer.
- v5 serializers/deserializers are present but dormant; migration registry lacks 4-to-5 SLD migration. v5 connection records require explicit intent and typed endpoint references, so legacy connections must not be silently promoted to Core-bound topology.
- **Required correction:** implement the explicit v4-to-v5 migration and wire v5 validation/save/load atomically before claiming persistence integrity. Acceptance remains open. Static source inspection only; no tests or runtime checks.


### A3.8.4 — Detached v4-to-v5 migration helper added (2026-12-29)
- `migrate_sld_v4_to_v5()` now creates typed node/connection records while preserving legacy semantics conservatively.
- Legacy equipment IDs remain `legacy_unqualified`; no incarnation UUID or generation is synthesized.
- Legacy connection endpoint evidence is retained in intent provenance; any generated connection remains `incomplete` and has no Core binding.
- `validate_canonical_sld_v5()` checks v5 envelope and principal typed record structure.
- Active package schema and save/load remain v4. This is not yet integrated into the project persistence pipeline; closeout/acceptance remains blocked.


### A3.8.5 — Active SLD v5 persistence integration (2026-12-29)
- Active SLD schema advanced to v5 and v4-to-v5 migration registered.
- SLDDocument active save/load now uses typed v5 model contracts; v4 validation remains supported for migration compatibility.
- Legacy equipment IDs remain unqualified; connections without explicit intent remain incomplete and unbound with source endpoint provenance retained.
- Project persistence presentation normalization uses the active schema and schema-dispatched validation.
- No tests/imports/compilation/CI/startup/runtime/GUI/numerical checks were run. Save/reopen, project activation, and engineering acceptance remain open.


A3.8.5 validation refinement:
- Source-level v5 validator now checks layer registry integrity, node/connection layer membership, annotation block identity and fields, route geometry, and typed endpoint/node consistency.
- Legacy equipment terminal conversion requires exact equipment-ID match with its owning SLD node; ambiguous evidence is retained only in provenance.


### A3.8.6 — Project activation/document lifecycle
- Source trace confirms typed document objects are restored from v5 collection records, selected by persisted active_document_id, adopted into DocumentManager, and switched by reusing the registered document object.
- Save serializes each document's typed v5 state; SLDService binding does not rewrite saved binding generations.
- Corrected the null-active-ID/non-empty-collection inconsistency by selecting the first persisted document during canonical collection normalization.
- Multi-document save/reopen and binding-generation round-trip acceptance remain pending; no tests or runtime checks were run.


A3.8.6 allocator refinement:
- SLDService previously seeded its allocator from only the active document. Added complete registered-document observation so higher qualified binding revisions in inactive SLD documents are not overlooked after reopen.
- Workspace collection adoption, document switching, and active- and background-document replacement now seed the allocator before rebinding.
- Observation does not alter saved node binding revisions; runtime verification remains pending.


### A3.8.7 — SLD connection lifecycle integrity
- SLDConnection now rejects a Core binding without a bound intent, a bound intent without a Core binding, and a Core-bound connection without both typed endpoint references.
- Typed endpoint references must match the corresponding Core binding endpoints and the connection's SLD node identities.
- Canonical v5 persistence validation enforces the same contract before activation.
- Source audit covered structural mutation, route edits, series insertion, reconciliation compensation and undo/redo snapshots. No alternate route-geometry owner or Core-topology authority was introduced.
- Runtime lifecycle acceptance remains pending.


A3.8.7 refinement — preserve legacy endpoint evidence with explicit intent
- Found a serialization loss edge case: SLDConnection.to_v5_dict() preserved legacy source/target endpoint payloads only when intent was absent. A connection with an existing incomplete/ready/invalid intent and still-populated legacy endpoint fields omitted those fields from v5 output.
- Updated v5 serialization to merge any still-present legacy source/target endpoint payloads into intent provenance without replacing existing provenance values or changing intent state/validation. Typed endpoint references remain the canonical endpoint contract; legacy evidence remains non-authoritative and cannot promote Core topology.
- No tests/imports/compilation/CI/startup/runtime/GUI/numerical checks were run.


A3.8.8 — Core-to-SLD connection reconciliation audit
- Extended SLDService's non-mutating Core/SLD audit for Simple Wire and paired Line/Cable presentation links.
- Active Core-bound links now report missing typed SLDCoreConnectionBinding, mismatched Core record identity/type, typed endpoint-reference disagreement, and stale source_revision relative to the authoritative Network.topology_revision. Existing endpoint mapping checks still compare the persisted presentation endpoints with authoritative Core endpoints; branch pairing checks still resolve the authoritative Line/Cable object and its paired SLD links.
- No automatic repair or Core topology creation was added. Legacy core_connection_id properties are not promoted into typed bindings. Diagnostics are evidence for explicit reconciliation; SLD remains a projection and cannot authoritatively repair Core.
- Audit invocation from project activation is not yet source-proven; this remains an integration task. No tests/imports/compilation/CI/startup/runtime/GUI/numerical checks were run.


### A3.8.9 — Binding creation and activation integration audit (2026-12-29)
- Inspected typed Core connection binding and endpoint-reference contracts. They require exact record identity, source revision and typed endpoints, but do not establish commit provenance on their own.
- Confirmed NetworkState.topology_revision is incremented by topology invalidation and not by successful rebuild. It represents a network-wide topology generation. A mismatch is a conservative stale-snapshot signal, not an individual connection identity failure.
- No safe binding construction site was established in the inspected SLDService/application paths. Core object resolution, endpoint conversion, and commit/rollback ordering remain prerequisites; legacy core_connection_id is not sufficient.
- Project lifecycle provides a read-only post-network activation callback contract, and Application has an SLD activation diagnostics slot. Exact callback registration and publication flow remains to be traced before wiring the audit.
- No production code changed; no tests or runtime checks were run. Acceptance remains open.


### A3.8.10 — Simple Wire typed binding creation (2026-12-29)
- Core Simple Wire creation and SLD companion projection share one Application transaction. Both Core and SLD inverses are registered before commit; failed pre-commit rolls both back. Undo uses the committed inverse journal and redo re-executes the immutable create command.
- Application now resolves the exact transaction-visible Core connection, validates exact endpoint equality with the originating command, and supplies typed endpoint references, bound intent and Core binding for terminal-to-terminal Simple Wires. The source revision is captured from the post-Core-mutation Network topology generation.
- Bus-ended Simple Wires remain without typed Core bindings until a canonical source for the required Bus `terminal_point_id` is established. No attachment_id-to-terminal_point_id inference was introduced. Junction endpoints remain outside this SLD endpoint contract.
- Typed reconnect state and Line/Cable binding creation remain open. No tests or runtime checks were run; engineering acceptance remains pending.


### A3.8.11 — Simple Wire endpoint reconnection (2026-12-29)
- Reconnect now verifies the exact post-mutation Core record and both ordered endpoint mappings before SLD reconciliation.
- Terminal-to-terminal links receive a fresh complete typed endpoint pair, bound intent and Core binding at the current Network topology generation. Bus-ended links become explicitly incomplete and unbound until canonical Bus terminal-point identity is available.
- The selected SLD endpoint is changed without touching route geometry; the unaffected endpoint is checked against Core and left intact.
- The inverse restores the full legacy and typed state and guards against independent route or binding changes. Core and SLD inverses remain in one transaction.
- Topology-generation mismatch is now reported as `CORE_TOPOLOGY_GENERATION_DRIFT`, a network-wide provenance signal rather than an individual connection validity verdict.
- Source fetch-back only. Undo/redo, save/reopen and engineering acceptance remain pending. No tests/imports/compilation/CI/startup/runtime/GUI/numerical checks; no PRs merged.


### A3.8.12 — Line/Cable typed lead binding (2026-12-29)
- Confirmed the Core model owns one Line/Cable branch object with canonical FROM and TO terminals. The SLD projection remains one branch node and two persistent lead connections.
- Application verifies exact Core branch identity, terminal ownership/roles and attached endpoint object identity before creating the SLD projection.
- Each lead is independently bound to the same Core branch record using its own ordered typed endpoint references. External terminal references and branch FROM/TO references use the canonical Core terminal roles.
- Bus-ended leads remain explicitly incomplete/unbound until the canonical Bus terminal-point identity is available. The opposite lead may still receive a valid binding. The audit now distinguishes intentional incomplete lead state from a missing binding and checks bound intent consistency.
- No new Core topology records are created for the SLD leads. Existing route geometry and paired-link identities remain the sole SLD route representation.
- Source fetch-back only. Undo/redo, project activation audit, save/reopen and engineering acceptance remain pending. No tests/imports/compilation/CI/startup/runtime/GUI/numerical checks; no PRs merged.


### 2026-12-29 — A3.8.13 Line/Cable typed bindings during committed Simple Wire replacement — SOURCE IMPLEMENTED, ACCEPTANCE OPEN
- Application replacement reconciliation now validates the exact transaction-visible Core branch object, canonical FROM/TO terminal ownership and roles, and the ordered endpoint snapshots returned by the replacement command.
- The replacement uses the command's authoritative endpoint mappings to resolve the external SLD endpoints; it does not infer endpoint identity from the removed Simple Wire's legacy properties.
- Each replacement lead receives its own typed binding to the same Core Line/Cable record: FROM lead = external source to branch FROM; TO lead = branch TO to external target. Each lead receives a matching bound intent when its external terminal identity is authoritative.
- Bus-ended leads remain explicitly incomplete and unbound, with no fabricated Bus terminal-point identity. The other terminal-ended lead may still be bound independently.
- The original route split, paired lead identities, branch node identity, layer and route ownership remain unchanged. All SLD changes remain inside the existing Core replacement transaction and its inverse journal.
- Source fetch-back only. Undo/redo, activation audit, save/reopen and engineering acceptance remain pending. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks; no PRs merged.


### 2026-12-29 — A3.8.14 Line/Cable endpoint reconnection typed projection — SOURCE IMPLEMENTED, ACCEPTANCE OPEN
- Application pre-commit now handles both single-terminal reconnection on a Line/Cable FROM or TO terminal and atomic paired endpoint replacement. It validates the transaction-visible Core branch, canonical terminal roles, resolved target objects and exact command/result endpoint mappings.
- Each changed branch end updates only its corresponding persistent SLD lead: FROM changes the external source of the FROM lead; TO changes the external target of the TO lead. The opposite lead is untouched for single-end reconnection; paired replacement updates both leads in the same transaction.
- Each updated lead receives its ordered typed endpoint references, intent and Core binding when the external endpoint is a terminal. Bus-ended leads remain explicitly incomplete/unbound until the canonical Bus terminal-point identity contract is available.
- Route geometry, route ownership, paired lead identities and branch-node identity are preserved. Per-lead inverse snapshots restore endpoint descriptors, typed refs, intent and Core binding while guarding against independent route/state changes.
- Source fetch-back only. Undo/redo, activation audit, save/reopen and engineering acceptance remain pending. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks; no PRs merged.


A3.8.14 source integration note: Application now publishes SLDPresentationChanged alongside TopologyChanged and NetworkChanged for Line/Cable terminal reconnection and paired branch endpoint replacement, carrying the presentation operation and atomicity metadata. Runtime event delivery remains unverified.


### A3.19/A3.20 — Legacy SLD equipment binding recommission (2026-12-29)
- [x] Preserve typed `core_binding` on schema-4 SLD node serialization/deserialization and carry existing binding evidence through schema-4-to-v5 migration without manufacturing an incarnation UUID.
- [x] Preserve node authoring and binding payloads when the SLD controller adds a node through the Application command boundary.
- [x] Add immutable engineer-confirmed recommission command and SLDService dispatch.
- [x] Recheck exact selected node, retained logical equipment ID, legacy binding snapshot, live Core incarnation UUID and explicit equipment-type agreement before qualification.
- [x] Persist a monotonic binding-generation high-water mark in SLD document metadata; guarded inverse refuses to overwrite later node/binding/evidence changes.
- [x] Add Application-owned detached identity preview and controller forwarding; UI receives no live Core object.
- [x] Add Properties Inspector confirmation with displayed logical ID/incarnation UUID/type, mandatory engineer note, explicit confirmation and post-dialog project/activation/document/selection/identity revalidation.
- [ ] Execute schema migration/save-reopen and undo/redo verification when authorized.
- [ ] Verify Inspector dialog behavior, cancellation, stale-scope refusal, error presentation and audit evidence in the running GUI.
- [ ] Complete engineer review and acceptance.
- **Status:** SOURCE IMPLEMENTED — NOT ACCEPTED. Source fetch-back/static inspection only. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks were run.
- **Contribution:** Madhuri fork branch `sh11/a3-20-reconcile-2026-12-29-r4`, based on canonical PR #2022 head `a22c01f337dd0200fa0c4aeba17d677018e4d253`. PR #2123 was merged upstream into canonical #2022 on 2026-12-29; this continuation did not perform the merge.

- [x] Include recommission in the existing locked-layer mutation preflight; locked SLD nodes cannot be identity-qualified through this command.


### A3.17 — Line/Cable incarnation constructor compatibility (2026-12-29)
- [x] Add and forward `equipment_incarnation_id` through `Line.__init__`.
- [x] Correct Cable's Branch constructor argument syntax and forward the incarnation field.
- [x] Preserve known identity across Line↔Cable replacement while retaining legacy-unqualified state through `getattr(..., None)`.
- [ ] Verify constructor and replacement behavior when authorized; no runtime or engineering acceptance claimed.
- Source delta selectively integrated from PR #2113; PR #2112 remains superseded.


### A3.18 — SLD Line/Cable stale-incarnation fence — integrated (2026-12-29)
- [x] Require a canonical expected equipment-incarnation UUID on immutable `ReplaceBranchModelCommand`.
- [x] Reject replacement when the live Line/Cable has no qualified incarnation or differs from the captured token.
- [x] Resolve the selected SLD branch node and complete canonical FROM/TO lead pair before deriving Core endpoints.
- [x] Preserve the current canonical typed binding field `incarnation_id`; do not import the superseded `equipment_incarnation_id` payload shape.
- [x] Audit branch projections for legacy-unqualified and mismatched incarnation bindings.
- [ ] Verify Line↔Cable replacement, same-ID recreation rejection, undo/redo and multi-document save/reopen when authorized.
- Source-only; acceptance pending.


### 2026-12-29 — SLD integration consolidation checkpoint
- [x] Integrate A3.19/A3.20 recommission and typed binding persistence via PR #2123 into #2022.
- [x] Integrate A3.17/A3.18 Line/Cable identity lifecycle and selected SH-11 SLD corrections via PR #2124 into #2022.
- [x] Preserve canonical `SLDCoreEquipmentBinding.incarnation_id`; stale alternative field schema was not imported.
- [ ] Complete A3.12 family-wide creation/deletion/undo/redo reconciliation for all equipment families and non-power domain aggregates.
- [ ] Verify persistence round-trip, recommission undo/redo, branch replacement undo/redo, and complete SLD engineer journeys when authorized.
- Source integration complete for the merged tranches; acceptance remains pending. #2022 remains Draft/unmerged into `main`.


### B6.7 — Per-document revision ownership and optimistic command fencing (2026-12-29)
- [x] Add immutable per-document document/engineering/presentation revision values under the existing Application-owned RevisionService.
- [x] Include per-document revision maps in activation snapshot/restore and clear them only at project boundaries.
- [x] Attach `document_id` and `expected_document_revision` to the original typed command through an explicit type-preserving scope-copy contract.
- [x] Reject stale or missing document revisions in CommandManager history-scope preflight before handler execution.
- [x] Advance counters once in the outer Application transaction boundary; restore metadata and in-memory revision state on rollback.
- [x] Advance document counters monotonically on undo; redo refreshes the expected revision and advances once through the normal transaction; persist counters in SLD v5 metadata and validate the v5 envelope.
- [x] Initialize missing revision counters deterministically to zero in schema-4-to-v5 migration.
- [x] Capture and recheck the document fence for asynchronous DraftNetwork commit before its worker-side handler runs.
- [ ] Verify stale-command rejection before mutation, exactly-once revision increments, rollback restoration, undo/redo monotonicity, multi-document isolation and save/reopen.
- **Status:** SOURCE IMPLEMENTED — VERIFICATION/ACCEPTANCE OPEN. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks were run.
- **Contribution branch:** `sh11/b6-7-reconcile-2026-12-29-r3`, based on canonical PR #2022 head `6dab8d2fe84c3f2c3d28f484078c813e8926da87`.
