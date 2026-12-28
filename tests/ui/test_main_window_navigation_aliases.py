from __future__ import annotations

from ui.core.qt import QWidget
from ui.main_window import MainWindow


def test_engineering_navigation_alias_keeps_canonical_workspace_context(qapp):
    window = MainWindow(central_surface=QWidget())
    activated: list[str] = []
    window.configure_engineering_chrome(
        (
            ("project", "Project"),
            ("sld", "SLD"),
            ("control", "Control"),
            ("studies", "Studies"),
            ("libraries", "Libraries"),
            ("reports", "Reports"),
        ),
        activate_workspace=activated.append,
        active_workspace_id="sld",
        navigation_workspace_ids={
            "project": "sld",
            "libraries": "sld",
            "studies": "study",
            "reports": "study",
        },
    )

    window._workspace_actions["project"].trigger()

    assert activated == ["project"]
    assert window._active_workspace_id == "sld"
    assert window._workspace_actions["project"].isChecked()
    assert not window._workspace_actions["sld"].isChecked()

    # Routine status refreshes for the hosted SLD editor must not discard the
    # focused Project destination or move contextual actions to another editor.
    window.refresh_engineering_chrome(
        project_name="Plant",
        revision=4,
        dirty=False,
        active_workspace_id="sld",
    )
    assert window._workspace_actions["project"].isChecked()
    assert window._active_workspace_id == "sld"

    window._workspace_actions["libraries"].trigger()
    assert activated == ["project", "libraries"]
    assert window._active_workspace_id == "sld"
    assert window._workspace_actions["libraries"].isChecked()
    window.refresh_engineering_chrome(
        project_name="Plant",
        revision=4,
        dirty=False,
        active_workspace_id="sld",
    )
    assert window._workspace_actions["libraries"].isChecked()

    window._workspace_actions["reports"].trigger()
    assert activated == ["project", "libraries", "reports"]
    assert window._active_workspace_id == "study"
    assert window._workspace_actions["reports"].isChecked()

    # The Studies and Reports surfaces share the canonical Study editor; the
    # most recently selected shell destination remains stable on refresh.
    window.set_active_workspace("study")
    assert window._workspace_actions["reports"].isChecked()

    window.close()
    window.deleteLater()
