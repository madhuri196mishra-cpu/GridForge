# GridForge Workbench Product Requirements and Phase 0 Plan

**Date:** 2026-12-28  
**Status:** Approved product direction; detailed requirements baseline for review  
**Canonical engineering baseline:** SubhenduMishra29/GridForge PR #2022, working branch `balance/engineering-workbench-continuation-2026-12-25`; the `6c4744fd6dca53c063c8ac3bddad474d69ab0821` SHA below is the historical snapshot used by the incoming Phase 0 contribution, not the current branch head.  
**SH-11 contribution:** Madhuri branch `ui/sld-first-screen-etap-arrangement-2026-12-28`, head `a1033599ab8fba45d7ed88e20ad70bbce38dd686`, selectively integrated by PR #2090 into the #2022 continuation.  
**Artifact origin:** Madhuri branch `workbench/phase-0-requirements-2026-12-28`; requirements are now maintained on the #2022 continuation.

This document records the product requirements, verified source findings, explicit exclusions, open decisions, and implementation sequence for the integrated GridForge engineering workbench. It is a Phase 0 design artifact, not a claim that the UI has been visually accepted.

---

## 1. Product intent

GridForge is one integrated electrical-engineering workbench with four connected engineering disciplines:

1. **SLD** — electrical network authoring, equipment placement, connectivity, properties, validation and drawing review.
2. **Control** — ladder and function-block authoring, typed signal connections, configuration, execution feedback and persistence.
3. **Protection** — relay/function configuration, measurement binding, logic/coordination, settings, validation and engineering evidence.
4. **Studies** — study-case authoring, execution, result inspection, comparison, archive and reporting.

The product must feel like one professional engineering application without flattening the disciplines into identical editors.

### North-star statement

> One application, one authoritative owner for each engineering function, four connected disciplines, and a canvas or analysis surface that receives the space required by the active task.

### Required user outcomes

- Engineers can discover equipment and commands without searching through unrelated menus.
- SLD receives a large, uninterrupted drawing surface.
- Control and Protection use consistent navigation and selection conventions while preserving their own engineering interactions.
- Studies presents analytical results in appropriate charts, tables, reports and study-case views; it is not forced into a diagram canvas.
- Properties and results are contextual to the selected engineering object or study identity.
- Project identity, revision, lifecycle, persistence and provenance remain coherent across all disciplines.
- A function has one authoritative implementation and one authoritative owner. Multiple access points are allowed only when they serve distinct workflows and do not create competing behavior.
- The UI never presents a placeholder or decorative control as an implemented engineering capability.

## 2. Authority and reference discipline

Use the following priority:

1. Direct user-approved product decisions in this document.
2. GridForge's existing Core / Application / UI architecture and canonical ownership contracts.
3. The canonical PR #2022 continuation baseline.
4. The current Madhuri SH-11 contribution PR #2090 as a pending contribution to inspect and reconcile.
5. The 57-image archive as visual evidence and workflow inspiration, not as authority to copy another product's architecture or branding.

The screenshots can guide information hierarchy, region allocation, density, tool discovery and engineering workflow. They do not authorize copying proprietary branding, assuming a one-to-one screen mapping, or changing engineering semantics to imitate a picture.

## 3. Non-negotiable architecture

- **Core:** engineering truth and state — equipment, identity, terminals, topology, measurements, protection configuration/execution/results and other domain contracts.
- **Application:** lifecycle, revisions, persistence, transactions, CommandManager, immutable commands, orchestration and read models.
- **UI:** presentation and interaction only.
- Preserve the flow: UI → Controller/Tool → immutable Command → Application.execute() → CommandManager → Core → Event → Projection → editor document/layout → renderer.
- No UI-to-Core mutation.
- Core remains non-Qt; Qt access goes through `ui.core.qt`.
- Preserve the existing Area → Editor → Region composition and the established MainWindow, ShellPlugin, WorkspaceRealizer, EngineeringEditorHost/SLDEditor, UIActionRouter and SAVE/DISCARD/CANCEL lifecycle.
- Do not introduce a second dock manager, pane-state model, tool catalogue, icon registry, selection authority, navigation controller, report registry or command handler when an existing owner already provides that responsibility.
- A visual access point may project an existing action, but it must not become a second command owner.

## 4. Modes and workspace semantics — approved product contract

The words **Edit Mode** and **Study Mode** must not be implemented as two names for workspace navigation.

### 4.1 Edit Mode

**Approved decision:** Edit Mode is a genuine editing-state selection. It must not activate SLD as a shortcut.

Required semantics:

- Edit Mode represents an application/editor interaction state, independent of the active discipline/workspace ID.
- Selecting Edit Mode changes the editing state; it does not change the active workspace.
- The selected state is visibly and accessibly represented in the Modes menu and, where useful, in the active editor status.
- Its behavior applies consistently to the active SLD, Control or Protection editor. Studies authoring must use its own explicit Application workflows and must not be assumed to be a spatial canvas.
- Edit Mode may expose only the editing actions valid for the active discipline and current object/project state.
- Existing Application command validation and domain authorization remain authoritative. Hiding or disabling a UI action is not a substitute for command-side validation.
- Entering or leaving an editing state must safely settle or cancel transient placement/connection previews using each discipline's existing interaction owner. It must not silently commit, discard persisted work, or mutate engineering state.
- Selection and Inspector context should be preserved unless the active discipline's existing transition contract requires a deliberate reset.
- The implementation must reuse an existing state owner if one exists. Audit `EngineeringContextStore`, `ToolMode`, editor context and UIActionRouter contracts before introducing any new state object. ToolMode is a tool-interaction concept and must not be repurposed as the application editing state without proof that its semantics match.

**Open policy decision:** the approved request defines Edit Mode as a real state, but does not yet define the complementary non-edit state, its label, or whether the application starts in Edit Mode. Do not invent a Review, Inspect, Run or Read-only mode. Before implementation, inspect existing read-only/result workflows and present the smallest safe state model for approval. This does not weaken the requirement that Edit Mode be independent of workspace navigation.

### 4.2 Study Mode

**Approved decision:** Study Mode is the discipline/workspace selector with these destinations:

- SLD
- Control
- Protection
- Studies

Required semantics:

- The submenu selects the active engineering discipline/workspace; it does not itself grant edit permission or start numerical execution.
- Exactly one discipline destination is selected at a time.
- Selection reflects the canonical active workspace after a successful transition.
- Navigation aliases must be normalized to canonical workspace IDs before comparing state.
- The canonical Study workspace ID is `study`; the visible navigation alias is `studies`. The menu synchronization must compare the canonical target, not assume those strings are identical.
- A failed workspace transition must leave the prior active discipline and checked state intact.
- Switching discipline must not duplicate project identity, selection ownership, commands, reports or lifecycle state.

### 4.3 Modes menu contract

- Keep one native **Modes** menu.
- Keep Edit Mode as an editing-state action, not a workspace navigation action.
- Keep Study Mode as a submenu containing the four disciplines.
- Do not add a second SLD entry under Edit Mode.
- Do not add a second native Workspaces menu merely to mirror the same destinations.
- Project, Libraries and Reports may remain focused-surface navigation aliases when they reveal the canonical owner; they are not automatically duplicate workspaces.
- Final labels, checkability, shortcuts, and the complementary non-edit policy are frozen only after the mode-state owner and transition contract are identified.

## 5. Main-window information architecture

### 5.1 Target arrangement

The default engineering window should be organized around the active task:

- Native menu bar at the top.
- One compact application/project command row.
- One contextual engineering command row containing only high-frequency actions for the active discipline.
- Left engineering area for Project Explorer and the active discipline's equipment/tool library.
- Dominant central engineering surface.
- Right contextual Inspector/Properties area.
- Collapsible bottom Elements and Messages/Diagnostics area.
- Compact right utility rail for panel visibility and canvas/display utilities where these are useful.

The exact widths, heights and default visibility are to be decided from the reference matrix and source evidence. Do not freeze pixel dimensions from screenshots alone. User-resized splitter preferences must remain authoritative after initial defaults are established.

### 5.2 Panel responsibilities

| Surface | Responsibility | Policy |
|---|---|---|
| Project Explorer | Project/document/equipment hierarchy and navigation | One canonical hierarchy projection; do not duplicate catalogue search/indexing |
| Equipment / Tool Shelf | Discover and activate registered engineering tools | One full catalogue per active discipline |
| Central editor | Main drawing, logic or analysis task | Receives remaining usable space |
| Inspector | Selected-object properties, validation and contextual actions | One canonical selected-object context per discipline |
| Elements | Engineering element list/selection | Reuse existing projection/widget |
| Messages | Diagnostics, validation and action feedback | One shared authoritative message projection where the architecture defines it |
| Status | Project/save/revision and relevant editor status | Compact; detailed identity available through tooltip/accessibility or dedicated view |

### 5.3 Discipline-specific layout

- **SLD:** drawing-first. Project Explorer and Tool Shelf left; large canvas center; contextual Inspector right; Elements and Messages available below. All surrounding regions can be collapsed or maximized.
- **Control:** coherent shell and navigation, but Ladder and FBD retain their own editing semantics, tools and contextual Inspector.
- **Protection:** coherent shell and navigation, but relay configuration, measurement binding, logic, TCC and coordination retain their domain-specific panels and workflows.
- **Studies:** study-case authoring, result catalogue, charts, tables, comparisons, archive and reports. Do not force charts/tables into a graphics viewport or duplicate study-result registries.

## 6. Action, toolbar and context-menu policy

### Required

- One canonical action definition and route per function.
- Contextual toolbar displays a curated subset of frequent commands for the active discipline.
- Full engineering tool discovery remains in the discipline Tool Shelf/catalogue.
- Utility rail is for compact panel/display utilities, not a second tool catalogue.
- Keyboard shortcuts must resolve to the same canonical actions as menus and toolbars.
- Selection-specific context menus may expose actions that genuinely depend on the selected engineering object and its capabilities.
- Context menus must not become a second general command bar.

### Explicitly unnecessary

- Generic shared canvas navigation context menu.
- Repeating the full SLD equipment Tool Shelf in the contextual toolbar.
- Duplicating the same pane visibility controls in editor headers, toolbars and utility rails.
- Duplicate Messages/Diagnostics widgets that mirror the same projection.
- Permanent secondary panels that reduce the working surface without an active task.
- Decorative controls, placeholder actions and generic context menus with no domain-specific value.

### Navigation control policy

Zoom, Pan, Fit and Reset are shared viewport capabilities where the surface is spatial. They should use the existing NavigationController or the discipline's existing equivalent. The exact primary access point must be selected once after auditing View menu, contextual toolbar, utility rail, shortcuts and existing per-editor controls. Do not add a new context menu to make the controls discoverable.

Study charts/tables use their own scale/range/fit semantics and are not automatically part of the diagram viewport contract.

## 7. Verified source findings — SH-11 review candidate

The following findings were checked against the Madhuri SH-11 branch at head `a1033599ab8fba45d7ed88e20ad70bbce38dd686`. They describe that pending branch, not a claim that the changes are already part of PR #2022.

| ID | Finding | Evidence | Disposition |
|---|---|---|---|
| P0-MODE-01 | Edit Mode is wired to activate the SLD navigation alias and has no independent editing-state contract | `ui/main_window.py::configure_engineering_chrome` | Confirmed design defect; replace with an actual state transition after locating the authoritative state owner |
| P0-MODE-02 | Study workspace uses canonical ID `study`, while menu/navigation alias is `studies`; checked-state synchronization compares the visible key with the canonical ID | `ui/workspace/workspace_defaults.py`, `main.py`, `ui/main_window.py::_sync_study_mode_menu` | Confirmed source-level identity mismatch; normalize alias-to-canonical mapping |
| P0-UI-01 | SLD equipment tool IDs are appended to the contextual toolbar while the full catalogue is also available through the SLD Tool Shelf | `main.py` construction of `sld_equipment_action_ids` and `ui/main_window.py::configure_contextual_toolbar` | Remove the full duplicated equipment catalogue from the toolbar; retain only a curated set of high-frequency commands after reviewing the action inventory |
| P0-UI-02 | Shared `EngineeringCanvasView.contextMenuEvent` exposes Zoom In/Out, Fit and Reset on Control/FBD/Protection canvases | `ui/canvas/engineering_canvas_view.py` | Unnecessary generic context menu; remove the context-menu override while retaining shared navigation methods |
| P0-UI-03 | Utility rail exposes SLD zoom/fit while the contextual toolbar/action catalog may also expose navigation actions | `main.py`, `ui/main_window.py`, `ui/core/action_catalog.py` | Full action-surface inventory required before removing any one access point |
| P0-REF-01 | Reference family table omitted ordinals 9 and 41 from the six-family accounting | `audit/SH11_REFERENCE_SCREEN_MATRIX.md` | Correct the classification; do not count duplicate aliases 30, 36 or 52 as new screens |
| P0-REF-02 | Earlier report described a duplicate native Workspaces menu; current source audit does not establish this | `ui/main_window.py`, `main.py` | Withdraw the claim. The current design has a Modes menu and navigation toolbar aliases; focused-surface aliases are not duplicate workspace owners |

### Important source facts that are not automatically defects

- Project, Libraries and Reports are navigation aliases routed to canonical SLD, Library and Study workspaces. Their presence in navigation does not prove duplicate workspace ownership.
- Project Explorer and Equipment Library have different responsibilities. Separate hierarchy navigation and catalogue search are not duplicate search engines by default.
- Control, Protection and Studies have discipline-specific explorers/inspectors/results. Do not remove these simply because SLD has similarly named regions.
- The source-only audit cannot establish clipping, visual density, optical icon quality, responsive behavior or screenshot similarity.
- The SLD region default-visibility question must be resolved by comparing the editor's constructor-time visibility with canonical RegionDefinition defaults and preference restore/reset paths. Do not change it based on a stale description.

## 8. Initial requirements classification

| Area | Required for first complete integrated workbench | Important | Optional / deferred |
|---|---|---|---|
| Application shell | Native menus, project identity, one discipline selector, one Edit Mode state, stable workspace host | Compact shortcuts and accessible focus order | User/role administration |
| SLD | Equipment placement, electrical connections, properties, validation, document lifecycle, undo/redo, symbol catalogue and clear drawing | Alignment aids, searchable catalogue, configurable panes | Specialist CAD and 3D panel design |
| Control | Ladder/FBD authoring, typed ports/connections, component Inspector, persistence, undo/redo, execution feedback and diagnostics | Efficient block/rung navigation and reusable templates | Advanced PLC vendor integrations |
| Protection | Relay/function configuration, CT/PT/CVT measurement provenance, typed bindings, settings, coordination, validation and evidence | Advanced logic authoring and report templates | Vendor-specific relay programming adapters |
| Studies | Study-case authoring, supported solver execution, validation, result freshness/provenance, comparison, archive and reports | Saved plot layouts and richer result navigation | Additional specialized studies not backed by validated contracts |
| Reporting | SLD, Control, Protection and Studies reports from authoritative Application read models; revision/provenance; export | Custom report templates and batch export | External document-management integration |
| Cross-workbench | Shared project identity, navigation, lifecycle, selection handoff, diagnostics and preference persistence | Command palette and cross-discipline trace navigation | Multi-user collaboration and access administration |

"Required" means required product capability, not permission to present unimplemented functions as available. Each function must have a source owner, a user journey and acceptance evidence before it is marked complete.

## 9. Implementation roadmap and gates

### Phase 0 — reference, architecture and requirements audit

**Objective:** establish a verified requirements baseline before additional UI changes.

Work:
1. Reconcile all 57 archive entries and 54 unique images; document exact duplicates.
2. Map every unique reference to SLD, Control, Protection, Studies, Reports, Library/Administration, Electrical CAD or Panel Design. Mark hybrid references explicitly.
3. Inventory menus, toolbars, utility rail, shortcuts, command palette, tool shelves, context menus and panel controls.
4. Build a function ownership matrix: UI entry point → canonical action → controller/tool → Application command/service → Core owner → read projection/report.
5. Audit Edit Mode state ownership, Study Mode navigation semantics and alias normalization.
6. Inventory each discipline's user journeys and classify functions as Required, Important, Optional, Unnecessary or Deferred.
7. Record gaps separately from source-present-but-unaccepted capabilities.
8. Freeze the main-window blueprint and detailed acceptance criteria.

**Acceptance:** every unique reference has a family and rationale; every menu/action/panel has one declared role; confirmed duplicates and legitimate aliases are distinguished; the mode-state contract has an identified owner and safe transition semantics; all four discipline backlogs are prioritized; no unsupported runtime/visual claims.

### Phase 1 — main-window information architecture

Finalize one coherent shell, mode/workspace navigation, command hierarchy, compact toolbar rows, panel ownership, default visibility, responsive layout and saved preferences.

**Acceptance:** no duplicate command ownership or repeated full tool catalogues; SLD remains drawing-first; other disciplines preserve appropriate specialist layouts; panel visibility and splitter preferences restore consistently.

### Phase 2 — shared interaction foundation

Finalize navigation, selection, Escape cancellation, keyboard/accessibility, zoom feedback, contextual actions, editing-state transitions and Inspector context.

**Acceptance:** shared conventions behave consistently; discipline-specific interactions are not flattened; transitions safely cancel transient previews; commands remain Application-authoritative.

### Phase 3 — SLD functional completeness

Complete equipment placement/configuration, terminal/wire connectivity, symbol artwork/anchors, selection, properties, validation, undo/redo, documents, persistence and engineering reports.

**Acceptance:** end-to-end engineer journeys are documented and evidenced; symbol standards status is stated honestly; drawing clarity and layout are compared with mapped references.

### Phase 4 — Control and Protection completeness

Complete Control Ladder/FBD and Protection settings/logic/measurement/coordination workflows with their own typed contracts, persistence and diagnostics.

**Acceptance:** no duplicated engineering authority; end-to-end authoring, validation, persistence and readback journeys have evidence.

### Phase 5 — Studies and reporting completeness

Complete supported study-case workflows, solver selection, execution lifecycle, result freshness, comparison/archive and four-discipline report generation/export.

**Acceptance:** results are revision/provenance-linked; unsupported solvers/functions fail closed; reports derive from authoritative read models.

### Phase 6 — cross-workbench acceptance

Reconcile with canonical development; review all mapped references; assess keyboard, accessibility, preferences, project switching, save/reopen and engineer journeys.

**Acceptance:** source presence, tests, runtime checks and GUI acceptance are reported as separate evidence categories. No phase is marked accepted merely because code exists.

## 10. Phase 0 deliverables

- This product requirements and implementation plan.
- Corrected 57-image reference family matrix.
- Main-window action/menu/panel duplication inventory.
- Four-discipline functional gap and ownership matrix.
- Edit Mode / Study Mode contract and unresolved policy decisions.
- Prioritized implementation register with acceptance criteria.
- Updated Modification Register and Engineer Journey Functional Traceability Register.

## 11. Explicit verification boundary

This Phase 0 work is based on GitHub source inspection and the previously supplied reference archive. No tests, imports, compilation, CI/workflows, application startup, runtime, GUI screenshot capture or numerical checks were performed. No visual acceptance is claimed.

The source findings above must be refreshed against the latest PR #2022 and PR #2090 heads before every implementation batch. PR #2022 remains the canonical continuation baseline; the SH-11 contribution remains open and must be reconciled rather than merged or rewritten wholesale.

## 12. Edit Mode state-owner audit — 2026-12-28

A focused source audit was completed on the pending SH-11 candidate branch.

| Existing construct | Actual responsibility | Can it directly own application Edit Mode? |
|---|---|---|
| `ToolMode` in `ui/tools/tool_mode.py` | Per-tool interaction semantics such as SELECT, CREATE, CONNECT, EDIT, PREVIEW, PAN and ZOOM | **No.** It is explicitly a tool interaction mode and must not be conflated with an application editing state. |
| `EditorContext.tool_mode` | The active tool's interaction mode inside one editor context | **No.** It is editor/tool scoped, not application-wide. |
| `EngineeringContext` | Immutable presentation context containing project/document/study identity, discipline, active tool, selected IDs and viewport state | **Candidate, not yet approved.** It already represents cross-discipline engineering context, but currently has no application editing-state field. |
| `EngineeringContextStore` | Single presentation-side store for `EngineeringContext`, with observer publication | **Potential existing owner.** Extending it may avoid a parallel state manager, provided all relevant editor transitions and mutating UI entry points consume the same field. |
| `UIActionRouter` | Canonical action routing, enabled-state and checked-state providers | **No.** It projects/dispatches actions; it is not the source of application mode state. |
| `MainWindow` | Qt menu/toolbar presentation and workspace navigation projection | **No.** It must not own application mode state or mutate domain state. |

### Result

No dedicated application-wide editing-state owner was found in the audited path. The existing `EngineeringContextStore` is the strongest candidate for a single presentation-state owner, but its extension is not yet authorized as a final design. Before coding, verify every mutating entry path (SLD tools, Control Ladder/FBD, Protection tools, study authoring, toolbar/menu/shortcut/command palette) and determine whether the same context state can be consulted without creating a second policy authority.

### Required Edit Mode state contract

- Store an explicit application editing state independently from `EngineeringContext.discipline` and the canonical active workspace ID.
- The menu action changes that state only; it must not call the workspace activation callback.
- The active discipline is retained when the state changes.
- Every mutating editor interaction must be consistently enabled/disabled from the same state projection, while Application command validation remains authoritative.
- Transient previews are cancelled through their existing interaction owners on a state transition; no automatic commit or persistence mutation occurs.
- Checked menu state and editor status are projections of the one state owner, not separately stored booleans.
- `ToolMode.EDIT` remains a tool-level interaction value and is not a substitute for application Edit Mode.

### Unresolved user policy decision

The user has approved Edit Mode as a genuine editing-state selection but has not selected the state that is active when editing is off. Do not silently interpret it as read-only, review, study execution, or navigation mode. The smallest complete state model must be presented for user approval after the mutating-entry-point audit.

## 13. Main-menu and context-menu inventory correction — 2026-12-28

### Native menu inventory

The source audit of the pending SH-11 candidate inspected `ui/main_window.py`, `main.py`, `ui/plugins/shell_plugin.py` and `ui/core/action_catalog.py`.

- `MainWindow.configure_engineering_chrome()` explicitly creates one native `Modes` menu and its `Study Mode` submenu.
- `main.py` configures project/navigation and contextual toolbars; it does not create additional native menus in the inspected composition path.
- `ShellPlugin` composes the central header/canvas/status surface; it does not create native menus.
- `action_catalog.py` defines action metadata and routes, not menu-bar structure.
- Therefore the earlier claim of two competing native Workspaces menus was incorrect, and the proposed File/Edit/View/Tools/Studies/Help hierarchy is a **future design proposal**, not a description of the current implemented menu bar.
- The complete desired native menu hierarchy must be designed from the actual action inventory; do not add a menu merely to match a proposed list.

### Context-menu correction status

The generic navigation context menu was removed from `EngineeringCanvasView` on the SH-11 contribution branch in commit `72231ff9e5cd1ac1c79b496650113200ea9dd351`. The shared NavigationController and explicit zoom/fit/reset methods remain. SLD's selection-aware context menu is unchanged. The correction is source-present on PR #2090 and remains subject to PR review/reconciliation.

### Current menu/action findings

- **Confirmed:** Edit Mode still activates the SLD navigation alias; this must become a state-only transition.
- **Confirmed:** Study Mode's `studies` alias must be normalized to canonical workspace ID `study` before checked-state comparison.
- **Confirmed:** the full SLD equipment ToolDefinition list is projected into the contextual toolbar while the Tool Shelf remains the full catalogue.
- **Open:** inventory every command/action across project toolbar, contextual toolbar, utility rail, keyboard shortcuts, command palette and discipline tool shelves before removing other controls.
- **Open:** decide which top-level menus are genuinely needed and assign each action to exactly one primary menu/category. Toolbar shortcuts may project the same canonical action where they serve a distinct high-frequency workflow; they must not create another owner.

## 14. User-approved Edit Mode / Study Mode operating contract — 2026-12-28

The user has now resolved the previously open mode-policy question. This section supersedes the earlier open question about the complementary non-edit state.

### 14.1 Mode definitions

**Edit Mode — base engineering authoring**
- Edit Mode is the only mode in which base engineering data may be changed.
- It applies to every engineering canvas: SLD, Control, and Protection. It is not an SLD-only mode.
- The active discipline remains independently selected through Study Mode's discipline/workspace selector; choosing Edit Mode must not navigate to SLD.
- All base-model authoring interactions and their contextual tools are available only in Edit Mode, subject to domain/Application validation.
- Studies workspace may remain navigable/inspectable, but study execution is not the defining Edit Mode workflow.

**Study Mode — analysis and study workflows**
- Study Mode prohibits all mutation of base engineering data across SLD, Control and Protection.
- Study Mode still permits read-only equipment inspection, project navigation, object selection for inspection, property viewing, topology/context navigation and reading existing engineering documents.
- Study workflows are permitted: create/re-author study cases and their study-specific configuration, validate and execute supported studies, inspect/compare/archive results, and produce reports. These operations may update study artifacts/results but must not modify the source engineering model.
- Study-specific changes must remain isolated in Study Case/configuration/result records and must be tied to the source project revision/provenance.
- UI disabling is not the security/consistency boundary. Application command/API validation must reject base-model mutations while Study Mode is active, including direct command calls that bypass the UIActionRouter.
- Read operations remain available in both modes.

### 14.2 Toolbar row contract

The first and second top toolbar rows are mode-aware, discipline-aware projections of canonical actions. They are not static duplicates of menu entries or tool catalogues.

- **Row 1:** application/project-level commands and the small set of mode/workspace-independent actions. Its available actions and labels/state must adapt to the selected mode and active project context.
- **Row 2:** contextual engineering actions for the active discipline and selected mode. In Edit Mode it exposes authoring tools/commands for SLD, Control or Protection. In Study Mode it exposes study workflow actions, inspection/navigation actions and result/report commands; it must not expose base-model mutation tools.
- The exact action list is derived from the canonical ActionDefinition/action-router metadata and existing ToolDefinitions. Do not create new handlers or another tool registry.
- Full equipment/tool discovery remains in the relevant Tool Shelf; the second toolbar is a curated high-frequency set, not a second full equipment catalogue.
- When mode or discipline changes, both rows refresh from the same state source. Keyboard shortcuts, menus, utility controls and toolbar actions must all honor the same enabled-state policy.
- Tool shelves in Study Mode may remain visible for discovery/reference only if their mutating tools are disabled and cannot be activated. Do not show an apparently active authoring palette.

### 14.3 State and authority

- Edit/Study operating mode is independent from the active discipline/workspace.
- Reuse one authoritative state owner. The existing `EngineeringContextStore` is the leading UI presentation-state candidate; the Application must independently enforce the current operating policy at its command/API boundary.
- Do not repurpose `ToolMode`, which describes individual tool interactions.
- Do not let MainWindow own a separate boolean or allow toolbar rows to keep independent mode state.
- Mode transition must cancel transient uncommitted creation/connection/drag previews through their existing interaction owners. It must never commit or silently discard persisted data.
- Selection, navigation and Inspector visibility should remain available in Study Mode; selection is not an authorization to edit.
- Study workspace canonical ID remains `study`; visible navigation alias `studies` must normalize to it.

### 14.4 Mode acceptance matrix

| Acceptance scenario | Edit Mode | Study Mode |
|---|---|---|
| Navigate SLD / Control / Protection | Allowed | Allowed |
| Select equipment and view Inspector | Allowed | Allowed, read-only |
| Place/move/delete SLD equipment | Allowed, subject to command validation | Rejected by UI and Application |
| Change Control Ladder/FBD base logic | Allowed, subject to command validation | Rejected by UI and Application |
| Change Protection settings/measurement bindings | Allowed, subject to command validation | Rejected by UI and Application |
| Create/re-author Study Case | Not the primary mode workflow | Allowed |
| Execute/compare/archive Study results | Not the primary mode workflow | Allowed |
| Export engineering/study reports | Allowed where supported | Allowed where supported |
| Save study artifacts/results | Allowed where supported | Allowed |
| Change source project engineering revision | Allowed through validated authoring lifecycle | Prohibited |

**Implementation gate:** before marking Study Mode enforcement complete, enumerate every public mutating Application method and every Command type; classify each as base-model mutation, study-artifact mutation, project/lifecycle mutation, or read-only. Enforce at the Application boundary with an explicit allow policy for study-only operations, not a brittle blanket UI disable. Ensure nested command/transaction paths cannot bypass the guard.

### 14.5 Implementation sequence

1. Extend the existing EngineeringContextStore with a validated operating-mode field (Edit/Study), preserving discipline as an independent field.
2. Wire the Modes menu to update the mode state only; Study Mode discipline submenu continues to activate the selected workspace. Normalize the `studies` alias.
3. Build a single mode-aware toolbar projection contract for both existing toolbar rows. Derive Row 1 and Row 2 contents from the canonical action catalogue, active discipline and mode; remove the full SLD equipment-catalogue duplication from Row 2.
4. Update UIActionRouter enabled-state policy so all base authoring actions are disabled in Study Mode, while inspection/navigation/study/report actions remain available.
5. Implement Application-level base-model mutation guard and an explicit allowlist for study-case/result operations. Audit all public mutation APIs, nested command execution and lifecycle paths before finalizing the policy.
6. Add transition cancellation hooks for each active transient interaction owner; preserve selection/Inspector/read access.
7. Update engineer journey, modification and remaining-task registers.
8. Only then request/perform the separately authorized verification and GUI acceptance.

The user's mode policy is approved; no further clarification is required before implementing this contract.

## 15. Final operating-mode contract and source implementation — 2026-12-28

This section supersedes the earlier Phase 0 suggestion to extend EngineeringContextStore as the mode owner. The mode governs command authorization and therefore belongs to the Application session. UI stores and menus are projections only.

### Exclusive modes
- **Edit Mode:** the only mode for base engineering authoring across SLD, Control and Protection. Study Case authoring/re-authoring and study execution are unavailable. Existing results may remain readable/exportable as evidence where supported.
- **Study Mode:** the only mode for Study Case authoring/re-authoring, supported study execution, result inspection/comparison/archive and Study reports. Base engineering data, Control logic, Protection settings/bindings and live Control/Protection runtime operations are immutable/unavailable.
- **Both modes:** project and discipline navigation, equipment/object selection for inspection, properties viewing and non-mutating viewport navigation remain available.
- Edit Mode is global, not SLD-specific. Study Mode is global, not synonymous with the Studies workspace; it can retain SLD, Control, Protection or Studies as the active surface.
- Study Case records/configuration/results are study artifacts separate from the source engineering model and may be changed only in Study Mode.

### Single authority
- Application owns the validated WorkbenchMode (Edit/Study), defaults to Edit, and exposes the current mode to UI projections.
- MainWindow does not own a second mode boolean. The active discipline/workspace remains a separate identity.
- UIActionRouter filters menu/toolbar/tool actions; Application command/API guards are authoritative when a direct caller bypasses the router.
- ToolMode remains a per-tool interaction concept and is not repurposed.

### Two toolbar rows
- Row 1 project/application commands refresh by operating mode; base Undo/Redo are available only in Edit Mode. Project save/navigation remains available where safe.
- Row 2 contextual commands refresh by mode and active discipline. Edit Mode exposes base authoring tools; Study Mode exposes Study tools only in the Studies workspace and read-only selection/navigation on SLD/Control/Protection.
- The full SLD equipment catalogue remains in the Tool Shelf, not duplicated into Row 2. Study tools are hidden in Edit Mode; base authoring tools are hidden in Study Mode.

### Inspector and canvas behavior
- Control and Protection Inspector editors/mutation controls are disabled in Study Mode; read-model details, selection and wiring/provenance navigation remain available.
- Study Case authoring and run controls are disabled in Edit Mode; cancellation and existing result inspection remain available.
- Study Editor Tool Shelf/settings are enabled only in Study Mode.
- Mode transitions cancel transient SLD palette/creation, Control Ladder and Protection connection previews. A running Control scheduler is stopped before entering Study Mode; Application also rejects a direct transition while it remains running/paused.

### Application enforcement currently implemented
- Generic Application command execution, undo/redo, synchronous/asynchronous draft commit, project discard/merge and SLD presentation mutation are guarded against Study Mode.
- Control cycles/scheduling/reset, live Protection cycles, Control feedback evaluation, field feedback recording and instrumentation tag allocation are Edit-only.
- Study Case create/update/submit/execute, Protection snapshot studies and differential Protection study evaluation are Study-only.
- Project navigation remains allowed; DISCARD of dirty base data is rejected in Study Mode.

### Acceptance still open
- Exhaustively audit every public Application mutator, lifecycle adapter, plugin and shortcut path for direct base-model mutation bypasses.
- Confirm Study workflows do not advance the source engineering revision or mutate source topology/equipment/logic/settings.
- Confirm project switching in Study Mode follows SAVE/CANCEL and rejects DISCARD of dirty base data.
- Complete GUI acceptance of both toolbar rows, all three read-only engineering Inspectors and Study Case controls. No tests/imports/compilation/CI/startup/runtime/GUI/numerical checks were performed in the current source-only batch.
