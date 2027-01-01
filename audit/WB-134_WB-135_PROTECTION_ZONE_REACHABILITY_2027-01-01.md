# WB-134/WB-135 — Protection Zone topology and physical reachability

Date: 2027-01-01

## Baseline and reconciliation

- Refreshed authoritative #2022 head: `7deff7e44e8fd0e8b66e94a14ec0c64084755bd2`.
- WB-133 TCC measurement/CT association gate is already integrated into this baseline by concurrent canonical continuation work. This contribution does not duplicate or overwrite it.
- Dedicated Madhuri fork branch: `protection/wb134-wb135-zone-reachability-2027-01-01`.
- No changes to root `main`.

## WB-134 — Commissioning integrity

- Require the recorded zone topology revision to equal the active Core Network topology revision.
- Require every member Protection function to declare an explicit supported breaker trip/open action.
- Require the zone trip-target set to equal the member functions' explicit action-target set.
- Require current-measurement boundary bindings, and revalidate their CT P1/P2 topology fingerprints and commissioning evidence through the existing canonical Protection validator.
- Require at least one current boundary binding for every member Protection function.

## WB-135 — Physical endpoint component association

- Resolve Bus protected objects through their registered Bus attachment vertices in the canonical ConnectivityResolver graph.
- Resolve terminal-owning equipment through exact equipment type, identity, terminal owner and terminal role.
- Require each CT binding's selected primary-side endpoint component to intersect the protected object's explicit endpoint component.
- Require every declared breaker trip target to have at least one explicit terminal component intersecting the protected object's component.
- Fail closed when the protected object has no explicit topology endpoint, measurement boundaries are disconnected, breaker terminals cannot be resolved, or topology resolution errors occur.
- No parallel graph, display-name matching or inferred electrical adjacency is introduced.

## Limits

The new checks establish explicit connected-component association, not directional feeder reachability, breaker interrupting duty, selective zone grading, or time-current coordination. Those require additional canonical protection-zone/directional and engineering acceptance contracts.

## Verification

Source fetch-back and static inspection only. No tests, imports, compilation, CI, startup, runtime, GUI, accessibility, numerical or engineering acceptance checks were run.
