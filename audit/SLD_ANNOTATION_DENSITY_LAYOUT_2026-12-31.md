# WB-37 — Dense SLD annotation layout and viewport clearance

## Baseline and scope
- Implemented on a dedicated Madhuri fork branch created from the freshly fetched canonical PR #2022 head `e7e4917c646f96153518207f1b28be268b9e3102`.
- This is a renderer-only layout correction. It does not alter Core engineering state, Application read models, authored annotation coordinates, terminal identities, topology, or persistence.
- Existing annotation priority/density filtering, viewport subscription, zoom threshold, and terminal-block drag-to-commit contract are retained.

## Delivered
- Reflow now tries the authored location first, then a deterministic neighbourhood derived from the rendered label's own width and height.
- Candidate positions cover nearby vertical, horizontal and diagonal placements, followed by a bounded second ring for dense multi-channel labels.
- Each candidate is evaluated at the existing descending scale levels and checked against non-owner equipment, visible wires, already placed labels, and the current viewport.
- The renderer keeps deterministic priority/identity ordering, so repeated refreshes produce stable placement.
- Selectable terminal-block labels are not moved by the transient reflow algorithm; their existing drag-to-commit position remains authoritative.
- If no valid candidate exists, the label is hidden for that presentation pass and restored on the next reflow from its original authored/base position. No display offset is persisted.

## Verification boundary
- Source was fetched from the latest #2022 head before creating the implementation branch.
- Implementation and register changes are source-level only. No tests, imports, compilation, lint/type checks, CI/workflows, startup, runtime, GUI, numerical, accessibility or engineering acceptance checks were run.
- GUI acceptance remains required for dense multi-channel equipment, long labels, terminal-block dragging, narrow viewports, high-DPI rendering and zoom transitions.
