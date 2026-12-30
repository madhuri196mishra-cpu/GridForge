# A3.44 — Transformer 87T commissioning approval persistence and transaction boundary

Date: 2026-12-30
Canonical base: refreshed #2022 head `d734f545382ae3acea9496006671b68a475c7746`, with A3.43 selectively reconciled onto that head.

## Implemented

- Extended the immutable 87T approval snapshot with a canonical SHA-256 fingerprint of the current differential scheme configuration. The fingerprint excludes only the approval-history envelope, so edits to protection element, protected object, binding membership, current directions, settings or other scheme-authored fields make prior approval stale.
- Removed the Core-to-Application import from the 87T approval value contract. The record remains a Core-owned immutable value; the Application service is the only path that obtains provider authorization.
- Added a strict schema-v1 approval-history envelope under the existing `DifferentialProtectionSchemeConfiguration.metadata`. It appends immutable APPROVED/REVOKED records and rejects malformed envelopes, duplicate record IDs and cross-project history.
- Added a transactional Application service for approval and revocation. It requires an active Application transaction, exact active project/activation, exact scheme/transformer identity, a current scheme fingerprint, and a trusted live-snapshot provider whose evidence fingerprint matches the submitted snapshot. Provider authorization is requested for the exact project, activation, `transformer_87t` scope, scheme, evidence revision and fingerprint.
- Stores provider reference, policy, authenticated principal, preparation/verification/approval identities, provider issue time, authorization ID and evidence fingerprint.
- Added persisted-authorization verification before projecting APPROVED/REVOKED. A provider without `verify_commissioning_authorization` returns UNQUALIFIED; project JSON alone is never accepted as proof of organizational authorization.
- Added immutable Application commands and command handlers for approve/revoke. The command-producing API submits only through `Application.execute()`.
- Generic scheme edits preserve the append-only approval history; the scheme fingerprint makes old approval stale. Deleting a scheme with approval history is blocked until an explicit archive path exists.

## Safety and integration boundaries

- This is commissioning approval evidence, not adapter evidence completeness, operational readiness, numerical validation or relay permission. No approval record enables ANSI 87T.
- The trusted live-snapshot provider is a required dependency. It must obtain exact transformer incarnation/revision, topology revision, HV/LV winding association, CT measurement bindings and commissioning records, and compensation/supervision fingerprints from their authoritative services. If unavailable, approval fails closed and the status is UNQUALIFIED.
- The current #2022 base does not yet contain the separately proposed A3.34–A3.42 association/adapter/CT snapshot modules. This contribution therefore defines the provider contract and fail-closed boundary without copying their stale branches wholesale.
- Command handler classes are supplied, but deployment/composition-root registration of the organisational provider and live-snapshot provider remains pending. No default or mock provider is installed.
- Existing project persistence already serializes scheme metadata through the Protection configuration aggregate; no second project store or package schema was introduced.

## Verification

GitHub fetch-back and compare only. No tests, imports, compilation, CI, workflows, startup, runtime, GUI, persistence round-trip or numerical checks were run.
