# GridForge V2 — Engineer Journey Functional Traceability Register

Scope: PR #1696 — SLD Engineering Workbench only.
Baseline: Additional Implementation Specification supplied 2026-12-11 and the 58-entry ZIP package (57 visual references plus folder entry).
Authoritative repository: `SubhenduMishra29/GridForge`.
Working branch: `ui-rebuild/engineering-workbench-foundation`.

## Status vocabulary

- **Code present — unverified**: implementation exists in the branch; behavior has not been demonstrated by a test run or interactive GUI acceptance.
- **Regression authored — unverified**: a targeted regression exists but has not been executed.
- **Open**: implementation or acceptance evidence is still required.
- **Out of scope for #1696**: follow-on discipline work must remain in a separate PR.

No row is accepted solely because a widget, panel, symbol or screen is visible.

## SLD engineer journey

| ID | Engineer action / requirement | Authoritative path / evidence target | Current status | Acceptance evidence required |
|---|---|---|---|---|
| SLD-01 | Open project and enter SLD workspace | Project/document lifecycle; SLD document activation | Core/Application lifecycle and SLD save/open regressions CI-verified; GUI session unverified | Open/new/save/reopen GUI journey with stable document identity |
| SLD-02 | See navigation, project/revision/save state and contextual commands | Application shell and workspace composition | Open | Visual and interaction comparison against reference pack |
| SLD-03 | Search and select canonical electrical tools | ToolDefinition, ToolShelf, UIActionRouter | Code present — unverified | Search by name/category/ID, empty state, clear, selected state, activation |
| SLD-04 | Navigate equipment hierarchy and synchronize selection | Explorer, SelectionManager, SelectionProjectionCoordinator | Selection projection and canonical identity regressions CI-verified; GUI explorer sync unverified | Select from explorer and canvas; verify same Core identity |
| SLD-05 | Resize and show/hide Tool Shelf, Explorer, Canvas and Inspector independently | SLDEditor four-region splitter | Deterministic splitter sizing regression CI-verified; interactive GUI unverified | Live pointer-drag, visibility combinations and canvas dominance across window sizes |
| SLD-06 | Place equipment as an engineering draft | Tool/controller, DraftNetwork, Application command lifecycle | Code present — unverified | Drag/drop and click placement; verify draft identity and Core commit boundary |
| SLD-07 | Rotate and scale symbols without moving electrical terminals incorrectly | SelectTool atomic group transforms, GraphicsView single-symbol rotation, SetSLDNodeTransformsCommand, terminal-anchor projection | Single/group rotation, scale and terminal-anchor regressions CI-verified | Live keyboard/toolbar interaction, actual terminal snapping, undo/redo and full visual acceptance |
| SLD-08 | Connect and reconnect using actual terminal/Bus-attachment identities | EndpointReference, TopologyEndpointReference, topology commands, SLDController, WireTool and SelectTool exact-hit SnapSystem resolution | Existing WireTool regressions retained; committed reconnect now accepts terminal and Bus-attachment endpoint kinds — unverified | Execute terminal/attachment hit matrix, same-equipment rejection, B-B-B, committed Bus-to-terminal/Bus-to-Bus reconnect and live snapping |
| SLD-09 | Construct bus-breaker-bus and bus-bus arrangements | SimpleWireConnection, EndpointReference, ConnectivityResolver and TopologyManager switching-boundary projection | Core closed/open Bus-Breaker-Bus topology regression CI-verified; Bus-Bus lifecycle tests retained | Execute full GUI workflow for Bus-Breaker-Bus and Bus-Bus; verify preview, endpoint identity and rendered routes |
| SLD-10 | Insert breaker/transformer/CT into first, middle and last route segments | ElectricalInsertionService, SLDService route split and transformed terminal anchors | Route split, terminal-anchor and insertion contract regressions CI-verified; GUI insertion unverified | Execute first/middle/last insertion in live SLD and verify route identity/geometry |
| SLD-11 | Insert PT/CVT as shunt instrumentation | Insertion contracts, shunt command path and explicit primary conductor roles | PT/CVT shunt command/service/contract regressions CI-verified; GUI unverified | Verify primary shunt endpoints, secondary identity and retry/error feedback in live SLD |
| SLD-12 | Preserve source/target connectivity and object identity during failed insertion | CommandManager shared transaction and SLD pre-commit reconciliation | Partial insertion rollback and stale-anchor regressions CI-verified; full history/UI rollback unverified | Verify Core + SLD snapshots, command history and selection after failed live insertion |
| SLD-13 | Undo/redo placement, connection, insertion and property changes | CommandManager, SLDService inverse journal and projection refresh | SLD command history, group-transform undo/redo and rollback regressions CI-verified; full engineer journey unverified | Run end-to-end undo/redo sequences and verify no stale selection or duplicate identity |
| SLD-14 | Inspect selected equipment identity, ratings, terminal inventory and connectivity | Application read models → SelectionProjectionCoordinator → PropertiesPanelWidget | Selection projection, parameters, terminal identity and measurement/protection association regressions CI-verified; panel GUI unverified | Selection matrix across buses, transformers, breakers, CT/PT, cables, machines and loads |
| SLD-15 | Edit permitted engineering parameters through immutable commands | EngineeringParameterEditor → Application.execute | Code present — unverified | Valid/invalid edits, Core validation, command history and read-model refresh |
| SLD-16 | Inspect measurement/protection associations and validation diagnostics | Measurement/Protection read services and inspector projections | Regression authored — unverified | Execute instrument and relay association projection tests; verify GUI rendering, navigation to affected item and stale-reference behavior |
| SLD-17 | Route invalid-operation feedback to affected equipment or connection | Controller targeted diagnostic signal, Application ValidationProjection, Messages panel and canonical SelectionManager/diagnostic locator | Partial code — unverified: SLD audit, WireTool and series insertion paths target canonical identities; PT/CVT shunt diagnostics now focus exact Bus attachment and equipment-terminal anchors before selecting their owning nodes. Ambiguous/missing anchors fail closed. Focused regressions authored, not executed. | Execute diagnostic locator, ValidationProjection, WireTool and insertion regressions; verify exact anchor focus, active-document scope, stale target handling and live Qt click-through |
| SLD-18 | Save and reopen without model drift or duplicate presentation records | Project package serializer and SLD persistence lifecycle | SLD package save/reopen, transformed anchors, draft generation and layer membership regressions CI-verified; GUI switching unverified | Before/after canonical Core and SLD identity snapshots |
| SLD-19 | Inspect connection route, ownership and terminal endpoint geometry | SLD model, route projection and persisted endpoint-anchor geometry | Route split, transformed anchor and stale-geometry regressions CI-verified; rendered GUI route inspection unverified | First/middle/last segment, orthogonal/manual/direct routes and transformed anchors in live SLD |
| SLD-20 | Visual quality and usability match functional composition of references | Uploaded 57-image reference pack | Open | Side-by-side review at representative window sizes; no third-party branding |

## Current implementation evidence in PR #1696

The branch contains the four-region SLD editor foundation, canonical searchable ToolShelf, Application-backed selection projection, engineering parameter inspector and specialized CT/PT/transformer inspector surfaces. It also contains focused insertion geometry and rollback regressions. These are source-level observations only. No targeted tests, Qt runtime, interactive visual acceptance or CI have been run in this work session.

### Explicit verification blockers

1. Execute the newly authored Application-level Core + SLD insertion rollback regression and correct any fixture/API mismatches it exposes.
2. Complete the interactive contextual inspector matrix, including ratings, terminal inventory, connectivity, measurement/protection references and validation navigation.
3. Verify all four splitter regions independently in the live Qt application.
4. Execute terminal-aware placement, snapping, rotation, bus-breaker-bus and CT/PT insertion workflows.
5. Verify undo/redo and save/reopen using canonical identity snapshots.
6. Compare the running application against the reference pack and record visual findings.
7. Run targeted application/UI tests and relevant CI only when authorized; until then report them as not run.

## Common Engineering Workbench design-system boundary

PR #1696 may extract or stabilize reusable SLD-origin components only where they are genuinely shared and do not introduce competing authorities: region/splitter behavior, ToolShelf presentation, explorer shell, inspector shell, contextual toolbar surface, diagnostics panel, selection/validation indicators and command-search presentation.

The following remain authoritative and must not be duplicated: ControlSurfaceHost, ToolDefinition, UIActionRouter, CanvasComposition, SLDController, DocumentManager, equipment Core identities, symbol/tool registries, measurement identities and Application command lifecycle.

## Follow-on discipline work — separate PRs, not part of #1696

| Follow-on | Focused scope | Required boundary |
|---|---|---|
| Control Engineering Workbench | Control document schema, signal identity/channel bindings, ladder/FBD/C&I canvases, logic validation and SLD references | Reuse authoritative equipment and measurement identities; no duplicate equipment model |
| Protection Engineering Workbench | Relay settings, CT/PT associations, protection zones, TCC coordination, trip-path visualization | Protection execution remains in Application/Core services; UI is a projection |
| Study Management Workbench | Study cases/scenarios, solver provider contract/registry, orchestration, plots, tables, duty summaries and reports | Every result carries project/model revision, case/scenario, provider, input configuration, status and provenance |
| Shared workbench design-system follow-up | Promote proven SLD shell components for other disciplines | Extract after SLD acceptance; no speculative parallel shell or premature Control/Protection/Studies implementation |

## Release decision

PR #1696 remains **Draft**. No issue is closed by this register. The SLD workbench is not accepted and commercial readiness is not claimed until the required functional and visual evidence is recorded.


### SLD-16 association projection update — 2026-12-11

- Code present: selected CT/PT/CVT equipment now projects its matching
  Application MeasurementChannel configuration and Protection measurement
  bindings by canonical equipment/instrument identity.
- Code present: selected Relay projects configured Protection functions and
  physical measurement-to-relay-input bindings from Application read APIs.
- Regression authored — unverified: tests cover instrument filtering and Relay
  function/input binding projection.
- Not accepted: execute the tests; verify Inspector rendering and navigation;
  test missing/stale channel and binding references. No tests or Qt GUI were run.


### SLD-16 association integrity correction — 2026-12-11

- Inspector association projections now include canonical source endpoint identity, instrument ratio, result quantity and channel/source identity where available.
- CT/PT/CVT binding projections classify a missing channel and a channel whose source equipment differs from the configured instrument.
- Relay binding projections cross-check referenced protection function identity and measurement channel availability.
- The Properties Inspector renders association integrity diagnostics instead of relying on an apparently populated binding row.
- Added regression coverage for valid associations, missing channels and cross-wired channel sources.
- Status: code and regression authored; execution and Qt visual acceptance remain pending. No CI run and no issue closed.

- Additional Relay regression: a binding to a removed/non-configured protection function is classified as `missing_protection_function`; unavailable read registries are distinguished from confirmed missing records.

### SLD-17 — Explicit terminal reconnect semantics — 2026-12-11

- `ConnectTerminalCommand` now rejects an occupied terminal when the requested endpoint differs from its current endpoint.
- The rejection is structured as `TERMINAL_ALREADY_CONNECTED`; the operation directs callers to `ReconnectTerminalCommand`.
- `ReconnectTerminalCommand` retains the intentional endpoint replacement path, with transaction compensation preserving the previous endpoint on rollback.
- Added focused regressions for occupied-terminal connect rejection, explicit reconnect success/rollback, and topology-invalidation compensation.
- Status: source/test authored and fetched back; tests not executed, no CI, no GUI acceptance.
### SLD-18 — Shared Bus attachment connectivity lifecycle — 2026-12-11

- Added Core Network regression coverage proving that one Bus attachment can index multiple independent Bus-to-Bus Simple Wire relationships.
- Added reversed-endpoint duplicate rejection coverage; the pre-existing relationship must remain intact.
- Added independent removal coverage; deleting one relationship must preserve the other incidence and the rebuilt Bus adjacency.
- Added Network serialization/deserialization coverage for multiple relationships sharing one Bus attachment, followed by connectivity validation and topology reconstruction.
- Existing Core implementation already supports multi-valued Bus attachment incidence, duplicate undirected-pair rejection, independent de-indexing, and Bus-to-Bus projection during topology rebuild. This change adds focused regression coverage rather than duplicating those authorities.
- Application draft preflight only applies single-occupancy checks to equipment terminals; Bus attachments remain multi-connection vertices.
- Status: regression source authored and fetched back. Tests not executed; no CI or live SLD GUI acceptance.
### SLD-19 — Standard equipment insertion contract matrix — 2026-12-11

- Reconciled the canonical Application insertion service, UI insertion tool, and declarative insertion contracts before extending the workflow.
- Confirmed standard series insertion contracts for Breaker (from/to), Disconnector (from/to), Transformer (FROM/TO), and CT primary (P1/P2).
- Confirmed PT (primary_a/primary_b) and CVT (H1/H2) are SHUNT_PRIMARY and are rejected by the series-wire insertion command; they use the explicit two-primary-attachment workflow instead.
- Added parameterized contract matrix tests, canonical creation-command dispatch tests for all supported series equipment families, and an explicit CT secondary isolation assertion.
- Existing Application service already owns atomic replacement of one Simple Wire with two leads, canonical terminal connection commands, Core validation, and insertion result metadata for SLD reconciliation. Existing-equipment drag path reuses Core identity and rejects equipment already connected.
- Status: tests authored and fetched back; not executed. UI runtime/visual acceptance, end-to-end insertion on real Bus-Breaker-Bus and Bus-Transformer-Bus projects remain pending.
### SLD-19 follow-up — PT/CVT shunt interaction lifecycle

- Added a Qt-tool regression for the complete PT shunt authoring gesture:
  place the instrument symbol, select the first explicit canonical endpoint,
  select a second distinct endpoint, and commit exactly one
  AttachVoltageInstrumentShuntCommand. The test asserts endpoint identity,
  phase/conductor mapping, placement, active layer, selection handoff and
  interaction-state cleanup. It exercises the UI gesture boundary only; the
  Application/Core transaction and rendered SLD companion still require
  executed integration and live GUI acceptance.
- Status: test source committed and fetched back; not executed. No CI or live
  Qt acceptance. PR #1696 remains Draft.


### SLD-19 follow-up — PT/CVT Application-to-SLD projection transaction

- Added Application/SLD lifecycle regression coverage for the PT shunt projection boundary.
- The successful path asserts one instrument symbol and exactly two primary lead projections, each retaining its own Core connection identity, endpoint node association and active SLD layer.
- The failure path injects an error before the second lead is created and verifies transaction rollback removes the first lead and the instrument symbol without leaving partial presentation state.
- This directly exercises Application pre-commit reconciliation with the real SLDService and Transaction. It does not execute the Core shunt-attachment service, prove persisted save/reopen, or establish undo/redo and live Qt acceptance.
- Status: test source authored and fetched back; tests not executed, no CI, no GUI acceptance. PR #1696 remains Draft.


### SLD-19 follow-up — PT/CVT projection contract validation

- Hardened the Application pre-commit projection boundary: a shunt result must identify a PT/CVT, exactly two distinct primary terminal roles, and exactly two leads.
- Each lead must carry distinct non-empty SLD and Core connection identities and exactly one terminal endpoint belonging to the new instrument; the two projected terminal roles must match the canonical insertion contract.
- Added a regression for incomplete one-lead metadata, proving rejection occurs before an SLD symbol or lead is created. The successful and injected second-lead failure cases remain covered by the companion lifecycle test.
- Verification boundary: source and test files fetched back from GitHub. Tests not executed; no CI, save/reopen, undo/redo, or live Qt acceptance.


### SLD-19 follow-up — End-to-end PT command transaction

- Added a command-level Application regression that uses the registered PT/CVT insertion handler and the real Core child-command handlers, Core Network connectivity store, SLDService, and shared CommandManager transaction.
- The success path asserts canonical PT registration, both primary terminal attachments, both Core Simple Wire identities, both corresponding SLD lead projections, and then verifies Application undo/redo removes and reconstructs the Core and SLD state together.
- The failure path injects an error while projecting the second SLD lead after the Core PT and both primary connections have been created; it asserts that the command transaction removes the PT, both Core connections, the partial SLD lead, and the SLD symbol.
- The test supplies an explicit phase-domain snapshot with distinct A/B Bus attachment conductor nodes; it does not infer conductor roles.
- Verification boundary: test source fetched back from GitHub. Tests not executed; no CI or live GUI acceptance.


### SLD-19 follow-up — PT and CVT Application/Core/SLD transaction matrix

- Expanded the command-level Application regression from PT-only to a PT/CVT matrix.
- PT uses the canonical primary_a/primary_b terminal roles; CVT uses H1/H2. Both are exercised through the registered Application shunt command, actual Core equipment and Simple Wire child commands, Core connectivity validation, and SLD projection.
- Both equipment families cover successful creation, undo, redo, and injected failure during the second SLD lead projection with transaction rollback assertions.
- CVT nameplate data is explicit (primary/secondary voltage, frequency, polarity); the two primary conductor roles remain explicitly mapped to A/B Bus conductor nodes.
- Verification boundary: test source updated and fetched back from GitHub. Tests not executed; no CI or live GUI acceptance. CVT secondary measurement wiring is not asserted by this primary-only shunt lifecycle test.


### SLD-19 follow-up — CVT secondary measurement isolation

- Added a Core MeasurementProvisioning regression using a real four-terminal CVT model.
- The test verifies H1/H2 are the primary terminals and X1/X2 are the secondary pair; all four begin electrically unattached.
- A voltage MeasurementChannel is provisioned from the canonical X1/X2 pair without attaching either terminal to primary Network topology. The CVT primary terminal H1 is rejected as a measurement-channel source.
- Extended the Application/Core/SLD CVT shunt lifecycle regression to assert X1/X2 remain unattached while H1/H2 are attached through the two primary shunt leads.
- This establishes the domain boundary: primary shunt attachments are electrical topology; secondary X1/X2 are measurement interfaces provisioned as a logical channel. It does not yet cover a complete physical secondary wiring circuit, instrumentation inventory, acquisition, or live sample validation.
- Verification boundary: source/test files fetched back from GitHub. Tests not executed; no CI or live GUI acceptance.



### SLD-19 follow-up — Canonical PT/CVT secondary circuit phase identity

- Audited the existing physical instrumentation wiring model, Application
  inventory validation, MeasurementChannel binding, and PT/CVT circuit editor.
  The branch already contains a typed physical secondary-circuit aggregate,
  carrier routes, terminal blocks/points, fuse and earth accessories,
  persistence, Application mutation, and channel-to-circuit validation.
- Corrected the remaining phase identity inconsistency: a circuit phase is now
  normalized to uppercase at the Core domain boundary. This prevents lowercase
  and uppercase spellings of the same phase from being treated as distinct
  inventory identities while MeasurementChannel matching is case-insensitive.
- Added focused domain regressions for lowercase/whitespace normalization and
  blank phase rejection.
- Verification boundary: implementation and test source fetched back from
  GitHub. Tests not executed; no CI or live Qt acceptance.



### SLD-19 follow-up — PT/CVT editor stale-inventory fail-closed behavior

- Hardened the physical secondary-circuit Inspector panel when the canonical
  Application inventory read fails or no PT/CVT target is selected.
- The panel now disables circuit creation when there is no authoritative
  inventory, clears stale carrier/terminal/accessory choices, clears the
  previous circuit selector, and prevents a previously selected circuit from
  appearing editable after an inventory failure.
- A successful inventory refresh re-enables the create/update action.
- This is a source-level UI state correction. No dedicated Qt interaction
  regression was added in this increment; tests, Qt runtime and GUI acceptance
  remain unverified.



### SLD-19 follow-up — PT/CVT secondary route separation and physical-path Inspector

- The route editor now rejects adding a carrier already assigned to the
  opposite secondary conductor route. Save-time validation independently
  rejects any A/B carrier intersection before constructing the circuit record.
- Existing circuit summaries now resolve each ordered carrier ID against the
  authoritative wiring inventory and display the carrier's physical terminal
  path (designation and terminal-point identity) instead of only listing IDs.
  Missing carrier/path data is rendered explicitly as unavailable rather than
  silently presented as a complete path.
- This is an Inspector-level path projection; the canonical route and its
  continuity/fuse/earth validation remain in the Core inventory aggregate.
- Verification boundary: source fetched back from GitHub. No dedicated Qt
  regression was available or added in this increment; tests and live GUI
  acceptance remain unverified.


### SLD-19 follow-up — PT/CVT individual route editing

- Replaced the previous append/remove-last-only route gesture with an ordered
  route member selector and explicit Move up, Move down, and Remove selected
  operations for each A/B conductor.
- Reordering changes only the selected carrier's position; it does not
  recreate inventory objects or alter the canonical wiring model until the
  engineer commits the circuit through the Application service.
- The serialized ordered route field remains read-only and is synchronized
  from the member selector, preventing direct text edits from bypassing
  registered-carrier selection.
- Updated route labels to describe physical ordered routes rather than
  comma-separated IDs.
- Verification: source fetched back. No dedicated Qt regression was added;
  automated tests and live GUI interaction remain unverified.


### SLD-19 follow-up — Live PT/CVT route-continuity pre-check

- Added an Inspector continuity status for each A/B secondary conductor route.
  It resolves the selected ordered carrier sequence against the active wiring
  inventory, checks that the first carrier contains the exact PT secondary or
  CVT X1/X2 source terminal, checks that the final carrier contains the
  selected destination terminal point, and verifies exact shared terminal
  identity between each adjacent carrier pair.
- Missing/inactive carriers, incomplete terminal paths, missing source or
  destination bindings, disconnected transitions and ambiguous shared
  transitions are reported inline while editing.
- Circuit save now rejects either route when this pre-check reports an issue.
  The check is a UI authoring guard; Core/Application inventory validation
  remains authoritative for record, terminal, accessory, fuse and earth rules.
- Verification boundary: source fetched back. No dedicated Qt regression,
  automated test execution or live GUI acceptance performed.


### SLD-19 follow-up — PT/CVT fuse, earth and terminal-block Inspector detail

- Existing PT/CVT circuit cards now resolve the selected fuse and earth
  accessories against the authoritative instrumentation inventory.
- The display includes accessory tag, kind, live declared state, associated
  terminal-block tag/panel/location, selected terminal-point designations,
  and whether the selected terminal pair is an explicitly declared
  conductive bridge.
- Missing accessories, terminal points or terminal blocks are visibly
  identified as unavailable. Accessory-kind mismatches and undeclared
  conductive pairs are displayed as discrepancies, not treated as valid.
- The Inspector remains read-only for this topology; accessory state changes
  continue through the existing Application inventory lifecycle.
- Verification boundary: source fetched back. No Qt regression, automated
  test execution or live GUI acceptance performed.


### SLD-19 follow-up — PT/CVT live secondary-circuit schematic projection

- Added a dedicated read-only Qt schematic widget to the PT/CVT secondary
  circuit Inspector. It projects the currently selected circuit from the
  same authoritative InstrumentationWiringInventory snapshot used by the
  editor; it does not create a second editable topology model.
- Displays the A/B instrument-secondary source roles, ordered carrier IDs,
  destination terminal-block/terminal-number references, selected fused leg,
  fuse accessory and its input/output terminal points, plus the single-point
  earth accessory and secondary-to-PE terminal points.
- Route connectivity color is conservative and state-dependent: green only
  for IN_SERVICE with CLOSED fuse and earth links; amber for ISOLATED with
  OPEN fuse and CLOSED earth; all other or unavailable combinations are red.
- The fuse marker is associated visually with the declared fused leg. The
  earth path is shown as a separate secondary-to-PE branch; no physical
  carrier position is invented where the domain record does not define one.
- Selection changes reproject the schematic. Empty selection and failed or
  absent inventory clear stale schematic data.
- Verification boundary: source fetched back. No Qt rendering regression,
  automated test execution or live GUI acceptance performed.


### SLD-19 follow-up — Selectable PT/CVT secondary schematic inspection

- Carrier symbols and fuse/earth accessory symbols in the PT/CVT secondary
  schematic are now selectable by mouse. Selection is visualized with an
  outline and updates a dedicated read-only detail area below the schematic.
- Carrier inspection resolves the actual Core cable-core or panel-wire
  record, lifecycle, conductor role, ordered terminal path, equipment/role/
  terminal-point identities and associated physical connection-hop records.
- Accessory inspection resolves its kind/state, terminal-block tag/panel/
  location, declared terminal points, declared conductive pairs and active
  conductive pairs. No inferred electrical continuity is presented.
- Selection is cleared when the schematic is rebound to another circuit or
  inventory snapshot. The interaction is inspection-only; mutations remain
  in the controlled Application lifecycle.
- Verification boundary: source fetched back. No Qt mouse-event regression,
  automated test execution or live GUI acceptance performed.


### PT/CVT secondary terminal-to-terminal trace inspection
- Added selectable source and destination terminal hit regions to the PT/CVT secondary schematic. Selection resolves canonical terminal identity `(equipment_id, terminal_role, terminal_point_id)` and displays the corresponding A/B route trace.
- Selecting a carrier now displays the ordered route from the PT/CVT winding terminal through each carrier's terminal path, with each physical connection hop matched by carrier ID and unordered canonical endpoint identities.
- The trace reports missing carrier records, incomplete terminal paths, disconnected carrier boundaries, missing/ambiguous hop records, non-active hop lifecycle states, and declared destination mismatches. It never infers connectivity from display tags or canvas positions.
- Read-only inspection only; authoring and topology mutation remain in the Application workflow.
- Static fetch-back only. No tests, Qt event simulation, or live GUI acceptance have been run.


### PT/CVT fuse interruption and protective-earth branch trace
- Extended A/B route inspection to resolve the configured fuse accessory by canonical accessory ID and validate FUSE_LINK kind, declared input/output terminal points and explicit conductive pair.
- The fused leg now reports which route carriers expose the configured fuse input/output terminal points. The schematic marks those actual carrier endpoints as FUSE IN / FUSE OUT rather than treating the fuse as an arbitrary conductor break.
- An OPEN fuse is reported as an intentional accessory interruption, distinct from missing/broken carrier or hop records. CLOSED requires both carrier-side point associations; UNKNOWN/REMOVED and invalid accessory references fail closed.
- Protective earth is reported as a separate secondary-to-PE branch, never appended to the A/B measurement return path. EARTH_LINK kind, terminal-point membership, declared conductive pair and accessory state are checked; OPEN PE is separately identified as loss of protective-earth continuity.
- Read-only inspection only. Static fetch-back performed; automated tests and live Qt acceptance not run.

### SLD-19 — PT/CVT secondary structural diagnostic projection

- The PT/CVT secondary schematic now derives a structural diagnostic summary from both canonical A/B terminal traces and the authoritative accessory inventory rather than coloring the route from the manually selected circuit state alone.
- Summary states distinguish INVALID_ACCESSORY, BROKEN_CONDUCTOR, INCOMPLETE_ROUTE, MISSING_PE, OPEN_FUSE, ISOLATED, HEALTHY and UNKNOWN. The displayed summary retains simultaneous findings; precedence only selects the headline state.
- HEALTHY requires IN_SERVICE, CLOSED fuse and earth accessories, and zero discrepancies on both terminal traces. OPEN fuse is reported as an intentional interruption, not a broken conductor. The projection is explicitly structural and does not claim measured continuity or live current flow.
- Corrected a paint-time ordering defect by resolving the fused leg before carrier rendering; removed duplicated trace-discrepancy output.
- Verification: source fetched back from the PR branch and static anchor checks confirmed. No automated tests, Qt runtime, visual acceptance or CI executed.


### SLD-19 — PT/CVT diagnostic classification regression coverage

- Extracted the structural diagnostic precedence into a deterministic classifier that accepts the declared circuit state, fuse state, earth-link state and both terminal trace results.
- Added regression cases for healthy-only-when-both-routes-are-clean, intentional open fuse versus broken conductor, disconnected boundary, incomplete destination, open protective earth, isolated circuit with simultaneous open-fuse finding, invalid/removed accessory with simultaneous findings, and unavailable inventory state.
- The classifier retains all simultaneous findings and selects one headline using documented precedence. These are source-level regression tests; they have not been executed.


### SLD-19 — PT/CVT exact physical-hop Inspector navigation

- Added one selectable Inspector row for each unique physical connection hop belonging to the selected A/B carrier routes.
- Selecting a hop resolves its exact canonical hop ID and carrier ID, displays lifecycle state and both endpoint equipment/terminal/terminal-point identities, and includes the containing A/B route trace.
- Hop rows are generated from authoritative inventory records, deduplicated by hop identity, and included in the schematic's calculated minimum height. They do not infer or create connectivity.
- Verification: source fetched back and static source checks only. No Qt mouse-event test, visual runtime or live GUI acceptance executed.


### SLD-19 — PT/CVT diagnostic finding navigation and schematic interaction regressions

- Diagnostic findings are now rendered as selectable schematic rows and resolve to canonical source records: fuse/earth accessory, physical connection hop, carrier, or circuit record. The Inspector selection detail shows the exact selected record; no topology mutation is performed.
- Added Qt interaction regression coverage for exact physical-hop selection and detail publication, clearing stale hit regions/selection when a new circuit or empty inventory is projected. A further regression verifies OPEN_FUSE and MISSING_PE findings resolve to their exact fuse and earth accessory identities.
- Exposed QMouseEvent through the UI Qt compatibility boundary for consistent event testing.
- Verification: branch source and test files fetched back; static checks only. Qt interaction tests have not been executed; GUI rendering and runtime acceptance remain unverified.

### SLD-19 — PT/CVT wiring-event Inspector invalidation

- Replaced the anonymous wiring-event callback with an explicit handler. On each canonical InstrumentationWiringChanged event, the schematic immediately clears its selected identity and hit regions, updates the Inspector to a refreshing state, then reloads the authoritative inventory and selected circuit.
- Circuit projection replacement and unavailable-inventory handling share the same clear_selection lifecycle, preventing a removed hop/accessory or old circuit identity from surviving a refresh.
- Added event-driven panel regressions for accessory removal, circuit removal, and verifying stale hop selection is invalidated before refresh begins.
- Verification: fetched source and tests back and performed static content checks. Qt tests have not been executed; no CI or live GUI acceptance performed.



### SLD-19 — PT/CVT Inspector project-generation and undo/redo invalidation

- PT/CVT Inspector wiring events are now scoped to the active Application project ID and activation generation. Execute, undo and redo refreshes are accepted only for that exact active scope; stale prior-generation events are ignored.
- ProjectLoaded and ProjectClosed are explicit projection boundaries: activation clears previous-project selection/hit targets before loading the new inventory; close clears the selected equipment target and all project-scoped records.
- Added an explicit panel dispose lifecycle that unsubscribes wiring, project-load and project-close handlers and releases retained project references.
- Added regressions for undo/redo inventory refresh, stale-generation event rejection, project activation reset and project close cleanup.
- Verification: source/test fetch-back and static checks only. Tests, Qt runtime and GUI acceptance have not been executed.


### SLD-19 — Complete instrumentation inventory event scope

- Reconciled InstrumentationWiringChanged validation and Application event publication against the full InstrumentationWiringInventory schema. Events now identify endpoint bindings, CT secondary circuits and PT/CVT secondary circuits in addition to cables, cores, panel wires, signals, hops, terminal blocks, points and accessories.
- Added a regression that constructs one event covering every canonical inventory collection. This prevents PT/CVT Inspector refresh from silently missing changes to its own authoritative circuit collection.
- Verification: source and test fetch-back only; automated tests have not been executed.


### SLD-19 — Failed project activation and rollback recovery

- Added the Application semantic event ProjectTransitionFailed. The transition coordinator publishes it after restoring revision bookkeeping and inspecting the lifecycle's committed rollback state. Notification failure is isolated so it cannot replace the original activation exception.
- The event reports the restored project ID, activation generation, lifecycle state, rollback completeness and failure type.
- PT/CVT Inspector subscribes to this event. A verified ACTIVE rollback reloads the previous project's authoritative inventory and clears transient selection. ROLLBACK_FAILED or identity mismatch clears the target and disables inspection rather than presenting stale records.
- Added UI regressions for complete rollback restoration, incomplete rollback fail-closed behavior, mismatched generation and event metadata, plus Application coordinator tests for restored-scope publication, rollback failure metadata and preservation of the original exception when event transport fails.
- Tests not executed; no CI, Qt runtime or GUI acceptance performed.


### SLD-19 follow-up — Project activation equipment identity isolation

- ProjectLoaded now clears the PT/CVT target as well as the prior inventory, schematic selection and hit regions. A matching equipment ID in the newly opened project is not treated as the same selected engineering object.
- The panel waits for a fresh canonical SelectionProjection before binding the new project's PT/CVT target. A regression covers project switching where the new project reuses the same equipment ID.
- Corrected the Application transition-failure test fixture to initialize the existing _project_lifecycle authority rather than assigning through the read-only project_lifecycle property.
- Status: source and regression authored and fetched back; tests not executed. No Qt runtime, GUI acceptance or CI run.


### INST / SLD-19 — PT/CVT validation ownership correction

- Core InstrumentationWiringInventory now produces structured PT/CVT secondary-circuit diagnostics for missing, ambiguous and inactive physical-hop evidence, open fuse state, open protective-earth bond and declared isolation.
- The Application InstrumentationWiringReadModel carries those findings with the active project ID and activation generation. InstrumentationWiringService rejects candidate inventory mutations that contain ERROR-level PT/CVT physical-hop or PE findings.
- The PT/CVT panel no longer classifies route continuity/accessory validity from UI-generated trace strings and no longer blocks Save using its own route-continuity algorithm. It renders the Core diagnostic status/findings and uses Core finding target identities for navigation.
- Route detail is now a read-only projection of carrier paths, physical-hop records and accessory references. The UI does not infer whether the circuit is electrically valid.
- Added six Core diagnostic regressions and four Inspector read-model regressions. Existing PT/CVT schematic interaction suite now contains 16 test functions.
- Status: implementation and regression source fetched back; all tests remain unexecuted. No Qt runtime, visual acceptance or CI run. Project/revision-level unified diagnostics beyond the instrumentation read-model scope remain open.


### INST-PTCVT — Core diagnostic read model and UI projection boundary

- Core now emits structured PT/CVT diagnostics for physical-hop completeness/ambiguity/lifecycle, fuse-open state, PE-open state and circuit isolation. Application read models carry these findings with project ID and activation generation.
- InstrumentationWiringService rejects mutation candidates with ERROR-level physical-hop or PE findings. Existing inventory construction continues to own carrier path, fuse bridging, accessory identity and service-state invariants.
- PT/CVT schematic renders source carrier paths, hop records and accessory references without independently classifying validity. The Inspector status and navigation targets come from Core diagnostics.
- Added six Core diagnostic regressions and four Inspector projection regressions. Authored, not executed.


### SLD architecture — Application-owned presentation value types

- Removed the direct Application-to-UI dependency for SLD endpoint identity
  and presentation-layer configuration. SLDEndpointKind, SLDEndpoint and
  SLDPresentationLayer now live in the UI-neutral
  core.application.sld_presentation_types module.
- SLDService consumes the Application-owned types. ui.sld.sld_model imports
  and re-exports the exact same class objects to preserve existing UI imports;
  no duplicate value-type definitions or electrical-topology authority were
  introduced.
- Added an AST regression guarding against UI imports from the Application
  service and neutral type module. Authored and fetched back; not executed.
- Static fetch-back confirms the new module and corrected imports. Automated
  tests, Qt runtime, visual acceptance and CI remain pending.


### SLD-LAYER-LOCK — Locked-layer editing contract
- Locked presentation layers now reject mutation of existing content as well as insertion: node position, group transform, symbol presentation, node properties and connection route edits are guarded in Application before mutation.
- Batch position commands apply the same check per member. Failed attempts leave the serialized SLD document and command-history depth unchanged.
- Focused regression authored for position, property and route edits; not executed. Runtime/GUI acceptance and CI remain pending.


### SLD-LAYER-ANNOTATION — Annotation-block lock enforcement
- Annotation-block collection replacement now enforces layer locks by stable block ID. Add, remove, content edit and layer reassignment require the affected source/destination layers to be unlocked.
- Unchanged blocks on locked layers can remain in a replacement payload, permitting edits to unrelated unlocked-layer annotations.
- Regression authored for locked-layer update/removal rejection and no-mutation/history invariants; not executed. Runtime/GUI acceptance and CI remain pending.


### SLD-LAYER-VISIBILITY — Hidden-layer selection lifecycle
- Renderer reconciliation now clears canonical transient selection for committed equipment, committed connections and draft wires when their owning layer is hidden. Selection clearing is domain-aware for draft connections and preserves unrelated selections.
- Hidden-layer content remains in the SLD document and projection; visibility changes do not delete equipment, topology, or presentation records.
- Added a Qt-offscreen regression for a selected committed node becoming hidden. Authored, not executed; GUI and runtime acceptance remain pending.


### SLD-LAYER-LOCK-INDICATOR — Lock badge opacity isolation
- Locked-layer indicators use `ItemIgnoresParentOpacity` so reduced layer opacity does not fade the lock cue. Parent-child visibility remains intact, so hiding the owning layer hides its badge.
- The badge remains non-selectable and non-movable. A Qt-offscreen regression covers effective opacity, hidden-parent behavior and interaction flags; authored, not executed. GUI acceptance remains pending.


### SLD-LAYER-HIGHLIGHT — Instrumentation route highlight opacity isolation
- Instrumentation route highlighting now uses a separate child path overlay copied from the route's selected visual pen and exact local path. The overlay ignores parent opacity so an active route remains legible when its owning layer is faded; the original route retains its layer opacity.
- The overlay remains a child of the route and therefore inherits layer visibility. It accepts no mouse input and is neither selectable nor movable; hit-testing and engineering geometry remain on the canonical route item.
- Clearing the transient highlight removes the overlay and restores the route's normal visual state.
- Added a Qt-offscreen regression for opacity, visibility and interaction flags. Authored, not executed; GUI acceptance remains pending.


### SLD-LAYER-SELECTION-OUTLINE — Equipment and bus selection opacity isolation
- Selection restoration and live SelectionManager change notifications now project selected equipment and bus state into a transient child outline that ignores parent opacity. The outline follows the equipment's local hit shape or the bus's existing span/end geometry; it does not modify the original item, Core equipment, terminal anchors, or electrical topology.
- The outline remains non-interactive, inherits parent visibility and is removed on deselection. SelectionManager remains the semantic selection authority.
- Added a Qt-offscreen regression for faded-layer opacity, visibility inheritance, interaction flags and deselection cleanup. Authored, not executed; GUI acceptance remains pending.


## Required acceptance identifier reconciliation — 2026-12-11

The requested acceptance identifier families were absent from the earlier version of this register. The rows below restore every identifier without inventing criterion-level titles that were not present in the source register. “Criterion-level mapping pending” is an explicit gap, not an implementation claim. All rows remain Open until each identifier is mapped to its exact acceptance statement and backed by executed evidence. “Code present” and “regression authored” elsewhere in this register do not change these statuses.

| ID | Requirement allocation | Authoritative source to inspect | Required evidence | Actual status | Ownership |
|---|---|---|---|---|---|
| EJ-01 | Engineer Journey; criterion-level mapping pending | Application project/document lifecycle, canonical commands, Core engineering state and SLD workflow | New/open, placement-to-connectivity, edit/undo/redo, save/reopen, and identity-preservation evidence | **Open — not accepted** | PR #1696 — SLD journey; cross-discipline steps remain separately owned |
| EJ-02 | Engineer Journey; criterion-level mapping pending | Application project/document lifecycle, canonical commands, Core engineering state and SLD workflow | New/open, placement-to-connectivity, edit/undo/redo, save/reopen, and identity-preservation evidence | **Open — not accepted** | PR #1696 — SLD journey; cross-discipline steps remain separately owned |
| EJ-03 | Engineer Journey; criterion-level mapping pending | Application project/document lifecycle, canonical commands, Core engineering state and SLD workflow | New/open, placement-to-connectivity, edit/undo/redo, save/reopen, and identity-preservation evidence | **Open — not accepted** | PR #1696 — SLD journey; cross-discipline steps remain separately owned |
| EJ-04 | Engineer Journey; criterion-level mapping pending | Application project/document lifecycle, canonical commands, Core engineering state and SLD workflow | New/open, placement-to-connectivity, edit/undo/redo, save/reopen, and identity-preservation evidence | **Open — not accepted** | PR #1696 — SLD journey; cross-discipline steps remain separately owned |
| EJ-05 | Engineer Journey; criterion-level mapping pending | Application project/document lifecycle, canonical commands, Core engineering state and SLD workflow | New/open, placement-to-connectivity, edit/undo/redo, save/reopen, and identity-preservation evidence | **Open — not accepted** | PR #1696 — SLD journey; cross-discipline steps remain separately owned |
| EJ-06 | Engineer Journey; criterion-level mapping pending | Application project/document lifecycle, canonical commands, Core engineering state and SLD workflow | New/open, placement-to-connectivity, edit/undo/redo, save/reopen, and identity-preservation evidence | **Open — not accepted** | PR #1696 — SLD journey; cross-discipline steps remain separately owned |
| EJ-07 | Engineer Journey; criterion-level mapping pending | Application project/document lifecycle, canonical commands, Core engineering state and SLD workflow | New/open, placement-to-connectivity, edit/undo/redo, save/reopen, and identity-preservation evidence | **Open — not accepted** | PR #1696 — SLD journey; cross-discipline steps remain separately owned |
| EJ-08 | Engineer Journey; criterion-level mapping pending | Application project/document lifecycle, canonical commands, Core engineering state and SLD workflow | New/open, placement-to-connectivity, edit/undo/redo, save/reopen, and identity-preservation evidence | **Open — not accepted** | PR #1696 — SLD journey; cross-discipline steps remain separately owned |
| EJ-09 | Engineer Journey; criterion-level mapping pending | Application project/document lifecycle, canonical commands, Core engineering state and SLD workflow | New/open, placement-to-connectivity, edit/undo/redo, save/reopen, and identity-preservation evidence | **Open — not accepted** | PR #1696 — SLD journey; cross-discipline steps remain separately owned |
| EJ-10 | Engineer Journey; criterion-level mapping pending | Application project/document lifecycle, canonical commands, Core engineering state and SLD workflow | New/open, placement-to-connectivity, edit/undo/redo, save/reopen, and identity-preservation evidence | **Open — not accepted** | PR #1696 — SLD journey; cross-discipline steps remain separately owned |
| EJ-11 | Engineer Journey; criterion-level mapping pending | Application project/document lifecycle, canonical commands, Core engineering state and SLD workflow | New/open, placement-to-connectivity, edit/undo/redo, save/reopen, and identity-preservation evidence | **Open — not accepted** | PR #1696 — SLD journey; cross-discipline steps remain separately owned |
| EJ-12 | Engineer Journey; criterion-level mapping pending | Application project/document lifecycle, canonical commands, Core engineering state and SLD workflow | New/open, placement-to-connectivity, edit/undo/redo, save/reopen, and identity-preservation evidence | **Open — not accepted** | PR #1696 — SLD journey; cross-discipline steps remain separately owned |
| EJ-13 | Engineer Journey; criterion-level mapping pending | Application project/document lifecycle, canonical commands, Core engineering state and SLD workflow | New/open, placement-to-connectivity, edit/undo/redo, save/reopen, and identity-preservation evidence | **Open — not accepted** | PR #1696 — SLD journey; cross-discipline steps remain separately owned |
| EJ-14 | Engineer Journey; criterion-level mapping pending | Application project/document lifecycle, canonical commands, Core engineering state and SLD workflow | New/open, placement-to-connectivity, edit/undo/redo, save/reopen, and identity-preservation evidence | **Open — not accepted** | PR #1696 — SLD journey; cross-discipline steps remain separately owned |
| EJ-15 | Engineer Journey; criterion-level mapping pending | Application project/document lifecycle, canonical commands, Core engineering state and SLD workflow | New/open, placement-to-connectivity, edit/undo/redo, save/reopen, and identity-preservation evidence | **Open — not accepted** | PR #1696 — SLD journey; cross-discipline steps remain separately owned |
| EJ-16 | Engineer Journey; criterion-level mapping pending | Application project/document lifecycle, canonical commands, Core engineering state and SLD workflow | New/open, placement-to-connectivity, edit/undo/redo, save/reopen, and identity-preservation evidence | **Open — not accepted** | PR #1696 — SLD journey; cross-discipline steps remain separately owned |
| EJ-17 | Engineer Journey; criterion-level mapping pending | Application project/document lifecycle, canonical commands, Core engineering state and SLD workflow | New/open, placement-to-connectivity, edit/undo/redo, save/reopen, and identity-preservation evidence | **Open — not accepted** | PR #1696 — SLD journey; cross-discipline steps remain separately owned |
| EJ-18 | Engineer Journey; criterion-level mapping pending | Application project/document lifecycle, canonical commands, Core engineering state and SLD workflow | New/open, placement-to-connectivity, edit/undo/redo, save/reopen, and identity-preservation evidence | **Open — not accepted** | PR #1696 — SLD journey; cross-discipline steps remain separately owned |
| EJ-19 | Engineer Journey; criterion-level mapping pending | Application project/document lifecycle, canonical commands, Core engineering state and SLD workflow | New/open, placement-to-connectivity, edit/undo/redo, save/reopen, and identity-preservation evidence | **Open — not accepted** | PR #1696 — SLD journey; cross-discipline steps remain separately owned |
| EJ-20 | Engineer Journey; criterion-level mapping pending | Application project/document lifecycle, canonical commands, Core engineering state and SLD workflow | New/open, placement-to-connectivity, edit/undo/redo, save/reopen, and identity-preservation evidence | **Open — not accepted** | PR #1696 — SLD journey; cross-discipline steps remain separately owned |
| EJ-21 | Engineer Journey; criterion-level mapping pending | Application project/document lifecycle, canonical commands, Core engineering state and SLD workflow | New/open, placement-to-connectivity, edit/undo/redo, save/reopen, and identity-preservation evidence | **Open — not accepted** | PR #1696 — SLD journey; cross-discipline steps remain separately owned |
| EJ-22 | Engineer Journey; criterion-level mapping pending | Application project/document lifecycle, canonical commands, Core engineering state and SLD workflow | New/open, placement-to-connectivity, edit/undo/redo, save/reopen, and identity-preservation evidence | **Open — not accepted** | PR #1696 — SLD journey; cross-discipline steps remain separately owned |
| EJ-23 | Engineer Journey; criterion-level mapping pending | Application project/document lifecycle, canonical commands, Core engineering state and SLD workflow | New/open, placement-to-connectivity, edit/undo/redo, save/reopen, and identity-preservation evidence | **Open — not accepted** | PR #1696 — SLD journey; cross-discipline steps remain separately owned |
| EJ-24 | Engineer Journey; criterion-level mapping pending | Application project/document lifecycle, canonical commands, Core engineering state and SLD workflow | New/open, placement-to-connectivity, edit/undo/redo, save/reopen, and identity-preservation evidence | **Open — not accepted** | PR #1696 — SLD journey; cross-discipline steps remain separately owned |
| EJ-25 | Engineer Journey; criterion-level mapping pending | Application project/document lifecycle, canonical commands, Core engineering state and SLD workflow | New/open, placement-to-connectivity, edit/undo/redo, save/reopen, and identity-preservation evidence | **Open — not accepted** | PR #1696 — SLD journey; cross-discipline steps remain separately owned |
| WB-COMP-01 | Shared Workbench composition; criterion-level mapping pending | WorkspaceManager, WorkspaceDefinition/Layout, WorkspaceRealizer, EngineeringEditorHost, ControlSurfaceHost and Region composition | Independent region resize/visibility/restore, host mounting, state persistence and selection/navigation evidence | **Open — not accepted** | PR #1696 establishes SLD host contracts; shared extraction follows SLD acceptance |
| WB-COMP-02 | Shared Workbench composition; criterion-level mapping pending | WorkspaceManager, WorkspaceDefinition/Layout, WorkspaceRealizer, EngineeringEditorHost, ControlSurfaceHost and Region composition | Independent region resize/visibility/restore, host mounting, state persistence and selection/navigation evidence | **Open — not accepted** | PR #1696 establishes SLD host contracts; shared extraction follows SLD acceptance |
| WB-COMP-03 | Shared Workbench composition; criterion-level mapping pending | WorkspaceManager, WorkspaceDefinition/Layout, WorkspaceRealizer, EngineeringEditorHost, ControlSurfaceHost and Region composition | Independent region resize/visibility/restore, host mounting, state persistence and selection/navigation evidence | **Open — not accepted** | PR #1696 establishes SLD host contracts; shared extraction follows SLD acceptance |
| WB-COMP-04 | Shared Workbench composition; criterion-level mapping pending | WorkspaceManager, WorkspaceDefinition/Layout, WorkspaceRealizer, EngineeringEditorHost, ControlSurfaceHost and Region composition | Independent region resize/visibility/restore, host mounting, state persistence and selection/navigation evidence | **Open — not accepted** | PR #1696 establishes SLD host contracts; shared extraction follows SLD acceptance |
| WB-COMP-05 | Shared Workbench composition; criterion-level mapping pending | WorkspaceManager, WorkspaceDefinition/Layout, WorkspaceRealizer, EngineeringEditorHost, ControlSurfaceHost and Region composition | Independent region resize/visibility/restore, host mounting, state persistence and selection/navigation evidence | **Open — not accepted** | PR #1696 establishes SLD host contracts; shared extraction follows SLD acceptance |
| WB-COMP-06 | Shared Workbench composition; criterion-level mapping pending | WorkspaceManager, WorkspaceDefinition/Layout, WorkspaceRealizer, EngineeringEditorHost, ControlSurfaceHost and Region composition | Independent region resize/visibility/restore, host mounting, state persistence and selection/navigation evidence | **Open — not accepted** | PR #1696 establishes SLD host contracts; shared extraction follows SLD acceptance |
| WB-COMP-07 | Shared Workbench composition; criterion-level mapping pending | WorkspaceManager, WorkspaceDefinition/Layout, WorkspaceRealizer, EngineeringEditorHost, ControlSurfaceHost and Region composition | Independent region resize/visibility/restore, host mounting, state persistence and selection/navigation evidence | **Open — not accepted** | PR #1696 establishes SLD host contracts; shared extraction follows SLD acceptance |
| WB-COMP-08 | Shared Workbench composition; criterion-level mapping pending | WorkspaceManager, WorkspaceDefinition/Layout, WorkspaceRealizer, EngineeringEditorHost, ControlSurfaceHost and Region composition | Independent region resize/visibility/restore, host mounting, state persistence and selection/navigation evidence | **Open — not accepted** | PR #1696 establishes SLD host contracts; shared extraction follows SLD acceptance |
| WB-COMP-09 | Shared Workbench composition; criterion-level mapping pending | WorkspaceManager, WorkspaceDefinition/Layout, WorkspaceRealizer, EngineeringEditorHost, ControlSurfaceHost and Region composition | Independent region resize/visibility/restore, host mounting, state persistence and selection/navigation evidence | **Open — not accepted** | PR #1696 establishes SLD host contracts; shared extraction follows SLD acceptance |
| WB-COMP-10 | Shared Workbench composition; criterion-level mapping pending | WorkspaceManager, WorkspaceDefinition/Layout, WorkspaceRealizer, EngineeringEditorHost, ControlSurfaceHost and Region composition | Independent region resize/visibility/restore, host mounting, state persistence and selection/navigation evidence | **Open — not accepted** | PR #1696 establishes SLD host contracts; shared extraction follows SLD acceptance |
| WB-COMP-11 | Shared Workbench composition; criterion-level mapping pending | WorkspaceManager, WorkspaceDefinition/Layout, WorkspaceRealizer, EngineeringEditorHost, ControlSurfaceHost and Region composition | Independent region resize/visibility/restore, host mounting, state persistence and selection/navigation evidence | **Open — not accepted** | PR #1696 establishes SLD host contracts; shared extraction follows SLD acceptance |
| WB-COMP-12 | Shared Workbench composition; criterion-level mapping pending | WorkspaceManager, WorkspaceDefinition/Layout, WorkspaceRealizer, EngineeringEditorHost, ControlSurfaceHost and Region composition | Independent region resize/visibility/restore, host mounting, state persistence and selection/navigation evidence | **Open — not accepted** | PR #1696 establishes SLD host contracts; shared extraction follows SLD acceptance |
| WB-COMP-13 | Shared Workbench composition; criterion-level mapping pending | WorkspaceManager, WorkspaceDefinition/Layout, WorkspaceRealizer, EngineeringEditorHost, ControlSurfaceHost and Region composition | Independent region resize/visibility/restore, host mounting, state persistence and selection/navigation evidence | **Open — not accepted** | PR #1696 establishes SLD host contracts; shared extraction follows SLD acceptance |
| WB-COMP-14 | Shared Workbench composition; criterion-level mapping pending | WorkspaceManager, WorkspaceDefinition/Layout, WorkspaceRealizer, EngineeringEditorHost, ControlSurfaceHost and Region composition | Independent region resize/visibility/restore, host mounting, state persistence and selection/navigation evidence | **Open — not accepted** | PR #1696 establishes SLD host contracts; shared extraction follows SLD acceptance |
| WB-COMP-15 | Shared Workbench composition; criterion-level mapping pending | WorkspaceManager, WorkspaceDefinition/Layout, WorkspaceRealizer, EngineeringEditorHost, ControlSurfaceHost and Region composition | Independent region resize/visibility/restore, host mounting, state persistence and selection/navigation evidence | **Open — not accepted** | PR #1696 establishes SLD host contracts; shared extraction follows SLD acceptance |
| SLD-WB-01 | SLD Workbench; criterion-level mapping pending | ToolDefinition, UIActionRouter, CanvasComposition, SLDController, DocumentManager and SLD Application/Core services | Executed SLD editor, tool, canvas, connection, insertion, persistence and diagnostic workflows | **Open — not accepted** | PR #1696 |
| SLD-WB-02 | SLD Workbench; criterion-level mapping pending | ToolDefinition, UIActionRouter, CanvasComposition, SLDController, DocumentManager and SLD Application/Core services | Executed SLD editor, tool, canvas, connection, insertion, persistence and diagnostic workflows | **Open — not accepted** | PR #1696 |
| SLD-WB-03 | SLD Workbench; criterion-level mapping pending | ToolDefinition, UIActionRouter, CanvasComposition, SLDController, DocumentManager and SLD Application/Core services | Executed SLD editor, tool, canvas, connection, insertion, persistence and diagnostic workflows | **Open — not accepted** | PR #1696 |
| SLD-WB-04 | SLD Workbench; criterion-level mapping pending | ToolDefinition, UIActionRouter, CanvasComposition, SLDController, DocumentManager and SLD Application/Core services | Executed SLD editor, tool, canvas, connection, insertion, persistence and diagnostic workflows | **Open — not accepted** | PR #1696 |
| SLD-WB-05 | SLD Workbench; criterion-level mapping pending | ToolDefinition, UIActionRouter, CanvasComposition, SLDController, DocumentManager and SLD Application/Core services | Executed SLD editor, tool, canvas, connection, insertion, persistence and diagnostic workflows | **Open — not accepted** | PR #1696 |
| SLD-WB-06 | SLD Workbench; criterion-level mapping pending | ToolDefinition, UIActionRouter, CanvasComposition, SLDController, DocumentManager and SLD Application/Core services | Executed SLD editor, tool, canvas, connection, insertion, persistence and diagnostic workflows | **Open — not accepted** | PR #1696 |
| SLD-WB-07 | SLD Workbench; criterion-level mapping pending | ToolDefinition, UIActionRouter, CanvasComposition, SLDController, DocumentManager and SLD Application/Core services | Executed SLD editor, tool, canvas, connection, insertion, persistence and diagnostic workflows | **Open — not accepted** | PR #1696 |
| SLD-WB-08 | SLD Workbench; criterion-level mapping pending | ToolDefinition, UIActionRouter, CanvasComposition, SLDController, DocumentManager and SLD Application/Core services | Executed SLD editor, tool, canvas, connection, insertion, persistence and diagnostic workflows | **Open — not accepted** | PR #1696 |
| SLD-WB-09 | SLD Workbench; criterion-level mapping pending | ToolDefinition, UIActionRouter, CanvasComposition, SLDController, DocumentManager and SLD Application/Core services | Executed SLD editor, tool, canvas, connection, insertion, persistence and diagnostic workflows | **Open — not accepted** | PR #1696 |
| SLD-WB-10 | SLD Workbench; criterion-level mapping pending | ToolDefinition, UIActionRouter, CanvasComposition, SLDController, DocumentManager and SLD Application/Core services | Executed SLD editor, tool, canvas, connection, insertion, persistence and diagnostic workflows | **Open — not accepted** | PR #1696 |
| SLD-WB-11 | SLD Workbench; criterion-level mapping pending | ToolDefinition, UIActionRouter, CanvasComposition, SLDController, DocumentManager and SLD Application/Core services | Executed SLD editor, tool, canvas, connection, insertion, persistence and diagnostic workflows | **Open — not accepted** | PR #1696 |
| SLD-WB-12 | SLD Workbench; criterion-level mapping pending | ToolDefinition, UIActionRouter, CanvasComposition, SLDController, DocumentManager and SLD Application/Core services | Executed SLD editor, tool, canvas, connection, insertion, persistence and diagnostic workflows | **Open — not accepted** | PR #1696 |
| SLD-WB-13 | SLD Workbench; criterion-level mapping pending | ToolDefinition, UIActionRouter, CanvasComposition, SLDController, DocumentManager and SLD Application/Core services | Executed SLD editor, tool, canvas, connection, insertion, persistence and diagnostic workflows | **Open — not accepted** | PR #1696 |
| SLD-WB-14 | SLD Workbench; criterion-level mapping pending | ToolDefinition, UIActionRouter, CanvasComposition, SLDController, DocumentManager and SLD Application/Core services | Executed SLD editor, tool, canvas, connection, insertion, persistence and diagnostic workflows | **Open — not accepted** | PR #1696 |
| SLD-WB-15 | SLD Workbench; criterion-level mapping pending | ToolDefinition, UIActionRouter, CanvasComposition, SLDController, DocumentManager and SLD Application/Core services | Executed SLD editor, tool, canvas, connection, insertion, persistence and diagnostic workflows | **Open — not accepted** | PR #1696 |
| SLD-WB-16 | SLD Workbench; criterion-level mapping pending | ToolDefinition, UIActionRouter, CanvasComposition, SLDController, DocumentManager and SLD Application/Core services | Executed SLD editor, tool, canvas, connection, insertion, persistence and diagnostic workflows | **Open — not accepted** | PR #1696 |
| SLD-WB-17 | SLD Workbench; criterion-level mapping pending | ToolDefinition, UIActionRouter, CanvasComposition, SLDController, DocumentManager and SLD Application/Core services | Executed SLD editor, tool, canvas, connection, insertion, persistence and diagnostic workflows | **Open — not accepted** | PR #1696 |
| INS-01 | Engineering Inspector; criterion-level mapping pending | SelectionProjectionCoordinator, Application read models, PropertiesPanelWidget and immutable update commands | Equipment selection matrix, ratings/terminals/connectivity/associations, valid/invalid edits, cancel, undo/redo and refresh | **Open — not accepted** | PR #1696 |
| INS-02 | Engineering Inspector; criterion-level mapping pending | SelectionProjectionCoordinator, Application read models, PropertiesPanelWidget and immutable update commands | Equipment selection matrix, ratings/terminals/connectivity/associations, valid/invalid edits, cancel, undo/redo and refresh | **Open — not accepted** | PR #1696 |
| INS-03 | Engineering Inspector; criterion-level mapping pending | SelectionProjectionCoordinator, Application read models, PropertiesPanelWidget and immutable update commands | Equipment selection matrix, ratings/terminals/connectivity/associations, valid/invalid edits, cancel, undo/redo and refresh | **Open — not accepted** | PR #1696 |
| INS-04 | Engineering Inspector; criterion-level mapping pending | SelectionProjectionCoordinator, Application read models, PropertiesPanelWidget and immutable update commands | Equipment selection matrix, ratings/terminals/connectivity/associations, valid/invalid edits, cancel, undo/redo and refresh | **Open — not accepted** | PR #1696 |
| INS-05 | Engineering Inspector; criterion-level mapping pending | SelectionProjectionCoordinator, Application read models, PropertiesPanelWidget and immutable update commands | Equipment selection matrix, ratings/terminals/connectivity/associations, valid/invalid edits, cancel, undo/redo and refresh | **Open — not accepted** | PR #1696 |
| INS-06 | Engineering Inspector; criterion-level mapping pending | SelectionProjectionCoordinator, Application read models, PropertiesPanelWidget and immutable update commands | Equipment selection matrix, ratings/terminals/connectivity/associations, valid/invalid edits, cancel, undo/redo and refresh | **Open — not accepted** | PR #1696 |
| INS-07 | Engineering Inspector; criterion-level mapping pending | SelectionProjectionCoordinator, Application read models, PropertiesPanelWidget and immutable update commands | Equipment selection matrix, ratings/terminals/connectivity/associations, valid/invalid edits, cancel, undo/redo and refresh | **Open — not accepted** | PR #1696 |
| INS-08 | Engineering Inspector; criterion-level mapping pending | SelectionProjectionCoordinator, Application read models, PropertiesPanelWidget and immutable update commands | Equipment selection matrix, ratings/terminals/connectivity/associations, valid/invalid edits, cancel, undo/redo and refresh | **Open — not accepted** | PR #1696 |
| INS-09 | Engineering Inspector; criterion-level mapping pending | SelectionProjectionCoordinator, Application read models, PropertiesPanelWidget and immutable update commands | Equipment selection matrix, ratings/terminals/connectivity/associations, valid/invalid edits, cancel, undo/redo and refresh | **Open — not accepted** | PR #1696 |
| INS-10 | Engineering Inspector; criterion-level mapping pending | SelectionProjectionCoordinator, Application read models, PropertiesPanelWidget and immutable update commands | Equipment selection matrix, ratings/terminals/connectivity/associations, valid/invalid edits, cancel, undo/redo and refresh | **Open — not accepted** | PR #1696 |
| INS-11 | Engineering Inspector; criterion-level mapping pending | SelectionProjectionCoordinator, Application read models, PropertiesPanelWidget and immutable update commands | Equipment selection matrix, ratings/terminals/connectivity/associations, valid/invalid edits, cancel, undo/redo and refresh | **Open — not accepted** | PR #1696 |
| INS-12 | Engineering Inspector; criterion-level mapping pending | SelectionProjectionCoordinator, Application read models, PropertiesPanelWidget and immutable update commands | Equipment selection matrix, ratings/terminals/connectivity/associations, valid/invalid edits, cancel, undo/redo and refresh | **Open — not accepted** | PR #1696 |
| INS-13 | Engineering Inspector; criterion-level mapping pending | SelectionProjectionCoordinator, Application read models, PropertiesPanelWidget and immutable update commands | Equipment selection matrix, ratings/terminals/connectivity/associations, valid/invalid edits, cancel, undo/redo and refresh | **Open — not accepted** | PR #1696 |
| INS-14 | Engineering Inspector; criterion-level mapping pending | SelectionProjectionCoordinator, Application read models, PropertiesPanelWidget and immutable update commands | Equipment selection matrix, ratings/terminals/connectivity/associations, valid/invalid edits, cancel, undo/redo and refresh | **Open — not accepted** | PR #1696 |
| INS-15 | Engineering Inspector; criterion-level mapping pending | SelectionProjectionCoordinator, Application read models, PropertiesPanelWidget and immutable update commands | Equipment selection matrix, ratings/terminals/connectivity/associations, valid/invalid edits, cancel, undo/redo and refresh | **Open — not accepted** | PR #1696 |
| INS-16 | Engineering Inspector; criterion-level mapping pending | SelectionProjectionCoordinator, Application read models, PropertiesPanelWidget and immutable update commands | Equipment selection matrix, ratings/terminals/connectivity/associations, valid/invalid edits, cancel, undo/redo and refresh | **Open — not accepted** | PR #1696 |
| INS-17 | Engineering Inspector; criterion-level mapping pending | SelectionProjectionCoordinator, Application read models, PropertiesPanelWidget and immutable update commands | Equipment selection matrix, ratings/terminals/connectivity/associations, valid/invalid edits, cancel, undo/redo and refresh | **Open — not accepted** | PR #1696 |
| INS-18 | Engineering Inspector; criterion-level mapping pending | SelectionProjectionCoordinator, Application read models, PropertiesPanelWidget and immutable update commands | Equipment selection matrix, ratings/terminals/connectivity/associations, valid/invalid edits, cancel, undo/redo and refresh | **Open — not accepted** | PR #1696 |
| INS-19 | Engineering Inspector; criterion-level mapping pending | SelectionProjectionCoordinator, Application read models, PropertiesPanelWidget and immutable update commands | Equipment selection matrix, ratings/terminals/connectivity/associations, valid/invalid edits, cancel, undo/redo and refresh | **Open — not accepted** | PR #1696 |
| INS-20 | Engineering Inspector; criterion-level mapping pending | SelectionProjectionCoordinator, Application read models, PropertiesPanelWidget and immutable update commands | Equipment selection matrix, ratings/terminals/connectivity/associations, valid/invalid edits, cancel, undo/redo and refresh | **Open — not accepted** | PR #1696 |
| DIAG-01 | Engineering Diagnostics; criterion-level mapping pending | Core validators, Application diagnostic/event/read-model services and Messages navigation | Stable code/severity/evidence/target identity, exact navigation, stale-state invalidation and failure-path tests | **Open — not accepted** | PR #1696 |
| DIAG-02 | Engineering Diagnostics; criterion-level mapping pending | Core validators, Application diagnostic/event/read-model services and Messages navigation | Stable code/severity/evidence/target identity, exact navigation, stale-state invalidation and failure-path tests | **Open — not accepted** | PR #1696 |
| DIAG-03 | Engineering Diagnostics; criterion-level mapping pending | Core validators, Application diagnostic/event/read-model services and Messages navigation | Stable code/severity/evidence/target identity, exact navigation, stale-state invalidation and failure-path tests | **Open — not accepted** | PR #1696 |
| DIAG-04 | Engineering Diagnostics; criterion-level mapping pending | Core validators, Application diagnostic/event/read-model services and Messages navigation | Stable code/severity/evidence/target identity, exact navigation, stale-state invalidation and failure-path tests | **Open — not accepted** | PR #1696 |
| DIAG-05 | Engineering Diagnostics; criterion-level mapping pending | Core validators, Application diagnostic/event/read-model services and Messages navigation | Stable code/severity/evidence/target identity, exact navigation, stale-state invalidation and failure-path tests | **Open — not accepted** | PR #1696 |
| DIAG-06 | Engineering Diagnostics; criterion-level mapping pending | Core validators, Application diagnostic/event/read-model services and Messages navigation | Stable code/severity/evidence/target identity, exact navigation, stale-state invalidation and failure-path tests | **Open — not accepted** | PR #1696 |
| DIAG-07 | Engineering Diagnostics; criterion-level mapping pending | Core validators, Application diagnostic/event/read-model services and Messages navigation | Stable code/severity/evidence/target identity, exact navigation, stale-state invalidation and failure-path tests | **Open — not accepted** | PR #1696 |
| DIAG-08 | Engineering Diagnostics; criterion-level mapping pending | Core validators, Application diagnostic/event/read-model services and Messages navigation | Stable code/severity/evidence/target identity, exact navigation, stale-state invalidation and failure-path tests | **Open — not accepted** | PR #1696 |
| DIAG-09 | Engineering Diagnostics; criterion-level mapping pending | Core validators, Application diagnostic/event/read-model services and Messages navigation | Stable code/severity/evidence/target identity, exact navigation, stale-state invalidation and failure-path tests | **Open — not accepted** | PR #1696 |
| DIAG-10 | Engineering Diagnostics; criterion-level mapping pending | Core validators, Application diagnostic/event/read-model services and Messages navigation | Stable code/severity/evidence/target identity, exact navigation, stale-state invalidation and failure-path tests | **Open — not accepted** | PR #1696 |
| DIAG-11 | Engineering Diagnostics; criterion-level mapping pending | Core validators, Application diagnostic/event/read-model services and Messages navigation | Stable code/severity/evidence/target identity, exact navigation, stale-state invalidation and failure-path tests | **Open — not accepted** | PR #1696 |
| DIAG-12 | Engineering Diagnostics; criterion-level mapping pending | Core validators, Application diagnostic/event/read-model services and Messages navigation | Stable code/severity/evidence/target identity, exact navigation, stale-state invalidation and failure-path tests | **Open — not accepted** | PR #1696 |
| DIAG-13 | Engineering Diagnostics; criterion-level mapping pending | Core validators, Application diagnostic/event/read-model services and Messages navigation | Stable code/severity/evidence/target identity, exact navigation, stale-state invalidation and failure-path tests | **Open — not accepted** | PR #1696 |
| DIAG-14 | Engineering Diagnostics; criterion-level mapping pending | Core validators, Application diagnostic/event/read-model services and Messages navigation | Stable code/severity/evidence/target identity, exact navigation, stale-state invalidation and failure-path tests | **Open — not accepted** | PR #1696 |
| DIAG-15 | Engineering Diagnostics; criterion-level mapping pending | Core validators, Application diagnostic/event/read-model services and Messages navigation | Stable code/severity/evidence/target identity, exact navigation, stale-state invalidation and failure-path tests | **Open — not accepted** | PR #1696 |
| DIAG-16 | Engineering Diagnostics; criterion-level mapping pending | Core validators, Application diagnostic/event/read-model services and Messages navigation | Stable code/severity/evidence/target identity, exact navigation, stale-state invalidation and failure-path tests | **Open — not accepted** | PR #1696 |
| DIAG-17 | Engineering Diagnostics; criterion-level mapping pending | Core validators, Application diagnostic/event/read-model services and Messages navigation | Stable code/severity/evidence/target identity, exact navigation, stale-state invalidation and failure-path tests | **Open — not accepted** | PR #1696 |
| DIAG-18 | Engineering Diagnostics; criterion-level mapping pending | Core validators, Application diagnostic/event/read-model services and Messages navigation | Stable code/severity/evidence/target identity, exact navigation, stale-state invalidation and failure-path tests | **Open — not accepted** | PR #1696 |
| DIAG-19 | Engineering Diagnostics; criterion-level mapping pending | Core validators, Application diagnostic/event/read-model services and Messages navigation | Stable code/severity/evidence/target identity, exact navigation, stale-state invalidation and failure-path tests | **Open — not accepted** | PR #1696 |
| DIAG-20 | Engineering Diagnostics; criterion-level mapping pending | Core validators, Application diagnostic/event/read-model services and Messages navigation | Stable code/severity/evidence/target identity, exact navigation, stale-state invalidation and failure-path tests | **Open — not accepted** | PR #1696 |
| DIAG-21 | Engineering Diagnostics; criterion-level mapping pending | Core validators, Application diagnostic/event/read-model services and Messages navigation | Stable code/severity/evidence/target identity, exact navigation, stale-state invalidation and failure-path tests | **Open — not accepted** | PR #1696 |
| DIAG-22 | Engineering Diagnostics; criterion-level mapping pending | Core validators, Application diagnostic/event/read-model services and Messages navigation | Stable code/severity/evidence/target identity, exact navigation, stale-state invalidation and failure-path tests | **Open — not accepted** | PR #1696 |
| CTRL-01 | Control Workbench; criterion-level mapping pending | Future Control document/schema, signal and I/O identity, bindings, logic validation and execution services | Separate Control acceptance suite; SLD association visibility is not acceptance | **Open — not accepted** | Separate Control PR — deferred |
| CTRL-02 | Control Workbench; criterion-level mapping pending | Future Control document/schema, signal and I/O identity, bindings, logic validation and execution services | Separate Control acceptance suite; SLD association visibility is not acceptance | **Open — not accepted** | Separate Control PR — deferred |
| CTRL-03 | Control Workbench; criterion-level mapping pending | Future Control document/schema, signal and I/O identity, bindings, logic validation and execution services | Separate Control acceptance suite; SLD association visibility is not acceptance | **Open — not accepted** | Separate Control PR — deferred |
| CTRL-04 | Control Workbench; criterion-level mapping pending | Future Control document/schema, signal and I/O identity, bindings, logic validation and execution services | Separate Control acceptance suite; SLD association visibility is not acceptance | **Open — not accepted** | Separate Control PR — deferred |
| CTRL-05 | Control Workbench; criterion-level mapping pending | Future Control document/schema, signal and I/O identity, bindings, logic validation and execution services | Separate Control acceptance suite; SLD association visibility is not acceptance | **Open — not accepted** | Separate Control PR — deferred |
| CTRL-06 | Control Workbench; criterion-level mapping pending | Future Control document/schema, signal and I/O identity, bindings, logic validation and execution services | Separate Control acceptance suite; SLD association visibility is not acceptance | **Open — not accepted** | Separate Control PR — deferred |
| CTRL-07 | Control Workbench; criterion-level mapping pending | Future Control document/schema, signal and I/O identity, bindings, logic validation and execution services | Separate Control acceptance suite; SLD association visibility is not acceptance | **Open — not accepted** | Separate Control PR — deferred |
| CTRL-08 | Control Workbench; criterion-level mapping pending | Future Control document/schema, signal and I/O identity, bindings, logic validation and execution services | Separate Control acceptance suite; SLD association visibility is not acceptance | **Open — not accepted** | Separate Control PR — deferred |
| CTRL-09 | Control Workbench; criterion-level mapping pending | Future Control document/schema, signal and I/O identity, bindings, logic validation and execution services | Separate Control acceptance suite; SLD association visibility is not acceptance | **Open — not accepted** | Separate Control PR — deferred |
| CTRL-10 | Control Workbench; criterion-level mapping pending | Future Control document/schema, signal and I/O identity, bindings, logic validation and execution services | Separate Control acceptance suite; SLD association visibility is not acceptance | **Open — not accepted** | Separate Control PR — deferred |
| CTRL-11 | Control Workbench; criterion-level mapping pending | Future Control document/schema, signal and I/O identity, bindings, logic validation and execution services | Separate Control acceptance suite; SLD association visibility is not acceptance | **Open — not accepted** | Separate Control PR — deferred |
| CTRL-12 | Control Workbench; criterion-level mapping pending | Future Control document/schema, signal and I/O identity, bindings, logic validation and execution services | Separate Control acceptance suite; SLD association visibility is not acceptance | **Open — not accepted** | Separate Control PR — deferred |
| CTRL-13 | Control Workbench; criterion-level mapping pending | Future Control document/schema, signal and I/O identity, bindings, logic validation and execution services | Separate Control acceptance suite; SLD association visibility is not acceptance | **Open — not accepted** | Separate Control PR — deferred |
| CTRL-14 | Control Workbench; criterion-level mapping pending | Future Control document/schema, signal and I/O identity, bindings, logic validation and execution services | Separate Control acceptance suite; SLD association visibility is not acceptance | **Open — not accepted** | Separate Control PR — deferred |
| CTRL-15 | Control Workbench; criterion-level mapping pending | Future Control document/schema, signal and I/O identity, bindings, logic validation and execution services | Separate Control acceptance suite; SLD association visibility is not acceptance | **Open — not accepted** | Separate Control PR — deferred |
| CTRL-16 | Control Workbench; criterion-level mapping pending | Future Control document/schema, signal and I/O identity, bindings, logic validation and execution services | Separate Control acceptance suite; SLD association visibility is not acceptance | **Open — not accepted** | Separate Control PR — deferred |
| CTRL-17 | Control Workbench; criterion-level mapping pending | Future Control document/schema, signal and I/O identity, bindings, logic validation and execution services | Separate Control acceptance suite; SLD association visibility is not acceptance | **Open — not accepted** | Separate Control PR — deferred |
| CTRL-18 | Control Workbench; criterion-level mapping pending | Future Control document/schema, signal and I/O identity, bindings, logic validation and execution services | Separate Control acceptance suite; SLD association visibility is not acceptance | **Open — not accepted** | Separate Control PR — deferred |
| CTRL-19 | Control Workbench; criterion-level mapping pending | Future Control document/schema, signal and I/O identity, bindings, logic validation and execution services | Separate Control acceptance suite; SLD association visibility is not acceptance | **Open — not accepted** | Separate Control PR — deferred |
| CTRL-20 | Control Workbench; criterion-level mapping pending | Future Control document/schema, signal and I/O identity, bindings, logic validation and execution services | Separate Control acceptance suite; SLD association visibility is not acceptance | **Open — not accepted** | Separate Control PR — deferred |
| PROT-UI-01 | Protection Workbench; criterion-level mapping pending | Future Protection scheme/zone/relay/element model, measurement bindings, settings, coordination and trip-path services | Separate Protection acceptance suite; Inspector association visibility is not acceptance | **Open — not accepted** | Separate Protection PR — deferred |
| PROT-UI-02 | Protection Workbench; criterion-level mapping pending | Future Protection scheme/zone/relay/element model, measurement bindings, settings, coordination and trip-path services | Separate Protection acceptance suite; Inspector association visibility is not acceptance | **Open — not accepted** | Separate Protection PR — deferred |
| PROT-UI-03 | Protection Workbench; criterion-level mapping pending | Future Protection scheme/zone/relay/element model, measurement bindings, settings, coordination and trip-path services | Separate Protection acceptance suite; Inspector association visibility is not acceptance | **Open — not accepted** | Separate Protection PR — deferred |
| PROT-UI-04 | Protection Workbench; criterion-level mapping pending | Future Protection scheme/zone/relay/element model, measurement bindings, settings, coordination and trip-path services | Separate Protection acceptance suite; Inspector association visibility is not acceptance | **Open — not accepted** | Separate Protection PR — deferred |
| PROT-UI-05 | Protection Workbench; criterion-level mapping pending | Future Protection scheme/zone/relay/element model, measurement bindings, settings, coordination and trip-path services | Separate Protection acceptance suite; Inspector association visibility is not acceptance | **Open — not accepted** | Separate Protection PR — deferred |
| PROT-UI-06 | Protection Workbench; criterion-level mapping pending | Future Protection scheme/zone/relay/element model, measurement bindings, settings, coordination and trip-path services | Separate Protection acceptance suite; Inspector association visibility is not acceptance | **Open — not accepted** | Separate Protection PR — deferred |
| PROT-UI-07 | Protection Workbench; criterion-level mapping pending | Future Protection scheme/zone/relay/element model, measurement bindings, settings, coordination and trip-path services | Separate Protection acceptance suite; Inspector association visibility is not acceptance | **Open — not accepted** | Separate Protection PR — deferred |
| PROT-UI-08 | Protection Workbench; criterion-level mapping pending | Future Protection scheme/zone/relay/element model, measurement bindings, settings, coordination and trip-path services | Separate Protection acceptance suite; Inspector association visibility is not acceptance | **Open — not accepted** | Separate Protection PR — deferred |
| PROT-UI-09 | Protection Workbench; criterion-level mapping pending | Future Protection scheme/zone/relay/element model, measurement bindings, settings, coordination and trip-path services | Separate Protection acceptance suite; Inspector association visibility is not acceptance | **Open — not accepted** | Separate Protection PR — deferred |
| PROT-UI-10 | Protection Workbench; criterion-level mapping pending | Future Protection scheme/zone/relay/element model, measurement bindings, settings, coordination and trip-path services | Separate Protection acceptance suite; Inspector association visibility is not acceptance | **Open — not accepted** | Separate Protection PR — deferred |
| PROT-UI-11 | Protection Workbench; criterion-level mapping pending | Future Protection scheme/zone/relay/element model, measurement bindings, settings, coordination and trip-path services | Separate Protection acceptance suite; Inspector association visibility is not acceptance | **Open — not accepted** | Separate Protection PR — deferred |
| PROT-UI-12 | Protection Workbench; criterion-level mapping pending | Future Protection scheme/zone/relay/element model, measurement bindings, settings, coordination and trip-path services | Separate Protection acceptance suite; Inspector association visibility is not acceptance | **Open — not accepted** | Separate Protection PR — deferred |
| PROT-UI-13 | Protection Workbench; criterion-level mapping pending | Future Protection scheme/zone/relay/element model, measurement bindings, settings, coordination and trip-path services | Separate Protection acceptance suite; Inspector association visibility is not acceptance | **Open — not accepted** | Separate Protection PR — deferred |
| PROT-UI-14 | Protection Workbench; criterion-level mapping pending | Future Protection scheme/zone/relay/element model, measurement bindings, settings, coordination and trip-path services | Separate Protection acceptance suite; Inspector association visibility is not acceptance | **Open — not accepted** | Separate Protection PR — deferred |
| PROT-UI-15 | Protection Workbench; criterion-level mapping pending | Future Protection scheme/zone/relay/element model, measurement bindings, settings, coordination and trip-path services | Separate Protection acceptance suite; Inspector association visibility is not acceptance | **Open — not accepted** | Separate Protection PR — deferred |
| PROT-UI-16 | Protection Workbench; criterion-level mapping pending | Future Protection scheme/zone/relay/element model, measurement bindings, settings, coordination and trip-path services | Separate Protection acceptance suite; Inspector association visibility is not acceptance | **Open — not accepted** | Separate Protection PR — deferred |
| PROT-UI-17 | Protection Workbench; criterion-level mapping pending | Future Protection scheme/zone/relay/element model, measurement bindings, settings, coordination and trip-path services | Separate Protection acceptance suite; Inspector association visibility is not acceptance | **Open — not accepted** | Separate Protection PR — deferred |
| PROT-UI-18 | Protection Workbench; criterion-level mapping pending | Future Protection scheme/zone/relay/element model, measurement bindings, settings, coordination and trip-path services | Separate Protection acceptance suite; Inspector association visibility is not acceptance | **Open — not accepted** | Separate Protection PR — deferred |
| PROT-UI-19 | Protection Workbench; criterion-level mapping pending | Future Protection scheme/zone/relay/element model, measurement bindings, settings, coordination and trip-path services | Separate Protection acceptance suite; Inspector association visibility is not acceptance | **Open — not accepted** | Separate Protection PR — deferred |
| PROT-UI-20 | Protection Workbench; criterion-level mapping pending | Future Protection scheme/zone/relay/element model, measurement bindings, settings, coordination and trip-path services | Separate Protection acceptance suite; Inspector association visibility is not acceptance | **Open — not accepted** | Separate Protection PR — deferred |
| STUDY-01 | Studies Workbench; criterion-level mapping pending | Future versioned Study Cases, solver/provider contracts, immutable requests/results and provenance | Separate Studies acceptance suite including stale/partial/failed/cancelled states and report evidence | **Open — not accepted** | Separate Studies PR — deferred |
| STUDY-02 | Studies Workbench; criterion-level mapping pending | Future versioned Study Cases, solver/provider contracts, immutable requests/results and provenance | Separate Studies acceptance suite including stale/partial/failed/cancelled states and report evidence | **Open — not accepted** | Separate Studies PR — deferred |
| STUDY-03 | Studies Workbench; criterion-level mapping pending | Future versioned Study Cases, solver/provider contracts, immutable requests/results and provenance | Separate Studies acceptance suite including stale/partial/failed/cancelled states and report evidence | **Open — not accepted** | Separate Studies PR — deferred |
| STUDY-04 | Studies Workbench; criterion-level mapping pending | Future versioned Study Cases, solver/provider contracts, immutable requests/results and provenance | Separate Studies acceptance suite including stale/partial/failed/cancelled states and report evidence | **Open — not accepted** | Separate Studies PR — deferred |
| STUDY-05 | Studies Workbench; criterion-level mapping pending | Future versioned Study Cases, solver/provider contracts, immutable requests/results and provenance | Separate Studies acceptance suite including stale/partial/failed/cancelled states and report evidence | **Open — not accepted** | Separate Studies PR — deferred |
| STUDY-06 | Studies Workbench; criterion-level mapping pending | Future versioned Study Cases, solver/provider contracts, immutable requests/results and provenance | Separate Studies acceptance suite including stale/partial/failed/cancelled states and report evidence | **Open — not accepted** | Separate Studies PR — deferred |
| STUDY-07 | Studies Workbench; criterion-level mapping pending | Future versioned Study Cases, solver/provider contracts, immutable requests/results and provenance | Separate Studies acceptance suite including stale/partial/failed/cancelled states and report evidence | **Open — not accepted** | Separate Studies PR — deferred |
| STUDY-08 | Studies Workbench; criterion-level mapping pending | Future versioned Study Cases, solver/provider contracts, immutable requests/results and provenance | Separate Studies acceptance suite including stale/partial/failed/cancelled states and report evidence | **Open — not accepted** | Separate Studies PR — deferred |
| STUDY-09 | Studies Workbench; criterion-level mapping pending | Future versioned Study Cases, solver/provider contracts, immutable requests/results and provenance | Separate Studies acceptance suite including stale/partial/failed/cancelled states and report evidence | **Open — not accepted** | Separate Studies PR — deferred |
| STUDY-10 | Studies Workbench; criterion-level mapping pending | Future versioned Study Cases, solver/provider contracts, immutable requests/results and provenance | Separate Studies acceptance suite including stale/partial/failed/cancelled states and report evidence | **Open — not accepted** | Separate Studies PR — deferred |
| STUDY-11 | Studies Workbench; criterion-level mapping pending | Future versioned Study Cases, solver/provider contracts, immutable requests/results and provenance | Separate Studies acceptance suite including stale/partial/failed/cancelled states and report evidence | **Open — not accepted** | Separate Studies PR — deferred |
| STUDY-12 | Studies Workbench; criterion-level mapping pending | Future versioned Study Cases, solver/provider contracts, immutable requests/results and provenance | Separate Studies acceptance suite including stale/partial/failed/cancelled states and report evidence | **Open — not accepted** | Separate Studies PR — deferred |
| STUDY-13 | Studies Workbench; criterion-level mapping pending | Future versioned Study Cases, solver/provider contracts, immutable requests/results and provenance | Separate Studies acceptance suite including stale/partial/failed/cancelled states and report evidence | **Open — not accepted** | Separate Studies PR — deferred |
| STUDY-14 | Studies Workbench; criterion-level mapping pending | Future versioned Study Cases, solver/provider contracts, immutable requests/results and provenance | Separate Studies acceptance suite including stale/partial/failed/cancelled states and report evidence | **Open — not accepted** | Separate Studies PR — deferred |
| STUDY-15 | Studies Workbench; criterion-level mapping pending | Future versioned Study Cases, solver/provider contracts, immutable requests/results and provenance | Separate Studies acceptance suite including stale/partial/failed/cancelled states and report evidence | **Open — not accepted** | Separate Studies PR — deferred |
| STUDY-16 | Studies Workbench; criterion-level mapping pending | Future versioned Study Cases, solver/provider contracts, immutable requests/results and provenance | Separate Studies acceptance suite including stale/partial/failed/cancelled states and report evidence | **Open — not accepted** | Separate Studies PR — deferred |
| STUDY-17 | Studies Workbench; criterion-level mapping pending | Future versioned Study Cases, solver/provider contracts, immutable requests/results and provenance | Separate Studies acceptance suite including stale/partial/failed/cancelled states and report evidence | **Open — not accepted** | Separate Studies PR — deferred |
| STUDY-18 | Studies Workbench; criterion-level mapping pending | Future versioned Study Cases, solver/provider contracts, immutable requests/results and provenance | Separate Studies acceptance suite including stale/partial/failed/cancelled states and report evidence | **Open — not accepted** | Separate Studies PR — deferred |
| STUDY-19 | Studies Workbench; criterion-level mapping pending | Future versioned Study Cases, solver/provider contracts, immutable requests/results and provenance | Separate Studies acceptance suite including stale/partial/failed/cancelled states and report evidence | **Open — not accepted** | Separate Studies PR — deferred |
| STUDY-20 | Studies Workbench; criterion-level mapping pending | Future versioned Study Cases, solver/provider contracts, immutable requests/results and provenance | Separate Studies acceptance suite including stale/partial/failed/cancelled states and report evidence | **Open — not accepted** | Separate Studies PR — deferred |
| STUDY-21 | Studies Workbench; criterion-level mapping pending | Future versioned Study Cases, solver/provider contracts, immutable requests/results and provenance | Separate Studies acceptance suite including stale/partial/failed/cancelled states and report evidence | **Open — not accepted** | Separate Studies PR — deferred |
| STUDY-22 | Studies Workbench; criterion-level mapping pending | Future versioned Study Cases, solver/provider contracts, immutable requests/results and provenance | Separate Studies acceptance suite including stale/partial/failed/cancelled states and report evidence | **Open — not accepted** | Separate Studies PR — deferred |
| STUDY-23 | Studies Workbench; criterion-level mapping pending | Future versioned Study Cases, solver/provider contracts, immutable requests/results and provenance | Separate Studies acceptance suite including stale/partial/failed/cancelled states and report evidence | **Open — not accepted** | Separate Studies PR — deferred |
| STUDY-24 | Studies Workbench; criterion-level mapping pending | Future versioned Study Cases, solver/provider contracts, immutable requests/results and provenance | Separate Studies acceptance suite including stale/partial/failed/cancelled states and report evidence | **Open — not accepted** | Separate Studies PR — deferred |
| STUDY-25 | Studies Workbench; criterion-level mapping pending | Future versioned Study Cases, solver/provider contracts, immutable requests/results and provenance | Separate Studies acceptance suite including stale/partial/failed/cancelled states and report evidence | **Open — not accepted** | Separate Studies PR — deferred |
| TR-01 | Transformer equipment study; criterion-level mapping pending | Transformer Core model, Application parameter/update services, Inspector projection and study interfaces | Transformer selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| TR-02 | Transformer equipment study; criterion-level mapping pending | Transformer Core model, Application parameter/update services, Inspector projection and study interfaces | Transformer selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| TR-03 | Transformer equipment study; criterion-level mapping pending | Transformer Core model, Application parameter/update services, Inspector projection and study interfaces | Transformer selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| TR-04 | Transformer equipment study; criterion-level mapping pending | Transformer Core model, Application parameter/update services, Inspector projection and study interfaces | Transformer selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| TR-05 | Transformer equipment study; criterion-level mapping pending | Transformer Core model, Application parameter/update services, Inspector projection and study interfaces | Transformer selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| TR-06 | Transformer equipment study; criterion-level mapping pending | Transformer Core model, Application parameter/update services, Inspector projection and study interfaces | Transformer selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| TR-07 | Transformer equipment study; criterion-level mapping pending | Transformer Core model, Application parameter/update services, Inspector projection and study interfaces | Transformer selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| TR-08 | Transformer equipment study; criterion-level mapping pending | Transformer Core model, Application parameter/update services, Inspector projection and study interfaces | Transformer selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| TR-09 | Transformer equipment study; criterion-level mapping pending | Transformer Core model, Application parameter/update services, Inspector projection and study interfaces | Transformer selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| TR-10 | Transformer equipment study; criterion-level mapping pending | Transformer Core model, Application parameter/update services, Inspector projection and study interfaces | Transformer selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| TR-11 | Transformer equipment study; criterion-level mapping pending | Transformer Core model, Application parameter/update services, Inspector projection and study interfaces | Transformer selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| TR-12 | Transformer equipment study; criterion-level mapping pending | Transformer Core model, Application parameter/update services, Inspector projection and study interfaces | Transformer selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| MOT-01 | Motor equipment study; criterion-level mapping pending | Motor Core model, Application parameter/update services, Inspector projection and study interfaces | Motor selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| MOT-02 | Motor equipment study; criterion-level mapping pending | Motor Core model, Application parameter/update services, Inspector projection and study interfaces | Motor selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| MOT-03 | Motor equipment study; criterion-level mapping pending | Motor Core model, Application parameter/update services, Inspector projection and study interfaces | Motor selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| MOT-04 | Motor equipment study; criterion-level mapping pending | Motor Core model, Application parameter/update services, Inspector projection and study interfaces | Motor selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| MOT-05 | Motor equipment study; criterion-level mapping pending | Motor Core model, Application parameter/update services, Inspector projection and study interfaces | Motor selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| MOT-06 | Motor equipment study; criterion-level mapping pending | Motor Core model, Application parameter/update services, Inspector projection and study interfaces | Motor selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| MOT-07 | Motor equipment study; criterion-level mapping pending | Motor Core model, Application parameter/update services, Inspector projection and study interfaces | Motor selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| MOT-08 | Motor equipment study; criterion-level mapping pending | Motor Core model, Application parameter/update services, Inspector projection and study interfaces | Motor selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| MOT-09 | Motor equipment study; criterion-level mapping pending | Motor Core model, Application parameter/update services, Inspector projection and study interfaces | Motor selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| MOT-10 | Motor equipment study; criterion-level mapping pending | Motor Core model, Application parameter/update services, Inspector projection and study interfaces | Motor selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| MOT-11 | Motor equipment study; criterion-level mapping pending | Motor Core model, Application parameter/update services, Inspector projection and study interfaces | Motor selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| MOT-12 | Motor equipment study; criterion-level mapping pending | Motor Core model, Application parameter/update services, Inspector projection and study interfaces | Motor selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| MOT-13 | Motor equipment study; criterion-level mapping pending | Motor Core model, Application parameter/update services, Inspector projection and study interfaces | Motor selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| MOT-14 | Motor equipment study; criterion-level mapping pending | Motor Core model, Application parameter/update services, Inspector projection and study interfaces | Motor selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| MOT-15 | Motor equipment study; criterion-level mapping pending | Motor Core model, Application parameter/update services, Inspector projection and study interfaces | Motor selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| MOT-16 | Motor equipment study; criterion-level mapping pending | Motor Core model, Application parameter/update services, Inspector projection and study interfaces | Motor selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| MOT-17 | Motor equipment study; criterion-level mapping pending | Motor Core model, Application parameter/update services, Inspector projection and study interfaces | Motor selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| MOT-18 | Motor equipment study; criterion-level mapping pending | Motor Core model, Application parameter/update services, Inspector projection and study interfaces | Motor selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| MOT-19 | Motor equipment study; criterion-level mapping pending | Motor Core model, Application parameter/update services, Inspector projection and study interfaces | Motor selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| MOT-20 | Motor equipment study; criterion-level mapping pending | Motor Core model, Application parameter/update services, Inspector projection and study interfaces | Motor selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| MOT-21 | Motor equipment study; criterion-level mapping pending | Motor Core model, Application parameter/update services, Inspector projection and study interfaces | Motor selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| MOT-22 | Motor equipment study; criterion-level mapping pending | Motor Core model, Application parameter/update services, Inspector projection and study interfaces | Motor selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| MOT-23 | Motor equipment study; criterion-level mapping pending | Motor Core model, Application parameter/update services, Inspector projection and study interfaces | Motor selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| MOT-24 | Motor equipment study; criterion-level mapping pending | Motor Core model, Application parameter/update services, Inspector projection and study interfaces | Motor selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| MOT-25 | Motor equipment study; criterion-level mapping pending | Motor Core model, Application parameter/update services, Inspector projection and study interfaces | Motor selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| MOT-26 | Motor equipment study; criterion-level mapping pending | Motor Core model, Application parameter/update services, Inspector projection and study interfaces | Motor selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| MOT-27 | Motor equipment study; criterion-level mapping pending | Motor Core model, Application parameter/update services, Inspector projection and study interfaces | Motor selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| MOT-28 | Motor equipment study; criterion-level mapping pending | Motor Core model, Application parameter/update services, Inspector projection and study interfaces | Motor selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| MOT-29 | Motor equipment study; criterion-level mapping pending | Motor Core model, Application parameter/update services, Inspector projection and study interfaces | Motor selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| MOT-30 | Motor equipment study; criterion-level mapping pending | Motor Core model, Application parameter/update services, Inspector projection and study interfaces | Motor selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| MOT-31 | Motor equipment study; criterion-level mapping pending | Motor Core model, Application parameter/update services, Inspector projection and study interfaces | Motor selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| MOT-32 | Motor equipment study; criterion-level mapping pending | Motor Core model, Application parameter/update services, Inspector projection and study interfaces | Motor selection, nameplate/rating validation, terminals, connections, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| CL-01 | Cable and Line equipment study; criterion-level mapping pending | Cable/Line Core models, Application services, Inspector projection and network connection contracts | Cable/line selection, ratings, terminals, route/connectivity, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| CL-02 | Cable and Line equipment study; criterion-level mapping pending | Cable/Line Core models, Application services, Inspector projection and network connection contracts | Cable/line selection, ratings, terminals, route/connectivity, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| CL-03 | Cable and Line equipment study; criterion-level mapping pending | Cable/Line Core models, Application services, Inspector projection and network connection contracts | Cable/line selection, ratings, terminals, route/connectivity, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| CL-04 | Cable and Line equipment study; criterion-level mapping pending | Cable/Line Core models, Application services, Inspector projection and network connection contracts | Cable/line selection, ratings, terminals, route/connectivity, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| CL-05 | Cable and Line equipment study; criterion-level mapping pending | Cable/Line Core models, Application services, Inspector projection and network connection contracts | Cable/line selection, ratings, terminals, route/connectivity, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| CL-06 | Cable and Line equipment study; criterion-level mapping pending | Cable/Line Core models, Application services, Inspector projection and network connection contracts | Cable/line selection, ratings, terminals, route/connectivity, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| CL-07 | Cable and Line equipment study; criterion-level mapping pending | Cable/Line Core models, Application services, Inspector projection and network connection contracts | Cable/line selection, ratings, terminals, route/connectivity, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| CL-08 | Cable and Line equipment study; criterion-level mapping pending | Cable/Line Core models, Application services, Inspector projection and network connection contracts | Cable/line selection, ratings, terminals, route/connectivity, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| CL-09 | Cable and Line equipment study; criterion-level mapping pending | Cable/Line Core models, Application services, Inspector projection and network connection contracts | Cable/line selection, ratings, terminals, route/connectivity, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| CL-10 | Cable and Line equipment study; criterion-level mapping pending | Cable/Line Core models, Application services, Inspector projection and network connection contracts | Cable/line selection, ratings, terminals, route/connectivity, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| CL-11 | Cable and Line equipment study; criterion-level mapping pending | Cable/Line Core models, Application services, Inspector projection and network connection contracts | Cable/line selection, ratings, terminals, route/connectivity, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| CL-12 | Cable and Line equipment study; criterion-level mapping pending | Cable/Line Core models, Application services, Inspector projection and network connection contracts | Cable/line selection, ratings, terminals, route/connectivity, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| CL-13 | Cable and Line equipment study; criterion-level mapping pending | Cable/Line Core models, Application services, Inspector projection and network connection contracts | Cable/line selection, ratings, terminals, route/connectivity, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| CL-14 | Cable and Line equipment study; criterion-level mapping pending | Cable/Line Core models, Application services, Inspector projection and network connection contracts | Cable/line selection, ratings, terminals, route/connectivity, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| CL-15 | Cable and Line equipment study; criterion-level mapping pending | Cable/Line Core models, Application services, Inspector projection and network connection contracts | Cable/line selection, ratings, terminals, route/connectivity, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| CL-16 | Cable and Line equipment study; criterion-level mapping pending | Cable/Line Core models, Application services, Inspector projection and network connection contracts | Cable/line selection, ratings, terminals, route/connectivity, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| CL-17 | Cable and Line equipment study; criterion-level mapping pending | Cable/Line Core models, Application services, Inspector projection and network connection contracts | Cable/line selection, ratings, terminals, route/connectivity, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| CL-18 | Cable and Line equipment study; criterion-level mapping pending | Cable/Line Core models, Application services, Inspector projection and network connection contracts | Cable/line selection, ratings, terminals, route/connectivity, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| CL-19 | Cable and Line equipment study; criterion-level mapping pending | Cable/Line Core models, Application services, Inspector projection and network connection contracts | Cable/line selection, ratings, terminals, route/connectivity, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| CL-20 | Cable and Line equipment study; criterion-level mapping pending | Cable/Line Core models, Application services, Inspector projection and network connection contracts | Cable/line selection, ratings, terminals, route/connectivity, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| CL-21 | Cable and Line equipment study; criterion-level mapping pending | Cable/Line Core models, Application services, Inspector projection and network connection contracts | Cable/line selection, ratings, terminals, route/connectivity, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| CL-22 | Cable and Line equipment study; criterion-level mapping pending | Cable/Line Core models, Application services, Inspector projection and network connection contracts | Cable/line selection, ratings, terminals, route/connectivity, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| CL-23 | Cable and Line equipment study; criterion-level mapping pending | Cable/Line Core models, Application services, Inspector projection and network connection contracts | Cable/line selection, ratings, terminals, route/connectivity, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| CL-24 | Cable and Line equipment study; criterion-level mapping pending | Cable/Line Core models, Application services, Inspector projection and network connection contracts | Cable/line selection, ratings, terminals, route/connectivity, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| CL-25 | Cable and Line equipment study; criterion-level mapping pending | Cable/Line Core models, Application services, Inspector projection and network connection contracts | Cable/line selection, ratings, terminals, route/connectivity, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| CL-26 | Cable and Line equipment study; criterion-level mapping pending | Cable/Line Core models, Application services, Inspector projection and network connection contracts | Cable/line selection, ratings, terminals, route/connectivity, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| CL-27 | Cable and Line equipment study; criterion-level mapping pending | Cable/Line Core models, Application services, Inspector projection and network connection contracts | Cable/line selection, ratings, terminals, route/connectivity, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| CL-28 | Cable and Line equipment study; criterion-level mapping pending | Cable/Line Core models, Application services, Inspector projection and network connection contracts | Cable/line selection, ratings, terminals, route/connectivity, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| CL-29 | Cable and Line equipment study; criterion-level mapping pending | Cable/Line Core models, Application services, Inspector projection and network connection contracts | Cable/line selection, ratings, terminals, route/connectivity, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| CL-30 | Cable and Line equipment study; criterion-level mapping pending | Cable/Line Core models, Application services, Inspector projection and network connection contracts | Cable/line selection, ratings, terminals, route/connectivity, edits and applicable study evidence | **Open — not accepted** | PR #1696 only for SLD Inspector/connection scope; study scope deferred to Studies PR |
| BUS-01 | Busbar and substation equipment study; criterion-level mapping pending | Bus Core model, Bus attachment identity, Network topology and SLD projection | Bus attachment multi-connectivity, bus-bus/bus-breaker arrangements, ratings and persistence evidence | **Open — not accepted** | PR #1696 for SLD topology; broader substation studies deferred |
| BUS-02 | Busbar and substation equipment study; criterion-level mapping pending | Bus Core model, Bus attachment identity, Network topology and SLD projection | Bus attachment multi-connectivity, bus-bus/bus-breaker arrangements, ratings and persistence evidence | **Open — not accepted** | PR #1696 for SLD topology; broader substation studies deferred |
| BUS-03 | Busbar and substation equipment study; criterion-level mapping pending | Bus Core model, Bus attachment identity, Network topology and SLD projection | Bus attachment multi-connectivity, bus-bus/bus-breaker arrangements, ratings and persistence evidence | **Open — not accepted** | PR #1696 for SLD topology; broader substation studies deferred |
| BUS-04 | Busbar and substation equipment study; criterion-level mapping pending | Bus Core model, Bus attachment identity, Network topology and SLD projection | Bus attachment multi-connectivity, bus-bus/bus-breaker arrangements, ratings and persistence evidence | **Open — not accepted** | PR #1696 for SLD topology; broader substation studies deferred |
| BUS-05 | Busbar and substation equipment study; criterion-level mapping pending | Bus Core model, Bus attachment identity, Network topology and SLD projection | Bus attachment multi-connectivity, bus-bus/bus-breaker arrangements, ratings and persistence evidence | **Open — not accepted** | PR #1696 for SLD topology; broader substation studies deferred |
| BUS-06 | Busbar and substation equipment study; criterion-level mapping pending | Bus Core model, Bus attachment identity, Network topology and SLD projection | Bus attachment multi-connectivity, bus-bus/bus-breaker arrangements, ratings and persistence evidence | **Open — not accepted** | PR #1696 for SLD topology; broader substation studies deferred |
| BUS-07 | Busbar and substation equipment study; criterion-level mapping pending | Bus Core model, Bus attachment identity, Network topology and SLD projection | Bus attachment multi-connectivity, bus-bus/bus-breaker arrangements, ratings and persistence evidence | **Open — not accepted** | PR #1696 for SLD topology; broader substation studies deferred |
| BUS-08 | Busbar and substation equipment study; criterion-level mapping pending | Bus Core model, Bus attachment identity, Network topology and SLD projection | Bus attachment multi-connectivity, bus-bus/bus-breaker arrangements, ratings and persistence evidence | **Open — not accepted** | PR #1696 for SLD topology; broader substation studies deferred |
| BUS-09 | Busbar and substation equipment study; criterion-level mapping pending | Bus Core model, Bus attachment identity, Network topology and SLD projection | Bus attachment multi-connectivity, bus-bus/bus-breaker arrangements, ratings and persistence evidence | **Open — not accepted** | PR #1696 for SLD topology; broader substation studies deferred |
| BUS-10 | Busbar and substation equipment study; criterion-level mapping pending | Bus Core model, Bus attachment identity, Network topology and SLD projection | Bus attachment multi-connectivity, bus-bus/bus-breaker arrangements, ratings and persistence evidence | **Open — not accepted** | PR #1696 for SLD topology; broader substation studies deferred |
| BUS-11 | Busbar and substation equipment study; criterion-level mapping pending | Bus Core model, Bus attachment identity, Network topology and SLD projection | Bus attachment multi-connectivity, bus-bus/bus-breaker arrangements, ratings and persistence evidence | **Open — not accepted** | PR #1696 for SLD topology; broader substation studies deferred |
| BUS-12 | Busbar and substation equipment study; criterion-level mapping pending | Bus Core model, Bus attachment identity, Network topology and SLD projection | Bus attachment multi-connectivity, bus-bus/bus-breaker arrangements, ratings and persistence evidence | **Open — not accepted** | PR #1696 for SLD topology; broader substation studies deferred |
| BUS-13 | Busbar and substation equipment study; criterion-level mapping pending | Bus Core model, Bus attachment identity, Network topology and SLD projection | Bus attachment multi-connectivity, bus-bus/bus-breaker arrangements, ratings and persistence evidence | **Open — not accepted** | PR #1696 for SLD topology; broader substation studies deferred |
| BUS-14 | Busbar and substation equipment study; criterion-level mapping pending | Bus Core model, Bus attachment identity, Network topology and SLD projection | Bus attachment multi-connectivity, bus-bus/bus-breaker arrangements, ratings and persistence evidence | **Open — not accepted** | PR #1696 for SLD topology; broader substation studies deferred |
| BUS-15 | Busbar and substation equipment study; criterion-level mapping pending | Bus Core model, Bus attachment identity, Network topology and SLD projection | Bus attachment multi-connectivity, bus-bus/bus-breaker arrangements, ratings and persistence evidence | **Open — not accepted** | PR #1696 for SLD topology; broader substation studies deferred |
| BUS-16 | Busbar and substation equipment study; criterion-level mapping pending | Bus Core model, Bus attachment identity, Network topology and SLD projection | Bus attachment multi-connectivity, bus-bus/bus-breaker arrangements, ratings and persistence evidence | **Open — not accepted** | PR #1696 for SLD topology; broader substation studies deferred |
| BUS-17 | Busbar and substation equipment study; criterion-level mapping pending | Bus Core model, Bus attachment identity, Network topology and SLD projection | Bus attachment multi-connectivity, bus-bus/bus-breaker arrangements, ratings and persistence evidence | **Open — not accepted** | PR #1696 for SLD topology; broader substation studies deferred |
| BUS-18 | Busbar and substation equipment study; criterion-level mapping pending | Bus Core model, Bus attachment identity, Network topology and SLD projection | Bus attachment multi-connectivity, bus-bus/bus-breaker arrangements, ratings and persistence evidence | **Open — not accepted** | PR #1696 for SLD topology; broader substation studies deferred |
| BUS-19 | Busbar and substation equipment study; criterion-level mapping pending | Bus Core model, Bus attachment identity, Network topology and SLD projection | Bus attachment multi-connectivity, bus-bus/bus-breaker arrangements, ratings and persistence evidence | **Open — not accepted** | PR #1696 for SLD topology; broader substation studies deferred |
| BUS-20 | Busbar and substation equipment study; criterion-level mapping pending | Bus Core model, Bus attachment identity, Network topology and SLD projection | Bus attachment multi-connectivity, bus-bus/bus-breaker arrangements, ratings and persistence evidence | **Open — not accepted** | PR #1696 for SLD topology; broader substation studies deferred |
| BUS-21 | Busbar and substation equipment study; criterion-level mapping pending | Bus Core model, Bus attachment identity, Network topology and SLD projection | Bus attachment multi-connectivity, bus-bus/bus-breaker arrangements, ratings and persistence evidence | **Open — not accepted** | PR #1696 for SLD topology; broader substation studies deferred |
| BUS-22 | Busbar and substation equipment study; criterion-level mapping pending | Bus Core model, Bus attachment identity, Network topology and SLD projection | Bus attachment multi-connectivity, bus-bus/bus-breaker arrangements, ratings and persistence evidence | **Open — not accepted** | PR #1696 for SLD topology; broader substation studies deferred |
| BUS-23 | Busbar and substation equipment study; criterion-level mapping pending | Bus Core model, Bus attachment identity, Network topology and SLD projection | Bus attachment multi-connectivity, bus-bus/bus-breaker arrangements, ratings and persistence evidence | **Open — not accepted** | PR #1696 for SLD topology; broader substation studies deferred |
| BUS-24 | Busbar and substation equipment study; criterion-level mapping pending | Bus Core model, Bus attachment identity, Network topology and SLD projection | Bus attachment multi-connectivity, bus-bus/bus-breaker arrangements, ratings and persistence evidence | **Open — not accepted** | PR #1696 for SLD topology; broader substation studies deferred |
| BUS-25 | Busbar and substation equipment study; criterion-level mapping pending | Bus Core model, Bus attachment identity, Network topology and SLD projection | Bus attachment multi-connectivity, bus-bus/bus-breaker arrangements, ratings and persistence evidence | **Open — not accepted** | PR #1696 for SLD topology; broader substation studies deferred |
| BUS-26 | Busbar and substation equipment study; criterion-level mapping pending | Bus Core model, Bus attachment identity, Network topology and SLD projection | Bus attachment multi-connectivity, bus-bus/bus-breaker arrangements, ratings and persistence evidence | **Open — not accepted** | PR #1696 for SLD topology; broader substation studies deferred |
| BUS-27 | Busbar and substation equipment study; criterion-level mapping pending | Bus Core model, Bus attachment identity, Network topology and SLD projection | Bus attachment multi-connectivity, bus-bus/bus-breaker arrangements, ratings and persistence evidence | **Open — not accepted** | PR #1696 for SLD topology; broader substation studies deferred |
| BUS-28 | Busbar and substation equipment study; criterion-level mapping pending | Bus Core model, Bus attachment identity, Network topology and SLD projection | Bus attachment multi-connectivity, bus-bus/bus-breaker arrangements, ratings and persistence evidence | **Open — not accepted** | PR #1696 for SLD topology; broader substation studies deferred |
| INST-01 | Instrumentation; criterion-level mapping pending | CT/PT/CVT Core models, InstrumentationWiringInventory/Service, MeasurementChannel read APIs and Protection binding contracts | Primary topology, secondary physical wiring, carrier/hop/accessory continuity, channel provenance, binding integrity and stale invalidation | **Open — not accepted** | PR #1696 for SLD-facing instrumentation boundary; Control/Protection consumers remain follow-on |
| INST-02 | Instrumentation; criterion-level mapping pending | CT/PT/CVT Core models, InstrumentationWiringInventory/Service, MeasurementChannel read APIs and Protection binding contracts | Primary topology, secondary physical wiring, carrier/hop/accessory continuity, channel provenance, binding integrity and stale invalidation | **Open — not accepted** | PR #1696 for SLD-facing instrumentation boundary; Control/Protection consumers remain follow-on |
| INST-03 | Instrumentation; criterion-level mapping pending | CT/PT/CVT Core models, InstrumentationWiringInventory/Service, MeasurementChannel read APIs and Protection binding contracts | Primary topology, secondary physical wiring, carrier/hop/accessory continuity, channel provenance, binding integrity and stale invalidation | **Open — not accepted** | PR #1696 for SLD-facing instrumentation boundary; Control/Protection consumers remain follow-on |
| INST-04 | Instrumentation; criterion-level mapping pending | CT/PT/CVT Core models, InstrumentationWiringInventory/Service, MeasurementChannel read APIs and Protection binding contracts | Primary topology, secondary physical wiring, carrier/hop/accessory continuity, channel provenance, binding integrity and stale invalidation | **Open — not accepted** | PR #1696 for SLD-facing instrumentation boundary; Control/Protection consumers remain follow-on |
| INST-05 | Instrumentation; criterion-level mapping pending | CT/PT/CVT Core models, InstrumentationWiringInventory/Service, MeasurementChannel read APIs and Protection binding contracts | Primary topology, secondary physical wiring, carrier/hop/accessory continuity, channel provenance, binding integrity and stale invalidation | **Open — not accepted** | PR #1696 for SLD-facing instrumentation boundary; Control/Protection consumers remain follow-on |
| INST-06 | Instrumentation; criterion-level mapping pending | CT/PT/CVT Core models, InstrumentationWiringInventory/Service, MeasurementChannel read APIs and Protection binding contracts | Primary topology, secondary physical wiring, carrier/hop/accessory continuity, channel provenance, binding integrity and stale invalidation | **Open — not accepted** | PR #1696 for SLD-facing instrumentation boundary; Control/Protection consumers remain follow-on |
| INST-07 | Instrumentation; criterion-level mapping pending | CT/PT/CVT Core models, InstrumentationWiringInventory/Service, MeasurementChannel read APIs and Protection binding contracts | Primary topology, secondary physical wiring, carrier/hop/accessory continuity, channel provenance, binding integrity and stale invalidation | **Open — not accepted** | PR #1696 for SLD-facing instrumentation boundary; Control/Protection consumers remain follow-on |
| INST-08 | Instrumentation; criterion-level mapping pending | CT/PT/CVT Core models, InstrumentationWiringInventory/Service, MeasurementChannel read APIs and Protection binding contracts | Primary topology, secondary physical wiring, carrier/hop/accessory continuity, channel provenance, binding integrity and stale invalidation | **Open — not accepted** | PR #1696 for SLD-facing instrumentation boundary; Control/Protection consumers remain follow-on |
| INST-09 | Instrumentation; criterion-level mapping pending | CT/PT/CVT Core models, InstrumentationWiringInventory/Service, MeasurementChannel read APIs and Protection binding contracts | Primary topology, secondary physical wiring, carrier/hop/accessory continuity, channel provenance, binding integrity and stale invalidation | **Open — not accepted** | PR #1696 for SLD-facing instrumentation boundary; Control/Protection consumers remain follow-on |
| INST-10 | Instrumentation; criterion-level mapping pending | CT/PT/CVT Core models, InstrumentationWiringInventory/Service, MeasurementChannel read APIs and Protection binding contracts | Primary topology, secondary physical wiring, carrier/hop/accessory continuity, channel provenance, binding integrity and stale invalidation | **Open — not accepted** | PR #1696 for SLD-facing instrumentation boundary; Control/Protection consumers remain follow-on |
| INST-11 | Instrumentation; criterion-level mapping pending | CT/PT/CVT Core models, InstrumentationWiringInventory/Service, MeasurementChannel read APIs and Protection binding contracts | Primary topology, secondary physical wiring, carrier/hop/accessory continuity, channel provenance, binding integrity and stale invalidation | **Open — not accepted** | PR #1696 for SLD-facing instrumentation boundary; Control/Protection consumers remain follow-on |
| INST-12 | Instrumentation; criterion-level mapping pending | CT/PT/CVT Core models, InstrumentationWiringInventory/Service, MeasurementChannel read APIs and Protection binding contracts | Primary topology, secondary physical wiring, carrier/hop/accessory continuity, channel provenance, binding integrity and stale invalidation | **Open — not accepted** | PR #1696 for SLD-facing instrumentation boundary; Control/Protection consumers remain follow-on |
| INST-13 | Instrumentation; criterion-level mapping pending | CT/PT/CVT Core models, InstrumentationWiringInventory/Service, MeasurementChannel read APIs and Protection binding contracts | Primary topology, secondary physical wiring, carrier/hop/accessory continuity, channel provenance, binding integrity and stale invalidation | **Open — not accepted** | PR #1696 for SLD-facing instrumentation boundary; Control/Protection consumers remain follow-on |
| INST-14 | Instrumentation; criterion-level mapping pending | CT/PT/CVT Core models, InstrumentationWiringInventory/Service, MeasurementChannel read APIs and Protection binding contracts | Primary topology, secondary physical wiring, carrier/hop/accessory continuity, channel provenance, binding integrity and stale invalidation | **Open — not accepted** | PR #1696 for SLD-facing instrumentation boundary; Control/Protection consumers remain follow-on |
| INST-15 | Instrumentation; criterion-level mapping pending | CT/PT/CVT Core models, InstrumentationWiringInventory/Service, MeasurementChannel read APIs and Protection binding contracts | Primary topology, secondary physical wiring, carrier/hop/accessory continuity, channel provenance, binding integrity and stale invalidation | **Open — not accepted** | PR #1696 for SLD-facing instrumentation boundary; Control/Protection consumers remain follow-on |
| INST-16 | Instrumentation; criterion-level mapping pending | CT/PT/CVT Core models, InstrumentationWiringInventory/Service, MeasurementChannel read APIs and Protection binding contracts | Primary topology, secondary physical wiring, carrier/hop/accessory continuity, channel provenance, binding integrity and stale invalidation | **Open — not accepted** | PR #1696 for SLD-facing instrumentation boundary; Control/Protection consumers remain follow-on |
| INST-17 | Instrumentation; criterion-level mapping pending | CT/PT/CVT Core models, InstrumentationWiringInventory/Service, MeasurementChannel read APIs and Protection binding contracts | Primary topology, secondary physical wiring, carrier/hop/accessory continuity, channel provenance, binding integrity and stale invalidation | **Open — not accepted** | PR #1696 for SLD-facing instrumentation boundary; Control/Protection consumers remain follow-on |
| INST-18 | Instrumentation; criterion-level mapping pending | CT/PT/CVT Core models, InstrumentationWiringInventory/Service, MeasurementChannel read APIs and Protection binding contracts | Primary topology, secondary physical wiring, carrier/hop/accessory continuity, channel provenance, binding integrity and stale invalidation | **Open — not accepted** | PR #1696 for SLD-facing instrumentation boundary; Control/Protection consumers remain follow-on |
| INST-19 | Instrumentation; criterion-level mapping pending | CT/PT/CVT Core models, InstrumentationWiringInventory/Service, MeasurementChannel read APIs and Protection binding contracts | Primary topology, secondary physical wiring, carrier/hop/accessory continuity, channel provenance, binding integrity and stale invalidation | **Open — not accepted** | PR #1696 for SLD-facing instrumentation boundary; Control/Protection consumers remain follow-on |
| INST-20 | Instrumentation; criterion-level mapping pending | CT/PT/CVT Core models, InstrumentationWiringInventory/Service, MeasurementChannel read APIs and Protection binding contracts | Primary topology, secondary physical wiring, carrier/hop/accessory continuity, channel provenance, binding integrity and stale invalidation | **Open — not accepted** | PR #1696 for SLD-facing instrumentation boundary; Control/Protection consumers remain follow-on |
| INST-21 | Instrumentation; criterion-level mapping pending | CT/PT/CVT Core models, InstrumentationWiringInventory/Service, MeasurementChannel read APIs and Protection binding contracts | Primary topology, secondary physical wiring, carrier/hop/accessory continuity, channel provenance, binding integrity and stale invalidation | **Open — not accepted** | PR #1696 for SLD-facing instrumentation boundary; Control/Protection consumers remain follow-on |
| INST-22 | Instrumentation; criterion-level mapping pending | CT/PT/CVT Core models, InstrumentationWiringInventory/Service, MeasurementChannel read APIs and Protection binding contracts | Primary topology, secondary physical wiring, carrier/hop/accessory continuity, channel provenance, binding integrity and stale invalidation | **Open — not accepted** | PR #1696 for SLD-facing instrumentation boundary; Control/Protection consumers remain follow-on |
| INST-23 | Instrumentation; criterion-level mapping pending | CT/PT/CVT Core models, InstrumentationWiringInventory/Service, MeasurementChannel read APIs and Protection binding contracts | Primary topology, secondary physical wiring, carrier/hop/accessory continuity, channel provenance, binding integrity and stale invalidation | **Open — not accepted** | PR #1696 for SLD-facing instrumentation boundary; Control/Protection consumers remain follow-on |
| INST-24 | Instrumentation; criterion-level mapping pending | CT/PT/CVT Core models, InstrumentationWiringInventory/Service, MeasurementChannel read APIs and Protection binding contracts | Primary topology, secondary physical wiring, carrier/hop/accessory continuity, channel provenance, binding integrity and stale invalidation | **Open — not accepted** | PR #1696 for SLD-facing instrumentation boundary; Control/Protection consumers remain follow-on |
| INST-25 | Instrumentation; criterion-level mapping pending | CT/PT/CVT Core models, InstrumentationWiringInventory/Service, MeasurementChannel read APIs and Protection binding contracts | Primary topology, secondary physical wiring, carrier/hop/accessory continuity, channel provenance, binding integrity and stale invalidation | **Open — not accepted** | PR #1696 for SLD-facing instrumentation boundary; Control/Protection consumers remain follow-on |
| INST-26 | Instrumentation; criterion-level mapping pending | CT/PT/CVT Core models, InstrumentationWiringInventory/Service, MeasurementChannel read APIs and Protection binding contracts | Primary topology, secondary physical wiring, carrier/hop/accessory continuity, channel provenance, binding integrity and stale invalidation | **Open — not accepted** | PR #1696 for SLD-facing instrumentation boundary; Control/Protection consumers remain follow-on |
| INST-27 | Instrumentation; criterion-level mapping pending | CT/PT/CVT Core models, InstrumentationWiringInventory/Service, MeasurementChannel read APIs and Protection binding contracts | Primary topology, secondary physical wiring, carrier/hop/accessory continuity, channel provenance, binding integrity and stale invalidation | **Open — not accepted** | PR #1696 for SLD-facing instrumentation boundary; Control/Protection consumers remain follow-on |
| INST-28 | Instrumentation; criterion-level mapping pending | CT/PT/CVT Core models, InstrumentationWiringInventory/Service, MeasurementChannel read APIs and Protection binding contracts | Primary topology, secondary physical wiring, carrier/hop/accessory continuity, channel provenance, binding integrity and stale invalidation | **Open — not accepted** | PR #1696 for SLD-facing instrumentation boundary; Control/Protection consumers remain follow-on |
| INST-29 | Instrumentation; criterion-level mapping pending | CT/PT/CVT Core models, InstrumentationWiringInventory/Service, MeasurementChannel read APIs and Protection binding contracts | Primary topology, secondary physical wiring, carrier/hop/accessory continuity, channel provenance, binding integrity and stale invalidation | **Open — not accepted** | PR #1696 for SLD-facing instrumentation boundary; Control/Protection consumers remain follow-on |
| INST-30 | Instrumentation; criterion-level mapping pending | CT/PT/CVT Core models, InstrumentationWiringInventory/Service, MeasurementChannel read APIs and Protection binding contracts | Primary topology, secondary physical wiring, carrier/hop/accessory continuity, channel provenance, binding integrity and stale invalidation | **Open — not accepted** | PR #1696 for SLD-facing instrumentation boundary; Control/Protection consumers remain follow-on |


## 2026-12-11 implementation evidence update — SLD lifecycle and diagnostics

| Functional area | Implemented behavior | Owning authority | Verification status |
|---|---|---|---|
| SLD realization teardown | Renderer removal tolerates an absent transient selection-outline registry while continuing selection, snap and scene cleanup. The normal renderer constructor still initializes the registry. | UI SLDCanvasRenderSystem | Code committed; automated verification pending current CI. |
| Locked-layer enforcement | Existing node, connection and annotation edits are rejected before mutation when their owning layer is locked. | Application SLDService | Structured diagnostic correction committed; current PR-head CI running. |
| Locked-layer diagnostics | Rejections expose stable code `SLD_LAYER_LOCKED` and identify the layer plus affected node/connection/annotation and command where available. | Application SLDService → CommandManager → UI | Code committed; focused test execution and GUI acceptance pending. |

These changes do not establish complete SLD acceptance. Terminal-aware placement, insertion/reconnection, CT/PT/CVT association workflows, project save/reopen identity preservation and interactive GUI acceptance remain separate verification gates. No Control, Protection or Studies completion is claimed.


## Execution evidence snapshot — 2026-12-11 (code head 768157e6cd6b8b39df2a3a27630aaf890bd4aa27)

- GitHub Actions startup verification: source integrity/syntax passed; actual Qt application startup passed; runtime engineering smoke passed; `tests/startup/test_startup_lifecycle.py`: 3 passed; relevant regression suite: 50 passed.
- Full suite command: `python -m pytest -q` — 2,063 passed, 88 failed, 32 skipped, 1 warning. The same workflow on the main baseline (76539da18a5ad4098e88ebd2893e50825fe2e279) had 1,934 passed, 95 failed, 32 skipped. Failure-node comparison: zero PR-only failing tests; seven baseline failures are absent on this PR head. The 88 remaining failures are baseline failures and remain open; they are not marked accepted here.
- Solver/provider contract workflow: compileall passed and its focused suite passed (50 tests).
- SLD command lifecycle, Inspector Apply lifecycle, selection projection, PT/CVT secondary diagnostics/schematic and terminal marker cleanup regressions passed on this code head; no manual interactive GUI acceptance was performed.
- Status rule: this evidence snapshot does not close any of the 296 restored acceptance IDs. Their criterion-level mapping remains pending, and each row remains Open until exact criterion-to-evidence mapping and required GUI/project-lifecycle verification are completed.


## Latest execution evidence snapshot — 2026-12-11 (code head 56bbb388bf317df863b1e09ef94e15cb776f3a96)

- The compact-workbench regression now runs at 1024×768, 1280×800 and 1920×1080. The SLD layout and Tool Shelf search tests are included explicitly in the CI relevant-regression command.
- Startup tests: 3 passed. Relevant regression suite: 54 passed, including SLD project persistence/lifecycle, SLD editor layout, Tool Shelf search, transient stability and related project lifecycle checks.
- Full suite: `python -m pytest -q` — 2,063 passed, 88 failed, 32 skipped, 1 warning. Main baseline: 1,934 passed, 95 failed, 32 skipped. Failed-node set comparison: no PR-only failing tests; seven failures from main are absent on this PR head.
- The startup workflow remains red solely because the full suite retains those 88 inherited baseline failures. The DraftNetwork-to-Core commit-boundary workflow and solver/provider contract workflow passed.
- This evidence is headless CI evidence, not interactive GUI acceptance. Manual splitter dragging/restoration, actual project save-close-reopen and the complete engineering journey remain unverified. All 296 acceptance IDs remain Open pending criterion-level mapping and the required evidence per row.

### SLD-08 terminal hit identity disambiguation — 2026-12-14

- Code present — unverified: overlapping terminal-hit resolution now distinguishes terminal_id and draft equipment type as part of the canonical hit identity. Conflicting endpoint identities remain separate candidates and are rejected as ambiguous rather than being collapsed by equipment/role alone.
- Duplicate visual projections of the same complete endpoint identity still collapse to one hit.
- SLD-08 remains Open pending the full supported-equipment terminal hit/snap matrix, topology command integration and interactive GUI acceptance. No tests, CI, Qt runtime or GUI verification were run.
- Follow-up implementation: the ambiguity result factory uses the same complete endpoint identity tuple as hit collection, so distinct terminal IDs/draft equipment families cannot be collapsed after ambiguity is detected. Static fetch-back only; no tests or GUI verification.
- SLD endpoint acquisition follow-up: committed Bus attachment snapping now excludes effectively hidden Bus presentations and rejects duplicate candidates for an explicitly selected attachment identity. Bus-body nearest-attachment selection retains its equal-distance ambiguity guard. Static fetch-back only; no tests or GUI verification.


## Final SLD workbench study reconciliation — 2026-12-14

**Reconciliation baseline:** PR #1696 branch `ui-rebuild/engineering-workbench-foundation`; `main` base SHA `76539da18a5ad4098e88ebd2893e50825fe2e279`. The branch comparison before this register update reported 416 commits ahead and 0 behind, with 54 changed paths. The unsolicited workflow delta was restored to the exact `main` version on this branch.

### Requirement disposition

| Study area | Disposition | Evidence found | Remaining acceptance |
|---|---|---|---|
| A. Workbench composition | **Implemented but unverified** | Four-column body splitter; nested contextual-settings/canvas and Inspector/overlay splitters; user-size capture and restoration; maximize/restore visibility state; compact layout regression source. | Execute Qt layout tests; drag every splitter independently; verify hide/restore and maximize/restore at compact and normal sizes; visually accept Inspector overlay and responsive behavior. |
| B. Tool Shelf | **Partially implemented** | Canonical `ToolDefinition` filtering by editor; `UIActionRouter`-scoped dispatch; active/enabled state refresh; empty state and clear behavior; search now matches every token in any order across display name, ID, category, description, shortcuts and capabilities. New regression source covers token order, shortcut/capability discovery, editor scope and fail-closed routing. | Execute tests; verify keyboard traversal/focus and activation in Qt; verify explicit category/equipment filter interaction if required beyond metadata search. No parallel registry introduced. |
| C. Equipment engineering journey | **Partially implemented** | Existing SLD controller/draft/command path; insertion service and immutable command contracts; route split and terminal-anchor validation; insertion rollback regressions; terminal hit identity and Bus attachment ambiguity corrections. | Placement/rotation/mirroring matrix; transformed anchors; terminal snap matrix; real Bus-Breaker-Bus and Bus-Transformer-Bus; CT/PT and transformer insertion; reconnect UI; invalid-operation feedback; executed transaction rollback and identity checks. |
| D. Engineering Inspector | **Partially implemented** | Application-backed SelectionProjectionCoordinator; selected equipment/read-model projection; parameter editor command path; terminal/connectivity relationship integrity; measurement/protection association projection and stale-reference invalidation source. | Execute selection/edit/undo-redo tests; verify ratings and all supported equipment families in Qt; verify association presentation, diagnostics navigation, validation feedback and stale identity invalidation interactively. |
| E. Document lifecycle | **Partially implemented** | SLD document tabs bind to the existing DocumentManager lifecycle; project transition and projection invalidation paths are present in source. | Execute save/close/reopen and project-switch journeys; compare canonical Core equipment, terminal, connection and SLD presentation identities; verify dirty-state prompts and undo/redo consistency. |

### Architecture disposition

- **No architectural violation confirmed in the inspected composition and Tool Shelf paths.** The canonical ToolDefinition/UIActionRouter, CanvasComposition/SLDController, Application read-model/command path and DocumentManager remain the visible authorities.
- This is a bounded source inspection, not a complete architecture proof. No duplicate engineering authority was identified in the inspected files; full changed-path review and runtime evidence remain required.
- No requirement is classified as architecturally incorrect on the available evidence. The workflow delta was an out-of-scope repository change and has been reverted.
- The PR still combines SLD workbench, insertion/topology, instrumentation secondary-circuit and Inspector projection changes. Separate ownership/review boundaries remain a reviewability gap; do not wholesale reset valid implementation.

### Execution and acceptance evidence

- Local checkout attempt: `git clone --filter=blob:none --no-checkout https://github.com/SubhenduMishra29/GridForge.git /tmp/GridForge` — **not completed**; environment DNS failed with `Could not resolve host: github.com`. Consequently no local pytest, import, compile, Qt runtime or GUI command was executed in this session.
- Tool Shelf token-search and routing regressions were added to the branch, but are **authored, not executed**.
- The workflow delta was restored from `main`; no CI workflow was added or modified by this correction.
- Current-head check-runs for `b2b947299fb9d46b79d89da9dd0de5bd927c2e93`: `startup`, `draft-commit-boundary` and `solver-provider-contract` are all **in progress** with no conclusion yet. No current-head CI result is marked passed or failed.
- Interactive Qt acceptance: **not performed**.
- Visual comparison against the 57-image reference pack: **not performed in this session**.
- Save/reopen and project-switch identity acceptance: **not performed**.

**Release decision:** PR #1696 remains Draft. No SLD journey requirement is accepted solely from source presence or authored tests. Do not merge or close related issues until current-head targeted regressions, CI, interactive Qt acceptance and identity-preservation evidence are recorded.


## Follow-up reconciliation — splitter regression coverage and CI head tracking (2026-12-14)

- The current SLD editor source already contains the splitter-size capture/restore helpers and saved user-size state contributed by the splitter restoration work. Before this follow-up, the active PR #1696 layout test file did not contain the independent-handle or manual-width restoration regressions from draft PR #1698.
- Integrated those two Qt regression cases directly into PR #1696. Coverage now exercises all three outer horizontal handles, both nested vertical handles, and restoration of manually adjusted outer widths after Explorer hide/show. These tests are authored, not executed.
- The Tool Shelf search implementation and its token-order, shortcut/capability, editor-scope and canonical-router regressions from draft PR #1699 are already present on the active PR #1696 branch. PR #1699's patch is therefore superseded by the active branch content; close it as superseded rather than merge a stale-base duplicate.
- PR #1698's source behavior was already present on PR #1696; its missing regression coverage has now been integrated. Close #1698 as superseded after confirming the new test commit is on the active branch. Do not merge either contribution PR.
- CI result boundary: the previous observed head 889ef44799be84541566578e4db66720c69396d2 had draft-commit-boundary and solver-provider-contract pass, while the startup workflow remained in progress. The new splitter regression commit advances the head, so those earlier check results do not establish the status of the new head. Query checks for the latest head before making a current CI statement.
- Local test execution and interactive Qt acceptance remain unavailable in this session. No test pass is claimed for the newly added layout regressions.


## Follow-up status — latest PR #1696 reconciliation (2026-12-14)

- Latest compared branch state: 422 commits ahead of main, 0 behind; 54 changed paths. The workflow path .github/workflows/targeted-remediation.yml is absent from the PR diff.
- Added splitter-handle and manual-width restoration regression cases to tests/ui/editors/test_sld_editor_layout.py on the active PR branch. They cover all three outer horizontal splitter handles, both nested vertical handles, and preservation of user-adjusted panel widths after Explorer hide/show. They are authored, not executed.
- Closed draft PR #1698 as superseded: its splitter implementation was already present in #1696 and its missing regression cases are now integrated directly into #1696.
- Closed draft PR #1699 as superseded: its Tool Shelf metadata search and routing regressions are already integrated into #1696. Neither contribution PR was merged.
- Latest branch head at this status update: 871d14216b45bd55477f77ac50b3d4c5e714b679. The startup, DraftNetwork-to-Core commit-boundary, and solver/provider-contract jobs were in progress at observation. No result is inferred from earlier heads.
- Local Qt/Application/Core tests and interactive GUI acceptance remain unperformed. Keep PR #1696 Draft.


## CI failure reconciliation and engineering-path test corrections — 2026-12-14

### Observed GitHub Actions result on head 6db632140aaadc682608fe83b03eaa0ab8a66c8a

The GridForge startup workflow completed the following successfully: dependency installation, source integrity/syntax, actual application startup, runtime engineering workflow smoke, targeted startup regressions, and the workflow's relevant regression-test step. Its final full-suite step failed: **90 failed, 2,073 passed, 32 skipped, 1 warning**.

The solver/provider contract workflow passed on that head. These results apply only to that exact SHA, not subsequent commits.

Failure attribution from the full-suite log:
- Two failures were in newly added `tests/ui/editors/test_sld_editor_layout.py` splitter-handle cases. The test used `QSplitter.moveSplitter()` with a handle-local coordinate as though it were splitter-local. Replaced it with a real QtTest mouse drag against the handle. The new interaction regression is authored but must be rerun on the next head.
- Two failures were in `tests/core/application/test_draft_wire_reconnect.py` success/duplicate-pair cases. Those fixtures used Core-scoped Junction endpoints but passed `network=None`, contradicting the reconnect handler's explicit requirement for the active Core Network. Updated those fixtures to pass the existing Core-network fixture. This is a test-fixture correction; the production guard remains intact.
- The remaining 86 full-suite failures are distributed across analysis, instrumentation/temperature models, persistence migrations, protection catalog, measurement generation, motor catalog and lifecycle/projection tests. They are outside the focused SLD workbench ownership boundary and are not changed as part of this correction. They remain visible blockers to the repository-wide full-suite acceptance criterion and require separate ownership/triage before merge.

### Latest corrective commits
- `352d850a9932b71cf9bce17ad4e4d7f12d89103e`: replace ineffective splitter coordinate movement with a real QtTest handle drag.
- `b75459d807c495e196762bd14a64c62fa23efcb6`: provide active Core Network fixtures to the two reconnect success/duplicate-pair tests.

No local test was run in this session. Current-head CI was queued/in progress when recorded; rerun/inspect the full suite and confirm both corrected test groups before changing their status to verified.


### Attribution correction — repository-wide failures are not yet proven unrelated

The 86 failures other than the four focused SLD/reconnect test failures have **not** been proven to be pre-existing or unrelated to this PR. They span analysis, instrumentation/temperature, persistence, protection, measurement generation, motor catalog and lifecycle/projection. Several of those domains overlap files and behavior changed in this PR (especially instrumentation wiring, PT/CVT, measurement association and projection). Do not classify these 86 as baseline failures until a comparison run on the exact base SHA `76539da18a5ad4098e88ebd2893e50825fe2e279` or equivalent per-test base-vs-PR evidence is obtained. They remain unresolved CI failures.


### Splitter regression implementation clarification — 2026-12-14

The initial QtTest pointer-drag correction did not change the two outer splitter sizes in the head `83e3db5c83084f046d1552ba48a9845a69c7294e` run; those two assertions still failed. Replaced that fragile offscreen pointer simulation with deterministic `QSplitter.setSizes()` contract coverage: each splitter handle is required to exist, one adjacent pane is expanded while its neighbor contracts, and all non-adjacent panes must retain their sizes. Added a minimum-size precondition so the contracted pane cannot collapse. This verifies independent splitter sizing at the Qt API/layout level; actual pointer dragging remains an explicit interactive GUI acceptance item and is not claimed tested.


### Latest CI evidence and splitter regression correction — 2026-12-14

**Head tested:** `a155e5c3a7af05b0da936fe4d913df2f61c57331` (PR merge ref resolved to `f253ffc26a47138d14bcb990cdf474b9ea7b5992`).

- Solver/provider contract: **passed**.
- Startup workflow: source integrity/syntax, application startup, runtime engineering smoke, targeted startup regressions, relevant regression tests and DraftNetwork-to-Core commit-boundary: **passed**.
- Full suite: **failed — 89 failed, 2,074 passed, 32 skipped, 1 warning**.
- Draft-wire reconnect fixture failures are absent from this run after supplying the active Core Network to the fixtures.
- Three splitter test cases remain failing: body handles 1 and 2 and center vertical handle 1. They were attempting to resize adjacent panes already clamped at their minimum sizes. Commit `9b250fe7cedca494a3031e8444f024b13c41b4f1` changes the test setup to seed feasible, non-minimum sizes before applying the sizing operation. This correction is pending a fresh CI result.
- The prior exact base comparison on older head `83e3db5c83084f046d1552ba48a9845a69c7294e` showed 95 failures on base and 88 on that PR head (86 common, 9 base-only, 2 PR-only splitter failures). That historical comparison is not a substitute for re-running the latest head, and it does not resolve the current 89 failures.

**Acceptance disposition:** splitter resizing remains **implemented/unverified**; deterministic Qt sizing test currently failing on the previous head; actual pointer-drag acceptance not performed. Full-suite gate remains **failed**. No local Qt/Application/Core test execution, live GUI acceptance, save/reopen identity acceptance or reference-pack visual comparison was performed. Keep PR #1696 Draft.


### Splitter regression verification and full-suite failure-set comparison — 2026-12-14

**Tested code head:** `9b250fe7cedca494a3031e8444f024b13c41b4f1`.

- The corrected splitter test setup passed the CI relevant-regression step and is absent from the full-suite failure list. The two outer splitter failures seen on the preceding head are resolved. This verifies deterministic Qt splitter sizing assertions; it does not verify actual pointer dragging in a live desktop session.
- Draft-wire reconnect failures remain absent.
- Startup, syntax/source integrity, actual application startup, runtime engineering smoke, targeted startup regressions, relevant regressions, DraftNetwork-to-Core commit-boundary and solver/provider contract all passed.
- Full suite: **86 failed, 2,077 passed, 32 skipped, 1 warning**.
- Exact failed-test identifier comparison with the earlier PR head `83e3db5c83084f046d1552ba48a9845a69c7294e`: earlier PR 88 failures; current 86; 86 common; two earlier splitter failures removed; zero new failures. The prior exact base comparison established that the same 86 common failures were present on base, while nine base-only failures were already absent on the earlier PR head. Those nine remain absent on this run.

**Updated disposition:** SLD splitter deterministic sizing regression = **implemented and CI-verified**. Actual pointer drag, hide/restore under live GUI interaction, maximize/restore visual behavior and responsive layout acceptance remain **unverified**. Repository full-suite gate still reports 86 failures, but the current failure identifiers match the previously established base-common set; no new failures are present in this comparison. Other SLD engineer-journey requirements (placement, rotation, terminal snapping, B-B-B, CT/PT insertion/reconnect, Inspector command/undo refresh, save/reopen identity and reference-pack visual comparison) remain open pending explicit targeted/GUI evidence. Keep PR #1696 Draft.


### SLD-05 status correction — 2026-12-14

The corrected deterministic splitter sizing regression passed the CI relevant-regression step and the full-suite run on code head `9b250fe7cedca494a3031e8444f024b13c41b4f1`. The two earlier splitter failures no longer appear in the suite. SLD-05 is therefore **implemented with deterministic Qt sizing regression CI-verified**, while live pointer dragging, hide/restore combinations and visual dominance remain unverified until interactive GUI acceptance.


### SLD-07 implementation follow-up — 2026-12-14

- Added group-transform regression coverage for rotation about the selection pivot, persisted symbol-angle changes, scale of symbol geometry and relative node positions, source-presentation immutability, and rejection of incomplete selections.
- Hardened `SelectTool._commit_group_transform` to reject non-finite rotation, scale and translation inputs before command construction, and reject an overflowed/non-finite resulting symbol scale.
- Added parametrized regression cases for NaN and positive/negative infinity in rotation, scale and translation inputs.
- Code and regression files are committed on the PR branch. CI is running; do not mark SLD-07 verified until the new test module passes. Terminal-anchor matrix tests already exist separately; full interactive snapping and undo/redo remain open.


### SLD-07 CI verification — 2026-12-14

**Tested code head:** `98e2ce9bcbe63ed9bb31d53cdfff3c387813ef9d`.

- The full suite executed the new `tests/ui/test_select_tool_transform.py` cases successfully. Group rotation, group scale, incomplete-selection rejection and six parametrized non-finite-input cases pass.
- Startup workflow source/syntax, actual application startup, runtime engineering smoke, targeted startup regressions and relevant regression tests passed. DraftNetwork-to-Core commit-boundary passed. Solver/provider contract passed.
- Full suite: **86 failed, 2,086 passed, 32 skipped, 1 warning**.
- Exact failed-test identifier comparison with the preceding verified head `9b250fe7cedca494a3031e8444f024b13c41b4f1`: 86 failures on each; all 86 identical; zero failures removed and zero new failures. The nine added tests increased the passing count from 2,077 to 2,086.

**Disposition:** group rotation/scale command-construction and finite-input validation are **CI-verified**. The separate terminal-anchor transform matrix tests remain in `tests/application/test_sld_endpoint_geometry.py`. Live single-symbol rotation, pointer-driven group transform, actual endpoint snapping after rotation/scale, undo/redo and visual acceptance remain open. Do not claim the entire SLD-07 journey accepted.


### SLD-07 single-symbol rotation integration regression added — 2026-12-14

- Added Qt-offscreen GraphicsView regressions for clockwise and counter-clockwise rotation of a committed SLD symbol through the SLDController presentation update path.
- Assertions cover stable node coordinates, immutable source presentation, persisted normalized rotation, and terminal-anchor coordinates derived from the persisted presentation transform.
- This complements the already CI-verified group transform command tests and the renderer-independent terminal-anchor matrix tests.
- The new GraphicsView regression is committed but awaiting its current-head CI result. Do not mark single-symbol rotation integration verified until that run completes. Actual key/toolbar GUI input, live snapping, undo/redo and visual acceptance remain open.


### SLD-08 WireTool terminal-hit fail-closed correction — 2026-12-14

- Corrected `WireTool._snap`: once the pointer adapter reports an explicit `CanvasHitKind.TERMINAL`, only the canonical equipment-terminal, draft-equipment-terminal and draft-Bus-attachment resolvers are accepted. Terminal-block, terminal-point and unknown terminal kinds now return no snap rather than falling through to nearest-object snapping.
- This prevents a click on a non-electrical instrumentation terminal from silently acquiring a nearby breaker terminal or Bus attachment by proximity.
- Added regression cases for terminal-block, terminal-point and unsupported terminal hits; they assert generic nearest snapping is never invoked. Added a positive equipment-terminal case asserting exact equipment/role/terminal identity and tolerance are passed to the exact resolver.
- Code and tests are committed. CI is pending; no end-to-end Bus-Breaker-Bus or live GUI connection workflow is claimed.


### SLD-07 / SLD-08 regression verification — 2026-12-14

**Tested code head:** `a5cbfdf0468e9d3af4b3f77d4f77b779d8be38f9`.

- GraphicsView committed-symbol clockwise/counter-clockwise rotation regressions passed. They verify Application-backed SLDController presentation updates, stable node position, immutable source presentation and transformed terminal-anchor coordinates.
- Group rotation/scale tests passed, including endpoint anchor coordinates after the persisted symbol transform. Six NaN/infinity transform-input cases passed.
- WireTool exact equipment-terminal resolver dispatch passed. Terminal-block, terminal-point and unsupported explicit terminal hits all failed closed without invoking generic nearest snapping.
- Startup/source integrity, actual application startup, runtime smoke, targeted startup regressions, relevant regression tests, DraftNetwork-to-Core boundary and solver/provider contract passed.
- Full suite: **86 failed, 2,092 passed, 32 skipped, 1 warning**. Exact failed-test identifier comparison with prior code head `98e2ce9bcbe63ed9bb31d53cdfff3c387813ef9d`: 86/86 identical; zero new failures. Six additional new UI regressions passed.

**Disposition:** SLD-07 single/group transform command and terminal-anchor regressions = **CI-verified**. SLD-08 WireTool exact-identity/fail-closed regression = **CI-verified**. Live keyboard/toolbar use, live terminal snapping, B-B-B workflow, undo/redo and visual acceptance remain open. The full repository suite still reports the same 86 base-common failures; do not describe the full suite as passing.


### SLD-09 Bus-Breaker-Bus Core topology regression added — 2026-12-14

- Added a Core Network regression that attaches Bus A to the Breaker FROM terminal and the Breaker TO terminal to Bus B through two canonical Simple Wire connections.
- The parameterized case verifies that a closed in-service Breaker contributes Bus A ↔ Bus B adjacency, while an open Breaker preserves both terminal connections but does not conduct between the Buses.
- The existing Bus-Bus shared attachment lifecycle tests remain in place. This new test verifies Core switching topology only; it does not yet verify the full UI wire-authoring path, preview, snap identity, rollback or rendered SLD geometry.
- Test commit: `d4acfbffe4cc722fafba48f6a2add756df4883ae`; CI pending.


### SLD-09 B-B-B regression assertion correction — 2026-12-14

The first CI execution reached the new B-B-B test and both closed/open Bus-adjacency assertions passed. The test then failed on an incorrect assertion that Simple Wire should set `Breaker.from_terminal.is_connected` / `to_terminal.is_connected`. That would violate the V2 architecture: Simple Wire incidence is owned by Network.connectivity and does not mutate the physical `Terminal.endpoint` field. The test now asserts each breaker terminal has one canonical Simple Wire incidence in the connectivity store instead. Correction commit: `b9cfeb7bbc573c5f8173e0751085ad9b671555a3`; fresh CI pending.


### SLD-09 Core Bus-Breaker-Bus topology verification — 2026-12-14

**Tested code head:** `b9cfeb7bbc573c5f8173e0751085ad9b671555a3`.

- Closed Breaker case passed: Bus A and Bus B appear as mutual neighbors in `Network.rebuild_topology()` after canonical Bus-attachment ↔ Breaker-terminal Simple Wire connections.
- Open Breaker case passed: both terminal Simple Wire incidences remain registered, but Bus A and Bus B are not electrically adjacent.
- The test verifies Network-owned connectivity incidence rather than `Terminal.endpoint`, preserving the architectural distinction between Simple Wire relationships and direct physical terminal attachment.
- Existing Bus-Bus shared attachment lifecycle and persistence tests remain passing.
- Startup/source integrity, application startup, runtime smoke, targeted startup regressions, relevant regression tests, DraftNetwork-to-Core boundary and solver/provider contract passed.
- Full suite: **86 failed, 2,094 passed, 32 skipped, 1 warning**. Exact failure IDs are unchanged from prior verified code head `a5cbfdf0468e9d3af4b3f77d4f77b779d8be38f9`: 86/86 common, no new failures; the two new B-B-B parameter cases passed.

**Disposition:** Core B-B-B closed/open topology = **CI-verified**. Full UI wire authoring, terminal preview/snap, rollback, SLD route rendering and live GUI acceptance remain open. Do not mark SLD-09 end-to-end accepted.


### SLD-10 / SLD-11 / SLD-12 / SLD-19 regression verification — 2026-12-14

**Tested code head:** `b9cfeb7bbc573c5f8173e0751085ad9b671555a3`.

The full CI suite executed the following existing regression groups without failures:
- `tests/application/test_sld_endpoint_geometry.py`: first/middle/last route splitting, transformed terminal anchors, stale endpoint snapshot rejection, fail-closed resolver behavior and rollback after partial second-wire creation.
- `tests/application/test_electrical_insertion_contract.py`: CT series contract, PT/CVT shunt-only contracts, explicit primary arrangement/roles, switching insertion validation and canonical command family coverage.

These tests are CI-verified, but they do not replace live GUI insertion/preview, route rendering, source/target identity inspection, diagnostics navigation, or undo/redo acceptance. The corresponding engineer-journey rows now distinguish test-level verification from full workflow acceptance.


### Lifecycle, selection, Inspector read-model and undo/redo regression reconciliation — 2026-12-14

**Tested code head:** `b9cfeb7bbc573c5f8173e0751085ad9b671555a3`.

The full suite executed these regression modules without failures:
- `tests/core/application/test_project_lifecycle_r3.py`: SLD save/open restores the document and reopens clean; failed presentation serialization does not mark the project clean.
- `tests/core/persistence/test_project_persistence_sld.py`: SLD document geometry/connections, Core identity and rebuilt topology, symbol transforms/terminal identity/routes, draft rotation/generation, and layer membership package round trips.
- `tests/application/test_sld_command_lifecycle.py`: Application history, undo/redo presentation events, atomic group-transform undo/redo, rollback, stale-member rejection and atomic selection/insertion commands.
- `tests/ui/test_selection_projection.py`: canonical selection identity, terminal/attachment inspection, engineering parameters, measurement/protection associations and projection refresh.
- `tests/startup/test_startup_lifecycle.py`: composition root startup and shutdown lifecycle.

These results verify service/read-model/command/persistence regression behavior. They do not prove interactive Explorer/Inspector synchronization, live DocumentManager switching, visual panel layout, or end-to-end user undo/redo sequences. Corresponding rows have been updated to preserve this distinction.


### SLD-17 — persistent engineering feedback bridge — 2026-12-14

- Added `Controller.status_message_reported` as a typed presentation signal. `show_status_message()` now normalizes non-empty messages, emits the signal, and continues forwarding to the canonical StatusPlugin.
- Connected the signal in the composition root to append tool feedback to the persistent Messages / Events panel, so WireTool and ElectricalInsertionTool rejection messages are not limited to transient status presentation.
- This is a UI-only feedback projection; it does not mutate Core/Application state or invent a second diagnostic authority.
- Remaining: attach canonical target identity to each actionable failure, select/focus the affected equipment or connection from the diagnostic row, and verify invalid topology/stale route/missing-anchor/persistence-gate journeys.
- Source and traceability update only. No tests, imports, CI, workflows, Qt runtime or GUI checks were run, per instruction.


### SLD-17 — identity-bearing insertion diagnostics — 2026-12-14

- Added Controller.show_targeted_diagnostic() and targeted_diagnostic_reported so an actionable UI diagnostic carries the canonical selection identity and domain without creating another domain diagnostic authority.
- ElectricalInsertionTool now reports failed insertion, blocked persistence/commit preflight, and unsuccessful command results against the original connection_id.
- MessagesPanelWidget retains targeted diagnostics across normal panel refreshes. Selecting a diagnostic row applies SelectionManager.select_single(identity, domain="connection") and invokes the existing canonical SLD diagnostic locator to center/focus the matching presentation item.
- Composition root binds the Messages panel to the existing SelectionManager and diagnostic locator. No second selection manager or Core-side UI dependency was introduced.
- Scope remains partial: WireTool topology/preflight and command rejection feedback now carries the snapped target node identity into the same diagnostic navigation path. Terminal-level diagnostics, stale-document activation checks and complete failure-path coverage remain open.
- Source and traceability update only. No tests, imports, CI, workflows, Qt runtime or GUI checks were run, per instruction.


### SLD-17 — Simple Wire rejection diagnostics — 2026-12-14

- WireTool now routes same-equipment terminal rejection, draft preflight rejection, obstacle-aware route failure, Application exceptions and unsuccessful connection-command results through Controller.show_targeted_diagnostic() when the snapped target exposes a stable object_id or draft_id.
- Targeted rows use the existing node selection domain and MessagesPanelWidget navigation path; the diagnostic selects and focuses the snapped equipment presentation rather than creating a new selection mechanism.
- When no stable snapped identity exists, feedback safely falls back to the existing persistent status-message path. Mouse-move preview feedback is not emitted as persistent diagnostics, avoiding per-frame diagnostic spam.
- This does not claim terminal-marker selection or a connection identity for a rejected, uncreated wire. Terminal-level targeting, stale-document activation handling and remaining failure-path coverage remain open.
- Source and traceability update only. No tests, imports, CI, workflows, Qt runtime or GUI checks were run, per instruction.


### SLD-17 — canonical terminal-targeted WireTool diagnostics — 2026-12-14

- Extended WireTool's identity-bearing rejection feedback to prefer the exact terminal selected by the engineer when the snap result exposes a terminal.
- Committed equipment terminal targets use the renderer's canonical selection identity `(equipment_id, terminal_role)` in SelectionManager's `terminal` domain.
- Draft equipment terminal targets use the established `(draft_id, "DRAFT_TERMINAL", terminal_role)` identity in the same domain. These identities match the selectable EquipmentTerminalMarkerItem and DraftEndpointMarkerItem presentation items and the existing SelectionProjectionCoordinator draft-terminal read-model path.
- Bus attachments and non-terminal snaps retain their appropriate equipment-node fallback; no synthetic terminal identity is generated. Terminal markers remain presentation identities and are not promoted into Core EndpointReference or equipment terminal_id.
- Source and traceability update only. No tests, imports, CI, workflows, Qt runtime or GUI checks were run, per instruction.


### SLD-17 — fail-closed stale diagnostic navigation — 2026-12-14

- MessagesPanelWidget now resolves the diagnostic target against the active SLD scene before changing SelectionManager state.
- If the identity belongs to a closed, replaced or otherwise inactive document and cannot be resolved in the active scene, navigation reports that the target is no longer visible and returns without selecting the stale identity.
- Valid targets are centered/focused first and then selected through the canonical SelectionManager terminal/node/connection domain.
- This is an active-scene guard at the UI navigation boundary; it does not claim cross-document diagnostic routing or persistent document-qualified diagnostic identity.
- Source and traceability update only. No tests, imports, CI, workflows, Qt runtime or GUI checks were run, per instruction.


### SLD-17 — terminal Inspector connectivity detail — 2026-12-14

- Committed equipment-terminal Inspector now exposes connectivity-reference status, canonical endpoint ID, inventory endpoint ID and all observed connectivity endpoint IDs separately, so a mismatch or unavailable reference is not presented as a normal attached endpoint.
- The Inspector lists each Simple Wire touching the selected committed terminal, including connection ID/kind, peer endpoint label and integrity state; projection-level connection diagnostics are shown as explicit integrity issues.
- Draft terminal projection now derives matching draft Simple Wire relationships from the Application DraftNetwork snapshot. It displays peer equipment/terminal, Bus attachment or Core Junction references, connection count and connected/unconnected draft state without fabricating a Core terminal ID.
- Draft and committed terminal identity remain distinct. Draft relationships are explicitly marked draft/uncommitted, not passed off as validated Core connectivity.
- Source and register fetch-back only. No tests, imports, CI, workflows, Qt runtime or GUI checks were run, per instruction.


### SLD-17 — terminal Inspector reconnect entry point — 2026-12-14

- Draft terminal connection rows now provide a per-connection Reconnect action.
- The action activates the existing SLD Select Tool and displays the exact selected connection ID plus the supported interaction sequence: select the named Simple Wire, press R, choose source (S) or target (T), snap the replacement endpoint, and commit by click. Escape cancels.
- This is an Inspector entry point into the existing SelectTool reconnect workflow; it does not bypass endpoint snapping, DraftNetwork validation, project/document generation fencing or the Application reconnect command.
- The existing reconnect implementation preserves the opposite endpoint and route and refreshes the SLD presentation after commit.
- Fetch-back only. No tests, imports, CI, workflows, Qt runtime or GUI checks were run, per instruction.

## SLD-17 — Inspector-to-canvas draft-wire selection — 2026-12-14

The terminal Inspector reconnect action now activates the canonical Select Tool, resolves the exact draft Simple Wire by its DraftNetwork connection identity in the active SLD scene, constructs the reconnect hit from the connection item's own route geometry, selects it in the connection domain, and centers the active SLD view on it. The existing R → S/T → endpoint snap/commit flow remains authoritative. The action fails closed when the wire is absent, stale, not a Simple Wire, or on a locked layer. No Core equipment/topology mutation is performed by selection.

## SLD-17 — Inspector direct reconnect arming — 2026-12-14

The terminal Inspector Reconnect action now selects/focuses the identified draft Simple Wire and invokes SelectTool.arm_selected_draft_wire_reconnect(). The method validates the current DraftNetwork record, project identity, document identity and activation generation before arming reconnect mode. The engineer proceeds directly to S (source) or T (target) endpoint choice, then endpoint snapping and commit; R is no longer an extra step from this Inspector entry point. Existing keyboard R behavior remains available. Escape cancels. No Core topology is changed until the existing reconnect commit path executes.


## SLD-17 — reconnect endpoint preview states — 2026-12-14

The SelectTool reconnect interaction now uses PreviewLayer.show_connection_preview when available. Choosing S or T marks the original endpoint being replaced; pointer movement renders a dashed candidate route with distinct valid-target, no-target, ambiguous-terminal, and invalid-target markers/tooltips. The preview remains presentation-only and is cleared by the existing reconnect lifecycle; no Core topology is changed before the Application reconnect command commits. The older polyline preview adapter remains a compatibility fallback.


## SLD-17 — reconnect session invalidation on stale context — 2026-12-14

SelectTool now revalidates the selected DraftNetwork connection identity, project ID, activation generation and active SLD document ID before reconnect pointer movement, endpoint choice and pointer commit. If any component changes or the connection disappears, it clears only its owned transient preview and reconnect state, reports cancellation and requires selecting the current wire again. This prevents a stale endpoint preview or reconnect target from surviving a project/document transition into a later pointer gesture; no Core topology is changed by invalidation.


## SLD-17 — unified reconnect activation validation — 2026-12-14

Keyboard `R` activation and the Terminal Inspector reconnect action now share `SelectTool._arm_draft_wire_reconnect`. The shared entry point enforces the same layer-lock, DraftNetwork connection identity, project ID, activation generation and active document ID checks, then initializes one consistent reconnect session. The Inspector-facing method is now a thin adapter; duplicate activation validation has been removed from the keyboard handler. Stale-session checks during subsequent interactions remain in place.


## SLD-17 — reconnect commit read-back and refresh recovery — 2026-12-14

After `ReconnectDraftConnectionCommand` reports success, SelectTool now reads the active DraftNetwork snapshot back and verifies the exact resulting source/target endpoint pair before attempting SLD presentation refresh. The opposite endpoint is checked for preservation. A failed presentation refresh is retried once because it is a read/projection operation; if both attempts fail, the status explicitly states that the reconnect is committed and verified and instructs the engineer not to repeat the mutation. If post-acceptance read-back fails or disagrees, the UI reports commit confirmation failure—not command rejection—and clears the reconnect session to prevent duplicate submission. No tests, imports, CI, workflows or GUI checks were run per instruction.


### SLD rendering diagnostics — canonical target navigation — 2026-12-14

- Rendering failures that identify a canonical SLD connection or equipment identity now enter the existing targeted-diagnostic path instead of appearing only as unlinked Messages rows.
- Connection failures target the connection identity; equipment/draft-symbol failures target the equipment/draft identity. Failures without a stable target remain ordinary Messages entries; no synthetic identity is created.
- The existing Messages navigation path resolves the target against the active scene before changing selection, then centers the viewport and refreshes the Application-backed Inspector through the canonical selection projection.
- Verification boundary: source change committed and fetched back only. No tests, imports, Qt runtime or live GUI checks were run. Target resolution and Inspector refresh remain unverified interactively.


### SLD connection diagnostic target identity correction — 2026-12-14

- Corrected the diagnostic target contract for failed connection realization. A connection diagnostic now carries the canonical source endpoint owner identity (draft endpoint object ID, or committed equipment/Bus ID) separately from its connection/presentation ID.
- The composition root routes the diagnostic to that endpoint owner through the existing targeted Messages navigation. This avoids attempting to select a removed wire graphics item or confusing the draft render key ("draft:<id>") with the draft connection's semantic selection identity (raw connection ID).
- Connection identity remains available for diagnosis; endpoint-owner identity is used only for safe scene navigation. If no stable endpoint owner exists, the failure remains a plain message.
- Source-only fetch-back verification; tests, imports, Qt runtime and GUI checks were not run. Interactive target selection and Inspector refresh remain unverified.


### SLD wire authoring — source-endpoint document binding — 2026-12-14

- WireTool now captures the active SLD document identity when the engineer acquires the first electrical endpoint, rather than waiting until the second endpoint preflight.
- The existing preflight document-generation guard therefore rejects a document switch between source and target acquisition instead of silently evaluating a source identity from one SLD against the currently active SLD.
- Starting a wire without an active SLD document is rejected before preview state is created. The Application command remains authoritative for endpoint/topology validation and commit.
- Fetch-back/source verification only. No tests, imports, CI, Qt runtime or GUI checks were run; cross-document interaction remains unverified.


### SLD DraftNetwork activation ownership guard — 2026-12-14

- Corrected `DraftSLDProjection.activate_document()` so the requested document must exactly match `Application.presentation.document_id` before it can become the active canvas projection.
- Previously, `project(document_id=...)` correctly avoided publishing a non-active document, but `activate_document()` unconditionally assigned the returned snapshot to `_snapshot`, bypassing that ownership guard. A stale or out-of-order activation call could therefore replace the visible canvas with another document's DraftNetwork.
- Activation now fails closed before changing the active snapshot when the Application has no active SLD document or the requested identity differs. The Application presentation remains authoritative; document-specific cache reads remain separate from canvas activation.
- Source/fetch-back verification only. No tests, imports, CI, Qt runtime or GUI checks were run; delayed activation behavior remains unverified interactively.


### DraftNetwork activation failure preserves retirement state — 2026-12-14

- Hardened `DraftSLDProjection.activate_document()`: when activation temporarily permits a previously retired document so its Application DraftNetwork can be rebuilt, a projection-construction exception now restores that document's retired status before propagating the error.
- This prevents a failed activation attempt from making a removed document eligible for later delayed `DraftChanged` events. Active canvas identity and snapshot are still assigned only after successful projection construction.
- Source-only correction. No tests, imports, CI, workflows, Qt runtime or GUI checks were run.


### Series insertion on uncommitted DraftNetwork wires — explicit rejection — 2026-12-14

- Reconciled the insertion target contract with `SLDConnectionItem.insertion_target()`: a DraftNetwork Simple Wire exposes `draft_connection_id` but intentionally has no Core `connection_id`. The existing series-insertion Application command requires a committed Core connection and must not receive a presentation ID as a substitute.
- `ElectricalInsertionTool` now distinguishes this case at release and reports the exact draft wire identity plus the required next action (commit the DraftNetwork connection first). Other misses now explicitly describe the committed Simple Wire requirement.
- No DraftNetwork-to-Core promotion or topology mutation was added. Source-only correction; no tests, imports, CI, workflows, Qt runtime or GUI checks were run.


### Asynchronous DraftNetwork failed-result presentation — 2026-12-14

- Corrected the Commit Network completion callback to inspect `ApplicationResult.success` after UI-thread finalization. A returned unsuccessful result is now shown with the validation-error role and its diagnostics are surfaced; it is no longer presented as a successful commit merely because the Future completed without raising.
- The existing `complete_network_commit(result)` call remains before result presentation, preserving Application event/finalization and single-flight lock release for both successful and unsuccessful results.
- Source-only correction. No tests, imports, CI, workflows, Qt runtime or GUI checks were run.


### Study ToolShelf dispatch reconciliation — 2026-12-15

- Removed four unbound Study ToolShelf result actions: Inspect Result, Compare
  Results, Plot and Filter. The composition root created StudyToolRuntime but
  never bound the Reports view contract required by those actions; Plot also
  dereferenced that missing view without a guard.
- Retained Run Study through the selected Study Case provider and
  StudyCaseController. Export remains dispatched by WorkspaceSurfaceHost.
- Existing result/archive/transient presentation controls remain in the Study
  Cases/results panels; no second result authority was added.
- Acceptance remains open for plotting, filtering, archived-result inspection,
  full study-type authoring and save/reopen provenance.
- Static source fetch-back only; no tests, imports, CI, runtime or GUI checks.


### Contingency Study Case authoring — 2026-12-15

- Added Contingency Study Case authoring with N-1/N-2/N-3, optional outage
  equipment IDs, voltage bounds and thermal loading threshold.
- Controller creates the existing PowerFlowStudyConfiguration required by
  the Application-registered contingency handler and stores remaining
  parameters in the Study Case configuration mapping.
- Explicit outage IDs are validated against the active Application
  NetworkReadModel, including canonical in-service state. N-k candidate
  feasibility is rejected before case registration when fewer than k
  candidates are available.
- Application execution, cancellation token, project scope and immutable
  result publication remain unchanged.
- Acceptance remains open for candidate type filtering, result inspection
  and outage provenance. No tests/CI/import/runtime/GUI checks were run.


### Contingency candidate type filtering — 2026-12-15

- Added an optional comma-separated equipment-type filter to Contingency
  Study Case authoring and forwarded it through the existing Study Case
  configuration to the registered Application contingency handler.
- Candidate identities and N-k feasibility are now evaluated against the
  in-service NetworkReadModel elements after applying the selected type filter.
- Preserved the prior positional StudyCaseController arguments by adding the
  new filter as a trailing optional parameter.
- Static source fetch-back only; no tests, imports, CI, runtime or GUI checks.


### Contingency Results Inspector — 2026-12-15

- Added an explicit Contingency result presentation branch to the existing
  StudyProjection formatter. It consumes the Application-published immutable
  result value from StudyResultReadModel.
- Exposes overall success/convergence, case counts, failed cases, violated
  cases, critical case identities, critical violations, outage IDs, per-case
  convergence and failure details, and violation category/element/value/
  limit/severity.
- Output is bounded to 50 cases, 50 critical violations, and 20 violations
  per case. Project identity, source revision, freshness and archived history
  continue through the existing Application read model and StudyProjection.
- No result authority, solver, or persistence path was added.
- Remaining: richer case-table interactions, plotting, and archive inspection.
- Verification: source edit and fetch-back only. No tests, imports, CI,
  runtime or GUI checks were run.


### Contextual Study Inspector Integration — 2026-12-15

- Study workspace Inspector now presents the selected immutable Application StudyCaseRow: identity/type, lifecycle, revision freshness, configuration, source revision and execution/solver diagnostics.
- Study Cases Explorer selection drives the Inspector; the Motor Dynamics dashboard remains visible only for Transient Stability.
- No duplicate Study Case lifecycle or mutable UI-owned configuration was introduced.
- Verification: source edit and fetch-back only. No tests, imports, CI, runtime or GUI checks were run.


### Structured Study Inspector Read-Model Presentation — 2026-12-15

- Selected StudyCaseRow details are displayed as bounded key/value sections: Study Configuration, Source Revision / Provenance, and Execution & Solver Diagnostics.
- Published execution/solver/result fields are prioritized; unknown fields remain visible and overflow is indicated.
- The Inspector remains read-only and does not recompute or infer engineering results.
- Verification: source edit and fetch-back only. No tests, imports, CI, runtime or GUI checks were run.


## Follow-on Studies workbench — Power Flow result presentation

| ID | Engineer action / requirement | Authoritative path / evidence target | Current status | Acceptance evidence required |
|---|---|---|---|---|
| STUDY-PF-RESULT-01 | Inspect the solved Bus voltage envelope and identify the minimum/maximum voltage Buses | Application StudyResultReadModel → StudyProjection → Power Flow result formatter | Code present — unverified; minimum/maximum per-unit voltage, Bus identity, spread and unavailable-value count are presented descriptively | Run a representative Power Flow case and reconcile the displayed extrema against the published numerical result; verify missing/non-finite values remain visible as unavailable |
| STUDY-PF-RESULT-02 | Distinguish observed numerical range from engineering acceptance | StudyProjection presentation boundary; solver/analysis owns limits and violations | Code present — unverified; no voltage band or pass/fail decision is inferred in UI | Verify voltage-limit assessment is sourced only from a published solver/analysis result when available |

Verification boundary: source/fetch-back only. No tests, imports, CI, application startup, Qt runtime or GUI acceptance checks were run.




## Power Flow branch and transformer terminal result publication — 2026-12-15

| ID | Engineer action / requirement | Authoritative path / evidence target | Current status | Acceptance evidence required |
|---|---|---|---|---|
| STUDY-PF-RESULT-03 | Inspect line/cable terminal P/Q, current and losses | PreparedPowerFlow → LineFlowCalculator → immutable EngineeringPowerFlowBranchResult → Application StudyResultReadModel → StudyProjection | Source implementation present; terminal P/Q, currents, active losses and reactive terminal balance are published with explicit MVA/kV bases and displayed. Runtime acceptance remains unverified. | Execute a representative Power Flow case containing a line and cable; reconcile both terminal powers/currents and loss balance against the Analysis records and published StudyResult. |
| STUDY-PF-RESULT-04 | Inspect transformer terminal P/Q, apparent power, current and losses | PreparedPowerFlow → TransformerFlowCalculator → immutable EngineeringPowerFlowTransformerResult → Application StudyResultReadModel → StudyProjection | Source implementation present; terminal P/Q, MVA, current, tap, phase shift and losses are published with per-side voltage bases. Rating-based loading remains unavailable. Runtime acceptance remains unverified. | Execute a representative transformer case with different voltage bases and reconcile both terminal quantities and current conversions; add rating-based loading only after authoritative rating/thermal semantics are published. |
| STUDY-PF-RESULT-05 | Avoid false thermal/compliance claims | Prepared engineering result and authoritative rating/thermal violation contract | No thermal pass/fail or loading percentage is inferred. StudyProjection explicitly marks rating-based loading and thermal status unavailable. | Publish an authoritative rating/limit assessment with element identity, measured quantity, unit, limit and violation severity before displaying thermal status. |

Engineering result records are frozen dataclasses and retain only immutable scalar values and canonical branch/Bus identities. Calculations consume the same prepared snapshot and solved Power Flow state; the Study presentation layer only formats the published records.

Verification boundary: source/fetch-back only. No tests, imports, CI, application startup, Qt runtime or GUI acceptance checks were run.


## Power Flow out-of-service equipment result completeness — 2026-12-15

| ID | Engineer action / requirement | Authoritative path / evidence target | Current status | Acceptance evidence required |
|---|---|---|---|---|
| STUDY-PF-RESULT-06 | Preserve switched-out and out-of-service branch/transformer identity in Power Flow results | PreparedPowerFlow → LineFlowCalculator/TransformerFlowCalculator with include_out_of_service → immutable EngineeringPowerFlowResult → StudyResultReadModel → StudyProjection | Source implementation present; preparation retains out-of-service Lines, Cables and Transformers with in_service=False; YBusBuilder excludes them from the numerical network while the engineering result calculators publish explicit zero-flow rows. Projection labels service state. Runtime acceptance remains unverified. | Execute a study with at least one in-service and one out-of-service line and transformer; confirm no element is omitted and no out-of-service element carries non-zero terminal flow. |


| STUDY-PF-RESULT-07 | Inspect branch and transformer MVA loading against declared equipment rating | Core equipment rating → PreparedPowerFlow immutable rating snapshot → Analysis terminal apparent-power/loading result → Application StudyResultReadModel → StudyProjection | Source implementation present; explicit positive Line/Transformer MVA ratings and Cable rated_apparent_power_mva are retained; loading uses the maximum terminal apparent power divided by the declared rating. No conductor ampacity aggregation or thermal pass/fail inference. Runtime acceptance remains unverified. | Execute Power Flow cases with rated and unrated line, cable and transformer equipment; reconcile terminal MVA, declared rating and loading percentage; verify missing ratings and out-of-service equipment display unavailable rather than a fabricated percentage. |

Verification boundary: source/fetch-back only. No tests, imports, CI, application startup, Qt runtime or GUI checks were run.


Verification correction — STUDY-PF-RESULT-06: the prepared inventory now includes out-of-service equipment before the calculators run. YBusBuilder filters those records from admittance assembly by their service flag; the result calculators can therefore retain their identity without affecting the solved network. Source/fetch-back only; runtime acceptance remains unverified.


## SLD validation navigation and Explorer synchronization — 2026-12-16

- SLD-17: Application validation rows now carry typed, fail-closed phase-domain targets only when issue code and element_type prove the SLD node or connection identity namespace. Core equipment identities in SLD_NODE diagnostics are not guessed into node identities. Messages panel resolves active-scene targets before selection; stale targets remain visible and non-navigable.
- SLD-18: Element List listens to the canonical SelectionManager and highlights the matching visible row. Filtering is presentation-only; it does not alter engineering selection.
- SLD-19: Element List supports token-based, case-insensitive search across ID, name, type, nominal voltage and status, with explicit empty/no-match states.
- SLD-20: Inspector parameters are grouped by Application-projected coupling_group without dropping parameters or changing edit authority.

Status: source present — unverified. Source fetch-back only; no tests, imports, CI, application startup, Qt runtime or GUI acceptance performed.


## SLD document activation and persistence — 2026-12-16

- SLD-25: SLD document tabs route pointer and keyboard current-tab changes through the injected DocumentManager lifecycle callback. Refresh is signal-blocked; stale tab identities and already-active selections are ignored.
- SLD-26: Active-document changes mark the persisted presentation collection dirty. Main Save, Save As and project-transition SAVE route through ProjectWorkspaceAdapter; collection dirty state clears only if document order and active identity remain unchanged across save.
- SLD-17 correction: duplicate SLD node IDs and the ambiguous SLD_WIRE_WITHOUT_CORE audit code are non-navigable. The existing phase-domain identity path remains authoritative; no Core equipment identity is inferred from an SLD node ID.

Status: source present — unverified. Fetch-back/static contract inspection only; no tests, imports, CI, startup, Qt runtime or GUI acceptance performed.


## Control cycle execution — explicit simulation time (2026-12-17)

- Control workbench exposes a simulation-time input and passes the explicit finite, non-negative value to the Application cycle boundary.
- The Application remains authoritative for active project and MeasurementChannel clock-domain validation.
- Cycle report no longer presents acknowledged/mismatched physical-feedback categories when feedback evaluation has not occurred.
- Existing project/program/cycle runtime invalidation and cross-workspace history refresh were retained from the foundation source.

Status: source present — unverified. Static fetch-back only; no tests, imports, CI, startup, runtime or GUI acceptance performed. Application clock scheduling, physical feedback evaluation and interactive acceptance remain open.

## Committed Simple Wire endpoint reconnection — 2026-12-17

- SLD-RC-01: Added immutable Application reconnect command with explicit `source`/`target` endpoint selection and expected endpoint snapshots; stale endpoint selections fail closed.
- SLD-RC-02: Core Network replacement preserves the committed Simple Wire ID and unaffected endpoint, validates the replacement through canonical Network connectivity rules, and restores the original relationship if replacement registration fails.
- SLD-RC-03: Application service registers the reconnect command and records transactional rollback; command inverse captures the exact previous endpoint for undo/redo history.

Status: partial source implementation only. SLD projection reconciliation, route ownership/geometry update, event publication, interactive preview/commit/cancel and persistence acceptance remain open. Static fetch-back only; no tests, imports, CI, startup, runtime or GUI checks performed.

### Committed Simple Wire endpoint reconnection — projection coordination update (2026-12-17)

- SLD-RC-04: Application pre-commit now reconciles the persistent SLD companion using its explicit `core_connection_id` binding; it does not assume Core and SLD IDs are identical.
- SLD-RC-05: Only the selected source/target SLD endpoint is rebound. The unaffected endpoint object and terminal-point anchor, route geometry, route ownership, presentation owner, layer and companion identity remain unchanged.
- SLD-RC-06: SLD projection changes participate in the same Application transaction and register an inverse; topology, network and SLD presentation events are published for committed reconnection.

Status: Core/Application/SLD projection source present — unverified. Interactive canvas selection, snapping, preview, confirmation/cancellation, save/reopen acceptance and GUI behavior remain open. Static fetch-back only; no tests, imports, CI, startup, runtime or GUI checks performed.

- SLD-RC-07: Reconnection command construction now rejects non-terminal replacement references; a visually nearby Bus/Junction cannot be accepted as a terminal snap target.

Status remains source-present / unverified. Interactive tool workflow and persistence acceptance remain open.


## Study execution manifest and archive provenance — 2026-12-17

- Study execution results now carry an immutable Application-owned manifest binding Study identity, project activation generation, study type, source revision, captured topology revision and draft provenance.
- Completed, cancelled and failed outcomes carry the manifest; archive-durability rewrapping preserves it. Study Result archive schema v10 stores and validates the manifest while preserving the historical v1-v9 decoding contract.
- Built-in handlers report solver provenance as `not_reported`. An optional per-orchestrator recorder captures resolved provider/backend details only after successful solver instance initialization/registration; standard Study handlers are not yet wired to it, so actual provider execution is not claimed.
- Reconciled from Madhuri PR #1806 into #1696.

Status: source present — unverified. Static fetch-back only; no tests, imports, CI, startup, runtime, GUI or numerical acceptance performed. Per-study provider composition, canonical Study Case fingerprint/revision, exact solver build/runtime identity, replay/equivalence policy and UI disclosure remain open.


### STD-018 correction — StudyResult manifest field
- Declared the optional `execution_manifest: StudyExecutionManifest | None` field on StudyResult, matching its validation and archive serialization path. Appended after existing defaulted fields to preserve positional constructor compatibility.

Status: source present — unverified. Static inspection only; no tests, imports, CI, startup, runtime or GUI acceptance performed.


## Study Result evidence eligibility — 2026-12-17

- Live Study Result read models now expose `evidence_eligible` separately from `current`, with stable refusal codes: execution not completed, result discarded, draft snapshot stale and live result not current.
- Study Result export surfaces the decision and refusal codes in its provenance payload. This is an explicit eligibility label, not a hard prohibition on provenance-preserving export of stale results.
- Archived historical eligibility, result navigation/playback/report gates and a shared consumer-wide decision remain outstanding.

Status: source present — unverified. Static fetch-back only; no tests, imports, CI, startup, runtime, GUI or numerical acceptance performed.


## 2026-12-17 — Study Case input identity (STD-017/018)
- Study Case authoring now emits a monotonically increasing case revision and deterministic SHA-256 fingerprint over study type plus canonical typed configuration.
- Execution requests and StudyExecutionManifest bind the exact authored case revision/fingerprint; terminal failures preserve the same identity.
- Archive schema v10 additively stores the pair and remains backward compatible with older manifests; JSON/CSV exports expose the case identity.
- Unsupported/non-finite/cyclic configuration values fail closed rather than receiving unstable repr()-based fingerprints.
- Static source fetch-back only; no tests/imports/CI/runtime/GUI/numerical checks executed. Remaining: compare live Study Case fingerprint against result manifests in the shared evidence-eligibility gate and wire solver/runtime build identity.


## 2026-12-17 — shared Study Case-aware evidence eligibility (STD-017)
- Live Study Result projections now compare execution-manifest case revision and SHA-256 fingerprint against the currently authored Application Study Case.
- Evidence eligibility fails closed for missing historical provenance, missing current case, revision mismatch or fingerprint mismatch, in addition to existing status/discard/draft/project revision checks.
- Mismatched results remain readable and exportable as historical numerical records, but are marked stale and evidence-ineligible. Archived read models retain the original case identity when available.
- Application connects the active Study Case registry to the canonical StudyReadService; JSON/CSV exports expose case identity and refusal reasons.
- Static source fetch-back only; no tests/imports/CI/runtime/GUI/numerical checks executed. #1696 remains Draft.


## 2026-12-17 — evidence eligibility at comparison and inspector boundaries
- Live result comparison (transient and non-transient) now consumes the shared StudyResultReadModel.evidence_eligible decision and refuses numerical deltas when either live input is ineligible, preserving refusal codes in diagnostics.
- Study Inspector execution details display evidence eligibility, refusal reasons and Study Case revision/fingerprint; historical values remain inspectable.
- Application single-result JSON export now includes case revision/fingerprint and existing eligibility reasons. Shared JSON/CSV exports include the same provenance.
- Static source fetch-back only; no tests/imports/CI/runtime/GUI/numerical checks executed. Inventory of any independent report/consumer adapters remains open.


## 2026-12-17 — Reports and Protection evidence-consumer gates
- Reports workspace surfaces evidence eligibility in every live result row and supports direct filtering of eligible versus ineligible results; Current/Stale remains a separate freshness dimension.
- Protection coordination reports and plots exclude any result rejected by the shared Application evidence-eligibility read model, and disclose the excluded count.
- Static fetch-back only; no tests/imports/CI/runtime/GUI/numerical checks executed.


### Committed Simple Wire interactive reconnect — 2026-12-17

- SLD-RC-08: SelectTool accepts an unambiguous committed Core Simple Wire hit as well as the existing DraftNetwork wire hit. The committed path reads immutable Application NetworkReadModel.simple_wires records and captures active project activation/document identity.
- SLD-RC-09: The existing R → S/T → exact terminal snap → transient preview → click-to-commit/Escape-cancel interaction dispatches ReconnectSimpleWireConnectionCommand for committed wires; the DraftNetwork command path remains separate.
- SLD-RC-10: Committed reconnection reads the Network snapshot back after Application.execute and compares both canonical topology endpoint identities before reporting success. A post-commit readback failure is not reported as a rejected command and must not be retried.

Status: source present — unverified. No tests, imports, CI, startup, runtime, GUI, save/reopen or undo/redo acceptance were run. PR remains Draft pending those checks and integration review.


### Committed Simple Wire revision and history scope — 2026-12-17

- SLD-RC-11: Committed reconnect advances the authoritative topology revision and participates in the Application SLD connection/document history scope, in addition to the existing Core/SLD transaction and semantic events.
- Status: source present — unverified. Undo/redo, study invalidation, save/reopen and interactive acceptance remain unverified.


### Committed reconnect activation/document fencing — 2026-12-17

- SLD-RC-12: Reconnect commands carry captured project identity, activation generation and SLD document identity. Application validates all three inside the transactional pre-commit boundary; inverse commands retain the same scope.
- Status: source present — unverified. Transactional stale-project/document rejection and undo/redo acceptance remain unverified.


### SLD Terminal Inspector — committed Simple Wire reconnect — 2026-12-17

- SLD-08 / SLD-17: Terminal Inspector exposes the canonical Reconnect action for both draft and committed Simple Wire terminal references. The action selects exactly one matching projected SLD connection, rejects duplicate/ambiguous hits and locked layers, and arms the existing SelectTool reconnect interaction.
- Committed reconnect continues through ReconnectSimpleWireConnectionCommand and Application/Core/SLD transaction; draft reconnect continues through ReconnectDraftConnectionCommand. The Inspector adds no direct mutation path.
- Status: source present — unverified. Inspector rendering, focus behavior, committed/draft click-through, stale document handling and live Qt acceptance remain open.


### Committed Simple Wire reconnect — fail-closed SLD companion consistency (2026-12-17)
- Active-document pre-commit reconciliation now requires exactly one SLD companion for a committed Simple Wire selected in the SLD canvas; the companion is resolved by explicit `core_connection_id`.
- Missing, duplicate or wrong-kind companion mappings fail before commit so the Application transaction can roll back the Core reconnect and preserve Core/SLD consistency.
- Commit: a380b0c8478ec8ee3ddb346be3c8a5b06d506ce5.
- Static source fetch-back only; behavioral, persistence and undo/redo acceptance remain unverified. No tests/imports/CI/runtime/GUI checks executed.


### SLD-17 wire diagnostic identity navigation correction — 2026-12-17

- Added the unambiguous SLD connection audit codes `SLD_CONNECTION_ENDPOINT_MISMATCH` and `SLD_ENDPOINT_NODE_UNRESOLVED` to the ValidationProjection navigation allow-list. Their Application audit payloads identify the persistent SLD connection, not a Core connection.
- Kept `SLD_WIRE_WITHOUT_CORE` excluded because its identity may be a Core connection ID. Unsupported codes, mismatched element types and blank/missing identities remain non-navigable.
- Added focused regression coverage for accepted and fail-closed diagnostic identities.
- Static source/test/register reconciliation only. Tests, imports, CI, Qt runtime and GUI acceptance have not been run.

### SLD-17 — WireTool duplicate-connection rejection navigation — 2026-12-17

- When WireTool detects that a draft endpoint pair already exists, it reports the rejection through the existing targeted diagnostic path using the exact target snap. This selects/focuses the snapped terminal rather than emitting status-only feedback.
- No synthetic draft-connection selection key was introduced; the existing canonical terminal identity resolver remains authoritative.
- Added a focused regression for targeted duplicate rejection.
- Static source/test/register reconciliation only. Tests, imports, CI, Qt runtime, stale-target handling and GUI focus acceptance have not been run.


### SLD-17 — Canonical terminal rejection identity regression (2026-12-17)

- Added parameterized regression coverage for `WireTool._report_targeted_feedback()`: committed equipment terminals resolve to `(equipment_id, terminal_role)`; draft equipment terminals resolve to `(draft_id, DRAFT_TERMINAL, terminal_role)`.
- Both paths must call `Controller.show_targeted_diagnostic(..., domain="terminal")`; generic status feedback is rejected by the regression.
- This complements the existing duplicate draft-wire targeted rejection and ValidationProjection allow-list corrections already integrated into this branch.
- Status: regression authored and fetched back; not executed. Full command-family, stale-target and active-document GUI acceptance remain open.

### SLD-17 — Unified WireTool Application-command rejection feedback (2026-12-17)

- Consolidated the `ApplicationError`/`ValueError` exception path and unsuccessful `ApplicationResult` path into `_report_connection_rejection()`.
- Both outcomes now apply the same preview-invalid state, terminal marker feedback, exact snapped-target diagnostic navigation and preview refresh sequence.
- Added a focused regression asserting the ordered feedback sequence and preservation of the exact target snap.
- Status: source and regression authored; not executed. Command-family tests and active-document Qt acceptance remain open.


### SLD-17 — Target unsuccessful electrical insertion results (2026-12-17)

- Audit found an asymmetric path in `ElectricalInsertionTool.on_mouse_release`: raised `ApplicationError` and retryable `RuntimeError` failures used `_report_targeted_feedback`, but an unsuccessful returned `ApplicationResult` used status-only feedback.
- Changed the unsuccessful-result branch to use the same targeted connection diagnostic, keyed by the already-resolved `target.connection_id`; no endpoint identity is inferred from error text or Core metadata.
- Added a regression for a failed insertion result, asserting the exact connection identity/domain and retained retry target.
- Status: source and regression authored; not executed. Active-document diagnostic navigation remains acceptance work.


### Workspace preferences — 2026-12-17

| ID | Requirement | Current status | Remaining acceptance |
|---|---|---|---|
| WB-PREF-01 | Workspace-specific region visibility schema | Code present — unintegrated | Bind persisted visibility to WorkspaceManager candidate layout and canonical region realization |
| WB-PREF-02 | Workspace-specific splitter dimensions/proportions schema | Code present — unintegrated | Capture/apply actual splitter state in SLD, Control, Protection and Study editors |
| WB-PREF-03 | Schema, workspace, region, type and feasible-dimension validation | Code present — unverified | Add focused source regressions; execute only when testing is authorized |
| WB-PREF-04 | Restore through WorkspaceManager → WorkspaceController → WorkspaceRealizer | Implemented — unverified | Static source fetch-back; GUI transition and rollback acceptance deferred |
| WB-PREF-05 | Rollback on realization failure | Implemented — unverified | Failure-injection/runtime acceptance deferred |
| WB-PREF-06 | Canonical defaults and deterministic reset | Implemented — unverified | Reset GUI acceptance and splitter default proportions deferred |
| WB-PREF-07 | Keep preferences outside electrical project data | Implemented — unverified | Static composition inspection; persistence location is QSettings |

The persistence contract is authored in `ui/workspace/workspace_preference_store.py`.
Activation, splitter capture/restore, rollback and reset are now wired. GUI acceptance remains deferred; no runtime success is claimed.
No tests, imports, GUI, CI or runtime checks were run.

### SLD-17 — PT/CVT shunt rejection navigation (2026-12-17)

- Audited `_commit_shunt()` and the Application shunt attachment result contract. Added `_report_shunt_rejection()` for unsuccessful results, structured `ApplicationError`, retryable persistence-gate errors and expected construction/validation errors.
- The reporter prefers explicit `equipment_id` + `terminal_role` from structured error details; otherwise it targets endpoint B only when it is a canonical terminal `EndpointReference`. Bus attachments and ambiguous endpoint-pair failures remain status-only; no locator is inferred.
- Added regressions for structured-detail targeting and selected-terminal fallback.
- Status: source and regressions authored; not executed. Bus attachment targeting and active-document Qt navigation remain acceptance gaps.

### Workspace preferences — activation and editor integration (2026-12-17)

- Wired the UI-owned preference store into application composition and WorkspaceController.
- Workspace activation now loads the matching workspace record and passes it to WorkspaceRealizer; the realizer applies visibility and splitter dimensions after editor activation, inside its existing rollback boundary.
- WorkspaceRealizer captures the previous editor's visibility and splitter sizes before transition and reapplies them if candidate realization fails.
- SLD, Control, Protection and Study editors now expose stable region-visibility and splitter-size capture/restore methods.
- Corrected splitter identifiers to match actual editor composition: SLD uses body/center/sidebar; Control, Protection and Study use body/left/center/sidebar/bottom.
- SLD region-visibility changes are persisted immediately; splitter dimensions are captured on workspace transition, deactivate or close.
- Explicit WorkspaceLayout application remains authoritative and is not overwritten by stored preferences.
- Static source fetch-back only. Tests/imports/CI/runtime/GUI checks were not run. Reset-to-default semantics and resize-time persistence still require final integration.

- Completed deterministic Reset to Default: the controller removes only the active workspace's saved preference record, the realizer clears editor user overrides before applying canonical defaults, and failed realization restores the previous saved preference record and rebinds change notifications.
- Splitter drag notifications now persist current dimensions for all four editor workspaces. Zero-geometry splitter vectors are omitted rather than stored as unusable dimensions.

### SLD-17 — PT/CVT Bus-attachment diagnostic navigation (2026-12-17)

- Preserved `EndpointReference.bus(bus_id, attachment_id)` as the diagnostic identity; no synthetic terminal role or new Core identity is introduced.
- Extended MessagesPanel and PropertiesPanel navigation to accept a locator-resolved selectable identity/domain while retaining legacy boolean locator callbacks.
- The main SLD locator resolves the active Bus graphics item, validates and focuses its exact `attachment_position(attachment_id)`, then selects the owning Bus node. Missing Bus items, unsupported anchors and stale targets fail closed.
- PT/CVT shunt rejection reporting emits `bus_attachment` targets for canonical Bus endpoints or structured `bus_id` + `attachment_id` details. Terminal targeting remains unchanged.
- Added regressions for Bus target emission, structured identity precedence, locator-to-node selection, legacy boolean compatibility and stale-target rejection.
- Status: source and regressions authored; not executed. Active-document Qt click-through remains an acceptance check.


### SLD-17 — Equipment-terminal diagnostic anchor navigation (2026-12-17)

- Audited the integrated PT/CVT terminal target shape: `(equipment_id, terminal_role)` is not a graphics `object_id`, so the prior composition-root locator could not resolve it directly.
- Added `focus_sld_diagnostic_target()` as a presentation-only resolver shared by the composition root. For terminal diagnostics it finds the active EquipmentItem, resolves exactly one matching `snap_points()` terminal anchor, centers the viewport on that anchor, and returns the owning equipment node/domain for SelectionManager selection.
- Existing Bus-attachment exact-anchor handling and ordinary node/connection navigation are retained in the shared resolver.
- Missing equipment, hidden items, missing/duplicate terminal anchors and stale targets fail closed; no guessed locator or new Core identity is introduced.
- Added focused tests for exact terminal focus, Bus compatibility, ambiguous/missing terminal anchors and hidden equipment.
- Status: source and regressions authored; not executed. Qt click-through and CI remain acceptance checks.


### Preference restore validation and transaction closure — 2026-12-17

| ID | Requirement | Current status | Remaining acceptance |
|---|---|---|---|
| WB-PREF-01 | Independent visibility for SLD, Control, Protection and Studies | Manager candidate layout and all four editor adapters implemented — unverified | Run per-workspace visibility round-trip and contextual visibility checks |
| WB-PREF-02 | Per-workspace splitter dimensions and proportions | All four editors capture/apply sizes; controller derives normalized proportions — unverified | Verify resize scaling and optional splitter configurations on actual windows |
| WB-PREF-03 | Schema, workspace, region, type and feasible-dimension validation | Store, manager and editor adapters reject incompatible values — unverified | Execute malformed/stale/unknown-region/child-count/minimum-extent regressions |
| WB-PREF-04 | Restore through WorkspaceManager → WorkspaceController → WorkspaceRealizer | Integrated in source — unverified | Verify all application composition and project lifecycle entry points |
| WB-PREF-05 | Rollback on realization failure | Realizer restores previous captured editor preferences; controller retains persisted values on failed reset — unverified | Inject editor activation and preference application failures and inspect rollback |
| WB-PREF-06 | Canonical defaults and deterministic reset | Reset clears overrides through the existing realization transaction and removes settings only after success — unverified | Verify reset behavior for each workspace and failure retention |
| WB-PREF-07 | Presentation preferences isolated from electrical project data | UI-owned QSettings store remains separate from project serialization — unverified | Inspect project save/reopen and confirm no preference fields enter .gridforge data |

This contribution is code hardening and integration against the latest fetched #1696 source. Runtime acceptance remains explicitly pending because testing was prohibited for this work slice.


### SLD-17 — Duplicate node diagnostic target suppression (2026-12-17)
- ValidationProjection gathers identities reported by SLD_NODE_ID_DUPLICATE and suppresses navigation for every sibling issue carrying the same ambiguous SLD node ID.
- All validation rows remain visible; unique node identities retain their existing navigation target.
- Focused regressions authored for duplicate suppression and unique identity preservation.
- Status: source and regressions authored; not executed. Qt click-through remains pending.

### SLD-08 — Committed Simple Wire Bus-attachment reconnect (2026-12-17)
- ReconnectSimpleWireConnectionCommand accepts canonical Bus attachment endpoints in addition to equipment terminals.
- SelectTool normalizes replacement endpoints as terminal or Bus TopologyEndpointReference and validates committed endpoint snapshots against both supported endpoint kinds.
- Existing Application transaction, endpoint snapshot fencing, project/document scope, stable connection identity and SLD refresh remain authoritative.
- Status: source integrated; endpoint-kind regressions and live SLD reconnect acceptance remain pending.


### SLD electrical insertion — canonical creation parameter enforcement (2026-12-17)

- `ElectricalInsertionService._validate_creation_parameters()` now derives required engineering fields from the canonical Application `CreationDefinition`; the insertion service no longer carries an incomplete duplicate required-field table.
- New Breaker insertion requires voltage/current/interrupting ratings; new Disconnector insertion requires voltage/current ratings; Transformer and CT insertion use their canonical required parameter definitions.
- Existing equipment insertion passes an explicit empty required-field override so the existing Core object is reused without being reconstructed from creation data. Existing equipment type, terminal identity, physical conductor construction and topology checks remain active.
- Added regressions for missing canonical engineering parameters and the existing-equipment reuse exception.
- Status: implementation and regression source authored; tests not executed. Core insertion, SLD projection, persistence and undo/redo runtime acceptance remain pending.

- Contribution tracking: Draft PR [#1823](https://github.com/SubhenduMishra29/GridForge/pull/1823), targeting `ui-rebuild/engineering-workbench-foundation` at base SHA `61628a7346b11218459a5d6df4884bb328ade06e`. Kept Draft; reconciliation and runtime acceptance remain pending.


### SLD-08 — committed Bus attachment wire authoring (2026-12-17)
- BusItem exposes presentation-only node-kind metadata; MouseEventAdapter carries it in CanvasHitTarget without changing the canonical Bus object identity.
- WireTool routes an explicit committed Bus-body hit to SnapSystem.snap_bus_attachment for that Bus ID. It does not use global nearest-object snapping as a fallback when the Bus attachment cannot be resolved within the endpoint tolerance.
- This closes the committed-Bus endpoint resolver gap for the existing DraftNetwork Bus/Breaker authoring path. Application-owned DraftNetwork commands, commit validation, Core connectivity and SLD projection remain the mutation authorities.
- Regressions authored for exact Bus resolver dispatch, fail-closed no-fallback behavior and hit metadata propagation. Tests not executed; interactive Bus–Breaker–Bus acceptance remains open.


### SLD-20 — Electrical connection and insertion coverage audit (2026-12-17)
- Source-audited the built-in equipment catalogue, canonical Draft endpoint kinds, DraftConnection Simple Wire contract, shared connection preflight, Core EndpointCompatibility/electrical-boundary resolver, phase-domain conductor validation, and Application electrical insertion contracts.
- Canonical endpoint families: Bus attachment, equipment terminal, and Core Junction. Junction is a topology endpoint, not an equipment terminal. DraftConnection represents Simple Wire only. Line and Cable are modeled branch equipment with FROM/TO terminals, not alternate wire kinds.
- Built-in SLD equipment families: Bus; Line/Cable/Transformer; Switch/Breaker/Disconnector/Fuse; Load/Generator/Synchronous Machine/Motor; Shunt/Capacitor/Reactor; Solar/Battery/Grid; CT/PT/CVT; Relay.
- Existing insertion contracts: Breaker, Disconnector, Transformer and CT primary are series candidates. PT and CVT primary are shunt-only and require explicit conductor/phase mapping; phase-to-earth remains rejected until a typed earth endpoint is available.
- This is a source inventory, not proof that every pair is supported or accepted. Core EndpointCompatibility and phase-domain rules remain authoritative; invalid pairs must reject rather than be made connectable by a generic UI fallback.
- Open coverage requiring explicit positive/negative regression and/or GUI acceptance: CT/PT/CVT secondary-to-measurement/protection circuit wiring; neutral/earth attachment cases; source/load/shunt terminal combinations; Line/Cable branch creation and replacement; all supported Junction endpoint combinations; and the complete equipment/terminal pair matrix.
- Next implementation: derive a parameterized endpoint-pair matrix from canonical Core terminal roles and compatibility rules, then add positive and negative Application/Core regressions and close any missing command/UI paths. Tests and GUI checks were not run; no CI, imports, startup or runtime checks were run.


### SLD-21 — Measurement-secondary isolation across all topology endpoint kinds (2026-12-17)
- Core now validates every Simple Wire topology pair through EndpointCompatibility.validate_topology_pair, including terminal↔Bus, terminal↔Junction and terminal↔terminal relationships.
- CT/PT/CVT measurement-secondary terminals are rejected from ordinary Simple Wire wiring even when the opposite endpoint is a Bus attachment or Junction. Terminal-to-terminal phase/domain compatibility remains unchanged.
- DraftNetwork authoring preflight invokes the same shared Core rule rather than skipping compatibility whenever a Junction participates.
- Junction membership and ownership remain validated by Network/DraftNetwork; this correction does not relax endpoint membership, terminal occupancy, duplicate-wire or transactional checks.
- Regressions authored: CT S1→Bus reject; CT S1→Junction reject; CT/PT/CVT secondary-family→Junction reject; CT P1→Junction accept; DraftNetwork Core CT S1→Junction reject. Tests not executed.
- Status: source correction and regression source committed; static fetch-back pending, runtime/GUI acceptance pending.


### SLD-22 — Line/Cable branch replacement Core commit boundary (2026-12-17)
- Added a parameterized regression for Line and Cable covering the full authoring-to-commit path: original Draft Simple Wire → modeled Line/Cable with FROM/TO terminals → two Simple Wire leads → Commit Network.
- Acceptance assertions cover deterministic Core equipment identity, both endpoint relationships to the original Bus attachments, canonical SLD node and lead projections, removal of the replaced original wire, and project undo/redo.
- This is source-level regression coverage only. No test execution, GUI acceptance, load-flow or other electrical study verification is claimed.
- Commit: dc20ecd54db2262e350cd09d5929f7a36281a0ee. PR #1696 remains Draft.


### SLD-23 — Series branch terminal compatibility (2026-12-17)
- Core endpoint domain map now classifies Transformer FROM/TO and Breaker/Switch/Disconnector/Fuse from/to as primary power-path terminals, consistent with Line/Cable FROM/TO and CT/PT/CVT primary sides.
- This supports direct Line/Cable-to-Transformer and Line/Cable-to-switchgear Simple Wire topology. Measurement-secondary endpoints remain excluded; equipment terminal occupancy remains single-connection.
- Added parameterized source regressions for Line and Cable connections to Transformer and Breaker terminals and duplicate occupancy rejection.
- Code commit: 202519d5074aff458c815329f5f58ee27a3cee23. Regression commit: c9c9a9c8559851f91893c01d2eca3e29dc8e5f6b. Tests were not executed; GUI/electrical study acceptance remains outstanding.


### SLD-24 — Restored topology snapshot endpoint compatibility (2026-12-17)
- DraftNetwork commit diagnostics now apply the same canonical topology-pair compatibility rule to all captured/restored connection endpoint kinds. Junction endpoints no longer bypass measurement-secondary and terminal-domain validation.
- Added a regression simulating a restored graph containing CT S1→Core Junction and asserting the commit-boundary diagnostic rejects it. This complements the existing incremental-authoring and Core ConnectivityStore rejection coverage.
- Source correction and regression authored; tests not executed. No CI, imports, startup/runtime, GUI or numerical checks. Broader phase/conductor-domain pair coverage remains open; no claim is made that the complete equipment matrix is accepted.


### SLD-25 — Single-terminal power equipment endpoint domain (2026-12-17)
- Canonical single-terminal power families (Grid, Generator, Load, Shunt, Capacitor, Reactor, Solar, Battery, Motor, Synchronous Machine) now resolve to the primary electrical domain in Core EndpointCompatibility.
- Direct power-path Simple Wire pairs can therefore connect single-terminal equipment with Line/Cable, Transformer, switching equipment and other single-terminal power assets without a generic-vs-primary false rejection. Bus-mediated connections retain their existing shared-topology behavior.
- Added positive parameterized terminal-pair regressions and negative CT/PT/CVT measurement-secondary isolation regressions. Tests not executed.
- Scope limitation: this classifies terminal electrical domain only. It does not establish compatible phase sets, conductor ordering, voltage levels, neutral/earth return, ratings, or study readiness. Those remain separate compatibility and engineering checks.


### SLD-26 — Branch series topology and conductor-domain boundary (2026-12-17)
- Added positive regression for a distinct Line terminal joined to a Cable terminal in the primary power-path domain; added negative regression for joining FROM and TO terminals belonging to the same Line.
- Confirmed the current endpoint identity contract does not expose phase/conductor assignments. BranchConductorSystem has an explicit physical conductor inventory, including distinct phase, neutral, protective-earth, screen and pilot roles, but that information is not yet bound to each Simple Wire endpoint for cross-equipment compatibility.
- Phase/conductor mapping, neutral/PE/earth attachment and branch conductor ordering remain explicitly unverified and unimplemented at the Simple Wire boundary. Do not infer phase compatibility from the primary-domain classification. Tests not executed; no CI/runtime/GUI/numerical checks.


### SLD-27 — Exact physical-conductor identity at an SLD endpoint (2026-12-17)
- Added a Core phase-domain graph resolver requiring both the canonical TopologyEndpointReference and the stable conductor_id. This closes the identity lookup gap between equipment-scoped physical conductor inventory and terminal-specific phase-domain nodes.
- Resolution fails closed when the conductor identity is absent at the endpoint or when the same conductor ID is presented against a different equipment endpoint. Existing role-based resolution remains available for role-oriented consumers.
- This does not introduce automatic phase transposition, implicit neutral/PE/earth continuity, or conductor mapping for bundle-level Simple Wire persistence. Tests authored only; no tests or runtime checks run.


### SLD-28 — SLD editor source-integrity correction (2026-12-17)
- Fixed the malformed `_region_splitters` initialization in `ui/editors/sld/sld_editor.py`: the body/center/sidebar splitter map is now completed before signal connections are registered.
- The latest existing startup workflow identified this file as the first source-integrity failure and skipped application startup and all later runtime checks. This correction is source-only; it does not establish startup, Qt or functional acceptance.
- Commit: 6995056965f688afca8f85f9a15cdc396dca4410. No tests/imports/CI/workflows/runtime/GUI checks were run for this correction.


### SLD-29 — Phase-domain Busbar aggregate identity (2026-12-17)
- Added `BUSBAR_CONDUCTOR` as a distinct internal graph-node kind. `BUS_CONDUCTOR` remains the exact canonical SLD Bus attachment vertex and must retain a Bus attachment topology reference; the synthetic Busbar equipotential aggregate has Bus/conductor identity but no fabricated SLD endpoint.
- Updated branch, transformer, switchgear and single-terminal injection builders to use the aggregate kind for Busbar nodes. Added regression source covering phase A/B/C aggregation, exact attachment identity, and serialization/invalid endpoint rejection.
- This corrects the exact constructor invariant responsible for four failures in the previous phase-domain workflow (head `c6616c09a282767f4f277aba80c367642c0f13`). The regression source is authored only; no test execution or new CI result is claimed.
- Commits: `b6bea96f4256af065f1f7c60e380021615e4f293`, `a1e056327691eae98b7eb400f61bb31c1097c4c3`. Verification boundary: source fetch-back only.


### SOLVER-01 — Solver project-scope authority fixture contract (2026-12-17)
- Production wiring already binds the Application-owned orchestrator to the active `ProjectLifecycleService` project ID and activation generation; solver creation remains fail-closed without that binding. Measurement authorization additionally checks the exact current activation scope.
- Updated isolated orchestration regressions to bind an explicit test project scope for normal solver lifecycle scenarios. Added a negative case proving an unbound orchestrator cannot create a solver instance. Existing topology revision and active-project checks remain unchanged.
- No tests/imports/CI/workflows/runtime/GUI/numerical checks were run. The existing 23-failure workflow result is not represented as resolved pending an authorized future run.
- Commits: `c59bc81ac647dd19188d25eac015d0365f796cf5`, `978ba56c322090ce4a76cb4327508521eab037b1`.

### SOLVER-02 / STARTUP-01 / DRAFT-CORE-02 — 2026-12-17

- Startup correction: `StudyProjection` now imports the existing Application `StudyQueued` event. The event contract already existed; the failure was an omitted import.
- Solver provider test harnesses for generator, motor and load now bind a deterministic project-scope authority, including the generator Application-orchestrator regression. Production project authority and fail-closed behavior are unchanged.
- Draft/Core fixtures now use canonical draft Bus IDs, explicitly include draft Bus equipment for the presentation-layer round-trip, and preserve the exact selected wire connection/route/layer metadata in Line/Cable branch-replacement commands.
- Corrections are source-level only. No tests, imports, startup, CI, GUI or numerical checks were run locally. Workflow rerun/acceptance remains pending.
- PR #1696 remains Draft; no issue closure or merge is authorized.

### STARTUP-02 / DRAFT-CORE-03 — 2026-12-17

- Reports workspace startup correction: import `QHBoxLayout` from the centralized `ui.core.qt` boundary.
- Draft commit fixture correction: explicitly scope Bus endpoints to the active DraftNetwork when the Bus is itself a draft asset; Line/Cable replacement retains draft ownership for both original Bus endpoints.
- Commit-boundary assertions now inspect the canonical nested topology endpoint mapping instead of assuming root-level equipment identity fields.
- Source-level changes only; no local tests/imports/startup/CI/GUI/numerical checks run. New GitHub workflow verification is pending. PR #1696 remains Draft.


### C-06 — Bus attachment Inspector continuity correction (2026-12-17)
- Committed Bus attachment selection now has a dedicated Application read-model projection instead of being interpreted as an ordinary equipment terminal.
- The committed Inspector resolves the exact canonical `bus_id + attachment_id`, validates the Bus attachment inventory entry, and lists only Simple Wire relationships incident to that exact attachment. Missing/ambiguous attachment identities and malformed/duplicate connection identities fail closed or remain visible as diagnostics.
- Draft Bus attachment Inspector now lists its exact DraftNetwork Simple Wire incidences and peer endpoint identities.
- Added a focused regression for draft attachment inspection and selection continuity through NetworkCommitted, NetworkChanged undo, and NetworkChanged redo, including stable draft/Core Bus identity mapping and connection references.
- No Core topology, Application command, or duplicate endpoint authority was introduced. The projection remains read-only and UI-owned.
- Verification boundary: source and regression authored; tests, imports, CI, runtime and GUI checks not executed. C-06 live acceptance remains open.
