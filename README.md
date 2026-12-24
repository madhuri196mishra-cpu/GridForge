# GridForge V2

<p align="center">
  <img src="Logo.png" alt="GridForge" width="520">
</p>
<p align="center"><b>Power-System Digital Twin · Engineering · Simulation · Protection · Automation</b></p>
<p align="center"><i>By Engineers. For Engineers.</i></p>

**Author:** Subhendu Mishra

> **Documentation refresh: 24 December 2026.** This README describes the GridForge V2 engineering-workbench architecture and the source-reconciled state of the #1696 workbench branch. It does not imply that every open pull request is merged or that all features have passed runtime, numerical, commissioning or production acceptance.

## What is GridForge?

GridForge is a Python-based power-system engineering environment for modelling electrical assets and networks, authoring single-line diagrams (SLDs), configuring protection and control, running engineering studies, inspecting results and retaining traceable project and study data.

GridForge is a digital-twin platform, not a diagram editor with calculations attached. The electrical model, terminal relationships, topology, equipment state, validation and engineering results have explicit ownership independent of graphical presentation.

## Engineering-workbench architecture

GridForge presents SLD, Control, Protection, Studies, Libraries and Reports as coordinated workspaces within one project-aware application shell. They are not independent mini-applications and must not establish duplicate project, lifecycle, network, event or result authorities.

**Core owns engineering truth. Application owns controlled mutation and workflow. UI owns interaction and projection.**

### Layer responsibilities

| Layer | Owns | Must not own |
|---|---|---|
| **Core** | Physical equipment, terminals, electrical quantities, network relationships, topology, domain validation, protection/control semantics, study inputs and immutable engineering results | Qt, QGraphics, widgets, SLD documents, UI controllers, plugin managers |
| **Application** | Commands, handlers, transactions, history, project lifecycle, study orchestration, persistence coordination, semantic events, read models and report-generation orchestration | A second electrical model, solver-owned topology or UI lifecycle |
| **UI** | Workspaces, editors, tools, selection, canvas geometry, inspectors, dashboards and result/report presentation | Direct Core mutation or electrical truth inferred from pixels |
| **Plugins** | Contract-bound domain algorithms and extension contributions | Parallel command managers, schedulers, event buses, result stores or lifecycle authorities |

The mutation/publication path is UI or Tool → Controller → Immutable Command → Application → Transaction → Core → Event or Result → Application Read Model → UI Projection. Queries use Application read services. Undo/redo and lifecycle compensation remain Application responsibilities.

## Workspaces

- **SLD:** equipment placement, explicit terminal selection, connectivity authoring and diagram projection. Symbols and route geometry are presentation; they do not establish electrical connectivity.
- **Control:** project-scoped control configuration, logic, signal connections, execution and feedback through Application-owned services.
- **Protection:** relay/function configuration, measurement provenance, evaluation, coordination and controlled action dispatch. A protection decision is not itself a breaker-state mutation.
- **Studies:** study-case authoring, execution lifecycle, supported numerical preparation and immutable result publication.
- **Libraries:** project-aware equipment/model library access and editing through domain/Application contracts.
- **Reports:** project-scoped inspection of published results, transient executions, archived executions, evidence eligibility, archive integrity, comparisons and exports. The Reports view is a projection; it does not own study execution or result persistence.

## Reports workspace: current scope

The Reports workspace exposes six pages: **Study Results**, **Transient Runs**, **Execution Archive**, **Detailed Results**, **Comparison** and **Execution Catalog**.

Study Results presents published executions, case/type/state filters, execution details, Power Flow bus results and supported Short-Circuit contribution/equipment-terminal inspection. Transient Runs presents selectable live/archive runs and transient result views. Execution Archive presents persisted records and read-only integrity verification. Detailed Results provides specialized result inspection. Comparison presents Application-produced compatibility and comparison evidence. Execution Catalog indexes live and archived records together without conflating their identities.

The catalog distinguishes source (live/archive), execution status, live-result freshness, archive integrity, engineering-evidence eligibility, project identity and source revision. Search and source/evidence/integrity filters operate on the catalog projection. Activating a catalog row navigates to its exact live-result or archive detail using the source/identity pair.

Archive verification is read-only: it reports scanned, valid and invalid records and does not repair or rewrite archive contents. Comparison is delegated to the Application. Numeric/transient deltas are shown only when the Application reports compatible comparison status; incompatible comparisons suppress deltas. Export requests pass selected execution identities to the Application-owned export workflow; serialization and destination handling do not belong to the presentation widget.

**Implementation boundary:** the unified live/archive catalog is integrated into #1696 through PR #1956. Separate Application-owned report-document generation for SLD, Control and Protection remains represented by open PR #1964 at this refresh. Studies report generation (REP-02) and complete cross-discipline report packages remain follow-on work. A catalog row, result viewer or export control is not proof that every discipline-specific report template is complete.

See [Reports workspace and evidence contract](docs/architecture/REPORTS_WORKSPACE_AND_EVIDENCE_CONTRACT_2026-12-24.md) and [Operator's Manual](manual.md).

## Electrical model and network

Equipment owns device parameters, configuration, operational state and physical terminals. The Network owns canonical terminal relationships; topology is derived from those relationships and applicable equipment/switching state.

Two representations must remain distinct:

- **Simple Wire connectivity** is a persistent terminal-to-terminal network relationship with explicit identity and endpoints.
- **Phase-domain conductor graph** is a physical/study representation for explicit phase, neutral and earth paths and supported conductor impedance/fault calculations.

Neither screen proximity nor SLD route geometry creates electrical connectivity. Unsupported or incomplete physical paths fail closed; metadata is not evidence of a conductive return path.

## Protection measurement and operation

The canonical measurement path is primary network → CT/PT/CVT primary terminals → physical secondary circuit/terminals → MeasurementChannel → RelayInput → Protection function element. A function evaluation produces a ProtectionDecision; Application authorization and command handling remain separate from the decision. Core state observation and physical acknowledgement are distinct evidence.

Primary association, secondary wiring, channel identity, unit basis, quality, freshness and provenance remain explicit. A physical relay may host multiple independent protection functions.

## Engineering units and legacy evidence

- **CT:** A/A (primary current / secondary current).
- **PT/CVT:** V/V (primary voltage / secondary voltage).
- Display conversion is explicit between canonical storage units and selected display units. Stored values are never silently reinterpreted.
- Schema-v1 evidence with an unestablished unit basis remains **legacy-unqualified**. It must not be treated as validated measurement evidence for protection, control or studies until recommissioned with confirmed ratings and unit basis.

## Studies, results and provenance

Study-specific numerical models are derived from canonical Core/network state and explicit study configuration. Solvers do not become a second equipment or topology authority. Immutable results should retain project identity, activation generation, study/execution identity and source-revision provenance. Historical results must not be presented as live SLD state.

Unsupported source, conductor, grounding or switching cases must be identified as unsupported rather than silently approximated. A result's existence does not by itself establish engineering-evidence eligibility.

## Project persistence

The canonical project package is .gridforge. The manifest carries package/schema/version metadata and project.json contains canonical project state and supported persisted sections. Runtime Qt widgets, QGraphicsItems, canvas scenes, selections and tool instances are not engineering truth and are not persisted as such.

Study-result archives are separate from the project package. Their record identity, project scope, activation/source provenance, integrity and evidence eligibility remain independently inspectable.

## Plugin architecture

Plugins extend GridForge through public contracts for domain algorithms, equipment/model capabilities, study handlers, integrations, tools, editors, panels, renderers and reports. They reuse existing Core/Application owners. A plugin must not create a parallel command manager, transaction manager, study scheduler, event bus, result authority, topology or UI lifecycle manager.

CPU is the portable baseline where supported. GPU/NPU acceleration is advertised only for implemented computation paths with explicit capability detection and fallback/unsupported reporting.

## Repository map

- core/ — headless engineering model, network, domain and solvers
- core/application/ — commands, services, transactions and orchestration
- ui/ — workspaces, editors, controllers, tools and projections
- plugins/ — domain and integration extensions
- docs/architecture/ — architecture contracts and dated amendments
- audit/ — audit evidence and reconciliation registers
- manual.md — Operator's Manual
- Modification_Register.txt — implementation/change history
- contract.md — SLD and network working contract

## Key documentation

| Document | Purpose |
|---|---|
| [Operator's Manual](manual.md) | User workflows, menus, panels, controls, troubleshooting and verification caveats |
| [Reports workspace and evidence contract](docs/architecture/REPORTS_WORKSPACE_AND_EVIDENCE_CONTRACT_2026-12-24.md) | Reports pages, provenance, eligibility, archive integrity, comparison/export boundaries and remaining work |
| [Current V2 architecture and implementation boundary](docs/architecture/GRIDFORGE_V2_ARCHITECTURE_2026-11-02.md) | Frozen Core/Application/UI ownership; read with later amendments |
| [Protection and phase-domain architecture amendment](docs/architecture/PROTECTION_PHASE_DOMAIN_ARCHITECTURE_AMENDMENT_2026-11-02.md) | Protection measurement, conductor graph and bounded implementation coverage |
| [Simple Wire connectivity schema](docs/architecture/simple_wire_connectivity_schema.md) | Persistent terminal-to-terminal relationship contract |
| [Engineering workspace architecture](docs/UI_ARCHITECTURE_BLENDER_STYLE.md) | Workspace/editor/region composition and UI ownership |
| [Protection Study and system architecture](docs/architecture/PROTECTION_STUDY_AND_SYSTEM_ARCHITECTURE.md) | Protection domain and study contracts |
| [SLD and network contract](contract.md) | Historical working baseline; read with current architecture and later amendments |

## Workbench and contribution status

- **#1696** is the canonical engineering-workbench integration branch and architectural target. Work-agent changes are contributed for review; canonical main is not the implementation branch.
- **PR #1956** integrated the unified live/archive Reports Execution Catalog into #1696.
- **PR #1945** is a superseded catalog attempt and must not be merged wholesale.
- **PR #1964** remains open for Application-owned Control, Protection and SLD report-document generation.
- **REP-02** Studies report generation and complete cross-discipline report packages remain open.

## Evidence and verification policy

Implementation status, static source inspection, authored regression coverage, executed tests, interactive GUI acceptance, numerical validation and commissioning are separate evidence levels. Never claim a verification step ran unless it did. Unsupported engineering semantics fail closed. Reports and exports preserve source identity and limitations rather than converting incomplete evidence into a validated engineering conclusion.

---

<p align="center"><b>One authoritative engineering truth. One controlled Application boundary. Multiple coordinated engineering workspaces and traceable results.</b></p>
