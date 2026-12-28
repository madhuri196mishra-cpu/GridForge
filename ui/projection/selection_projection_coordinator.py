# ============================================================
# File: ui/projection/selection_projection_coordinator.py
# GridForge V2 — Selection Projection Coordinator
# Author: Subhendu Mishra
# ============================================================
"""Project transient UI selection into the PropertiesPanel through Application."""

from __future__ import annotations

from typing import Any, Mapping

from core.model.endpoint_reference import is_canonical_bus_attachment_id

from core.application.events import (
    ApplicationEvent,
    DraftChanged,
    ElementRemoved,
    ElementUpdated,
    MeasurementChannelChanged,
    NetworkChanged,
    NetworkCommitted,
    ProjectClosed,
    ProjectLoaded,
    ProtectionChanged,
    SimpleWireConnectionCreated,
    SimpleWireConnectionRemoved,
)

from .projection_state import EngineeringParameterState, ProjectionState
from ui.creation.creation_definition import creation_definition_for


class SelectionProjectionCoordinator:
    """Project selection state using Application read models.

    Application events arrive through ``UIProjectionCoordinator``. The only
    direct event source retained here is ``SelectionManager.selection_state_changed``
    because selection is transient UI interaction state rather than a domain
    event.
    """

    event_types = (
        ElementUpdated,
        MeasurementChannelChanged,
        ElementRemoved,
        NetworkChanged,
        NetworkCommitted,
        SimpleWireConnectionCreated,
        SimpleWireConnectionRemoved,
        DraftChanged,
        ProjectLoaded,
        ProjectClosed,
        ProtectionChanged,
    )

    def __init__(
        self,
        *,
        selection_manager: Any,
        application: Any = None,
        properties_panel: Any = None,
        auto_bind_selection: bool = True,
    ) -> None:
        if selection_manager is None:
            raise ValueError("selection_manager must not be None.")
        self.selection_manager = selection_manager
        self.application = None
        self.properties_panel = properties_panel
        self._disposed = False
        self._batch_projection_active = False
        self._selection_reconciliation_active = False
        self._refresh_scope = None
        self._refresh_scope_active = False
        self._observed_project_scope: tuple[str, int, str] | None = None
        self._observed_project_activation: tuple[str, int] | None = None
        self._project_scope_initialized = False

        signal = getattr(selection_manager, "selection_state_changed", None)
        if signal is None or not callable(getattr(signal, "connect", None)):
            raise TypeError("selection_manager must expose a selection_state_changed signal.")
        self._selection_signal = signal
        self._selection_bound = False
        if not isinstance(auto_bind_selection, bool):
            raise TypeError("auto_bind_selection must be bool.")
        if auto_bind_selection:
            self.bind_selection_manager()
        if application is not None:
            self.attach_application(application)

    def bind_selection_manager(self) -> None:
        """Acquire the shared selection callback after the composition owner records this projection."""
        self._ensure_active()
        if self._selection_bound:
            return
        self._selection_signal.connect(self._on_selection_changed)
        self._selection_bound = True

    def attach_application(self, application: Any) -> None:
        self._ensure_active()
        if application is None:
            raise ValueError("application must not be None.")
        if not callable(getattr(application, "read_element", None)):
            raise TypeError("application must provide read_element().")
        if not callable(getattr(application, "read_network", None)):
            raise TypeError("application must provide read_network().")
        if not callable(getattr(application, "read_simple_wire", None)):
            raise TypeError("application must provide read_simple_wire().")
        if not callable(getattr(application, "read_draft_network", None)):
            raise TypeError("application must provide read_draft_network().")
        self.application = application
        self._project_scope_initialized = False
        self._observed_project_scope = None
        self._observed_project_activation = None
        self.refresh()

    def detach_application(self) -> Any:
        application = self.application
        self.application = None
        self._project_scope_initialized = False
        self._observed_project_scope = None
        self._observed_project_activation = None
        self._clear_project_selection()
        self.clear_projection()
        return application

    def set_properties_panel(self, properties_panel: Any) -> None:
        self._ensure_active()
        self.properties_panel = properties_panel
        self.refresh()

    def _selected_sld_ids(self) -> tuple[Any, ...]:
        """Return only identities owned by the SLD presentation domains."""
        domains = (
            getattr(self.selection_manager, "NODE", "node"),
            getattr(self.selection_manager, "CONNECTION", "connection"),
            getattr(self.selection_manager, "TERMINAL", "terminal"),
        )
        return tuple(dict.fromkeys(
            identity
            for domain in domains
            for identity in self.selection_manager.get_selected_ids(domain=domain)
        ))

    def _active_project_scope(self):
        application = self.application
        if application is None:
            return None
        try:
            lifecycle = application.project_lifecycle
            context = lifecycle.context
            generation = lifecycle.activation_generation
            project_id = getattr(context, "project_id", None)
            if (
                lifecycle.state != "ACTIVE"
                or not lifecycle.has_project
                or context is None
                or not isinstance(project_id, str)
                or not project_id.strip()
                or isinstance(generation, bool)
                or not isinstance(generation, int)
                or generation < 1
            ):
                return None
            presentation = lifecycle.presentation
            document_id = getattr(presentation, "document_id", None)
            if not isinstance(document_id, str) or not document_id.strip():
                return None
            return project_id.strip(), generation, document_id.strip()
        except (AttributeError, RuntimeError, TypeError, ValueError):
            return None

    def on_document_activated(self, document_id: str | None) -> bool:
        """Fence SLD selection after the canonical presentation bridge commits a document switch.

        This is called synchronously by the Application presentation-activation
        bridge, after ProjectWorkspaceLifecycle and Application agree on the
        active document. Control and Protection selection domains are untouched.
        """
        self._ensure_active()
        if document_id is not None and (
            not isinstance(document_id, str) or not document_id.strip()
        ):
            raise ValueError("document_id must be a non-empty string or None.")
        scope = self._active_project_scope()
        expected_document_id = document_id.strip() if isinstance(document_id, str) else None
        active_document_id = scope[2] if scope is not None else None
        if active_document_id != expected_document_id:
            raise RuntimeError(
                "Active Application presentation does not match the committed workspace document."
            )
        activation_scope = scope[:2] if scope is not None else None
        if not self._project_scope_initialized or activation_scope != self._observed_project_activation:
            self._clear_project_selection()
            self.clear_projection()
        elif scope != self._observed_project_scope:
            self._clear_sld_selection()
            self.clear_projection()
        self._observed_project_scope = scope
        self._observed_project_activation = activation_scope
        self._project_scope_initialized = True
        return True

    def _clear_project_selection(self) -> None:
        """Clear every discipline identity when the owning project activation changes."""
        self.selection_manager.clear()

    def _clear_sld_selection(self) -> None:
        """Clear only SLD-owned identities when its active document changes."""
        for domain in (
            getattr(self.selection_manager, "NODE", "node"),
            getattr(self.selection_manager, "CONNECTION", "connection"),
            getattr(self.selection_manager, "TERMINAL", "terminal"),
        ):
            self.selection_manager.clear(domain=domain)

    def refresh(self, event: ApplicationEvent | None = None) -> None:
        self._ensure_active()
        scope = self._active_project_scope()

        # SelectionManager is shared across project workspaces but stores
        # transient IDs, not project-qualified identities. Observe the live
        # activation independently of event delivery so an old selection can
        # never be re-resolved against a replacement project's read models.
        activation_scope = scope[:2] if scope is not None else None
        if not self._project_scope_initialized or activation_scope != self._observed_project_activation:
            self._project_scope_initialized = True
            self._observed_project_scope = scope
            self._observed_project_activation = activation_scope
            self._clear_project_selection()
            self.clear_projection()
            return
        if scope != self._observed_project_scope:
            self._observed_project_scope = scope
            self._clear_sld_selection()
            self.clear_projection()
            return

        if isinstance(event, ProjectClosed):
            if scope is not None:
                return
        elif event is not None:
            payload = getattr(event, "payload", None)
            if scope is None or not isinstance(payload, Mapping):
                return
            event_project_id = payload.get("project_id")
            event_generation = payload.get("activation_generation")
            if (
                not isinstance(event_project_id, str)
                or not event_project_id.strip()
                or event_project_id.strip() != scope[0]
                or isinstance(event_generation, bool)
                or not isinstance(event_generation, int)
                or event_generation != scope[1]
            ):
                return

        previous_scope = self._refresh_scope
        previous_active = self._refresh_scope_active
        self._refresh_scope = scope
        self._refresh_scope_active = True
        try:
            self._refresh_for_scope(event)
        finally:
            self._refresh_scope = previous_scope
            self._refresh_scope_active = previous_active

    def _refresh_for_scope(self, event: ApplicationEvent | None = None) -> None:
        self._ensure_active()
        if isinstance(event, (ProjectLoaded, ProjectClosed)):
            # A project lifecycle event invalidates every discipline selection,
            # even when a reload reuses the same project ID and generation.
            self._clear_project_selection()
            self.clear_projection()
            return

        # Measurement-channel configuration is an Application-owned read model.
        # Refresh only when the changed channel belongs to the selected instrument;
        # unrelated instrument edits must not churn the current Inspector target.
        if isinstance(event, MeasurementChannelChanged):
            if not self._is_selected_measurement_target(event):
                return

        # Only configuration events targeting the selected relay may refresh
        # its Properties projection. Runtime cycle telemetry is not a config
        # mutation and unrelated relay changes must not churn the inspector.
        if isinstance(event, ProtectionChanged) and not self._is_selected_protection_target(event):
            return

        transition_operation = None
        if isinstance(event, NetworkCommitted):
            transition_operation = "commit"
        elif isinstance(event, NetworkChanged):
            operation = event.payload.get("operation")
            # NetworkChanged is also emitted for unrelated topology edits. The
            # commit-specific created_elements mapping identifies this history
            # entry without relying on presentation-only metadata.
            if operation in {"undo", "redo"} and "created_elements" in event.payload:
                transition_operation = str(operation)

        if transition_operation is not None:
            # Reconcile all transient selection domains from one snapshot.
            # Draft equipment identity is translated only in the SLD node,
            # connection and terminal domains; Control/Protection identities
            # must never be interpreted as draft equipment IDs.
            selection_before_transition = self.selection_manager.snapshot_selection()
            created_elements = tuple(event.payload.get("created_elements", ()))
            core_ids_by_draft_id = {
                str(item.get("draft_id")): str(item.get("core_id"))
                for item in created_elements
                if isinstance(item, Mapping)
                and item.get("draft_id")
                and item.get("core_id")
            }
            draft_ids_by_core_id = {
                core_id: draft_id for draft_id, core_id in core_ids_by_draft_id.items()
            }
            element_types_by_core_id = {
                str(item.get("core_id")): str(item.get("element_type", "")).strip().lower()
                for item in created_elements
                if isinstance(item, Mapping) and item.get("core_id")
            }
            draft_snapshot = (
                self.application.read_draft_network()
                if transition_operation == "undo" and self.application is not None
                else None
            )
            existing_draft_ids = {
                str(item.get("draft_id"))
                for item in (draft_snapshot or {}).get("equipment", ())
                if isinstance(item, Mapping) and item.get("draft_id")
            }
            node_domain = getattr(self.selection_manager, "NODE", "node")
            connection_domain = getattr(self.selection_manager, "CONNECTION", "connection")
            terminal_domain = getattr(self.selection_manager, "TERMINAL", "terminal")
            reconciled_selection = dict(selection_before_transition)

            for domain, selected_values in selection_before_transition.items():
                translated: list[Any] = []
                if domain == terminal_domain:
                    for identity in selected_values:
                        if (
                            isinstance(identity, tuple)
                            and len(identity) == 3
                            and identity[1] in {"DRAFT_TERMINAL", "DRAFT_BUS_ATTACHMENT"}
                            and transition_operation in {"commit", "redo"}
                        ):
                            core_id = core_ids_by_draft_id.get(str(identity[0]))
                            translated.append(
                                (core_id, identity[2]) if core_id is not None else identity
                            )
                        elif (
                            isinstance(identity, tuple)
                            and len(identity) == 2
                            and transition_operation == "undo"
                        ):
                            core_id = str(identity[0])
                            draft_id = draft_ids_by_core_id.get(core_id)
                            if draft_id is not None:
                                if draft_id in existing_draft_ids:
                                    marker = (
                                        "DRAFT_BUS_ATTACHMENT"
                                        if element_types_by_core_id.get(core_id) == "bus"
                                        else "DRAFT_TERMINAL"
                                    )
                                    translated.append((draft_id, marker, identity[1]))
                                # A mapped Core terminal whose draft object was
                                # not restored is stale and is deliberately dropped.
                            else:
                                translated.append(identity)
                        else:
                            translated.append(identity)
                elif domain in {node_domain, connection_domain}:
                    for identity in selected_values:
                        selected_key = str(identity)
                        if transition_operation in {"commit", "redo"}:
                            translated.append(
                                core_ids_by_draft_id.get(selected_key, identity)
                            )
                        elif transition_operation == "undo":
                            draft_id = draft_ids_by_core_id.get(selected_key)
                            if draft_id is not None:
                                if draft_id in existing_draft_ids:
                                    translated.append(draft_id)
                                # Do not retain a mapped Core identity when
                                # undo did not restore its draft owner.
                            else:
                                translated.append(identity)
                else:
                    # Non-SLD domains are preserved exactly and are never
                    # remapped through the DraftNetwork equipment table.
                    translated.extend(selected_values)

                reconciled = tuple(dict.fromkeys(translated))
                if reconciled != selected_values:
                    reconciled_selection[domain] = reconciled

            if reconciled_selection != selection_before_transition:
                self._selection_reconciliation_active = True
                try:
                    self.selection_manager.restore_selection(reconciled_selection)
                finally:
                    self._selection_reconciliation_active = False

        terminal_selection = tuple(
            self.selection_manager.get_selected_ids(
                domain=getattr(self.selection_manager, "TERMINAL", "terminal")
            )
        )
        if terminal_selection:
            self._project_selected_terminal(terminal_selection)
            return

        selected_ids = self._selected_sld_ids()
        selected_identity_keys = {str(value) for value in selected_ids}
        if self._batch_projection_active and len(selected_ids) > 1:
            return
        if not selected_ids or self.application is None:
            self.clear_projection()
            return

        if len(selected_ids) == 1:
            selected_key = str(selected_ids[0])
            phase_domain_prefixes = (
                ("phase-domain:node:", "node"),
                ("phase-domain:connection:", "connection"),
            )
            for prefix, record_type in phase_domain_prefixes:
                if selected_key.startswith(prefix):
                    select_record = getattr(
                        self.properties_panel, "select_phase_domain_record", None
                    )
                    record_id = selected_key[len(prefix):]
                    if callable(select_record) and record_id:
                        if self._refresh_scope_active and self._active_project_scope() != self._refresh_scope:
                            return
                        if select_record(record_type, record_id):
                            return
                    self.clear_projection()
                    return

        removed_id = self._selected_event_id(event) if isinstance(
            event, (ElementRemoved, SimpleWireConnectionRemoved)
        ) else None
        if removed_id is not None:
            if str(removed_id) in selected_identity_keys:
                self.selection_manager.clear()
                self.clear_projection()
            # A removal outside the current selection cannot change the
            # selected Inspector target. Avoid resolving it again against
            # Application read models after an unrelated deletion.
            return
        if (
            isinstance(event, ElementUpdated)
            and str(self._selected_event_id(event)) not in selected_identity_keys
        ):
            return

        if len(selected_ids) > 1 and self.properties_panel is not None:
            temporary_selection = getattr(self.selection_manager, "temporary_single_selection", None)
            batch_setter = getattr(self.properties_panel, "set_batch_targets", None)
            if callable(temporary_selection) and callable(batch_setter):
                projected: list[ProjectionState] = []
                self._batch_projection_active = True
                try:
                    for selected_id in selected_ids:
                        with temporary_selection(selected_id):
                            self.refresh()
                            target = getattr(self.properties_panel, "target", None)
                            if isinstance(target, ProjectionState):
                                projected.append(target)
                finally:
                    self._batch_projection_active = False
                if self._refresh_scope_active and self._active_project_scope() != self._refresh_scope:
                    return
                if (
                    len(projected) == len(selected_ids)
                    and all(state.identity_kind == "element" for state in projected)
                    and len({state.display_type.strip().lower() for state in projected}) == 1
                ):
                    if not self._refresh_scope_active or self._active_project_scope() == self._refresh_scope:
                        batch_setter(tuple(projected))
                else:
                    self.clear_projection()
                return

        object_id = selected_ids[0]

        if isinstance(event, NetworkChanged) and not self.selection_manager.has_selection():
            return

        draft = self._read_selected_draft(object_id)
        if draft is not None:
            self._set_panel_target(self._project_draft(draft))
            return

        wire = self._read_selected_simple_wire(object_id)
        if wire is not None:
            presentation = self._read_selected_wire_presentation(wire.connection_id)
            state = ProjectionState(
                object_id=wire.connection_id,
                display_type="SIMPLE_WIRE",
                labels=(wire.connection_id, wire.kind),
                connectivity_refs=(wire.connection_id,),
                status="committed",
                identity_kind="simple_wire",
                presentation_id=(presentation.get("presentation_id") if presentation else None),
                connection_kind=(presentation.get("connection_kind") if presentation else wire.kind),
                endpoint_a=wire.endpoint_a,
                endpoint_b=wire.endpoint_b,
                route_ownership=(presentation.get("route_ownership") if presentation else None),
                route_points=(presentation.get("route_points") if presentation else ()),
            )
            self._set_panel_target(state)
            return

        draft_connection = self._read_selected_draft_connection(object_id)
        if draft_connection is not None:
            route_data = draft_connection.get("route", {})
            if isinstance(route_data, Mapping):
                route_points = tuple(route_data.get("points", ()))
                route_ownership = route_data.get("ownership")
            elif isinstance(route_data, (tuple, list)):
                route_points = tuple(route_data)
                route_ownership = None
            else:
                route_points = ()
                route_ownership = None
            connection_id = str(draft_connection["connection_id"])
            self._set_panel_target(
                ProjectionState(
                    object_id=connection_id,
                    display_type=str(
                        draft_connection.get("connection_kind", "simple_wire")
                    ).upper(),
                    labels=(connection_id, "Draft connection"),
                    status="draft",
                    identity_kind="draft_connection",
                    presentation_id=connection_id,
                    connection_kind=str(
                        draft_connection.get("connection_kind", "simple_wire")
                    ),
                    route_ownership=route_ownership,
                    route_points=route_points,
                    endpoint_references={
                        "source": dict(draft_connection.get("source", {})),
                        "target": dict(draft_connection.get("target", {})),
                    },
                    validation_state=dict(
                        draft_connection.get("validation_state", {})
                    ),
                )
            )
            return

        element = self._read_selected_element(object_id)
        if element is None:
            # A committed Core object can disappear during undo. Do not leave
            # a stale Core identity selected after the authoritative read model
            # has reconciled. During temporary multi-selection projection,
            # however, preserve the caller's original selection snapshot.
            if not self._batch_projection_active:
                self.selection_manager.clear()
            self.clear_projection()
            return

        creation_type_by_read_model_type = {
            "buses": "bus", "grids": "grid", "generators": "generator",
            "synchronous_machines": "synchronous_machine", "loads": "load",
            "motors": "motor", "shunts": "shunt", "capacitors": "capacitor",
            "reactors": "reactor", "solar": "solar", "batteries": "battery",
            "current_transformers": "ct",
            "potential_transformers": "pt",
            "capacitive_voltage_transformers": "cvt", "lines": "line",
            "cables": "cable", "transformers": "transformer", "breakers": "breaker",
            "switches": "switch", "disconnectors": "disconnector", "fuses": "fuse",
        }
        creation_type = creation_type_by_read_model_type.get(
            str(element.element_type).strip().lower(), str(element.element_type).strip().lower()
        )
        try:
            catalogue_definition = creation_definition_for(creation_type)
            metadata_by_id = {item.parameter_id: item for item in catalogue_definition.parameter_definitions}
        except (KeyError, TypeError, ValueError):
            metadata_by_id = {}

        read_parameters = tuple(getattr(element, "engineering_parameters", ()))
        projected_parameter_ids = {item.parameter_id for item in read_parameters}
        unavailable_parameters = tuple(
            EngineeringParameterState(
                parameter_id=metadata.parameter_id,
                value=None,
                unit=metadata.unit,
                datatype=metadata.datatype,
                choices=tuple(str(choice) for choice in metadata.choices),
                editable=False,
                derived=metadata.derived,
                validation=metadata.validation,
                display_name=metadata.display_name,
                required_before_create=metadata.required_before_create,
                default_value=metadata.default_value,
                minimum=metadata.minimum,
                maximum=metadata.maximum,
                inspectable=False,
            )
            for parameter_id, metadata in metadata_by_id.items()
            if parameter_id not in projected_parameter_ids
        )

        state = ProjectionState(
            object_id=element.object_id,
            display_type=element.element_type,
            labels=tuple(str(value) for value in element.labels.values()),
            connectivity_refs=tuple(element.connectivity_refs),
            status=self._status(element.attributes),
            identity_kind="protection" if str(element.element_type).strip().lower() == "relay" else "element",
            attributes=self._read_engineering_association_attributes(
                str(element.object_id), str(element.element_type)
            ),
            engineering_parameters=tuple(
                EngineeringParameterState(
                    parameter_id=item.parameter_id,
                    value=item.value,
                    unit=item.unit,
                    datatype=item.datatype,
                    choices=item.choices,
                    editable=item.editable,
                    derived=item.derived,
                    validation=item.validation,
                    coupling_group=item.coupling_group,
                    topology_impact=item.topology_impact,
                    study_impact=item.study_impact,
                    display_name=metadata_by_id[item.parameter_id].display_name if item.parameter_id in metadata_by_id else item.parameter_id,
                    required_before_create=metadata_by_id[item.parameter_id].required_before_create if item.parameter_id in metadata_by_id else False,
                    default_value=metadata_by_id[item.parameter_id].default_value if item.parameter_id in metadata_by_id else None,
                    minimum=metadata_by_id[item.parameter_id].minimum if item.parameter_id in metadata_by_id else None,
                    maximum=metadata_by_id[item.parameter_id].maximum if item.parameter_id in metadata_by_id else None,
                )
                for item in read_parameters
            ) + unavailable_parameters,
        )
        self._set_panel_target(state)

    def _is_selected_measurement_target(self, event: MeasurementChannelChanged) -> bool:
        """Match a changed channel to every selected engineering association owner."""
        application = self.application
        if application is None:
            return False
        selected_ids = {
            str(value).strip()
            for value in self._selected_sld_ids()
            if str(value).strip()
        }
        if not selected_ids:
            return False

        source_id = str(event.payload.get("source_id") or "").strip()
        if source_id and source_id in selected_ids:
            return True

        channel_id = str(event.payload.get("channel_id") or "").strip()
        if not channel_id:
            return False
        read_bindings = getattr(application, "read_protection_measurement_bindings", None)
        if not callable(read_bindings):
            return False
        try:
            bindings = tuple(read_bindings())
        except (AttributeError, KeyError, RuntimeError, TypeError, ValueError):
            return False

        for selected_id in selected_ids:
            if any(
                str(getattr(binding, "channel_id", "")) == channel_id
                and (
                    str(getattr(binding, "instrument_id", "") or "") == selected_id
                    or str(getattr(binding, "source_equipment_id", "") or "") == selected_id
                    or str(getattr(binding, "relay_input_id", "") or "").startswith(
                        (selected_id + ":", selected_id + "/")
                    )
                )
                for binding in bindings
            ):
                return True

            read_functions = getattr(
                application, "read_protection_function_configurations", None
            )
            if not callable(read_functions):
                continue
            try:
                functions = tuple(read_functions(relay_id=selected_id))
            except (AttributeError, KeyError, RuntimeError, TypeError, ValueError):
                continue
            function_ids = {str(item.element_id) for item in functions}
            if any(
                str(getattr(binding, "channel_id", "")) == channel_id
                and str(getattr(binding, "protection_element_id", "")) in function_ids
                for binding in bindings
            ):
                return True
        return False

    def _is_selected_protection_target(self, event: ProtectionChanged) -> bool:
        """Match a config lifecycle event to its affected relay identity.

        The event carries affected relay IDs from the transaction result, so
        delete and update transitions remain attributable even when the
        post-command Protection read model no longer contains the old target.
        """
        if self.application is None:
            return False
        if event.payload.get("operation") not in {"execute", "undo", "redo"}:
            return False

        selected_ids = {str(value) for value in self._selected_sld_ids()}
        if not selected_ids:
            return False

        lifecycle = getattr(self.application, "project_lifecycle", None)
        context = getattr(lifecycle, "context", None)
        if context is None:
            return False
        if str(event.payload.get("project_id") or "") != str(context.project_id):
            return False
        event_generation = event.payload.get("activation_generation")
        if event_generation is None:
            return False
        try:
            if int(event_generation) != int(lifecycle.activation_generation):
                return False
        except (AttributeError, TypeError, ValueError):
            return False

        affected = event.payload.get("affected_relay_ids")
        if not isinstance(affected, (tuple, list, set, frozenset)):
            relay_id = event.payload.get("relay_id")
            affected = (relay_id,) if relay_id is not None else ()
        affected_ids = {str(value) for value in affected if value is not None and str(value)}
        return bool(affected_ids.intersection(selected_ids))

    def clear_projection(self) -> None:
        if self._refresh_scope_active and self._active_project_scope() != self._refresh_scope:
            return
        panel = self.properties_panel
        if panel is None:
            return
        clear_phase_domain = getattr(panel, "clear_phase_domain_selection", None)
        if callable(clear_phase_domain):
            clear_phase_domain()
        clear = getattr(panel, "clear_target", None)
        if callable(clear):
            clear()
            return
        setter = getattr(panel, "set_target", None)
        if callable(setter):
            setter(None)

    def dispose(self) -> None:
        if self._disposed:
            return
        signal = getattr(self.selection_manager, "selection_state_changed", None)
        disconnect = getattr(signal, "disconnect", None)
        if callable(disconnect):
            try:
                disconnect(self._on_selection_changed)
            except (RuntimeError, TypeError):
                pass
        self.clear_projection()
        self.application = None
        self.properties_panel = None
        self._disposed = True

    def _on_selection_changed(self, selected_ids: Any) -> None:
        del selected_ids
        if not self._disposed and not self._selection_reconciliation_active:
            self.refresh()

    def _project_selected_terminal(self, selected_ids: tuple[Any, ...]) -> None:
        """Project one selected terminal identity from the canonical Application inventory."""
        if self.application is None or len(selected_ids) != 1:
            self.clear_projection()
            return
        selected_identity = selected_ids[0]
        if isinstance(selected_identity, tuple) and all(
            isinstance(value, str) and value.strip() for value in selected_identity
        ):
            if len(selected_identity) == 2:
                self._project_equipment_terminal(selected_identity)
            elif len(selected_identity) == 3 and selected_identity[1] == "DRAFT_TERMINAL":
                self._project_draft_terminal(selected_identity[0], selected_identity[2])
            elif len(selected_identity) == 3 and selected_identity[1] == "DRAFT_BUS_ATTACHMENT":
                self._project_draft_bus_attachment(selected_identity[0], selected_identity[2])
            else:
                self.clear_projection()
            return
        reader = getattr(self.application, "read_instrumentation_wiring", None)
        if not callable(reader):
            self.clear_projection()
            return
        selected_id = str(selected_identity)
        try:
            inventory = reader()
        except (KeyError, RuntimeError, TypeError, ValueError):
            self.clear_projection()
            return

        if selected_id.startswith("__gf_terminal_block__:"):
            record_id = selected_id.split(":", 1)[1]
            matches = tuple(
                item for item in inventory.terminal_blocks
                if str(item.get("id", "")) == record_id
            )
            if len(matches) != 1:
                self.clear_projection()
                return
            block = matches[0]
            points = tuple(
                item for item in inventory.terminal_points
                if str(item.get("terminal_block_id", "")) == record_id
            )
            self._set_panel_target(ProjectionState(
                object_id=record_id,
                display_type="TERMINAL_BLOCK",
                labels=(
                    str(block.get("tag", record_id)),
                    f"Panel: {block.get('panel_id', '')}",
                    f"Location: {block.get('location', '')}",
                    f"Terminal count: {block.get('terminal_count', len(points))}",
                ),
                identity_kind="terminal_block",
                attributes={
                    "tag": block.get("tag"),
                    "panel_id": block.get("panel_id"),
                    "location": block.get("location"),
                    "terminal_count": block.get("terminal_count"),
                    "terminal_point_ids": tuple(str(item.get("id", "")) for item in points),
                },
            ))
            return

        if selected_id.startswith("__gf_terminal_point__:"):
            record_id = selected_id.split(":", 1)[1]
            matches = tuple(
                item for item in inventory.terminal_points
                if str(item.get("id", "")) == record_id
            )
            if len(matches) != 1:
                self.clear_projection()
                return
            point = matches[0]
            self._set_panel_target(ProjectionState(
                object_id=record_id,
                display_type="TERMINAL_POINT",
                labels=tuple(
                    value for value in (
                        f"Terminal: {point.get('terminal_number', '')}",
                        f"Designation: {point.get('designation', '')}",
                        f"Manufacturer: {point.get('manufacturer_designation', '')}",
                        f"Function: {point.get('function', '')}",
                        f"Side: {point.get('side', '')}",
                        f"Terminal block: {point.get('terminal_block_id', '')}",
                    ) if not value.endswith(": ")
                ),
                identity_kind="terminal_point",
                attributes={
                    "terminal_block_id": point.get("terminal_block_id"),
                    "terminal_number": point.get("terminal_number"),
                    "designation": point.get("designation"),
                    "manufacturer_designation": point.get("manufacturer_designation"),
                    "function": point.get("function"),
                    "side": point.get("side"),
                },
            ))
            return
        self.clear_projection()

    def _project_equipment_terminal(self, identity: tuple[str, str]) -> None:
        """Inspect one electrical equipment terminal through Application read models."""
        if self.application is None:
            self.clear_projection()
            return
        equipment_id, terminal_role = identity
        try:
            network = self.application.read_network()
            owners = tuple(
                item for item in getattr(network, "elements", ())
                if str(getattr(item, "object_id", "")) == equipment_id
            )
            if len(owners) != 1:
                self._clear_stale_equipment_terminal_selection(identity)
                return
            element_type = str(getattr(owners[0], "element_type", "")).strip()
            if not element_type:
                self._clear_stale_equipment_terminal_selection(identity)
                return
            element = self.application.read_element(element_type, equipment_id)
        except (KeyError, RuntimeError, TypeError, ValueError):
            # A failed read is not proof that the selected identity is stale.
            self.clear_projection()
            return
        if element is None or str(getattr(element, "object_id", "")) != equipment_id:
            self._clear_stale_equipment_terminal_selection(identity)
            return
        if str(getattr(element, "element_type", "")).strip().lower() == "bus":
            self._project_bus_attachment(
                equipment_id,
                terminal_role,
                network=network,
                element=element,
            )
            return
        attributes = getattr(element, "attributes", {})
        terminal_inventory = attributes.get("terminal_inventory", ()) if hasattr(attributes, "get") else ()
        matches = tuple(
            item for item in terminal_inventory
            if isinstance(item, Mapping)
            and str(item.get("terminal_role", "")) == terminal_role
        )
        if len(matches) != 1:
            self._clear_stale_equipment_terminal_selection(identity)
            return
        terminal = matches[0]
        owner_name = getattr(element, "labels", {}).get("name") or equipment_id
        raw_terminal_connectivity = tuple(
            getattr(element, "attributes", {}).get("terminal_connectivity", ())
        )
        malformed_terminal_connectivity = any(
            isinstance(item, (tuple, list))
            and len(item) != 2
            and bool(item)
            and str(item[0]) == terminal_role
            for item in raw_terminal_connectivity
        )
        terminal_connectivity = tuple(
            item for item in raw_terminal_connectivity
            if isinstance(item, (tuple, list))
            and len(item) == 2
            and str(item[0]) == terminal_role
        )
        connectivity_endpoint_ids = tuple(dict.fromkeys(
            str(item[1]) for item in terminal_connectivity if item[1] is not None
        ))
        inventory_endpoint_id = terminal.get("endpoint_id")
        if malformed_terminal_connectivity:
            connectivity_reference_status = "malformed"
            endpoint_id = None
        elif not terminal_connectivity:
            connectivity_reference_status = "unavailable"
            endpoint_id = None
        elif len(terminal_connectivity) != 1:
            connectivity_reference_status = "ambiguous"
            endpoint_id = None
        else:
            raw_endpoint_id = terminal_connectivity[0][1]
            canonical_endpoint_id = (
                None if raw_endpoint_id is None else str(raw_endpoint_id)
            )
            normalized_inventory_endpoint = (
                None if inventory_endpoint_id is None else str(inventory_endpoint_id)
            )
            if canonical_endpoint_id != normalized_inventory_endpoint:
                connectivity_reference_status = "mismatch"
                endpoint_id = None
            else:
                connectivity_reference_status = "available"
                endpoint_id = canonical_endpoint_id
        terminal_id = str(terminal.get("terminal_id", ""))
        if not terminal_id:
            self._clear_stale_equipment_terminal_selection(identity)
            return
        read_model_type = str(getattr(element, "element_type", "")).strip().lower()
        equipment_type = str(
            getattr(element, "attributes", {}).get("canonical_equipment_type")
            or read_model_type
        ).strip().lower()
        terminal_attributes = {
            "equipment_id": equipment_id,
            "equipment_type": equipment_type,
            "equipment_name": str(owner_name),
            "terminal_id": terminal_id,
            "terminal_role": terminal_role,
            "endpoint_id": endpoint_id,
            "inventory_endpoint_id": inventory_endpoint_id,
            "connectivity_endpoint_ids": connectivity_endpoint_ids,
            "connectivity_reference_status": connectivity_reference_status,
        }

        # Resolve each canonical Simple Wire relationship and validate its
        # peer against the same NetworkReadModel snapshot. A wire reference is
        # retained even when its peer is stale so the Inspector can explain the
        # broken relationship instead of silently hiding it.
        element_by_id = {
            str(getattr(item, "object_id", "")): item
            for item in getattr(network, "elements", ())
        }
        canonical_types_by_read_model = {
            "buses": "bus", "grids": "grid", "generators": "generator",
            "synchronous_machines": "synchronous_machine", "loads": "load",
            "motors": "motor", "shunts": "shunt", "capacitors": "capacitor",
            "reactors": "reactor", "solar": "solar", "batteries": "battery",
            "current_transformers": "current_transformer",
            "potential_transformers": "potential_transformer",
            "capacitive_voltage_transformers": "cvt", "lines": "line",
            "cables": "cable", "transformers": "transformer", "breakers": "breaker",
            "switches": "switch", "disconnectors": "disconnector", "fuses": "fuse",
        }
        connection_references = []
        connected_equipment = []
        simple_wires = tuple(getattr(network, "simple_wires", ()))
        connection_id_counts: dict[str, int] = {}
        for item in simple_wires:
            item_id = str(getattr(item, "connection_id", "") or "").strip()
            if item_id:
                connection_id_counts[item_id] = connection_id_counts.get(item_id, 0) + 1
        for wire in simple_wires:
            endpoints = (
                getattr(wire, "endpoint_a", {}),
                getattr(wire, "endpoint_b", {}),
            )
            decoded = []
            for topology_endpoint in endpoints:
                if not isinstance(topology_endpoint, Mapping):
                    decoded.append(None)
                    continue
                nested = topology_endpoint.get("endpoint", topology_endpoint)
                decoded.append(nested if isinstance(nested, Mapping) else None)
            selected_index = None
            for index, (topology, endpoint) in enumerate(zip(endpoints, decoded)):
                if (
                    isinstance(topology, Mapping)
                    and topology.get("kind") == "terminal"
                    and isinstance(endpoint, Mapping)
                    and str(endpoint.get("object_id", "")) == equipment_id
                    and str(endpoint.get("terminal_role", "")).strip() == terminal_role
                ):
                    selected_index = index
                    break
            if selected_index is None:
                continue

            peer_index = 1 - selected_index
            peer_topology = endpoints[peer_index]
            peer_endpoint = decoded[peer_index]
            peer_label = "Unresolved topology endpoint"
            peer_equipment = None
            integrity_status = "unresolved_peer_endpoint"
            peer_kind = (
                str(peer_topology.get("kind", ""))
                if isinstance(peer_topology, Mapping) else ""
            )
            peer_id = (
                str(peer_endpoint.get("object_id", "") or "")
                if isinstance(peer_endpoint, Mapping) else ""
            )
            selected_endpoint = decoded[selected_index]
            selected_endpoint_kind = (
                str(selected_endpoint.get("kind", "")).strip().lower()
                if isinstance(selected_endpoint, Mapping) else ""
            )
            selected_endpoint_equipment_type = (
                str(selected_endpoint.get("equipment_type", "")).strip().lower()
                if isinstance(selected_endpoint, Mapping) else ""
            )
            if selected_endpoint_kind != "terminal":
                selected_endpoint_integrity_status = "selected_endpoint_kind_mismatch"
            elif selected_endpoint_equipment_type != equipment_type:
                selected_endpoint_integrity_status = "selected_endpoint_equipment_type_mismatch"
            else:
                selected_endpoint_integrity_status = "valid"

            if selected_endpoint_integrity_status != "valid":
                integrity_status = selected_endpoint_integrity_status
                peer_label = (
                    "Malformed selected terminal endpoint · "
                    f"reference kind {selected_endpoint_kind or 'missing'!r} · "
                    f"equipment type {selected_endpoint_equipment_type or 'missing'!r}"
                )
            elif (
                peer_kind in {"terminal", "bus"}
                and isinstance(peer_endpoint, Mapping)
                and str(peer_endpoint.get("kind", "")).strip().lower() != peer_kind
            ):
                integrity_status = "endpoint_kind_mismatch"
                peer_label = (
                    f"Malformed {peer_kind} endpoint · "
                    f"reference kind {peer_endpoint.get('kind', 'missing')!r}"
                )
            elif peer_kind == "terminal" and isinstance(peer_endpoint, Mapping):
                peer_owner = element_by_id.get(peer_id)
                peer_role = str(peer_endpoint.get("terminal_role", "")).strip()
                expected_peer_type = str(
                    peer_endpoint.get("equipment_type", "")
                ).strip().lower()
                if peer_owner is None:
                    integrity_status = "missing_peer_equipment"
                    peer_label = f"Missing equipment · {peer_id} · {peer_role or 'terminal'}"
                else:
                    peer_read_type = str(
                        getattr(peer_owner, "element_type", "")
                    ).strip().lower()
                    peer_type = canonical_types_by_read_model.get(
                        peer_read_type, peer_read_type
                    )
                    peer_attributes = getattr(peer_owner, "attributes", {})
                    peer_inventory = (
                        peer_attributes.get("terminal_inventory", ())
                        if isinstance(peer_attributes, Mapping) else ()
                    )
                    peer_terminals = tuple(
                        item for item in peer_inventory
                        if isinstance(item, Mapping)
                        and str(item.get("terminal_role", "")).strip() == peer_role
                    )
                    peer_name = (
                        getattr(peer_owner, "labels", {}).get("name") or peer_id
                    )
                    peer_label = f"{peer_name} · {peer_type} · {peer_role or 'terminal'}"
                    if peer_type != expected_peer_type:
                        integrity_status = "peer_equipment_type_mismatch"
                    elif not peer_role or not peer_terminals:
                        integrity_status = "missing_peer_terminal"
                    elif len(peer_terminals) != 1:
                        integrity_status = "ambiguous_peer_terminal"
                    else:
                        peer_terminal_id = str(
                            peer_terminals[0].get("terminal_id", "") or ""
                        ).strip()
                        if not peer_terminal_id:
                            integrity_status = "missing_peer_terminal_identity"
                        else:
                            integrity_status = "valid"
                            peer_equipment = {
                                "equipment_id": peer_id,
                                "equipment_type": peer_type,
                                "equipment_name": str(peer_name),
                                "terminal_role": peer_role,
                                "terminal_id": peer_terminal_id,
                            }
            elif peer_kind == "bus" and isinstance(peer_endpoint, Mapping):
                peer_owner = element_by_id.get(peer_id)
                attachment_id = peer_endpoint.get("attachment_id")
                if peer_owner is None:
                    integrity_status = "missing_peer_bus"
                    peer_label = f"Missing Bus · {peer_id}"
                else:
                    peer_read_type = str(
                        getattr(peer_owner, "element_type", "")
                    ).strip().lower()
                    peer_type = canonical_types_by_read_model.get(
                        peer_read_type, peer_read_type
                    )
                    peer_name = (
                        getattr(peer_owner, "labels", {}).get("name") or peer_id
                    )
                    peer_label = f"{peer_name} · attachment {attachment_id or 'unknown'}"
                    if peer_type != "bus":
                        integrity_status = "peer_equipment_type_mismatch"
                    elif not isinstance(attachment_id, str) or not attachment_id.strip():
                        integrity_status = "missing_bus_attachment"
                    elif not is_canonical_bus_attachment_id(attachment_id):
                        integrity_status = "invalid_bus_attachment"
                    else:
                        integrity_status = "valid"
                        peer_equipment = {
                            "equipment_id": peer_id,
                            "equipment_type": "bus",
                            "equipment_name": str(peer_name),
                            "attachment_id": attachment_id,
                        }
            elif peer_kind == "junction" and isinstance(peer_endpoint, Mapping):
                junction_id = str(peer_endpoint.get("junction_id", "") or "")
                peer_label = f"Junction · {junction_id or 'unidentified'}"
                integrity_status = "valid" if junction_id else "missing_junction_identity"
            elif peer_kind:
                integrity_status = "unsupported_peer_kind"
                peer_label = f"Unsupported endpoint · {peer_kind}"

            connection_id = str(getattr(wire, "connection_id", "") or "").strip()
            if not connection_id:
                integrity_status = "missing_connection_identity"
                peer_label = "Connection has no canonical identity"
                peer_equipment = None
            elif connection_id_counts.get(connection_id, 0) > 1:
                integrity_status = "duplicate_connection_identity"
                peer_label = f"Ambiguous connection identity · {connection_id}"
                peer_equipment = None
            reference = {
                "connection_id": connection_id,
                "connection_kind": str(getattr(wire, "kind", "SIMPLE_WIRE")),
                "selected_endpoint": dict(endpoints[selected_index]),
                "peer_endpoint": (
                    dict(peer_topology) if isinstance(peer_topology, Mapping) else {}
                ),
                "peer_label": peer_label,
                "integrity_status": integrity_status,
                "integrity_diagnostic": (
                    "" if integrity_status == "valid"
                    else f"Connection '{connection_id}' has {integrity_status.replace('_', ' ')}."
                ),
            }
            connection_references.append(reference)
            if peer_equipment is not None:
                connected_equipment.append({
                    **peer_equipment,
                    "connection_id": connection_id,
                    "connection_kind": reference["connection_kind"],
                    "integrity_status": integrity_status,
                })
        terminal_attributes["connection_references"] = tuple(connection_references)
        terminal_attributes["connected_equipment"] = tuple(connected_equipment)
        terminal_attributes["connection_diagnostics"] = tuple(
            item["integrity_diagnostic"]
            for item in connection_references
            if item["integrity_diagnostic"]
        )
        for field in ("phase", "phase_id", "conductor", "conductor_id"):
            if field in terminal:
                terminal_attributes[field] = terminal[field]

        # A terminal Inspector must not show every protection association owned
        # by the equipment: only bindings whose canonical source endpoint is
        # this exact equipment terminal belong on this target.
        association_attributes = self._read_engineering_association_attributes(
            equipment_id, equipment_type
        )
        endpoint_matches = []
        for binding in association_attributes.get("protection_measurement_bindings", ()):
            endpoint = binding.get("source_endpoint_reference")
            if not isinstance(endpoint, Mapping):
                continue
            if (
                endpoint.get("kind") == "terminal"
                and str(endpoint.get("object_id", "")) == equipment_id
                and str(endpoint.get("equipment_type", "")).strip().lower() == equipment_type
                and str(binding.get("source_equipment_id", "") or "") == equipment_id
                and str(endpoint.get("terminal_role", "")).strip() == terminal_role
            ):
                endpoint_matches.append(binding)
        if endpoint_matches:
            terminal_attributes["protection_measurement_bindings"] = tuple(endpoint_matches)
            terminal_attributes["association_diagnostics"] = tuple(
                item.get("integrity_diagnostic", "")
                for item in endpoint_matches
                if item.get("integrity_status") != "valid"
                and item.get("integrity_diagnostic")
            )
        labels = [
            f"Equipment: {owner_name}",
            f"Type: {element.element_type}",
            f"Terminal: {terminal_role}",
            f"Terminal ID: {terminal_id}",
        ]
        if terminal.get("phase") is not None:
            labels.append(f"Phase: {terminal['phase']}")
        if terminal.get("conductor") is not None:
            labels.append(f"Conductor: {terminal['conductor']}")
        if connectivity_reference_status == "available" and endpoint_id is not None:
            labels.append(
                "Connected endpoint(s): " + ", ".join(connectivity_endpoint_ids)
            )
        elif connectivity_reference_status == "available":
            labels.append("Connectivity: unconnected")
        elif connectivity_reference_status == "ambiguous":
            labels.append("Connectivity: ambiguous")
        elif connectivity_reference_status == "mismatch":
            labels.append("Connectivity: inconsistent")
        elif connectivity_reference_status == "malformed":
            labels.append("Connectivity: malformed read-model reference")
        else:
            labels.append("Connectivity: unavailable")
        for reference in connection_references:
            labels.append(
                f"Connection: {reference['connection_id']} · {reference['peer_label']}"
            )
            if reference["integrity_status"] != "valid":
                labels.append(
                    f"Connection integrity: {reference['integrity_status'].replace('_', ' ')}"
                )
        self._set_panel_target(ProjectionState(
            object_id=equipment_id,
            display_type="EQUIPMENT_TERMINAL",
            labels=tuple(labels),
            connectivity_refs=tuple(getattr(element, "connectivity_refs", ())),
            status=(
                "unknown" if connectivity_reference_status != "available"
                else "connected" if endpoint_id is not None
                else "unconnected"
            ),
            identity_kind="equipment_terminal",
            attributes=terminal_attributes,
        ))

    def _project_bus_attachment(
        self,
        bus_id: str,
        attachment_id: str,
        *,
        network: Any,
        element: Any,
    ) -> None:
        """Project one committed Bus attachment and its exact Simple Wire incidences."""
        identity = (bus_id, attachment_id)
        if not is_canonical_bus_attachment_id(attachment_id):
            self._clear_stale_equipment_terminal_selection(identity)
            return

        attributes = getattr(element, "attributes", {})
        inventory = attributes.get("terminal_inventory", ()) if hasattr(attributes, "get") else ()
        matches = tuple(
            item for item in inventory
            if isinstance(item, Mapping)
            and (
                str(item.get("attachment_id", "")) == attachment_id
                or str(item.get("terminal_role", "")) == attachment_id
            )
        )
        if len(matches) != 1:
            self._clear_stale_equipment_terminal_selection(identity)
            return
        attachment = matches[0]
        terminal_id = str(attachment.get("terminal_id", "") or "").strip()
        if not terminal_id:
            self._clear_stale_equipment_terminal_selection(identity)
            return

        elements_by_id = {
            str(getattr(item, "object_id", "")): item
            for item in getattr(network, "elements", ())
        }
        wires = tuple(getattr(network, "simple_wires", ()))
        connection_id_counts: dict[str, int] = {}
        for wire in wires:
            connection_id = str(getattr(wire, "connection_id", "") or "").strip()
            if connection_id:
                connection_id_counts[connection_id] = connection_id_counts.get(connection_id, 0) + 1

        connection_references = []
        connected_equipment = []
        for wire in wires:
            endpoints = (
                getattr(wire, "endpoint_a", {}),
                getattr(wire, "endpoint_b", {}),
            )
            decoded = []
            for topology in endpoints:
                nested = topology.get("endpoint", topology) if isinstance(topology, Mapping) else None
                decoded.append(nested if isinstance(nested, Mapping) else None)

            selected_indices = tuple(
                index for index, (topology, endpoint) in enumerate(zip(endpoints, decoded))
                if isinstance(topology, Mapping)
                and topology.get("kind") == "bus"
                and isinstance(endpoint, Mapping)
                and endpoint.get("kind") == "bus"
                and str(endpoint.get("object_id", "")) == bus_id
                and str(endpoint.get("attachment_id", "")) == attachment_id
            )
            for selected_index in selected_indices:
                peer_index = 1 - selected_index
                peer_topology = endpoints[peer_index]
                peer = decoded[peer_index]
                peer_kind = str(peer.get("kind", "")).strip().lower() if isinstance(peer, Mapping) else ""
                peer_id = str(peer.get("object_id", "") or "").strip() if isinstance(peer, Mapping) else ""
                peer_label = "Unresolved topology endpoint"
                integrity_status = "valid"
                peer_equipment = None

                if peer_kind == "bus":
                    peer_attachment = str(peer.get("attachment_id", "") or "").strip()
                    peer_owner = elements_by_id.get(peer_id)
                    peer_type = str(getattr(peer_owner, "element_type", "")).strip().lower() if peer_owner is not None else ""
                    peer_name = getattr(peer_owner, "labels", {}).get("name") if peer_owner is not None else None
                    peer_label = f"{peer_name or peer_id or 'Missing Bus'} · attachment {peer_attachment or 'unknown'}"
                    if peer_owner is None:
                        integrity_status = "missing_peer_bus"
                    elif peer_type != "bus":
                        integrity_status = "peer_equipment_type_mismatch"
                    elif not is_canonical_bus_attachment_id(peer_attachment):
                        integrity_status = "invalid_bus_attachment"
                    else:
                        peer_equipment = {
                            "equipment_id": peer_id,
                            "equipment_type": "bus",
                            "equipment_name": str(peer_name or peer_id),
                            "attachment_id": peer_attachment,
                        }
                elif peer_kind == "terminal":
                    peer_role = str(peer.get("terminal_role", "") or "").strip()
                    peer_owner = elements_by_id.get(peer_id)
                    peer_type = str(getattr(peer_owner, "element_type", "")).strip().lower() if peer_owner is not None else ""
                    peer_name = getattr(peer_owner, "labels", {}).get("name") if peer_owner is not None else None
                    peer_label = f"{peer_name or peer_id or 'Missing equipment'} · {peer_role or 'unnamed terminal'}"
                    if peer_owner is None:
                        integrity_status = "missing_peer_equipment"
                    elif not peer_role:
                        integrity_status = "missing_peer_terminal"
                    else:
                        peer_equipment = {
                            "equipment_id": peer_id,
                            "equipment_type": peer_type,
                            "equipment_name": str(peer_name or peer_id),
                            "terminal_role": peer_role,
                        }
                elif peer_kind == "junction":
                    junction_id = str(peer.get("junction_id", peer_id) or "").strip() if isinstance(peer, Mapping) else ""
                    peer_label = f"Junction · {junction_id or 'unidentified'}"
                    if not junction_id:
                        integrity_status = "missing_junction_identity"
                else:
                    peer_label = f"Unsupported endpoint · {peer_kind or 'unknown'}"
                    integrity_status = "unsupported_peer_kind"

                connection_id = str(getattr(wire, "connection_id", "") or "").strip()
                if not connection_id:
                    integrity_status = "missing_connection_identity"
                    peer_equipment = None
                elif connection_id_counts.get(connection_id, 0) > 1:
                    integrity_status = "duplicate_connection_identity"
                    peer_equipment = None

                reference = {
                    "connection_id": connection_id,
                    "connection_kind": str(getattr(wire, "kind", "SIMPLE_WIRE")),
                    "selected_endpoint": dict(endpoints[selected_index]) if isinstance(endpoints[selected_index], Mapping) else {},
                    "peer_endpoint": dict(peer_topology) if isinstance(peer_topology, Mapping) else {},
                    "peer_label": peer_label,
                    "integrity_status": integrity_status,
                    "integrity_diagnostic": (
                        "" if integrity_status == "valid"
                        else f"Connection '{connection_id or 'unidentified'}' has {integrity_status.replace('_', ' ')}."
                    ),
                }
                connection_references.append(reference)
                if peer_equipment is not None:
                    connected_equipment.append({
                        **peer_equipment,
                        "connection_id": connection_id,
                        "connection_kind": reference["connection_kind"],
                        "integrity_status": integrity_status,
                    })

        labels = [
            f"Bus attachment: {bus_id}",
            f"Attachment identity: {attachment_id}",
            f"Terminal identity: {terminal_id}",
            f"Connections: {len(connection_references)}",
        ]
        labels.extend(
            f"Connection: {item['connection_id'] or 'unidentified'} · {item['peer_label']}"
            for item in connection_references
        )
        self._set_panel_target(ProjectionState(
            object_id=bus_id,
            display_type="BUS_ATTACHMENT",
            labels=tuple(labels),
            connectivity_refs=tuple(getattr(element, "connectivity_refs", ())),
            status="connected" if connection_references else "unconnected",
            identity_kind="bus_attachment",
            attributes={
                "bus_id": bus_id,
                "attachment_id": attachment_id,
                "terminal_id": terminal_id,
                "endpoint_id": attachment.get("endpoint_id"),
                "connection_references": tuple(connection_references),
                "connected_equipment": tuple(connected_equipment),
                "connection_count": len(connection_references),
                "connection_diagnostics": tuple(
                    item["integrity_diagnostic"]
                    for item in connection_references
                    if item["integrity_diagnostic"]
                ),
            },
        ))

    def _clear_stale_equipment_terminal_selection(
        self,
        identity: tuple[str, str],
    ) -> None:
        """Clear a terminal selection only when its canonical owner/role is gone."""
        self.clear_projection()
        snapshotter = getattr(self.selection_manager, "snapshot_selection", None)
        restorer = getattr(self.selection_manager, "restore_selection", None)
        if not callable(snapshotter) or not callable(restorer):
            return
        snapshot = snapshotter()
        if tuple(snapshot.get("terminal", ())) != (identity,):
            return
        # Remove only the stale terminal-domain identity. Additive node or
        # connection selections in other domains must remain untouched.
        snapshot["terminal"] = ()
        restorer(snapshot)

    def _project_draft_terminal(self, draft_id: str, terminal_role: str) -> None:
        """Project a draft terminal using DraftNetwork identity, not a Core Terminal ID."""
        if self.application is None:
            self.clear_projection()
            return
        try:
            snapshot = self.application.read_draft_network()
        except (KeyError, RuntimeError, TypeError, ValueError, AttributeError):
            self.clear_projection()
            return
        equipment = tuple(snapshot.get("equipment", ())) if isinstance(snapshot, Mapping) else ()
        matches = tuple(
            item for item in equipment
            if isinstance(item, Mapping) and str(item.get("draft_id", "")) == draft_id
        )
        if len(matches) != 1:
            self.clear_projection()
            return
        item = matches[0]
        equipment_type = str(item.get("equipment_type", "")).strip().lower()
        roles = tuple(str(role) for role in item.get("terminal_contract", ()))
        if not equipment_type or roles.count(terminal_role) != 1:
            self.clear_projection()
            return
        connection_references = []
        for connection in snapshot.get("connections", ()):
            if not isinstance(connection, Mapping):
                continue
            if str(connection.get("connection_kind", "simple_wire")).strip().lower() != "simple_wire":
                continue
            endpoints = tuple(
                connection.get(name, {})
                for name in ("source", "target")
            )
            selected_indices = tuple(
                index for index, endpoint in enumerate(endpoints)
                if isinstance(endpoint, Mapping)
                and endpoint.get("kind") == "terminal"
                and endpoint.get("scope", "draft") == "draft"
                and str(endpoint.get("object_id", "")) == draft_id
                and str(endpoint.get("equipment_type", "")).strip().lower() == equipment_type
                and str(endpoint.get("terminal_role", "")).strip() == terminal_role
            )
            for selected_index in selected_indices:
                peer = endpoints[1 - selected_index]
                peer_label = "Unresolved peer endpoint"
                if isinstance(peer, Mapping):
                    peer_kind = str(peer.get("kind", "")).strip().lower()
                    peer_id = str(peer.get("object_id", "")).strip()
                    peer_scope = str(peer.get("scope", "draft")).strip().lower()
                    if peer_kind == "terminal":
                        peer_label = (
                            f"{peer_scope} equipment {peer_id} · "
                            f"{str(peer.get('terminal_role', '')).strip() or 'unnamed terminal'}"
                        )
                    elif peer_kind == "bus":
                        peer_label = (
                            f"{peer_scope} Bus {peer_id} · "
                            f"attachment {str(peer.get('attachment_id', '')).strip() or 'unknown'}"
                        )
                    elif peer_kind == "junction":
                        peer_label = f"Core Junction {peer_id or 'unidentified'}"
                    elif peer_kind:
                        peer_label = f"Unsupported endpoint · {peer_kind}"
                connection_references.append({
                    "connection_id": str(connection.get("connection_id", "") or ""),
                    "connection_kind": "simple_wire",
                    "peer_label": peer_label,
                    "integrity_status": "draft",
                })
        connection_references = tuple(connection_references)
        labels = [
            f"Draft equipment: {draft_id}",
            f"Equipment type: {equipment_type}",
            f"Terminal role: {terminal_role}",
            f"Draft terminal reference: {draft_id}:{terminal_role}",
            f"Draft connections: {len(connection_references)}",
        ]
        labels.extend(
            f"Connection: {item['connection_id'] or 'unidentified'} · {item['peer_label']}"
            for item in connection_references
        )
        self._set_panel_target(ProjectionState(
            object_id=draft_id,
            display_type="DRAFT_EQUIPMENT_TERMINAL",
            labels=tuple(labels),
            status="draft / connected" if connection_references else "draft / unconnected",
            identity_kind="draft_terminal",
            attributes={
                "draft_id": draft_id,
                "equipment_type": equipment_type,
                "terminal_role": terminal_role,
                "draft_terminal_reference": f"{draft_id}:{terminal_role}",
                "connection_references": connection_references,
                "connection_count": len(connection_references),
                "read_only": True,
            },
        ))

    def _project_draft_bus_attachment(self, draft_id: str, attachment_id: str) -> None:
        """Project a draft Bus attachment and its exact draft-wire incidences."""
        if self.application is None:
            self.clear_projection()
            return
        try:
            snapshot = self.application.read_draft_network()
        except (KeyError, RuntimeError, TypeError, ValueError, AttributeError):
            self.clear_projection()
            return
        equipment = tuple(snapshot.get("equipment", ())) if isinstance(snapshot, Mapping) else ()
        matches = tuple(
            item for item in equipment
            if isinstance(item, Mapping)
            and str(item.get("draft_id", "")) == draft_id
            and str(item.get("equipment_type", "")).strip().lower() == "bus"
        )
        if len(matches) != 1 or not is_canonical_bus_attachment_id(attachment_id):
            self.clear_projection()
            return

        connection_references = []
        for connection in snapshot.get("connections", ()) if isinstance(snapshot, Mapping) else ():
            if not isinstance(connection, Mapping):
                continue
            if str(connection.get("connection_kind", "simple_wire")).strip().lower() != "simple_wire":
                continue
            endpoints = tuple(connection.get(name, {}) for name in ("source", "target"))
            selected_indices = tuple(
                index for index, endpoint in enumerate(endpoints)
                if isinstance(endpoint, Mapping)
                and endpoint.get("kind") == "bus"
                and endpoint.get("scope", "draft") == "draft"
                and str(endpoint.get("object_id", "")) == draft_id
                and str(endpoint.get("attachment_id", "")) == attachment_id
            )
            for selected_index in selected_indices:
                peer = endpoints[1 - selected_index]
                peer_label = "Unresolved peer endpoint"
                if isinstance(peer, Mapping):
                    peer_kind = str(peer.get("kind", "")).strip().lower()
                    peer_id = str(peer.get("object_id", "") or "").strip()
                    peer_scope = str(peer.get("scope", "draft")).strip().lower()
                    if peer_kind == "bus":
                        peer_label = (
                            f"{peer_scope} Bus {peer_id} · "
                            f"attachment {str(peer.get('attachment_id', '')).strip() or 'unknown'}"
                        )
                    elif peer_kind == "terminal":
                        peer_label = (
                            f"{peer_scope} equipment {peer_id} · "
                            f"{str(peer.get('terminal_role', '')).strip() or 'unnamed terminal'}"
                        )
                    elif peer_kind == "junction":
                        peer_label = f"Core Junction {peer_id or 'unidentified'}"
                    elif peer_kind:
                        peer_label = f"Unsupported endpoint · {peer_kind}"
                connection_references.append({
                    "connection_id": str(connection.get("connection_id", "") or ""),
                    "connection_kind": "simple_wire",
                    "peer_endpoint": dict(peer) if isinstance(peer, Mapping) else {},
                    "peer_label": peer_label,
                    "integrity_status": "draft",
                })

        labels = [
            f"Draft Bus: {draft_id}",
            f"Attachment: {attachment_id}",
            f"Draft connections: {len(connection_references)}",
        ]
        labels.extend(
            f"Connection: {item['connection_id'] or 'unidentified'} · {item['peer_label']}"
            for item in connection_references
        )
        self._set_panel_target(ProjectionState(
            object_id=draft_id,
            display_type="DRAFT_BUS_ATTACHMENT",
            labels=tuple(labels),
            status="draft / connected" if connection_references else "draft / uncommitted",
            identity_kind="draft_bus_attachment",
            attributes={
                "draft_id": draft_id,
                "equipment_type": "bus",
                "attachment_id": attachment_id,
                "connection_references": tuple(connection_references),
                "connection_count": len(connection_references),
                "read_only": True,
            },
        ))

    def _read_selected_draft(self, object_id: Any) -> Mapping[str, Any] | None:
        if self.application is None or not isinstance(object_id, str) or not object_id.strip():
            return None
        try:
            snapshot = self.application.read_draft_network()
        except (RuntimeError, TypeError, ValueError):
            return None
        if not isinstance(snapshot, Mapping):
            return None
        matches = tuple(
            item
            for item in snapshot.get("equipment", ())
            if isinstance(item, Mapping)
            and isinstance(item.get("draft_id"), str)
            and item["draft_id"] == object_id
        )
        return matches[0] if len(matches) == 1 else None

    @staticmethod
    def _project_draft(item: Mapping[str, Any]) -> ProjectionState:
        equipment_type = str(item.get("equipment_type", "")).strip().lower()
        terminal_contract = tuple(str(value) for value in item.get("terminal_contract", ()))
        definition = creation_definition_for(equipment_type, terminal_contract)
        values = dict(item.get("engineering_data", {}))
        parameters = tuple(
            EngineeringParameterState(
                parameter_id=parameter.parameter_id,
                value=values.get(parameter.parameter_id),
                unit=parameter.unit,
                datatype=parameter.datatype,
                choices=tuple(str(choice) for choice in parameter.choices),
                editable=parameter.editable,
                derived=parameter.derived,
                validation=parameter.validation,
                display_name=parameter.display_name,
                required_before_create=parameter.required_before_create,
                default_value=parameter.default_value,
                minimum=parameter.minimum,
                maximum=parameter.maximum,
                inspectable=True,
            )
            for parameter in definition.parameter_definitions
        )
        return ProjectionState(
            object_id=str(item["draft_id"]),
            display_type=equipment_type,
            labels=(str(item.get("display_name") or equipment_type), "Draft"),
            # Workflow-backed fields and provisional defaults remain visible as
            # configuration review work. This is a read-side status only:
            # applicability and completion are decided by their owning
            # Application workflows, not by the SLD projection.
            status=(
                "configuration_review_required"
                if any(
                    disposition.get("kind") in {
                        "later_configuration",
                        "operating_point",
                        "lifecycle_state",
                        "operational_state",
                        "measurement_association",
                        "provisional_default",
                    }
                    for disposition in dict(item.get("command_field_dispositions", {})).values()
                )
                else "draft"
            ),
            engineering_parameters=parameters,
            identity_kind="draft",
            geometry=item.get("placement"),
            placement=(
                None if item.get("placement") is None
                else (float(item["placement"][0]), float(item["placement"][1]))
            ),
            terminal_contract=terminal_contract,
            endpoint_references=dict(item.get("endpoints", {})),
            validation_state=dict(item.get("validation_state", {})),
        )

    def _read_selected_draft_connection(self, object_id: Any) -> Mapping[str, Any] | None:
        """Resolve a selected DraftNetwork connection without inventing Core identity."""
        if self.application is None or not isinstance(object_id, str):
            return None
        try:
            snapshot = self.application.read_draft_network()
        except (RuntimeError, TypeError, ValueError):
            return None
        if not isinstance(snapshot, Mapping):
            return None
        matches = tuple(
            item
            for item in snapshot.get("connections", ())
            if isinstance(item, Mapping)
            and str(item.get("connection_id", "")) == object_id
        )
        return matches[0] if len(matches) == 1 else None

    def _read_selected_simple_wire(self, object_id: Any) -> Any | None:
        if self.application is None or not isinstance(object_id, str):
            return None
        try:
            return self.application.read_simple_wire(object_id)
        except (KeyError, RuntimeError, ValueError):
            return None

    def _read_selected_wire_presentation(self, connection_id: str) -> dict[str, Any] | None:
        if self.application is None:
            return None
        document = getattr(getattr(self.application, "presentation", None), "model", None)
        if document is None:
            return None
        matches = tuple(
            connection
            for connection in getattr(document, "connections", ())
            if str(getattr(connection, "properties", {}).get("core_connection_id", "")) == connection_id
        )
        if len(matches) != 1:
            return None
        connection = matches[0]
        route = getattr(connection, "route", None)
        return {
            "presentation_id": str(connection.connection_id),
            "connection_kind": str(connection.properties.get("connection_kind", "SIMPLE_WIRE")),
            "route_ownership": getattr(route, "ownership", None),
            "route_points": tuple(getattr(route, "points", ()) or ()),
        }

    def _read_selected_element(self, object_id: Any) -> Any | None:
        if (
            self.application is None
            or not isinstance(object_id, str)
            or not object_id.strip()
        ):
            return None
        try:
            network = self.application.read_network()
        except (RuntimeError, TypeError, ValueError):
            return None
        matches = tuple(
            element
            for element in getattr(network, "elements", ())
            if getattr(element, "object_id", None) == object_id
        )
        if len(matches) > 1:
            # Duplicate object identity is ambiguous; never choose the first
            # read-model row and accidentally navigate to another asset.
            return None
        if matches:
            element_type = getattr(matches[0], "element_type", None)
            if not isinstance(element_type, str) or not element_type.strip():
                return None
            try:
                return self.application.read_element(element_type, object_id)
            except (KeyError, RuntimeError, TypeError, ValueError):
                return None

        try:
            protection = self.application.read_protection()
        except (RuntimeError, KeyError, TypeError, ValueError):
            return None
        relays = tuple(
            item for item in protection.relays
            if getattr(item, "object_id", None) == object_id
        )
        if len(relays) != 1:
            return None
        relay = relays[0]
        return type(
            "_RelayProjectionReadModel",
            (),
            {
                "object_id": relay.object_id,
                "element_type": "relay",
                "labels": {"name": relay.name, "function_type": relay.function_type},
                "connectivity_refs": (),
                "attributes": {
                    "relay_type": relay.relay_type,
                    "plugin_id": relay.plugin_id,
                    "in_service": relay.in_service,
                    "enabled": relay.enabled,
                    "blocked": relay.blocked,
                    "picked_up": relay.picked_up,
                    "tripped": relay.tripped,
                },
                "engineering_parameters": (),
            },
        )()

    def _read_engineering_association_attributes(
        self, object_id: str, element_type: str
    ) -> dict[str, Any]:
        """Project channel and protection links for any selected association owner.

        Source-equipment links are not limited to CT/PT/CVT objects: a transformer,
        generator, bus or other primary asset may be the measured source for a relay.
        The selected equipment therefore receives the same integrity-aware binding
        projection as the instrument and relay that consume the measurement.
        """
        application = self.application
        if application is None:
            return {}
        normalized_type = element_type.strip().lower()
        attributes: dict[str, Any] = {}

        def read_all(method_name: str) -> tuple[Any, ...] | None:
            method = getattr(application, method_name, None)
            if not callable(method):
                return None
            try:
                return tuple(method())
            except (AttributeError, KeyError, RuntimeError, TypeError, ValueError):
                return None

        channels = read_all("read_measurement_channel_configurations")
        bindings = read_all("read_protection_measurement_bindings")
        channel_by_id = {
            str(getattr(item, "channel_id", "")): item
            for item in (channels or ())
        }

        def binding_record(item: Any) -> dict[str, Any]:
            channel_id = str(getattr(item, "channel_id", ""))
            channel = channel_by_id.get(channel_id)
            instrument_id = str(getattr(item, "instrument_id", "") or "")
            if channels is None:
                status = "channel_registry_unavailable"
                diagnostic = (
                    "Measurement channel registry could not be read; "
                    "association integrity is unknown."
                )
            elif channel is None:
                status = "missing_channel"
                diagnostic = (
                    f"Measurement channel '{channel_id}' is not present in the active project."
                )
            elif str(getattr(channel, "source_id", "") or "") != instrument_id:
                status = "channel_source_mismatch"
                diagnostic = (
                    f"Channel '{channel_id}' belongs to source "
                    f"'{getattr(channel, 'source_id', None)}', not instrument "
                    f"'{instrument_id}'."
                )
            else:
                status = "valid"
                diagnostic = ""
            return {
                "binding_id": getattr(item, "binding_id", None),
                "protection_element_id": getattr(item, "protection_element_id", None),
                "source_equipment_id": getattr(item, "source_equipment_id", None),
                "source_endpoint_reference": dict(
                    getattr(item, "source_endpoint_reference", {}) or {}
                ),
                "instrument_id": instrument_id,
                "instrument_ratio": getattr(item, "instrument_ratio", None),
                "channel_id": channel_id,
                "relay_input_id": getattr(item, "relay_input_id", None),
                "measurement_type": getattr(item, "measurement_type", None),
                "result_quantity": getattr(item, "result_quantity", None),
                "phase_or_sequence": getattr(item, "phase_or_sequence", None),
                "electrical_side": getattr(item, "electrical_side", None),
                "integrity_status": status,
                "integrity_diagnostic": diagnostic,
            }

        if normalized_type == "relay":
            read_functions = getattr(
                application, "read_protection_function_configurations", None
            )
            functions: tuple[Any, ...] | None = None
            if callable(read_functions):
                try:
                    functions = tuple(read_functions(relay_id=object_id))
                except (AttributeError, KeyError, RuntimeError, TypeError, ValueError):
                    functions = None
            if functions is not None:
                attributes["protection_functions"] = tuple(
                    {
                        "element_id": item.element_id,
                        "function_code": item.function_code,
                        "status": item.implementation_status,
                        "enabled": item.enabled,
                        "settings": tuple(
                            (setting.key, setting.value, setting.unit)
                            for setting in item.settings
                        ),
                    }
                    for item in functions
                )
            if bindings is not None:
                function_ids = {
                    str(item.element_id) for item in (functions or ())
                }
                records = []
                for item in bindings:
                    relay_input_id = str(getattr(item, "relay_input_id", "") or "")
                    belongs_to_relay = (
                        relay_input_id.startswith(object_id + ":")
                        or relay_input_id.startswith(object_id + "/")
                    )
                    if (
                        str(getattr(item, "protection_element_id", "")) not in function_ids
                        and not belongs_to_relay
                    ):
                        continue
                    record = binding_record(item)
                    if functions is None and belongs_to_relay:
                        record["integrity_status"] = (
                            "protection_function_registry_unavailable"
                        )
                        record["integrity_diagnostic"] = (
                            "Protection function registry could not be read; "
                            "function association is unknown."
                        )
                    elif (
                        functions is not None
                        and str(getattr(item, "protection_element_id", ""))
                        not in function_ids
                    ):
                        record["integrity_status"] = "missing_protection_function"
                        record["integrity_diagnostic"] = (
                            f"Protection function '{getattr(item, 'protection_element_id', '')}' "
                            "is not configured for this relay."
                        )
                    records.append(record)
                attributes["protection_measurement_bindings"] = tuple(records)
                attributes["association_diagnostics"] = tuple(
                    item["integrity_diagnostic"]
                    for item in records
                    if item["integrity_status"] != "valid"
                )
            return attributes

        instrument_types = {
            "current_transformers", "potential_transformers",
            "capacitive_voltage_transformers", "current_transformer",
            "potential_transformer", "cvt",
        }
        if normalized_type in instrument_types and channels is not None:
            instrument_channels = tuple(
                item for item in channels
                if str(getattr(item, "source_id", "") or "") == object_id
            )
            attributes["measurement_channels"] = tuple(
                {
                    "channel_id": item.channel_id,
                    "name": item.name,
                    "source_id": item.source_id,
                    "source_equipment_type": getattr(
                        item, "source_equipment_type", None
                    ),
                    "source_terminal_reference": getattr(
                        item, "source_terminal_reference", None
                    ),
                    "signal_type": item.signal_type,
                    "phase": item.phase,
                    "unit": item.unit,
                    "integrity_status": "valid",
                }
                for item in instrument_channels
            )

        if bindings is not None:
            records = tuple(
                binding_record(item)
                for item in bindings
                if str(getattr(item, "source_equipment_id", "") or "") == object_id
                or str(getattr(item, "instrument_id", "") or "") == object_id
            )
            if records:
                attributes["protection_measurement_bindings"] = records
                attributes["association_diagnostics"] = tuple(
                    item["integrity_diagnostic"]
                    for item in records
                    if item["integrity_status"] != "valid"
                )
        return attributes

    def _set_panel_target(self, state: ProjectionState) -> None:
        """Publish an Inspector target qualified by the exact active document scope."""
        scope = self._active_project_scope()
        if self._refresh_scope_active and scope != self._refresh_scope:
            return
        panel = self.properties_panel
        if panel is None:
            return
        if scope is None:
            self.clear_projection()
            return
        supplied_scope = (
            state.project_id, state.activation_generation, state.document_id
        )
        if any(value is not None for value in supplied_scope) and supplied_scope != (
            scope[0], scope[1], scope[2]
        ):
            self.clear_projection()
            return
        qualified_state = replace(
            state,
            project_id=scope[0],
            activation_generation=scope[1],
            document_id=scope[2],
        )
        # Recheck immediately before publication; a document/project switch
        # during read-model projection must not leave a stale Inspector target.
        if self._active_project_scope() != scope:
            return
        setter = getattr(panel, "set_target", None)
        if not callable(setter):
            raise TypeError("properties_panel must provide set_target().")
        setter(qualified_state)

    @staticmethod
    def _status(attributes: Any) -> str | None:
        if not hasattr(attributes, "get"):
            return None
        value = attributes.get("status")
        if value is not None:
            return str(value)
        if "in_service" in attributes:
            return "in_service" if attributes.get("in_service") else "out_of_service"
        return None

    @staticmethod
    def _selected_event_id(event: Any) -> Any:
        payload = getattr(event, "payload", {})
        return payload.get("element_id") or payload.get("connection_id")

    def _ensure_active(self) -> None:
        if self._disposed:
            raise RuntimeError("SelectionProjectionCoordinator has been disposed.")


__all__ = ["SelectionProjectionCoordinator"]
