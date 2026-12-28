from __future__ import annotations

from types import SimpleNamespace

from ui.core.qt import QApplication, Qt
from ui.control.control_explorer import ControlExplorer


def _read_model(project_id: str = "project-1"):
    return SimpleNamespace(
        project_id=project_id,
        program_id="ladder-main",
        rungs=(
            SimpleNamespace(rung_id="rung-2", order=1, component_ids=("coil-1",)),
            SimpleNamespace(rung_id="rung-1", order=0, component_ids=("contact-1",)),
        ),
        components=(
            SimpleNamespace(component_id="coil-1", component_type="coil", position=0),
            SimpleNamespace(component_id="contact-1", component_type="normally_open_contact", position=0),
            SimpleNamespace(component_id="orphan-1", component_type="timer", position=None),
        ),
    )


def test_control_explorer_projects_project_program_rung_and_component_hierarchy():
    app = QApplication.instance() or QApplication([])
    explorer = ControlExplorer()
    explorer.refresh(_read_model())

    assert explorer.topLevelItemCount() == 1
    project = explorer.topLevelItem(0)
    assert project.text(0) == "Project · project-1"
    program = project.child(0)
    assert program.text(0) == "Ladder Program · ladder-main"
    assert program.child(0).text(0) == "Rung 1"
    assert program.child(0).child(0).data(0, Qt.ItemDataRole.UserRole) == ("component", "contact-1")
    assert program.child(2).text(0) == "Unassigned components"
    assert app is not None


def test_control_explorer_selection_emits_only_engineering_object_identity():
    app = QApplication.instance() or QApplication([])
    explorer = ControlExplorer()
    requested = []
    explorer.selection_requested.connect(lambda kind, identity: requested.append((kind, identity)))
    explorer.refresh(_read_model())

    rung = explorer.topLevelItem(0).child(0).child(0)
    explorer.setCurrentItem(rung)
    assert requested == [("rung", "rung-1")]

    explorer.select_identity("component", "contact-1")
    assert requested == [("rung", "rung-1")]
    assert explorer.selected_identity == ("component", "contact-1")
    assert app is not None


def test_control_explorer_does_not_retain_selection_across_project_switch():
    app = QApplication.instance() or QApplication([])
    explorer = ControlExplorer()
    explorer.refresh(_read_model("project-1"))
    explorer.select_identity("component", "contact-1")

    explorer.refresh(_read_model("project-2"))

    assert explorer.selected_identity is None
    assert explorer._project_id == "project-2"
    assert app is not None



def test_control_explorer_does_not_retain_selection_across_program_switch():
    app = QApplication.instance() or QApplication([])
    explorer = ControlExplorer()
    model = _read_model("project-1")
    explorer.refresh(model)
    explorer.select_identity("component", "contact-1")

    model.program_id = "ladder-secondary"
    explorer.refresh(model)

    assert explorer.selected_identity is None
    assert explorer._program_id == "ladder-secondary"
    assert app is not None
