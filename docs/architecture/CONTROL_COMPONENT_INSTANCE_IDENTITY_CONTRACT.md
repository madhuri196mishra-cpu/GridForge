# Control Component Instance Identity Contract

**Status:** Approved architecture decision; implementation in progress  
**Scope:** Control component lifetime identity, stale-reference rejection, undo/redo, persistence and project-copy semantics  
**Owner boundary:** Core owns active component identity; Application allocates identities at immutable command creation and owns lifecycle/transactions; UI consumes identities through Application read models.

## 1. Identity model

Keep two identifiers:

- `component_id`: semantic, human/workflow-facing locator unique within the active Control program.
- `component_instance_id`: immutable UUID identifying one specific lifetime of one registered Control component.

A component incarnation UUID is allocated at Application add-command creation and is stable for that command's redo. A later independent add that reuses the same `component_id` receives a new UUID. Undoing removal restores the exact prior UUID. In-place reconfiguration preserves the UUID. Core validates UUID format and owns the active record.

## 2. Project clone and fork policy — decision C

- **Project clone:** preserve every `component_instance_id`. A clone is a continuation/copy of the same engineering lineage; its new project identity isolates project ownership. Clone must preserve all references exactly.
- **Independent project fork:** regenerate every `component_instance_id` in the fork. Build one old-to-new UUID map per Control program and apply it consistently to component records, Ladder references, connection endpoints, explicit dependencies, action bindings, dynamic associations and any other Control-owned component reference. Never regenerate IDs independently at each reference.
- The fork operation must be atomic: either all Control identities and references are remapped and the fork is committed, or the source and destination remain unchanged.
- Neither operation changes semantic `component_id` values solely because the instance UUID policy differs.

## 3. Ownership and lifecycle

- Core `LogicComponentRecord` owns the active `component_instance_id`.
- Application add commands allocate the UUID once; undo/redo replays the same command identity.
- Remove, update, connect, disconnect and delayed selection/gesture operations must carry expected incarnation identity where they act on a component. A mismatch is a stale-command rejection, even if the replacement has identical ports and types.
- Remove/re-add with the same semantic ID creates a new incarnation. Undo remove restores the previous UUID and state.
- Compatible in-place update preserves the existing UUID; failed replacement must restore the original component, identity, state and graph.

## 4. Persistence

- The nested Control configuration schema is version 2; the outer project-package schema is unchanged.
- Persist `component_instance_id` with each component and every Control-owned reference to it.
- Schema v2 loading rejects malformed or duplicate component UUIDs, missing/mismatched reference UUIDs and dangling component references. It must never fall back to `component_id` alone to repair a v2 mismatch.
- Schema v1 migration derives a deterministic UUIDv5 from the fixed GridForge namespace and `project_id / program_id / component_id`. This represents the single incarnation visible in the legacy snapshot; it cannot reconstruct unrecorded earlier remove/re-add history. Saving migrated data writes schema v2.
- Save/reopen preserves exact v2 UUIDs.

## 5. Implementation and acceptance boundary

The first two source tranches add Core record identity, Ladder identity propagation, schema v2 persistence for components, Ladder references, logical connections, explicit dependencies and action bindings, deterministic v1 migration, immutable add-command allocation, expected-identity removal, read-model exposure, and stale-safe connect/disconnect/action-binding command paths. Core validates that reference UUIDs still match active component incarnations. ControlConfiguration now provides detached clone and independent-fork operations with complete remapping across its Control-owned references. Whole-project package duplication integration remains follow-up work. Canvas selection carries and compares the exact source/target incarnation UUID pair.

Required authored regressions include fresh identity after remove/re-add, exact identity restoration on undo, identity preservation on in-place update, v1 deterministic migration, v2 round-trip for component/Ladder/connection/dependency/action-binding references, malformed/duplicate/missing/mismatched UUID rejection, stale endpoint/selection rejection, and clone/fork remapping. No tests are considered accepted until the user authorizes verification.


The canvas selection tranche adds incarnation identity to the graphics connection item and shared selection key. The Inspector callback remains backward-compatible with the semantic endpoint tuple, while the disconnect command is fenced by the captured UUID pair. Control aggregate clone/fork remapping is implemented; whole-project package duplication integration remains open.


The Control aggregate now exposes clone_for_project() (preserve incarnation UUIDs) and fork_for_project() (regenerate UUIDs through one mapping applied to all Control-owned references). Both rehydrate and validate the detached result before returning. The whole-project duplication entry point has not yet been connected to these methods.
