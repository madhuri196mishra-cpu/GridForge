from __future__ import annotations

import pytest

from core.application.protection_runtime_state import (
    SCHEMA_VERSION,
    ProtectionRuntimeIdentity,
    ProtectionRuntimeStateSnapshot,
    capture_protection_runtime_state,
    restore_protection_runtime_state,
)


class _Relay:
    def __init__(self, function_code: str = "32") -> None:
        self.element_id = "element-1"
        self.function_code = function_code
        self.state = {}

    def runtime_get(self, name, default=None):
        return self.state.get(name, default)

    def runtime_set(self, name, value):
        self.state[name] = value

    def runtime_has(self, name):
        return name in self.state

    def runtime_remove(self, name):
        return self.state.pop(name)


def _identity(code: str = "32") -> ProtectionRuntimeIdentity:
    return ProtectionRuntimeIdentity(
        project_id="project-1",
        activation_generation="activation-7",
        configuration_revision="revision-12",
        relay_id="relay-1",
        element_id="element-1",
        function_code=code,
        generator_id="generator-1",
    )


@pytest.mark.parametrize(
    ("code", "sequences"),
    [("32", (41,)), ("24", (41, 73))],
)
def test_capture_restore_round_trip_preserves_explicit_function_state(code, sequences):
    relay = _Relay(code)
    prefix = f"ansi{code}"
    relay.runtime_set(f"{prefix}_sample", (12.5, sequences, "simulation-clock-A", tuple("EDGE-BOOT-1" if i == 0 else "EDGE-BOOT-2" for i in range(len(sequences)))))
    relay.runtime_set(f"{prefix}_pickup_started", 10.0)
    relay.runtime_set(f"{prefix}_latched", True)

    snapshot = capture_protection_runtime_state(relay, identity=_identity(code))
    assert snapshot.schema_version == SCHEMA_VERSION
    assert snapshot.sample_sequences == sequences
    assert snapshot.pickup_started_at == 10.0
    assert snapshot.operated_latched is True

    restored = _Relay(code)
    restore_protection_runtime_state(
        restored,
        snapshot,
        expected_identity=_identity(code),
        expected_timestamp_domain="simulation-clock-A",
        expected_producer_clock_epochs=tuple("EDGE-BOOT-1" if i == 0 else "EDGE-BOOT-2" for i in range(len(sequences))),
    )
    assert restored.state == relay.state


def test_restore_rejects_stale_identity_without_mutating_target():
    relay = _Relay("32")
    relay.state["ansi32_sample"] = (1.0, (1,), "clock", ("EDGE-BOOT-1",))
    snapshot = ProtectionRuntimeStateSnapshot(
        schema_version=SCHEMA_VERSION,
        identity=_identity("32"),
        timestamp_domain="clock",
        last_timestamp=2.0,
        sample_sequences=(2,),
        producer_clock_epochs=("EDGE-BOOT-1",),
        pickup_started_at=1.5,
        operated_latched=False,
    )

    stale = ProtectionRuntimeIdentity(
        project_id="project-1",
        activation_generation="old-activation",
        configuration_revision="revision-12",
        relay_id="relay-1",
        element_id="element-1",
        function_code="32",
        generator_id="generator-1",
    )
    before = dict(relay.state)
    with pytest.raises(ValueError, match="identity"):
        restore_protection_runtime_state(
            relay, snapshot, expected_identity=stale,
            expected_timestamp_domain="clock",
            expected_producer_clock_epochs=("EDGE-BOOT-1",),
        )
    assert relay.state == before


def test_restore_rejects_clock_domain_change_without_mutation():
    relay = _Relay("32")
    relay.state["ansi32_sample"] = (1.0, (1,), "clock-A", ("EDGE-BOOT-1",))
    snapshot = ProtectionRuntimeStateSnapshot(
        schema_version=SCHEMA_VERSION,
        identity=_identity("32"),
        timestamp_domain="clock-A",
        last_timestamp=2.0,
        sample_sequences=(2,),
        producer_clock_epochs=("EDGE-BOOT-1",),
        pickup_started_at=None,
        operated_latched=False,
    )
    before = dict(relay.state)
    with pytest.raises(ValueError, match="timestamp domain"):
        restore_protection_runtime_state(
            relay, snapshot, expected_identity=_identity("32"),
            expected_timestamp_domain="clock-B",
            expected_producer_clock_epochs=("EDGE-BOOT-1",),
        )
    assert relay.state == before


@pytest.mark.parametrize(
    "kwargs",
    [
        {"schema_version": 99, "sample_sequences": (1,)},
        {"schema_version": SCHEMA_VERSION, "sample_sequences": (1, 2)},
    ],
)
def test_snapshot_rejects_unsupported_schema_or_wrong_sequence_shape(kwargs):
    with pytest.raises(ValueError):
        ProtectionRuntimeStateSnapshot(
            schema_version=kwargs["schema_version"],
            identity=_identity("32"),
            timestamp_domain="clock",
            last_timestamp=2.0,
            sample_sequences=kwargs["sample_sequences"],
            producer_clock_epochs=("EDGE-BOOT-1",),
            pickup_started_at=None,
            operated_latched=False,
        )


def test_snapshot_rejects_pickup_start_after_last_sample():
    with pytest.raises(ValueError, match="later"):
        ProtectionRuntimeStateSnapshot(
            schema_version=SCHEMA_VERSION,
            identity=_identity("32"),
            timestamp_domain="clock",
            last_timestamp=2.0,
            sample_sequences=(2,),
            producer_clock_epochs=("EDGE-BOOT-1",),
            pickup_started_at=3.0,
            operated_latched=False,
        )


def test_restore_allows_new_activation_generation_when_all_other_identity_matches():
    relay = _Relay("32")
    snapshot = ProtectionRuntimeStateSnapshot(
        schema_version=SCHEMA_VERSION,
        identity=_identity("32"),
        timestamp_domain="simulation-clock-A",
        last_timestamp=12.5,
        sample_sequences=(41,),
        producer_clock_epochs=("EDGE-BOOT-1",),
        pickup_started_at=10.0,
        operated_latched=True,
    )
    reopened_identity = ProtectionRuntimeIdentity(
        project_id="project-1",
        activation_generation="activation-8",
        configuration_revision="revision-12",
        relay_id="relay-1",
        element_id="element-1",
        function_code="32",
        generator_id="generator-1",
    )

    restore_protection_runtime_state(
        relay,
        snapshot,
        expected_identity=reopened_identity,
        expected_timestamp_domain="simulation-clock-A",
        expected_producer_clock_epochs=("EDGE-BOOT-1",),
    )

    assert relay.state == {
        "ansi32_sample": (12.5, (41,), "simulation-clock-A", ("EDGE-BOOT-1",)),
        "ansi32_pickup_started": 10.0,
        "ansi32_latched": True,
    }


def test_restore_still_rejects_configuration_change_across_activation_generations():
    relay = _Relay("32")
    snapshot = ProtectionRuntimeStateSnapshot(
        schema_version=SCHEMA_VERSION,
        identity=_identity("32"),
        timestamp_domain="clock",
        last_timestamp=2.0,
        sample_sequences=(2,),
        producer_clock_epochs=("EDGE-BOOT-1",),
        pickup_started_at=None,
        operated_latched=False,
    )
    changed_configuration = ProtectionRuntimeIdentity(
        project_id="project-1",
        activation_generation="activation-8",
        configuration_revision="revision-13",
        relay_id="relay-1",
        element_id="element-1",
        function_code="32",
        generator_id="generator-1",
    )
    before = dict(relay.state)

    with pytest.raises(ValueError, match="identity"):
        restore_protection_runtime_state(
            relay, snapshot, expected_identity=changed_configuration,
            expected_timestamp_domain="clock",
            expected_producer_clock_epochs=("EDGE-BOOT-1",),
        )

    assert relay.state == before


def test_restore_rejects_changed_producer_clock_epoch_without_mutation():
    relay = _Relay("32")
    snapshot = ProtectionRuntimeStateSnapshot(
        schema_version=SCHEMA_VERSION,
        identity=_identity("32"),
        timestamp_domain="simulation-clock-A",
        last_timestamp=12.5,
        sample_sequences=(41,),
        producer_clock_epochs=("EDGE-BOOT-1",),
        pickup_started_at=10.0,
        operated_latched=False,
    )
    relay.state["sentinel"] = "unchanged"
    before = dict(relay.state)
    with pytest.raises(ValueError, match="producer clock epoch"):
        restore_protection_runtime_state(
            relay, snapshot, expected_identity=_identity("32"),
            expected_timestamp_domain="simulation-clock-A",
            expected_producer_clock_epochs=("EDGE-BOOT-2",),
        )
    assert relay.state == before


def test_capture_rejects_legacy_sample_state_without_clock_epoch():
    relay = _Relay("32")
    relay.runtime_set("ansi32_sample", (12.5, (41,), "simulation-clock-A"))
    with pytest.raises(ValueError, match="authenticated clock epochs"):
        capture_protection_runtime_state(relay, identity=_identity("32"))
