# GridForge V2 — Reports Workspace and Evidence Contract

**Documentation date:** 24 December 2026  
**Integration baseline:** #1696 — ui-rebuild/engineering-workbench-foundation  
**Implementation reference:** ui/workspace/engineering_workspace_tabs.py  
**Authority:** Application owns study execution, result publication, archive operations, comparison and export orchestration. This document describes the UI projection and its contracts; it does not create a new result authority.

## 1. Purpose and ownership

Reports is the project-scoped inspection and output workspace for published engineering executions. It brings together live Study results, transient runs, archived records, detailed result views, comparisons and an execution catalog.

The Reports view is presentation-only. It must not own or duplicate:

- the canonical project lifecycle or activation generation;
- Study scheduling, execution, cancellation or result publication;
- project/network topology or discipline-specific engineering state;
- archive persistence, archive identity or integrity calculation;
- comparison compatibility decisions or numerical comparison logic;
- report-document serialization, file destination selection or export authority.

The view requests data and operations through the active Application. Every result and archive projection is scoped to the active project identity and activation generation. If there is no active project, or project activation changes while an operation is in progress, the view clears or withholds the affected projection.

## 2. Reports pages

The current Reports view has six pages:

| Page | Responsibility | Selection / operation |
|---|---|---|
| **Study Results** | Published study executions and available discipline result detail, including Power Flow bus values and Short-Circuit contribution/equipment-terminal inspection | Select live results; filter by Study Case, Study Type and result state; inspect details; request export |
| **Transient Runs** | Live and archived transient execution inventory and transient signal presentation | Select executions; inspect transient result view; request run or comparison export |
| **Execution Archive** | Persisted Study execution records and archive-specific details | Select archived records; inspect record; request archive comparison; run read-only integrity verification |
| **Detailed Results** | Specialized result presentation | Inspect the currently selected supported result detail |
| **Comparison** | Application-produced execution compatibility and comparison evidence | Inspect comparison metadata, compatible numerical deltas and supported transient comparison evidence |
| **Execution Catalog** | Combined inventory of active-project live and archived executions | Search/filter by source, engineering-evidence eligibility and archive integrity; activate a row to navigate to its canonical detail |

The catalog is an index/projection, not a merged identity space. Live execution identity and archive record identity remain distinct and are represented with an explicit source discriminator.

## 3. Execution catalog fields and semantics

The catalog keeps the following concepts separate:

- **Source:** LIVE or ARCHIVE.
- **Study Case / Study Type:** identifies the originating case and discipline.
- **Execution status:** the status published by the underlying execution record.
- **Freshness:** CURRENT or STALE for live results. Archive records are historical and are not labelled current live state.
- **Archive integrity:** integrity state reported for archived records; live records use NOT APPLICABLE.
- **Engineering evidence:** ELIGIBLE or INELIGIBLE, accompanied by the published refusal reasons.
- **Project and source revision:** provenance for the project and source state associated with the execution.
- **Execution / record identity:** the exact live execution ID or archive record ID used for navigation and export.

Evidence eligibility is not the same as execution success, freshness or archive integrity. A successful execution may be stale or evidence-ineligible. An archive record may be intact but still evidence-ineligible. The UI must show published refusal reasons and must not infer eligibility from a successful status, export or checksum validity.

Catalog search covers visible record identity and provenance text. Source, evidence and integrity filters narrow the projection. Activating a row navigates to the live Study Results detail or archived Execution Archive detail using the exact source/identity pair. Navigation clears conflicting filters on the destination page so that a valid selected record is not hidden by an unrelated prior filter.

If the selected record is no longer available in the active project, the view refreshes and reports that the record could not be resolved; it must not silently substitute a different execution.

## 4. Archive integrity

Archive integrity verification is an Application-owned, read-only operation scoped to the active project. The view presents:

- archive state;
- project identity;
- number of records scanned;
- valid record count;
- invalid record count and per-record diagnostics.

The reported states include missing, empty, partial and verified. A partial archive means some records passed validation while others require inspection. A verified archive means every scanned record in the verification scope passed the checks reported by the Application.

Verification does not repair, rewrite, delete or silently skip invalid records. It does not establish that the engineering model or numerical result is correct; it establishes only the archive-integrity outcome supplied by the archive verifier.

If project activation changes during verification, or the returned report belongs to another project, the view withholds the report.

## 5. Execution comparison

Comparison is delegated to the Application service. The UI requests comparison using two explicit execution references, each carrying a source (live or archive) and exact identity.

The Application response controls whether the executions are compatible and whether numeric comparison is available. The view presents, where supplied:

- left/right source and record identity;
- Study Case and Study Type;
- project identity;
- activation generation and source revision;
- archive integrity status and detail;
- evidence eligibility and refusal reasons;
- compatibility result and compatibility message;
- whether source revisions and activation generations match;
- numerical comparison status;
- supported numerical deltas with unit/base;
- supported transient signal deltas and matched event/discontinuity evidence.

Numeric deltas are displayed only when the Application marks the comparison compatible and the numeric comparison status is comparable. Transient deltas and event matches are displayed only for the compatible transient-comparable status. Incompatible comparisons suppress deltas; the UI must not calculate a fallback difference from raw values.

When an archive record participates, archive integrity is checked where the Application exposes the verifier. If verification is unavailable or fails, comparison details retain that limitation rather than claiming the archive is verified.

Exactly two execution references are required for pairwise comparison. The selection must come from the active Reports page, not from stale selections on inactive pages.

## 6. Export boundary

Export requests identify the selected execution or executions on the active Reports page. The page-specific selection is authoritative:

- Study Results → selected live execution references;
- Transient Runs → selected live/archive run references;
- Execution Archive → selected archive record references;
- Execution Catalog → selected catalog source/identity pair.

The view binds the selection to the Application export handler. Serialization, report-document construction, destination selection and persistence remain outside the UI widget. An inactive page's stale selection must never override the active page's selection.

An enabled export control is not proof that a discipline-specific report template, document renderer or external export format is complete. Report-document generation remains tracked separately from the Reports execution catalog.

## 7. Discipline report-generation status

The Reports catalog is shared infrastructure, not evidence that all report families are complete.

| Discipline | Documentation boundary |
|---|---|
| **SLD** | Diagram/project context can be identified and presented through shared project/document identity. A complete formal SLD report document and its acceptance evidence must be tracked against the Application-owned report-document work. |
| **Control** | Control execution/configuration and project provenance are discipline data. Formal Control report-document generation must use Application-owned contracts and must not be implemented as UI-side serialization. |
| **Protection** | Protection execution, per-function outcomes, diagnostics, measurement provenance and dispatch/postcondition evidence are distinct fields. A report must not infer physical acknowledgement from a decision or in-memory Core observation. |
| **Studies** | Study reports preserve Study Case, execution identity, source revision, activation scope, status, numerical results, diagnostics and supported engineering-evidence eligibility. REP-02 Studies report generation remains a separate completion item. |

At this refresh, PR #1956 is the integrated Reports catalog contribution. PR #1964 remains open for Application-owned Control, Protection and SLD report-document generation. REP-02 Studies report generation and complete cross-discipline report packages remain open. These items must not be described as merged or accepted until their implementation is reconciled into #1696 and relevant acceptance evidence is recorded.

## 8. Required report-document content

A discipline report should carry, when applicable and available:

1. Report identity, document schema/version and generation timestamp.
2. Project ID, project revision and activation generation.
3. Discipline, Study Case or execution identity and source (live/archive).
4. Source revision and the exact source snapshot or document identity.
5. Execution status and explicit unsupported/failed conditions.
6. Engineering inputs and unit basis, with source/provenance.
7. Results, diagnostics, assumptions and limitations.
8. Evidence eligibility and all refusal reasons.
9. Archive integrity outcome when the source is archived.
10. Comparison compatibility and unit/base metadata when comparison is included.
11. Export format and generation outcome, without implying successful delivery when it failed.

Missing or unqualified evidence must remain explicit. Schema-v1 measurement evidence without a reliable unit basis remains legacy-unqualified; reports must not silently reinterpret it as commissioned CT/PT/CVT evidence.

## 9. Acceptance checklist

- [ ] All six Reports pages resolve data through the active Application/project scope.
- [ ] Live execution IDs and archive record IDs remain source-qualified and distinct.
- [ ] Project switch/close clears old selections and prevents stale results from reappearing.
- [ ] Catalog source, evidence and integrity filters work independently.
- [ ] Catalog activation opens the exact live/archive record, including records hidden by old destination filters.
- [ ] Archive verification is read-only and reports invalid records without repair.
- [ ] Comparison requires exactly two explicit execution references.
- [ ] Incompatible comparison suppresses numeric and transient deltas.
- [ ] Unit/base and source-revision provenance are visible wherever supplied.
- [ ] Export uses only the active page's selection and delegates serialization to Application.
- [ ] SLD, Control, Protection and Studies report documents each preserve their own domain evidence without introducing duplicate authority.
- [ ] User-facing menu names, screenshots and mouse/keyboard procedures are confirmed against a running UI before being called final.

**Verification note:** This documentation refresh used source inspection and repository reconciliation only. It does not claim tests, imports, compilation, CI, startup, runtime, GUI, numerical or commissioning verification.
