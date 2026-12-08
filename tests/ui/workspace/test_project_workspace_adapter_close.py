from types import SimpleNamespace

import pytest

from ui.sld.sld_document import SLDDocument
from ui.workspace.project_workspace_adapter import ProjectWorkspaceAdapter


class _Documents:
    def __init__(self, documents):
        self._documents = list(documents)

    def require(self, document_id):
        return next(item for item in self._documents if item.document_id == document_id)

    def __len__(self):
        return len(self._documents)

    def is_dirty(self, document_id):
        return False


class _Lifecycle:
    def __init__(self, documents):
        self.documents = _Documents(documents)
        self.project = SimpleNamespace(project_id="project-1")
        self.state = "ACTIVE"
        self._active = documents[0]
        self.restored = []

    @property
    def document(self):
        return self._active

    def capture_transition_state(self):
        return tuple(item.document_id for item in self.documents._documents)

    def remove_document(self, document_id):
        self.documents._documents = [
            item for item in self.documents._documents
            if item.document_id != document_id
        ]
        if self._active.document_id == document_id:
            self._active = self.documents._documents[0]

    def restore_last_state(self, snapshot):
        self.restored.append(snapshot)


def test_post_commit_draft_cleanup_failure_does_not_roll_back_published_close():
    first = SLDDocument("document-A", project_id="project-1")
    second = SLDDocument("document-B", project_id="project-1")
    lifecycle = _Lifecycle([first, second])
    published = []
    application = SimpleNamespace(
        draft_network_collection=None,
        draft_document_has_pending=lambda document_id: False,
        activate_presentation=lambda document: None,
        remove_draft_document=lambda document_id: (_ for _ in ()).throw(
            RuntimeError("history purge unavailable")
        ),
        set_draft_network_collection=lambda collection: None,
    )

    adapter = object.__new__(ProjectWorkspaceAdapter)
    adapter._lifecycle = lifecycle
    adapter._application = application
    adapter._document_transition_guard = None
    adapter._presentation_activation_bridge = None
    adapter._save_as_path_provider = None
    adapter._document_collection_dirty = False
    adapter._publish = lambda *args: published.append(args)
    adapter._restore_interaction_after_failure = lambda *args, **kwargs: None
    adapter._recover_independently = lambda *args, **kwargs: None

    with pytest.raises(RuntimeError, match="history purge unavailable"):
        adapter.close_document("document-A", decision="discard")

    assert lifecycle.document is second
    assert published and published[0][0] == "close_document"
    assert lifecycle.restored == []
