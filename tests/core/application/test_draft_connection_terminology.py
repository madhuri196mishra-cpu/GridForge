from __future__ import annotations

import pytest

from core.application.draft.network import DraftConnection, DraftEndpointReference


def _junction(name: str) -> DraftEndpointReference:
    return DraftEndpointReference(kind="junction", object_id=name, scope="core")


def test_draft_connection_is_a_simple_wire_lifecycle_record() -> None:
    connection = DraftConnection(
        connection_id="draft-simple-wire-1",
        source=_junction("J1"),
        target=_junction("J2"),
        connection_kind="SIMPLE_WIRE",
    )

    assert connection.connection_kind == "simple_wire"
    assert connection.source.is_junction
    assert connection.target.is_junction


@pytest.mark.parametrize("connection_kind", ["line", "cable", "wire", "draft_wire", "instrumentation"])
def test_draft_connection_rejects_asset_or_ambiguous_connection_kinds(connection_kind: str) -> None:
    with pytest.raises(ValueError, match="only a Simple Wire"):
        DraftConnection(
            connection_id="draft-connection-invalid-kind",
            source=_junction("J1"),
            target=_junction("J2"),
            connection_kind=connection_kind,
        )


def test_draft_canvas_projection_rejects_line_and_cable_as_connection_kinds() -> None:
    from ui.canvas.draft_sld_projection import DraftSLDCanvasConnection

    with pytest.raises(ValueError, match="Simple Wire only"):
        DraftSLDCanvasConnection(
            connection_id="draft-invalid-asset-connection",
            source=_junction("J1"),
            target=_junction("J2"),
            connection_kind="cable",
            route=(),
            validation_state={},
        )
