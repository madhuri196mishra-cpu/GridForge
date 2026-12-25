# SLD-16 — PT/CVT Earth-Domain Endpoint Contract Audit

**Date:** 2026-12-25  
**Repository baseline:** `SubhenduMishra29/GridForge` PR #2022  
**Baseline branch:** `balance/engineering-workbench-continuation-2026-12-25`  
**Baseline head:** `fc0d9536c123018fe2bf64e1c93e280bee4ceaa1`  
**Status:** BLOCKED — architecture contract required; phase-to-earth remains fail-closed.

## Scope

SLD-16 requires PT/CVT primary arrangements to support explicit phase-to-phase, phase-to-neutral and phase-to-earth attachment, while keeping primary and secondary conductor arrangements explicit. No neutral, protective-earth, electrode, grounding impedance, earth-return path or galvanic relationship may be inferred.

This audit distinguishes the existing earth graph primitives from the missing equipment endpoint identity. It does not implement or authorize grounding behavior.

## Source findings

1. **Canonical endpoint identity is not an earth endpoint.** `core/model/endpoint_reference.py` defines only `BUS` and `TERMINAL`. A Bus reference requires a canonical Bus attachment ID; a Terminal reference requires a registered equipment type and a role declared by `Terminal.ROLE_CONTRACT_BY_TYPE`.
2. **Topology endpoint identity has no earth discriminator.** `core/network/topology_endpoint_reference.py` supports `BUS`, `TERMINAL` and `JUNCTION`. Its persistence mapping and resolver contract do not represent a local electrode or earth-domain attachment.
3. **Terminal ownership is equipment-terminal based.** `core/model/terminal.py` stores an endpoint on the equipment-owned Terminal and checks Network membership tokens when attached. An `EARTH_REFERENCE` graph node is not a registered Core endpoint object and cannot be substituted for a Terminal endpoint.
4. **The phase-domain graph already has explicit earth primitives.** `core/network/phase_domain_conductor_network.py` defines `EARTH_NODE`, `EARTH_REFERENCE`, `GROUND_ELECTRODE`, `EARTH_RETURN`, `BOND`, `EQUIPMENT_BOND` and related typed connections. Earth nodes deliberately cannot claim equipment-terminal or Bus identity. Ground-electrode validation restricts permanent grounding to declared non-phase roles; it does not turn a phase conductor into an earth endpoint.
5. **PT/CVT equipment models remain four-terminal instruments.** PT exposes `primary_a`, `primary_b`, `secondary_a`, `secondary_b`; CVT exposes `H1`, `H2`, `X1`, `X2`. Neither model declares a dedicated earth terminal or local grounding/electrode contract.
6. **Application insertion is intentionally fail-closed.** `ElectricalInsertionService.attach_voltage_instrument_shunt()` requires two distinct canonical `EndpointReference` values. Phase-to-phase and phase-to-neutral are checked against explicit conductor roles. Phase-to-earth raises a validation error requiring a dedicated earth-domain equipment endpoint contract.
7. **The phase-domain projection preserves shunt semantics, but only for conductor endpoints.** PT/CVT primary terminals are resolved independently against their own attachment components and materialized as independent shunt terminal nodes. The two primary sides are not joined by a galvanic continuity edge. There is no typed earth endpoint in that attachment-component resolver.
8. **Secondary circuits are a separate domain.** PT/CVT secondary wiring belongs to the dedicated InstrumentWiring domain; it must not be conflated with the primary phase-domain earth reference.

## Conclusion

SLD-16 is **BLOCKED**, not implemented. Existing earth graph nodes and typed earth connections are necessary primitives, but they do not provide an equipment-owned endpoint identity that an Application insertion command can select, validate, attach, persist and project.

The current fail-closed phase-to-earth guard is correct and must remain. Do not:
- use `EARTH_REFERENCE` as an equipment Terminal;
- map earth to a Bus, neutral conductor, Junction or generic `OTHER` conductor;
- create an ordinary Simple Wire from a phase terminal to an earth node;
- infer zero impedance, neutral bonding, electrode resistance, earth-return impedance or a global equipotential connection;
- assume a PT/CVT secondary earth arrangement from primary-side configuration.

## Contract prerequisites before enabling phase-to-earth

A dedicated design decision and implementation must define, at minimum:

1. **Identity and ownership:** immutable typed identity for a local earth-domain endpoint (for example, a declared electrode/grounding-system endpoint), including Network/project ownership and lifecycle. It must not masquerade as a Bus or equipment Terminal.
2. **Topology discrimination and resolution:** an explicit topology endpoint kind and exact resolver path for that earth endpoint, with deterministic identity and rejection of stale, foreign, missing or ambiguous references.
3. **Typed physical relationship:** explicit connection semantics separating phase-to-earth measurement association from physical grounding/electrode connection and earth-return paths. Each physical connection must carry declared impedance and provenance; no implicit zero-ohm edge.
4. **Instrument contract:** explicit PT/CVT primary arrangement and terminal-to-conductor mapping, including the distinct phase terminal and earth-side endpoint. Preserve the PT/CVT shunt measurement model; do not accidentally create galvanic continuity between primary sides.
5. **Persistence and read models:** schema-versioned serialization/deserialization, validation, migration behavior, project-scoped read models and diagnostics for the earth endpoint and typed connection.
6. **Application transaction/lifecycle:** immutable command payload, exact endpoint validation, atomic creation/rollback, deletion dependencies, undo/redo, project switching and save/reopen semantics.
7. **UI authoring:** explicit engineer selection of the earth-domain endpoint and declared grounding arrangement; never auto-select a global earth reference or infer it from a symbol, role label or drawing geometry.
8. **Secondary-side independence:** a separate explicit secondary circuit/earthing contract where required; primary-side choices must not silently configure secondary grounding.

## Scope boundary with SLD-18

SLD-16 establishes the PT/CVT phase-to-earth endpoint and attachment contract. SLD-18 separately covers the broader grounding/bonding variants and earth/neutral return topology, including declared terminals and impedances. The SLD-16 implementation must consume only already-declared SLD-18-compatible physical connections; it must not invent the grounding-system model.

## Next engineering action

Design and approve the Core identity/ownership and topology-discriminator contract first. Then implement the Network resolver/projection and persistence, followed by the Application command/transaction and explicit UI selection. Keep phase-to-earth unavailable until those layers agree on one canonical contract. Reconcile the result against PR #2022 before touching solver or protection behavior.

## Verification boundary

Source and register fetch-back only. No tests, imports, compilation, lint, CI/workflows, startup, runtime, GUI or numerical checks were run. No grounding behavior or engineer acceptance is claimed.
