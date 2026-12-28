from __future__ import annotations

import csv
import json
import os
import tempfile
from collections.abc import Mapping
from dataclasses import fields, is_dataclass
from enum import Enum
from io import StringIO
from pathlib import Path
from typing import Any
from uuid import UUID


class StudyResultExportService:
    """Export published live or archived Application read models without rerunning studies."""

    @classmethod
    def _value(cls, value: Any) -> Any:
        if value is None or isinstance(value, (str, int, bool)):
            return value
        if isinstance(value, float):
            # JSON has no NaN/Infinity literals. Preserve solver diagnostics
            # explicitly instead of failing the entire export with allow_nan=False.
            import math
            return value if math.isfinite(value) else {"non_finite": repr(value)}
        if isinstance(value, UUID):
            return str(value)
        if isinstance(value, Enum):
            return value.value
        if isinstance(value, complex):
            return {
                "real": cls._value(float(value.real)),
                "imaginary": cls._value(float(value.imag)),
            }
        if isinstance(value, Mapping):
            return {str(key): cls._value(item) for key, item in value.items()}
        if is_dataclass(value) and not isinstance(value, type):
            # Match the archive's generic-dataclass representation. Without the
            # type tag, a live result exports as plain fields while its restored
            # archived counterpart exports as a tagged mapping, breaking evidence
            # parity even though both describe the same immutable sample.
            return {
                "$dataclass": f"{type(value).__module__}.{type(value).__qualname__}",
                "fields": {
                    item.name: cls._value(getattr(value, item.name))
                    for item in fields(value)
                },
            }
        if isinstance(value, (tuple, list, set, frozenset)):
            return [cls._value(item) for item in value]
        tolist = getattr(value, "tolist", None)
        if callable(tolist):
            return cls._value(tolist())
        item = getattr(value, "item", None)
        if callable(item):
            try:
                return cls._value(item())
            except (TypeError, ValueError):
                pass
        return repr(value)

    @classmethod
    def build_document(cls, result: object) -> dict[str, Any]:
        archived = getattr(result, "record_id", None) is not None
        # ArchivedStudyResult is an envelope: execution identity and numerical
        # payload live on its nested StudyResult. Export both layers rather
        # than emitting an archive record ID with empty execution provenance.
        execution = getattr(result, "result", result) if archived else result
        archive_names = ("record_id", "saved_at", "integrity_status", "integrity_message")
        execution_names = (
            "study_id", "project_id", "activation_generation", "source_revision",
            "study_type", "status", "message", "draft_document_id",
            "draft_snapshot_id", "draft_revision", "case_revision", "case_fingerprint",
        )
        provenance = {
            name: cls._value(getattr(result, name))
            for name in archive_names
            if hasattr(result, name)
        }
        provenance.update({
            name: cls._value(getattr(execution, name))
            for name in execution_names
            if hasattr(execution, name)
        })
        if archived:
            provenance["freshness"] = "ARCHIVED"
        elif hasattr(result, "current"):
            provenance["freshness"] = "CURRENT" if bool(getattr(result, "current")) else "STALE"
        if hasattr(result, "evidence_eligible"):
            provenance["evidence_eligible"] = bool(getattr(result, "evidence_eligible"))
            provenance["eligibility_reasons"] = cls._value(getattr(result, "eligibility_reasons", ()))
        manifest = getattr(execution, "execution_manifest", None)
        if manifest is not None:
            provenance["case_revision"] = getattr(manifest, "case_revision", None)
            provenance["case_fingerprint"] = getattr(manifest, "case_fingerprint", None)
        return {
            "schema": "gridforge.study-result-export",
            "schema_version": 2,
            "provenance_schema": "gridforge.study-execution-provenance",
            "provenance_schema_version": 1,
            "execution_source": "ARCHIVE" if archived else "LIVE",
            "provenance": provenance,
            "metadata": cls._value(getattr(execution, "metadata", {})),
            "result": cls._value(getattr(execution, "value", None)),
        }

    @staticmethod
    def _csv_rows(document: dict[str, Any]):
        yield ("provenance", "execution_source", json.dumps(document.get("execution_source"), ensure_ascii=False))
        for key, value in document["provenance"].items():
            yield ("provenance", key, json.dumps(value, ensure_ascii=False))
        def flatten_metadata(value: Any, path: str):
            if isinstance(value, dict):
                for key, nested in value.items():
                    yield from flatten_metadata(nested, f"{path}.{key}" if path else str(key))
            elif isinstance(value, list):
                for index, nested in enumerate(value):
                    yield from flatten_metadata(nested, f"{path}[{index}]")
            else:
                yield ("metadata", path or "metadata", json.dumps(value, ensure_ascii=False))
        yield from flatten_metadata(document.get("metadata", {}), "metadata")
        payload = document.get("result")
        def scenario_earth_return_records(value: Any, path: str):
            if isinstance(value, dict):
                fields_value = value.get("fields")
                if isinstance(fields_value, dict):
                    yield from scenario_earth_return_records(fields_value, path)
                for key, nested in value.items():
                    if key == "fields" and isinstance(fields_value, dict):
                        continue
                    if key == "transformer_earth_return" and isinstance(nested, dict):
                        for winding_id, record in nested.items():
                            if not isinstance(record, dict):
                                continue
                            identity = f"{path}:{winding_id}"
                            yield ("short_circuit_transformer_earth_return", identity, json.dumps(record, ensure_ascii=False))
                            electrode = record.get("electrode")
                            if isinstance(electrode, dict):
                                yield ("short_circuit_transformer_ground_electrode", f"{identity}:{electrode.get('connection_id', 'electrode')}", json.dumps(electrode, ensure_ascii=False))
                            earth_return = record.get("earth_return")
                            segments = earth_return.get("earth_return_segments", []) if isinstance(earth_return, dict) else []
                            for segment in segments if isinstance(segments, (list, tuple)) else ():
                                if isinstance(segment, dict):
                                    yield ("short_circuit_transformer_earth_return_segment", f"{identity}:{segment.get('connection_id', 'segment')}", json.dumps(segment, ensure_ascii=False))
                    else:
                        yield from scenario_earth_return_records(nested, f"{path}.{key}")
            elif isinstance(value, list):
                for index, nested in enumerate(value):
                    yield from scenario_earth_return_records(nested, f"{path}[{index}]")
        if isinstance(payload, dict) and isinstance(payload.get("fault_scenarios"), list):
            # Keep each Protection scenario visible even when it has no samples
            # or relay decisions. Samples and their detached measurement
            # provenance remain separately addressable in the exported record.
            for scenario in payload["fault_scenarios"]:
                if not isinstance(scenario, dict):
                    continue
                scenario_id = str(scenario.get("scenario_id", "unknown"))
                short_circuit = scenario.get("short_circuit_result")
                short_circuit = short_circuit if isinstance(short_circuit, dict) else {}
                yield from scenario_earth_return_records(short_circuit, f"scenario:{scenario_id}:short_circuit")
                execution = scenario.get("execution")
                execution = execution if isinstance(execution, dict) else {}
                samples = scenario.get("measurement_samples")
                samples = samples if isinstance(samples, list) else []
                decisions = execution.get("decisions")
                decisions = decisions if isinstance(decisions, list) else []
                diagnostics = list(scenario.get("coordination_diagnostics") or [])
                diagnostics.extend(scenario.get("transient_coordination_diagnostics") or [])
                diagnostics.extend(scenario.get("diagnostics") or [])
                diagnostics.extend(execution.get("diagnostics") or [])
                configuration = scenario.get("configuration")
                configuration = configuration if isinstance(configuration, dict) else {}
                coordination_report = scenario.get("coordination_report")
                coordination_report_fields = (
                    coordination_report.get("fields")
                    if isinstance(coordination_report, dict)
                    and isinstance(coordination_report.get("fields"), dict)
                    else coordination_report
                )
                coordination_grades = (
                    coordination_report_fields.get("grades", [])
                    if isinstance(coordination_report_fields, dict)
                    else []
                )
                if not isinstance(coordination_grades, list):
                    coordination_grades = []
                outcome = {
                    "fault_bus_id": configuration.get("fault_bus_id"),
                    "fault_type": configuration.get("fault_type"),
                    "short_circuit_status": short_circuit.get("status"),
                    "short_circuit_success": short_circuit.get("success"),
                    "relay_evaluation_completed": scenario.get("relay_evaluation_completed"),
                    "measurement_sample_count": len(samples),
                    "relay_decision_count": len(decisions),
                    "coordination_report_available": scenario.get("coordination_report") is not None,
                    "coordination_grade_count": len(coordination_grades),
                    "transient_coordination_report_available": scenario.get("transient_coordination_report") is not None,
                    "diagnostic_count": len(diagnostics),
                }
                yield ("protection_scenario", scenario_id, json.dumps(outcome, ensure_ascii=False))
                for index, grade in enumerate(coordination_grades):
                    if not isinstance(grade, dict):
                        grade = {"value": grade}
                    grade_fields = grade.get("fields")
                    if not isinstance(grade_fields, dict):
                        grade_fields = grade
                    pair_identity = (
                        f"{grade_fields.get('downstream_function_id', 'downstream')}"
                        f"->{grade_fields.get('upstream_function_id', 'upstream')}"
                    )
                    grade_scenario = str(grade_fields.get("scenario_id", scenario_id))
                    grade_identity = f"{scenario_id}:{grade_scenario}:{pair_identity}:{index}"
                    yield ("protection_coordination_grade", grade_identity, json.dumps(grade, ensure_ascii=False))
                for index, sample in enumerate(samples):
                    if not isinstance(sample, dict):
                        sample = {"value": sample}
                    # Live dataclass samples and archived samples share the
                    # archive's tagged representation; read identity/provenance
                    # from its fields while preserving the full tagged sample.
                    sample_fields = sample.get("fields")
                    if not isinstance(sample_fields, dict):
                        sample_fields = sample
                    binding_id = str(sample_fields.get("binding_id", index))
                    sample_identity = f"{scenario_id}:{binding_id}"
                    yield ("protection_measurement_sample", sample_identity, json.dumps(sample, ensure_ascii=False))
                    sample_provenance = sample_fields.get("provenance")
                    if isinstance(sample_provenance, dict):
                        for provenance_key, provenance_value in sorted(sample_provenance.items()):
                            yield (
                                "protection_measurement_provenance",
                                f"{sample_identity}:{provenance_key}",
                                json.dumps(provenance_value, ensure_ascii=False),
                            )
                for index, decision in enumerate(decisions):
                    decision_fields = decision.get("fields") if isinstance(decision, dict) else None
                    if not isinstance(decision_fields, dict):
                        decision_fields = decision if isinstance(decision, dict) else {}
                    identity = str(decision_fields.get("element_id", index))
                    decision_identity = f"{scenario_id}:{identity}"
                    yield ("protection_decision", decision_identity, json.dumps(decision, ensure_ascii=False))
                    decision_metadata = decision_fields.get("metadata")
                    decision_metadata = decision_metadata if isinstance(decision_metadata, dict) else {}
                    input_evidence = decision_metadata.get("scenario_input_evidence")
                    if isinstance(input_evidence, dict):
                        for input_name, evidence in sorted(input_evidence.items()):
                            if not isinstance(evidence, dict):
                                continue
                            input_identity = f"{decision_identity}:{input_name}"
                            yield ("protection_relay_input_evidence", input_identity, json.dumps(evidence, ensure_ascii=False))
                            presented_provenance = evidence.get("presented_provenance")
                            if isinstance(presented_provenance, dict):
                                for key, value in sorted(presented_provenance.items()):
                                    yield ("protection_relay_input_provenance", f"{input_identity}:{key}", json.dumps(value, ensure_ascii=False))
                            sample_provenance = evidence.get("sample_provenance")
                            if isinstance(sample_provenance, list):
                                for sample_index, sample_details in enumerate(sample_provenance):
                                    if not isinstance(sample_details, dict):
                                        continue
                                    for key, value in sorted(sample_details.items()):
                                        yield ("protection_relay_input_sample_provenance", f"{input_identity}:{sample_index}:{key}", json.dumps(value, ensure_ascii=False))
                for index, diagnostic in enumerate(diagnostics):
                    yield ("protection_diagnostic", f"{scenario_id}:{index}", json.dumps(diagnostic, ensure_ascii=False))
            return

        if isinstance(payload, dict) and isinstance(payload.get("cases"), list):
            for case in payload["cases"]:
                if not isinstance(case, dict):
                    continue
                case_id = str(case.get("case_id", "unknown"))
                violations = case.get("violations") or []
                yield ("contingency_case", case_id, json.dumps({
                    "outages": case.get("outages"),
                    "success": case.get("success"),
                    "converged": case.get("converged"),
                    "error": case.get("error"),
                    "violation_count": len(violations),
                }, ensure_ascii=False))
                for violation in violations:
                    keys = ("category", "element_id", "value", "limit", "severity")
                    detail = {key: violation.get(key) for key in keys} if isinstance(violation, dict) else {}
                    detail["outages"] = case.get("outages")
                    yield ("contingency_violation", case_id, json.dumps(detail, ensure_ascii=False))
            return

        def flatten(value: Any, path: str):
            if isinstance(value, dict):
                for key, nested in value.items():
                    yield from flatten(nested, f"{path}.{key}" if path else str(key))
            elif isinstance(value, list):
                for index, nested in enumerate(value):
                    yield from flatten(nested, f"{path}[{index}]")
            else:
                yield ("result", path or "value", json.dumps(value, ensure_ascii=False))
        def transformer_earth_return_records(value: Any, path: str = "result"):
            if isinstance(value, dict):
                fields_value = value.get("fields")
                if isinstance(fields_value, dict):
                    yield from transformer_earth_return_records(fields_value, path)
                for key, nested in value.items():
                    if key == "fields" and isinstance(fields_value, dict):
                        continue
                    if key == "transformer_earth_return" and isinstance(nested, dict):
                        for winding_id, record in nested.items():
                            if not isinstance(record, dict):
                                continue
                            yield (
                                "short_circuit_transformer_earth_return",
                                f"{path}:{winding_id}",
                                json.dumps(record, ensure_ascii=False),
                            )
                            electrode = record.get("electrode")
                            if isinstance(electrode, dict):
                                yield (
                                    "short_circuit_transformer_ground_electrode",
                                    f"{path}:{winding_id}:{electrode.get('connection_id', 'electrode')}",
                                    json.dumps(electrode, ensure_ascii=False),
                                )
                            earth_return = record.get("earth_return")
                            segments = earth_return.get("earth_return_segments", []) if isinstance(earth_return, dict) else []
                            if isinstance(segments, (list, tuple)):
                                for segment in segments:
                                    if not isinstance(segment, dict):
                                        continue
                                    yield (
                                        "short_circuit_transformer_earth_return_segment",
                                        f"{path}:{winding_id}:{segment.get('connection_id', 'segment')}",
                                        json.dumps(segment, ensure_ascii=False),
                                    )
                    else:
                        yield from transformer_earth_return_records(nested, f"{path}.{key}")
            elif isinstance(value, (list, tuple)):
                for index, nested in enumerate(value):
                    yield from transformer_earth_return_records(nested, f"{path}[{index}]")
        yield from transformer_earth_return_records(payload)
        yield from flatten(payload, "result")

    @staticmethod
    def _write_atomic(destination: Path, payload: bytes) -> None:
        """Replace an export only after its complete payload is durably written."""
        descriptor, temporary_name = tempfile.mkstemp(
            dir=destination.parent,
            prefix=f".{destination.name}.",
            suffix=".tmp",
        )
        temporary_path = Path(temporary_name)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary_path, destination)
        except BaseException:
            temporary_path.unlink(missing_ok=True)
            raise

    def export_to_path(self, result: object, path: str) -> Path:
        """Atomically write JSON or engineering CSV without mutating the read model."""
        destination = Path(path).expanduser()
        if destination.suffix.lower() not in {".json", ".csv"}:
            raise ValueError("Choose a .json or .csv export destination.")
        document = self.build_document(result)
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.suffix.lower() == ".json":
            payload = (
                json.dumps(document, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
            ).encode("utf-8")
        else:
            buffer = StringIO(newline="")
            writer = csv.writer(buffer)
            writer.writerow(("record_type", "identity", "details_json"))
            writer.writerows(self._csv_rows(document))
            payload = ("\ufeff" + buffer.getvalue()).encode("utf-8")
        self._write_atomic(destination, payload)
        return destination
