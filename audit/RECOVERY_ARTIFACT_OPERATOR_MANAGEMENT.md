# Recovery Artifact Operator Management

**Implementation stream:** Madhuri fork  
**Baseline:** Subhendu `main`, commit `c8b87575a41cebfe4f4850b2515ef5af942196ed`  
**Branch:** `work/recovery-artifact-operations-root-main-20261225`

## Scope delivered

- `RecoveryArtifactStore` discovers regular JSON recovery artifacts under the configured recovery directory.
- Catalog rows expose capture time, filesystem modification time, size, project identity, schema and verification state.
- Unreadable or malformed files remain visible as `UNREADABLE`; catalog discovery does not silently hide diagnostic evidence.
- Inspection validates the supported v1/v2 schema boundary, DEGRADED state and v2 snapshot/envelope SHA-256 checksums. v1 remains `LEGACY_UNVERIFIED`.
- Inspection returns detached recursively read-only snapshot data. There is no replay/apply API.
- Export requires an explicit destination, verifies the exact staged bytes, and never overwrites an existing destination.
- Discard requires `confirmed=True` and is restricted to one regular JSON artifact directly inside the managed recovery directory.
- Retention cleanup is preview-only by default. Executing cleanup requires `dry_run=False`; only inspectable artifacts are eligible. Malformed/unreadable evidence is preserved.
- Defaults are 30 days and 100 artifacts; callers can set stricter or longer retention at store construction.

## Safety and authority

Recovery artifacts are not project packages and are not authoritative engineering state. No method in this store mutates Core, activates a project, or replays a draft snapshot. The canonical saved project package remains the only automatic source for staged Application recovery.

The v2 digests detect accidental corruption and edits that do not also recompute the checksums. They are not a digital signature or protection against a deliberate editor who can rewrite both payload and digests.

## Integration still required

This batch supplies the headless Application service and public package exports. The recovery-required shell/dialog must still connect to the catalog, inspection view, explicit export/discard confirmation and retention preview. The service must be composed with the Application-owned recovery directory and exposed through a read-only operator workflow; UI/Qt types must not enter Core or the headless Application service.

## Verification boundary

Regression tests were authored for v1/v2 catalog classification, unreadable artifact visibility, immutable inspection, explicit non-overwriting export, confirmed discard, and retention preview/application. Tests were not run. No imports, compilation, lint, CI/workflows, startup, runtime, GUI or numerical checks were run.
