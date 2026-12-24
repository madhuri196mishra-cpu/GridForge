# GridForge V2 — Reports Workspace and Evidence Contract

**Documentation date:** 24 December 2026  
**Integration baseline:** #1696 — `ui-rebuild/engineering-workbench-foundation`  
**Implementation reference:** `ui/workspace/engineering_workspace_tabs.py`  
**Authority:** Application owns Study execution, result publication, archive operations, comparison and export orchestration. This document describes the UI projection and its contracts; it does not create a new result authority.

## 1. Purpose and ownership

Reports is the project-scoped inspection and output workspace for published engineering executions. It brings together live Study results, transient runs, archived records, detailed result views, comparisons and an execution catalog.

The Reports view is presentation-only. It must not own or duplicate the canonical project lifecycle or activation generation; Study scheduling, execution, cancellation or result publication; project/network topology or discipline engineering state; archive persistence, archive identity or integrity calculation; comparison compatibility or numerical comparison logic; or report-document serialization, destination selection and export authority.

Every projection is scoped to the active project identity and activation generation. If there is no active project, or activation changes during an operation, the view clears or withholds the affected projection.

## 2. Reports pages

| Page | Responsibility |
|---|---|
| **Study Results** | Published Study executions and available discipline result detail, including Power Flow bus values and supported Short-Circuit contribution/equipment-terminal inspection. |
| **Transient Runs** | Live and archived transient execution inventory and transient signal presentation. |
| **Execution Archive** | Persisted Study execution records, archive-specific details and read-only integrity verification. |
| **Detailed Results** | Specialized result presentation for supported result types. |
| **Comparison** | Application-produced execution compatibility and comparison evidence. |
| **Execution Catalog** | Combined inventory of active-project live and archived executions. |

The catalog is an index/projection, not a merged identity space. Live execution identity and archive record identity remain distinct and source-qualified.

## 3. Catalog fields and semantics

- **Source:** LIVE or ARCHIVE.
- **Study Case / Study Type:** originating case and discipline.
- **Execution status:** status published by the execution record.
- **Freshness:** CURRENT or STALE for live results; archive records are historical and are not labelled current live state.
- **Archive integrity:** integrity state reported for archived records; not applicable to live records.
- **Engineering evidence:** ELIGIBLE or INELIGIBLE with published refusal reasons.
- **Project / source revision:** provenance for the project and source state.
- **Execution / record identity:** exact live execution ID or archive record ID for navigation and export.

Evidence eligibility is not equivalent to execution success, freshness or archive integrity. A successful execution may be stale or evidence-ineligible. An intact archive may still be evidence-ineligible. The UI must display published refusal reasons and must not infer eligibility from successful status, export or checksum validity.

Search covers record identity and provenance. Source, evidence and integrity filters narrow the projection. Activating a row navigates to the exact live Study Results detail or archived Execution Archive detail using the source/identity pair. Destination filters are cleared as needed so the selected record remains visible.

If the selected record is no longer available in the active project, the view refreshes and reports that it could not be resolved; it must not silently substitute another execution.

## 4. Archive integrity

Archive verification is an Application-owned, read-only operation scoped to the active project. The view presents archive state, project identity, records scanned, valid record count, invalid record count and per-record diagnostics.

Missing, empty, partial and verified are distinct outcomes. Partial means some records passed validation while others require inspection. Verification does not repair, rewrite, delete or silently skip invalid records. It does not establish that the engineering model or numerical result is correct; it reports the archive-integrity outcome supplied by the verifier.

If project activation changes during verification, or the returned report belongs to another project, the view withholds it.

## 5. Execution comparison

Comparison is delegated to the Application service. The UI requests comparison using two explicit execution references, each carrying a source (live/archive) and exact identity.

The Application response controls compatibility and whether numeric comparison is available. The view presents, where supplied: left/right source and identity; Study Case and Study Type; project identity; activation generation and source revision; archive integrity; evidence eligibility and refusal reasons; compatibility result/message; source-revision and activation-generation matching; numerical comparison status; supported numerical deltas with unit/base; and supported transient signal/event deltas.

Numeric deltas appear only when Application marks the comparison compatible and numerical status comparable. Transient deltas and event matches appear only for a compatible transient-comparable status. Incompatible comparisons suppress deltas; the UI must not calculate a fallback difference from raw values.

Exactly two execution references are required for pairwise comparison. Selection must come from the active Reports page, not stale selections on inactive pages.

## 6. Export boundary

Export requests identify the selection on the active Reports page:

- Study Results → selected live execution references.
- Transient Runs → selected live/archive run references.
- Execution Archive → selected archive record references.
- Execution Catalog → selected source/identity pair.

The view binds this selection to the Application export handler. Serialization, report-document construction, destination selection and persistence remain outside the UI widget. An inactive page's stale selection must never override the active page's selection.

An enabled export control is not proof that a discipline-specific report template, document renderer or external export format is complete. Report-document generation is tracked separately from the Reports catalog.

## 7. Discipline report-generation status

The shared Reports catalog is infrastructure, not proof that every report family is complete.

| Discipline | Required boundary |
|---|---|
| **SLD** | Preserve project/document identity, schema, equipment associations, connection endpoint/route, layer/annotation inventory and fresh project/SLD diagnostics. SLD remains presentation data, not electrical authority. |
| **Control** | Preserve cycle identity, input project revision, Application-assigned cycle identity, decision/outcome details, feedback disposition, runtime generation and structured interlock/source diagnostics. |
| **Protection** | Preserve project/activation/revision/time/configuration provenance, per-function outcomes, correlated dispatch/postcondition evidence, explicit physical acknowledgement and exact-cycle durable audit evidence. |
| **Studies** | Preserve Study Case, execution identity, project/activation/source revision, numerical results, diagnostics, unit/base and supported evidence eligibility. REP-02 Studies report generation remains open. |

At this refresh, PR #1956 is the integrated Reports catalog contribution. PR #1964 remains open for Application-owned Control, Protection and SLD report-document generation. REP-02 Studies report generation, reproducible cross-discipline packages and acceptance remain open. These items must not be described as merged or accepted until reconciled into #1696 and supported by recorded acceptance evidence.

## 8. Required report-document content

A discipline report should carry, when applicable and available:

1. Report identity, document schema/version and generation timestamp.
2. Project ID, project revision and activation generation.
3. Discipline, Study Case or execution identity and source (live/archive).
4. Source revision and exact source snapshot/document identity.
5. Execution status and explicit unsupported/failed conditions.
6. Engineering inputs and unit basis with source/provenance.
7. Results, diagnostics, assumptions and limitations.
8. Evidence eligibility and all refusal reasons.
9. Archive integrity outcome when the source is archived.
10. Comparison compatibility and unit/base metadata when comparison is included.
11. Export format and generation outcome, without implying successful delivery when it failed.

Missing or unqualified evidence remains explicit. Schema-v1 measurement evidence without a reliable unit basis remains `legacy-unqualified`; reports must not silently reinterpret it as commissioned CT/PT/CVT evidence.

## 9. Accessibility and operator acceptance

The #1696 source branch includes accessibility names/descriptions, keyboard focus and traversal improvements across Library, SLD document tabs, Control, Protection, Messages/diagnostic navigation and workspace navigation. These are source-level implementation statements. Keyboard-only, assistive-technology and running-GUI acceptance remain separate evidence and must not be inferred from the source change.

## 10. Acceptance checklist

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
- [ ] SLD, Control, Protection and Studies report documents preserve their own domain evidence without introducing duplicate authority.
- [ ] User-facing menu names, screenshots and mouse/keyboard procedures are confirmed against a running UI before being called final.

**Verification note:** This documentation refresh used source inspection and repository reconciliation only. It does not claim tests, imports, compilation, lint, CI/workflows, startup, runtime, GUI, numerical or commissioning verification.
