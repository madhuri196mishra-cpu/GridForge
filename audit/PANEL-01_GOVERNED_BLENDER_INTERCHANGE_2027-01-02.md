# PANEL-01 — Governed Blender panel-design interchange contract

Date: 2027-01-02

## Baseline

- Re-fetched authoritative PR #2022 head: `828afbf420db7fc5cb98484c64f4a484c0853e00`.
- Implementation branch `panel/blender-interchange-contract-20270102` was created from that exact SHA in the Madhuri fork.
- Target continuation: `balance/engineering-workbench-continuation-2026-12-25`.
- No root-main commit or merge. Existing DWG PRs #2275–#2279 were not rewritten or merged.

## Source audit and architecture disposition

- The active continuation contains the DWG DrawingPlan and detached SLD/Control export builders. These are 2D drawing data, not 3D equipment solids or physical mounting geometry.
- The existing Core physical-conductor construction describes installed conductor paths inside equipment; it is not a panel/enclosure spatial model.
- The current Panel Design / physical-engineering disposition says V2 requires a bounded 2D Panel Design aggregate and Application lifecycle, while full 3D parametric cubicles/spatial layout are V3. It explicitly rejects deriving physical routing or geometry from SLD coordinates.
- No canonical Panel Design Application read model, approved 3D equipment asset catalogue, or production panel/equipment placement source was found in the scoped source search.

## Implemented

Added optional package `plugins/blender_panel`:

- Immutable `PanelDesignSnapshot` detached interchange DTO, fenced by GridForge project, panel, source revision and coordinate-frame identity.
- Explicit panel-enclosure and equipment/accessory placements with millimetre positions, degree rotations, declared physical dimensions and optional mounting-interface identity.
- Reviewed GLB asset references with content SHA-256, source identity/revision, asset origin and required review reference. Schema v1 accepts GLB geometry in metres only.
- Fail-closed validation: unique identities, exactly one canonical panel enclosure placement, matching declared enclosure dimensions, safe asset paths, and complete placement-to-asset references.
- Deterministic JSON manifest writer that copies only explicitly referenced assets after SHA-256 verification.
- Blender-side Python importer that rechecks package-contained asset paths and hashes, imports one Blender object per GLB, applies explicit placement and declared dimensions, and preserves GridForge provenance as object custom properties.
- README documents the boundary and a Blender background invocation.

## Authority and non-goals

- GridForge remains authoritative for project/panel/equipment identities, electrical connectivity and source revision.
- Blender is a downstream geometry/layout and visualization consumer. The importer does not write back into Core or project persistence.
- No SLD/DWG symbol-to-solid conversion, inferred dimensions, inferred mounting holes, clearance certification, cable routing, thermal analysis or procurement quantities.
- This tranche does not claim a complete Panel Design workspace or live Application integration. A canonical Application read model/commands/persistence and an approved geometry library must exist before production host composition can provide snapshots.

## Verification

Source fetch-back only. No tests, imports, compilation, lint/type checks, CI/workflows, Blender execution, GUI, geometry validation, physical collision/clearance, project persistence, CAD interoperability or engineering acceptance checks were run. The importer is source-provided, not Blender-runtime verified.
