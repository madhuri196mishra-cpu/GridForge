# SLD-42 — Electrical Connection and Insertion Matrix

**Scope:** GridForge V2 Core/Application electrical topology and SLD insertion contract.  
**Status:** Source-reconciled matrix; authored regressions only. It is not a claim of interactive GUI, solver, or commissioning acceptance.

## 1. Canonical rules

1. Core owns terminal identity and electrical topology. Application owns connection/insertion commands and transaction orchestration. UI/SLD owns preview, snapping, route geometry and projection only.
2. Ordinary Simple Wire accepts Bus attachments and primary power terminals. It rejects CT/PT/CVT measurement-secondary terminals and RTD/thermocouple signal terminals.
3. Terminal-to-terminal Simple Wire connections require compatible electrical domains and distinct equipment owners. A terminal cannot be wired to another terminal on the same equipment.
4. A Bus is a shared topology vertex. Bus attachment identity is explicit (attachment-N); it is not a generic equipment terminal.
5. Series insertion is a topology replacement: original Simple Wire is replaced atomically by two connections through the inserted equipment's two primary terminals. Original route geometry is split at the transformed terminal anchors.
6. PT/CVT primary measurement is a shunt attachment with explicit conductor arrangement. It is not a series insertion.
7. Line/Cable are branch assets with FROM/TO terminals and canonical SLD branch symbol/lead presentations. They are not generic two-terminal instruments to be inserted using the switching-equipment insertion command.
8. Grounding is a separate phase-domain graph. Neutral, PE, screen, electrode, local earth and earth reference relationships must be explicit. No implicit earth, neutral, transformer winding or equipotential connection is inferred.

## 2. Endpoint-role matrix

| Equipment | Primary power terminals | Measurement secondary | Ordinary Simple Wire domain |
|---|---|---|---|
| Bus | Bus attachment attachment-N | N/A | Bus topology vertex |
| Breaker | from, to | N/A | Primary |
| Disconnector | from, to | N/A | Primary |
| Transformer | FROM, TO | Winding neutral is a separate explicit phase-domain grounding port, not a wire alias | Primary for external terminals |
| CT | P1, P2 | S1, S2 | Primary / prohibited secondary |
| PT | primary_a, primary_b | secondary_a, secondary_b | Primary / prohibited secondary |
| CVT | H1, H2 | X1, X2 | Primary / prohibited secondary |
| Line | FROM, TO | N/A | Primary branch terminals |
| Cable | FROM, TO | N/A | Primary branch terminals |

## 3. Pairwise connection matrix

| From | To | Admissibility / required operation | Important constraints |
|---|---|---|---|
| Bus | Bus | Direct Bus-attachment Simple Wire is supported by the Core endpoint boundary | Distinct canonical attachment identities; route and topology remain Core/Application-owned |
| Bus | Breaker | Bus attachment to either breaker primary terminal | Both selected Bus attachments must expose the same explicit physical conductor-role inventory (A/B/C/N); no ABC roles are inferred from a plain Bus or Simple Wire. Breaker state controls conduction |
| Breaker | Breaker | Primary terminal to primary terminal | Different equipment identities; no same-equipment terminal loop |
| Bus | Disconnector | Bus attachment to from or to | Both selected Bus attachments must expose the same explicit physical conductor-role inventory (A/B/C/N); no roles are inferred. Disconnector is series switching equipment |
| Disconnector | Breaker / Disconnector | Primary-to-primary | Each switching device retains its own state and terminals |
| Bus | Transformer | Bus attachment to FROM or TO | HV/LV winding coupling is explicit transformer multiport behavior, never galvanic continuity |
| Transformer | Breaker / Disconnector / Line / Cable | Primary-to-primary external connection | Transformer winding identity and phase-domain multiport remain separate from external Simple Wire |
| Bus / primary path | CT | CT primary series insertion (P1, P2) | Split original Simple Wire; both replacement connections and CT creation are one transaction |
| CT | Primary path equipment | Primary-to-primary | CT secondary S1/S2 is not an ordinary power wire |
| Bus / primary path | PT | Explicit shunt-primary attachment (primary_a, primary_b) | Arrangement must identify phase-to-phase, phase-to-neutral or phase-to-earth; primary conductor roles explicit |
| Bus / primary path | CVT | Explicit shunt-primary attachment (H1, H2) | Same explicit arrangement and conductor-role requirements as PT |
| PT / CVT secondary | Ordinary Simple Wire / Bus | Prohibited | Secondary circuit must use the dedicated Measurement/Signal contract |
| CT secondary | Ordinary Simple Wire / Bus | Prohibited | Secondary circuit and MeasurementChannel binding are separate from primary power topology |
| Bus | Line | Branch creation with explicit FROM/TO endpoint assignment | A connected Line creates Core branch plus canonical SLD symbol and two leads |
| Bus | Cable | Branch creation with explicit FROM/TO endpoint assignment | Same branch identity and persistence requirements as Line |
| Line | Breaker / Disconnector / Transformer / Line / Cable | Primary terminal-to-primary terminal | Each branch terminal is explicit; no automatic endpoint inference |
| Cable | Breaker / Disconnector / Transformer / Line / Cable | Primary terminal-to-primary terminal | Each branch terminal is explicit; no automatic endpoint inference |
| Equipment neutral terminal | Local EARTH_NODE | Explicit GROUND_ELECTRODE phase-domain connection | Transformer-owned electrode provenance and declared impedance; never Simple Wire |
| Local EARTH_NODE | EARTH_NODE / EARTH_REFERENCE | Explicit EARTH_RETURN connection | Ordered, provenance-owned path and declared impedance; earth reference is explicit |
| PE / equipment enclosure / screen | Bonding node | Explicit BOND, EQUIPMENT_BOND or SCREEN_BOND as applicable | Physical conductor role and connection kind must match; no implicit bond |
| Transformer HV neutral | Transformer LV neutral | Prohibited as galvanic continuity | Separate winding-specific neutral/electrode/local-earth identities; magnetic coupling remains multiport |
| CT/PT/CVT secondary | Primary power Bus/terminal | Prohibited | Measurement-domain isolation is mandatory |

## 4. Insertion and branch lifecycle matrix

| Equipment | Operation | Current source contract | Required topology outcome |
|---|---|---|---|
| Breaker | Series insertion | SERIES, from → to | Original wire replaced by two primary connections |
| Disconnector | Series insertion | SERIES, from → to | Original wire replaced by two primary connections |
| Transformer | Series insertion | SERIES, FROM → TO | External path split; winding coupling remains a separate transformer model |
| CT | Primary series insertion | SERIES_PRIMARY, P1 → P2 | Two replacement primary connections; secondary remains outside Simple Wire |
| PT | Primary shunt attachment | SHUNT_PRIMARY, primary_a / primary_b | Two explicit primary conductor references; no original path split |
| CVT | Primary shunt attachment | SHUNT_PRIMARY, H1 / H2 | Two explicit primary conductor references; no original path split |
| Line | Branch asset creation | FROM / TO branch endpoints | Core Line + SLD branch symbol + FROM/TO leads; symbol-only placement has no invented endpoints |
| Cable | Branch asset creation | FROM / TO branch endpoints | Core Cable + SLD branch symbol + FROM/TO leads; symbol-only placement has no invented endpoints |

## 5. Fail-closed rules

- Reject primary-to-secondary and primary-to-signal domain mixing.
- Reject secondary-to-Bus and secondary-to-secondary ordinary Simple Wire paths.
- Reject same-equipment terminal-to-terminal Simple Wire.
- Reject missing, duplicate, foreign or ambiguous terminal identities.
- Reject missing PT/CVT arrangement or conductor roles; never guess phase, neutral or earth.
- Breaker/Disconnector insertion requires identical explicit physical conductor roles at both selected endpoints. Bus attachment identities alone do not imply A/B/C/N construction.
- Reject insertion if selected Core connection, SLD presentation, routing mode, endpoint identity or route snapshot is stale.
- Reject insertion if replacement connection identities collide or terminal anchors are absent, coincident or non-finite.
- Roll back Core and SLD mutations together if any insertion step fails.
- Reject inferred neutral, PE, screen, electrode, earth-return or transformer winding paths. Grounding must use the phase-domain connection kinds and explicit provenance.

## 6. Source reconciliation and remaining acceptance

Source contracts inspected for this matrix:
- core/model/endpoint_reference.py
- core/network/electrical_boundary.py — immutable `EndpointCompatibility.connection_matrix()` read-only projection of the validator's terminal-domain, Simple Wire and grounding policy
- core/network/connectivity.py
- core/network/phase_domain_conductor_network.py
- core/application/services/insertion_contract.py
- core/application/services/electrical_insertion_service.py
- core/application/services/electrical_connection_service.py
- core/application/application.py
- core/application/services/sld_service.py

Regression source added in `tests/application/test_electrical_insertion_contract.py` for primary/secondary terminal-role classification and measurement-secondary rejection.

Application lifecycle regression source now exercises the five requested Bus journeys:
- Bus–Breaker–Bus, Bus–Disconnector–Bus and Bus–Transformer–Bus through `InsertEquipmentIntoConnectionCommand`, asserting Core Simple Wire replacement, inserted terminal ownership, SLD companion replacement, and undo/redo restoration.
- Bus–Line–Bus and Bus–Cable–Bus through `ReplaceCommittedSimpleWireCommand`, asserting canonical branch identity, Core branch endpoints, SLD branch symbol plus FROM/TO leads, branch-presentation audit, and undo/redo restoration.
- `tests/core/application/test_sld_insertion_route_geometry.py` now covers first, middle and last segments of a three-segment route, verifies exact segment selection and preserves the untouched route prefix/suffix when the route is split at inserted terminal anchors.

**Still not accepted:** these are authored Application/Core/SLD source regressions, not executed acceptance. Additional permutations include reverse endpoint orientation, multiple inserted devices on one feeder, CT insertion at all route positions, all PT/CVT phase-neutral-earth shunt arrangements, CT/PT/CVT secondary wiring and MeasurementChannel binding, grounding/bonding variants, save/reopen and interactive GUI acceptance. The switching-insertion journey fixtures explicitly register A/B/C conductor nodes for both Bus attachment slots; this is required physical construction, not an inferred default. The matrix records coverage without claiming tests or engineering commissioning are complete.

**Verification boundary:** source inspection and fetch-back only. Tests, imports, CI, Qt runtime, GUI acceptance and numerical studies have not been run.


### SLD-42 follow-up — pairwise Bus topology journeys and route-segment insertion (2026-12-18)
- Added Application lifecycle regression source for Bus–Breaker–Bus, Bus–Disconnector–Bus and Bus–Transformer–Bus using the canonical `InsertEquipmentIntoConnectionCommand`. The source asserts original Simple Wire removal, two replacement Core connections, inserted equipment terminal ownership to the original Bus endpoints, SLD companion replacement and undo/redo restoration.
- Added Bus–Line–Bus and Bus–Cable–Bus source journeys using `ReplaceCommittedSimpleWireCommand`. They assert Core branch identity/endpoints, persistent SLD branch symbol and FROM/TO leads, committed branch-presentation audit, and undo/redo restoration.
- Added first/middle/last selected-segment route geometry coverage and assertions that route splitting preserves the untouched prefix and suffix.
- No tests, imports, CI, runtime, GUI or numerical checks executed. These are source regressions, not accepted runtime journeys.
