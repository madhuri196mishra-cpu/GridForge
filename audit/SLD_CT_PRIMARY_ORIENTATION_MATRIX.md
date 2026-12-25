# SLD-14/15 — CT primary orientation matrix

Date: 2026-12-25  
Baseline: canonical PR #1696, head `c0c4db7434ae1675209176b70687eb05d4752390`  
Implementation branch: `work/sld-ct-compensation-matrix-1696-head-c0c4db-20261225`

## Contract

The selected Simple Wire endpoint order is authoritative: endpoint A maps to the inserted CT's input-side primary terminal and endpoint B maps to its output-side primary terminal. When either endpoint is an existing CT primary terminal, the inserted CT must present the opposite primary role at that endpoint.

| Existing CT terminal at selected endpoint | Endpoint position | Inserted CT terminal at that position | Effective mapping (A, B) |
|---|---|---|---|
| P1 | A | P2 | (P2, P1) |
| P2 | A | P1 | (P1, P2) |
| P1 | B | P2 | (P1, P2) |
| P2 | B | P1 | (P2, P1) |

## CT-to-CT lead

When both selected endpoints are existing CT primary terminals, both constraints must be satisfied:

| Existing terminal at A | Existing terminal at B | Inserted terminal at A | Inserted terminal at B | Disposition |
|---|---|---|---|---|
| P1 | P2 | P2 | P1 | Accept |
| P2 | P1 | P1 | P2 | Accept |
| P1 | P1 | P2 | P2 | Reject: one inserted CT cannot use P2 at both ends |
| P2 | P2 | P1 | P1 | Reject: one inserted CT cannot use P1 at both ends |

The rejection is explicit (`INSERTION_CT_PRIMARY_ORIENTATION_CONFLICT`) and occurs during preflight, before any Core child command mutates the Network.

## Implementation

- `ElectricalInsertionService._resolve_ct_insertion_terminal_mapping` resolves the effective mapping from the ordered endpoint references and the exact registered CT terminal objects.
- The effective P1/P2 roles are used to rebuild the new CT's canonical `EndpointReference` values before creation, terminal connection, disconnection, and replacement-wire commands.
- The resolved mapping flows through the existing Application result metadata to SLD projection. Existing transformed symbol anchors remain role-based, so route geometry follows the effective electrical terminal identities.
- Non-CT insertion mappings (for example breaker `from/to`) remain unchanged when no stacked CT endpoint is present.
- PT/CVT shunt boundaries and CT secondary terminals remain outside this series insertion contract.

## Source regression coverage

`tests/application/test_stacked_ct_series_insertion.py` now covers:
- All four existing-CT P1/P2 × selected endpoint A/B combinations.
- Both valid CT-to-CT endpoint polarity combinations.
- Both invalid equal-polarity CT-to-CT combinations.
- Preservation of non-CT terminal mappings when no stacked CT endpoint is present.

## Verification boundary

This is source implementation and authored regression coverage only. Per the standing instruction, no tests, imports, compilation, CI/workflows, startup, runtime, GUI, or numerical checks were run. Full Application/SLD interaction, undo/redo, persistence round-trip, and engineering acceptance remain pending. Do not mark SLD-14/15 fully accepted from this source-only update.

## Transaction compensation follow-through — 2026-12-25

- The SLD insertion inverse now attempts each independent cleanup operation even if an earlier cleanup raises a BaseException.
- Original exception objects are retained in a BaseExceptionGroup; this preserves process-level interruption semantics while allowing the CommandManager to mark the transaction/Application degraded.
- Source regression matrix injects compensation failures at replacement wire A, replacement wire B, inserted CT node removal, and original SLD connection restoration. It also injects a KeyboardInterrupt during replacement A cleanup to verify later independent inverses are still attempted.
- Assertions cover exact surviving objects for the selected failed inverse, successful completion of the other cleanup steps, dirty-state retention when compensation is incomplete, read-only/recovery-required state, empty undo history, and rejection of subsequent commands.
- Source-only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run. Application replacement/recovery UI and durable unsaved recovery-artifact policy remain open.