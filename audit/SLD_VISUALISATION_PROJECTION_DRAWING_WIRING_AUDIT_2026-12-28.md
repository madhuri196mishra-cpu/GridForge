# SLD Visualisation, Projection, Drawing and Wire Audit — 2026-12-28

## Scope

Source-only review on branch `balance/engineering-workbench-continuation-2026-12-25`.

This audit is restricted to:
- visualisation and rendering;
- SLD projection and scene reconciliation;
- equipment drawing, placement and route geometry;
- electrical terminal snapping, wire preview, routing and connection rendering.

Reports, notifications, dialogs, menus and unrelated usability surfaces are out of scope.

No production code was changed. No tests, imports, compilation, startup, runtime or GUI checks were performed.

## Architecture and existing strengths observed

1. `ui/canvas/sld_canvas_projection.py` produces immutable renderer-neutral SLD snapshots from the SLD presentation model and injected read models. It keeps rendering separate from Core mutation.
2. `ui/canvas/sld_canvas_render_system.py` owns scene realization and incremental reconciliation. It resolves committed connection endpoints from canonical endpoint descriptors rather than symbol centres.
3. `ui/canvas/sld_graphics_item_factory.py` is the graphics construction boundary; it consumes projected presentation/read-model input rather than querying Application/Core state.
4. `ui/canvas/mouse_event_adapter.py` converts viewport input into scene coordinates and converts the endpoint snap radius from DIPs through the inverse view transform. It enumerates overlapping hits, rejects ambiguous terminal hits, and resolves wire identity from routed-segment distance.
5. `ui/tools/wire_tool.py` resolves explicit terminal and Bus hits to canonical endpoint identity, rejects ambiguous or unsupported hits, disables grid snapping for electrical endpoints, and performs Application draft preflight before connection commit.
6. `ui/tools/orthogonal_routing_tool.py` computes obstacle-aware route geometry against the same target snap that is passed to the shared WireTool commit path.
7. Draft connection reconciliation explicitly resolves endpoint geometry before signature comparison and removes stale draft wires when realization fails.

These are important foundations to preserve.

## Confirmed findings

### VIS-WIRE-01 — Committed wire can remain visibly stale after a route-realization failure

**Source:** `ui/canvas/sld_canvas_render_system.py`, committed-connection reconciliation around the automatic route calculation and item creation (approximately lines 1380–1515).

The renderer retains `previous_item` when a committed connection already has a realized graphics item. If automatic route calculation or subsequent graphics realization raises before a replacement item is created, the exception path records a connection failure but does not remove the prior item. The old wire can therefore remain on the scene with obsolete endpoint or obstacle geometry while the latest projection has failed.

The draft-connection path later in the same renderer explicitly removes a previous realization when endpoint resolution or recreation fails; the committed path should have an equivalent stale-geometry policy.

**Required correction:** on committed connection realization failure, remove/unregister the previous route or replace it with an explicit non-connective diagnostic presentation. Never leave an old route looking current after its projected geometry is invalid. Keep the canonical connection and endpoint identities untouched.

**Priority:** Critical for visual/topological trust.

### VIS-WIRE-02 — Simple Wire hit envelope changes apparent screen size with zoom

**Source:** `ui/sld/items/sld_connection_item.py`, `INTERACTION_WIDTH = 10.0`, `shape()` and `boundingRect()`; compare `ui/canvas/mouse_event_adapter.py` endpoint radius conversion.

Simple Wire interaction geometry is stroked at a fixed 10-scene-unit width. By contrast, terminal acquisition radius is defined in device-independent viewport pixels and converted to scene units through the inverse viewport transform. Consequently, wire hit width grows and shrinks on screen with zoom while endpoint hit radius remains approximately screen-constant.

This creates inconsistent wire-vs-terminal acquisition behaviour at different zoom levels and can make thin wires difficult to select at low zoom or excessively easy to hit at high zoom.

**Required correction:** define one explicit viewport-space interaction tolerance for wire-segment acquisition and apply it consistently through the active view transform; keep visible wire stroke width independent from its hit envelope.

**Priority:** High.

### VIS-DRAW-01 — Annotation collision handling can suppress labels entirely

**Source:** `ui/canvas/sld_canvas_render_system.py`, `_reflow_annotation_layout()` (approximately lines 1780–1845).

The reflow routine tries a finite sequence of scales (1.0 down to 0.6). If every candidate still intersects an already-occupied annotation, it restores scale 1.0 and hides the item. This prevents overlap, but it can make authored or data-derived labels disappear without a visible overflow indicator, alternate placement, leader, or discoverable expansion.

**Required correction:** preserve a deterministic visible representation for high-priority engineering annotations. Use collision-aware alternate quadrants/offsets or leader placement, and explicitly indicate when lower-priority labels are suppressed. Do not silently lose critical tags, ratings, terminal designations or diagnostic values.

**Priority:** High for drawing legibility and engineering review.

### VIS-DRAW-02 — Route-edit bend removal uses a fixed scene-space proximity threshold

**Source:** `ui/sld/items/sld_connection_item.py`, `contextMenuEvent()` (approximately lines 430 onward).

The context-menu route editor decides whether a bend is close enough to offer “Remove bend” using a fixed 14.0 scene-unit distance. Unlike endpoint snapping, this threshold is not converted from a viewport/DIP tolerance. Its apparent reach therefore changes with zoom.

**Required correction:** base bend targeting on a viewport-space tolerance converted through the current view transform, and apply the same rule to bend insertion/removal hit feedback.

**Priority:** Medium.

## Next source-review sequence

1. Trace symbol definition → symbol instance → equipment graphics factory → terminal anchor transform for every supported equipment family, including rotation and mirroring.
2. Trace the complete committed and draft scene reconciliation lifecycle: create, update, move, reconnect, delete, undo/redo, reopen, projection failure and recovery.
3. Review placement preview versus committed placement geometry and identity; ensure preview and commit resolve the same terminal and insertion geometry.
4. Review wire preview geometry versus committed route geometry, obstacle extraction, route stability, route editing and endpoint reconnection from either end.
5. Review bus attachment projection, terminal markers, CT/PT/CVT terminal geometry, phase-domain overlays and earth/neutral return drawing.
6. Review canvas coordinate transforms, zoom-independent interaction geometry, viewport fitting, symbol scale, line weights, label density and drawing-space composition.

## Validation status

Static source inspection only. The findings above are source-level conclusions, not GUI acceptance results. No runtime or visual verification is claimed.


## Pass 2 — equipment projection, symbol transforms and placement

### Confirmed positive contracts to preserve

1. **Canonical equipment terminal anchors:** `EquipmentFactory` reconciles the equipment creation terminal contract against the selected `SymbolDefinition`, and constructs local terminal positions from that definition. `EquipmentItem` creates terminal markers from the equipment's canonical terminal objects and maps them through the same graphics transform as the symbol. This is the correct separation: local symbol geometry is presentation data; terminal role/identity remains canonical.
2. **Preview transform parity foundation:** `SymbolPreviewItem` and committed `EquipmentItem` both apply mirror transforms, scale and rotation to the parent symbol item. Draft snap points and terminal markers use `mapToScene()`, so their coordinates follow the displayed preview transform rather than a separately calculated approximation.
3. **Bus attachment geometry:** `SLDBusPresentationDefinition` is renderer-neutral and supplies deterministic attachment positions. Draft preview markers and snap points use the same definition; committed `BusItem` exposes canonical attachment IDs and maps local attachment positions to scene coordinates.
4. **Selection transforms:** `prepare_selected_symbol_transforms()` validates the full selection and constructs renderer-neutral presentation payloads before mutation. This is a sound preflight boundary; retain all-or-nothing selection behaviour.
5. **Projection degradation:** `SLDCanvasProjection._project_node()` isolates a malformed presentation or unavailable/mismatched Application read model to the affected node rather than aborting the whole snapshot. The renderer has explicit degraded presentation handling. Preserve this isolation while ensuring stale geometry is never mistaken for a current valid projection.

### VIS-DRAW-03 — Preview/committed transform parity is not yet proven end-to-end

**Sources:** `ui/tools/model_placement_tool.py`, `ui/canvas/draft_presentation_factory.py`, `ui/canvas/symbol_preview_item.py`, `ui/canvas/sld_graphics_item_factory.py`, `ui/items/equipment_item.py`, and `ui/items/bus_item.py`.

The preview path is built from `CreationDraft.orientation` plus `CreationDraft.preview_state`; committed rendering is built from the persisted `SymbolBase` instance and, for Bus, a presentation definition sourced from node properties. The symbol items share a transform strategy, but the complete mapping from draft orientation/preview state to the persisted SymbolBase and Bus presentation payload is not established by the inspected call sites alone.

This is a required parity verification, not a confirmed defect. A mismatch would cause an engineer to place equipment or acquire a terminal against geometry that moves when the draft is committed.

**Required verification/correction:** define one canonical renderer-neutral presentation transform payload for preview and committed projection. Verify identical origin, local anchor coordinates, mirror axes, scale, rotation, bus span/orientation and attachment positions before and after commit. Compare preview and committed endpoint scene coordinates, not screenshots alone.

**Priority:** Critical acceptance gate for placement and connection correctness.

### VIS-DRAW-04 — Symbol primitive bounds and actual painted extents need catalogue-wide reconciliation

**Sources:** `ui/items/equipment_item.py` and `ui/canvas/symbol_preview_item.py`.

The committed and preview symbol items use the catalogue definition's width/height as their item bounds while painting each primitive from its own coordinates. The inspected code validates primitive fields and positive dimensions but does not, in these item classes, establish that every line endpoint, rectangle, circle and text rectangle lies within the declared symbol bounds (including stroke expansion).

This is not proof that current catalogue entries are out of bounds. It identifies a missing acceptance check at the renderer/catalogue boundary: undersized bounds can clip drawing, distort selection/hit geometry, and cause placement/overlap calculations to disagree with visible ink.

**Required verification/correction:** validate the union of primitive paint bounds against the declared symbol bounds for every catalogue symbol, including pen-width expansion and text bounds. Either correct catalogue dimensions/coordinates or derive a safe canonical local bound. Use the same bound for preview, committed drawing, selection and collision calculations.

**Priority:** High.

### VIS-DRAW-05 — Bus preview and committed attachment geometry need explicit parity acceptance

**Sources:** `ui/canvas/symbol_preview_item.py`, `ui/sld/bus_presentation.py`, `ui/canvas/sld_graphics_item_factory.py`, and `ui/items/bus_item.py`.

Both paths derive attachment IDs as `attachment-N` and map local attachment coordinates into scene coordinates. The draft path obtains its bus definition from draft presentation state; committed rendering obtains the definition from projected node properties and applies the persisted symbol-instance transform. The implementation has a strong shared geometry foundation, but the mapping between the two input payloads and the independent orientation/rotation fields must be verified for rotated and mirrored buses.

**Required verification:** for each attachment ID, compare preview and committed scene coordinates at default, rotated, mirrored, scaled and non-default span/count configurations. Confirm bus endpoint geometry, attachment count, hit markers, snap registry entries and wire endpoints all agree.

**Priority:** Critical acceptance gate for Bus feeder placement.

## Updated implementation order

1. Establish a shared preview/commit transform and geometry contract; verify equipment and Bus endpoint parity.
2. Correct committed-wire stale-realization handling (VIS-WIRE-01).
3. Make wire and bend interaction tolerances viewport-stable (VIS-WIRE-02 and VIS-DRAW-02).
4. Validate symbol catalogue primitive extents against declared bounds (VIS-DRAW-04).
5. Replace silent critical-label suppression with deterministic alternate placement/overflow behaviour (VIS-DRAW-01).
6. Continue through CT/PT/CVT, Bus–Breaker–Bus and multi-feeder drawing journeys, including endpoint reconnection and save/reopen projection recovery.

No new production-code defect is asserted for transform parity, Bus parity or primitive bounds until the catalogue and command serialization paths are traced completely.

## Pass 3 — Electrical insertion, CT/PT/CVT drawing and endpoint reconnection

### Confirmed positive contracts to preserve

1. **Application-owned CT insertion preview resolution:** `ui/tools/electrical_insertion_tool.py` calls `Application.resolve_electrical_insertion_preview(connection_id, equipment_type)` for both hover preview and release-time command construction. `core/application/application.py` delegates to `ElectricalInsertionService.resolve_preview()`. The UI receives detached terminal-role values; it does not calculate CT polarity itself. This is the shared preview/commit mapping authority needed to prevent the former class of CT polarity discrepancy.
2. **CT polarity orientation is explicit:** `ElectricalInsertionService._resolve_ct_insertion_terminal_mapping()` applies ordered endpoint-aware P1/P2 mapping and rejects equal-polarity CT-to-CT boundaries with `INSERTION_CT_PRIMARY_ORIENTATION_CONFLICT`. The source-level four-case mapping is documented in `audit/SLD_CT_PRIMARY_ORIENTATION_MATRIX.md`.
3. **Insertion preview uses actual terminal anchors:** `ElectricalInsertionTool._show_preview()` obtains the Application-resolved terminal mapping, rotates the symbol's terminal anchors, and splits the displayed polyline at the selected segment. The two preview leads terminate at the equipment's input/output anchors, not at the symbol centre.
4. **Release re-resolves the insertion target:** `on_mouse_release()` independently resolves the current committed wire segment; the prior hover target is not accepted as authority for topology mutation. It carries the current connection ID, segment index, route geometry, insertion position, orientation and terminal anchors into the immutable Application command.
5. **PT/CVT shunt authoring is explicit and distinct from series insertion:** the tool captures two distinct canonical primary endpoints, requires an explicit primary arrangement and conductor roles, and commits `AttachVoltageInstrumentShuntCommand`. The preview draws separate leads from the symbol's primary anchors to the selected endpoints. It does not split the feeder or silently infer neutral/earth.
6. **SLD endpoint reconnection has a transactional presentation companion:** `SLDService.reconcile_simple_wire_endpoint_reconnection()` updates only the selected source or target endpoint and records an inverse. The opposite endpoint object, route geometry, route ownership, layer and Core binding remain unchanged. Missing or duplicate SLD companions fail closed so the Core reconnect can roll back rather than leave a stale SLD document.
7. **Source/target reconnect selection is explicit:** `SelectTool` has separate source/target endpoint choices and context freshness checks. The Application/Core reconnect and SLD reconciliation paths retain the unchanged endpoint and route.

### Remaining gaps and acceptance boundaries

1. **VIS-DRAW-06 — Insertion preview/commit geometry parity remains only partially established**
   - Sources: `ui/tools/electrical_insertion_tool.py`, `core/application/application.py`, `core/application/services/electrical_insertion_service.py`, `core/application/services/sld_service.py`.
   - The preview and command use the same Application-resolved CT terminal mapping, and preview splits the selected route at the selected segment. However, this source pass has not yet established that every persisted insertion presentation, transformed terminal anchor, replacement route endpoint and rendered committed connection is coordinate-identical to the transient preview for all symbol rotations/mirroring/scales and route segment orientations.
   - Required acceptance: compare preview and committed coordinates for both inserted terminal anchors and both replacement-wire polylines, including reversed route direction, every segment index, 0/90/180/270-degree orientation, mirrored/scaled symbols and non-default symbol definitions. Confirm the same endpoint identities and route ownership survive commit, undo/redo and reopen.
   - Priority: Critical for electrical insertion drawing trust.

2. **VIS-WIRE-03 — Reconnection source evidence is stronger than the complete interaction acceptance**
   - Sources: `ui/tools/select_tool.py`, `core/application/services/sld_service.py`, and the Core/Application reconnect command path.
   - Source and target are separate reconnect choices; SLD reconciliation preserves the opposite endpoint and route and records an inverse. This pass did not yet trace every pointer-hit adapter and command preflight branch for both directions, nor confirm that the route remains visually attached after projection refresh and save/reopen.
   - Required acceptance: trace exact terminal/Bus hit identity through source-end and target-end reconnect; verify invalid/ambiguous endpoint rejection, same-equipment/domain constraints, stale project/document rejection, Core and SLD rollback, unchanged opposite endpoint, unchanged route points/ownership, undo/redo and save/reopen.
   - Priority: High.

3. **VIS-DRAW-07 — PT/CVT primary shunt preview still requires full projected-geometry parity acceptance**
   - Sources: `ui/tools/electrical_insertion_tool.py`, `core/application/commands/insertion_commands.py`, and PT/CVT insertion/Application projection paths.
   - The tool explicitly selects primary endpoint identities and conductor roles, and preview uses the symbol's primary terminal anchors. This pass has not established that the committed PT/CVT symbol transform, terminal anchor coordinates, primary conductor arrangement and projected connection geometry are identical to the preview for all supported phase-to-phase and phase-to-neutral arrangements.
   - Phase-to-earth must remain unavailable unless a dedicated explicit earth-domain endpoint and conductor contract exists; do not render a guessed earth/neutral lead.
   - Required acceptance: compare preview and committed terminal/lead coordinates and identities for PT and CVT separately, each supported arrangement, rotation/mirroring/scale, undo/redo and save/reopen.
   - Priority: Critical for PT/CVT drawing trust.

4. **VIS-DRAW-08 — Multi-CT insertion is not yet an accepted end-to-end drawing journey**
   - Sources: `core/application/services/electrical_insertion_service.py`, `core/network/phase_domain_conductor_network.py`, `audit/SLD_CT_PRIMARY_ORIENTATION_MATRIX.md`, and `audit/SLD_ELECTRICAL_CONNECTION_INSERTION_MATRIX_SLD42.md`.
   - Source contains endpoint-aware CT orientation and explicit intermediate-conductor projection. The source-level topology projection distinguishes CT P1/P2 terminal nodes, a CT primary intermediate conductor and each Simple Wire's own intermediate segment/incidences. PT/CVT primary terminals remain independent shunt nodes without implicit continuity.
   - This does not prove complete first/middle/last feeder insertion, deterministic CT lineage/adjacency, visual route continuity, rollback compensation, deletion, undo/redo or persisted projection recovery. Existing register statements that no intermediate-conductor model exists are stale; the correct status is source-present, integration/acceptance-pending.
   - Required acceptance: complete one-, two- and three-CT feeder journeys at first/middle/last positions; verify lineage and ordered P1/P2 incidence, all replacement routes, Bus attachment release/rebind, rollback after each failure boundary, deletion, undo/redo and save/reopen.
   - Priority: Critical.

### Updated drawing and connection implementation order

1. Complete insertion preview-versus-committed coordinate/identity parity for CT, breaker, disconnector and transformer.
2. Complete PT/CVT shunt preview-versus-committed primary geometry for supported arrangements; keep earth unavailable without explicit topology.
3. Complete first/middle/last multi-CT feeder drawing and projection lifecycle, including deterministic lineage and intermediate conductor incidence.
4. Complete both source-end and target-end reconnection through hit testing, Application/Core mutation, SLD reconciliation, undo/redo and reopen.
5. Continue route persistence and projection recovery review, including stale committed-wire realization failure already recorded as VIS-WIRE-01.

### Pass 3 validation status

Static source inspection only. Shared CT preview/commit terminal mapping, explicit CT polarity rules, explicit PT/CVT endpoint/arrangement capture, and transactional source/target SLD endpoint reconciliation are source-present. VIS-DRAW-06, VIS-WIRE-03, VIS-DRAW-07 and VIS-DRAW-08 remain acceptance gaps, not claims of observed runtime defects. No production code changed; no tests, imports, compilation, lint, CI/workflows, startup, runtime, GUI or numerical checks were run.

## Pass 4 — Route persistence, document rehydration and renderer reconstruction

### Confirmed persistence/projection contracts

1. **Core and SLD presentation state are serialized independently.**
   - Source: `core/persistence/network_serializer.py`.
   - Core Network serialization stores equipment models, canonical Simple Wire relationships, junctions, phase-domain conductor nodes and phase-domain conductor connections. It does not take ownership of SLD route bends or Qt graphics.
   - Source: `ui/sld/sld_document.py`, `ui/sld/sld_model.py`.
   - SLD document serialization stores the structural presentation model independently, including node/equipment identities and positions, symbol presentation, connection identity, source/target endpoint descriptors, route state, connection properties, layers and annotation configuration.
   - This split is architecturally correct: Core owns electrical connectivity; SLD owns drawing geometry and route presentation.

2. **Connection endpoint identity and authored route state survive the SLD document serialization contract.**
   - `SLDConnection.to_dict()` serializes both endpoint descriptors and `SLDRoute.to_dict()`; `from_dict()` reconstructs the descriptors and route object. Endpoint node IDs are validated against the connection's source/target node IDs.
   - `SLDRoute` persists routing mode, ownership and interior points. This prevents Qt scene coordinates or graphics-item identity from becoming persistence authority.

3. **Project package load validates and reconstructs both aggregates.**
   - Source: `core/persistence/project_persistence.py`, `main.py`.
   - The package loader migrates and validates canonical project data, reconstructs Core Network through `deserialize_network()`, and normalizes the presentation-document collection. The shell's SLD deserializer calls `SLDDocument.from_dict()` with the symbol-presentation factory; it does not silently materialize a missing persisted symbol presentation.
   - The canonical canvas then projects the restored SLD document and current Application read models.

4. **Projection preserves route and endpoint descriptors without mutating them.**
   - Source: `ui/canvas/sld_canvas_projection.py`.
   - `_project_connection()` passes through connection ID, source/target node IDs, source/target endpoint descriptors and the SLD route into the immutable canvas snapshot. Connection properties and layer state are frozen into projection data.

5. **Renderer uses canonical endpoint anchors and distinguishes authored from automatic routes.**
   - Source: `ui/canvas/sld_canvas_render_system.py`.
   - The renderer resolves source and target terminal geometry before signature comparison. Engineer-owned orthogonal routes retain authored intermediate bends, with presentation-only elbow points added where transformed endpoint anchors require orthogonal joins. Auto-owned routes are recalculated using current realized obstacles and existing routes as routing costs. Neither route mode changes Core endpoint identity.

### Remaining risks and acceptance boundaries

1. **VIS-WIRE-01 remains open — failed committed-wire realization may leave an obsolete prior graphic visible.**
   - The committed connection reconciliation exception path records `CONNECTION_REALIZATION_FAILED` but does not remove `previous_item` in that catch branch. The prior route may therefore remain on screen after the latest snapshot cannot be realized. This is the same previously recorded finding, now reconfirmed against the persistence/reconstruction path; it is not a new issue.
   - Required correction remains: remove/unregister the stale prior realization or replace it with an unmistakably non-connective diagnostic presentation. Never display an old route as if it represented the current committed connection.

2. **VIS-WIRE-04 — Reopen acceptance must distinguish authored bends from automatic route regeneration.**
   - The persistence contract correctly stores both routing mode and ownership. However, automatic route geometry is intentionally recalculated from the reopened scene's obstacle geometry, while engineer-owned orthogonal bends are retained. A screenshot-only equality check would therefore be invalid for auto routes and insufficient for authored routes.
   - Required acceptance: for engineer-owned routes, compare persisted bend coordinates, route ownership, endpoint descriptors and final realized endpoint joins before save and after reopen. For auto routes, compare electrical endpoint identities and routing validity/clearance/continuity, not exact bend-coordinate equality. Verify the renderer never converts auto-generated bends into engineer-owned authored state during reconstruction.
   - Priority: High.

3. **VIS-WIRE-05 — Full route-edit lifecycle is not yet source-accepted end-to-end.**
   - This pass confirms route state is serializable and the renderer consumes it, but does not complete the trace of every route-edit gesture through the Application command, document dirty state, inverse journal, project save, reopen and renderer refresh.
   - Required acceptance: edit, insert and remove bends; undo/redo each operation; save and reopen; verify route mode/ownership, bend order, endpoint identities, layer membership and final rendered geometry. Confirm failed/stale edits leave both model and visible route unchanged.
   - Priority: High.

### Pass 4 validation status

Static source inspection only. The separate Core/SLD persistence boundary, endpoint-and-route serialization, project document rehydration, immutable projection transfer and authored-versus-automatic rendering behavior are source-present. VIS-WIRE-04 and VIS-WIRE-05 remain acceptance gaps. VIS-WIRE-01 is reconfirmed and remains open. No production code changed; no tests, imports, compilation, lint, CI/workflows, startup, runtime, GUI or numerical checks were run.


## 2026-12-28 — VIS-DRAW-04 canonical symbol bounds correction

The built-in catalogue uses a 56×40 declared logical frame while line primitives can reach x=±28. The visible pen therefore extends outside the frame, and EquipmentItem's larger line-selection stroker extends farther. Before this correction, SymbolPreviewItem.boundingRect used only the declared frame, EquipmentItem.boundingRect used its hit-path bounds, and PaletteSymbolAdapter scaled only against width/height. Those three consumers could clip or disagree about the same symbol's outer extent.

Added SymbolDefinition.local_bounds as a renderer-neutral union of the declared frame, primitive geometry, paint pen expansion, committed line-hit stroker envelope and antialias allowance. EquipmentItem and SymbolPreviewItem now return that same local rectangle; PaletteSymbolAdapter scales and centers against it. EquipmentItem.shape() remains the precise existing hit path. No symbol primitive coordinates, terminal anchors, catalogue identities, Core equipment or electrical endpoints were changed.

Status: source implementation and fetch-back only. Catalogue-wide visual/clipping acceptance, high-DPI palette checks, collision spacing and text glyph review remain open. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks were run.
