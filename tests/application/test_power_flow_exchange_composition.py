from __future__ import annotations

from math import cos, sin, sqrt

import pytest
from scipy.sparse import csr_matrix

from core.analysis.power_flow_preparation import PreparedPowerFlow
from core.application.power_flow_exchange import (
    PowerFlowExchangeCompositionError,
    build_initial_electrical_exchange_frame,
)
from core.network.topology_snapshot import TopologySnapshot
from core.numerical.ybus import YBus
from core.solver.power_flow.input import PowerFlowBusType, PowerFlowInput
from core.solver.power_flow.result import PowerFlowResult


def _study():
    bus_ids = ("bus-1", "bus-2")
    topology = TopologySnapshot(
        project_id="project-1",
        activation_generation=4,
        topology_revision=12,
        bus_ids=bus_ids,
        bus_adjacency={"bus-1": ("bus-2",), "bus-2": ("bus-1",)},
        equipment_bus_attachments=(),
        conductive_edges=(),
        islands=(bus_ids,),
    )
    input_data = PowerFlowInput(
        bus_ids=bus_ids,
        bus_types=(PowerFlowBusType.SLACK, PowerFlowBusType.PQ),
        p_spec=(0.0, -0.2),
        q_spec=(0.0, -0.05),
        q_min=(None, None),
        q_max=(None, None),
        initial_vm=(1.0, 1.0),
        initial_va=(0.0, 0.0),
        snapshot_id="pf-snapshot-1",
    )
    prepared = PreparedPowerFlow(
        input=input_data,
        ybus=YBus(csr_matrix((2, 2), dtype=complex), bus_ids, topology_revision=12),
        base_mva=100.0,
        bus_voltage_bases={"bus-1": 11.0, "bus-2": 11.0},
        project_id="project-1",
        activation_generation=4,
        topology_revision=12,
        source_revision=(1, 2, 3, 4),
        nominal_frequency_hz=50.0,
        canonical_topology_fingerprint=topology.structural_fingerprint,
    )
    result = PowerFlowResult(
        success=True,
        iterations=4,
        error=1e-9,
        pv_to_pq=(),
        history=(1e-2, 1e-5, 1e-9),
        message="converged",
        voltage_magnitudes=(1.0, 0.98),
        voltage_angles=(0.0, -0.1),
        bus_ids=bus_ids,
        snapshot_id=input_data.snapshot_id,
    )
    phases = {"bus-1": ("A", "B", "C"), "bus-2": ("A", "B", "C")}
    return prepared, result, topology, phases


def test_builds_initial_frame_from_matching_solved_power_flow_and_topology():
    prepared, result, topology, phases = _study()

    frame = build_initial_electrical_exchange_frame(
        prepared, result, topology,
        phase_ids_by_bus=phases,
        phase_graph_topology_revision=12,
    )

    assert frame.epoch == 0
    assert frame.time == 0.0
    assert frame.bus_voltages_pu["bus-2"].real == pytest.approx(0.98 * cos(-0.1))
    assert frame.bus_voltages_pu["bus-2"].imag == pytest.approx(0.98 * sin(-0.1))
    assert frame.voltage_base_kv_by_bus["bus-1"] == 11.0
    assert frame.current_base_a_by_bus["bus-1"] == pytest.approx(
        100.0 * 1000.0 / (sqrt(3.0) * 11.0)
    )
    assert frame.phase_ids_by_bus["bus-1"] == ("A", "B", "C")
    assert frame.power_base_mva == 100.0
    assert frame.frequency_hz == 50.0
    assert frame.topology_revision == 12
    assert frame.current_injections_pu == {}
    assert frame.channels["power_flow_operating_point"]["power_flow_snapshot_id"] == "pf-snapshot-1"


def test_rejects_stale_topology_provenance():
    prepared, result, topology, phases = _study()
    stale = TopologySnapshot(
        project_id="project-1",
        activation_generation=4,
        topology_revision=13,
        bus_ids=topology.bus_ids,
        bus_adjacency=topology.bus_adjacency,
        equipment_bus_attachments=(),
        conductive_edges=(),
        islands=topology.islands,
    )

    with pytest.raises(PowerFlowExchangeCompositionError, match="provenance"):
        build_initial_electrical_exchange_frame(
            prepared, result, stale,
            phase_ids_by_bus=phases,
            phase_graph_topology_revision=12,
        )


def test_rejects_phase_graph_from_another_topology_revision():
    prepared, result, topology, phases = _study()

    with pytest.raises(PowerFlowExchangeCompositionError, match="Phase-domain"):
        build_initial_electrical_exchange_frame(
            prepared, result, topology,
            phase_ids_by_bus=phases,
            phase_graph_topology_revision=11,
        )


def test_requires_explicit_phase_metadata_for_every_bus():
    prepared, result, topology, _ = _study()

    with pytest.raises(PowerFlowExchangeCompositionError, match="every prepared Bus"):
        build_initial_electrical_exchange_frame(
            prepared, result, topology,
            phase_ids_by_bus={"bus-1": ("A", "B", "C")},
            phase_graph_topology_revision=12,
        )


def test_non_three_phase_bus_requires_explicit_current_base():
    prepared, result, topology, _ = _study()
    phases = {"bus-1": ("A",), "bus-2": ("A",)}

    with pytest.raises(PowerFlowExchangeCompositionError, match="explicit current base"):
        build_initial_electrical_exchange_frame(
            prepared, result, topology,
            phase_ids_by_bus=phases,
            phase_graph_topology_revision=12,
        )

    frame = build_initial_electrical_exchange_frame(
        prepared, result, topology,
        phase_ids_by_bus=phases,
        phase_graph_topology_revision=12,
        current_base_a_by_bus={"bus-1": 100.0, "bus-2": 100.0},
    )
    assert frame.current_base_a_by_bus == {"bus-1": 100.0, "bus-2": 100.0}


def test_rejects_result_from_another_power_flow_snapshot():
    prepared, result, topology, phases = _study()
    other = PowerFlowResult(
        success=True,
        iterations=1,
        error=0.0,
        pv_to_pq=(),
        history=(0.0,),
        message="converged",
        voltage_magnitudes=result.voltage_magnitudes,
        voltage_angles=result.voltage_angles,
        bus_ids=result.bus_ids,
        snapshot_id="different-snapshot",
    )

    with pytest.raises(PowerFlowExchangeCompositionError, match="does not belong"):
        build_initial_electrical_exchange_frame(
            prepared, other, topology,
            phase_ids_by_bus=phases,
            phase_graph_topology_revision=12,
        )
