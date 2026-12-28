from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from ui.workspace.project_workspace_adapter import ProjectWorkspaceApplicationAdapter


def _adapter(*, path: Path | None, dirty: bool = False):
    duplicate = Mock(return_value=SimpleNamespace(name="Copied project"))
    application = SimpleNamespace(
        is_dirty=dirty,
        project_lifecycle=SimpleNamespace(
            context=SimpleNamespace(path=path) if path is not None else None
        ),
        duplicate_project=duplicate,
    )
    lifecycle = SimpleNamespace(
        documents=SimpleNamespace(dirty_document_ids=())
    )
    adapter = object.__new__(ProjectWorkspaceApplicationAdapter)
    adapter._application = application
    adapter._lifecycle = lifecycle
    adapter._document_collection_dirty = False
    return adapter, duplicate


def test_duplicate_project_delegates_saved_package_without_workspace_activation(tmp_path):
    source = tmp_path / "source.gridforge"
    target = tmp_path / "clone.gridforge"
    adapter, duplicate = _adapter(path=source)

    result = adapter.duplicate_project(
        str(target),
        mode="clone",
        name="Clone",
    )

    duplicate.assert_called_once_with(
        str(source),
        str(target),
        mode="clone",
        name="Clone",
    )
    assert result.name == "Copied project"


def test_duplicate_project_rejects_unsaved_workspace_state(tmp_path):
    source = tmp_path / "source.gridforge"
    adapter, duplicate = _adapter(path=source, dirty=True)

    with pytest.raises(RuntimeError, match="Save the active project"):
        adapter.duplicate_project(str(tmp_path / "fork.gridforge"), mode="fork")

    duplicate.assert_not_called()


def test_duplicate_project_requires_a_saved_active_project(tmp_path):
    adapter, duplicate = _adapter(path=None)

    with pytest.raises(RuntimeError, match="Save the active project"):
        adapter.duplicate_project(str(tmp_path / "fork.gridforge"), mode="fork")

    duplicate.assert_not_called()
