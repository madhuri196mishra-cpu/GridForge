from __future__ import annotations

from types import SimpleNamespace

from core.application.events import InstrumentationWiringChanged, ProjectClosed, ProjectLoaded, ProjectTransitionFailed
from ui.core.qt import QApplication, QEvent, QMouseEvent, QPointF, Qt
from ui.panels.voltage_transformer_secondary_circuit_panel import (
    PTCVTSecondarySchematic,
    VoltageTransformerSecondaryCircuitPanel,
)


def _application() -> QApplication:
    app = QApplication.instance()
    return app if app is not None else QApplication([])


def _click(widget: PTCVTSecondarySchematic, x: int, y: int) -> None:
    event = QMouseEvent(
        QEvent.Type.MouseButtonPress,
        QPointF(x, y),
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    widget.mousePressEvent(event)


def test_ptcvt_schematic_click_selects_exact_physical_hop_and_publishes_detail():
    _application()
    schematic = PTCVTSecondarySchematic()
    selected = []
    schematic.on_selection_changed = selected.append
    schematic.describe_selection = lambda: "Physical hop HOP-17 · carrier CORE-3 · PT/X1 → TB-4/1"
    schematic._register_hit(20, 30, 180, 22, "hop", "HOP-17")

    _click(schematic, 40, 40)

    assert schematic._selected == ("hop", "HOP-17")
    assert selected[-1] == "Physical hop HOP-17 · carrier CORE-3 · PT/X1 → TB-4/1"


def test_ptcvt_inventory_refresh_clears_stale_hop_selection_and_hit_regions():
    _application()
    schematic = PTCVTSecondarySchematic()
    selected = []
    schematic.on_selection_changed = selected.append
    schematic._register_hit(20, 30, 180, 22, "hop", "OLD-HOP")
    schematic._selected = ("hop", "OLD-HOP")

    schematic.set_circuit(
        {"id": "NEW-CIRCUIT", "transformer_id": "CVT-2", "phase": "B"},
        object(),
        "CVT",
    )

    assert schematic._selected is None
    assert schematic._hit_regions == []
    assert selected[-1].startswith("Select a winding terminal")
    assert schematic._record["id"] == "NEW-CIRCUIT"
    assert schematic._kind == "CVT"


def test_ptcvt_empty_inventory_projection_clears_selection_before_repaint():
    _application()
    schematic = PTCVTSecondarySchematic()
    schematic._register_hit(20, 30, 180, 22, "hop", "STALE-HOP")
    schematic._selected = ("hop", "STALE-HOP")

    schematic.set_circuit({}, None, "PT")

    assert schematic._selected is None
    assert schematic._hit_regions == []
    assert schematic._record == {}
    assert schematic._inventory is None


def test_ptcvt_diagnostic_findings_resolve_to_their_exact_accessory_records():
    from types import SimpleNamespace

    _application()
    schematic = PTCVTSecondarySchematic()
    schematic._record = {
        "id": "CVT-CIRCUIT-1",
        "fuse_accessory_id": "FUSE-1",
        "earth_accessory_id": "EARTH-1",
        "a_carrier_ids": (),
        "b_carrier_ids": (),
    }
    schematic._inventory = SimpleNamespace(
        cores=(),
        panel_wires=(),
        connection_hops=(),
        terminal_accessories=(),
        voltage_transformer_secondary_diagnostics=(
            SimpleNamespace(
                circuit_id="CVT-CIRCUIT-1",
                status="INVALID",
                findings=(
                    SimpleNamespace(
                        code="PTCVT_FUSE_OPEN",
                        target_kind="accessory",
                        target_id="FUSE-1",
                    ),
                    SimpleNamespace(
                        code="PTCVT_PE_BOND_OPEN",
                        target_kind="accessory",
                        target_id="EARTH-1",
                    ),
                ),
            ),
        ),
    )

    targets = schematic._diagnostic_targets()

    assert targets == (
        ("PTCVT_FUSE_OPEN", "accessory", "FUSE-1"),
        ("PTCVT_PE_BOND_OPEN", "accessory", "EARTH-1"),
    )



class _EventBus:
    def __init__(self):
        self.handlers = []

    def subscribe(self, event_type, handler):
        self.handlers.append((event_type, handler))

    def unsubscribe(self, event_type, handler):
        self.handlers.remove((event_type, handler))

    def publish(self, event):
        for event_type, handler in tuple(self.handlers):
            if isinstance(event, event_type):
                handler(event)


def _secondary_record():
    return {
        "id": "CVT-CIRCUIT-1",
        "transformer_id": "CVT-2",
        "transformer_kind": "CVT",
        "phase": "B",
        "state": "IN_SERVICE",
        "fused_leg": "A",
        "a_carrier_ids": (),
        "b_carrier_ids": (),
        "a_destination_terminal_point_id": "",
        "b_destination_terminal_point_id": "",
        "fuse_accessory_id": "FUSE-1",
        "fuse_input_terminal_point_id": "",
        "fuse_output_terminal_point_id": "",
        "earth_accessory_id": "EARTH-1",
        "earth_secondary_terminal_point_id": "",
        "earth_pe_terminal_point_id": "",
    }


def _inventory(record=None, accessories=()):
    return SimpleNamespace(
        cores=(),
        panel_wires=(),
        terminal_points=(),
        terminal_blocks=(),
        terminal_accessories=tuple(accessories),
        connection_hops=(),
        voltage_transformer_secondary_circuits=(
            (record,) if record is not None else ()
        ),
    )


def _bound_panel(inventory_provider):
    _application()
    bus = _EventBus()
    app = SimpleNamespace(
        event_bus=bus,
        project_lifecycle=SimpleNamespace(
            state="ACTIVE",
            context=SimpleNamespace(project_id="project-1"),
            activation_generation=1,
        ),
        read_instrumentation_wiring=inventory_provider,
        add_instrumentation_wiring_record=lambda *args, **kwargs: None,
        update_instrumentation_wiring_record=lambda *args, **kwargs: None,
    )
    panel = VoltageTransformerSecondaryCircuitPanel()
    panel._target_id = "CVT-2"
    panel._target_kind = "CVT"
    panel.bind_application(app)
    if panel._selector.count() > 1:
        panel._selector.setCurrentIndex(1)
    return panel, bus


def _wiring_changed():
    return InstrumentationWiringChanged(
        operation="execute",
        project_id="project-1",
        activation_generation=1,
        changed_collections=("terminal_accessories", "connection_hops"),
    )


def test_application_wiring_event_refreshes_selected_accessory_against_new_inventory():
    current = {
        "value": _inventory(
            _secondary_record(),
            accessories=({"id": "FUSE-1", "kind": "FUSE_LINK", "state": "CLOSED"},),
        )
    }
    panel, bus = _bound_panel(lambda: current["value"])
    panel._schematic._selected = ("accessory", "FUSE-1")
    panel._schematic_detail.setText("Old fuse inventory detail")

    current["value"] = _inventory(_secondary_record(), accessories=())
    bus.publish(_wiring_changed())

    assert panel._schematic._selected is None
    assert "Select a winding terminal" in panel._schematic_detail.text()
    assert panel._schematic._inventory is current["value"]
    panel.dispose()


def test_application_wiring_event_clears_removed_circuit_and_old_hop_inspector():
    current = {"value": _inventory(_secondary_record())}
    panel, bus = _bound_panel(lambda: current["value"])
    panel._schematic._selected = ("hop", "HOP-OLD")
    panel._schematic_detail.setText("Old hop detail")

    current["value"] = _inventory(record=None)
    bus.publish(_wiring_changed())

    assert panel._schematic._record == {}
    assert panel._schematic._selected is None
    assert "Select a winding terminal" in panel._schematic_detail.text()
    assert panel._editing_id is None
    panel.dispose()

def test_wiring_event_invalidates_selected_hop_before_refresh_begins():
    panel, _bus = _bound_panel(lambda: _inventory(_secondary_record()))
    panel._schematic._selected = ("hop", "HOP-OLD")
    panel._schematic._register_hit(10, 10, 100, 20, "hop", "HOP-OLD")
    observed = []

    def observe_refresh():
        observed.append((
            panel._schematic._selected,
            tuple(panel._schematic._hit_regions),
            panel._schematic_detail.text(),
        ))

    panel._refresh = observe_refresh
    panel._handle_wiring_changed(_wiring_changed())

    assert observed
    assert observed[0][0] is None
    assert observed[0][1] == ()
    assert "refreshing" in observed[0][2].lower()
    panel.dispose()



def test_undo_and_redo_wiring_events_refresh_only_the_active_project_generation():
    current = {"value": _inventory(_secondary_record())}
    panel, bus = _bound_panel(lambda: current["value"])
    panel._schematic._selected = ("hop", "HOP-UNDO")
    current["value"] = _inventory(record=None)

    bus.publish(InstrumentationWiringChanged(
        operation="undo",
        project_id="project-1",
        activation_generation=1,
        changed_collections=("voltage_transformer_secondary_circuits",),
    ))
    assert panel._schematic._record == {}
    assert panel._schematic._selected is None

    current["value"] = _inventory(_secondary_record())
    bus.publish(InstrumentationWiringChanged(
        operation="redo",
        project_id="project-1",
        activation_generation=1,
        changed_collections=("voltage_transformer_secondary_circuits",),
    ))
    assert panel._schematic._record["id"] == "CVT-CIRCUIT-1"
    panel.dispose()


def test_stale_prior_project_generation_wiring_event_is_ignored():
    current = {"value": _inventory(_secondary_record())}
    panel, bus = _bound_panel(lambda: current["value"])
    panel._schematic._selected = ("hop", "CURRENT-HOP")
    panel._schematic_detail.setText("Current generation selection")
    before = panel._schematic._selected

    bus.publish(InstrumentationWiringChanged(
        operation="undo",
        project_id="project-1",
        activation_generation=2,
        changed_collections=("connection_hops",),
    ))

    assert panel._schematic._selected == before
    assert panel._schematic_detail.text() == "Current generation selection"
    panel.dispose()


def test_project_loaded_discards_previous_generation_inspector_before_refresh():
    current = {"value": _inventory(_secondary_record())}
    panel, bus = _bound_panel(lambda: current["value"])
    panel._schematic._selected = ("hop", "OLD-PROJECT-HOP")
    panel._schematic_detail.setText("Old project detail")
    panel._application.project_lifecycle.context.project_id = "project-2"
    panel._application.project_lifecycle.activation_generation = 2

    bus.publish(ProjectLoaded(metadata={"project_id": "project-2", "operation": "load"}))

    assert panel._target_id is None
    assert panel._target_kind is None
    assert panel._records == {}
    assert panel._inventory is None
    assert panel._schematic._selected is None
    assert panel._schematic._record == {}
    assert not panel.isVisible()

    # Even when the new project reuses the same equipment ID, it must be
    # rebound only after a fresh canonical selection projection arrives.
    from types import SimpleNamespace
    panel.set_target(SimpleNamespace(
        identity_kind="element",
        display_type="CVT",
        attributes={},
        object_id="CVT-2",
    ))
    assert panel._target_id == "CVT-2"
    if panel._selector.count() > 1:
        panel._selector.setCurrentIndex(1)
    assert panel._schematic._record["id"] == "CVT-CIRCUIT-1"
    panel.dispose()


def test_project_closed_clears_target_and_all_project_scoped_inspector_records():
    panel, bus = _bound_panel(lambda: _inventory(_secondary_record()))
    panel._schematic._selected = ("hop", "OLD-PROJECT-HOP")
    panel._schematic_detail.setText("Old project detail")

    bus.publish(ProjectClosed(metadata={"project_id": "project-1", "operation": "close"}))

    assert panel._target_id is None
    assert panel._target_kind is None
    assert panel._records == {}
    assert panel._inventory is None
    assert panel._schematic._selected is None
    assert not panel.isVisible()
    panel.dispose()



def test_wiring_event_contract_accepts_every_canonical_inventory_collection():
    event = InstrumentationWiringChanged(
        operation="execute",
        project_id="project-1",
        activation_generation=1,
        changed_collections=(
            "cables", "cores", "panel_wires", "signals", "signal_bindings",
            "connection_hops", "tag_policy", "terminal_blocks",
            "terminal_points", "terminal_accessories", "endpoint_bindings",
            "ct_secondary_circuits", "voltage_transformer_secondary_circuits",
        ),
    )

    assert event.payload["changed_collections"] == (
        "cables", "cores", "panel_wires", "signals", "signal_bindings",
        "connection_hops", "tag_policy", "terminal_blocks",
        "terminal_points", "terminal_accessories", "endpoint_bindings",
        "ct_secondary_circuits", "voltage_transformer_secondary_circuits",
    )



def test_failed_project_activation_with_complete_rollback_restores_previous_inspector_inventory():
    current = {"value": _inventory(_secondary_record())}
    panel, bus = _bound_panel(lambda: current["value"])
    panel._schematic._selected = ("hop", "PREVIOUS-PROJECT-HOP")
    lifecycle = panel._application.project_lifecycle

    bus.publish(ProjectTransitionFailed(metadata={
        "operation": "open_project",
        "project_id": "project-1",
        "activation_generation": 1,
        "lifecycle_state": "ACTIVE",
        "rollback_complete": True,
        "failure_type": "ValueError",
    }))

    assert lifecycle.state == "ACTIVE"
    assert lifecycle.context.project_id == "project-1"
    assert panel._target_id == "CVT-2"
    assert panel._schematic._record["id"] == "CVT-CIRCUIT-1"
    assert panel._schematic._selected is None
    assert panel._schematic._inventory is current["value"]
    panel.dispose()


def test_failed_project_activation_with_incomplete_rollback_disables_inspector():
    panel, bus = _bound_panel(lambda: _inventory(_secondary_record()))
    lifecycle = panel._application.project_lifecycle
    lifecycle.state = "ROLLBACK_FAILED"
    lifecycle.context = None

    bus.publish(ProjectTransitionFailed(metadata={
        "operation": "open_project",
        "project_id": None,
        "activation_generation": 1,
        "lifecycle_state": "ROLLBACK_FAILED",
        "rollback_complete": False,
        "failure_type": "RuntimeError",
    }))

    assert panel._target_id is None
    assert panel._target_kind is None
    assert panel._records == {}
    assert panel._inventory is None
    assert panel._schematic._selected is None
    assert not panel.isVisible()
    assert "rollback is incomplete" in panel._status.text().lower()
    panel.dispose()


def test_failed_transition_notification_with_wrong_restored_generation_fails_closed():
    panel, bus = _bound_panel(lambda: _inventory(_secondary_record()))

    bus.publish(ProjectTransitionFailed(metadata={
        "operation": "open_project",
        "project_id": "project-1",
        "activation_generation": 99,
        "lifecycle_state": "ACTIVE",
        "rollback_complete": True,
        "failure_type": "ValueError",
    }))

    assert panel._target_id is None
    assert panel._records == {}
    assert panel._inventory is None
    assert not panel.isVisible()
    assert "identity could not be verified" in panel._status.text().lower()
    panel.dispose()


def test_project_transition_failed_event_exposes_rollback_state_metadata():
    event = ProjectTransitionFailed(metadata={
        "operation": "open_project",
        "project_id": "project-1",
        "activation_generation": 4,
        "lifecycle_state": "ACTIVE",
        "rollback_complete": True,
        "failure_type": "ValueError",
    })

    assert event.event_type == "project.transition_failed"
    assert event.payload["project_id"] == "project-1"
    assert event.payload["activation_generation"] == 4
    assert event.payload["rollback_complete"] is True
