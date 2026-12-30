# WB-17 — Data-X provider and interoperability audit
**Date:** 2026-12-30  
**Canonical baseline:** SubhenduMishra29/GridForge PR #2022, head `2028f6e9b0f0e4e867f09668f70b89b33e27e585`  
**Implementation branch:** `workbench/data-x-provider-audit-20261230`  
**Scope:** Native Data-X menu; project/package persistence; report and study exports; CAD/DWG export plugin; CIM and IEC 61850 SCL interoperability; external identity and provenance.

## Executive decision

No general Data-X provider is registered. Keep the three native Data-X entries disabled:
- Import data
- Export data
- Data mapping and exchange profiles

The repository has useful, bounded export capabilities: Application-owned Study Result JSON/CSV export, immutable engineering-report JSON documents/packages, and an optional plugin-hosted DWG export path. These do not form a unified external engineering-data import/export and mapping service. The current evidence does not justify enabling generic menu actions or adding a parallel exchange pipeline.

This batch is documentation-only. No product code or existing provider was changed.

## Source evidence

### 1. Native menu and action ownership

- `ui/plugins/menu_plugin.py`, `default_menus()`: Data-X has three explanatory disabled leaves. The menu plugin routes only registered actions through `UIActionRouter`; it must not become an import/export implementation or alternate state authority.
- No Data-X action/provider registration or application-level exchange service was found in the searched source at the baseline.
- Preserve the current disabled explanations until real Application-owned providers and their UIActionRouter actions are registered.

### 2. Existing bounded export facilities

- `core/application/study_result_export.py`: `StudyResultExportService` builds a versioned study-result document from already-published live or archived Application read models and supports JSON/CSV serialization. It preserves execution/archive identity, revision and study provenance; it does not rerun studies.
- `core/application/report_document.py` and `core/application/report_package.py`: immutable, versioned discipline reports and deterministic cross-discipline JSON package documents. They preserve project, activation, source identity, revision basis and package lineage. These are report deliverables, not a general network-model exchange format.
- `plugins/dwg_export/README.md`: optional `DWGExportPlugin` uses the existing `EngineeringPluginHost`, explicit ODA configuration and reviewed symbol/coordinate mappings. It exports detached SLD/Control drawing plans with stable GridForge entity IDs and manifest provenance; it does not import DWG/DXF into canonical engineering state, own Application commands, or provide a generic Data-X registry. Its CAD symbol mapping is plugin-scoped and must not be mistaken for CIM/SCL mapping.
- Native `.gridforge` project package persistence is the canonical project save/load boundary, not a general external interoperability provider. Do not duplicate its serializers or create a sidecar database.

### 3. CIM and IEC 61850 SCL

- No implemented CIM/IEC 61970 import/export adapter, CIM profile catalogue, SCL importer/exporter, SCL schema/profile selector, or persistent external-identity mapping registry was established by the source search at this baseline.
- `docs/architecture/research/GRIDFORGE_V3_8I-37_DATA_GOVERNANCE_ASSET_IDENTITY_CONFIGURATION_VERSIONING_2026-11-04.md` describes semantic interoperability through explicit, versioned adapters and mappings. It separates immutable internal identity from mutable designations and external identifiers.
- The same research document's IEC 61850 SCL section treats SCL as a versioned exchange boundary. It requires preservation of source file, schema/edition, IED identity, logical-device/logical-node/data-object structure, communications configuration, templates and mapping diagnostics. SCL identifiers must not be equated with Core object IDs.
- `docs/architecture/research/GRIDFORGE_V3_8I-38_ENGINEERING_VALIDATION_CONSTRAINTS_CROSS_DOMAIN_CONSISTENCY_2026-11-04.md` distinguishes validation of an SCL exchange artifact from validation of canonical GridForge engineering state. Its candidate standards map is research guidance, not evidence that an SCL provider exists.
- CIM and SCL references in architecture/research documents are not implementation evidence. No compliance, conformance, supported-edition or interoperability claim is made.

### 4. Identity and provenance safeguards

Any future exchange adapter must preserve:
- GridForge stable canonical object IDs; external IDs remain namespace-scoped mappings, never replacement primary keys.
- Project ID, activation generation, source system/namespace, source file identity and cryptographic digest, source schema/edition/profile, adapter version and mapping version.
- Source-to-canonical object/property relationships, original values/units, timestamps, unknown/unmapped fields and diagnostic evidence.
- Exact source revisions and change-set provenance for exports; deterministic output and explicit target profile/version.
- Ambiguous, conflicting, stale or unmatched mappings as staged reconciliation findings, never silent identity merges.
- CT A/A and PT/CVT V/V quantity semantics, source units and conversion evidence. No silent unit reinterpretation; schema-v1 legacy-unqualified evidence must not be promoted to commissioned/validated data.

Imports must be staged and validated, produce source-vs-canonical diffs, and require explicit Application-owned commands/transactions for accepted changes. Adapters must not mutate Core directly. Exports must consume detached, revision-bound Application snapshots and must not serialize UI layout as electrical topology.

## Provider classification

| Capability | Evidence at baseline | Data-X status |
|---|---|---|
| Study-result JSON/CSV | Application StudyResultExportService | Narrow domain export only |
| SLD/Control DWG | Optional DWG plugin with explicit reviewed mappings and ODA backend | Narrow drawing export only; no import |
| Engineering report JSON | Application report documents and deterministic report package | Report deliverable only |
| Native .gridforge save/load | Canonical project persistence | Native persistence, not Data-X |
| CIM / IEC 61970 | Architecture research references only | No implemented provider found |
| IEC 61850 SCL | Architecture research and validation references only | No implemented provider found |
| External mapping/exchange profiles | Research contract only; no persistent provider found | No implemented provider found |

## Required future contracts

1. **Application exchange orchestration:** one lifecycle-aware owner for staged import, export requests, preview, validation, reconciliation, accepted commands and diagnostics. Reuse existing transactions, revision and plugin-host boundaries.
2. **Versioned adapter contracts:** explicit format, schema/edition, profile, capability, adapter build/version, supported object/property coverage and deterministic conversion rules.
3. **External identity mapping:** persistent project-scoped and namespace-aware mappings with stable mapping IDs, canonical object/property identity, external identity, status, provenance, version, conflict handling and audit history.
4. **Import staging:** immutable source artifact plus digest, parser diagnostics, unknown-field preservation, typed mapping preview, unmatched/ambiguous/conflict reports, source-vs-canonical diff, domain validation and explicit approval before mutation.
5. **Export manifests:** exact project/activation/revision basis, source object identities, target format/profile/edition, mapping/adapter versions, units, generated artifact digest and completeness/omission diagnostics.
6. **CIM:** select and pin supported IEC 61970 CIM profile and edition, define class/property/association mappings and reference resolution, preserve mRIDs/external IDs in the mapping layer, and document unsupported extensions. Do not equate CIM mRID with GridForge internal identity.
7. **IEC 61850 SCL:** define supported IEC 61850-6 editions and engineering profiles; preserve IED and logical-node hierarchy, communication configuration, templates, schema-validation evidence and mapping diagnostics. Keep SCL artifact validation separate from Core/domain validation.
8. **Security and trust:** bound parser resources; treat imported files as untrusted; record source/actor/authorization; prevent plugins or import adapters from bypassing Application commands and hard domain invariants.
9. **Optionality and migration:** missing external adapters must not make native projects unreadable. Unknown fields and historical source evidence must survive supported migrations without fabricated mappings.

## Explicit non-actions

- Did not enable Import data, Export data or Data mapping and exchange profiles.
- Did not add generic CIM/SCL parsing or serializers, a second mapping registry, an exchange database, or UI-local import mutations.
- Did not alter native project persistence, Study/Report exports, DWG plugin, Core identities, topology, units or provenance.
- Did not claim IEC/CIM conformance, interoperability acceptance or format coverage.

## Verification boundary

Static source and architecture-document inspection only. No tests, imports, compilation, CI/workflows, application startup, runtime, GUI, file round-trip, numerical, standards-catalogue, schema-conformance, external-tool or engineering acceptance checks were run.
