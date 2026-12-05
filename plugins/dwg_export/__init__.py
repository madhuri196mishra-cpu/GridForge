"""Backend-neutral drawing-export domain primitives.

Application and UI adapters are deliberately not imported here. The host
composition root supplies those integrations explicitly.
"""
from .drawing_plan import (
    DrawingDocumentMetadata,
    DrawingEntity,
    DrawingPlan,
    SymbolProfile,
    drawing_plan_to_dict,
    serialize_drawing_plan,
)
from .service import DWGExportService, ExportResult
from .source_snapshot import ApplicationDrawingSnapshot, DrawingPlanFactory
from .application_adapter import ApplicationDrawingSnapshotAdapter
from .validation import DrawingPlanValidationError, validate_drawing_plan
from .coordinate_transform import SLDCoordinateTransform
from .control_coordinate_transform import ControlCoordinateTransform

__all__ = [
    "DrawingDocumentMetadata",
    "DrawingEntity",
    "DrawingPlan",
    "SymbolProfile",
    "drawing_plan_to_dict",
    "serialize_drawing_plan",
    "DWGExportService",
    "ExportResult",
    "ApplicationDrawingSnapshot",
    "ApplicationDrawingSnapshotAdapter",
    "DrawingPlanFactory",
    "DrawingPlanValidationError",
    "validate_drawing_plan",
    "SLDCoordinateTransform",
    "ControlCoordinateTransform",
]
