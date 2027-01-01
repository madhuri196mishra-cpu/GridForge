# A3.27 — Persistent Temperature Instrument Commissioning Record

Date: 2026-12-30  
Status: PARTIAL SOURCE IMPLEMENTATION — POSITIVE APPROVAL WORKFLOW AND ACCEPTANCE OPEN  
Canonical baseline: PR #2022, branch `balance/engineering-workbench-continuation-2026-12-25`

## Approved organisational policy

- GridForge permits one authorised engineer to prepare, verify and approve the same commissioning record when the active organisation policy allows it.
- GridForge also supports multi-person role assignment when policy requires separation of duties.
- Prepared-by, verified-by and approved-by are separate recorded responsibilities. They may reference the same stable person identity.
- Role names and separation-of-duties requirements are policy data, not hard-coded job titles or universal two-person rules.
- A person identity recorded in the evidence is not, by itself, proof of authorisation. Approval must be authorised through a trusted organisation identity/policy provider before the record can qualify a channel.

## Persistent model and codec implemented

- Added immutable `TemperatureInstrumentCommissioningRecord` to the canonical temperature-instrument model.
- Record captures stable record/instrument/MeasurementChannel identities, APPROVED or REVOKED action, monotonic record revision, evidence revision, canonical evidence snapshot JSON, SHA-256 evidence fingerprint, policy identity, acting principal identity, timestamp, role identities and revocation reason.
- APPROVED records require prepared-by, verified-by and approved-by identities. The identities may be equal or different.
- REVOKED records require an explicit reason.
- Snapshot JSON must be an object; timestamps must carry an explicit UTC offset; fingerprints must match the exact snapshot bytes.
- Added optional `commissioning_records` to TemperatureInstrumentInventory and schema-1 serialization/deserialization. Existing schema-1 projects without this optional field continue to deserialize with an empty history.
- Exported the new record through `core.model`.

## Remaining implementation

1. Capture the canonical evidence snapshot from Application-owned state, not from caller-supplied claims.
2. Define the evidence fingerprint inputs: exact instrument and Core sensor incarnation; terminal/wiring route provenance; receiver/interface; calibration record and revision/validity; MeasurementChannel configuration identity; acquisition profile and adapter provenance; project and activation revision.
3. Add trusted principal authentication and organisation policy evaluation for each assigned role.
4. Add Application commands for approval, revocation and recommissioning. Commissioning history must not be silently overwritten or erased by generic inventory replacement or undo.
5. Connect current evidence fingerprint comparison to the A3.26 fail-closed Control qualification gate.
6. Publish semantic invalidation events and refresh the Instrumentation projection.
7. Add source regressions later when testing is authorised; save/reopen, undo/redo, project-switch and engineer acceptance remain pending.

## Additional lifecycle protection

- Generic `SetTemperatureInstrumentInventoryCommand` replacement now rejects any change to `commissioning_records`. Ordinary instrument/interface/calibration edits cannot rewrite or erase commissioning history through this generic command.
- Temperature inventory semantic events now recognize `commissioning_records` as a changed collection for the dedicated lifecycle path.
- This deliberately leaves approval/revocation/recommissioning unavailable until a dedicated Application command can authenticate the principal, evaluate organisational policy and append exactly one valid record. A persisted record or actor-name string alone is not treated as proof of authorization.

## Qualification boundary

The new record type and persistence codec do not yet make a temperature MeasurementChannel QUALIFIED. A3.26 remains fail-closed until a complete, current, explicitly approved record is created through the trusted Application workflow and its evidence fingerprint still matches current project state.

## A3.27 provider boundary — source implemented, workflow still open

- Added `core/application/commissioning_authorization.py` with a deployment-injected `OrganisationalCommissioningIdentityProvider` protocol.
- The provider authenticates the acting principal and evaluates current organisational policy, including prepared/verified/approved role assignment and separation-of-duties requirements. The same principal may fill all three roles only when the provider's policy authorizes it.
- Requests and provider-issued authorization records are bound to project ID, activation generation, commissioning scope, action, evidence revision and SHA-256 evidence fingerprint.
- `Application.authorize_commissioning()` rejects inactive/stale project requests and delegates to the trusted provider. Missing provider, provider exception, malformed response or mismatched evidence/project binding denies authorization.
- `create_application()` accepts `commissioning_identity_provider`; `recover_application()` accepts it explicitly for the replacement Application. If not supplied during recovery, the replacement remains fail-closed.
- This is the trusted provider contract and Application gate only. No dedicated append-only approval/revocation/recommissioning command has yet been implemented; no persisted record becomes qualified merely by existing in a project package. A3.26 remains fail-closed.

## Verification

Source fetch-back and static source inspection only. No tests, imports, compilation, lint, CI/workflows, startup, runtime, GUI, accessibility or numerical checks were run.


## WB-132 implementation checkpoint — 2027-01-01
- Provider authorization now includes persisted-attestation verification. The Application and temperature append service verify the provider response; record model validates the canonical authorization JSON against action, project, instrument, channel, evidence revision/fingerprint, policy, actor, role assignments and timestamp.
- Commissioning evidence includes the exact TEMPERATURE MeasurementChannel, source/unit/type, incarnation-qualified source terminal, sensor/interface/receiver configuration, calibration, physical wiring carriers and healthy continuity route identities.
- Approval records are append-only. Application undo/redo refuses to remove/replay them; transaction rollback compensation restores the prior inventory if the append transaction fails.
- Revocation is separately provider-authorized, requires an explicit reason, can target the latest approval after source changes, and preserves the earlier approval record. Legacy records without provider attestation remain unqualified.
- UI wiring, save/reopen, project-switch, clone/fork, tests, accessibility and engineering acceptance remain pending. Source-only integration; no tests/imports/compilation/CI/runtime/GUI/numerical checks run.

- Evidence completeness correction: the immutable snapshot now includes the active acquisition profile definition, runtime adapter identity/registration, channel quality/validity/freshness and physical source, plus sampling-filter profile parameters/revision or an explicit no-filter state. Approval requires a present, non-expired calibration record and a registered adapter with a GOOD/VALID fresh sample.


## WB-133 — Instrumentation workspace commissioning actions (2027-01-01)
- Added an instrument selector and explicit **Approve current evidence** / **Revoke approval** actions to the existing Instrumentation workspace; no separate commissioning workspace or duplicate inventory was introduced.
- The UI delegates directly to `Application.approve_temperature_instrument_commissioning()` and `Application.revoke_temperature_instrument_commissioning()`. Evidence capture, trusted organisational authorization, provider-attestation verification, Edit Mode enforcement, append-only history, transaction compensation and event publication remain Application/service responsibilities.
- Revocation requires a non-empty reason in the UI. Both actions surface denial/failure without claiming a record was written, and refresh the read projection after a successful Application result.
- The instrument selector is populated from the detached per-instrument Application read model and retains the selected instrument across refreshes.
- Source fetch-back only. No imports, compilation, tests, CI, startup, runtime, GUI, keyboard/accessibility or engineering acceptance were run. Provider configuration, save/reopen, project-switch, clone/fork and acceptance remain pending.
