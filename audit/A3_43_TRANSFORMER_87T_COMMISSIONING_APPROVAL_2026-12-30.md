# A3.43 — Transformer 87T commissioning approval evidence

Date: 2026-12-30

## Scope

Adds a transformer-differential-specific immutable commissioning snapshot and provider-authorized approval/revocation event. This is separate from A3.40/A3.41 adapter evidence lifecycle, persistence and scheme-identity readiness, and A3.42's exact live CT evidence snapshot.

The snapshot binds project activation, scheme, transformer identity and equipment incarnation, transformer revision, topology revision, explicit HV/LV winding identities, measurement-binding identities, CT commissioning-record identities, the A3.42 CT evidence snapshot fingerprint, and compensation/supervision contract fingerprints.

The event accepts only an organisationally issued `CommissioningAuthorization` matching the exact project, activation generation, `transformer_87t` scope, scheme, evidence revision and snapshot fingerprint. The existing organisational authorization provider remains the sole identity/policy authority.

## Safety boundaries

- CT commissioning IDs and the A3.42 CT evidence snapshot fingerprint are explicit references; no CT ratio, polarity, wiring or terminal association is inferred here.
- Integral and separately installed instruments remain distinguishable in their authoritative equipment/instrument records; this contract does not classify installation ownership.
- No independent process sensors are introduced.
- The status projection reports only commissioning approval evidence status (`MISSING`, `REVOKED`, `STALE`, `APPROVED`). It is not adapter evidence readiness or protection operational readiness and cannot enable 87T.
- Differential compensation, supervision, topology validation, live binding validation and relay execution remain owned by their authoritative services.
- Historical approval/revocation records are immutable; changes to the snapshot fingerprint make an approval stale.

## Integration boundary

The contract reuses the existing organisational authorization provider and exposes strict canonical `to_dict/from_dict` methods. Persistence into the Protection project aggregate and transactional Application commands remain pending; this contribution does not create a second adapter lifecycle or readiness authority.

## Verification

GitHub source fetch-back only. No tests, imports, compilation, CI, workflows, startup, runtime, GUI or numerical checks were run.
