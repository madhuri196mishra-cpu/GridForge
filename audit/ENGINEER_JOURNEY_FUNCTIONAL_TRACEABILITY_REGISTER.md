# GridForge Engineer Journey — Functional Traceability Register

**Tracking issue:** [#254 — End-to-end industrial electrical project workflow and functional traceability audit](https://github.com/madhuri196mishra-cpu/GridForge/issues/254)  
**Umbrella audit:** [#79 — Architectural & Practical Gaps](https://github.com/madhuri196mishra-cpu/GridForge/issues/79)  
**Authoritative source repository / branch:** `SubhenduMishra29/GridForge` / `main`  
**Working register repository / branch:** `madhuri196mishra-cpu/GridForge` / `main` (subordinate implementation workspace; not an authority over master)  
**Master baseline checked:** `fb20972924b0584bd4894892d9d3f56c7372ef3b` (2026-12-05)  
**Register opened:** 2026-12-05  
**Audit mode:** Static source inspection and cross-boundary tracing first  
**Production changes:** None authorised  
**Runtime / GUI / tests / simulations / CI:** Not performed as part of this audit  
**Overall status:** BASELINE FORMALISED — JOURNEY SOURCE AUDIT PENDING

---

## 1. Purpose

This register defines the complete workflow an electrical engineer should be able to perform in GridForge, from creating a project through electrical network construction, SLD authoring, equipment configuration, protection and control engineering, studies, persistence and deliverables.

It is a journey-level functional traceability register. It must not be treated as proof that the listed capabilities are implemented or operational. Each stage will be traced from the user-visible entry point to the authoritative Application/Core behavior and back to the corresponding projection or result.

The register complements, rather than replaces, `audit/MASTER_AUDIT_REGISTER.md`, existing issue records and the historical audit reports.

## 2. Representative industrial electrical project

Use one fictional, representative industrial distribution system consistently across the audit:

- Utility supply / incoming incomer and metering.
- Main medium-voltage switchgear, bus sections and bus coupler.
- Power transformers supplying low-voltage switchboards.
- LV feeders, cables, motors, static loads and reactive compensation.
- Optional standby generator / alternate source and operating scenarios.
- CTs, PTs/VTs, protective relays, breakers, fuses and protection zones.
- Measurement channels, control signals, permissives, interlocks and trip relationships.
- One or more SLD documents, study cases, reports and project revisions.

This is a software audit fixture, not a specification for a particular plant. Do not introduce environmental/process engineering, fire detection or suppression, fire pumps, emergency shutdown, or general plant/facility management. Keep the scope electrical: power-system modelling, equipment, SLD, measurement, protection, control, supported studies and engineering deliverables.

## 3. Status vocabulary

| Status | Meaning |
|---|---|
| NOT AUDITED | No current-source trace has yet been completed for this journey stage. |
| IMPLEMENTED — STATIC | The inspected source establishes the relevant path/contracts; runtime behavior remains unproven. |
| PARTIAL | Some path exists, but a required user operation, handoff, validation or lifecycle behavior is incomplete. |
| MISSING | No implementation path was found after a sufficiently scoped source search. |
| ARCHITECTURE GAP | An implementation crosses or duplicates an ownership boundary or violates a frozen invariant. |
| UNVERIFIED | Source suggests a capability, but the required caller-to-consumer or lifecycle proof is incomplete. |
| RUNTIME VERIFIED | Reserved for separately authorised execution evidence; not available from static inspection. |

Never use IMPLEMENTED as a synonym for launch-ready. Record source evidence and runtime evidence separately.

## 4. End-to-end journey matrix

All rows begin as **NOT AUDITED**. Existing issue references are candidate reconciliation links, not declarations that the linked issue fully covers or resolves the row.

| ID | Engineer journey / intent | Required user experience and functional outcome | Trace boundary and evidence required | Candidate existing issues | Status |
|---|---|---|---|---|---|
| EJ-01 | Create a new project | Clear New/Open/Recent project entry; name, description, units, frequency, standards, base conventions and template; useful initial workspace; recoverable validation | `main.py::_new_project` → `ProjectWorkspaceApplicationAdapter.new_project` → `Application.new_project` → `ProjectLifecycleService.new_project` → `ProjectContext` / fresh Network / SLD presentation → workspace activation and `ProjectWorkspaceChanged`; save/open via Application lifecycle and canonical `.gridforge` package | #255 (new project setup/configuration); #247 (action discoverability); #245/#246 (workspace); #254 | PARTIAL — lifecycle exists; setup workflow/settings missing |
| EJ-02 | Save, close, reopen and revise project | Explicit save/dirty state; Save/Discard/Cancel; reopen without lost or duplicated engineering state; revision-aware changes | UI lifecycle → Application persistence/lifecycle → canonical package/schema/migration → rehydrated Core/Application state → rebuilt projections | #174 (historical fork mapping of root #750); #245 (workspace preferences, separate scope); #96 (activation read-only audit); #79 | PARTIAL — canonical project state round-trip is implemented in source; runtime and activation/layout edge cases remain unverified |
| EJ-03 | Define system structure | Engineer-facing definition of nominal voltage levels, buses/bus sections, utility/generator sources, bus couplers, electrical groupings and reusable operating configurations; validation of source/bus compatibility | SLD equipment browser/tool → CreationDraft → Application DraftNetwork → CommitNetworkCommand → canonical CreationDefinition/CreationCommandPreparer → immutable model command → Application ModelCommandHandlers/ModelService → Core Network/Topology → SLD projection; study-side bus roles and voltage bases remain explicit | Root #1413 (Grid source/slack semantics); #1415 (switching topology vs Power Flow network); #1454 (switchgear/busbar assembly); #1477 (industrial electrical distribution); #1427/#1498 (capability and GUI acceptance); fork #32/#237 | PARTIAL — bus/source/switch primitives and transactional draft-to-Core path exist; no dedicated project voltage-level/area/bus-section hierarchy or reusable project operating configuration found; creation validation and study/topology integration have material gaps |
| EJ-04 | Find and place equipment | Searchable categorized library; drag/drop, search-insert and contextual insertion; stable equipment identity; useful preview and creation draft | Equipment Browser/ToolManager/CreationContext → CreationDefinition/Draft → Application prepare/execute → Core equipment/terminals → semantic event/projection | #252; #32; #156; #234 | NOT AUDITED |
| EJ-05 | Configure equipment engineering data | Equipment-specific parameter sets, units, ranges, required fields, coupled constraints, validation, Apply/Revert, multi-selection behavior and clear impact feedback | Properties/engineering editors → parameter intent/command → Application validation/transaction → Core configuration → read model/inspector refresh | #249; #248; #32 | NOT AUDITED |
| EJ-06 | Connect equipment and construct topology | Terminal-aware FROM/TO acquisition; compatible snapping; occupancy/cardinality; visible valid/invalid/unknown preflight; no visual-only false connections | Wire/connection tool → EndpointReference/command → Application validation and transaction → Core terminal relationship/topology → connection projection | #237; #104; #106; #156; #236 | NOT AUDITED |
| EJ-07 | Generate and refine the SLD | Initial auto-layout; readable symbol/label placement; incremental layout that preserves existing layout; manual move/rotate/flip/align; obstacle-aware routing; multi-sheet support | Model/topology read model → SLD document/layout authoring → projection → renderer; presentation edits must not mutate electrical topology | #241; #235; #236; #234; #253; #247 | NOT AUDITED |
| EJ-08 | Add instrumentation and measurements | Place CT/PT/VT/CVT and measurement points; preserve terminal roles and ratios/ratings; associate channels with explicit source identities; expose signal quality/provenance | Instrument editor → Application commands/services → Core instrument/measurement definitions → channel provisioning/registry → UI measurement projection | #32; #79; GF-PROT-042; #120 candidate | NOT AUDITED |
| EJ-09 | Configure protection | Associate protected equipment, CT/PT channels, relays and breakers; set relay functions/settings; define zones, trip mappings and coordination; distinguish placed vs configured vs connected protection | Protection workspace/editor → Application protection services/commands → Core protection semantics/runtime composition → measurement/channel bindings → trip action/result projection | #79; #107; #111; #115; #123; GF-PROT-042 | NOT AUDITED |
| EJ-10 | Build control and interlocking logic | Signal browser; graphical logic/function blocks; typed inputs/outputs; permissives, interlocks, trips and feedback; detect unresolved references and invalid cycles | Control editor → immutable intent/command → Application mapping/evaluation/dispatch lifecycle → Core control semantics → events/feedback/read models | #116; #122; #123; #79 | NOT AUDITED |
| EJ-11 | Validate the engineering model | Persistent diagnostics with severity, source object, reason, navigation and correction path; distinguish blocking errors from warnings; readiness by domain and study | Validation entry point → Core/Application validation → aggregated diagnostic/read model → UI messages and object navigation | #237; #249; #32; #79 | NOT AUDITED |
| EJ-12 | Prepare and run studies | Study case setup, scenario/scope selection, preflight, asynchronous execution where required, progress/cancel where supported, clear failure/retry and revision provenance | Study UI → Application StudyService/handler/preparation → detached authoritative inputs → solver → immutable result → result read model | #37; #46; #69; #47; #59; #243 | NOT AUDITED |
| EJ-13 | Inspect, compare and interpret results | Result detail, engineering units, warnings, equipment cross-navigation, run comparison, export and stale-result/revision awareness | Result selection → Application read model/archive → result detail/comparison/export UI; preserve study execution identity and provenance | #239; #243; #244; #79 | NOT AUDITED |
| EJ-14 | Produce engineering deliverables | SLD print/export; schedules and supported reports; consistent project/revision/study references; traceable output and clear export errors | Deliverable UI → Application report/export services → authoritative project/result snapshots → output generation and status | #243; #244; #79 | NOT AUDITED |
| EJ-15 | Work efficiently across the application | Consistent navigation, contextual commands, command search, workspace persistence, keyboard/focus safety, progress/messages and plugin administration without breaking project context | MainWindow/navigation/Area→Editor→Region → workspace/action registry → Application capabilities → contextual UI projection | #247; #245; #246; #238; #240; #253 | NOT AUDITED |

## 4A. EJ-01 source audit — New Project Creation and Project Lifecycle (2026-12-05)

**Disposition: PARTIAL — canonical lifecycle and persistence foundations exist, but the engineer-facing setup experience is missing from the traced New Project action.**

### Source-backed path

1. `main.py::_new_project()` invokes `project_workspace_adapter.new_project(name="Untitled Project")` and refreshes status. No project-name/configuration dialog is called by this handler.
2. `ui/workspace/project_workspace_adapter.py::new_project()` resolves the dirty-project transition decision, captures recovery state, configures the canonical SLD presentation transaction, delegates to `Application.new_project()`, restores interaction after pre-commit failure and publishes the workspace change after success.
3. `core/application/application.py::new_project()` blocks project transitions while studies are active, applies the SAVE/DISCARD/CANCEL contract, runs the project lifecycle transition and publishes `ProjectLoaded` metadata.
4. `core/application/project_lifecycle.py::new_project()` generates/accepts one project ID, creates `ProjectContext(name, path=None)`, obtains a fresh Network and project presentation, then activates the candidate through the lifecycle activation/rollback boundary.
5. `ui/workspace/project_workspace_adapter.py::_configure_presentation_transaction()` creates an SLDDocument with the same project ID and registers the canonical presentation contract; workspace activation is coordinated through `ProjectWorkspaceLifecycle` and the existing DocumentManager/ViewManager path.
6. `core/persistence/project_package.py` defines the canonical `.gridforge` package and suffix. `core/persistence/project_persistence.py` validates/migrates the package, serializes project identity/name, Network, presentations and engineering sub-configurations, and writes a candidate package before replacement. The Application lifecycle coordinates save/load and project activation.
7. `ui/core/action_catalog.py` defines New/Open/Save/Save As/Close actions and shortcuts; `main.py` registers those routes. This proves action metadata/handler registration, not by itself the exact visible menu/command-finder surface in a running GUI.

### Confirmed gaps / limitations

- New Project creates a generic `Untitled Project` directly; no engineer-facing setup/review step is present in the traced handler path.
- `ProjectContext` contains only `project_id`, `name` and `path`. The canonical persistence project metadata is `project_id` and `name`; no project-level contract was found in these traced files for frequency, unit system, design-standard profile, base-system conventions or project templates.
- No project-template selection or optional initial system-definition flow is present in the traced creation path.
- The action catalog defines project commands, but actual discoverability/surface placement and startup landing/recent-project behavior remain UNVERIFIED in this stage.
- Project lifecycle/persistence foundations are present; this finding must not be misreported as missing save/load or as evidence of a broken transaction.
- The full startup-to-workspace activation behavior and all save/reopen runtime behavior remain UNVERIFIED because this was static inspection only.

### Required design direction

Add an engineer-facing, non-blocking New Electrical Project setup experience for identity and engineering conventions (units, frequency, supported standards and base-system conventions), with blank-project support, optional templates and optional initial network scaffolding. Persist settings through a versioned Application-owned project configuration contract and canonical package migration. Preserve the existing single ProjectContext/Network/SLD lifecycle, transactional activation/recovery and SAVE/DISCARD/CANCEL behavior. Do not place engineering truth in UI metadata or create a duplicate project/network owner.

**Issue:** [#255 — Add an engineer-facing new electrical project configuration workflow](https://github.com/madhuri196mishra-cpu/GridForge/issues/255).

**Evidence inspected:** `main.py`; `ui/core/action_catalog.py`; `ui/workspace/project_workspace_adapter.py`; `ui/workspace/project_workspace.py`; `ui/workspace/project.py`; `core/application/application.py`; `core/application/project.py`; `core/application/project_lifecycle.py`; `core/application/bootstrap.py`; `core/application/project_transition.py`; `core/persistence/project_package.py`; `core/persistence/project_persistence.py`; `docs/superpowers/specs/2026-09-04-project-document-workspace-lifecycle-design.md`; `tests/core/application/test_project_lifecycle_r3.py` (read only; not executed).



## 4B. EJ-02 source audit — Save, Close, Reopen and Project Recovery (2026-12-05)

**Disposition: PARTIAL — canonical project-package persistence and transactional activation are substantially implemented in source; runtime round-trip, activation immutability and user workspace-preference restoration remain unverified.**

### Source-backed save/load path

1. `Application.open_project()` and `Application.close_project()` call the shared project-transition preparation path, block transitions while studies are active, and preserve the explicit SAVE/DISCARD/CANCEL contract. `Application._save_project_scoped()` serializes against the Application execution lock and rejects an in-flight DraftNetwork commit or another save.
2. `ProjectLifecycleService.save_project()` captures the active project generation/network, serializes the complete live presentation collection through the configured snapshot provider, detaches the serialized payload, captures the Protection snapshot, calls the persistence saver, and only marks document/Protection baselines clean when the current state still matches the saved snapshot. It guards against project activation changing during save.
3. `ProjectPersistenceService.save()` validates the Core Network, canonicalizes SLD presentation collections, validates project cross-domain references, and writes a versioned package containing project identity/name, serialized Network, presentations, dynamic models, measurement channels, study-case definitions, instrumentation inventories, Protection/Control configuration and signal mapping, plus per-document draft networks.
4. The presentation collection stores ordered document records and `active_document_id`. The loader validates unique document IDs, project ownership, document type, schema and active-document membership. It preserves the serialized document array order; the inspected code does not sort it during normalization.
5. `ProjectPersistenceService.load()` normalizes the package path, recovers an interrupted replacement where possible, validates the manifest/package version, migrates project JSON, deserializes the Network, SLD collection, dynamic models, measurement/instrumentation, draft collection, Control configuration/mapping, Protection configuration/presentation and Study Case definitions, then validates cross-domain references before returning `LoadedProject`.
6. `ProjectLifecycleService.open_project()` loads the candidate and activates it through the single lifecycle transaction. Activation callbacks are compensated on failure; the post-network activation mode is explicitly read-only audit, not silent persisted reconciliation.
7. `core/application/bootstrap.py::activate_project_state()` transactionally activates measurement channels, Protection runtime/configuration, Control configuration/mapping, dynamic model associations, draft collection, instrumentation inventories and Study Case definitions. Loaded Study Cases are rebound to the new activation generation. Rollback restores the previous state.
8. Study results are intentionally stored outside the `.gridforge` package by `StudyResultArchive`, configured in bootstrap at `~/.gridforge/study-results`. Archive records are append-only, keyed by project identity and activation generation, checksummed and atomically published; `StudyReadService` reads archived records separately from the live StudyService. Project saves therefore do not overwrite the study history.
9. The project package writer stages a complete temporary directory, fsyncs JSON files and replaces the target directory while retaining a sibling backup during replacement. On load, `_recover_interrupted_save()` restores the latest backup only when the target package is absent. The implementation documentation itself notes that directory-entry durability is platform-specific.
10. `ProjectWorkspaceApplicationAdapter` applies transition decisions and restores workspace interaction after failed project transitions. SLD document close has document-level SAVE/DISCARD/CANCEL handling, rejects saving a document with pending uncommitted draft equipment/connections, and requires at least one SLD document to remain open.

### Confirmed strengths

- Project Network/equipment identities are serialized through the canonical network serializer, rather than reconstructed from SLD geometry.
- SLD document identities, collection order and active document are persisted separately from Core Network truth.
- Protection, Control, measurements, dynamic associations and instrumentation have explicit project-scoped serialization/rehydration paths.
- Draft authoring is not assumed to be Core topology; it is separately persisted as a document-scoped DraftNetworkCollection. Application recovery artifacts also preserve volatile draft state outside the project package.
- Study Case definitions are persisted and restored into the active Application study-case registry.
- Study execution results have a separate durable archive so saving a project does not discard result history.
- The save path protects against concurrent commits, stale project activation and clearing dirty flags for state that changed during serialization.
- Failed project activation uses a rollback/compensation boundary; normal opening is not permitted to silently mutate persisted SLD data through a reconciliation transaction.

### Remaining verification and risks

- **#96 — Reopen/Activation State Corruption Auditing remains OPEN.** The source explicitly defines read-only activation auditing and detached serialized baselines, but the reported no-op rehydration/viewport mutation scenario requires a separately authorised runtime round-trip to prove it is resolved.
- **#174 — Persistence & Schema Serialization Flaws remains OPEN** in this implementation repository (historical mapping to root #750). Current collection normalization preserves document array order, but legacy migration coordinate preservation and all schema migration paths have not been exhaustively audited in this stage.
- **#245 — Persist and restore customized Area–Editor–Region workspace layouts remains OPEN.** This is user workspace preference persistence, distinct from SLD document layout persistence in the project package. Do not conflate these authorities.
- Study results are not embedded in the project package. They depend on the separately configured archive root and archive read path; moving/copying a `.gridforge` package alone does not carry the external archive. The source uses a per-user home-directory archive root in bootstrap.
- Project metadata in the canonical package remains project ID/name; the EJ-01 project engineering conventions/setup gap (#255) is not closed by this save/load path.
- Save/close/reopen and recovery behavior have not been exercised in a running application. No tests, GUI, runtime, simulated crash, migration fixture or CI were executed.
- A full audit of project-level revision history/undo history durability is not established by this stage; do not equate Study Case source-revision provenance or the in-memory revision service with durable revision-history storage.

### Issue reconciliation

- [#96 — Reopen/Activation State Corruption Auditing](https://github.com/madhuri196mishra-cpu/GridForge/issues/96): retain as the explicit activation/no-op rehydration verification track.
- [#174 — Persistence & Schema Serialization Flaws](https://github.com/madhuri196mishra-cpu/GridForge/issues/174): historical implementation-side mapping to root [#750](https://github.com/SubhenduMishra29/GridForge/issues/750); retain for legacy schema/migration and document ordering/identity audit rather than creating a duplicate.
- [#245 — Persist and restore customized Area–Editor–Region workspace layouts](https://github.com/madhuri196mishra-cpu/GridForge/issues/245): separate global/user workspace preference scope; not a duplicate of SLD document persistence.
- No new issue created in EJ-02; the confirmed open issues already cover the remaining distinct scopes.

**Evidence inspected:** `core/application/application.py`; `core/application/project_lifecycle.py`; `core/application/project_transition.py`; `core/application/bootstrap.py`; `core/application/read_service.py`; `core/persistence/project_persistence.py`; `core/persistence/project_package.py`; `core/persistence/study_result_archive.py`; `ui/workspace/project_workspace_adapter.py`; `ui/workspace/document_manager.py`. Existing issue bodies #96, #174 and #245 were checked. Static source only; tests not executed.

## 4C. EJ-03 source audit — Define the Electrical System Structure (2026-12-05)

**Audit baseline:** authoritative `SubhenduMishra29/GridForge:main`, commit `fb20972924b0584bd4894892d9d3f56c7372ef3b`. This section is a subordinate working record in the implementation fork.

### Source-backed authoring and mutation path

1. `ui/tools/default_tool_registry.py` registers BusTool, GridTool, SwitchTool, BreakerTool, DisconnectorTool and related electrical equipment tools. BusTool and GridTool inherit `ModelPlacementTool`.
2. `ModelPlacementTool.on_mouse_press()` establishes placement and, where the creation contract requires it, acquires terminal endpoints. `place_creation_draft()` resolves the trusted Application `CreationContractRegistry` and stores the engineer's parameters, endpoints, placement, layer and canonical command metadata in an Application-owned `DraftNetwork`; placement alone does not create Core topology.
3. `core/application/draft/handlers.py::CommitNetworkHandler` checks the active draft snapshot, resolves the canonical creation contract, validates persisted contract metadata, checks endpoint compatibility and required connections, allocates stable Core IDs, prepares every immutable model command and connection command before the first Core mutation, then executes the prepared commands in the transaction.
4. `core/application/command_handlers.py::ModelCommandHandlers` routes `model.create_bus` and `model.create_grid` to the Application `ModelService`. `BusModelService` / `GridModelService` construct the Core objects, register them with the one canonical `Network`, and record transaction undo.
5. `core/network/network.py` and `core/network/registry.py` own canonical object identity and topology. `core/persistence/network_serializer.py` serializes the canonical Bus/Grid/equipment collections and connectivity. SLD position is consumed as presentation metadata by the Application pre-commit path; it is not a second topology authority.

### What exists in the master source

- **Bus:** `core/model/bus.py` defines a canonical Bus with stable identity, one authoritative terminal, nominal voltage (kV), frequency (Hz), voltage operating point and in-service state.
- **External source:** `core/model/grid.py` defines the external utility source with its own terminal, nominal voltage/frequency, voltage magnitude/angle, P/Q injection, short-circuit MVA, X/R, sequence impedances, impedance bases and grounding parameters.
- **Switching:** `core/model/switch.py`, `breaker.py`, `disconnector.py` and `fuse.py` provide two-terminal switching devices with service/conduction state. Separate Bus objects can represent bus sections; a switch/breaker can represent the coupler connection between them.
- **Study context:** `core/analysis/power_flow_configuration.py::PowerFlowStudyConfiguration` holds study-side bus-type assignments (SLACK/PV/PQ), base MVA, voltage bases and numerical options. It requires exactly one Slack Bus. It is a study configuration, not a reusable project-wide network operating-case manager.
- **Persistence:** Bus, Grid, switching devices and connectivity are included in the canonical Network serializer. This proves persistence of the primitives, not of a higher-level voltage-level, area or switchgear-assembly hierarchy.

### Gaps and engineering risks

1. **No dedicated voltage-level or electrical-area hierarchy found.** The current `core/model` inventory contains Bus and equipment primitives, but no dedicated `VoltageLevel`, `NetworkArea`, `BusSection` or `BusbarSection` model. No such named type was found in the current source search. Nominal kV and frequency are repeated on individual Bus and Grid objects; EJ-01 separately found no project-level engineering-convention contract. This leaves no demonstrated first-class way to define an MV/LV voltage-level catalogue, group buses/switchboards by voltage level, or apply shared conventions consistently.
2. **Busbar/coupler is primitive-level, not assembly-level.** A bus section can be represented by a Bus and a coupler by a two-terminal switching device, but root #1454 explicitly records switchgear/busbar assembly, application, interlocking and adequacy as PARTIAL. Root #1477 also records that integrated plant distribution and bus-section/coupler design are not established. Do not mistake a drawn busbar or placed breaker for a validated switchgear assembly.
3. **Topology and numerical network can disagree.** Root #1415 documents that closed switching devices contribute to Core topology/island classification, while the standard Power Flow Y-Bus preparation does not stamp/contract those switching connections. This is a material blocker for bus-section/coupler operating cases, not merely a missing GUI affordance.
4. **External Grid source semantics remain unresolved.** Root #1413 records that Grid P/Q is aggregated as a scheduled Bus injection, while Grid voltage setpoint/source impedance are not represented as Power Flow source constraints; the study uses one Slack Bus. Source identity, voltage reference, dispatch sharing and limits therefore need explicit policy and diagnostics.
5. **Creation schema is weaker than Core engineering validation.** `core/application/creation_schema.py` declares Bus and Grid nominal voltage and frequency as required with `minimum=0.0`. The parameter validator treats the minimum inclusively. Core Bus/Grid validation allows nominal voltage `>= 0`, so a zero-kV Bus/Grid can pass the inspected creation and Core model contracts. Conversely, the creation schema permits zero Hz, while Core Bus/Grid require positive frequency; an engineer can therefore enter a value accepted by the draft schema but rejected later by Core creation. This should fail early with a clear engineering diagnostic.
6. **Operating cases are study-side and incomplete as a general project workflow.** Power Flow has per-study bus classifications and voltage bases; transient scenarios are study-specific event definitions. No reusable project-level operating configuration was found in the inspected canonical model/creation contracts for normal, alternate-source, bus-coupler-open/closed and standby-generation states with revision/provenance.
7. **UI discoverability is not proven by tool registration.** The default registry includes the tools, but actual first-use visibility, contextual setup, grouped voltage-level navigation and an engineer's end-to-end ability to build/validate a distribution structure remain GUI acceptance work under root #1498.

### Required workflow/design direction

- Define project engineering conventions first (voltage/frequency/unit/standard profile, linked to EJ-01); avoid duplicating these as unrelated per-Bus defaults.
- Provide a voltage-level and electrical-grouping view (e.g. MV switchboard, LV switchboard, feeder group) as Application-owned project metadata/read models linked to canonical Bus identities. Do not create a second topology graph.
- Let the engineer create Bus sections as distinct canonical Bus objects, add Grid/Generator sources, then create incomers, bus-section breakers and couplers through the existing equipment command path.
- Add explicit validation for positive nominal voltage, positive frequency, source-to-Bus voltage/frequency compatibility, valid source/reference policy and unsupported configurations before commit or study execution.
- Provide reusable, revisioned operating configurations for normal, alternate-source, bus-coupler and standby-generator states. Each configuration must reference canonical equipment IDs and switching states; it must not mutate topology by editing SLD geometry.
- Resolve #1415 numerical switching connectivity and #1413 source/slack semantics before treating bus-coupler and multiple-source scenarios as calculation-ready.
- Keep switchgear assembly/interlocking/adequacy aligned with root #1454 and industrial electrical distribution aligned with root #1477; keep the overall capability matrix in root #1427 and GUI acceptance in root #1498.

### Issue reconciliation and disposition

- Reuse root [#1413](https://github.com/SubhenduMishra29/GridForge/issues/1413), [#1415](https://github.com/SubhenduMishra29/GridForge/issues/1415), [#1454](https://github.com/SubhenduMishra29/GridForge/issues/1454), [#1477](https://github.com/SubhenduMishra29/GridForge/issues/1477), [#1427](https://github.com/SubhenduMishra29/GridForge/issues/1427) and [#1498](https://github.com/SubhenduMishra29/GridForge/issues/1498). No duplicate issue was created in the fork while master issue-writing access is unavailable.
- **EJ-03 status: PARTIAL.** Primitive authoring and transactional Core creation exist. The higher-level engineer workflow, shared voltage-level context, operating-case management and several calculation contracts are not established. Static inspection only; no GUI, tests, imports, CI, calculations or runtime experiments were run.

## 5. Mandatory trace template for each journey stage

Each stage audit must fill the following evidence fields before assigning a final status:

1. **Engineer intent:** exact operation the engineer is trying to complete.
2. **Starting context:** project state, selected object(s), active workspace and prerequisites.
3. **GUI entry point:** exact menu, toolbar, palette, contextual action, inspector or editor; discoverability and number of steps.
4. **Interaction contract:** mouse/keyboard behavior, preview, snapping, selection, focus, disabled states and feedback.
5. **Controller/tool path:** exact source files, classes and methods receiving the action.
6. **Command/query contract:** immutable intent, command/query type and identity/payload semantics.
7. **Application path:** handler/service, transaction, validation, lifecycle, undo/redo and failure behavior.
8. **Core authority:** exact equipment/terminal/topology/measurement/protection/control/result owner; prove no duplicate authority.
9. **Publication path:** semantic event, read model, projection, SLD document/layout or study-result consumer.
10. **Persistence and revision:** save/load/migration, dirty state, revision and provenance effects.
11. **Cross-stage handoff:** what subsequent journey step consumes the output and how identity is preserved.
12. **Existing issue reconciliation:** link matching issue/PR; extend an existing issue rather than duplicate it.
13. **Evidence boundary:** inspected files and methods; state explicitly whether only static evidence exists.
14. **Disposition:** status vocabulary above, concrete gap and acceptance criteria.

## 6. Cross-stage acceptance scenarios

The audit must follow these scenarios across boundaries, not inspect each panel in isolation:

### A. Project-to-SLD
Create project → define voltage/system structure → place equipment → configure required data → connect terminals → complete/commit network → create SLD projection → save → close → reopen. Confirm stable IDs, topology, layout and engineering parameters remain consistent.

### B. SLD-to-protection
Select a feeder/transformer → add CT/PT and relay → associate measurement channels → configure protection functions/settings → define trip target/breaker relationship → validate protection zone → prepare and inspect a supported protection study. Confirm every handoff uses explicit canonical identities.

### C. Protection/control-to-equipment behavior
Create a control/interlock logic graph → bind typed signals from measurements and equipment states → validate references → evaluate/dispatch through Application-owned lifecycle → inspect resulting command/feedback semantics. Do not infer physical action or feedback from a diagram connection alone.

### D. Model-to-study-to-report
Complete a network → validate study readiness → prepare detached study inputs → execute a supported study → inspect warnings/results → compare runs where supported → generate a report → verify project/revision/study provenance.

### E. Change, undo and recovery
Modify equipment data/topology/layout → observe affected diagnostics and study validity → undo/redo supported engineering changes → save/reopen → confirm no stale projection, orphaned identity, lost layout or mixed revision.

## 7. Smoothness and usability acceptance

A journey is not smooth merely because an operation is technically possible. For each scenario assess:

- Discoverability: can an engineer find the action without knowing internal class/module names?
- Context: does the selected project/equipment remain clear when moving between workspaces?
- Efficiency: avoid unnecessary screen changes, duplicate data entry and excessive clicks.
- Feedback: show preview, validation, progress, success and actionable failure at the point of work.
- Consistency: same action has consistent behavior from menu, toolbar, context menu and command search.
- Recovery: undo/redo, cancel, Save/Discard/Cancel and failed-operation rollback behave coherently.
- Responsiveness: identify likely blocking or refresh risks statically; runtime performance requires separately authorised execution.
- Engineering integrity: visual appearance never substitutes for validated electrical state.
- Accessibility: keyboard navigation, focus safety, shortcut discoverability and readable diagnostics.
- Traceability: project, revision, study execution and exported report identities remain connected.

## 8. Frozen architecture and product boundaries

- **Core:** authoritative electrical truth — equipment, stable identity, terminals, topology, electrical quantities, measurements, protection/control semantics and engineering results. Core remains Qt-independent.
- **Application:** project lifecycle, immutable commands, CommandManager, transactions, rollback, history, revisions, persistence coordination, validation orchestration, study/control/protection orchestration, semantic events and read models.
- **UI:** project navigation, tools, editors, selection, SLD documents/layout, properties, diagnostics, study views and rendering. UI does not mutate Core directly.
- **Plugins:** extend through declared public contracts and Application-owned composition; no competing topology/equipment authority.
- **SLD:** authoring/presentation projection, not a second electrical database. Geometry, wire route and symbol location are not electrical connectivity.
- **Required mutation path:** `UI → Controller/Tool → immutable Command → Application.execute() → CommandManager/transaction → Core → semantic event → read model/projection → UI`.

Preserve Area → Editor → Region and `EngineeringEditorHost` / `SLDEditor`, as well as Save / Discard / Cancel semantics.

## 9. Existing issue reconciliation index

These are known candidate links from the current issue register and recent audits. Confirm current state and exact scope before relying on them:

- Project creation/equipment contracts: [#32](https://github.com/madhuri196mishra-cpu/GridForge/issues/32)
- Equipment browser/library: [#252](https://github.com/madhuri196mishra-cpu/GridForge/issues/252)
- Equipment engineering parameter metadata/impact: [#249](https://github.com/madhuri196mishra-cpu/GridForge/issues/249)
- Multi-selection inspector: [#248](https://github.com/madhuri196mishra-cpu/GridForge/issues/248)
- Terminal compatibility preflight: [#237](https://github.com/madhuri196mishra-cpu/GridForge/issues/237)
- Normal wire authoring/automatic routing: [#236](https://github.com/madhuri196mishra-cpu/GridForge/issues/236)
- Route editing: [#235](https://github.com/madhuri196mishra-cpu/GridForge/issues/235)
- Inline equipment replacement: [#156](https://github.com/madhuri196mishra-cpu/GridForge/issues/156)
- SLD contextual actions: [#253](https://github.com/madhuri196mishra-cpu/GridForge/issues/253)
- Unified navigation/action catalogue: [#247](https://github.com/madhuri196mishra-cpu/GridForge/issues/247)
- Workspace persistence/realization: [#245](https://github.com/madhuri196mishra-cpu/GridForge/issues/245), [#246](https://github.com/madhuri196mishra-cpu/GridForge/issues/246)
- Plugin Manager workspace: [#240](https://github.com/madhuri196mishra-cpu/GridForge/issues/240)
- Study handler/cancel/asynchronous execution: [#37](https://github.com/madhuri196mishra-cpu/GridForge/issues/37), [#46](https://github.com/madhuri196mishra-cpu/GridForge/issues/46), [#69](https://github.com/madhuri196mishra-cpu/GridForge/issues/69)
- Study result detail/report/comparison: [#243](https://github.com/madhuri196mishra-cpu/GridForge/issues/243), [#239](https://github.com/madhuri196mishra-cpu/GridForge/issues/239), [#244](https://github.com/madhuri196mishra-cpu/GridForge/issues/244)
- Protection integration: umbrella [#79](https://github.com/madhuri196mishra-cpu/GridForge/issues/79) and historical GF-PROT-042; reconcile before creating a new issue.

## 10. Audit execution log

| Date | Journey IDs | Work performed | Findings / issue links | Status |
|---|---|---|---|---|
| 2026-12-05 | Register baseline | Formalised project fixture, journey stages, architecture invariants, status vocabulary and acceptance scenarios. Reviewed existing master register, prior SLD-to-study/control/protection lifecycle audit, creation workflow report and operator manual for overlap/provenance. | Tracking [#254](https://github.com/madhuri196mishra-cpu/GridForge/issues/254); umbrella [#79](https://github.com/madhuri196mishra-cpu/GridForge/issues/79). | REGISTER ESTABLISHED; source journey audit not yet started |
| 2026-12-05 | EJ-01 | Traced New Project action → workspace adapter → Application → ProjectLifecycleService → project context/network/presentation; inspected canonical package save/load, project settings metadata, action catalogue and lifecycle test source (not executed). | [#255 — Project setup workflow](https://github.com/madhuri196mishra-cpu/GridForge/issues/255); existing navigation/workspace issues #247/#245/#246. | PARTIAL — lifecycle/persistence foundations exist; setup wizard and project engineering conventions missing from traced path |\n| 2026-12-05 | EJ-02 | Traced Application save/open/close and dirty-state guards; ProjectLifecycleService snapshot/activation/rollback; package serialization, migration, draft persistence, Protection/Control/measurement/instrumentation/Study Case rehydration; separate Study Result archive; workspace document close behavior; reconciled #96/#174/#245. | Existing [#96](https://github.com/madhuri196mishra-cpu/GridForge/issues/96), [#174](https://github.com/madhuri196mishra-cpu/GridForge/issues/174), [#245](https://github.com/madhuri196mishra-cpu/GridForge/issues/245); umbrella [#79](https://github.com/madhuri196mishra-cpu/GridForge/issues/79). | PARTIAL — strong static project persistence path; runtime round-trip, read-only activation edge cases and user workspace preference restore remain unverified |

## 11. Evidence discipline and completion rule

- Static source presence does not establish a working user journey.
- A GUI control does not establish that its Application command is reachable or that Core state changes correctly.
- A Core service does not establish that the engineer can discover and invoke it.
- A diagram or preview does not establish electrical connectivity.
- A study class does not establish a complete prepare → execute → result → report workflow.
- Historical audit claims must be reconciled against current `main`; retain provenance and do not silently treat old closures as current proof.
- Runtime, numerical, GUI, performance and launch readiness remain **UNVERIFIED** until separately authorised and evidenced.

The complete engineer journey can be declared source-audited only after EJ-01 through EJ-15 and all cross-stage handoffs have been traced, existing issues reconciled, and an explicit gap/readiness summary has been recorded.

## 9. Repository authority and synchronization boundary — 2026-12-05

- The authoritative source of truth is `SubhenduMishra29/GridForge:main`.
- This file and tracking issue #254 remain a subordinate working audit artifact in `madhuri196mishra-cpu/GridForge`; findings must be checked against the current master before they are accepted as current.
- Master governance/acceptance anchors include [root #1427](https://github.com/SubhenduMishra29/GridForge/issues/1427) (GridForge vs ETAP vs Extended Scope), [root #1498](https://github.com/SubhenduMishra29/GridForge/issues/1498) (GUI operator workflow acceptance), and [root #1496](https://github.com/SubhenduMishra29/GridForge/issues/1496) (launch readiness gate).
- Current checked heads: master `fb20972924b0584bd4894892d9d3f56c7372ef3b`; implementation fork `bb5f0e6283bcae2d862267a772b5687bb32491d3`; existing synchronization PR #231 head `03d742cbfcf559713cf0e73cd856b42699b76e6f`.
- The current master and fork histories are diverged. The master contains 150 commits beyond the root baseline recorded in PR #231; the direct fork-main-to-master compare is 596 commits ahead / 516 behind and reports 263 changed files. PR #231 itself is 470 commits ahead / 3 behind the current fork main.
- These changes overlap high-risk Core, Application, persistence, analysis, protection, SLD and UI paths. No fast-forward, force update, wholesale copy or broad merge is approved. Keep PR #231 OPEN and DRAFT until a path-by-path semantic reconciliation preserves fork-only dynamics, instrumentation, measurement-source, transformer telemetry and plugin work.
- The connected GitHub access is read-only on master and write-enabled on the implementation fork. No direct write to master is claimed. Until permissions/workflow allow a reviewed integration, continue source audits against master and keep this file clearly subordinate.
