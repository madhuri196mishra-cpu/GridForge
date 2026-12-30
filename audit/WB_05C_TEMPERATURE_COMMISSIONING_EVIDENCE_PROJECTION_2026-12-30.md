# WB-05C — Temperature commissioning evidence projection

**Date:** 2026-12-30  
**Baseline:** Canonical PR #2022 continuation branch, re-fetched at `cb5f951a2ab46f8d72c37145ad7ea82cf18047ec` immediately before this implementation batch.  
**Implementation branch:** `workbench/wb05c-commissioning-inspector-20261230`  
**Boundary:** Read-only Application evidence projection and presentation. No commissioning lifecycle mutation or approval is introduced.

## Existing ownership

- `TemperatureInstrumentInventory` remains the canonical owner of temperature instrument and commissioning records.
- `Application.read_temperature_instrument_details()` is the existing project/activation-fenced read entry point.
- `TemperatureInstrumentReadModel` is the immutable UI-neutral read contract.
- `InstrumentationWorkspace` is a read-only presentation over Application projections.
- Trusted identity and policy decisions remain behind the injected organisational commissioning provider.

## Implementation

- Added `commissioning_history` to `TemperatureInstrumentReadModel`, recursively freezing each detached history mapping.
- Projected each instrument's exact persisted commissioning records: stable record and channel identity, APPROVED/REVOKED action, history/evidence revisions, evidence fingerprint and snapshot, policy and actor references, timestamp, prepared/verified/approved identities, and revocation reason.
- Displayed the latest action/revision and record count in the existing Instrumentation equipment table. Full record evidence is available through its existing read-only tooltip.
- Kept commissioning history separate from physical route health, calibration, acquisition status, and MeasurementChannel qualification.

## Fail-closed boundary

This work does not claim a record is current merely because it exists. It does not authenticate an actor, issue authorization, append or revoke records, mutate Core or the inventory, invalidate stale approvals, or change Control qualification. The A3.27 trusted provider-backed append-only lifecycle and evidence-fingerprint comparison remain separate open work; A3.26 integration is not claimed.

## Source review

- Fetched the canonical #2022 branch immediately before the batch and based the dedicated Madhuri branch on its exact head.
- Fetched the changed read-model, projection, workspace and register files back from the implementation branch.
- No tests, imports, compilation, lint, CI/workflows, startup, runtime, GUI, accessibility, save/reopen or numerical checks were run.
- Engineer acceptance remains pending.
