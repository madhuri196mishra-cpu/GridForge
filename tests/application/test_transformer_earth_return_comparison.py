import json
from types import SimpleNamespace
from uuid import uuid4

from core.application.read_service import (
    StudyReadService,
    _transformer_earth_return_comparison,
)


def _record(current=10.0, voltage=20.0, impedance=2.0, source="TX1", residual=0.0):
    return {
        "transformer_id": "TX1",
        "winding": "HV",
        "neutral_terminal_label": "HV:N",
        "neutral_node_id": "TX1:HV:N",
        "earth_node_id": "TX1:HV:EARTH",
        "status": "RECONCILED",
        "electrode": {
            "connection_id": "TX1-HV-ELECTRODE",
            "source_reference": source,
            "impedance_ohm": impedance,
            "current_leaving_neutral_a": current,
            "voltage_drop_v": voltage,
            "voltage_drop_residual_v": 0.0,
        },
        "earth_return": {
            "status": "RECONCILED",
            "voltage_drop_v": 5.0,
            "earth_return_segments": (
                {
                    "connection_id": "TX1-HV-RETURN-1",
                    "source_reference": source,
                    "from_node_id": "TX1-HV-EARTH",
                    "to_node_id": "GRID-EARTH",
                    "impedance_ohm": 0.5,
                    "current_a": current,
                    "voltage_drop_v": 5.0,
                    "voltage_drop_residual_v": 0.0,
                },
            ),
        },
        "current_reconciliation_residual_a": residual,
        "earth_node_kcl": {"status": "RECONCILED", "residual_a": residual},
    }


def test_earth_return_comparison_reports_deltas_only_on_identical_winding_and_provenance_basis():
    left = {"transformer_earth_return": {"TX1:HV": _record(current=10.0, voltage=20.0)}}
    right = {"transformer_earth_return": {"TX1:HV": _record(current=12.0, voltage=24.0)}}

    (comparison,) = _transformer_earth_return_comparison(left, right)

    assert comparison["status"] == "BASE_COMPATIBLE"
    assert comparison["electrode_current_delta_a"] == 2.0
    assert comparison["electrode_voltage_drop_delta_v"] == 4.0
    assert comparison["earth_return_voltage_drop_delta_v"] == 0.0
    assert comparison["segment_deltas"][0]["current_delta_a"] == 2.0


def test_earth_return_comparison_withholds_deltas_when_source_or_impedance_basis_changes():
    left = {"transformer_earth_return": {"TX1:HV": _record(source="TX1", impedance=2.0)}}
    right = {"transformer_earth_return": {"TX1:HV": _record(source="OTHER", impedance=3.0)}}

    (comparison,) = _transformer_earth_return_comparison(left, right)

    assert comparison["status"] == "ELECTRODE_CONFIGURATION_CHANGED"
    assert comparison["basis_compatible"] is False
    assert "electrode_current_delta_a" not in comparison
    assert comparison["left"]["electrode"]["source_reference"] == "TX1"
    assert comparison["right"]["electrode"]["source_reference"] == "OTHER"


def test_earth_return_comparison_withholds_deltas_for_changed_winding_identity_or_unreconciled_records():
    left = {"transformer_earth_return": {"TX1:HV": _record()}}
    changed_identity = _record()
    changed_identity["earth_node_id"] = "OTHER-EARTH"
    right = {"transformer_earth_return": {"TX1:HV": changed_identity}}

    (identity_mismatch,) = _transformer_earth_return_comparison(left, right)
    assert identity_mismatch["basis_compatible"] is False
    assert "electrode_current_delta_a" not in identity_mismatch

    unreconciled = _record()
    unreconciled["status"] = "REJECTED"
    (rejected,) = _transformer_earth_return_comparison(
        left, {"transformer_earth_return": {"TX1:HV": unreconciled}},
    )
    assert rejected["basis_compatible"] is False
    assert "electrode_current_delta_a" not in rejected


def test_earth_return_comparison_withholds_deltas_when_execution_is_not_eligible():
    left = {"transformer_earth_return": {"TX1:HV": _record(current=10.0)}}
    right = {"transformer_earth_return": {"TX1:HV": _record(current=12.0)}}

    (comparison,) = _transformer_earth_return_comparison(left, right, allow_deltas=False)

    assert comparison["status"] == "EXECUTION_NOT_ELIGIBLE"
    assert comparison["basis_compatible"] is False
    assert "electrode_current_delta_a" not in comparison
    assert comparison["left"]["current_reconciliation_residual_a"] == 0.0
    assert comparison["right"]["earth_node_kcl"]["status"] == "RECONCILED"


def test_earth_return_comparison_preserves_residuals_and_reports_missing_winding_records():
    left = {"transformer_earth_return": {"TX1:HV": _record(residual=0.01)}}
    right = {"transformer_earth_return": {"TX1:LV": _record()}}

    comparisons = _transformer_earth_return_comparison(left, right)

    assert {item["status"] for item in comparisons} == {"WINDING_EVIDENCE_MISSING"}
    hv = next(item for item in comparisons if item["winding_id"] == "TX1:HV")
    assert hv["left"]["current_reconciliation_residual_a"] == 0.01


def test_earth_return_comparison_export_contains_both_source_records_and_winding_deltas():
    left_record = SimpleNamespace(
        record_id=uuid4(), saved_at="2026-12-17T00:00:00+00:00",
        study_id=uuid4(), project_id="P1", activation_generation=1,
        source_revision="REV-A", study_type="short_circuit", status="completed",
        integrity_status="verified", integrity_message="",
        value={"transformer_earth_return": {"TX1:HV": _record(current=10.0)}},
    )
    right_record = SimpleNamespace(
        record_id=uuid4(), saved_at="2026-12-17T00:01:00+00:00",
        study_id=uuid4(), project_id="P1", activation_generation=1,
        source_revision="REV-A", study_type="short_circuit", status="completed",
        integrity_status="verified", integrity_message="",
        value={"transformer_earth_return": {"TX1:HV": _record(current=12.0)}},
    )
    comparison = SimpleNamespace(
        transformer_earth_return_deltas=_transformer_earth_return_comparison(
            left_record.value, right_record.value,
        ),
        compatible=True,
        compatibility_message="compatible",
        comparison_scope="SAME_REVISION_AND_GENERATION",
        same_source_revision=True,
        same_activation_generation=True,
        provenance_diagnostics=(),
        left=left_record,
        right=right_record,
    )
    service = object.__new__(StudyReadService)
    service.compare_study_results = lambda *args, **kwargs: comparison

    payload = json.loads(service.export_transformer_earth_return_comparison(
        left_record.record_id, right_record.record_id, project_id="P1",
    ))

    assert payload["format"] == "GridForgeTransformerEarthReturnComparison"
    assert payload["left"]["transformer_earth_return"]["TX1:HV"]["electrode"]["current_leaving_neutral_a"] == 10.0
    assert payload["right"]["transformer_earth_return"]["TX1:HV"]["electrode"]["current_leaving_neutral_a"] == 12.0
    assert payload["comparison"]["winding_comparisons"][0]["electrode_current_delta_a"] == 2.0

def test_earth_return_csv_report_groups_windings_and_keeps_both_execution_sides():
    import csv

    left_record = SimpleNamespace(record_id=uuid4(), saved_at="2026-12-17T00:00:00+00:00", study_id=uuid4(), project_id="P1", activation_generation=1, source_revision="REV-A", study_type="short_circuit", status="completed", integrity_status="verified", integrity_message="", value={"transformer_earth_return": {"TX1:HV": _record(current=10.0)}})
    right_record = SimpleNamespace(record_id=uuid4(), saved_at="2026-12-17T00:01:00+00:00", study_id=uuid4(), project_id="P1", activation_generation=1, source_revision="REV-A", study_type="short_circuit", status="completed", integrity_status="verified", integrity_message="", value={"transformer_earth_return": {"TX1:HV": _record(current=12.0)}})
    comparison = SimpleNamespace(transformer_earth_return_deltas=_transformer_earth_return_comparison(left_record.value, right_record.value), compatible=True, compatibility_message="compatible", comparison_scope="SAME_REVISION_AND_GENERATION", same_source_revision=True, same_activation_generation=True, provenance_diagnostics=(), left=left_record, right=right_record)
    service = object.__new__(StudyReadService)
    service.compare_study_results = lambda *args, **kwargs: comparison
    rows = list(csv.DictReader(service.export_transformer_earth_return_comparison_csv(left_record.record_id, right_record.record_id, project_id="P1").splitlines()))

    summary = next(row for row in rows if row["record_type"] == "winding_summary")
    assert summary["winding_id"] == "TX1:HV"
    assert summary["comparison_status"] == "BASE_COMPATIBLE"
    assert {row["evidence_side"] for row in rows if row["record_type"] == "execution_metadata"} == {"left", "right"}
    electrode_rows = [row for row in rows if row["record_type"] == "grounding_electrode"]
    assert {row["evidence_side"] for row in electrode_rows} == {"left", "right"}
    assert {row["current_a"] for row in electrode_rows} == {"10.0", "12.0"}
    segment_rows = [row for row in rows if row["record_type"] == "earth_return_segment"]
    assert {row["evidence_side"] for row in segment_rows} == {"left", "right"}
    assert any(row["delta_name"] == "electrode_current_delta_a" and row["delta_value"] == "2.0" for row in rows)


def test_earth_return_csv_report_withholds_deltas_and_keeps_both_provenance_sides():
    import csv

    left_record = SimpleNamespace(record_id=uuid4(), saved_at="2026-12-17T00:00:00+00:00", study_id=uuid4(), project_id="P1", activation_generation=1, source_revision="REV-A", study_type="short_circuit", status="completed", integrity_status="verified", integrity_message="", value={"transformer_earth_return": {"TX1:HV": _record(source="LEFT")}})
    right_record = SimpleNamespace(record_id=uuid4(), saved_at="2026-12-17T00:01:00+00:00", study_id=uuid4(), project_id="P1", activation_generation=1, source_revision="REV-A", study_type="short_circuit", status="completed", integrity_status="verified", integrity_message="", value={"transformer_earth_return": {"TX1:HV": _record(source="RIGHT")}})
    comparison = SimpleNamespace(transformer_earth_return_deltas=_transformer_earth_return_comparison(left_record.value, right_record.value), compatible=True, compatibility_message="compatible", comparison_scope="SAME_REVISION_AND_GENERATION", same_source_revision=True, same_activation_generation=True, provenance_diagnostics=(), left=left_record, right=right_record)
    service = object.__new__(StudyReadService)
    service.compare_study_results = lambda *args, **kwargs: comparison
    rows = list(csv.DictReader(service.export_transformer_earth_return_comparison_csv(left_record.record_id, right_record.record_id, project_id="P1").splitlines()))

    summary = next(row for row in rows if row["record_type"] == "winding_summary")
    assert summary["comparison_status"] == "ELECTRODE_CONFIGURATION_CHANGED"
    assert not any(row["record_type"] == "winding_delta" for row in rows)
    electrode_rows = [row for row in rows if row["record_type"] == "grounding_electrode"]
    assert {row["source_reference"] for row in electrode_rows} == {"LEFT", "RIGHT"}



def test_earth_return_comparison_classifies_electrode_configuration_change_separately():
    left = {"transformer_earth_return": {"TX1:HV": _record(source="TX1", impedance=2.0)}}
    changed = _record(source="TX1-ALT", impedance=3.0)
    right = {"transformer_earth_return": {"TX1:HV": changed}}

    (comparison,) = _transformer_earth_return_comparison(left, right)

    assert comparison["configuration_status"] == "ELECTRODE_CONFIGURATION_CHANGED"
    assert comparison["electrode_configuration_changed"] is True
    assert comparison["return_topology_changed"] is False
    assert comparison["operating_values_comparable"] is False
    assert "electrode_current_delta_a" not in comparison


def test_earth_return_comparison_classifies_return_topology_changes_and_withholds_deltas():
    left_record = _record()
    right_record = _record()
    right_record["earth_return"]["earth_return_segments"] = (
        {
            "connection_id": "TX1-HV-RETURN-2",
            "source_reference": "TX1",
            "from_node_id": "TX1-HV-EARTH",
            "to_node_id": "GRID-EARTH",
            "impedance_ohm": 0.5,
            "current_a": 12.0,
            "voltage_drop_v": 6.0,
            "voltage_drop_residual_v": 0.0,
        },
    )
    left = {"transformer_earth_return": {"TX1:HV": left_record}}
    right = {"transformer_earth_return": {"TX1:HV": right_record}}

    (comparison,) = _transformer_earth_return_comparison(left, right)

    assert comparison["configuration_status"] == "RETURN_TOPOLOGY_CHANGED"
    assert comparison["return_topology_changed"] is True
    assert comparison["operating_values_comparable"] is False
    assert "electrode_current_delta_a" not in comparison


def test_earth_return_comparison_identifies_return_impedance_change_without_calling_it_topology():
    left_record = _record()
    right_record = _record()
    right_record["earth_return"]["earth_return_segments"][0]["impedance_ohm"] = 0.75
    left = {"transformer_earth_return": {"TX1:HV": left_record}}
    right = {"transformer_earth_return": {"TX1:HV": right_record}}

    (comparison,) = _transformer_earth_return_comparison(left, right)

    assert comparison["configuration_status"] == "RETURN_PATH_CONFIGURATION_CHANGED"
    assert comparison["return_topology_changed"] is False
    assert comparison["return_path_configuration_changed"] is True
    assert comparison["operating_values_comparable"] is False
    assert "electrode_current_delta_a" not in comparison


def test_earth_return_comparison_keeps_operating_delta_when_only_reconciled_values_change():
    left = {"transformer_earth_return": {"TX1:HV": _record(current=10.0, voltage=20.0)}}
    right = {"transformer_earth_return": {"TX1:HV": _record(current=12.0, voltage=24.0)}}

    (comparison,) = _transformer_earth_return_comparison(left, right)

    assert comparison["configuration_status"] == "BASE_COMPATIBLE"
    assert comparison["operating_values_comparable"] is True
    assert comparison["electrode_configuration_changed"] is False
    assert comparison["return_topology_changed"] is False
    assert comparison["electrode_current_delta_a"] == 2.0


def test_earth_return_comparison_detects_endpoint_change_and_segment_order_change():
    left_record = _record()
    second = dict(left_record["earth_return"]["earth_return_segments"][0])
    second.update({
        "connection_id": "TX1-HV-RETURN-2",
        "from_node_id": "GRID-EARTH",
        "to_node_id": "EARTH-REFERENCE",
    })
    first = dict(left_record["earth_return"]["earth_return_segments"][0])
    first.update({
        "connection_id": "TX1-HV-RETURN-1A",
        "from_node_id": "TX1-HV-EARTH",
        "to_node_id": "MID-EARTH",
    })
    left_record["earth_return"]["earth_return_segments"] = (first, second)

    endpoint_changed = _record()
    endpoint_changed["earth_return"]["earth_return_segments"] = (
        dict(first, to_node_id="OTHER-MID-EARTH"),
        second,
    )
    (endpoint_comparison,) = _transformer_earth_return_comparison(
        {"transformer_earth_return": {"TX1:HV": left_record}},
        {"transformer_earth_return": {"TX1:HV": endpoint_changed}},
    )
    assert endpoint_comparison["return_topology_changed"] is True
    assert endpoint_comparison["operating_values_comparable"] is False
    assert "electrode_current_delta_a" not in endpoint_comparison

    reordered = _record()
    reordered["earth_return"]["earth_return_segments"] = (second, first)
    (order_comparison,) = _transformer_earth_return_comparison(
        {"transformer_earth_return": {"TX1:HV": left_record}},
        {"transformer_earth_return": {"TX1:HV": reordered}},
    )
    assert order_comparison["return_topology_changed"] is True
    assert order_comparison["operating_values_comparable"] is False



def test_earth_return_comparison_matches_physical_winding_when_archive_key_changes():
    left_record = _record(current=10.0, voltage=20.0)
    right_record = _record(current=12.0, voltage=24.0)
    left = {"transformer_earth_return": {"legacy-key": left_record}}
    right = {"transformer_earth_return": {"renamed-key": right_record}}

    (comparison,) = _transformer_earth_return_comparison(left, right)

    assert comparison["left_winding_key"] == "legacy-key"
    assert comparison["right_winding_key"] == "renamed-key"
    assert comparison["configuration_status"] == "BASE_COMPATIBLE"
    assert comparison["operating_values_comparable"] is True
    assert comparison["electrode_current_delta_a"] == 2.0


def test_earth_return_comparison_reports_added_and_removed_windings_without_pairing_them():
    removed = _record()
    removed.update({
        "transformer_id": "TX0",
        "neutral_node_id": "TX0-HV-NEUTRAL",
        "earth_node_id": "TX0-HV-EARTH",
    })
    added = _record()
    added.update({
        "transformer_id": "TX2",
        "neutral_node_id": "TX2-HV-NEUTRAL",
        "earth_node_id": "TX2-HV-EARTH",
    })
    left = {"transformer_earth_return": {"TX1:HV": removed}}
    right = {"transformer_earth_return": {"TX2:HV": added}}

    comparisons = _transformer_earth_return_comparison(left, right)

    assert {item["configuration_status"] for item in comparisons} == {"WINDING_REMOVED", "WINDING_ADDED"}
    assert all(item["operating_values_comparable"] is False for item in comparisons)
    assert all("electrode_current_delta_a" not in item for item in comparisons)


def test_earth_return_comparison_marks_same_archive_key_with_changed_physical_identity():
    left_record = _record()
    right_record = _record()
    right_record["neutral_node_id"] = "OTHER-NEUTRAL"
    (comparison,) = _transformer_earth_return_comparison(
        {"transformer_earth_return": {"TX1:HV": left_record}},
        {"transformer_earth_return": {"TX1:HV": right_record}},
    )

    assert comparison["configuration_status"] == "WINDING_IDENTITY_CHANGED"
    assert comparison["operating_values_comparable"] is False
    assert "electrode_current_delta_a" not in comparison



def test_earth_return_comparison_does_not_pair_duplicate_physical_winding_identities():
    first = _record()
    duplicate = _record()
    right_record = _record(current=12.0, voltage=24.0)
    comparisons = _transformer_earth_return_comparison(
        {"transformer_earth_return": {"left-a": first, "left-b": duplicate}},
        {"transformer_earth_return": {"right-a": right_record}},
    )

    assert len(comparisons) == 3
    assert all(item["configuration_status"] == "AMBIGUOUS_WINDING_IDENTITY" for item in comparisons)
    assert all(item["operating_values_comparable"] is False for item in comparisons)
    assert all("electrode_current_delta_a" not in item for item in comparisons)


def test_earth_return_archive_comparison_json_and_csv_preserve_added_removed_and_ambiguous_evidence():
    import csv

    removed = _record()
    added = _record()
    added.update({
        "transformer_id": "TX2",
        "neutral_node_id": "TX2-HV-NEUTRAL",
        "earth_node_id": "TX2-HV-EARTH",
    })
    duplicate_a = _record()
    duplicate_b = _record()
    left_record = SimpleNamespace(
        record_id=uuid4(), saved_at="2026-12-17T00:00:00+00:00",
        study_id=uuid4(), project_id="P1", activation_generation=1,
        source_revision="REV-A", study_type="short_circuit", status="completed",
        integrity_status="verified", integrity_message="",
        value={"transformer_earth_return": {
            "removed-key": removed, "ambiguous-a": duplicate_a, "ambiguous-b": duplicate_b,
        }},
    )
    right_record = SimpleNamespace(
        record_id=uuid4(), saved_at="2026-12-17T00:01:00+00:00",
        study_id=uuid4(), project_id="P1", activation_generation=1,
        source_revision="REV-A", study_type="short_circuit", status="completed",
        integrity_status="verified", integrity_message="",
        value={"transformer_earth_return": {
            "added-key": added, "ambiguous-right": _record(current=14.0),
        }},
    )
    comparisons = _transformer_earth_return_comparison(left_record.value, right_record.value)
    comparison = SimpleNamespace(
        transformer_earth_return_deltas=comparisons,
        compatible=True, compatibility_message="compatible",
        comparison_scope="SAME_REVISION_AND_GENERATION",
        same_source_revision=True, same_activation_generation=True,
        provenance_diagnostics=(), left=left_record, right=right_record,
    )
    service = object.__new__(StudyReadService)
    service.compare_study_results = lambda *args, **kwargs: comparison

    payload = json.loads(service.export_transformer_earth_return_comparison(
        left_record.record_id, right_record.record_id, project_id="P1",
    ))
    summary = payload["comparison"]["evidence_summary"]
    assert summary == {
        "matched_physical_identity": 0,
        "key_paired_identity_changed": 0,
        "left_only": 1,
        "right_only": 1,
        "ambiguous": 3,
    }
    records = payload["comparison"]["winding_comparisons"]
    assert all("left" in row and "right" in row for row in records)
    assert all(row.get("electrode_current_delta_a") is None for row in records)

    rows = list(csv.DictReader(service.export_transformer_earth_return_comparison_csv(
        left_record.record_id, right_record.record_id, project_id="P1",
    ).splitlines()))
    summaries = [row for row in rows if row["record_type"] == "winding_summary"]
    assert {row["evidence_disposition"] for row in summaries} == {
        "LEFT_ONLY", "RIGHT_ONLY", "AMBIGUOUS",
    }
    assert all(row["ambiguous_identity"] == "True" for row in summaries
               if row["evidence_disposition"] == "AMBIGUOUS")
    assert all(row["ambiguous_identity"] == "False" for row in summaries
               if row["evidence_disposition"] in {"LEFT_ONLY", "RIGHT_ONLY"})
    assert all(row["delta_name"] == "" for row in rows if row["record_type"] in {
        "winding_summary", "missing_winding_evidence",
    })
