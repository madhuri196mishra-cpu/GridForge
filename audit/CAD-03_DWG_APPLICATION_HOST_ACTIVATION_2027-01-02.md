# CAD-03 — Canonical Application DWG host activation

Date: 2027-01-02

## Baseline and branch discipline
- Re-fetched authoritative PR #2022 before implementation: `a5d304412b50c871771570de4dc6cc8e0af896a9`.
- New branch: `cad/dwg-application-host-activation-20270102`, created directly from that baseline.
- Target continuation branch: `balance/engineering-workbench-continuation-2026-12-25`.
- Earlier DWG contributions #2276 and #2277 remain separate, open/draft/unmerged contributions. Their branch histories were not rewritten or merged.
- Root `main` was not changed.

## Source implemented
- Added `dwg_host_composition_factory` as an optional, mutually exclusive host-injection path to `main._build_application_impl`, `build_application` and `main`.
- Deferred DWG plugin activation until the canonical UI `ProjectWorkspaceLifecycle.documents` DocumentManager and `SLDCanvasProjection` exist. The callback receives the exact Application, DocumentManager and SLD projection owned by that shell and returns the explicit DWG configuration and plan-builder factory.
- Kept the existing explicit configuration/factory API. Existing Drawing Manager action wiring remains the sole user-facing route and receives the configured workflow through the existing resource.
- Recovery passes the host-composition callback into the replacement shell, so it is rebound to the replacement shell's own DocumentManager and SLD projection rather than retaining old UI objects.
- Added `ui/cad/dwg_export_host.py`. Its production factory resolves active project and document identity at export time, captures existing detached SLD and Control snapshots, validates project/activation/revision consistency, and uses explicit reviewed coordinate transforms and Control symbol mappings.
- Added export-scoped `begin_export`/`end_export` handling to the existing `DWGExportWorkflow`, preventing cached paired snapshots from leaking across separate single-drawing requests.
- Reapplied the fail-closed production activation gate from #2276: reject missing ODA executable, empty symbol registry and unreviewed definitions before plugin activation.
- Added source tests for delayed host composition/recovery, export-scoped plan builder lifecycle, and fail-closed registry activation.
- Updated `plugins/dwg_export/README.md`.

## Remaining production dependencies
- An actual installed ODA File Converter executable.
- Complete externally reviewed symbol catalogue and review evidence.
- Site-approved SLD and Control coordinate transforms.
- Complete explicit Control component-to-symbol mapping.
- Real configured deployment callback invoking `make_production_dwg_host_composition_factory`.
- ODA conversion, Drawing Register publication/recovery, independent AutoCAD/BricsCAD interoperability and downstream Blender panel-design acceptance.

No default or synthetic production inputs were introduced. The host hook is available but is not activated by normal startup unless the deployment explicitly supplies it.

## Verification boundary
Source fetch-back only. Tests were added but not run. No imports, compilation, lint/type checks, CI/workflows, startup, runtime, GUI, ODA conversion, persistence/recovery, numerical or independent CAD interoperability acceptance was performed.
