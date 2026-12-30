# WB-29 — Reconcile View → Panels coverage against the moving #2022 baseline

Date: 2026-12-30  
Canonical PR #2022 baseline at batch start: `ed6734665b0385fa3967a1a9a688b2dd008e248b`  
Superseded contribution reviewed: Madhuri PR #2181 (WB-27), head `737ee73cc4e8c603b7580c415873ef6ff4c7503a`  

## Reconciliation

PR #2181 remained open and unmerged. Comparing its head against the freshly fetched #2022 baseline showed a diverged branch, 3 commits ahead and 4 behind, with changes limited to `ui/plugins/menu_plugin.py`, `Modification_Register.txt` and the WB-27 audit. The current #2022 menu composition still contained the Explorer, SLD Layers, Equipment Browser, Inspector, Tool Settings and Messages entries but omitted two already-defined and Application-registered panel actions: `view.toggle_tool_shelf` and `view.toggle_elements`.

## Selective replay

- Replayed only the two missing action-spec entries into View → Panels on a new branch based on the current #2022 head.
- Reused the canonical action IDs and existing UIActionRouter dispatch, enabled-state and checked-state ownership.
- Added no menu-local callbacks, duplicate state, alternate panel manager or new workspace-region owner.
- Recorded the reconciliation as WB-29 in `Modification_Register.txt`.
- Kept WB-28 Engineering Reports navigation as a separate outstanding contribution (#2182); it was not combined into this branch.

## Verification boundary

Source-level fetch and patch verification only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI, keyboard/accessibility, workspace-switching, hide/restore, preference-persistence or engineering acceptance checks were run. Interactive acceptance remains pending.
