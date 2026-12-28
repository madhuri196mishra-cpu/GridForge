from __future__ import annotations

from types import SimpleNamespace

import pytest

from ui.canvas.canvas_composition import CanvasComposition


def test_canvas_composition_retries_only_failed_disposal_steps() -> None:
    calls: dict[str, int] = {}

    def operation(name: str, *, fail_first: bool = False):
        def run() -> None:
            calls[name] = calls.get(name, 0) + 1
            if fail_first and calls[name] == 1:
                raise RuntimeError(f"{name} cleanup failed")
        return run

    composition = object.__new__(CanvasComposition)
    composition._disposed = False
    composition._dispose_pending_steps = None
    composition._presentation_refresh_callback = object()
    composition.draft_sld_projection = None
    composition.sld_inspector = None
    composition.interaction_manager = SimpleNamespace(
        tool_manager=SimpleNamespace(cancel=operation("tool_cancel")),
        dispose=operation("interaction_dispose"),
    )
    composition.route_edit_controller = SimpleNamespace(cancel=operation("route_cancel"))
    composition.selection_manager = SimpleNamespace(clear=operation("selection_clear"))
    composition.preview_layer = SimpleNamespace(
        clear=operation("preview_clear"),
        dispose=operation("preview_dispose"),
    )
    composition.sld_controller = SimpleNamespace(
        unbind_presentation_refresh_handler=operation("presentation_unbind"),
    )
    composition.sld_canvas_render_system = SimpleNamespace(dispose=operation("renderer_dispose"))
    composition.surface = SimpleNamespace(
        dispose_comparison_viewport=operation("comparison_dispose"),
        detach_navigation_listener=operation("navigation_detach", fail_first=True),
        reset_document_state=operation("surface_reset"),
        _composition=composition,
    )
    composition.selection_projection = SimpleNamespace(dispose=operation("selection_projection_dispose"))
    composition.navigation_controller = SimpleNamespace(dispose=operation("navigation_dispose"))
    composition.snap_system = SimpleNamespace(dispose=operation("snap_dispose"))
    composition.view = SimpleNamespace(dispose=operation("view_dispose"))

    with pytest.raises(BaseExceptionGroup, match="failed cleanup steps remain retryable"):
        composition.dispose()

    assert composition._disposed is False
    assert [label for label, _operation in composition._dispose_pending_steps] == [
        "surface zoom observer"
    ]
    first_pass = dict(calls)

    composition.dispose()

    assert composition._disposed is True
    assert composition.surface._composition is None
    assert calls["navigation_detach"] == 2
    assert all(
        calls[name] == count
        for name, count in first_pass.items()
        if name != "navigation_detach"
    )
    assert composition._dispose_pending_steps == []
