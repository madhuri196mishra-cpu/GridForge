from ui.canvas.canvas_hit import CanvasHitKind, CanvasHitTarget


def test_equipment_terminal_hit_preserves_canonical_owner_and_role():
    hit = CanvasHitTarget.terminal(
        ("GEN-1", "terminal_a"),
        "equipment_terminal",
        equipment_id="GEN-1",
        terminal_id="GEN-1:terminal_a",
        terminal_role="terminal_a",
    )

    assert hit.kind is CanvasHitKind.TERMINAL
    assert hit.equipment_id == "GEN-1"
    assert hit.terminal_role == "terminal_a"
    assert hit.terminal_id == "GEN-1:terminal_a"


def test_draft_terminal_hit_preserves_draft_equipment_type():
    hit = CanvasHitTarget.terminal(
        ("draft-1", "DRAFT_TERMINAL", "primary"),
        "draft_equipment_terminal",
        equipment_id="draft-1",
        terminal_id="draft-1:primary",
        terminal_role="primary",
        draft_equipment_type="transformer",
    )

    assert hit.kind is CanvasHitKind.TERMINAL
    assert hit.terminal_kind == "draft_equipment_terminal"
    assert hit.draft_equipment_type == "transformer"


def test_draft_bus_attachment_is_not_misclassified_as_terminal():
    hit = CanvasHitTarget.terminal(
        ("draft-bus-1", "DRAFT_BUS_ATTACHMENT", "attachment-0"),
        "draft_bus_attachment",
        equipment_id="draft-bus-1",
        attachment_id="attachment-0",
        draft_equipment_type="bus",
    )

    assert hit.kind is CanvasHitKind.TERMINAL
    assert hit.terminal_role is None
    assert hit.attachment_id == "attachment-0"


def test_overlapping_distinct_terminals_produce_ambiguous_hit():
    first = CanvasHitTarget.terminal(
        ("GEN-1", "A"),
        "equipment_terminal",
        equipment_id="GEN-1",
        terminal_id="GEN-1:A",
        terminal_role="A",
    )
    second = CanvasHitTarget.terminal(
        ("GEN-2", "A"),
        "equipment_terminal",
        equipment_id="GEN-2",
        terminal_id="GEN-2:A",
        terminal_role="A",
    )

    hit = CanvasHitTarget.ambiguous_terminals((first, second))

    assert hit.kind is CanvasHitKind.AMBIGUOUS_TERMINALS
    assert hit.terminal_candidates == (first, second)


def test_invalid_terminal_identity_fails_closed():
    hit = CanvasHitTarget.terminal(
        ("GEN-1", "A"),
        "equipment_terminal",
        equipment_id="GEN-1",
        terminal_role="A",
    )

    assert hit.kind is CanvasHitKind.NONE
