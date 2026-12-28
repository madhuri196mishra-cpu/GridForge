"""Regression coverage for identity-bearing DraftNetwork commit diagnostics."""

from types import SimpleNamespace

import ui.panels.default_panels as default_panels


class _DiagnosticItem:
    def __init__(self, message):
        self.message = message
        self.data_values = {}
        self.tooltip = ""

    def setData(self, role, value):
        self.data_values[role] = value

    def setToolTip(self, value):
        self.tooltip = value

    def data(self, role):
        return self.data_values.get(role)


class _DiagnosticList:
    def __init__(self):
        self.items = []
        self.visible = False

    def clear(self):
        self.items.clear()

    def addItem(self, item):
        self.items.append(item)

    def setVisible(self, value):
        self.visible = bool(value)

    def count(self):
        return len(self.items)


def _draft():
    return {
        "equipment": [{
            "draft_id": "draft-breaker-17",
            "equipment_type": "breaker",
            "display_name": "Breaker 17",
            "required_connection_terminals": ("A", "B"),
        }],
        "connections": [{
            "source": {
                "kind": "terminal",
                "scope": "draft",
                "object_id": "draft-breaker-17",
                "equipment_type": "breaker",
                "terminal_role": "A",
            },
            "target": {"kind": "junction", "object_id": "junction-1"},
        }],
    }


def test_required_terminal_diagnostics_retain_stable_equipment_and_role():
    diagnostics = default_panels.PropertiesPanelWidget._draft_required_connection_errors(_draft())

    assert len(diagnostics) == 1
    assert diagnostics[0]["object_id"] == "draft-breaker-17"
    assert diagnostics[0]["terminal_role"] == "B"
    assert diagnostics[0]["domain"] == "terminal"
    assert "terminal 'B' is not connected" in diagnostics[0]["message"]


def test_required_terminal_diagnostic_uses_exact_draft_marker_identity(monkeypatch):
    monkeypatch.setattr(default_panels, "QListWidgetItem", _DiagnosticItem)
    diagnostic_list = _DiagnosticList()
    panel = SimpleNamespace(_commit_diagnostics=diagnostic_list)

    default_panels.PropertiesPanelWidget._show_commit_diagnostics(
        panel,
        ({
            "message": "Breaker 17 — terminal B is not connected",
            "object_id": "draft-breaker-17",
            "terminal_role": "B",
            "domain": "terminal",
        },),
    )

    assert diagnostic_list.visible is True
    assert diagnostic_list.items[0].data(33) == (
        "draft-breaker-17", "DRAFT_TERMINAL", "B"
    )
    assert diagnostic_list.items[0].data(34) == "terminal"


def test_required_terminal_diagnostic_selects_through_terminal_domain(monkeypatch):
    monkeypatch.setattr(default_panels, "QListWidgetItem", _DiagnosticItem)
    selected = []
    diagnostic_list = _DiagnosticList()
    panel = SimpleNamespace(
        _commit_diagnostics=diagnostic_list,
        _sld_selection_manager=SimpleNamespace(
            select_single=lambda identity, domain="default": selected.append((identity, domain))
        ),
        _validation_label=None,
    )
    default_panels.PropertiesPanelWidget._show_commit_diagnostics(
        panel,
        ({
            "message": "Breaker 17 — terminal B is not connected",
            "object_id": "draft-breaker-17",
            "terminal_role": "B",
            "domain": "terminal",
        },),
    )

    default_panels.PropertiesPanelWidget._navigate_commit_diagnostic(
        panel, diagnostic_list.items[0]
    )

    assert selected == [(
        ("draft-breaker-17", "DRAFT_TERMINAL", "B"), "terminal"
    )]


def test_typed_diagnostic_selection_validates_snapshot_and_focuses_canvas(monkeypatch):
    from core.application.draft.diagnostics import DraftValidationDiagnostic
    from ui.core.qt import Qt

    monkeypatch.setattr(default_panels, "QListWidgetItem", _DiagnosticItem)
    selected = []
    located = []
    diagnostic_list = _DiagnosticList()
    current_draft = SimpleNamespace(
        snapshot_id="snapshot-1",
        revision=7,
        project_id="project-1",
        activation_generation=2,
    )
    panel = SimpleNamespace(
        _commit_diagnostics=diagnostic_list,
        _validation_label=None,
        _application=SimpleNamespace(
            presentation=SimpleNamespace(document_id="document-1"),
            draft_network=current_draft,
        ),
        _sld_selection_manager=SimpleNamespace(
            select_single=lambda identity, domain="default": selected.append((identity, domain))
        ),
        _diagnostic_locator=lambda identity, domain: located.append((identity, domain)) or True,
    )
    diagnostic = DraftValidationDiagnostic(
        code="terminal.required_missing",
        message="Breaker 17 terminal B is not connected.",
        document_id="document-1",
        project_id="project-1",
        activation_generation=2,
        draft_revision=7,
        snapshot_id="snapshot-1",
        equipment_id="draft-breaker-17",
        endpoint_scope="draft",
        endpoint_kind="terminal",
        terminal_role="B",
        target_kind="terminal",
        corrective_action="Connect terminal B.",
    )

    default_panels.PropertiesPanelWidget._show_commit_diagnostics(panel, (diagnostic,))
    default_panels.PropertiesPanelWidget._navigate_commit_diagnostic(
        panel, diagnostic_list.items[0]
    )

    assert diagnostic_list.visible is True
    assert diagnostic_list.items[0].data(Qt.ItemDataRole.UserRole) is diagnostic
    expected = (("draft-breaker-17", "DRAFT_TERMINAL", "B"), "terminal")
    assert selected == [expected]
    assert located == [expected]


def test_typed_diagnostic_navigation_rejects_stale_draft_revision(monkeypatch):
    from core.application.draft.diagnostics import DraftValidationDiagnostic

    monkeypatch.setattr(default_panels, "QListWidgetItem", _DiagnosticItem)
    selected = []
    diagnostic_list = _DiagnosticList()
    panel = SimpleNamespace(
        _commit_diagnostics=diagnostic_list,
        _validation_label=SimpleNamespace(
            setText=lambda value: setattr(panel._validation_label, "text", value),
            setProperty=lambda *_args: None,
        ),
        _application=SimpleNamespace(
            presentation=SimpleNamespace(document_id="document-1"),
            draft_network=SimpleNamespace(
                snapshot_id="snapshot-2",
                revision=8,
                project_id="project-1",
                activation_generation=2,
            ),
        ),
        _sld_selection_manager=SimpleNamespace(
            select_single=lambda identity, domain="default": selected.append((identity, domain))
        ),
        _diagnostic_locator=None,
    )
    diagnostic = DraftValidationDiagnostic(
        code="terminal.required_missing",
        message="Breaker 17 terminal B is not connected.",
        document_id="document-1",
        project_id="project-1",
        activation_generation=2,
        draft_revision=7,
        snapshot_id="snapshot-1",
        equipment_id="draft-breaker-17",
        endpoint_scope="draft",
        terminal_role="B",
        target_kind="terminal",
    )

    default_panels.PropertiesPanelWidget._show_commit_diagnostics(panel, (diagnostic,))
    default_panels.PropertiesPanelWidget._navigate_commit_diagnostic(
        panel, diagnostic_list.items[0]
    )

    assert selected == []
    assert "older draft revision" in panel._validation_label.text



def test_inspector_apply_action_requires_an_inspectable_editable_parameter():
    from ui.projection.projection_state import EngineeringParameterState

    unavailable = EngineeringParameterState(
        parameter_id="nominal_voltage_kv",
        value=None,
        datatype="float",
        editable=True,
        inspectable=False,
    )
    derived = EngineeringParameterState(
        parameter_id="calculated_impedance",
        value=0.12,
        datatype="float",
        editable=True,
        derived=True,
        inspectable=True,
    )
    read_only = EngineeringParameterState(
        parameter_id="equipment_class",
        value="BUS",
        datatype="string",
        editable=False,
        inspectable=True,
    )
    editable = EngineeringParameterState(
        parameter_id="nominal_voltage_kv",
        value=11.0,
        unit="kV",
        datatype="float",
        editable=True,
        inspectable=True,
    )

    can_apply = default_panels.PropertiesPanelWidget._has_applicable_parameter_edits

    assert can_apply((unavailable,)) is False
    assert can_apply((derived,)) is False
    assert can_apply((read_only,)) is False
    assert can_apply((unavailable, derived, read_only, editable)) is True
