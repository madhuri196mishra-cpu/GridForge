"""Transformer family and construction capability profile."""
from __future__ import annotations
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from math import isfinite

from core.model.transformer import Transformer


TRANSFORMER_PROFILE_SCHEMA_VERSION = 1

class TransformerFamily(str, Enum):
    POWER="power"; DISTRIBUTION="distribution"; AUTOTRANSFORMER="autotransformer"
    INSTRUMENT_CURRENT="instrument_current"; INSTRUMENT_POTENTIAL="instrument_potential"
    ISOLATION="isolation"; GROUNDING="grounding"; ZIGZAG="zigzag"
    PHASE_SHIFTING="phase_shifting"; FURNACE="furnace"; RECTIFIER="rectifier"
    CONVERTER="converter"; TRACTION="traction"; HIGH_FREQUENCY="high_frequency"
    TEST="test"; SPECIAL_PURPOSE="special_purpose"

class InsulationSystem(str, Enum):
    MINERAL_OIL="mineral_oil"; NATURAL_ESTER="natural_ester"
    SYNTHETIC_ESTER="synthetic_ester"; SILICONE_FLUID="silicone_fluid"
    DRY_AIR="dry_air"; CAST_RESIN="cast_resin"; GAS_INSULATED="gas_insulated"; OTHER="other"

class CoolingMethod(str, Enum):
    AN="AN"; AF="AF"; ONAN="ONAN"; ONAF="ONAF"; OFAF="OFAF"; OFWF="OFWF"
    ODAF="ODAF"; ODWF="ODWF"; KNAN="KNAN"; KNAF="KNAF"
    NATURAL="natural"; FORCED_AIR="forced_air"; FORCED_LIQUID="forced_liquid"; OTHER="other"

@dataclass(frozen=True, slots=True)
class TransformerProfile:
    """Optional construction/capability data associated with one Core transformer."""
    transformer_id: str
    family: TransformerFamily
    winding_ids: tuple[str, ...]
    insulation: InsulationSystem
    cooling: CoolingMethod
    rated_frequency_hz: float
    minimum_frequency_hz: float | None = None
    maximum_frequency_hz: float | None = None
    has_on_load_tap_changer: bool = False
    has_off_circuit_tap_changer: bool = False
    has_phase_shifting_capability: bool = False
    has_conservator: bool | None = None
    has_gas_relay: bool | None = None
    has_online_dga: bool = False
    has_partial_discharge_monitoring: bool = False
    has_fiber_optic_hotspot_sensors: bool = False
    converter_interface: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.family, TransformerFamily):
            raise TypeError("family must be a TransformerFamily.")
        if not isinstance(self.insulation, InsulationSystem):
            raise TypeError("insulation must be an InsulationSystem.")
        if not isinstance(self.cooling, CoolingMethod):
            raise TypeError("cooling must be a CoolingMethod.")
        if isinstance(self.rated_frequency_hz, bool) or not isinstance(self.rated_frequency_hz, (int, float)):
            raise TypeError("rated_frequency_hz must be numeric.")
        if not isinstance(self.transformer_id, str) or not self.transformer_id or self.transformer_id != self.transformer_id.strip():
            raise ValueError("Transformer profile requires a canonical Core transformer id.")
        boolean_fields = (
            "has_on_load_tap_changer", "has_off_circuit_tap_changer",
            "has_phase_shifting_capability", "has_online_dga",
            "has_partial_discharge_monitoring", "has_fiber_optic_hotspot_sensors",
        )
        for field in boolean_fields:
            if not isinstance(getattr(self, field), bool):
                raise TypeError(f"{field} must be boolean.")
        for field in ("has_conservator", "has_gas_relay"):
            value = getattr(self, field)
            if value is not None and not isinstance(value, bool):
                raise TypeError(f"{field} must be boolean or None.")
        for field in ("minimum_frequency_hz", "maximum_frequency_hz"):
            value = getattr(self, field)
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, (int, float))
            ):
                raise TypeError(f"{field} must be numeric or None.")
        if self.converter_interface is not None and (
            not isinstance(self.converter_interface, str)
            or not self.converter_interface
            or self.converter_interface != self.converter_interface.strip()
        ):
            raise ValueError("converter_interface must be canonical text or None.")
        if isinstance(self.winding_ids, (str, bytes)):
            raise TypeError("winding_ids must be an ordered iterable of canonical strings.")
        raw_windings = tuple(self.winding_ids)
        if any(
            not isinstance(item, str) or not item or item != item.strip()
            for item in raw_windings
        ):
            raise ValueError("winding_ids must contain canonical non-empty strings.")
        windings = raw_windings
        if not windings or any(not item for item in windings):
            raise ValueError("At least one non-empty winding id is required.")
        if len(set(windings)) != len(windings):
            raise ValueError("Transformer winding ids must be unique.")
        object.__setattr__(self, "winding_ids", windings)
        if not isfinite(self.rated_frequency_hz) or self.rated_frequency_hz <= 0:
            raise ValueError("Rated frequency must be finite and positive.")
        low, high = self.minimum_frequency_hz, self.maximum_frequency_hz
        if low is not None and (not isfinite(low) or low <= 0):
            raise ValueError("Minimum operating frequency must be finite and positive.")
        if high is not None and (not isfinite(high) or high <= 0):
            raise ValueError("Maximum operating frequency must be finite and positive.")
        if low is not None and high is not None and low > high:
            raise ValueError("Minimum frequency cannot exceed maximum frequency.")
        if low is not None and self.rated_frequency_hz < low:
            raise ValueError("Rated frequency is below the operating range.")
        if high is not None and self.rated_frequency_hz > high:
            raise ValueError("Rated frequency is above the operating range.")
        if self.family is TransformerFamily.PHASE_SHIFTING and not self.has_phase_shifting_capability:
            raise ValueError("Phase-shifting family requires phase-shifting capability.")
        if self.family is TransformerFamily.CONVERTER and not self.converter_interface:
            raise ValueError("Converter family requires a converter interface.")

    def to_mapping(self) -> dict[str, object]:
        """Return the strict plugin-owned profile persistence representation.

        Project identity and revision lineage belong to the Application
        aggregate; this mapping contains this equipment profile and its
        exact Core winding references.
        """
        return {
            "schema": TRANSFORMER_PROFILE_SCHEMA_VERSION,
            "transformer_id": self.transformer_id,
            "family": self.family.value,
            "winding_ids": list(self.winding_ids),
            "insulation": self.insulation.value,
            "cooling": self.cooling.value,
            "rated_frequency_hz": self.rated_frequency_hz,
            "minimum_frequency_hz": self.minimum_frequency_hz,
            "maximum_frequency_hz": self.maximum_frequency_hz,
            "has_on_load_tap_changer": self.has_on_load_tap_changer,
            "has_off_circuit_tap_changer": self.has_off_circuit_tap_changer,
            "has_phase_shifting_capability": self.has_phase_shifting_capability,
            "has_conservator": self.has_conservator,
            "has_gas_relay": self.has_gas_relay,
            "has_online_dga": self.has_online_dga,
            "has_partial_discharge_monitoring": self.has_partial_discharge_monitoring,
            "has_fiber_optic_hotspot_sensors": self.has_fiber_optic_hotspot_sensors,
            "converter_interface": self.converter_interface,
        }

    @classmethod
    def from_mapping(cls, data: Mapping[str, object]) -> "TransformerProfile":
        """Restore one profile without coercing malformed or unknown fields."""
        if not isinstance(data, Mapping):
            raise TypeError("Transformer profile payload must be a mapping.")
        expected = {
            "schema", "transformer_id", "family", "winding_ids", "insulation",
            "cooling", "rated_frequency_hz", "minimum_frequency_hz",
            "maximum_frequency_hz", "has_on_load_tap_changer",
            "has_off_circuit_tap_changer", "has_phase_shifting_capability",
            "has_conservator", "has_gas_relay", "has_online_dga",
            "has_partial_discharge_monitoring", "has_fiber_optic_hotspot_sensors",
            "converter_interface",
        }
        if set(data) != expected:
            raise ValueError("Transformer profile fields are not canonical.")
        schema = data["schema"]
        if isinstance(schema, bool) or not isinstance(schema, int):
            raise TypeError("Transformer profile schema must be an integer.")
        if schema != TRANSFORMER_PROFILE_SCHEMA_VERSION:
            raise ValueError(f"Unsupported transformer profile schema: {schema!r}.")
        winding_ids = data["winding_ids"]
        if not isinstance(winding_ids, (list, tuple)):
            raise TypeError("Transformer profile winding_ids must be an array.")
        boolean_fields = (
            "has_on_load_tap_changer", "has_off_circuit_tap_changer",
            "has_phase_shifting_capability", "has_online_dga",
            "has_partial_discharge_monitoring", "has_fiber_optic_hotspot_sensors",
        )
        for field in boolean_fields:
            if not isinstance(data[field], bool):
                raise TypeError(f"Transformer profile {field} must be boolean.")
        for field in ("has_conservator", "has_gas_relay"):
            if data[field] is not None and not isinstance(data[field], bool):
                raise TypeError(f"Transformer profile {field} must be boolean or null.")
        for field in ("rated_frequency_hz", "minimum_frequency_hz", "maximum_frequency_hz"):
            value = data[field]
            if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))):
                raise TypeError(f"Transformer profile {field} must be numeric or null.")
        converter_interface = data["converter_interface"]
        if converter_interface is not None and not isinstance(converter_interface, str):
            raise TypeError("Transformer profile converter_interface must be text or null.")
        if not isinstance(data["transformer_id"], str):
            raise TypeError("Transformer profile transformer_id must be text.")
        if any(not isinstance(item, str) for item in winding_ids):
            raise TypeError("Transformer profile winding_ids must contain only text.")
        return cls(
            transformer_id=data["transformer_id"],
            family=TransformerFamily(data["family"]),
            winding_ids=tuple(winding_ids),
            insulation=InsulationSystem(data["insulation"]),
            cooling=CoolingMethod(data["cooling"]),
            rated_frequency_hz=data["rated_frequency_hz"],
            minimum_frequency_hz=data["minimum_frequency_hz"],
            maximum_frequency_hz=data["maximum_frequency_hz"],
            has_on_load_tap_changer=data["has_on_load_tap_changer"],
            has_off_circuit_tap_changer=data["has_off_circuit_tap_changer"],
            has_phase_shifting_capability=data["has_phase_shifting_capability"],
            has_conservator=data["has_conservator"],
            has_gas_relay=data["has_gas_relay"],
            has_online_dga=data["has_online_dga"],
            has_partial_discharge_monitoring=data["has_partial_discharge_monitoring"],
            has_fiber_optic_hotspot_sensors=data["has_fiber_optic_hotspot_sensors"],
            converter_interface=converter_interface,
        )

    @property
    def winding_count(self) -> int:
        return len(self.winding_ids)

    @property
    def is_multiwinding(self) -> bool:
        return self.winding_count > 2

    @property
    def is_liquid_immersed(self) -> bool:
        return self.insulation in {
            InsulationSystem.MINERAL_OIL, InsulationSystem.NATURAL_ESTER,
            InsulationSystem.SYNTHETIC_ESTER, InsulationSystem.SILICONE_FLUID,
        }


def validate_transformer_profile_windings(
    profile: TransformerProfile,
    transformer: Transformer,
) -> tuple[str, ...]:
    """Require plugin profile winding IDs to match the authoritative Core model."""
    if not isinstance(profile, TransformerProfile):
        raise TypeError("profile must be a TransformerProfile.")
    if not isinstance(transformer, Transformer):
        raise TypeError("transformer must be a Core Transformer.")
    if profile.transformer_id != transformer.id:
        raise ValueError("Transformer profile equipment identity does not match the Core Transformer.")
    core_winding_ids = tuple(item.winding_id for item in transformer.windings)
    if tuple(profile.winding_ids) != core_winding_ids:
        raise ValueError(
            "Transformer profile winding_ids must exactly match the ordered canonical Core Transformer winding IDs."
        )
    return core_winding_ids
