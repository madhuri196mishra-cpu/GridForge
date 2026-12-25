# SH-11 — 57-image reference-to-screen family matrix

**Status:** preliminary visual-family inventory; not a screen-by-screen product comparison.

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
| 35 | 36 | Control / ladder / logic | 35 is the Control/logic canvas; 36 is the same payload and must not also inflate Protection or Project/Library counts. |
| 51 | 52 | Studies / transient / analytical plots | 52 is an alias of 51; count one study-results reference. |
- Review method: five contact sheets, with all 54 unique images visually inspected at contact-sheet scale.
- Archive filenames are opaque generated names; ordinal numbers below refer to the archive's stable sorted extraction order for this review, not original `chart-N` names.
- Contact-sheet scale is sufficient to classify broad screen families, but not to verify small labels, detailed control states, typography, or exact interaction behavior.

## Preliminary reference families

| Family | Unique image ordinals | Visual evidence represented | GridForge source surface to compare | Current source inventory | Status |
|---|---|---|---|---|---|
| Electrical SLD / network modelling | 4, 6, 8, 13, 26, 46 | Single-line/network diagrams, electrical topology canvases, equipment/property sidebars, project tree and symbol/library areas | `ui/editors/sld/sld_editor.py`, `ui/canvas/graphics_view.py`, `ui/editors/common/tool_shelf.py`, `ui/panels/default_panels.py`, `ui/main_window.py` | Four-region SLD editor, canonical ToolShelf, Project/Equipment Explorer tabs, Properties Inspector and Messages/diagnostics are present in source; detailed GUI comparison not performed | INDIVIDUAL REFERENCE MAPPING STARTED; GUI COMPARISON OPEN |
| Protection settings / logic / TCC / coordination | 3, 5, 12, 15, 16, 17, 28, 38, 41, 42, 47, 50, 54 | Relay setting tables, grading matrices, time-current curves, coordination plots and protection reports | `ui/protection/protection_workspace.py`, `ui/protection/protection_engineering_panels.py` | Protection workspace, Function Catalogue, TCC and Coordination panels inventoried and spacing-tokenized | NOT COMPARED SCREEN-BY-SCREEN |
| Control / ladder / function-block logic | 1, 11, 14, 35, 44, 49, 57 | Ladder rungs, function-block diagrams, logic networks, control authoring and execution/monitoring surfaces | `ui/control/control_workspace.py`, `ui/control/control_toolbar.py` and Control canvas/panel composition | Control workspace source surface exists; token work covers toolbar and inspector/canvas bounds | NOT COMPARED SCREEN-BY-SCREEN |
| Studies / transient / analytical plots | 7, 20, 23, 27, 31, 43, 45, 51 | Study result windows, transient waveform plots, simulation playback/result views | `ui/workspace/engineering_workspace_tabs.py`, `ui/panels/transient_result_view.py`, study result panels | Results/transient layouts inventoried; shared spacing and chart-height tokens present | NOT COMPARED SCREEN-BY-SCREEN |
| Project, library, result tables and reports | 10, 21, 25, 29, 33, 37, 48, 53 | Equipment/library catalogues, project lists, tabular study/protection results, reports, administration/configuration and dense editor panels | `ui/workspace/engineering_workspace_tabs.py`, `ui/panels/study_cases_panel.py`, `ui/panels/default_panels.py`, report/catalogue and library panels | Relevant workspace/panel sources exist; some table and report surfaces already use shared tokens | NOT COMPARED SCREEN-BY-SCREEN |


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

- 2 and 18 are ladder/logic authoring screens; 32 is a function-block/logic screen; 35 is a control/logic canvas; 44 and 49 are PLC/function-block logic editors. These belong to Control, not SLD. Ordinal 52 duplicates ordinal 51 by the archive SHA-256 inventory and is counted only once.
- 22 is user/role administration; 31 is a merge-elements/catalogue administration dialog; 29 is a short-circuit report; 40 is an analytical dashboard; 50 is a protection coordination/TCC comparison. These are not SLD editor references. Ordinal 38 is a Protection Logic editor, not a multi-window SLD; ordinal 24 is a 3D cabinet/panel design with embedded drawings, not a compact/mobile SLD screen.
- 24 and 39 are 3D electrical cabinet/panel-wiring environments. They are related electrical design, but are not treated as direct SLD editor references.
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
| Protection settings / relay tables / coordination curves — 3, 5, 9, 12, 16, 17, 27, 28, 34, 41, 45, 51 (51/52 are an exact duplicate pair) | `ui/protection/protection_workspace.py`; `ui/protection/protection_engineering_panels.py`; Protection Function Authoring, ANSI catalogue and coordination/TCC composition within the current Protection UI source | Protection workspace minimum canvas height uses `protection_canvas_min_height_px`; Inspector/form spacing uses canonical `space_sm_px`; TCC chart and coordination plot use named 260 px / 280 px tokens. No remaining non-zero layout spacing or chart-height literal was found in the two principal Protection composition modules inspected. | SOURCE INVENTORY RECONCILED; no speculative geometry changes. Individual visual comparison remains open. |
| Study result / transient analytical plots — 7, 23, 43 | `ui/workspace/engineering_workspace_tabs.py`; `ui/panels/transient_result_view.py`; `ui/panels/study_cases_panel.py` | Results, archive, comparison, execution catalog and report layouts already use shared spacing. Power-flow/transient charts and transient boundary table already use named height tokens. Four remaining Study Case authoring list/event dimensions were found and migrated to semantic tokens with their original values (three 100 px maximum heights; one 92 px minimum height). | SOURCE DIMENSION CORRECTION INTEGRATED; no result data, study semantics, playback or interaction changes. |
| Project/library/result/report views — 10, 21, 25, 30, 33, 36, 37, 48, 53 | `ReportsWorkspaceView` and supporting result/catalogue composition in `ui/workspace/engineering_workspace_tabs.py`; Study Case authoring in `ui/panels/study_cases_panel.py`; shared Project/Equipment/Properties panels in `ui/panels/default_panels.py` | Engineering Reports is a ReportsWorkspaceView within the shared workspace-tabs module, not a separate `ui/reports/reports_workspace_view.py` file. Its layout and report action rows already use canonical StyleTokens. Project/Equipment/Properties and commit-diagnostic surfaces also use shared tokens. | SOURCE INVENTORY RECONCILED; no further source discrepancy justified a code change in report composition. Report lineage/retention and functional lifecycle are separate workstreams, not visual-token findings. |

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
| RETAIN lifecycle and expression-level variable resolution | OPEN — not claimed implemented |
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


## SH-11 — FBD RETAIN project-package persistence (2026-12-25; source-only)

- Root PR #2056 is now merged into #2022; FBD canvas drag source contribution is integrated. GUI drag feel, hit testing, connection redraw and rejection rollback remain unverified.
- The FBD runtime resolves un-driven variable values by explicit scan input → current retained value → authored initial value. ControlEngine owns retained variable values between scans and exposes a detached, contract-reconciled snapshot plus validated restore API.
- New Application contract ControlRuntimeStateSnapshot persists only explicitly RETAIN-bound FBD variable values. Its provenance includes project ID, source activation generation, FBD document ID and canonical Control configuration digest. Package load/save rejects foreign-project, stale-configuration, wrong-document, non-RETAIN, constant, unbound or IEC-type-invalid values.
- The optional control_runtime_state member is backward-compatible for existing schema-12 packages. Activation restores values only after the candidate Control runtime is configured; failed activation restores the prior runtime and its previous in-memory RETAIN values. Clone/fork deliberately drops the snapshot.
- Save capture uses the Application execution lock. The existing project-lifecycle post-write snapshot comparison prevents a concurrently changed Control runtime snapshot from being accepted as the saved baseline.

**Still open:** actual save/close/reopen and interrupted-save acceptance; full IEC function-block instance-memory RETAIN semantics; expression-level variable resolution; concurrent-editor conflict semantics; 57-image rendered comparison and authorized GUI acceptance. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run.
