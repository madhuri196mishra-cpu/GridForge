"""Authoritative live evidence composition for transformer ANSI 87T commissioning.

This provider composes existing Core Network, Protection binding, CT
commissioning, association lifecycle and typed adapter evidence. It is
read-only: it does not infer ratings, winding membership, compensation,
supervision settings, or authorization, and it cannot enable 87T execution.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from hashlib import sha256
import json
from typing import Any

from core.application.transaction import Transaction
from core.model.ct import CurrentTransformer
from core.model.transformer import Transformer
from core.network.network import Network
from core.network.ct_measurement_association import CTMeasurementAssociationResolver
from core.protection.project_configuration import (
    DifferentialProtectionSchemeConfiguration,
    ProtectionProjectConfiguration,
)
from core.protection.protection_measurement_binding import ProtectionMeasurementBinding
from core.protection.transformer_differential_association import (
    TransformerDifferentialCTAssociation,
    resolve_transformer_differential_ct_associations,
)
from core.protection.transformer_differential_association_lifecycle import (
    TransformerDifferentialAssociationLifecycle,
)
from core.protection.transformer_differential_association_readiness import (
    TransformerDifferentialSchemeReadiness,
    project_transformer_differential_association_readiness,
)
from core.protection.transformer_differential_adapter_evidence_persistence import (
    contract_to_dict,
    project_scheme_evidence_readiness,
    read_scheme_evidence,
)
from core.protection.transformer_differential_commissioning_approval import (
    TransformerDifferentialCommissioningSnapshot,
)
from core.protection.transformer_differential_commissioning_approval_persistence import (
    scheme_configuration_fingerprint,
)
from core.protection.transformer_differential_ct_evidence_snapshot import (
    TransformerDifferentialCTSnapshotStatus,
    build_transformer_differential_ct_evidence_snapshot,
)


ScopeProvider = Callable[[], tuple[str, int] | None]
NetworkProvider = Callable[[], Network | None]
ConfigurationProvider = Callable[[], ProtectionProjectConfiguration | None]
TransformerRevisionProvider = Callable[[Transformer], int]


def _canonical_fingerprint(value: Any) -> str:
    encoded = json.dumps(
        value, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False, allow_nan=False,
    )
    return sha256(encoded.encode("utf-8")).hexdigest()



def _ct_primary_component_fingerprint(component: tuple[Any, ...]) -> str:
    """Use the canonical CT primary-component identity algorithm from Protection."""
    identities = []
    for reference in component:
        if reference.is_terminal:
            endpoint = reference.terminal_reference
            identities.append(("terminal", endpoint.equipment_type.value, endpoint.object_id, endpoint.terminal_role))
        elif reference.is_bus:
            endpoint = reference.bus_reference
            identities.append(("bus", endpoint.object_id, endpoint.attachment_id))
        elif reference.is_junction:
            identities.append(("junction", reference.junction_id))
        else:
            raise ValueError("CT primary component contains an unsupported topology endpoint.")
    canonical = sorted(identities)
    payload = json.dumps(canonical, ensure_ascii=True, separators=(",", ":"))
    return "ct-primary-component:v1:" + sha256(payload.encode("ascii")).hexdigest()


def _validate_live_ct_primary_topology(
    network: Network,
    bindings: Mapping[str, ProtectionMeasurementBinding],
    current_transformers: Mapping[str, CurrentTransformer],
) -> None:
    """Re-resolve every binding's CT P1/P2 component against current Core topology."""
    resolver = CTMeasurementAssociationResolver(network)
    for binding_id, binding in bindings.items():
        ct = current_transformers.get(binding.instrument_id)
        if not isinstance(ct, CurrentTransformer) or ct.id != binding.instrument_id:
            raise ValueError(f"Binding {binding_id} does not resolve to its exact registered Core CT.")
        association = resolver.resolve(ct)
        if association.topology_revision != network.topology_revision:
            raise ValueError(f"Binding {binding_id} CT topology evidence was resolved at a stale topology revision.")
        selected = association.locate_measurement_endpoint(binding.source_endpoint_reference)
        side = "P1" if selected == "P1_SIDE" else "P2"
        component = association.p1_component if side == "P1" else association.p2_component
        fingerprint = _ct_primary_component_fingerprint(component)
        if binding.instrument_primary_side != side:
            raise ValueError(f"Binding {binding_id} persisted CT primary side differs from live P1/P2 topology.")
        if binding.instrument_primary_component_fingerprint != fingerprint:
            raise ValueError(f"Binding {binding_id} persisted CT primary component fingerprint is stale.")

def _association_payload(item: TransformerDifferentialCTAssociation) -> dict[str, Any]:
    return {
        "binding_id": item.binding_id,
        "transformer_id": item.transformer_id,
        "transformer_incarnation_id": item.transformer_incarnation_id,
        "winding_side": item.winding_side,
        "winding_terminal_role": item.winding_terminal_role,
        "ct_id": item.ct_id,
        "ct_incarnation_id": item.ct_incarnation_id,
        "ct_primary_side": item.ct_primary_side,
        "ct_polarity": item.ct_polarity,
        "phase_or_sequence": item.phase_or_sequence,
        "ct_ratio": item.ct_ratio,
        "current_direction": item.current_direction,
    }


class TransformerDifferentialAssociationLifecycleService:
    """Persist/reconcile explicit winding-to-CT association evidence per binding."""

    def __init__(
        self,
        *,
        configuration_provider: ConfigurationProvider,
        network_provider: NetworkProvider,
    ) -> None:
        if not callable(configuration_provider) or not callable(network_provider):
            raise TypeError("configuration_provider and network_provider must be callable.")
        self._configuration_provider = configuration_provider
        self._network_provider = network_provider

    def _resolve(
        self, scheme_id: str
    ) -> tuple[
        ProtectionProjectConfiguration,
        DifferentialProtectionSchemeConfiguration,
        Network,
        Transformer,
        dict[str, ProtectionMeasurementBinding],
        dict[str, CurrentTransformer],
        tuple[TransformerDifferentialCTAssociation, ...],
    ]:
        if not isinstance(scheme_id, str) or not scheme_id.strip():
            raise ValueError("scheme_id must be a non-empty string.")
        configuration = self._configuration_provider()
        network = self._network_provider()
        if not isinstance(configuration, ProtectionProjectConfiguration):
            raise RuntimeError("Active Protection project configuration is unavailable.")
        if not isinstance(network, Network):
            raise RuntimeError("Authoritative Core Network is unavailable.")
        scheme = configuration.get_differential_scheme(scheme_id.strip())
        if scheme.protected_object_type != "transformer":
            raise ValueError("87T association lifecycle applies only to transformer differential schemes.")
        transformer = network.get_by_id("transformer", scheme.protected_object_id)
        if not isinstance(transformer, Transformer):
            raise TypeError("Protected object did not resolve to the exact Core Transformer.")
        bindings = {
            binding_id: configuration.get_measurement_binding(binding_id)
            for binding_id in scheme.measurement_binding_ids
        }
        current_transformers = {
            ct.id: ct for ct in network.registry.current_transformers
            if isinstance(ct, CurrentTransformer)
        }
        if not network.topology_valid or network.topology_snapshot is None:
            raise RuntimeError("87T association lifecycle requires current valid Core Network topology.")
        if network.topology_snapshot.topology_revision != network.topology_revision:
            raise RuntimeError("87T association lifecycle received a stale Core topology snapshot.")
        _validate_live_ct_primary_topology(network, bindings, current_transformers)
        associations = resolve_transformer_differential_ct_associations(
            transformer=transformer,
            scheme=scheme,
            bindings=bindings,
            current_transformers=current_transformers,
        )
        return (
            configuration, scheme, network, transformer,
            bindings, current_transformers, associations,
        )

    def record_current_associations(
        self, *, scheme_id: str, transaction: Transaction
    ) -> tuple[TransformerDifferentialAssociationLifecycle, ...]:
        """Record a newly verified association revision; retain prior history."""
        if not isinstance(transaction, Transaction) or not transaction.active:
            raise RuntimeError("87T association recording requires an active Application transaction.")
        configuration, scheme, _, _, bindings, current_transformers, associations = self._resolve(scheme_id)
        records = []
        for association in associations:
            binding = bindings[association.binding_id]
            previous_binding = binding
            previous = binding.transformer_differential_association_lifecycle
            if previous is not None and previous.scheme_id != scheme.scheme_id:
                raise ValueError("Existing association lifecycle belongs to a different differential scheme.")
            ct = current_transformers[association.ct_id]
            record = TransformerDifferentialAssociationLifecycle(
                binding_id=association.binding_id,
                scheme_id=scheme.scheme_id,
                transformer_id=association.transformer_id,
                transformer_incarnation_id=association.transformer_incarnation_id,
                ct_id=association.ct_id,
                ct_incarnation_id=association.ct_incarnation_id,
                winding_side=association.winding_side,
                winding_terminal_role=association.winding_terminal_role,
                ct_primary_side=association.ct_primary_side,
                ct_polarity=association.ct_polarity,
                ct_primary_component_fingerprint=binding.instrument_primary_component_fingerprint,
                phase_or_sequence=association.phase_or_sequence,
                ct_primary_rated_current_a=ct.primary_rated_current_a,
                ct_secondary_rated_current_a=ct.secondary_rated_current_a,
                revision=(previous.revision + 1) if previous is not None else 1,
            )
            replacement = binding.with_transformer_differential_association_lifecycle(record)
            configuration.replace_measurement_binding(replacement)
            try:
                transaction.record_undo(
                    lambda prior=previous_binding: configuration.replace_measurement_binding(prior)
                )
            except BaseException:
                configuration.replace_measurement_binding(previous_binding)
                raise
            records.append(record)
        return tuple(records)

    def invalidate_associations(
        self, *, scheme_id: str, reason: str, transaction: Transaction
    ) -> tuple[TransformerDifferentialAssociationLifecycle, ...]:
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("Association invalidation requires an explicit reason.")
        if not isinstance(transaction, Transaction) or not transaction.active:
            raise RuntimeError("87T association invalidation requires an active Application transaction.")
        configuration = self._configuration_provider()
        if not isinstance(configuration, ProtectionProjectConfiguration):
            raise RuntimeError("Active Protection project configuration is unavailable.")
        scheme = configuration.get_differential_scheme(scheme_id)
        changed = []
        for binding_id in scheme.measurement_binding_ids:
            previous = configuration.get_measurement_binding(binding_id)
            current = previous.transformer_differential_association_lifecycle
            if current is None or current.status != "ACTIVE":
                continue
            replacement = previous.invalidate_transformer_differential_association(reason.strip())
            configuration.replace_measurement_binding(replacement)
            try:
                transaction.record_undo(
                    lambda prior=previous: configuration.replace_measurement_binding(prior)
                )
            except BaseException:
                configuration.replace_measurement_binding(previous)
                raise
            changed.append(replacement.transformer_differential_association_lifecycle)
        return tuple(changed)

    def project_readiness(self, scheme_id: str) -> TransformerDifferentialSchemeReadiness:
        try:
            configuration = self._configuration_provider()
            network = self._network_provider()
            if not isinstance(configuration, ProtectionProjectConfiguration) or not isinstance(network, Network):
                raise RuntimeError("Active Protection configuration or Core Network is unavailable.")
            scheme = configuration.get_differential_scheme(scheme_id)
            transformer = network.get_by_id("transformer", scheme.protected_object_id)
            if not isinstance(transformer, Transformer):
                raise TypeError("Protected object is not the authoritative Core Transformer.")
            bindings = {
                binding_id: configuration.get_measurement_binding(binding_id)
                for binding_id in scheme.measurement_binding_ids
                if self._binding_exists(configuration, binding_id)
            }
            current_transformers = {
                ct.id: ct for ct in network.registry.current_transformers
                if isinstance(ct, CurrentTransformer)
            }
            if not network.topology_valid or network.topology_snapshot is None:
                raise RuntimeError("87T association readiness requires current valid Core Network topology.")
            if network.topology_snapshot.topology_revision != network.topology_revision:
                raise RuntimeError("87T association readiness received a stale Core topology snapshot.")
            _validate_live_ct_primary_topology(network, bindings, current_transformers)
            associations = resolve_transformer_differential_ct_associations(
                transformer=transformer,
                scheme=scheme,
                bindings=bindings,
                current_transformers=current_transformers,
                allow_incomplete=True,
            )
            return project_transformer_differential_association_readiness(
                scheme_id=scheme.scheme_id,
                required_binding_ids=scheme.measurement_binding_ids,
                associations=associations,
                bindings=bindings,
                current_directions=scheme.current_directions,
            )
        except Exception as exc:
            return TransformerDifferentialSchemeReadiness(
                scheme_id=str(scheme_id),
                status="UNQUALIFIED",
                associations=(),
                diagnostics=(str(exc),),
            )

    @staticmethod
    def _binding_exists(configuration: ProtectionProjectConfiguration, binding_id: str) -> bool:
        try:
            configuration.get_measurement_binding(binding_id)
            return True
        except KeyError:
            return False


class TransformerDifferentialCommissioningLiveSnapshotProvider:
    """Build exact current 87T approval snapshots from authoritative live evidence."""

    def __init__(
        self,
        *,
        configuration_provider: ConfigurationProvider,
        network_provider: NetworkProvider,
        scope_provider: ScopeProvider,
        transformer_revision_provider: TransformerRevisionProvider,
    ) -> None:
        for name, callback in (
            ("configuration_provider", configuration_provider),
            ("network_provider", network_provider),
            ("scope_provider", scope_provider),
            ("transformer_revision_provider", transformer_revision_provider),
        ):
            if not callable(callback):
                raise TypeError(f"{name} must be callable.")
        self._configuration_provider = configuration_provider
        self._network_provider = network_provider
        self._scope_provider = scope_provider
        self._transformer_revision_provider = transformer_revision_provider

    def __call__(self, scheme_id: str) -> TransformerDifferentialCommissioningSnapshot | None:
        return self.build(scheme_id)

    def build(self, scheme_id: str) -> TransformerDifferentialCommissioningSnapshot:
        if not isinstance(scheme_id, str) or not scheme_id.strip():
            raise ValueError("scheme_id must be a non-empty string.")
        configuration = self._configuration_provider()
        network = self._network_provider()
        if not isinstance(configuration, ProtectionProjectConfiguration):
            raise RuntimeError("Active Protection project configuration is unavailable.")
        if not isinstance(network, Network):
            raise RuntimeError("Authoritative Core Network is unavailable.")
        scope = self._scope_provider()
        if not isinstance(scope, tuple) or len(scope) != 2 or scope[0] != configuration.project_id:
            raise RuntimeError("Active project activation scope is unavailable or inconsistent.")
        if not network.topology_valid or network.topology_snapshot is None:
            raise RuntimeError("87T commissioning is blocked while Core Network topology is dirty or invalid.")
        topology_snapshot = network.topology_snapshot
        topology_revision = network.topology_revision
        if isinstance(topology_revision, bool) or not isinstance(topology_revision, int) or topology_revision < 1:
            raise RuntimeError("A positive, valid Core Network topology revision is required.")
        if topology_snapshot.topology_revision != topology_revision:
            raise RuntimeError("Core topology snapshot revision does not match the active Network revision.")
        if topology_snapshot.project_id not in {"UNSCOPED", configuration.project_id}:
            raise RuntimeError("Core topology snapshot belongs to a different project identity.")
        network_generation = getattr(network, "activation_generation", None)
        if network_generation is not None and network_generation != scope[1]:
            raise RuntimeError("Core topology snapshot belongs to a different project activation generation.")

        scheme = configuration.get_differential_scheme(scheme_id.strip())
        if scheme.protected_object_type != "transformer":
            raise ValueError("87T commissioning requires a transformer differential scheme.")
        transformer = network.get_by_id("transformer", scheme.protected_object_id)
        if not isinstance(transformer, Transformer):
            raise TypeError("Scheme protected object did not resolve to the authoritative Core Transformer.")
        if not transformer.in_service or not transformer.equipment_incarnation_id:
            raise RuntimeError("87T commissioning requires the exact in-service transformer incarnation.")
        transformer_revision = self._transformer_revision_provider(transformer)
        if isinstance(transformer_revision, bool) or not isinstance(transformer_revision, int) or transformer_revision < 1:
            raise RuntimeError("Authoritative transformer revision provider returned no qualified revision.")

        bindings = {
            binding_id: configuration.get_measurement_binding(binding_id)
            for binding_id in scheme.measurement_binding_ids
        }
        current_transformers = {
            ct.id: ct for ct in network.registry.current_transformers
            if isinstance(ct, CurrentTransformer)
        }
        _validate_live_ct_primary_topology(network, bindings, current_transformers)
        associations = resolve_transformer_differential_ct_associations(
            transformer=transformer,
            scheme=scheme,
            bindings=bindings,
            current_transformers=current_transformers,
        )
        association_readiness = project_transformer_differential_association_readiness(
            scheme_id=scheme.scheme_id,
            required_binding_ids=scheme.measurement_binding_ids,
            associations=associations,
            bindings=bindings,
            current_directions=scheme.current_directions,
        )
        if association_readiness.status != "READY":
            raise RuntimeError(
                "87T commissioning is blocked by association readiness: "
                + "; ".join(association_readiness.diagnostics or (association_readiness.status,))
            )

        ct_snapshot = build_transformer_differential_ct_evidence_snapshot(
            scheme_id=scheme.scheme_id,
            transformer=transformer,
            bindings=tuple(bindings[item] for item in scheme.measurement_binding_ids),
            current_transformers=current_transformers,
        )
        if ct_snapshot.status is not TransformerDifferentialCTSnapshotStatus.COMPLETE:
            raise RuntimeError(
                "87T commissioning is blocked by CT commissioning evidence: "
                + "; ".join(ct_snapshot.diagnostics)
            )

        adapter_evidence = read_scheme_evidence(scheme)
        if adapter_evidence is None:
            raise RuntimeError("Typed transformer 87T compensation/supervision evidence is missing.")
        contract, lifecycle = adapter_evidence
        adapter_readiness = project_scheme_evidence_readiness(
            scheme=scheme,
            live_transformer_id=transformer.id,
            live_transformer_incarnation_id=transformer.equipment_incarnation_id,
            live_scheme_revision=contract.scheme_revision,
        )
        if adapter_readiness.status.value != "EVIDENCE_COMPLETE":
            raise RuntimeError(
                "87T commissioning is blocked by compensation/supervision evidence: "
                + "; ".join(adapter_readiness.diagnostics or (adapter_readiness.status.value,))
            )
        if lifecycle.status.value != "ACTIVE" or not contract.evidence_complete:
            raise RuntimeError("87T adapter evidence lifecycle is not active and complete.")
        if (
            contract.transformer_id != transformer.id
            or contract.transformer_incarnation_id != transformer.equipment_incarnation_id
        ):
            raise RuntimeError("87T compensation/supervision evidence belongs to a different transformer incarnation.")

        ordered_associations = sorted(associations, key=lambda item: item.binding_id)
        association_data = [_association_payload(item) for item in ordered_associations]
        association_fingerprint = _canonical_fingerprint(association_data)
        association_id = "transformer-87t-association:v1:" + association_fingerprint
        ct_by_binding = {item.binding_id: item for item in ct_snapshot.snapshots}
        commissioning_ids = []
        for binding_id in sorted(scheme.measurement_binding_ids):
            record = ct_by_binding[binding_id].commissioning_record
            if not isinstance(record, Mapping) or not record.get("commissioning_id"):
                raise RuntimeError(f"CT commissioning identity is missing for binding {binding_id}.")
            commissioning_ids.append(str(record["commissioning_id"]))

        contract_payload = contract_to_dict(contract)
        compensation_fingerprint = _canonical_fingerprint(contract_payload["compensation"])
        supervision_fingerprint = _canonical_fingerprint(contract_payload["supervision"])
        hv_winding_id = f"{transformer.id}::{transformer.hv_terminal_role}"
        lv_winding_id = f"{transformer.id}::{transformer.lv_terminal_role}"
        if not transformer.hv_terminal_role or not transformer.lv_terminal_role:
            raise RuntimeError("Explicit HV/LV transformer terminal roles are required for 87T commissioning.")
        scheme_fingerprint = scheme_configuration_fingerprint(scheme)
        revision_payload = {
            "project_id": configuration.project_id,
            "activation_generation": scope[1],
            "scheme_id": scheme.scheme_id,
            "scheme_configuration_fingerprint": scheme_fingerprint,
            "transformer_id": transformer.id,
            "transformer_incarnation_id": transformer.equipment_incarnation_id,
            "transformer_revision": transformer_revision,
            "topology_revision": topology_revision,
            "association_id": association_id,
            "association_fingerprint": association_fingerprint,
            "high_voltage_winding_id": hv_winding_id,
            "low_voltage_winding_id": lv_winding_id,
            "measurement_binding_ids": tuple(sorted(scheme.measurement_binding_ids)),
            "ct_commissioning_ids": tuple(commissioning_ids),
            "ct_evidence_snapshot_fingerprint": ct_snapshot.fingerprint,
            "compensation_contract_id": contract.compensation.convention_id,
            "compensation_fingerprint": compensation_fingerprint,
            "supervision_contract_id": contract.contract_id,
            "supervision_fingerprint": supervision_fingerprint,
        }
        evidence_revision = int(_canonical_fingerprint(revision_payload)[:15], 16) or 1
        return TransformerDifferentialCommissioningSnapshot(
            project_id=configuration.project_id,
            activation_generation=scope[1],
            scheme_id=scheme.scheme_id,
            transformer_id=transformer.id,
            transformer_incarnation_id=transformer.equipment_incarnation_id,
            scheme_configuration_fingerprint=scheme_fingerprint,
            transformer_revision=transformer_revision,
            topology_revision=topology_revision,
            association_id=association_id,
            association_fingerprint=association_fingerprint,
            high_voltage_winding_id=hv_winding_id,
            low_voltage_winding_id=lv_winding_id,
            measurement_binding_ids=tuple(sorted(scheme.measurement_binding_ids)),
            ct_commissioning_ids=tuple(commissioning_ids),
            ct_evidence_snapshot_fingerprint=ct_snapshot.fingerprint,
            compensation_contract_id=contract.compensation.convention_id,
            compensation_fingerprint=compensation_fingerprint,
            supervision_contract_id=contract.contract_id,
            supervision_fingerprint=supervision_fingerprint,
            evidence_revision=evidence_revision,
        )


__all__ = [
    "TransformerDifferentialAssociationLifecycleService",
    "TransformerDifferentialCommissioningLiveSnapshotProvider",
]
