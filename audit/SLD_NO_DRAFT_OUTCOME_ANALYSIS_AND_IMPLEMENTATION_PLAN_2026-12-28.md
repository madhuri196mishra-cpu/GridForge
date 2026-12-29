# GridForge V2 — No-Draft SLD Outcome Analysis and Implementation Plan

**Date:** 2026-12-28  
**Status:** DESIGN RECONCILIATION AND IMPLEMENTATION PLAN — NOT IMPLEMENTED  
**Parent decision:** One persistent SLD document and one authoring lifecycle; eliminate the separate Draft SLD lifecycle.  
**Scope:** Consolidate the recorded drawing, placement, Inspector, terminal, wire, transform, persistence, insertion and cross-workspace findings into one dependency-ordered implementation programme.  
**Restrictions:** Planning/source analysis only. No production code changes, tests, imports, compilation, CI, startup, runtime, GUI or numerical checks.

## 1. Executive conclusion

The recorded studies support the product decision: engineers must create, configure, connect, save, close and reopen an SLD in any authoring state without a separate Draft SLD concept or a whole-drawing promotion gate.

The existing implementation is not a simple duplicate data store that can be deleted. DraftNetwork is currently a persistent authoring aggregate with responsibilities spanning equipment placement, engineering configuration, endpoint identity, authoring connections, validation, document/project/activation fencing, canvas projection, undo/redo, persistence, recovery and promotion. The UI currently composes a committed SLD projection with a DraftSLD projection. Project persistence writes the SLD presentations, Core Network and draft_networks independently.

Therefore the safe change is an ownership migration, not a deletion/refactor-by-renaming. The replacement must preserve authoring behavior and data first; only then can the old lifecycle be retired.

## 2. Reconciled architecture

### 2.1 Ownership rule

- **SLD document:** owns the durable drawing and the durable authoring aggregate for that drawing: authoring elements, semantic terminal/interface declarations, authoring connections, routes, layers, incomplete/validation state, stable authoring identities and optional Core bindings.
- **Application:** owns all mutation, validation orchestration, revision/scope fencing, transactions, undo/redo integration, semantic events, read models, promotion and Core reconciliation.
- **Core:** owns validated canonical equipment, physical terminals, electrical connectivity/topology, engineering model state, studies and results. It never imports UI, Qt, graphics items, symbol classes or scene geometry.
- **UI/SLD:** owns interaction, transient cursor/gesture previews, document presentation, snapping/hit testing and rendering. It reads the one document snapshot and Application/Core read models.

### 2.2 Important layering correction

The phrase “SLDDocument owns authoring state” is an ownership statement, not permission to move engineering authority into a Qt/UI model. The new authoring record types must be renderer-neutral, serializable, and independent of Qt, QGraphicsItem and SymbolBase. Application command/service code must mutate them through a document transaction boundary. Core must not import ui.sld. The implementation must settle the exact module location and import direction before adding fields to SLDDocument.

Recommended dependency direction:
- renderer-neutral SLD authoring contracts and document data types have no UI dependency;
- SLDDocument composes/hosts those types and the existing SLD presentation model;
- Application commands/services coordinate mutations and Core promotion;
- UI projections consume immutable/detached document read models.

Do not place CreationContext, CreationDraft, SymbolBase, Qt objects, callbacks or live registry instances into persisted document state. Persist stable identifiers and versioned plain data only.

### 2.3 One visual identity, two engineering states

A placed authoring element has one stable authoring_element_id and one sld_node_id. Before promotion it has no core_equipment_id. On promotion, Core equipment is created and core_equipment_id is bound on the same authoring element and visual node. Promotion must not create another symbol or treat a label as identity.

Likewise, an authoring connection has one stable authoring_connection_id and one SLD route/presentation record. If/when promoted, it gains an explicit Core connection binding. Route geometry never determines electrical incidence.

## 3. Findings reconciled across the studies

### 3.1 Foundations already present

- SLDDocument and SLDModel already persist node/connection presentation, layers and annotations.
- SLDController already routes many presentation mutations through Application commands and dirty-state handling.
- DraftNetwork is already scoped per SLD document and has identity/revision/snapshot fencing.
- DraftEquipment and DraftConnection already preserve a broad authoring payload and typed endpoint references.
- Existing terminal role contracts, endpoint identity adapters, snapping, ambiguity handling and route ownership rules provide reusable semantics.
- Core creation and insertion transactions already validate equipment/connectivity; insertion reconciles Core and SLD presentation in one outer transaction.
- Project persistence already separates presentations from Core Network, so the existing package can evolve without making drawing geometry electrical truth.

### 3.2 Gaps that must be closed

- SLDDocument has no authoring aggregate or authoring schema/version.
- DraftNetwork and DraftSLD are still separately persisted and restored.
- Canvas composition still combines SLDCanvasSnapshot and DraftSLDCanvasSnapshot.
- Placement and Inspector still issue Draft commands and use DraftNetwork as the persistent authoring source.
- Wire creation/reconnection, endpoint snapping, deletion, transforms, insertion, clipboard/branch replacement and detached study snapshots have DraftNetwork consumers.
- Existing Core-bound SLD presentation operations and authoring-only operations have different command paths; they must converge on one document snapshot without confusing presentation edits with electrical mutations.
- Equipment terminal read models lack a complete typed interface/domain contract; automatic Control and Instrumentation projection discovery is not established.
- Migration conflict policy, legacy compatibility window, recovery semantics and promotion undo/redo need explicit acceptance.

### 3.3 Design conflicts resolved by this plan

1. **Save versus promotion:** save always persists the SLD authoring document. Promotion is explicit and partial; it is not a save prerequisite.
2. **Incomplete work:** incomplete elements/connections are valid persisted authoring records, not invalid Core equipment.
3. **Geometry versus topology:** route/symbol geometry is presentation only. Electrical incidence comes only from typed endpoint references and Core connectivity.
4. **Terminal visibility versus physical wiring:** showing a typed terminal in Control or Instrumentation does not create a Control mapping, MeasurementChannel, cable, core, terminal-block point or physical continuity.
5. **Identity:** authoring identity remains stable across promotion; Core IDs are explicit bindings. Labels and generated designations are not endpoint identity.
6. **Projection failure:** a projection refresh failure after a committed transaction must be diagnosed and retryable; it must not pretend the Core transaction failed or roll back already committed engineering state.
7. **History:** document authoring mutations and Core promotion must participate in the Application transaction/history boundary; presentation-only changes must not silently invalidate electrical studies.

## 4. Canonical document contract to implement

The exact Python class names are implementation details; the persisted contract should have these logical sections:

- `schema_version`: independent SLD authoring schema version.
- `document_revision`: monotonically increasing document mutation revision.
- `presentation_revision`: changes to geometry, symbol presentation, routes, labels and layers.
- `engineering_revision`: changes to authoring parameters, terminal contracts, semantic connections, promotion bindings and other engineering-relevant intent.
- `elements[]`: stable authoring element ID, equipment type, display name/tag, creation contract reference/version, engineering parameter values, typed terminal/interface contract, validation state/provenance, optional Core equipment binding, SLD node binding.
- `connections[]`: stable authoring connection ID, typed source/target endpoint union, connection kind, route/presentation reference, validation state/provenance, optional Core connection binding.
- `migration_diagnostics[]`: actionable quarantined conflicts and source provenance; never silently discard ambiguous legacy content.

The schema must preserve unknown extension data where safe, distinguish missing/null/default values, validate finite geometry, reject duplicate IDs, and use explicit discriminated endpoint types. Derived diagnostics are recomputed on load; historical acknowledgements/provenance remain persisted separately.

Do not create a second terminal registry. Reconcile EquipmentDefinition, CreationDefinition, SymbolDefinition anchors, Core Terminal roles, MeasurementChannel source identity and InstrumentationWiringInventory into one typed interface contract/read model. Terminal anchor coordinates remain presentation data; semantic terminal roles remain endpoint identity.

## 5. Implementation sequence and dependency gates

### Phase 0 — Close the source baseline before coding

Complete the remaining source trace of ordinary ModelPlacementTool/CreationContext placement (not only insertion into a wire), including:
- CreationDefinition and registry resolution;
- preview-to-place boundary and exact command path;
- where DraftEquipment and SLDNode are created and whether creation is one or multiple transactions;
- terminal contract and endpoint mapping creation;
- Inspector hand-off;
- undo/redo, save/load and suspended tool/activation behavior;
- event publication and current projection refresh.

Also inventory every DraftNetwork/Draft command read/write consumer, including clipboard, project merge/branch replacement, recovery, studies and multi-document activation. Produce a consumer/dependency map and classify each dependency as persistent authoring, Core authority, presentation or transient interaction.

**Exit gate:** no unclassified DraftNetwork consumer and no unresolved source path for ordinary placement.

### Phase 1 — Freeze schema and identity invariants

Define:
- authoring element/connection IDs and SLD node/connection binding rules;
- endpoint union for authoring element terminal, Core equipment terminal, Bus attachment and junction;
- interface/terminal contract and version compatibility;
- one route owner and route-ownership semantics;
- layer ownership;
- revision domains and invalidation rules;
- validation state versus recomputable diagnostics;
- promotion provenance and inverse mapping;
- migration conflict/quarantine policy.

**Exit gate:** schema review proves all fields in the migration matrix have one owner and no duplicate mutable authority.

### Phase 2 — Build document-owned authoring aggregate and transactional API

Add renderer-neutral authoring records to the SLD document aggregate. Implement document-scoped Application commands/read models for:
- add/update/remove authoring element;
- set engineering parameters;
- create/update route/reconnect/remove authoring connection;
- validate document/elements/subgraphs;
- promote selected elements/subgraphs to Core.

Every command must carry document identity and expected revision, preflight all references, mutate atomically, provide an inverse, mark document dirty and publish a scoped semantic event. Do not expose mutable internal record objects to UI.

**Exit gate:** authoring mutations have one source of truth and transaction/history behavior; Core remains untouched for authoring-only edits.

### Phase 3 — Migrate the authoring user journeys

Migrate in this dependency order:
1. Tool Shelf / ModelPlacementTool and creation contract;
2. Inspector configuration and diagnostics;
3. terminal contract/read model, endpoint resolution and snapping;
4. wire create, route edit, reconnect and delete;
5. equipment movement, rotation/mirror/scale and route attachment refresh;
6. insertion into existing Core connections and SLD/Core reconciliation;
7. mixed selection, dependency-aware deletion, undo/redo;
8. clipboard, project merge/branch replacement, multi-document activation and detached study snapshots.

Keep mouse ghosts and unfinished gestures transient. The first placement action creates a durable SLD authoring element. Every subsequent edit updates that same element identity.

**Exit gate:** every engineer journey uses document-owned records; no UI workflow reads/writes DraftNetwork.

### Phase 4 — Single projection and cross-workspace read models

Replace composite committed-plus-draft canvas projection with one SLD document snapshot capable of rendering unpromoted authoring elements and Core-bound elements. Preserve semantic terminal anchors, ambiguity handling, spatial-index invalidation, route ownership and layer/visibility policy.

Separately enrich Application equipment/interface read models and consumers:
- Power/SLD exposes power-domain interfaces;
- Control exposes eligible physical Control I/O terminals as offers, distinct from logical Control pins and explicit mappings;
- Instrumentation exposes measurement and secondary interfaces alongside explicit physical wiring inventory;
- Protection and other workspaces consume only their typed declared interfaces.

Equipment creation, update, deletion, insertion and undo/redo must publish a consistent semantic interface-change event. Consumers reread authoritative read models. Do not synthesize MeasurementChannels, Control mappings, cable/core records or terminal-block points from visibility alone. Designation allocation must be scope-aware, deterministic, collision-safe and transactional.

**Exit gate:** projections show correct typed subsets from the same canonical equipment/interface identity and recover from event loss by read-model reconciliation.

### Phase 5 — Persistence, migration and recovery

Introduce versioned migration from legacy `draft_networks`/`draft_network` into each exact SLD document. Reconcile duplicate presentation records by stable IDs and explicit ownership rules. Preserve all values, unknown extensions, routes, terminal contracts, validation provenance and Core bindings.

Migration must:
- be deterministic and idempotent;
- fail closed on ambiguous identity or conflicting route/element records;
- quarantine conflicts with actionable diagnostics rather than dropping data;
- preserve immutable historical snapshots;
- support multiple SLD documents and project activation fencing;
- preserve undo/redo and recovery behavior;
- write the new single-document representation only after complete migration succeeds.

Keep a legacy reader for a defined compatibility window. New writes omit legacy draft keys only after acceptance; do not remove the reader in the same change as the first writer.

**Exit gate:** save-close-reopen, recovery, old-project load, repeated migration, multiple documents and history preserve identical authoring identities and content.

### Phase 6 — Retire Draft lifecycle

Only after all prior gates pass:
- remove DraftNetworkCollection from Application active state;
- remove Draft commands/handlers and DraftChanged event branches;
- remove DraftSLDProjection, DraftPresentationFactory and composite canvas snapshot;
- remove separate draft save/load/restore/recovery writes;
- remove stale draft naming and UI concepts;
- retain legacy import/migration support until compatibility expiry.

**Exit gate:** repository-wide consumer inventory confirms no active DraftNetwork/DraftSLD runtime dependency; old data remains readable through migration support.

## 6. Transaction and failure rules

- A document authoring command either applies completely or has no effect.
- A Core promotion transaction either creates Core equipment/connectivity and updates SLD Core bindings/endpoint mappings together, or leaves the authoring document unchanged.
- Failed designation allocation must roll back with the creating transaction.
- Projection refresh is downstream and retryable; it is not part of the committed Core mutation's success signal.
- Ambiguous endpoint mapping, duplicate IDs, incompatible terminal contracts, unknown layers and stale revisions fail closed.
- Reconciliation must distinguish projection-owned generated companions from engineer-owned presentation; never overwrite engineer-owned routes or symbols silently.
- Undo/redo restores identities and designations, not merely visually equivalent new objects.

## 7. Acceptance matrix

| Journey | Required evidence |
|---|---|
| New SLD / placement | One document; first placed item is durable; no Draft SLD gate |
| Incomplete equipment | Save/reopen preserves parameters, terminals, status and identity |
| Inspector | Edits same authoring element; stale revision rejected; undo restores exact values |
| Wiring | Typed endpoints only; route does not infer topology; reconnection preserves connection identity |
| Transform | Terminal anchors and routes track symbol transforms without identity changes |
| Insertion | Core split, equipment creation/reuse, SLD binding and endpoint lineage remain atomic |
| Promotion | Selected valid subgraph only; detached validation; one transaction; same SLD node retained |
| Persistence | Legacy and new formats load; new writes are single-document; migration idempotent |
| History/recovery | Undo/redo, crash recovery and project activation retain stable IDs |
| Cross-workspace | Power/Control/Instrumentation show correct typed interfaces; no fabricated mappings or physical records |
| Retirement | No active Draft runtime consumer; compatibility reader remains through migration window |

## 8. Implementation governance

- Work against the agreed integration branch and fetch current branch state before each implementation batch.
- One coherent phase per change set; do not mix schema migration, UI migration and lifecycle deletion in one large change.
- Update `Modification_Register.txt`, `WORKBENCH_FACILITY_REGISTER.md` and relevant task register at each phase boundary.
- Until separately authorized, maintain source-only restrictions: no tests, imports, compilation, lint, CI/workflows, startup, runtime, GUI or numerical checks.
- Do not mark a phase complete based only on code presence. Record source evidence and, when later authorized, separate static, automated and runtime acceptance.

## 9. Immediate next action

Perform Phase 0's ordinary placement trace and complete DraftNetwork consumer inventory, then freeze the schema/identity invariants. Do not begin by deleting DraftNetwork or by adding an unreviewed authoring dictionary to SLDDocument. The first production implementation batch should be the renderer-neutral document-owned authoring aggregate plus its Application transaction/read-model boundary; placement and Inspector then migrate onto that foundation.

**Current status:** decision accepted; architecture reconciled; implementation plan recorded; no production implementation started; no runtime acceptance claimed.


---

## 10. Phase 0 source trace — ordinary equipment placement (2026-12-28)

**Branch inspected:** `balance/engineering-workbench-continuation-2026-12-25`  
**Inspection type:** GitHub source fetch and static control-flow review only. No imports, tests, compilation, runtime or GUI checks were run.

### 10.1 Actual placement path confirmed

The current ordinary `ModelPlacementTool` path is:

`Palette / ToolManager → CreationContext / CreationDraft → snapped placement preview → ModelPlacementTool.place_creation_draft() → AddDraftEquipmentCommand → Application.execute() → DraftNetwork`

Source evidence:

- `ui/creation/creation_context.py`: `CreationDraft` is explicitly transient UI creation intent. It holds values, placement, orientation, acquired endpoints, preview state and validation state. `CreationContext` owns the active session.
- `ui/tools/model_placement_tool.py`: `place_creation_draft()` resolves the Application-owned trusted creation contract, collects terminal contract, engineering data, endpoint references, placement, presentation and command mapping metadata, then constructs `AddDraftEquipmentCommand`.
- The same method explicitly states that this command does not cross the DraftNetwork-to-Core boundary. It ends the transient interaction while the authoritative draft identity remains in `Application.draft_network`.
- `ui/core/tool_manager.py` and `ui/core/controller.py` expose and forward the `place_creation_draft()` action. Their current docstrings and call chain still name DraftNetwork as the persistence destination.
- `core/application/draft/handlers.py` prepares Core creation commands from DraftEquipment only during the later whole-network commit. It resolves endpoints, prepares all equipment commands before the first mutation, and carries presentation coordinates and deterministic SLD node IDs into commit metadata.

**Conclusion:** the first accepted ordinary placement is not a Core equipment creation and is not merely an SLDDocument node creation. It creates a persistent Application DraftEquipment record. The separate Commit Network action later creates Core equipment and reconciles SLD presentation. This is the central ordinary-placement migration seam.

### 10.2 Trusted creation contract is reusable

The current Application creation contract infrastructure is suitable for reuse:

- `core/application/creation.py` defines the Application-owned `CreationContractRegistry`, immutable `CreationCommitIntent` and `CreationCommandPreparer`.
- `Application.prepare_creation_command(intent)` resolves the trusted contract and prepares the canonical typed Core command.
- `ui/creation/command_factory.py` can build a `CreationCommitIntent` from `CreationDraft`, but it calls `validate_for_commit()`, which currently requires the initial endpoint conditions and treats wiring as a DraftNetwork graph responsibility.
- The creation contract validates command ID field, engineering parameter mapping, endpoint mapping, terminal requirements, and command field dispositions.

**Conclusion:** reuse the trusted Application contract and immutable intent/preparation boundary. Do not persist the UI CreationDraft or let UI supply trusted schema mappings. However, the current `CreationCommandFactory.build()` is not by itself the final placement solution: its validation and endpoint semantics must be separated into equipment-creation readiness versus optional/incomplete connection authoring.

### 10.3 A second, already-existing Core-first placement path also exists

The Application pre-commit hook `Application._coordinate_pre_commit()` already handles ordinary typed `model.create_*` commands:

1. The originating typed Core command mutates Core within the Application transaction.
2. The hook reads the transaction-visible created object from `ApplicationResult.value`.
3. It verifies the returned Core identity against the command identity.
4. If explicit presentation coordinates exist, it adds a deterministic SLD node through `AddSLDNodeCommand` / `SLDService` inside the same transaction.
5. The originating Core command remains the single history record; the SLD projection does not create a second command/history boundary.

The hook explicitly accepts `presentation_x/presentation_y`; Bus creation also supports its `x/y` fields. If no explicit coordinates exist, the hook does not invent a placement location. It preserves an already engineer-owned SLD presentation rather than replacing it.

`Application.prepare_creation_command(intent)` already prepares typed create commands from the trusted registry. The direct Core-first architecture is therefore not hypothetical: its command preparation and atomic SLD reconciliation mechanisms are present.

**Critical reconciliation:** the repository currently contains two incompatible ordinary placement lifecycles:
- generic ModelPlacementTool persists DraftEquipment and requires later Commit Network;
- typed Core-first Application creation commands can create Core equipment and SLD node in one transaction when explicit presentation coordinates are supplied.

Do not add a third path. The migration should converge the normal user-facing placement action on the existing typed Core-first Application transaction, while introducing the document-owned authoring record only for engineering configuration or connection intent that legitimately remains uncommitted. The precise boundary between immediately creatable Core equipment and incomplete authoring-only equipment must be frozen in Phase 1; it cannot be inferred from whether a required wire has been drawn.

### 10.4 Existing SLD document commands and projection

- `core/application/commands/sld_commands.py` provides `AddSLDNodeCommand` and related presentation commands.
- `core/application/services/sld_service.py` owns the SLD document mutation handlers.
- `ui/sld/sld_controller.py` exposes `add_node()` through Application execution and marks document state dirty.
- Application pre-commit reconciliation creates the SLD node from the authoritative Core result in the same Core transaction.

This is a reusable atomic Core-to-SLD projection path. It does not yet prove that a durable, not-yet-Core-bound authoring element can be represented in the same document model; that is a separate schema/API requirement.

### 10.5 Terminal and endpoint contract implications

The placement method copies the trusted contract's `terminal_contract`, `endpoint_mapping`, `required_connection_terminals`, parameter contract, conditional requirements and field dispositions into DraftEquipment. Endpoint acquisitions are converted into typed DraftEndpointReference records with explicit `draft` or `core` scope.

The Application creation registry validates that terminal requirement records cover the terminal contract exactly once and that endpoint mappings target declared terminal roles and valid typed command fields.

**Finding:** the source already contains substantial terminal semantics, but the current representation is embedded in the DraftEquipment lifecycle. Migration must transfer the semantic terminal/interface declaration to a stable, renderer-neutral document/equipment read-model contract. Symbol anchor coordinates must remain presentation metadata; terminal role and endpoint identity must remain semantic data.

**Not yet established:** this inspection does not prove that every Core equipment family creates all physical terminal objects at creation time, nor that every terminal is currently exposed to Control and Instrumentation. The cross-workspace terminal inventory remains an open Phase 0 trace.

### 10.6 Placement dependency matrix — current evidence

| Source | Current responsibility | Target responsibility | Migration disposition |
|---|---|---|---|
| `ui/creation/creation_context.py` | Transient parameters, placement, orientation, endpoint acquisition and preview validation | Transient interaction only | Retain; separate readiness predicates from graph completeness |
| `ui/creation/command_factory.py` | Build immutable CreationCommitIntent | Prepare typed creation intent | Retain/revise; do not require completed wiring to create equipment |
| `core/application/creation.py` | Trusted contract and typed command preparation | Canonical equipment creation contract | Retain and extend only if contract gaps are proven |
| `ui/tools/model_placement_tool.py` | Preview plus DraftEquipment persistence | Preview plus Application typed create/document transaction | Migrate; remove AddDraftEquipmentCommand call from normal placement |
| `ui/core/tool_manager.py` | Tool lifecycle and draft placement forwarding | Tool lifecycle and transient preview forwarding | Retain lifecycle authority; remove draft-specific placement API |
| `ui/core/controller.py` | Exposes draft placement and whole-network commit | Expose canonical placement command; no whole-network commit UI | Migrate and later retire commit wrappers |
| `core/application/draft/handlers.py` | Deferred Core equipment preparation/commit | Legacy migration adapter until retired | Retain only during compatibility window |
| `core/application/application.py::_coordinate_pre_commit` | Core mutation + atomic SLD projection | Core mutation + stable document binding/projection | Reuse; reconcile with document-owned authoring transaction |
| `core/application/commands/sld_commands.py` | Persistent SLD presentation commands | Persistent document presentation commands | Retain and extend only for document-owned authoring records |
| `core/application/services/sld_service.py` | SLD document transaction service | Unified document transaction boundary | Retain/reconcile |

### 10.7 Identity and transaction decision refined

The existing direct Core-first path uses canonical Core equipment ID plus a deterministic SLD node ID. The target no-draft architecture must not create a temporary draft ID and later replace it with a different visual node.

For equipment that can be created immediately:
- generate/allocate the canonical equipment ID at the Application command boundary;
- create Core equipment and its SLD node under one Application transaction/history record;
- preserve the same SLD node through later engineering configuration and connection edits.

For equipment that cannot yet be represented as valid Core equipment:
- persist a renderer-neutral authoring element in the SLD document with one stable authoring ID;
- do not fabricate a Core equipment object or physical terminal;
- bind a Core ID only when a valid typed creation transaction succeeds;
- preserve the same authoring element and visual identity through binding/promotion.

The criteria for the second path must be domain-defined (required parameters, minimum equipment validity, terminal/operating constraints), not based on a generic “Draft SLD” mode.

### 10.8 Phase 0 status after this trace

| Item | Status |
|---|---|
| CreationDefinition / trusted contract resolution | Source path identified |
| Preview-to-place boundary | Source path identified |
| DraftEquipment creation | Confirmed in ModelPlacementTool |
| SLD node creation on Core-first path | Confirmed in Application pre-commit |
| Separate whole-network commit | Confirmed in Application draft handler and Controller |
| CreationContext transient ownership | Confirmed |
| Core command transaction/history behavior | Static source path confirmed |
| Terminal contract capture | Confirmed in DraftEquipment creation |
| Full Core terminal materialization by equipment family | OPEN |
| Control/Instrumentation terminal projections | OPEN |
| Inspector hand-off and post-placement edit identity | OPEN |
| Save/load migration and multi-document restoration | OPEN |
| All DraftNetwork consumers | OPEN |

**Phase 0 conclusion:** ordinary placement has a clear migration seam and an existing typed Core-first transaction to reuse. The next source trace must follow the Inspector hand-off and cross-workspace terminal/interface read models before freezing placement readiness and terminal contracts.



## 11. Phase 0 source trace — Inspector and terminal/interface availability (2026-12-28)

**Inspection type:** static source fetch on the same PR #2022 working branch. No runtime, GUI, imports, tests or compilation.

### 11.1 Inspector currently has two different editing authorities

The PropertiesPanel supports both:
- creation mode, where it renders the active transient `CreationDraft`;
- selection mode, where it renders a detached `ProjectionState` for a selected object.

For a selected `identity_kind == "draft"`, the Inspector displays Draft status, placement, terminal contract and acquired endpoint references. Draft terminals and Bus attachments have their own draft-specific identity details.

`EngineeringParameterEditor.submit()` branches on identity kind:
- draft identity → `Application.prepare_draft_engineering_update()`;
- otherwise → `Application.prepare_engineering_update()`.

Both paths execute through Application, but the draft path mutates DraftNetwork while the committed path updates canonical Core equipment.

**Finding:** Inspector already has a typed, generic parameter-intent editor. The no-draft migration should preserve this UI and eliminate the identity-kind branch by making the selected authoring element's state and optional Core binding explicit in one document read model. Before Core binding, edits update the persistent SLD authoring element. After Core binding, engineering updates use the canonical Core command path and update the same SLD element's binding/presentation. Stale selection/document/revision checks must remain.

### 11.2 Creation-mode placement is distinct from post-placement Inspector editing

`PropertiesPanelWidget.set_creation_draft()` clears the selected projection target and renders the transient CreationDraft. The final placement action is exposed through the same Inspector Apply control, which is wired to the placement callback in creation mode.

After placement, selected DraftEquipment is projected with draft identity and Draft-specific terminal details. The normal Inspector Apply path then submits `EngineeringConfigurationIntent` against the draft identity.

**Finding:** the target design needs one coherent Inspector interaction model with clear states:
- transient placement preview configuration;
- persistent authoring element configuration;
- Core-bound equipment configuration.

These are not three object identities. The transient preview is a session; the two persistent states refer to the same stable document element with or without a Core binding.

### 11.3 Core equipment read model already exposes detached terminal inventory

`core/application/read_service.py` contains `NetworkReadService._terminal_inventory(model)`. It extracts, for each Core equipment terminal:
- canonical terminal ID;
- semantic terminal role;
- endpoint ID, when present;
- phase / phase ID;
- conductor / conductor ID.

`NetworkReadService._to_read_model()` attaches this inventory to `ElementReadModel.attributes["terminal_inventory"]`, alongside `terminal_connectivity` and the equipment's other detached attributes.

`ElementReadModel` freezes its attributes and is an immutable, UI-neutral snapshot.

**Finding:** Core-backed equipment already has a detached terminal inventory read model suitable for SLD/other workspace projections. It is not yet proof that every equipment family creates all required terminals at the instant of Core equipment creation. Equipment families with no terminal objects or partial terminal materialization must be identified before declaring this contract complete.

### 11.4 Instrumentation already has explicit physical source-terminal identity

The Application read model `MeasurementChannelConfigurationReadModel` carries:
- `source_id`;
- `source_equipment_type`;
- `source_terminal_reference`.

The instrumentation endpoint resolver validates that:
- a MeasurementChannel has an explicit physical source equipment identity;
- its source-terminal reference is a Core terminal endpoint;
- the endpoint's equipment identity matches the channel source ID;
- declared equipment type and endpoint equipment type do not conflict.

`SignalEndpointResolutionReadModel` carries detached physical sink-terminal and physical-route information. `InstrumentationWiringService` owns a separate, explicit `InstrumentationWiringInventory` for physical wiring records such as terminal blocks, terminal points, carriers and routes.

**Finding:** Instrumentation already distinguishes physical terminal identity, MeasurementChannel association, signal-consumer endpoint and explicit wiring inventory. The no-draft work must not replace these with generic SLD terminal visibility or synthesize a cable/core/terminal-block record merely because a terminal is shown in the Instrumentation workspace.

### 11.5 Control and Instrumentation are not simple mirrors of SLD terminals

Current evidence establishes:
- Core terminal inventory is exposed through Application read models.
- Instrumentation uses explicit MeasurementChannel source-terminal references and explicit wiring inventory.
- Signal endpoint resolution validates Control input bindings against the active ControlSignalMapping; a visible Control input without an exact mapping remains unresolved.

**Architecture consequence:** the same canonical equipment identity may be projected into several discipline workspaces, but each workspace must consume typed interfaces and maintain its own discipline-specific binding/wiring semantics. A physical Core terminal, a Control logical pin, a MeasurementChannel, a ControlSignalMapping, a Protection input, and a physical instrumentation carrier are different concepts and must not be conflated.

**Open source trace:** identify the exact Control workspace component/pin projection and whether it currently consumes physical terminal inventory, logical Control pins, or both. Also inventory how equipment-specific terminal contracts map into eligible Control I/O and Instrumentation source/sink offers.

### 11.6 Updated Phase 0 status

| Item | Status |
|---|---|
| Ordinary placement to DraftNetwork | CONFIRMED |
| Existing Core-first typed creation and atomic SLD projection | CONFIRMED |
| Inspector creation-mode transient draft | CONFIRMED |
| Inspector post-placement DraftNetwork editing branch | CONFIRMED |
| Generic typed engineering update intent | CONFIRMED |
| Core equipment detached terminal inventory | CONFIRMED |
| MeasurementChannel physical source-terminal identity | CONFIRMED |
| Instrumentation explicit wiring inventory | CONFIRMED |
| Control input binding validation | CONFIRMED |
| Terminal materialization for every equipment family | OPEN |
| Exact Control physical/logical pin projection | OPEN |
| Equipment terminal contract → Control/Instrumentation offers | OPEN |
| Full project save/load migration path | OPEN |
| Full DraftNetwork consumer inventory | OPEN |

**Next source-audit action:** trace the Control component/pin model and its Application read models; map each equipment family's canonical terminal contract to actual Core terminal inventory and discipline-eligible interfaces; then trace the normal project serializer/load/recovery path. No implementation should begin until these three maps and the remaining DraftNetwork consumer inventory are reconciled.


## 12. Phase 0 source trace — Control logical interfaces, equipment terminal catalogue and project persistence (2026-12-28)

**Inspection type:** static source fetch on PR #2022 working branch. No code execution, imports, tests, compilation or GUI.

### 12.1 Control workspace is a separate logical execution domain

Files inspected:
- `core/control/component_capabilities.py`
- `core/application/services/control_service.py`
- `ui/control/control_workspace.py`

The canonical Control component capability registry derives each component's input/output port contract from the Core component's `input_definition()` and `output_definition()`. Port contracts carry port name and value type. The Application Control service exposes a detached `ControlProgramReadModel` with:
- component ID and component type;
- input/output logical pin names;
- input/output signal data types;
- component state and configuration;
- Ladder rung and position;
- logical connections and dependencies;
- action bindings and interlocks.

Control component instances are incarnation-fenced. The workspace's canonical selection and mutation flows preserve the Control component instance UUID.

**Finding:** Control canvas ports are logical Control execution pins, not physical electrical terminals. The Control workspace does not simply mirror the SLD equipment terminal list. It has its own Core component model, typed ports, logical connection graph, action bindings and signal mappings.

### 12.2 Physical equipment-to-Control boundary is explicit mapping, not automatic pin cloning

Control action bindings identify a source Control component/output and a target equipment identity/type/action. ControlSignalMapping separately binds a canonical MeasurementChannel/source identity to a Control destination input and validates signal type, phase/basis, units, quality/availability and freshness.

**Target rule:**
- SLD/Power canvas projects canonical physical equipment and electrical terminal identities.
- Control canvas projects logical Control components and logical pins.
- Instrumentation workspace projects MeasurementChannels, physical source/sink terminal references, terminal-block/cable/carrier records and wiring.
- Cross-domain relations are explicit Application-owned typed bindings (e.g. MeasurementChannel → Control input; Control action → target equipment/action).
- Do not create a Control pin for every physical terminal. Do not create a physical terminal for every Control pin.
- Where a physical terminal must feed a Control input, require a typed measurement/source contract and explicit mapping with provenance.

This is a correction to the earlier broad phrase “same equipment and terminal inventory available in all canvases”: shared canonical equipment identity and appropriate discipline interfaces are required, but the actual interface objects and connectivity semantics remain discipline-specific.

### 12.3 Equipment creation catalogue — exact declared terminal roles

File: `core/application/creation_schema.py`

The built-in creation catalogue declares the following terminal names. This is the Application creation contract, not proof that each Core factory materializes all declared terminal records at creation time.

| Equipment family | Declared terminal roles | Creation/topology semantics |
|---|---|---|
| Bus | `bus` | Core Bus owns one authoritative Bus terminal; attachments remain a separate connectivity form |
| Grid, Generator, Load, Shunt, Capacitor, Reactor, Solar, Battery, Motor, Synchronous Machine | `terminal` | Single-terminal equipment endpoint |
| Line, Cable, Transformer | `FROM`, `TO` | Two-ended branch; both topology endpoints required for validated network connection |
| Switch, Breaker, Disconnector, Fuse | `from`, `to` | Two-ended switching device |
| Current Transformer | `P1`, `P2`, `S1`, `S2` | P1/P2 are primary electrical endpoints; S1/S2 are measurement/protection interfaces, not required Simple Wire endpoints |
| Potential Transformer | `primary_a`, `primary_b`, `secondary_a`, `secondary_b` | Primary endpoints participate in electrical topology; secondary terminals are measurement interfaces |
| CVT | `H1`, `H2`, `X1`, `X2` | H1/H2 are primary electrical endpoints; X1/X2 are measurement interfaces |
| Relay | none in this creation contract | Relay creation is not a physical terminal inventory contract |

The `_terminals()` helper explicitly marks measurement terminals optional, with no generic electrical connection types and no initial endpoint requirement. Creation topology requirements are separate from the complete declared terminal inventory.

**Finding:** the contract already captures a crucial engineering distinction between electrical topology endpoints and measurement/protection interfaces. This distinction must survive the no-draft migration. A terminal's existence does not mean it must be wired before equipment can be created.

**Open item:** inspect Core equipment factories and terminal constructors family-by-family. Confirm which declared roles become actual Core `Terminal` objects, endpoint identities, phases/conductors, and how branch/switch endpoints differ from terminal records. Reconcile any mismatch between creation catalogue, Core model, and `NetworkReadService._terminal_inventory()`.

### 12.4 Normal project save/load path definitively persists DraftNetwork

Files:
- `core/persistence/project_persistence.py`
- `core/persistence/project_package.py`
- `core/persistence/migration.py` (migration pipeline is invoked by ProjectPersistenceService)

**Load path confirmed:**
1. `ProjectPersistenceService.load()` reads `manifest.json` and `project.json`.
2. It runs project schema migration and canonical validation.
3. It deserializes the Core Network and normalizes the presentation collection/document identities.
4. It reads `draft_networks` or legacy `draft_network`.
5. It reconstructs a `DraftNetworkCollection` scoped to the persisted SLD document IDs and activation generation.
6. It selects the active document's DraftNetwork, or constructs an empty one.
7. `LoadedProject` returns both `draft_network` and `draft_network_collection`.

**Save path confirmed:**
1. `ProjectPersistenceService.save()` accepts DraftNetwork or DraftNetworkCollection as explicit inputs.
2. It normalizes the collection against the canonical presentation document IDs.
3. It writes the canonical Core network under `network` and presentation documents under `presentations`.
4. It writes the DraftNetworkCollection under the separate top-level `project.json` key `draft_networks`.

**Duplicate/clone path confirmed:** project duplication explicitly rebinds DraftNetwork activation generation, clears cached draft validation state, and preserves pending draft authoring content.

**Canonical validation confirmed:** current project schema explicitly allows `draft_network` and `draft_networks`, validates their mapping shape, and rejects simultaneous legacy and collection forms. The project history snapshot covers the canonical project representation.

**Critical conclusion:** DraftNetwork is part of the normal `.gridforge` project persistence contract, not only an ephemeral recovery sidecar. Eliminating DraftNetwork requires a versioned project schema migration and clone/fork/history compatibility work. Merely removing Application fields or hiding Commit Network would strand persisted project data and make load/save invalid or lossy.

### 12.5 Persistence migration requirements refined

The migration must address all of the following in one compatibility design:
- old project schema versions with legacy `draft_network`;
- current schema with document-scoped `draft_networks`;
- all presentation document IDs, not only the active SLD document;
- stable draft equipment, terminal, Bus attachment and connection IDs;
- draft revision and validation diagnostics/provenance;
- project clone/fork identity rebinding and activation-generation fencing;
- project history snapshots and ancestry verification;
- package load/save round trips;
- interrupted save recovery and dirty-state behavior;
- old clients/new schema compatibility policy.

The migration must assign every draft record one explicit disposition: converted to Core equipment/topology, converted to persistent SLD authoring intent, retained in a temporary compatibility envelope, or rejected with a non-destructive actionable diagnostic. No silent discard is allowed.

### 12.6 Updated Phase 0 status

| Item | Status |
|---|---|
| Control component logical port model | CONFIRMED |
| Control Application read model | CONFIRMED |
| Control logical pins vs physical terminals distinction | CONFIRMED |
| MeasurementChannel → Control input mapping boundary | CONFIRMED |
| Control action → equipment target boundary | CONFIRMED |
| Built-in equipment terminal role catalogue | CONFIRMED |
| CT primary vs secondary role distinction | CONFIRMED |
| PT/CVT primary vs measurement role distinction | CONFIRMED |
| DraftNetwork normal project save path | CONFIRMED |
| DraftNetwork normal project load path | CONFIRMED |
| DraftNetwork clone/fork handling | CONFIRMED |
| Project schema/history migration impact | CONFIRMED — detailed migration design OPEN |
| Core terminal materialization by equipment family | OPEN |
| Full project interrupted-save/recovery interaction with draft migration | OPEN |
| Complete DraftNetwork consumer inventory | OPEN |

**Phase 0 conclusion:** the target must not create a single undifferentiated cross-workspace terminal canvas. It must unify the persistent SLD document and Core electrical equipment/topology while retaining explicit typed interfaces into Control and Instrumentation. DraftNetwork is confirmed as first-class persisted project data, so its retirement is a versioned data migration, not a UI-only refactor.

**Next source-audit action:** inspect Core model constructors/factories and terminal/endpoint identity for every catalogue equipment family; inspect all Application and UI consumers of DraftNetwork and all project lifecycle/recovery call sites; then produce the migration disposition matrix and freeze the target document schema. No production implementation is authorized by this audit.


## 13. Phase 0 source trace — Core terminal identity and duplicate SLD authoring/projection consumers (2026-12-28)

### 13.1 Canonical Core terminal model and role contract

File: `core/model/terminal.py`

Core `Terminal` is a domain object owned by exactly one Equipment object. It has:
- canonical semantic `role`;
- optional endpoint until connected;
- canonical `attach()` / `detach()` mutation;
- network membership fencing for endpoint attachment.

The type-level `ROLE_CONTRACT_BY_TYPE` declares the same major role families as the Application creation catalogue:
- Bus: `bus`;
- single-terminal injection/load/source families: `terminal`;
- branch: `FROM`, `TO`;
- switching: `from`, `to`;
- CT: `P1`, `P2`, `S1`, `S2`;
- PT: `primary_a`, `primary_b`, `secondary_a`, `secondary_b`;
- CVT: `H1`, `H2`, `X1`, `X2`;
- Relay: no physical terminal roles in this contract.
It also includes RTD and thermocouple roles beyond the built-in SLD creation catalogue.

**Important:** role strings are case-sensitive canonical identifiers. `FROM` and `from` are distinct and must not be normalized into one another.

### 13.2 Existing terminal-contract reconciler is a strong migration guard

Files:
- `ui/equipment/terminal_contract.py`
- `ui/equipment/equipment_registry.py`
- `ui/equipment/equipment_definition.py`

The Qt-free `reconcile_terminal_contract()` compares:
1. EquipmentDefinition terminal roles;
2. Application CreationDefinition terminal requirements;
3. SymbolDefinition terminal anchors;
4. optional supplied Core terminal roles.

It explicitly does not create or own Core terminal identity. EndpointReference remains the cross-boundary endpoint identity.

The default EquipmentRegistry includes the built-in SLD equipment catalogue including CT, PT, CVT and Relay. Its normal `validate_terminal_contracts()` path supplies no Core role map unless the caller explicitly passes `core_roles_by_type`.

**Finding:** the presentation/creation/symbol role reconciliation exists, but the static call path inspected does not itself establish that all actual Core factory terminal roles were supplied and compared. The Core role map must become mandatory at the authoritative composition/acceptance boundary, or a separate Core audit must provide equivalent evidence. Never silently treat an omitted Core role map as a successful Core reconciliation.

### 13.3 Electrical domain isolation is already explicit

File: `core/network/electrical_boundary.py`

Ordinary Simple Wire topology validation:
- resolves canonical topology endpoint references;
- rejects same-endpoint connections;
- validates terminal references against the active Network;
- rejects measurement-secondary terminals from ordinary Simple Wire;
- requires dedicated Signal/Measurement wiring contracts for instrumentation signal terminals;
- permits only primary power terminal topology for ordinary Simple Wire.

This is a critical existing boundary to preserve when replacing DraftConnection. A no-draft persistent SLD connection-intent record must not weaken the later Core validation contract.

### 13.4 Current canvas is a composite of two authoring/projection systems

File: `ui/canvas/draft_sld_projection.py`

`DraftSLDProjection` is a separate document-keyed UI projection of Application DraftNetwork snapshots. It owns immutable `DraftSLDCanvasNode` / `DraftSLDCanvasConnection` snapshots and subscribes to DraftChanged, ProjectLoaded and ProjectClosed.

The persistent SLD projection path in `ui/sld/sld_controller.py` separately reads:
- canonical Core Network;
- persistent SLDDocument presentation;
- Application DraftNetwork;
and reconciles those into the visible SLD.

**Finding:** the user-visible SLD is currently a composite projection of committed Core-bound objects plus a separate DraftNetwork authoring projection. Removing only the “Draft SLD” label or commit button leaves the second projection and identity domain intact.

**Target:** one SLDDocument-owned authoring collection and one coherent SLD projection snapshot. That projection may display Core-bound equipment and not-yet-Core-bound authoring elements together, but every element has one stable document element ID and explicit optional Core binding. No separate DraftSLDCanvasSnapshot/DraftNetwork projection is needed after migration.

### 13.5 Additional active DraftNetwork consumers confirmed

The repository search and targeted source fetch identified the following direct dependencies:

| Source | DraftNetwork responsibility | Required migration |
|---|---|---|
| `ui/canvas/draft_sld_projection.py` | Separate immutable Draft SLD canvas projection and event subscriptions | Merge into unified SLD projection |
| `ui/sld/sld_controller.py` | Reads Core Network + DraftNetwork to reconcile visible nodes/connections | Read unified document plus Core binding/read models |
| `ui/sld/sld_route_edit_controller.py` | Updates DraftConnection route separately from committed SLD/Core route | One document-owned route geometry command; optional Core identity binding |
| `ui/tools/select_tool.py` | Draft endpoint snapping, draft wire reconnect, draft equipment move/update | Canonical document element and connection-intent commands |
| `ui/canvas/graphics_view.py` | Draft equipment selection/rotation, draft wire actions, branch replacement | Unified SLD element selection and document commands |
| `ui/projection/selection_projection_coordinator.py` | Separate draft terminal and Bus attachment selection identity projection | One stable element/terminal reference with optional Core binding |
| `core/application/bootstrap.py` | Selection move batch explicitly coordinates Core SLD and DraftNetwork placements | One Application transaction over document elements and Core-bound effects |
| `ui/panels/default_panels.py` | Draft validation diagnostics, Draft Inspector details and Commit Network state | Unified validation/Inspector and remove whole-network commit UI |
| `main.py` | Async Commit Network action and close/dirty prompt draft inspection | Remove commit action; replace dirty-state prompt with unified document/project dirty-state |
| `core/persistence/project_persistence.py` | Normal project save/load/clone of DraftNetworkCollection | Versioned migration into SLD document schema |
| `core/application/application.py` | Draft state, revisions, snapshots, preflight, commit and recovery | Retire only after all consumers are migrated |

Additional targeted evidence:
- GraphicsView contextual rotation resolves selected DraftEquipment and executes `UpdateDraftEquipmentCommand`.
- SelectTool imports DraftNetwork-specific endpoint references and reconnect/update commands.
- SLD route editing has separate branches for physical instrumentation routes, DraftConnection routes and Core-bound SLD route geometry.
- SelectionProjectionCoordinator translates draft terminal identity separately from Core equipment terminal identity.
- Bootstrap selection movement explicitly batches Core SLD and DraftNetwork placements.

**Conclusion:** there is no single DraftNetwork dependency. It spans rendering/projection, geometry, snapping, selection, Inspector, route editing, command/history, project persistence and lifecycle/UI entry points. Phase 0 inventory remains open until all Application methods and references are enumerated, including study consumers and tests/fixtures.

### 13.6 Core factory materialization status — evidence boundary

The Core Terminal model and immutable role contract are confirmed. The NetworkReadService returns terminal inventory from actual model. The SLD equipment registry reconciler can compare against supplied Core roles.

However, the source inspected in this pass does not yet fetch every concrete Core equipment factory/constructor. Therefore:
- the role catalogue is a canonical declared contract;
- the `NetworkReadService` inventory is a live-object projection when terminals exist;
- exact per-family factory materialization and endpoint creation remain to be source-verified;
- do not claim that every terminal is physically materialized merely because a role appears in the catalogue.

### 13.7 Phase 0 status update

| Item | Status |
|---|---|
| Core Terminal ownership and endpoint semantics | CONFIRMED |
| Core canonical terminal role map | CONFIRMED |
| Case-sensitive role contract | CONFIRMED |
| Equipment/creation/symbol role reconciler | CONFIRMED |
| Core role comparison at default registry call path | OPTIONAL — GAP |
| Measurement-secondary Simple Wire rejection | CONFIRMED |
| Separate DraftSLDProjection | CONFIRMED |
| Persistent SLD controller reading Core + DraftNetwork | CONFIRMED |
| Draft-specific select/move/rotate/reconnect | CONFIRMED |
| Draft-specific route editing | CONFIRMED |
| Draft-specific Inspector/diagnostics/commit UI | CONFIRMED |
| Bootstrap combined selection-move transaction | CONFIRMED |
| Full Application DraftNetwork method/consumer inventory | OPEN |
| Core factory terminal materialization by family | OPEN |
| Study draft snapshot consumers | OPEN |
| Close/dirty/recovery lifecycle and history compatibility | OPEN |

**Next action:** complete the exhaustive Application-level DraftNetwork symbol inventory and fetch concrete Core creation handlers/factories for all terminal-bearing equipment types. Then build a record-by-record migration disposition table and freeze the unified SLDDocument schema before implementation.


## 14. Phase 0 source trace — Core terminal materialization and Application/Study DraftNetwork lifecycle (2026-12-28)

### 14.1 Core terminal materialization is confirmed for the major equipment families

Static constructor inspection on the PR #2022 branch confirms that terminal objects are materialized as part of equipment construction, not deferred until the first wire is drawn.

| Core model family | Constructor terminal materialization | Canonical roles |
|---|---|---|
| Bus | Owns one Terminal | `bus` |
| Grid, Generator, Load, Motor, Shunt, Reactor, Solar, Battery | Each constructs one Terminal | `terminal` |
| Line, Cable, Transformer | Inherited from Branch; Branch constructs two Terminals | `FROM`, `TO` |
| Switch, Breaker, Disconnector, Fuse | Each constructs two Terminals | `from`, `to` |
| CurrentTransformer | Constructs four Terminals | `P1`, `P2`, `S1`, `S2` |
| PT | Constructs four Terminals | `primary_a`, `primary_b`, `secondary_a`, `secondary_b` |
| CVT | Constructs four Terminals | `H1`, `H2`, `X1`, `X2` |

Files inspected include:
- `core/model/bus.py`, `grid.py`, `generator.py`, `load.py`, `motor.py`, `shunt.py`, `reactor.py`, `solar.py`, `battery.py`;
- `core/model/branch.py`, `line.py`, `cable.py`, `transformer.py`;
- `core/model/switch.py`, `breaker.py`, `disconnector.py`, `fuse.py`;
- `core/model/ct.py`, `pt.py`, `cvt.py`;
- `core/model/base.py`, `terminal.py`.

The constructors create Terminal objects with no endpoint attached when no endpoint is supplied. Terminal endpoint attachment is separate from terminal existence. This directly supports the required workflow: create equipment and expose its stable terminals immediately; let later SLD, Control, Protection and Instrumentation activities establish their own appropriate typed relationships.

### 14.2 Critical distinction: terminal materialization is not automatic workspace wiring

Core constructors materialize physical terminals, but do not automatically create:
- Simple Wire connectivity;
- MeasurementChannels;
- Instrumentation terminal-block/carrier routes;
- Control logical pins or MeasurementChannel-to-Control input mappings;
- Protection input bindings or IEC 61850 logical-node mappings.

Those remain separate typed Application/Core contracts. The unified SLD document/read model should publish a canonical terminal inventory as soon as the Core equipment exists. Each discipline workspace then projects only interfaces valid for that discipline and exposes its own unresolved/binding state.

**Automatic terminal numbering and identification target:** terminal identity and displayed designation must be deterministic from canonical equipment ID + semantic role (and, where required, phase/conductor/terminal-block context). Never allocate a new physical Core terminal because a different canvas is opened. The UI label is a projection of the canonical identity, not a new authority.

### 14.3 Study dependencies on DraftNetwork are material and explicitly scoped

Files:
- `core/application/application.py`
- `core/application/draft/study_snapshot.py`
- `core/application/bootstrap.py`

There are two distinct study execution paths:

**Committed study path**
- Uses the active committed Core Network.
- Captures detached ProjectSnapshot and canonical TopologySnapshot.
- Study preparation consumes the committed snapshot.
- No DraftNetwork candidate is needed.

**Draft-scoped candidate study path**
- `submit_draft_study_case()` captures the active document's exact DraftNetwork snapshot ID and revision.
- It currently supports Power Flow and Short-Circuit only.
- Application checks project ID, activation generation, source revision, document ID and draft version token.
- `DraftStudyNetworkBuilder` clones the committed Network through persistence DTO round-trip, then reuses the canonical `CommitNetworkHandler` to translate the draft into the isolated candidate Network.
- The candidate Network is rebuilt and validated; candidate topology provenance is checked before a StudyExecutionContext is created.
- Incomplete or invalid electrical candidate content is rejected; it is not silently admitted to numerical studies.
- The live project Network and live DraftNetwork are not mutated by candidate preparation.
- Study request/result acceptance is fenced by the same document/snapshot/revision token to reject stale candidate results.

**Migration consequence:** the new architecture must explicitly decide how the existing candidate-study capability is preserved. Recommended replacement is an Application-owned candidate snapshot builder over the unified SLDDocument + Core binding state. It must:
1. capture the committed Core project snapshot;
2. capture the exact SLD document revision and authoring element/connection-intent revision;
3. resolve only eligible authoring elements and valid electrical connection intents into an isolated candidate Network;
4. apply the same trusted CreationContract, endpoint, terminal and Simple Wire validation;
5. reject incomplete/invalid candidate topology with actionable diagnostics;
6. bind the candidate to exact project, activation generation, document ID, document revision and source Core revision;
7. prevent stale candidate study results from being published.

Do not remove draft studies as an accidental side effect of removing DraftNetwork. Also do not imply all Studies workspaces can simulate arbitrary uncommitted authoring; current support is specifically Power Flow and Short-Circuit.

### 14.4 Application DraftNetwork API inventory — direct symbols confirmed

File: `core/application/application.py` (11,223 lines at inspected revision)

The direct Application-level lifecycle/API surface includes:

| Method / state | Current responsibility | Target |
|---|---|---|
| `_draft_network`, `_draft_network_collection` | Legacy and document-scoped state | Retire after migration |
| `draft_network_collection`, `set_draft_network_collection()` | Collection ownership and detached copy | SLDDocument collection lifecycle |
| `draft_network`, `_draft_network_for_command()` | Active/document draft lookup | Unified SLD authoring read/write model |
| `capture_draft_network_snapshot()`, `read_draft_network()` | Detached snapshot projection | `read_sld_document()` / revisioned document snapshot |
| `set_draft_network()`, `remove_draft_document()` | Mutate/remove draft document state | Document lifecycle commands |
| `draft_document_has_pending()` | Dirty/pending predicate | Document/project dirty-state aggregation |
| `_draft_version_token_for_document()` | Draft freshness token | Document revision token |
| `resolve_connection_preview()` and draft preflight path | Project/document/draft-scoped preview validation | Unified document + Core candidate preflight |
| `read_draft_validation_diagnostics()` | Detached draft validation diagnostics | Unified engineering diagnostics |
| `prepare_draft_engineering_update()` | Draft Inspector parameter update | Unified element configuration command |
| `commit_draft_network()`, `commit_draft_network_async()`, `complete_async_commit()` | Whole-network commit and asynchronous completion | Remove whole-network commit boundary; keep normal Application transaction execution |
| `_draft_study_request_is_current()`, `_study_result_scope_is_current()` | Draft-scoped Study freshness | Document-revision-scoped Study freshness |
| `submit_draft_study_case()`, `_build_draft_study_execution_context()` | Candidate Study capture/build | Preserve through unified candidate snapshot builder |
| `_draft_network_for_command()` consumers in handlers/bootstrap | Command execution and lifecycle | Unified document command handlers |
| recovery snapshot serialization keys `draft_networks` / `draft_network` | Recovery payload | Versioned unified document state |

Other direct integration points confirmed:
- `core/application/bootstrap.py`: DraftCommandHandlers registration, `draft_provider`, project activation/rollback restoration, project load/save injection, initial empty DraftNetwork setup.
- `core/application/draft/study_snapshot.py`: isolated candidate Network builder.
- `core/application/draft/handlers.py`: aggregate commit translation.
- `core/application/draft/collection.py`: document-scoped collection and legacy migration.
- `ui/canvas/draft_sld_projection.py`: DraftChanged subscription and projection.
- UI selection, route-edit, graphics view, Inspector, and main window call sites already recorded in Section 13.

This is a direct symbol inventory from the fetched Application source, not yet a complete repository-wide call graph. Continue to search all references, including lifecycle recovery, test fixtures and any plugin/extension code before removing the API.

### 14.5 Migration disposition matrix — first source-grounded draft

| Existing DraftNetwork record/state | Required destination | Conversion rule |
|---|---|---|
| DraftEquipment | Persistent SLDDocument authoring element; optional Core object binding | Preserve stable authoring ID, type, parameters, position, orientation, layer and provenance. If valid for Core creation, create/bind through a typed Application transaction; otherwise retain as non-Core authoring element. |
| Draft terminal roles | Canonical Core Terminal reference when bound; document-scoped semantic terminal descriptor before binding | Reuse Core terminal identity after binding. Do not fabricate independent Core terminal IDs or confuse terminal anchors with Core Terminal objects. |
| Draft Bus attachment | Core topology attachment when valid; otherwise explicit SLD connection intent | Preserve target Bus ID, terminal role, attachment identity and validation evidence. Never promote an unresolved attachment. |
| DraftConnection / Simple Wire intent | Persistent SLD connection-intent record; Core Simple Wire binding only after validation | Preserve endpoint refs, kind, route, layer, validation state and stable ID. Invalid/incomplete intent remains editable but is not Core topology. |
| Draft route geometry | SLDDocument route geometry | Preserve engineer-owned geometry, routing mode and endpoint association; geometry does not imply electrical connectivity. |
| Draft validation state | Unified Application diagnostics/provenance | Recompute derived validation against current Core/document revisions; retain historical diagnostics only as provenance, not current truth. |
| Draft engineering data | Persistent authoring-element configuration; Core update after binding | Apply trusted CreationDefinition and typed update contracts; preserve field dispositions and stale-selection checks. |
| Draft undo/redo history | One Application CommandManager history | Translate historical commands/records where safe; never create a second SLD-only history. Preserve ordering, transaction boundaries and rollback semantics. |
| Draft snapshot/revision token | SLDDocument revision + Core source revision + project activation generation | Candidate studies and previews must be fenced by all source revisions. |
| Draft collection/document ownership | Project presentation/document collection | Preserve all documents and stable document IDs; active-document state must not determine which authoring records survive. |
| Draft study candidate | Application-owned detached candidate snapshot | Preserve supported Power Flow and Short-Circuit workflow using unified document revision and existing Core validation. |
| Draft async commit state | No direct equivalent | Retire commit executor/single-flight UI; all normal creation/mutation uses typed Application transactions with ordinary command completion. |
| Legacy schema / clone / fork / recovery | Versioned migration envelope then canonical document schema | Preserve original source payload, record conversion results and actionable conflicts; no silent data loss. |

### 14.6 Updated Phase 0 status

| Item | Status |
|---|---|
| Core terminal materialization: Bus, single-terminal families | CONFIRMED |
| Core terminal materialization: Branch families | CONFIRMED |
| Core terminal materialization: switching families | CONFIRMED |
| Core terminal materialization: CT/PT/CVT | CONFIRMED |
| Terminal existence independent of endpoint attachment | CONFIRMED |
| Discipline-specific wiring/mapping remains separate | CONFIRMED |
| Committed Study path uses Core snapshot | CONFIRMED |
| Draft Study candidate builder and scope checks | CONFIRMED |
| Draft Study support scope (Power Flow / Short-Circuit) | CONFIRMED |
| Application direct DraftNetwork API inventory | CONFIRMED — direct symbols |
| Repository-wide DraftNetwork call graph | OPEN |
| Undo/redo command migration and history compatibility | OPEN |
| Full recovery/close/save dirty-state migration | OPEN |
| Unified SLDDocument authoring schema | OPEN |
| Migration of all existing saved project records | OPEN |

**Phase 0 conclusion:** physical terminal availability is already supported by Core constructor design. The missing architectural capability is not terminal creation; it is a unified, stable cross-workspace read model and disciplined typed projections/mappings. The main retirement risk is the extensive Application command, persistence, selection, lifecycle and Study candidate dependency surface. The next step is to finish the repository-wide consumer/history/recovery call graph, then freeze the unified document schema and migration compatibility policy.


## 15. Phase 0 source trace — command history, close/dirty state and recovery (2026-12-28)

**Branch inspected:** `balance/engineering-workbench-continuation-2026-12-25`  
**Inspection type:** targeted source fetch and static call-flow inspection only. No tests or runtime actions were performed.

### 15.1 Draft authoring commands already participate in the canonical Application history

Files:
- `core/application/commands/draft_commands.py`
- `core/application/draft/handlers.py`
- `core/application/command_manager.py`
- `core/application/history.py`

Confirmed behavior:
- Draft equipment, engineering update, removal, connection creation/removal, route update, reconnect, clipboard paste, branch replacement and whole-network commit are represented as immutable Application Commands.
- Draft handlers register inverse operations on the active transaction. The handler source explicitly snapshots exact immutable DraftNetwork objects for rollback/undo; compound reconnect, branch replacement and paste operations use one captured snapshot as the inverse boundary.
- `CommandManager.execute()` owns the normal handler → transaction commit → history sequence. Aggregate handlers can call `execute_in_transaction()` so child commands share one outer transaction and one history record.
- `CommandHistory` is a state-only container; it does not execute commands or mutate Core. `CommandManager` executes inverse journals in reverse order.
- Undo restores the inverse journal and moves the record from undo to redo. Redo re-executes the original immutable command through the normal execution path, creating a fresh transaction and fresh undo journal.
- History is scoped by project/document identity and activation generation. Document-scoped commands require a persistent document ID; redo rejects stale project/document activation scope.
- The history implementation retains at most 100 undo records. Records contain command objects and in-memory inverse closures; this is not a durable serialized command log.

**Implication:** do not create a separate SLDDocument history stack. Migrate Draft authoring commands into the existing Application command/history boundary, preserving document scope, transaction composition, inverse behavior, redo re-execution and the current history retention policy unless separately redesigned. Existing in-memory command records cannot simply be assumed to survive process restart; persisted project history is a distinct mechanism.

### 15.2 Promotion metadata is a special compatibility dependency

`CommandManager` currently retains frozen `created_elements` history metadata for `network.commit_draft`. Undo publishes that metadata so the selection/projection layer can restore the prior authoring identity; redo re-executes the command and receives a fresh mapping.

**Migration requirement:** replace this special case with a general authoring-element/Core-binding identity map carried by ordinary create/promote transactions. Undo/redo must preserve the same document element and SLD node IDs while reversing/reapplying only the Core binding and Core objects. Do not keep a whole-network commit command merely to preserve identity metadata.

### 15.3 Recovery snapshots are durable diagnostics, not command replay

Files:
- `core/application/command_manager.py`
- `core/application/recovery.py`
- `core/application/bootstrap.py`
- `core/application/project_lifecycle.py`
- `core/persistence/project_persistence.py`

Confirmed behavior:
- When a transaction/history boundary becomes degraded, CommandManager asks its configured recovery snapshot provider for a mapping, hashes the snapshot, and can atomically write a versioned `gridforge.recovery-snapshot.v2` JSON artifact.
- Recovery artifact inspection validates the envelope and digests. Its contract is read-only; it does not activate a project or replay unsaved data.
- Application recovery composes a replacement Application and presentation-aware shell, loads the canonical project package, synchronizes and validates the replacement, then commits the replacement only after checks pass.
- Recovery composition explicitly states that unsaved recovery artifacts are not replayed as project truth.
- Bootstrap installs/restores CommandManager history-scope and recovery providers as project/application composition changes.
- The project package separately persists Core network, SLD presentations, DraftNetworkCollection, project history and history archive. These are different persistence/recovery mechanisms.

**Migration requirement:** the unified SLD authoring document must be included in the canonical Application recovery snapshot and in the replacement Application's presentation contract. Recovery artifacts must remain inspectable diagnostic snapshots unless a separately designed, validated recovery-import workflow is approved. Never replay raw draft payloads directly into Core.

### 15.4 Document close currently has a Draft-specific save prohibition

Files:
- `ui/workspace/project_workspace_adapter.py`
- `ui/workspace/document_manager.py`
- `ui/workspace/document.py`
- `main.py`
- `ui/main_window.py`

Confirmed behavior:
- `DocumentManager` is the runtime dirty-state authority for open documents. It tracks document modified callbacks plus manager-owned dirty reasons such as document ordering.
- `ProjectWorkspaceAdapter.is_dirty` combines Application project dirty state, dirty document IDs and document-collection dirty state.
- `close_document()` checks `Application.draft_document_has_pending(document_id)`. If pending authoring exists, Save is rejected with a message requiring Commit Network first; Discard is allowed. This is the exact lifecycle gate that contradicts the desired save-any-state behavior.
- For a dirty SLD document, close Save persists the project package before removal; Save As cancellation preserves the open dirty document. Discard removes the document without prematurely clearing dirty state. Lifecycle and draft collection state are restored if the close transaction fails. Draft state is removed only after the close publication boundary succeeds.
- The main window's document-close handler presents Save / Don't Save / Cancel and delegates to this adapter.
- MainWindow.closeEvent delegates shutdown to a configured close handler and fails closed if no handler is installed.

**Migration requirement:** remove the Draft-specific Save prohibition. The document dirty contract must include all unified authoring mutations, so Save persists incomplete elements and connection intents. Save/Discard/Cancel semantics remain. A document with authoring content must not be closable as “clean” merely because no Core promotion occurred.

**Open verification point:** the inspected adapter's `is_dirty` aggregation is explicit, but this pass has not yet traced every event/dirty callback from each Draft command through Application lifecycle to prove that all pending Draft mutations set project dirty state. The new authoring command API must make dirty marking explicit and atomic; this is a required acceptance invariant.

### 15.5 Multi-document and project lifecycle requirements

- DraftNetworkCollection is document-scoped and currently participates in project activation, rollback, document creation/removal, save/load and clone/fork.
- The workspace adapter preserves the prior collection and collection-dirty state when document creation/removal fails.
- Closing a document removes its DraftNetwork only after the close publication boundary; this ordering must be preserved for the unified authoring collection.
- Project save and project-history snapshot are composed from the current Application state. Save must capture the same document revision that was marked clean; if a newer edit arrives during save, dirty state must remain set.
- Project lifecycle source contains explicit save-time dirty-state race protection and transition rollback. The unified document aggregate must participate in that same snapshot/revision fencing rather than introducing an independent save lifecycle.

### 15.6 Current history/persistence distinction

| Mechanism | Current authority | What it preserves | Migration target |
|---|---|---|---|
| Command undo/redo | CommandManager + CommandHistory | In-process command/inverse behavior, scoped by project/document/generation | Same history, new document authoring commands |
| Project history/archive | ProjectHistoryRecord / ProjectHistoryArchive + canonical package snapshots | Persisted project revisions and parent lineage | Include canonical unified SLD authoring records in each snapshot |
| Recovery artifact | CommandManager recovery snapshot provider | Diagnostic snapshot and integrity hashes after degraded boundary | Include unified authoring state; do not auto-replay |
| Document dirty state | DocumentManager + ProjectWorkspaceAdapter | Save prompt and per-document dirty tracking | Every authoring mutation marks the document dirty |
| Draft pending gate | Application.draft_document_has_pending + adapter close path | Blocks save-close until whole-network commit | Retire; Save must persist any authoring state |

### 15.7 Updated Phase 0 status

| Item | Status |
|---|---|
| Draft commands use canonical Application transaction/history | CONFIRMED |
| Compound Draft handlers use one inverse snapshot | CONFIRMED |
| Undo executes inverse journal; redo re-executes original command | CONFIRMED |
| Project/document/activation history scope fencing | CONFIRMED |
| In-memory command history is bounded and closure-based | CONFIRMED |
| Commit-specific created-element identity metadata | CONFIRMED — migration dependency |
| Recovery artifact is inspectable snapshot, not replay | CONFIRMED |
| Recovery replacement composes presentation-aware Application | CONFIRMED |
| Document close Save is blocked by pending DraftNetwork | CONFIRMED — behavior to remove |
| Save/Discard/Cancel rollback semantics | CONFIRMED |
| Every Draft mutation marks project/document dirty | OPEN — trace all event/dirty paths |
| Complete repository-wide DraftNetwork consumer inventory | OPEN |
| Schema/migration freeze | OPEN |

## 16. Unified SLDDocument schema — proposed freeze candidate

This is a schema-level proposal for review, not production code. It resolves the ownership and identity questions discovered so far while keeping the existing SLDDocument presentation schema and Core network authority distinct.

### 16.1 Persisted document envelope

The canonical SLD document should contain:

- `schema`: independent SLD schema version (the current persisted field name; avoid a second competing `schema_version` key).
- `document_id`, `project_id`, `document_type`, `name`, `metadata`.
- `document_revision`: monotonic authoring/document revision.
- `engineering_revision`: increments when engineering-relevant authoring intent or Core binding changes.
- `presentation_revision`: increments for geometry, route layout, symbol presentation, layers and annotation changes.
- `model`: existing SLDModel-compatible symbol nodes, route connections and presentation structure during the compatibility transition.
- `authoring`: one renderer-neutral authoring aggregate, with `elements`, `connection_intents`, `designation_registry`, `migration_diagnostics` and optional extension payloads.
- `annotation_blocks`, `layers`: existing SLDDocument structures retained.

The three revisions are distinct invalidation domains. A presentation-only move must not invalidate a power-flow candidate if the engineering topology/parameters are unchanged; an authoring parameter or connection-intent edit must invalidate candidate studies. A single monotonic document revision still fences save, undo/redo, activation and stale UI commands.

### 16.2 Authoring element record

Each `elements[]` record should have:
- `element_id`: stable document-scoped authoring identity; survives promotion and Core recreation through undo/redo.
- `equipment_type`: canonical type identifier.
- `display_tag` / `display_name`: presentation labels, never identity.
- `creation_contract_id` and `creation_contract_version`: identify the trusted creation schema used to interpret parameters.
- `configuration`: versioned, typed authoring values. Once Core-bound, Core remains authority for committed engineering parameters; this field is then only a migration/provenance or uncommitted-edit overlay if explicitly modelled, not a second mutable copy.
- `terminal_contract`: semantic terminal/interface declarations keyed by stable role, including domain, direction, phase/conductor/basis where applicable, and a source/version reference.
- `core_binding`: nullable typed reference containing `equipment_id`, canonical equipment type and binding provenance.
- `sld_node_id`: stable visual node binding; one element maps to one SLD symbol node unless a documented composite symbol contract says otherwise.
- `placement`: position, orientation and transform in document coordinates; `layer_id`.
- `validation`: last-known state and source revisions; derived current diagnostics are recomputed.
- `provenance`: creation/migration lineage and source Draft IDs where needed.

Do not persist live Core objects, Qt objects, SymbolBase instances, callbacks, registry objects or derived read-model instances.

### 16.3 Terminal identity and discipline interface record

Terminal references must be discriminated, not free-form strings:

- Authoring terminal: `{kind: "authoring_terminal", element_id, role, interface_id?}`.
- Core physical terminal: `{kind: "core_terminal", equipment_id, terminal_id, role}`.
- Logical Control pin: `{kind: "control_pin", control_program_id, component_id, pin_id, direction, signal_type}`.
- Measurement interface: `{kind: "measurement_channel", channel_id, source_equipment_id, source_terminal_id, quantity, phase, basis, unit}`.
- Instrumentation endpoint: `{kind: "instrumentation_endpoint", installation_id, terminal_point_id, carrier_id?}`.
- Protection/IEC 61850 endpoints must use their own typed IDs and mapping contracts; they must not be represented as physical Core terminals.

An authoring terminal role is a stable semantic reference before Core creation. On Core binding, the Application resolves the role to the Core Terminal object and stores an explicit mapping/provenance record. Do not require authoring and Core terminal IDs to be identical. Never infer the mapping from symbol anchor coordinates or display labels.

The equipment-level interface read model is the common discovery contract across Power, Control and Instrumentation. It exposes eligible interfaces from canonical equipment identity, while each workspace still owns its own logical pins, measurement mappings, terminal blocks, carriers, physical wiring and Protection/IEC 61850 associations.

### 16.4 Connection intent record

Each `connection_intents[]` record should have:
- `connection_id`: stable document-scoped identity.
- `kind`: explicit discriminator such as power/electrical, bus_attachment, control_signal_reference, measurement_reference or annotation-only link. Only kinds with a defined Core command may be promoted.
- `source` and `target`: typed endpoint union; no ambiguous owner/role strings.
- `route`: route geometry and routing mode, or a reference to the existing SLDModel connection route. There must be exactly one authoritative route owner.
- `layer_id`.
- `state`: `incomplete`, `ready`, `invalid` or `bound`; the state is not a substitute for fresh validation.
- `core_binding`: nullable typed Core connection/topology identity.
- `validation_provenance`: validator/version and source document/Core revisions.

A graphical route is never sufficient evidence of electrical topology. A valid power intent is promoted through the canonical typed Application/Core connectivity command; incomplete/invalid intents remain editable and saveable.

### 16.5 Designation and numbering

The designation registry allocates deterministic, collision-safe labels from stable equipment identity + semantic terminal role, with phase/conductor/terminal-block context where required. It must:
- distinguish immutable identity from editable display designation;
- enforce uniqueness in the correct project/equipment/workspace scope;
- reserve/allocate/release designations transactionally;
- preserve designations through undo/redo, save/load, clone/fork and migration;
- avoid allocating a second physical terminal when another workspace projects the same equipment;
- permit workspace-specific labels without changing Core terminal identity.

### 16.6 Revision, dirty-state and history invariants

- Every successful authoring mutation increments `document_revision` exactly once per outer Application transaction.
- Engineering-relevant mutations increment `engineering_revision`; pure presentation mutations increment `presentation_revision`.
- A mixed transaction increments each affected revision once, not once per child command.
- Commands carry expected document revision and project/document activation scope; stale commands fail before mutation.
- Undo/redo restore content and identity but revisions remain monotonic; never rewind a revision counter.
- Save captures a detached snapshot with exact revision tokens. Dirty flags clear only if the live document still matches the saved snapshot.
- The Application CommandManager remains the only undo/redo authority. No persisted SLD-local command stack.
- Core promotion and document binding updates share one transaction/inverse. A failed binding or Core mutation leaves both sides unchanged.

### 16.7 Legacy migration and compatibility policy

Current source constants are project schema 13 and SLD schema 4. Project migration has a sequential 1→13 pipeline; SLD migration has a sequential 1→4 pipeline. Therefore the unified authoring format requires a new SLD schema version and a new project schema version only if top-level package structure changes. Do not change schema constants until the record conversion and source fixtures are complete.

Proposed migration contract:
1. Load the complete legacy package detached; preserve original history/archive verification against the original bytes before transforming the canonical view.
2. For every SLD document, match its DraftNetwork by exact document_id. Preserve all documents, not only the active one.
3. Reconcile existing SLDModel nodes/connections with DraftEquipment/DraftConnection by stable IDs and explicit source mappings. If an existing symbol maps to an equipment identity, bind the authoring element to that node rather than create a duplicate.
4. Preserve original Draft IDs as provenance. Build deterministic mappings from old Draft IDs to new document element/connection IDs and from terminal roles to canonical Core terminal IDs when Core objects already exist.
5. For equipment not yet Core-bound, preserve complete authoring configuration and semantic terminal declarations. Do not fabricate Core equipment merely because a DraftEquipment record exists.
6. For Core-bound equipment, reconcile canonical Core values/terminal IDs; never overwrite Core truth with stale duplicate Draft fields.
7. Convert every DraftConnection to an editable connection intent. Promote only if a typed Core command validates its endpoint identities, roles, domain and topology against the migrated Core snapshot. Invalid/incomplete/unresolvable connections remain unbound and retain diagnostics.
8. Preserve route mode, route ownership, bends, layers, annotations, terminal contracts, field dispositions, provenance, validation history and unknown extension data.
9. Preserve supported candidate Study capability by rebuilding detached candidate snapshots against the unified document revision and Core source revision.
10. Migration is deterministic, idempotent and all-or-nothing at the package boundary. If a record cannot be safely converted, retain its original payload in a migration quarantine/envelope with source document, source IDs, reason and remediation. Never drop, guess or silently promote.
11. Clone/fork and recovery snapshots use the same canonical authoring aggregate. Clone/fork rebind project/document scope and activation generation without changing stable document element IDs; recovery inspection remains non-replaying.
12. New package writes omit `draft_networks` only after every legacy record has a durable destination and the new reader/writer path is accepted. Keep the legacy reader/migrator for a declared compatibility window; do not remove it in the first migration release.

### 16.8 Decisions still required before calling the schema frozen

1. **Authoring versus Core creation policy:** confirm which equipment types can exist as persistent authoring-only elements and what minimum trusted configuration is required before Core materialization. The architecture should not make a complete electrical network a prerequisite for creating a Core equipment object with unattached terminals.
2. **Single route owner:** choose whether the canonical route payload remains in `SLDModel.connections` with authoring connection records referencing it, or moves into `authoring.connection_intents` with SLDModel becoming a projection. Do not duplicate route geometry in both.
3. **Core-bound parameter overlay:** define whether edits to an already Core-bound element are immediately Core transactions or may be staged as a document-owned proposed configuration with explicit pending status.
4. **Non-power links:** define which Control/Measurement/Instrumentation/Protection references are stored in this SLD document versus their owning discipline/project aggregates. Avoid cross-domain ownership leakage.
5. **Revision granularity:** confirm document, engineering and presentation revision semantics and how SLD symbol geometry affects study-result freshness.
6. **Migration quarantine persistence:** decide whether quarantined legacy payloads remain in the project package indefinitely, or are exported to a separate recovery artifact after successful user resolution.

**Status:** proposed schema candidate; not frozen. Phase 0 remains open until the complete repository-wide consumer inventory and dirty-state event trace are closed, and the six decisions above are resolved.


## 17. Phase 0 source trace — Draft mutation dirty-state propagation (2026-12-28)

### 17.1 Project-level dirty tracking is present

File: `core/application/revision_service.py`

- `_MUTATING_COMMAND_PREFIXES` explicitly includes `draft.`.
- A successful Draft command therefore advances `model_revision` through `record_command_success()`, even though it does not change the committed Core Network.
- `RevisionService.is_dirty` compares current model/topology/presentation revisions against the persisted baseline. Thus a successful Draft command is represented as project-level dirty state.
- `Application.is_dirty` includes `RevisionService.is_dirty`.
- `ProjectWorkspaceAdapter.is_dirty` includes Application dirty state, DocumentManager dirty document IDs and document-collection dirty state. Its workspace dirty provider feeds the same dirty-document projection into project transition protection.

**Finding:** project-level Save/transition protection does recognize Draft commands through Application model revision tracking. This is not equivalent to per-document dirty tracking.

### 17.2 Per-document dirty propagation is not established for Draft commands

Files:
- `core/application/application.py`
- `core/application/events.py`
- `ui/events/sld_update_coordinator.py`
- `ui/canvas/draft_sld_projection.py`
- `ui/workspace/document_manager.py`
- `ui/sld/sld_document.py`
- `ui/workspace/project_workspace_adapter.py`

Observed source path:
1. Successful Draft command advances project model revision.
2. Application publishes `DraftChanged` with project, activation-generation and document identity metadata.
3. `SLDUpdateCoordinator` validates the event scope, refreshes the Draft projection and refreshes the canvas.
4. The Draft projection rebuilds its detached snapshot from Application state.
5. The inspected event consumer does not mark the SLDDocument modified and does not call `DocumentManager.mark_dirty(document_id)`.
6. `DocumentManager` derives document dirty state from the document modified callback or explicit manager-owned `mark_dirty()`.
7. `SLDDocument` modified state is set by its own presentation/annotation mutation methods; DraftNetwork commands mutate a separate Application aggregate.

**Conclusion:** the source paths inspected prove project dirty tracking but do not prove per-document dirty tracking for Draft authoring. No DraftChanged-to-DocumentManager dirty callback was found in the inspected coordinator/projection path. This must be treated as a confirmed design gap unless another explicit subscriber is identified in the remaining repository-wide inventory.

### 17.3 Consequence for Save/Discard/Cancel and multiple documents

- Project-level Save can be required because Application model revision is dirty.
- The active SLD document can nevertheless remain absent from `DocumentManager.dirty_document_ids`.
- `close_document()` first applies a special Draft pending check. Save is rejected while pending Draft content exists. Discard can pass that check, but document dirty handling is then driven by DocumentManager's per-document dirty set.
- Therefore current dirty-state semantics are split: Draft mutation dirties the project revision, while the corresponding document-level Save/Discard prompt is not demonstrably driven by that document's modified state.
- With multiple SLD documents, project revision alone does not identify which document changed. A document-scoped authoring aggregate must mark its exact document dirty on every successful mutation and undo/redo, while the project aggregate remains dirty as well.
- Save must persist all changed documents and clear only the exact document revisions included in the saved snapshot. A newer edit or another document's mutation during I/O must remain dirty.

### 17.4 Required correction in the unified design

Every document-scoped authoring command, including add/update/remove element, Inspector update, connection intent, route edit, reconnect, transform, designation allocation, migration repair and undo/redo, must:
- carry `document_id` and expected document revision;
- mutate the authoring aggregate through the Application transaction boundary;
- advance the document revision exactly once per outer transaction;
- mark the owning SLDDocument/DocumentManager dirty for that exact document;
- publish one scoped semantic event after commit;
- keep project-level dirty/revision state coherent;
- restore dirty state correctly on undo/redo and clear it only after a matching persisted snapshot is confirmed.

Do not solve this by making every SLD document dirty whenever any DraftChanged event occurs. Use the event's exact document identity and committed revision, and reconcile dirty state against the persisted snapshot.

### 17.5 Updated Phase 0 status

| Item | Status |
|---|---|
| Draft commands included in project mutation revision prefix | CONFIRMED |
| Draft mutation advances project model revision | CONFIRMED |
| DraftChanged event includes project/document scope | CONFIRMED |
| SLD event coordinator refreshes Draft projection | CONFIRMED |
| Inspected DraftChanged consumer marks SLDDocument modified | NOT FOUND |
| Inspected DraftChanged consumer calls DocumentManager.mark_dirty | NOT FOUND |
| Per-document Draft dirty tracking | GAP — must be closed |
| Project-level dirty protection for Draft commands | CONFIRMED |
| Close Save prohibition caused by pending Draft state | CONFIRMED — retire |
| Repository-wide search for any additional dirty subscriber | OPEN |

**Phase 0 update:** the save-any-state decision now has a specific source-level dirty-state correction requirement: unify authoring persistence and ensure exact per-document dirty tracking. The current project-level revision tracking alone is insufficient for reliable multi-document close/save behavior.


## 18. Phase 0 source trace — remaining consumers, merge/clone and regression inventory (2026-12-28)

### 18.1 Clipboard and paste are DraftNetwork-dependent

Files:
- `main.py`
- `core/application/commands/draft_commands.py`
- `core/application/draft/handlers.py`

Confirmed flow:
- Copy builds an in-memory semantic clipboard from Application read models plus SLD node position/presentation. It does not copy QGraphicsItems.
- Current copy support is deliberately limited to Bus, Transformer and Breaker; it captures selected Core Simple Wires that touch copied equipment. Draft equipment and Draft connections are not copyable through this path.
- Paste creates new DraftEquipment IDs, remaps endpoints to new draft identities or existing Core identities, builds a presentation-only preview, then submits one `PasteDraftSelectionCommand`.
- The handler validates the entire candidate graph before mutating the live DraftNetwork and registers one undo snapshot for the group.
- The UI message after acceptance explicitly says the selection was added to DraftNetwork and must be committed through Commit Network.

**Migration:** retain semantic clipboard and preview behavior, but clipboard records must carry document element IDs and typed endpoint identities. Accepting paste becomes one atomic SLD authoring/Application transaction; valid Core equipment and connections are created/bound according to the normal per-element policy, while unresolved intents remain authoring-only. Do not reintroduce a whole-network commit requirement.

### 18.2 Branch replacement is a compound authoring transaction

Files:
- `core/application/commands/draft_commands.py`
- `core/application/draft/handlers.py`
- SLD route/edit controller and tool consumers listed in Section 13.

Confirmed behavior:
- Replacing a Simple Wire with Line/Cable validates the captured DraftNetwork snapshot ID/revision and a full authoring graph signature.
- It validates Line/Cable creation parameters, FROM/TO role contract, endpoint mapping, required terminal connections, direction, layer and original route metadata.
- It builds a detached candidate graph, validates all records before live mutation, then changes the graph under one inverse snapshot.
- This preserves the original route/layer and endpoint direction and rejects stale selections.

**Migration:** implement as one typed compound Application command against the unified document aggregate and Core topology. The transaction must preserve original connection identity/route provenance, create the branch element and two lead intents, and bind valid Core topology atomically. If Core validation fails, retain an explicit editable replacement intent or leave the original wire unchanged; never partially replace the wire.

### 18.3 Project merge, clone and fork carry DraftNetwork as canonical project data

Files:
- `core/application/project_merge_validation.py`
- `core/application/project_persistence.py`
- `core/application/project_merge.py`
- `core/application/draft/collection.py`

Confirmed behavior:
- Project merge compares canonical project snapshots and validates the resolved candidate as a complete project activation payload.
- Merge candidate validation explicitly parses `draft_networks` or legacy `draft_network`, binds the collection to every presentation document ID, and includes the active DraftNetwork plus collection in `LoadedProject`.
- Therefore the current three-way merge can carry DraftNetwork payloads as generic project JSON paths. No domain-specific SLD authoring merge semantics were established in this pass; path-level conflicts do not prove safe merge of two independently edited authoring graphs.
- Clone/fork loads and validates the source package, rebinds project identity, preserves pending DraftNetwork authored content and identities, resets the collection/child activation generation to the new project's epoch and clears stale validation derived from the source Core Network. Existing clone/fork regression coverage explicitly inspects these properties.
- Collection ownership is exact-document scoped. It rejects unknown document IDs, duplicate document entries, project mismatch, and inconsistent persisted collection/child generation. Legacy single-network migration requires an unambiguous owning document.

**Migration:**
- Project merge must compare authoring entities by stable element/connection identity and endpoint dependencies, not blindly merge arbitrary nested JSON arrays by index/path.
- Conflicts must be surfaced at element, parameter, endpoint, route, layer and Core-binding level. A resolved candidate must pass full unified document and Core validation before activation.
- Clone/fork must preserve authored content, stable document/element/connection IDs and presentation geometry while rebinding project provenance and invalidating only derived source-snapshot validation tokens.
- Never merge two DraftNetwork snapshots by replacing one side wholesale without a reviewed conflict resolution.

### 18.4 Optional Motor Dynamics extension is a direct DraftNetwork consumer

Files:
- `core/application/services/motor_dynamics_service.py`
- `plugins/motor_dynamics/README.md`
- extension composition and command registration in `core/application/bootstrap.py`

Confirmed behavior:
- The optional extension's `MotorDraftService` reads the active Application DraftNetwork directly.
- It creates motor DraftEquipment and a DraftConnection to a Draft or Core Bus, with its own transaction undo snapshot.
- The extension README documents a hard dependency on DraftNetwork, draft validation and normal whole-network commit.
- This consumer is outside the ordinary SLD UI command set and would be missed by a UI-only migration.

**Migration:** replace the extension service with the unified Application equipment-authoring API and typed connection-intent API. Preserve extension command IDs temporarily through an adapter if external plugin compatibility requires it; adapter must delegate to the canonical new aggregate and must not instantiate or mutate DraftNetwork. Define a plugin SDK compatibility window and deprecation path before removing old public service symbols.

### 18.5 DraftChanged source subscriber inventory

Target-branch source fetch confirms the production consumers:
- `ui/events/sld_update_coordinator.py`: activation-fenced event ingress; refreshes the document-keyed Draft projection and canvas.
- `ui/canvas/draft_sld_projection.py`: owns detached Draft projection cache, including background document cache updates and project/document clearing.
- `ui/projection/selection_projection_coordinator.py`: receives DraftChanged as a semantic selection/projection refresh signal and reconciles current selection identity.

No other production DraftChanged subscriber was found in the source search performed for this pass. Tests subscribe to the event for command/event assertions. None of the three production subscribers is the DocumentManager dirty-state owner; the per-document dirty gap in Section 17 remains.

### 18.6 Existing regression/fixture inventory surfaced by repository search

The following source-controlled regression files were found; they were not executed:
- `tests/core/application/test_draft_validation_diagnostics.py`
- `tests/core/application/test_document_scoped_history.py`
- `tests/core/application/test_draft_core_commit_boundary.py`
- `tests/core/application/test_draft_inspector_update.py`
- `tests/core/application/test_draft_wire_reconnect.py`
- `tests/core/persistence/test_project_persistence_sld.py`
- `tests/ui/sld/items/test_sld_connection_item.py`
- `tests/ui/test_commit_diagnostic_terminal_identity.py`
- `tests/application/test_sld_command_lifecycle.py`

Migration test coverage must also include clipboard paste, branch replacement, project merge conflicts, clone/fork identity and generation reset, recovery snapshot contents, extension Motor placement/connectivity, multi-document save/close, undo/redo after Core binding, and idempotent schema migration. Search results establish the files above but are not a complete proof that no other tests or fixtures contain DraftNetwork references.

### 18.7 Current dependency closure

The DraftNetwork removal boundary is broader than SLD placement and wiring. It includes:
1. Core/Application command handlers and transaction inverses.
2. Project/document lifecycle, dirty-state and Save/Discard/Cancel.
3. SLD projection, selection, snapping, reconnect, route edit, deletion and diagnostics.
4. Project package persistence, history snapshots, clone/fork and merge activation.
5. Candidate PF/SC study snapshots.
6. Recovery diagnostic snapshots.
7. Clipboard and compound branch replacement.
8. Optional plugin SDK / Motor Dynamics service.
9. Regression fixtures and public command/API compatibility.

No DraftNetwork class or serialized field should be deleted until all nine areas have a replacement owner and an explicit compatibility disposition.

## 19. Schema candidate refinement — avoid a second copy of SLD structure

Section 16 proposed `authoring.elements` and `authoring.connection_intents` beside the existing `model`. The source model already contains persistent `SLDNode` and `SLDConnection` identities, position, presentation, properties, layer membership and route data. Persisting parallel full element/connection arrays would create duplicate geometry, identity and route authorities.

**Refined candidate:**
- Keep one canonical document structural collection: existing `SLDModel.nodes` and `SLDModel.connections`, extended with explicit versioned authoring/binding fields.
- A node's `node_id` is the stable SLD document element identity. Its nullable Core equipment binding must be explicit and typed. A node with no Core binding is a legitimate persistent authoring element, not a draft mode.
- Keep engineering configuration for unbound authoring elements in a typed versioned authoring payload attached to that node. Once bound, Core is authoritative; any staged changes must be an explicit proposed-configuration overlay with base Core revision and status, not an unlabelled duplicate.
- A connection's `connection_id` is the stable document connection-intent identity. Its typed endpoints, intent kind, validation provenance and nullable Core connection binding are stored with the existing connection record.
- `SLDConnection.route` remains the single route-geometry owner. Do not copy route points into a second authoring record. Renderer/canvas snapshots remain derived projections.
- Annotation blocks and layers remain in their existing SLDDocument-owned collections.
- Terminal role declarations and authoring-to-Core terminal mapping belong to the node's typed equipment-interface payload; logical Control pins, MeasurementChannels, Instrumentation carriers/routes and Protection/IEC 61850 mappings remain in their respective owning project/domain aggregates.

This refinement resolves the route-owner question in favor of the existing SLDModel connection route as the single persisted geometry owner, while moving the missing engineering-authoring semantics into the same canonical node/connection records. The structural model remains renderer-neutral and Qt-free; Core electrical truth remains separate.

### 19.1 Proposed defaults for the six schema decisions

| Decision | Recommended default | Reason |
|---|---|---|
| Authoring-only vs Core creation | Create Core equipment as soon as its trusted typed equipment configuration satisfies the equipment creation contract; do not require terminal connectivity. Keep an authoring-only node only when the Core creation contract itself is incomplete or a supported symbol/annotation has no Core equipment type. | Core constructors already materialize unattached terminals; connectivity is a separate command. |
| Route owner | Existing `SLDModel.connections[].route` remains the only persisted route owner. | Avoid duplicate route geometry and preserve existing SLD route migration/renderer contracts. |
| Core-bound parameter edits | Apply complete valid edits immediately through Application/Core commands. If the engineer is explicitly staging an incomplete change, store a typed proposed-configuration overlay with base Core revision and status. | Avoid silent divergence between Core and document values. |
| Non-power links | Keep each link in its owning domain aggregate; SLD stores only explicit presentation references/anchors where necessary. | Prevent SLD from becoming a parallel Control, Measurement, Instrumentation or Protection database. |
| Revision granularity | Monotonic document revision plus separate engineering and presentation revisions; study freshness depends on engineering revision and Core topology/model revisions, not pure layout moves. | Save/undo/activation fencing without invalidating studies for visual-only changes. |
| Migration quarantine | Preserve unresolved legacy payloads in a versioned package quarantine until explicit resolution/export; no automatic expiry or deletion. | Ensures no user-authored content is lost and enables idempotent retry. |

**Status:** repository-wide inventory substantially expanded and schema candidate refined. These defaults are recommended design decisions, not yet user-approved or frozen. Production implementation remains blocked pending final confirmation of the policy and closure of any additional consumers discovered during the final test/fixture search.


## 20. Implementation sequence after schema approval — dependency-ordered plan

This sequence eliminates DraftNetwork without losing existing authoring, persistence, history, study, plugin or project-merge behavior. It is a proposed execution order, not authorization to edit production code.

### Phase A — Canonical SLD document model and contracts

Primary files: ui/sld/sld_model.py; ui/sld/sld_document.py; core/application/sld_presentation_types.py; core/persistence/migration.py; core/persistence/project_package.py.

1. Add explicit node authoring identity, canonical equipment type, typed nullable Core binding and versioned authoring configuration to SLDNode.
2. Add typed connection-intent kind, endpoint union, nullable Core connection binding and validation provenance to SLDConnection; preserve existing route as the only geometry owner.
3. Add typed equipment-interface/terminal role declarations and deterministic role-to-Core-terminal binding records. Keep physical terminal, Control pin, MeasurementChannel, Instrumentation endpoint and Protection/IEC 61850 endpoint types distinct.
4. Add document, engineering and presentation revision state with monotonic mutation rules.
5. Extend strict canonical serialization and validation. Unknown fields remain rejected unless carried by a declared versioned extension/quarantine envelope.
6. Bump SLD schema only after v4-to-v5 conversion rules and fixtures are authored.

Exit gate: every persisted SLD node/connection has exactly one stable identity and one route owner; authoring-only and Core-bound nodes round-trip without mutating Core; validator rejects ambiguous endpoint unions, dangling bindings, duplicate identities and malformed revisions.

### Phase B — Application command and transaction boundary

Primary files: core/application/commands/draft_commands.py (temporary compatibility adapter); core/application/draft/handlers.py (temporary migration adapter); core/application/command_manager.py; core/application/application.py; core/application/creation.py; core/application/services/sld_service.py.

1. Introduce document-scoped create/update/delete authoring-element commands and typed connection-intent commands.
2. Require document ID, expected document revision, project ID and activation generation; reject stale commands before mutation.
3. Reuse trusted CreationContractRegistry and typed Core equipment commands. Core equipment creation must not require an electrical connection; constructors already create unattached terminals.
4. Make Core creation plus SLD node binding one transaction, including inverse journal and rollback. Keep node ID stable when undo removes Core equipment and redo recreates/rebinds it.
5. Make incomplete/invalid connection intents persistent without invoking Core topology commands. Promote only after canonical connectivity validation accepts typed endpoints.
6. Compose paste, deletion dependency closure, reconnect, branch replacement and multi-select transform under one outer transaction and one history record.
7. Replace network.commit_draft special history metadata with general authoring-element/Core-binding identity metadata.
8. Preserve command scope fencing, transaction composition and bounded history behavior.

Exit gate: successful placement saves immediately and creates Core equipment when its trusted equipment contract is complete; unattached Core terminals are available for later discipline discovery; incomplete connections never appear as Core connectivity; undo/redo preserves IDs and does not duplicate Core objects.

### Phase C — Unified projections and interaction consumers

Primary files: ui/canvas/draft_sld_projection.py (retire after migration); ui/events/sld_update_coordinator.py; ui/sld/sld_controller.py; ui/sld/sld_route_edit_controller.py; ui/tools/select_tool.py; ui/tools/model_placement_tool.py; ui/core/tool_manager.py; ui/projection/selection_projection_coordinator.py; ui/panels/default_panels.py; ui/panels/engineering_parameter_editor.py; ui/canvas/graphics_view.py; main.py.

1. Remove composite Core + DraftNetwork canvas reads; build one detached SLD projection snapshot from SLDDocument plus Core and discipline read models.
2. Make placement preview transient only; accepted placement commits a persistent SLD node and, where its creation contract is complete, Core equipment.
3. Rebind snapping, selection, Inspector, diagnostics, move/transform, route edit, reconnect, deletion and clipboard to stable document identities.
4. Keep cross-workspace equipment identity common while exposing only discipline-appropriate typed interfaces.
5. Replace Commit Network, menu/toolbar entries, async commit worker and commit diagnostics with per-element Application transactions and connection-validation feedback.
6. Preserve active/background document projection caches and exact project/document activation fences.

Exit gate: no UI code needs a DraftNetwork snapshot or DraftChanged event; no second canvas/rendering authority exists; SLD placement, edit, save, close/reopen and selection work before a complete network exists.

### Phase D — Persistence, lifecycle, dirty state and compatibility

Primary files: core/persistence/project_persistence.py; core/persistence/migration.py; core/application/project_lifecycle.py; core/application/bootstrap.py; core/application/recovery.py; ui/workspace/document_manager.py; ui/workspace/project_workspace_adapter.py.

1. Add document authoring records to the canonical presentation collection and Application recovery snapshot.
2. Remove draft_networks and draft_network from new package writes only after every legacy record has a verified destination.
3. Add deterministic, idempotent v4 SLD + project schema migration. Preserve unknown/unresolved legacy payloads in quarantine with source identity, hash, diagnostics and remediation state.
4. Retain legacy read/migration support for a declared compatibility window; stop writing new DraftNetwork payloads after cutover.
5. Mark the exact document dirty for every authoring transaction, undo and redo. Project dirty state must remain correct too.
6. Remove draft_document_has_pending Save prohibition and use ordinary Save/Discard/Cancel based on document revision and package persistence.
7. Save detached snapshots with revision tokens; clear dirty only when the live document still matches the exact saved revision.
8. Preserve rollback-safe document close, project activation, clone/fork, project merge, history archive and recovery behavior.
9. Make merge compare stable authoring identities and resolve semantic conflicts, not merely arbitrary JSON paths.
10. Preserve candidate Power Flow/Short-Circuit studies by creating detached candidate network snapshots from unified SLD authoring plus Core binding state.

Exit gate: incomplete/invalid SLD state saves, closes, reopens intact; multi-document lifecycle does not lose or cross-assign state; clone/fork and merge preserve identities and geometry; migration is lossless/idempotent and fails closed on ambiguous ownership; recovery includes authoring state but does not auto-replay it.

### Phase E — Extension compatibility and removal of DraftNetwork authority

Primary files: core/application/services/motor_dynamics_service.py; plugins/motor_dynamics; core/application/draft; core/application/commands/draft_commands.py; core/application/bootstrap.py; public exports and plugin SDK documentation.

1. Port MotorDraftService to the new Application equipment-authoring and connection-intent APIs.
2. Provide a temporary compatibility adapter for existing extension command IDs if external consumers require it. It must delegate to the canonical aggregate and must not instantiate or mutate DraftNetwork.
3. Deprecate and then remove DraftNetwork classes, collection, validation, handlers, snapshots, events and study builder only after no production consumer remains.
4. Remove Commit Network UI/action IDs and async commit APIs.
5. Remove legacy Draft schema writing; keep the versioned migration reader through the compatibility window.

Exit gate: no production imports/runtime paths depend on DraftNetwork; no project package writes draft_network or draft_networks; Motor Dynamics uses the same canonical authoring transaction; legacy fixtures migrate without loss.

### Phase F — Regression and acceptance (deferred until authorized)

Update tests/fixtures during each implementation phase, but execution remains deferred under the current source-only restriction. Acceptance coverage must include equipment placement and terminal role families; Power/Control/Instrumentation interface discovery and automatic designations; incomplete/invalid/valid connection intents and Core promotion; route persistence/reconnect/branch replacement/atomic deletion; Inspector and stale revision handling; undo/redo across bind/edit/delete/save/reopen/project activation; multi-document dirty state and Save/Discard/Cancel; clone/fork/merge/recovery/schema migration; candidate PF/SC snapshots; Motor Dynamics compatibility; keyboard/accessibility and complete SLD engineer journeys.

No phase is accepted by source edits alone. Record source implementation, regression execution, GUI acceptance and engineering validation as separate statuses.

## 21. Phase 0 completion assessment

The repository-wide inventory is substantially complete across native UI, Application commands/handlers, project persistence/lifecycle, history/recovery, studies, clipboard, branch replacement, project merge, clone/fork and optional Motor Dynamics. The production DraftChanged subscriber search found the SLD update coordinator, Draft projection cache and selection projection coordinator; no dirty-state subscriber was found in those paths.

Remaining Phase 0 items: final test/fixture/public-export scan for additional DraftNetwork references; confirm third-party plugin contracts outside this repository; user approval of the six recommended defaults in Section 19.1; freeze the v5 canonical node/connection field contract and project migration envelope.

Current status: architecture and dependency plan prepared; schema not frozen; production implementation not started.


## 22. Final compatibility scan — migration versions, public surface and test fixtures

### 22.1 Exact schema baseline and migration mechanics

Target-branch files fetched:
- `core/persistence/project_package.py`
- `core/persistence/migration.py`
- `ui/sld/sld_document.py`

Confirmed version constants on this branch:
- Project package schema: 13.
- Presentation collection schema: 1.
- SLD document schema: 4.
- Core serialization schema: 1.
- Connectivity serialization schema: 4.

`ProjectPersistenceMigration` runs migrations in a fixed order: project schema, presentation collection, then each SLD document. The project migration registry currently has sequential steps 1→2 through 12→13. The SLD registry currently has 1→2, 2→3 and 3→4. Canonical SLD v4 validation is strict: document, node, connection, endpoint and route fields are allow-listed; unknown fields are rejected. `SLDDocument` imports the SLD schema constant and invokes canonical validation during serialization/deserialization boundaries.

**Migration consequence:** the new authoring/binding fields cannot simply be added to `SLDNode` or `SLDConnection` without updating the strict field sets and canonical validator. A v4→v5 SLD migration is required. A project 13→14 migration is required only if the top-level package contract or migration envelope changes; adding fields inside SLD documents may be carried by the SLD v5 migration while the project schema remains unchanged, but removing `draft_networks` from the canonical project payload is a project-schema-level contract change and should be versioned as 13→14. These two migrations must be ordered and tested together.

No existing migration step currently converts DraftNetwork/DraftNetworkCollection records into SLD authoring nodes and connection intents. The present project migration normalizes the presentation collection and SLD documents, while DraftNetwork is independently reconstructed by persistence and merge validation. The migration must therefore reconcile both detached payloads before the legacy fields can be retired.

### 22.2 Additional production and public-surface references

The target-branch scan confirmed additional dependencies beyond Sections 13–18:
- `ui/tools/electrical_insertion_tool.py`: series insertion rejects an uncommitted DraftNetwork Simple Wire and reports that Commit Network is required. This is a direct workflow blocker for the requested no-draft experience.
- `ui/canvas/canvas_composition.py` and `ui/canvas/sld_canvas_projection.py`: the visible canvas is explicitly composed from committed Core state plus uncommitted DraftNetwork state.
- `ui/plugins/canvas_plugin.py`: plugin canvas refresh reconstructs the composite snapshot from SLDDocument + DraftNetwork.
- `core/application/commands/selection_commands.py`: MoveSelectionBatchCommand combines Core SLD nodes and DraftNetwork equipment in one document transaction; the replacement must preserve this mixed selection atomicity.
- `core/application/study.py`: queued/running study completion is fenced against DraftNetwork changes and discards stale numerical/partial results. Replace the token with unified document engineering revision + Core source revisions, not presentation revision.
- `ui/core/snap_system.py`, `ui/canvas/graphics_view.py`, `ui/core/tool_manager.py`, `ui/tools/branch_replacement_tool.py`, `ui/tools/electrical_insertion_tool.py`, `ui/tools/select_tool.py`, `ui/sld/sld_controller.py` and `ui/sld/sld_route_edit_controller.py` contain Draft-specific snapping, selection, rotation, insertion, route or tool-state paths.
- `core/application/draft/__init__.py` publicly exports DraftNetwork, DraftNetworkCollection, DraftCommandHandlers, CommitNetworkHandler and DraftStudyNetworkBuilder. `core/application/commands/__init__.py` publicly exports draft reconnect, paste and route-update commands. These exports need an explicit deprecation/compatibility policy; deleting implementation modules before updating exports breaks import contracts.
- `plugins/motor_dynamics/commands.py`, `core/application/services/motor_dynamics_service.py` and `plugins/motor_dynamics/README.md` define the optional extension's DraftNetwork composition contract.
- `core/application/README.md`, `ui/connections/README.md`, `docs/architecture/SLD_ELECTRICAL_CONNECTION_TERMINOLOGY.md`, engineering workbench docs and historical audit registers contain normative DraftNetwork/Commit Network descriptions. Update current architecture/operator docs at cutover; retain historical audit records as immutable history and annotate them as superseded rather than rewriting history.
- `scripts/runtime_engineering_smoke.py` imports CommitNetworkCommand, captures a DraftNetwork snapshot, then executes the aggregate commit. Replace it with smoke coverage for immediate persistent placement, per-element Core binding, incomplete connection persistence and save/reopen. Do not leave the old script as the only engineering smoke route.

### 22.3 Regression fixture inventory confirmed on the target branch

Fetched target-branch files include:
- `tests/core/application/test_draft_core_commit_boundary.py` — extensive DraftNetwork commit, rollback, branch replacement, route, stale snapshot and detached snapshot coverage.
- `tests/core/application/test_draft_inspector_update.py` — Inspector updates target DraftEquipment and assert DraftChanged/event/revision behavior.
- `tests/core/application/test_draft_wire_reconnect.py` — endpoint identity, route/layer preservation, stale endpoint and generation fencing, rollback.
- `tests/core/application/test_document_scoped_history.py` — document-scoped undo/redo history and DraftNetwork collection interactions.
- `tests/core/persistence/test_project_persistence_sld.py` — DraftNetwork save/reopen, generation rebasing, collection/document ownership, clone/fork persistence and malformed payload validation.
- `tests/ui/sld/items/test_sld_connection_item.py` — explicitly treats Core, DraftNetwork and instrumentation route identities as separate edit authorities.
- `tests/ui/test_commit_diagnostic_terminal_identity.py` — Draft commit diagnostics retain equipment/terminal identity and navigate to the exact terminal.
- `tests/application/test_sld_command_lifecycle.py` — canonical SLD command lifecycle and committed Core connectivity operations; it will become an important no-Draft baseline.

Search also surfaced workflow references in `.github/workflows/targeted-remediation.yml`; workflow/CI execution remains prohibited in the current source-only phase. The test inventory is evidence of known fixtures, not proof that every test or external consumer has been found. No test was executed.

### 22.4 Revised cutover conditions

Before removing DraftNetwork authority, implementation must also replace:
1. Electrical insertion's Commit Network prerequisite.
2. Mixed Core/Draft selection transforms with one document-authoring transaction.
3. Study stale-result fencing with engineering revision tokens.
4. Plugin canvas composition and extension service contracts.
5. Public package exports and import compatibility.
6. Runtime engineering smoke script.
7. Current operator/architecture documentation, while preserving historical audit records.
8. Existing Draft-specific regression tests with equivalent persistent-authoring, binding, transaction, migration and recovery assertions.

### 22.5 Phase 0 status and freeze recommendation

The exact target-branch source confirms project schema 13 and SLD schema 4, with strict canonical field validation and sequential migration registries. The no-Draft design therefore requires an SLD 4→5 migration and, because the persisted project-level DraftNetwork collection is being removed, a project 13→14 migration. The project migration must reconcile legacy DraftNetwork records with each document's SLD nodes and connections before the old keys are dropped.

**Freeze recommendation:** adopt the Section 19.1 defaults and Section 19 refined canonical structure, subject to explicit user approval. Preserve one SLDModel node/connection collection; keep route geometry only on SLDConnection; create Core equipment as soon as the trusted equipment creation contract is complete without requiring connectivity; keep staged parameter changes explicit; keep non-power interfaces in their owning domain aggregates; use monotonic document/engineering/presentation revisions; quarantine unresolved migration records in the package. No production implementation has started and no schema decision is marked approved by this audit.


## 23. Architecture approval and schema freeze — approved 2026-12-28

**User approval recorded:** all six defaults in Section 19.1 and the refined canonical SLDModel node/connection structure in Section 19 are approved. This freezes the design baseline for implementation. It authorizes schema specification and migration preparation, not runtime/test execution or a change to the source-only restrictions.

### 23.1 Frozen ownership boundaries

1. **SLDDocument / SLDModel:** persistent document identity, symbol/document nodes, connection intent, endpoint intent, presentation and route geometry, layers, annotations, authoring-only equipment configuration, provenance and document revisions. Renderer-neutral; it owns no Core equipment or topology truth.
2. **Core:** authoritative equipment objects, physical terminal objects, committed electrical topology, connectivity validation state and engineering model values after binding.
3. **Application:** all mutations, trusted creation contracts, connection validation/promotion, transaction boundaries, Core/document binding, command history, events, read models, lifecycle and persistence orchestration.
4. **UI:** transient placement/wire previews and detached projections only. A preview is not persisted until an accepted Application command commits.
5. **Control, Measurement, Instrumentation, Protection and IEC 61850:** retain their own typed domain aggregates and interface identities. SLD may hold presentation references but is not their data authority.

### 23.2 Frozen node contract — SLD schema v5

The one canonical node collection remains model.nodes[]. No parallel authoring.elements[] collection is permitted.

Required v5 node fields:
- node_id: immutable document-scoped SLD element identity, stable across Core binding, save/reopen, undo/redo, clone/fork and migration.
- x, y: logical document coordinates.
- presentation: renderer-neutral symbol presentation payload or null.
- properties: declared presentation/extension properties only; not a substitute for typed authoring configuration.
- layer_id: owning presentation layer.
- authoring: required typed authoring record for equipment nodes; null only for an explicitly supported non-equipment/presentation-only node.
- core_binding: nullable typed Core equipment binding.

Authoring record:
- kind: equipment or explicitly registered presentation-only kind.
- equipment_type: canonical registry type for equipment nodes; null for presentation-only nodes.
- creation_contract_id and creation_contract_version: trusted contract provenance, never executable serialized code.
- configuration: canonical versioned equipment creation/configuration values, preserving field dispositions and units.
- terminal_interfaces: semantic terminal role descriptors, phase/conductor context and explicit required/optional status. These are not Core Terminal objects and contain no Qt anchors.
- designation: stable canonical equipment designation plus separate editable display label; uniqueness scope and provenance are explicit.
- provenance: source command, legacy source identity/hash where applicable, and creation/import origin.

Core binding:
- kind: fixed discriminator equipment.
- equipment_id: canonical Core equipment ID.
- binding_revision: Core/project revision at which binding was established.
- Null until the Application transaction creates/resolves Core equipment and binds it. No duplicate Core object payload is stored in SLD.
- The legacy v4 equipment_id is consumed by v4→v5 migration into core_binding.equipment_id. It is not retained as a second independently writable authority in v5. Temporary in-memory compatibility accessors may exist during source migration, but serialization has one binding owner.

A node with a complete trusted equipment creation contract is Core-created immediately, even when no terminal is connected. An authoring-only equipment node is permitted only when its Core creation contract is incomplete or it is a supported presentation-only construct without a Core equipment type. Connectivity is never a prerequisite for equipment existence.

### 23.3 Frozen connection contract — SLD schema v5

The one canonical connection collection remains model.connections[]. No parallel authoring.connection_intents[] collection is permitted.

Existing stable fields remain: connection_id, source_node_id, target_node_id, source_endpoint, target_endpoint, route, properties and layer_id, with v5 typed semantics. Add:
- intent: required typed record containing connection kind, lifecycle state, authoring provenance and validation evidence.
- core_binding: nullable typed Core topology binding.

Connection intent:
- kind: explicit semantic intent such as power_connection, bus_attachment or registered drawing_only. Never infer kind from visual line style.
- state: incomplete, ready, invalid or bound.
- provenance: authoring command and endpoint/route origin.
- validation: latest detached validation result, diagnostics and exact document/Core revision token. Recompute when its source token is stale.
- Incomplete and invalid intents are valid persisted editable content, not Core connectivity.
- Ready is not yet Core connectivity. Only a typed Application/Core transaction may promote it.

Typed endpoint union:
- authoring_terminal: document node ID + semantic terminal role + optional phase/conductor/terminal-block context, used before Core binding.
- core_terminal: document node ID + equipment ID + Core terminal ID + semantic role; must resolve to a terminal owned by the bound equipment.
- bus_attachment: document node ID + Core bus ID + attachment identity and required terminal-point identity.
- control_pin, measurement_channel, instrumentation_endpoint, protection_endpoint and iec61850_endpoint are distinct typed references only where their domain service owns and validates the identity. Never coerce them to physical power terminals.
- Each endpoint has exactly one discriminator and only fields required by it. Reject ambiguous mixed unions, display-label-only references and anchor-coordinate identity.

Core connection binding contains a discriminator for the Core topology record type, canonical connection/attachment ID, exact source/target terminal or bus-attachment identities, and Core source revision. It is null for incomplete, invalid and merely ready intents.

**Route ownership:** SLDConnection.route remains the sole persisted geometry owner, retaining routing_mode, ownership and finite points. No duplicate route points in intent, Core binding, renderer projection or clipboard payload as a second authority. A route is never proof of electrical connectivity.

### 23.4 Frozen document revision contract

SLD v5 adds a required revisions object:
- document_revision increments once per successful outer authoring/document transaction.
- engineering_revision increments once when equipment configuration, terminal/interface contract, connection intent, Core binding or engineering-relevant provenance changes.
- presentation_revision increments once when geometry, route, layer, annotation or visual presentation changes.
- A mixed transaction increments each affected sub-revision once and document_revision once.
- Revisions are monotonic. Undo/redo restores semantic content and stable identities but never rewinds counters.
- Pure layout changes do not invalidate numerical study results. Study freshness is fenced by engineering revision and relevant Core network/model/topology source revisions.
- Every command includes project/document identity, activation generation and expected document revision. Stale commands fail before mutation.
- Save captures a detached immutable snapshot with revision tokens. Dirty state clears only if the live document still matches the exact saved token.
- Every successful mutation, undo and redo marks exactly its owning document dirty and updates project dirty state.

### 23.5 Frozen designation and interface contract

- Canonical equipment and terminal identities are stable IDs, never display strings.
- Automatic terminal designation derives from canonical equipment ID + semantic terminal role, with phase/conductor/terminal-block context where required. Display formatting is a projection; user-editable labels are separate and collision-checked in a defined scope.
- Allocation/reservation/release is an Application transaction and participates in undo/redo, save/load, clone/fork and migration.
- Core physical terminals remain distinct from terminal role descriptors on an unbound SLD node.
- Control logical pins, MeasurementChannels, Instrumentation carriers/terminal points/routes, Protection inputs and IEC 61850 logical-node references remain in their domain aggregates. Cross-workspace discovery joins stable equipment/terminal identities through typed mappings.

### 23.6 Frozen migration quarantine contract

Unresolved legacy content remains in the .gridforge package under a versioned project-level migration_quarantine envelope until explicitly resolved/exported:
- quarantine schema/version and stable entry ID;
- source project/document/DraftNetwork identity;
- original lossless JSON payload and content hash;
- target document ID when known;
- migration rule/version and deterministic diagnostics;
- resolution state and explicit resolution provenance.

Quarantine is durable project data, not a transient log. It is not silently dropped, auto-promoted to Core or automatically expired. Preserve it through save/reopen, clone/fork and project merge. Destructive removal is blocked until explicit resolution/export policy is satisfied.

### 23.7 Frozen version and package contract

- SLD schema v4→v5.
- Project schema v13→v14 because canonical project writes cease persisting draft_networks and legacy draft_network, and add the quarantine envelope.
- Presentation collection remains v1 unless its own envelope changes.
- Core serialization remains v1 and connectivity serialization remains v4 unless independently justified.
- New v14 writes contain unified SLD authoring records and never write DraftNetwork fields.
- Legacy readers remain for a declared compatibility window.
- Package remains manifest.json + project.json; no external dependency or third package member is introduced.

## 24. Frozen migration specification — SLD v4→v5 and project v13→v14

### 24.1 Required migration ordering

Current migration order is project schema → presentation collection → individual SLD. The v13→v14 step must therefore be staged:
1. Project 13→14 establishes the v14 envelope and preserves legacy DraftNetwork payloads in a lossless pending migration source section; it must not delete them before SLD conversion.
2. Presentation migration invokes SLD v4→v5 for every document and preserves document IDs.
3. A post-presentation reconciliation pass matches each legacy DraftNetwork to exactly one SLD document using project ID + document ID + source snapshot identity. Convert records into v5 nodes/connections or quarantine.
4. Validate the complete v14 candidate, including Core binding references, presentation IDs, terminal ownership and quarantine integrity.
5. Only after every legacy record has a deterministic destination may canonical v14 output omit draft_networks and draft_network.
6. Migration runs on a detached candidate. Ambiguous identity or unsafe conflict is quarantined; structural corruption that cannot be preserved losslessly fails closed and leaves the original package untouched.
7. Migration is deterministic and idempotent. Re-running on v14 must not allocate new IDs, duplicate records or change hashes/revisions.

### 24.2 SLD v4→v5 deterministic mapping

- Preserve document_id, project_id, document_type, name, metadata, layers, annotations, node IDs, connection IDs, coordinates, symbol presentation, properties, layer membership, endpoint descriptors and route points.
- Convert legacy node equipment_id into nullable typed core_binding. Create v5 authoring configuration from trusted equipment type/configuration only when source is authoritative and complete. Never infer type from symbol family or display name alone.
- If a legacy SLD equipment binding cannot be verified against migrated Core, retain source reference in provenance/quarantine and leave core_binding null; do not fabricate Core equipment.
- Convert existing endpoints to typed endpoint unions only when identity is unambiguous and resolves to owning node/equipment/terminal. Ambiguous endpoints remain editable quarantined intent, never promoted topology.
- Preserve SLDConnection.route except existing canonical finite-point/duplicate-consecutive-point normalization. Do not duplicate route geometry.
- Initialize revision counters deterministically from trustworthy source revisions. If no per-document history exists, record the derivation and do not misrepresent project revision as exact document revision.
- Validate all v5 typed fields and references before accepting the document.

### 24.3 DraftNetwork-to-SLD reconciliation mapping

- DraftEquipment: map to matching stable SLD node when exact source ID/binding exists. Otherwise derive deterministic node ID from project ID + document ID + DraftEquipment ID. Preserve type, tag, parameters, terminal contract, field dispositions, placement, orientation, layer and provenance. Create Core equipment only if trusted creation contract is complete and migration can safely create/bind it; otherwise preserve authoring-only.
- Draft terminal roles: map to Core Terminal ID only after verifying equipment ownership and semantic role. Otherwise preserve document-scoped authoring terminal descriptors. Never generate fake Core terminal IDs.
- Draft Bus attachment: bind to canonical Core bus/attachment only after exact validation; otherwise preserve typed bus-attachment intent.
- DraftConnection/Simple Wire: map by exact identity when available; otherwise derive deterministic connection ID from source document and DraftConnection identity. Preserve endpoints, intent kind, route, direction, layer and provenance. Incomplete/invalid records remain unbound. Ready records are not promoted by migration alone.
- Draft route: copy to the single SLDConnection.route field; do not retain a second route copy outside quarantine provenance.
- Draft engineering data: preserve in node authoring configuration with units, field dispositions and source revision. For Core-bound nodes, Core remains authoritative; conflicting legacy values become explicit proposed-configuration overlay or quarantine with base revision and diagnostics, never silently overwrite Core.
- Draft validation: migrate diagnostics/provenance as historical evidence; recompute current validation against v5 document and current Core revisions.
- Draft undo/history: do not replay in-memory inverse closures. Preserve history/archive bytes and verification; mark historical Draft command entries as legacy history. New edits use only Application CommandManager.
- Draft snapshot/revision/generation tokens: retain as provenance/quarantine evidence; new commands use document revision + Core source revision + activation generation.
- Draft candidate study: preserve study case/source snapshot evidence. Rebuild isolated candidate Network from unified authoring only through Application candidate snapshot builder; incomplete intents are never treated as committed connectivity.
- Draft async commit executor/UI: no v14 equivalent; replace with per-element Application transactions.

### 24.4 Project v13→v14 payload rules

- Retain manifest/project envelope, Core network, measurement/study/protection/instrumentation/control aggregates, presentation collection, history/archive and other existing aggregates.
- Remove draft_networks and draft_network from canonical v14 output only after successful reconciliation.
- Add migration_quarantine when unresolved records exist; its schema must explicitly define whether an empty envelope is omitted.
- Preserve pending legacy source payload losslessly during detached migration; it must not become a second active authoring authority in successful v14 output.
- Reject duplicate/ambiguous document ownership, duplicate stable IDs, dangling Core bindings, mismatched terminal ownership, malformed endpoint unions and conflicting route ownership.
- Clone/fork preserves node/connection IDs and geometry, rebinds project provenance and invalidates only source-dependent validation tokens.
- Merge compares node/connection IDs and typed field-level changes, detects endpoint/route/config/Core-binding conflicts and requires explicit resolution before activation.
- Recovery includes v5 authoring state and quarantine, but remains diagnostic/read-only unless an explicit recovery workflow validates a replacement project.

### 24.5 Required migration fixtures and invariants before production cutover

Fixtures must cover:
1. v4 SLD with Core-bound nodes and committed Core wires.
2. v4 SLD with presentation nodes and no Core equipment.
3. Draft-only equipment with complete trusted creation configuration and unattached terminals.
4. Draft-only equipment with incomplete required configuration.
5. Duplicate node/equipment references reconcilable by stable IDs.
6. Ambiguous/orphaned DraftEquipment, endpoints and document ownership requiring quarantine.
7. Incomplete, invalid, ready and already Core-bound DraftConnection records.
8. Bus attachment and CT/PT/CVT primary/secondary terminal contracts plus measurement descriptors.
9. Engineer-owned/manual routes, automatic routes, layers and branch-replacement provenance.
10. Conflicting Draft/Core engineering values and proposed-configuration overlays.
11. Multi-document project with active/background SLDs and separate DraftNetwork entries.
12. Clone/fork, three-way merge, history archive and recovery snapshot.
13. Candidate Power Flow and Short-Circuit studies based on Draft candidate topology.
14. Empty/populated quarantine, repeated migration and already-v14 no-op.
15. Optional Motor Dynamics-created motor and bus connection.
16. Legacy project aliases and all supported older project/SLD schema paths.

Invariants:
- no authored node, connection intent, route, annotation, parameter, terminal role, provenance or unknown legacy payload is silently lost;
- no invalid/incomplete intent becomes Core connectivity;
- no Core equipment/terminal is fabricated from display labels or presentation anchors;
- every Core binding resolves to exactly one authoritative object with correct ownership;
- route geometry has exactly one persisted owner;
- document/connection identities are deterministic and unique;
- migration is deterministic, idempotent, detached and all-or-nothing;
- original package remains untouched on migration failure;
- v14 writer never emits DraftNetwork keys;
- no new DraftNetwork command/event/snapshot is created after cutover.

## 25. Approval and freeze status

- User approval: all six Section 19.1 defaults and the refined single-collection SLDModel structure approved on 2026-12-28.
- Schema design: FROZEN per Sections 23–24.
- Migration specification: FROZEN as the required contract; implementation fixtures remain to be authored.
- Production implementation: NOT STARTED.
- Tests/imports/compilation/CI/workflows/startup/runtime/GUI/accessibility/numerical checks: NOT RUN under the source-only restriction.
- Next permitted work: source-only preparation of migration fixtures/specification details and Phase A implementation patch plan. Production edits and test execution remain separate authorization gates.


## 26. Phase A source implementation patch plan — prepared after approval

This is the file-by-file implementation sequence for the first production phase. It is deliberately separated from the frozen schema contract. No production source has been edited in this phase.

### A0. Preconditions and scope lock

- Work only on the #2022 working integration branch named in this record.
- Preserve all existing SLD v4 serialization and migration behavior as the v4 input contract.
- Keep Core free of Qt, QGraphicsItem, SLD scene objects, renderer types and UI registry instances.
- Do not add a parallel authoring element or connection collection.
- Do not implement Core creation inside SLDDocument or migration deserializers. Application command handlers own creation/binding transactions.
- Keep all new value types immutable or detached at read/persistence boundaries.
- No project package writer may emit v5 fields until the v5 validator and serializer agree on the exact contract.
- Migration fixtures must be authored before changing the production migration registry. Test execution remains deferred until separately authorized.

### A1. Add renderer-neutral typed contracts

Target files:
- core/application/sld_presentation_types.py
- core/application/__init__.py (only if public exports are required)
- ui/sld/sld_model.py

Patch:
1. Add typed authoring-kind, connection-intent-kind/state and endpoint-kind value types in the Qt-free application contract module or a dedicated Qt-free SLD authoring contract module.
2. Add strict immutable value objects for equipment authoring provenance, terminal-interface descriptors, designation, Core equipment binding, connection intent/validation evidence and Core connection binding.
3. Model endpoint references as a discriminated union with one validated payload per endpoint kind. Reject extra/mixed fields and dangling discriminator payloads.
4. Keep existing SLDEndpoint v4 parsing available to migration; v5 serialization uses the new typed endpoint representation.
5. Add finite-number, non-empty identity, canonical enum, version and cross-field validation. Do not put symbol anchors, Qt objects or callbacks in these contracts.
6. Define stable serialization methods with deterministic key/value normalization and strict unknown-field rejection.

Source-level acceptance:
- Value objects can be imported without Qt.
- Endpoint unions reject ambiguous/mixed identities.
- Core binding cannot be constructed without a canonical ID and valid binding revision.
- A connection intent marked bound requires a valid Core binding; incomplete/invalid/ready intents cannot carry one.
- Validation evidence is explicitly tied to source revision tokens.

### A2. Extend SLDNode and SLDConnection without duplicating structure

Target file:
- ui/sld/sld_model.py

Patch:
1. Extend SLDNode with typed authoring and nullable Core equipment binding.
2. Treat node_id as stable document element identity. Remove v5 serialized equipment_id duplication; migration consumes legacy equipment_id into core_binding.
3. Preserve x/y, symbol presentation, properties and layer_id behavior.
4. Extend SLDConnection with typed intent and nullable Core topology binding.
5. Preserve connection_id, node IDs, endpoint descriptors, properties, layer and the existing SLDRoute object.
6. Keep SLDConnection.route as the only persisted route geometry field.
7. Update detached copy, equality/signature helpers, add/remove/update methods and SLDModel serialization/deserialization to preserve the typed payloads.
8. Ensure node/connection deletion and identity lookup remain stable and reject duplicate IDs.
9. Preserve compatibility parsing only at explicit migration/adapter boundaries; do not silently accept v4 shapes as v5 canonical data.

Source-level acceptance:
- One node collection and one connection collection remain.
- A Core-unbound equipment node can serialize without fake equipment identity.
- A Core-bound node resolves through exactly one typed binding.
- Incomplete connection intent round-trips with its route and endpoints.
- No second route or element collection exists.

### A3. Extend SLDDocument envelope and revision ownership

Target file:
- ui/sld/sld_document.py

Patch:
1. Add required revisions state: document_revision, engineering_revision and presentation_revision.
2. Add validated read-only accessors and an Application-owned mutation API; UI callers must not directly increment counters.
3. Add one transaction-scoped revision application method so nested commands increment each affected counter once per outer transaction.
4. Undo/redo restores semantic content and stable IDs while revision counters remain monotonic.
5. Include revisions in to_dict/from_dict and reject missing/malformed v5 revisions after migration.
6. Preserve existing annotation blocks, layer registry, metadata, route helpers and instrumentation layout compatibility.
7. Ensure document modified/dirty notifications are emitted for every authoring mutation through the owning document manager/Application event path, not by projection subscribers.

Source-level acceptance:
- Detached round-trip preserves all revision counters.
- Mixed authoring/presentation mutation increments document once and each affected sub-revision once.
- A layout-only mutation does not change engineering_revision.
- Deserialization is read-only and does not create Core objects or mutate document state.

### A4. Update strict canonical schema v5 validation

Target file:
- core/persistence/migration.py

Patch:
1. Add v5 allow-lists for document, node, connection, authoring, designation, terminal-interface, Core binding, endpoint union, intent, validation and revision fields.
2. Keep v4 allow-lists/validators isolated for migration input.
3. Validate node and connection identity uniqueness, document/layer references, endpoint discriminator shape, Core binding shape, route ownership and finite coordinates.
4. Validate connection state/Core binding consistency.
5. Validate Core binding references against the detached Core network snapshot at project-candidate validation time, not by importing Core into SLD model value types.
6. Reject unknown canonical v5 fields except those carried inside an explicitly versioned extension/quarantine envelope.
7. Do not register the v4→v5 migration until fixture definitions cover all required v4 and DraftNetwork reconciliation cases.

Source-level acceptance:
- v4 data is accepted only by migration path.
- v5 data is validated strictly.
- malformed/dangling/ambiguous references fail closed.
- no silent field dropping.

### A5. Version constants and package boundary

Target files:
- core/persistence/project_package.py
- core/persistence/project_persistence.py (only when serializer contract is ready)

Patch:
1. Set SLD schema version to 5 only in the same change set that provides v5 serializer, validator and migration path.
2. Set project schema version to 14 only when the staged migration and post-presentation reconciliation pass exist.
3. Keep presentation collection version 1 unless a separate collection envelope change is demonstrated.
4. Keep Core and connectivity serialization versions unchanged.
5. Ensure v14 writer serializes canonical v5 SLD documents and never writes draft_networks/draft_network.
6. Preserve manifest.json + project.json package structure.

Source-level acceptance:
- no version constant points to a schema without a complete migration/validation/serialization implementation.
- package round-trip has one authoring authority.
- project v14 output contains no legacy DraftNetwork keys.

### A6. Dependency order and commit boundaries

Recommended small implementation commits:
1. Typed Qt-free authoring/endpoint contracts and serialization unit fixtures.
2. SLDNode/SLDConnection model extension and detached serialization fixtures.
3. SLDDocument revision envelope and mutation semantics.
4. Strict v5 canonical validator and migration fixture definitions.
5. v4→v5 migration implementation.
6. Staged project v13→v14 migration and DraftNetwork reconciliation.
7. Persistence writer cutover after migration and fixture coverage.
8. Follow-on Application command transactions and UI consumers (Phases B/C), not bundled into the schema patch.

Each commit must be reviewed against the frozen Sections 23–24 contract. Do not combine the whole transition into one large patch. Do not delete DraftNetwork code while any production consumer or compatibility adapter remains.

### A7. Explicit non-goals for Phase A

- No Core equipment creation/connection promotion handlers yet.
- No UI placement, Inspector, canvas, routing, clipboard or Commit Network removal yet.
- No StudyService changes yet.
- No Motor Dynamics/public API removal yet.
- No DraftNetwork class or handler deletion.
- No tests/imports/compilation/CI/workflows/startup/runtime/GUI/accessibility/numerical execution under the current restriction.

**Phase A status:** patch plan prepared; implementation not started.


## 27. Migration fixture specification — source-only definitions

The fixture matrix below is the required pre-cutover specification for the coordinated SLD v4→v5 and project v13→v14 migration. These are fixture definitions and expected outcomes, not executed tests or claims that fixture files have been created. Each fixture must use detached package payloads and assert both the migrated result and preservation/failure behavior.

### 27.1 Canonical fixture groups

| Fixture ID | Legacy input shape | Required v5/v14 outcome |
|---|---|---|
| MIG-SLD-001 | v4 SLD with nodes bound to existing Core equipment and committed Core connections | Preserve node/connection document IDs, geometry, layer and properties; convert legacy equipment references to one typed Core binding; resolve every binding against the detached Core snapshot. |
| MIG-SLD-002 | v4 SLD presentation-only nodes with no Core equipment | Preserve them as persistent unbound authoring/presentation nodes; do not synthesize Core equipment or terminal IDs. |
| MIG-DRAFT-003 | DraftEquipment with complete trusted type, required engineering parameters, stable identity and unattached Core-compatible terminal contract | Create/reuse exactly one Core equipment object in the candidate transaction; create one SLD node bound to it; preserve terminal roles and deterministic designations; connectivity is not a precondition. |
| MIG-DRAFT-004 | DraftEquipment missing required configuration or failing its trusted creation contract | Preserve as an unbound authoring node with an explicit incomplete/proposed state and source provenance, or quarantine if its identity/ownership is ambiguous; do not instantiate Core equipment. |
| MIG-ID-005 | Duplicate legacy references that resolve to the same stable equipment/document identity | Reconcile to one authoritative binding only when identity and payload equivalence are proven; otherwise quarantine the conflicting records with both source identities and conflict diagnostics. |
| MIG-ORPHAN-006 | DraftEquipment, endpoint or DraftNetwork with missing/ambiguous owning SLD document | Preserve the complete source record in migration_quarantine with source path, source ID, payload hash and diagnostic; do not guess a target document. |
| MIG-CONN-007 | DraftConnection states: incomplete, invalid, ready-to-promote and already Core-bound | Persist incomplete/invalid/ready intent as typed SLDConnection state without Core connectivity; preserve an already committed Core connection only when its Core binding resolves and topology validates. |
| MIG-TERM-008 | Bus, CT, PT and CVT with primary/secondary terminal roles and measurement descriptors | Preserve physical terminal identities/roles; generate stable designation from canonical equipment ID plus semantic role and phase/conductor/block where required; keep CT/PT/CVT measurement interfaces in their owning domain model, not as generic power terminals. |
| MIG-ROUTE-009 | Manual/engineer-owned route, automatic route, layer assignment and branch-replacement provenance | Preserve the exact route under SLDConnection.route only; preserve ownership/mode, route points, endpoint anchors, layer and provenance; reject or quarantine conflicting second route owners. |
| MIG-VALUE-010 | Core-bound equipment plus conflicting Draft engineering values and proposed-configuration overlay | Core values remain authoritative for committed engineering state; preserve differing staged values as a typed overlay carrying base Core revision and explicit status; never silently overwrite Core. |
| MIG-MULTI-011 | Project with multiple active/background SLD documents and separate legacy DraftNetwork entries | Reconcile each record only to its exact document identity; preserve document ordering/activation metadata; quarantine unmatched records; prevent cross-document identity leakage. |
| MIG-LIFECYCLE-012 | Clone/fork, three-way merge, history archive and recovery snapshot payloads | Clone/fork rebinds project identity while preserving document identities according to existing clone semantics; merge surfaces semantic element/parameter/endpoint/route/layer/Core-binding conflicts; history/recovery remains non-authoritative and cannot replay as project truth. |
| MIG-STUDY-013 | Draft candidate topology used for Power Flow and Short-Circuit study | Preserve candidate study input only as detached, revision-fenced migration evidence where needed; do not promote candidate topology to Core; invalidate results when engineering/Core source revisions cannot be proven current. |
| MIG-QUAR-014 | Empty/populated quarantine, repeated migration and already-v14 project | Empty quarantine remains valid; populated quarantine round-trips losslessly; repeated migration is byte/semantic stable; v14 input is a validated no-op and is not reinterpreted as v13. |
| MIG-EXT-015 | Motor Dynamics extension-created motor and bus/connection data | Reconcile only through the same trusted equipment contract and canonical authoring transaction; preserve extension provenance; do not retain a parallel extension-owned DraftNetwork authority. |
| MIG-ALIAS-016 | Supported legacy project aliases and all supported older project/SLD schema entry paths | Route each historical version through its registered migration chain into the canonical staged v13/v4 reconciliation path; reject unsupported future versions and malformed aliases explicitly. |

### 27.2 Required assertion groups

Every applicable fixture must assert:

1. **Identity:** stable document, node, connection, equipment, terminal and endpoint identities; uniqueness within the correct ownership scope; deterministic mapping on repeated migration.
2. **Ownership:** exactly one SLD document owns each authoring element; exactly one Core object is referenced by each Core binding; no UI projection or presentation anchor is mistaken for a physical terminal.
3. **Topology boundary:** incomplete, invalid and merely ready connection intent never appears in Core connectivity; only an already committed, resolvable Core connection remains committed.
4. **Route authority:** one persisted route owner only; route geometry, endpoint association, layer, routing mode and provenance survive migration.
5. **Engineering semantics:** canonical parameter values and units remain unchanged; staged differences retain base Core revision and status; study freshness excludes presentation-only revisions.
6. **Discipline boundaries:** physical terminals, control logical pins, measurement channels, instrumentation endpoints, protection inputs and IEC 61850 mappings remain distinct typed interfaces in their owning aggregates.
7. **Quarantine:** every unresolved record retains original payload, source document/network identity, source schema, stable payload hash, reason code, diagnostics and remediation status; quarantine itself is versioned and round-trippable.
8. **Atomicity:** migration operates on a detached candidate; any fatal structural or validation error leaves the original package bytes untouched and produces no partially activated candidate.
9. **Idempotence:** applying the migration to an already migrated candidate produces no semantic changes, duplicate bindings, revision increments or duplicate quarantine entries.
10. **Package boundary:** v14 writes only manifest.json and project.json with canonical SLD v5 data; no draft_networks or draft_network keys are emitted.
11. **Revision semantics:** migration establishes valid monotonic document, engineering and presentation revision values; layout-only changes do not advance engineering revision.
12. **Compatibility:** clone/fork, merge, recovery, history and extension payloads cannot reintroduce DraftNetwork as a second source of truth.

### 27.3 Migration failure taxonomy

Use stable diagnostic reason codes rather than free-form-only messages. Minimum codes:

- `MIGRATION_SOURCE_DOCUMENT_MISSING`
- `MIGRATION_SOURCE_ID_AMBIGUOUS`
- `MIGRATION_DUPLICATE_ID_CONFLICT`
- `MIGRATION_CORE_BINDING_UNRESOLVED`
- `MIGRATION_EQUIPMENT_CONTRACT_INCOMPLETE`
- `MIGRATION_ENDPOINT_UNRESOLVED`
- `MIGRATION_CONNECTION_STATE_CONFLICT`
- `MIGRATION_ROUTE_OWNER_CONFLICT`
- `MIGRATION_ENGINEERING_VALUE_CONFLICT`
- `MIGRATION_UNSUPPORTED_LEGACY_SHAPE`
- `MIGRATION_SCHEMA_VERSION_UNSUPPORTED`
- `MIGRATION_CANDIDATE_VALIDATION_FAILED`

A record-level issue may be quarantined only when the remaining candidate can still be proven structurally valid and internally consistent. A project-level identity collision, corrupt package envelope, invalid schema transition or failed candidate validation is fatal and aborts the entire migration. Never downgrade a fatal error to quarantine merely to make the project open.

### 27.4 Staged migration algorithm

1. Read and validate the package envelope and source versions without mutating source bytes.
2. Preserve legacy DraftNetwork collections and source SLD v4 payloads in a detached migration context.
3. Run registered historical project and SLD migrations to the supported pre-cutover versions.
4. Build an identity index for project, document, node, equipment, connection and terminal ownership.
5. Migrate each SLD v4 document to the v5 canonical shape, preserving existing SLD content and initializing valid revision tokens.
6. Reconcile legacy DraftNetwork elements and connections against exact document ownership and Core state; create candidate Core equipment only through the trusted typed creation contract and only inside the detached migration transaction.
7. Convert unresolved but preservable authoring records into versioned quarantine entries; abort on fatal structural conflicts.
8. Validate all Core bindings, endpoint unions, connection-state invariants, route ownership, revisions, domain references and project-wide uniqueness against the complete detached candidate.
9. Remove legacy DraftNetwork keys only after all reconciliation and validation succeeds; set project schema 14 and SLD schema 5 together.
10. Serialize the candidate to a temporary package representation, validate the serialized result, and activate/replace the package atomically.
11. On any failure, discard the candidate and retain the original package unchanged with actionable diagnostics.

### 27.5 Implementation gate

- Fixture matrix and assertions: SPECIFIED in this section; fixture source files: NOT YET AUTHORED.
- Migration implementation: NOT STARTED.
- Production serializer/validator/version changes: NOT STARTED.
- Test execution and all runtime/GUI/engineering acceptance: NOT AUTHORIZED and NOT RUN.
- Next source-only step: author fixture payload builders and expected-output golden data in the existing persistence test conventions, without executing them; then review fixture coverage before changing production migration code.


## 28. Phase A1 source preflight — renderer-neutral contract boundary

The exact target-branch source was fetched for `core/application/sld_presentation_types.py`, `ui/sld/sld_model.py`, `ui/sld/sld_document.py` and `core/persistence/migration.py`. This section records compatibility constraints before the first source patch.

### 28.1 Existing source facts

- `core/application/sld_presentation_types.py` currently contains `SLDPresentationLayer` and the legacy `SLDEndpointKind`/`SLDEndpoint` contract. The legacy endpoint union supports only equipment and bus forms and carries the v4 fields `equipment_id`, `terminal_role`, `bus_id`, `attachment_id` and optional `terminal_point_id`.
- `ui/sld/sld_model.py` imports `SymbolBase` and the legacy endpoint types. `SLDNode` currently persists `equipment_id` independently; `SLDConnection` owns `source_endpoint`, `target_endpoint`, and the single `route` object.
- `SLDModel` already owns exactly one ID-keyed node dictionary and one ID-keyed connection dictionary. Add operations reject duplicate IDs. This is the correct structural foundation; no collection replacement is required.
- Current v4 node and connection deserializers use strict allow-lists and require the complete legacy field set. They must remain usable by the explicit migration adapter and must not silently accept v5 fields.
- `SLDDocument` currently binds its schema constant to `SLD_SCHEMA_VERSION`, owns model/layers/annotations and uses the existing document dirty mechanism. Revision fields and transaction-owned mutation APIs are not yet present.
- `core/persistence/migration.py` is explicitly detached from Application, Core mutation and Qt/UI state. It is the migration boundary; it must not import the SLD renderer/model or create Core objects during deserialization.

### 28.2 A1 patch constraints

1. Add new typed authoring, binding, intent and endpoint contracts in the Qt-free Application contract layer. Do not change or repurpose legacy `SLDEndpoint` in the first contract patch.
2. Keep v4 endpoint parsing and serialization behavior stable until the explicit v4→v5 migration adapter is implemented.
3. New endpoint types must use one discriminator and a strict discriminator-specific field set. Domain endpoints (control pin, measurement channel, instrumentation endpoint, protection endpoint and IEC 61850 endpoint) must remain distinct; no generic physical-terminal coercion.
4. New authoring records must distinguish equipment and presentation-only kinds; complete trusted creation-contract provenance must be represented without serializing executable code.
5. Terminal-interface descriptors must be document-level semantic descriptors only. They must not instantiate or imitate Core Terminal objects and must not contain renderer anchors.
6. Configuration/provenance/validation payloads must be detached JSON-compatible values with finite numeric values, string keys and deterministic serialization. Mutable caller-owned mappings must not be retained by reference.
7. Keep Core equipment binding and Core connection binding as separate types with explicit source revisions and ownership validation.
8. Preserve `SLDConnection.route` as the sole route field when A2 extends the model. Do not add route geometry to intent, binding or endpoint payloads.
9. Keep migration deserialization pure. Trusted Core creation belongs to a detached Application migration transaction, not to `from_dict` or the persistence migration module.
10. Do not change schema constants, strict v4 allow-lists, package writers or migration registry in A1.

### 28.3 Compatibility and implementation gate

- A1 is constrained to renderer-neutral typed contracts and serialization helpers.
- A2 must add v5 fields to the existing SLDNode/SLDConnection and preserve v4 compatibility only at migration boundaries.
- A3 owns document revision/mutation semantics; UI/projection subscribers must not increment revisions.
- A4–A5 remain blocked on authored migration fixture source files and full v5 serializer/validator/migration coverage.
- Current source fetch confirms the planned insertion points, but no production source has been changed in this preflight and no tests/imports/compilation/runtime checks have been run.


## 29. Phase A1 implementation — renderer-neutral typed contracts

Implemented in `core/application/sld_presentation_types.py` on the #2022 working branch.

### 29.1 Contracts added

- `SLDCoreEquipmentBinding`: typed equipment discriminator, canonical equipment ID and binding revision.
- `SLDAuthoringTerminalInterface`: semantic role, required/optional status and optional phase/conductor/terminal-block context; explicitly not a Core Terminal or renderer anchor.
- `SLDEquipmentAuthoring`: equipment versus presentation-only kind, trusted creation-contract identity/version, detached configuration, terminal descriptors, designation and provenance.
- `SLDEndpointReference`: strict discriminated endpoint forms for authoring terminals, Core terminals, bus attachments, Control pins, MeasurementChannels, Instrumentation endpoints, Protection endpoints and IEC 61850 endpoints.
- `SLDCoreConnectionBinding`: committed topology record identity, source revision and typed source/target endpoint references.
- `SLDConnectionIntent`: semantic intent kind, incomplete/ready/invalid/bound lifecycle, provenance and validation evidence.

### 29.2 Contract safeguards

- Legacy `SLDEndpoint` and its v4 equipment/bus serialization remain unchanged.
- Endpoint payloads reject unknown fields, missing required fields and fields belonging to another discriminator. Optional phase/conductor/terminal-block context is accepted only for authoring-terminal references.
- Configuration, designation, provenance and validation mappings are recursively detached and frozen; non-string mapping keys, unsupported Python objects and non-finite numeric values are rejected. Serialization returns detached JSON-compatible dictionaries/lists.
- Equipment creation-contract provenance is data only; no executable code is serialized or loaded.
- Core equipment and Core connection bindings are separate types with explicit revision tokens.
- Domain-specific endpoints remain distinct; they cannot be coerced into physical Core terminals by the contract layer.
- No SLDNode/SLDConnection v5 fields, schema constants, strict v4 serializers, project writers or migration registry were changed in A1.

### 29.3 Verification boundary and next gate

- Exact target-branch file was fetched back after the final source update; all six new contract classes and the unchanged legacy endpoint class were confirmed present.
- Source-only review was limited to the changed module and contract structure. No tests, imports, compilation, CI/workflows, startup/runtime, GUI, accessibility or engineering checks were run.
- Contract fixture source files are not yet authored. Do not claim runtime correctness or acceptance.
- Next: author the A1 contract fixture payloads and expected outcomes as source-only test changes when authorized; then review API exports and proceed to A2 SLDNode/SLDConnection integration without changing schema version constants until the complete migration path is ready.


## 30. Phase A2 — canonical SLD collection integration and v4 compatibility adapter

**Disposition:** SOURCE IMPLEMENTED; persistence cutover and acceptance remain blocked.

### 30.1 Canonical collection integration

- Extended the existing `SLDNode` record with optional typed `authoring` (`SLDEquipmentAuthoring`) and `core_binding` (`SLDCoreEquipmentBinding`) fields.
- Extended the existing `SLDConnection` record with typed `source_reference`, `target_reference`, `intent` and `core_binding` fields.
- Did not add parallel authoring-node or authoring-connection collections. `SLDModel._nodes` and `SLDModel._connections` remain the sole identity-keyed collections.
- Preserved `SLDConnection.route` as the only route geometry field and serializer owner. No route was added to endpoint, intent or Core binding contracts.
- Added strict `to_v5_dict` / `from_v5_dict` entry points for nodes, connections and the model. Existing `to_dict` / `from_dict` methods remain the legacy v4 shape; schema constants and package writers were not changed.
- Legacy `SLDNode.equipment_id` remains accepted by the v4 API. A v5 node cannot serialize a legacy equipment ID until a typed Core binding is explicitly reconciled; the field is not emitted as a second v5 identity.
- V5 connection serialization requires a typed persistent intent; a connection marked bound must also carry a typed Core connection binding.

### 30.2 Explicit v4 compatibility adapter

Added `ui/sld/sld_v4_compatibility.py` with detached `SLDV4CompatibilityAdapter.adapt_model` conversion.

- Strictly accepts the v4 model/node/connection field sets; unknown or missing fields fail closed.
- Resolves legacy equipment IDs only through an injected authoritative Core binding resolver. Unresolved IDs are quarantined with the complete source payload and stable reason code.
- Resolves legacy endpoint descriptors only through an injected typed endpoint resolver, or reconciles them from a verified Core connection binding. Conflicting endpoint/Core identities fail closed.
- Converts v4 connections to typed v5 intent states (`incomplete`, `ready`, or `bound`) without promoting incomplete intent to Core topology.
- Copies route data unchanged exactly once into the v5 `SLDConnection.route` field.
- Returns quarantined unresolved source records alongside the detached v5 model payload. The adapter does not create Core objects, mutate project state, write packages or discard unresolved data.

### 30.3 Compatibility and cutover boundary

- V4 readers/writers remain unchanged; v5 serializers are explicit opt-in methods only.
- No SLD schema version constant, project schema version, migration registry, package writer, Core model, UI renderer or DraftNetwork lifecycle was changed in this phase.
- The adapter is a conversion primitive, not yet wired into the project migration pipeline. The project coordinator must preserve quarantine records in package scope and commit the v5 model only after whole-project reconciliation succeeds.
- Resolver contracts still require source-level review against real Core terminal and connection inventories. No fallback may synthesize terminal IDs, binding revisions or topology identity.
- A2 source has been fetched back after each update. No tests, imports, compilation, CI, startup/runtime, GUI, accessibility or engineering checks were run. No migration fixture source files have yet been authored or executed.

### 30.4 Next dependency

Before A3 document revision ownership, author the migration fixture payload builders and golden expected outputs from Section 27, then review A1/A2 API exports and all existing constructors/consumers. Keep project/SLD version cutover blocked until the detached adapter is integrated with complete migration coverage.


## 31. A2 compatibility review — consumer and persistence blockers

**Disposition:** REVIEW COMPLETE; A2 integration is not yet end-to-end. No broad consumer rewrite was attempted because the current command/service contracts still carry legacy endpoint and equipment fields.

### 31.1 Confirmed compatibility surface

Exact target-branch files inspected:

- `ui/sld/sld_model.py`: canonical SLDNode/SLDConnection constructors, legacy `create_node` / `create_connection` factories, v4 `to_dict` / `from_dict`, explicit v5 model entry points.
- `ui/sld/sld_document.py`: document package serializer currently calls `model.to_dict()`; document loader validates canonical v4 shape and calls `SLDModel.from_dict()`.
- `core/application/commands/sld_commands.py`: AddSLDNodeCommand and AddSLDConnectionCommand payloads still expose `equipment_id`, legacy endpoint dictionaries and `core_connection_id`; typed authoring/endpoint-reference/intent/binding fields are not carried.
- `core/application/services/sld_service.py`: branch insertion, node/connection snapshots, undo/redo and equipment projection use legacy equipment_id and SLDEndpoint snapshots. They do not preserve typed v5 authoring/binding fields in inverse journals.
- `ui/sld/sld_controller.py`: selection, delete, connection snapshot and panel lookup use legacy endpoint/equipment accessors.
- `ui/canvas/sld_canvas_projection.py`: render read-model lookup and projected node/connection DTOs consume legacy equipment_id and SLDEndpoint fields.
- `core/persistence/migration.py`: strict v4 node/connection allow-lists and validators remain unchanged; v5 model shape is not accepted by the current canonical v4 validator.

### 31.2 Required compatibility corrections before A3

1. Extend SLDModel.create_node/create_connection factories with typed optional fields and validate them through the same dataclasses as direct construction.
2. Add SLDDocument explicit v5 serialization/deserialization entry points. Do not route v5 payloads through the v4 validator; define a separate strict v5 validator first. Keep package writer and version constants unchanged until project migration is ready.
3. Extend Application command payloads and handlers to carry typed authoring, endpoint references, connection intent and Core binding; preserve typed values in inverse snapshots and redo.
4. Update SLDService node/connection snapshot, branch replacement, rollback and projection paths to preserve all typed fields, with legacy v4 aliases accepted only at the compatibility boundary.
5. Update controller and canvas projection read models to prefer typed Core bindings and endpoint references, while supporting legacy v4 records during transition.
6. Reconcile legacy equipment lookup, delete dependency discovery and instrumentation/measurement consumers against typed Core bindings without treating discipline interfaces as Core power terminals.
7. Add explicit API exports only after contract names and compatibility rules are finalized.

### 31.3 Specific risks found

- New v5 SLDNode fields are not yet passed through `SLDModel.create_node`; new SLDConnection fields are not yet passed through `create_connection`.
- `SLDDocument.to_dict/from_dict` remain v4-only. Calling v5 model serialization alone cannot persist a complete SLDDocument.
- Existing Application command payloads cannot create or update typed v5 authoring state.
- SLDService snapshot/restore paths currently serialize only legacy endpoint fields and equipment_id; undo/redo could silently erase typed bindings if used with v5 records.
- Existing canvas/controller consumers can fail to resolve a v5 node whose legacy equipment_id is intentionally absent unless they resolve `core_binding.equipment_id`.
- The adapter's quarantine records are returned by the model-level conversion primitive; project-scoped durable quarantine storage and all-document atomic commit remain to be implemented by the project migration coordinator.

### 31.4 Gate

Do not proceed to A3 revision ownership or change schema constants yet. Complete the compatibility corrections above in dependency order, add fixture payload builders and golden outputs, and author the strict v5 document validator. Keep all tests/imports/compilation/runtime/GUI/engineering checks unrun unless separately authorized.


### 32. Model factory typed-contract propagation — 2026-12-29

Updated `SLDModel.create_node()` to accept optional `SLDEquipmentAuthoring` and `SLDCoreEquipmentBinding` values (or their mapping forms) and pass them into the canonical `SLDNode`. Existing positional/keyword parameters and defaults remain unchanged; typed arguments are appended after the existing parameters.

Updated `SLDModel.create_connection()` to accept optional typed source/target endpoint references, connection intent and Core connection binding, and pass them into the canonical `SLDConnection`. Existing v4 endpoint, route, property and layer arguments remain unchanged and typed arguments are appended after them.

The change does not introduce collections, create Core objects, alter v4 serialization, change schema constants, or make incomplete connection intents into Core connectivity. Dataclass-level contract validation remains authoritative. The updated file was fetched back from the target branch; both factory signatures and typed constructor forwarding were confirmed, with blob SHA `291b86e7f145780af183c90ff65e8a735535797c` and commit `62699a1c0ce7c5202ae7bf51a1679c449c96ffe5`. No tests/imports/compilation/CI/runtime/GUI/engineering checks were run.

**Disposition:** factory propagation source change complete; this does not close the A2 integration blockers. Next dependency is strict v5 SLDDocument serialization/deserialization and validation without changing schema constants or package writer.


### 33. Explicit v5 SLDDocument persistence boundary — 2026-12-29

Added `SLDDocument.SLD_V5_SCHEMA = 5` as a typed document-contract marker only; the active `SLD_SCHEMA` remains sourced from the existing package schema constant (v4). Added `to_v5_dict()` to serialize the same document envelope, layers and annotation blocks while delegating the model payload to `SLDModel.to_v5_dict()`. Added a strict v5 envelope validator requiring the exact document field set, string field names, integer schema value 5, valid document identity/type/name, mapping metadata/model, and array annotation/layer collections. Added `from_v5_dict()` using `SLDModel.from_v5_dict()` and the existing layer/annotation constructors. The existing v4 `to_dict/from_dict` path and `validate_canonical_sld` call remain unchanged.

Source fetched back after both edits; final blob SHA `1fd0bb696fddaaa0538764b9aef62b8254ecd7b0`. No schema registry, project package writer, migration registry, project schema constant or active SLD schema constant changed. This is a detached document serialization boundary only; it is not yet called by project persistence and does not establish save/reopen support for v5 packages. No tests/imports/compilation/CI/runtime/GUI/engineering checks were run.

**Disposition:** explicit v5 SLDDocument source entry points added; package persistence cutover and downstream command/service integration remain blocked.


### 34. Typed SLD command payload and service creation propagation — 2026-12-29

Extended `AddSLDNodeCommand` payloads with optional typed `authoring` and `core_binding` mappings. Extended `AddSLDConnectionCommand` payloads with optional `source_reference`, `target_reference`, `intent` and `core_binding` mappings. Existing legacy command fields and defaults remain intact.

Updated `SLDService._add_node()` to validate a supplied typed Core equipment identity against the transaction-visible Core object/Application read state, reject disagreement with a legacy equipment_id alias, and forward typed authoring/binding values into `SLDModel.create_node()`. The node creation signature used by its inverse guard now includes typed authoring and binding state.

Updated `SLDService._add_connection()` to forward typed endpoint references, intent and Core binding into `SLDModel.create_connection()`. Its inverse guard now compares all four typed fields as part of the complete creation signature. The typed connection contract remains subject to SLDConnection validation, including the rule that a Core binding requires a bound intent.

Final source fetch-back confirmed command payload fields and service forwarding/undo guards. Source blob SHAs: `core/application/commands/sld_commands.py` `ea045b66820c9fe8cc1df353765233fb016d96cb`; `core/application/services/sld_service.py` `762c958219b82cf2b598072dca152f1dad520a01`. This does not yet migrate all SLDService snapshot/restore, branch replacement, controller/canvas consumers or project persistence. No tests/imports/compilation/CI/runtime/GUI/engineering checks were run.

**Disposition:** Add-command and create-handler typed propagation source changes complete; broader inverse journal/snapshot and downstream compatibility remain open.


### 35. Typed SLD deletion and rollback snapshot preservation — 2026-12-29

Updated SLDService node/connection restoration helpers to forward typed node authoring/Core binding and typed connection endpoint references/intent/Core binding, while retaining layer identity. Node deletion snapshots now include typed authoring and Core binding. Attached connection snapshots include typed source/target references, intent and Core binding. Connection removal snapshots include the same typed fields.

Updated remove/rollback closures so a recreated connection receives typed fields; an in-place restored connection reconstructs typed values through their strict contract parsers. Node restoration recreates or restores typed authoring/Core binding. Identity guards compare typed values as well as legacy identity/properties, and legacy `to_dict()` comparisons explicitly exclude the extra typed snapshot keys before separately comparing typed state (avoiding false mismatch from v4 serializer shape).

Final source fetch-back confirmed typed node/connection restore arguments, typed snapshot capture, typed in-place restoration and typed identity guards. Final `core/application/services/sld_service.py` blob SHA: `4d03989ecf6e53d29a7d2fcf61693b9582645a09`. This correction covers the deletion/removal rollback paths inspected here only; other SLDService snapshot/restore, branch replacement, controller/canvas consumers and project migration remain open. No tests/imports/compilation/CI/runtime/GUI/engineering checks were run.

**Disposition:** typed fields now preserved in the inspected node/connection deletion and removal rollback paths; broader service audit remains in progress.


### 36. Central typed snapshots and reconciliation/transform rollback coverage — 2026-12-29

Added `SLDService._snapshot_node_state()` and `_snapshot_connection_state()` as canonical service-local snapshot helpers. Each includes the legacy presentation DTO plus all typed v5 node or connection fields. Applied them to Simple Wire reconciliation snapshots, insertion's old connection snapshot, Core element deletion snapshots, orphaned Simple Wire rebind snapshots, branch replacement original-connection snapshot, and direct connection removal snapshots.

Extended Core element deletion rollback to restore typed node authoring/Core binding and connection endpoint references/intent/Core binding both in-place and on recreation. Extended Simple Wire reconciliation rollback to restore typed connection contracts and compare full typed snapshots. Extended orphaned Simple Wire rebind rollback to restore typed connection fields and compare full typed snapshot state. Extended group-transform identity snapshots/guards to include node layer, typed authoring and Core binding.

Final service source fetched back; blob SHA `75db8113a537db2ecd834e33bc39151ea37a9931`. This is not yet a complete SLDService audit: additional mutation/reconciliation/route/branch replacement guards may still need typed-state comparisons, and typed endpoint references may require semantic reconciliation during Core branch replacement. No tests/imports/compilation/CI/runtime/GUI/engineering checks were run.

**Disposition:** shared typed snapshot helpers and several additional rollback paths implemented; continue auditing remaining direct serializer comparisons and multi-object replacement semantics.


### 37. Branch replacement, route and element-update rollback guards — 2026-12-29

Corrected the branch replacement inverse guard to compare the complete typed connection snapshot through `_snapshot_connection_state()`, rather than comparing a typed-expanded snapshot against legacy `to_dict()`. Branch connection deletion/orphan snapshots now include typed endpoint references, intent and Core binding; orphan rollback restores those typed contracts. Route-edit identity guards now include typed endpoint references, connection intent and Core binding, so route undo refuses to overwrite changed typed connection identity. Electrical insertion now captures existing-node typed state. Core element-update reconciliation now captures typed node state and restores layer, authoring and Core binding; reconstructed/reused-node guards include those typed identities.

Final service blob SHA: `16b4f52816d1846c249c449691304c1ba8778eac`. This remains a source-only correction. No tests/imports/compilation/CI/runtime/GUI/engineering checks were run. Full SLDService audit remains open, particularly multi-object insertion compensation and all remaining direct legacy snapshot comparisons.


### 38. Multi-object insertion compensation hardening — 2026-12-29

Hardened `reconcile_insertion()` rollback. When a replacement connection was inserted but the creation call failed before its object reference was captured, compensation now verifies the exact expected source/target SLD node IDs, endpoint DTOs, route geometry, layer, Core connection mapping and Simple Wire kind, and rejects any unexpected typed endpoint reference/intent/Core binding instead of deleting an ambiguous object. The original wire is now compared against its complete typed snapshot before rollback accepts the surviving object. Existing inserted-node rollback now verifies the expected post-insertion position, properties, presentation, layer, authoring and Core binding before restoring the pre-insertion snapshot; changed state is treated as an identity/restoration conflict rather than overwritten.

Final service source fetch-back blob SHA: `4bb619a95324564f5cbe6b7ed9a0250153fc1264`. Important remaining semantic gap found during review: the two replacement SLD connections are still constructed through legacy endpoint arguments and do not yet receive typed endpoint references, intent or typed Core connection bindings. Those contracts cannot safely be copied wholesale from the replaced connection; the two new Core connection IDs and the inserted equipment's terminal endpoint identities require explicit deterministic mapping. Keep this as an open implementation blocker; do not claim typed insertion conversion complete. No tests/imports/compilation/CI/runtime/GUI/engineering checks were run.


### 39. Typed Core-bound contracts for series insertion replacement wires — 2026-12-29

The Application insertion pre-commit path now passes the original Core endpoint A/B mappings and the active Network topology revision into `SLDService.reconcile_insertion()`. The SLD service validates that Core endpoint order exactly matches the persisted SLD route source/target endpoints before mutating the document. It resolves deterministic SLD typed endpoint references for Core terminals (`equipment_id:terminal_role`) and Bus attachments, preserving the captured SLD node identity and Bus attachment identity. Each replacement wire now receives its own `SLDEndpointReference` source/target pair, a bound `SLDConnectionIntent` with insertion provenance, and a distinct `SLDCoreConnectionBinding` carrying its own Core connection ID and topology source revision. Partial-construction rollback identity guards compare these typed references, intent and binding instead of expecting absent typed fields. Insertion ancestry root provenance is resolved through the canonical lineage resolver.

Final fetched-back source blobs: `core/application/services/sld_service.py` = `1f44ee1d92866cc8305c445b55852013e75357a2`; `core/application/application.py` = `1b53681f27fed23484c98a1cfc734e4cc4245883`. Source-only review found the active Network exposes `state.topology_revision` and uses it for topology snapshot provenance. Remaining work: inspect insertion-created node Core binding revision, validate all direct call sites/legacy adapters, inspect undo/redo and connection-pair removal compensation, and finish other SLD mutation paths. No tests/imports/compilation/CI/runtime/GUI/engineering checks were run.


### 40. A3.16 implementation readiness and change-batch definition — 2026-12-29

Re-fetched the active source on the #2022 working branch and confirmed the implementation boundary. Current `ElectricalObject` has immutable logical ID only; `ModelDTO` has no incarnation field and Core serialization remains version 1; `SLDCoreEquipmentBinding` carries equipment_id + binding_revision only; `SLDNode.to_dict()` persists legacy equipment_id and omits typed authoring/Core binding; active `ProjectWorkspaceAdapter` still calls `SLDDocument.to_dict()/from_dict()`; canonical SLD schema remains v4 in `project_package.py` and `migration.py`. The separate v5 methods are not the active persistence route.

Frozen change-batch boundary (no source edits in A3.16):
1. Core identity foundation: `core/model/base.py` plus every ElectricalObject-derived equipment constructor; retain type+logical-ID equality/hash; incarnation is immutable and explicitly qualified, while absent evidence remains legacy-unqualified.
2. Application creation propagation: all create-command constructors in `core/application/commands/` (model, battery, breaker, capacitor, motor, measurement, PT, reactor, solar, synchronous-machine and transformer/specialized creation routes), `creation.py`, `command_handlers.py`, insertion command construction and each owning concrete model service. `CommandManager.redo()` should remain unchanged unless a later audit proves command reconstruction/persistence is involved; it already re-executes the original immutable command.
3. Direct construction/replacement classification: branch replacement candidates, bootstrap/import/engineering setup and any direct Network add path. New trusted creation receives a new token; restore preserves persisted token; legacy import without evidence remains unqualified; replacement semantics are explicitly declared. Relay and TemperatureInstrument remain separate identity decisions.
4. Core persistence: `model_dto.py`, `network_serializer.py`, `project_package.py`, `migration.py` and `project_persistence.py`. Core schema version must advance independently of project schema; old DTOs migrate to explicit unqualified state, never a generated token.
5. SLD binding/reconciliation: `sld_presentation_types.py`, `sld_service.py` and `application.py`. Binding must identify logical equipment ID + Core incarnation + SLD binding lifecycle generation; SLDService owns generation allocation; Application remains transaction coordinator.
6. Canonical SLD persistence: `sld_model.py`, `sld_document.py`, `migration.py`, `project_package.py` and `project_workspace_adapter.py`. Upgrade the active serializer/deserializer and validator/migration together; do not rely on opt-in v5 APIs.
7. Lifecycle/rollback integration: all affected SLD mutation, insertion, branch replacement, deletion, snapshot, undo/redo and project restore paths; then fetch back every changed file and all registers.

Readiness blockers to resolve before source edits: (a) define the exact v5 node representation for legacy-unqualified equipment nodes while preserving the no-inferred-incarnation rule; (b) decide whether the existing serialized `binding_revision` name is retained as the binding-generation field or migrated to a new name; (c) confirm all specialized and indirect create-command factories, including insertion/creation catalogue paths, forward the token; (d) classify every direct equipment constructor and branch replacement as preserve/new/restore/legacy. These are contract decisions, not permission to synthesize identity.

No application source, schema or migration code changed in A3.16. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks run. Engineering acceptance pending.

### 41. A3.17 — Identity compatibility blockers resolved (2026-12-29)

Resolved the four A3.16 design blockers as frozen implementation contracts:

**1. Canonical schema-v5 legacy-unqualified node representation.** A v4 node with a non-null legacy equipment_id migrates to the v5 typed core_binding envelope with qualification: "legacy_unqualified", the original logical equipment_id, and null incarnation_id and binding_revision. This is an explicit unresolved Core reference, not an active authoritative binding. It must never be used to authorize Core mutation/reconciliation. A v5 node with no Core equipment reference keeps core_binding: null; authoring-only equipment intent remains in authoring. Qualified bindings require a canonical UUID incarnation and a non-negative SLD binding generation. No migration may infer incarnation from equipment_id, node_id, command_id or runtime registry state. V5 serializer/deserializer must round-trip both qualified and legacy-unqualified records.

**2. Binding-generation field.** Retain serialized/API field name binding_revision for compatibility with the existing typed contract and prior frozen A3.11 terminology. Its meaning is explicitly the SLD binding-lifecycle generation, not project revision, Core model revision, topology revision or equipment incarnation. Qualified bindings require a non-negative integer. Legacy-unqualified references have no binding generation (null). New binding lifecycle allocates a new generation; undo restores the captured prior binding snapshot/generation; deletion invalidates the active binding.

**3. Creation-command inventory and propagation boundary.** The known equipment creation command owners are frozen as model_commands.py (Bus, Grid, Generator, Load, Shunt, Line, Transformer, Cable, Switch, Disconnector, Fuse and branch conversion command), plus battery, breaker, capacitor, motor, measurement (CT/CVT), PT, reactor, solar and synchronous-machine command modules. All create factories/indirect constructors feeding these command types are part of B2 and must forward equipment_incarnation_id; update/delete/operational commands do not allocate new equipment incarnations. command_id remains separate. The original immutable create command owns the token, so redo reuses it. B2 must perform a final source-wide creation-factory/call-site search before declaring coverage complete.

**4. Direct construction and branch replacement.** Every normal direct construction of a new ElectricalObject is a trusted new creation and receives a generated incarnation when no explicit token is supplied. Application command paths always supply their command-owned token. Restoration supplies the exact persisted token before registration. Legacy import without evidence must explicitly request legacy-unqualified state; no restoration path may silently generate a token. BranchModelService Line↔Cable conversion retains the existing branch incarnation: it preserves the canonical branch ID and exact endpoint objects and represents a model-form conversion of the same branch, not independent equipment creation. The replacement candidate receives the old object's incarnation; undo restores the original object/token; redo conversion retains the same token. If future replacement semantics represent a physically new branch, that must be a distinct create operation with a new token. Relay and TemperatureInstrument remain outside this ElectricalObject contract pending their own aggregate identity design.

**Implementation order updated:** B1 define the base sentinel/default-generation behavior, immutable token validation and explicit legacy mode; B2 propagate the immutable command-owned token through every create command/factory/handler/service; B3 pass-through identity on Line/Cable replacement and classify imports/bootstrap; B4 persist exact tokens in Core DTO/network schema with old records legacy-unqualified; B5 implement qualified/legacy-unqualified SLD binding state and SLDService generation; B6 migrate v4→v5 and wire active workspace serializer/deserializer; B7 integrate lifecycle/rollback and verify all changed files. Cross-layer restore order remains Core first, then SLD, then strict reconciliation.

**Acceptance constraints:** legacy-unqualified records cannot be treated as active bindings; malformed qualified evidence fails closed; binding generation is not a model/topology revision; no automatic token generation during deserialization; no duplicate SLD store or route owner. No application source/schema code changed in A3.17. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks run. Engineering acceptance pending.

### A3.18 — B1 Core equipment incarnation identity implementation (2026-12-29)

Implemented the Core base identity primitive in `core/model/base.py`: omitted construction identity generates a canonical lowercase UUID; explicit `None` denotes legacy-unqualified; malformed/non-canonical values are rejected; the identity is exposed read-only. An Ellipsis default sentinel allows all participating subclass constructors to preserve the distinction between omitted identity and explicit legacy `None`.

Propagated `equipment_incarnation_id` through constructors for Bus, Grid, Generator, SynchronousMachine, Load, Motor, Shunt, Capacitor, Reactor, Solar, Battery, Branch, Cable, Transformer, Switch, Breaker, Disconnector, Fuse, CurrentTransformer, CVT, PT, RTD and Thermocouple. Logical equipment ID, `__eq__` and `__hash__` remain unchanged. Source files were fetched back and inspected for the new constructor parameter and forwarding; the two temperature-sensor constructors were both confirmed to forward the value after a fetchback correction.

B1 source implementation is complete at the constructor boundary. B2 remains responsible for command-owned token allocation and forwarding through all create factories/handlers/services; B3–B7 cover direct construction classification, persistence, SLD binding/schema, active adapter and lifecycle/rollback. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks were run. Engineering acceptance remains pending.

### A3.19 — B2 command-owned equipment incarnation propagation (2026-12-29)

A source-wide command inventory identified the canonical create command families in `model_commands.py`, battery, breaker, capacitor, motor, measurement (CT/CVT), PT, reactor, solar and synchronous-machine modules. `transformer_commands.py` and `create_bus.py` are re-export surfaces; `PlaceBusCommand` is a compatibility Bus-create command. `ui/creation/command_factory.py` creates `CreationCommitIntent`; `core/application/creation.py` resolves the canonical command constructors. Relay is a separate aggregate and is excluded, as are measurement-channel and phase-domain value-object commands.

Implemented command-owned token creation in the immutable `Command` envelope. Every `model.create_*` electrical equipment command (excluding `model.create_relay`) receives a canonical UUID string in its frozen payload at construction; series equipment insertion and PT/CVT shunt-attachment commands also receive one. `command_id` remains independent. The envelope exposes the token and provides an immutable clone operation for forwarding an outer insertion token to nested create commands. `ModelCommandHandlers` retains the token in payload forwarding; the presentation-aware wrapper strips only UI placement fields.

Forwarded the token through concrete service creation APIs and model constructors for Bus, Grid, Generator, Load, Shunt, Capacitor, Line, Transformer, Cable, Switch, Breaker, Disconnector, Fuse, Battery, Motor, CT, CVT, PT, Reactor, Solar and SynchronousMachine. `ModelService` facade uses kwargs for standard create methods and explicitly forwards the Breaker token. `ElectricalInsertionService` reuses the outer command token for both series insertion and PT/CVT shunt attachment, preventing a new incarnation from being minted when the outer immutable command is replayed. Source files fetched back; token injection, service signatures, constructor forwarding and both nested insertion paths were inspected.

B2 command-to-Core-constructor propagation is implemented. B3 remains: preserve incarnation through Line↔Cable replacement and classify direct/bootstrap/import construction. B4 Core DTO/network persistence; B5 SLD binding/reconciliation; B6 schema-v5 active adapter; B7 lifecycle/rollback remain. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks were run. Engineering acceptance remains pending.

### A3.20 — B3 direct construction and replacement classification (2026-12-29)

Implemented the confirmed Line↔Cable replacement identity rule in `BranchModelService`: the replacement candidate receives the original object's `equipment_incarnation_id`, while preserving the canonical branch ID and exact FROM/TO endpoint objects. This conversion is a model-form change, not new equipment. The existing transaction inverse restores the exact old object; replayed replacement uses the same original incarnation. A physically new Line/Cable is still a new creation and receives the create command's token.

Construction classification: ordinary direct construction is trusted new construction and the `ElectricalObject` default creates a UUID; Application command creation explicitly forwards its command-owned token; any legacy import/restore without evidence must explicitly supply `None`. Inspected Application bootstrap composition and found no direct Core equipment construction owner there. Core network deserialization is not a normal constructor path: it uses `object.__new__` followed by DTO restoration and remains B4. The DTO path must explicitly set legacy-unqualified for historical records, rather than trigger default UUID generation. The BranchModelService edit was fetched back and verified.

B3 branch replacement is implemented; legacy import qualification remains coupled to B4 persistence restoration. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks were run. Engineering acceptance remains pending.


### A3.21 — B4 Core equipment-incarnation persistence implemented (2026-12-29)
- `ModelDTO` now has an explicit optional `equipment_incarnation_id` field. Serialization writes the field for both qualified and legacy-unqualified objects; deserialization accepts canonical lowercase UUID strings or explicit null and rejects malformed/noncanonical evidence.
- Historical DTOs without the field map to `None` (legacy-unqualified). No UUID is synthesized during restoration.
- `model_to_dto()` captures the Core-owned identity. Generic state serialization excludes `_equipment_incarnation_id`, keeping the immutable identity out of ordinary state restoration.
- `deserialize_network()` restores the exact DTO identity through the controlled backing-field restoration boundary before validation and Network registration.
- Core serialization schema remains v1: the new DTO field is additive, and historical field absence has explicit semantics. No project-package version change was made.
- Fetchback verification only. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks. B5–B7 remain; engineering acceptance pending.


### A3.22 — B5 SLD binding qualification and update reconciliation (2026-12-29)
- Extended `SLDCoreEquipmentBinding` to carry `qualification`, `equipment_id`, `incarnation_id` and `binding_revision`. Qualified bindings require canonical lowercase UUID incarnation evidence and a non-negative integer binding generation. Legacy-unqualified bindings require null incarnation and generation.
- Backward in-memory v5 typed payloads with only `equipment_id` and `binding_revision` are interpreted as legacy-unqualified; no identity is inferred from logical ID or previous generation.
- SLDService maintains a monotonic per-document binding-generation allocator, seeded from qualified bindings present when a document is bound. New Core-backed projected nodes receive a qualified binding from the transaction-visible Core object.
- Element update reconciliation now fails closed unless the node has a qualified binding matching both the Core logical ID and exact incarnation. Updates to the same incarnation preserve the binding generation; they do not create a new binding lifecycle.
- Delete-incarnation fencing, every insertion/branch path, and active v5 persistence wiring remain for subsequent batches. Fetchback only; no tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks. Engineering acceptance pending.


### A3.23 — B5.2 deletion-result identity fencing (2026-12-29)

**Source implementation:**
- `execute_selection_delete_batch` retains each child `ApplicationResult` with the exact child command ID and type. The aggregate result carries an ordered immutable tuple; Application constructs a command-ID map and rejects missing, duplicate, unexpected or mismatched child records before reconciliation.
- For each typed Core deletion, Application validates `result.value.id` against the child command's logical equipment identity and passes the exact removed object to SLDService. Standalone deletion follows the same authoritative result path.
- `reconcile_element_delete` now requires a qualified typed binding and exact incarnation match before changing the SLD node. Missing/legacy-unqualified bindings are preserved as unresolved without mutation. A qualified mismatch raises within the shared Core+SLD transaction and triggers rollback.
- Qualified nodes retained for engineer-owned presentation are orphaned with `core_binding=None`; the undo snapshot retains the original binding and node/connection state. Standalone Line/Cable deletion no longer invokes equipment reconciliation twice.

**Remaining:** source-level undo/redo and rollback path audit; branch replacement identity continuity (B5.3); active SLD v5 persistence wiring; regression source and authorized execution; engineer-journey acceptance. Source fetch-back only; no tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks. Engineering acceptance remains pending.


### A3.24 — B5.3 Line/Cable branch replacement identity continuity (2026-12-29)

**Source implementation:**
- Application._reconcile_committed_command now passes the replacement Core object (result.value) to SLDService.reconcile_branch_model_replacement. The Core BranchModelService replacement constructor preserves the original equipment_incarnation_id, logical branch ID and exact FROM/TO endpoint objects.
- SLD reconciliation verifies exact Core branch ID and replacement type. If a branch node exists, it requires a unique node and a typed qualified binding that matches the exact replacement Core incarnation; legacy/missing bindings fail closed. The current node kind and each Core-mapped lead kind must match the expected pre-conversion kind.
- For a complete projected branch, exactly two lead connections must map to the branch and touch the branch node; zero leads is accepted for an unconnected/unprojected branch node. Partial/duplicate/foreign presentations are rejected. A missing node with residual branch connections is rejected rather than silently mutated.
- Successful conversion updates only node element_type and lead connection_kind; binding generation, route geometry and endpoint identity remain unchanged. Undo guards exact node/lead object identities and expected semantic/binding state before restoring the previous properties.
- reconcile_core_branch_create and committed Simple Wire replacement now also verify that the authoritative Core object's element type agrees with branch_kind. Their SLD node creation path supplies the authoritative Core object, so the node creation handler creates a qualified binding and allocates a fresh SLD binding generation.

**Remaining:** verify branch conversion undo/redo and all connected/unconnected Line/Cable presentation journeys when authorized; complete active SLD v5 persistence wiring and full regression/engineer acceptance. Source fetch-back only; no tests/imports/compilation/CI/workflows/startup/runtime/GUI/ODA/numerical checks. Engineering acceptance remains pending.


### A3.25 — B6 active SLD v5 persistence dependency audit (2026-12-29)

**Current route confirmed:**
- ProjectWorkspaceAdapter's active serializer/deserializer still calls SLDDocument.to_dict() / from_dict() using schema 4. SLDDocument.to_v5_dict() / from_v5_dict() and typed SLDNode/SLDConnection serializers exist but are not wired into project persistence.
- Current SLDDocument v5 envelope has no required revisions object, despite the frozen no-Draft contract requiring monotonic document_revision, engineering_revision and presentation_revision.
- SLDConnection.to_v5_dict() rejects missing intent and rejects bound intent without typed Core connection binding. Current production creation paths are incomplete: SLDController.add_connection forwards only legacy endpoints/route; branch lead projection AddSLDConnectionCommand calls omit typed intent/references; Simple Wire projection reconciliation directly creates connections without complete typed v5 binding/intent data.
- SLDV4CompatibilityAdapter does not yet produce the approved typed legacy-unqualified node binding when no exact resolver evidence exists. It currently emits core_binding=None plus quarantine. V4 equipment_id must migrate to SLDCoreEquipmentBinding(qualification=legacy_unqualified, equipment_id=..., incarnation_id=None, binding_revision=None); original source payload and quarantine must remain durable.
- validate_canonical_sld and ValidationService.validate_sld_associations are schema-v4/legacy-field oriented. ProjectPersistenceService normalizes and validates presentation data during load before ProjectWorkspaceAdapter deserializes it, so the v4 read/migration path, v5 validation and v5 write path must be coordinated.

**B6 implementation sequence:**
1. Complete the frozen v5 document envelope: required monotonic revisions and durable migration/quarantine provenance; keep project-package schema ownership separate.
2. Propagate explicit typed endpoint references and SLDConnectionIntent through UI-created connections, branch lead projection, Simple Wire projection/reconciliation and reconnection/undo snapshots. Bound intents must carry exact typed Core connection bindings; incomplete/invalid/ready intents remain non-Core.
3. Correct v4→v5 migration: legacy equipment references become typed legacy_unqualified bindings; unresolved endpoint identities remain incomplete with original payload in quarantine; no IDs or Core topology are inferred.
4. Add strict v5 structural validation and Core association validation against exact equipment incarnation and connection endpoints/source revision.
5. Wire ProjectPersistenceService and ProjectWorkspaceAdapter to v5 save/load while retaining deterministic v4 read migration and migration-pending dirty state.
6. Add source regression for v4/v5 round-trip, quarantine preservation, incomplete/ready/bound connections, and save/close/reopen; execute only when authorized.

**Disposition:** no schema bump or active serializer switch in this audit. Premature activation would fail on live connections with missing intent and could lose endpoint identity. Engineering acceptance remains pending.


### A3.26 — B6.1 SLDController typed connection forwarding (2026-12-29)
- Corrected SLDController.add_connection to forward the SLDConnection's typed source_reference, target_reference, intent and core_binding into AddSLDConnectionCommand. Also forwards connection_kind, core_connection_id, presentation_owner and projection_source; legacy endpoint payload, route and layer remain forwarded.
- This prevents typed connection contracts already present on the SLDConnection from being silently dropped at the UI→Application boundary. It does not invent missing typed intent or endpoint references. Branch-lead projection, Simple Wire projection/reconciliation, reconnection/undo and v4 migration remain open B6 dependencies.
- Exact source fetch-back confirmed. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks. Engineering acceptance pending.


### A3.27 — B6.2 Core terminal identity contract conflict (2026-12-29)

A cross-layer identity conflict was found before v5 activation:
- The frozen SLD v5 endpoint union defines core_terminal as document node ID + equipment ID + Core terminal ID + semantic role.
- Core Terminal currently has no independent persisted ID. The canonical Core EndpointReference identifies a terminal by equipment type + equipment ID + terminal_role; TopologyEndpointReference wraps that same identity. The Terminal class itself owns only owner, role and endpoint.
- Therefore, mapping the existing terminal_role into the v5 terminal_id field would fabricate a second identity, and generating a display/numbering string as terminal_id would violate the no-inferred-identity rule.

**Decision required before B6 connection binding implementation:**
- Recommended alignment: define v5 core_terminal reference as node_id + equipment_id + semantic_role (plus optional phase/conductor/terminal_block where the authoring contract requires it), and validate it against the owning Core Terminal's equipment+role identity. Keep terminal designation/numbering as a separate display/engineering label, not identity.
- Alternative is a deliberate Core identity expansion: add durable terminal_id to Terminal, EndpointReference and TopologyEndpointReference, then migrate all Core endpoint/connectivity/persistence APIs. This is a wider Core schema migration.

No terminal IDs were fabricated and no source change was made for this conflict. Await explicit user approval. B6 remains blocked at the endpoint identity contract; project-package and SLD schema versions remain unchanged.

### A3.28 — B6.3 Core terminal identity alignment (2026-12-29)

**Decision:** User approved the recommended alignment. The canonical terminal identity remains owning Core equipment identity + semantic role. No independent persisted Core terminal ID will be added.

**Source changes:**
- Updated the SLD v5 `core_terminal` endpoint union to require `node_id`, `equipment_id` and `semantic_role`. Optional `phase`, `conductor` and `terminal_block` qualifiers may be carried as metadata, but do not replace or extend the authoritative Core identity.
- Removed `terminal_id` from `SLDEndpointReference` fields, strict allowed-field validation, and serialization.
- Removed SLDService's synthetic `terminal_id = equipment_id + ':' + role` from Simple Wire insertion/replacement endpoint projection.

**Boundary rule:** Core `Terminal.owner + Terminal.role` remains authoritative. EndpointReference and TopologyEndpointReference continue to use equipment identity + terminal role. SLD node identity is document-local; terminal designation/numbering is presentation/engineering metadata only. Core association validation must resolve the referenced equipment and verify that the semantic role exists on its actual Core terminal contract; it must not infer identity from display labels.

Exact source fetch-back confirmed `core/application/sld_presentation_types.py` and `core/application/services/sld_service.py`. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks. B6 remains open; active v5 persistence is not enabled.

### A3.29 — B6.4 typed v5 Core association validation (2026-12-29)

- Added a dedicated schema-v5 branch in `ValidationService.validate_sld_associations`; schema-v4 behavior remains the existing path.
- Qualified SLD node bindings are resolved through Network by equipment ID and fenced by exact `equipment_incarnation_id`. Legacy-unqualified bindings remain unresolved; no identity is inferred or upgraded.
- Typed `core_terminal` endpoints are checked against the referenced SLD node, its qualified equipment binding, and the exact Core equipment object. The validator requires exactly one actual Core Terminal whose owner is that equipment and whose role equals `semantic_role`.
- Connection endpoint references are parsed through the strict typed reference contract, checked against source/target node IDs, and for `bound` intents compared against the typed Core connection binding's source/target endpoint references. Missing bound endpoint/binding data and unbound intents carrying an active Core binding are rejected.
- This does not activate schema-v5 persistence. Remaining work: verify the bound Core connectivity record itself (identity, endpoint pair and source revision), validate authoring/non-Core domain endpoint contracts, complete strict v5 structural validation and revision/provenance envelope, then finish v4 migration and active persistence wiring. Source fetch-back only; no tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks. Acceptance remains pending.

### A3.30 — B6.5 bound Core connectivity record verification (2026-12-29)

- Extended the schema-v5 association validator to resolve each bound Core connection through `network.connectivity.get(binding.connection_id)`, verify the returned canonical connection ID and record discriminator, and compare the ordered Core endpoint pair with the typed SLD source/target endpoint identities.
- `binding.source_revision` is rejected when it is ahead of `network.topology_revision`. Current Core record identity and endpoint incidence are checked directly; SLD route geometry is not used as topology evidence.
- **Provenance limitation:** Core `ConnectivityStore`/`SimpleWireConnection` currently persists no per-record creation revision. Consequently the validator cannot prove that a record with a reused connection ID is the same historical record that existed at `source_revision`. Current validation range-checks the source revision and checks the live record/endpoints; it does not claim exact historical record-incarnation proof. To close this, either make connection-ID non-reuse a formal invariant or add a durable per-record creation/incarnation token in Core and persistence. Do not infer one.
- Source fetch-back only. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks. Active v5 persistence remains disabled pending the remaining B6 dependencies.

### A3.31 — B6.6 authoring and Bus endpoint validation; non-Core domain boundary (2026-12-29)

- Added validation for `authoring_terminal` references against the SLD node's `SLDEquipmentAuthoring.terminal_interfaces`. The node must not already carry a Core equipment binding; exactly one interface must match the semantic role and any supplied phase/conductor/terminal-block qualifiers.
- Added `bus_attachment` validation through Core `EndpointCompatibility.validate_reference` and the authoritative Network Bus attachment contract.
- The Core-only validator now fails closed for `control_pin`, `measurement_channel`, `instrumentation_endpoint`, `protection_endpoint` and `iec61850_endpoint` with a specific missing-domain-validator diagnostic. These are not Core terminals and must be resolved by their owning Control, Measurement, Instrumentation, Protection or IEC 61850 aggregate. No synthetic Core mapping is permitted.
- Source fetch-back only. Remaining: wire domain-specific validators into the Application validation context; complete strict v5 structural/envelope/revision/provenance validation; deterministic v4→v5 migration; propagate typed intents through every production path; activate v5 persistence only after all dependencies close. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks. Acceptance pending.


### A3.20 — Explicit legacy SLD equipment recommission — 2026-12-29

Implemented the Application command/service/controller path for explicit legacy-unqualified SLD equipment recommission. The command captures the reviewed legacy binding, same logical equipment ID, expected Core incarnation UUID, engineer confirmation and reason. SLDService resolves the current object through ApplicationContext Network identity and rejects stale incarnation, ID mismatch, invalid UUID or equipment-type mismatch. Only then does it allocate a binding generation, persist an audit record, and register a guarded transaction inverse. Undo restores the exact legacy state only if no intervening node change occurred; the allocator remains monotonic. The controller API requires the caller to show the target incarnation UUID before confirmation. A visible Inspector confirmation flow remains unimplemented and is explicitly not claimed complete. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks run.

The binding-generation high-water mark is persisted in SLD document metadata and restored when the service binds a document; undo does not decrement it, preventing reuse after save/reload and redo.
