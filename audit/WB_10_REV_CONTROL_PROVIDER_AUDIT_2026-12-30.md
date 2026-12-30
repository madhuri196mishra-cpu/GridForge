# WB-10 — Rev Control provider and authority audit

Date: 2026-12-30
Canonical PR #2022 baseline: `5ba87ad44a5756c077c7b5a13683f875b6970aca`.

## Scope

Trace the existing Application revision and command-history authorities before enabling the Rev Control menu's history, tagging, release or approval entries.

## Existing authoritative capabilities

- `RevisionService` is the Application-owned authority for the active project's immutable `ProjectRevision`, dirty-state comparison, persisted checkpoint bookkeeping, and in-memory revision transitions used by undo/redo.
- `ProjectRevision` is a revision-counter snapshot. Its counters distinguish model, topology, presentation, persistence, instrumentation, protection equipment and protection configuration freshness.
- `CommandHistory` is a state-only undo/redo history container. Its own module contract explicitly excludes execution of undo operations; it is not a durable release ledger or a project revision-tag store.
- Application exposes the active revision and revision service. Existing project lifecycle resets and scopes these authorities to the active project.

## Rev Control menu gap

The native Rev Control menu currently has an active Compare / Merge Revisions… action and disabled explanatory entries for revision history/tagging and release/approval. The inspected authorities establish counters, dirty state, persistence checkpoints and command undo/redo records, but do not establish a formal immutable named revision/tag record, durable revision catalogue, approval identity/signature, release state machine, or audit-grade approval history.

Do not reinterpret command undo history or monotonic revision counters as named engineering releases. Do not add tag/approval data to `ProjectRevision` or create a second history owner in the UI. The existing compare/merge action must retain its current provider and project-transition safeguards; this batch does not replace or reimplement it.

## Required contract before enabling entries

1. Define the immutable, project-scoped revision-tag record: stable tag ID, project ID, source revision snapshot, human label, author identity/provenance, creation timestamp, optional description, and schema version.
2. Define the canonical Application owner and persistence lifecycle for tag records, including activation isolation, migration, save/load, and failure/rollback semantics.
3. Define release/approval as a separate explicit workflow with authenticated actor identity, role/authority, decision, evidence references, timestamp, and immutable transition history. A tag is not automatically an approval or release.
4. Define compare semantics against exact source snapshots and clearly distinguish model/topology from presentation and equipment/protection freshness domains.
5. Register UI actions only after Application providers and read models exist; route through `UIActionRouter` and keep menus as presentation adapters.

## Verification boundary

Static source inspection only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI, persistence round-trip, authorization or cryptographic verification were run. Provider completion and engineering acceptance remain pending.
