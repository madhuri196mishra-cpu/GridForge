# SH-11 — 57-image reference-to-screen family matrix

**Status:** corrected six-family reference inventory; exact per-screen GridForge comparison and rendered acceptance remain incomplete.

## Archive identity and handling

- Source: Library file `57-images.zip`.
- Archive entries: 57.
- Unique image payloads: 54 (SHA-256 deduplication).
- Duplicate pairs by archive ordinal: 29/30, 35/36, 51/52.
- Canonical unique ordinals use the first occurrence in each exact-duplicate pair: 29, 35 and 51. Alias ordinals 30, 36 and 52 are retained only as archive traceability references and are not counted as additional screens.

### Exact-duplicate alias disposition

| Canonical image | Duplicate archive ordinal | Unique family assignment | Treatment |
|---:|---:|---|---|
| 29 | 30 | Project / reports (short-circuit report) | 30 is an alias of 29; do not classify it independently as a library/catalogue screen. |
| 35 | 36 | Protection coordination / TCC | Full-resolution inspection confirms a protection-study authoring screen with breaker short-circuit/overload settings, a feeder context and a time-current coordination plot. 36 is the exact duplicate alias; count one Protection reference. |
| 51 | 52 | Short-circuit study / device-duty output | Full-resolution inspection confirms a faulted one-line with calculated duties and an automatic device-duty report. 52 is the exact duplicate alias; count one short-circuit result reference. |
- Review method: five contact sheets, with all 54 unique images visually inspected at contact-sheet scale.
- Archive filenames are opaque generated names; ordinal numbers below refer to the archive's stable sorted extraction order for this review, not original `chart-N` names.
- Contact-sheet scale is sufficient to classify broad screen families, but not to verify small labels, detailed control states, typography, or exact interaction behavior.

## Corrected reference families (54 unique payloads)

| Family | Unique image ordinals | Visual evidence represented | GridForge source surface to compare | Current source inventory | Status |
|---|---|---|---|---|---|
| Electrical SLD / network modelling | 4, 6, 8, 13, 18, 19, 26, 34, 37, 46, 53, 55 | SLD application screens, substation one-lines, equipment hierarchy, mobile/compact feeder views and Inspector properties | `ui/editors/sld/sld_editor.py`, `ui/canvas/graphics_view.py`, `ui/editors/common/tool_shelf.py`, `ui/panels/default_panels.py`, `ui/main_window.py` | Four-region SLD editor, canonical ToolShelf, Project/Equipment Explorer tabs, Properties Inspector and Messages/diagnostics are present in source; detailed GUI comparison not performed | INDIVIDUAL REFERENCE MAPPING STARTED; GUI COMPARISON OPEN |
| Protection settings / logic / TCC / coordination | 3, 5, 12, 15, 16, 17, 25, 28, 35, 38, 42, 43, 47, 50, 54 | Relay settings, protection logic, breaker settings, time-current curves, selectivity and coordination workflows; some include contextual SLDs | `ui/protection/protection_workspace.py`, `ui/protection/protection_engineering_panels.py` | Protection workspace, Function Catalogue, TCC and Coordination panels inventoried and spacing-tokenized | NOT COMPARED SCREEN-BY-SCREEN |
| Control / ladder / function-block logic | 1, 11, 14, 33, 44, 49, 57 | Ladder rungs, function-block diagrams, variables, grouped logic and automation authoring | `ui/control/control_workspace.py`, `ui/control/control_toolbar.py` and Control canvas/panel composition | Control workspace and FBD source surface exist; exact parity of reference-specific variables/code panes and grouped logic remains open | NOT COMPARED SCREEN-BY-SCREEN |
| Studies / transient / short-circuit / reports | 7, 20, 22, 23, 27, 29, 31, 45, 48, 51, 56 | Transient stability, fault location, short-circuit duty/sequence reports, result dashboards and analytical plots; some are hybrid with SLD or Protection | `ui/workspace/engineering_workspace_tabs.py`, `ui/panels/transient_result_view.py`, `ui/panels/study_cases_panel.py`, report document/export projections | Results/transient layouts and report sources inventoried; shared spacing and chart-height tokens present | NOT COMPARED SCREEN-BY-SCREEN |
| Project / library / administration | 10, 21, 39 | Equipment catalogue selection, project lifecycle administration and user/role management | `ui/editors/library/library_editor.py`, `ui/editors/library/library_workspace_view.py`, project lifecycle surfaces and administration | Library catalogue exists; dedicated project registry and user/role administration parity remain unestablished | SOURCE GAP / NOT COMPARED SCREEN-BY-SCREEN |
| Electrical CAD / panel / wiring | 2, 24, 32, 40 | Electrical wiring schematics, symbol libraries, 3D cabinet/panel design and embedded drawings | Electrical CAD and Panel Design workbench source surfaces; current SLD remains a separate drawing projection | No complete dedicated Electrical CAD or 3D cabinet/panel workbench is established by the reviewed source inventory | SOURCE GAP / NOT COMPARED SCREEN-BY-SCREEN |


## SLD family — individual reference-to-surface mapping (source inventory, 2026-12-24)

The earlier family assignment was too broad. The following 10 archive ordinals were individually reopened at full resolution. Only ordinals 4, 6, 8, 13 and 46 are direct SLD application-screen candidates; 26 is an electrical network diagram without an application shell, 24 is a 3D cabinet/panel design with embedded electrical drawings, and 38/44/49 belong to specialist Protection/Control logic editors. Ordinals are the stable sorted extraction order documented above, not chart-N filenames.

| Ordinal | Observed reference content | GridForge surface to compare | Source evidence / current observation | Disposition |
|---:|---|---|---|---|
| 4 | Electrical one-line drawing with a project/navigation pane and analytical inset | Explorer + SLD canvas + contextual results | SLDEditor composes Explorer, Canvas and Inspector; Studies/Results is a separate workspace surface | HYBRID REFERENCE; exact screen correspondence unverified |
| 6 | Dense multi-section network topology with buses, sources and equipment labels | SLD canvas + Explorer + Inspector | SLDEditor; ProjectPanelWidget; PropertiesPanelWidget | SLD MATCH CANDIDATE |
| 8 | Network one-line diagram with dense toolbars and symbol rails | Tool Shelf + SLD canvas + contextual toolbar | ToolShelf; GraphicsView contextual strip; SLDEditor header | SLD MATCH CANDIDATE |
| 13 | Grid-based network schematic with measurement callouts and a top command ribbon | SLD canvas + engineering annotations + Inspector | GraphicsView/SLD projection and PropertiesPanelWidget | SLD MATCH CANDIDATE; ribbon is not assumed equivalent to GridForge shell navigation |
| 24 | 3D electrical cabinet/panel design environment with embedded electrical drawings and equipment panes | 3D/panel-design specialist surface; embedded drawing only as contextual SLD content | No direct 3D cabinet workbench is evidenced by the reviewed SLD source surfaces | RECLASSIFIED; NOT A DIRECT SLD SCREEN |
| 26 | Dense annotated electrical network one-line with operating values and a highlighted network region; no application shell or visible tool palette | SLD canvas and engineering annotation projection | GraphicsView / SLD semantic projection | ELECTRICAL CONTENT REFERENCE ONLY; no UI-shell comparison can be inferred |
| 38 | Dark Protection Logic engineering editor with function list, logic statements, edit pane and element lookup | Protection Logic authoring surface | Protection workspace / logic authoring source, not SLDEditor | RECLASSIFIED TO PROTECTION LOGIC; NOT SLD |
| 44 | PLC function-block logic diagram with function blocks, signal links and project navigation | Control/automation function-block editor | Control logic authoring surface, not SLDEditor | RECLASSIFIED TO CONTROL LOGIC; NOT SLD |
| 46 | Single equipment/feeder diagram with a right-side engineering property grid | SLD canvas + Properties Inspector | PropertiesPanelWidget provides scrollable engineering parameters and specialized editors | STRONG INSPECTOR MATCH CANDIDATE |
| 49 | PLC/function-block programming canvas with block catalogue, signal connections and I/O endpoints | Control/automation logic editor and function catalogue | Control logic authoring surface, not Project/Equipment Explorer + SLD | RECLASSIFIED TO CONTROL LOGIC; NOT SLD |

### Explicit exclusions and reassignment from the former SLD family row

- Ordinals 2 and 41 are electrical wiring/CAD environments with symbol/device libraries; they are not PLC ladder or FBD editors. Ordinal 18 is a full SLD/network editor. Ordinals 44 and 49 are Control function-block editors; 35/36 are Protection coordination/TCC, not Control. Ordinal 52 is an exact duplicate of the short-circuit device-duty reference 51.
- Ordinal 22 is a hybrid transmission-network SLD with transient-stability/governor and plot panes, not user administration. Ordinal 31 is a transient-stability result view, not a merge-elements catalogue dialog. Ordinal 29/30 is a short-circuit report. Ordinal 39 is user/role administration. Ordinal 40 is a 3D cabinet/panel design workspace, not an analytical dashboard. Ordinal 50 is Protection coordination/TCC.
- Ordinals 24, 32 and 40 are 3D electrical cabinet/panel environments; ordinal 2 and 41 are electrical wiring/CAD screens. They are related electrical design, but are not treated as direct SLD editor references. Ordinal 20 is a short-circuit fault-location view; ordinal 42 is a standalone protection coordination diagram; ordinal 47 is a Protection TCC workspace; ordinal 51/52 is a short-circuit device-duty report.
- 19 is a mixed 3D/electrical drawing and protection-plot workspace; retain as a hybrid electrical/protection reference, not a direct SLD screen.

### Source-level surface findings (not yet GUI discrepancies)

1. **Tool Shelf initialization defect — corrected from source review:** ui/editors/common/tool_shelf.py::ToolShelf.__init__ now resolves canonical StyleTokens immediately after QWidget initialization, before reading either minimum-width token. The later duplicate assignment in that constructor was removed. Source fetch-back confirms ordering; runtime verification remains deferred.
2. **Explorer search is split across two surfaces:** ProjectPanelWidget builds the project/equipment/document hierarchy tree without a search control; EquipmentPanelWidget separately provides equipment catalogue search and category filtering. Compare whether the intended Explorer experience needs a unified search affordance; do not introduce duplicate search/registry authority without a demonstrated requirement.
3. **Inspector is materially implemented in source:** PropertiesPanelWidget realizes the logical PropertiesPanel, uses a scrollable parameter form, specialized transformer/CT/PT-CVT/phase-domain editors, validation feedback and command-backed Apply/Commit actions. Its visual density, section hierarchy and visible field completeness require actual GUI comparison.
4. **Diagnostics is materially implemented in source:** MessagesPanelWidget has message search, severity/stream/source filters, bounded results, navigation action and feedback. No SLD reference in this family clearly depicts a directly equivalent diagnostic/message panel; visual acceptance therefore needs a separate product screenshot and explicit design criteria.
5. **Four-region composition is present in source:** SLDEditor composes Tool Shelf, Explorer, Canvas and Inspector in a horizontal splitter; Tool Settings and Overlay are nested regions; Messages/Diagnostics is a separate lower region. Source defaults include minimum widths/heights and initial splitter sizes. Their real proportions, clipping and independent resizing cannot be judged from source alone.

### Concrete discrepancy / correction log

| ID | Surface | Finding | Evidence | Impact | Required action | Status |
|---|---|---|---|---|---|---|
| SH11-SLD-SRC-01 | Tool Shelf | StyleTokens local was read before assignment in ToolShelf.__init__ | ui/editors/common/tool_shelf.py: resolve_style_tokens() now runs immediately after QWidget initialization, before either minimum-width token is read | Prevents the unbound-local access during ToolShelf construction | Moved canonical token resolution to the start of __init__; removed the later duplicate assignment; source fetch-back confirms ordering. Runtime verification remains deferred | SOURCE CORRECTED; RUNTIME VERIFICATION DEFERRED |
| SH11-SLD-VIS-01 | Explorer | Project hierarchy tree has no search control; equipment catalogue search is a separate tab/surface | ProjectPanelWidget vs EquipmentPanelWidget in ui/panels/default_panels.py | Search affordance may be fragmented compared with reference 49 | Compare actual Explorer tab composition and intended search scope before any UI change | SOURCE FACT; GUI DISCREPANCY UNCONFIRMED |
| SH11-SLD-VIS-02 | Inspector | Source provides broad, scrollable engineering forms and specialist sub-editors | PropertiesPanelWidget in ui/panels/default_panels.py | Risk of long-form density/section navigation; no verified visual defect yet | Compare actual selected Bus/Transformer/CT/PT-CVT views against refs 24/46 | GUI COMPARISON REQUIRED |
| SH11-SLD-VIS-03 | Diagnostics | Messages panel is searchable/filterable/navigable, but no clearly equivalent SLD reference panel is present | ui/panels/messages_panel.py; SLD family originals | Cannot infer placement/visibility/readability from references alone | Capture actual SLD+Messages screen when GUI acceptance is authorized | GUI COMPARISON REQUIRED |
| SH11-SLD-VIS-04 | Four-region layout | Source defines splitter minima and defaults, but no screenshot proves actual width allocation, clipping or restoration | ui/editors/sld/sld_editor.py | Potential compact-width/working-canvas trade-off remains unknown | Compare real window at target sizes; preserve user splitter geometry | GUI COMPARISON REQUIRED |

Tool Shelf source defect SH11-SLD-SRC-01 has since been corrected and fetch-back verified. This Explorer/Inspector/diagnostics pass found no additional source defect that justifies a speculative UI change. The SLD visual comparison remains incomplete until current GridForge screenshots can be compared with the original images.

## Comparison protocol and boundaries

1. Establish the exact GridForge screen/workspace corresponding to each reference image; do not infer a one-to-one match from broad visual similarity.
2. Compare information hierarchy, region allocation, density, typography, spacing, control affordances, table/chart readability, and diagnostics placement.
3. Record each discrepancy with reference ordinal, actual source path/class, observable difference, engineering impact, proposed presentation-only correction, and acceptance evidence.
4. Do not copy third-party logos, product identity, or proprietary visual branding.
5. Do not change splitter geometry, user-resized dimensions, engineering behavior, data contracts, chart sampling, playback timing, or control routing merely to imitate a reference.
6. Make source corrections only when a concrete discrepancy is tied to an identified GridForge screen.
7. Keep SH-11 PARTIAL until the mapped screen comparisons and authorized GUI acceptance are complete.

## Explicit limitations

- This matrix is a preliminary classification of all unique reference images, not proof that each has been matched to an exact GridForge screen.
- Contact-sheet inspection does not support pixel-level assessment or reading small labels. Open individual originals for detailed comparison as each screen is reviewed.
- No GUI was launched and no screenshots of the current GridForge application were captured.
- No tests, imports, compilation, lint, CI/workflows, startup/runtime or numerical checks were performed.


## Explorer / Equipment Library / Inspector source reconciliation (2026-12-24)

Reviewed current source in `ui/panels/default_panels.py`, `ui/panels/messages_panel.py` and `ui/editors/sld/sld_editor.py` against the mapped reference candidates.

| Surface | Source-level observation | Concrete discrepancy established? | Decision |
|---|---|---|---|
| Project Explorer | Read-only project hierarchy groups network equipment by type, includes project-owned documents and study cases, synchronizes equipment selection with canonical SLD selection, and activates exact document identities through the navigator. It intentionally has no independent text-search control. | No. The absence of a tree filter is a source fact, not evidence that the reference requires one. | Keep separate from catalogue search until the target interaction is confirmed. |
| Equipment Library | Canonical catalogue search filters name, category, equipment type and tool identity; category selector narrows the same catalogue; list activation selects the registered creation tool; drag payload carries only stable equipment type. | No. Search and category filtering already exist on the catalogue surface. | Preserve catalogue ownership and avoid duplicating search/index logic in Project Explorer. |
| Properties Inspector | Scrollable engineering form; specialist transformer, CT secondary/transient, PT/CVT secondary and phase-domain editors; annotation and symbol review sections; validation/commit diagnostics; Apply/Commit, Commit Network and batch edit actions. | No GUI-visible defect can be established from source alone. | Do not restructure fields, invent tabs or hide specialist editors without screenshot evidence and engineer acceptance. |
| Messages / diagnostics | Search, severity/stream/source filters, message list, navigation action, feedback and visible count; separately exposed SLD region. | No directly equivalent reference in the direct SLD image set. | Require an actual GridForge SLD+Messages capture and acceptance criteria before repositioning or restyling. |
| SLD region composition | Four-column body uses Tool Shelf, Explorer, dominant Canvas and Inspector; nested vertical splitters host Tool Settings and Overlay; Messages and Status are separate lower regions. Initial/default sizes are applied through deferred geometry-aware preference logic and user-resized sizes are retained. | No further source defect established in this pass. | Preserve splitter geometry and user preference behavior. Compare actual rendered dimensions only during authorized GUI acceptance. |

**Disposition:** source inventory complete for these five surfaces at the class/composition level. The separate Explorer and Equipment Library search surfaces are intentional architectural boundaries unless the product interaction specification says otherwise. No further code changes made in this pass. SH-11 remains PARTIAL; visual discrepancies and GUI acceptance remain open.


## SH-11 remaining shell/editor layout token reconciliation — 2026-12-24

A further static source pass identified remaining non-zero layout constants on active engineering surfaces and aligned them with the existing StyleTokens resolver without changing their effective dimensions:

- `ui/panels/element_list_panel.py`: Element List panel margins now use the shared small-spacing token.
- `ui/editors/sld/sld_document_tabs.py`: document-tab margins and inter-control spacing now use compact/extra-small spacing tokens.
- `ui/editors/common/editor_host.py`: reusable EditorRegionFrame inset now uses the shared extra-small spacing token; the host's intentional zero-margin stack remains unchanged.
- `ui/canvas/canvas_composition.py`: SLD canvas header inset and spacing now use shared medium/dense spacing tokens; zero-margin canvas root and splitter geometry remain unchanged.
- `ui/styling/style_tokens.py`: added compact (2 px) and dense (5 px) semantic spacing values so existing tab/header dimensions are preserved exactly.

These are source-consistency corrections, not claims of visual match. Shell header spacing and other remaining numeric values were not changed where the composition contract or evidence did not justify a change. The 57-image matrix remains a reference inventory, not a pixel-level screen match. SH-11 remains PARTIAL pending individual reference-to-rendered-screen comparison and authorized GUI acceptance.

Source fetch-back only; no tests, imports, compilation, lint, CI/workflows, startup/runtime, GUI or numerical checks were run.


## SH-11 remaining command chrome and control-density token reconciliation — 2026-12-24

A further source pass aligned additional active UI surfaces with the canonical StyleTokens resolver while preserving their current effective dimensions:

- `ui/plugins/shell_plugin.py`: application-header horizontal/vertical insets and spacing use shared header/extra-small spacing tokens.
- `ui/phase_domain/phase_domain_conductor_panel.py`: conductor-inspector vertical inset uses the shared extra-small spacing token.
- `ui/control/control_tool_palette.py`: Control tool buttons use the existing semantic control-height token.
- `ui/plugins/toolbar_plugin.py`: toolbar minimum/maximum heights use new semantic 34 px/42 px tokens.
- `ui/dialogs/command_palette.py`: Command Palette and Getting Started minimum widths use separate semantic 620 px/680 px tokens.
- `ui/styling/style_tokens.py`: added toolbar min/max height and the two dialog minimum-width tokens; existing dimensions remain unchanged.

This completes the identified source-level token migration for these surfaces. It does not prove responsive behavior or visual equivalence. The 57-image archive remains a reference inventory; the three exact duplicate pairs remain excluded from unique-screen counts. SH-11 remains PARTIAL pending actual GridForge screenshot capture, individual reference-to-screen comparison and authorized GUI acceptance.

Source fetch-back only; no tests, imports, compilation, lint, CI/workflows, startup/runtime, GUI or numerical checks were run.


## Control reference-to-source reconciliation — source-only pass (2026-12-25)

The Control family is mapped to the current Control presentation implementation, not to an assumed screenshot match. The archive ordinals in the family row above include ladder, function-block, logic-network and execution/monitoring references; individual originals must be opened at full resolution before claiming label-level or pixel-level correspondence.

| Reference group | Observed content at inventory level | GridForge source surface | Source disposition |
|---|---|---|---|
| Ladder/logic authoring (2, 18, 35) | Ladder rungs and logic-network canvas | `ui/control/control_workspace.py`, ControlCanvas and Control tool palette | Source composition exists; no rendered equivalence claimed |
| Function-block authoring (32, 52) | Function-block / connected logic authoring | Control workspace, canonical Control tool definitions and editor-scoped action routing | Source ownership is present; exact reference-to-tool correspondence remains to be established from full-resolution originals |
| Control editor/monitoring (1, 11, 14, 15, 20, 42, 47, 54) | Control diagrams, settings/monitoring and mixed engineering views | `ui/control/control_workspace.py`, `control_toolbar.py`, `control_tool_palette.py`, `control_inspector.py`, `control_surface_host.py`, `ui/panels/transient_result_view.py` where execution results are represented | Source inventory mapped; mixed/hybrid references must not be treated as one Control screen without screen identity evidence |

### Control source findings and corrections

- The Control workspace already composes its canvas, Explorer, Inspector, status, cycle-time and scheduler inputs, read-only execution report, structured diagnostic list and diagnostic navigation action.
- The Control toolbar, tool palette, Inspector/canvas bounds, scheduler/navigation row spacing and toolbar dimensions already use the canonical StyleTokens / StyleManager presentation authority.
- Four remaining local dimensions were found in `ui/control/control_workspace.py`: cycle-time input max width 120 px, scheduler-period input max width 100 px, execution-report max height 190 px and diagnostic-list max height 110 px. Added semantic tokens with those exact defaults and migrated the four consumers. This is presentation-only; no scheduler interval, execution timing, diagnostic ordering, focus order, data, command or ownership behavior changed.
- Intentional zero-margin composition roots and the Control workspace's existing splitter geometry remain unchanged. No new style/token authority was introduced.

**Disposition:** Control source-level dimension reconciliation for these four identified values is complete and fetch-back verified. The source inventory does not establish visual equivalence, clipping behavior or responsive behavior. Individual full-resolution reference comparison and GUI acceptance remain deferred under the source-only restriction. SH-11 remains PARTIAL.


## Protection, Studies and Reports — source-to-reference reconciliation (2026-12-25)

This pass compares each reference family with the current source composition. It does not claim rendered equivalence. The archive ordinals are unique-reference identifiers except where the exact duplicate-pair note applies.

| Reference family / ordinals | Source surface and composition reviewed | Source finding | Disposition |
|---|---|---|---|
| Protection settings / relay tables / coordination curves — 3, 5, 12, 15, 16, 17, 25, 28, 35, 38, 42, 43, 47, 50, 54 (35/36 are an exact duplicate pair) | `ui/protection/protection_workspace.py`; `ui/protection/protection_engineering_panels.py`; Protection Function Authoring, ANSI catalogue and coordination/TCC composition within the current Protection UI source | Protection workspace minimum canvas height uses `protection_canvas_min_height_px`; Inspector/form spacing uses canonical `space_sm_px`; TCC chart and coordination plot use named 260 px / 280 px tokens. No remaining non-zero layout spacing or chart-height literal was found in the two principal Protection composition modules inspected. | SOURCE INVENTORY RECONCILED; no speculative geometry changes. Individual visual comparison remains open. |
| Study / transient analysis — 7, 22, 23, 27, 31, 45 | `ui/workspace/engineering_workspace_tabs.py`; `ui/panels/transient_result_view.py`; `ui/panels/study_cases_panel.py`; SLD projection for hybrid reference 22 | Results, archive, comparison and transient layouts use shared spacing; transient plots and boundary tables use named height tokens. Four remaining Study Case authoring list/event dimensions were migrated to semantic tokens with original values (three 100 px maximum heights; one 92 px minimum height). Ordinal 22 is hybrid SLD/transient-stability content; its network remains SLD-owned. | SOURCE DIMENSION CORRECTION INTEGRATED; no result data, study semantics, playback or interaction changes. |
| Short-circuit study / duty / reports — 20, 29, 48, 51, 56 (29/30 and 51/52 are exact duplicate pairs) | `ui/workspace/engineering_workspace_tabs.py`; Study Case short-circuit surfaces; Application-published Short-Circuit report document/export projection | Includes fault-location authoring, device-duty and sequence-of-operation output, and the IEC 909 report artifact. Ordinals 48 and 51 are hybrid with an SLD and/or Protection TCC context; report/result ownership remains distinct from the SLD drawing. | SOURCE INVENTORY MAPPED; rendered report and fault-study parity remains open. |
| Project / library / administration — 9, 10, 21, 39 | Project lifecycle, Equipment Library/catalogue, user/role administration and ReportsWorkspaceView surfaces in the current UI composition | Ordinal 9 is an electrical installation design workspace with schedules/graphs, not a Study report; 21 is project lifecycle administration; 39 is user/role administration. | SOURCE INVENTORY MAPPED; individual control and lifecycle parity remains open. |

### Study Case source correction details

`ui/panels/study_cases_panel.py` now consumes four new StyleTokens while preserving existing effective dimensions: Protection scenario list maximum height 100 px; Protection coordination list maximum height 100 px; phase-domain fault list maximum height 100 px; transient-event list minimum height 92 px. The token defaults live in the existing `StyleTokens` dataclass and are resolved through the existing StyleManager path. No second style authority was added.

### Source-only acceptance boundary

Protection and Reports source composition is already tokenized in the inspected regions; absence of another local spacing/height literal is not evidence of visual equivalence. The 57-image archive must still be opened per original at full resolution for label-level correspondence, and the corresponding GridForge screens cannot be visually accepted until a merged, authorized GUI build is available. SH-11 remains PARTIAL.


## Full-resolution individual reference reconciliation — Protection / Studies / Reports (2026-12-25)

The following classifications were checked against the individual full-resolution originals extracted from `57-images.zip`. Ordinals refer to the archive's image-entry order (folder entry excluded). These are reference classifications and source-surface mappings, not rendered GridForge comparisons.

### Protection references

| Ordinal | Original reference content | GridForge source surface to compare | Reconciliation / boundary |
|---:|---|---|---|
| 3 | Protection/transmission-system evaluation table over an SLD, with adjacent characteristic plots | `ui/protection/protection_workspace.py`; `ui/protection/protection_engineering_panels.py`; SLD workspace only for the underlying one-line | Hybrid Protection + SLD + results reference; do not treat as one Protection canvas. |
| 5 | Feeder/relay one-line with time-current coordination curves and callouts | Protection coordination/TCC panels; SLD canvas for the feeder one-line | Protection coordination reference; feeder drawing remains SLD-owned. |
| 12 | Motor protection evaluation table beside a time-current curve | Protection workspace and engineering evaluation/TCC panels | Strong Protection evaluation/coordination candidate. |
| 16 | Transformer protection evaluation table and transformer relay coordination plot | Protection workspace, transformer protection evaluation panel and TCC/coordination plot | Strong Protection candidate; transformer electrical diagram is contextual, not a new Control screen. |
| 17 | Feeder relay coordination curves, device manager and settings table over a one-line | Protection coordination/TCC panels and Protection Inspector; SLD for one-line | Hybrid Protection + SLD; device settings and curve are Protection-owned. |
| 28 | Dark one-line beside relay settings / device table | Protection settings/Inspector and SLD canvas | Hybrid Protection + SLD; theme match cannot be inferred from the reference alone. |
| 35 | Protection study authoring with faulted one-line, study inputs, diagnostics and TCC result | Protection workspace, scenario/function authoring, coordination plot and diagnostic surfaces | Strong integrated Protection workflow reference. |
| 36 | Exact duplicate of ordinal 35 | Same surfaces as ordinal 35 | Duplicate; counted once for distinct-reference coverage. |
| 54 | Breaker properties dialog with main, selectivity and ground-protection curve tabs | Protection equipment/function properties and TCC plot surfaces | Protection configuration reference; do not map the entire dialog to the generic SLD Inspector. |

### Study and analysis references that must not be misclassified as Protection

| Ordinal | Original reference content | GridForge source surface to compare | Reconciliation / boundary |
|---:|---|---|---|
| 7 | Transient-stability analysis configuration, signal/event tables and phasor plot | Study Case authoring, transient-stability result and signal/plot surfaces in `ui/panels/study_cases_panel.py`, `ui/panels/transient_result_view.py`, and `ui/workspace/engineering_workspace_tabs.py` | Study authoring/results, not Protection coordination. |
| 9 | Project study report with results table and embedded protection/coordination plot | `ReportsWorkspaceView` in `ui/workspace/engineering_workspace_tabs.py`; Protection TCC only as an embedded result | Report/result composition with an embedded Protection plot; not a Protection workspace reference. |
| 27 | Multi-panel study-analysis environment: PV curve, multiple transient response plots, voltage-stability scatter plot and network/voltage-stability overview | Study results, Power Flow/voltage-stability plot projections, transient result view and study navigation in `ui/workspace/engineering_workspace_tabs.py` / `ui/panels/transient_result_view.py` | Multi-discipline Studies dashboard reference. Includes distinct analysis panes; it is not a single Protection coordination view and does not prove GridForge has the same plot suite. |
| 31 | Transient Stability Result Analysis Mode with time-window/contingency identity, signal result table and polar signal plot | `ui/panels/transient_result_view.py` and transient result projections in `ui/workspace/engineering_workspace_tabs.py` | Direct transient result-inspection reference; current GridForge source provides signal/event/provenance inspection, but exact polar plot and table parity is not established. |
| 45 | Transient Stability time-step results column plot with selectable horizontal/vertical variables and generator speed trace | `ui/panels/transient_result_view.py` | Direct transient time-series plot reference. GridForge source has a signal selector and time-series chart; the reference's variable-axis/column-plot configuration parity is not established. |
| 21 | NetPM Projects administration page with project GUID, path, lifecycle status (Active/Archived/Inactive), registration/upload timestamps, users and project-level Archive/Activate/Deactivate actions | Project management / project lifecycle administration surfaces; not `ReportsWorkspaceView` | Project administration reference, not a report or Study execution catalogue. Do not map project lifecycle actions to execution archive controls. |
| 46 | Substation one-line editor with project/device hierarchy and right-side project/equipment properties and mapping table | SLD canvas, Project/Equipment Explorer and Properties Inspector | Direct SLD + Inspector candidate, not Reports or Study Results. |

| 23 | Transient Stability Study View with network one-line, generator operating annotations, and separate generator electrical-power and impedance plots | `ui/workspace/engineering_workspace_tabs.py` and `ui/panels/transient_result_view.py`, with SLD projection for the network | Hybrid Studies + SLD reference; distinct plots are Study-owned and the network one-line remains SLD-owned. |
| 43 | Protection coordination workspace showing a feeder one-line, multi-device TCC plot, fault-type results matrix and Protection Coordination Assistant | Protection coordination/TCC panels and SLD canvas for the feeder | Protection reference, not a general Studies/Reports dashboard. |
| 56 | IEC 909 Short Circuit Report with faulted-bus duty tables, branch contributions and breaker interrupting-current columns | `ReportsWorkspaceView` and Application-published Short-Circuit report document/export projection | Direct report artifact reference. The report is a rendered/exported document, not an interactive Study workspace; exact PDF/page-layout parity remains unproven. |

### Other explicit classification exclusions

- Ordinal 41 is a detailed protection coordination/evaluation screen with protection results and relay/device evidence; classify it under Protection rather than Control logic.
- Ordinals 35 and 36 are byte-identical duplicate references; ordinal 36 must not inflate distinct Protection reference coverage.
- Ordinals 51 and 52 are also byte-identical duplicates (already recorded in the archive inventory); only one contributes to unique-reference coverage.
- The source paths above identify the GridForge implementation surfaces to inspect. They do not prove the reference's vendor-specific features, labels, toolbar structure, data density or theme are implemented identically.

**Protection / Studies / Reports disposition:** individual reference content and ownership boundaries are now mapped for the listed candidates. Source composition is reconciled to the corresponding GridForge workspace classes. Remaining work is per-control semantic correspondence where reference details are legible, then actual GUI comparison after PR #1696 is merged and the user authorizes runtime inspection. SH-11 remains PARTIAL.


## Full-resolution SLD candidate correction (2026-12-25)

The 10 previously assigned SLD candidates were reopened individually at full resolution. The former mapping over-assigned four images to SLD and misidentified several screen families. The corrected table above now records:

- Direct SLD application-screen candidates: 4 (CAD one-line + project tree + analytical inset), 6 (two network one-lines), 8 (ETAP network one-line with tool rails), 13 (annotated one-line plus project/system toolbars), and 46 (one-line with a right-side equipment/property grid).
- Electrical content but not a complete application-screen reference: 26 (annotated one-line drawing with operating values; no app shell).
- Related 3D panel design, not a direct SLD editor: 24.
- Specialist Protection Logic editor: 38.
- Specialist PLC/function-block editors: 44 and 49.

Consequently, ordinal 49 is not evidence for a Project Explorer + SLD + Equipment Library composition; ordinal 44 is not evidence for a dark SLD/result-table composition; ordinal 38 is not evidence for multi-window SLD/results; and ordinal 24 is not evidence for a compact/mobile SLD. The earlier source mappings for those four are superseded by this correction. No GridForge UI feature is inferred from a vendor reference alone. SH-11 remains PARTIAL pending detailed semantic control correspondence and eventual GUI acceptance.


## Control reference-to-source reconciliation — full-resolution candidate correction (2026-12-25)

The previous Control family candidate list included electrical one-lines, short-circuit analysis and Protection coordination screenshots. Reopened candidate images at full resolution and corrected the family assignment.

| Ordinal | Original reference content | GridForge source surface | Source comparison and disposition |
|---:|---|---|---|
| 1 | PLC ladder program with contact/coil palette, rung canvas and program navigation | `ui/control/control_workspace.py`; `ui/canvas/control_canvas.py`; `ui/control/ladder/ladder_projection.py`; Control tool palette and Inspector | DIRECT CONTROL/LADDER REFERENCE. GridForge source has a first-class LadderView/ControlCanvas; individual component palette and rung interaction are source-owned. |
| 11 | Logic Designer canvas with function blocks, signal lines, logic network and editing toolbar | Control workspace / ControlCanvas / LadderProjection | CONTROL LOGIC REFERENCE. Compare logic authoring semantics; do not claim function-block parity solely from a ladder projection. |
| 14 | PLC programming environment with variables table, code/function-block editor and component catalogue | Control workspace, Inspector and palette | CONTROL PROGRAMMING REFERENCE. Variable/code panes are not assumed to exist in the current ladder workspace; record as source-parity gap until specific implementation is found. |
| 44 | PLC function-block diagram with project tree, connected blocks and editor tabs | Control workspace and Control logic authoring surface | DIRECT CONTROL/FUNCTION-BLOCK REFERENCE. Source ownership maps to Control, but a dedicated function-block editor is not established by the inspected ControlCanvas source. |
| 49 | PLC function-block programming canvas with block catalogue, signal connections and I/O endpoints | Control workspace and Control logic authoring surface | DIRECT CONTROL/FUNCTION-BLOCK REFERENCE. Function-block catalogue/editor parity remains unproven; do not map to SLD Explorer or Equipment Library. |
| 57 | Automation engineering function-block diagram with solution explorer, grouped fault logic, signal links and HMI/project navigation | Control workspace, Control read models, Control Inspector and diagnostics | CONTROL/AUTOMATION REFERENCE. The grouped logic/HMI navigation is not assumed to be implemented by the ladder canvas; specific parity remains open. |

### Removed from the former Control candidate list

- 2 is an electrical wiring/terminal schematic CAD editor, not a Control ladder workspace.
- 15 is a protection-function/SCL catalogue with protection scheme drawing; reassign to Protection.
- 18 is an electrical one-line editor with system toolbar and symbol rail; reassign to SLD.
- 20 is a short-circuit analysis diagram with remote voltage/current and fault-bus annotations; reassign to Studies/Short-Circuit.
- 32 is a combined electrical one-line and 3D cabinet/panel design environment; reassign to SLD + specialist 3D panel design, not Control.
- 35 and 36 are exact duplicate Protection study/TCC workbench screenshots; count once under Protection.
- 42 is an annotated electrical protection one-line with relay/overcurrent indications; reassign to Protection/SLD hybrid.
- 47 is a feeder one-line with TCC curves and protection study ribbon; reassign to Protection.
- 52 duplicates ordinal 51 and shows a short-circuit device-duty result over an electrical one-line; reassign to Studies/Short-Circuit and count once.

**Control disposition:** direct Control reference candidates are 1, 11, 14, 44, 49 and 57. Source-level Control/Ladder composition is confirmed for the ladder workflow. Function-block, variables/code-pane and grouped automation/HMI parity are not established by the current LadderView source and remain explicit source-parity questions; no new editor has been invented from a reference screenshot. SH-11 remains PARTIAL.


## Full-resolution Studies and Reports candidate correction (2026-12-25)

Reopened the relevant originals individually at full resolution. The earlier mapping incorrectly assigned ordinal 9 to ReportsWorkspaceView and ordinal 21 to the Study execution catalogue. Their corrected ownership is electrical installation design and project administration respectively.

- Studies: 7 (transient-stability authoring/configuration and signal/phasor analysis), 23 (transient-stability network view with separate generator power/impedance plots), 27 (multi-panel voltage-stability/transient/network analysis), 31 (transient result table and polar plot), 45 (transient time-step variable plot). These map to Study authoring/result surfaces; embedded SLD drawings remain SLD-owned.
- Protection: 43 is a Protection coordination workbench with feeder one-line, TCC plot, fault-type result matrix and coordination assistant. It is not a generic Study dashboard.
- Reports: 56 is an IEC 909 Short Circuit Report artifact with faulted-bus duty and branch-contribution tables. Map it to the published Short-Circuit report document/export surface in `ReportsWorkspaceView`; do not treat it as an interactive Study workspace.
- Ordinal 9 is an electrical installation design workspace with schedules and cable/protection intersection graph, not a Study report.
- Ordinal 21 is NetPM project administration (project identity, path, status and lifecycle actions), not the Reports execution catalogue.
- Ordinal 46 is an SLD/project/device hierarchy and properties screen, not a Study/Report view.

The current GridForge Reports source is `ReportsWorkspaceView` in `ui/workspace/engineering_workspace_tabs.py`; its report catalogue, document selection and export action are source-confirmed. The report document builder `core/application/report_document.py` includes a Study-result report wrapper that retains source revision and execution identity and wraps an existing lossless Study export without rerunning/recalculating it. The IEC 909 reference's exact page layout, table pagination and printable export parity are not established by these source facts. No visual equivalence is claimed.

**SH-11 remains PARTIAL:** reference ownership and source mapping corrected; individual UI control parity and authorized GUI acceptance remain open.


## Control family — source-level symbol presentation correction (2026-12-25)

| Surface | Source finding | Correction | Boundary / remaining acceptance |
|---|---|---|---|
| Control/Ladder canvas symbols | `ui/items/control_items.py::ControlLogicItem.paint` rendered every component as the same generic rectangle with the raw component type and object ID as text. This obscured the distinction between ladder contacts, coils and function blocks even though dedicated item subclasses and canonical component capabilities already existed. | Replaced the generic text-box rendering with a type-specific graphical grammar: normally-open/closed contacts with conductor and blade geometry; NC diagonal; coil arcs with set/reset markers; distinct NOT outline; rounded Boolean/function blocks with compact mnemonics for AND/OR/XOR, timers, latches, interlocks and undervoltage comparison. Port markers remain tied to the existing read-model-derived port positions. Energized state uses the existing semantic `VisualState.CONNECTED` treatment when no stronger interaction state is active. | Presentation-only. No Core logic, component identity, read-model projection, port geometry, command routing or persistence changed. Source fetch-back is required. Tests and Qt/GUI acceptance have not been run. Detailed per-image comparison remains open. |

### SH11-CONTROL-SRC-01 — generic Control symbol rendering

**Status:** SOURCE CORRECTED; STATIC FETCH-BACK PENDING; VISUAL ACCEPTANCE OPEN.

The existing Control canvas already had dedicated presentation item subclasses for contacts, coils, gates, timers, latches and interlocks, but their shared paint implementation erased those distinctions by drawing a generic rectangle and raw type/identity text. The correction makes the item paint path honor the existing component-type distinction without creating a second symbol registry or moving engineering state into the UI.

The reference pack's Control family (ordinals 1, 11, 14, 44, 49 and 57) still requires individual full-resolution comparison. This source correction does not establish parity for the entire Control editor, function-block authoring, variables panes, toolbar grouping or live interaction.

## Control Inspector — information architecture correction (2026-12-25)

| Surface | Source finding | Correction | Boundary / remaining acceptance |
|---|---|---|---|
| Control Inspector | `ControlInspector.__init__` placed component identity/configuration, logic outputs, action targets, action bindings, interlocks, engineering signal mappings and wiring provenance in one uninterrupted vertical layout. This produced a long, difficult-to-scan panel and made diagnostics compete with configuration for space. | Reorganized the existing controls into five scrollable engineering sections: **Component**, **Logic**, **Actions**, **Signals**, and **Diagnostics**. Existing widgets, callbacks, validation, read-model refresh and immutable Application command paths are retained. | Presentation/layout only. No new state authority, command behavior, signal contract or persistence path. Static source fetch-back only; Qt/GUI sizing, keyboard navigation and reference-image parity remain unverified. |

### SH11-CONTROL-SRC-02 — Inspector sectioning

**Status:** SOURCE CORRECTED; STATIC FETCH-BACK CONFIRMED; VISUAL ACCEPTANCE OPEN.

The Inspector now groups component identity/configuration separately from logic outputs, equipment action bindings/interlocks, engineering signal mapping, and physical wiring provenance/navigation. Each section is independently scrollable to keep the panel usable at constrained workbench widths. The sectioning reuses existing controls and does not alter their event handlers or Application-facing operations.

Reference ordinals 1, 11, 14, 44, 49 and 57 still require direct comparison against the original images. This correction does not claim full Control workspace parity.


## SH-11 SRC-22 selective reconciliation on canonical-main continuation — 2026-12-25

- Continuation branch is based exactly on canonical Subhendu main commit `e0c8456168ec28600606a7d069251be73bd42b10`; no old #1696 branch history was merged.
- Reconciled the binding-specific commissioning qualification contract into the canonical Application source without replacing the newer canonical file: added immutable `MeasurementChannelBindingCommissioningReadModel`, `Application.read_measurement_channel_binding_commissioning(channel_id, binding_id)`, and an optional exact `binding_id` filter in the existing Application-owned qualification provider. The pre-existing channel aggregate path is unchanged when no binding filter is supplied.
- The exact-binding read resolves the active project's authoritative Core MeasurementChannel through the existing Application MeasurementChannelService, executes under the Application lock, checks channel identity and active project lifecycle, and delegates validation to the existing Core commissioning contract. No UI validator, synthetic channel, duplicate Core authority, or persistence mutation was added.
- Static fetch-back confirms the read-model type and Application read API are present on this branch. No tests, imports, compilation, lint, CI/workflows, startup/runtime, GUI or numerical checks were run.
- PR #2018 remains open and Draft on its old #1696 base; it was not modified or closed. This continuation is not yet submitted as a replacement PR.
- Remaining reconciliation: Core commissioning-history integrity hardening; Protection Inspector evidence rendering and function-to-binding navigation; SH-11 matrix and Modification Register history preservation; full source fetch-back.


## SH-11 SRC-23 — commissioning-history integrity reconciliation

- Canonical-main `ProtectionMeasurementBinding` now recursively freezes nested metadata and commissioning-history snapshots, validates that persisted history is a list/tuple of mappings, and recursively thaws detached persistence values.
- Recommissioning retains previous snapshots oldest-first without aliasing caller-owned nested containers. Existing schema-v1 values remain unchanged; no unit basis is inferred.
- `ProtectionConfigurationService.commission_measurement_binding` now restores the exact previous immutable binding if transaction undo-journal registration fails after aggregate replacement. This prevents a new commissioning snapshot from remaining without its rollback inverse.
- Changes were applied selectively to canonical-main file contents; newer canonical behavior was retained. Static source fetch-back only; no execution or test validation.


## SH-11 SRC-22/SRC-23 — Protection Inspector and function navigation

- Existing Measurement Bindings Inspector now presents a read-only commissioning timeline for each selected binding: historical snapshots oldest-first, current persisted record, schema/integrity classification, binding identity checks, duplicate identity/revision diagnostics, lineage variation and exact persisted-field revision deltas.
- Timeline entries are scoped to the selected binding identity. Mismatched snapshots remain visible as retained source evidence but are excluded from that binding's revision comparison. No unit conversion, qualification inference, or mutation occurs in the timeline.
- Current schema-v2 structural acceptance is distinguished from binding-specific live qualification, which is read through the Application-owned exact-binding qualification API and authoritative Core MeasurementChannel. Schema-v1 remains LEGACY-UNQUALIFIED.
- Existing Protection function Inspector now offers navigation to the Measurement Bindings tab. The route selects the existing Protection element identity and an existing persisted binding; it does not create duplicate function/binding state or a second workspace.
- CT-backed current-channel and PT/CVT-backed voltage-channel eligibility is recognized when listing functions with physical instrument-backed RelayInputs.
- Visual/rendered acceptance remains pending; source-level reconciliation only. No GUI, runtime, tests, imports, compilation, lint or CI were run.

## SH-11 Protection overlap reconciliation — SRC-01 through SRC-06 (2026-12-25)

Selectively reconciled the unique presentation improvements from Draft PRs #2012–#2017 onto the canonical-main continuation:

- **SRC-01 — Function settings access:** scroll viewport around the existing dynamically generated settings form. Relay navigation, physical-wiring navigation, function-to-binding navigation, Apply/Discard and status remain fixed and visible.
- **SRC-02 — TCC/coordination analysis:** independent, non-collapsible vertical splitters for each plot and evidence table. Existing TCC/Study read models, curve samples, CTI/timing evidence and refresh paths remain unchanged.
- **SRC-03 — Binding editor access:** one accessible scroll viewport contains the explicit CT/PT/CVT binding form, inventory, commissioning evidence and commissioning controls; project and command status remain outside and visible.
- **SRC-04 — Commissioning provenance:** inventory rows and tooltips expose schema-v1 LEGACY-UNQUALIFIED without inferred unit basis, and schema-v2 stored ratings/units, polarity, phase, revision and record identity. The detailed selected-binding timeline remains the authoritative read-only evidence view.
- **SRC-05 — RelayInput identity diagnostics:** reports missing configured channels, unresolved/non-physical instrument sources and CT/current or PT/CVT/voltage incompatibility; selected input shows exact channel, source instrument, signal, unit and phase identity. It does not silently substitute another channel or physical instrument.
- **SRC-06 — Function navigation context:** function navigator shows configured input-channel and typed-setting summaries, enabled/blocked state and accessible tooltip text; Relay overview selection restores canonical relay identity. Existing function-to-binding navigation is preserved.

These are UI presentation/read-only improvements only. No Core/Application authority was duplicated, no measurement basis or qualification was inferred, and no CT/PT/CVT engineering-unit policy was changed. SH-11 remains PARTIAL pending rendered reference comparison and authorized GUI acceptance. Static source fetch-back only; no tests/imports/compilation/lint/CI/workflows/startup/runtime/GUI/numerical checks.

## SH-11 — FBD implementation landed; Core/layout separation remains open (2026-12-25)
**Baseline refresh:** PR #2022 is the authoritative continuation. Current head reviewed: `7703e062c4f65ae93a74cd852f299ba81ffb63f5`. Subhendu PR #2019 is now **closed without merge**, but its FBD implementation is present in current #2022. Blob identity comparison confirms these four representative paths are byte-identical to the closed PR #2019 head: `core/control/fbd.py` (468385a), `ui/control/fbd/fbd_canvas.py` (18a493c), `ui/control/fbd/fbd_workspace_view.py` (8877e39), and `core/application/services/control_service.py` (87fb369). This means the code is already in the authoritative continuation; do not reimplement or re-import it. The closed PR status does not mean the implementation is absent.
**Remaining architecture defect confirmed on current #2022:** `FBDNode` in `core/control/fbd.py` still stores and serializes `x/y`; `FBDNodeReadModel` projects those values; `FBDCanvas` renders them; and `FBDWorkspaceView` edits them through node coordinate fields and UpsertFBDNode. The Core module itself calls these values UI layout data. This couples presentation geometry to the engineering aggregate and its Control configuration persistence.
**Correct next implementation boundary:** introduce a separate project-persisted Control/FBD presentation payload, independent of `ControlConfiguration.fbd_document`. The existing canonical project package already separates project presentation documents from engineering state, and SLDDocument persists presentation-only layout metadata separately from Network/Core. Reuse that ownership pattern for FBD layout: stable keys `document_id/page_id/node_id`, finite coordinate validation, immutable detached read projection, Application-owned transactional layout update/read path, and UI-only canvas consumption. Keep FBD document identity, typed ports, connections, variables, scopes, schema and runtime compilation in Core/Application engineering contracts. Do not put FBD coordinates into Core metadata, ControlConfiguration, or global QSettings workspace preferences.
**Compatibility requirement:** existing project packages contain `x/y` inside FBD node records. Migration must extract those coordinates into the new presentation payload before constructing the coordinate-free Core FBDNode; absent coordinates receive deterministic defaults. Preserve project identity and all node/port/variable data. Save/reopen and old-package migration acceptance remain pending and are not claimed.
**Scope for next tranche:** project-persisted FBD layout data contract + migration/serialization + Application-owned layout projection/update command + FBD canvas/workspace adapter. No new FBD model/editor/runtime implementation. SH-11 remains PARTIAL until reference-to-rendered-screen review and authorized acceptance.
Verification: refreshed #2022 and compared exact blob SHAs for four representative FBD implementation files against closed #2019 head; inspected Core node, Application read model, FBD canvas and workspace coordinate flows, plus canonical project presentation persistence and SLDDocument layout metadata. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run.
## SH-11 — FBD layout persistence foundation (2026-12-25)
Implemented the first persistence tranche on the #2022 continuation:
- Added `core/application/control_fbd_layout.py` with immutable `ControlFBDLayout`, stable (page_id, node_id) keys, finite coordinate validation, detached serialization, and explicit position add/remove value operations.
- Added optional top-level project package field `control_fbd_layout` with schema v1, strict shape/duplicate/unknown-field validation, and a typed `LoadedProject.control_fbd_layout` snapshot.
- Existing project packages without the new field are upgraded additively by extracting FBD node coordinates from the legacy `control.fbd_document` payload. Missing legacy coordinates preserve the old Core model's 0.0 default. Engineering FBD node/port/variable data is not rewritten by this extraction.
- Save writes a canonical separate layout payload. When callers have not yet supplied an explicit layout snapshot, it derives the transitional payload from the current Control configuration so the layout is not lost during save.
**Important boundary:** this is the persistence/value-object foundation only. Current FBDNode, ControlApplicationService read projection, and FBDWorkspaceView still consume/edit legacy x/y fields. The new layout payload is not yet the active UI/Application authority; there is temporarily a compatibility duplicate until the next integration tranche wires activation, snapshot/save, Application transactional layout commands and canvas consumption, then removes x/y from Core. Do not mark the architecture separation complete.
No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run. SH-11 remains PARTIAL; visual comparison of the 57 reference entries remains open.
FBD layout persistence was further hardened: `ControlFBDLayout.validate_for_control_data()` now checks the layout's document identity and rejects page/node position keys that do not belong to the persisted FBD document. Both load and save enforce this ownership check, preventing orphaned/stale coordinates from being silently retained.
## SH-11 — FBD project activation and read-projection wiring (2026-12-25)
The separate layout payload is now connected to the active project lifecycle and Control read projection:
- Bootstrap initializes an Application-owned `ControlFBDLayout`, installs the loaded layout inside the project-state activation transaction, validates document/page/node identity against the candidate Control configuration, and restores the previous layout on activation rollback. Closing/deactivating a project clears the active layout.
- Control save snapshots now capture the detached layout alongside the Control configuration and signal mapping, validate its identity ownership, revalidate the same snapshot after persistence, and pass it to project package save. This makes FBD layout part of the same activation-generation/save consistency boundary as Control configuration.
- `Application.read_control()` passes the active layout into `ControlApplicationService.read()`. The FBD read projection obtains displayed coordinates from the separate layout value; legacy Core coordinates are used only as a compatibility fallback for nodes without a layout entry. The FBD canvas therefore receives the Application-projected placement rather than independently reading Core coordinates.
- On project close, the layout authority is reset; failed activation restores the exact previous layout snapshot.
**Remaining architecture work:** FBDNode still retains x/y for legacy package/consumer compatibility. The workspace add/update path now writes neutral Core coordinates and uses the Application-owned layout-position command; node/page removal reconciles layout in the same transaction. Direct canvas drag editing and eventual Core x/y removal remain open until all package, clone, recovery and external consumers are reconciled. Do not claim the final separation complete. SH-11 remains PARTIAL; 57-image rendered comparison/GUI acceptance is still outstanding.
No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run.

## SH-11 — current FBD ownership and layout disposition (2026-12-25)

The earlier PR #2044 ownership checkpoint is superseded by the source integrations now present on the #2022 continuation. PR #2019 was closed without merge, but its FBD source contribution is present on the continuation; the FBD-specific Core contract, command/handler, Control service, LogicEngine bridge and dedicated UI files were not re-imported as duplicates. PR #2048 completed the missing Application port-contract read boundary. PR #2049 added the separate project-persisted `ControlFBDLayout`, legacy-coordinate extraction, project activation/rollback, detached save snapshot and layout-based read projection.

| SH-11 surface | Current disposition |
|---|---|
| Core FBD document, page, node, connection and typed-variable contracts | Present; typed-value validation corrections integrated |
| Application FBD lifecycle commands and canonical Control/LogicEngine bridge | Present; no second execution engine introduced |
| FBD canvas/workspace surface | Present in source; rendered reference/GUI acceptance not performed |
| Function-block port discovery through Application | Integrated by #2048 |
| Separate project-persisted layout and read projection | Integrated by #2049; legacy `FBDNode.x/y` compatibility remains |
| Layout edit authority | IMPLEMENTED — Application-owned undoable position command; FBD add/move use project layout coordinates; node/page removal reconciles layout in the same transaction. Core x/y remains legacy compatibility only. |
| RETAIN lifecycle and expression-level variable resolution | PARTIAL — in-memory scan-to-scan value retention, type validation, restore API and activation rollback are source-implemented; durable project persistence and expression resolution remain open |
| Schema/definition migration, concurrent-editor conflict semantics, save/reopen and full engineer journeys | OPEN — acceptance deferred |
| 57-image rendered comparison | OPEN — family/ordinal inventory is not visual acceptance |

This corrected disposition supersedes any earlier same-day statement that the #2019 FBD source was absent from the continuation. The separate layout is an intermediate persistence/read-projection boundary, not completed Core/UI separation. Source fetch-back only; no tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run.


## SH-11 — FBD layout editing authority (2026-12-25; #2022 head 9b67b703)

- Added `control.set_fbd_node_position` / `SetFBDNodePosition` to the existing immutable Application command contract. The handler validates active document, page and node identity against the authoritative Control aggregate, applies finite coordinates to the project-owned `ControlFBDLayout`, and registers the exact previous layout in the same Transaction undo journal before replacement.
- Extended the existing `ControlCommandHandlers` composition with optional paired FBD-layout getter/setter callbacks. The canonical bootstrap binds those callbacks to Application-owned active-project state; alternate handler compositions without layout callbacks retain their existing FBD document/page/node command behavior, while position commands fail closed if layout ownership is absent.
- FBD document replacement resets or reconciles the layout against the replacement document. FBD page/node removal removes corresponding layout positions in the same command transaction, so undo restores both the engineering object and its presentation state.
- FBD workspace add/update now sends neutral Core coordinates (0,0) and carries the actual canvas position as `layout_position` on `UpsertFBDNode`; the existing handler applies the Core upsert and layout update in one Transaction. The separate `SetFBDNodePosition` command remains available for position-only edits. The UI no longer writes displayed x/y values into Core FBDNode. Existing read projection continues to supply displayed coordinates from `ControlFBDLayout`.
- The existing Control signal-mapping validator parameter supplied by canonical bootstrap was missing from `ControlCommandHandlers`; the constructor now accepts and invokes that configured validator before applying a mapping. This restores the already-composed validation boundary required by the same handler.

**Remaining:** Core `FBDNode.x/y` fields and serialization remain for legacy package migration/compatibility and must only be removed after all project-package, clone, recovery and external consumers are reconciled. The UI add/update sequence uses an engineering upsert followed by a separate layout command; a failed position command leaves the node at its neutral fallback position and reports the failure. Direct canvas drag now emits a position intent and routes it through `SetFBDNodePosition`; the canvas is reprojected from the Application read model after command completion. This is source-only and remains unverified in GUI. RETAIN persistence, expression-level variable resolution, concurrent-editor conflict semantics, save/reopen acceptance and 57-image visual acceptance remain open. Source fetch-back only; no tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run.


## SH-11 — FBD canvas drag source follow-through (2026-12-25)

- FBD node body graphics are movable as one parent item; heading, port labels and port markers are children, so they follow the node rather than remaining behind.
- Drag release reports the stable node ID and scene coordinates to `FBDWorkspaceView`. The workspace creates the existing immutable `SetFBDNodePosition` command using active document/page identity; the canvas does not mutate Core or layout state directly.
- On successful Application execution, the workspace re-reads and reprojects the Control read model, which also redraws connections from the committed node positions. On command rejection, the existing command error path reports the failure; GUI rollback behavior remains unverified.
- Source fetch-back only. No tests, imports, compilation, CI/workflows, startup, runtime or GUI checks were run. SH-11 remains PARTIAL; RETAIN, expression resolution, concurrency semantics, save/reopen acceptance and 57-image rendered comparison remain open.


## SH-11 — FBD RETAIN scan-state implementation (2026-12-25; source-only)

- The FBD compiler no longer rejects every graph containing a RETAIN-bound variable; existing graph, function-block definition/version, port-contract and LogicEngine validation remain in force.
- Un-driven FBD input variables resolve in this order: explicit scan input → current runtime RETAIN value → authored initial value. The selected value is validated against its IEC type before projection to bound component inputs.
- ControlEngine owns the in-memory RETAIN map and captures effective retained inputs and driven retained outputs. Authored initial values and the FBD engineering document are not rewritten. The detached read view and restore API validate the active retained/bound-variable contract and IEC value type.
- Constant variables are excluded. Runtime configure/deactivate and incompatible document/variable contract changes clear or prune values. Project activation compensation restores the prior project's in-memory map if candidate activation fails.
- Retained state is committed only after the complete evaluation and interlock decision path returns successfully; a rejected scan does not advance retained state.

**Still open:** durable project-package persistence, project/document/configuration provenance, load-time validation and post-activation restore, save/reopen, clone/fork invalidation, concurrent scan/save consistency, full IEC RETAIN semantics, expression-level variable resolution and 57-image acceptance. This is not full SH-11 completion. Source fetch-back only; no tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run.


### SH-11 — FBD lexical resolution and bounded typed expression authoring (2026-12-25; root continuation)

- Scoped identifier resolution is integrated using stable page/node identity and instance-local → page → program → global precedence.
- The bounded immutable numeric/BOOL expression AST/compiler/evaluator is integrated as a Core authoring primitive. Source length, token count, nesting depth and evaluation-node count are explicitly bounded; integer values are checked against IEC ranges.
- **Not yet integrated:** persisted expression bindings, driven-variable dependency ordering/cycle diagnostics, expression evaluation in the canonical LogicEngine scan, full IEC promotion/overflow, instance-memory RETAIN and save/reopen acceptance.
- Source-only integration; no tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run.


### SH-11 — FBD expression binding persistence (2026-12-25; source-only)

- FBD document schema v2 stores expression bindings by stable expression ID, target variable ID, page/node context and source text. Deserialization recompiles and type-checks each expression using the bounded compiler and stable lexical variable resolution.
- Schema-v1 documents are migrated in memory to schema v2 with no expression bindings.
- Project persistence already carries the FBD document inside `ControlConfiguration.fbd_document` through the canonical Control `to_dict/from_dict` path. No duplicate project-root key is introduced.
- Application lifecycle wiring, undo/redo, dependency scheduling/cycle diagnostics, LogicEngine scan execution and rendered acceptance remain open.
- Source-only integration; no tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run.


### SH-11 — expression binding command lifecycle and dependency plan (2026-12-25)

- Dedicated expression-binding upsert/remove commands now route through the single canonical Control command registry and existing FBD transaction/undo mechanism.
- Removing an owning page/node cascades its expression bindings; variable removal rejects bindings that target or reference the variable.
- A deterministic topological plan orders expression-driven variables; cycles are rejected during FBD document validation with a stable variable-ID path.
- The plan remains authoring/validation only. It is not yet part of the LogicEngine scan transaction or runtime value publication.
- Source-only integration; no tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run.


### SH-11 — FBD expression execution (2026-12-25; source-only)

- Expression binding targets are constrained to function-block input-bound variables; output-driven variables cannot be read in pre-scan expressions.
- A deterministic dependency plan topologically orders expression assignments and rejects cycles with stable variable-ID paths.
- Expression source values resolve from external inputs, retained runtime values or authored initial values. Each result is checked against its target IEC data type and injected into the canonical LogicEngine input map.
- Explicit external values cannot override expression-driven targets. Computed expression values are exposed in cycle metadata; retained values continue to commit only after successful Control evaluation.
- Same-scan expression reads from function-block outputs and full LogicEngine rollback remain explicit gaps. No tests/imports/compilation/CI/startup/runtime/GUI/numerical checks were run.

- Numeric-to-numeric expression assignment is range-checked against the target variable before the canonical scan; non-numeric coercion is not permitted.


### SH-11 — FBD expression pre-scan execution (2026-12-25)

- ControlEngine consumes the deterministic plan before the single canonical LogicEngine scan and injects computed values through the existing FBD input map. Computed RETAIN values are included in the existing post-success commit.
- Expressions targeting non-input variables or reading function-block output variables are rejected; same-scan FB-output-dependent expressions remain open.
- Source-only integration; no tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run.


### SH-11 — FBD RETAIN project-package persistence (current #2022 selective integration; 2026-12-25)

- Added an optional typed `control_runtime_state` package member tied to project identity, FBD document identity and the canonical Control configuration digest.
- Runtime capture is serialized with the authored Control configuration, signal mapping and separate FBD layout under one Application execution-lock interval. Load validates provenance and IEC values; activation restores only after the candidate ControlEngine is configured.
- Clone/fork invalidates source runtime values. The existing activation compensation path preserves and restores the previous project's exact RETAIN map. The ControlEngine read accessor now reconciles the active variable contract before exposing retained values.
- Actual save/close/reopen, interrupted-save recovery, function-block internal-memory RETAIN, concurrent-editor semantics and rendered 57-image acceptance remain open.
- Source-only integration; no tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run.


## 2026-12-27 — reference-family correction from original archive reinspection

The 57-images.zip archive was rematerialized and independently rechecked: 57 entries, 54 unique image payloads, with exact duplicate pairs 29/30, 35/36 and 51/52. The top-level family matrix and duplicate dispositions above supersede earlier preliminary assignments. Full-resolution inspection specifically confirms 35/36 are Protection coordination/TCC; 51/52 are short-circuit device-duty output; 22 is a hybrid SLD/transient-stability view; 2 and 41 are electrical wiring/CAD; 18 is SLD; 39 is user administration; 40 is 3D cabinet/panel design; 20 is short-circuit fault-location; 42 is a standalone protection-coordination diagram; and 47 is a Protection TCC workspace. The earlier classifications of 35/36 as Control, 51/52 as transient Studies, 22 as user administration, 31 as a merge-elements catalogue dialog, and 2/18 as Control logic are superseded. This is a reference-classification correction, not a GridForge visual-equivalence claim. Screen-by-screen comparison against current rendered GridForge screens remains open.

## 2026-12-27 — SH-11 Control/Protection composition-path recheck

A full composition-order trace was performed after the initial panel-mounting hypothesis. It confirms that the composition root already injects the existing widgets before the window is shown:

- Control: `main.py` calls `workspace_surface_host.set_region_widgets("control", inspector=control_workspace.editor_inspector, status=control_workspace.editor_status)` and validates Explorer, Inspector and Status.
- Protection: `main.py` injects `editor_explorer`, `editor_inspector`, `editor_diagnostics` and `editor_status` and validates all four regions.
- Study: `main.py` injects the detached Study Cases panel as Explorer and a `StudyInspectorWidget` as Inspector, then validates both.
- These calls occur before workspace activation and display. The constructor-level injection path added during the first pass was redundant and has been removed; the existing `set_region_widgets` path remains the single canonical injection authority.

| ID | Surface | Confirmed source finding | Correction / disposition | Status |
|---|---|---|---|---|
| SH11-CTRL-SRC-02 | Control Diagnostics | ControlEditor initially hides Diagnostics when no diagnostics widget is supplied. However, generic `EDITOR_REGIONS` marks Diagnostics visible, and `apply_editor_definition()` could reveal the empty placeholder during workspace activation; saved visibility preferences could also re-show it. | ControlEditor now keeps the region hidden when no Control diagnostics widget exists, both during definition application and stored-preference application. | SOURCE CORRECTED; GUI ACCEPTANCE DEFERRED |
| SH11-PROT-SRC-02 | Protection Explorer/Inspector/Diagnostics/Status | Initial constructor arguments are placeholders, but the composition root injects the canonical existing widgets into all required regions and validates them before activation. No missing-panel defect is established. | Reclassified as existing source-correct composition; no duplicate constructor injection or second panel instance added. | SOURCE PATH CONFIRMED; GUI ACCEPTANCE DEFERRED |
| SH11-STUDY-SRC-01 | Study Cases/Inspector | The composition root injects the detached Study Cases panel and StudyInspectorWidget into the canonical Study Editor and validates both regions. | Existing source path confirmed; rendered layout and reference fidelity still require GUI comparison. | SOURCE PATH CONFIRMED; GUI ACCEPTANCE DEFERRED |

This pass corrects the earlier tentative claim that Control and Protection panels were not mounted. The only production correction in this tranche is the empty Control Diagnostics placeholder guard. Per-image visual comparison, proportions, density, chart/table fidelity, toolbar hierarchy and interaction acceptance remain open across all reference families. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run.

## 2026-12-27 — SH-11 Libraries duplicate navigation correction

Full source tracing of the Libraries editor identified two simultaneously visible navigation systems for the same four destinations:

- `LibraryEditor` exposes a left Explorer list: Equipment Library, Model Library, Simulation Providers and Project Equipment.
- `LibraryWorkspaceView` independently exposed a visible `QTabWidget` tab bar with the same four destinations; the outer list merely called `activate_tab()` on the inner tab widget.
- This duplicated navigation hierarchy consumes horizontal/vertical screen area and creates two competing-looking navigation affordances without adding a distinct workspace capability.

**Correction:** the LibraryEditor Explorer remains the single visible navigation authority. LibraryWorkspaceView now exposes `set_navigation_bar_visible(bool)`; LibraryEditor hides the embedded QTabWidget tab bar while retaining its stacked page content and existing `activate_tab()` routing. No second catalogue, page stack, or state owner is introduced.

| ID | Surface | Reference family | Finding | Correction | Status |
|---|---|---|---|---|---|
| SH11-LIB-SRC-01 | Libraries navigation | Equipment Library; archive ordinal 10 | Duplicate visible navigation controls represented the same four library destinations in both the outer Editor Explorer and inner LibraryWorkspaceView tab bar. | Keep the outer Explorer list visible and hide only the inner page-stack tab bar. | SOURCE CORRECTED; GUI ACCEPTANCE DEFERRED |

This is a source-confirmed duplicate, not a claim of exact visual parity with the reference images. Remaining library content, table density, filter affordances and project equipment workflow require per-image comparison and GUI acceptance. Project lifecycle administration (ordinal 21), user/role administration (ordinal 39), and Electrical CAD / 3D panel design (ordinals 2, 24, 32, 40) remain separate source-gap investigations. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run.

## 2026-12-27 — SH-11 Reports navigation alias destination correction

The product shell exposes Studies and Reports as separate navigation destinations, while ControlSurfaceHost intentionally maps both to the same canonical Study editor to avoid a second owner for Study Cases and immutable result projections. Source tracing found that the alias previously activated and refreshed the Study editor but did not change the active ReportsWorkspaceView page; Reports could therefore reopen whichever Study page had previously been selected.

**Correction:** when the incoming surface ID is `reports`, ControlSurfaceHost now refreshes the canonical Study result view and calls its existing `focus_reports_catalog()` path. That selects the unified live/archive execution catalog and focuses its search control. The Study workspace remains the Study Results view; Reports gets its own destination within the shared editor without duplicating the data owner or editor.

| ID | Surface | Reference family | Finding | Correction | Status |
|---|---|---|---|---|---|
| SH11-REPORTS-SRC-01 | Reports navigation | Studies / Transient / Reports; ordinals 7, 20, 22, 23, 27, 29, 31, 45, 48, 51, 56 | Reports and Studies are distinct shell destinations but share one Study editor. The Reports alias did not focus the execution catalog, so navigation could display the previous Study Results/Transient page instead of Reports. | Preserve one canonical Study editor; route the Reports alias to the existing execution catalog page after refresh. | SOURCE CORRECTED; GUI ACCEPTANCE DEFERRED |

This corrects navigation destination semantics, not the full analytical screen layouts. Per-image chart/table/plot fidelity and GUI acceptance remain open. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run.

## 2026-12-27 — Control/FBD authoring layout source correction

The FBD reference family (including the dedicated function-block editor references) exposed a concrete source-level composition problem: the authoring surface placed page, block creation, selected-node editing and connection controls in several permanently visible rows, including one over-wide row containing most block fields. This competed with the canvas for vertical space and made the authoring controls difficult to scan.

- `FBDWorkspaceView` now groups block creation/editing in a **Blocks** tab and connection/disconnection in a **Connections** tab.
- The canvas and Variables inspector remain in the primary horizontal splitter; the authoring tabs occupy a separate resizable lower region, so engineers can allocate more space to the diagram.
- Variable name/type/initial value and scope/owner controls are separated into clearer rows.
- Layout margins and spacing use the existing canonical `StyleTokens` resolver; no second visual-style authority was introduced.
- Existing widget instances, signal connections, Application command dispatch, read-model projection and engineering behavior are retained.

**Disposition:** source composition correction integrated on the #2022 continuation branch. It is not a claim of visual equivalence; actual window proportions, narrow-window behavior, clipping, focus order and interaction remain unverified until authorized GUI comparison. SH-11 remains PARTIAL. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run.

## 2026-12-27 — SLD header control hierarchy correction

The SLD editor header previously placed identity, three acquisition/terminal selectors, three canvas toggles, four panel toggles and Restore in one horizontal layout. This creates an unnecessarily dense control strip and leaves no semantic distinction between canvas behavior and workspace composition.

- Split the header into an identity/acquisition-settings row and a canvas/panel-actions row.
- Added explicit Canvas and Panels group labels, styled through the canonical stylesheet tokens.
- Preserved the existing combo boxes, toggle buttons, object names, keyboard shortcuts/actions, signal handlers, accessibility descriptions and explicit focus/tab-order sequence.
- No duplicate control state, alternate action route or new settings owner was introduced.

**Disposition:** source composition correction integrated on the #2022 continuation branch. This is not rendered acceptance: compare at supported window widths, verify no clipping, and confirm keyboard/focus behavior in the authorized GUI session. SH-11 remains PARTIAL; no tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run.

## 2026-12-27 — SLD responsive region allocation correction

The SLD editor already uses independently resizable Tool Shelf, Explorer, drawing canvas and Inspector regions. Its default splitter allocation, however, used fixed widths for all three side regions regardless of the actual window width. On smaller windows this unnecessarily compressed the canvas; on larger windows it failed to use the available space proportionally.

- Added one deterministic width resolver based on the live body splitter width.
- Tool Shelf, Explorer and Inspector defaults scale with available width while respecting their minimum usable widths.
- The drawing canvas retains the remaining width and the resolver reserves at least 420 px for it.
- Explicit workspace-definition sizes and remembered user-adjusted dimensions continue to take precedence over responsive defaults.
- No project, Core, Application or electrical model state is affected.

**Disposition:** source-level responsive allocation correction integrated on the #2022 continuation branch. GUI acceptance remains open: compare the actual 57-image reference pack at supported window sizes and verify splitter drag, collapse/restore and saved preference behavior. SH-11 remains PARTIAL. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run.

## 2026-12-27 — Tool Shelf adaptive density

The shared ToolShelf previously stayed in compact icon-only mode regardless of how much horizontal dock space an engineer allocated. Added width-responsive presentation: below 176 px the shelf remains symbol-first; at or above 176 px it shows the full tool name beside its canonical icon. Search remains visible in both modes.

The change does not create a second tool catalogue or alter tool identity, routing, active-tool authority, search matching, accessibility descriptions or keyboard focus. The shelf continues to consume canonical ToolDefinition metadata and dispatch through the existing action router.

**Disposition:** source-level implementation integrated. Compare narrow and expanded Tool Shelf states with the SLD reference images and verify that long tool names remain readable at supported dock widths. GUI acceptance remains open; SH-11 remains PARTIAL. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run.

## 2026-12-27 — SLD Project Explorer hierarchy readability

Improved the ProjectPanelWidget tree presentation without changing its Application-projected hierarchy or selection authority:

- Known equipment type groups now follow a stable engineering-oriented order rather than alphabetical ordering of raw type strings; unknown types remain deterministically ordered after known groups.
- Group labels show their equipment counts.
- Equipment rows are deterministically sorted by display name and then Core equipment ID.
- Equipment row tooltips expose the display name, equipment type and exact Core equipment ID, while accessible descriptions and canonical NODE-domain selection remain intact.

No duplicate equipment registry, search surface, or UI-owned engineering identity was introduced. Project/document navigation remains on its existing adapter path.

**Disposition:** source-level Explorer hierarchy correction integrated. Actual row density, expansion behavior, selection highlighting and tooltip legibility still require comparison with the SH-11 reference images in the GUI. SH-11 remains PARTIAL. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run.

## 2026-12-27 — Inspector responsive engineering form layout

The SLD Properties Inspector's dynamic selected-target form now uses a responsive QFormLayout policy: content is top-aligned; labels are consistently left/vertically aligned; non-fixed editor fields expand into available width; long label/control rows wrap instead of forcing horizontal overflow; and horizontal/vertical gaps use the shared style tokens.

This is a layout-only improvement. It does not change the Application-projected parameter catalogue, coupling-group ordering, parameter IDs, units, derived/read-only state, validation authority, or Apply/Commit command boundary. Discipline-specific editors and diagnostic navigation retain their existing ownership.

**Disposition:** source-level Inspector form correction integrated. GUI comparison remains required for narrow/wide Inspector widths, long labels, multi-line validation and editor usability against the SH-11 references. SH-11 remains PARTIAL. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run.

## 2026-12-27 — Inspector integrity and association hierarchy

The SLD Inspector now renders terminal-connection, measurement-channel, protection-function, protection-binding and integrity sections with full-width semantic headings. Connection-integrity and association-integrity summaries are full-width, wrapped validation-error rows, so the issue count is not squeezed into the two-column property-label area. Individual diagnostic details remain selectable and preserve their existing severity role and navigation behavior.

No diagnostic source, equipment association, selection authority, command path or Core/Application validation semantics changed. **Disposition:** source-level hierarchy/readability correction integrated; visual comparison at narrow and wide Inspector widths remains pending. SH-11 remains PARTIAL. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run.

## 2026-12-27 — Messages diagnostic row readability

The Messages / Events list now wraps long diagnostic text, uses alternating row backgrounds, avoids uniform-height assumptions for variable-length rows and applies shared token spacing between rows. Each row's accessible description explicitly presents severity and affected-object identity alongside stream, source, diagnostic code and existing project-activation navigation provenance.

This is a presentation/accessibility correction only. It preserves event/diagnostic source ownership, bounded history, source/severity/stream filtering, target metadata, routing and stale-target rejection. **Disposition:** source-level row readability improvement integrated; actual wrapping, contrast and density remain pending GUI comparison against SH-11 references. SH-11 remains PARTIAL. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run.

## 2026-12-27 — Messages selection context and navigation outcomes

Added a selected-diagnostic context line that follows current list selection and presents severity, source, affected-object identity and diagnostic code without changing the canonical message row or data source. The navigation action now explains why it is disabled when a complete current target is unavailable. Successful routed Control/Protection and direct/routed SLD navigation report a positive outcome in the existing feedback surface; rejection behavior is preserved. The shared diagnostic router remains the authority for project/activation provenance.

**Disposition:** source-level context and feedback affordances implemented. Responsive behavior, focus order, feedback visibility and visual hierarchy still require GUI comparison against the SH-11 reference pack. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks were run.

## 2026-12-27 — Messages filter hierarchy

Reorganized the filter controls into a two-level hierarchy: severity and stream share the primary row with a 1:2 stretch allocation; source occupies a dedicated full-width row. This avoids compressing three selectors into one horizontal strip and provides more room for subsystem/source names. Existing filter data, callbacks, matching behavior and keyboard tab order are preserved.

**Disposition:** source-level layout correction integrated. Narrow/wide panel behavior, text elision and actual rendered proportions remain pending SH-11 GUI comparison. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks were run.

## 2026-12-27 — Messages diagnostic scan hierarchy

Each list row now renders a structured first line with normalized severity, originating source and affected-object identity, followed by the original message text. Severity foreground is mapped to canonical presentation tokens for muted/debug, informational, warning, error and critical states. The original message remains the accessible text; the accessible description continues to expose stream, severity, source, object, diagnostic code and project-activation navigation provenance. Search/filter metadata and router ownership remain unchanged.

**Disposition:** source-level scan hierarchy implemented. Actual color contrast, line wrapping, dense-list readability and selection rendering require GUI comparison against SH-11 references. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks were run.

## 2026-12-27 — Messages severity summary

Extended the existing result-count surface to show visible/total rows plus Critical, Error and Warning totals. Counts are calculated over rows matching the complete active search/severity/stream/source filter set; this makes the summary consistent with the list rather than reporting unrelated hidden diagnostics. Existing filter behavior and navigation ownership are unchanged.

**Disposition:** source-level summary implemented. Typography, width/wrapping and usability require GUI comparison against the SH-11 Messages references. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks were run.

## 2026-12-27 — Control/FBD canvas visual hierarchy

Improved the FBD projection itself: function-block cards now have a semantic header band separating instance identity from block type/definition status; nodes are graphically selectable; connections render as orthogonal routes rather than diagonal chords, with endpoint identity available in segment tooltips. The header uses canonical panel-surface and text tokens; connection strokes retain the Control connected-state style. Drag movement remains an intent committed through the existing Application callback. No Core/Application ownership or topology semantics were changed.

**Disposition:** source-level rendering correction integrated. Node selection affordance, port/label collision, routing density, contrast and viewport behavior require authorized GUI comparison against the Control/FBD SH-11 references. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks were run.

## 2026-12-27 — Control/FBD parallel connection routing

Added a per-block-pair visual lane allocator to the orthogonal connection renderer. Multiple connections between the same source and target blocks are assigned alternating horizontal midpoint offsets, reducing complete overlap of their route segments. The change is projection-only: canonical endpoint IDs, port IDs, connection records, topology and Application ownership are unchanged.

**Disposition:** source-level parallel-route separation implemented. Crossings with unrelated nets, dense fan-in/fan-out, feedback routes, close node spacing and viewport legibility remain GUI acceptance items. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks were run.

## 2026-12-27 — Control/FBD net routing correction

The previous FBD canvas used a fixed three-segment midpoint route. That geometry ignored intervening blocks and previously rendered nets, so connections could pass through blocks or accumulate into a visual mesh. Replaced it with the existing `ConnectionRouter` visibility-grid algorithm. Connections are processed in stable endpoint order; other block bounds are obstacles; earlier routes are supplied as `ExistingRoute` constraints with explicit source/target port identities. When no collision-free route can be found, the signal remains visible with a tooltip identifying the blocked automatic route, rather than being presented as a clean route.

This is not visual acceptance or a claim that all dense diagrams are now clean. Remaining SH-11 review includes fan-out readability, bus/junction conventions, route crossings, node placement, labels, zoom behavior and comparison against the actual 57 reference screens. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks were run.

## 2026-12-27 — SLD drawing clarity and route projection consistency

Two drawing-system corrections were applied. First, the minor grid is now rendered as low-emphasis points rather than a full line lattice; major grid lines remain visible as the primary alignment reference. GridSystem spacing, visibility controls and all snap coordinates are unchanged. Second, committed automatic SLD connections now use deterministic connection-ID ordering and pass previously rendered paths to ConnectionRouter as `ExistingRoute` values carrying the canonical source/target endpoint identities. The renderer now supplies the same viewport-scaled 5-unit obstacle clearance and 8-unit route clearance used by Simple Wire authoring, avoiding a mismatch between preview and committed projection. This does not prove every layout is collision-free: GUI review is still required for crowded feeder groups, insertion cases, rotated equipment, shared bus attachment points, labels and dense multi-terminal arrangements. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks were run.

**Deterministic reflow refinement:** committed SLD route projection now considers only earlier connections already processed in the current stable connection-ID pass. Reused earlier connections remain constraints; stale geometry from later connections in the prior frame is excluded. This makes the route pass deterministic rather than allowing previous-frame order/geometry to constrain the current projection.


### 2026-12-27 — SLD placement alignment assistance (PARTIAL)
- Added presentation-only alignment against visible committed Bus/equipment symbol centre-lines and edges during grid/free placement.
- Electrical object/terminal snaps retain precedence; alignment never manufactures endpoint identity or changes Core/Application state.
- Deterministic candidate ordering is based on registered-item order and anchor rank.
- Open: viewport-independent tolerance, visible alignment-guide feedback, collision/spacing assistance, 57-reference comparison and GUI acceptance.
- Verification: source fetch-back only; no tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks.


## ETAP-style SLD main-window arrangement — reference ordinal 8 (2026-12-28)

The newly supplied ETAP Load Flow Analysis screenshot is a direct main-window arrangement reference for the SLD-first desktop shell. Its visible hierarchy is: native title bar; compact menu row; two compact horizontal command/tool rows; narrow left engineering tool rail; dominant white SLD canvas; narrow right utility rail; and a minimal bottom status/scroll region. It does not show permanent Project Explorer, Inspector or Messages panes consuming the drawing width.

### GridForge source comparison and bounded correction
- Canonical shell ownership remains `MainWindow` + `ShellPlugin` + `WorkspaceRealizer` + `EngineeringEditorHost`; no second QMainWindow, dock policy, workspace manager or UI state authority is introduced.
- The SLD editor already has the menu/toolbar host, contextual toolbar, compact Tool Shelf, white canvas, and explicit Explorer/Inspector/Messages visibility controls. The existing Project/Equipment Explorer, Properties Inspector and Messages surfaces remain available and are not deleted.
- The prior first-use SLD definition exposed Explorer, Inspector and Messages simultaneously, and `SLDEditor` re-opened all three during initialization. This reduced the central drawing area compared with reference ordinal 8.
- Source correction on the dedicated continuation branch changes the SLD first-use defaults to hide Explorer, Inspector and Messages; the existing panel controls still reveal them. Selecting an engineering object may surface the Inspector contextually, and an explicit user visibility choice remains authoritative. Tool Settings and Overlay remain contextual. Other discipline workspaces are unchanged.

### Remaining visual parity work
- Implement/confirm a narrow right-side utility/action rail using existing canonical routed actions; do not duplicate ActionRouter or toolbar-plugin ownership.
- Reconcile exact top-row ordering and icon density across native menus, application toolbar, workspace navigation and contextual actions.
- Compare the reference's left/right rail widths, canvas margins, white drawing surface, document tabs, status/scroll behavior and responsive proportions against the actual GridForge GUI when authorized.
- Do not claim pixel-perfect equivalence from source inspection. SH-11 remains PARTIAL pending the remaining shell work and authorized GUI acceptance.


### SH-11 right-side utility rail — source implementation (2026-12-28)
- Added `MainWindow.configure_utility_rail()` and a narrow, fixed-width right-edge toolbar using the existing canonical `UIActionRouter`.
- SLD rail exposes zoom in/out, fit and shared view controls; Control, Protection and Studies expose the shared view controls only. Visibility is scoped to the active workspace and enabled/checked state is re-projected from the existing router.
- The composition root configures the rail; no duplicate command handlers, workspace manager, shell, or action authority is introduced.
- Source-level only. Toolbar glyph appearance, exact spacing/proportions and interactive GUI parity remain unverified. SH-11 remains PARTIAL.


### SH-11 two-row top command arrangement — source implementation (2026-12-28)
- The application/tool and workspace-navigation chrome remain on the first top row.
- Added a native toolbar break before the contextual toolbar so discipline-specific commands occupy the second top row.
- Navigation and contextual toolbars use compact 16px icon metrics and 34–38px height bounds; contextual action labels are concise, while full descriptions and shortcuts remain available through tooltips/status tips.
- All actions still dispatch through the canonical UIActionRouter. No duplicate action or toolbar authority is introduced.
- Icon artwork, actual text overflow, rendered density and proportions remain unverified pending authorized GUI comparison.


### SH-11 real engineering toolbar artwork — 2026-12-28
- Connected the MainWindow contextual toolbar and right utility rail to the composition root's existing ToolIconAdapter provider.
- Existing SLD tool actions are projected into the second toolbar row (excluding duplicate Select/Move/Wire); no new ToolDefinition or runtime tool is created.
- Equipment icons resolve through ToolDefinition.icon_id -> ToolIconAdapter -> SymbolRegistry -> PaletteSymbolAdapter -> QIcon; generic interaction glyphs remain only for explicitly generic tools. Non-tool action icon IDs use exact registry/generic resolution and unknown IDs remain iconless rather than guessing.
- Icon-bearing buttons use compact icon-first/icon-only presentation with accessible names/descriptions and existing router tooltips. Text remains for actions without artwork.
- No duplicate symbol catalogue, icon registry, ToolManager or command handler is introduced. Source-level only; rendered completeness/legibility and GUI parity remain unverified.


### SH-11 electrical tool grouping — 2026-12-28
- Equipment quick actions now follow the canonical `_TOOL_CATEGORY_ORDER` already applied by `contextual_tool_definitions()`; the composition root projects that ordered SLD definition sequence to existing `tool.sld.<tool_id>` action IDs.
- Native toolbar separators distinguish category groups. Categories present in the runtime tool set appear in this order: Drawing, Conductors, Switchgear, Transformers, Generation, Loads & Drives, Reactive Power, Energy Storage, Sources, Measurements, Protection, Placement.
- Each icon action retains its canonical title/accessibility description and router tooltip; category is exposed as presentation metadata and tooltip context.
- No duplicate taxonomy, tool catalogue or runtime authority is added. Source-only; visual density/overflow still requires GUI acceptance.


### SH-11 canonical icon coverage audit — 2026-12-28
- Audited the canonical built-in SLD symbol catalogue against concrete placement-tool identities and contextual_tool_definitions() icon policy.
- Exact tool-ID / symbol-ID identity is available for the catalogue-backed SLD equipment set: bus, line, cable, transformer, switch, breaker, disconnector, fuse, load, generator, synchronous_machine, motor, shunt, capacitor, reactor, solar, battery, grid, current_transformer, potential_transformer, cvt and relay.
- The catalogue registers renderer-neutral symbol definitions for these identities. ToolIconAdapter resolves only the declared icon ID; no fuzzy name matching or cross-equipment fallback is allowed.
- Standards boundary: availability in the built-in catalogue does not mean standards approval. IEC candidate records are in-review and geometry/terminal anchors unreviewed. Toolbar artwork is reusable engineering artwork, not a claim of verified IEC 60617 conformity.
- Battery tool implementation has no explicit SYMBOL_ID class constant, but the generic ToolDefinition policy declares the tool ID as icon ID; the matching battery catalogue entry exists. Keep this distinction documented rather than adding a second symbol mapping.
- Remaining gap is rendered GUI review for line weight, small-size legibility, optical balance, and standards-source validation. Do not create replacement drawings until a concrete visual defect and source reference are established.

[2026-12-28] SH-11 / duplicate pane-control reconciliation — consolidated Explorer, Inspector, Messages and Tool Shelf visibility controls into the canonical MainWindow right utility rail. Removed the duplicate SLD editor-header panel toggle set and removed pane/maximize toggles from the contextual toolbar's shared action list; contextual toolbar retains project undo/redo while the utility rail remains the single presentation surface for pane visibility/maximize. SLD region widgets, WorkspaceSurfaceHost visibility state, user preferences and UIActionRouter command dispatch remain authoritative and unchanged. No second dock manager or pane state was introduced. Source fetch-back only; no tests/imports/compilation/CI/workflows/startup/runtime/GUI checks. Visual verification remains pending.

[2026-12-28] SH-11 / duplicate diagnostics pane reconciliation — removed the second Library MessagesPanelWidget and its mirrored ApplicationEventMessagesProjection and ValidationProjection. Engineering feedback, routed Control/Protection diagnostics, action failures, targeted diagnostics and validation now have one Messages presentation/projection rather than being broadcast into duplicate SLD and Library message panes. Library workspace diagnostics region remains structural but is hidden by default and points users to the shared MainWindow Messages pane; no duplicate content widget is mounted. Removed obsolete Library diagnostics binding from ControlSurfaceHost. The single SLD Messages panel remains the authoritative diagnostics view. Source fetch-back only; no tests/imports/compilation/CI/workflows/startup/runtime/GUI checks.

[2026-12-28] SH-11 / legacy dock-wrapper reconciliation — confirmed Control Explorer is mounted once inside ControlEditor; Protection Explorer/Inspector are mounted once inside ProtectionEditor; Study Cases navigation is the Study Explorer while specialized results and authoring/commands are intentionally split into Study workspace results and Inspector functions. These are discipline/function-specific regions, not duplicate dock copies. All six built-in PanelsPlugin widgets (project, equipment, properties, element_list, messages, study_cases) are detached from legacy QDockWidget wrappers before Region hosting. Added a composition-time invariant that fails closed if any legacy panel dock remains after detachment, preventing hidden/restored duplicate dock surfaces. No engineering widget or capability removed. Source fetch-back only; no tests/imports/compilation/CI/workflows/startup/runtime/GUI checks.
[2026-12-28] SH-11 / compact engineering chrome — reduced workspace-navigation and contextual-toolbar heights/icon sizes; constrained the project status label and shortened visible status to project name plus save state while retaining full project identity/revision in tooltip and accessibility metadata. Added a first-row Project Commands strip using existing UIActionRouter routes for Save, project Undo and project Redo; removed project-level history actions from the discipline contextual toolbar. Project command enabled state refreshes from the canonical router. SLD, Control, Protection and Studies remain the primary engineering destinations; secondary Project/Libraries/Reports navigation remains available. Source fetch-back only; no tests/imports/compilation/CI/workflows/startup/runtime/GUI checks.
[2026-12-28] SH-11 / complete SLD pane visibility coverage — added canonical routed `view.toggle_tool_shelf` action and wired it through the action catalog, MainWindow utility rail, active-workspace enabled/checked projections and the existing `ControlSurfaceHost` region visibility API. Tool Shelf can now be independently hidden/restored instead of remaining a permanent left-side width tax; maximize/restore continues to preserve the pane visibility snapshot. Existing Explorer, Inspector, Messages and Tool Settings routes remain unchanged. Source fetch-back only; no tests/imports/compilation/CI/workflows/startup/runtime/GUI checks.
[2026-12-28] SH-11 / reference-aligned SLD pane composition — reviewed the 57-image reference archive and GridForge UI architecture/power-system diagram drawings. Recomposed the SLD body as a compact stacked left workstation column (Project Explorer above Tool Shelf), dominant central drawing canvas and independently collapsible right Inspector. Added a dedicated bottom splitter with independently hideable Elements and Messages panes; moved the existing Element List widget out of Explorer tabs into the bottom Elements pane. Added canonical UIActionRouter actions `view.toggle_tool_shelf` and `view.toggle_elements`, with active-workspace enabled/checked state and utility-rail presentation. Explorer and Inspector are visible by default, bottom Elements/Messages are hidden until requested, and editor maximize collapses all surrounding panes while preserving each pane's restore visibility and splitter proportions. Workspace preference persistence now recognizes SLD `left` and `bottom` splitters and migrates legacy four-column `body` sizes to the new three-column body. Utility rail uses short readable labels rather than platform-dependent glyphs. Source fetch-back/static inspection only; no tests/imports/compilation/CI/workflows/startup/runtime/GUI checks. Visual acceptance remains pending an actual application screenshot.


### SH-11 Modes menu consolidation — 2026-12-28
- Added a single native **Modes** menu containing **Edit Mode** and a **Study Mode** submenu with SLD, Control, Protection and Studies.
- Edit Mode invokes the existing SLD workspace activation route; Study Mode submenu entries reuse the same existing workspace-navigation callback.
- Removed SLD, Control, Protection and Studies from the persistent top navigation toolbar to avoid duplicate selectors. Project, Libraries and Reports remain separate focused destinations.
- Study Mode check state follows the active canonical workspace. No new workspace/action authority was added.
- Source-level implementation only; no tests/imports/compilation/CI/workflows/startup/runtime/GUI checks. Visual menu spacing and interaction acceptance remain pending.


### SH-11 VIS-WIRE-01 — committed-wire stale realization correction (2026-12-28)

- [x] On committed connection route/graphics realization failure, retire the previous visible route through the renderer's ownership-aware cleanup path.
- [x] Clear the obsolete render signature so a later synchronization retries realization instead of reusing a stale graphic.
- [x] Preserve the canonical Core connection, source/target endpoint identities and topology; report CONNECTION_REALIZATION_FAILED after retirement.
- [ ] Verify failed route calculation, failed graphics construction, snap/selection unregistration retry and subsequent successful synchronization in the authorized GUI/test tranche.
- **Disposition:** source correction integrated on the #2022 working branch; runtime/GUI acceptance remains open. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks were run.


### SH-11 SLD — VIS-WIRE-02 viewport-stable Simple Wire selection (2026-12-28)
- The visible wire pen remains independent from the interaction envelope. MouseEventAdapter now uses a fixed 6-DIP wire selection tolerance, broadens candidate discovery with an inverse-transform-derived scene rectangle, and applies the final nearest-route distance in viewport coordinates.
- Terminal acquisition and node stacking priority are unchanged. Distinct equally-near wire routes continue to fail closed rather than resolving by z-order or connection identity. The interaction result retains the original Core/draft connection and segment identities.
- **Disposition:** source implementation only. Validate low/high zoom, rotated/non-uniform viewport transforms, dense crossings, overlapping wires and high-DPI displays against the 57-reference SH-11 pack in an authorized GUI session. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks were run; SH-11 remains PARTIAL.


### SH-11 SLD — VIS-DRAW-03 preview/committed transform parity (2026-12-28)
- Found a rendering mismatch: committed EquipmentItem counter-reflects text primitives for readability, but transient SymbolPreviewItem previously drew text under the parent mirror transform, making preview labels/numbers appear mirrored.
- Updated SymbolPreviewItem to use the same mirror-state interpretation and local text-rectangle counter-reflection as EquipmentItem. X-only and combined X+Y states are handled consistently; symbol line/shape geometry remains mirrored.
- **Disposition:** source implementation only. Compare preview, persistent draft and committed symbol against the 57-reference SH-11 pack for no mirror, X, Y, X+Y, rotation combinations, label placement and terminal-anchor alignment. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks were run; SH-11 remains PARTIAL.


### SH-11 SLD — VIS-DRAW-05 Bus attachment transform parity (2026-12-28)
- Draft Bus presentation stores orientation in creation state; DraftSLDProjection exposes it as DraftSLDCanvasNode.rotation and SymbolPreviewItem applies it as the parent graphics transform. The Bus attachment definition previously consumed the same orientation, rotating local attachment anchors a second time before mapToScene applied the parent transform.
- Added one `_bus_attachment_definition()` path that retains local Bus span/cardinality but neutralizes definition orientation. Both endpoint marker creation and snap_points() use it; the parent transform applies orientation once to visible symbol and attachments.
- Committed BusItem / PresentationBootstrap paths remain unchanged.
- **Disposition:** source implementation only. Compare preview, placed authoring Bus and committed Bus at cardinal orientations and across attachment indices; confirm wire endpoint alignment against the 57-reference SH-11 pack. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks were run; SH-11 remains PARTIAL.


### SH-11 SLD — VIS-DRAW-04 symbol primitive bounds and clipping (2026-12-28)
- The built-in catalogue declares a 56×40 logical frame while several line primitives terminate at x=±28; their visible pen and committed line-selection stroker extend outside that frame. Preview, committed scene indexing and palette fitting previously used different outer bounds.
- Added SymbolDefinition.local_bounds: union of the declared frame, supported primitive geometry, paint-pen expansion and committed line-hit/antialias envelope. Committed and preview graphics now consume this same rectangle; PaletteSymbolAdapter fits and centers its pixmap using it as well.
- EquipmentItem.shape() remains the existing precise semantic hit path; symbol primitives, terminal anchors, catalogue IDs and Core/endpoint identity are unchanged.
- **Disposition:** source implementation only. Compare all built-in and selected variants at palette, placement preview and committed canvas sizes, including high-DPI, text glyphs, line caps, selection and obstacle spacing. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks were run; SH-11 remains PARTIAL.


### SH-11 mode-aware SLD authoring surface — 2026-12-28

- The SLD Tool Shelf and Tool Settings are now projected from the Application-owned Edit/Study mode.
- Study Mode disables these authoring-only controls while preserving the drawing canvas, equipment selection/navigation, Project Explorer and Inspector for read-only inspection.
- This is an interaction-policy requirement complementary to the reference layout; it does not claim pixel-level visual parity.
- Source fetch-back only. Confirm disabled-state legibility, available inspection/navigation actions and all responsive layouts in an authorized GUI session. SH-11 remains PARTIAL.


### SH-11 SLD — VIS-DRAW-01 annotation clearance from equipment and wires (2026-12-29)

- Visible committed/draft equipment, committed connections, draft connections and phase-domain overlay segments now participate in transient annotation collision avoidance using realized scene bounds plus clearance.
- Each annotation excludes only its own equipment symbol; wires are never excluded by annotation ownership. Hidden layers do not obstruct visible labels. Higher-priority labels remain obstacles.
- Existing priority, density, zoom and scale-down/hide behavior are retained. No persisted annotation coordinates, equipment/endpoint identities, route ownership, Core topology or engineering geometry are changed.
- Source fetch-back only. Dense layouts, terminal-block labels, viewport-edge clipping, zoom/high-DPI and rendered GUI acceptance remain open. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks; SH-11 remains PARTIAL.


### SH-11 SLD — VIS-DRAW-01 viewport-edge annotation containment (2026-12-29)

- The renderer derives the visible scene rectangle from the active NavigationController's GraphicsView viewport. Reflow is refreshed after horizontal/vertical scrolling, zoom changes and GraphicsView resize notifications.
- Non-selectable annotation graphics are reset to their engineer-authored base coordinates for each layout pass, then receive only a transient presentation translation when their bounds would cross the viewport's six-pixel interior margin. Selectable terminal-block labels are never translated by reflow because their drag-to-commit path must retain the authored position; they are scaled within the existing 1.0-to-0.6 ladder or hidden until the viewport contains them. Collision checks are repeated after any translation.
- If no candidate fits inside the viewport and clears other visible equipment, wires and higher-priority labels, the label is hidden until a later viewport change makes it fit. No SLD document coordinates or terminal-block layout offsets are written by reflow.
- This corrects renderer-side clipping/overflow behavior in source. Dense edge cases, selectable terminal-block drag/commit behavior, resize/pan/zoom transitions and high-DPI visual acceptance remain open. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks were run; SH-11 remains PARTIAL.
