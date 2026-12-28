from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from core.application.control_signal_mapping import (
    ControlSignalBinding,
    ControlSignalDestination,
    ControlSignalMapping,
    ControlSignalResolutionError,
    ControlSignalSource,
)
from core.application.read_service import ReadService


def _mapping() -> ControlSignalMapping:
    return ControlSignalMapping(bindings=(
        ControlSignalBinding(
            source=ControlSignalSource(
                domain="measurement",
                element_type="measurement_channel",
                object_id="channel-voltage-a",
                signal="value",
                expected_type=float,
            ),
            destination=ControlSignalDestination(
                control_id="control-uv-1",
                component_id="comparator-1",
                input_name="VALUE",
                expected_signal_types=("VOLTAGE",),
                expected_phases=("A",),
                accepted_units=("V",),
            ),
        ),
    ))


def _channel(**overrides):
    values = {
        "channel_id": "channel-voltage-a",
        "value": 415.0,
        "signal_type": "VOLTAGE",
        "phase": "A",
        "unit": "V",
        "quality": "VALID",
        "validity": "VALID",
        "available": True,
        "timestamp": 99.5,
        "timestamp_domain": "study:case-1",
        "sample_sequence": 12,
        "stale_after": 1.0,
        "producer_id": "measurement-producer-1",
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _resolve(channel):
    read_service = Mock(spec=ReadService)
    measurement_read_service = SimpleNamespace(
        channel=Mock(return_value=channel)
    )
    result = _mapping().resolve(
        read_service,
        measurement_read_service=measurement_read_service,
        current_time=100.0,
        timestamp_domain="study:case-1",
    )
    return result, read_service, measurement_read_service


def test_measurement_mapping_resolves_exact_channel_and_preserves_provenance():
    result, read_service, measurement_read_service = _resolve(_channel())

    assert result.external_inputs == {"comparator-1": {"VALUE": 415.0}}
    binding = result.bindings[0]
    assert result.quality[binding].value == "valid"
    envelope = result.interlock_inputs["control-uv-1"]["VALUE"]
    assert envelope["source_identity"] == (
        "measurement", "measurement_channel", "channel-voltage-a", "value"
    )
    assert envelope["timestamp_domain"] == "study:case-1"
    assert envelope["sample_sequence"] == 12
    measurement_read_service.channel.assert_called_once_with("channel-voltage-a")
    read_service.element.assert_not_called()


@pytest.mark.parametrize(
    ("override", "diagnostic"),
    (
        ({"signal_type": "CURRENT"}, "signal type"),
        ({"phase": "B"}, "phase/basis"),
        ({"unit": "kV"}, "accepted units"),
        ({"available": False}, "quality unavailable"),
        ({"quality": "SUSPECT"}, "quality invalid"),
        ({"quality": "UNRECOGNIZED"}, "quality wrong_type"),
        ({"timestamp_domain": "wall-clock"}, "timestamp domain"),
        ({"timestamp": 100.5}, "future-dated"),
        ({"timestamp": 90.0}, "is stale"),
        ({"timestamp": None}, "requires a cycle time and sample timestamp"),
        ({"sample_sequence": None}, "no publication sequence"),
        ({"sample_sequence": True}, "invalid sample sequence"),
        ({"stale_after": None}, "no configured freshness ceiling"),
        ({"stale_after": -1.0}, "invalid stale-after policy"),
        ({"value": float("nan")}, "non-finite engineering value"),
        ({"value": True}, "non-numeric engineering value type bool"),
    ),
)
def test_measurement_mapping_fails_closed_on_contract_or_provenance_drift(
    override, diagnostic
):
    with pytest.raises(ControlSignalResolutionError) as error:
        _resolve(_channel(**override))

    assert diagnostic in str(error.value)


def test_measurement_mapping_rejects_missing_cycle_clock_domain():
    read_service = Mock(spec=ReadService)
    measurement_read_service = SimpleNamespace(channel=Mock(return_value=_channel()))

    with pytest.raises(ControlSignalResolutionError, match="timestamp domain"):
        _mapping().resolve(
            read_service,
            measurement_read_service=measurement_read_service,
            current_time=100.0,
            timestamp_domain=None,
        )
