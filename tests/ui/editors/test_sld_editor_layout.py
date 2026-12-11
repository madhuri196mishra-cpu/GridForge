from __future__ import annotations

import pytest

from ui.core.qt import QSplitter, QWidget, Qt
from ui.editors.sld.sld_editor import SLDEditor


@pytest.mark.parametrize("size", ((1024, 768), (1280, 800), (1920, 1080)))
def test_sld_workbench_regions_resize_and_restore_independently_at_supported_window_sizes(qapp, size):
    editor = SLDEditor(
        canvas=QWidget(),
        tool_shelf=QWidget(),
        explorer=QWidget(),
        inspector=QWidget(),
        diagnostics=QWidget(),
    )
    editor.resize(*size)
    editor.show()
    qapp.processEvents()

    body = editor._region_splitters["body"]
    assert isinstance(body, QSplitter)
    assert body.count() == 4
    assert body.widget(0) is editor.region_widget("tool_shelf")
    assert body.widget(1) is editor.region_widget("explorer")
    assert body.widget(2) is editor._region_splitters["center"]
    assert body.widget(3) is editor._region_splitters["sidebar"]

    sizes = body.sizes()
    assert len(sizes) == 4
    assert all(value > 0 for value in sizes)
    assert sizes[2] >= 520  # Canvas minimum drawing width is preserved.
    assert sizes[2] > max(sizes[0], sizes[1], sizes[3])

    for region_id, splitter_index in (
        ("tool_shelf", 0),
        ("explorer", 1),
        ("sidebar", 3),
    ):
        button = editor._panel_buttons[region_id]
        assert button.isChecked()
        button.click()
        qapp.processEvents()
        hidden_sizes = body.sizes()
        assert hidden_sizes[splitter_index] == 0
        assert hidden_sizes[2] >= 520
        assert all(
            hidden_sizes[index] > 0
            for index in range(4)
            if index not in {splitter_index}
        )

        button.click()
        qapp.processEvents()
        restored_sizes = body.sizes()
        assert restored_sizes[splitter_index] > 0
        assert restored_sizes[2] >= 520
        assert button.isChecked()

    editor.close()
    editor.deleteLater()
    qapp.processEvents()


@pytest.mark.parametrize(
    ("splitter_id", "handle_index", "orientation"),
    (
        ("body", 1, Qt.Orientation.Horizontal),
        ("body", 2, Qt.Orientation.Horizontal),
        ("body", 3, Qt.Orientation.Horizontal),
        ("center", 1, Qt.Orientation.Vertical),
        ("sidebar", 1, Qt.Orientation.Vertical),
    ),
)
def test_sld_workbench_splitter_handles_resize_adjacent_regions(
    qapp, splitter_id, handle_index, orientation
):
    editor = SLDEditor(
        canvas=QWidget(),
        tool_shelf=QWidget(),
        explorer=QWidget(),
        inspector=QWidget(),
        diagnostics=QWidget(),
    )
    editor.resize(1600, 1000)
    editor.show()
    editor.set_region_visible("tool_settings", True, user=False)
    editor.set_region_visible("overlay", True, user=False)
    qapp.processEvents()

    splitter = editor._region_splitters[splitter_id]
    assert splitter.orientation() == orientation
    before = splitter.sizes()
    assert len(before) > handle_index
    assert before[handle_index - 1] > 0
    assert before[handle_index] > 0

    handle = splitter.handle(handle_index)
    assert handle is not None
    coordinate = (
        handle.pos().x()
        if orientation == Qt.Orientation.Horizontal
        else handle.pos().y()
    )
    splitter.moveSplitter(coordinate + 24, handle_index)
    qapp.processEvents()

    after = splitter.sizes()
    assert after[handle_index - 1] != before[handle_index - 1]
    assert after[handle_index] != before[handle_index]
    assert all(
        after[index] == before[index]
        for index in range(len(before))
        if index not in {handle_index - 1, handle_index}
    )

    editor.close()
    editor.deleteLater()
    qapp.processEvents()


def test_sld_workbench_restore_preserves_manually_resized_panel_widths(qapp):
    editor = SLDEditor(
        canvas=QWidget(),
        tool_shelf=QWidget(),
        explorer=QWidget(),
        inspector=QWidget(),
        diagnostics=QWidget(),
    )
    editor.resize(1600, 1000)
    editor.show()
    qapp.processEvents()

    body = editor._region_splitters["body"]
    body.setSizes([84, 320, 820, 360])
    qapp.processEvents()
    before = body.sizes()
    assert before[0] > 0 and before[1] > 0 and before[3] > 0

    explorer_button = editor._panel_buttons["explorer"]
    explorer_button.click()
    qapp.processEvents()
    assert body.sizes()[1] == 0

    explorer_button.click()
    qapp.processEvents()
    restored = body.sizes()
    assert abs(restored[0] - before[0]) <= 2
    assert abs(restored[1] - before[1]) <= 2
    assert abs(restored[3] - before[3]) <= 2
    assert restored[2] >= 520

    editor.close()
    editor.deleteLater()
    qapp.processEvents()
