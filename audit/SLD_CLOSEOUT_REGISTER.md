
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
