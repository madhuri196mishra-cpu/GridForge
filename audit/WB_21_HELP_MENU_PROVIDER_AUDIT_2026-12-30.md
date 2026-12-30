# WB-21 — Help menu provider and action coverage audit

**Date:** 2026-12-30  
**Canonical source:** `SubhenduMishra29/GridForge`, PR #2022 continuation head `44e93d08daf88685d67dc98d73e18e8e2e83c9c9`  
**Contribution branch:** `workbench/help-menu-provider-audit-20261230-r2`  
**Scope:** Native Help menu, canonical action metadata/routing, Getting Started, About and recovery-artifact evidence management.

## Findings

1. **Getting Started is a real guided workflow surface.** The Help menu's `help.getting_started` action is present in the canonical ActionDefinition catalogue and is registered through UIActionRouter at the application composition root. The dialog explains the project → SLD → instrumentation/Protection/Control → Studies/results workflow and offers New Project, Equipment Browser and Study Cases buttons. Those buttons dispatch the existing canonical actions and query their enabled state; they do not create parallel workflows. The guide is a concise first-run orientation, not a complete standards, engineering, or feature manual.

2. **About GridForge is functional and appropriately bounded.** `help.about` is a routed action that opens the existing About information dialog. No separate About provider or duplicate branding/settings surface is needed.

3. **Recovery Artifact Evidence is an Application-backed operator tool, not a generic Help/diagnostics console.** The composition root supplies the Application-owned recovery artifact store to `RecoveryArtifactManagerDialog`. The dialog supports catalog refresh, detached inspection, evidence export, explicit discard confirmation and retention preview followed by recheck and explicit confirmation. It states that artifacts are diagnostic evidence only and cannot be applied or replayed from this window. This is a distinct recovery-evidence lifecycle; do not conflate it with canonical project open/recovery, Messages/Diagnostics, or a historian/SOE service.

4. **Canonical action ownership is consistent.** The Help actions are represented in `surface_action_definitions()`, routed in the composition root, and use UIActionRouter for dispatch. No Help-menu-local handler or second action catalogue was found. Their enabled state falls through to the existing general action availability path; no Help-specific project/discipline restriction is required by the inspected behavior.

5. **Documentation and support remain a bounded gap.** The native Help menu currently has Getting Started, Recovery Artifact Evidence and About. No maintained in-product reference manual, searchable documentation index, support/contact workflow, or versioned online-help provider was established in the scoped source. Do not add dead external links or decorative Help entries. If documentation/support is later introduced, it needs a maintained source, version/edition matching, offline behavior and an explicit ownership/URL policy.

## Disposition

- Keep all three existing Help actions enabled and routed through UIActionRouter.
- Preserve the Application-owned recovery artifact store and its non-replayable evidence boundary.
- Do not add duplicate diagnostic, project-recovery or command-palette surfaces under Help.
- Do not invent Documentation, Support or Check for Updates entries without a maintained provider and release/update contract.
- No production-code change is justified by this audit.

## Verification boundary

Static source inspection and source/register fetch-back only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI, keyboard/accessibility, recovery-artifact file operations, export/discard/retention, update-network or engineering acceptance checks were run. Source presence is not interactive acceptance.
