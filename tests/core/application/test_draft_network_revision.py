from __future__ import annotations

import pytest

from core.application.draft.collection import DraftNetworkCollection
from core.application.draft.network import (
    DraftConnection,
    DraftEndpointReference,
    DraftEquipment,
    DraftNetwork,
)


def _junction(name: str) -> DraftEndpointReference:
    return DraftEndpointReference("junction", name, scope="core")


def _connection(name: str = "wire-1") -> DraftConnection:
    return DraftConnection(name, _junction("J1"), _junction("J2"))


def test_draft_network_revision_advances_for_successful_mutations_and_undo():
    draft = DraftNetwork("project-1", 1)
    snapshot_id = draft.snapshot_id
    assert draft.revision == 0
    assert draft.version_token == (snapshot_id, 0)

    draft.add_connection(_connection())
    assert draft.revision == 1

    draft.update_connection_route("wire-1", {"routing_mode": "orthogonal", "points": [[1, 2]]})
    assert draft.revision == 2

    snapshot = draft.snapshot_state()
    draft.remove_connection("wire-1")
    assert draft.revision == 3

    draft.restore_state(snapshot)
    assert draft.revision == 4
    assert draft.snapshot_id == snapshot_id
    assert draft.connections[0].connection_id == "wire-1"

    draft.clear_after_commit()
    assert draft.revision == 5
    draft.clear_after_commit()
    assert draft.revision == 5, "clearing an already empty draft is not a state change"


def test_draft_network_equipment_mutations_advance_revision():
    draft = DraftNetwork("project-1", 1)
    equipment = DraftEquipment(
        draft_id="draft-breaker-1",
        equipment_type="breaker",
        display_name="Breaker 1",
        terminal_contract=("from", "to"),
        command_type="equipment.create_breaker",
        id_field="breaker_id",
    )

    draft.add_equipment(equipment)
    assert draft.revision == 1

    updated = draft.update_equipment("draft-breaker-1", display_name="Main Breaker")
    assert updated.display_name == "Main Breaker"
    assert draft.revision == 2

    draft.remove_equipment("draft-breaker-1")
    assert draft.revision == 3


def test_restore_snapshot_preserves_lineage_and_advances_revision():
    draft = DraftNetwork("project-1", 1)
    draft.add_connection(_connection())
    snapshot_id = draft.snapshot_id
    before = draft.revision
    serialized = draft.to_dict()

    draft.remove_connection("wire-1")
    before_restore = draft.revision
    draft.restore_snapshot(serialized)

    assert draft.snapshot_id == snapshot_id
    assert draft.revision == before_restore + 1
    assert draft.revision > before
    assert draft.connections[0].connection_id == "wire-1"


def test_from_dict_can_preserve_a_detached_snapshot_version():
    source = DraftNetwork("project-1", 1)
    source.add_connection(_connection())

    detached = DraftNetwork.from_dict(
        source.to_dict(),
        project_id="project-1",
        activation_generation=1,
        revision=source.revision,
        snapshot_id=source.snapshot_id,
    )
    assert detached.version_token == source.version_token
    assert detached is not source

    fresh = DraftNetwork.from_dict(
        source.to_dict(),
        project_id="project-1",
        activation_generation=1,
    )
    assert fresh.revision == 0
    assert fresh.snapshot_id != source.snapshot_id


@pytest.mark.parametrize("revision", [-1, True, 1.5, "2"])
def test_from_dict_rejects_invalid_runtime_revision(revision):
    with pytest.raises(ValueError, match="revision"):
        DraftNetwork.from_dict(
            {},
            project_id="project-1",
            activation_generation=1,
            revision=revision,
        )


def test_draft_network_collection_preserves_and_fences_version_tokens():
    collection = DraftNetworkCollection("project-1", 1)
    draft = collection.get("document-1", create=True)
    assert draft is not None
    draft.add_connection(_connection())
    original_id = draft.snapshot_id

    collection.set("document-1", draft)
    stored = collection.require("document-1")
    assert stored.snapshot_id == original_id
    assert stored.revision == draft.revision + 1

    snapshot = collection.snapshot()["document-1"]
    assert snapshot.version_token == stored.version_token

    detached = collection.detached_copy(previous=collection)
    copied = detached.require("document-1")
    assert copied.snapshot_id == stored.snapshot_id
    assert copied.revision > stored.revision

    invalidated = collection.detached_copy(invalidate_snapshots=True)
    assert invalidated.require("document-1").revision == stored.revision + 1
