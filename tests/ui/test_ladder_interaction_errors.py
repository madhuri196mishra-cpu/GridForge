"""Source-level regressions for the Control interaction error boundary."""

from core.application.errors import ExecutionError
from ui.control.ladder.ladder_interaction import (
    LadderInteraction,
    _EXECUTION_REJECTED,
)


class _FailingApplication:
    def execute(self, command):
        raise ExecutionError(
            "control.execution.rejected",
            "The requested Control mutation was rejected.",
        )


class _SuccessfulApplication:
    def __init__(self, result):
        self.result = result

    def execute(self, command):
        return self.result


class _PreviewCanvas:
    def __init__(self):
        self.cleared = False

    def clear_transient_preview(self):
        self.cleared = True


def _interaction(application, canvas, messages):
    interaction = object.__new__(LadderInteraction)
    interaction._application = application
    interaction._canvas = canvas
    interaction._on_status = messages.append
    return interaction


def test_structured_execution_error_becomes_control_feedback():
    canvas = _PreviewCanvas()
    messages = []
    interaction = _interaction(_FailingApplication(), canvas, messages)

    result = interaction._execute_command(object(), operation="component placement")

    assert result is _EXECUTION_REJECTED
    assert canvas.cleared
    assert messages == [
        "Control component placement rejected [control.execution.rejected]: "
        "The requested Control mutation was rejected."
    ]


def test_successful_application_result_is_preserved():
    expected = object()
    canvas = _PreviewCanvas()
    messages = []
    interaction = _interaction(_SuccessfulApplication(expected), canvas, messages)

    result = interaction._execute_command(object(), operation="component placement")

    assert result is expected
    assert not canvas.cleared
    assert messages == []
