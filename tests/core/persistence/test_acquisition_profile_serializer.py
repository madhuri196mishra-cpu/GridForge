from __future__ import annotations

import pytest

from core.persistence.acquisition_profile_serializer import (
    AcquisitionProfileSerializationError,
    deserialize_acquisition_profiles,
    serialize_acquisition_profiles,
)
from core.persistence.migration import ProjectPersistenceMigration


def _profile(profile_id="AI-001", source_id="AI-01", channel_id="CH-001"):
    return {
        "profile_id": profile_id,
        "profile_kind": "ANALOG",
        "source_id": source_id,
        "channel_id": channel_id,
        "configuration": {
            "kind": "4-20mA",
            "raw_unit": "mA",
            "raw_min": 4.0,
            "raw_max": 20.0,
            "engineering_unit": "bar",
            "engineering_min": 0.0,
            "engineering_max": 16.0,
            "calibration": {"id": "CAL-01", "revision": 2, "gain": 1.0, "offset": 0.0},
        },
    }


def test_acquisition_profiles_round_trip_without_runtime_objects():
    expected = {"schema": 1, "profiles": [_profile()]}
    assert serialize_acquisition_profiles(expected["profiles"]) == expected
    assert deserialize_acquisition_profiles(expected) == expected


def test_acquisition_profiles_reject_duplicate_profile_identity():
    with pytest.raises(AcquisitionProfileSerializationError, match="Duplicate acquisition profile ID"):
        serialize_acquisition_profiles([_profile(), _profile()])


def test_acquisition_profiles_reject_duplicate_source_configuration():
    with pytest.raises(AcquisitionProfileSerializationError, match="Duplicate ANALOG profile"):
        serialize_acquisition_profiles([_profile(), _profile(profile_id="AI-002")])


def test_acquisition_profiles_reject_non_finite_and_runtime_values():
    invalid = _profile()
    invalid["configuration"]["raw_min"] = float("nan")
    with pytest.raises(AcquisitionProfileSerializationError, match="finite"):
        serialize_acquisition_profiles([invalid])
    invalid = _profile()
    invalid["configuration"]["driver"] = object()
    with pytest.raises(AcquisitionProfileSerializationError, match="non-serializable runtime value"):
        serialize_acquisition_profiles([invalid])


def test_project_schema_10_migrates_to_empty_acquisition_inventory():
    migrated = ProjectPersistenceMigration().migrate_project({
        "schema": 10,
        "project": {"project_id": "P-001", "name": "Legacy"},
        "network": {"schema": 1, "elements": [], "connectivity": {
            "schema": 4, "simple_wires": [], "junctions": [],
            "phase_domain_nodes": [], "phase_domain_connections": [],
        }},
        "presentations": {"schema": 1, "documents": [], "active_document_id": None},
        "dynamic_models": [],
        "measurement": {"channels": []},
        "study_cases": [],
        "instrumentation_wiring": {
            "schema": 4, "cables": [], "cores": [], "panel_wires": [],
            "signals": [], "signal_bindings": [], "tag_policy": [], "connection_hops": [],
        },
        "temperature_instruments": {
            "schema": 1, "instruments": [], "interfaces": [], "alarm_trip_bindings": [],
        },
        "configuration_reviews": [],
    })
    assert migrated["schema"] == 11
    assert migrated["acquisition_profiles"] == {"schema": 1, "profiles": []}

def test_profile_channel_reference_must_belong_to_project():
    from core.persistence.project_persistence import ProjectPersistenceError, ProjectPersistenceService

    profiles = [_profile(channel_id="CH-MISSING")]
    with pytest.raises(ProjectPersistenceError, match="references missing MeasurementChannel"):
        ProjectPersistenceService._validate_acquisition_profile_channels(
            profiles, [{"channel_id": "CH-001"}]
        )
    ProjectPersistenceService._validate_acquisition_profile_channels(
        [_profile(channel_id="CH-001")], [{"channel_id": "CH-001"}]
    )
