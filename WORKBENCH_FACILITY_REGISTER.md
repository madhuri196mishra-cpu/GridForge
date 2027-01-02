# GridForge V2 — Master Workbench Facility and Acceptance Register

**Assessment date:** 2026-12-17  
**Assessment baseline:** `SubhenduMishra29/GridForge`, PR #1696 head `c1c9b778636aa473198bbdc77217434a85670ac1` (fetched 2026-12-17)  
**Working repository:** `madhuri196mishra-cpu/GridForge`  
**PR:** #1788 — Draft; documentation/traceability only  
**Purpose:** Scoped facility inventory, implementation traceability and acceptance-status ledger. This is not an exhaustive repository audit or a release-readiness certificate.

## 0. Current-baseline reconciliation

This revision supersedes the prior assessment against `d29b8d6f8561b4fc222ccd4a10d289253eef588c`. The register is refreshed against the exact #1696 head above. The authoritative #1696 diff at that head contains 126 changed files across Core, Application, UI, persistence and focused regressions; this register deliberately assesses workbench facilities and named source/documentation evidence only.

**Merged contributions included in the baseline:**
- **#1777** merged into the workbench line: Studies/Results authoring and execution surfaces, archive verification/search, comparison/export provenance, Control lifecycle/feedback preservation, and Protection scenario-correlated measurement and relay-input evidence. Protection Study evaluation remains explicitly non-operating.
- **#1780** merged into the workbench line: diagnostic target allowlisting and canonical renderer identity resolution, fail-closed stale/ambiguous navigation, Element List token search and canonical selection synchronization, and Application-projected Inspector parameter grouping.
- **#1778** was closed without merge; do not count its branch as integrated independently. Relevant Explorer/diagnostic changes were reconciled through #1780. The current #1696 source also records document-tab keyboard activation and Save/Save As/dirty-state routing; these remain source-present pending interactive persistence acceptance.

**Current #1696 ownership boundary:** PR #1696 remains the shared Engineering Workbench integration target. This register does not create separate product-delivery ownership for Control, Protection, Studies or Results. Discipline implementation workstreams contribute selectively into #1696; the #1696 implementation agent retains product-code ownership. This PR owns only this register and `Modification_Register.txt`.

**Verification boundary:** static GitHub source/diff and register review only. No tests, imports, CI/workflows, startup, runtime, Qt or GUI checks were run. No engineering, visual, persistence or interactive acceptance is claimed.

## 1. Status vocabulary and acceptance rules

| Classification | Meaning |
|---|---|
| **IMPLEMENTED IN SOURCE** | Relevant implementation is identified in the assessed source/baseline. This is not evidence of correct end-to-end behavior. |
| **PARTIALLY IMPLEMENTED** | A vertical slice or subset exists; material workflow, coverage or integration remains outstanding. |
| **STATICALLY REVIEWED** | The named source/contract was inspected statically for this assessment; no execution is implied. |
| **AUTHORED BUT UNEXECUTED** | Regression/test or verification material exists, but execution is explicitly not claimed. |
| **INTERACTIVE/ENGINEERING ACCEPTANCE PENDING** | GUI, engineer-journey, calculation, persistence or discipline-owner acceptance has not been evidenced. |
| **NOT IMPLEMENTED** | No complete implementation was established in the scoped evidence. |
| **FOLLOW-ON SCOPE** | Deliberately separate future/product scope; not a claim that a partial foundation is complete. |

A facility may carry more than one classification, e.g. `IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING`. A widget, class, service, command, test file, documentation entry or static fetch-back alone never establishes acceptance.

For every facility, the register records architectural owner, source evidence, implementation classification, dependencies, outstanding work, acceptance evidence required and responsible implementation workstream. "Acceptance evidence" means evidence still required unless explicitly marked as already observed.

## 2. Product-wide shell and project facilities

| ID | Facility / function | Architectural ownership | Source location / evidence | Implementation status | Dependencies | Outstanding work | Acceptance evidence required | Responsible implementation workstream |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| WB-001 | Unified application shell and discipline navigation | Application (lifecycle/commands) + UI (workbench presentation) | `ui/workspace/engineering_workspace_tabs.py`, `workspace_defaults.py` | PARTIALLY IMPLEMENTED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical project/revision context; Application lifecycle/command services; shared selection and document identity | Demonstrate SLD/Control/Protection/Studies switching with active project, document and selection continuity. | Required: Demonstrate SLD/Control/Protection/Studies switching with active project, document and selection continuity. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 shared workbench shell |
| WB-002 | Project create/open/activate | Application (lifecycle/commands) + UI (workbench presentation) | `ui/workspace/project_workspace.py`, project lifecycle/Application adapters | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical project/revision context; Application lifecycle/command services; shared selection and document identity | New/open/activate journey with failure rollback and identity checks. | Required: New/open/activate journey with failure rollback and identity checks. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 shared workbench shell |
| WB-003 | Project save / Save As / dirty state | Application (lifecycle/commands) + UI (workbench presentation) | Project workspace adapter and SLD lifecycle | PARTIALLY IMPLEMENTED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical project/revision context; Application lifecycle/command services; shared selection and document identity | Verify dirty tracking, Save/Save As, cancellation, reopen and revision preservation. | Required: Verify dirty tracking, Save/Save As, cancellation, reopen and revision preservation. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 shared workbench shell |
| WB-004 | Project/revision/save-state chrome | Application (lifecycle/commands) + UI (workbench presentation) | Integration plan shared-shell contract | PARTIALLY IMPLEMENTED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical project/revision context; Application lifecycle/command services; shared selection and document identity | Visible, accurate project identity, active revision and save status across every workspace. | Required: Visible, accurate project identity, active revision and save status across every workspace. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 shared workbench shell |
| WB-005 | SLD multi-document tabs and lifecycle | Application (lifecycle/commands) + UI (workbench presentation) | `ui/editors/sld/sld_document_tabs.py`, DocumentManager | PARTIALLY IMPLEMENTED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical project/revision context; Application lifecycle/command services; shared selection and document identity | Mouse/keyboard activation, reorder, close Save/Don't Save/Cancel, reopen and active-document continuity. | Required: Mouse/keyboard activation, reorder, close Save/Don't Save/Cancel, reopen and active-document continuity. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 shared workbench shell |
| WB-006 | Command palette / action discovery | Application (lifecycle/commands) + UI (workbench presentation) | `ui/core/action_catalog.py`, `ui/dialogs/command_palette.py` | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical project/revision context; Application lifecycle/command services; shared selection and document identity | Verify search ranking, shortcut display, disabled state, keyboard navigation and canonical router dispatch. | Required: Verify search ranking, shortcut display, disabled state, keyboard navigation and canonical router dispatch. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 shared workbench shell |
| WB-007 | Searchable canonical Tool Shelf | Application (lifecycle/commands) + UI (workbench presentation) | `ui/editors/common/tool_shelf.py`, ToolDefinition/UIActionRouter | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical project/revision context; Application lifecycle/command services; shared selection and document identity | Verify search, clear, empty state, shortcuts/capabilities, tool activation and editor scoping. | Required: Verify search, clear, empty state, shortcuts/capabilities, tool activation and editor scoping. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 shared workbench shell |
| WB-008 | Workspace layout resize/show/hide | Application (lifecycle/commands) + UI (workbench presentation) | ControlSurfaceHost and SLD/Control/Protection/Study/Library editor region APIs | PARTIALLY IMPLEMENTED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical project/revision context; shared editor IDs; per-editor canonical Region widgets and splitter state | Common region visibility now routes through one host contract; Control/Protection/Study use canonical region widgets, while SLD/Libraries retain editor-owned visibility methods. Remaining: verify every region and splitter, independent resizing, hide/restore, maximize/restore and representative window sizes in GUI journeys. | Required: Execute splitter and visibility interactions at representative window sizes. Static source/fetch-back only; no test, CI, runtime or GUI acceptance executed. | #1696 shared workbench shell |
| WB-009 | Workspace customization/persisted layouts | Application (lifecycle/commands) + UI (workbench presentation) | ui/workspace/workspace_preference_store.py, workspace_controller.py, workspace_realizer.py, main.py and all five canonical editor preference adapters | PARTIALLY IMPLEMENTED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical workspace IDs; validated per-workspace preferences; editor splitter/visibility capture and restore | QSettings-backed, schema-validated persistence of per-workspace region visibility and splitter sizes is wired into the composition root. All five canonical editors expose splitter/visibility capture/apply paths; Control/Protection/Study signal user region changes through the shared host fallback, and Libraries now emits visibility/splitter preference signals. Remaining: confirm all editor regions/splitters, resize behavior across window sizes/displays, maximize/focus persistence if required, reset semantics and save/reopen GUI acceptance. | Required: Verify splitters and visibility survive workspace switches and application restart; verify incompatible settings fail safely and reset to canonical defaults. Static source/fetch-back only; no test, CI, runtime or GUI acceptance executed. | #1696 shared workbench shell |
| WB-010 | Application-wide keyboard shortcuts/accessibility | Application (lifecycle/commands) + UI (workbench presentation) | ui/main_window.py, ui/editors/common/tool_shelf.py, action catalog and SLD editor shortcut paths; SH-10 | PARTIALLY IMPLEMENTED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical project/revision context; Application lifecycle/command services; shared selection and document identity | Workspace navigation has accessible toolbar metadata, keyboard focus and Alt+1 through Alt+7 shortcuts; Tool Shelf search and buttons participate in keyboard focus and expose tool names/descriptions. Remaining: complete focus order and accessible labeling across dialogs, trees, tabs, Inspector, Diagnostics and menus; resolve shortcut collisions/context; keyboard-only and screen-reader acceptance. | Required: Keyboard-only navigation, focus order, accessible names, shortcut conflicts and disabled actions. Static source/fetch-back only; no test, CI, runtime or GUI acceptance executed. | #1696 shared workbench shell |
| WB-011 | Help / contextual help | Application (lifecycle/commands) + UI (workbench presentation) | Help/Command Palette action is in the action catalog | PARTIALLY IMPLEMENTED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical project/revision context; Application lifecycle/command services; shared selection and document identity | Demonstrate usable help content, contextual routing and versioned references. | Required: Demonstrate usable help content, contextual routing and versioned references. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 shared workbench shell |
| WB-012 | Messages, diagnostics and status | Application (lifecycle/commands) + UI (workbench presentation) | `ui/panels/messages_panel.py`, validation projections and status widgets | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical project/revision context; Application lifecycle/command services; shared selection and document identity | Verify severity, target identity, navigation, stale-target behavior and refresh. | Required: Verify severity, target identity, navigation, stale-target behavior and refresh. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 shared workbench shell |
| WB-013 | Shared selection and cross-workspace navigation | Application (lifecycle/commands) + UI (workbench presentation) | `ui/core/selection_manager.py`, `ui/projection/selection_projection_coordinator.py` | PARTIALLY IMPLEMENTED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical project/revision context; Application lifecycle/command services; shared selection and document identity | Exercise selection from each discipline, stale identity clearing and project switch. | Required: Exercise selection from each discipline, stale identity clearing and project switch. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 shared workbench shell |
| WB-014 | Undo/redo and transaction history | Application (lifecycle/commands) + UI (workbench presentation) | Application CommandManager and discipline commands | PARTIALLY IMPLEMENTED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical project/revision context; Application lifecycle/command services; shared selection and document identity | Verify each supported edit, rollback, cross-view refresh and save/reopen behavior. | Required: Verify each supported edit, rollback, cross-view refresh and save/reopen behavior. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 shared workbench shell |
| WB-015 | User roles, permissions and audit identity | Application (lifecycle/commands) + UI (workbench presentation) | Not established in inspected workbench source | NOT IMPLEMENTED | Canonical project/revision context; Application lifecycle/command services; shared selection and document identity | Define authorization model and engineer-facing audit attribution before claiming multi-user readiness. | Required: Define authorization model and engineer-facing audit attribution before claiming multi-user readiness. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 shared workbench shell |

## 3. SLD electrical-system design

| ID | Facility / function | Architectural ownership | Source location / evidence | Implementation status | Dependencies | Outstanding work | Acceptance evidence required | Responsible implementation workstream |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SLD-001 | Equipment library, categories and search | Core (engineering truth) + Application (commands/transactions/read models) + UI (authoring/rendering) | `ui/panels/default_panels.py` | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical equipment/terminal/topology identity; Application command and projection boundary; project/document revision | Verify catalog coverage, search/filter, symbol variants and placement. | Required: Verify catalog coverage, search/filter, symbol variants and placement. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 SLD workbench |
| SLD-002 | Equipment placement and draft lifecycle | Core (engineering truth) + Application (commands/transactions/read models) + UI (authoring/rendering) | SLD tool/controller/Application draft path | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical equipment/terminal/topology identity; Application command and projection boundary; project/document revision | Place each supported equipment family; verify commit, cancel, rollback and identity. | Required: Place each supported equipment family; verify commit, cancel, rollback and identity. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 SLD workbench |
| SLD-003 | Select, move, rotate and transform | Core (engineering truth) + Application (commands/transactions/read models) + UI (authoring/rendering) | `ui/tools/select_tool.py` and SLD editor | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical equipment/terminal/topology identity; Application command and projection boundary; project/document revision | Verify snapping, transform persistence, selection and undo/redo. | Required: Verify snapping, transform persistence, selection and undo/redo. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 SLD workbench |
| SLD-004 | Bus, terminal and wire authoring | Core (engineering truth) + Application (commands/transactions/read models) + UI (authoring/rendering) | `ui/tools/wire_tool.py`, connection services | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical equipment/terminal/topology identity; Application command and projection boundary; project/document revision | Verify terminal-aware snapping and Bus–Breaker–Bus topologies. | Required: Verify terminal-aware snapping and Bus–Breaker–Bus topologies. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 SLD workbench |
| SLD-005 | Wire routing modes and reconnect | Core (engineering truth) + Application (commands/transactions/read models) + UI (authoring/rendering) | Wire tool, route edit controller and draft reconnect | PARTIALLY IMPLEMENTED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical equipment/terminal/topology identity; Application command and projection boundary; project/document revision | Verify direct/orthogonal/manual routing, reconnect, stale context and topology preservation. | Required: Verify direct/orthogonal/manual routing, reconnect, stale context and topology preservation. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 SLD workbench |
| SLD-006 | Series equipment insertion | Core (engineering truth) + Application (commands/transactions/read models) + UI (authoring/rendering) | `ui/tools/electrical_insertion_tool.py`, insertion services | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical equipment/terminal/topology identity; Application command and projection boundary; project/document revision | Verify first/middle/last segment, terminal anchors, rollback and geometry. | Required: Verify first/middle/last segment, terminal anchors, rollback and geometry. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 SLD workbench |
| SLD-007 | PT/CVT shunt insertion and secondary circuit | Core (engineering truth) + Application (commands/transactions/read models) + UI (authoring/rendering) | PT/CVT insertion and secondary circuit panel | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical equipment/terminal/topology identity; Application command and projection boundary; project/document revision | Verify topology, primary/secondary terminal mapping, wiring and diagnostics. | Required: Verify topology, primary/secondary terminal mapping, wiring and diagnostics. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 SLD workbench |
| SLD-008 | Equipment Properties Inspector | Core (engineering truth) + Application (commands/transactions/read models) + UI (authoring/rendering) | `ui/panels/default_panels.py`, Application read models | PARTIALLY IMPLEMENTED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical equipment/terminal/topology identity; Application command and projection boundary; project/document revision | Verify ratings, parameters, validation feedback, apply/cancel and read-model refresh. | Required: Verify ratings, parameters, validation feedback, apply/cancel and read-model refresh. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 SLD workbench |
| SLD-009 | Terminal inventory/connectivity Inspector | Core (engineering truth) + Application (commands/transactions/read models) + UI (authoring/rendering) | Application element read models | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical equipment/terminal/topology identity; Application command and projection boundary; project/document revision | Verify terminal roles, connectivity and canonical identity across edits. | Required: Verify terminal roles, connectivity and canonical identity across edits. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 SLD workbench |
| SLD-010 | Element List, Layers and Explorer | Core (engineering truth) + Application (commands/transactions/read models) + UI (authoring/rendering) | `ui/panels/element_list_panel.py`, default panels | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical equipment/terminal/topology identity; Application command and projection boundary; project/document revision | Verify search, visibility, selection synchronization and project changes. | Required: Verify search, visibility, selection synchronization and project changes. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 SLD workbench |
| SLD-011 | Data annotations and symbol variants | Core (engineering truth) + Application (commands/transactions/read models) + UI (authoring/rendering) | Default panels and SLD annotation controls | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical equipment/terminal/topology identity; Application command and projection boundary; project/document revision | Verify authoring, approval constraints, persistence and rendered output. | Required: Verify authoring, approval constraints, persistence and rendered output. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 SLD workbench |
| SLD-012 | Validation and diagnostic navigation | Core (engineering truth) + Application (commands/transactions/read models) + UI (authoring/rendering) | `ui/projection/validation_projection.py`, messages panel | PARTIALLY IMPLEMENTED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical equipment/terminal/topology identity; Application command and projection boundary; project/document revision | Verify node/connection identity resolution and fail-closed stale/ambiguous targets. | Required: Verify node/connection identity resolution and fail-closed stale/ambiguous targets. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 SLD workbench |
| SLD-013 | SLD document save/reopen and switching | Core (engineering truth) + Application (commands/transactions/read models) + UI (authoring/rendering) | DocumentManager and project persistence | PARTIALLY IMPLEMENTED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical equipment/terminal/topology identity; Application command and projection boundary; project/document revision | Verify document content, order, active ID, selection and projection after reopen. | Required: Verify document content, order, active ID, selection and projection after reopen. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 SLD workbench |
| SLD-014 | Print, page setup and drawing sheets | Core (engineering truth) + Application (commands/transactions/read models) + UI (authoring/rendering) | Not established by current closeout register | NOT IMPLEMENTED | Canonical equipment/terminal/topology identity; Application command and projection boundary; project/document revision | Define sheet/page setup, print preview, scaling, title blocks and output acceptance. | Required: Define sheet/page setup, print preview, scaling, title blocks and output acceptance. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 SLD workbench |
| SLD-015 | SLD visual reference acceptance | Core (engineering truth) + Application (commands/transactions/read models) + UI (authoring/rendering) | `audit/SLD_CLOSEOUT_REGISTER.md` | NOT IMPLEMENTED | Canonical equipment/terminal/topology identity; Application command and projection boundary; project/document revision | Side-by-side GUI review at representative sizes; record accepted reference scenarios. | Required: Side-by-side GUI review at representative sizes; record accepted reference scenarios. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 SLD workbench |

## 4. Control and automation engineering

| ID | Facility / function | Architectural ownership | Source location / evidence | Implementation status | Dependencies | Outstanding work | Acceptance evidence required | Responsible implementation workstream |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| CTL-001 | Control workspace and shared shell integration | Core (control model/semantics) + Application (execution/validation/evidence) + UI (editor/debug presentation) | `ui/control/control_workspace.py`, `control_surface_host.py` | PARTIALLY IMPLEMENTED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Shared project/revision; canonical equipment and MeasurementChannel identities; Application execution/arbitration boundary | Verify workspace activation and shared context with SLD/Protection/Studies. | Required: Verify workspace activation and shared context with SLD/Protection/Studies. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Control workbench |
| CTL-002 | Ladder Diagram editor | Core (control model/semantics) + Application (execution/validation/evidence) + UI (editor/debug presentation) | `core/control/logic/ladder.py`, `ui/control/ladder/` | PARTIALLY IMPLEMENTED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Shared project/revision; canonical equipment and MeasurementChannel identities; Application execution/arbitration boundary | Complete graphical authoring, validation, persistence and execution journey. | Required: Complete graphical authoring, validation, persistence and execution journey. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Control workbench |
| CTL-003 | Ladder toolbar and command routing | Core (control model/semantics) + Application (execution/validation/evidence) + UI (editor/debug presentation) | `ui/control/control_toolbar.py`, Application handlers | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Shared project/revision; canonical equipment and MeasurementChannel identities; Application execution/arbitration boundary | Verify all tools, enabled states, shortcuts and command dispatch. | Required: Verify all tools, enabled states, shortcuts and command dispatch. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Control workbench |
| CTL-004 | Ladder Execute Cycle | Core (control model/semantics) + Application (execution/validation/evidence) + UI (editor/debug presentation) | `core/application/control_cycle.py` and Control workspace | PARTIALLY IMPLEMENTED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Shared project/revision; canonical equipment and MeasurementChannel identities; Application execution/arbitration boundary | Complete run/step/stop/reset lifecycle and time semantics. | Required: Complete run/step/stop/reset lifecycle and time semantics. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Control workbench |
| CTL-005 | Control Inspector and status | Core (control model/semantics) + Application (execution/validation/evidence) + UI (editor/debug presentation) | `ui/control/control_inspector.py`, `control_status_bar.py` | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Shared project/revision; canonical equipment and MeasurementChannel identities; Application execution/arbitration boundary | Verify selected element properties, live values, errors and refresh. | Required: Verify selected element properties, live values, errors and refresh. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Control workbench |
| CTL-006 | Function Block Diagram (FBD) | Core (control model/semantics) + Application (execution/validation/evidence) + UI (editor/debug presentation) | Not established in Control completion register | FOLLOW-ON SCOPE | Shared project/revision; canonical equipment and MeasurementChannel identities; Application execution/arbitration boundary | Native typed blocks/ports, wiring, validation, execution and persistence. | Required: Native typed blocks/ports, wiring, validation, execution and persistence. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Control workbench |
| CTL-007 | Continuous Function Chart (CFC) | Core (control model/semantics) + Application (execution/validation/evidence) + UI (editor/debug presentation) | Not established in Control completion register | FOLLOW-ON SCOPE | Shared project/revision; canonical equipment and MeasurementChannel identities; Application execution/arbitration boundary | Native function network, deterministic execution and debugging. | Required: Native function network, deterministic execution and debugging. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Control workbench |
| CTL-008 | Structured Text (ST) | Core (control model/semantics) + Application (execution/validation/evidence) + UI (editor/debug presentation) | Not established in Control completion register | FOLLOW-ON SCOPE | Shared project/revision; canonical equipment and MeasurementChannel identities; Application execution/arbitration boundary | Typed editor, parser, diagnostics, semantic validation and controlled execution. | Required: Typed editor, parser, diagnostics, semantic validation and controlled execution. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Control workbench |
| CTL-009 | Sequential Function Chart (SFC) | Core (control model/semantics) + Application (execution/validation/evidence) + UI (editor/debug presentation) | Not established in Control completion register | FOLLOW-ON SCOPE | Shared project/revision; canonical equipment and MeasurementChannel identities; Application execution/arbitration boundary | Steps, transitions, guards, actions and deterministic sequencing. | Required: Steps, transitions, guards, actions and deterministic sequencing. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Control workbench |
| CTL-010 | I/O and MeasurementChannel mapping | Core (control model/semantics) + Application (execution/validation/evidence) + UI (editor/debug presentation) | Measurement channel services and Control integration | PARTIALLY IMPLEMENTED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Shared project/revision; canonical equipment and MeasurementChannel identities; Application execution/arbitration boundary | End-to-end source/destination identity, quality, units and stale-binding behavior. | Required: End-to-end source/destination identity, quality, units and stale-binding behavior. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Control workbench |
| CTL-011 | Debugging / trace / breakpoints | Core (control model/semantics) + Application (execution/validation/evidence) + UI (editor/debug presentation) | Control completion register | NOT IMPLEMENTED | Shared project/revision; canonical equipment and MeasurementChannel identities; Application execution/arbitration boundary | Live state, trace history, stepping, breakpoints and provenance. | Required: Live state, trace history, stepping, breakpoints and provenance. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Control workbench |
| CTL-012 | Force/override policy | Core (control model/semantics) + Application (execution/validation/evidence) + UI (editor/debug presentation) | Not established | NOT IMPLEMENTED | Shared project/revision; canonical equipment and MeasurementChannel identities; Application execution/arbitration boundary | Define safe authorization, scope, expiry and audit before implementation. | Required: Define safe authorization, scope, expiry and audit before implementation. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Control workbench |
| CTL-013 | Control persistence and project lifecycle | Core (control model/semantics) + Application (execution/validation/evidence) + UI (editor/debug presentation) | Control completion register | PARTIALLY IMPLEMENTED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Shared project/revision; canonical equipment and MeasurementChannel identities; Application execution/arbitration boundary | Save/reopen, schema migration, revision binding and rollback. | Required: Save/reopen, schema migration, revision binding and rollback. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Control workbench |
| CTL-014 | Standards conformance for Control | Core (control model/semantics) + Application (execution/validation/evidence) + UI (editor/debug presentation) | Control completion register | NOT IMPLEMENTED | Shared project/revision; canonical equipment and MeasurementChannel identities; Application execution/arbitration boundary | Edition-specific, clause-level traceability and verified rules. | Required: Edition-specific, clause-level traceability and verified rules. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Control workbench |

## 5. Protection engineering

| ID | Facility / function | Architectural ownership | Source location / evidence | Implementation status | Dependencies | Outstanding work | Acceptance evidence required | Responsible implementation workstream |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| PRO-001 | Protection workspace/canvas | Core (protection model/evaluation) + Application (measurement evidence/dispatch boundary) + UI (settings/evidence) | `ui/protection/protection_workspace.py` | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical equipment, CT/PT/CVT and MeasurementChannel identities; compatible study snapshots; Application arbitration boundary | Verify workspace navigation, canvas interaction and shared project context. | Required: Verify workspace navigation, canvas interaction and shared project context. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Protection workbench |
| PRO-002 | Relay Explorer and ANSI catalogue | Core (protection model/evaluation) + Application (measurement evidence/dispatch boundary) + UI (settings/evidence) | Protection workspace tabs | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical equipment, CT/PT/CVT and MeasurementChannel identities; compatible study snapshots; Application arbitration boundary | Verify supported relay/function catalogue and search. | Required: Verify supported relay/function catalogue and search. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Protection workbench |
| PRO-003 | Relay/function settings Inspector | Core (protection model/evaluation) + Application (measurement evidence/dispatch boundary) + UI (settings/evidence) | Protection settings editor | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical equipment, CT/PT/CVT and MeasurementChannel identities; compatible study snapshots; Application arbitration boundary | Verify settings, validation, Apply/Discard and persistence. | Required: Verify settings, validation, Apply/Discard and persistence. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Protection workbench |
| PRO-004 | Physical relay configuration | Core (protection model/evaluation) + Application (measurement evidence/dispatch boundary) + UI (settings/evidence) | Protection workspace physical relay editor | PARTIALLY IMPLEMENTED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical equipment, CT/PT/CVT and MeasurementChannel identities; compatible study snapshots; Application arbitration boundary | Verify physical device identity, settings and revision handling. | Required: Verify physical device identity, settings and revision handling. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Protection workbench |
| PRO-005 | CT/PT/CVT measurement binding editor | Core (protection model/evaluation) + Application (measurement evidence/dispatch boundary) + UI (settings/evidence) | `ui/protection/protection_measurement_binding_editor.py` | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical equipment, CT/PT/CVT and MeasurementChannel identities; compatible study snapshots; Application arbitration boundary | Verify identity, phase, quantity, endpoint, ratio and topology validation. | Required: Verify identity, phase, quantity, endpoint, ratio and topology validation. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Protection workbench |
| PRO-006 | Dependency baseline and rebase | Core (protection model/evaluation) + Application (measurement evidence/dispatch boundary) + UI (settings/evidence) | Protection workspace dependency baseline controls | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical equipment, CT/PT/CVT and MeasurementChannel identities; compatible study snapshots; Application arbitration boundary | Verify stale dependency detection and explicit transactional rebind. | Required: Verify stale dependency detection and explicit transactional rebind. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Protection workbench |
| PRO-007 | Physical wiring navigation to SLD | Core (protection model/evaluation) + Application (measurement evidence/dispatch boundary) + UI (settings/evidence) | Protection workspace locator action | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical equipment, CT/PT/CVT and MeasurementChannel identities; compatible study snapshots; Application arbitration boundary | Verify canonical wiring target and cross-view selection. | Required: Verify canonical wiring target and cross-view selection. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Protection workbench |
| PRO-008 | Time-current curves (TCC) | Core (protection model/evaluation) + Application (measurement evidence/dispatch boundary) + UI (settings/evidence) | Protection TCC panel | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical equipment, CT/PT/CVT and MeasurementChannel identities; compatible study snapshots; Application arbitration boundary | Verify curve data, units, axes, settings provenance and export. | Required: Verify curve data, units, axes, settings provenance and export. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Protection workbench |
| PRO-009 | Analysis coverage | Core (protection model/evaluation) + Application (measurement evidence/dispatch boundary) + UI (settings/evidence) | Protection analysis coverage panel | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical equipment, CT/PT/CVT and MeasurementChannel identities; compatible study snapshots; Application arbitration boundary | Verify coverage completeness, missing evidence and result provenance. | Required: Verify coverage completeness, missing evidence and result provenance. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Protection workbench |
| PRO-010 | Coordination Study | Core (protection model/evaluation) + Application (measurement evidence/dispatch boundary) + UI (settings/evidence) | Coordination Study panel and Study Cases integration | PARTIALLY IMPLEMENTED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical equipment, CT/PT/CVT and MeasurementChannel identities; compatible study snapshots; Application arbitration boundary | Verify pair authoring, coordination analysis and report. | Required: Verify pair authoring, coordination analysis and report. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Protection workbench |
| PRO-011 | Protection Study fault scenarios | Core (protection model/evaluation) + Application (measurement evidence/dispatch boundary) + UI (settings/evidence) | Study Cases panel and Application Protection Study | PARTIALLY IMPLEMENTED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical equipment, CT/PT/CVT and MeasurementChannel identities; compatible study snapshots; Application arbitration boundary | Verify scenario authoring, measurement evidence and archived result inspection. | Required: Verify scenario authoring, measurement evidence and archived result inspection. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Protection workbench |
| PRO-012 | Relay-input evidence/provenance | Core (protection model/evaluation) + Application (measurement evidence/dispatch boundary) + UI (settings/evidence) | Application Protection evaluation and result projection | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical equipment, CT/PT/CVT and MeasurementChannel identities; compatible study snapshots; Application arbitration boundary | Verify samples, channel/instrument identity, derivation and dependency diagnostics survive archive/export. | Required: Verify samples, channel/instrument identity, derivation and dependency diagnostics survive archive/export. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Protection workbench |
| PRO-013 | Protection trip decision | Core (protection model/evaluation) + Application (measurement evidence/dispatch boundary) + UI (settings/evidence) | Protection execution and decision models | PARTIALLY IMPLEMENTED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical equipment, CT/PT/CVT and MeasurementChannel identities; compatible study snapshots; Application arbitration boundary | Verify decision evidence and explicit separation from non-operating Study evaluation. | Required: Verify decision evidence and explicit separation from non-operating Study evaluation. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Protection workbench |
| PRO-014 | Protection-to-Application operating command | Core (protection model/evaluation) + Application (measurement evidence/dispatch boundary) + UI (settings/evidence) | Integration plan requires arbitration | FOLLOW-ON SCOPE | Canonical equipment, CT/PT/CVT and MeasurementChannel identities; compatible study snapshots; Application arbitration boundary | Define authorized command boundary, preconditions, audit and failure feedback. | Required: Define authorized command boundary, preconditions, audit and failure feedback. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Protection workbench |
| PRO-015 | Control/Protection arbitration | Core (protection model/evaluation) + Application (measurement evidence/dispatch boundary) + UI (settings/evidence) | Integration plan §4.3 | NOT IMPLEMENTED | Canonical equipment, CT/PT/CVT and MeasurementChannel identities; compatible study snapshots; Application arbitration boundary | Protection precedence, conflict outcomes, reset/reclose policy and provenance. | Required: Protection precedence, conflict outcomes, reset/reclose policy and provenance. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Protection workbench |
| PRO-016 | Breaker/SLD feedback from Protection | Core (protection model/evaluation) + Application (measurement evidence/dispatch boundary) + UI (settings/evidence) | Full integrated decision-to-command-to-SLD behavior remains open | FOLLOW-ON SCOPE | Canonical equipment, CT/PT/CVT and MeasurementChannel identities; compatible study snapshots; Application arbitration boundary | Verify canonical event/projection path; Study results must never dispatch operation. | Required: Verify canonical event/projection path; Study results must never dispatch operation. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Protection workbench |

## 6. Studies, simulation and Results

| ID | Facility / function | Architectural ownership | Source location / evidence | Implementation status | Dependencies | Outstanding work | Acceptance evidence required | Responsible implementation workstream |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| STD-001 | Study Cases authoring panel | Core (study models/calculation results) + Application (snapshot/solver/archive/read services) + UI (authoring/results) | `ui/panels/study_cases_panel.py`, `ui/controllers/study_case_controller.py`, `core/application/application.py` | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Revision-bound detached network snapshot; stable Study Case identity; solver/provider contract; archive integrity and provenance | Verify all five typed authoring/edit forms, validation, save/cancel, persistence round-trip, event refresh and stale revision behavior. | Source implementation includes Application update boundary, stable identity/type, selected-case edit form for all five study types, controller revalidation, supported hidden-field preservation, fail-closed guards for unrepresented advanced configuration, and projection refresh. Static fetch-back on implementation branch `implement/1696-study-case-authoring-lifecycle-20261216`; no tests, imports, runtime, GUI or CI acceptance executed. | #1696 Studies and Results workbench |
| STD-002 | Power Flow | Core (study models/calculation results) + Application (snapshot/solver/archive/read services) + UI (authoring/results) | `core/analysis/power_flow.py`, `core/analysis/power_flow_preparation.py`, `core/application/bootstrap.py`, result conversion/projection | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Revision-bound detached network snapshot; explicit PU/engineering bases; Study Case tolerance/iteration limits; solver/provider contract; archive integrity and provenance | Verify network preparation, bus ordering, YBus/PU bases, transformer/shunt/branch flows, configured solver limits, convergence and result presentation. | Source audit found Application `from_prepared()` call sites using solver defaults instead of Study Case tolerance/max-iterations; corrected in Draft PR #1791 for standalone Power Flow and Transient initial Power Flow, with Contingency deriving defaults from its own configuration (explicit supplied options retain precedence). Static fetch-back only; no numerical/test/runtime/GUI/CI acceptance executed. | #1696 Studies and Results workbench |
| STD-003 | Short Circuit | Core (study models/calculation results) + Application (snapshot/solver/archive/read services) + UI (authoring/results) | `core/analysis/short_circuit_preparation.py`, `core/solver/short_circuit`, `ui/panels/study_cases_panel.py` | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Revision-bound detached network snapshot; sequence networks; explicit phase-domain conductor graph/fault legs; typed solver results; provenance | Verify all fault types, sequence and phase-domain topology, source/terminal/conductor contributions, result archive and report presentation. | Source audit confirms sequence-network authoring and typed result presentation. Draft PR #1792 adds explicit phase-domain fault-leg authoring using the Application conductor-node read model; source auto-prepares source equivalents from the project snapshot. Static fetch-back only; no numerical/test/runtime/GUI/CI acceptance executed. | #1696 Studies and Results workbench |
| STD-004 | Transient Stability | Core (study models/calculation results) + Application (snapshot/solver/archive/read services) + UI (authoring/results) | `core/analysis/transient_stability.py`, `core/application/bootstrap.py`, `core/analysis/transient_network.py`, `ui/panels/transient_result_view.py` | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Revision-bound detached network snapshot; converged PF operating point; versioned event scenario; machine models; cancellation; archive provenance | Verify event registration/manifest consistency, numerical integration, event switching/fault state, plots, archive and result provenance. | Source audit found UI events registered from typed metadata while the prepared scenario manifest retained the separate empty `event_scenario`; Draft PR #1793 derives the versioned manifest from the exact validated EventManager registrations before strict analysis validation. Static fetch-back only; no numerical/test/runtime/GUI/CI acceptance executed. | #1696 Studies and Results workbench |
| STD-005 | Contingency N-1/N-2/N-3 | Core (study models/calculation results) + Application (snapshot/solver/archive/read services) + UI (authoring/results) | `core/analysis/contingency.py`, `core/application/bootstrap.py`, Study Cases panel/projection | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Isolated outage snapshots; N-k combinations; Power Flow convergence; voltage/line/transformer thermal violations; cancellation; archive provenance | Verify candidate eligibility, outage isolation, slack/source validity, islanding, N-k ranking, violation thresholds, filtering, cancellation and result navigation. | Source audit found no cancellation callback across N-k case execution or Newton-Raphson. Draft PR #1794 adds cooperative cancellation during Power Flow iterations and between/during Contingency cases; PR #1791 supplies configured solver limits. Static fetch-back only; no numerical/test/runtime/GUI/CI acceptance executed. | #1696 Studies and Results workbench |
| STD-006 | Study run/cancel lifecycle | Core (study models/calculation results) + Application (snapshot/solver/archive/read services) + UI (authoring/results) | `core/application/study.py`, `core/application/events.py`, `ui/projection/study_projection.py`, `ui/panels/study_cases_panel.py` | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Queued/running/completed/failed/cancelled states; cancellation token linearization; revision-bound execution; stale-result clearing; archive provenance | Verify queue ordering, pre-start cancellation, duplicate-run prevention, cancellation latency, stale-run handling and terminal result persistence. | Source audit found queued status was only local to the submitting panel and a pre-start cancellation still emitted `StudyStarted`; Draft PR #1795 adds `StudyQueued`, shared projection status and correct pre-start cancellation semantics. Draft PR #1794 adds cooperative Power Flow/Contingency cancellation. Static fetch-back only; no test/runtime/GUI/CI acceptance executed. | #1696 Studies and Results workbench |
| STD-007 | Draft Study execution | Core (study models/calculation results) + Application (snapshot/solver/archive/read services) + UI (authoring/results) | Study Cases panel Run Draft Study | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Revision-bound detached network snapshot; study-case identity; solver/provider contract; archive integrity and provenance | Verify draft isolation and no unintended persistent mutation. | Required: Verify draft isolation and no unintended persistent mutation. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Studies and Results workbench |
| STD-008 | Study result tables/details | Core (study models/calculation results) + Application (snapshot/solver/archive/read services) + UI (authoring/results) | Study projection and Study Cases panel | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Revision-bound detached network snapshot; study-case identity; solver/provider contract; archive integrity and provenance | Verify all result types, diagnostics, units and provenance. | Required: Verify all result types, diagnostics, units and provenance. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Studies and Results workbench |
| STD-009 | Transient plots/waveforms | Core (study models/calculation results) + Application (snapshot/solver/archive/read services) + UI (authoring/results) | `ui/panels/transient_result_view.py` | PARTIALLY IMPLEMENTED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Revision-bound detached network snapshot; study-case identity; solver/provider contract; archive integrity and provenance | Verify plot coverage, axes, signal selection, units and archived presentation. | Required: Verify plot coverage, axes, signal selection, units and archived presentation. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Studies and Results workbench |
| STD-010 | Result-to-SLD navigation | Core (study models/calculation results) + Application (snapshot/solver/archive/read services) + UI (authoring/results) | Study projection and selection coordinator | PARTIALLY IMPLEMENTED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Revision-bound detached network snapshot; study-case identity; solver/provider contract; archive integrity and provenance | Verify canonical equipment identity, active document and stale-target handling. | Required: Verify canonical equipment identity, active document and stale-target handling. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Studies and Results workbench |
| STD-011 | Archived results and integrity | Core (study models/calculation results) + Application (snapshot/solver/archive/read services) + UI (authoring/results) | `core/persistence/study_result_archive.py`, read service | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Revision-bound detached network snapshot; study-case identity; solver/provider contract; archive integrity and provenance | Verify integrity states, provenance-preserving read and invalid/unverified behavior. | Required: Verify integrity states, provenance-preserving read and invalid/unverified behavior. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Studies and Results workbench |
| STD-012 | Archived execution comparison | Core (study models/calculation results) + Application (snapshot/solver/archive/read services) + UI (authoring/results) | Study read service and Cases panel | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Revision-bound detached network snapshot; study-case identity; solver/provider contract; archive integrity and provenance | Verify compatibility/currentness and rejection of unverified operands. | Required: Verify compatibility/currentness and rejection of unverified operands. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Studies and Results workbench |
| STD-013 | Study result export | Core (study models/calculation results) + Application (snapshot/solver/archive/read services) + UI (authoring/results) | `core/application/study_result_export.py` | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Revision-bound detached network snapshot; study-case identity; solver/provider contract; archive integrity and provenance | Verify formats, complete evidence, units, diagnostics and archive provenance. | Required: Verify formats, complete evidence, units, diagnostics and archive provenance. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 Studies and Results workbench |
| STD-014 | Engineering report generation, durable catalog and package lineage | Core (study models/results) + Application (immutable revision-bound reports, lifecycle catalog and deterministic package builder) + ProjectPersistenceService (durable project report snapshots) + StudyResultArchive (canonical execution history) + UI (catalog/presentation/export) | `core/application/report_document.py`, `report_package.py`, Application catalog/package APIs, `core/persistence/project_persistence.py`, `study_result_archive.py`, Reports workspace | PARTIAL — FOUR DISCIPLINES, AUTOMATIC CYCLE PUBLICATION, DURABLE PROJECT REPORT SNAPSHOTS, SOURCE NAVIGATION AND PACKAGE V2 LINEAGE MANIFEST IMPLEMENTED; ACCEPTANCE OPEN | Versioned immutable report envelope; project/activation/source revision; exact live/archive Study execution UUID; per-document SHA-256; exact Study archive record ID/saved_at/integrity/evidence eligibility; canonical project package save/load; historical activation retained; clone/fork excludes source evidence | Complete interactive engineer acceptance and verify package reproducibility, archived-source navigation and cross-discipline selection/filter journeys. Do not duplicate StudyResultArchive or project persistence authority. | Required: package/archive lineage, catalog refinement and interactive acceptance. Source-only; no tests, CI, runtime, GUI or engineering acceptance executed. | #1696 Reports follow-on |
| STD-015 | Study solver/provider selection | Application (provider registry/resolution) + plugins (independent implementations) + UI (authoring/diagnostics) | `core/application/solver_provider.py`, `study_solver_runtime.py`, `study.py`, plugin provider registrations | PARTIALLY IMPLEMENTED; STATICALLY REVIEWED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Versioned descriptors, capability requests/resolution, explicit fallback, plugin-owned factories and per-instance resolution records in StudyExecutionManifest | Ensure each applicable study handler creates/resolves the intended provider-backed instances; add explicit Study Case provider preferences/persistence and UI visibility for requested/selected backend and fallback. Built-in handlers may remain `not_reported` until their provider integration is implemented. | Required: provider selection persistence, exact provider/backend/version provenance, fallback disclosure, capability errors, numerical equivalence and hardware acceptance. No tests or runtime/hardware/GUI acceptance. | #1696 Studies and Results workbench |
| STD-016 | Multi-plugin solver orchestration | Application (orchestrator, electrical exchange and lifecycle) + plugins (independent solver instances) | `core/application/solver_provider.py`, `study_solver_runtime.py`, generator/motor/load provider adapters | PARTIALLY IMPLEMENTED; STATICALLY REVIEWED; ENGINEERING ACCEPTANCE PENDING | Independent instances, barrier exchange, checkpoints/rollback, project-scope fencing and per-instance provider provenance | Extend persisted execution evidence with composition identity, exchange/coupling policy and relevant checkpoint/input provenance; complete convergence, exchange completeness and project-transition failure semantics. | Required: Study Case composition workflow, revision-bound composition evidence, electrical balance/coupling reference cases, rollback fault injection, project switching and CPU/GPU/NPU equivalence. No numerical or runtime acceptance. | #1696 Studies and Results workbench |
| STD-017 | Study currentness and revision binding | Core (study inputs/results) + Application (revision authority, detached snapshots, lifecycle/read/archive) + UI (Study Cases/Results) | `core/application/revision.py`, `study.py`, `application.py`, `read_service.py` | PARTIALLY IMPLEMENTED; STATICALLY REVIEWED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Project/generation/model/topology and draft token provenance; immutable Study Case revision/fingerprint is carried into execution manifest | Complete mutation-domain freshness matrix and one shared evidence-eligibility decision across live/archive/comparison/export consumers. | Required: async race, archive/history and all consumer acceptance. Current source includes deterministic Study Case fingerprinting and manifest binding; no tests/runtime/GUI/numerical acceptance. | #1696 Studies and Results workbench |
| STD-018 | Study solver selection and reproducibility manifest | Application (Study execution manifest, provider resolution and archive provenance) + plugins (provider implementation) + UI (selection/diagnostics) | `core/application/study.py`, `application.py`, `solver_provider.py`, `study_solver_runtime.py`, `study_result_archive.py`; Generator/Motor/Load provider adapters | PARTIALLY IMPLEMENTED; STATICALLY REVIEWED; ENGINEERING ACCEPTANCE PENDING | Typed Study Case fingerprint/revision; execution-scoped provider resolution recorder; StudyExecutionManifest on StudyResult; archive schema-v11 writer/reader contract | Complete provider-backed execution coverage for every applicable study family, immutable composition/configuration manifest, explicit replay/equivalence tiers and compatibility-safe archive round-trip. | Required: schema 9/10/11 compatibility, provider/backend fallback, deterministic/numerical replay, plugin composition, CPU reference and GPU/NPU equivalence. Source correction for schema-10 optional case fields and schema-11 required pair is recorded 2026-12-23; no tests, hardware, runtime or numerical acceptance. | #1696 Studies and Results workbench |

## 7. Instrumentation, electrical wiring and schedules

| ID | Facility / function | Architectural ownership | Source location / evidence | Implementation status | Dependencies | Outstanding work | Acceptance evidence required | Responsible implementation workstream |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| INS-001 | Measurement Channel management | Core (instrument/channel/wiring identity) + Application (services/validation) + UI (instrumentation authoring) | `core/application/services/measurement_channel_service.py` | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical equipment/terminal/channel identities; SLD topology; Control/Protection consumers; project revision | Verify channel lifecycle, units, phase, quality and identity. | Required: Verify channel lifecycle, units, phase, quality and identity. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 instrumentation integration |
| INS-002 | CT/PT/CVT models and associations | Core (instrument/channel/wiring identity) + Application (services/validation) + UI (instrumentation authoring) | Core measurement/protection and SLD panels | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical equipment/terminal/channel identities; SLD topology; Control/Protection consumers; project revision | Verify equipment association, primary/secondary topology and ratios. | Required: Verify equipment association, primary/secondary topology and ratios. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 instrumentation integration |
| INS-003 | Secondary circuit editor | Core (instrument/channel/wiring identity) + Application (services/validation) + UI (instrumentation authoring) | `ui/panels/voltage_transformer_secondary_circuit_panel.py` | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical equipment/terminal/channel identities; SLD topology; Control/Protection consumers; project revision | Verify terminals, wiring, validation and persistence. | Required: Verify terminals, wiring, validation and persistence. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 instrumentation integration |
| INS-004 | Terminal blocks and terminal points | Core (instrument/channel/wiring identity) + Application (services/validation) + UI (instrumentation authoring) | Default panels and instrumentation wiring service | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical equipment/terminal/channel identities; SLD topology; Control/Protection consumers; project revision | Verify add/edit/retire and identity consistency. | Required: Verify add/edit/retire and identity consistency. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 instrumentation integration |
| INS-005 | Multi-core cable bundles | Core (instrument/channel/wiring identity) + Application (services/validation) + UI (instrumentation authoring) | Instrumentation wiring service and Inspector controls | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical equipment/terminal/channel identities; SLD topology; Control/Protection consumers; project revision | Verify cable cores, routes, termination and schedule data. | Required: Verify cable cores, routes, termination and schedule data. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 instrumentation integration |
| INS-006 | Panel wire/jumper routes | Core (instrument/channel/wiring identity) + Application (services/validation) + UI (instrumentation authoring) | Instrumentation wiring service | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical equipment/terminal/channel identities; SLD topology; Control/Protection consumers; project revision | Verify route hops, revisions, retirement and validation. | Required: Verify route hops, revisions, retirement and validation. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 instrumentation integration |
| INS-007 | Signal-to-physical-carrier binding | Core (instrument/channel/wiring identity) + Application (services/validation) + UI (instrumentation authoring) | Instrumentation wiring service | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Canonical equipment/terminal/channel identities; SLD topology; Control/Protection consumers; project revision | Verify source/destination identity and cross-view consumer navigation. | Required: Verify source/destination identity and cross-view consumer navigation. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 instrumentation integration |
| INS-008 | Cable schedule generation | Core (instrument/channel/wiring identity) + Application (services/validation) + UI (instrumentation authoring) | No complete schedule workflow established in inspected source | NOT IMPLEMENTED | Canonical equipment/terminal/channel identities; SLD topology; Control/Protection consumers; project revision | Generate auditable cable/core/termination schedule with export. | Required: Generate auditable cable/core/termination schedule with export. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 instrumentation integration |
| INS-009 | Instrument index / loop drawings | Core (instrument/channel/wiring identity) + Application (services/validation) + UI (instrumentation authoring) | Partial instrumentation data foundations | NOT IMPLEMENTED | Canonical equipment/terminal/channel identities; SLD topology; Control/Protection consumers; project revision | Tag index, loop diagrams, I/O schedule and cross-reference reports. | Required: Tag index, loop diagrams, I/O schedule and cross-reference reports. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 instrumentation integration |
| INS-010 | Cable sizing / tray / conduit routing | Core (instrument/channel/wiring identity) + Application (services/validation) + UI (instrumentation authoring) | Not established; physical tray routing is not current required scope | NOT IMPLEMENTED | Canonical equipment/terminal/channel identities; SLD topology; Control/Protection consumers; project revision | Treat sizing and physical routing as separate optional future capabilities. | Required: Treat sizing and physical routing as separate optional future capabilities. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 instrumentation integration |

## 8. Engineering utilities, outputs and product services

| ID | Facility / function | Architectural ownership | Source location / evidence | Implementation status | Dependencies | Outstanding work | Acceptance evidence required | Responsible implementation workstream |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| UTIL-001 | Engineering validation and diagnostics | Application (engineering services/provenance) + UI (utility surfaces); standards governance where applicable | `ui/projection/validation_projection.py`, `ui/panels/messages_panel.py`; #1780 diagnostic target reconciliation | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Owning discipline data; project/revision identity; versioned standards and output provenance where applicable | Severity, identity, actionable feedback, navigation and stale-target safety. | Required: Severity, identity, actionable feedback, navigation and stale-target safety. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 shared utilities / named follow-on scope |
| UTIL-002 | Engineering standards library | Application (engineering services/provenance) + UI (utility surfaces); standards governance where applicable | Not established in this scoped source review | NOT IMPLEMENTED | Owning discipline data; project/revision identity; versioned standards and output provenance where applicable | Versioned standards, editions, applicability and licensed/reference governance. | Required: Versioned standards, editions, applicability and licensed/reference governance. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 shared utilities / named follow-on scope |
| UTIL-003 | Clause-level compliance checking | Application (engineering services/provenance) + UI (utility surfaces); standards governance where applicable | Not established in this scoped source review | NOT IMPLEMENTED | Owning discipline data; project/revision identity; versioned standards and output provenance where applicable | Traceable rules, exact clause/edition, applicability and fail-closed evidence. | Required: Traceable rules, exact clause/edition, applicability and fail-closed evidence. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 shared utilities / named follow-on scope |
| UTIL-004 | Equipment schedules | Application (engineering services/provenance) + UI (utility surfaces); standards governance where applicable | Not established in this scoped source review | NOT IMPLEMENTED | Owning discipline data; project/revision identity; versioned standards and output provenance where applicable | Consistent equipment list, ratings, tags, quantities and export. | Required: Consistent equipment list, ratings, tags, quantities and export. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 shared utilities / named follow-on scope |
| UTIL-005 | Protection settings report | Application (engineering services/provenance) + UI (utility surfaces); standards governance where applicable | Not established in this scoped source review | NOT IMPLEMENTED | Owning discipline data; project/revision identity; versioned standards and output provenance where applicable | Relay/function settings, CT/PT ratios, coordination and revision provenance. | Required: Relay/function settings, CT/PT ratios, coordination and revision provenance. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 shared utilities / named follow-on scope |
| UTIL-006 | Study calculation report | Application (engineering services/provenance) + UI (utility surfaces); standards governance where applicable | Not established in this scoped source review | NOT IMPLEMENTED | Owning discipline data; project/revision identity; versioned standards and output provenance where applicable | Inputs, assumptions, solver/version, results, violations, plots and provenance. | Required: Inputs, assumptions, solver/version, results, violations, plots and provenance. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 shared utilities / named follow-on scope |
| UTIL-007 | SLD PDF/print package | Application (engineering services/provenance) + UI (utility surfaces); standards governance where applicable | Not established in this scoped source review | NOT IMPLEMENTED | Owning discipline data; project/revision identity; versioned standards and output provenance where applicable | Page layout, title block, scale, print preview and PDF output. | Required: Page layout, title block, scale, print preview and PDF output. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 shared utilities / named follow-on scope |
| UTIL-008 | CSV/JSON result export | Application (engineering services/provenance) + UI (utility surfaces); standards governance where applicable | `core/application/study_result_export.py`, `core/application/read_service.py`, `ui/workspace/engineering_workspace_tabs.py` | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Owning discipline data; project/revision identity; versioned standards and output provenance where applicable | Round-trip/field completeness, units, diagnostics and provenance. | Required: Round-trip/field completeness, units, diagnostics and provenance. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 shared utilities / named follow-on scope |
| UTIL-009 | DWG export/import exchange | Application (engineering services/provenance) + UI (utility surfaces); standards governance where applicable | Separate DWG PR #19 foundation; full GUI/interoperability workflow not established here | PARTIALLY IMPLEMENTED; FOLLOW-ON ACCEPTANCE PENDING | Owning discipline data; project/revision identity; versioned standards and output provenance where applicable | Existing DWG foundation requires GUI workflow, standards/symbol coverage and interoperability acceptance; import remains separate. | Required: Existing DWG foundation requires GUI workflow, standards/symbol coverage and interoperability acceptance; import remains separate. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | DWG/export follow-on + #1696 integration |
| UTIL-010 | Project import/migration | Application (engineering services/provenance) + UI (utility surfaces); standards governance where applicable | `core/persistence/project_persistence.py`, `core/application/project_lifecycle.py` | PARTIALLY IMPLEMENTED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Owning discipline data; project/revision identity; versioned standards and output provenance where applicable | Schema migration, validation, rollback and compatibility reporting. | Required: Schema migration, validation, rollback and compatibility reporting. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 shared utilities / named follow-on scope |
| UTIL-011 | User roles and access control | Application (engineering services/provenance) + UI (utility surfaces); standards governance where applicable | Not established in this scoped source review | NOT IMPLEMENTED | Owning discipline data; project/revision identity; versioned standards and output provenance where applicable | Define project, edit, execute, approve and export permissions. | Required: Define project, edit, execute, approve and export permissions. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 shared utilities / named follow-on scope |
| UTIL-012 | Audit trail / change history | Application (engineering services/provenance) + UI (utility surfaces); standards governance where applicable | Application event/command history and `Modification_Register.txt`; full user-facing audit ledger not established | PARTIALLY IMPLEMENTED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Owning discipline data; project/revision identity; versioned standards and output provenance where applicable | Author, timestamp, command, before/after, revision and export evidence. | Required: Author, timestamp, command, before/after, revision and export evidence. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 shared utilities / named follow-on scope |
| UTIL-013 | Help, onboarding and tooltips | Application (engineering services/provenance) + UI (utility surfaces); standards governance where applicable | Not established in this scoped source review | PARTIALLY IMPLEMENTED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Owning discipline data; project/revision identity; versioned standards and output provenance where applicable | Contextual help and complete engineer-facing documentation. | Required: Contextual help and complete engineer-facing documentation. Static source/diff review at a390c3f7d20c6a200ca8bc817156cc07070d5eb4 only; no test, CI, runtime, GUI or engineering acceptance executed. | #1696 shared utilities / named follow-on scope |

## 9. Cross-discipline acceptance journeys

| Journey | Required end-to-end path | Initial disposition |
| --- | --- | --- |
| J-01 SLD authoring | New project → add equipment → connect network → inspect → validate → save → reopen | Partial; GUI acceptance open |
| J-02 Instrumentation | Add CT/PT/CVT → configure secondary → create MeasurementChannel → bind consumer → navigate across views | Partial |
| J-03 Control | Select canonical equipment/channel → author Ladder logic → validate → execute → inspect → save/reopen | Partial |
| J-04 Protection settings | Select relay → configure function → bind CT/PT inputs → inspect dependencies → apply/discard | Partial |
| J-05 Protection study | Create case → add fault scenarios → capture validated measurements → evaluate → inspect evidence → archive/export | Partial |
| J-06 Operating protection | Evaluate relay → arbitrate with Control → authorize Application command → update canonical equipment event/projection | Open |
| J-07 Power-system study | Create revision-bound case → run solver → inspect tables/plots → compare/archive → navigate to SLD → report | Partial |
| J-08 Project lifecycle | Save/discard/cancel → switch project/revision → restore documents/workspaces/selections | Partial |
| J-09 Engineering deliverable | Generate SLD, schedules, Protection settings and Study reports with revision/provenance | Open |
| J-10 Standards assurance | Select applicable edition → run rules → inspect clause evidence → record exceptions/approval | Open |

## 10. PR ownership and integration boundaries

- **PR #1696 / Subhendu integration branch:** shared shell and SLD foundation, canonical lifecycle, editor composition, shared navigation and integration contracts.
- **Control follow-on:** Ladder completion and later FBD/CFC/ST/SFC; do not introduce a second shell, action router or selection authority.
- **Protection follow-on:** relay settings, measurement bindings, evaluation evidence, coordination and explicitly arbitrated operating commands.
- **Studies follow-on:** authoring, revision-bound execution, solver/provider integration, Results presentation, archive, comparison and reports.
- **Instrumentation follow-on:** canonical measurement and physical wiring/schedule workflows.
- Contributions must be selectively reconciled against the latest #1696 head. Preserve unique work; do not wholesale merge divergent fork history or mark a PR merged based on source similarity alone.

## 11. Verification ledger — initial state

| Verification layer | Initial state |
| --- | --- |
| Static source inspection | Performed for the listed workbench modules and integration/closeout registers; not exhaustive for every module. |
| Regression tests authored | Present in repository; this register does not claim they were executed. |
| Targeted test execution | Not performed for this register. |
| Full test suite / CI | Not performed for this register. |
| Imports / compile / startup | Not performed for this register. |
| Qt runtime / interactive GUI | Not performed for this register. |
| Visual comparison to approved reference pack | Not performed for this register. |
| Engineering-owner acceptance | Not recorded. |
| Release / merge readiness | Not established. |

## 12. Next audit sequence

1. Validate the actual current #1696 source and update each row's source evidence.
2. Complete the SLD engineer journey and visual/interactive acceptance gates.
3. Audit Study authoring and Results presentation end-to-end, including plots, reports, archive and navigation.
4. Complete Protection evidence and separately define operating command arbitration.
5. Complete the Control Ladder lifecycle; then assess FBD/CFC/ST/SFC scope.
6. Complete instrumentation schedules and shared project/revision workflows.
7. Record evidence links, exact source SHAs, test execution outcomes and responsible PR for every closure.
8. Mark a row Accepted only when all applicable gates have evidence.

**Current decision:** This is an initial master inventory, not a completion certificate. All items remain unaccepted until their specific evidence is recorded.

## 13. Reconciled implementation deltas at a390c3f7d20c6a200ca8bc817156cc07070d5eb4

| Facility | Current source disposition | Dependencies / gap | Acceptance evidence still required | Responsible workstream |
|---|---|---|---|---|
| Study Cases Explorer and authoring/Case Details separation | IMPLEMENTED IN SOURCE; STATICALLY REVIEWED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Study case identity/type, revision capture, Application update boundary, typed form revalidation and read-model refresh | Create/edit/cancel all supported study types; verify hidden configuration preservation, project save/reopen, inspector separation and stale revision behavior in GUI | #1696 Studies |
| Run, Run Draft and Cancel Study lifecycle | PARTIALLY IMPLEMENTED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Application run-state, cancellation and detached draft snapshot | Exercise queued/running/cancelled/failed/completed transitions and stale-run handling | #1696 Studies |
| Reports archive search and verification | IMPLEMENTED IN SOURCE; STATICALLY REVIEWED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Exact record identity, archive integrity and active project scope | Search, verify, open and reject invalid/unverified records interactively | #1696 Results |
| Historical Study evidence, comparison and export provenance | IMPLEMENTED IN SOURCE; STATICALLY REVIEWED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Archive integrity, immutable provenance, schema versions and compatibility gates | Verify live/archive comparison, incompatible operand rejection, JSON/CSV fields and reproducibility | #1696 Results |
| Protection scenario measurement samples and relay-input snapshots | IMPLEMENTED IN SOURCE; STATICALLY REVIEWED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Scenario identity, unique binding identity, source/channel/instrument and project/topology provenance | Verify evidence display for live and archived results; retain explicit missing-evidence states | #1696 Protection / Studies |
| Protection Study operating boundary | IMPLEMENTED IN SOURCE; STATICALLY REVIEWED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Private runtime with dispatch disabled; operating command arbitration remains separate | Verify no breaker mutation/trip dispatch from Study evaluation; operating path requires separate authorized Application arbitration | #1696 Protection |
| Validation diagnostic target allowlisting and renderer identity resolution | IMPLEMENTED IN SOURCE; STATICALLY REVIEWED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Diagnostic code + identity namespace + active document/scene locator | Verify valid target navigation and stale, duplicate, unknown and cross-namespace fail-closed cases | #1696 SLD |
| Element List search and canonical selection synchronization | IMPLEMENTED IN SOURCE; STATICALLY REVIEWED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Shared SelectionManager and active project/document | Verify filtering never mutates selection; stale highlights clear on project/workspace switch | #1696 SLD |
| Inspector coupling-group presentation | IMPLEMENTED IN SOURCE; STATICALLY REVIEWED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Application-projected parameters and existing command authority | Verify grouping, edits, validation and refresh without UI-owned engineering state | #1696 SLD |
| SLD document tab activation and collection dirty/save routing | IMPLEMENTED IN SOURCE; STATICALLY REVIEWED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | DocumentManager sole authority; workspace adapter; Save/Save As and project transition | Verify keyboard/pointer activation, reorder/close SAVE-DISCARD-CANCEL, save/reopen and identity stability | #1696 SLD |
| Persistent workspace/region preferences | NOT IMPLEMENTED in assessed baseline; requested as a separate follow-on tranche in #1696 discussion | UI-owned versioned preferences, WorkspaceManager/WorkspaceRealizer transaction and existing QSettings boundary | Implement separately; then verify workspace/editor scoping, invalid-entry fallback, reset and close/reopen persistence | Separate #1696 follow-on implementation agent |

## 14. Engineer Journey — transition-level disposition

Project creation → SLD authoring → equipment placement → electrical connectivity → instrumentation → protection → control → studies → results → reports → save/reopen is not yet accepted end-to-end.

| Transition | Current disposition | Principal dependency / known break | Evidence required |
|---|---|---|---|
| Project creation → SLD authoring | PARTIALLY IMPLEMENTED | Project/document identity, active revision and workspace activation must remain coherent | New/open project and first document GUI walkthrough |
| SLD authoring → equipment placement | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Draft placement to Application commit and canonical Core identity | Place representative equipment; inspect identity and rollback |
| Equipment placement → electrical connectivity | PARTIALLY IMPLEMENTED | Terminal/Bus attachment identity, draft-to-Core promotion and reconnect topology | Bus–breaker–bus and series insertion interactive acceptance |
| Electrical connectivity → instrumentation | PARTIALLY IMPLEMENTED | CT/PT/CVT primary/secondary topology and canonical MeasurementChannel binding | Configure secondary circuit, bind channel, inspect and navigate |
| Instrumentation → protection | PARTIALLY IMPLEMENTED | Phase/quantity/ratio/source identity and stale dependency baseline | Relay input binding and invalid/missing/mismatch diagnostics |
| Protection → control | PARTIALLY IMPLEMENTED | Shared signal identity and explicit Application-owned arbitration; no implicit trip dispatch | Verify protection precedence/conflict outcomes and audit provenance |
| Control → studies | PARTIALLY IMPLEMENTED | Snapshot/revision identity and measurement-channel resolution | Run a study with control-relevant inputs and inspect provenance |
| Studies → results/archive | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Result projection, archive integrity, compatibility and exact-record reads | Verify live result, archive, compare and export workflows |
| Results → reports | NOT IMPLEMENTED / PARTIAL FOUNDATION | Full engineering report generator/templates not established | Generate traceable report with assumptions, units, figures and provenance |
| Reports → save/reopen | PARTIALLY IMPLEMENTED | Project revision, archive/export provenance and document identity | Save/reopen and verify records, outputs and active document identity |

## 15. Explicit acceptance ledger and exclusions

- **STATICALLY REVIEWED:** PR #1696 metadata/diff, its changed-path inventory, current workbench coordination/closeout registers, and merged #1777/#1780 summaries at the baseline above.
- **AUTHORED BUT UNEXECUTED:** regression material is present in the repository; this assessment does not claim any test execution or pass result.
- **INTERACTIVE/ENGINEERING ACCEPTANCE PENDING:** every facility requiring GUI interaction, save/reopen, engineering calculation, protection/control operation, archive integrity exercise or standards validation.
- No facility in this register is marked Accepted.
- Physical cable tray/conduit routing is excluded from current required scope; cable schedules and instrumentation/loop deliverables remain separate open capabilities.
- Environmental/emissions, fire detection/alarm/suppression, fire pumps and ESD are outside this workbench inventory.
- The register is a scoped workbench audit, not an exhaustive audit of every repository file or every product feature.

## 16. Next register maintenance sequence

1. Refresh the baseline SHA/date before every substantive status update.
2. Inspect only source evidence relevant to each facility; do not infer implementation from a filename or widget.
3. Preserve #1777 and #1780 as merged contributions in the #1696 baseline; do not count closed-unmerged PRs as integrated.
4. Record authored-but-unexecuted tests separately from executed evidence.
5. Assign product-code implementation to the #1696 implementation agent; this register owner updates only the two authorized documentation files.
6. Mark acceptance only after the required owner-approved test/GUI/engineering evidence is linked to the exact source SHA.

**Current decision:** NOT ACCEPTED. The register is current to the stated #1696 source baseline, but product completion and all interactive/engineering acceptance remain open.

## 16. Follow-up source audit — Draft Study execution and Study Result presentation

**Audit baseline:** SubhenduMishra29/GridForge PR #1696 source at `a390c3f7d20c6a200ca8bc817156cc07070d5eb4`. Static source inspection only; no tests, imports, runtime, GUI or CI were executed. This addendum supersedes the earlier generic acceptance notes for STD-007, STD-008, STD-012 and STD-013 where they differ.

### STD-007 — Draft Study execution

**Disposition: PARTIALLY IMPLEMENTED; STATICALLY REVIEWED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING.**

Source confirms an Application-owned draft execution request, detached draft snapshot, isolated candidate network construction and validation, draft document/snapshot/revision provenance, and stale-draft numerical result invalidation. Stale/discarded records remain inspectable and archive integrity verification preserves record identity.

Open gaps:
- Confirm whether committed-project validation can incorrectly block a valid draft candidate, and establish whether snapshot capture mutates live derived topology state.
- Apply a shared evidence-eligibility gate to every comparison path. The generic non-transient comparison branch does not reject non-completed records before numerical observation extraction, unlike the transient comparison branch.
- Treat `result_discarded` and `draft_snapshot_stale` as non-evidence regardless of archive checksum/integrity success.
- Keep discarded records available for audit inspection, but label them explicitly as discarded/non-engineering evidence in archive detail and exports.
- Reconcile the Run Draft control with the queued lifecycle introduced by the Studies lifecycle contribution.
- Verify save/reopen, archive presentation, and zero unintended live Network/SLD/project mutation.

### STD-008 — Study Result tables and details

**Disposition: PARTIALLY IMPLEMENTED; STATICALLY REVIEWED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING.**

Source confirms study-specific or bounded presentation paths: Power Flow solver outcome/iterations/error/message, input snapshot, bus voltage envelope and bus/branch/transformer quantities with engineering units; Short Circuit source/terminal/conductor/branch/sequence/phase-current sections; Contingency case outcomes, outage identities, violations and solver diagnostics; Protection non-operating evaluation scope, dependency fingerprints, measurement values/units/bases, sample provenance and diagnostics; and a dedicated Transient Stability presentation read model.

Open gaps:
- Generic result flattening is bounded by depth/item budgets; arrays are summarized or previewed and some result collections are capped. The UI must make omissions explicit and provide complete drill-down for engineering-critical values.
- Several structured table rows are parsed from formatted display strings rather than projected from typed, unit-bearing result row models. Establish canonical column semantics, units, bases and missing-value states for every result family.
- Verify that all result types retain complete solver diagnostics, convergence/failure details, assumptions, project/source revision, draft snapshot identity and archive provenance in both live and archived views.
- The archive list currently reports aggregate integrity; selected-record detail must consistently expose that exact record's integrity status and message, separately from execution status and engineering evidence eligibility.
- Validate result tables, filters, sorting, navigation, export parity, and archived/live parity through interactive and engineering acceptance.

### Cross-row implications

- **STD-012 Archived execution comparison:** PARTIALLY IMPLEMENTED — SOURCE. Unified `compare_study_results()` re-resolves archived identities from the configured archive, requires verified archive integrity, rejects non-completed executions, and applies evidence-eligibility reasons to generic live/archive comparisons. The 2026-12-23 correction also applies the same eligibility contract to archived transient operands; before that correction, the transient branch checked live eligibility but omitted archived eligibility. Exact time-grid, signal/event semantics and physical provenance checks remain required; execution/GUI acceptance is pending.
- **STD-013 Study result export:** PARTIALLY IMPLEMENTED — SOURCE. JSON/CSV export includes live/archive source, execution status, draft and Study Case provenance, archive integrity fields, freshness where available, and `evidence_eligible` plus explicit eligibility reasons from the Application read model. Remaining: ensure every export entry point receives the canonical read model, complete typed evidence/units, and verify live/archive parity and deliverable acceptance.
- Archive integrity, execution success/currentness and engineering evidence eligibility are separate properties. A checksum-valid record is not necessarily a valid engineering result.

**Ownership:** Product-code corrections belong to the #1696 Studies/Results implementation workstream. PR #1788 remains limited to this register and `Modification_Register.txt`.


## 18. Study solver selection, resolved-provider provenance and reproducibility — STD-018

**Audit baseline:** `SubhenduMishra29/GridForge` PR #1696 head `c1c9b778636aa473198bbdc77217434a85670ac1` (2026-12-17). Static source inspection only; no tests, imports, CI/workflows, runtime, GUI, hardware or numerical execution.

### Source-confirmed foundation

- `SolverProviderDescriptor` carries provider/plugin identity, semantic provider version, contract version, supported backends, workload, precision, coupling modes, optional numerical-contract identity/tolerance, availability, determinism and checkpoint/rollback capability.
- `SolverRequest` can express plugin/workload/precision/coupling requirements, explicit or automatic backend preference, contract version and numerical-equivalence tolerance constraints.
- `SolverProviderRegistry.resolve()` filters by plugin, exact contract-version string, availability and declared capabilities. Explicit unsupported-backend fallback is permitted only when a CPU provider declares the requested numerical contract and a tolerance within the request limit. Automatic selection uses backend preference and deterministic ordering.
- `SolverResolution` retains selected provider ID/descriptor, selected and requested backend, fallback flag and reason. `MultiPluginSolverOrchestrator.add_solver_for_request()` resolves and instantiates the selected provider. Active solver instances are separate and carry provider descriptor/backend in the orchestrator's internal instance state.
- Generator, Motor and Load each have plugin-owned provider registration adapters. Current inspected defaults advertise CPU-only execution; Generator accepts injected factories/backends subject to its backend allowlist, while Motor and Load factories reject non-CPU per-instance execution.
- Study Case configuration is frozen at the Application boundary and typed per study family. Study Case creation/re-run binds project identity, activation generation and source revision. Execution rebuilds an immutable StudyRequest and rejects stale model/topology revisions. This is a useful configuration and scope foundation.
- StudyResult and archive schema v9 preserve study identity/type, status, project/generation/source revision, draft provenance, value and generic metadata. Transient result payloads can carry richer solver/input provenance within their typed solver result.

### Current integrated source and remaining gaps

- `SolverProviderDescriptor`, `SolverRequest`, `SolverProviderRegistry`, `SolverResolution` and `MultiPluginSolverOrchestrator` provide versioned provider identity, capability filtering, explicit backend/fallback resolution, independent instances, synchronization and checkpoint/rollback foundations.
- `StudySolverComposition` is created per Study execution scope by Application and is supplied to the handler execution context. When a handler creates provider-backed instances through this composition, the execution-scoped recorder captures instance ID, provider/plugin identity, provider/contract version, requested/selected backend, fallback reason, numerical contract/tolerance and declared coupling/workload/precision capabilities.
- `StudyCaseDefinition` maintains a deterministic configuration fingerprint and case revision. Application carries both into `StudyRequest`; `StudyService` creates a typed `StudyExecutionManifest` with project/activation/source/topology and draft provenance plus the actual solver-resolution records; `StudyResult` retains that manifest.
- `StudyResultArchive` persists the manifest. The 2026-12-23 correction advances the archive schema to v11: schema 10 accepts either exact historical manifest field set, while schema 11 requires the complete case revision/fingerprint pair. Schema 9 and earlier remain on their existing decode paths.
- This is a connected provenance foundation, not proof that every study family uses provider-backed solvers. The manifest deliberately reports `not_reported` when no provider-backed instance was created.

### Material integration and reproducibility gaps

1. **Provider selection is not yet a mandatory Study Case contract.** The ordinary Study Case request does not itself carry a typed provider request/preference. Resolution occurs when a handler explicitly creates an instance through `StudySolverComposition`; handlers that still use built-in/direct solver paths can correctly produce `not_reported`. Each applicable study family needs an explicit provider integration decision.
2. **The execution manifest is not yet a complete reproducibility manifest.** It records actual per-instance provider resolution, but does not yet guarantee all Study configuration schema/canonicalization versions, solver build/runtime identity, complete plugin composition identity, external inputs, exchange-frame provenance or composition-level checkpoint evidence.
3. **Provider preferences and resolved outcomes need a coherent UI contract.** Libraries exposes provider descriptors read-only; Studies must distinguish user request, resolved provider, selected backend, fallback and unavailable capability without inventing execution claims or resolving historical records against today's registry.
4. **Archive compatibility needs authorized round-trip verification.** Schema 11 source rules now align writer and reader, but old schema 9/10 records, extended schema-10 records, schema-11 records, corrupt/partial manifests and archived detail/export parity have not been executed.
5. **Reproduction policy remains undefined.** Distinguish bitwise deterministic replay, numerical replay within a declared solver contract/tolerance, and provenance-only historical inspection. Provider disappearance/version changes must not rewrite historical meaning.
6. **Backend claims remain capability-specific.** Inspected Motor/Load provider adapters are CPU-only and Generator's default is CPU. A descriptor or separately available inference adapter is not evidence that an electrical dynamics solver actually executed on GPU/NPU.

### Required completion and acceptance

- Make provider request/preference explicit where a study family supports provider-backed execution; record actual resolved instances and fail closed when requested capability cannot be honored.
- Extend the immutable execution manifest with versioned configuration canonicalization, solver build/runtime identity, plugin composition and exchange/checkpoint provenance where those affect reproducibility.
- Preserve exact historical manifest in archive/UI/export; never resolve old records against the current provider registry.
- Define reproducibility tiers and acceptance tolerances per solver family. Keep archive integrity, execution success/currentness and engineering evidence eligibility as separate properties.
- Acceptance: schema 9/10/11 compatibility; manifest round-trip; same manifest produces equivalent outputs within declared contract; changed case/provider/backend/options/composition changes the relevant fingerprint; provider disappearance/version upgrade does not corrupt historical inspection; fallback is visible; project activation/rollback cannot leak solver instances; CPU reference cases precede any GPU/NPU equivalence claim. No such acceptance was executed.

**Disposition:** PARTIALLY IMPLEMENTED — provider registry/resolution, execution-scoped composition, per-instance resolution recording, Study Case fingerprint/revision, StudyExecutionManifest on StudyResult and versioned archive persistence are connected in source. Mandatory provider coverage across study families, complete composition/build provenance, replay policy and engineering acceptance remain open.

**Relationship to STD-017:** STD-017 establishes source/currentness and evidence eligibility; STD-018 establishes exact configuration/provider/backend reproducibility. These are separate dimensions and must not be collapsed into one revision number or archive checksum.



### 2026-12-23 — Study execution manifest and archive contract reconciliation
- Source review at #1696 head `e4bf046761e825e44247bc9dfec60b48648c7057` confirms StudyRequest carries Study Case revision/fingerprint, StudyService builds an immutable StudyExecutionManifest, provider-backed solver compositions record per-instance resolution, StudyResult retains the manifest, and the archive serializes it.
- Found a strict schema-10 reader defect: the writer emitted `case_revision` and `case_fingerprint`, but the reader allowlist rejected both. The implementation tranche now advances the archive writer to schema 11; schema 10 accepts either exact historical manifest field set (without case fields or with both), and schema 11 requires both. A partial pair remains invalid through the manifest contract.
- Provider provenance remains conditional on actual provider-backed instance creation. Built-in handlers may correctly report `not_reported`; this is not equivalent to a provider being resolved. Complete study-family provider selection, composition replay and engineering acceptance remain open. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks were run.


### 2026-12-23 — archived transient comparison eligibility parity
- `compare_study_results()` now applies the same `evidence_eligible` gate to both `StudyResultReadModel` and `ArchivedStudyResultReadModel` operands in the transient trajectory branch. A verified archive checksum alone no longer permits a discarded, stale-draft or manifest/case-provenance-ineligible archived transient result to produce comparison deltas.
- The generic comparison path already checks completion, discard/stale metadata, live/archived evidence eligibility and archive integrity; the register's earlier statement that the generic path lacked those checks was stale and is corrected.
- Static source/fetch-back only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run.


## 20. 2026-12-23 — current #1696 shared-workbench reconciliation delta

**Assessed feature head before this correction:** `b92edc49ba0b59ffccf132d11fc7d10c0cdb5149`. **Target:** PR #1696 integration branch `ui-rebuild/engineering-workbench-foundation`. This section supersedes the older baseline only for the specific composition/alias findings below; it is not a claim that every facility row has been re-audited.

### Unified composition findings
- The canonical workspace registry currently defines five workspace identities: SLD, Control, Protection, Study and Libraries. The seven approved shell navigation destinations are Project, SLD, Control, Protection, Studies, Libraries and Reports. Project is a focused SLD Explorer surface; Reports is a navigation/presentation alias hosted by the Study editor. These aliases must not create duplicate project, Study Case, result or Library authorities.
- The Reports specialized-results page has a construction-time fallback label, but the composition root calls `bind_study_case_panel`; `ReportsWorkspaceView.bind_study_cases_panel` replaces that fallback with the existing Study Cases panel's specialized result widget. This is source integration, not a missing widget implementation. Interactive/engineering acceptance remains pending.
- A real alias-consistency defect was found in `ControlSurfaceHost`: `activate` accepted `reports` as an alias for `study-editor`, but five separate region/widget APIs duplicated a mapping that omitted `reports`. This made navigation aliases inconsistent across editor activation and panel operations.

### Correction applied
- One `_EDITOR_ID_ALIASES` map and `_canonical_editor_id` resolver now govern activation, region visibility read/write/toggle, region-widget injection and required-region validation. `reports` consistently resolves to `study-editor`; `library` and `libraries` resolve to `library-editor`; canonical editor IDs pass through unchanged.
- No duplicate editor, project lifecycle, Study result store, or projection authority was introduced. The correction preserves the existing Core → Application → UI ownership model.

### Product-wide status interpretation
- The facility inventory remains a mixed-status ledger: many discipline facilities are source-present but explicitly awaiting interactive/engineering acceptance; other rows are partial or not implemented. In particular, the prior inventory marks persisted workspace customization, engineering report generation, SLD print/page setup, and Control/Protection arbitration as outstanding. These entries require fresh source reconciliation before being treated as a definitive current inventory.
- The next integration pass must refresh every domain row against the current #1696 head, reconcile duplicate/obsolete register claims, and prioritize end-to-end journeys over isolated widgets: project lifecycle + SLD topology + instrument/channel identity + Control/Protection consumers + Studies/Results + archive/revision provenance.

**Verification boundary:** source inspection and GitHub fetch-back only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run. PR #1696 remains open/Draft and is not merged to `main`.


## 21. 2026-12-23 — workspace preference persistence source re-audit

Baseline: #1696 head 799aa57b97f2555b2f61d318febaf02f78866cf8.

- Corrected the stale WB-009 NOT IMPLEMENTED classification. Source already contains a QSettings-backed WorkspacePreferenceStore, immutable/schema-validated per-workspace preference records, region-visibility and splitter-size capture in WorkspaceRealizer, save/load/reset orchestration in WorkspaceController, and composition-root injection from main.py.
- WB-009 is now PARTIALLY IMPLEMENTED; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING because end-to-end restore behavior, cross-window/display sizing, complete region coverage and reset semantics still require acceptance.
- Preferences remain UI presentation state outside project packages and Core/Application engineering revisions; no second preference authority was introduced.
- Source inspection only. No tests, imports, compilation, CI/workflows, startup, runtime or GUI checks were run.


## 22. 2026-12-23 — shared region visibility contract reconciliation

- The current source had a shared-host integration gap: ControlSurfaceHost delegated every region visibility mutation to editor.set_region_visible, but Control, Protection and Study editors expose canonical region_widget and preference signals without that setter. Those panel operations therefore failed through the common host route even though the widgets were present.
- ControlSurfaceHost now applies a guarded generic fallback for those editors, refusing to hide structural header/canvas/status regions and emitting workspace_preferences_changed only when a user visibility value actually changes. SLD/Libraries continue using their own editor setters.
- LibraryEditor now publishes visibility and splitter-preference signals. Its splitter movement and user visibility changes feed the existing WorkspaceController/QSettings persistence path, rather than waiting only for a later workspace transition.
- WB-008 and WB-009 remain PARTIALLY IMPLEMENTED; interactive splitter/visibility/maximize/restore/restart acceptance remains required.
- Static source/fetch-back only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run.


## 23. 2026-12-28 — SLD drawing activity lifecycle study

- Added `audit/SLD_DRAWING_ACTIVITY_HOW_WHY_STUDY_2026-12-28.md` as the source-trace record for how drawing actions work and why their engineering invariants exist.
- Confirmed that the SLD controller already has persistent presentation commands, while equipment placement and some wire authoring still use Application-owned DraftNetwork state. DraftNetwork is persistent authoring state, not merely a transient preview.
- Confirmed that selection/deletion currently reconciles SLD presentation, Core Network and DraftNetwork identities and dependencies. This is a material migration dependency for eliminating the separate Draft SLD lifecycle.
- Target remains one persistent SLD authoring document. Incomplete/unbound drawing elements must persist; Core receives only explicit, validated electrical operations through Application transactions. Geometry and route shape do not establish connectivity.
- Detailed placement, terminal identity, wire/reconnect, geometry, insertion, deletion/history, persistence/recovery and downstream-consumer traces remain open. Status: PARTIAL; no SLD drawing acceptance claimed.
- Source-only review. No production code changed; no tests/imports/compilation/lint/CI/workflows/startup/runtime/GUI/numerical checks were run.


## 24. 2026-12-28 — equipment placement/configuration/binding trace

- Added `audit/SLD_EQUIPMENT_PLACEMENT_CONFIGURATION_BINDING_STUDY_2026-12-28.md` with the placement lifecycle from transient CreationContext through persistent DraftEquipment, validation, Core command preparation and transactional promotion.
- Confirmed position-first placement is intentional: an incomplete equipment symbol can be placed before all engineering parameters and terminal connections are ready. The trusted Application creation-contract registry, not UI metadata, governs eventual Core creation.
- Confirmed endpoint resolution at promotion uses actual DraftConnection incidence; DraftEquipment endpoint declarations do not independently create topology. Core identities are deterministically derived and collision-checked; equipment commands are dependency-ordered and prepared before mutation.
- Current architecture has three state layers: transient creation session, persistent DraftNetwork authoring aggregate, and persistent SLD presentation document. The first should remain transient; the second is the migration target to absorb into the single persistent SLD authoring document/Application boundary.
- Open: SLDController.add_node reconciliation, Inspector updates/reload, durable diagnostic recomputation, binding record semantics, saveability without Core promotion, and commit undo/redo/recovery. Status remains PARTIAL; no production implementation or runtime acceptance claimed.
- Source-only study. No tests/imports/compilation/lint/CI/workflows/startup/runtime/GUI/numerical checks were run.


## 25. 2026-12-28 — post-placement Inspector/configuration lifecycle

- Added `audit/SLD_POST_PLACEMENT_INSPECTOR_CONFIGURATION_STUDY_2026-12-28.md`.
- Confirmed selection resolves the persistent authoring item by exact draft ID, reconstructs parameter metadata from the canonical CreationDefinition and fences the Inspector target by project ID, activation generation and SLD document ID.
- Confirmed Apply Draft Changes submits typed intent through EngineeringParameterEditor → Application.prepare_draft_engineering_update → UpdateDraftEquipmentCommand. The same DraftEquipment identity is updated; the transaction captures an inverse; the authoring revision changes; cached validation is invalidated; DraftChanged refreshes the Inspector projection.
- Confirmed current diagnostics are recomputed from a detached authoring snapshot and Core promotion independently revalidates trusted contracts before mutation. Post-placement edits do not rely on transient CreationContext.
- Migration must preserve typed parameter metadata, command/undo semantics, scope fencing, diagnostics, specialist Inspector editors and stable SLD identity. Add explicit creation-contract/schema versioning. Keep ordinary save of incomplete drawing separate from Core electrical promotion.
- Save/reopen restoration is supported by the previously traced DraftNetworkCollection persistence/bootstrap design but remains runtime-unverified. Status PARTIAL; no production code changed or runtime checks run.


## 26. 2026-12-28 — terminal identity, snapping and endpoint resolution

- Added `audit/SLD_TERMINAL_IDENTITY_SNAPPING_ENDPOINT_STUDY_2026-12-28.md`.
- Confirmed terminal-role reconciliation across EquipmentDefinition, CreationDefinition, SymbolDefinition anchors and Core terminal roles. Symbol anchors remain local presentation geometry, not electrical identity.
- Confirmed committed and draft symbols map terminal anchors through their active graphics transforms into scene coordinates. MouseEventAdapter converts the 10-DIP viewport acquisition radius to scene tolerance using the inverse affine transform's maximum singular value, supporting zoom/affine-aware endpoint acquisition.
- Confirmed Canvas hit testing detects overlapping terminal ambiguity and wire crossing ties without choosing by stacking order. SnapSystem resolves exact committed/draft terminals and Bus attachments; EndpointIdentityAdapter discards UI terminal_id and produces canonical Core EndpointReference or scoped DraftEndpointReference.
- Confirmed WireTool rejects grid-only positions as electrical endpoints, binds the gesture to the active SLD document, uses Application preflight and submits explicit endpoint references. Route geometry remains presentation metadata.
- Migration must preserve terminal-role/schema reconciliation, stable draft-to-Core identity mapping, transformed anchor/index refresh, visibility/layer policy, ambiguity correction UX and separate Bus attachment identity. Full Core handler/movement lifecycle/runtime verification remains pending. Status PARTIAL; no production code changed or runtime checks run.


## 27. 2026-12-28 — wire creation, routing, reconnection and persistence

- Added `audit/SLD_WIRE_CREATION_ROUTING_RECONNECTION_PERSISTENCE_STUDY_2026-12-28.md`.
- Confirmed WireTool captures two explicit canonical endpoints, holds only transient preview during pointer movement, captures active document/layer, rejects same-equipment terminal pairs, preflights and submits one Application command. Mixed draft/Core endpoints are represented as scoped DraftEndpointReference and remain authoring-only.
- Confirmed ConnectionRouter generates orthogonal collision-aware scene-space paths. Route crossings never create electrical junctions. Route payload stores interior bends; endpoints are semantic references resolved from anchors.
- Confirmed DraftConnection commands support create, route-only update, endpoint reconnect and remove with document/project/activation/revision fencing and transaction inverses. Route edits preserve incidence; reconnect preserves connection ID, route and layer.
- Confirmed committed Simple Wire mutates Core Network and Application pre-commit creates a deterministic independent SLD companion (`sld-wire-{core_id}`) in the same transaction. Core delete/reconnect reconciles companion; SLD-only deletion of projection-owned wire is rejected; route editing is presentation-only.
- Confirmed Core Network, SLD presentation collection and DraftNetworkCollection persist separately and activation audits/reconciles Core-bound SLD companions.
- Migration must move durable draft connection identity/endpoints/scope/route/layer/revision/preflight/validation/history/clipboard/branch-replacement and promotion mapping into persistent SLD authoring records. Open items include UI invocation coverage for route/reconnect, draft-commit route transfer, presentation-vs-topology revision classification, Junction SLD projection contract and runtime save/reopen acceptance. Status PARTIAL; no production code changed or runtime checks run.


## 28. 2026-12-28 — equipment transforms and wire attachment

- Added `audit/SLD_EQUIPMENT_TRANSFORM_WIRE_ATTACHMENT_STUDY_2026-12-28.md`.
- Confirmed committed equipment movement uses Application `SetSLDNodePositions`; mixed Core/draft movement uses `MoveSelectionBatchCommand`; group rotation/scale/mirror uses `SetSLDNodeTransforms` after all-or-nothing selection preflight and commits with one identity-guarded transaction inverse.
- Confirmed terminal anchor positions are resolved from stable semantic endpoint descriptors against transformed symbol snap points. EquipmentItem position/geometry signals refresh SnapSystem's spatial index.
- Confirmed renderer route signatures include resolved endpoint coordinates, so node movement or symbol transform invalidates prior route projection. Automatic routes recalculate around current obstacles. Engineer-owned orthogonal routes retain authored bends and add transient endpoint elbows. Manual routes retain bends without the orthogonal-elbow guarantee.
- Confirmed draft wire projection signatures include resolved endpoint positions, preventing stale geometry after draft equipment movement. Reconnection remains a separate electrical mutation and preserves the opposite endpoint/connection identity.
- Open: single-symbol transform UI path, manual route movement policy, mixed draft group transforms, listener cleanup, transform-order parity and runtime acceptance. Status PARTIAL; no production code changed or runtime checks run.


### 2026-12-28 — Cross-workspace equipment terminal availability
- Recorded requirement that insertion of one canonical equipment instance automatically exposes its applicable power terminals in Power/SLD, control interfaces in Control, and measurement/instrument interfaces in Instrumentation.
- Preserved the distinction between shared canonical identity and workspace-specific projection: equipment ID plus semantic terminal role remains authoritative; display numbering/designations are deterministic, scoped labels and must not become endpoint identity.
- Source evidence: EquipmentDefinition/CreationDefinition/SymbolDefinition/Core terminal-role reconciliation; MeasurementChannel source-terminal validation; SLD physical instrumentation carrier and terminal-block-point projection; documented Application transactional insertion flow.
- Not yet source-proven: automatic discovery/rendering of newly inserted interfaces in Control and dedicated Instrumentation canvases, general interface-domain taxonomy, numbering allocator and cross-workspace reload/undo behavior.
- Required next: trace InsertEquipmentIntoConnectionCommand/ElectricalInsertionService, transaction rollback/history, semantic event publication, and each workspace's read-model/projection consumer. Status PARTIAL/source-only; no production code changed or runtime checks run.

### 2026-12-28 — Equipment insertion and cross-workspace terminal projection trace
- Traced immutable insertion command, ElectricalInsertionService, canonical equipment creation and terminal connection mutations, original Simple Wire replacement, transactional SLD reconciliation, and semantic ElementCreated/TopologyChanged/NetworkChanged/SLDPresentationChanged events.
- NetworkReadService already exposes detached terminal inventory (terminal ID, semantic role, endpoint ID and optional phase/conductor metadata); current inventory does not classify Power/Control/Instrumentation interfaces or provide a general designation policy.
- ControlUpdateCoordinator refreshes the Control read model for its declared Control/MeasurementChannel/InstrumentationWiring events but excludes equipment insertion, ElementCreated, TopologyChanged and NetworkChanged. Automatic equipment terminal discovery in the Control canvas is not source-proven.
- InstrumentationWiringService owns a separate explicit physical wiring inventory and terminal-point/tag allocation. Electrical insertion does not automatically create terminal-block points, physical wiring records or MeasurementChannels. SLD instrumentation projection consumes existing inventory and does not create connectivity.
- Next design increment: typed interface semantics on canonical equipment terminals; enriched Application read model; consistent equipment/interface change event; Control and Instrumentation projection consumers; explicit physical record/channel authoring; deterministic scope-aware designation allocation; undo/redo and reload reconciliation. Status PARTIAL/source-only; no production changes/runtime checks.

### 2026-12-28 — Decision: remove separate Draft SLD lifecycle
- Product direction: one persistent SLDDocument owns the complete drawing and all durable authoring intent, including incomplete/unconnected equipment and completed authoring connections. No separate Draft SLD concept, DraftNetwork save gate or parallel canvas snapshot should remain in the target architecture.
- Source confirms current split: SLD documents persist under `presentations`; DraftNetworkCollection persists separately as `draft_networks`. DraftEquipment/DraftConnection contain engineering parameters, terminal contracts, endpoint mappings, validation state, route/layer and creation-command metadata that must be migrated, not discarded.
- SLDDocument must gain a versioned authoring model. Stable authoring-element/node/terminal/connection identities persist through save/reopen and promotion. Core remains authoritative only for validated equipment and topology; saving the SLD never promotes the whole drawing.
- Transient cursor/gesture previews remain transient. Explicit per-element/subgraph promotion validates detached Core candidates and atomically updates Core plus SLD bindings while retaining the same visual node.
- Legacy `draft_networks`/`draft_network` payloads must migrate losslessly to their exact SLD documents before new serialization omits the old keys. Preserve project-history and recovery semantics.
- Next: complete DraftNetwork consumer/field matrix and define canonical SLD authoring schema before deleting any legacy class/consumer. No production code changed; implementation/runtime acceptance pending.

### 2026-12-28 — Draft SLD field migration matrix and canonical document schema
- Source-level field matrix completed: DraftEquipment, DraftConnection, DraftEndpointReference, DraftNetwork and DraftNetworkCollection mapped to document-owned SLD authoring records or Application session fences.
- Proposed versioned `authoring` payload inside each SLDDocument. It contains stable authoring element/connection identities, typed terminal contracts/endpoints, engineering parameter values and provenance, creation command contracts, validation state and explicit bindings to visual SLD nodes/connections and optional Core entities.
- SLDModel remains the visual geometry/presentation model; SLDDocument becomes the single persistent aggregate. Do not duplicate position or route authority. Terminal contracts declare roles; only semantic authoring connection records establish incidence. Geometry never implies topology.
- Activation generation is a transient Application fence, not durable engineering identity. Preserve project/document scope and monotonic revisions; distinguish presentation revision from engineering-authoring revision.
- Consumer transition matrix covers Tool Shelf placement, Inspector, WireTool/SnapSystem, deletion, transforms, route editing, insertion, canvas composition, persistence/recovery, undo/redo, studies and cross-workspace interfaces.
- Detailed report: `audit/SLD_SINGLE_DOCUMENT_FIELD_MIGRATION_MATRIX_AND_SCHEMA_2026-12-28.md` (commit c502882). Status: design/source study only; no production implementation or runtime acceptance.

## 2026-12-28 — SLD single-document/no-Draft implementation programme

Consolidated the accepted no-Draft SLD decision and all related source studies into `audit/SLD_NO_DRAFT_OUTCOME_ANALYSIS_AND_IMPLEMENTATION_PLAN_2026-12-28.md` (commit `f4f4a8c4c0b9430465623d9afced38de8d1989df`). The implementation is explicitly an ownership migration, not deletion/renaming of DraftNetwork. SLD document ownership, Application transaction boundary, Core authority and UI projection responsibilities are reconciled. The plan defines the renderer-neutral authoring schema/identity contract, six dependency-ordered phases (source baseline; schema freeze; document aggregate/API; user-journey migration; single projection/cross-workspace read models; persistence migration; lifecycle retirement), failure semantics and acceptance matrix. Immediate prerequisite is Phase 0: trace ordinary ModelPlacementTool/CreationContext placement and inventory every DraftNetwork consumer. Status: DESIGN/PLAN RECORDED; no production code changed; no tests, runtime, GUI or numerical acceptance claimed.


[2026-12-28] OPEN PR / CONTRIBUTION RECONCILIATION — PRESERVE PR #2022 BASE
Recorded `audit/OPEN_PR_CONTRIBUTION_RECONCILIATION_2026-12-28.md` (commit e7b359e8069a350dec4bb0bc58aa752f13875fab). Seven open PRs identified: #2022 integration PR plus #2092–#2097. Preserve #2022 head branch `balance/engineering-workbench-continuation-2026-12-25`; do not merge #2022 into main during this work. #2092 is a broad 82-commit/21-file divergent contribution requiring selective source reconciliation; its history already contains the stale committed-wire correction also carried by #2093. #2095 is an older duplicate of #2096 mirror-text correction. #2096 and #2097 are complementary but both touch `ui/canvas/symbol_preview_item.py`, so integrate sequentially. #2094 is a distinct zoom-independent wire-selection correction. All contributions are Draft and based on older snapshots; direct merge attempt was rejected by GitHub because PRs remain Draft. #2097 also reports dirty merge state. No PR was merged or closed; no production source changes in this inventory pass. Next: recovery point, selective #2092 reconciliation, then #2094/#2096/#2097, then close #2093/#2095 only after supersession is proven. Source metadata/patch inspection only; no runtime/test/GUI acceptance.


[2026-12-28] PR #2092 selective source reconciliation — created recovery branch `recovery/pre-pr-reconciliation-2026-12-28` at exact pre-reconciliation head `d915276a908791d824a69ab2998c5dbade463aa1`. Recorded `audit/PR2092_SELECTIVE_SOURCE_RECONCILIATION_2026-12-28.md` (commit `2cbc4c93f7514c0e4ec36ebe0c13cbda8dd086c1`). Corrected PR identity: #2092 head is cross-fork `madhuri196mishra-cpu/GridForge`, not a same-repository branch. Compare metadata: merge base `9bea7d2dac830bcad6e752c555c007f2cc436c20`, 82 commits ahead / 36 behind current #2022 integration head; mergeability unknown and PR remains Draft. Classified all 21 changed paths (12 source, nine audit/register/product requirement). Reviewed source patch themes: Application Edit/Study guards, scheduler transition, mode projection, safe dirty-SLD close, Control/Study Inspector gating, FBD input retention, Protection navigation feedback/accessibility, MenuPlugin host menu ownership, SLD stale-route retirement. The stale-route correction duplicates #2093 and must be integrated once. No PR source changes applied yet; no PR status changed, merged or closed. Next action is hunk-level reconciliation against latest current Application and main.py; no tests/runtime/GUI acceptance claimed.


[2026-12-28 — PR #2092 source integration milestone] Application mode authority integrated in `core/application/application.py` commit `6c0c1a3775df68c5d434f414a511d134929add75`: added `_require_study_mode`, scheduler-transition protection, Study Mode guards for Study Case and Study execution paths, Edit Mode guards for Control/Protection/Instrumentation/phase-domain paths, and fetched back all 22 targeted method guards. Composition/mode projection and dirty-SLD-close safety integrated in `main.py` commit `965cc87a698f6b60fd186ddb559ad2f9d5ca868c`: stop running/paused Control scheduler before Study Mode; cancel SLD/Control/Protection transient interactions; project mode to Control, Protection and Study Editor; disable Study actions and Study Editor tools in Edit Mode; apply initial Study Editor mode; and preserve dirty SLD documents unless the user explicitly chooses Save or Don't Save. Kept existing workspace/panel action route registrations and enabled-state aliases pending full action-consumer audit; no routes removed in this pass. Fetch-back verification confirmed each intended main.py hunk. PR #2092 remains Draft/open and is not merged; no tests/imports/compilation/CI/startup/runtime/GUI/numerical checks performed.


[2026-12-28 — PR #2092 editor/workspace reconciliation] Selective mode-aware UI changes integrated and fetched back: `ui/control/control_inspector.py` commit `fec5b48ca350a57bd888e6dc078b67f84a558668` adds a persistent edit-state gate to Control mutation controls while retaining inspection; `ui/control/control_workspace.py` commit `c42fc12fe77d92505c8f33e6f7351c2c3a039a16` projects mode into the Control Inspector/toolbar and cancels transient Control work in Study Mode; `ui/editors/study/study_editor.py` commit `1dcf921f6cc93f9210d770d5965ea2a8996b7d21` gates Study tool shelf/settings by mode; `ui/panels/study_cases_panel.py` commit `dcf742267e59a35342e730b718f6d6109057f1f3` gates case authoring/edit/run actions while preserving result inspection/cancellation; `ui/control/fbd/fbd_workspace_view.py` commit `a77bc561d08d0c2ddc23781417262e494c2b9854` adds accessible names/descriptions and retains variable form inputs unless the Application command reports success; `ui/protection/protection_workspace.py` commit `84692c1e4e90ea617dc185327c05ea40770396bd` gates Protection editing, projects mode, cancels transient preview work and improves physical-wiring navigation feedback/status accessibility. All six files fetched back. No tests/imports/compilation/CI/startup/runtime/GUI/numerical checks performed; mode acceptance remains pending.


[2026-12-28 — PR #2092 menu/action ownership reconciliation] `ui/plugins/menu_plugin.py` integrated at commit `43545395bbc289676c14e789923a91f1c140bf38`: reuses MainWindow's existing QMenuBar; tracks only plugin-owned top-level menus; shutdown removes only those menus and preserves the host menu bar/Modes menu; removes duplicate Workspaces and auto-generated Tools menus; moves Network Topology/Map under View → Network Views and Reports under Studies. Fetch-back verified host ownership, safe shutdown and menu taxonomy. Deliberate compatibility deviation from PR: retained legacy workspace action definitions in `ui/core/action_catalog.py` and handlers in `main.py` because repository search found `ui/plugins/shell_plugin.py` still dispatches `view.sld_workspace`, `view.control_workspace`, `view.protection_workspace` and `view.study_workspace`. Removing those definitions/handlers without migrating that consumer would break its workspace switcher. Also did not apply PR's MainWindow Study submenu root-trigger hunk; child workspace actions already enter Study Mode through `_select_study_workspace`, so extra root-trigger behavior was not accepted without UI interaction evidence. MainWindow's broader mode/action consumers remain under review. No tests/imports/compilation/CI/startup/runtime/GUI checks performed.


[2026-12-28 — PR #2093 enhanced VIS-WIRE-01 reconciliation] The PR #2093 variant adds an essential retry safeguard beyond the overlapping #2092 change: after retiring the old realized route, clear `_render_signatures[connection_id]` so the next synchronization cannot reuse the obsolete signature and skip reconstruction. Integrated in `ui/canvas/sld_canvas_render_system.py` commit `754fe561ff48264f7c060ee4be807147362e693d`. #2093 also proposes SH-11 reference-matrix and remaining-task traceability entries; these are being reconciled append-only. PR #2093 remains open until the source and records are fetched back and the duplicate disposition is confirmed.


[2026-12-28 — PR #2093 disposition] All unique #2093 source behavior is integrated into the #2022 working branch, including the enhanced stale render-signature invalidation after ownership-aware route retirement. Its SH-11 matrix and remaining-task traceability entries were reconciled append-only and fetched back. PR #2093 was closed (not merged) after source/record verification; no contribution history was merged or rewritten. Runtime/GUI acceptance remains open.


[2026-12-28 — PR #2094 VIS-WIRE-02 integration] Integrated `ui/canvas/mouse_event_adapter.py` commit `f5e586a7a127105d9f712f729f7c8f6d62141726`. Simple Wire selection now has a fixed 6-DIP acquisition tolerance, inverse-transform-derived broad-phase scene query, and exact closest-route-point distance in viewport coordinates. Existing terminal/node priority and fail-closed equal-distance crossings remain. SH-11 reference matrix and remaining-task entries were reconciled append-only; source and records are source-fetch verified only. Zoom/rotation/high-DPI GUI acceptance remains open; no tests/imports/compilation/CI/startup/runtime/GUI/numerical checks performed.


[2026-12-28 — PR #2094 disposition] VIS-WIRE-02 source correction and its SH-11 reference-matrix/remaining-task traceability entries are integrated and fetched back on the #2022 working branch. PR #2094 was closed (not merged) after source/record verification; contribution history was not merged or rewritten. Zoom-level, transform and high-DPI interaction acceptance remains open.


### 2026-12-28 — SH-11 VIS-DRAW-03 preview rendering parity
- Corrected the transient SLD SymbolPreviewItem text primitive path to use the committed EquipmentItem local counter-reflection behavior for X-only and combined X+Y mirror states.
- Source implementation only; visual preview → placed draft → committed acceptance across mirror/rotation combinations remains pending. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks were run.


[2026-12-28 — PR #2095/#2096 disposition] The final VIS-DRAW-03 mirrored preview-text correction from #2096 and all unique SH-11/Workbench register entries are integrated and fetched back on the #2022 working branch. PR #2096 was closed (not merged) after integration. PR #2095 was confirmed as an older duplicate of the same source correction and closed (not merged). No contribution histories were merged or rewritten. Visual mirror/rotation acceptance remains open.


### 2026-12-28 — SH-11 VIS-DRAW-05 Bus attachment geometry
- Corrected draft Bus attachment marker and snap-point projection so the orientation stored in the creation state is applied once by the parent SymbolPreviewItem transform, not once by both the Bus geometry definition and parent transform.
- Preserved Bus attachment identity/cardinality and left committed Bus/Core paths unchanged. Source implementation only; cardinal-orientation and wire-attachment GUI acceptance remains pending. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks were run.


[2026-12-28 — PR #2097 disposition] VIS-DRAW-05 draft Bus attachment transform correction and its SH-11/equipment-transform traceability updates are integrated and fetched back on the #2022 working branch. PR #2097 was closed (not merged) after source/record verification; contribution history was not merged or rewritten. Cardinal-orientation, attachment-index and wire endpoint visual acceptance remains open.


[2026-12-28 — PR #2092 audit/IA reconciliation] Added the Phase 0 function-ownership/action-surface inventory and Phase 1 main-window IA blueprint as separate audit artifacts. Reconciled the Edit/Study journey matrix and Application mutation-boundary audit into Engineer_Journey_Functional_Traceability_Register.md; appended the Study Mode, Phase 0/1 and native-menu ownership follow-through to the product requirements, remaining-task register and auxiliary-interaction audit; added the source corrections to Master Audit Register; updated the SLD visualization/wiring audit to reflect VIS-WIRE-01 source correction and its still-open failure-recovery acceptance. Added MainWindow Study Mode parent action so mode selection is independent of active workspace. Compatibility deviation retained: workspace action definitions/handlers remain because ShellPlugin still dispatches those IDs; duplicate menu exposure was removed, not the underlying compatibility routes. See the Phase 0 inventory reconciliation note. No tests/imports/compilation/CI/startup/runtime/GUI/keyboard/screen-reader/numerical checks performed.


[2026-12-28 — PR #2092 final selective reconciliation] Completed the source/audit pass on the #2022 working branch. Integrated Application Edit/Study mode guards and scheduler transition protection; main.py mode propagation, Study action gating, initial Study Editor/Study Case panel mode and explicit dirty-SLD Save/Don't Save safety; Control/Study/Protection mode-aware Inspector/workspace gates; FBD variable input retention/accessibility; Protection wiring-navigation recovery/accessibility; MainWindow Study Mode parent action; MenuPlugin host QMenuBar ownership/safe teardown and consolidated menu taxonomy; and SLD stale-route retirement. Reconciled Phase 0 function/action ownership inventory, Phase 1 MainWindow IA blueprint, product requirements, Engineer Journey traceability, auxiliary-interaction follow-through, Master Audit records, SLD visualisation/wiring audit, SH-11 matrix and remaining-task entries. Fetch-back verified the source and documentation changes. Deliberate compatibility exception: retained legacy workspace action IDs/handlers in ActionCatalog/main.py because `ui/plugins/shell_plugin.py` still dispatches them; removed duplicate menu exposure only. Also retained the workspace aliases in `_action_enabled` until that consumer is migrated. PR #2092 remains Draft/open until disposition is recorded. No tests/imports/compilation/CI/startup/runtime/GUI/keyboard/screen-reader/numerical checks performed; all visual/interaction and exhaustive bypass acceptance remains open.


[2026-12-28 — PR #2092 disposition] Selectively reconciled all unique reviewed source and audit contributions into the #2022 working branch and fetched back the resulting files. PR #2092 was closed (not merged) because its 82-ahead/36-behind cross-fork history was not safe for wholesale merge. The only deliberately un-applied changes are deletion of legacy workspace action definitions/handlers and the related `_action_enabled` aliases; they remain for the live `ui/plugins/shell_plugin.py` consumer and are documented as a compatibility dependency. No history was rewritten or force-pushed. Exhaustive plugin/shortcut mutation-bypass and visual acceptance remain open.


### 2026-12-28 — SH-11 VIS-DRAW-04 symbol bounds and clipping
- Added one renderer-neutral SymbolDefinition.local_bounds contract including declared dimensions, primitive paint extents, line stroke expansion and committed hit-test envelope.
- Applied the same bounds to committed EquipmentItem, transient SymbolPreviewItem and PaletteSymbolAdapter fitting. Precise committed selection shape and all symbol/terminal identities remain unchanged.
- Source implementation only; catalogue-wide palette/preview/committed visual and high-DPI acceptance remains pending. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks were run.


[2026-12-28 — PR #2098 disposition] VIS-DRAW-04 canonical primitive bounds are integrated across SymbolDefinition, EquipmentItem, SymbolPreviewItem and PaletteSymbolAdapter. SH-11 matrix, SLD visualisation/wiring audit and remaining-task acceptance criteria were updated and fetched back. PR #2098 body was corrected to remove the stale claim that #2097 remained open; #2098 was then closed (not merged) because its fork base was stale and all unique source/record changes are preserved on #2022. No history rewrite or force-push. Catalogue-wide visual/clipping/high-DPI acceptance remains open.


[2026-12-28 — PR #2099 SLD Study Mode projection] Integrated `ui/editors/sld/sld_editor.py` commit `0242b3eb57e2e1c89ffcc8edc3691cf0b9261239` and extended `main.py` mode propagation/initialization in commit `c385e35c82636de9730e089995ef3b718a0cade4`. Study Mode disables the SLD Tool Shelf and Tool Settings while retaining canvas selection/navigation, Project Explorer and Inspector access. The SLD editor receives the same Application-owned mode as Control, Protection, Study Editor and Study Case panel; no new mode owner or command authority was added. Engineer Journey, SH-11 reference matrix and remaining-task acceptance entries updated. Source fetch-back only; SLD read-only GUI/keyboard/shortcut acceptance remains open. No tests/imports/compilation/CI/startup/runtime/GUI/numerical checks performed.


[2026-12-28 — PR #2099 disposition] SLD Study Mode presentation correction is integrated and fetched back on the #2022 working branch. `SLDEditor.set_workbench_mode()` gates Tool Shelf/Tool Settings while preserving SLD inspection/navigation; main.py projects the Application-owned mode into the SLD editor during transitions and initial composition. Engineer Journey, SH-11 matrix and remaining-task records were updated. PR #2099 was closed (not merged) after verification; no fork history was merged or rewritten. Read-only SLD GUI/keyboard/shortcut acceptance remains open.


## Final open-PR inventory and #2022 preservation — 2026-12-28

- Open PR inventory rechecked after contribution reconciliation: **#2022 is the only remaining open PR** in `SubhenduMishra29/GridForge`.
- PRs #2092, #2093, #2094, #2095, #2096, #2097, #2098 and #2099 were closed without merging their fork histories after their unique reviewed source/audit contributions were selectively integrated into the #2022 working branch. #2095 was a duplicate of #2096. #2093/#2094/#2096/#2097/#2098/#2099 each have their distinct SH-11 source and acceptance records.
- #2022 remains open/Draft against `main`; do not merge it into `main` as part of this work. GitHub reports `mergeable=false` / `mergeable_state=dirty` against `main`. This is an integration-base condition, not a reason to rewrite/reset the branch. Preserve history and reconcile the base delta as a separate explicit step; do not use mergeability as permission to force or rewrite the integration branch.
- All source and register changes in this pass were fetched back. No tests, imports, compilation, CI/workflows, startup, runtime, GUI, keyboard, screen-reader or numerical checks were run. Visual/interaction acceptance and the five-commit base reconciliation remain open.


## 2026-12-29 — SLD insertion binding revision integrity
- Series-insertion SLD reconciliation now requires an explicit, non-negative Core topology revision; the service no longer converts a missing revision to zero.
- Application reads the post-mutation Core `NetworkState.topology_revision` through a fail-closed accessor before constructing the two replacement SLD connection bindings.
- This change addresses missing-revision ambiguity for the series-insertion path only. It does not yet establish equipment binding-generation semantics or complete live connection freshness validation, pair-removal compensation, branch replacement and all mutation/undo paths.
- Verification: changed source files fetched back from the #2022 working branch. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks performed. Engineering acceptance remains pending.


## 2026-12-29 — SLD equipment identity lifecycle contract

- Audited Core equipment identity, registry membership, command history and Core persistence against the SLD v5 typed binding contract.
- Logical equipment ID, immutable equipment incarnation, and SLD binding generation are separate concepts. The binding generation is scoped to the SLD binding lifecycle; it is not the project model revision.
- The incarnation identity must be created once for a command creation and retained across undo/redo of that command, persisted in Core model DTOs, restored on project load, and referenced by the SLD node binding.
- Deletion invalidates the active binding; undo restores the captured original Core object/incarnation and prior binding snapshot; redo replays the same creation command and must not accidentally attach an obsolete binding to a different incarnation.
- Legacy Core DTOs and SLD bindings without incarnation evidence remain legacy-unqualified until controlled recommission/rebind. Visible equipment ID and runtime Network membership token are insufficient substitutes.
- Design decision only: no schema or source code changed. Next audit maps all equipment creation commands/services and SLD v5 persistence/migration paths before implementation. Source-only; no tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks. Engineering acceptance pending.

## 2026-12-29 — A3.12 Core creation and persistence migration inventory

- Central ModelCommandHandlers routes Core creation across Bus, Grid, Generator, SynchronousMachine, Load, Motor, Shunt, Reactor, Solar, Line, Transformer, Cable, Switch, Breaker, Disconnector, Fuse, Capacitor, CT, CVT, PT and Battery service families. Creation commands are spread across multiple command modules; implementation cannot be limited to Bus or one service.
- Command is immutable and CommandManager redo re-executes the original command instance. This supports retaining a stable incarnation UUID in the creation command payload, provided all command constructors, handlers and services forward the same value.
- ModelDTO currently persists type, ID, state and terminal records only. `model_to_dto()` excludes `_gridforge_network_token`, correctly treating it as runtime-only. Core serialization schema is version 1.
- Critical mismatch: internal SLDNode typed v5 serialization includes `core_binding`, but the canonical persisted SLD schema is version 4. `migration.py` canonical schema-4 validator still accepts the legacy `equipment_id` field and rejects typed `core_binding`. The in-memory and persisted binding contracts are therefore not aligned.
- Project schema migration (currently 1→13) and SLD schema migration (currently 1→4) are independent pipelines and must be coordinated without conflating their version numbers.
- No code/schema changes. Before implementation, complete the direct Core-construction/service inventory and trace SLDDocument serialization, deserialization and binding reconciliation. Source-only; no tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks. Engineering acceptance pending.

## 2026-12-29 — A3.13 direct construction and SLD persistence path audit

- Active project presentation persistence is `ProjectWorkspaceAdapter.collection_serializer` → `SLDDocument.to_dict()` and `collection_deserializer` → `SLDDocument.from_dict()`. These are the active `.gridforge` routes.
- Active SLD v4 serialization calls `SLDModel.to_dict()` and `SLDNode.to_dict()`, which preserve legacy `equipment_id` but omit typed `authoring` and `core_binding`. The `to_v5_dict()` / `from_v5_dict()` APIs are separate opt-in paths and are not wired into the active workspace adapter.
- `SLDDocument.from_dict()` validates canonical schema 4 before rebuilding `SLDModel`/`SLDNode`; typed v5 Core binding therefore does not survive the active persistence path.
- Core restore is distinct: `deserialize_network()` uses `object.__new__(model_type)`, restores DTO state and terminals, then registers each object. `model_to_dto()` persists model state and terminals but excludes runtime `_gridforge_network_token`.
- Normal Application creation flows through `ModelCommandHandlers` → `ModelService` facade → domain service constructors → Network registration. Direct model construction/network registration also exists in lower-level engineering/bootstrap/test setup and must be classified separately.
- Correction to A3.12: CommandManager re-executes the immutable original command, but existing creation command constructors do not carry an equipment-incarnation UUID. `command_id` is command identity, not equipment incarnation. A command-carried token is a proposed insertion point, not current behavior.
- A safe coordinated implementation must update creation command payloads, handlers/services, Core model/DTO/network serializer, active SLDDocument adapter path, canonical SLD schema validator/migrations and binding reconciliation together. No source/schema changes in this audit. Next: finish direct-construction/import/bootstrap inventory and enumerate typed binding creation/reconciliation callers. Source-only; engineering acceptance pending.

## 2026-12-29 — A3.14 final ownership and reconciliation audit

- Normal Core creation is Application command → central handler → ModelService facade → concrete domain service → Core constructor → Network registration. The create command currently carries command_id, not an equipment-incarnation token.
- Core project restoration is a separate import/reconstruction path through deserialize_network() and ModelDTO; it reconstructs runtime objects and registers them. Active SLD project restoration is separately wired through ProjectWorkspaceAdapter to the v4 SLDDocument.from_dict() path.
- SLDCoreEquipmentBinding is currently caller-supplied as a mapping and materialized by the SLD node type. SLDService validates logical equipment ID but has no authoritative incarnation validation or binding-generation allocator.
- Application._coordinate_pre_commit is the cross-layer transaction coordinator. It currently reconciles nodes by logical equipment ID; SLDService owns the corresponding presentation mutation and inverse operations. In-memory snapshots retain typed binding fields, but active v4 SLD persistence omits them.
- Ownership target: Core ElectricalObject owns immutable durable incarnation identity; immutable create command allocates/carries the stable token across redo; Core DTO/network serializer persists/restores it; NetworkRegistry remains membership authority only; SLDService owns binding-generation lifecycle; Application pre-commit remains transaction orchestrator; SLDModel remains sole node/connection collection owner and SLDConnection sole route owner.
- Reconciliation must compare logical ID plus incarnation. Delete invalidates; undo restores captured incarnation and binding snapshot; redo reuses the original command token. Restore order: Core network, SLD document, then strict binding reconciliation. Legacy records without proof remain legacy-unqualified pending explicit recommission/rebind.
- Coordinated implementation sequence: Core identity contract → all create command/handler/service paths → Core DTO/schema migration → canonical SLD schema/validator migration and active workspace adapter → SLD binding-generation allocator/validation → all mutation, insertion, branch, deletion, restore, undo/redo rollback paths → source fetch-back. No source/schema changes in this audit. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks. Engineering acceptance pending.


## 2026-12-29 — A3.15.5 Core creation-family and direct-construction matrix

- Audited all `core/model/*.py` files on the #2022 working branch. ElectricalObject-derived equipment includes Bus, Grid, Generator, SynchronousMachine, Load, Motor, Shunt, Capacitor, Reactor, Solar, Battery, Branch/Line, Cable, Transformer, Switch, Breaker, Disconnector, Fuse, CT, CVT, PT, RTD and Thermocouple. Terminal, EndpointReference, conductor/wiring value objects are not equipment identities. Relay is a separate non-ElectricalObject protection model; TemperatureInstrument is a separate aggregate and must not be silently forced into the Core equipment contract.
- Creation commands are distributed across model_commands, battery, breaker, capacitor, motor, measurement, PT, reactor, relay, solar and synchronous-machine command modules. Domain service owners include bus, grid, generator, load, motor, shunt/capacitor, reactor, solar, battery, branch/line/cable, transformer, switching, measurement, PT and synchronous-machine services. ModelService is a delegation facade only.
- Every command must allocate/carry one immutable incarnation token and forward it unchanged through handler and domain service. Every concrete ElectricalObject constructor must accept/forward it to ElectricalObject. Redo must reuse the command payload token. DTO restore must preserve the persisted token. Direct bootstrap/import/engineering construction must be classified as trusted creation, replacement preserving identity, or restoration.
- Special review items: BranchModelService constructs replacement candidates; measurement service owns CT/CVT; switching service owns four device families; shunt service also creates Capacitor; PT has a dedicated service; RTD/Thermocouple constructors exist outside the main electrical equipment creation command set. Relay and TemperatureInstrument require separate domain-identity decisions.
- No source/schema changes in A3.15.5. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks. Engineering acceptance pending.

## 2026-12-29 — A3.16 SLD equipment identity implementation readiness

- Re-fetched active #2022 source: Core ElectricalObject has no incarnation field; ModelDTO/Core serialization v1 has no incarnation evidence; SLDCoreEquipmentBinding carries equipment_id + binding_revision only; active SLDNode serializer omits typed binding; ProjectWorkspaceAdapter remains on SLDDocument v4 to_dict/from_dict; opt-in v5 is not active.
- Defined coordinated batches: Core identity/subclasses; all creation command/factory/handler/service propagation; direct construction/import/bootstrap/replacement classification; Core DTO/network schema migration; SLD binding/reconciliation; canonical SLD schema/validator/migration and active adapter; then lifecycle/rollback/undo-redo integration and fetch-back.
- Before implementation, resolve the legacy-unqualified node representation in v5, retain or migrate the serialized binding_revision name, verify all indirect/specialized create-command factories, and classify every direct construction/replacement route. No identity may be inferred from logical equipment ID or runtime membership token.
- No source/schema changes. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks. Engineering acceptance pending.

## 2026-12-29 — A3.17 identity compatibility blockers resolved

- Schema-v5 legacy node representation frozen: migrate a v4 non-null equipment_id into core_binding with qualification="legacy_unqualified", preserved logical ID and null incarnation/generation. This is an unresolved reference, not an active binding. Nodes without a Core reference keep core_binding=null; authoring intent remains separate.
- Retain binding_revision as the persisted/API name, but define it exclusively as SLD binding-lifecycle generation. Qualified bindings require canonical incarnation UUID plus non-negative generation; legacy-unqualified records have neither.
- Freeze creation command owners: model_commands (Bus/Grid/Generator/Load/Shunt/Line/Transformer/Cable/Switch/Disconnector/Fuse), battery, breaker, capacitor, motor, measurement (CT/CVT), PT, reactor, solar and synchronous-machine. B2 must search all indirect creation factories/call sites. command_id remains distinct; redo reuses command-owned equipment_incarnation_id.
- Direct new ElectricalObject construction is trusted creation and receives a generated token if omitted; command paths explicitly forward command token; restore passes persisted token; legacy import explicitly remains unqualified. Line↔Cable conversion preserves incarnation because branch ID and exact endpoints are retained; undo/redo preserve the token. Relay and TemperatureInstrument remain separate.
- No source/schema changes. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks. Engineering acceptance pending.

## 2026-12-29 — A3.18 B1 Core equipment incarnation identity implemented

- `ElectricalObject` now owns immutable `equipment_incarnation_id`; omitted identity generates a canonical UUID, explicit `None` is legacy-unqualified, and malformed/non-canonical UUID values are rejected. The Ellipsis default sentinel is forwarded through model constructors so omission and explicit legacy `None` remain distinct.
- Propagated the optional incarnation argument through the Core equipment constructors: Bus, Grid, Generator, SynchronousMachine, Load, Motor, Shunt, Capacitor, Reactor, Solar, Battery, Branch, Cable, Transformer, Switch, Breaker, Disconnector, Fuse, CT, CVT, PT, RTD and Thermocouple. Logical ID equality/hash semantics are unchanged.
- Changed source files were fetched back; constructor signatures and forwarding were checked. Command token allocation/redo propagation, DTO persistence/restore, import classification and SLD binding remain open in B2–B7. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks. Engineering acceptance pending.

## 2026-12-29 — A3.19 B2 command-owned equipment incarnation propagation

- The immutable `Command` envelope now generates and freezes one canonical `equipment_incarnation_id` for `model.create_*` electrical-equipment commands, excluding the separately owned Relay aggregate, and for the two electrical insertion command types. It remains distinct from `command_id`; immutable replay retains the same payload token. The envelope exposes the token and can produce an immutable copy with a specified token.
- Model handlers preserve the payload token while removing only presentation-only fields. Domain service creation APIs and Core constructor calls forward the token for Bus, Grid, Generator, Load, Shunt, Capacitor, Line, Transformer, Cable, Switch, Breaker, Disconnector, Fuse, Battery, Motor, CT, CVT, PT, Reactor, Solar and SynchronousMachine. `ModelService` facade uses kwargs for most services and explicitly forwards the Breaker token.
- `ElectricalInsertionService` carries the outer insertion command token into nested create commands for series insertion and PT/CVT shunt attachment. `PlaceBusCommand` and the CreationCommitIntent path use the common Command envelope. `transformer_commands.py` and `create_bus.py` are compatibility re-exports, not independent command constructors. Relay and measurement-channel commands remain excluded.
- Source files fetched back and inspected for token generation, signatures, constructor forwarding and nested insertion preservation. Line↔Cable replacement remains B3. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks. Engineering acceptance pending.

## 2026-12-29 — A3.20 B3 direct construction and branch replacement

- `BranchModelService.replace_branch_model()` now forwards the original branch's exact `equipment_incarnation_id` into the replacement Line or Cable. Logical branch ID and exact canonical endpoints remain unchanged; undo restores the original object and redo replacement retains the same incarnation.
- Ordinary direct construction is classified as trusted new equipment and uses the base constructor's generated UUID default. Application create commands supply their command-owned token. Legacy import/restore must explicitly pass `None`; Core deserialization remains the separate DTO reconstruction route in B4 and must not generate a token for historical records.
- Inspected the active Application bootstrap composition; no direct Core equipment construction owner was found there. Network restoration uses `object.__new__` and DTO state restore and is deferred to B4. Branch replacement file fetched back and its identity-preservation path verified. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks. Engineering acceptance pending.


### SLD equipment identity — B4 Core persistence (2026-12-29)
- Added explicit `equipment_incarnation_id` to the Core ModelDTO representation and canonical UUID/null validation.
- Historical DTOs with no field restore as legacy-unqualified; no identity is generated during restore.
- Network deserialization restores incarnation before validation and registry insertion. The generic state payload no longer owns the backing identity field.
- Core serialization schema remains v1; the optional DTO field is backward-compatible. Source-only fetchback; engineering acceptance pending.


### SLD equipment identity — B5 binding qualification (2026-12-29)
- `SLDCoreEquipmentBinding` now distinguishes `qualified` from `legacy_unqualified`, carrying `incarnation_id` and nullable `binding_revision`.
- Qualified bindings validate canonical UUID and non-negative generation; legacy bindings carry null evidence and cannot authorize Core reconciliation.
- SLDService allocates document-scoped monotonic binding generations for new Core-backed projections and checks exact equipment ID + incarnation on update. Same-incarnation updates retain the existing binding generation.
- Older typed binding payloads are treated as legacy-unqualified. Delete fencing and active schema-v5 persistence wiring remain open. Source-only fetchback; engineering acceptance pending.


## 2026-12-29 — PR integration base reconciliation

- Root open-PR inventory: PR #2022 is the sole open PR in SubhenduMishra29/GridForge. The Madhuri and Panda contributor repositories have no open PRs. Keep #2022 Draft and preserve its working branch; do not merge it into main as part of this integration pass.
- Integrated main's five-commit base delta into `balance/engineering-workbench-continuation-2026-12-25` using merge commit `1baf24c67e53043d8aa3928ef9149e502db2903e`. The merge has branch head `ecfb02d1fd2f5962c715fc8a3b30142df8febd4e` as first parent and main `6330c1bdd9372c98da2ffa7d25b50fa8ac430527` as second parent. The reconciled branch tree was retained after source comparison: plugin host identity, worker deadline validation and DWG host composition were byte-identical; Drawing Manager and DWG README branch versions contain later scope-error handling and schema-4 viewport/extents contracts.
- Current compare: branch is ahead of main by 1277 commits and behind by 0. This is base-history reconciliation only; it does not establish PR #2022 completion or runtime/GUI acceptance.
- Closed, unmerged contribution branches were retained where their work was already selectively integrated through newer merged PRs or superseded by a later tranche. No bulk merge or force-push was performed. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/ODA/security/numerical checks were run.


## 2026-12-29 — SLD equipment deletion identity fencing (B5.2)

- Selection-delete batch now returns one child result record per immutable child command (command ID, command type, ApplicationResult). Application verifies complete coverage, uniqueness and command ownership before using the results.
- For every `model.delete_*` child and standalone delete, the removed Core object is checked against the requested logical equipment ID and passed to SLDService as the authoritative incarnation evidence.
- Qualified SLD bindings must match both logical equipment ID and exact `equipment_incarnation_id`. Legacy-unqualified or missing bindings are left unresolved without SLD mutation; a qualified mismatch aborts the shared transaction. Orphaned qualified nodes clear their active binding, while undo snapshots retain the original binding.
- Removed duplicate Line/Cable equipment reconciliation from the standalone branch-delete path; the Core connection companion and equipment node are each reconciled once.
- Source fetch-back only. B5.2 acceptance, undo/redo regression, active SLD v5 persistence and B5.3 replacement checks remain open. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks were run.


## 2026-12-29 — SLD Line/Cable replacement incarnation continuity (B5.3)

- Application passes result.value (the replacement Core branch) into SLD branch-model reconciliation. Core Line↔Cable replacement retains the original incarnation UUID, branch ID and endpoint object references.
- SLDService requires the replacement object to match branch ID/type and the existing branch node's qualified Core binding. It rejects legacy/missing binding, duplicate node identity, stale kind, orphan lead links, incomplete lead pairs and unrelated direct-connection collisions.
- Successful conversion updates the branch node's semantic element_type and the paired lead connections' connection_kind only. It preserves the existing binding generation, route geometry and endpoint identities. Undo restores exact node/lead property snapshots and checks object identity/state before restoration.
- New branch projection paths verify the Core object's type against branch_kind and pass the authoritative Core object into AddSLDNode, producing a qualified new binding generation.
- Source fetch-back only. B5.3 undo/redo regression and full engineer-journey acceptance remain open; no tests/imports/compilation/CI/workflows/startup/runtime/GUI/ODA/numerical checks were run.


## 2026-12-29 — B6 active SLD v5 persistence dependency audit

- Active ProjectWorkspaceAdapter remains on SLD schema v4 (to_dict/from_dict). Typed v5 methods are not active.
- The current v5 document envelope lacks the frozen document/engineering/presentation revision counters. SLDConnection v5 serialization requires an explicit intent and a Core binding for any bound intent.
- Live production paths still omit required typed connection data: SLDController.add_connection drops typed refs/intent/binding; branch lead and Simple Wire projection paths construct connections without complete v5 intent/reference/binding contracts.
- v4 compatibility migration currently emits null node core_binding when no resolver can prove identity; it must emit typed legacy_unqualified binding with preserved logical ID and null incarnation/generation, while retaining original payload in quarantine.
- SLD schema validation and Core association validation remain v4-specific. ProjectPersistenceService validates the presentation collection during load before workspace deserialization, so migration/validation/save activation must be coordinated.
- B6 implementation order: v5 envelope/revisions/quarantine; typed connection intent/reference/binding propagation; v4→v5 compatibility adapter; v5 structural/Core association validation; active persistence/workspace adapter; source regression and authorized save/reopen acceptance. Project package schema version remains independent.
- No B6 schema activation or runtime claim. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks.


## 2026-12-29 — B6.1 SLDController typed connection forwarding

- SLDController.add_connection now preserves typed source/target references, connection intent and Core connection binding when forwarding to AddSLDConnectionCommand. It also forwards connection kind, Core connection grouping ID, presentation owner and projection source.
- This closes the controller's typed-data dropping gap only. Missing intents/references are not synthesized here; branch-lead and Simple Wire projection paths plus v4 migration still require explicit v5 contracts. Source fetch-back only; acceptance pending.


## 2026-12-29 — B6.2 Core terminal identity contract conflict

- SLD v5 core_terminal currently requires terminal_id. Core Terminal has no independent persisted ID; canonical Core endpoint identity is owning equipment ID + terminal_role (EndpointReference and TopologyEndpointReference).
- Do not synthesize terminal_id from a display label or role. Either align the SLD v5 endpoint union to equipment_id + semantic_role or introduce durable Core terminal IDs across Terminal, EndpointReference and TopologyEndpointReference with migration. Recommended: align SLD v5 to the existing Core identity and keep terminal designation/numbering separate.
- Await explicit approval before changing the frozen endpoint schema. B6 remains open.

## 2026-12-29 — B6.3 Core terminal identity alignment — SOURCE IMPLEMENTED

- User approved retaining Core's existing terminal identity: owning equipment ID + semantic role. No independent durable Core terminal ID is introduced.
- SLD v5 `core_terminal` now requires `node_id`, `equipment_id` and `semantic_role`; optional phase/conductor/terminal-block fields are non-identity qualifiers. The synthetic `terminal_id` field has been removed from the typed reference contract.
- Simple Wire insertion/replacement endpoint projection no longer fabricates an `equipment_id:role` terminal ID. It persists the Core equipment+role identity.
- Source fetch-back confirmed both changes. Structural/Core association validation, typed intents for all live connection paths, v4 migration and active v5 persistence remain open. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks; acceptance pending.

## 2026-12-29 — B6.4 typed SLD v5 Core association validation — SOURCE IMPLEMENTED, ACCEPTANCE OPEN

- Added a schema-v5 association-validation path in Application ValidationService; the existing v4 association path remains intact.
- Qualified node bindings must resolve to the exact Core equipment ID and matching equipment incarnation. Legacy-unqualified bindings remain unresolved and are not inferred/upgraded.
- `core_terminal` references must resolve through their SLD node to the matching qualified Core equipment binding and to exactly one actual Core Terminal owned by that equipment with the requested semantic role.
- Typed endpoint references are parsed strictly, checked against connection node IDs, and compared with the typed Core connection binding endpoints for bound intents. Missing endpoint/binding data and active Core bindings on unbound intents are rejected.
- Core connectivity record/revision verification and non-Core domain endpoint association validation remain open. v5 persistence is not activated. Source fetch-back only; no tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks; acceptance pending.

## 2026-12-29 — B6.5 bound Core connectivity record verification — SOURCE IMPLEMENTED, PROVENANCE LIMITATION RECORDED

- Bound v5 associations now resolve the authoritative Core connectivity record by canonical connection ID and verify record identity, record discriminator and ordered endpoint pair against the typed SLD references.
- A source revision greater than the current Network topology revision is rejected. SLD route geometry is never used as evidence of Core topology.
- Core ConnectivityStore has no per-record creation revision. The validator therefore cannot prove the exact historical creation event if a connection ID is reused; the binding source revision is range-checked, not independently attested by a record-level revision. Do not claim stronger provenance until Core stores that evidence or connection-ID non-reuse is made an explicit invariant.
- Source fetch-back only. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical checks; acceptance pending.

## 2026-12-29 — B6.6 authoring and Bus endpoint validation — SOURCE IMPLEMENTED, DOMAIN INTEGRATION OPEN

- `authoring_terminal` references now resolve through the SLD node's explicit authoring contract, require no active Core equipment binding, and match exactly one terminal interface by semantic role plus supplied qualifiers.
- `bus_attachment` references now validate through Core EndpointCompatibility against the authoritative Network Bus attachment.
- Control-pin, measurement-channel, instrumentation, protection and IEC 61850 endpoint references fail closed in the Core-only validator until their owning domain aggregate validators are supplied. They are not treated as Core Terminal references.
- Source fetch-back only. Domain resolver integration, strict v5 envelope/revision validation, migration and active v5 persistence remain open. No tests/runtime checks; acceptance pending.

## 2026-12-29 — B6.7 per-document revision ownership audit — DESIGN FROZEN, IMPLEMENTATION OPEN

- `RevisionService` is the existing Application-owned revision authority but currently tracks project-wide `ProjectRevision` only. Its transition journal owns project-level undo/redo revisions.
- `SLDService` is bound to the Application-authoritative active SLD document and mutates inside the outer CommandManager transaction. `DocumentManager` is a dirty-state projection, not a revision authority.
- SLD command envelopes do not carry a common document identity or expected-document-revision fence. The selection-delete batch has a document_id check, but other SLD commands do not. A post-commit counter increment cannot prevent stale commands.
- Frozen implementation contract: per-document counters remain Application-owned; every SLD command carries document_id + expected_document_revision and is checked before mutation; one document revision advances per successful outer transaction; engineering/presentation counters advance by explicit semantic classification; undo/redo advance monotonic counters and never restore prior revision values; activation rollback snapshots include per-document revision state.
- No partial counter implementation was made. It must be integrated at command dispatch, transaction commit, undo/redo and persistence boundaries as one coherent change. No tests/runtime checks; acceptance pending.


## 2026-12-29 — SH-11 A3.19/A3.20 legacy SLD identity recommission
- **Inspector facility:** a selected legacy-unqualified SLD equipment node can open an explicit identity review. The dialog presents the retained logical equipment ID, live Core incarnation UUID and equipment type; it requires deliberate confirmation and an engineering basis note.
- **Application facility:** read-only preview resolves the active project's authoritative Core Network and returns detached identity evidence. UI does not query or retain live Core objects.
- **Command facility:** recommission is an immutable Application command. The service rechecks node/binding snapshot, logical identity, incarnation UUID and equipment type before allocating a monotonic binding generation.
- **Persistence/undo facility:** typed bindings are retained by SLD node serialization and schema migration. The high-water mark is stored in document metadata. Undo restores only an unchanged original node/binding/evidence state and never rewinds the generation allocator.
- **Boundary:** no Core equipment identity, logical equipment assignment, electrical parameters or topology are changed. Legacy values remain unqualified until an engineer explicitly confirms the exact live incarnation.
- **Status:** source implemented on the SH-11 continuation branch; tests, runtime, GUI, persistence round-trip and engineer acceptance not performed. Facility remains unaccepted pending authorized verification.


## 2026-12-29 — A3.17 Line/Cable incarnation constructor compatibility
- Line now accepts and forwards the canonical equipment incarnation into Branch.
- Cable's malformed Branch super-call is corrected and forwards the same identity field.
- Line↔Cable replacement uses a legacy-safe identity read; missing historical evidence remains `None` rather than being inferred.
- Selectively integrated from PR #2113 onto the current #2022 continuation head. Source-only; acceptance pending.


## 2026-12-29 — SH-11 VIS-DRAW-06 palette stroke-weight parity
- Equipment palette rendering now respects explicit canonical line `stroke_width` metadata, including the heavier Busbar primitive; the painter override is scoped and restored.
- Source-only integration from PR #2100. Visual reference and GUI acceptance remain pending.


## 2026-12-29 — SH-11 SLD-08 reconnect preview direction
- Empty-route direct-wire reconnect previews now use endpoint-specific orientation and correct elbow construction for source versus target replacement.
- Existing authored route bends and Core/Application topology ownership remain unchanged. Source-only integration; GUI acceptance pending.


## 2026-12-29 — SH-11 SLD live zoom status
- The existing SLD status strip now projects the current zoom percentage from `NavigationController`; workspace teardown unregisters the listener before canvas disposal.
- No duplicate navigation state was introduced. Source-only integration; GUI acceptance pending.


## 2026-12-29 — SH-11 VIS-DRAW-01 annotation collision and viewport clearance
- SLD annotation layout now avoids visible equipment, conductors and phase-domain overlays, and keeps non-selectable labels within the viewport through transient translation. Selectable terminal-block labels preserve authored positions.
- Pan/scroll, zoom and resize notifications refresh layout. The #2107 combined correction supersedes #2101/#2104; GUI/reference acceptance remains pending.


## 2026-12-29 — SH-11 Phase 1F spatial-canvas zoom and Control selection
- Control Ladder, Protection and FBD now display live zoom from the canonical NavigationController, with workspace listener cleanup before canvas disposal.
- Control authoring selection is single-target; additive multi-target or mixed-domain selection clears both Control selection domains and suppresses recursive projection callbacks during reconciliation.
- Source-only selective integration from PR #2122; GUI, keyboard and accessibility acceptance pending.


## 2026-12-29 — A3.18 SLD Line/Cable stale-incarnation fence
- Branch replacement now requires the exact incarnation captured by the selected SLD branch node; Core rejects missing or changed incarnation tokens before model replacement.
- SLDController resolves the canonical branch node and paired FROM/TO leads, validates identity/type consistency and submits canonical endpoints plus the expected incarnation.
- Branch presentation audit distinguishes legacy-unqualified identity from live-incarnation mismatch. The implementation uses the current `SLDCoreEquipmentBinding.incarnation_id` contract; stale PR #2114 field names were not carried forward.
- Source-only integration; runtime and engineering acceptance pending.


## 2026-12-29 — continuation branch consolidation status
- PR #2123 and PR #2124 have been integrated into the #2022 continuation branch; latest head is `dc7b3868d89c875a716dd1649ecf8c438054c5dc`.
- Twenty overlapping or superseded contribution drafts were closed with reconciliation notes; their branches/commit histories remain preserved. #2022 is the only remaining open PR and is still Draft against `main`.
- This is source integration, not acceptance. Runtime, persistence round-trip, undo/redo, GUI, keyboard/accessibility and engineer acceptance remain pending. No tests or runtime checks were run.

## 2026-12-31 — WB-37 dense SLD annotation layout
- Extended the integrated annotation renderer's deterministic collision search with a bounded second ring of positions derived from each label's rendered footprint. Candidate placement remains constrained by non-owner equipment, visible wires, placed annotations, viewport clearance and existing scale/zoom/density rules.
- Preserved independent category visibility and legend synchronization from the integrated annotation suite. Selectable terminal-block labels remain anchored to authored positions to protect drag-to-commit semantics; transient layout never persists geometry.
- Source-level consolidation only. Dense multi-channel, long-label, narrow-viewport, zoom-transition and terminal-drag GUI acceptance remain pending.


## 2026-12-31 — WB-110 editor signal ownership

- Control, Protection and Study editors now retain exact splitterMoved signal/callback pairs and selectively disconnect their own callbacks through the existing EditorHost dispose_editor() lifecycle. Study disconnects before disposing its owned surface; Control and Protection expose idempotent editor disposal. SLD's existing exact callback registry remains unchanged. Properties Inspector, Study Cases and UIUpdateBoundary exact-owner cleanup paths were audited and preserved. Source-only verification; Qt event-loop and full dynamic panel/editor callback inventory remain pending.


## 2026-12-31 — WB-111 panel/editor callback ownership

- InstrumentationEditor now retains exact splitterMoved callback identities and selectively disconnects its own callbacks through retryable dispose_editor() before disposing its owned surface.
- TransientResultView now retains and explicitly disconnects its exact playback timer timeout callback as a retryable disposal step after stopping the timer.
- Existing Properties Inspector, Study Cases, ControlWorkspace, UIUpdateBoundary and composition-root callback cleanup paths were reconciled and preserved. External callback/router/selection-manager unbind ownership for remaining panel widgets and full dynamic callback inventory remain open. Source fetch-back/static inspection only; no Qt event-loop/runtime acceptance.


## 2026-12-31 — WB-112 Element List external binding ownership

- ElementListPanelWidget initializes its selection domain and document activator explicitly, retains the exact selection signal used for its callback, and exposes owner-scoped unbind_selection_manager() plus idempotent dispose(). Disposed fences prevent late row/selection updates and new bindings.
- The composition path is now explicit: main.py owns ElementListProjection and ElementListPanelWidget disposal during startup-failure cleanup and normal UILifecycle presentation cleanup, before EngineeringEditorHost shutdown. ElementListProjection.dispose() clears rows and releases its Application/panel references before panel disposal.
- Source fetch-back and delimiter/string sanity scan only; Python parser, Qt event-loop and runtime acceptance remain pending.


## 2026-12-31 — WB-112 complete panel/editor ownership consolidation

- PanelsPlugin now owns disposal of undetached panels, tracks successful widget disposal separately from dock removal and preserves failed steps for retry. detach_panel() explicitly transfers widget ownership rather than disposing the widget.
- SLDEditor now disposes SLDDocumentTabs and adopted SLD Region widget cleanup hooks. Project Explorer, Equipment Browser, Properties, Element List and Messages panel release contracts are invoked by the actual SLD editor owner.
- StudyEditor now disposes its adopted Explorer/Inspector/diagnostic Region widgets; StudyInspector disposes its adopted dashboard/authoring/command widgets and exact tab callback. Study Cases retains its existing retryable timer teardown.
- PanelManager / PanelInstance remain logical panel lifecycle authorities only; they do not own Qt widgets. No global or blanket signal disconnect was introduced.
- Source implementation consolidated; Qt event-loop, failure-injection and memory-retention acceptance remain pending. See audit/WB_112_COMPLETE_PANEL_EDITOR_LIFECYCLE_2026-12-31.md.

## 2026-12-31 — TCC Protection Coordination Workbench foundation

- Reused the existing Core TCC read model, Application curve read service and Protection coordination result read models.
- ProtectionTCCPanel now uses true base-10 QLogValueAxis axes and keeps physical current (A) and operating-time (s) values in plotted series. It aggregates configured inverse-time curves from multiple selected relays while retaining relay/element identity in the legend.
- TCC panel disposal now disconnects its exact selection callback idempotently and releases retained Application/selection references.
- The full SLD/TCC split workspace, bidirectional SLD selection, fuse/breaker/recloser/motor characteristic providers, device operating bands, phase/ground controls, fault-scenario workflow and TCC report/export remain open. Source-only; no numerical or GUI acceptance.


## 2026-12-31 — WB-113 TCC presentation controls

| ID | Facility / function | Architectural ownership | Source location / evidence | Implementation status | Dependencies | Outstanding work | Acceptance evidence required | Responsible implementation workstream |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| WB-113 | TCC phase/ground visibility and logarithmic grid controls | Core (canonical TCC curve data) + Application (immutable curve projection) + UI (display controls) | `ui/protection/protection_engineering_panels.py`; `audit/TCC_PROTECTION_COORDINATION_WORKBENCH_REQUIREMENTS_2026-12-31.md` | IMPLEMENTED IN SOURCE; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING | Existing IEC/IEEE Application TCC read models and Qt logarithmic axes | Add validated device-family characteristic providers, operating bands/annotations, bidirectional SLD synchronization, coordination grading and reporting. | Verify ANSI 51/51N filtering, major/minor grid visibility, curve correctness, project transitions and interaction in the running workbench. | WB-113 TCC presentation |


## 2026-12-31 — WB-02/WB-03 — Native menu and two-row toolbar icon completeness

- Native menu hierarchy and routed actions exist, but MenuPlugin does not assign QAction icons or accept an icon provider. Icon placement remains open.
- First-row project commands support conditional icons through the supplied provider; workspace navigation actions are currently text-only. Complete the canonical workspace/navigation icon mapping and verify project-command artwork.
- Second-row contextual actions request icons through an icon provider but permit text fallback when artwork is missing. Complete per-workspace icon coverage and verify semantic correctness, order, separators, DPI and state presentation.
- Reuse existing ToolIconAdapter, SymbolRegistry and PaletteSymbolAdapter; retain UIActionRouter authority and do not create another icon/action registry.
- Status: PARTIALLY IMPLEMENTED IN SOURCE; ICON PLACEMENT / ARTWORK COVERAGE OPEN; VISUAL ACCEPTANCE PENDING. See `audit/WB_NATIVE_MENU_TWO_ROW_TOOLBAR_ICON_AUDIT_2026-12-31.md`. No GUI or DPI checks were performed.


### Native menu / toolbar icon integration progress — 2026-12-31

- Native menu actions now request icons through the existing PluginContext `action_icon_provider`; composition supplies the same `_action_icon` resolver used by contextual toolbar and project command actions.
- First-row navigation now accepts an icon provider and uses text-beside-icon presentation. Libraries and Reports use their existing canonical routed action definitions. Project and Instrumentation remain text fallback until semantic artwork is mapped.
- Menu-wide and toolbar-wide icon coverage is still not accepted; absent icon IDs/tool definitions correctly remain without guessed icons.
- See `audit/WB_NATIVE_MENU_TWO_ROW_TOOLBAR_ICON_AUDIT_2026-12-31.md`. Static fetch-back only; no GUI/DPI checks.


### Semantic menu and toolbar icon mapping — 2026-12-31

- Added semantic icon IDs to canonical surface ActionDefinitions and the existing generic glyph catalogue; native menu actions now resolve their icons through the shared ToolIconAdapter.
- All 49 routed menu leaves across 14 native menus have icon metadata or existing common-action icon metadata. Disabled placeholder items for unavailable providers remain disabled and iconless by design.
- MainWindow Edit/Study Mode actions and first-row workspace navigation now receive semantic icons; project commands use their existing canonical action definitions.
- Discipline toolbar equipment actions continue to use their ToolDefinition icon IDs and exact SymbolRegistry artwork. Visual confirmation against the ETAP reference, all 57 reference images, and high-DPI display remains outstanding.
- See audit/WB_NATIVE_MENU_TWO_ROW_TOOLBAR_ICON_AUDIT_2026-12-31.md; status remains OPEN pending visual acceptance.


### Second-row default tool icon coverage — 2026-12-31

- Static inventory confirms 27 default tools have a source identity for their toolbar icon: generic interaction glyphs or exact built-in SymbolRegistry IDs (22 built-in equipment symbols).
- Application action glyphs are isolated in GENERIC_ACTION_GLYPHS so they do not affect contextual_tool_definitions tool classification. ToolIconAdapter separates tool glyph resolution from routed-action glyph resolution.
- Artwork review/approval and normal/high-DPI visual acceptance remain pending; source identity coverage is not equivalent to approved or visually accepted artwork.


### WB-115 TCC core integration — 2026-12-31

- Integrated the three WB-115 source contracts/projections from contributor PR #2212/#2213 into the canonical #2022 continuation.
- Application composition now owns the breaker timing evidence manager, command handler factory, command-producing service and TCC coordination service.
- Project activation restores the candidate project's breaker timing records and lifecycle compensation restores the previous register on failure.
- Canonical project persistence now serializes/deserializes typed breaker timing evidence, enforces project ownership and unique evidence IDs, and admits the field through the canonical allowlist.
- Integration was selective against the current branch; older shared bootstrap/persistence files were not copied wholesale. Tests from the contribution were not ported under tests-later. TCC UI/provider registry/curve acquisition remain open.
- Source fetch-back confirmed the new modules and updated composition/persistence files. No tests, imports, compilation, CI, runtime, numerical or GUI checks were run.


### WB-114/WB-115 integrated TCC workbench and settings — 2026-12-31

- Integrated the canonical Protection SLD canvas and TCC analysis panel in a resizable horizontal splitter; this is one SLD surface plus an adjacent TCC chart, not a second SLD canvas.
- Added current-project/current-activation Protection Study scenario selection, study-supplied operating-point annotations, phase/ground filtering, per-curve visibility, pickup/annotation controls, logarithmic grid, fit/zoom/pan and provenance-checked CSV/HTML export.
- Added accessible ANSI 51/51N settings editor for pickup, IEC 60255 / IEEE C37.112 curve family and TMS/time dial. Updates use the canonical Application command path.
- Application TCC read-model selects TMS for IEC and time_dial for IEEE; dialog retains the two values independently when changing standard. CT primary/secondary basis remains governed by commissioned measurement binding provenance.
- Integrated WB-115 provider contracts, immutable coordination projection, breaker timing evidence service, Application activation/rollback and canonical persistence (see audit/WB115_TCC_CORE_SELECTIVE_INTEGRATION_2026-12-31.md).
- Remaining: validated device-family/provider acquisition and operating bands; equipment-to-relay identity mapping where IDs differ; provider registry and active-workbench binding; visual comparison against ETAP/57-image pack; runtime/engineering acceptance.
- Source fetch-back only. Tests, imports, compilation, CI, runtime, numerical and GUI checks remain unperformed.


### SLD diagnostics/mirroring and transformer 87T contribution reconciliation — 2026-12-31

- Confirmed SLD render-failure diagnostic source is present: authoritative read-model semantic classification, actionable main-window messages, Inspector diagnostic detail, render-diagnostic provider wiring and draft equipment mirror operations.
- Confirmed terminal-anchor audit document from #2154 already exists in the canonical branch.
- Narrowed the Inspector's render-diagnostics provider exception handling to expected boundary exceptions; unexpected failures are no longer silently converted into an empty diagnostic list.
- Confirmed #2158's A3.43–A3.46 transformer 87T evidence, association, adapter, persistence and readiness source is already represented in #2022. The candidate bootstrap is an exact line-subsequence of the current bootstrap; current Application exposes both transformer commissioning read projections and the Inspector carries the read-only 87T status label.
- Confirmed #2155–#2157 are earlier overlapping approval/evidence slices; #2158 is the consolidated source candidate. No older branch was replayed over the consolidated source.
- #2148 integral/external installation mode and transformer fail-closed gates are present. The older standalone winding contract was not ported because the current association model is stronger and carries equipment-incarnation, measurement-binding, CT identity/ratio/polarity/phase, P1/P2 and live-topology evidence. The malformed export hunk was excluded.
- Remaining: finish individual duplicate/supersession accounting for #2130–#2147; perform engineering review and later tests/GUI acceptance. No tests/imports/compilation/CI/runtime/numerical/GUI checks.


### Transformer 87T staged contribution chain — final source disposition — 2026-12-31

- #2130 and #2146 fail-closed transformer evaluation gates are present in the canonical Protection service/kernel.
- #2131 and #2134 are contract/audit checkpoints; no separate source module needs replay.
- #2132 and #2147 winding-to-CT association and live topology are represented by the canonical TransformerDifferentialCTAssociation resolver with explicit transformer/CT incarnation, binding, ratio, polarity, phase, P1/P2 and topology evidence.
- #2133, #2135 and #2136 association lifecycle and readiness are present in the persisted association lifecycle/readiness projections.
- #2137, #2138, #2139 and #2141 typed compensation/supervision evidence is present in the canonical adapter evidence contract.
- #2140 adapter evidence lifecycle/readiness, #2142/#2143 persistence/transactional lifecycle, #2144 exact scheme-configuration fingerprint, and #2145 CT evidence snapshot are present in the #2158 consolidated source already on #2022.
- No older staged branch was replayed. PRs remain open Draft. Engineering acceptance, tests and GUI verification remain pending.


### WB-115 provider lifecycle, source evidence and Study plot binding — 2026-12-31

- Integrated Application-owned TCC provider registry with explicit plugin registration/discovery, version/family descriptor validation, deterministic fail-closed provider resolution, provider identity/version validation and owner-checked unregister.
- Added immutable manufacturer/source citation evidence (manufacturer, equipment model, document title/revision, page, curve reference and optional validated HTTP(S) URI) to provider characteristic results. This is traceability metadata, not proof of authenticity or acceptance.
- Bound provider-derived IEC/IEEE 51/51N characteristic curves into the existing Protection Coordination Study plot using exact project, activation, completed Study, model/topology and explicit breaker association checks. No second SLD canvas or separate grading engine.
- PR #2216 duplicates WB-115 core already integrated; #2217 is superseded by #2219; #2220 is superseded by #2221; #2218 tests-only deferred.
- Remaining: automatic plugin discovery/loading and teardown integration; real manufacturer-backed provider implementations and verified source publications; provider preference persistence; registry-driven UI selection; device-specific tolerance bands; SLD↔TCC cross-highlighting; engineering/GUI acceptance and deferred tests.


### WB-118 — manufacturer TCC catalogue contract — 2026-12-31

- Integrated immutable TCCManufacturerCurveProfile and TCCManufacturerCatalogue in Core.
- Exact profile identity includes manufacturer, equipment model, device family, catalogue revision and characteristic ID; lookup is exact-key only and fails closed on no match.
- Every profile requires at least two increasing current samples, one-to-one operating tolerance bands and at least one detailed TCCSourceEvidence record whose manufacturer/model match the profile.
- Provider-result projection preserves curve samples, operating bands and detailed source evidence; public Core exports updated.
- No real manufacturer curves, ratings, settings or timing values are included. Synthetic test fixtures were not copied under tests-later.
- Remaining: verify source publication authenticity and revisions; ingest real manufacturer catalogues; implement plugin providers for each family; render manufacturer bands/evidence in the TCC surface; complete engineering acceptance.


### WB-114 — IEC/IEEE TCC settings retention — 2026-12-31

**Status: SOURCE CORRECTED; ACCEPTANCE OPEN.** The settings editor retains IEC TMS and IEEE time dial independently while switching curve standards and writes each value to its own Protection setting key through the Application command path. Legacy single-key configurations remain supported by the existing read-model fallback. Device-family providers, manufacturer-backed curves, SLD synchronization, coordination grading, breaker timing, reporting and interactive/engineering acceptance remain open. Source-only; no tests/imports/compilation/CI/startup/runtime/GUI/numerical checks.


### WB-99/WB-100 — ToolEventBus ownership disposition — 2026-12-31

**Status: SOURCE AUDIT RESOLVED FOR CURRENT COMPOSITION.** ToolDispatcher borrows ToolEventBus and releases only its own reference; ToolManager owns tool instances, not the bus. No ToolEventBus/ToolDispatcher instance is wired by the scanned active #2022 startup/presentation/canvas composition. Do not close a borrowed bus or add a duplicate event bus. If the legacy dispatcher is reintroduced, establish one composition-root bus owner and close it only after borrower/subscriber teardown. Remaining dynamic panel/editor callbacks, timers and async completion ownership are still under review; runtime acceptance is pending.


### WB-119 — Protection TCC panel callback ownership — 2026-12-31

**Status: SOURCE CORRECTED; ACCEPTANCE OPEN.** ProtectionTCCPanel retains the exact borrowed SelectionManager signal and callback identity. Disposal disconnects only that subscription, keeps its ingress fence, and preserves unexpected disconnection failures for the existing ProtectionWorkspace retry queue. Shared SelectionManager state is not cleared. Remaining child-panel callback inventory and runtime/event-loop acceptance are open.


### WB-119 follow-up — Protection child panel teardown

ProtectionExplorer and ProtectionInspector now retain exact SelectionManager signal objects and release only their own callbacks. Unexpected disconnection errors propagate to the ProtectionWorkspace retry queue without dropping the retained owner references. Inspector commands and refresh paths reject work after disposal. Remaining: ProtectionGraphicsSurface callback teardown and other workspace/panel ownership inventory; runtime acceptance remains pending.


### WB-119 — Protection canvas lifecycle — 2027-01-01

**Status: SOURCE CORRECTED; ACCEPTANCE OPEN.** ProtectionGraphicsSurface retains exact SelectionManager and QGraphicsScene signal objects, disconnects only its own callbacks and keeps references if cleanup needs retry. Refresh and bidirectional selection callbacks are fenced after disposal. ProtectionWorkspace public refresh, tool activation, diagnostic navigation, measurement-binding navigation and instrumentation rebinding are fenced after disposal. Remaining Protection child widgets, base canvas teardown and runtime/event-loop acceptance remain open.


### WB-119 — Protection Status and Diagnostics lifecycle — 2027-01-01

**Status: SOURCE CORRECTED; ACCEPTANCE OPEN.** ProtectionStatusPanel defers canonical SelectionManager subscription until the retained ProtectionWorkspace owner calls subscribe(), retains the exact signal/callback identity and disconnects it retryably. ProtectionDiagnosticsPanel disconnects only its exact owned Qt item callbacks, releases borrowed cross-workspace references and fences post-disposal navigation. Remaining child panels and runtime acceptance remain open.


### WB-119 — Protection binding and coordination panel teardown — 2027-01-01

**Status: SOURCE CORRECTED; ACCEPTANCE OPEN.** Binding editor callbacks are fenced after disposal, its project-scoped caches are cleared and Application reference released. Coordination results panel similarly fences refresh/study markers and releases Application. Both are owned by ProtectionWorkspace's retryable child cleanup queue. Runtime acceptance remains open.


### WB-119 — Protection interaction controller lifecycle — 2027-01-01

**Status: SOURCE CORRECTED; ACCEPTANCE OPEN.** ProtectionInteractionController now rejects post-disposal tool activation, cancellation, node interaction, unbind and command execution; disposal closes its transient InteractionSession and releases borrowed collaborators. Cleanup failure remains retryable through ProtectionWorkspace. Runtime acceptance remains open.


## 2027-01-01 — WB-119 Protection static-panel lifecycle
- ANSI Protection Function Catalogue and Protection Analysis Coverage now expose disposed-state refresh fences and are explicitly included in ProtectionWorkspace's retryable teardown queue.
- Both are static/read-only UI projections; source review found no external signal subscriptions, Application ownership, timers or worker handles in these two panels.
- Runtime/event-loop and GUI acceptance remain pending.

## 2027-01-01 — WB-115 Application TCC provider discovery
- Existing Application-owned TCCProviderRegistry and evidence-backed manufacturer catalogue contracts are reused; no parallel registry or workbench is introduced.
- Existing ProtectionTCCPanel now exposes provider identity/version/plugin/family discovery in the linked SLD/TCC work region.
- Provider curve calculation remains fail-closed until exact SLD device identity, configuration revision and validated family-specific inputs can be supplied.
- SLD cross-highlighting and manufacturer tolerance/evidence rendering remain open.

## 2027-01-01 — WB-115 provider discovery and TCC contribution reconciliation
- Current branch includes Application TCCProviderRegistry, Application composition/public exports, TCCSourceEvidence, TCCOperatingBand, TCCManufacturerCatalogue and TCC settings authoring path. Overlapping draft contribution source was not copied a second time.
- Existing ProtectionTCCPanel now lists registered providers with provider identity/version, plugin owner, availability and declared device families within the linked SLD/TCC region.
- Exact SLD device/configuration/input binding and provider curve/tolerance/evidence presentation remain incomplete; no plugin characteristic is calculated from inferred inputs.

## 2027-01-01 — WB-122 native menu / toolbar icon placement
- Native MenuPlugin is the sole top-level menu composition; MainWindow project-command and workspace-contextual toolbars already use the shared action router and icon provider.
- ToolbarPlugin now consumes the same icon provider from PluginContext metadata and renders icon-led controls with accessible text fallback.
- SLD symbol rotation actions and Study Cases now carry explicit canonical icon identities.
- Redundant legacy toolbar row consolidation and 57-image visual comparison remain open; no GUI acceptance claimed.

- First-row global commands retain Undo/Redo/Delete; duplicate SLD copies were removed from the second-row contextual action list. SLD-specific select/move/wire/navigation/copy/paste/rotation remain in the contextual row.


### WB-121 — provenance-aware TCC device configuration contract — 2027-01-01

**Status: TYPED CONTRACT IMPLEMENTED; PROJECT PERSISTENCE AND EXECUTION PENDING.** Added immutable project-scoped TCC device configuration, exact equipment/family and provider/plugin identity, explicit manufacturer/model/characteristic/catalogue revision, unit-bearing input provenance and evidence records, and a fail-closed commissioned disposition contract. Public Protection exports and focused tests are authored. This tranche does not yet add canonical project-package persistence, lifecycle activation/rollback, Application commands, provider execution or UI binding. The existing Application TCCProviderRegistry remains the sole provider authority. No tests/imports/compilation/CI/runtime/GUI/numerical/engineering checks were run.


### WB-121 continuation — canonical persistence and lifecycle — 2027-01-01

**Status: CONTRACT + PROJECT PERSISTENCE + LIFECYCLE SNAPSHOT INTEGRATION IMPLEMENTED; COMMAND WORKFLOW PENDING.** Canonical project schema advanced 13→14 with typed TCC configuration persistence, strict identity validation, migration defaults and clone/fork rebinding. Application project activation/rollback now installs the TCC configuration aggregate; ProjectLifecycleService captures and revalidates its immutable save snapshot. Transactional configuration commands, provider execution and UI binding remain pending. Focused tests authored but not run.


WB-121 continuation: the Application TCC configuration service now exposes a transaction-journalled aggregate replacement boundary fenced to exact project and activation generation. Existing device/family identities cannot be silently removed; changed records must preserve configuration identity and advance revision exactly once. Command registration and user-facing create/update/commission/revoke workflows remain pending. Tests authored but not executed.


### WB-124 — commissioned-only TCC calculation engine — 2027-01-01

**Status: APPLICATION CALCULATION SERVICE IMPLEMENTED; COMPOSITION-ROOT/UI WIRING PENDING.** The new service calculates only exact commissioned TCC device configurations for the active project generation, validates canonical Protection association and exact provider/plugin/version/family/catalogue identity, preserves provider source evidence and rejects stale state after provider execution. Results are composed with the existing Protection Study coordination engine and breaker timing evidence. No inferred settings, generated manufacturer data, CT scaling or clearing-time assumptions are introduced. Runtime/test/GUI/numerical acceptance has not been performed.


## 2027-01-01 — Canonical TCC contract and commissioning provenance reconciliation

**Status: CONTRACT AND PERSISTENCE CORRECTIONS IMPLEMENTED IN SOURCE; UI/PROVIDER MIGRATION AND ENGINEERING ACCEPTANCE PENDING.** The canonical provider request combines WB-115 typed scalar/text inputs and family schemas with WB-119 exact catalogue identity. Results are bound to exact device/project/family/configuration revision and requested characteristic; nominal operating times must lie within their corresponding tolerance envelopes. WB-121 now stores typed text inputs, verifies source-kind/evidence linkage per configured input, persists Prepared/Verified/Approved identities, rejects unknown/missing schema-14 TCC fields, and refuses implicit defaults for missing mandatory schema-14 TCC data. WB-120 deep immutable equipment read projection from #2230 is retained. Core association checks validate exact Core equipment and Protection action-target identities for currently supported families; transformer/recloser and topology reachability remain fail-closed/pending. Existing WB-115 UI provider requests and provider implementations still need exact characteristic/request-identity migration. Tests authored, not run; no compile/CI/runtime/GUI/numerical acceptance claimed.

## 2027-01-01 — WB-125 strict Protection TCC request identity

- **Status: SOURCE CORRECTION IMPLEMENTED; ACCEPTANCE OPEN.** Relay provider requests now carry a deterministic exact characteristic identity derived from the configured curve standard and family.
- Exact provider/project/device/family/configuration-revision binding remains enforced by the Application registry; provider results must echo the exact request identity and requested characteristic ID.
- Atomic SLD↔Protection linked selection and provider-supplied tolerance envelopes from #2225 are preserved.
- Remaining: migrate and verify all external relay providers; implement family-specific breaker/fuse/trip-unit/recloser/motor/transformer editors bound to canonical equipment and commissioned settings; prove broader equipment-to-Protection associations; run authorized acceptance.
- Audit: `audit/WB125_PROTECTION_TCC_REQUEST_IDENTITY_INTEGRATION_2027-01-01.md`. No tests/imports/compilation/CI/runtime/GUI/numerical checks were run.

## 2027-01-01 — WB-126 provider-schema TCC device configuration

- **Status: DRAFT EDITOR IMPLEMENTED; FAMILY PROVIDER COVERAGE / ACCEPTANCE OPEN.**
- Added a reusable TCC device configuration editor driven by each available provider's declared family schema; scalar names/units/bounds and textual names are not hardcoded or guessed.
- Draft creation persists exact project/equipment/Protection/provider/model/characteristic identities and uses the Application command transaction. Edit Mode and active-project activation fencing are enforced.
- Publication/test-derived scalar inputs require directly linked evidence. Engineer-entered values without evidence remain draft-only and cannot pass the existing commissioning gate.
- Protection TCC panel opens the editor for the selected ANSI 51/51N relay. Other family entry points and actual providers remain dependent on provider availability and canonical equipment association.
- Audit: `audit/WB126_PROVIDER_SCHEMA_TCC_DEVICE_CONFIGURATION_2027-01-01.md`. No tests, imports, compilation, CI, runtime, GUI or numerical checks were run.


### WB-126 integration correction — 2027-01-01
- Corrected generic characteristic support: manufacturer, exact model and catalogue revision are optional as a complete tuple; partial catalogue identity is rejected. Exact characteristic ID remains mandatory.
- TCC calculation now has an Application composition-root service bound to the existing TCC configuration service, provider registry, canonical Core/Protection association validator and breaker timing evidence service.
- The Protection TCC panel still requires invocation of the commissioned-only calculation service and a commissioned-configuration read projection; no end-to-end UI claim is made.
- Source-only fetch-back. No tests, imports, compilation, CI, runtime, GUI or numerical checks were run.

- WB-126 evidence-link correction: the draft editor now captures the exact provider source-evidence ID instead of generating an unrelated UUID. Commissioned calculation continues to require provider evidence IDs to be a subset of the configuration's explicitly linked evidence records.

### WB-115 SLD/TCC interaction dependency correction — 2027-01-01
- Selectively retained #2225's `QAreaSeries` compatibility export and atomic `SelectionManager.select_linked_identities()` / `select_across_domains()` operations required by the current tolerance-envelope and SLD↔Protection selection UI.
- Selectively retained #2226's TCC-specific `TCCDeviceCurve.equipment_id` identity field; the unrelated transformer/dynamics portions of #2226 remain separate and open.
- No duplicate workbench or selection authority introduced.

### Canonical TCC integration — merge checkpoint 2027-01-01
- PR #2238 merged into `balance/engineering-workbench-continuation-2026-12-25` at `1256813af70b94627cf0ab23d43805798a689e32` (146 commits; 35 changed files).
- The integrated scope is WB-121–WB-126 plus selective #2225/#2226/#2235 corrections. Superseded TCC drafts are closed; #2226 remains open for unrelated transformer telemetry and dynamic-studies work.
- Source-only integration. TCC panel use of commissioned-only calculation, per-input mixed evidence capture, external family providers, full SLD↔Protection journey, tests, GUI, numerical and engineering acceptance remain open.

### TCC PR reconciliation cleanup — 2027-01-01
- Closed stale/diverged TCC drafts #2210–#2213, #2216–#2217, #2219–#2222 as superseded by the current #2022 baseline and merged #2238 integration. Their branches/commit histories remain preserved.
- #2218 is deliberately retained as a tests-only PR for the separately authorized tests-later tranche; no tests were run.
- #2226 remains open for its non-TCC transformer telemetry and dynamic-studies work. Non-TCC audit/reconciliation PRs #2214, #2215 and #2224 remain separate.

### WB-127 — Commissioned-only TCC coordination panel binding (2027-01-01)
- The Protection Coordination Study panel now invokes the Application-owned commissioned-only TCC calculation service instead of constructing provider requests from ordinary Protection relay settings and calling the registry directly.
- Provider identity is fixed by each commissioned device configuration; the coordination panel no longer offers a second provider selector that could override the commissioned provider.
- Existing current/completed/evidence-eligible Protection Study filtering, project activation fences, Study binding validation, curve/tolerance-envelope plotting and refusal diagnostics are retained.
- Draft, revoked, stale and unassociated configurations remain non-executable. This source change does not establish GUI or engineering acceptance.

- WB-127 merge: PR #2239 merged into the #2022 continuation branch at `5303435d58507e7a9382599d0f4c88a3c90aac5c`. The canonical #2022 PR remains open/Draft against `main`; no merge to `main` occurred.

### WB-128 — Multi-function relay TCC identity (2027-01-01)
- TCC configuration identity is now `(equipment_id, device_family, protection_element_id)`, allowing one relay to hold separate 51 and 51N configurations without collision.
- Transactional aggregate replacement, creation uniqueness and draft update identity fencing use the same composite identity. A draft cannot silently retarget another Protection function.
- Coordination snapshots now accept multiple curves for one physical device when each has a distinct Protection-function identity; duplicate device/function pairs and duplicate function identities remain rejected.
- TCC plot labels include the exact Protection-function identity. Existing persisted `protection_element_id` field is reused; no schema migration or second configuration store was added.

- WB-128 merge: PR #2240 merged into the #2022 continuation branch at `de2ab91726d124e39491b0c48f299aa31495a465`; #2022 remains open/Draft against `main`.

### WB-129 — TCC per-function configuration lifecycle UI (2027-01-01)
- The existing Protection TCC panel now reads detached TCC configuration records through the Application facade and lists each exact equipment/Protection-function record with revision, provider, characteristic, status and evidence counts.
- Drafts can be edited through revision compare-and-swap while preserving configuration ID and equipment/family/function/provider identity. Editing is refused if the original provider schema has drifted or the current single-evidence editor cannot preserve per-input provenance.
- Evidence-complete drafts can be submitted to the trusted organisational commissioning provider. Engineer-entered inputs without evidence cannot be commissioned; the UI disables the action and the Application service independently preflights it.
- Commissioned records can be revoked only through trusted authorisation and a mandatory reason. Revoked history is retained, and a new draft successor may be created for the same equipment/family/function after revocation.
- All actions remain inside the existing Protection workbench. No standalone TCC workspace, second store or local authorization mechanism is introduced.

- WB-129 merge: PR #2243 merged into the #2022 continuation branch at `22716d152cce84a404bc93db712cc754e30d2bf8`; superseded PR #2242 closed with its branch/history preserved. #2022 remains open/Draft against `main`.

### WB-130 — Per-input TCC evidence provenance (2027-01-01)
- Each provider-declared scalar input now owns its own source-kind selector and evidence identity/document title/revision/page/locator/source-URI fields; publication/test-derived values require their own evidence link.
- Distinct inputs can use different provenance types and evidence documents. A shared evidence ID is stored once only when all provenance details match; conflicting reuse is rejected.
- Existing drafts with mixed per-input provenance can be opened and edited without flattening their source/evidence associations. Provider identity/version/schema remains fixed during draft editing.
- The schema-driven input/provenance region is scrollable for larger provider contracts.
- Current UI supports one evidence record per scalar input; multiple evidence IDs for a single input remain a follow-up. No synthetic source IDs or evidence are generated.

- WB-130 merge: PR #2244 merged into the #2022 continuation branch at `fb54f662b902ec5d6d3eec2754078613c19a190f`; #2022 remains open/Draft against `main`.

### WB-131 — Multiple TCC evidence records per scalar input (2027-01-01)
- Each provider scalar input can now hold multiple independent evidence records with add/remove controls.
- Existing draft load and save preserve the complete evidence-ID tuple for each input. A shared evidence ID across inputs is stored once only when every provenance field is identical; conflicting reuse is rejected.
- Publication/standard/test source kinds require at least one complete evidence record for the input. Engineer-entered inputs may remain evidence-free drafts but cannot be commissioned.
- The existing scrollable per-input editor contains the complete evidence list; no synthetic evidence IDs or document details are generated.

- WB-131 merge: PR #2245 merged into the #2022 continuation branch at `7b5a6a02c0b0fcb2d7357d92333006a3f4dd053d`; #2022 remains open/Draft against `main`.

### WB-132 — FBD layout persistence and temperature commissioning lifecycle (2027-01-01)
- Selectively integrated Madhuri #2241 into the current #2022 baseline. FBD page/node coordinates are stored in the separate `control_fbd_layout` project payload; `control.fbd_document` persists engineering graph data without x/y. Legacy packages can still derive layout from historical node coordinates.
- Temperature commissioning captures a deterministic evidence snapshot spanning instrument configuration, interface/receiver, calibration, incarnation-qualified terminals, physical wiring carriers, MeasurementChannel identity/source/unit/type and healthy continuity.
- Approval and revocation require the configured organisational provider to authorize and verify its attestation. Append command independently verifies provider attestation, active project/activation, exact scope/evidence/role fields and Edit Mode.
- Append-only records have transaction rollback compensation but are blocked from user undo/redo. Revocation requires a reason, can revoke only the latest approved record, and remains possible after the source/MeasurementChannel has changed; prior approval history is retained.
- Persisted record fields are cross-checked against their immutable evidence snapshot and provider attestation. Legacy records without provider attestation remain unqualified.
- No new workspace was created. Temperature commissioning UI integration into the existing Instrumentation/Control workbench remains pending, as do save/reopen, clone/fork, tests, GUI and engineering acceptance.

- WB-132 evidence completeness correction: the fingerprint also captures the active typed acquisition profile definition, runtime adapter identity/registration, channel quality/validity/freshness and physical acquisition source, plus any bound sampling-filter profile parameters/revision. Approval requires a current non-expired instrument calibration record and a GOOD/VALID fresh acquisition sample from the registered adapter. Absence of a sampling filter is recorded explicitly rather than fabricated.

- WB-132 merge: corrected Madhuri #2241 contribution integrated through PR #2246 at `0ec8262237349823ffca3f1bf17b608edb77fe71`. Original PR #2241 closed as superseded with branch/history preserved. #2022 remains open/Draft against `main`. Temperature commissioning UI wiring remains open in the existing Instrumentation/Control workbench.

### WB-132 — commissioning UI, FBD persistence and project duplication (2027-01-01)
- Added temperature instrument selection, qualification/status and diagnostics, provider-authorized approval, and reason-required revocation to the existing Instrumentation workspace. No separate temperature workspace was introduced. The Application remains the authority and enforces Edit Mode/provider policy.
- FBD node x/y are omitted from serialized Control engineering data. `ControlFBDLayout` is the sole project-persisted geometry owner. Newly imported legacy FBD document coordinates are captured into layout state before serialization.
- Save/load continues through the canonical project package and validates the separate FBD layout against the engineering document. Project clone/fork now explicitly preserves and validates the same page/node layout; Control schema-v2 incarnation identities are persisted and fork-remapped consistently across component, rung, connection, dependency, interlock and action-binding references.
- Source implementation complete. Save/reopen and clone/fork acceptance still require authorized tests and application-level verification; none were run in this source-only tranche.


### WB-134/WB-135 — Protection Zone commissioning integrity and physical endpoint association (2027-01-01)
- Commissioned Protection Zones are fenced to the current, rebuilt and valid Core topology revision.
- Member Protection functions, relay membership, breaker trip/open action mappings and zone trip-target membership are validated as exact associations.
- Each member function requires an owned current-measurement binding. The canonical Protection service revalidates CT P1/P2 component identity and commissioning evidence.
- The canonical ConnectivityResolver is used to resolve protected-object terminals and Bus attachment components, CT measurement boundaries and trip-breaker terminals. Direct terminal-to-Bus attachments are included in the component mapping; Branch-derived equipment types follow the Core topology builder's concrete-class fallback.
- This establishes component-level association only. Directional feeder reachability, interrupting duty, selectivity and time-current grading remain separate engineering requirements. Source-only implementation; verification pending.

### WB-124 — mechanical-power component stage output — integrated 2027-01-01
- Corrected the missing `dataclasses.field` import used by `DynamicStageContext`.
- Added immutable, component-owned `DynamicMechanicalPowerOutput` records. The output is system-MVA-base pu with explicit positive-into-machine sign and exact project, activation-generation, topology-revision, machine and simulation-time provenance.
- Added optional mechanical-power outputs to `DynamicComponentEvaluation` without changing existing two-argument construction. Component identity and duplicate machine publications are validated.
- The coupled DAE path now passes the exact `DynamicComponentStageEvaluation` into `MultiMachineSystem.derivatives`. It rejects stale state fingerprints, Bus-voltage iterates, stage times, lifecycle provenance or system bases; duplicate/unknown machine targets fail closed.
- Mechanical power is a stage-local replacement in the derivative call only. It is not committed as mutable component or Core state, so rejected integrator trial evaluations do not persist a value.
- WB-125 remains open: control-only dynamic components without physical conductor injection need a separate provenance-bound stage contract. GGOV1 block-to-Core adaptation, turbine/system-base conversion and accepted-step-only feedback integration remain pending.
- Source fetch-back only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run.

### WB-125 — injection-free control stage foundation (2027-01-01)
- Added `DynamicControlComponentStageEvaluation`, a separate immutable contract from the electrical `DynamicComponentStageEvaluation`. It carries explicit project, activation generation, topology revision, system MVA base, stage time, exact global-state fingerprint, contexts and evaluations.
- Control-only stage evaluations reject electrical terminal outputs; mechanical-power outputs must match exact component, project, activation, topology, time and system-base provenance.
- Added the optional `component_control_stage_provider` to DAESolver. It runs after the ordinary algebraic network solution and must return a stage bound to the exact DAE state, time, accepted Bus-voltage solution and exact topology revision.
- MultiMachineSystem validates the same stage bundle and consumes its mechanical-power output only for the current derivative evaluation. Electrical injection and control-only stage providers cannot be combined; no empty/fabricated network injection is created.
- Remaining: adapt the GGOV1 block package to the canonical `DynamicComponent` protocol, bind the exact generator machine, convert turbine MW-base pu to system MVA-base pu, provide accepted-step-only discrete feedback commits, and wire the provider through the Application-owned generator-dynamics composition.
- Source fetch-back only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run.

### WB-126 — GGOV1 canonical adapter and accepted-step foundation (2027-01-01)
- Selectively reconciled Madhuri's GGOV1 parameter/block implementation into canonical `plugins/generator_dynamics/`: PID, acceleration, temperature conditioning, load limiter, actuator, turbine/fuel path, selector/coordinator and stateless sampled execution.
- Added explicit plugin-side generator binding and turbine-MW to system-MVA per-unit conversion. The canonical DAE adapter emits immutable `DynamicMechanicalPowerOutput` for the exact machine identity and no electrical terminal-current output.
- Added detached accepted-step checkpoint/attempt records. Candidate FSR advances only through explicit `accept()`; `reject()` returns the unchanged checkpoint.
- Added a PreparedTransientStability control-only stage builder that evaluates all registered components from the exact global state and Bus-voltage solution, accepts an explicit host input provider, and constructs no network injection.
- Prepared transient stage provenance now carries the canonical serialized Core terminal identity and explicit turbine rating for GGOV1 associations; machine identity must match the exact Core equipment owning the terminal.
- **Not end-to-end wired:** exact GGOV1 model factory and persisted configuration schema; PF-derived block initialization/equilibrium reconciliation; dynamic machine Pe/speed projection into GGOV1 inputs; host accepted-step observer/checkpoint lifecycle; Application/StudyService provider composition; mixed electrical-injection plus control-only component composition.
- Source fetch-back only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run.

## WB-127 — Transient component-stage composition boundary
- [x] Reject mixed control-only/electrical-injection component compositions during transient preparation, before solver execution.
- [ ] Implement a unified same-stage contract before supporting mixed compositions.
- [ ] Complete focused tests and authorized transient engineering acceptance.
- Verification remains source-only; no tests/imports/compilation/CI/startup/runtime/GUI/numerical checks.
## WB-129 — GGOV1 end-to-end transient DAE integration — source implementation 2027-01-01
- Registered exact `PSS_E_GGOV1` model version `1.0.0` through the Application-owned factory registry; configuration validation is strict and has no implicit parameter or state defaults.
- The factory binds the persisted component to the exact Core machine, terminal role and Bus, verifies the configured system MVA base against the Power Flow stage, and requires the explicit turbine MW rating and machine nameplate MVA base.
- GGOV1 initialization is checked against the actual converged Power Flow active-power injection and exact classical-machine speed state. The residual is the maximum of all six block derivative magnitudes and turbine mechanical-power/electrical-power mismatch; the factory does not accept caller-asserted equilibrium.
- The Application transient StudyService supplies live machine electrical power/speed at every DAE stage and adds sample interval plus previous accepted FSR/governor feedback from an immutable checkpoint.
- `DAESolver` calls the accepted-step observer only after the integrator returns and endpoint algebraic/DAE evaluation succeeds. GGOV1 checkpoints are prepared as candidates and replaced atomically; intermediate RK stages cannot advance discrete FSR.
- The canonical component stage now carries electrical terminal outputs and control/mechanical outputs together. Control-only components publish no terminal outputs; an empty aggregate node set means no physical current contribution, not a synthetic zero-current terminal. Mixed GGOV1/electrical component sets use this same stage contract.
- GGOV1 `Teng > 0` is supported by an immutable Application-owned accepted-boundary fuel-flow history with linear interpolation. The DAE interval is constrained to `dt <= Teng` (method-of-steps) so intermediate RK stages never read unaccepted trial history; initial prehistory is the Power Flow-verified steady-state actuator fuel-flow value.
- Previous WB-127 mixed-stage rejection is superseded by this unified stage path.
- Verification: source fetch-back only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were performed; OEM/plant model validation remains pending.
### WB-129 correction — machine-base mechanical-power handoff
- Dynamic component mechanical-power outputs are carried on the transient system MVA base. `MultiMachineSystem` now converts them to each machine's exact Core nameplate MVA base before evaluating the machine swing equation.
- The machine-base map is captured in the detached prepared Network and must cover exactly the registered dynamic machines; missing bases are rejected.
- The GGOV1 factory additionally enforces exact association model ID/version and the exact Core equipment identity for its machine binding.

### WB-129 transport-delay completion
- The GGOV1 fuel-path transport delay now consumes an Application-owned immutable accepted-boundary history. Stage queries are linearly interpolated at `t - Teng`; the DAE enforces `dt <= Teng` so no trial stage depends on unaccepted data. Initial prehistory is seeded from the validated Power Flow steady-state fuel flow.
- The Application transient DAE stage-input provider supplies the last accepted selected FSR/governor feedback to every RK stage; only the successful-step observer after endpoint algebraic/DAE evaluation can publish the next checkpoint.
- DAESolver captures and verifies the Integrator's accepted-state callback (exact state and endpoint time), but deliberately defers the GGOV1 FSR commit until endpoint algebraic/DAE evaluation also succeeds.
- Each GGOV1 checkpoint now carries a SHA-256 fingerprint of the exact accepted global DAE state. The stage provider fences checkpoint time/state against the active step-start snapshot; accepted candidates bind to the endpoint state.
- Controller checkpoint and transport-delay history candidates are validated before publication. Integrator failure, endpoint failure or observer rejection leaves the previous checkpoint and delay history in place.
- Source-only fetch-back review; focused tests, numerical stability, OEM model conformance and plant acceptance remain pending.


## WB-129 — bounded GGOV1 accepted transport-delay history — reconciled 2027-01-01
- Accepted-boundary history retention is bounded independently per GGOV1 controller at the next-step cutoff `endpoint - Teng`.
- The latest accepted sample at or before the cutoff is retained as the interpolation predecessor; all newer samples remain. If the cutoff predates the initial steady-state seed, that seed and the subsequent samples remain available.
- Retention is staged with the existing controller checkpoint/history candidates and is published only after the complete DAE endpoint succeeds. This does not change rejected-step rollback semantics.
- Source implementation only; focused transaction/interpolation tests and numerical/OEM/plant acceptance remain pending.

## WB-131 — canonical switching topology in short-circuit snapshots — reconciled 2027-01-01
- `ShortCircuitPreparation` passes the captured canonical Core `TopologySnapshot` into the detached `SequenceNetworkSnapshot`.
- The sequence snapshot retains typed conductive switching-edge identities and validates canonical Bus identity plus project/activation/topology provenance against the physical-conductor snapshot.
- Conductive-edge preservation is evidence transport only; it does not infer individual Breaker current, resolve ambiguous ideal-switch current division, or claim interrupting-duty / ANSI 67 commissioning acceptance.
- Source fetch-back only; no tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run.


## WB-136 — Protection Zone end-to-end commissioning — source reconciled 2027-01-01
- Phase-domain preparation now retains ideal Breaker pole paths as explicit MNA constraints; exact per-pole A/B/C FROM/TO terminal current records are derived from the solver constraint multipliers, not adjacent branch or fault-bus currents. Bus nominal-kV bases and topology provenance are carried into the prepared graph; ambiguous parallel/cyclic ideal paths fail closed.
- Protection Study evaluation seals actual scenario voltage/current phasor pairs for ANSI 67 with project, activation, topology, runtime/configuration, channel, reference-basis, phase-pair and scenario provenance. Calculated Study snapshots remain distinct from live acquisition telemetry.
- Protection Zone configuration now persists an explicit topology feeder-root endpoint, ordered CT sequence, primary/backup directional grading, exact Breaker duty evidence and ANSI 67 operating evidence. The topology-specific `TopologyEndpointReference` wraps the canonical Core `EndpointReference`; this is the selected contract for the root because the field participates in topology resolution.
- Application-owned commissioning preparation derives the evidence from the current Protection Study; final configuration changes remain on the existing command/transaction path. The Protection Zones panel exposes feeder root, ordered CTs, directional relationships and Study-backed commissioning.
- **Boundary:** source implementation only. Focused solver/protection tests, numerical current/phasor checks, commissioning journeys, persistence, undo/redo, GUI and engineering acceptance remain pending. Do not represent the feature as accepted or live-operational.

## WB-130 / WB-136 endpoint reconciliation decision — 2027-01-01
- Do not independently layer PR #2258's terminal-only `EndpointReference` field over WB-136. WB-136 uses `TopologyEndpointReference`, which embeds the canonical `EndpointReference` for terminal identity and preserves the topology discriminator. This avoids two competing persisted feeder-root fields/contracts.
- PR #2258 remains open for disposition; its non-duplicate value must be reviewed against the integrated WB-136 model before any further changes.


## #2022 mainline divergence reconciliation — 2027-01-01
- Compare checkpoint: #2022 continuation was 3,041 commits ahead and 3 commits behind `main`, with merge base `6330c1bdd9372c98da2ffa7d25b50fa8ac430527`. The behind commits are `d3ea68c` (A3.19 instrumentation projection audit), `9475e11` (TCC settings dialog add), and `eaaf7eb` (removal of the misplaced default-branch copy).
- The #2022 A3.19 audit is not an older copy: it adds the explicit equipment-local display index, separates it from physical terminal-block numbering, and records the canonical EndpointReference identity convention. Preserve the richer #2022 version; do not replace it with the shorter main version.
- The add/remove TCC commits have no net file on `main`. #2022 intentionally contains its branch-local TCC settings dialog and the Protection panel integration that uses it. Preserve the branch implementation; do not apply the main deletion as a standalone change.
- This is a source/tree reconciliation decision, not a Git ancestry update. The branch remains 3 commits behind by ancestry and #2022 remains open/Draft/unmerged. A safe mainline merge/rebase still requires a Git merge/update-branch operation with explicit conflict resolution; none was performed here.
- Source-only boundary remains in force: no tests, imports, compilation, CI/workflows, startup, runtime, GUI, numerical or engineering acceptance checks were run.


## Transformer monitoring plugin source foundation — Madhuri #2226 selective reconciliation — 2027-01-01
- Added `plugins/transformer/profile.py`, `telemetry.py`, `measurement_binding.py` and `rtd.py` as optional plugin-layer contracts; Core Transformer remains authoritative for equipment and ordered winding identities.
- Explicit plugin-point to Core MeasurementChannel binding validates exact equipment, CT/PT/CVT terminal source, signal type, unit, phase, winding, physical source interface and installation. No channel is created or inferred by the plugin.
- RTD adapter accepts compensated Pt100/Pt1000 resistance, applies IEC 60751 Callendar–Van Dusen conversion, and requires exact source/interface/installation/winding identity, lead-compensation verification, calibration record and validity window.
- Sensor snapshot publication routes through active Application MeasurementChannelService with Core-channel-keyed attestations and project/activation/instrumentation identity checks; plugin code does not mutate Core or bypass signed sample ingress.
- **Not complete:** plugin lifecycle registration, persisted TransformerProfile/RTD commissioning configuration, operator UI, sensor-driver integration and acceptance remain pending. This is a source foundation, not commissioned transformer monitoring.

## Study Cases panel — explicit empty Protection evidence — 2027-01-01
- The detached Protection Study projection now explicitly states when a scenario contains no calculated measurement samples or no relay decisions; empty evidence is not rendered as an apparently complete record.


## #2022 reconciliation status — post-WB-129/WB-131/WB-136/Madhuri #2226 checkpoint — 2027-01-01
- Before this register checkpoint, branch head was `099f40ae05d7da090ceb4fb9601f2a4d7c4e2899`; compare to `main`: 3,052 ahead / 3 behind, merge base `6330c1bdd9372c98da2ffa7d25b50fa8ac430527`; PR #2022 had 492 changed files and remained open/Draft.
- Repository inventory: 45 open PRs total (including #2022). The current reconciliation tranche selectively addressed WB-129/#2257, WB-131/#2259, consolidated WB-136/#2256, and the source-safe transformer monitoring / Study Cases subset of Madhuri #2226. WB-130/#2258 and earlier WB-136 drafts remain open with explicit overlap/supersession comments; no source PR was merged or closed.
- Remaining open PRs are not all reconciled by this tranche. Continue with lifecycle/editor ownership (#2203), transformer 87T cluster, other staged Madhuri contributions, and remaining source PRs; defer tests-only PRs to the separately authorized test tranche.
- Source-only: no tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical/engineering acceptance performed.


## #2022 mainline ancestry reconciliation — completed 2027-01-02
- Merged the current `main` tip `eaaf7ebec3283f9c7f8d8633e733e0985684ca0c` into the balance branch with merge commit `4026cd65f8e0b483d6141b1e282ee3f112f74e8c`; first parent is the prior #2022 head `44444099d59e9cd58c210908d9ac55145af39fcb`, second parent is `main`.
- This was a tree-preserving ancestry merge: the #2022 tree was retained unchanged. The richer A3.19 projection audit (equipment-local display index separate from physical terminal-block numbering, canonical endpoint identity) and the branch's TCC settings dialog remain present. The latter was deliberately retained because #2022 already includes its consuming Protection UI integration; main's final commit had removed the dialog.
- Fetch-back compare now reports 3,056 ahead / **0 behind** `main`, with merge base equal to main `eaaf7ebec3283f9c7f8d8633e733e0985684ca0c`. The previous three-commits-behind note is superseded.
- PR #2022 remains open/Draft and GitHub still reports `mergeable=false`; zero ancestry lag does not mean this 492-file, 3,056-commit continuation is ready to merge or accepted. Further scope/staleness review remains necessary.

## 2027-01-02 — #2022 current implementation and acceptance correction

This addendum supersedes the stale #1696-era baseline and the earlier #2022 ancestry snapshot recorded below. Current canonical branch: `balance/engineering-workbench-continuation-2026-12-25`; current #2022 head: `0a274006653dd8e0f6847a86e1f62887a6ec86b2`; base/main: `eaaf7ebec3283f9c7f8d8633e733e0985684ca0c`. Live compare: 3,078 ahead / 0 behind; PR: open, Draft, not merged, GitHub `mergeable=true`; changed files: 493. Mergeability is not source or engineering acceptance.

**Source corrections in this checkpoint**
- Protection Zone create/update/delete now advance `protection_configuration_revision`; duplicate Protection Zone entries were removed from Application runtime-recomposition command membership. The semantic event path already included all three commands.
- RTD and Thermocouple now have typed Application delete intents, canonical service/handler routing, transactional exact-object undo, and a shared equipment-delete capability. Deletion is rejected when active temperature instrument, MeasurementChannel terminal, cable-core, panel-wire, physical-hop or signal-endpoint references remain.
- These corrections close specific source gaps only. They do not establish full SLD/Instrumentation/Control journey acceptance.

**Current status distinctions**
- SLD: Core equipment/terminal identities, insertion, route/reconnection, typed deletion, earth/neutral contracts and presentation lifecycle are source-present. RTD/Thermocouple delete path is now source-present. Cross-workspace terminal projection, all-family lifecycle coverage and save/reopen/undo/redo engineer journeys remain open.
- Control/FBD: Core command and FBD engineering document lifecycle are source-present; layout is a separate project-owned aggregate with transactional position updates. Save/reopen, clone/fork geometry, consumer-binding and GUI/accessibility acceptance remain open.
- Instrumentation: physical wiring, MeasurementChannel binding, acquisition health and temperature commissioning record/provider/UI foundations are source-present. Transformer monitoring provider lifecycle/persisted profile and RTD commissioning integration remain incomplete.
- Protection: TCC and Protection Zone source foundations are present. Zone mutations now participate in configuration revision invalidation. Remaining device-family providers, exact association/physical reachability, focused tests, persistence and engineer acceptance remain open.
- Studies: WB-129 GGOV1 exact factory, Power Flow equilibrium, unified DAE stage and accepted-step feedback are source-implemented. Numerical, rollback and OEM/plant acceptance remain open.

**Verification boundary:** source fetch-back and static inspection only. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical/field acceptance was performed. No facility is newly marked accepted.


## 2027-01-02 — current source status normalization and open contribution delta

The authoritative #2022 continuation branch is `balance/engineering-workbench-continuation-2026-12-25`. Live comparison to `main`: 3,081 ahead / 0 behind; merge base `eaaf7ebec3283f9c7f8d8633e733e0985684ca0c`. PR #2022 remains open/Draft/unmerged. Earlier 3,078-ahead checkpoint is superseded.

**Status convention:** source implementation, partial source coverage and absent source capability are separate from acceptance. Do not label a source foundation as complete/accepted when save/reopen, undo/redo, GUI, accessibility, numerical or engineer acceptance is outstanding.

- **SLD — PARTIAL:** Core/SLD identity, placement, insertion, routing/reconnection, typed deletion, earth/neutral and annotation foundations are source-present. Complete all-family and cross-workspace terminal projection, RTD/Thermocouple consumer identity, remaining SH-11 journey gaps and acceptance.
- **Control/FBD — PARTIAL:** Core commands and separate FBD layout persistence/clone/fork source paths are present. Finish exact sensor/MeasurementChannel consumer authoring and any SH-11 cross-workspace interaction gaps. FBD save/reopen and interaction acceptance remain pending.
- **Instrumentation — PARTIAL:** wiring, MeasurementChannel binding, A3.21 read-only join, A3.22 invalidation, temperature commissioning and typed sensor deletion foundations are present. A3.20 channel/profile authoring, trusted source commissioning, transformer monitoring host registration/persistence and physical driver integration remain.
- **Protection — PARTIAL:** TCC and Protection Zone source foundations plus WB-136 evidence are present. #2260/#2264/#2265 are open candidates only, not integrated. Remaining: complete family/provider selection, rooted reachability and Study-backed grading, provider timing-band tolerance, SLD synchronization, persistence/reporting and acceptance. Transformer 87T remains fail-closed where compensation is not implemented.
- **Studies — PARTIAL:** WB-129 GGOV1 and WB-131 topology snapshot source foundations are present. Focused DAE/rollback/solver evidence, exact Breaker-current/Zone integration, report/archive/comparison and numerical/OEM/plant acceptance remain.
- **Shared workbench — PARTIAL:** shell/navigation/lifecycle/diagnostics foundation exists; complete uniform interaction, cross-workspace diagnostic navigation, keyboard/screen-reader and auxiliary interaction audit.
- **Electrical CAD / Panel Design / Administration — NOT IMPLEMENTED as complete workspaces:** keep distinct from current foundation; create bounded implementation tasks rather than marking complete.

**New contribution delta:** #2260 (TCC device-family selector), #2264 (WB-137 rooted feeder reachability and Study-backed zone grading), and #2265 (WB-138 provider timing-band tolerance grading) remain unintegrated draft candidates. Do not count their claimed changes as canonical source until file-level reconciliation and fetch-back on #2022 is complete.


## 2027-01-02 — Protection contribution source integration (WB-139)

The #2022 continuation branch now contains selective source integration from #2260, #2264 and #2265:
- TCC device-family selection for exact canonical relay/Breaker/Trip Unit/Fuse/Motor action-target associations; unsupported Recloser/Transformer remain fail-closed.
- Rooted Protection Zone feeder reachability, deterministic conducting path and Study-bound ANSI 51/51N CTI grading; WB-136 Breaker duty and ANSI 67 evidence remain distinct.
- Provider timing-band tolerance projection at exact Study scenario currents, conservative CTI with breaker clearing bounds, evidence provenance and explicit non-evaluable state where exact provider samples are unavailable.

These are SOURCE-INTEGRATED, NOT ACCEPTED. Provider-family completeness, SLD↔TCC synchronization, reporting/persistence, GUI, save/reopen, numerical and engineer acceptance remain open. PRs #2260/#2264/#2265 remain open Draft; their unique source has been selectively integrated but the PRs have not been merged or closed. Source fetch-back only; no tests/imports/compilation/CI/runtime/GUI/numerical/engineering acceptance.


**Live PR state correction:** fetch-back now reports #2260 CLOSED/unmerged; #2264 and #2265 OPEN/Draft/unmerged. This supersedes the earlier all-open statement. Source from all three remains integrated in #2022; no merge/close action was performed as part of this integration.


## 2027-01-02 — live branch and Protection contribution status correction

The live branch comparison for `balance/engineering-workbench-continuation-2026-12-25` against `main` is 3,101 commits ahead / 0 behind, merge base `eaaf7ebec3283f9c7f8d8633e733e0985684ca0c`. PR #2022 remains OPEN / DRAFT / UNMERGED. This supersedes the earlier 3,081-ahead checkpoint.

**Protection facility source status — corrected**
- Family-aware TCC device routing (#2260), WB-137 rooted feeder reachability / Study-backed Zone grading (#2264), and WB-138 provider timing-band tolerance grading (#2265) are selectively SOURCE-INTEGRATED in #2022.
- Live PR state: #2260 CLOSED / UNMERGED; #2264 OPEN / DRAFT / UNMERGED; #2265 OPEN / DRAFT / UNMERGED. PR state does not remove the integrated source from #2022.
- WB-139 source integration is complete for these three reviewed deltas. Full provider-family coverage, SLD↔TCC synchronization, reporting/persistence and acceptance remain partial/pending.

**New contribution:** PR #2267 is OPEN / DRAFT / UNMERGED. It proposes exact TCC-panel → SLD equipment selection synchronization and carries family-routing source already represented in #2022. Its description reports 8 commits ahead / 0 behind the stated refreshed #2022 head `57a51fa7c53c963b30cbfcba26288eaae32d4db4`; it has not modified the canonical continuation branch. The new synchronization path is a candidate only; do not mark it integrated until exact source comparison and fetch-back.

**Task identity conflict:** the canonical WB-140 in the task register is A3.20 Instrumentation authoring. PR #2267 also labels TCC family routing WB-140. Preserve the existing Instrumentation identity; require the duplicate PR label to be corrected/renumbered. Keep the TCC→SLD synchronization delta unnumbered until canonical assignment.

**Verification:** source fetch-back and register reconciliation only. No tests/imports/compilation/CI/workflows/startup/runtime/GUI/numerical/accessibility/engineering acceptance. No PR merge/close operation performed in this update.


## 2027-01-02 — WB-139 TCC→SLD navigation source increment

- Reviewed PR #2267 from the Madhuri fork and selectively integrated its unique TCC→SLD selection action into the canonical continuation branch. The family-aware TCC routing in that PR was already present from the earlier #2260 integration and was not copied a second time.
- The TCC action resolves exactly one current Protection function configuration, verifies exact relay association, selects the explicit supported SLD trip-device identity where present, otherwise selects only exact shared relay/equipment identity, and uses the existing SelectionManager.
- Active project/activation scope is checked around the read and selection; unavailable or ambiguous configuration fails closed.
- Canonical WB-140 remains A3.20 Instrumentation authoring. PR #2267's WB-140 family-routing label is a duplicate/misassignment and is not adopted. This TCC→SLD source increment belongs to WB-139 Protection closeout.
- PR #2267 remains OPEN / DRAFT / UNMERGED. Source-only; no runtime or GUI acceptance.


## 2027-01-02 — A3.20 / WB-140 temperature channel and acquisition-profile authoring

- Added an Instrumentation-workspace authoring path over existing Core RTD/Thermocouple equipment and exact terminal roles. It does not instantiate sensors, terminals, physical wiring or SLD objects.
- Authoring captures the logical temperature MeasurementChannel, exact producer/source/terminal, trusted timestamp domain, freshness, scale/polarity/nominal value and explicit adapter identity.
- RTD profiles capture the Core wiring configuration, nominal resistance, Callendar–Van Dusen A/B/C coefficients, lead-resistance correction and operating range. Thermocouple profiles capture the exact Core type, forward/inverse polynomial coefficient sets and range. Optional versioned calibration is explicit.
- The UI dispatches the existing atomic `CreateTemperatureMeasurementChannelCommand`; the Application transaction owns both MeasurementChannel creation and acquisition-profile registry update/rollback. Hardware adapter registration and trusted sample ingress remain separate.
- Status: **SOURCE IMPLEMENTED — CREATE PATH; ACCEPTANCE PENDING.** Existing profile edit/removal, dependency invalidation and driver registration remain open. No tests/imports/compilation/CI/runtime/GUI/numerical checks were performed.

## 2027-01-02 — contribution recheck and duplicate-source disposition

- #2226 staging: transformer measurement-binding/profile/RTD/telemetry plugin files and Study Cases panel are byte-identical to canonical #2022. Older TCC/dynamics files differ from the newer canonical source and were not copied.
- #2256 WB-136: canonical source already contains the reviewed feeder-root, exact Breaker-current/Study-duty, scenario-derived ANSI 67 evidence and native Protection Zone authoring foundations. Older overlapping branch was not copied wholesale; acceptance remains pending.
- #2257 WB-129: canonical source already bounds accepted GGOV1 delay history while retaining the predecessor needed for exact interpolation at the next step's cutoff.
- #2258/#2259: typed Protection Zone feeder-root and short-circuit topology snapshot source already exists in #2022.
- #2218 remains a tests-only candidate and was not imported. #2247 documentation-only work was not included in this source-only implementation tranche.
- No PR merge or closure performed; contribution branches and histories remain preserved.


## 2027-01-02 — WB-141 temperature source terminal and consumer binding

- Control Inspector now exposes instrument-backed MeasurementChannel sources with exact Core source equipment type, equipment ID and terminal role from the detached Application configuration read model.
- Mapping candidates are withheld when instrument commissioning is not explicitly QUALIFIED or the exact terminal identity is unavailable. Submission re-reads and compares the current terminal triple before mapping, rejecting stale selections.
- The existing Application-owned ControlSignalMapping and SetControlSignalMapping command, MeasurementChannel resolver, receiver reconciliation, physical endpoint resolver and Protection input binding are reused. No duplicate binding authority or inferred producer/equipment identity is introduced.
- Status: **SOURCE IMPLEMENTED — terminal provenance and selection revalidation; ACCEPTANCE PENDING.** Consumer dependency invalidation on channel/profile/commissioning/source-terminal changes remains open, as do end-to-end, project lifecycle, undo/redo and GUI/engineering journeys.
- Audit: `audit/WB-141_CROSS_WORKSPACE_TEMPERATURE_TERMINAL_CONSUMER_BINDING_2027-01-02.md`.


## 2027-01-02 — WB-142 transformer monitoring Application ingress

- Added an Application-owned transformer sensor snapshot publication API with exact active project, Network, instrumentation and MeasurementChannel activation checks under the shared execution lock.
- The transformer plugin's active publication entrypoint now delegates to Application; Application supplies the canonical channel registry and atomic multi-channel frame ingress.
- Snapshot publication prevalidates all point/channel bindings and producer attestations, requires one common authenticated frame identity, and commits all samples in one rollback-capable MeasurementChannel frame. This prevents partial channel publication when a later sample fails validation.
- Existing transformer family/profile/winding checks, physical sensor installation association, CT/PT/CVT source terminal binding and RTD producer conversion contracts are reused.
- Status: **PARTIAL — Application-owned atomic telemetry ingress SOURCE IMPLEMENTED; complete transformer monitoring facility NOT IMPLEMENTED.** Profile/catalogue persistence and authoring, sensor installation lifecycle, adapter management, channel lifecycle/dependency invalidation and end-to-end acceptance remain outstanding. Boolean digital telemetry remains incompatible with Core MeasurementChannel numeric raw-value contract.
- Audit: `audit/WB-142_TRANSFORMER_MONITORING_APPLICATION_INGRESS_2027-01-02.md`.

- WB-142 follow-up: exact snapshot equipment identity must resolve to one active Core Transformer in the active Network before publication.


## 2027-01-02 — WB-143 SLD reconnect source correction

- `SelectTool._reconnect_snap()` now rejects explicit non-endpoint canvas hits (non-Bus equipment bodies, connections and wire segments) rather than allowing those hits to fall through to global nearest-object snapping. Only an empty-canvas hit may use general object snapping after exact terminal/Bus hit resolution.
- Canonical Application reconnect commands, exact endpoint identities, project/activation/document fences and post-commit read-back are unchanged.
- Contribution recheck: #2149–#2152 diagnostic/mirroring source and #2203 annotation profile/live/nameplate/density source are already present in current #2022; #2154 remains an evidence-only geometry audit, #2215 audit-only. No duplicate/stale source copied.
- Status: **SOURCE CORRECTION IMPLEMENTED; SLD RECONNECT PARTIAL; INTERACTIVE/ENGINEERING ACCEPTANCE PENDING.** Full endpoint permutations, route preservation, history and save/reopen remain open.
- Audit: `audit/WB-143_SLD_RECONNECT_EXACT_HIT_GUARD_2027-01-02.md`.


## 2027-01-02 — WB-144 shared interaction source correction

- Study Cases now has persistent accessible run/cancel/terminal status, guarded synchronous submission and cancellation failures, and inline archive-comparison/result-export feedback.
- ProtectionStatusPanel has accessible status metadata and actionable visible failure feedback with technical details retained in its tooltip.
- Global transient status messages now default to a 5-second lifetime; persistent display must be requested explicitly.
- Shared workbench remains **PARTIAL**. Status ownership/priority arbitration, remaining auxiliary surfaces, diagnostic routing, keyboard-only/screen-reader and GUI acceptance are still open.
- Source fetch-back only; no tests/imports/compilation/CI/runtime/GUI/accessibility acceptance.

### WB-144 follow-through — Instrumentation and transient results
- Instrumentation schedule export now exposes accessible status/action metadata and non-modal success/failure feedback while preserving atomic publication and no-overwrite semantics.
- Transient playback operation/timer failures now stop safely and retain actionable status plus technical detail without discarding the selected result.
- Shared workbench remains PARTIAL; report lifecycle, diagnostic routing, message arbitration and GUI/accessibility acceptance remain outstanding. Source fetch-back only.


### WB-142 Transformer profile project integration — 2027-01-02
- Profile serialization, Application aggregate/revision lineage, command-based authoring, canonical project schema migration/save/load and lifecycle activation fencing implemented in the WB-142 contribution branch.
- Active telemetry ingress now requires the matching authored profile and exact Core transformer/winding catalogue identity.
- Status remains PARTIAL pending persistent measurement bindings, adapter health/provider registry, full commissioning/qualification, monitoring UI/reporting and engineering acceptance.
- Audit: audit/WB-142_TRANSFORMER_PROFILE_PROJECT_INTEGRATION_2027-01-02.md.
