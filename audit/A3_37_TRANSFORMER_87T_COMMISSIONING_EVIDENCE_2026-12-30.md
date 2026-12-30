# A3.37 — Transformer 87T commissioning evidence lifecycle

Date: 2026-12-30

## Scope

Introduces a transformer-differential-specific immutable commissioning snapshot and approval/revocation event record. The snapshot binds project activation, scheme, transformer identity/revision, topology revision, explicit HV/LV winding identities, measurement-binding identities, CT commissioning-record identities, and the compensation/supervision contract fingerprints.

The event record accepts only an organisationally issued `CommissioningAuthorization` matching the exact project, activation generation, `transformer_87t` scope, scheme, evidence revision and snapshot fingerprint. The existing organisational authorization provider remains the sole identity/policy authority.

## Safety boundaries

- CT commissioning IDs are explicit references; no CT ratio, polarity, wiring or terminal association is inferred here.
- Integral and separately installed instruments remain distinguishable in their authoritative equipment/instrument records; this contract does not classify installation ownership.
- No independent process sensors are introduced.
- The status projection reports only commissioning evidence status (`MISSING`, `REVOKED`, `STALE`, `APPROVED`). It is not protection operational readiness and cannot enable 87T.
- Differential compensation, supervision, topology validation, live binding validation and relay execution remain owned by their existing authoritative services.
- Historical approval/revocation records are immutable; changes to the snapshot fingerprint make an approval stale.

## Persistence and integration boundary

The snapshot and event expose strict canonical `to_dict/from_dict` methods for a later aggregate/persistence integration. This contribution does not modify project configuration storage or the Application command lifecycle because the latest #2022 head does not yet contain the dependent association and adapter-contract modules. Integration is therefore explicitly pending, not represented as complete.

## Verification

GitHub source fetch-back only. No tests, imports, compilation, CI, workflows, startup, runtime, GUI or numerical checks were run.
