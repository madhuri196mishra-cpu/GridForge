from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.application.services.measurement_channel_service import MeasurementSampleAttestation
from core.application.services.acquisition_adapter import (
    AcquisitionDiagnostic,
    AcquisitionHealthService,
    AcquisitionReading,
    AcquisitionRuntimeService, acquisition_payload_digest,
)
from core.measurement.measurement_channel import (
    MeasurementQuality,
    MeasurementValidity,
)


def _attestation(*, quality=MeasurementQuality.GOOD, available=True, raw_values=None, producer_id="EDGE-1"):
    payload = {} if raw_values is None else raw_values
    return MeasurementSampleAttestation(
        producer_id=producer_id, project_id="PROJECT-1",
        activation_generation=1, timestamp=100.0, timestamp_domain="MONOTONIC",
        sample_sequence=1, signature="signed-test-envelope", channel_id="CH-1",
        quality=quality, available=available,
        producer_clock_epoch="EDGE-1-BOOT-1",
        payload_digest=acquisition_payload_digest(payload),
    )


def test_acquisition_reading_requires_authenticated_quality_and_availability_match():
    reading = AcquisitionReading(
        raw_values={"resistance_ohm": 110.0},
        attestation=_attestation(raw_values={"resistance_ohm": 110.0}), quality=MeasurementQuality.GOOD,
        available=True,
    )
    assert reading.raw_values["resistance_ohm"] == 110.0

    with pytest.raises(ValueError, match="must match its signed attestation"):
        AcquisitionReading(
            raw_values={"value": 1.0}, attestation=_attestation(raw_values={"value": 1.0}),
            quality=MeasurementQuality.SUSPECT, available=True,
        )


def test_unavailable_reading_does_not_substitute_zero_or_last_value():
    reading = AcquisitionReading(
        raw_values={}, attestation=_attestation(
            quality=MeasurementQuality.UNKNOWN, available=False,
        ), quality=MeasurementQuality.UNKNOWN, available=False,
        diagnostic_code="DEVICE_TIMEOUT", diagnostic_message="No response from input module",
    )
    assert not reading.available
    assert reading.raw_values == {}

    with pytest.raises(ValueError, match="must not carry substitute numeric values"):
        AcquisitionReading(
            raw_values={"value": 0.0}, attestation=_attestation(
                quality=MeasurementQuality.UNKNOWN, available=False,
            ), quality=MeasurementQuality.UNKNOWN, available=False,
        )


def test_acquisition_reading_rejects_nonfinite_raw_values():
    with pytest.raises(ValueError, match="must be finite"):
        AcquisitionReading(
            raw_values={"mA": float("nan")}, attestation=_attestation(),
            quality=MeasurementQuality.GOOD, available=True,
        )


def test_health_service_reports_stale_and_unavailable_without_mutating_channels():
    now = [100.0]
    stale = SimpleNamespace(
        timestamp=80.0, stale_after=10.0, quality=MeasurementQuality.GOOD,
        available=True,
    )
    stale.validity = lambda current_time=None: (
        MeasurementValidity.STALE if current_time - stale.timestamp > stale.stale_after
        else MeasurementValidity.VALID
    )
    unavailable = SimpleNamespace(
        timestamp=None, stale_after=5.0, quality=MeasurementQuality.UNKNOWN,
        available=False,
    )
    unavailable.validity = lambda current_time=None: MeasurementValidity.UNAVAILABLE
    service = SimpleNamespace(channels={"CH-1": stale, "CH-2": unavailable})
    health = AcquisitionHealthService(service, clock=lambda: now[0])

    results = {item.channel_id: item for item in health.evaluate_channels()}
    assert results["CH-1"].validity is MeasurementValidity.STALE
    assert results["CH-1"].age_seconds == 20.0
    assert results["CH-2"].validity is MeasurementValidity.UNAVAILABLE
    assert stale.timestamp == 80.0


def test_diagnostics_are_bounded_and_can_be_cleared_by_profile():
    now = [10.0]
    service = SimpleNamespace(channels={})
    health = AcquisitionHealthService(service, clock=lambda: now[0], diagnostic_limit=2)
    health.record_diagnostic(
        profile_id="P-1", channel_id="CH-1", code="TIMEOUT",
        message="Input timeout",
    )
    now[0] = 11.0
    health.record_diagnostic(
        profile_id="P-2", channel_id="CH-2", code="CRC",
        message="Frame checksum failed", severity="ERROR",
    )
    now[0] = 12.0
    health.record_diagnostic(
        profile_id="P-3", channel_id="CH-3", code="DISCONNECTED",
        message="Adapter disconnected",
    )
    assert [item.profile_id for item in health.diagnostics] == ["P-2", "P-3"]
    health.clear_diagnostics(profile_id="P-2")
    assert [item.profile_id for item in health.diagnostics] == ["P-3"]


def test_health_service_rejects_invalid_trusted_clock():
    health = AcquisitionHealthService(
        SimpleNamespace(channels={}), clock=lambda: float("nan"),
    )
    with pytest.raises(ValueError, match="non-finite"):
        health.evaluate_channels()


def test_unavailable_transition_preserves_last_raw_value_and_requires_signed_state():
    from core.application.services.measurement_channel_service import (
        MeasurementChannelService, MeasurementSampleAttestation,
    )

    service = MeasurementChannelService()
    channel = SimpleNamespace(raw_value=17.25)
    service.require = lambda channel_id: channel
    captured = {}
    service.publish_sample = lambda channel_id, value, **kwargs: captured.update(
        channel_id=channel_id, value=value, **kwargs
    ) or "published"
    attestation = MeasurementSampleAttestation(
        producer_id="EDGE-1", project_id="PROJECT-1",
        activation_generation=1, timestamp=100.0, timestamp_domain="MONOTONIC",
        sample_sequence=8, signature="signed-unavailable-state",
        channel_id="CH-1", quality=MeasurementQuality.UNKNOWN, available=False,
        payload_digest=acquisition_payload_digest({}),
    )
    assert service.publish_unavailable("CH-1", attestation=attestation) == "published"
    assert captured["value"] == 17.25
    assert captured["available"] is False
    assert captured["quality"] is MeasurementQuality.UNKNOWN

    with pytest.raises(ValueError, match="UNKNOWN or INVALID"):
        service.publish_unavailable(
            "CH-1", attestation=attestation, quality=MeasurementQuality.GOOD,
        )


def test_acquisition_reading_rejects_payload_digest_mismatch_and_freezes_mapping():
    with pytest.raises(ValueError, match="payload digest"):
        AcquisitionReading(
            raw_values={"mA": 12.0}, attestation=_attestation(),
            quality=MeasurementQuality.GOOD, available=True,
        )
    raw = {"mA": 12.0}
    reading = AcquisitionReading(
        raw_values=raw, attestation=_attestation(raw_values=raw),
        quality=MeasurementQuality.GOOD, available=True,
    )
    raw["mA"] = 18.0
    assert reading.raw_values["mA"] == 12.0


def test_runtime_routes_signed_analog_payload_through_typed_service():
    profile = SimpleNamespace(
        profile_id="P-1", source_id="EDGE-1", channel_id="CH-1",
        profile_kind="ANALOG", configuration=SimpleNamespace(input_id="AI-01"),
    )
    class Registry:
        profiles = {"P-1": profile}
        def require(self, profile_id):
            assert profile_id == "P-1"
            return profile
    class Adapter:
        adapter_id = "MODBUS-ADAPTER-1"
        def acquire(self, requested_profile):
            assert requested_profile is profile
            raw = {"AI-01": 12.0}
            return AcquisitionReading(
                raw_values=raw, attestation=_attestation(raw_values=raw),
                quality=MeasurementQuality.GOOD, available=True,
            )
    class Analog:
        def prepare_registered(self, **kwargs):
            assert kwargs["raw_value"] == 12.0
            return "prepared"
        def publish(self, prepared, *, attestation):
            assert prepared == "prepared"
            assert attestation.channel_id == "CH-1"
            return "published"
    class Health:
        def record_diagnostic(self, **kwargs):
            raise AssertionError("No diagnostic expected for a successful sample")
    runtime = AcquisitionRuntimeService(
        registry=Registry(), analog_service=Analog(), temperature_service=object(),
        measurement_channel_service=object(), health_service=Health(),
    )
    runtime.register_adapter("EDGE-1", Adapter())
    result = runtime.run_profile("P-1")
    assert result.published is True
    assert result.channel_id == "CH-1"


def test_runtime_rejects_adapter_envelope_for_another_source():
    profile = SimpleNamespace(
        profile_id="P-2", source_id="EDGE-2", channel_id="CH-1",
        profile_kind="ANALOG", configuration=SimpleNamespace(input_id="AI-01"),
    )
    class Registry:
        profiles = {"P-2": profile}
        def require(self, profile_id): return profile
    class Adapter:
        adapter_id = "ADAPTER-2"
        def acquire(self, requested_profile):
            raw = {"AI-01": 4.0}
            return AcquisitionReading(raw, _attestation(raw_values=raw), MeasurementQuality.GOOD, True)
    class Health:
        def record_diagnostic(self, **kwargs): self.last = kwargs
    runtime = AcquisitionRuntimeService(
        registry=Registry(), analog_service=object(), temperature_service=object(),
        measurement_channel_service=object(), health_service=Health(),
    )
    runtime.register_adapter("EDGE-2", Adapter())
    result = runtime.run_profile("P-2")
    assert result.published is False
    assert result.diagnostic_code == "ACQUISITION_CYCLE_FAILED"

def test_attestation_requires_canonical_producer_clock_epoch():
    with pytest.raises(ValueError, match="producer_clock_epoch"):
        MeasurementSampleAttestation(
            producer_id="EDGE-1", project_id="PROJECT-1",
            activation_generation=1, timestamp=100.0,
            timestamp_domain="MONOTONIC", sample_sequence=1,
            signature="signed-test-envelope", channel_id="CH-1",
            quality=MeasurementQuality.GOOD, available=True,
            producer_clock_epoch=" ",
        )
