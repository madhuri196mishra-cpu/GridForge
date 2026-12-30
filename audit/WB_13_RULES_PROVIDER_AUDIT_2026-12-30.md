# WB-13 — Rules menu provider and authority audit

Date: 2026-12-30
Canonical PR #2022 baseline: `41d5c3b255254bbfee3f41d36b86c74991b1e160`.

## Existing validation authorities

Static inspection confirms that GridForge already has substantive validation, but it is domain-owned and Application-orchestrated rather than a general Rules product:

- `core/application/services/validation_service.py` defines Application-owned `ValidationService`. It validates authoritative Network state and equipment model invariants, and can validate SLD associations and connection/presentation diagnostics. It emits typed `ValidationIssue` / `ValidationResult` records with severity and project revision context. It does not expose a generic standards rule-pack catalogue or authoring engine.
- `Application.validation_service()` exposes that configured service; `Application.validate_project()` is the project validation entry point. Validation remains read-only and does not mutate Core or authorize actions.
- Core equipment/model constructors and domain services own their semantic constraints. Application composes command, lifecycle and cross-domain preconditions rather than replacing those authorities.
- Control and Protection have their own typed configuration, input, runtime and execution diagnostics. Studies have request/model preparation and solver applicability checks. These are not interchangeable with a global compliance verdict.
- `ui/panels/messages_panel.py` provides project-scoped validation/event/engineering diagnostics, severity and stream filtering, search, and guarded navigation to exact SLD, Control and Protection targets. It is a presentation/diagnostic surface, not a rule catalogue or compliance engine.

## Rules menu disposition

The native Rules menu currently exposes three disabled entries: Rule catalogue, Validation profiles and Compliance checks. The first two would require a governed rule/standards content and profile lifecycle; the third would require a separate project-scoped compliance assessment and evidence lifecycle. Existing ValidationService and Messages & Diagnostics do not supply those contracts. Keep all three disabled with explicit provider-unavailable explanations.

## Research boundary

The V3 engineering validation / constraints / cross-domain consistency research document proposes domain-owned rules with coordinated execution, one validation contract across multiple authorities, separation of static/contextual/runtime checks, immutable validation evidence, and plugin extension through public contracts. It explicitly states that it is V3 research and does not authorize V2 implementation or assert certification/compliance. It is architectural guidance only, not an implemented V2 rule-pack provider.

The research and existing Control completion register also caution against treating partial coverage or generic heuristics as standards compliance. A candidate standards map is not a verified BIS catalogue, clause-level assessment, certification, or normative implementation decision. Editions, amendments, corrigenda, jurisdiction and Indian adoption need authoritative verification before any standards pack is frozen.

## Required contracts before enabling menu actions

1. Rule definition identity/version, owning domain, applicability predicate, severity, inputs, evaluator version, evidence requirements, and normative/informative status.
2. Standards source registry with exact standard edition, amendment/corrigendum, clause/subclause, jurisdiction/adoption, source provenance and licensed-content controls. No unverified standard or clause claims.
3. Validation profile as an immutable, versioned project-scoped selection of applicable rule versions, with explicit overrides/waivers, authorization, rationale and expiry; profile selection must not redefine domain invariants.
4. Application orchestration contract that dispatches to the owning Core/domain evaluator, records exact project/model/revision and dependency fingerprints, and aggregates typed findings without duplicating rule semantics.
5. Separate static design, contextual configuration, study-preparation, commissioning and runtime-readiness scopes. A static clean report must not authorize switching, protection dispatch, control execution or plant operation.
6. Immutable evidence and stale-result detection tied to exact input snapshots, domain revisions, rule-pack/profile versions and evaluator versions. Changed inputs invalidate affected findings.
7. Compliance assessment must distinguish pass, fail, blocked, not applicable and unverified; prohibit an overall-compliant state or certificate while mandatory requirements remain failed, blocked or unverified; preserve reviewer/approval and audit provenance separately from validation.
8. UIActionRouter remains the sole menu action state/dispatch authority. Diagnostics continue through existing Messages & Diagnostics and domain navigation rather than a parallel UI-owned findings store.

## Conclusion

No product-code change is justified in this batch. Existing validation is real and useful, but it is a set of domain-owned invariants and Application-coordinated diagnostics, not a generic rule catalogue, selectable validation-profile system, or standards compliance engine. Enabling the three menu entries would overstate capability. Preserve the disabled explanations and existing validation/diagnostic authorities.

## Verification boundary

Static source and architecture-document inspection only. No tests, imports, compilation, CI/workflows, startup, runtime, GUI, standards-catalogue verification, clause-level compliance assessment, profile persistence, authorization or certification checks were run.
