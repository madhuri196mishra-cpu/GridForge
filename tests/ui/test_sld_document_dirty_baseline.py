from __future__ import annotations

import pytest

from ui.sld.sld_controller import SLDController
from ui.sld.sld_document import SLDDocument
from ui.sld.sld_state import SLDState


class _Selection:
    def clear(self):
        return None


class _Documents:
    def __init__(self, document):
        self.active_document = document
        self._documents = {document.document_id: document}

    def get(self, document_id):
        return self._documents.get(document_id)

    def replace(self, document):
        self._documents[document.document_id] = document
        if self.active_document.document_id == document.document_id:
            self.active_document = document


class _Lifecycle:
    def __init__(self, document):
        self.documents = _Documents(document)

    def replace_document(self, document):
        self.documents.replace(document)


class _Application:
    def __init__(self, document):
        self.presentation = document

    def activate_presentation(self, document):
        self.presentation = document


def _controller(document, *, local_view_dirty=True):
    lifecycle = _Lifecycle(document)
    application = _Application(document)
    state = SLDState(
        active_document_id=document.document_id,
        local_view_dirty=local_view_dirty,
        selection_manager=_Selection(),
    )
    controller = SLDController.__new__(SLDController)
    controller._workspace_lifecycle = lifecycle
    controller._application = application
    controller._state = state
    controller._active_layer_by_document = {document.document_id: "default"}
    return controller, lifecycle, application, state


def test_replacing_loaded_sld_document_resets_only_transient_view_dirty_flag():
    original = SLDDocument("PROJECT:sld", project_id="PROJECT")
    replacement = SLDDocument("PROJECT:sld", project_id="PROJECT")
    replacement.mark_modified()
    controller, lifecycle, application, state = _controller(original)

    controller.replace_document(replacement)

    assert lifecycle.documents.active_document is replacement
    assert application.presentation is replacement
    assert state.active_document_id == replacement.document_id
    assert state.local_view_dirty is False
    # Persistent dirty state remains on the replacement document. The
    # DocumentManager, not SLDState, remains the persistence dirty authority.
    assert replacement.modified is True


def test_reconciling_a_different_sld_document_does_not_carry_local_view_dirty():
    original = SLDDocument("PROJECT-A:sld", project_id="PROJECT-A")
    replacement = SLDDocument("PROJECT-B:sld", project_id="PROJECT-B")
    controller, lifecycle, application, state = _controller(original)
    lifecycle.documents._documents[replacement.document_id] = replacement
    lifecycle.documents.active_document = replacement
    application.presentation = replacement

    controller.reconcile_presentation()

    assert state.active_document_id == replacement.document_id
    assert state.local_view_dirty is False


def test_failed_document_replacement_keeps_existing_local_view_dirty_state():
    original = SLDDocument("PROJECT:sld", project_id="PROJECT")
    replacement = SLDDocument("PROJECT:sld", project_id="PROJECT")
    controller, lifecycle, _application, state = _controller(original)

    def fail_replacement(_document):
        raise RuntimeError("simulated workspace replacement failure")

    lifecycle.replace_document = fail_replacement
    with pytest.raises(RuntimeError, match="simulated workspace replacement failure"):
        controller.replace_document(replacement)

    assert lifecycle.documents.active_document is original
    assert state.local_view_dirty is True
