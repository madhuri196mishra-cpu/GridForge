"""Application service boundary for atomic Line/Cable model replacement."""

from __future__ import annotations

from collections.abc import Mapping
import math
from typing import Any

from core.application.results import ApplicationResult
from core.application.services._model_service_support import ModelServiceSupport
from core.application.transaction import Transaction
from core.model.cable import Cable
from core.model.line import Line
from core.network.network import Network


class BranchModelService(ModelServiceSupport):
    """Owns transactional replacement of one modeled Line/Cable branch."""

    def __init__(self, network: Network) -> None:
        if not isinstance(network, Network):
            raise TypeError("network must be a Network.")
        self._network = network

    def replace_branch_model(
        self, *, branch_id: str, expected_type: str, replacement_type: str,
        endpoint_from: Any, endpoint_to: Any, parameters: Mapping[str, Any],
        transaction: Transaction,
    ) -> ApplicationResult:
        self._require_transaction(transaction)
        self._require_id(branch_id, "branch_id")
        expected = str(expected_type).strip().lower()
        replacement = str(replacement_type).strip().lower()
        if (expected, replacement) not in {("line", "cable"), ("cable", "line")}:
            raise ValueError("Only Line/Cable cross-model replacement is supported.")
        if not isinstance(parameters, Mapping):
            raise TypeError("Replacement engineering parameters must be a mapping.")
        values = dict(parameters)
        clear_conductor_system = values.pop("clear_conductor_system", False)
        if not isinstance(clear_conductor_system, bool):
            raise TypeError("clear_conductor_system must be a bool.")
        old = self._network.get_by_identity(branch_id)
        old_class = Line if expected == "line" else Cable
        if not isinstance(old, old_class):
            raise ValueError(f"Stale branch selection: {branch_id!r} is not the expected {expected}.")
        old_endpoint_from = old.from_terminal.endpoint
        old_endpoint_to = old.to_terminal.endpoint
        if old_endpoint_from is not endpoint_from or old_endpoint_to is not endpoint_to:
            raise ValueError("Stale branch endpoints: replacement must retain the exact canonical FROM/TO objects.")
        self._require_distinct_endpoints(endpoint_from, endpoint_to, "INVALID_BRANCH_ENDPOINTS", "Branch", branch_id)
        # Line <-> Cable is a model-form conversion of the same physical
        # branch. Preserve its incarnation across replacement, undo and redo;
        # only an independently created branch receives a new incarnation.
        common = {
            "id": branch_id,
            # Historical reconstructed branches may not carry this field.
            # Preserve that uncertainty rather than manufacturing an identity.
            "equipment_incarnation_id": getattr(old, "equipment_incarnation_id", None),
            "endpoint_from": old_endpoint_from,
            "endpoint_to": old_endpoint_to,
            "name": old.name,
            "in_service": old.in_service,
        }
        if replacement == "line":
            allowed = {"resistance_ohm", "reactance_ohm", "shunt_susceptance_siemens",
                       "zero_sequence_resistance_ohm", "zero_sequence_reactance_ohm",
                       "rate_mva", "conductor_system"}
            required = {"resistance_ohm", "reactance_ohm"}
            if set(values) - allowed or not required.issubset(values):
                raise ValueError("Line replacement requires R/X and only supported Line parameters.")
            if clear_conductor_system and "conductor_system" in values:
                raise ValueError("Cannot clear and replace the physical conductor inventory in one operation.")
            inherited_conductor_system = (
                None if clear_conductor_system else getattr(old, "conductor_system", None)
            )
            constructor_values = {
                **common,
                "rate_mva": old.rate_mva,
                "conductor_system": inherited_conductor_system,
                **values,
            }
            candidate = Line(**constructor_values)
        else:
            allowed = {"length_km", "rated_voltage_kv", "rated_current_a",
                       "r1_ohm_per_km", "x1_ohm_per_km", "b1_us_per_km",
                       "r0_ohm_per_km", "x0_ohm_per_km", "b0_us_per_km",
                       "thermal_limit_mva", "conductor_count", "conductor_system"}
            required = {"length_km", "r1_ohm_per_km", "x1_ohm_per_km"}
            if set(values) - allowed or not required.issubset(values):
                raise ValueError("Cable replacement requires length/R1/X1 and only supported Cable parameters.")
            try:
                length_km = float(values["length_km"])
                r1 = float(values["r1_ohm_per_km"])
                x1 = float(values["x1_ohm_per_km"])
            except (TypeError, ValueError) as exc:
                raise ValueError("Cable length and positive-sequence R/X must be numeric.") from exc
            if length_km <= 0.0:
                raise ValueError("Cable replacement length_km must be greater than zero.")
            if r1 == 0.0 and x1 == 0.0:
                raise ValueError("Cable replacement positive-sequence impedance cannot be zero.")
            if clear_conductor_system and "conductor_system" in values:
                raise ValueError("Cannot clear and replace the physical conductor inventory in one operation.")
            inherited_conductor_system = (
                None if clear_conductor_system
                else values.get("conductor_system", getattr(old, "conductor_system", None))
            )
            if inherited_conductor_system is not None:
                inventory_length = getattr(inherited_conductor_system, "length_km", None)
                conductors = getattr(inherited_conductor_system, "conductors", None)
                if inventory_length is None or conductors is None:
                    raise TypeError("conductor_system must be a valid BranchConductorSystem.")
                if not math.isclose(float(inventory_length), length_km, rel_tol=1e-9, abs_tol=1e-12):
                    raise ValueError(
                        "The inherited physical conductor inventory length does not match the target Cable length. "
                        "Supply a matching conductor_system or explicitly set clear_conductor_system=True."
                    )
                inventory_count = len(conductors)
                if "conductor_count" in values and values["conductor_count"] != inventory_count:
                    raise ValueError(
                        "conductor_count must match the inherited physical conductor inventory; "
                        "supply a matching conductor_system or explicitly clear the inventory."
                    )
                values.setdefault("conductor_count", inventory_count)
            else:
                values.setdefault("conductor_count", 1)
            constructor_values = {
                **common,
                "thermal_limit_mva": old.rate_mva,
                "conductor_system": inherited_conductor_system,
                **values,
            }
            candidate = Cable(**constructor_values)
        candidate.validate()

        def swap(remove_object: Any, add_object: Any) -> None:
            if isinstance(remove_object, Line):
                self._network.remove_line(remove_object)
            else:
                self._network.remove_cable(remove_object)
            try:
                if isinstance(add_object, Line):
                    self._network.add_line(add_object)
                else:
                    self._network.add_cable(add_object)
            except BaseException:
                if isinstance(remove_object, Line):
                    self._network.add_line(remove_object)
                else:
                    self._network.add_cable(remove_object)
                raise

        swap(old, candidate)
        transaction.record_undo(lambda previous=old, current=candidate: swap(current, previous))
        return ApplicationResult.success_result(
            value=candidate, message=f"{expected.title()} replaced by {replacement.title()}: {branch_id}",
            metadata={"branch_id": branch_id, "previous_type": expected, "replacement_type": replacement,
                      "endpoint_from": endpoint_from, "endpoint_to": endpoint_to},
        )


__all__ = ["BranchModelService"]
