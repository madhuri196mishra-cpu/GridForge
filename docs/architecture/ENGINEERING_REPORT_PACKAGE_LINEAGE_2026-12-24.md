# GridForge V2 — Engineering Report Package Lineage and Reproducibility

**Status:** source implemented; interactive/engineering acceptance pending.  
**Integration baseline:** PR #1696, `ui-rebuild/engineering-workbench-foundation`.  
**Scope:** REP-03C, 2026-12-24.

## Ownership boundaries

- `EngineeringReportDocument` is an immutable Application snapshot of an already-produced SLD, Control, Protection or Study result.
- `ProjectPersistenceService` is the sole owner of durable project-package report snapshots. The schema-v12 project envelope preserves report project identity, activation generation and source revision.
- `StudyResultArchive` remains the sole append-only authority for archived Study executions. It remains outside the `.gridforge` project package.
- `EngineeringReportPackage` is a deterministic export artifact. It does not become a second archive or persistence store and does not copy, rewrite or repair Study archive records.

## Exact Study execution identity

Every Study report carries an `execution_record_id` UUID. For archived reports this is the archive record UUID and must match `record_id`; for live reports it identifies the exact execution rather than merely the Study Case. The report `source_identity` includes this execution UUID, preventing repeated executions of one Study Case from collapsing into one source identity.

Archived Study report summaries retain `saved_at`, archive integrity status/message, evidence eligibility and eligibility refusal reasons. These fields are descriptive lineage, not a substitute for re-verifying the source archive record.

## Package schema v2 lineage manifest

A package contains a canonical `lineage` object with:

- `source_documents`: discipline, immutable source identity, complete source revision and SHA-256 of canonical source-document JSON.
- `study_execution_records`: exact live/archive execution UUID and Study/project/activation context.
- `study_archive_records`: exact archive record UUID, saved-at timestamp, integrity status/message and evidence-eligibility decision/reasons for archived Study reports.

The package identity is a SHA-256-derived ID over the canonical ordered source documents, engineering revision basis and lineage manifest. Reordering input reports does not change the package identity. Source-document hashes and archive references remain explicit in the exported JSON for independent reconciliation.

Presentation and persistence counters remain preserved in each source document but are excluded from the shared engineering-basis compatibility comparison; model, topology, instrumentation and protection revisions remain the compatibility basis.

## Reports catalog workflow

The Engineering Reports catalog supports free-text search and discipline/source filters. Select one Study report and use **Open Study Source** to navigate to its exact live or archived execution through the existing Execution Catalog and Study archive read model. Package generation still requires the four discipline reports and delegates compatibility/coverage checks to the Application builder.

## Explicit non-goals

- No second Study archive, package archive or report persistence service.
- No mutation of archived Study results from the Reports UI.
- No inferred archive identity from Study Case ID or timestamp alone.
- No silent conversion of stale, unverified or evidence-ineligible source results into accepted engineering evidence.
- No recalculation of discipline results during report or package construction.

## Verification boundary

Static source and register review only. Tests, imports, compilation, lint, CI/workflows, startup, runtime, GUI and numerical checks were not run. Engineer acceptance remains open.
