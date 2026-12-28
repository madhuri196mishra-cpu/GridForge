# SH-11 — FBD Core Contract Foundation

Date: 2026-12-25
Status: PARTIAL — CORE CONTRACTS, PERSISTENCE AND AGGREGATE APPLICATION COMMAND ADDED; FINE-GRAINED EDITOR/RUNTIME INTEGRATION OPEN
Branch: `sh11/fbd-core-contracts`

## Scope implemented

- Added `core/control/fbd.py` with headless, immutable contracts for:
  - typed FBD variables and scope;
  - function-block instances, parameters and variable bindings;
  - typed directed signal connections;
  - independently ordered FBD pages;
  - project/program FBD documents and canonical variable registry.
- Added identity, finite-coordinate, uniqueness, same-page connection-reference and declared-variable-reference validation.
- Added dictionary serialization/deserialization methods to the FBD contracts.
- Exported the contracts through `core.control`.
- Added an optional FBD document to the existing project-owned `ControlConfiguration`, preserving existing positional constructor argument order and accepting legacy serialized configurations without an FBD payload.
- Included the FBD document in Control configuration serialization/deserialization and exposed it through the canonical `ControlProgramReadModel`.

## Architecture boundary

- FBD is a distinct authoring representation; it does not reuse Ladder rung membership.
- The contracts contain no Qt, graphics-scene, UI or plugin imports.
- Coordinates are persisted presentation metadata; execution semantics remain outside the FBD UI and must be reconciled with the canonical Control execution model.
- This change does not introduce a second execution engine.

## Still open

1. Add fine-grained Application commands and read-model projections for document/page/node/connection/variable changes, with clear conflict semantics.
2. Add function-block definition/port contracts and enforce source/target port direction and data-type compatibility against those definitions.
3. Add FBD editor and variables pane as UI projections of Application read models.
4. Define and implement FBD-to-runtime compilation/binding through the existing Control execution authority.
5. Complete archive/save/reopen compatibility and migration handling across project lifecycle and study provenance.
6. Perform tests and runtime/GUI acceptance only when explicitly authorized.

## Verification boundary

Source fetch-back and source inspection only. No tests, imports, compilation, CI, workflows, startup, runtime, GUI or numerical checks were run. This is not an FBD implementation closeout.
