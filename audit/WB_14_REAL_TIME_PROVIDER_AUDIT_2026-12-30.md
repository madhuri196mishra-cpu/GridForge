# WB-14 — Real-Time menu provider and authority audit

Date: 2026-12-30
Canonical PR #2022 baseline at batch start: `63b7689eb629bc240ba3725478ce3a215aa56edc`.

## Existing live measurement capability

- `MeasurementChannelService` is a real Application-owned, project-scoped measurement lifecycle authority. It provisions and owns the active project's logical MeasurementChannel collection and accepts samples only through `publish_sample()` with configured source attestation verification, trusted clock/clock-domain checks and project/activation provenance. Sample contracts carry producer/channel identity, sequence, timestamp/time domain, quality, validity/availability and engineering unit. A deployment must configure the trust verifier and clock authority; the presence of the service alone does not mean a live source is connected.
- Application coordinates authenticated sample publication and measurement-triggered Protection evaluation. The evaluation path uses the trusted MeasurementChannel clock domain, channel sequence/event identity, current project activation and Protection configuration. This is an execution/input contract, not a general monitoring console or historian.
- `ApplicationEventBus` is a synchronous in-process event publication/subscription boundary. `MeasurementChannelChanged` reports logical channel-definition/authorization changes; it is not a stream of every acquired sample. Event-bus observer callbacks must not be mistaken for durable operational event storage or a historian.
- Measurement read services expose channel configuration, bindings, commissioning and read state. They do not by themselves establish time-range query, durable retention, aggregation, trending, alarm lifecycle or SOE semantics.

## Existing telemetry UI boundary

- `plugins/motor_dynamics/dashboard.py` implements a motor-study results dashboard. It subscribes to `StudyCompleted`, resolves the motor study association and plots stored simulation result vectors (stator current and winding temperature). It is a post-study simulation-result presentation, not a physical live measurement viewer, site-wide monitoring surface or historian trend client.
- The motor plugin registers a study handler/result publisher and the optional dashboard through the engineering plugin host. This is a bounded simulation integration, not a general Real-Time provider. Solver-derived measurement bindings are explicitly distinguished from physical sensor samples and require their own provenance authorization.
- Existing project/activation-generation fences and subscription cleanup ownership are valuable safeguards and should be reused by any future real-time UI projection; they do not supply missing alarm/history services.

## Missing providers / menu disposition

The native Real-Time menu has three disabled entries: Live Monitoring, Live Measurements, and Alarm and Event Console. The audit did not find a composed, general-purpose Application provider for any of these complete workflows:

1. Live Monitoring needs a project/site-scoped monitoring read model and UI with source/connection status, sample age, quality, staleness, clock health, provenance and safe bounded refresh. The measurement service is a source authority but no complete monitoring workspace/provider is registered.
2. Live Measurements needs a bounded time-series/historian store and query service, retention and aggregation policy, raw-versus-derived lineage, quality-aware range queries, trend projections and exact-sample retrieval. The live channel's current sample and simulation result vectors are not a historian.
3. Alarm and Event Console needs distinct typed event/SOE records and alarm instances with rationalized definitions, lifecycle transitions, acknowledgement/shelving authorization, ordering/clock-quality diagnostics, durable history and correlation read models. No alarm lifecycle engine, SOE store, general event store or such console provider was established by the inspected V2 source.

Keep all three menu entries disabled with their provider-unavailable explanations. Do not wire them directly to MeasurementChannelService, ApplicationEventBus or MotorTelemetryDashboard: that would conflate channel acquisition, semantic configuration events, study result vectors, historian records, SOE and alarm state.

## Architecture and safety boundaries

- The V2 Signal Infrastructure amendment defines a shared typed measurement/signal lifecycle and calls for historian recording, while preserving Core as the engineering truth, Application as lifecycle/orchestration authority, and Protection/Control as separate decision domains. Desktop execution must not be advertised as hard real-time; deadline misses/overruns must be detected and reported.
- The V3 8I-36 event/alarm/SOE/historian/disturbance document is explicitly research-only and requires approval before implementation. It distinguishes event occurrence from alarm state, SOE from historian samples, disturbance evidence from ordinary events, and audit records from operational telemetry. It expressly states that the research did not implement a V2 event bus, alarm engine, historian, SOE engine, waveform parser or UI.
- Do not label a UI refresh loop or in-process event callback as deterministic/hard real-time. Do not turn a measurement quality flag into an alarm without a domain-owned, rationalized alarm rule and lifecycle. Do not treat solver-generated study values as physical instrument telemetry. Preserve source timestamps, clock domains, sequence, quality, producer identity and project/activation provenance.

## Required contracts before enabling menu actions

1. Application-owned source/acquisition adapter registry with explicit transport capability, producer identity, authenticated trust, clock-domain and project activation binding; no unverified producer payloads.
2. Typed sample/read contract with quality, validity, stale/communication-loss states, unit, terminal/instrument provenance, sequence and source/receive/processing times; enforce existing CT A/A and PT/CVT V/V semantics and commissioning qualification.
3. Separate bounded live monitoring projection and quality-aware time-series historian/query contract, with storage/retention, paging/down-sampling, aggregation lineage and exact-sample retrieval.
4. Distinct typed event, SOE, alarm and disturbance records. Preserve source time/quality and sequence; expose gaps, duplicate counters, clock steps and synchronization uncertainty without inventing global ordering.
5. Alarm definition/rationalization, priority/consequence/operator response, state machine, acknowledgement/shelving/return-to-normal semantics, role/capability authorization, audit and immutable lifecycle history.
6. Cross-domain correlation/read models that link records without taking over Protection, Control, command, physical feedback or alarm authority.
7. Project/site scope and activation-generation fencing, observer subscription ownership, bounded queue/backpressure and retryable teardown; UI delivery must be marshalled safely and must not become the acquisition scheduler.
8. Explicit performance/deadline/overrun evidence. Do not claim hard-real-time behavior without a validated execution platform and guarantees.
9. UIActionRouter remains sole menu state/dispatch authority; keep the menu entries disabled until their actual Application providers are registered and available.

## Conclusion

No product-code change is justified. GridForge has a substantial authenticated live MeasurementChannel path and measurement-triggered Protection integration, plus a motor simulation-results dashboard. It does not yet have a general Real-Time monitoring/historian/alarm/SOE provider suite. The disabled menu state is accurate and should remain unchanged until the missing Application-owned services and read models exist.

## Verification boundary

Static source and architecture-document inspection only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI, live acquisition, trust-verifier configuration, historian persistence/query, alarm lifecycle, SOE ordering, retention, authorization or hard-real-time performance checks were run.
