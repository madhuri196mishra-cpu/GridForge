# TCC Protection Coordination Workbench — requirements and implementation record (2026-12-31)

## Product objective
Deliver a professional, integrated Time-Current Characteristic (TCC) Protection Coordination Workbench within GridForge Engineering Workbench, comparable in workflow depth to CYMTCC / EasyPower. It is not a standalone application and must share the canonical SLD, equipment, protection, project, study and revision identities.

## Reference-derived requirements

### Workbench composition
1. Native menus and compact engineering toolbars with Protection/TCC commands.
2. Hierarchical project/equipment/feeder/protection-device navigation.
3. Multiple document tabs and resizable work areas.
4. SLD and TCC plot in a coordinated split or linked workspace.
5. Contextual Inspector for equipment, protection settings, ratings and study evidence.
6. Status information for selected fault case, calculation basis, voltage basis, current units and zoom.
7. Clear separation of base Edit Mode and read-only Study Mode.

### Equipment and device coverage
Support characteristic providers for applicable:
- Fuse and fuse families.
- LV/MV breakers and thermal-magnetic/electronic trip units.
- Overcurrent and earth/ground relays.
- Reclosers.
- Motor protection devices.
- Transformer protection where an equipment-specific validated characteristic exists.
Each provider must declare supported device family, characteristic standard, input schema, units, limits, tolerances and unsupported conditions. Do not present unsupported models as calculated curves.

### TCC plot
- Positive current in amperes and operating time in seconds on base-10 logarithmic axes.
- Multiple relay/device curves on one plot.
- Device/function identity and curve-family legend.
- Phase and ground curve selection/visibility.
- Device operating bands and min/max envelopes where supplied by a provider.
- Pickup, time dial/TMS, curve family, instantaneous/high-set/low-set and applicable long-/short-time settings.
- Curve labels, pickup and operating-point annotations.
- Pan, zoom, fit, grid, axis bounds and print/export.
- Immutable sample table linked to each curve and source configuration.

### Coordination workflow
- Select feeder / fault bus / scenario and applicable study revision.
- Select primary and backup protective devices.
- Display settings and calculated device characteristics.
- Calculate operating points against validated fault-current evidence.
- Compare primary/backup operation, breaker clearing, CTI and tolerance bands.
- Identify conflicts and show exact reasons/evidence.
- Preserve study inputs, settings, provider identity/version, calculation method, result revision and engineering provenance.
- Compare scenarios and prior study revisions.

### SLD ↔ TCC synchronization
- Selecting a protective device in SLD selects/highlights its TCC curve.
- Selecting a curve highlights its canonical equipment/relay in SLD.
- Device identity, project, activation generation and study revision must match.
- No duplicate device identity or independent UI-maintained equipment registry.
- TCC curve refresh must be driven by Application read models and project/revision events.
- Current transformer scaling must use validated CT ratios and commissioning evidence; no inferred CT scaling.

### Reporting
- TCC plot and SLD protection overlay.
- Protection settings schedule and equipment ratings.
- Fault scenario and calculation basis.
- Primary/backup coordination grading, CTI and tolerance assessment.
- Provider and source evidence, project/revision, author/date and title block.
- Print preview and supported PDF/document export.

## Frozen architecture and engineering safety
- Core owns validated protection configuration and engineering truth.
- Application owns lifecycle, immutable commands, transactions, persistence, study orchestration and read models.
- UI owns plot rendering and interaction only.
- Solver/device providers remain behind the established plugin/provider boundary.
- IEC/IEEE characteristic calculations must use canonical provider implementations; no duplicate coefficients or equations in the UI.
- All currents and times must have explicit units and a declared basis.
- No invented ratings, curve settings, fault currents, device bands or calculated results.
- Unsupported or incomplete settings fail closed with actionable diagnostics.
- Study results must retain project, activation, configuration and calculation provenance.
- Transformer ANSI 87T remains blocked unless the separate winding/CT association, compensation and commissioning evidence gates are satisfied.

## Existing baseline discovered
- `core/protection/tcc_read_model.py` already defines immutable IEC/IEEE TCC point and read-model contracts and delegates curve generation to canonical IEC/IEEE calculation functions.
- `Application.read_protection_tcc_curves()` already projects configured inverse-time relay elements into immutable TCC read models and returns diagnostics instead of partial curves.
- `ui/protection/protection_engineering_panels.py` already contains a ProtectionTCCPanel and a separate ProtectionCoordinationStudyPanel backed by Application read models.
- Existing coordination read models and study result grading are preserved; this work does not create a parallel calculation or grading engine.

## Implemented first TCC slice in this contribution
- Exposed Qt's `QLogValueAxis` through the single `ui.core.qt` boundary.
- Changed ProtectionTCCPanel to use true base-10 logarithmic axes while retaining physical current (A) and time (s) values in plotted series. Axis tick labels now show engineering values rather than log10-transformed coordinates.
- Added multiple-relay selection aggregation: selected relay identities are resolved against the canonical Protection read model, and their configured inverse-time element curves are shown together.
- Curve keys/legends include relay and element identity, preserving separation between same-named elements on different relays.
- Retained the explicit limitation that curve current values use configured pickup basis and CT scaling is not inferred.
- Made TCC panel disposal idempotent and released selection-manager/Application references after disconnecting the exact retained callback.

## Remaining TCC implementation backlog
- TCC-02: validated characteristic-provider contract for fuse, breaker/trip-unit, recloser, motor and supported transformer device families.
- TCC-03: device-specific operating bands, tolerance envelopes, instantaneous and definite-time overlays.
- TCC-04: phase/ground filters, curve visibility, device selection and per-curve annotations.
- TCC-05: coordinated SLD↔TCC selection/highlighting and exact device identity mapping.
- TCC-06: feeder/fault-bus/scenario selection and study-revision binding.
- TCC-07: primary/backup grading integration, fault-current operating points and coordination conflict diagnostics.
- TCC-08: TCC plot zoom/pan/fit, axis/grid controls and persistent view preferences.
- TCC-09: TCC report, settings schedule, title block, print preview and export.
- TCC-10: complete device provider coverage, save/reopen, comparison and engineering acceptance.
- Existing ProtectionTCCPanel remains an Inspector tab today; the full SLD+TCC split workspace and bidirectional SLD synchronization are not yet implemented.

## Verification
Source fetch-back/static inspection only. No tests, imports, compilation, lint/type checks, CI/workflows, startup, GUI, Qt event-loop, numerical curve validation, CT scaling validation, device-family acceptance, report round-trip or protection execution were run.
