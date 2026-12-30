"""Persistent read-only diagnostics and status for the Protection workbench.

All values are projected from Application read models. This module owns no
relay state, protection evaluation, command dispatch, or engineering logic.
"""
from __future__ import annotations

from typing import Any

from ui.core.qt import QGroupBox, QLabel, QListWidget, QListWidgetItem, QVBoxLayout, QWidget, Qt


def _active_project_scope(application: Any) -> tuple[str, int] | None:
    """Return the active project identity used to scope a read-model projection."""
    try:
        lifecycle = application.project_lifecycle
        context = lifecycle.context
        if (
            not lifecycle.has_project
            or lifecycle.state != "ACTIVE"
            or context is None
        ):
            return None
        generation = int(lifecycle.activation_generation)
        if generation <= 0:
            return None
        return str(context.project_id), generation
    except (AttributeError, RuntimeError, TypeError, ValueError):
        return None


def _project_scope_is_current(application: Any, scope: tuple[str, int]) -> bool:
    return _active_project_scope(application) == scope


class ProtectionDiagnosticsPanel(QGroupBox):
    """Show durable Protection execution outcomes and configuration gaps."""

    def __init__(
        self,
        *,
        application: Any,
        selection_manager: Any,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__("Protection Diagnostics", parent)
        if selection_manager is None or not callable(getattr(selection_manager, "select_single", None)):
            raise TypeError("selection_manager must provide select_single().")
        self._application = application
        self._selection_manager = selection_manager
        self._diagnostic_navigation_router: Any | None = None
        self._diagnostic_sink: Any | None = None
        self._summary = QLabel("Protection diagnostics have not been refreshed.", self)
        self._summary.setAccessibleName("Protection diagnostic status")
        self._summary.setWordWrap(True)
        self._runtime_restore = QLabel("Saved timer state: not refreshed.", self)
        self._runtime_restore.setAccessibleName("Protection runtime restore status")
        self._runtime_restore.setAccessibleDescription("Reports whether saved Protection timer runtime state was restored for the active project.")
        self._runtime_restore.setWordWrap(True)
        self._runtime_restore.setObjectName("ProtectionRuntimeRestoreStatus")
        self._targets = QListWidget(self)
        self._targets.setObjectName("ProtectionDiagnosticTargets")
        self._targets.setAccessibleName("Actionable Protection diagnostics")
        self._targets.setAccessibleDescription("Project-scoped relay configuration, dependency-integrity and durable execution diagnostics. Use arrow keys to review rows and activate a row to locate one exact current relay or ANSI function.")
        self._targets.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._targets.setToolTip(
            "Activate a diagnostic to select its exact relay or Protection function in the Inspector."
        )
        self.setAccessibleDescription("Review project-scoped Protection diagnostics and navigate to exact relay or ANSI function targets.")
        self._targets.itemClicked.connect(self._navigate_diagnostic)
        self._targets.itemActivated.connect(self._navigate_diagnostic)
        layout = QVBoxLayout(self)
        layout.addWidget(self._summary)
        layout.addWidget(self._targets)
        layout.addWidget(self._runtime_restore)
        self.refresh()

    def bind_diagnostic_sink(self, sink: Any) -> None:
        if not callable(sink):
            raise TypeError("diagnostic sink must be callable.")
        self._diagnostic_sink = sink
        self.refresh()

    def navigate_target(self, target: dict[str, Any]) -> bool:
        """Resolve a Messages mirror through the same Protection target preflight."""
        if not isinstance(target, dict):
            return False
        item = QListWidgetItem(str(target.get("message", "Protection diagnostic")))
        item.setData(Qt.ItemDataRole.UserRole, target)
        return self._navigate_diagnostic_local(item)

    def bind_diagnostic_navigation_router(self, router: Any) -> None:
        if router is None or not callable(getattr(router, "navigate", None)):
            raise TypeError("diagnostic router must provide navigate().")
        self._diagnostic_navigation_router = router

    def dispose(self) -> None:
        """Release cross-workspace diagnostic services retained by this panel."""
        self._diagnostic_sink = None
        self._diagnostic_navigation_router = None

    def _navigate_diagnostic(self, item: Any) -> None:
        target = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if not isinstance(target, dict):
            self._navigate_diagnostic_local(item)
            return
        router = self._diagnostic_navigation_router
        if router is None:
            self._navigate_diagnostic_local(item)
            return
        success, message = router.navigate(
            "protection", target.get("project_id"), target.get("activation_generation"),
            lambda: self._navigate_diagnostic_local(item),
        )
        if not success:
            self._summary.setText(message)

    def _navigate_diagnostic_local(self, item: Any) -> None:
        target = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if not isinstance(target, dict):
            return False
        project_id = target.get("project_id")
        generation = target.get("activation_generation")
        relay_id = target.get("relay_id")
        selection_identity = target.get("selection_identity")
        target_kind = target.get("kind")
        scope = _active_project_scope(self._application)
        if (
            scope is None
            or scope != (project_id, generation)
            or not isinstance(relay_id, str)
            or not relay_id.strip()
            or not isinstance(selection_identity, str)
            or not selection_identity.strip()
        ):
            self._summary.setText(
                "Diagnostic target is stale or belongs to another project activation; no selection was applied."
            )
            return False
        try:
            protection = self._application.read_protection()
            configurations = self._application.read_protection_function_configurations()
        except (AttributeError, RuntimeError, TypeError, ValueError):
            self._summary.setText("Diagnostic target is no longer available in the Protection read model.")
            return False
        if _active_project_scope(self._application) != scope:
            self._summary.setText("Project activation changed during diagnostic navigation; no selection was applied.")
            return False
        relay = next(
            (entry for entry in protection.relays if str(entry.object_id) == relay_id),
            None,
        )
        if relay is None:
            self._summary.setText("Diagnostic relay no longer exists in the active project.")
            return False
        if target_kind in {"dependency", "outcome"}:
            element_id = target.get("element_id")
            function_code = target.get("function_code")
            if not isinstance(element_id, str) or not element_id.strip() or not isinstance(function_code, str) or not function_code.strip():
                self._summary.setText("Structured Protection diagnostic identity is incomplete.")
                return False
            matched = [
                entry for entry in configurations
                if str(entry.relay_id) == relay_id
                and str(entry.element_id) == element_id
                and str(entry.function_code) == function_code
            ]
            if len(matched) != 1 or selection_identity != f"{relay_id}:element:{element_id}:function":
                self._summary.setText("Diagnostic Protection function is stale or ambiguous; no selection was applied.")
                return False
            if target_kind == "dependency":
                dependency_reader = getattr(self._application, "read_protection_dependency_registry", None)
                try:
                    registry = dependency_reader() if callable(dependency_reader) else None
                except (AttributeError, RuntimeError, TypeError, ValueError):
                    registry = None
                descriptor = getattr(registry, "descriptors", {}).get(element_id) if registry is not None else None
                current_diagnostics = tuple(
                    str(value).strip() for value in getattr(descriptor, "diagnostics", ())
                    if str(value).strip()
                )
                if (
                    registry is None
                    or str(getattr(registry, "project_id", "")) != project_id
                    or getattr(registry, "activation_generation", None) != generation
                    or descriptor is None
                    or str(getattr(descriptor, "function_code", "")) != function_code
                    or target.get("diagnostic") not in current_diagnostics
                ):
                    self._summary.setText("Protection dependency diagnostic changed or is no longer current; no selection was applied.")
                    return False
            elif target_kind == "outcome":
                cycle_id = target.get("cycle_id")
                if not isinstance(cycle_id, str) or not cycle_id.strip():
                    self._summary.setText("Durable Protection diagnostic has no cycle identity.")
                    return False
                try:
                    records = tuple(self._application.read_protection_execution_audit_cycle(project_id=project_id, cycle_id=cycle_id))
                except (AttributeError, RuntimeError, TypeError, ValueError):
                    records = ()
                exact_outcomes = tuple(
                    record for record in records
                    if getattr(record, "record_type", None) == "ELEMENT_CYCLE_OUTCOME"
                    and str(getattr(record, "element_id", "") or getattr(record, "record_key", "")) == element_id
                    and getattr(record, "activation_generation", None) == generation
                    and str((getattr(record, "payload", None) or {}).get("function_code") or getattr(record, "function_code", "")) == function_code
                )
                if len(exact_outcomes) != 1:
                    self._summary.setText("Durable Protection outcome is no longer present uniquely in its originating cycle.")
                    return False
        elif target_kind != "relay" or selection_identity != relay_id:
            self._summary.setText("Protection diagnostic target has an unsupported identity shape.")
            return False
        if _active_project_scope(self._application) != scope:
            self._summary.setText("Project activation changed during final Protection diagnostic preflight; no selection was applied.")
            return False
        self._selection_manager.select_single(
            selection_identity,
            domain=getattr(self._selection_manager, "PROTECTION", "protection.object"),
        )
        self._summary.setText(
            f"Located Protection diagnostic target {selection_identity} in project {project_id}."
        )
        return True

    def refresh(self) -> None:
        self._targets.clear()
        if callable(self._diagnostic_sink):
            self._diagnostic_sink("protection", ())
        scope = _active_project_scope(self._application)
        if scope is None:
            self._summary.setText("No active project. Protection diagnostics are unavailable.")
            self._runtime_restore.setText("Saved timer state: unavailable without an active project.")
            return
        try:
            runtime_status = self._application.read_protection_runtime_restore_status()
            state = str(runtime_status.get("status", "UNKNOWN"))
            pending_count = int(runtime_status.get("pending_snapshot_count", 0))
            element_ids = tuple(runtime_status.get("element_ids", ()))
            state_messages = {
                "NO_PENDING_RUNTIME_STATE": "No saved ANSI 24/32 timer state requires restoration.",
                "PENDING_AUTHENTICATED_ACQUISITION": "Waiting for authenticated acquisition samples. Protection evaluation remains gated until the saved timer state is restored or explicitly dispositioned.",
                "RESTORED": "Saved Protection timer state restored against the authenticated live acquisition baseline.",
                "REJECTED_INCOMPATIBLE_SNAPSHOT": "Saved timer state is incompatible with the active project/acquisition identity. Evaluation remains blocked; an independently authenticated operator disposition is required.",
                "DISCARDED_REINITIALIZED": "An authorized operator disposition discarded the incompatible timer snapshot. Fresh authenticated samples must establish new timer baselines.",
            }
            state_detail = state_messages.get(state, f"Protection timer restore state: {state}.")
            if pending_count:
                state_detail += f" Pending snapshots: {pending_count}."
            if element_ids:
                state_detail += " Affected elements: " + ", ".join(element_ids[:12]) + "."
            runtime_text = (
                f"Saved timer state · Project {runtime_status.get('project_id')} · "
                f"Activation {runtime_status.get('activation_generation')}\n{state_detail}"
            )

            protection = self._application.read_protection()
            configurations = self._application.read_protection_function_configurations()
            relay_ids = {str(relay.object_id) for relay in protection.relays}
            configured_relay_ids = {str(item.relay_id) for item in configurations} & relay_ids
            unconfigured = [
                str(getattr(relay, "name", relay.object_id))
                for relay in protection.relays
                if str(relay.object_id) not in configured_relay_ids
            ]
            relay_by_element_id: dict[str, list[str]] = {}
            configurations_by_element_id: dict[str, list[Any]] = {}
            for configuration in configurations:
                element_key = str(configuration.element_id)
                relay_by_element_id.setdefault(element_key, []).append(
                    str(configuration.relay_id)
                )
                configurations_by_element_id.setdefault(element_key, []).append(configuration)
            diagnostic_targets: list[tuple[str, dict[str, Any]]] = [
                (
                    f"Relay {getattr(relay, 'name', relay.object_id)} has no configured Protection function.",
                    {"kind": "relay", "relay_id": str(relay.object_id), "selection_identity": str(relay.object_id)},
                )
                for relay in protection.relays
                if str(relay.object_id) not in configured_relay_ids
            ]
            dependency_reader = getattr(
                self._application, "read_protection_dependency_registry", None
            )
            if callable(dependency_reader):
                try:
                    dependency_registry = dependency_reader()
                except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
                    dependency_registry = None
                    dependency_status = (
                        f"Dependency integrity unavailable: {type(exc).__name__}: {exc}"
                    )
                else:
                    dependency_status = (
                        "Dependency integrity: "
                        + ("COMPLETE" if dependency_registry.complete else "INCOMPLETE")
                    )
                    if (
                        str(getattr(dependency_registry, "project_id", "")) != scope[0]
                        or getattr(dependency_registry, "activation_generation", None) != scope[1]
                    ):
                        dependency_status = (
                            "Dependency integrity withheld: registry belongs to another "
                            "project activation."
                        )
                        dependency_registry = None
            else:
                dependency_registry = None
                dependency_status = (
                    "Dependency integrity unavailable: Application read contract is not exposed."
                )

            lines = [
                f"Project: {scope[0]}",
                f"Registered relays: {len(protection.relays)}",
                f"Configured relays: {len(configured_relay_ids)}",
                dependency_status,
            ]
            transformer_87t_reader = getattr(
                self._application,
                "read_transformer_differential_commissioning_schemes",
                None,
            )
            if callable(transformer_87t_reader):
                try:
                    transformer_87t_statuses = tuple(transformer_87t_reader())
                except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
                    transformer_87t_statuses = None
                    lines.append(
                        f"Transformer 87T commissioning evidence: UNAVAILABLE — {type(exc).__name__}: {exc}"
                    )
                if transformer_87t_statuses is not None:
                    if not transformer_87t_statuses:
                        lines.append("Transformer 87T commissioning evidence: no transformer differential schemes configured.")
                    for item in transformer_87t_statuses:
                        lines.append(
                            f"Transformer 87T {item.scheme_id}: association {item.association_status}; "
                            f"live evidence {item.live_evidence_status}; commissioning approval {item.approval_status}; "
                            "protection execution NOT AUTHORIZED."
                        )
                        for diagnostic in tuple(item.association_diagnostics) + tuple(item.live_evidence_diagnostics):
                            lines.append(f"  87T evidence diagnostic: {diagnostic}")
            else:
                lines.append("Transformer 87T commissioning evidence: read contract not exposed.")
            if dependency_registry is not None:
                for element_id, descriptor in sorted(dependency_registry.descriptors.items()):
                    descriptor_diagnostics = tuple(
                        str(item).strip()
                        for item in getattr(descriptor, "diagnostics", ())
                        if str(item).strip()
                    )
                    if getattr(descriptor, "complete", False) and not descriptor_diagnostics:
                        continue
                    function_code = str(getattr(descriptor, "function_code", "unknown"))
                    lines.append(
                        f"Dependency {element_id} / ANSI {function_code}: "
                        + ("COMPLETE" if descriptor.complete else "INCOMPLETE")
                    )
                    for detail in descriptor_diagnostics:
                        message = f"Dependency diagnostic · {element_id} / ANSI {function_code}: {detail}"
                        lines.append(message)
                        mapped_configurations = configurations_by_element_id.get(
                            str(element_id), ()
                        )
                        mapped_relays = relay_by_element_id.get(str(element_id), ())
                        if (
                            len(mapped_configurations) == 1
                            and len(mapped_relays) == 1
                            and str(mapped_configurations[0].function_code) == function_code
                            and mapped_relays[0] in relay_ids
                        ):
                            diagnostic_targets.append((
                                message,
                                {
                                    "kind": "dependency",
                                    "relay_id": mapped_relays[0],
                                    "selection_identity": f"{mapped_relays[0]}:element:{element_id}:function",
                                    "element_id": str(element_id),
                                    "function_code": function_code,
                                    "diagnostic": detail,
                                },
                            ))
                registry_diagnostics = tuple(
                    str(item).strip()
                    for item in getattr(dependency_registry, "diagnostics", ())
                    if str(item).strip()
                )
                for detail in registry_diagnostics:
                    lines.append(f"Registry diagnostic (not directly navigable): {detail}")
            if unconfigured:
                lines.append(
                    "Relays without a function configuration: " + ", ".join(unconfigured)
                )

            recent = self._application.read_protection_execution_audit(
                project_id=scope[0], limit=500
            )
            if not recent:
                lines.append("Execution audit: no durable Protection cycle is recorded for this project.")
            else:
                cycle_id = recent[0].cycle_id
                records = self._application.read_protection_execution_audit_cycle(
                    project_id=scope[0], cycle_id=cycle_id
                )
                outcomes = tuple(
                    record for record in records
                    if record.record_type == "ELEMENT_CYCLE_OUTCOME"
                )
                lines.append(f"Latest durable cycle: {cycle_id}")
                if not outcomes:
                    lines.append("The latest cycle contains no per-element outcome records.")
                else:
                    lines.append("Per-element outcomes (read-only):")
                    for record in outcomes:
                        payload = record.payload or {}
                        element_id = record.element_id or record.record_key or "unknown element"
                        function_code = payload.get("function_code") or record.function_code or "unknown"
                        status = record.status or "unknown"
                        category = payload.get("failure_category", "none")
                        details = tuple(payload.get("diagnostics", ()))
                        if not details:
                            abort_reason = payload.get("cycle_abort_reason")
                            if abort_reason and abort_reason != "not_applicable":
                                details = (str(abort_reason),)
                        detail_text = "; ".join(str(item) for item in details if item)[:400]
                        line = f"{element_id} · ANSI {function_code}: {status} [{category}]"
                        if detail_text:
                            line += f" — {detail_text}"
                        lines.append(line)
                        mapped_relays = relay_by_element_id.get(str(element_id), ())
                        record_generation = getattr(record, "activation_generation", None)
                        if (
                            len(mapped_relays) == 1
                            and isinstance(record_generation, int)
                            and not isinstance(record_generation, bool)
                            and record_generation == scope[1]
                        ):
                            relay_id = mapped_relays[0]
                            diagnostic_targets.append((
                                line,
                                {
                                    "kind": "outcome",
                                    "relay_id": relay_id,
                                    "selection_identity": f"{relay_id}:element:{element_id}:function",
                                    "element_id": str(element_id),
                                    "function_code": str(function_code),
                                    "cycle_id": str(cycle_id),
                                },
                            ))
            if not _project_scope_is_current(self._application, scope):
                return
            self._runtime_restore.setText(runtime_text)
            self._summary.setText("\n".join(lines))
            self._targets.clear()
            routed_entries = []
            for message, target in diagnostic_targets:
                routed_target = {
                    **target,
                    "workspace_id": "protection",
                    "message": message,
                    "project_id": scope[0],
                    "activation_generation": scope[1],
                }
                routed_entries.append(routed_target)
                item = QListWidgetItem(message)
                item.setData(Qt.ItemDataRole.UserRole, routed_target)
                item.setToolTip("Select this exact relay or Protection function in the Inspector.")
                self._targets.addItem(item)
            if callable(self._diagnostic_sink):
                self._diagnostic_sink("protection", tuple(routed_entries))
        except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
            if _project_scope_is_current(self._application, scope):
                self._summary.setText(
                    f"Protection diagnostics unavailable: {type(exc).__name__}: {exc}"
                )


class ProtectionStatusPanel(QGroupBox):
    """Show project-scoped relay/configuration and decision status."""

    def __init__(
        self,
        *,
        application: Any,
        selection_manager: Any,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__("Protection Status", parent)
        self._application = application
        self._selection_manager = selection_manager
        self._summary = QLabel("Protection status has not been refreshed.", self)
        self._summary.setWordWrap(True)
        self._zoom = QLabel("Canvas zoom: 100%", self)
        self._zoom.setObjectName("ProtectionCanvasZoom")
        self._zoom.setAccessibleName("Protection canvas zoom")
        layout = QVBoxLayout(self)
        layout.addWidget(self._summary)
        layout.addWidget(self._zoom)
        self._selection_manager.selection_changed.connect(self._on_selection_changed)
        self.refresh()

    def set_zoom_level(self, level: float) -> None:
        """Project the canonical Protection canvas scale as a percentage."""
        self._zoom.setText(f"Canvas zoom: {int(round(float(level) * 100.0))}%")

    def _on_selection_changed(self, _selected: Any) -> None:
        self.refresh()

    def dispose(self) -> None:
        try:
            self._selection_manager.selection_changed.disconnect(self._on_selection_changed)
        except (RuntimeError, TypeError):
            pass

    def refresh(self) -> None:
        scope = _active_project_scope(self._application)
        if scope is None:
            self._summary.setText("No active project · Protection is idle.")
            return
        try:
            protection = self._application.read_protection()
            configurations = self._application.read_protection_function_configurations()
            relay_ids = {str(relay.object_id) for relay in protection.relays}
            configured = {str(item.relay_id) for item in configurations} & relay_ids
            trip_requests = 0
            invalid_decisions = 0
            blocked_decisions = 0
            for relay in protection.relays:
                decisions = tuple(getattr(relay, "element_decisions", ()) or ())
                if not decisions:
                    decision = getattr(relay, "decision", None)
                    decisions = (decision,) if decision is not None else ()
                for decision in decisions:
                    trip_requests += int(bool(getattr(decision, "trip_request", False)))
                    invalid_decisions += int(not bool(getattr(decision, "valid", True)))
                    blocked_decisions += int(bool(getattr(decision, "blocked", False)))

            selected = tuple(str(item) for item in (self._selection_manager.selected_ids or ()))
            selected_text = ", ".join(selected[:3]) if selected else "None"
            if len(selected) > 3:
                selected_text += f" (+{len(selected) - 3} more)"
            decision_count = sum(
                len(tuple(getattr(relay, "element_decisions", ()) or ()))
                or int(getattr(relay, "decision", None) is not None)
                for relay in protection.relays
            )
            summary = (
                f"Project: {scope[0]}\n"
                f"Relays: {len(protection.relays)} · Configured: {len(configured)} · "
                f"Not configured: {max(0, len(protection.relays) - len(configured))}\n"
                f"Projected decisions: {decision_count}\n"
                f"Trip requests: {trip_requests} · Invalid: {invalid_decisions} · Blocked: {blocked_decisions}\n"
                f"Selection: {selected_text}"
            )
            if not _project_scope_is_current(self._application, scope):
                return
            self._summary.setText(summary)
        except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
            if _project_scope_is_current(self._application, scope):
                self._summary.setText(f"Protection status unavailable: {type(exc).__name__}: {exc}")


__all__ = ["ProtectionDiagnosticsPanel", "ProtectionStatusPanel"]
