
"""Persistence-owned migration boundaries for historical GridForge data.

Migration is detached from Application, Core mutation, and Qt/UI state. It
transforms raw persisted mappings into the current canonical representation;
validation and deserialization happen only afterwards.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from copy import deepcopy
from dataclasses import dataclass
from typing import Any, Mapping
from uuid import UUID

from .project_package import PROJECT_SCHEMA_VERSION, PRESENTATION_SCHEMA_VERSION, SLD_SCHEMA_VERSION, CONNECTIVITY_SERIALIZATION_VERSION


class AmbiguousElectricalDataError(ValueError):
    """Raised when legacy electrical values cannot be interpreted safely."""


@dataclass(frozen=True, slots=True)
class MigrationResult:
    """Detached migration output containing only explicitly resolved values."""

    equipment_type: str
    values: Mapping[str, Any]
    migrated: bool


class LegacyElectricalDataMigration:
    """Validate and migrate legacy electrical payloads without guessing units."""

    def migrate(self, equipment_type: str, payload: Mapping[str, Any]) -> MigrationResult:
        if not isinstance(equipment_type, str) or not equipment_type.strip():
            raise ValueError("equipment_type must be a non-empty string.")
        if not isinstance(payload, Mapping):
            raise TypeError("payload must be a mapping.")
        normalized_type = equipment_type.strip().lower()
        values = deepcopy(dict(payload))
        if normalized_type == "cable":
            self._validate_cable(values)
        elif normalized_type == "transformer":
            self._validate_transformer(values)
        return MigrationResult(normalized_type, values, True)

    @staticmethod
    def _validate_cable(values: Mapping[str, Any]) -> None:
        legacy = {key: values.get(key) for key in ("r", "x", "b") if key in values}
        if not legacy:
            return
        explicit_units = values.get("impedance_units")
        if explicit_units is None:
            raise AmbiguousElectricalDataError(
                "Legacy cable r/x/b values require explicit impedance_units; "
                "migration will not guess ohms versus per-unit."
            )
        units = str(explicit_units).strip().lower()
        if units not in {"ohm", "ohms", "pu", "per_unit"}:
            raise AmbiguousElectricalDataError(
                f"Unsupported legacy cable impedance_units={explicit_units!r}."
            )

    @staticmethod
    def _validate_transformer(values: Mapping[str, Any]) -> None:
        if "impedance_basis" not in values:
            raise AmbiguousElectricalDataError(
                "Legacy transformer impedance requires an explicit impedance_basis; "
                "migration will not infer the basis."
            )
        basis = str(values["impedance_basis"]).strip().lower()
        if basis not in {
            "ohm_hv", "ohm_lv", "percent_on_rated", "pu_on_rated",
            "pu_on_system", "pu", "engineering",
        }:
            raise AmbiguousElectricalDataError(
                f"Unsupported transformer impedance_basis={values['impedance_basis']!r}."
            )


class ProjectMigrationError(ValueError):
    """Raised when persisted project data cannot be migrated safely."""


class UnsupportedProjectSchemaError(ProjectMigrationError):
    """Raised for project schemas outside the supported migration range."""


class ProjectMigration(ABC):
    """One deterministic, side-effect-free project schema migration step."""

    source_schema: int
    target_schema: int

    @abstractmethod
    def migrate(self, data: Mapping[str, Any]) -> Mapping[str, Any]:
        """Return a detached representation in target_schema."""


class _ProjectSchema1To2(ProjectMigration):
    source_schema = 1
    target_schema = 2

    def migrate(self, data: Mapping[str, Any]) -> Mapping[str, Any]:
        result = deepcopy(dict(data))
        if result.get("schema", 1) != self.source_schema:
            raise ProjectMigrationError("Project schema 1-to-2 received a non-schema-1 payload.")
        project = result.get("project")
        if not isinstance(project, Mapping):
            raise ProjectMigrationError("Project metadata is required before migrating schema 1.")
        project_id = project.get("project_id")
        if not isinstance(project_id, str) or not project_id.strip():
            raise ProjectMigrationError(
                "Project schema 1 migration requires a stable project_id for the legacy SLD."
            )

        presentations = result.get("presentations")
        legacy_sld = result.get("sld")
        if presentations is None:
            if legacy_sld is None:
                documents: list[dict[str, Any]] = []
                active_id = None
            elif isinstance(legacy_sld, Mapping):
                document = deepcopy(dict(legacy_sld))
                document_id = document.get("document_id")
                if not isinstance(document_id, str) or not document_id.strip():
                    document_id = f"{project_id}:sld"
                document["document_id"] = document_id
                document.setdefault("document_type", "sld")
                documents = [document]
                active_id = document_id
            else:
                raise ProjectMigrationError("Legacy project sld payload must be an object.")
            result["presentations"] = {
                "schema": PRESENTATION_SCHEMA_VERSION,
                "documents": documents,
                "active_document_id": active_id,
            }
        elif not isinstance(presentations, Mapping):
            raise ProjectMigrationError("Legacy presentations payload must be an object.")

        result.pop("sld", None)
        result["schema"] = self.target_schema
        return result


class _ProjectSchema2To3(ProjectMigration):
    source_schema = 2
    target_schema = 3

    def migrate(self, data: Mapping[str, Any]) -> Mapping[str, Any]:
        result = deepcopy(dict(data))
        if result.get("schema") != self.source_schema:
            raise ProjectMigrationError("Project schema 2-to-3 received a non-schema-2 payload.")
        result.setdefault("measurement", {"channels": []})
        result.setdefault("dynamic_models", [])
        result.setdefault("dynamic_component_models", [])
        result["schema"] = self.target_schema
        return result


class _ProjectSchema3To4(ProjectMigration):
    source_schema = 3
    target_schema = 4

    def migrate(self, data: Mapping[str, Any]) -> Mapping[str, Any]:
        result = deepcopy(dict(data))
        if result.get("schema") != self.source_schema:
            raise ProjectMigrationError("Project schema 3-to-4 received a non-schema-3 payload.")
        result.setdefault("study_cases", [])
        result["schema"] = self.target_schema
        return result


class _ProjectSchema4To5(ProjectMigration):
    source_schema = 4
    target_schema = 5

    def migrate(self, data: Mapping[str, Any]) -> Mapping[str, Any]:
        result = deepcopy(dict(data))
        if result.get("schema") != self.source_schema:
            raise ProjectMigrationError("Project schema 4-to-5 received a non-schema-4 payload.")

        protection = result.get("protection")
        if protection is not None:
            if not isinstance(protection, Mapping):
                raise ProjectMigrationError("Protection configuration must be an object during schema 4-to-5 migration.")
            protection_copy = deepcopy(dict(protection))
            raw_bindings = protection_copy.get("measurement_bindings", [])
            raw_schemes = protection_copy.get("differential_schemes", [])
            if not isinstance(raw_bindings, list):
                raise ProjectMigrationError("Protection measurement_bindings must be an array during schema 4-to-5 migration.")
            if not isinstance(raw_schemes, list):
                raise ProjectMigrationError("Protection differential_schemes must be an array during schema 4-to-5 migration.")

            bindings_by_id: dict[str, Mapping[str, Any]] = {}
            for index, binding in enumerate(raw_bindings):
                if not isinstance(binding, Mapping):
                    raise ProjectMigrationError(
                        f"Protection measurement binding at index {index} is not an object; differential ownership cannot be resolved."
                    )
                binding_id = binding.get("binding_id")
                if not isinstance(binding_id, str) or not binding_id.strip():
                    raise ProjectMigrationError(
                        f"Protection measurement binding at index {index} has no stable binding_id."
                    )
                if binding_id in bindings_by_id:
                    raise ProjectMigrationError(
                        f"Duplicate Protection measurement binding ID {binding_id!r}; differential ownership is ambiguous."
                    )
                bindings_by_id[binding_id] = binding

            migrated_schemes: list[dict[str, Any]] = []
            for index, raw_scheme in enumerate(raw_schemes):
                if not isinstance(raw_scheme, Mapping):
                    raise ProjectMigrationError(
                        f"Differential scheme at index {index} is not an object; ownership cannot be migrated."
                    )
                scheme = deepcopy(dict(raw_scheme))
                scheme_id = scheme.get("scheme_id", f"<index:{index}>")
                member_ids = scheme.get("measurement_binding_ids")
                if not isinstance(member_ids, list) or len(member_ids) < 2:
                    raise ProjectMigrationError(
                        f"Differential scheme {scheme_id!r} must contain at least two explicit measurement_binding_ids."
                    )

                member_owners: set[str] = set()
                for binding_id in member_ids:
                    if not isinstance(binding_id, str) or not binding_id.strip():
                        raise ProjectMigrationError(
                            f"Differential scheme {scheme_id!r} contains an invalid measurement binding ID."
                        )
                    binding = bindings_by_id.get(binding_id)
                    if binding is None:
                        raise ProjectMigrationError(
                            f"Differential scheme {scheme_id!r} references missing measurement binding {binding_id!r}."
                        )
                    measurement_type = binding.get("measurement_type")
                    if not isinstance(measurement_type, str) or measurement_type.strip().lower() != "current":
                        raise ProjectMigrationError(
                            f"Differential scheme {scheme_id!r} member {binding_id!r} is not a current measurement binding."
                        )
                    owner = binding.get("protection_element_id")
                    if not isinstance(owner, str) or not owner.strip():
                        raise ProjectMigrationError(
                            f"Differential scheme {scheme_id!r} member {binding_id!r} has no Protection element owner."
                        )
                    member_owners.add(owner.strip())

                if len(member_owners) != 1:
                    raise ProjectMigrationError(
                        f"Differential scheme {scheme_id!r} spans multiple Protection element owners; migration will not guess an owner."
                    )
                resolved_owner = next(iter(member_owners))
                persisted_owner = scheme.get("protection_element_id")
                if persisted_owner is not None:
                    if not isinstance(persisted_owner, str) or not persisted_owner.strip():
                        raise ProjectMigrationError(
                            f"Differential scheme {scheme_id!r} has an invalid persisted protection_element_id."
                        )
                    if persisted_owner.strip() != resolved_owner:
                        raise ProjectMigrationError(
                            f"Differential scheme {scheme_id!r} persisted owner {persisted_owner!r} conflicts with member owner {resolved_owner!r}."
                        )
                scheme["protection_element_id"] = resolved_owner
                migrated_schemes.append(scheme)

            protection_copy["differential_schemes"] = migrated_schemes
            result["protection"] = protection_copy

        result["schema"] = self.target_schema
        return result


class _ProjectSchema5To6(ProjectMigration):
    source_schema = 5
    target_schema = 6

    def migrate(self, data: Mapping[str, Any]) -> Mapping[str, Any]:
        result = deepcopy(dict(data))
        if result.get("schema") != self.source_schema:
            raise ProjectMigrationError("Project schema 5-to-6 received a non-schema-5 payload.")
        # Historical projects have no canonical instrumentation wiring
        # inventory. An empty inventory is explicit and lossless; migration
        # never infers cable tags or terminal paths from SLD geometry.
        result.setdefault(
            "instrumentation_wiring",
            {
                "schema": 1,
                "cables": [],
                "cores": [],
                "panel_wires": [],
                "signals": [],
                "signal_bindings": [],
            },
        )
        result["schema"] = self.target_schema
        return result


class _ProjectSchema6To7(ProjectMigration):
    source_schema = 6
    target_schema = 7

    def migrate(self, data: Mapping[str, Any]) -> Mapping[str, Any]:
        result = deepcopy(dict(data))
        if result.get("schema") != self.source_schema:
            raise ProjectMigrationError("Project schema 6-to-7 received a non-schema-6 payload.")
        wiring = result.get("instrumentation_wiring")
        if not isinstance(wiring, Mapping):
            raise ProjectMigrationError(
                "Project schema 6 requires an instrumentation_wiring object for 6-to-7 migration."
            )
        wiring_copy = deepcopy(dict(wiring))
        if wiring_copy.get("schema") != 1:
            raise ProjectMigrationError(
                "Project schema 6 requires instrumentation_wiring schema 1 for migration."
            )
        if "tag_policy" in wiring_copy:
            raise ProjectMigrationError(
                "Instrumentation wiring schema 1 cannot already contain tag_policy."
            )
        wiring_copy["tag_policy"] = []
        wiring_copy["schema"] = 2
        result["instrumentation_wiring"] = wiring_copy
        result["schema"] = self.target_schema
        return result


class _ProjectSchema7To8(ProjectMigration):
    source_schema = 7
    target_schema = 8

    def migrate(self, data: Mapping[str, Any]) -> Mapping[str, Any]:
        result = deepcopy(dict(data))
        if result.get("schema") != self.source_schema:
            raise ProjectMigrationError("Project schema 7-to-8 received a non-schema-7 payload.")
        # Historical projects have no explicit BTD/OTD/WTD service inventory.
        # Preserve that absence as an empty inventory; never infer service
        # identity from generic RTD/thermocouple records or SLD labels.
        result.setdefault(
            "temperature_instruments",
            {
                "schema": 1,
                "instruments": [],
                "interfaces": [],
                "alarm_trip_bindings": [],
            },
        )
        result["schema"] = self.target_schema
        return result


class _ProjectSchema8To9(ProjectMigration):
    source_schema = 8
    target_schema = 9

    def migrate(self, data: Mapping[str, Any]) -> Mapping[str, Any]:
        result = deepcopy(dict(data))
        if result.get("schema") != self.source_schema:
            raise ProjectMigrationError("Project schema 8-to-9 received a non-schema-8 payload.")
        wiring = result.get("instrumentation_wiring")
        if wiring is None:
            wiring_copy = {
                "schema": 4,
                "cables": [],
                "cores": [],
                "panel_wires": [],
                "signals": [],
                "signal_bindings": [],
                "tag_policy": [],
                "connection_hops": [],
            }
        else:
            if not isinstance(wiring, Mapping) or wiring.get("schema") not in {2, 3}:
                raise ProjectMigrationError(
                    "Project schema 8 requires instrumentation_wiring schema 2 or 3 for migration."
                )
            wiring_copy = deepcopy(dict(wiring))
            signals = wiring_copy.get("signals")
            if not isinstance(signals, list):
                raise ProjectMigrationError("Instrumentation wiring signals must be an array.")
            migrated_signals = []
            for index, raw_signal in enumerate(signals):
                if not isinstance(raw_signal, Mapping):
                    raise ProjectMigrationError(
                        f"Instrumentation wiring signal at index {index} is not an object."
                    )
                signal = deepcopy(dict(raw_signal))
                if "measurement_channel_id" in signal:
                    raise ProjectMigrationError(
                        "Legacy instrumentation signal cannot already contain measurement_channel_id."
                    )
                # Historical projects have no authoritative signal/channel FK.
                signal["measurement_channel_id"] = None
                migrated_signals.append(signal)
            wiring_copy["signals"] = migrated_signals
            wiring_copy["connection_hops"] = []
            wiring_copy["schema"] = 4
        result["instrumentation_wiring"] = wiring_copy
        result["schema"] = self.target_schema
        return result

class _ProjectSchema9To10(ProjectMigration):
    source_schema = 9
    target_schema = 10

    def migrate(self, data: Mapping[str, Any]) -> Mapping[str, Any]:
        result = deepcopy(dict(data))
        if result.get("schema") != self.source_schema:
            raise ProjectMigrationError("Project schema 9-to-10 received a non-schema-9 payload.")
        # Historical projects have no configuration-review lifecycle register.
        # Preserve that absence as an empty Application-owned register; never
        # infer review obligations from Core equipment values or SLD labels.
        result.setdefault("configuration_reviews", [])
        result["schema"] = self.target_schema
        return result


class _ProjectSchema10To11(ProjectMigration):
    source_schema = 10
    target_schema = 11

    def migrate(self, data: Mapping[str, Any]) -> Mapping[str, Any]:
        result = deepcopy(dict(data))
        if result.get("schema") != self.source_schema:
            raise ProjectMigrationError("Project schema 10-to-11 received a non-schema-10 payload.")
        # Acquisition conversion profiles are new durable configuration.
        # Existing projects receive an explicit empty inventory; no analog,
        # RTD or thermocouple coefficients are inferred from channel metadata.
        result.setdefault(
            "acquisition_profiles",
            {"schema": 1, "profiles": []},
        )
        result["schema"] = self.target_schema
        return result


class _ProjectSchema11To12(ProjectMigration):
    source_schema = 11
    target_schema = 12

    def migrate(self, data: Mapping[str, Any]) -> Mapping[str, Any]:
        result = deepcopy(dict(data))
        if result.get("schema") != self.source_schema:
            raise ProjectMigrationError("Project schema 11-to-12 received a non-schema-11 payload.")
        # Historical packages have no report snapshots; do not infer or fabricate any.
        result.setdefault("engineering_reports", [])
        result["schema"] = self.target_schema
        return result

class _ProjectSchema12To13(ProjectMigration):
    source_schema = 12
    target_schema = 13

    def migrate(self, data: Mapping[str, Any]) -> Mapping[str, Any]:
        result = deepcopy(dict(data))
        if result.get("schema") != self.source_schema:
            raise ProjectMigrationError("Project schema 12-to-13 received a non-schema-12 payload.")
        project = result.get("project")
        if not isinstance(project, Mapping):
            raise ProjectMigrationError("Project schema 12-to-13 requires canonical project metadata.")
        project_id = project.get("project_id")
        if not isinstance(project_id, str) or not project_id.strip():
            raise ProjectMigrationError("Project schema 12-to-13 requires a canonical project_id.")
        if "instrumentation" in result:
            raise ProjectMigrationError(
                "Project schema 12 cannot already contain the schema-13 physical instrumentation collection."
            )
        result["instrumentation"] = {
            "schema": 1,
            "project_id": project_id,
            "sources": [],
            "installations": [],
        }
        result["schema"] = self.target_schema
        return result


class _ProjectSchema13To14(ProjectMigration):
    source_schema = 13
    target_schema = 14

    def migrate(self, data: Mapping[str, Any]) -> Mapping[str, Any]:
        result = deepcopy(dict(data))
        if result.get("schema") != self.source_schema:
            raise ProjectMigrationError("Project schema 13-to-14 received a non-schema-13 payload.")
        metadata = result.get("project")
        if not isinstance(metadata, Mapping):
            raise ProjectMigrationError("Project schema 13-to-14 requires canonical project metadata.")
        project_id = metadata.get("project_id")
        if not isinstance(project_id, str) or not project_id.strip():
            raise ProjectMigrationError("Project schema 13-to-14 requires a canonical project_id.")
        if "tcc_configuration" in result:
            raise ProjectMigrationError(
                "Project schema 13 cannot already contain the schema-14 TCC configuration field."
            )
        result["tcc_configuration"] = {"project_id": project_id, "devices": []}
        result["schema"] = self.target_schema
        return result


class _ProjectSchema14To15(ProjectMigration):
    source_schema = 14
    target_schema = 15

    def migrate(self, data: Mapping[str, Any]) -> Mapping[str, Any]:
        result = deepcopy(dict(data))
        if result.get("schema") != self.source_schema:
            raise ProjectMigrationError("Project schema 14-to-15 received a non-schema-14 payload.")
        metadata = result.get("project")
        if not isinstance(metadata, Mapping):
            raise ProjectMigrationError("Project schema 14-to-15 requires canonical project metadata.")
        project_id = metadata.get("project_id")
        if not isinstance(project_id, str) or not project_id.strip():
            raise ProjectMigrationError("Project schema 14-to-15 requires a canonical project_id.")
        if "transformer_profiles" in result:
            raise ProjectMigrationError("Project schema 14 cannot already contain transformer_profiles.")
        result["transformer_profiles"] = {"schema": 1, "project_id": project_id, "records": [], "revision_history": []}
        result["schema"] = self.target_schema
        return result


class SLDMigrationError(ProjectMigrationError):
    """Raised when an historical SLD representation cannot be migrated."""


class SLDMigration(ABC):
    """One deterministic, side-effect-free SLD schema migration step."""

    source_schema: int
    target_schema: int

    @abstractmethod
    def migrate(
        self,
        data: Mapping[str, Any],
        *,
        project_id: str,
        document_index: int,
        existing_document_ids: set[str],
    ) -> Mapping[str, Any]:
        """Return a detached SLD representation in target_schema."""


class _SLDSchema1To2(SLDMigration):
    source_schema = 1
    target_schema = 2

    def migrate(
        self,
        data: Mapping[str, Any],
        *,
        project_id: str,
        document_index: int,
        existing_document_ids: set[str],
    ) -> Mapping[str, Any]:
        result = deepcopy(dict(data))
        if result.get("schema", 1) != self.source_schema:
            raise SLDMigrationError("SLD schema 1-to-2 received a non-schema-1 payload.")

        document_id = result.get("document_id")
        if not isinstance(document_id, str) or not document_id.strip():
            base = f"{project_id}:sld"
            document_id = base if base not in existing_document_ids else f"{base}:{document_index + 1}"
            while document_id in existing_document_ids:
                document_id = f"{base}:{len(existing_document_ids) + 1}"
        result["document_id"] = document_id
        result.setdefault("document_type", "sld")
        result.setdefault("project_id", project_id)
        result.setdefault("name", "Untitled SLD")
        result.setdefault("metadata", {})

        model = result.get("model", {})
        if not isinstance(model, Mapping):
            raise SLDMigrationError("SLD model must be an object.")
        model = deepcopy(dict(model))
        nodes = model.get("nodes", [])
        connections = model.get("connections", [])
        if not isinstance(nodes, list) or not isinstance(connections, list):
            raise SLDMigrationError("SLD nodes and connections must be arrays.")

        normalized_nodes: list[dict[str, Any]] = []
        for node_index, node in enumerate(nodes):
            if not isinstance(node, Mapping):
                raise SLDMigrationError("Every historical SLD node must be an object.")
            item = deepcopy(dict(node))
            missing_coordinates = [field for field in ("x", "y") if field not in item]
            if missing_coordinates:
                missing = ", ".join(missing_coordinates)
                raise SLDMigrationError(
                    f"Legacy SLD schema 1 node[{node_index}] is missing explicit "
                    f"coordinate field(s): {missing}. This schema has no declared "
                    "coordinate alias or transform; provide an authoritative "
                    "source-version fixture before adding a migration rule."
                )
            item.setdefault("presentation", None)
            item.setdefault("properties", {})
            normalized_nodes.append(item)

        normalized_connections: list[dict[str, Any]] = []
        for connection in connections:
            if not isinstance(connection, Mapping):
                raise SLDMigrationError("Every historical SLD connection must be an object.")
            item = deepcopy(dict(connection))
            item.setdefault("source_endpoint", None)
            item.setdefault("target_endpoint", None)
            item.setdefault("route", {
                "routing_mode": "orthogonal",
                "ownership": "auto",
                "points": [],
            })
            item.setdefault("properties", {})
            normalized_connections.append(item)

        model["nodes"] = normalized_nodes
        model["connections"] = normalized_connections
        result["model"] = model
        result["schema"] = self.target_schema
        return result


class _SLDSchema2To3(SLDMigration):
    source_schema = 2
    target_schema = 3

    def migrate(
        self,
        data: Mapping[str, Any],
        *,
        project_id: str,
        document_index: int,
        existing_document_ids: set[str],
    ) -> Mapping[str, Any]:
        del project_id, document_index, existing_document_ids
        result = deepcopy(dict(data))
        if result.get("schema") != self.source_schema:
            raise SLDMigrationError("SLD schema 2-to-3 received a non-schema-2 payload.")
        result.setdefault("annotation_blocks", [])
        result["schema"] = self.target_schema
        return result


class _SLDSchema3To4(SLDMigration):
    source_schema = 3
    target_schema = 4

    def migrate(self, data: Mapping[str, Any], *, project_id: str, document_index: int, existing_document_ids: set[str]) -> Mapping[str, Any]:
        del project_id, document_index, existing_document_ids
        result = deepcopy(dict(data))
        if result.get("schema") != self.source_schema:
            raise SLDMigrationError("SLD schema 3-to-4 received a non-schema-3 payload.")
        if "layers" in result:
            raise SLDMigrationError("SLD schema 3 payload cannot contain a layers registry.")
        result["layers"] = [{"layer_id": "default", "name": "Default", "visible": True, "locked": False, "opacity": 1.0, "order": 0}]
        model = result.get("model")
        if not isinstance(model, Mapping):
            raise SLDMigrationError("SLD model must be an object during schema 3-to-4 migration.")
        model_copy = deepcopy(dict(model))
        for collection_name in ("nodes", "connections"):
            collection = model_copy.get(collection_name)
            if not isinstance(collection, list):
                raise SLDMigrationError("SLD model " + collection_name + " must be an array during schema 3-to-4 migration.")
            for index, item in enumerate(collection):
                if not isinstance(item, Mapping):
                    raise SLDMigrationError("SLD " + collection_name + "[" + str(index) + "] must be an object during schema 3-to-4 migration.")
                if "layer_id" in item:
                    raise SLDMigrationError("SLD schema 3 " + collection_name + " cannot contain layer_id.")
                item_copy = deepcopy(dict(item))
                item_copy["layer_id"] = "default"
                collection[index] = item_copy
        result["model"] = model_copy
        annotations = result.get("annotation_blocks", [])
        if not isinstance(annotations, list):
            raise SLDMigrationError("SLD annotation_blocks must be an array during schema 3-to-4 migration.")
        migrated_annotations = []
        for index, block in enumerate(annotations):
            if not isinstance(block, Mapping):
                raise SLDMigrationError("SLD annotation_blocks[" + str(index) + "] must be an object during schema 3-to-4 migration.")
            if "layer_id" in block:
                raise SLDMigrationError("SLD schema 3 annotation blocks cannot contain layer_id.")
            block_copy = deepcopy(dict(block))
            block_copy["layer_id"] = "default"
            migrated_annotations.append(block_copy)
        result["annotation_blocks"] = migrated_annotations
        result["schema"] = self.target_schema
        return result


class _SLDSchema4To5(SLDMigration):
    """Conservatively convert v4 SLD records to the typed v5 contract."""
    source_schema = 4
    target_schema = 5

    @staticmethod
    def _endpoint_reference(
        endpoint: Any,
        node_id: str,
        expected_equipment_id: str | None,
    ) -> dict[str, Any] | None:
        if not isinstance(endpoint, Mapping):
            return None
        if endpoint.get("node_id") != node_id:
            return None
        if endpoint.get("kind") == "equipment":
            role = endpoint.get("terminal_role")
            equipment_id = endpoint.get("equipment_id")
            if (
                not isinstance(role, str) or not role.strip()
                or not isinstance(equipment_id, str) or not equipment_id.strip()
                or equipment_id != expected_equipment_id
            ):
                return None
            reference = {
                "kind": "core_terminal",
                "node_id": node_id,
                "equipment_id": equipment_id,
                "semantic_role": role,
            }
            for field in ("phase", "conductor", "terminal_block"):
                if endpoint.get(field) is not None:
                    reference[field] = endpoint[field]
            return reference
        if endpoint.get("kind") == "bus":
            required = ("bus_id", "attachment_id", "terminal_point_id")
            if any(not isinstance(endpoint.get(key), str) or not endpoint[key].strip() for key in required):
                return None
            return {"kind": "bus_attachment", "node_id": node_id, **{key: endpoint[key] for key in required}}
        return None

    def migrate(self, data: Mapping[str, Any], *, project_id: str, document_index: int, existing_document_ids: set[str]) -> dict[str, Any]:
        del document_index, existing_document_ids
        if not isinstance(data, Mapping) or data.get("schema") != 4:
            raise SLDMigrationError("SLD schema 4-to-5 received a non-schema-4 payload.")
        result = deepcopy(dict(data))
        if result.get("project_id") != project_id:
            raise SLDMigrationError("SLD schema 4-to-5 project_id does not match the owning project.")
        model = result.get("model")
        if not isinstance(model, Mapping):
            raise SLDMigrationError("SLD schema 4-to-5 requires a model object.")
        model = deepcopy(dict(model))
        nodes, connections = model.get("nodes"), model.get("connections")
        if not isinstance(nodes, list) or not isinstance(connections, list):
            raise SLDMigrationError("SLD schema 4-to-5 requires node and connection arrays.")
        migrated_nodes = []
        node_equipment_ids: dict[str, str | None] = {}
        for index, node in enumerate(nodes):
            if not isinstance(node, Mapping):
                raise SLDMigrationError(f"SLD schema 4 node[{index}] must be an object.")
            item = deepcopy(dict(node))
            equipment_id = item.pop("equipment_id", None)
            existing_binding = item.pop("core_binding", None)
            node_id = item.get("node_id")
            if existing_binding is not None:
                if not isinstance(existing_binding, Mapping):
                    raise SLDMigrationError(f"SLD schema 4 node[{index}] has an invalid Core binding.")
                binding_equipment_id = existing_binding.get("equipment_id")
                if equipment_id is not None and equipment_id != binding_equipment_id:
                    raise SLDMigrationError(f"SLD schema 4 node[{index}] equipment_id conflicts with Core binding.")
                if equipment_id is None:
                    equipment_id = binding_equipment_id
            if isinstance(node_id, str):
                node_equipment_ids[node_id] = equipment_id if isinstance(equipment_id, str) else None
            item["authoring"] = None
            item["core_binding"] = None
            if existing_binding is not None:
                if set(existing_binding) == {"kind", "qualification", "equipment_id", "incarnation_id", "binding_revision"}:
                    item["core_binding"] = dict(existing_binding)
                elif set(existing_binding) == {"kind", "equipment_id", "binding_revision"}:
                    item["core_binding"] = {
                        "kind": "equipment", "qualification": "legacy_unqualified",
                        "equipment_id": existing_binding["equipment_id"],
                        "incarnation_id": None, "binding_revision": None,
                    }
                else:
                    raise SLDMigrationError(f"SLD schema 4 node[{index}] has unsupported Core binding fields.")
            elif equipment_id is not None:
                if not isinstance(equipment_id, str) or not equipment_id.strip():
                    raise SLDMigrationError(f"SLD schema 4 node[{index}] has an invalid equipment_id.")
                item["core_binding"] = {
                    "kind": "equipment", "qualification": "legacy_unqualified",
                    "equipment_id": equipment_id, "incarnation_id": None, "binding_revision": None,
                }
            migrated_nodes.append(item)
        migrated_connections = []
        for index, connection in enumerate(connections):
            if not isinstance(connection, Mapping):
                raise SLDMigrationError(f"SLD schema 4 connection[{index}] must be an object.")
            item = deepcopy(dict(connection))
            source_id, target_id = item.get("source_node_id"), item.get("target_node_id")
            old_source = deepcopy(item.pop("source_endpoint", None))
            old_target = deepcopy(item.pop("target_endpoint", None))
            item["source_reference"] = (
                self._endpoint_reference(old_source, source_id, node_equipment_ids.get(source_id))
                if isinstance(source_id, str) else None
            )
            item["target_reference"] = (
                self._endpoint_reference(old_target, target_id, node_equipment_ids.get(target_id))
                if isinstance(target_id, str) else None
            )
            item["intent"] = {
                "kind": "legacy_v4_connection", "state": "incomplete",
                "provenance": {"migration": "sld_v4_to_v5", "legacy_source_endpoint": old_source, "legacy_target_endpoint": old_target},
                "validation": {"status": "unresolved", "reason": "Explicit engineering reconciliation is required before Core promotion."},
            }
            item["core_binding"] = None
            migrated_connections.append(item)
        model["nodes"], model["connections"] = migrated_nodes, migrated_connections
        result["model"], result["schema"] = model, 5
        validate_canonical_sld_v5(result)
        return result


def migrate_sld_v4_to_v5(data: Mapping[str, Any]) -> dict[str, Any]:
    """Migrate a detached v4 SLD payload using its owning project identity."""
    if not isinstance(data, Mapping):
        raise SLDMigrationError("SLD v4 payload must be a mapping.")
    project_id = data.get("project_id")
    if not isinstance(project_id, str) or not project_id.strip():
        raise SLDMigrationError("SLD v4-to-v5 migration requires a stable project_id.")
    return _SLDSchema4To5().migrate(
        data,
        project_id=project_id,
        document_index=0,
        existing_document_ids=set(),
    )


def validate_canonical_sld_v5(data: Mapping[str, Any], *, project_id: str | None = None) -> None:
    """Validate the v5 document envelope and typed node/connection structure."""
    if not isinstance(data, Mapping):
        raise SLDMigrationError("SLD v5 document must be an object.")
    document_fields = {"schema", "document_id", "project_id", "document_type", "name", "metadata", "model", "annotation_blocks", "layers"}
    if set(data) != document_fields:
        raise SLDMigrationError("SLD v5 document has missing or unknown envelope fields.")
    if isinstance(data.get("schema"), bool) or data.get("schema") != 5:
        raise SLDMigrationError("SLD v5 document schema must be integer 5.")
    for field in ("document_id", "project_id", "name"):
        _sld_string(data.get(field), field, "v5 document")
    if project_id is not None and data["project_id"] != project_id:
        raise SLDMigrationError("SLD v5 project_id does not match project metadata.")
    if data.get("document_type") != "sld" or not isinstance(data.get("metadata"), Mapping):
        raise SLDMigrationError("SLD v5 document type or metadata is invalid.")
    model = data.get("model")
    if not isinstance(model, Mapping) or set(model) != {"nodes", "connections"}:
        raise SLDMigrationError("SLD v5 model requires exactly nodes and connections.")
    if not isinstance(model["nodes"], list) or not isinstance(model["connections"], list):
        raise SLDMigrationError("SLD v5 node and connection collections must be arrays.")
    from core.application.sld_presentation_types import (
        SLDConnectionIntent,
        SLDCoreConnectionBinding,
        SLDCoreEquipmentBinding,
        SLDEndpointReference,
        SLDEquipmentAuthoring,
    )

    layers = data["layers"]
    if not isinstance(layers, list) or not layers:
        raise SLDMigrationError("SLD v5 layers must be a non-empty array.")
    layer_ids: set[str] = set()
    layer_orders: set[int] = set()
    for index, layer in enumerate(layers):
        context = f"v5 layer[{index}]"
        expected = {"layer_id", "name", "visible", "locked", "opacity", "order"}
        if not isinstance(layer, Mapping) or set(layer) != expected:
            raise SLDMigrationError(f"{context} has invalid fields.")
        _sld_string(layer["layer_id"], "layer_id", context)
        _sld_string(layer["name"], "name", context)
        if layer["layer_id"] in layer_ids:
            raise SLDMigrationError(f"Duplicate SLD layer_id {layer['layer_id']!r}.")
        layer_ids.add(layer["layer_id"])
        if not isinstance(layer["visible"], bool) or not isinstance(layer["locked"], bool):
            raise SLDMigrationError(f"{context} visibility and lock flags must be boolean.")
        _sld_number(layer["opacity"], "opacity", context)
        if not 0.0 <= float(layer["opacity"]) <= 1.0:
            raise SLDMigrationError(f"{context} opacity must be between 0 and 1.")
        order = layer["order"]
        if isinstance(order, bool) or not isinstance(order, int) or order < 0 or order in layer_orders:
            raise SLDMigrationError(f"{context} order must be a unique non-negative integer.")
        layer_orders.add(order)
    if "default" not in layer_ids or layer_orders != set(range(len(layers))):
        raise SLDMigrationError("SLD v5 layers must include default and contiguous unique order values.")

    node_ids: set[str] = set()
    for index, node in enumerate(model["nodes"]):
        context = f"v5 node[{index}]"
        fields = {"node_id", "x", "y", "presentation", "properties", "layer_id", "authoring", "core_binding"}
        if not isinstance(node, Mapping) or set(node) != fields:
            raise SLDMigrationError(f"{context} has invalid fields.")
        _sld_string(node["node_id"], "node_id", context)
        if node["node_id"] in node_ids:
            raise SLDMigrationError(f"Duplicate SLD node_id {node['node_id']!r}.")
        node_ids.add(node["node_id"])
        _sld_number(node["x"], "x", context); _sld_number(node["y"], "y", context)
        _sld_string(node["layer_id"], "layer_id", context)
        if node["layer_id"] not in layer_ids:
            raise SLDMigrationError(f"{context} references an unknown presentation layer.")
        if node["presentation"] is not None and not isinstance(node["presentation"], Mapping):
            raise SLDMigrationError(f"{context} presentation must be an object or null.")
        if not isinstance(node["properties"], Mapping):
            raise SLDMigrationError(f"{context} properties must be an object.")
        binding = node["core_binding"]
        if binding is not None:
            expected = {"kind", "qualification", "equipment_id", "incarnation_id", "binding_revision"}
            if not isinstance(binding, Mapping) or set(binding) != expected or binding.get("kind") != "equipment":
                raise SLDMigrationError(f"{context} Core binding has invalid fields.")
            _sld_string(binding["equipment_id"], "equipment_id", context)
            if binding["qualification"] == "legacy_unqualified":
                if binding["incarnation_id"] is not None or binding["binding_revision"] is not None:
                    raise SLDMigrationError(f"{context} legacy binding must remain unqualified.")
            elif binding["qualification"] == "qualified":
                import uuid
                try:
                    canonical_id = str(uuid.UUID(binding["incarnation_id"]))
                except (ValueError, TypeError, AttributeError) as exc:
                    raise SLDMigrationError(f"{context} incarnation_id must be a canonical UUID.") from exc
                if canonical_id != binding["incarnation_id"]:
                    raise SLDMigrationError(f"{context} incarnation_id must be canonical lowercase UUID.")
                revision = binding["binding_revision"]
                if isinstance(revision, bool) or not isinstance(revision, int) or revision <= 0:
                    raise SLDMigrationError(f"{context} binding_revision must be positive.")
            else:
                raise SLDMigrationError(f"{context} has unsupported binding qualification.")
        if node["authoring"] is not None:
            try:
                SLDEquipmentAuthoring.from_dict(node["authoring"])
            except (TypeError, ValueError, KeyError) as exc:
                raise SLDMigrationError(f"{context} authoring contract is invalid: {exc}") from exc
        if binding is not None:
            try:
                SLDCoreEquipmentBinding.from_dict(binding)
            except (TypeError, ValueError, KeyError) as exc:
                raise SLDMigrationError(f"{context} Core binding contract is invalid: {exc}") from exc
    connection_ids: set[str] = set()
    for index, connection in enumerate(model["connections"]):
        context = f"v5 connection[{index}]"
        fields = {"connection_id", "source_node_id", "target_node_id", "source_reference", "target_reference", "intent", "core_binding", "route", "properties", "layer_id"}
        if not isinstance(connection, Mapping) or set(connection) != fields:
            raise SLDMigrationError(f"{context} has invalid fields.")
        for field in ("connection_id", "source_node_id", "target_node_id", "layer_id"):
            _sld_string(connection[field], field, context)
        if not isinstance(connection["properties"], Mapping):
            raise SLDMigrationError(f"{context} properties must be an object.")
        if connection["layer_id"] not in layer_ids:
            raise SLDMigrationError(f"{context} references an unknown presentation layer.")
        if connection["source_node_id"] not in node_ids or connection["target_node_id"] not in node_ids:
            if str(connection["properties"].get("lifecycle_state", "BOUND")).upper() != "ORPHANED":
                raise SLDMigrationError(f"{context} references a missing node without an explicit ORPHANED lifecycle.")
        if connection["connection_id"] in connection_ids:
            raise SLDMigrationError(f"Duplicate SLD connection_id {connection['connection_id']!r}.")
        connection_ids.add(connection["connection_id"])
        intent = connection["intent"]
        if not isinstance(intent, Mapping) or intent.get("state") not in {"incomplete", "ready", "invalid", "bound"}:
            raise SLDMigrationError(f"{context} requires a valid explicit intent.")
        if not isinstance(intent.get("kind"), str) or not intent["kind"].strip():
            raise SLDMigrationError(f"{context} intent kind is required.")
        if not isinstance(intent.get("provenance"), Mapping) or not isinstance(intent.get("validation"), Mapping):
            raise SLDMigrationError(f"{context} intent provenance and validation must be objects.")
        if intent["state"] == "bound" and connection["core_binding"] is None:
            raise SLDMigrationError(f"{context} bound intent requires a Core binding.")
        if connection["core_binding"] is not None and intent["state"] != "bound":
            raise SLDMigrationError(f"{context} Core binding requires a bound intent.")
        try:
            SLDConnectionIntent.from_dict(intent)
            parsed_references = {}
            for reference_field in ("source_reference", "target_reference"):
                if connection[reference_field] is not None:
                    parsed_references[reference_field] = SLDEndpointReference.from_dict(connection[reference_field])
            parsed_binding = (
                None if connection["core_binding"] is None
                else SLDCoreConnectionBinding.from_dict(connection["core_binding"])
            )
        except (TypeError, ValueError, KeyError) as exc:
            raise SLDMigrationError(f"{context} typed connection contract is invalid: {exc}") from exc
        if parsed_binding is not None:
            if set(parsed_references) != {"source_reference", "target_reference"}:
                raise SLDMigrationError(f"{context} Core-bound connection requires both typed endpoint references.")
            if parsed_references["source_reference"] != parsed_binding.source_endpoint:
                raise SLDMigrationError(f"{context} source reference conflicts with its Core binding.")
            if parsed_references["target_reference"] != parsed_binding.target_endpoint:
                raise SLDMigrationError(f"{context} target reference conflicts with its Core binding.")
        for reference_field, node_field in (("source_reference", "source_node_id"), ("target_reference", "target_node_id")):
            reference = connection[reference_field]
            if reference is not None:
                if not isinstance(reference, Mapping) or reference.get("node_id") != connection[node_field]:
                    raise SLDMigrationError(f"{context} {reference_field} does not match its connection endpoint node.")
        route = connection["route"]
        if not isinstance(route, Mapping) or set(route) != {"routing_mode", "ownership", "points"}:
            raise SLDMigrationError(f"{context} route is invalid.")
        if route.get("routing_mode") not in SLD_ROUTING_MODES or route.get("ownership") not in SLD_ROUTE_OWNERSHIP:
            raise SLDMigrationError(f"{context} route mode or ownership is invalid.")
        if not isinstance(route.get("points"), list):
            raise SLDMigrationError(f"{context} route points must be an array.")
        for point in route["points"]:
            if not isinstance(point, (list, tuple)) or len(point) != 2:
                raise SLDMigrationError(f"{context} route points must be coordinate pairs.")
            _sld_number(point[0], "route x", context)
            _sld_number(point[1], "route y", context)
        if not isinstance(connection["properties"], Mapping):
            raise SLDMigrationError(f"{context} properties must be an object.")
    annotations = data["annotation_blocks"]
    if not isinstance(annotations, list):
        raise SLDMigrationError("SLD v5 annotation_blocks must be an array.")
    annotation_ids: set[str] = set()
    for index, block in enumerate(annotations):
        context = f"v5 annotation_block[{index}]"
        if not isinstance(block, Mapping) or set(block) != SLD_ANNOTATION_BLOCK_FIELDS:
            raise SLDMigrationError(f"{context} has invalid fields.")
        for field in ("block_id", "node_id", "layer_id"):
            _sld_string(block[field], field, context)
        if block["block_id"] in annotation_ids:
            raise SLDMigrationError(f"Duplicate SLD annotation block id {block['block_id']!r}.")
        annotation_ids.add(block["block_id"])
        if block["node_id"] not in node_ids or block["layer_id"] not in layer_ids:
            raise SLDMigrationError(f"{context} references an unknown node or layer.")
        if not isinstance(block["visible"], bool):
            raise SLDMigrationError(f"{context} visible must be boolean.")
        if not isinstance(block["fields"], list) or not block["fields"] or any(not isinstance(value, str) or not value.strip() for value in block["fields"]):
            raise SLDMigrationError(f"{context} fields must be a non-empty string array.")
        if len(set(block["fields"])) != len(block["fields"]):
            raise SLDMigrationError(f"{context} fields must be unique.")
        _sld_number(block["offset_x"], "offset_x", context)
        _sld_number(block["offset_y"], "offset_y", context)
        if block["quadrant"] not in {"top_right", "top_left", "bottom_right", "bottom_left", "custom"}:
            raise SLDMigrationError(f"{context} quadrant is invalid.")


SLD_DOCUMENT_FIELDS = frozenset({"schema", "document_id", "project_id", "document_type", "name", "metadata", "model", "annotation_blocks", "layers"})
SLD_MODEL_FIELDS = frozenset({"nodes", "connections"})
SLD_LAYER_FIELDS = frozenset({"layer_id", "name", "visible", "locked", "opacity", "order"})
SLD_NODE_FIELDS = frozenset({"node_id", "equipment_id", "x", "y", "presentation", "properties", "layer_id", "core_binding"})
SLD_CONNECTION_FIELDS = frozenset({"connection_id", "source_node_id", "target_node_id", "source_endpoint", "target_endpoint", "route", "properties", "layer_id"})
SLD_ENDPOINT_FIELDS = frozenset({"kind", "node_id", "equipment_id", "terminal_role", "bus_id", "attachment_id", "terminal_point_id"})
SLD_ROUTE_FIELDS = frozenset({"routing_mode", "ownership", "points"})
SLD_SYMBOL_FIELDS = frozenset({"symbol_id", "definition_id", "symbol_family_id", "standard_id", "variant_id", "standard_reference_id", "representation_id", "scale", "rotation", "visible", "properties"})
SLD_ENDPOINT_KINDS = frozenset({"equipment", "bus"})
SLD_ROUTING_MODES = frozenset({"direct", "orthogonal", "manual"})
SLD_ROUTE_OWNERSHIP = frozenset({"auto", "engineer"})
SLD_ANNOTATION_BLOCK_FIELDS = frozenset({"block_id", "node_id", "visible", "fields", "offset_x", "offset_y", "quadrant", "layer_id"})


def _sld_unknown(value: Mapping[str, Any], allowed: frozenset[str], context: str) -> None:
    unknown = sorted(set(value) - allowed)
    if unknown:
        raise SLDMigrationError(
            "Unknown canonical SLD fields in " + context + ": " + ", ".join(unknown)
        )


def _sld_string(value: Any, field: str, context: str, *, nullable: bool = False) -> None:
    if nullable and value is None:
        return
    if not isinstance(value, str) or not value.strip():
        raise SLDMigrationError("Invalid SLD " + field + " in " + context + ": expected non-empty string.")


def _sld_number(value: Any, field: str, context: str) -> None:
    import math
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise SLDMigrationError("Invalid SLD " + field + " in " + context + ": expected finite number.")


def validate_canonical_sld(data: Mapping[str, Any], *, project_id: str | None = None) -> None:
    """Validate active v5 and explicitly supported legacy v4 SLD representations."""
    if not isinstance(data, Mapping):
        raise SLDMigrationError("SLD document must be an object.")
    if data.get("schema") == 5:
        validate_canonical_sld_v5(data, project_id=project_id)
        return
    _sld_unknown(data, SLD_DOCUMENT_FIELDS, "document")
    if data.get("schema") != 4:
        raise SLDMigrationError("SLD document must use legacy schema 4 or active schema 5.")
    _sld_string(data.get("document_id"), "document_id", "document")
    _sld_string(data.get("project_id"), "project_id", "document")
    if project_id is not None and data.get("project_id") != project_id:
        raise SLDMigrationError("SLD document project_id does not match project metadata.")
    if data.get("document_type") != "sld":
        raise SLDMigrationError("SLD document_type must be 'sld'.")
    _sld_string(data.get("name"), "name", "document")
    if not isinstance(data.get("metadata"), Mapping):
        raise SLDMigrationError("SLD document metadata must be an object.")
    layers = data.get("layers")
    if not isinstance(layers, list) or not layers:
        raise SLDMigrationError("SLD layers must be a non-empty array.")
    layer_ids: set[str] = set()
    layer_orders: set[int] = set()
    for index, layer in enumerate(layers):
        context = "layer[" + str(index) + "]"
        if not isinstance(layer, Mapping):
            raise SLDMigrationError("SLD " + context + " must be an object.")
        _sld_unknown(layer, SLD_LAYER_FIELDS, context)
        for field in ("layer_id", "name", "visible", "locked", "opacity", "order"):
            if field not in layer:
                raise SLDMigrationError("Missing SLD layer field " + field + " in " + context + ".")
        _sld_string(layer["layer_id"], "layer_id", context)
        _sld_string(layer["name"], "name", context)
        if layer["layer_id"] in layer_ids:
            raise SLDMigrationError("Duplicate SLD layer_id " + repr(layer["layer_id"]) + ".")
        layer_ids.add(layer["layer_id"])
        if not isinstance(layer["visible"], bool) or not isinstance(layer["locked"], bool):
            raise SLDMigrationError("SLD layer visible and locked fields must be boolean in " + context + ".")
        _sld_number(layer["opacity"], "opacity", context)
        if not 0.0 <= float(layer["opacity"]) <= 1.0:
            raise SLDMigrationError("SLD layer opacity must be between 0 and 1 in " + context + ".")
        order = layer["order"]
        if isinstance(order, bool) or not isinstance(order, int) or order < 0:
            raise SLDMigrationError("SLD layer order must be a non-negative integer in " + context + ".")
        if order in layer_orders:
            raise SLDMigrationError("Duplicate SLD layer order " + str(order) + ".")
        layer_orders.add(order)
    if "default" not in layer_ids:
        raise SLDMigrationError("SLD document must contain the default layer.")
    if layer_orders != set(range(len(layers))):
        raise SLDMigrationError("SLD layer order values must be contiguous from zero.")

    model = data.get("model")
    if not isinstance(model, Mapping):
        raise SLDMigrationError("SLD model must be an object.")
    _sld_unknown(model, SLD_MODEL_FIELDS, "model")
    nodes, connections = model.get("nodes"), model.get("connections")
    if not isinstance(nodes, list) or not isinstance(connections, list):
        raise SLDMigrationError("SLD model nodes and connections must be arrays.")
    node_ids = set()
    for index, node in enumerate(nodes):
        context = "node[" + str(index) + "]"
        if not isinstance(node, Mapping):
            raise SLDMigrationError("SLD " + context + " must be an object.")
        _sld_unknown(node, SLD_NODE_FIELDS, context)
        for field in ("node_id", "x", "y", "presentation", "properties", "equipment_id", "layer_id"):
            if field not in node:
                raise SLDMigrationError("Missing canonical SLD node field " + field + " in " + context + ".")
        _sld_string(node["node_id"], "node_id", context)
        _sld_string(node["layer_id"], "layer_id", context)
        if node["layer_id"] not in layer_ids:
            raise SLDMigrationError("SLD " + context + " references an unknown presentation layer.")
        if node["node_id"] in node_ids:
            raise SLDMigrationError("Duplicate SLD node_id " + repr(node["node_id"]) + ".")
        node_ids.add(node["node_id"])
        _sld_string(node["equipment_id"], "equipment_id", context, nullable=True)
        binding = node.get("core_binding")
        if binding is not None:
            legacy_fields = {"kind", "equipment_id", "binding_revision"}
            qualified_fields = {"kind", "qualification", "equipment_id", "incarnation_id", "binding_revision"}
            if not isinstance(binding, Mapping) or set(binding) not in (legacy_fields, qualified_fields):
                raise SLDMigrationError("SLD " + context + " Core binding has invalid fields.")
            if binding.get("kind") != "equipment":
                raise SLDMigrationError("SLD " + context + " Core binding kind must be 'equipment'.")
            _sld_string(binding.get("equipment_id"), "core_binding.equipment_id", context)
            if node["equipment_id"] is not None and node["equipment_id"] != binding["equipment_id"]:
                raise SLDMigrationError("SLD " + context + " equipment_id conflicts with Core binding.")
            if set(binding) == legacy_fields:
                revision = binding["binding_revision"]
                if isinstance(revision, bool) or not isinstance(revision, int) or revision < 0:
                    raise SLDMigrationError("SLD " + context + " legacy binding revision must be non-negative.")
            elif binding["qualification"] == "qualified":
                try:
                    canonical = str(UUID(binding["incarnation_id"]))
                except (TypeError, ValueError, AttributeError) as exc:
                    raise SLDMigrationError("SLD " + context + " binding incarnation_id must be a UUID.") from exc
                if canonical != binding["incarnation_id"]:
                    raise SLDMigrationError("SLD " + context + " binding incarnation_id must be canonical.")
                revision = binding["binding_revision"]
                if isinstance(revision, bool) or not isinstance(revision, int) or revision <= 0:
                    raise SLDMigrationError("SLD " + context + " qualified binding revision must be positive.")
            elif binding["qualification"] == "legacy_unqualified":
                if binding["incarnation_id"] is not None or binding["binding_revision"] is not None:
                    raise SLDMigrationError("SLD " + context + " legacy-unqualified binding must have null incarnation and revision.")
            else:
                raise SLDMigrationError("SLD " + context + " has unsupported Core binding qualification.")
        _sld_number(node["x"], "x", context); _sld_number(node["y"], "y", context)
        if node["presentation"] is not None:
            presentation = node["presentation"]
            if not isinstance(presentation, Mapping):
                raise SLDMigrationError("SLD " + context + " presentation must be an object or null.")
            _sld_unknown(presentation, SLD_SYMBOL_FIELDS, "symbol presentation " + context)
            for field in ("symbol_id", "definition_id", "representation_id", "scale", "rotation", "visible", "properties"):
                if field not in presentation:
                    raise SLDMigrationError("Missing symbol presentation field " + field + " in " + context + ".")
            _sld_string(presentation["symbol_id"], "symbol_id", context)
            _sld_string(presentation["definition_id"], "definition_id", context)
            # Variant identity fields are additive and optional for legacy
            # schema-3 payloads. SymbolBase supplies stable legacy defaults.
            for field in ("symbol_family_id", "standard_id", "variant_id", "standard_reference_id"):
                if field in presentation:
                    _sld_string(presentation[field], field, context, nullable=True)
            _sld_string(presentation["representation_id"], "representation_id", context)
            _sld_number(presentation["scale"], "scale", context)
            if float(presentation["scale"]) <= 0:
                raise SLDMigrationError("Symbol scale must be greater than zero in " + context + ".")
            _sld_number(presentation["rotation"], "rotation", context)
            if not isinstance(presentation["visible"], bool):
                raise SLDMigrationError("Symbol visible must be boolean in " + context + ".")
            if not isinstance(presentation["properties"], Mapping):
                raise SLDMigrationError("Symbol properties must be an object in " + context + ".")
        if not isinstance(node["properties"], Mapping):
            raise SLDMigrationError("SLD node properties must be an object in " + context + ".")
    annotation_blocks = data.get("annotation_blocks")
    if not isinstance(annotation_blocks, list):
        raise SLDMigrationError("SLD annotation_blocks must be an array.")
    block_ids = set()
    for index, block in enumerate(annotation_blocks):
        context = "annotation_block[" + str(index) + "]"
        if not isinstance(block, Mapping):
            raise SLDMigrationError("SLD " + context + " must be an object.")
        _sld_unknown(block, SLD_ANNOTATION_BLOCK_FIELDS, context)
        for field in ("block_id", "node_id", "visible", "fields", "offset_x", "offset_y", "layer_id"):
            if field not in block:
                raise SLDMigrationError("Missing annotation block field " + field + " in " + context + ".")
        _sld_string(block["block_id"], "block_id", context)
        if block["block_id"] in block_ids:
            raise SLDMigrationError("Duplicate SLD annotation block ID " + repr(block["block_id"]) + ".")
        block_ids.add(block["block_id"])
        _sld_string(block["node_id"], "node_id", context)
        _sld_string(block["layer_id"], "layer_id", context)
        if block["layer_id"] not in layer_ids:
            raise SLDMigrationError("SLD " + context + " references an unknown presentation layer.")
        if block["node_id"] not in node_ids:
            raise SLDMigrationError("SLD " + context + " references a missing node.")
        if not isinstance(block["visible"], bool):
            raise SLDMigrationError("SLD " + context + " visible must be boolean.")
        fields = block["fields"]
        if not isinstance(fields, list) or not fields:
            raise SLDMigrationError("SLD " + context + " fields must be a non-empty array.")
        seen_fields = set()
        for field in fields:
            _sld_string(field, "field", context)
            if field not in {"identity", "type"} and not (
                field.startswith("label:") and field[6:].strip()
                or field.startswith("attribute:") and field[10:].strip()
                or field.startswith("parameter:") and field[10:].strip()
            ):
                raise SLDMigrationError("Unsupported annotation field " + repr(field) + " in " + context + ".")
            if field in seen_fields:
                raise SLDMigrationError("Duplicate annotation field " + repr(field) + " in " + context + ".")
            seen_fields.add(field)
        _sld_number(block["offset_x"], "offset_x", context)
        _sld_number(block["offset_y"], "offset_y", context)
        if "quadrant" in block:
            _sld_string(block["quadrant"], "quadrant", context)
            if block["quadrant"] not in {"top_right", "top_left", "bottom_right", "bottom_left", "custom"}:
                raise SLDMigrationError("Unsupported annotation quadrant " + repr(block["quadrant"]) + " in " + context + ".")
    connection_ids = set()
    for index, connection in enumerate(connections):
        context = "connection[" + str(index) + "]"
        if not isinstance(connection, Mapping):
            raise SLDMigrationError("SLD " + context + " must be an object.")
        _sld_unknown(connection, SLD_CONNECTION_FIELDS, context)
        for field in ("connection_id", "source_node_id", "target_node_id", "source_endpoint", "target_endpoint", "route", "properties", "layer_id"):
            if field not in connection:
                raise SLDMigrationError("Missing canonical SLD connection field " + field + " in " + context + ".")
        _sld_string(connection["connection_id"], "connection_id", context)
        _sld_string(connection["layer_id"], "layer_id", context)
        if connection["layer_id"] not in layer_ids:
            raise SLDMigrationError("SLD " + context + " references an unknown presentation layer.")
        if connection["connection_id"] in connection_ids:
            raise SLDMigrationError("Duplicate SLD connection_id " + repr(connection["connection_id"]) + ".")
        connection_ids.add(connection["connection_id"])
        source, target = connection["source_node_id"], connection["target_node_id"]
        _sld_string(source, "source_node_id", context); _sld_string(target, "target_node_id", context)
        if not isinstance(connection["properties"], Mapping):
            raise SLDMigrationError("SLD connection properties must be an object in " + context + ".")
        orphaned_detached = (
            str(connection["properties"].get("lifecycle_state", "BOUND")).strip().upper() == "ORPHANED"
            and connection["source_endpoint"] is None
            and connection["target_endpoint"] is None
        )
        if (source not in node_ids or target not in node_ids) and not orphaned_detached:
            raise SLDMigrationError("SLD " + context + " references a missing node.")
        for side, expected_node in (("source_endpoint", source), ("target_endpoint", target)):
            endpoint = connection[side]
            if endpoint is None:
                continue
            if not isinstance(endpoint, Mapping):
                raise SLDMigrationError("SLD " + context + " " + side + " must be an object or null.")
            _sld_unknown(endpoint, SLD_ENDPOINT_FIELDS, context + " " + side)
            for field in ("kind", "node_id", "equipment_id", "terminal_role", "bus_id", "attachment_id"):
                if field not in endpoint:
                    raise SLDMigrationError("Missing endpoint field " + field + " in " + context + ".")
            if endpoint["kind"] not in SLD_ENDPOINT_KINDS:
                raise SLDMigrationError("Invalid endpoint kind in " + context + ".")
            _sld_string(endpoint["node_id"], "endpoint.node_id", context)
            if endpoint["node_id"] != expected_node:
                raise SLDMigrationError("Endpoint node_id does not match connection node in " + context + ".")
            if endpoint["kind"] == "equipment":
                _sld_string(endpoint["equipment_id"], "endpoint.equipment_id", context)
                _sld_string(endpoint["terminal_role"], "endpoint.terminal_role", context)
                if "terminal_point_id" in endpoint:
                    _sld_string(endpoint["terminal_point_id"], "endpoint.terminal_point_id", context, nullable=True)
                if endpoint["bus_id"] is not None or endpoint["attachment_id"] is not None:
                    raise SLDMigrationError("Equipment endpoint contains bus identity in " + context + ".")
            else:
                _sld_string(endpoint["bus_id"], "endpoint.bus_id", context)
                _sld_string(endpoint["attachment_id"], "endpoint.attachment_id", context)
                if endpoint["equipment_id"] is not None or endpoint["terminal_role"] is not None or endpoint.get("terminal_point_id") is not None:
                    raise SLDMigrationError("Bus endpoint contains equipment identity in " + context + ".")
        route = connection["route"]
        if not isinstance(route, Mapping):
            raise SLDMigrationError("SLD route must be an object in " + context + ".")
        _sld_unknown(route, SLD_ROUTE_FIELDS, context + " route")
        if route.get("routing_mode") not in SLD_ROUTING_MODES:
            raise SLDMigrationError("Invalid routing_mode in " + context + ".")
        if route.get("ownership") not in SLD_ROUTE_OWNERSHIP:
            raise SLDMigrationError("Invalid route ownership in " + context + ".")
        points = route.get("points")
        if not isinstance(points, list):
            raise SLDMigrationError("SLD route points must be an array in " + context + ".")
        for point_index, point in enumerate(points):
            if not isinstance(point, (list, tuple)) or len(point) != 2:
                raise SLDMigrationError("Malformed route point " + str(point_index) + " in " + context + ".")
            _sld_number(point[0], "route point x", context)
            _sld_number(point[1], "route point y", context)


class PresentationCollectionMigrationError(ProjectMigrationError):
    """Raised when the persisted presentation collection cannot be migrated."""


class ProjectPersistenceMigration:
    """Canonical migration pipeline for project/package persistence.

    Ordering is fixed: project schema, presentation collection, individual SLD.
    """

    _project_steps: dict[int, ProjectMigration] = {
        1: _ProjectSchema1To2(),
        2: _ProjectSchema2To3(),
        3: _ProjectSchema3To4(),
        4: _ProjectSchema4To5(),
        5: _ProjectSchema5To6(),
        6: _ProjectSchema6To7(),
        7: _ProjectSchema7To8(),
        8: _ProjectSchema8To9(),
        9: _ProjectSchema9To10(),
        10: _ProjectSchema10To11(),
        11: _ProjectSchema11To12(),
        12: _ProjectSchema12To13(),
        13: _ProjectSchema13To14(),
        14: _ProjectSchema14To15(),
    }
    _sld_steps: dict[int, SLDMigration] = {
        1: _SLDSchema1To2(), 2: _SLDSchema2To3(), 3: _SLDSchema3To4(), 4: _SLDSchema4To5()
    }

    def migrate_project(self, data: Mapping[str, Any]) -> dict[str, Any]:
        if not isinstance(data, Mapping):
            raise TypeError("Raw project payload must be a mapping.")

        current = deepcopy(dict(data))
        schema = current.get("schema", 1)
        if isinstance(schema, bool) or not isinstance(schema, int):
            raise UnsupportedProjectSchemaError(f"Project schema must be an integer, got {schema!r}.")
        if schema > PROJECT_SCHEMA_VERSION:
            raise UnsupportedProjectSchemaError(
                f"Unsupported future project schema {schema}; supported schema is {PROJECT_SCHEMA_VERSION}."
            )
        if schema < 1:
            raise UnsupportedProjectSchemaError(f"Unsupported project schema {schema}.")

        while schema < PROJECT_SCHEMA_VERSION:
            migration = self._project_steps.get(schema)
            if migration is None or migration.target_schema != schema + 1:
                raise UnsupportedProjectSchemaError(
                    f"No migration path from project schema {schema} to {PROJECT_SCHEMA_VERSION}."
                )
            current = deepcopy(dict(migration.migrate(current)))
            schema = migration.target_schema

        # Normalize required canonical containers even when an older file
        # already advertises the current project schema.
        current.setdefault("dynamic_models", [])
        current.setdefault("measurement", {"channels": []})
        current.setdefault("study_cases", [])
        current.setdefault("ct_transient_models", [])
        current.setdefault("engineering_reports", [])
        metadata = current.get("project")
        if not isinstance(metadata, Mapping):
            raise ProjectMigrationError("Canonical project metadata is required for TCC configuration migration.")
        project_id = metadata.get("project_id")
        if not isinstance(project_id, str) or not project_id.strip():
            raise ProjectMigrationError("Canonical project metadata requires a project_id for TCC configuration migration.")
        current.setdefault("tcc_configuration", {"project_id": project_id, "devices": []})
        current = self._migrate_presentation_collection(current)
        current = self._migrate_network_connectivity(current)
        self._reject_legacy_project_aliases(current)
        return current

    @staticmethod
    def _migrate_network_connectivity(project: dict[str, Any]) -> dict[str, Any]:
        """Normalize legacy Core connectivity schemas to the current canonical schema."""
        network = project.get("network")
        if not isinstance(network, Mapping):
            raise ProjectMigrationError("Project network payload must be an object.")
        connectivity = network.get("connectivity")
        if connectivity is None:
            connectivity = {"schema": 1, "simple_wires": []}
        if not isinstance(connectivity, Mapping):
            raise ProjectMigrationError("Project connectivity payload must be an object.")
        schema = connectivity.get("schema", 1)
        if isinstance(schema, bool) or not isinstance(schema, int):
            raise ProjectMigrationError(f"Connectivity schema must be an integer, got {schema!r}.")
        if schema > CONNECTIVITY_SERIALIZATION_VERSION:
            raise ProjectMigrationError(
                f"Unsupported future connectivity schema {schema}; supported schema is {CONNECTIVITY_SERIALIZATION_VERSION}."
            )
        if schema < 1:
            raise ProjectMigrationError(f"Unsupported connectivity schema {schema}.")
        if schema == 1:
            if "junctions" in connectivity:
                raise ProjectMigrationError("Connectivity schema 1 cannot contain junctions.")
            wires = connectivity.get("simple_wires", [])
            if not isinstance(wires, list):
                raise ProjectMigrationError("Legacy connectivity.simple_wires must be an array.")
            migrated = deepcopy(dict(connectivity))
            migrated["schema"] = CONNECTIVITY_SERIALIZATION_VERSION
            migrated["junctions"] = []
            migrated["phase_domain_nodes"] = []
            migrated["phase_domain_connections"] = []
            network_copy = deepcopy(dict(network))
            network_copy["connectivity"] = migrated
            project["network"] = network_copy
            return project
        if schema == 2:
            migrated = deepcopy(dict(connectivity))
            migrated["schema"] = CONNECTIVITY_SERIALIZATION_VERSION
            migrated["phase_domain_nodes"] = []
            migrated["phase_domain_connections"] = []
            network_copy = deepcopy(dict(network))
            network_copy["connectivity"] = migrated
            project["network"] = network_copy
            return project
        if schema == 3:
            migrated = deepcopy(dict(connectivity))
            if not isinstance(migrated.get("junctions", []), list):
                raise ProjectMigrationError("Connectivity schema 3 junctions must be an array.")
            if not isinstance(migrated.get("simple_wires", []), list):
                raise ProjectMigrationError("Connectivity schema 3 simple_wires must be an array.")
            if not isinstance(migrated.get("phase_domain_nodes"), list) or not isinstance(migrated.get("phase_domain_connections"), list):
                raise ProjectMigrationError("Connectivity schema 3 phase-domain graph collections must be arrays.")
            migrated["schema"] = CONNECTIVITY_SERIALIZATION_VERSION
            network_copy = deepcopy(dict(network))
            network_copy["connectivity"] = migrated
            project["network"] = network_copy
            return project
        if schema == CONNECTIVITY_SERIALIZATION_VERSION:
            if not isinstance(connectivity.get("junctions", []), list):
                raise ProjectMigrationError("Canonical connectivity.junctions must be an array.")
            if not isinstance(connectivity.get("simple_wires", []), list):
                raise ProjectMigrationError("Canonical connectivity.simple_wires must be an array.")
            if not isinstance(connectivity.get("phase_domain_nodes"), list) or not isinstance(connectivity.get("phase_domain_connections"), list):
                raise ProjectMigrationError("Canonical phase-domain conductor graph collections must be arrays.")
            return project
        raise ProjectMigrationError(f"Unsupported connectivity schema {schema!r}.")

    def _migrate_presentation_collection(self, project: dict[str, Any]) -> dict[str, Any]:
        project_data = project.get("project")
        if not isinstance(project_data, Mapping):
            raise ProjectMigrationError("Project metadata must be an object.")
        project_id = project_data.get("project_id")
        if not isinstance(project_id, str) or not project_id.strip():
            raise ProjectMigrationError("Project migration requires a stable project_id.")

        raw = project.get("presentations")
        legacy_sld = project.get("sld")
        legacy_presentation = project.get("presentation")
        if legacy_sld is not None or legacy_presentation is not None:
            if legacy_sld is not None and legacy_presentation is not None:
                raise PresentationCollectionMigrationError(
                    "Legacy project contains both sld and presentation aliases; migration is ambiguous."
                )
            if raw is not None:
                raise PresentationCollectionMigrationError(
                    "Project contains both canonical presentations and a legacy single-SLD alias."
                )
            raw_legacy = legacy_sld if legacy_sld is not None else legacy_presentation
            if not isinstance(raw_legacy, Mapping):
                raise PresentationCollectionMigrationError("Legacy single-SLD payload must be an object.")
            raw = {
                "schema": PRESENTATION_SCHEMA_VERSION,
                "documents": [deepcopy(dict(raw_legacy))],
                "active_document_id": raw_legacy.get("document_id"),
            }
            project.pop("sld", None)
            project.pop("presentation", None)

        if raw is None:
            project["presentations"] = {
                "schema": PRESENTATION_SCHEMA_VERSION,
                "documents": [],
                "active_document_id": None,
            }
            return project
        if not isinstance(raw, Mapping):
            raise PresentationCollectionMigrationError("Presentations payload must be an object.")

        collection_schema = raw.get("schema")
        if collection_schema != PRESENTATION_SCHEMA_VERSION:
            raise PresentationCollectionMigrationError(
                f"Unsupported presentation collection schema {collection_schema!r}; "
                f"supported schema is {PRESENTATION_SCHEMA_VERSION}."
            )
        raw_documents = raw.get("documents", [])
        if not isinstance(raw_documents, list):
            raise PresentationCollectionMigrationError("Presentation documents must be an array.")

        documents: list[dict[str, Any]] = []
        seen: set[str] = set()
        for index, raw_document in enumerate(raw_documents):
            if not isinstance(raw_document, Mapping):
                raise PresentationCollectionMigrationError("Every presentation document must be an object.")
            migrated = self._migrate_sld(
                raw_document,
                project_id=project_id,
                document_index=index,
                existing_document_ids=seen,
            )
            document_id = migrated.get("document_id")
            if not isinstance(document_id, str) or not document_id.strip():
                raise PresentationCollectionMigrationError("Migrated SLD document has no stable document_id.")
            if document_id in seen:
                raise PresentationCollectionMigrationError(f"Duplicate persisted document_id: {document_id}.")
            seen.add(document_id)
            documents.append(migrated)

        active_id = raw.get("active_document_id")
        if active_id is not None and not isinstance(active_id, str):
            raise PresentationCollectionMigrationError("active_document_id must be a string or null.")
        if active_id is not None and active_id not in seen:
            raise PresentationCollectionMigrationError(
                f"active_document_id {active_id!r} does not reference a persisted SLD document."
            )

        project["presentations"] = {
            "schema": PRESENTATION_SCHEMA_VERSION,
            "documents": documents,
            "active_document_id": active_id,
        }
        return project

    def _migrate_sld(
        self,
        data: Mapping[str, Any],
        *,
        project_id: str,
        document_index: int,
        existing_document_ids: set[str],
    ) -> dict[str, Any]:
        current = deepcopy(dict(data))
        schema = current.get("schema", 1)
        if isinstance(schema, bool) or not isinstance(schema, int):
            raise SLDMigrationError(f"SLD schema must be an integer, got {schema!r}.")
        if schema > SLD_SCHEMA_VERSION:
            raise SLDMigrationError(
                f"Unsupported future SLD schema {schema}; supported schema is {SLD_SCHEMA_VERSION}."
            )
        if schema < 1:
            raise SLDMigrationError(f"Unsupported SLD schema {schema}.")

        while schema < SLD_SCHEMA_VERSION:
            migration = self._sld_steps.get(schema)
            if migration is None or migration.target_schema != schema + 1:
                raise SLDMigrationError(
                    f"No SLD migration path from schema {schema} to {SLD_SCHEMA_VERSION}."
                )
            current = deepcopy(dict(migration.migrate(
                current,
                project_id=project_id,
                document_index=document_index,
                existing_document_ids=existing_document_ids,
            )))
            schema = migration.target_schema
        validate_canonical_sld(current, project_id=project_id)
        return current

    @staticmethod
    def _reject_legacy_project_aliases(project: Mapping[str, Any]) -> None:
        if "sld" in project:
            raise ProjectMigrationError("Legacy sld field survived project migration.")
        if "presentation" in project:
            raise ProjectMigrationError("Legacy presentation field survived project migration.")


__all__ = [
    "AmbiguousElectricalDataError",
    "LegacyElectricalDataMigration",
    "MigrationResult",
    "ProjectMigration",
    "ProjectMigrationError",
    "ProjectPersistenceMigration",
    "PresentationCollectionMigrationError",
    "SLDMigration",
    "SLDMigrationError",
    "validate_canonical_sld",
    "migrate_sld_v4_to_v5",
    "validate_canonical_sld_v5",
    "UnsupportedProjectSchemaError",
]
