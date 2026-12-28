import pytest
from types import SimpleNamespace

from core.model.instrument_wiring import (
    CarrierKind,
    InstrumentationWiringInventory,
    PhysicalConnectionHop,
    TerminalAccessoryState,
    VoltageTransformerKind,
    VoltageTransformerSecondaryCircuit,
    VoltageTransformerSecondaryState,
    WiringTerminalReference,
)


def _circuit(*, phase="A"):
    return VoltageTransformerSecondaryCircuit(
        id="CVT-1-SEC-A",
        transformer_kind=VoltageTransformerKind.CVT,
        transformer_id="CVT-1",
        phase=phase,
        secondary_a_terminal=WiringTerminalReference("CVT-1", "X1", "X1"),
        secondary_b_terminal=WiringTerminalReference("CVT-1", "X2", "X2"),
        a_carrier_ids=("CORE-A-IN", "CORE-A-OUT"),
        b_carrier_ids=("CORE-B",),
        a_destination_terminal_point_id="TB-A-01",
        b_destination_terminal_point_id="TB-B-01",
        fused_leg="A",
        fuse_accessory_id="FUSE-1",
        fuse_input_terminal_point_id="TB-A-02",
        fuse_output_terminal_point_id="TB-A-03",
        earth_accessory_id="EARTH-1",
        earth_secondary_terminal_point_id="TB-A-01",
        earth_pe_terminal_point_id="TB-PE-01",
        state=VoltageTransformerSecondaryState.UNKNOWN,
    )


@pytest.mark.parametrize("phase", ["a", " A ", "a "])
def test_voltage_transformer_secondary_phase_is_normalized_at_domain_boundary(phase):
    assert _circuit(phase=phase).phase == "A"


def test_voltage_transformer_secondary_phase_rejects_blank_identity():
    with pytest.raises(ValueError, match="phase"):
        _circuit(phase="   ")


def _diagnostic_inventory(*, missing=(), duplicate=(), inactive=(), state="IN_SERVICE",
                          fuse_state="CLOSED", earth_state="CLOSED"):
    terminals = {
        "a0": WiringTerminalReference("PT-1", "secondary_a", "A"),
        "a1": WiringTerminalReference("TB-A", "1", "A1"),
        "b0": WiringTerminalReference("PT-1", "secondary_b", "B"),
        "b1": WiringTerminalReference("TB-B", "1", "B1"),
    }
    carriers = (
        SimpleNamespace(id="CORE-A", terminal_path=(terminals["a0"], terminals["a1"])),
        SimpleNamespace(id="CORE-B", terminal_path=(terminals["b0"], terminals["b1"])),
    )
    hops = []
    for carrier_id, left, right in (
        ("CORE-A", terminals["a0"], terminals["a1"]),
        ("CORE-B", terminals["b0"], terminals["b1"]),
    ):
        if carrier_id in missing:
            continue
        lifecycle = "RETIRED" if carrier_id in inactive else "PLANNED"
        hops.append(PhysicalConnectionHop(
            id=f"HOP-{carrier_id}-1",
            from_terminal=left,
            to_terminal=right,
            carrier_kind=CarrierKind.CABLE_CORE,
            carrier_id=carrier_id,
            lifecycle_status=lifecycle,
        ))
        if carrier_id in duplicate:
            hops.append(PhysicalConnectionHop(
                id=f"HOP-{carrier_id}-2",
                from_terminal=left,
                to_terminal=right,
                carrier_kind=CarrierKind.CABLE_CORE,
                carrier_id=carrier_id,
            ))
    circuit = SimpleNamespace(
        id="PT-1-SEC-A",
        transformer_id="PT-1",
        a_carrier_ids=("CORE-A",),
        b_carrier_ids=("CORE-B",),
        fuse_accessory_id="FUSE-1",
        earth_accessory_id="EARTH-1",
        earth_secondary_terminal_point_id="TB-A-01",
        earth_pe_terminal_point_id="TB-PE-01",
        fused_leg="A",
        state=VoltageTransformerSecondaryState(state),
    )
    accessories = (
        SimpleNamespace(id="FUSE-1", state=TerminalAccessoryState(fuse_state)),
        SimpleNamespace(id="EARTH-1", state=TerminalAccessoryState(earth_state)),
    )
    return SimpleNamespace(
        cores=carriers,
        panel_wires=(),
        connection_hops=tuple(hops),
        terminal_accessories=accessories,
        voltage_transformer_secondary_circuits=(circuit,),
    )


def test_core_ptcvt_diagnostics_report_healthy_only_with_one_active_hop_per_segment():
    inventory = _diagnostic_inventory()

    (diagnostic,) = InstrumentationWiringInventory.diagnose_voltage_transformer_secondary_circuits(inventory)

    assert diagnostic.status == "HEALTHY"
    assert diagnostic.findings == ()


@pytest.mark.parametrize(
    "kwargs, expected_code",
    [
        ({"missing": ("CORE-A",)}, "PHYSICAL_HOP_MISSING"),
        ({"duplicate": ("CORE-A",)}, "PHYSICAL_HOP_AMBIGUOUS"),
        ({"inactive": ("CORE-A",)}, "PHYSICAL_HOP_INACTIVE"),
    ],
)
def test_core_ptcvt_diagnostics_fail_closed_for_missing_ambiguous_or_inactive_hops(kwargs, expected_code):
    inventory = _diagnostic_inventory(**kwargs)

    (diagnostic,) = InstrumentationWiringInventory.diagnose_voltage_transformer_secondary_circuits(inventory)

    assert diagnostic.status == "INVALID"
    finding = next(item for item in diagnostic.findings if item.code == expected_code)
    assert finding.severity == "ERROR"
    assert finding.circuit_id == "PT-1-SEC-A"
    assert finding.equipment_id == "PT-1"
    assert finding.target_kind == "carrier"
    assert finding.target_id == "CORE-A"
    assert finding.leg == "A"
    assert finding.corrective_action


def test_core_ptcvt_diagnostics_distinguish_expected_isolation_and_open_fuse():
    inventory = _diagnostic_inventory(state="ISOLATED", fuse_state="OPEN")

    (diagnostic,) = InstrumentationWiringInventory.diagnose_voltage_transformer_secondary_circuits(inventory)

    assert diagnostic.status == "ISOLATED"
    assert {item.code for item in diagnostic.findings} == {
        "PTCVT_FUSE_OPEN",
        "PTCVT_CIRCUIT_ISOLATED",
    }
    assert all(item.severity == "INFO" for item in diagnostic.findings)


def test_core_ptcvt_diagnostics_report_open_protective_earth_as_error():
    inventory = _diagnostic_inventory(state="ISOLATED", fuse_state="OPEN", earth_state="OPEN")

    (diagnostic,) = InstrumentationWiringInventory.diagnose_voltage_transformer_secondary_circuits(inventory)

    assert diagnostic.status == "INVALID"
    earth = next(item for item in diagnostic.findings if item.code == "PTCVT_PE_BOND_OPEN")
    assert earth.severity == "ERROR"
    assert earth.target_kind == "accessory"
    assert earth.target_id == "EARTH-1"
