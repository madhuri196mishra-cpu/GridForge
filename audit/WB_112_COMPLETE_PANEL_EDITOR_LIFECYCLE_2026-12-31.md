# WB-112 — Complete panel and editor callback ownership reconciliation (2026-12-31)

## Status
**SOURCE IMPLEMENTATION CONSOLIDATED — RUNTIME / QT ACCEPTANCE PENDING.**

## Baseline and preservation
- Branch was created from the re-fetched canonical PR #2022 head `965b3e57d094bd9bd7f29449208b21b37ff6f47`.
- All changes are on the Madhuri fork branch `workbench/wb112-complete-tcc-foundation-20261231`; no direct canonical-main commit or merge.
- Logical PanelManager / PanelInstance destruction remains separate from Qt QWidget ownership. PanelPresentationBridge only projects logical visibility; it does not claim widget disposal authority.

## Concrete ownership and implementation

### PanelsPlugin-owned widgets
- Added a single exact widget disposal helper and per-panel completion tracking.
- `shutdown()` invokes each widget's explicit `dispose()` contract before removing docks. Successful disposal is not repeated if a later dock removal fails; only failed dock removals remain for retry.
- `remove_panel()` disposes before releasing the registry entry and retains ownership if disposal or dock removal fails.
- `detach_panel()` deliberately does not dispose: it transfers the QWidget out of PanelsPlugin ownership to the editor/Region composition.
- Initialization rollback uses the same disposal contract and retains failed widget/dock ownership for retry.
- Removed duplicate Properties runtime unbinding from plugin shutdown; PropertiesPanelWidget.dispose() is now the single terminal owner cleanup.

### SLD editor / Region-owned widgets
- `SLDEditor.dispose_editor()` now disposes its owned SLDDocumentTabs and exact lifecycle hooks exposed by adopted Region widgets.
- SLD Explorer tab pages are inventoried once; only each widget's explicit `dispose_editor()`, `dispose()`, or `unbind_configuration_runtime()` contract is invoked.
- ProjectPanelWidget now releases its exact selection-manager and document-navigation references.
- EquipmentPanelWidget now releases retained registry, ToolManager, Properties panel and symbol adapter references.
- PropertiesPanelWidget now has an idempotent terminal `dispose()`, rejects later binding, releases Application/controller/selection/instrumentation navigator/symbol/dispatcher references and delegates to its existing exact unbind operations.
- ElementListPanelWidget retains its existing exact selection-signal unbind and idempotent dispose contract; the SLD editor now invokes it as the Region owner.
- MessagesPanelWidget now exposes identity-checked unbind operations for selection/locator/document activator, diagnostic router and per-workspace handlers, plus disposed-state guards and idempotent dispose().
- SLDDocumentTabs now retains exact signal callback identities, supports identity-checked unbind, releases manager/callback references, and is disposed by its owning SLDEditor.

### Study editor / Region-owned widgets
- StudyEditor.dispose_editor() now invokes explicit disposal contracts on unique adopted Region widgets, including Study Cases Explorer and StudyInspector, then disposes the Study surface.
- Failed child cleanup remains retained for retry; successful child cleanup is not repeated on later retry.
- StudyInspectorWidget retains its exact tab-change callback, disconnects it during disposal, disposes adopted dashboard/authoring/command widgets where they expose a contract, and rejects late read-model updates.
- StudyCasesPanelWidget's existing retryable timer and callback disposal remains authoritative and is now invoked through StudyEditor Region teardown.

## Lifecycle semantics
- The actual ownership chain is now explicit: PanelsPlugin owns undetached panel widgets; detach_panel transfers ownership; SLDEditor and StudyEditor own the widgets adopted by their Regions; their editor-host shutdown paths invoke the exact widget cleanup hooks.
- No blanket signal disconnect, global QObject traversal, Core mutation, Application mutation or second lifecycle authority was introduced.
- Qt child destruction remains Qt parent/child owned after explicit external callback release.

## Remaining acceptance boundary
- Source inventory and explicit owner call paths are implemented for the audited panel/editor surfaces.
- No tests, imports, compilation, lint/type checks, CI/workflows, startup, GUI, Qt event-loop, deleted-sender, repeated disposal, failed-disconnect fault injection, memory-retention, editor replacement or reactivation acceptance was run.
- Therefore WB-112 source implementation is consolidated, but runtime acceptance remains pending.
