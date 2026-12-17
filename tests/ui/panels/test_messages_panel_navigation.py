from __future__ import annotations

import os

import pytest

from core.model import EndpointReference
from ui.core.qt import QApplication, Qt
from ui.panels.messages_panel import MessagesPanelWidget


@pytest.fixture(scope="module")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    return app if app is not None else QApplication([])


class RecordingSelectionManager:
    def __init__(self):
        self.calls = []

    def select_single(self, identity, *, domain="default"):
        self.calls.append((identity, domain))


def test_messages_panel_selects_resolved_bus_node_after_exact_attachment_locator(qapp):
    manager = RecordingSelectionManager()
    endpoint = EndpointReference.bus("BUS-021", "attachment-3")
    located = []
    panel = MessagesPanelWidget()
    panel.bind_diagnostic_navigation(
        manager,
        lambda identity, domain: (
            located.append((identity, domain)) or (identity.object_id, "node")
        ),
    )

    panel.append_targeted_diagnostic(
        "PT/CVT shunt attachment failed.",
        endpoint,
        "bus_attachment",
    )
    panel._navigate_diagnostic(panel._list.item(0))

    assert located == [(endpoint, "bus_attachment")]
    assert manager.calls == [("BUS-021", "node")]


def test_messages_panel_keeps_existing_boolean_locator_contract(qapp):
    manager = RecordingSelectionManager()
    panel = MessagesPanelWidget()
    panel.bind_diagnostic_navigation(manager, lambda _identity, _domain: True)
    panel.append_targeted_diagnostic("Terminal diagnostic.", "PT-010", "terminal")

    panel._navigate_diagnostic(panel._list.item(0))

    assert manager.calls == [("PT-010", "terminal")]


def test_messages_panel_does_not_select_when_locator_cannot_resolve_target(qapp):
    manager = RecordingSelectionManager()
    panel = MessagesPanelWidget()
    panel.bind_diagnostic_navigation(manager, lambda _identity, _domain: False)
    panel.append_targeted_diagnostic(
        "Stale Bus attachment diagnostic.",
        EndpointReference.bus("BUS-021", "attachment-3"),
        "bus_attachment",
    )

    panel._navigate_diagnostic(panel._list.item(0))

    assert manager.calls == []
    assert "no longer visible" in panel._events[-1]
