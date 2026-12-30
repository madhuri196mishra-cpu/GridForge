"""Explicit transformer differential winding-to-CT association contract.

This module validates identity and physical association evidence only. It
performs no ratio/phase compensation and does not evaluate a relay.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import isclose, isfinite
from collections.abc import Mapping
from typing import Any

from core.model.ct import CurrentTransformer
from core.model.endpoint_reference import EndpointReferenceKind
from core.model.transformer import Transformer
from core.protection.project_configuration import DifferentialProtectionSchemeConfiguration
from core.protection.protection_measurement_binding import ProtectionMeasurementBinding


_ASSOCIATION_METADATA_KEY = "transformer_differential_association"
_ASSOCIATION_SCHEMA_VERSION = 1


@dataclass(frozen=True, slots=True)
class TransformerDifferentialCTAssociation:
    """Resolved, immutable evidence linking one binding and CT to one winding."""

    binding_id: str
    transformer_id: str
    transformer_incarnation_id: str
    winding_side: str
    winding_terminal_role: str
    ct_id: str
    ct_incarnation_id: str
    ct_primary_side: str
    ct_polarity: str
    phase_or_sequence: str
    ct_ratio: float
    current_direction: str

    def __post_init__(self) -> None:
        for name in (
            "binding_id", "transformer_id", "transformer_incarnation_id",
            "winding_terminal_role", "ct_id", "ct_incarnation_id",
            "phase_or_sequence",
        ):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string.")
            object.__setattr__(self, name, value.strip())
        side = self.winding_side.strip().upper()
        if side not in {"HV", "LV"}:
            raise ValueError("winding_side must be HV or LV.")
        object.__setattr__(self, "winding_side", side)
        primary_side = self.ct_primary_side.strip().upper()
        if primary_side not in {"P1", "P2"}:
            raise ValueError("ct_primary_side must be P1 or P2.")
        object.__setattr__(self, "ct_primary_side", primary_side)
        polarity = self.ct_polarity.strip().upper()
        if polarity not in {"P1_P2", "P2_P1"}:
            raise ValueError("ct_polarity must be P1_P2 or P2_P1.")
        object.__setattr__(self, "ct_polarity", polarity)
        direction = self.current_direction.strip().upper()
        if direction not in {"INTO_ZONE", "OUT_OF_ZONE"}:
            raise ValueError("current_direction must be INTO_ZONE or OUT_OF_ZONE.")
        object.__setattr__(self, "current_direction", direction)
        ratio = float(self.ct_ratio)
        if not isfinite(ratio) or ratio <= 0.0:
            raise ValueError("ct_ratio must be finite and positive.")
        object.__setattr__(self, "ct_ratio", ratio)


def resolve_transformer_differential_ct_associations(
    *,
    transformer: Transformer,
    scheme: DifferentialProtectionSchemeConfiguration,
    bindings: Mapping[str, ProtectionMeasurementBinding],
    current_transformers: Mapping[str, CurrentTransformer],
    allow_incomplete: bool = False,
) -> tuple[TransformerDifferentialCTAssociation, ...]:
    """Resolve and validate explicit HV/LV CT membership for a transformer scheme.

    Each binding must carry a versioned `metadata["transformer_differential_association"]`
    mapping with exact transformer/CT incarnation IDs, winding side and CT
    primary side. No association is inferred from names, ordering, proximity,
    CT ratios or vector-group clock position.
    """
    if not isinstance(transformer, Transformer):
        raise TypeError("transformer must be the authoritative Core Transformer.")
    if not isinstance(scheme, DifferentialProtectionSchemeConfiguration):
        raise TypeError("scheme must be DifferentialProtectionSchemeConfiguration.")
    if scheme.protected_object_type != "transformer" or scheme.protected_object_id != transformer.id:
        raise ValueError("Differential scheme does not target the supplied transformer.")
    if not transformer.in_service:
        raise ValueError("Transformer differential association requires an in-service transformer.")
    transformer_incarnation = transformer.equipment_incarnation_id
    if not transformer_incarnation:
        raise ValueError("Transformer identity is legacy-unqualified; an equipment incarnation is required.")
    if not isinstance(bindings, Mapping) or not isinstance(current_transformers, Mapping):
        raise TypeError("bindings and current_transformers must be mappings.")

    winding_roles = {
        "HV": transformer.hv_terminal_role,
        "LV": transformer.lv_terminal_role,
    }
    if any(not isinstance(role, str) or not role.strip() for role in winding_roles.values()):
        raise ValueError("Both transformer HV and LV terminal roles must be explicitly declared.")

    resolved: list[TransformerDifferentialCTAssociation] = []
    seen_cts: set[str] = set()
    phases_by_side: dict[str, set[str]] = {"HV": set(), "LV": set()}
    for binding_id in scheme.measurement_binding_ids:
        binding = bindings.get(binding_id)
        if binding is None and allow_incomplete:
            continue
        if not isinstance(binding, ProtectionMeasurementBinding):
            raise ValueError(f"Missing or invalid transformer differential binding: {binding_id}.")
        if binding.protection_element_id != scheme.protection_element_id:
            raise ValueError(f"Binding {binding_id} belongs to a different Protection element.")
        if binding.measurement_type.strip().lower() != "current":
            raise ValueError(f"Binding {binding_id} is not a current measurement.")
        if binding.source_equipment_id != transformer.id:
            raise ValueError(f"Binding {binding_id} does not identify the protected transformer as its source equipment.")
        endpoint = binding.source_endpoint_reference
        if (
            endpoint.kind is not EndpointReferenceKind.TERMINAL
            or endpoint.equipment_type is None
            or endpoint.equipment_type.value != "transformer"
        ):
            raise ValueError(f"Binding {binding_id} must reference a transformer terminal, not a bus attachment or another equipment type.")

        side = binding.electrical_side.strip().upper()
        if side not in {"HV", "LV"}:
            raise ValueError(f"Binding {binding_id} must explicitly identify HV or LV electrical_side.")
        terminal_role = winding_roles[side]
        if endpoint.terminal_role != terminal_role:
            raise ValueError(f"Binding {binding_id} endpoint role does not match the declared {side} transformer winding terminal role.")

        evidence = binding.metadata.get(_ASSOCIATION_METADATA_KEY)
        if not isinstance(evidence, Mapping):
            raise ValueError(f"Binding {binding_id} lacks versioned transformer differential association evidence.")
        required_keys = {
            "schema_version", "transformer_incarnation_id",
            "ct_incarnation_id", "winding_side", "ct_primary_side",
        }
        if set(evidence) != required_keys or evidence.get("schema_version") != _ASSOCIATION_SCHEMA_VERSION:
            raise ValueError(f"Binding {binding_id} transformer differential association evidence has an unsupported schema.")
        if evidence.get("transformer_incarnation_id") != transformer_incarnation:
            raise ValueError(f"Binding {binding_id} references a stale or different transformer incarnation.")
        if evidence.get("winding_side") != side:
            raise ValueError(f"Binding {binding_id} winding-side evidence disagrees with its explicit electrical_side.")
        primary_side = evidence.get("ct_primary_side")
        if primary_side not in {"P1", "P2"} or binding.instrument_primary_side != primary_side:
            raise ValueError(f"Binding {binding_id} CT primary-side evidence is missing or inconsistent.")
        if not binding.instrument_primary_component_fingerprint:
            raise ValueError(f"Binding {binding_id} lacks its live CT primary topology fingerprint.")

        ct = current_transformers.get(binding.instrument_id)
        if not isinstance(ct, CurrentTransformer) or ct.id != binding.instrument_id:
            raise ValueError(f"Binding {binding_id} does not resolve to its authoritative CurrentTransformer.")
        if not ct.in_service:
            raise ValueError(f"CT {ct.id} is out of service.")
        ct_incarnation = ct.equipment_incarnation_id
        if not ct_incarnation or evidence.get("ct_incarnation_id") != ct_incarnation:
            raise ValueError(f"Binding {binding_id} references a stale or legacy-unqualified CT incarnation.")
        if ct.id in seen_cts:
            raise ValueError(f"CT {ct.id} is assigned more than once in this transformer differential zone.")
        seen_cts.add(ct.id)
        if not isclose(binding.instrument_ratio, ct.ratio, rel_tol=1e-9, abs_tol=0.0):
            raise ValueError(f"Binding {binding_id} instrument ratio does not match the live CT nameplate ratio.")
        phase = binding.phase_or_sequence.strip().upper()
        if phase in phases_by_side[side]:
            raise ValueError(f"Transformer {side} winding has duplicate CT phase membership {phase}.")
        phases_by_side[side].add(phase)
        direction = scheme.current_directions[binding_id]
        resolved.append(TransformerDifferentialCTAssociation(
            binding_id=binding_id,
            transformer_id=transformer.id,
            transformer_incarnation_id=transformer_incarnation,
            winding_side=side,
            winding_terminal_role=terminal_role,
            ct_id=ct.id,
            ct_incarnation_id=ct_incarnation,
            ct_primary_side=primary_side,
            ct_polarity=ct.polarity.value,
            phase_or_sequence=phase,
            ct_ratio=ct.ratio,
            current_direction=direction,
        ))

    if not allow_incomplete:
        if not phases_by_side["HV"] or not phases_by_side["LV"]:
            raise ValueError("Transformer differential zone must explicitly include CT membership on both HV and LV windings.")
        if phases_by_side["HV"] != phases_by_side["LV"]:
            raise ValueError("Transformer HV and LV CT phase membership sets must match exactly.")
    return tuple(resolved)
