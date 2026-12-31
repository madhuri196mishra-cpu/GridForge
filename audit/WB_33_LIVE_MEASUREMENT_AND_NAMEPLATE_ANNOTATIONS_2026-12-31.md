# WB-33 follow-up — Live measurement and nameplate SLD overlays (2026-12-31)

## Baseline and contribution boundary
- Canonical continuation PR #2022 head used to create this branch: `d5a36f54d98115bd3d8aa494e8f19116efd8269b`.
- Dedicated implementation branch: `workbench/sld-live-and-nameplate-annotations-20261231`.
- This is the second WB-33 contribution. It is intended to complement the current Power Flow overlay contribution in draft PR #2189; it does not rewrite or merge that PR.

## Live measurement overlays
- SLDCanvasProjection now accepts paired Application providers: a collection of MeasurementChannelConfigurationReadModel values and a per-channel MeasurementChannelReadModel provider.
- Channel configuration is used for explicit source endpoint mapping. The nested canonical endpoint object_id must match an SLD node equipment_id; no mapping is inferred from labels or diagram geometry.
- The sample must match its configured channel identity. Where configured, equipment type, timestamp domain and producer identity must agree with the live sample.
- Only numeric finite samples that are available, GOOD quality, VALID, and commissioning QUALIFIED or NOT_REQUIRED are shown. The Application read service's validity state is expected to encode its channel freshness/staleness evaluation; the SLD layer does not invent a wall-clock or compare incompatible timestamp domains.
- Frequency, voltage, current, power and phase-angle signals are labelled as live, with unit, phase where applicable, channel identity, producer and sample sequence where available.
- Missing providers, configuration lookup failures, invalid/unavailable/stale/unknown-quality/uncommissioned samples, unsupported signal types and unmatched endpoint identities produce no live overlay.
- This is a presentation input contract. The host composition must supply the Application read-service providers; no Core object or mutation is introduced into UI.

## Nameplate/configuration overlays
- A separate nameplate annotation is projected from ElementReadModel attributes using explicit equipment-type profiles for bus, line, cable, transformer, switch, breaker, disconnector, fuse, synchronous machine, motor, CT, PT and CVT.
- Only finite positive values from explicitly rated/nameplate-style fields are rendered with their declared field-specific units.
- Explicit non-derived EngineeringParameterReadModel values with units and rating/nameplate-related parameter IDs are also eligible. Arbitrary operational attributes, calculated study results and live samples are not folded into this block.
- The overlay is labelled Nameplate and uses a separate transient identity and offset from study and live overlays.

## Presentation and remaining integration
- Study, live and nameplate overlays use distinct transient block ID namespaces and separate vertical offsets. Existing authored annotation blocks and document authority are unchanged.
- The Application now exposes its already-owned detached MeasurementChannelReadService, and main composition wires its configurations/channel methods into both the primary SLD projection and the read-only comparison projection. No duplicate measurement service or Core access was introduced.
- Equipment types/ratings not represented by the current canonical attributes or explicit rated engineering parameters remain absent rather than guessed.
- Visual collision handling and screenshot-based placement acceptance remain pending.

## Verification
Remote source inspection and source fetch-back only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI, screenshot comparison, numerical validation or engineering acceptance checks were run.
