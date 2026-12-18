import pytest

from core.protection.function_catalog import (
    ProtectionFunctionStatus, get_protection_function,
)
from core.protection.generator_advanced import (
    LossOfExcitationSettings, OutOfStepSettings,
)
from core.protection.generator_protection import (
    ReversePowerSettings, VoltsPerHertzSettings,
)


def test_ansi_24_and_32_have_application_input_and_settings_contracts():
    for code in ("24", "32"):
        specification = get_protection_function(code)
        assert specification.status is ProtectionFunctionStatus.IMPLEMENTED
        assert specification.implementation is not None
        assert specification.input_contract is not None
        assert specification.settings_contract is not None


def test_ansi_40_and_78_are_catalogued_as_partial_not_operational():
    assert get_protection_function("40").status is ProtectionFunctionStatus.PARTIAL
    assert get_protection_function("78").status is ProtectionFunctionStatus.PARTIAL
    assert get_protection_function("40").implementation is not None
    assert get_protection_function("78").implementation is not None


def test_ansi_32_requires_explicit_generator_export_direction_and_hysteresis():
    with pytest.raises(ValueError, match="GENERATOR_TO_GRID"):
        ReversePowerSettings(
            generator_id="g1", terminal_id="t1", terminal_role="A",
            instrument_id="mw1", rated_active_power_w=1e6,
            pickup_pu=0.05, dropout_pu=0.02, operating_delay_seconds=1.0,
            max_sample_gap_seconds=0.2, positive_power_direction="GRID_TO_GENERATOR",
            expected_channel_polarity=1,
        )


def test_ansi_24_rejects_pickup_at_or_below_rated_v_per_hz():
    with pytest.raises(ValueError, match="above the rated"):
        VoltsPerHertzSettings(
            generator_id="g1", terminal_id="t1", terminal_role="A",
            voltage_instrument_id="vt1", frequency_source_id="f1",
            voltage_phase="A", voltage_channel_polarity=1,
            rated_voltage_v=11000.0, rated_frequency_hz=50.0,
            pickup_pu=1.0, dropout_pu=0.95,
            operating_delay_seconds=1.0, max_sample_gap_seconds=0.2,
        )


def test_ansi_40_requires_ordered_zones_and_explicit_polarity():
    with pytest.raises(ValueError, match="zone 2"):
        LossOfExcitationSettings(
            generator_id="g1", terminal_id="t1", terminal_role="A",
            voltage_instrument_id="vt1", current_instrument_id="ct1",
            voltage_phase="A", voltage_polarity=1, current_polarity=1,
            rated_voltage_v=11000.0, rated_current_a=500.0,
            zone1_center_r_ohm=0.0, zone1_center_x_ohm=0.0, zone1_radius_ohm=5.0,
            zone2_center_r_ohm=0.0, zone2_center_x_ohm=0.0, zone2_radius_ohm=4.0,
            zone1_delay_seconds=0.1, zone2_delay_seconds=0.5,
            max_sample_gap_seconds=0.2,
        )


def test_ansi_78_requires_inner_blinder_inside_outer_blinder():
    with pytest.raises(ValueError, match="inner blinder"):
        OutOfStepSettings(
            generator_id="g1", terminal_id="t1", terminal_role="A",
            voltage_instrument_id="vt1", current_instrument_id="ct1",
            voltage_polarity=1, current_polarity=1,
            outer_blinder_r_ohm=2.0, inner_blinder_r_ohm=3.0,
            x_min_ohm=-10.0, x_max_ohm=10.0,
            transit_delay_seconds=0.1, max_sample_gap_seconds=0.2,
        )
