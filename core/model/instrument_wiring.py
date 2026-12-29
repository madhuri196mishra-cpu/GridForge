"""Canonical physical instrumentation wiring and signal identity records.

These records are independent of power-network Branch/Cable and of
MeasurementChannel. They contain engineering identity and connectivity only;
canvas geometry and Qt objects are deliberately excluded.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isfinite
from typing import Optional


def _required_text(value: str, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string.")
    return value.strip()


def _optional_text(value: Optional[str], field: str) -> Optional[str]:
    if value is None:
        return None
    if not isinstance(value, str):
        raise TypeError(f"{field} must be a string or None.")
    value = value.strip()
    return value or None


def _positive_int(value: int, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{field} must be a positive integer.")
    return value


_LIFECYCLE_STATUSES = frozenset({"PLANNED", "INSTALLED", "RETIRED", "REPLACED"})
_ACTIVE_LIFECYCLE_STATUSES = frozenset({"PLANNED", "INSTALLED"})


def _lifecycle_status(value: str, field: str = "lifecycle_status") -> str:
    status = _required_text(value, field).upper()
    if status not in _LIFECYCLE_STATUSES:
        raise ValueError(
            f"{field} must be PLANNED, INSTALLED, RETIRED or REPLACED."
        )
    return status


def _non_negative_finite(value: Optional[float], field: str) -> Optional[float]:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be numeric.") from exc
    if not isfinite(number) or number < 0:
        raise ValueError(f"{field} must be finite and non-negative.")
    return number


@dataclass(frozen=True, slots=True)
class WiringTerminalReference:
    """Stable reference to a physical terminal; designation is its visible label."""

    equipment_id: str
    terminal_role: str
    designation: str
    terminal_point_id: Optional[str] = None
    equipment_incarnation_id: Optional[str] = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "equipment_id", _required_text(self.equipment_id, "equipment_id"))
        object.__setattr__(self, "terminal_role", _required_text(self.terminal_role, "terminal_role"))
        object.__setattr__(self, "designation", _required_text(self.designation, "designation"))
        object.__setattr__(self, "terminal_point_id", _optional_text(self.terminal_point_id, "terminal_point_id"))
        object.__setattr__(self, "equipment_incarnation_id", _optional_text(self.equipment_incarnation_id, "equipment_incarnation_id"))

    @property
    def identity(self) -> tuple[str, str]:
        """Backward-compatible equipment/role identity for Core terminals."""
        return self.equipment_id, self.terminal_role

    @property
    def canonical_identity(self) -> tuple[str, str, Optional[str]]:
        """Stable identity including a panel/junction terminal-point ID."""
        return self.equipment_id, self.terminal_role, self.terminal_point_id


class WiringConductorRole(str, Enum):
    SIGNAL = "SIGNAL"
    RETURN = "RETURN"
    SUPPLY = "SUPPLY"
    PROTECTIVE_EARTH = "PROTECTIVE_EARTH"
    SCREEN = "SCREEN"
    DRAIN = "DRAIN"
    ARMOUR = "ARMOUR"
    SPARE = "SPARE"
    RESERVED = "RESERVED"
    COMMUNICATION = "COMMUNICATION"
    OTHER = "OTHER"


class SignalKind(str, Enum):
    ANALOG = "ANALOG"
    DIGITAL = "DIGITAL"
    COMMUNICATION = "COMMUNICATION"
    CURRENT = "CURRENT"
    VOLTAGE = "VOLTAGE"
    TEMPERATURE = "TEMPERATURE"
    CUSTOM = "CUSTOM"


class CarrierKind(str, Enum):
    CABLE_CORE = "CABLE_CORE"
    PANEL_WIRE = "PANEL_WIRE"
    FIBRE = "FIBRE"
    LOGICAL = "LOGICAL"


class TerminalAccessoryKind(str, Enum):
    FIXED_LINK = "FIXED_LINK"
    TEST_DISCONNECT = "TEST_DISCONNECT"
    SHORTING_LINK = "SHORTING_LINK"
    EARTH_LINK = "EARTH_LINK"
    FUSE_LINK = "FUSE_LINK"
    ISOLATING_LINK = "ISOLATING_LINK"
    OTHER = "OTHER"


class TerminalAccessoryState(str, Enum):
    CLOSED = "CLOSED"
    OPEN = "OPEN"
    REMOVED = "REMOVED"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True, slots=True)
class TerminalBlock:
    """Stable panel/junction terminal-block identity, independent of its tag."""

    id: str
    tag: str
    panel_id: str
    location: str
    terminal_count: int
    terminal_type: Optional[str] = None
    manufacturer: Optional[str] = None
    part_number: Optional[str] = None
    revision: int = 1
    lifecycle_status: str = "PLANNED"

    def __post_init__(self) -> None:
        for name in ("id", "tag", "panel_id", "location"):
            object.__setattr__(self, name, _required_text(getattr(self, name), name))
        object.__setattr__(self, "lifecycle_status", _lifecycle_status(self.lifecycle_status))
        object.__setattr__(self, "terminal_count", _positive_int(self.terminal_count, "terminal_count"))
        object.__setattr__(self, "revision", _positive_int(self.revision, "revision"))
        for name in ("terminal_type", "manufacturer", "part_number"):
            object.__setattr__(self, name, _optional_text(getattr(self, name), name))


@dataclass(frozen=True, slots=True)
class TerminalPoint:
    """One stable terminal position within a terminal block."""

    id: str
    terminal_block_id: str
    terminal_number: str
    designation: str
    function: str = "FEED_THROUGH"
    side: Optional[str] = None
    manufacturer_designation: Optional[str] = None
    lifecycle_status: str = "PLANNED"
    revision: int = 1

    def __post_init__(self) -> None:
        for name in ("id", "terminal_block_id", "terminal_number", "designation", "function"):
            object.__setattr__(self, name, _required_text(getattr(self, name), name))
        object.__setattr__(self, "lifecycle_status", _lifecycle_status(self.lifecycle_status))
        object.__setattr__(self, "revision", _positive_int(self.revision, "revision"))
        object.__setattr__(self, "function", self.function.upper())
        for name in ("side", "manufacturer_designation"):
            object.__setattr__(self, name, _optional_text(getattr(self, name), name))


@dataclass(frozen=True, slots=True)
class TerminalAccessory:
    """Explicit terminal accessory and its declared conductive bridge state."""

    id: str
    tag: str
    terminal_block_id: str
    kind: TerminalAccessoryKind
    state: TerminalAccessoryState
    terminal_point_ids: tuple[str, ...]
    conductive_pairs: tuple[tuple[str, str], ...] = ()
    rated_voltage_v: Optional[float] = None
    rated_current_a: Optional[float] = None
    manufacturer: Optional[str] = None
    part_number: Optional[str] = None

    def __post_init__(self) -> None:
        for name in ("id", "tag", "terminal_block_id"):
            object.__setattr__(self, name, _required_text(getattr(self, name), name))
        if not isinstance(self.kind, TerminalAccessoryKind):
            raise TypeError("kind must be a TerminalAccessoryKind.")
        if not isinstance(self.state, TerminalAccessoryState):
            raise TypeError("state must be a TerminalAccessoryState.")
        point_ids = tuple(_required_text(value, "terminal_point_id") for value in self.terminal_point_ids)
        if not point_ids or len(point_ids) != len(set(point_ids)):
            raise ValueError("terminal_point_ids must be non-empty and unique.")
        object.__setattr__(self, "terminal_point_ids", point_ids)
        pairs = []
        for pair in self.conductive_pairs:
            if not isinstance(pair, (tuple, list)) or len(pair) != 2:
                raise TypeError("conductive_pairs must contain two-terminal pairs.")
            first, second = (_required_text(value, "conductive_pair terminal ID") for value in pair)
            if first == second or first not in point_ids or second not in point_ids:
                raise ValueError("conductive pairs must connect two distinct declared accessory terminals.")
            canonical = tuple(sorted((first, second)))
            if canonical in pairs:
                raise ValueError("conductive_pairs cannot contain duplicate terminal pairs.")
            pairs.append(canonical)
        object.__setattr__(self, "conductive_pairs", tuple(pairs))
        if self.kind is not TerminalAccessoryKind.OTHER and not pairs:
            raise ValueError(
                "Terminal accessories other than OTHER require explicit conductive_pairs."
            )
        for name in ("rated_voltage_v", "rated_current_a"):
            object.__setattr__(self, name, _non_negative_finite(getattr(self, name), name))
        for name in ("manufacturer", "part_number"):
            object.__setattr__(self, name, _optional_text(getattr(self, name), name))

    @property
    def active_conductive_pairs(self) -> tuple[tuple[str, str], ...]:
        """Return only explicitly declared bridges whose accessory is CLOSED."""
        if self.state is not TerminalAccessoryState.CLOSED:
            return ()
        return self.conductive_pairs


@dataclass(frozen=True, slots=True)
class CableAssembly:
    """Installed cable identity and declared construction metadata.

    This is an instrumentation/interconnection cable record, not the
    power-flow Cable branch in core.model.cable.
    """

    id: str
    tag: str
    service: str
    core_count: int
    cable_type: Optional[str] = None
    conductor_material: Optional[str] = None
    cross_section_mm2: Optional[float] = None
    rated_voltage_v: Optional[float] = None
    length_m: Optional[float] = None
    from_location: Optional[str] = None
    to_location: Optional[str] = None
    revision: int = 1
    lifecycle_status: str = "PLANNED"

    def __post_init__(self) -> None:
        for field in ("id", "tag", "service"):
            object.__setattr__(self, field, _required_text(getattr(self, field), field))
        object.__setattr__(self, "lifecycle_status", _lifecycle_status(self.lifecycle_status))
        object.__setattr__(self, "core_count", _positive_int(self.core_count, "core_count"))
        for field in ("cable_type", "conductor_material", "from_location", "to_location"):
            object.__setattr__(self, field, _optional_text(getattr(self, field), field))
        for field in ("cross_section_mm2", "rated_voltage_v", "length_m"):
            value = _non_negative_finite(getattr(self, field), field)
            if field == "cross_section_mm2" and value == 0:
                raise ValueError("cross_section_mm2 must be positive when supplied.")
            object.__setattr__(self, field, value)
        object.__setattr__(self, "revision", _positive_int(self.revision, "revision"))


@dataclass(frozen=True, slots=True)
class CableCore:
    """One identifiable conductor/core within a cable assembly."""

    id: str
    cable_id: str
    core_number: int
    role: WiringConductorRole
    terminal_path: tuple[WiringTerminalReference, ...] = ()
    colour: Optional[str] = None
    pair_id: Optional[str] = None
    core_tag: Optional[str] = None
    conductor_material: Optional[str] = None
    thermocouple_type: Optional[str] = None
    thermocouple_polarity: Optional[str] = None
    revision: int = 1
    lifecycle_status: str = "PLANNED"

    def __post_init__(self) -> None:
        for field in ("id", "cable_id"):
            object.__setattr__(self, field, _required_text(getattr(self, field), field))
        object.__setattr__(self, "core_number", _positive_int(self.core_number, "core_number"))
        object.__setattr__(self, "lifecycle_status", _lifecycle_status(self.lifecycle_status))
        if not isinstance(self.role, WiringConductorRole):
            raise TypeError("role must be a WiringConductorRole.")
        path = tuple(self.terminal_path)
        if any(not isinstance(item, WiringTerminalReference) for item in path):
            raise TypeError("terminal_path entries must be WiringTerminalReference values.")
        if len(path) == 1:
            raise ValueError("terminal_path must be empty or contain at least two terminals.")
        if len({item.canonical_identity for item in path}) != len(path):
            raise ValueError("terminal_path must not repeat a terminal.")
        object.__setattr__(self, "terminal_path", path)
        for field in ("colour", "pair_id", "core_tag", "conductor_material", "thermocouple_type", "thermocouple_polarity"):
            object.__setattr__(self, field, _optional_text(getattr(self, field), field))
        if self.thermocouple_type is not None:
            object.__setattr__(self, "thermocouple_type", self.thermocouple_type.upper())
        if self.thermocouple_polarity is not None:
            polarity = self.thermocouple_polarity.upper()
            if polarity not in {"POSITIVE", "NEGATIVE"}:
                raise ValueError("thermocouple_polarity must be POSITIVE or NEGATIVE.")
            object.__setattr__(self, "thermocouple_polarity", polarity)
        if (self.thermocouple_type is None) != (self.thermocouple_polarity is None):
            raise ValueError("thermocouple_type and thermocouple_polarity must be declared together.")
        if self.thermocouple_type is not None and self.conductor_material is None:
            raise ValueError("conductor_material is required for a declared thermocouple conductor.")
        object.__setattr__(self, "revision", _positive_int(self.revision, "revision"))


@dataclass(frozen=True, slots=True)
class PanelWire:
    """Individually identified panel wire, jumper or inter-terminal link."""

    id: str
    tag: str
    role: WiringConductorRole
    terminal_path: tuple[WiringTerminalReference, ...]
    cross_section_mm2: Optional[float] = None
    colour: Optional[str] = None
    conductor_material: Optional[str] = None
    thermocouple_type: Optional[str] = None
    thermocouple_polarity: Optional[str] = None
    thermocouple_cable_designation: Optional[str] = None
    revision: int = 1
    lifecycle_status: str = "PLANNED"

    def __post_init__(self) -> None:
        object.__setattr__(self, "id", _required_text(self.id, "id"))
        object.__setattr__(self, "tag", _required_text(self.tag, "tag"))
        object.__setattr__(self, "lifecycle_status", _lifecycle_status(self.lifecycle_status))
        if not isinstance(self.role, WiringConductorRole):
            raise TypeError("role must be a WiringConductorRole.")
        path = tuple(self.terminal_path)
        if len(path) < 2 or any(not isinstance(item, WiringTerminalReference) for item in path):
            raise ValueError("terminal_path must contain at least two terminal references.")
        if len({item.canonical_identity for item in path}) != len(path):
            raise ValueError("terminal_path must not repeat a terminal.")
        object.__setattr__(self, "terminal_path", path)
        area = _non_negative_finite(self.cross_section_mm2, "cross_section_mm2")
        if area == 0:
            raise ValueError("cross_section_mm2 must be positive when supplied.")
        object.__setattr__(self, "cross_section_mm2", area)
        object.__setattr__(self, "colour", _optional_text(self.colour, "colour"))
        for field in ("conductor_material", "thermocouple_type", "thermocouple_polarity", "thermocouple_cable_designation"):
            object.__setattr__(self, field, _optional_text(getattr(self, field), field))
        if self.thermocouple_cable_designation is not None:
            object.__setattr__(self, "thermocouple_cable_designation", self.thermocouple_cable_designation.upper())
        if self.thermocouple_type is not None:
            object.__setattr__(self, "thermocouple_type", self.thermocouple_type.upper())
        if self.thermocouple_polarity is not None:
            polarity = self.thermocouple_polarity.upper()
            if polarity not in {"POSITIVE", "NEGATIVE"}:
                raise ValueError("thermocouple_polarity must be POSITIVE or NEGATIVE.")
            object.__setattr__(self, "thermocouple_polarity", polarity)
        if (self.thermocouple_type is None) != (self.thermocouple_polarity is None):
            raise ValueError("thermocouple_type and thermocouple_polarity must be declared together.")
        if self.thermocouple_type is not None and self.conductor_material is None:
            raise ValueError("conductor_material is required for a declared thermocouple conductor.")
        object.__setattr__(self, "revision", _positive_int(self.revision, "revision"))


@dataclass(frozen=True, slots=True)
class SignalDefinition:
    """Engineering meaning and designation of a signal, independent of carrier."""

    id: str
    tag: str
    description: str
    kind: SignalKind
    unit: Optional[str] = None
    phase: Optional[str] = None
    measurement_channel_id: Optional[str] = None

    def __post_init__(self) -> None:
        for field in ("id", "tag", "description"):
            object.__setattr__(self, field, _required_text(getattr(self, field), field))
        if not isinstance(self.kind, SignalKind):
            raise TypeError("kind must be a SignalKind.")
        for field in ("unit", "phase", "measurement_channel_id"):
            object.__setattr__(self, field, _optional_text(getattr(self, field), field))


@dataclass(frozen=True, slots=True)
class SignalCarrierBinding:
    """Binds a logical signal to a physical/logical carrier without owning either."""

    id: str
    signal_id: str
    carrier_kind: CarrierKind
    carrier_id: str
    direction: str = "BIDIRECTIONAL"

    def __post_init__(self) -> None:
        for field in ("id", "signal_id", "carrier_id"):
            object.__setattr__(self, field, _required_text(getattr(self, field), field))
        if not isinstance(self.carrier_kind, CarrierKind):
            raise TypeError("carrier_kind must be a CarrierKind.")
        direction = _required_text(self.direction, "direction").upper()
        if direction not in {"SOURCE_TO_SINK", "SINK_TO_SOURCE", "BIDIRECTIONAL"}:
            raise ValueError("direction must be SOURCE_TO_SINK, SINK_TO_SOURCE or BIDIRECTIONAL.")
        object.__setattr__(self, "direction", direction)


class SignalEndpointKind(str, Enum):
    """Logical consumer endpoint kind; the source MeasurementChannel remains on SignalDefinition."""

    CONTROL_INPUT = "CONTROL_INPUT"
    PROTECTION_INPUT = "PROTECTION_INPUT"


@dataclass(frozen=True, slots=True)
class SignalEndpointReference:
    """Exact logical input and its independently identified physical sink terminal.

    CONTROL_INPUT uses owner_id=Control ID, endpoint_id=component ID and
    port=input name. PROTECTION_INPUT uses owner_id=protection element ID,
    endpoint_id=ProtectionMeasurementBinding ID and port=relay-input ID.
    """

    kind: SignalEndpointKind
    endpoint_id: str
    owner_id: str
    port: str
    physical_terminal: WiringTerminalReference

    def __post_init__(self) -> None:
        if not isinstance(self.kind, SignalEndpointKind):
            raise TypeError("kind must be a SignalEndpointKind.")
        for name in ("endpoint_id", "owner_id", "port"):
            object.__setattr__(self, name, _required_text(getattr(self, name), name))
        if not isinstance(self.physical_terminal, WiringTerminalReference):
            raise TypeError("physical_terminal must be a WiringTerminalReference.")

    @property
    def identity(self) -> tuple:
        """Exact endpoint reference including its physical terminal identity."""
        return (
            self.kind.value,
            self.endpoint_id,
            self.owner_id,
            self.port,
            self.physical_terminal.canonical_identity,
        )

    @property
    def logical_identity(self) -> tuple[str, ...]:
        """Consumer identity independent of mutable display labels and binding IDs."""
        if self.kind is SignalEndpointKind.CONTROL_INPUT:
            return self.kind.value, self.owner_id, self.endpoint_id, self.port
        return self.kind.value, self.owner_id, self.port


@dataclass(frozen=True, slots=True)
class SignalEndpointBinding:
    """Binds a signal definition to one existing Control or Protection input."""

    id: str
    signal_id: str
    endpoint: SignalEndpointReference
    direction: str = "SOURCE_TO_SINK"

    def __post_init__(self) -> None:
        object.__setattr__(self, "id", _required_text(self.id, "id"))
        object.__setattr__(self, "signal_id", _required_text(self.signal_id, "signal_id"))
        if not isinstance(self.endpoint, SignalEndpointReference):
            raise TypeError("endpoint must be a SignalEndpointReference.")
        direction = _required_text(self.direction, "direction").upper()
        if direction not in {"SOURCE_TO_SINK", "SINK_TO_SOURCE", "BIDIRECTIONAL"}:
            raise ValueError("direction must be SOURCE_TO_SINK, SINK_TO_SOURCE or BIDIRECTIONAL.")
        object.__setattr__(self, "direction", direction)


@dataclass(frozen=True, slots=True)
class PhysicalConnectionHop:
    """Stable Core identity for one physical terminal-to-terminal connection.

    Hop IDs survive schedule ordering and canvas layout changes. A changed
    route retires/replaces affected hops; tuple indices are never identities.
    """

    id: str
    from_terminal: WiringTerminalReference
    to_terminal: WiringTerminalReference
    carrier_kind: CarrierKind
    carrier_id: str
    revision: int = 1
    lifecycle_status: str = "PLANNED"
    supersedes_hop_id: Optional[str] = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "id", _required_text(self.id, "id"))
        if not isinstance(self.from_terminal, WiringTerminalReference):
            raise TypeError("from_terminal must be a WiringTerminalReference.")
        if not isinstance(self.to_terminal, WiringTerminalReference):
            raise TypeError("to_terminal must be a WiringTerminalReference.")
        if self.from_terminal.canonical_identity == self.to_terminal.canonical_identity:
            raise ValueError("A physical connection hop requires two distinct terminals.")
        if not isinstance(self.carrier_kind, CarrierKind):
            raise TypeError("carrier_kind must be a CarrierKind.")
        if self.carrier_kind not in {CarrierKind.CABLE_CORE, CarrierKind.PANEL_WIRE}:
            raise ValueError("Physical connection hops require a cable-core or panel-wire carrier.")
        object.__setattr__(self, "carrier_id", _required_text(self.carrier_id, "carrier_id"))
        object.__setattr__(self, "revision", _positive_int(self.revision, "revision"))
        object.__setattr__(self, "lifecycle_status", _lifecycle_status(self.lifecycle_status))
        object.__setattr__(self, "supersedes_hop_id", _optional_text(self.supersedes_hop_id, "supersedes_hop_id"))
        if self.supersedes_hop_id == self.id:
            raise ValueError("A physical connection hop cannot supersede itself.")




@dataclass(frozen=True, slots=True)
class WiringTagSeries:
    """Explicit project-defined sequential tag series for one record category."""

    record_kind: str
    prefix: str
    separator: str = ""
    minimum_digits: int = 3
    next_number: int = 1

    def __post_init__(self) -> None:
        kind = _required_text(self.record_kind, "record_kind").upper()
        prefix = _required_text(self.prefix, "prefix")
        if not isinstance(self.separator, str):
            raise TypeError("separator must be a string.")
        if self.separator != self.separator.strip():
            raise ValueError("separator must not contain leading or trailing whitespace.")
        object.__setattr__(self, "record_kind", kind)
        object.__setattr__(self, "prefix", prefix)
        object.__setattr__(self, "minimum_digits", _positive_int(self.minimum_digits, "minimum_digits"))
        object.__setattr__(self, "next_number", _positive_int(self.next_number, "next_number"))

    def format(self, number: int) -> str:
        number = _positive_int(number, "number")
        return self.prefix + self.separator + str(number).zfill(self.minimum_digits)


@dataclass(frozen=True, slots=True)
class WiringTagPolicy:
    """Project-owned tag series; no standard syntax or prefix is assumed."""

    series: tuple[WiringTagSeries, ...] = ()

    def __post_init__(self) -> None:
        values = tuple(self.series)
        if any(not isinstance(item, WiringTagSeries) for item in values):
            raise TypeError("series must contain only WiringTagSeries values.")
        kinds = [item.record_kind for item in values]
        if len(kinds) != len(set(kinds)):
            raise ValueError("Tag policy contains duplicate record_kind series.")
        object.__setattr__(self, "series", values)

    def allocate(
        self, record_kind: str, *, used_tags: tuple[str, ...] | list[str] | set[str] = ()
    ) -> tuple[str, "WiringTagPolicy"]:
        """Return the next unused tag and a new policy with an advanced counter."""
        kind = _required_text(record_kind, "record_kind").upper()
        matches = [item for item in self.series if item.record_kind == kind]
        if len(matches) != 1:
            raise ValueError(f"No unique tag series is configured for {kind!r}.")
        used_values = tuple(used_tags)
        if any(not isinstance(item, str) for item in used_values):
            raise TypeError("used_tags must contain strings.")
        used = {item.strip().casefold() for item in used_values}
        current = matches[0]
        number = current.next_number
        tag = current.format(number)
        while tag.casefold() in used:
            number += 1
            tag = current.format(number)
        advanced = WiringTagSeries(
            record_kind=current.record_kind,
            prefix=current.prefix,
            separator=current.separator,
            minimum_digits=current.minimum_digits,
            next_number=number + 1,
        )
        updated = tuple(advanced if item is current else item for item in self.series)
        return tag, WiringTagPolicy(updated)


class CTSecondaryCircuitState(str, Enum):
    """Declared physical state of an instrument CT secondary circuit."""

    CLOSED = "CLOSED"
    OPEN = "OPEN"
    ISOLATED = "ISOLATED"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True, slots=True)
class CTSecondaryCircuit:
    """Explicit CT S1/S2 secondary wiring and shorting/test arrangement.

    CT ratio, burden, rated current and physical polarity remain authoritative
    on the Core CurrentTransformer. This record only identifies the phase,
    physical secondary routes and the declared shorting/test facility.
    """

    id: str
    ct_id: str
    phase: str
    s1_terminal: WiringTerminalReference
    s2_terminal: WiringTerminalReference
    s1_carrier_ids: tuple[str, ...]
    s2_carrier_ids: tuple[str, ...]
    shorting_accessory_id: str
    shorting_s1_terminal_point_id: str
    shorting_s2_terminal_point_id: str
    secondary_state: CTSecondaryCircuitState = CTSecondaryCircuitState.UNKNOWN
    test_disconnect_accessory_id: Optional[str] = None
    test_disconnect_ct_s1_terminal_point_id: Optional[str] = None
    test_disconnect_ct_s2_terminal_point_id: Optional[str] = None
    test_disconnect_burden_s1_terminal_point_id: Optional[str] = None
    test_disconnect_burden_s2_terminal_point_id: Optional[str] = None

    def __post_init__(self) -> None:
        for name in ("id", "ct_id", "phase", "shorting_accessory_id",
                     "shorting_s1_terminal_point_id", "shorting_s2_terminal_point_id"):
            object.__setattr__(self, name, _required_text(getattr(self, name), name))
        if not isinstance(self.s1_terminal, WiringTerminalReference) or not isinstance(self.s2_terminal, WiringTerminalReference):
            raise TypeError("CT S1/S2 terminals must be WiringTerminalReference values.")
        if (self.s1_terminal.equipment_id, self.s1_terminal.terminal_role) != (self.ct_id, "S1"):
            raise ValueError("CT secondary S1 reference must resolve to the owning CT's S1 terminal.")
        if (self.s2_terminal.equipment_id, self.s2_terminal.terminal_role) != (self.ct_id, "S2"):
            raise ValueError("CT secondary S2 reference must resolve to the owning CT's S2 terminal.")
        if self.s1_terminal.identity == self.s2_terminal.identity:
            raise ValueError("CT secondary S1 and S2 terminals must be distinct.")
        for name in ("s1_carrier_ids", "s2_carrier_ids"):
            values = tuple(_required_text(value, name) for value in getattr(self, name))
            if not values or len(values) != len(set(values)):
                raise ValueError(f"{name} must contain non-empty unique carrier IDs.")
            object.__setattr__(self, name, values)
        if set(self.s1_carrier_ids) & set(self.s2_carrier_ids):
            raise ValueError("CT S1 and S2 routes must not reuse the same physical carrier.")
        if not isinstance(self.secondary_state, CTSecondaryCircuitState):
            raise TypeError("secondary_state must be a CTSecondaryCircuitState.")
        object.__setattr__(self, "test_disconnect_accessory_id",
                           _optional_text(self.test_disconnect_accessory_id, "test_disconnect_accessory_id"))
        test_point_fields = (
            "test_disconnect_ct_s1_terminal_point_id",
            "test_disconnect_ct_s2_terminal_point_id",
            "test_disconnect_burden_s1_terminal_point_id",
            "test_disconnect_burden_s2_terminal_point_id",
        )
        for name in test_point_fields:
            object.__setattr__(self, name, _optional_text(getattr(self, name), name))
        if self.test_disconnect_accessory_id is None:
            if any(getattr(self, name) is not None for name in test_point_fields):
                raise ValueError("CT test-disconnect pole terminal points require test_disconnect_accessory_id.")
        elif any(getattr(self, name) is None for name in test_point_fields):
            raise ValueError(
                "A CT test-disconnect requires explicit CT-side S1/S2 and burden-side S1/S2 terminal-point IDs."
            )
        elif len({getattr(self, name) for name in test_point_fields}) != 4:
            raise ValueError("CT test-disconnect pole terminal-point IDs must be four distinct points.")


class VoltageTransformerKind(str, Enum):
    PT = "PT"
    CVT = "CVT"


class VoltageTransformerSecondaryState(str, Enum):
    IN_SERVICE = "IN_SERVICE"
    ISOLATED = "ISOLATED"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True, slots=True)
class VoltageTransformerSecondaryCircuit:
    """One explicitly routed PT/CVT secondary winding circuit.

    This record describes only the instrument-transformer secondary circuit.
    Primary topology and ratio remain owned by the PT/CVT Core equipment.
    Fuse and single-point earth links are represented by terminal accessories.
    """
    id: str
    transformer_kind: VoltageTransformerKind
    transformer_id: str
    phase: str
    secondary_a_terminal: WiringTerminalReference
    secondary_b_terminal: WiringTerminalReference
    a_carrier_ids: tuple[str, ...]
    b_carrier_ids: tuple[str, ...]
    a_destination_terminal_point_id: str
    b_destination_terminal_point_id: str
    fused_leg: str
    fuse_accessory_id: str
    fuse_input_terminal_point_id: str
    fuse_output_terminal_point_id: str
    earth_accessory_id: str
    earth_secondary_terminal_point_id: str
    earth_pe_terminal_point_id: str
    state: VoltageTransformerSecondaryState = VoltageTransformerSecondaryState.UNKNOWN

    def __post_init__(self) -> None:
        for name in ("id", "transformer_id", "phase", "a_destination_terminal_point_id",
                     "b_destination_terminal_point_id", "fused_leg", "fuse_accessory_id",
                     "fuse_input_terminal_point_id", "fuse_output_terminal_point_id",
                     "earth_accessory_id", "earth_secondary_terminal_point_id",
                     "earth_pe_terminal_point_id"):
            object.__setattr__(self, name, _required_text(getattr(self, name), name))
        # Phase participates in circuit uniqueness and MeasurementChannel
        # matching; normalize at the domain boundary so "a" and "A" cannot
        # become distinct identities for the same physical phase.
        object.__setattr__(self, "phase", self.phase.upper())
        if not isinstance(self.transformer_kind, VoltageTransformerKind):
            raise TypeError("transformer_kind must be a VoltageTransformerKind.")
        if not isinstance(self.state, VoltageTransformerSecondaryState):
            raise TypeError("state must be a VoltageTransformerSecondaryState.")
        expected_roles = (
            ("secondary_a", "secondary_b") if self.transformer_kind is VoltageTransformerKind.PT
            else ("X1", "X2")
        )
        if not isinstance(self.secondary_a_terminal, WiringTerminalReference) or not isinstance(self.secondary_b_terminal, WiringTerminalReference):
            raise TypeError("PT/CVT secondary terminals must be WiringTerminalReference values.")
        for reference, role in zip((self.secondary_a_terminal, self.secondary_b_terminal), expected_roles):
            if (reference.equipment_id, reference.terminal_role) != (self.transformer_id, role):
                raise ValueError(
                    f"{self.transformer_kind.value} secondary terminal must resolve to "
                    f"{self.transformer_id}:{role}."
                )
        if self.secondary_a_terminal.identity == self.secondary_b_terminal.identity:
            raise ValueError("PT/CVT secondary terminals must be distinct.")
        for name in ("a_carrier_ids", "b_carrier_ids"):
            values = tuple(_required_text(value, name) for value in getattr(self, name))
            if not values or len(values) != len(set(values)):
                raise ValueError(f"{name} must contain non-empty unique carrier IDs.")
            object.__setattr__(self, name, values)
        if set(self.a_carrier_ids) & set(self.b_carrier_ids):
            raise ValueError("PT/CVT secondary A and B routes must not reuse physical carriers.")
        object.__setattr__(self, "fused_leg", self.fused_leg.strip().upper())
        if self.fused_leg not in {"A", "B"}:
            raise ValueError("fused_leg must identify exactly one fused secondary leg: A or B.")
        if self.a_destination_terminal_point_id == self.b_destination_terminal_point_id:
            raise ValueError("PT/CVT secondary A and B destination terminal points must be distinct.")
        if len(self.a_carrier_ids if self.fused_leg == "A" else self.b_carrier_ids) < 2:
            raise ValueError("The fused PT/CVT secondary leg must contain carriers on both sides of the fuse link.")
        if self.fuse_input_terminal_point_id == self.fuse_output_terminal_point_id:
            raise ValueError("PT/CVT fuse input and output terminal points must be distinct.")
        if self.earth_secondary_terminal_point_id == self.earth_pe_terminal_point_id:
            raise ValueError("PT/CVT earth link must connect a secondary point to a distinct PE point.")


@dataclass(frozen=True, slots=True)
class InstrumentationWiringFinding:
    """Structured Core finding for a physical instrumentation circuit."""

    code: str
    severity: str
    message: str
    circuit_id: str
    equipment_id: str
    target_kind: str
    target_id: str
    leg: str | None = None
    evidence: tuple[str, ...] = ()
    corrective_action: str = ""

    def __post_init__(self) -> None:
        for name in ("code", "severity", "message", "circuit_id", "equipment_id", "target_kind", "target_id"):
            object.__setattr__(self, name, _required_text(getattr(self, name), name))
        if self.severity not in {"INFO", "WARNING", "ERROR"}:
            raise ValueError("severity must be INFO, WARNING or ERROR.")
        if self.leg is not None and self.leg not in {"A", "B"}:
            raise ValueError("leg must be A, B or None.")
        object.__setattr__(self, "evidence", tuple(_required_text(value, "evidence") for value in self.evidence))
        object.__setattr__(self, "corrective_action", str(self.corrective_action).strip())


@dataclass(frozen=True, slots=True)
class VoltageTransformerSecondaryCircuitDiagnostics:
    """Core validation result for one PT/CVT secondary circuit."""

    circuit_id: str
    transformer_id: str
    status: str
    findings: tuple[InstrumentationWiringFinding, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "circuit_id", _required_text(self.circuit_id, "circuit_id"))
        object.__setattr__(self, "transformer_id", _required_text(self.transformer_id, "transformer_id"))
        if self.status not in {"HEALTHY", "ISOLATED", "INVALID", "UNKNOWN"}:
            raise ValueError("status must be HEALTHY, ISOLATED, INVALID or UNKNOWN.")
        findings = tuple(self.findings)
        if any(not isinstance(item, InstrumentationWiringFinding) for item in findings):
            raise TypeError("findings must contain InstrumentationWiringFinding values.")
        object.__setattr__(self, "findings", findings)


@dataclass(frozen=True, slots=True)
class InstrumentationWiringInventory:
    """Validated project-level snapshot of instrumentation wiring records.

    This aggregate enforces cross-record identity and ownership invariants.
    Persistence and controlled mutation remain Application responsibilities.
    """

    cables: tuple[CableAssembly, ...] = ()
    cores: tuple[CableCore, ...] = ()
    panel_wires: tuple[PanelWire, ...] = ()
    signals: tuple[SignalDefinition, ...] = ()
    signal_bindings: tuple[SignalCarrierBinding, ...] = ()
    connection_hops: tuple[PhysicalConnectionHop, ...] = ()
    tag_policy: WiringTagPolicy = WiringTagPolicy()
    terminal_blocks: tuple[TerminalBlock, ...] = ()
    terminal_points: tuple[TerminalPoint, ...] = ()
    terminal_accessories: tuple[TerminalAccessory, ...] = ()
    endpoint_bindings: tuple[SignalEndpointBinding, ...] = ()
    ct_secondary_circuits: tuple[CTSecondaryCircuit, ...] = ()
    voltage_transformer_secondary_circuits: tuple[VoltageTransformerSecondaryCircuit, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.tag_policy, WiringTagPolicy):
            raise TypeError("tag_policy must be a WiringTagPolicy.")
        collections = (
            ("cables", self.cables, CableAssembly),
            ("cores", self.cores, CableCore),
            ("panel_wires", self.panel_wires, PanelWire),
            ("signals", self.signals, SignalDefinition),
            ("signal_bindings", self.signal_bindings, SignalCarrierBinding),
            ("endpoint_bindings", self.endpoint_bindings, SignalEndpointBinding),
            ("connection_hops", self.connection_hops, PhysicalConnectionHop),
            ("terminal_blocks", self.terminal_blocks, TerminalBlock),
            ("terminal_points", self.terminal_points, TerminalPoint),
            ("terminal_accessories", self.terminal_accessories, TerminalAccessory),
            ("ct_secondary_circuits", self.ct_secondary_circuits, CTSecondaryCircuit),
            ("voltage_transformer_secondary_circuits", self.voltage_transformer_secondary_circuits, VoltageTransformerSecondaryCircuit),
        )
        for name, values, expected_type in collections:
            values = tuple(values)
            if any(not isinstance(value, expected_type) for value in values):
                raise TypeError(f"{name} must contain only {expected_type.__name__} records.")
            object.__setattr__(self, name, values)
            ids = [value.id for value in values]
            if len(ids) != len(set(ids)):
                raise ValueError(f"{name} contains duplicate stable IDs.")

        all_ids = [
            record.id
            for _, values, _ in collections
            for record in values
        ]
        if len(all_ids) != len(set(all_ids)):
            raise ValueError("Instrumentation wiring records must have globally unique stable IDs.")

        tagged_records = (
            *((item.tag, "cable") for item in self.cables),
            *((item.core_tag, "cable core") for item in self.cores if item.core_tag is not None),
            *((item.tag, "panel wire") for item in self.panel_wires),
            *((item.tag, "signal") for item in self.signals),
            *((item.tag, "terminal block") for item in self.terminal_blocks),
            *((item.tag, "terminal accessory") for item in self.terminal_accessories),
        )
        seen_tags: dict[str, tuple[str, str]] = {}
        for tag, label in tagged_records:
            normalized = tag.strip().casefold()
            if normalized in seen_tags:
                previous_tag, previous_label = seen_tags[normalized]
                raise ValueError(
                    f"Duplicate project wiring tag {tag!r} ({label}); "
                    f"already assigned to {previous_tag!r} ({previous_label})."
                )
            seen_tags[normalized] = (tag, label)

        channel_ids = [
            item.measurement_channel_id for item in self.signals
            if item.measurement_channel_id is not None
        ]
        if len(channel_ids) != len(set(channel_ids)):
            raise ValueError("A MeasurementChannel may be associated with only one instrumentation signal.")

        cable_by_id = {item.id: item for item in self.cables}
        core_numbers: set[tuple[str, int]] = set()
        for core in self.cores:
            cable = cable_by_id.get(core.cable_id)
            if cable is None:
                raise ValueError(f"Cable core '{core.id}' references missing cable '{core.cable_id}'.")
            if core.core_number > cable.core_count:
                raise ValueError(f"Cable core '{core.id}' exceeds cable '{cable.id}' core_count.")
            key = (core.cable_id, core.core_number)
            if key in core_numbers:
                raise ValueError(f"Cable '{core.cable_id}' has duplicate core number {core.core_number}.")
            core_numbers.add(key)

        core_by_id = {item.id: item for item in self.cores}
        wire_by_id = {item.id: item for item in self.panel_wires}
        hop_by_id = {item.id: item for item in self.connection_hops}
        for hop in self.connection_hops:
            carrier = core_by_id.get(hop.carrier_id) if hop.carrier_kind is CarrierKind.CABLE_CORE else wire_by_id.get(hop.carrier_id)
            if carrier is None:
                raise ValueError(
                    f"Physical connection hop '{hop.id}' references missing "
                    f"{hop.carrier_kind.value.lower()} '{hop.carrier_id}'."
                )
            if (
                carrier.lifecycle_status not in _ACTIVE_LIFECYCLE_STATUSES
                and hop.lifecycle_status in _ACTIVE_LIFECYCLE_STATUSES
            ):
                raise ValueError(
                    f"Physical connection hop '{hop.id}' cannot remain active because "
                    f"carrier '{carrier.id}' is {carrier.lifecycle_status}."
                )
            path = carrier.terminal_path
            pair = (hop.from_terminal.canonical_identity, hop.to_terminal.canonical_identity)
            adjacent_pairs = {
                (path[index].canonical_identity, path[index + 1].canonical_identity)
                for index in range(len(path) - 1)
            }
            if hop.lifecycle_status in {"PLANNED", "INSTALLED"} and pair not in adjacent_pairs and pair[::-1] not in adjacent_pairs:
                raise ValueError(
                    f"Active physical connection hop '{hop.id}' endpoints are not an adjacent "
                    "segment of its carrier terminal path."
                )
            if hop.supersedes_hop_id is not None:
                predecessor = hop_by_id.get(hop.supersedes_hop_id)
                if predecessor is None:
                    raise ValueError(
                        f"Physical connection hop '{hop.id}' supersedes missing hop "
                        f"'{hop.supersedes_hop_id}'."
                    )
                if (
                    predecessor.carrier_kind is not hop.carrier_kind
                    or predecessor.carrier_id != hop.carrier_id
                ):
                    raise ValueError(
                        f"Physical connection hop '{hop.id}' can supersede only a hop "
                        "from the same carrier."
                    )
                if predecessor.lifecycle_status != "REPLACED":
                    raise ValueError(
                        f"Superseded physical connection hop '{predecessor.id}' "
                        "must have REPLACED lifecycle status."
                    )

        superseded_hop_ids = [
            hop.supersedes_hop_id
            for hop in self.connection_hops
            if hop.supersedes_hop_id is not None
        ]
        if len(superseded_hop_ids) != len(set(superseded_hop_ids)):
            raise ValueError(
                "A physical connection hop can have only one direct replacement."
            )

        for hop in self.connection_hops:
            visited = {hop.id}
            predecessor_id = hop.supersedes_hop_id
            while predecessor_id is not None:
                if predecessor_id in visited:
                    raise ValueError("Physical connection hop replacement lineage cannot contain cycles.")
                visited.add(predecessor_id)
                predecessor_id = hop_by_id[predecessor_id].supersedes_hop_id


        signal_ids = {item.id for item in self.signals}
        carrier_ids = (
            {item.id for item in self.cores}
            | {item.id for item in self.panel_wires}
        )
        for binding in self.signal_bindings:
            if binding.signal_id not in signal_ids:
                raise ValueError(f"Signal binding '{binding.id}' references missing signal '{binding.signal_id}'.")
            if binding.carrier_kind is CarrierKind.CABLE_CORE and binding.carrier_id not in {item.id for item in self.cores}:
                raise ValueError(f"Signal binding '{binding.id}' references missing cable core '{binding.carrier_id}'.")
            if binding.carrier_kind is CarrierKind.PANEL_WIRE and binding.carrier_id not in {item.id for item in self.panel_wires}:
                raise ValueError(f"Signal binding '{binding.id}' references missing panel wire '{binding.carrier_id}'.")
            physical_carrier = (
                next((item for item in self.cores if item.id == binding.carrier_id), None)
                if binding.carrier_kind is CarrierKind.CABLE_CORE
                else next((item for item in self.panel_wires if item.id == binding.carrier_id), None)
                if binding.carrier_kind is CarrierKind.PANEL_WIRE else None
            )
            if physical_carrier is not None and physical_carrier.lifecycle_status not in _ACTIVE_LIFECYCLE_STATUSES:
                raise ValueError(
                    f"Signal binding '{binding.id}' cannot reference {physical_carrier.lifecycle_status.lower()} "
                    f"physical carrier '{physical_carrier.id}'."
                )
            if binding.carrier_kind in {CarrierKind.FIBRE, CarrierKind.LOGICAL} and binding.carrier_id in carrier_ids:
                raise ValueError(
                    f"Signal binding '{binding.id}' reuses a physical core/wire ID "
                    "for a different carrier kind."
                )

        endpoint_identities: set[tuple[str, ...]] = set()
        for binding in self.endpoint_bindings:
            if binding.signal_id not in signal_ids:
                raise ValueError(
                    f"Signal endpoint binding '{binding.id}' references missing signal '{binding.signal_id}'."
                )
            identity = binding.endpoint.logical_identity
            if identity in endpoint_identities:
                raise ValueError(
                    f"Logical signal endpoint {identity!r} is bound more than once."
                )
            endpoint_identities.add(identity)

        terminal_blocks_by_id = {item.id: item for item in self.terminal_blocks}
        terminal_points_by_id = {item.id: item for item in self.terminal_points}
        terminal_numbers: set[tuple[str, str]] = set()
        terminal_designations: set[tuple[str, str]] = set()
        terminal_point_counts: dict[str, int] = {}
        for point in self.terminal_points:
            block = terminal_blocks_by_id.get(point.terminal_block_id)
            if block is None:
                raise ValueError(
                    f"Terminal point '{point.id}' references missing terminal block '{point.terminal_block_id}'."
                )
            if (
                block.lifecycle_status not in _ACTIVE_LIFECYCLE_STATUSES
                and point.lifecycle_status in _ACTIVE_LIFECYCLE_STATUSES
            ):
                raise ValueError(
                    f"Terminal point '{point.id}' cannot be active while terminal block "
                    f"'{block.id}' is {block.lifecycle_status}."
                )
            if block.lifecycle_status == "PLANNED" and point.lifecycle_status == "INSTALLED":
                raise ValueError(
                    f"Terminal point '{point.id}' cannot be INSTALLED while terminal block "
                    f"'{block.id}' is still PLANNED."
                )
            # Retired/replaced terminal points remain in the inventory as history.
            # Capacity and designation uniqueness apply to the current active positions.
            if point.lifecycle_status not in _ACTIVE_LIFECYCLE_STATUSES:
                continue
            terminal_point_counts[block.id] = terminal_point_counts.get(block.id, 0) + 1
            if terminal_point_counts[block.id] > block.terminal_count:
                raise ValueError(
                    f"Terminal block '{block.id}' has more active terminal points than its declared terminal_count."
                )
            number_key = (point.terminal_block_id, point.terminal_number)
            designation_key = (point.terminal_block_id, point.designation)
            if number_key in terminal_numbers:
                raise ValueError(
                    f"Terminal block '{block.id}' has duplicate active terminal number {point.terminal_number!r}."
                )
            if designation_key in terminal_designations:
                raise ValueError(
                    f"Terminal block '{block.id}' has duplicate active terminal designation {point.designation!r}."
                )
            terminal_numbers.add(number_key)
            terminal_designations.add(designation_key)

        references = (
            [ref for core in self.cores for ref in core.terminal_path]
            + [ref for wire in self.panel_wires for ref in wire.terminal_path]
            # Retired hops are immutable history snapshots. Their endpoint
            # terminal points may have been removed/replaced in the live
            # inventory, so only active hops participate in live ownership
            # validation.
            + [
                ref
                for hop in self.connection_hops
                if hop.lifecycle_status in {"PLANNED", "INSTALLED"}
                for ref in (hop.from_terminal, hop.to_terminal)
            ]
            + [binding.endpoint.physical_terminal for binding in self.endpoint_bindings]
        )
        for reference in references:
            if reference.terminal_point_id is None:
                if reference.equipment_id in terminal_blocks_by_id:
                    raise ValueError(
                        f"Terminal reference to terminal block '{reference.equipment_id}' must include terminal_point_id."
                    )
                continue
            point = terminal_points_by_id.get(reference.terminal_point_id)
            if point is None:
                raise ValueError(
                    f"Terminal reference points to missing terminal point '{reference.terminal_point_id}'."
                )
            if (
                point.terminal_block_id != reference.equipment_id
                or point.terminal_number != reference.terminal_role
                or point.designation != reference.designation
            ):
                raise ValueError(
                    f"Terminal reference '{reference.terminal_point_id}' does not match its canonical terminal point record."
                )
            block = terminal_blocks_by_id.get(reference.equipment_id)
            if block is None:
                raise ValueError(
                    f"Terminal reference '{reference.terminal_point_id}' has no canonical terminal block."
                )
            if block.lifecycle_status not in _ACTIVE_LIFECYCLE_STATUSES:
                raise ValueError(
                    f"Terminal reference '{reference.terminal_point_id}' belongs to non-active "
                    f"terminal block '{block.id}'."
                )
            if point.lifecycle_status not in _ACTIVE_LIFECYCLE_STATUSES:
                raise ValueError(
                    f"Terminal reference '{reference.terminal_point_id}' points to a non-active terminal point."
                )

        for accessory in self.terminal_accessories:
            block = terminal_blocks_by_id.get(accessory.terminal_block_id)
            if block is None:
                raise ValueError(
                    f"Terminal accessory '{accessory.id}' references missing terminal block '{accessory.terminal_block_id}'."
                )
            if any(point_id not in terminal_points_by_id for point_id in accessory.terminal_point_ids):
                raise ValueError(f"Terminal accessory '{accessory.id}' references a missing terminal point.")
            accessory_points = tuple(
                terminal_points_by_id[point_id] for point_id in accessory.terminal_point_ids
            )
            if any(point.terminal_block_id != accessory.terminal_block_id for point in accessory_points):
                raise ValueError(f"Terminal accessory '{accessory.id}' references a terminal point from another block.")
            if accessory.state is not TerminalAccessoryState.REMOVED:
                if block.lifecycle_status not in _ACTIVE_LIFECYCLE_STATUSES:
                    raise ValueError(
                        f"Terminal accessory '{accessory.id}' must be REMOVED before its terminal block is retired or replaced."
                    )
                if any(point.lifecycle_status not in _ACTIVE_LIFECYCLE_STATUSES for point in accessory_points):
                    raise ValueError(
                        f"Terminal accessory '{accessory.id}' must be REMOVED before any referenced terminal point is retired or replaced."
                    )


        carrier_by_id = {item.id: item for item in self.cores}
        carrier_by_id.update({item.id: item for item in self.panel_wires})
        accessory_by_id = {item.id: item for item in self.terminal_accessories}
        point_by_id = {item.id: item for item in self.terminal_points}
        vt_circuits: set[tuple[str, str]] = set()
        for circuit in self.voltage_transformer_secondary_circuits:
            key = (circuit.transformer_id, circuit.phase)
            if key in vt_circuits:
                raise ValueError(
                    f"Voltage transformer '{circuit.transformer_id}' has duplicate secondary circuit phase '{circuit.phase}'."
                )
            vt_circuits.add(key)
            for route_name, carrier_ids, source_terminal, destination_point_id in (
                ("A", circuit.a_carrier_ids, circuit.secondary_a_terminal, circuit.a_destination_terminal_point_id),
                ("B", circuit.b_carrier_ids, circuit.secondary_b_terminal, circuit.b_destination_terminal_point_id),
            ):
                route = [carrier_by_id.get(carrier_id) for carrier_id in carrier_ids]
                if any(carrier is None for carrier in route):
                    missing = next(carrier_id for carrier_id, carrier in zip(carrier_ids, route) if carrier is None)
                    raise ValueError(f"PT/CVT secondary circuit '{circuit.id}' references missing carrier '{missing}'.")
                if any(carrier.lifecycle_status not in _ACTIVE_LIFECYCLE_STATUSES for carrier in route):
                    raise ValueError(f"PT/CVT secondary circuit '{circuit.id}' route {route_name} references an inactive carrier.")
                if any(carrier.role not in {WiringConductorRole.SIGNAL, WiringConductorRole.RETURN} for carrier in route):
                    raise ValueError(f"PT/CVT secondary circuit '{circuit.id}' route {route_name} must use SIGNAL or RETURN conductors.")
                if any(len(carrier.terminal_path) < 2 for carrier in route):
                    raise ValueError(f"PT/CVT secondary circuit '{circuit.id}' route {route_name} contains an incomplete carrier path.")
                first = route[0].terminal_path
                if source_terminal.canonical_identity not in {first[0].canonical_identity, first[-1].canonical_identity}:
                    raise ValueError(f"PT/CVT secondary route {route_name} '{circuit.id}' does not start at its exact transformer winding terminal.")
                fuse_used = False
                fuse_pair = tuple(sorted((circuit.fuse_input_terminal_point_id, circuit.fuse_output_terminal_point_id)))
                for left, right in zip(route, route[1:]):
                    left_ends = {left.terminal_path[0].canonical_identity, left.terminal_path[-1].canonical_identity}
                    right_ends = {right.terminal_path[0].canonical_identity, right.terminal_path[-1].canonical_identity}
                    if left_ends.intersection(right_ends):
                        continue
                    left_points = {item.terminal_point_id for item in (left.terminal_path[0], left.terminal_path[-1])}
                    right_points = {item.terminal_point_id for item in (right.terminal_path[0], right.terminal_path[-1])}
                    input_point, output_point = (
                        circuit.fuse_input_terminal_point_id, circuit.fuse_output_terminal_point_id
                    )
                    fuse_crosses_gap = (
                        (input_point in left_points and output_point in right_points)
                        or (output_point in left_points and input_point in right_points)
                    )
                    if route_name == circuit.fused_leg and not fuse_used and fuse_crosses_gap:
                        fuse_used = True
                        continue
                    raise ValueError(f"PT/CVT secondary route {route_name} '{circuit.id}' is discontinuous between physical carriers.")
                final = route[-1].terminal_path
                if destination_point_id not in {final[0].terminal_point_id, final[-1].terminal_point_id}:
                    raise ValueError(f"PT/CVT secondary route {route_name} '{circuit.id}' does not terminate at its declared terminal point.")
                if route_name == circuit.fused_leg and not fuse_used:
                    raise ValueError(f"PT/CVT secondary route {route_name} '{circuit.id}' does not physically traverse its declared fuse-link points.")
            for carrier_id in circuit.a_carrier_ids + circuit.b_carrier_ids:
                carrier = carrier_by_id.get(carrier_id)
                if carrier is None:
                    raise ValueError(
                        f"PT/CVT secondary circuit '{circuit.id}' references missing carrier '{carrier_id}'."
                    )
                if carrier.lifecycle_status not in _ACTIVE_LIFECYCLE_STATUSES:
                    raise ValueError(
                        f"PT/CVT secondary circuit '{circuit.id}' references inactive physical carrier '{carrier_id}'."
                    )
                if carrier.role not in {WiringConductorRole.SIGNAL, WiringConductorRole.RETURN}:
                    raise ValueError(
                        f"PT/CVT secondary carrier '{carrier_id}' must use SIGNAL or RETURN conductor role."
                    )
                if len(carrier.terminal_path) < 2:
                    raise ValueError(
                        f"PT/CVT secondary carrier '{carrier_id}' has no complete terminal path."
                    )
            fuse = accessory_by_id.get(circuit.fuse_accessory_id)
            if fuse is None or fuse.kind is not TerminalAccessoryKind.FUSE_LINK:
                raise ValueError(f"PT/CVT secondary circuit '{circuit.id}' requires a registered FUSE_LINK accessory.")
            fuse_pair = tuple(sorted((circuit.fuse_input_terminal_point_id, circuit.fuse_output_terminal_point_id)))
            if fuse_pair not in fuse.conductive_pairs:
                raise ValueError(
                    f"PT/CVT secondary circuit '{circuit.id}' fuse accessory must explicitly bridge its declared input/output points."
                )
            earth = accessory_by_id.get(circuit.earth_accessory_id)
            if earth is None or earth.kind is not TerminalAccessoryKind.EARTH_LINK:
                raise ValueError(f"PT/CVT secondary circuit '{circuit.id}' requires one registered EARTH_LINK accessory.")
            earth_pair = tuple(sorted((circuit.earth_secondary_terminal_point_id, circuit.earth_pe_terminal_point_id)))
            if earth_pair not in earth.conductive_pairs:
                raise ValueError(
                    f"PT/CVT secondary circuit '{circuit.id}' earth accessory must explicitly bridge its secondary and PE points."
                )
            if circuit.fuse_accessory_id == circuit.earth_accessory_id:
                raise ValueError("PT/CVT fuse and earth functions must use distinct terminal accessories.")
            if circuit.earth_secondary_terminal_point_id not in {
                circuit.a_destination_terminal_point_id, circuit.b_destination_terminal_point_id
            }:
                raise ValueError("PT/CVT single-point earth must be connected to exactly one declared secondary destination point.")
            if point_by_id.get(circuit.earth_pe_terminal_point_id) is None or point_by_id[circuit.earth_pe_terminal_point_id].function.upper() not in {
                "PE", "PROTECTIVE_EARTH", "EARTH"
            }:
                raise ValueError("PT/CVT earth link destination must be an explicitly designated protective-earth terminal point.")
            duplicate_earths = [
                item.id for item in self.terminal_accessories
                if item.kind is TerminalAccessoryKind.EARTH_LINK
                and item.id != circuit.earth_accessory_id
                and circuit.earth_secondary_terminal_point_id in item.terminal_point_ids
            ]
            if duplicate_earths:
                raise ValueError(
                    f"PT/CVT secondary circuit '{circuit.id}' has more than one declared earth link at its secondary point: "
                    + ", ".join(duplicate_earths)
                )
            accessory_point_ids = (
                circuit.fuse_input_terminal_point_id, circuit.fuse_output_terminal_point_id,
                circuit.earth_secondary_terminal_point_id, circuit.earth_pe_terminal_point_id,
            )
            if any(point_id not in point_by_id for point_id in accessory_point_ids):
                raise ValueError(f"PT/CVT secondary circuit '{circuit.id}' references a missing terminal point.")
            for accessory, pair in ((fuse, fuse_pair), (earth, earth_pair)):
                if any(point_by_id[point_id].terminal_block_id != accessory.terminal_block_id for point_id in pair):
                    raise ValueError(
                        f"PT/CVT secondary circuit '{circuit.id}' accessory points must belong to their accessory terminal block."
                    )
            if circuit.state is VoltageTransformerSecondaryState.IN_SERVICE:
                if fuse.state is not TerminalAccessoryState.CLOSED:
                    raise ValueError(f"PT/CVT secondary circuit '{circuit.id}' is IN_SERVICE with its fuse link not CLOSED.")
                if earth.state is not TerminalAccessoryState.CLOSED:
                    raise ValueError(
                        f"PT/CVT secondary circuit '{circuit.id}' requires its declared single-point secondary earth link CLOSED while IN_SERVICE."
                    )
            elif circuit.state is VoltageTransformerSecondaryState.ISOLATED:
                if fuse.state is not TerminalAccessoryState.OPEN:
                    raise ValueError(f"PT/CVT secondary circuit '{circuit.id}' is ISOLATED but its fuse link is not OPEN.")
            elif circuit.state is VoltageTransformerSecondaryState.UNKNOWN:
                raise ValueError(f"PT/CVT secondary circuit '{circuit.id}' has UNKNOWN service state.")
        ct_phases: set[tuple[str, str]] = set()
        for circuit in self.ct_secondary_circuits:
            phase_key = (circuit.ct_id, circuit.phase)
            if phase_key in ct_phases:
                raise ValueError(f"CT '{circuit.ct_id}' has duplicate secondary circuit phase '{circuit.phase}'.")
            ct_phases.add(phase_key)
            for carrier_id in circuit.s1_carrier_ids + circuit.s2_carrier_ids:
                if carrier_id not in carrier_by_id:
                    raise ValueError(f"CT secondary circuit '{circuit.id}' references missing carrier '{carrier_id}'.")
                carrier = carrier_by_id[carrier_id]
                if carrier.lifecycle_status not in _ACTIVE_LIFECYCLE_STATUSES:
                    raise ValueError(
                        f"CT secondary circuit '{circuit.id}' references {carrier.lifecycle_status.lower()} "
                        f"physical carrier '{carrier_id}'; reconcile the CT circuit before retiring or replacing it."
                    )
                if carrier.role not in {WiringConductorRole.SIGNAL, WiringConductorRole.RETURN}:
                    raise ValueError(
                        f"CT secondary circuit '{circuit.id}' carrier '{carrier_id}' has conductor role "
                        f"{carrier.role.value}; only SIGNAL or RETURN conductors may form an S1/S2 route."
                    )
            for route_name, carrier_ids, source_terminal, target_point_id in (
                ("S1", circuit.s1_carrier_ids, circuit.s1_terminal, circuit.shorting_s1_terminal_point_id),
                ("S2", circuit.s2_carrier_ids, circuit.s2_terminal, circuit.shorting_s2_terminal_point_id),
            ):
                route = [carrier_by_id[item] for item in carrier_ids]
                if any(len(carrier.terminal_path) < 2 for carrier in route):
                    raise ValueError(f"CT secondary {route_name} route '{circuit.id}' contains a carrier without a complete terminal path.")
                first_path = route[0].terminal_path
                if source_terminal.canonical_identity not in {
                    first_path[0].canonical_identity, first_path[-1].canonical_identity
                }:
                    raise ValueError(f"CT secondary {route_name} route '{circuit.id}' must start at an endpoint of its exact CT terminal.")
                for left, right in zip(route, route[1:]):
                    left_ends = {left.terminal_path[0].canonical_identity, left.terminal_path[-1].canonical_identity}
                    right_ends = {right.terminal_path[0].canonical_identity, right.terminal_path[-1].canonical_identity}
                    if not left_ends.intersection(right_ends):
                        raise ValueError(f"CT secondary {route_name} carrier chain '{circuit.id}' is discontinuous.")
                final_path = route[-1].terminal_path
                if not any(
                    reference.terminal_point_id == target_point_id
                    for reference in (final_path[0], final_path[-1])
                ):
                    raise ValueError(
                        f"CT secondary {route_name} route '{circuit.id}' does not terminate at its declared shorting-link terminal point."
                    )
            accessory = accessory_by_id.get(circuit.shorting_accessory_id)
            if accessory is None or accessory.kind is not TerminalAccessoryKind.SHORTING_LINK:
                raise ValueError(f"CT secondary circuit '{circuit.id}' requires a registered SHORTING_LINK accessory.")
            short_pair = tuple(sorted((circuit.shorting_s1_terminal_point_id, circuit.shorting_s2_terminal_point_id)))
            if short_pair not in accessory.conductive_pairs:
                raise ValueError(f"CT secondary circuit '{circuit.id}' shorting accessory does not explicitly bridge its declared S1/S2 points.")
            if any(point_id not in point_by_id for point_id in short_pair):
                raise ValueError(f"CT secondary circuit '{circuit.id}' shorting arrangement references a missing terminal point.")
            if any(point_by_id[point_id].terminal_block_id != accessory.terminal_block_id for point_id in short_pair):
                raise ValueError(f"CT secondary circuit '{circuit.id}' shorting points must belong to the accessory terminal block.")
            if circuit.test_disconnect_accessory_id is not None:
                test_accessory = accessory_by_id.get(circuit.test_disconnect_accessory_id)
                if test_accessory is None or test_accessory.kind is not TerminalAccessoryKind.TEST_DISCONNECT:
                    raise ValueError(f"CT secondary circuit '{circuit.id}' references an invalid test-disconnect accessory.")
                ct_s1 = circuit.test_disconnect_ct_s1_terminal_point_id
                ct_s2 = circuit.test_disconnect_ct_s2_terminal_point_id
                burden_s1 = circuit.test_disconnect_burden_s1_terminal_point_id
                burden_s2 = circuit.test_disconnect_burden_s2_terminal_point_id
                pole_points = (ct_s1, ct_s2, burden_s1, burden_s2)
                if set(pole_points) - set(test_accessory.terminal_point_ids):
                    raise ValueError(
                        f"CT secondary circuit '{circuit.id}' test-disconnect poles must all belong to "
                        "the registered test-disconnect accessory."
                    )
                expected_poles = {
                    tuple(sorted((ct_s1, burden_s1))),
                    tuple(sorted((ct_s2, burden_s2))),
                }
                if expected_poles - set(test_accessory.conductive_pairs):
                    raise ValueError(
                        f"CT secondary circuit '{circuit.id}' test-disconnect accessory must explicitly "
                        "bridge CT-side S1 to burden-side S1 and CT-side S2 to burden-side S2."
                    )
                if any(point_by_id[point_id].terminal_block_id != test_accessory.terminal_block_id for point_id in pole_points):
                    raise ValueError(
                        f"CT secondary circuit '{circuit.id}' test-disconnect poles must belong to the accessory terminal block."
                    )
                if ct_s1 != circuit.shorting_s1_terminal_point_id or ct_s2 != circuit.shorting_s2_terminal_point_id:
                    raise ValueError(
                        f"CT secondary circuit '{circuit.id}' shorting link must bridge the CT-side S1/S2 test-disconnect poles."
                    )

    def diagnose_voltage_transformer_secondary_circuits(
        self,
    ) -> tuple[VoltageTransformerSecondaryCircuitDiagnostics, ...]:
        """Return structured hop/accessory-state findings for PT/CVT circuits.

        Inventory construction already enforces carrier ownership, ordered route
        continuity, fuse/earth conductive pairs and service-state constraints.
        This read-only diagnostic adds the remaining physical-hop evidence check
        without making the UI reimplement domain rules.
        """
        carriers = {item.id: item for item in (*self.cores, *self.panel_wires)}
        accessories = {item.id: item for item in self.terminal_accessories}
        results: list[VoltageTransformerSecondaryCircuitDiagnostics] = []
        active_statuses = _ACTIVE_LIFECYCLE_STATUSES

        for circuit in self.voltage_transformer_secondary_circuits:
            findings: list[InstrumentationWiringFinding] = []
            for leg, carrier_ids in (
                ("A", circuit.a_carrier_ids),
                ("B", circuit.b_carrier_ids),
            ):
                for carrier_id in carrier_ids:
                    carrier = carriers[carrier_id]
                    for segment_index, (left, right) in enumerate(
                        zip(carrier.terminal_path, carrier.terminal_path[1:]), start=1
                    ):
                        wanted = frozenset((
                            left.canonical_identity,
                            right.canonical_identity,
                        ))
                        matches = tuple(
                            hop for hop in self.connection_hops
                            if hop.carrier_id == carrier_id
                            and frozenset((
                                hop.from_terminal.canonical_identity,
                                hop.to_terminal.canonical_identity,
                            )) == wanted
                        )
                        active = tuple(
                            hop for hop in matches
                            if hop.lifecycle_status in active_statuses
                        )
                        if len(active) == 1:
                            continue
                        if len(active) > 1:
                            code = "PHYSICAL_HOP_AMBIGUOUS"
                            message = (
                                f"PT/CVT {leg} route carrier {carrier_id} segment "
                                f"{segment_index} has multiple active physical hops."
                            )
                            evidence = tuple(hop.id for hop in active)
                            action = "Reconcile duplicate active hop identities and retain one authoritative physical connection."
                        elif matches:
                            code = "PHYSICAL_HOP_INACTIVE"
                            message = (
                                f"PT/CVT {leg} route carrier {carrier_id} segment "
                                f"{segment_index} has no active physical hop."
                            )
                            evidence = tuple(
                                f"{hop.id}:{hop.lifecycle_status}" for hop in matches
                            )
                            action = "Restore or replace the physical hop through the Application wiring revision workflow."
                        else:
                            code = "PHYSICAL_HOP_MISSING"
                            message = (
                                f"PT/CVT {leg} route carrier {carrier_id} segment "
                                f"{segment_index} has no registered physical hop."
                            )
                            evidence = (
                                f"{left.canonical_identity}",
                                f"{right.canonical_identity}",
                            )
                            action = "Register exactly one active PhysicalConnectionHop for this carrier segment."
                        findings.append(InstrumentationWiringFinding(
                            code=code,
                            severity="ERROR",
                            message=message,
                            circuit_id=circuit.id,
                            equipment_id=circuit.transformer_id,
                            target_kind="carrier",
                            target_id=carrier_id,
                            leg=leg,
                            evidence=evidence,
                            corrective_action=action,
                        ))

            fuse = accessories[circuit.fuse_accessory_id]
            if fuse.state is TerminalAccessoryState.OPEN:
                findings.append(InstrumentationWiringFinding(
                    code="PTCVT_FUSE_OPEN",
                    severity="INFO",
                    message="The declared PT/CVT secondary fuse link is intentionally open.",
                    circuit_id=circuit.id,
                    equipment_id=circuit.transformer_id,
                    target_kind="accessory",
                    target_id=fuse.id,
                    evidence=(f"fused_leg={circuit.fused_leg}", f"state={fuse.state.value}"),
                    corrective_action="Confirm the authorized isolation state before returning the secondary circuit to service.",
                ))

            earth = accessories[circuit.earth_accessory_id]
            if earth.state is TerminalAccessoryState.OPEN:
                findings.append(InstrumentationWiringFinding(
                    code="PTCVT_PE_BOND_OPEN",
                    severity="ERROR",
                    message="The declared PT/CVT secondary protective-earth link is open.",
                    circuit_id=circuit.id,
                    equipment_id=circuit.transformer_id,
                    target_kind="accessory",
                    target_id=earth.id,
                    evidence=(
                        f"secondary_point={circuit.earth_secondary_terminal_point_id}",
                        f"pe_point={circuit.earth_pe_terminal_point_id}",
                    ),
                    corrective_action="Reconcile the protective-earth link through the Application wiring workflow and revalidate the circuit.",
                ))

            if circuit.state is VoltageTransformerSecondaryState.ISOLATED:
                findings.append(InstrumentationWiringFinding(
                    code="PTCVT_CIRCUIT_ISOLATED",
                    severity="INFO",
                    message="The PT/CVT secondary circuit is declared isolated.",
                    circuit_id=circuit.id,
                    equipment_id=circuit.transformer_id,
                    target_kind="circuit",
                    target_id=circuit.id,
                    evidence=(f"state={circuit.state.value}",),
                    corrective_action="Review the project isolation state and authorized switching procedure.",
                ))

            if any(item.severity == "ERROR" for item in findings):
                status = "INVALID"
            elif circuit.state is VoltageTransformerSecondaryState.ISOLATED:
                status = "ISOLATED"
            elif circuit.state is VoltageTransformerSecondaryState.IN_SERVICE:
                status = "HEALTHY"
            else:
                status = "UNKNOWN"
            results.append(VoltageTransformerSecondaryCircuitDiagnostics(
                circuit_id=circuit.id,
                transformer_id=circuit.transformer_id,
                status=status,
                findings=tuple(findings),
            ))
        return tuple(results)

    @staticmethod
    def _validate_unique_tags(records: tuple, label: str) -> None:
        tags = [record.tag for record in records]
        if len(tags) != len(set(tags)):
            raise ValueError(f"Duplicate {label} tag in wiring inventory.")


__all__ = [
    "WiringTerminalReference",
    "WiringConductorRole",
    "SignalKind",
    "CarrierKind",
    "CableAssembly",
    "CableCore",
    "PanelWire",
    "SignalDefinition",
    "SignalCarrierBinding",
    "SignalEndpointKind",
    "SignalEndpointReference",
    "SignalEndpointBinding",
    "PhysicalConnectionHop",
    "TerminalAccessoryKind",
    "TerminalAccessoryState",
    "TerminalBlock",
    "TerminalPoint",
    "TerminalAccessory",
    "CTSecondaryCircuitState",
    "CTSecondaryCircuit",
    "VoltageTransformerKind",
    "VoltageTransformerSecondaryState",
    "VoltageTransformerSecondaryCircuit",
    "InstrumentationWiringFinding",
    "VoltageTransformerSecondaryCircuitDiagnostics",
    "WiringTagSeries",
    "WiringTagPolicy",
    "InstrumentationWiringInventory",
]
