from __future__ import annotations

import numpy as np

from core.solver.dynamics.transient_stability import TransientStabilityResult


def _result(*, nominal_frequency_hz: float | None = 50.0, layout=None, states=None):
    state_values = np.asarray(
        states if states is not None else [[0.0, 0.0, 0.0, 0.0], [0.1, 0.02, -0.1, -0.01]],
        dtype=float,
    )
    metadata = {
        "schema_version": 1,
        "nominal_frequency_hz": nominal_frequency_hz,
        "machine_state_slices": layout if layout is not None else {
            "G-A": {"start": 0, "stop": 2},
            "G-B": {"start": 2, "stop": 4},
        },
    }
    return TransientStabilityResult(
        time=np.asarray([0.0, 0.1]),
        states=state_values,
        terminal_voltages=({}, {}),
        electrical_powers=({}, {}),
        provenance={"machine_frequency": metadata},
    )


def test_machine_frequency_uses_nominal_frequency_and_per_unit_speed_deviation():
    result = _result()
    model = result.machine_frequency_read_model

    assert model.status == "AVAILABLE"
    assert model.nominal_frequency_hz == 50.0
    assert model.samples[0] == {"G-A": 50.0, "G-B": 50.0}
    assert model.samples[1] == {"G-A": 51.0, "G-B": 49.5}
    assert model.coi_status == "UNAVAILABLE_REQUIRES_ISLAND_PARTITION_AND_MACHINE_MVA_BASES"


def test_machine_frequency_samples_are_immutable_and_time_aligned():
    model = _result().machine_frequency_read_model

    assert np.array_equal(model.time, np.asarray([0.0, 0.1]))
    assert not model.time.flags.writeable
    try:
        model.samples[0]["G-A"] = 60.0
    except TypeError:
        pass
    else:
        raise AssertionError("Frequency sample mappings must be immutable.")


def test_unsupported_machine_state_layout_is_explicitly_unavailable():
    result = _result(layout={"G-A": {"start": 0, "stop": 3}}, states=[[0.0, 0.0, 0.0], [0.1, 0.01, 0.0]])

    model = result.machine_frequency_read_model

    assert model.status == "UNAVAILABLE"
    assert "G-A" in model.unavailable_machines
    assert model.samples == ({}, {})


def test_missing_nominal_frequency_does_not_fabricate_a_frequency():
    model = _result(nominal_frequency_hz=None).machine_frequency_read_model

    assert model.status == "UNAVAILABLE"
    assert model.samples == ({}, {})
    assert set(model.unavailable_machines) == {"G-A", "G-B"}
