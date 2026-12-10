from __future__ import annotations

from threading import Thread

from core.application.bootstrap import create_application
from core.application.events import SLDPresentationChanged, TopologyChanged
from core.network.network import Network
from ui.events.sld_update_coordinator import SLDUpdateCoordinator
from ui.events.update_boundary import UIUpdateBoundary
from ui.projection.ui_projection_coordinator import UIProjectionCoordinator
from ui.sld.sld_document import SLDDocument
from ui.sld.sld_projection_manager import SLDProjectionManager
from ui.sld.sld_read_synchronizer import SLDReadSynchronizer


def test_queued_selection_delete_events_refresh_canvas_only_at_paired_presentation_boundary(qapp):
    application = create_application(Network())
    document = SLDDocument(
        document_id="queued-delete:sld",
        name="Queued delete acceptance",
        project_id="queued-delete",
    )
    synchronizer = SLDReadSynchronizer(
        SLDProjectionManager(),
        application=application,
    )
    refreshes = []
    coordinator = SLDUpdateCoordinator(
        application=application,
        synchronizer=synchronizer,
        canvas_refresh=lambda: refreshes.append(
            tuple(connection.connection_id for connection in document.model.connections)
        ),
    )
    coordinator.bind_document(document)
    projection_coordinator = UIProjectionCoordinator(projections=(coordinator,))
    boundary = UIUpdateBoundary(
        event_bus=application.event_bus,
        projection_coordinator=projection_coordinator,
        queued=True,
    )
    boundary.subscribe()

    def publish_batch_events():
        application.event_bus.publish(
            TopologyChanged(
                operation="selection.delete",
                metadata={"presentation_operation": "selection_delete_batch"},
            )
        )
        application.event_bus.publish(
            SLDPresentationChanged(
                operation="execute",
                metadata={"presentation_operation": "selection_delete_batch"},
            )
        )

    publisher = Thread(target=publish_batch_events)
    publisher.start()
    publisher.join()

    pending = boundary.delivery_metrics
    assert pending["received_count"] == 2
    assert pending["delivered_count"] == 0
    assert pending["pending_count"] == 2
    assert refreshes == []

    qapp.processEvents()

    delivered = boundary.delivery_metrics
    assert delivered["delivered_count"] == 2
    assert delivered["pending_count"] == 0
    assert refreshes == [()]

    boundary.dispose()
