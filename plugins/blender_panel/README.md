# Blender Panel Design Interchange

This is an optional, downstream Blender interchange boundary. GridForge remains
the authority for project identity, panel identity, canonical electrical
equipment identity, engineering revision and any future approved mounting and
physical-layout data. Blender is a 3D design/visualization consumer; editing a
Blender scene does not write engineering changes back into GridForge.

## Schema v1

`PanelDesignSnapshot` is a detached, revision-bound input intended to be
provided by a future Application read-model adapter. It requires:

- exact GridForge project and panel identities, source revision and coordinate
  frame identity;
- explicit enclosure dimensions in millimetres;
- exactly one explicit panel-enclosure placement and explicit component
  placements, each retaining the canonical source identity;
- reviewed GLB geometry assets with SHA-256, asset source kind, source identity,
  source revision and a non-empty review reference;
- explicit location, rotation, dimensions and optional mounting-interface
  identity for every placement.

The exporter copies only declared GLB files after hash verification and writes
a deterministic JSON manifest plus a Blender-side importer. The importer
rechecks asset hashes, creates a panel collection and retains GridForge
provenance as Blender custom properties. Layout coordinates are converted from
millimetres to Blender's metre-based internal coordinates. GLB geometry itself
must be authored in metres.

## Deliberate exclusions

- No conversion of SLD/DWG 2D symbols into 3D solids.
- No inferred dimensions, mounting holes, clearances, doors, gland plates,
  internal partitions, cable routes or thermal/ventilation properties.
- No direct Core or project-file mutation and no Blender-to-GridForge writeback.
- No new panel/equipment identity store and no duplicate electrical topology.
- No certification or standards-compliance claim from a visual model.

The repository baseline has no established canonical Panel Design Application
read model or approved 3D equipment-asset catalogue. Therefore this tranche
provides the strict interchange contract only; host composition and a governed
source of panel/equipment placement and asset approvals remain follow-up work.

## Running in Blender

From a Blender Python console or background process, run:

```sh
blender --background --python import_gridforge_panel.py -- gridforge_panel_exchange.json
```

This importer is source-provided and has not been executed in Blender.
