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
