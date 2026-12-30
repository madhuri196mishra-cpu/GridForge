# A3.38 — Transformer 87T evidence persistence and transactional lifecycle integration

Date: 2026-12-30
Canonical reconciliation base: `adcd4dbc5e1512d24a54552eda7df594eb4b2a6b` on `balance/engineering-workbench-continuation-2026-12-25`.

## Persistence authority

The existing `DifferentialProtectionSchemeConfiguration.metadata` is already included in scheme `to_dict/from_dict` and in the project configuration aggregate's snapshot payload. A3.38 stores one schema-v1 envelope under `transformer_differential_adapter_evidence` in that metadata. It does not create a second store or modify the project package format.

## Canonical contract fingerprint

The new persistence module serializes every typed compensation and supervision field to explicit JSON-compatible primitives. It uses sorted-key, compact, UTF-8 JSON with non-finite values rejected, then SHA-256. Enum values and winding/supervision order are explicit. It does not use `repr()` or runtime object identity. Readiness projection compares the stored lifecycle fingerprint with the fingerprint recomputed from the deserialized typed contract.

## Application transaction integration

`ProtectionConfigurationService.record_transformer_differential_adapter_evidence()` validates exact scheme/transformer identity, requires the contract's scheme revision to equal the next aggregate revision, persists the contract and ACTIVE lifecycle together in one scheme replacement, and records the exact previous scheme as the transaction inverse. If the transaction journal refuses the inverse, the service restores the prior scheme immediately.

`invalidate_transformer_differential_adapter_evidence()` records explicit invalidation through the same transaction and undo path.

The existing generic `update_differential_scheme()` route preserves the prior evidence envelope and invalidates its lifecycle on a scheme edit, preventing stale ACTIVE evidence from surviving a generic configuration change.

## Revision and safety boundary

The aggregate's monotonic project revision is used as the scheme revision captured at the evidence-recording replacement. Generic subsequent scheme edits invalidate the lifecycle. Unrelated project configuration changes do not independently invalidate this record.

This is persistence and evidence lifecycle only. It does not validate the live transformer's incarnation against a physical Core instance, perform commissioning, compute transformer compensation, evaluate differential current, enable ANSI 87T, authorize trips, or operate breakers. The fail-closed transformer differential evaluation boundary remains unchanged. A future readiness integration must supply authoritative live transformer-incarnation evidence before it can report EVIDENCE_COMPLETE.

## Verification

Source fetch-back and Git compare only. No tests, imports, compilation, CI, runtime, GUI, persistence round-trip, numerical checks or protection execution were performed.
