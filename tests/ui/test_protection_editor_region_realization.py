from __future__ import annotations

from ui.core.qt import QWidget
from ui.editors.protection.protection_editor import ProtectionEditor


def test_protection_editor_realizes_diagnostics_and_status_for_late_mount(qapp):
    editor = ProtectionEditor(surface=QWidget())

    diagnostics_region = editor.region_widget("diagnostics")
    status_region = editor.region_widget("status")

    assert diagnostics_region is not None
    assert status_region is not None

    diagnostics_widget = QWidget()
    status_widget = QWidget()
    diagnostics_region.set_widget(diagnostics_widget)
    status_region.set_widget(status_widget)

    assert diagnostics_region.contained_widget is diagnostics_widget
    assert status_region.contained_widget is status_widget


def test_protection_editor_keeps_initial_diagnostics_and_status_widgets(qapp):
    diagnostics_widget = QWidget()
    status_widget = QWidget()
    editor = ProtectionEditor(
        surface=QWidget(),
        diagnostics=diagnostics_widget,
        status=status_widget,
    )

    assert editor.region_widget("diagnostics").contained_widget is diagnostics_widget
    assert editor.region_widget("status").contained_widget is status_widget
