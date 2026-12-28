# SLD-14/15 — CT primary orientation and rollback-compensation matrix

Date: 2026-12-25
Baseline: canonical #1696 branch; PR #2009 was based on 8c110f456996ac2c4996071c4a8648bdd7a3a1c0.

## CT orientation contract

The selected Simple Wire endpoint order is authoritative: endpoint A maps to the inserted CT input-side primary terminal and endpoint B maps to its output-side primary terminal. At an existing CT primary terminal, the inserted CT must present the opposite primary role.

| Existing CT terminal | Selected endpoint | Inserted CT terminal | Effective mapping (A, B) |
|---|---|---|---|
| P1 | A | P2 | (P2, P1) |
| P2 | A | P1 | (P1, P2) |
| P1 | B | P2 | (P1, P2) |
| P2 | B | P1 | (P2, P1) |

For a lead bounded by two CTs, complementary P1/P2 and P2/P1 pairs are accepted. Equal-polarity P1/P1 and P2/P2 pairs are rejected during preflight with INSERTION_CT_PRIMARY_ORIENTATION_CONFLICT, before Core child commands mutate Network. Non-CT mappings remain unchanged. PT/CVT shunt boundaries and CT secondary terminals remain outside this series-insertion contract.

## Rollback-compensation contract

The SLD insertion inverse attempts both replacement-wire removals, inserted-node restoration/removal, and original-connection restoration independently. A failure in one inverse does not skip the others. Original exception objects are retained in BaseExceptionGroup; CommandManager marks the transaction boundary degraded, while process-level interruptions retain interruption semantics.

## Verification boundary

Implementation and register reconciliation only. Regression cases were authored in contributor PR #2009 but are not integrated or executed under the current tests-later/source-only restriction. No tests, imports, compilation, CI/workflows, startup, runtime, GUI or numerical checks were run. Full engineer journey, recovery UI, durable unsaved recovery-artifact policy, undo/redo and save/reopen acceptance remain open. Do not mark SLD-14/15 functionally accepted.
