# SH-12 — Runtime ownership and callback-retention audit

Date: 2026-12-25
Repository: SubhenduMishra29/GridForge
Scope: source-only inspection and correction; no application startup or GUI execution.

## Findings

### SLD command-handler registrations

`Application._register_sld_handlers()` registers the canonical SLD handler family on the active `CommandManager`. Each handler is a bound method of `SLDCommandHandlers`, which retains its `SLDService`. The candidate runtime path in `Application._replace_runtime()` independently registers the same handler family against the candidate manager.

This is intentional while a manager is active. The ownership defect was at handoff: after a successful replacement, the previous manager remained capable of retaining its handler registry and Application-bound callbacks.

### Runtime callback ownership

The previous manager retained:
- its SLD and other registered handler callables;
- the Application-bound pre-commit hook;
- the Application-bound history-scope provider;
- the Application-bound recovery snapshot provider.

The previous manager was superseded but not explicitly made inert. Merely replacing `Application._command_manager` did not release those references.

### Correction applied

- Added read-only accessors for the previous manager's recovery snapshot provider and recovery directory so its composition can be restored exactly.
- In `bootstrap.activate_network()`, snapshot the previous manager's handler registry and all three callback/configuration boundaries before replacement.
- After candidate runtime and Protection read-service composition succeeds, clear the previous manager's handler registry, pre-commit hook, history-scope provider and recovery callback.
- Preserve exact restoration in the lifecycle rollback callback.
- If a later activation stage rejects the candidate, clear the rejected candidate manager's handler registry and callbacks before restoring the previous manager.
- If candidate setup or old-manager release fails, restore the previous manager's original composition.

## Project-lifecycle callback review

`ProjectLifecycleService._activate_candidate()` invokes presentation collection, presentation, network, post-network and project-state activation in a defined sequence. Rollback callbacks are executed in reverse order. Application-configured SLD presentation and post-network callbacks use the candidate context/network passed to the callback rather than closing over a particular candidate Network.

The lifecycle service retains Application-owned activator callables, and the measurement service retains the Application sample-publication callback. These references are part of the current Application/service composition lifetime. A separate Application disposal/detachment contract is not established by this audit; therefore this part is not declared closed.

## Changed source

- `core/application/command_manager.py`
- `core/application/bootstrap.py`

## Implementation commits

- `6c91c0cd4a527096994037e39bdb0f66d968b850` — expose recovery callback ownership.
- `f649e425e331d976bd6f759e57c56215d3cabb52` — detach superseded manager callbacks transactionally.
- `bac257083818c3eab5783268be03505b680b72a8` — release rejected candidate manager during lifecycle rollback.

## Verification boundary

Source was fetched back after each change and inspected. No tests, imports, compilation, CI, workflows, startup, runtime, GUI or numerical checks were run.

## Disposition

- CommandManager handoff callback retention: **SOURCE-CORRECTED — VERIFICATION DEFERRED**.
- SLD handler registration ownership: **SOURCE-CORRECTED AT RUNTIME HANDOFF — VERIFICATION DEFERRED**.
- Project-lifecycle/Application disposal ownership: **OPEN — requires a separately defined teardown contract**.
- SH-12 overall: **OPEN** until the remaining lifecycle ownership boundary and authorized verification are completed.
