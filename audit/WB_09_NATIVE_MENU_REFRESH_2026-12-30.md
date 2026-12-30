# WB-09 — Native menu state refresh contract

Date: 2026-12-30
Baseline: canonical PR #2022 continuation branch, fetched head `8cec5dd5fb46beb9de7919ddee78eb63e54d23d9`.

## Finding

`MenuPlugin` routed leaf actions through `UIActionRouter`, and refreshed QAction enabled/checked state after dispatch. However, menu-open refresh was attached only to the `view.panels` submenu. State changes originating from project transitions, active mode/workspace changes, or selection changes could therefore leave other menu entries displaying stale availability until a later dispatch or refresh.

## Change

- Connect each owned top-level native menu's `aboutToShow` signal to the existing `refresh_enabled_states` method.
- Connect every nested submenu's `aboutToShow` signal to the same method; remove the special-case View → Panels-only connection.
- Preserve the existing router-backed refresh implementation, action dispatch, check-state handling and ownership boundaries.
- Update the menu bar accessible description to enumerate the exact 14-menu sequence: File, Edit, View, Project, Default, Rev Control, Library, Warehouse, Rules, Real-Time, Data-X, Tools, Window and Help.

## Authority and safety

No new command state, action provider, callback registry or UI-local enablement policy was introduced. `UIActionRouter` remains the sole authority for action definitions, enabled/checked state and dispatch. The menu plugin remains a presentation and routing adapter.

## Verification boundary

Source edits only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or accessibility checks were run. Menu-open synchronization and assistive-technology presentation remain unaccepted pending authorized interactive verification.
