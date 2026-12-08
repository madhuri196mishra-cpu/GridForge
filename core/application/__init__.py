# ============================================================
# File: core/application/__init__.py
# GridForge V2 — Headless Application Layer
# Author: Subhendu Mishra
# ============================================================

"""Headless Application boundary between consumers and GridForge Core."""

from __future__ import annotations

from .application import Application
from .configuration_review import ConfigurationReviewRecord
from .bootstrap import create_application, recover_application
from .dynamic_control_cycle import DynamicControlCycleResult, DynamicControlCycleService
from .control_cycle import ControlCycleResult, ControlCycleService, ControlDiagnostic
from .control_dispatch import (
    ControlCommandDispatcher,
    ControlCommandTranslator,
    InvalidApplicationResultError,
)
from .control_execution import ControlExecutionResult, ControlExecutionService
from .control_signal_mapping import (
    ControlSignalBinding,
    ControlSignalDestination,
    ControlSignalMapping,
    ControlSignalQuality,
    ControlSignalResolution,
    ControlSignalResolutionError,
    ControlSignalSource,
)
from .protection_execution_audit import ProtectionExecutionAuditRecord, ProtectionExecutionAuditStore
from .protection_execution import (
    PostconditionStatus,
    ProtectionElementCycleOutcome,
    ProtectionElementCycleStatus,
    ProtectionActionOutcome,
    ProtectionExecutionResult,
    ProtectionExecutionService,
    ProtectionPostconditionVerification,
    ProtectionTargetUnavailableError,
    StaleProtectionExecutionError,
    StaleProtectionDecisionError,
)
from .protection_dependency import (
    ProtectionDependency,
    ProtectionElementDependencyDescriptor,
    ProtectionDependencyRegistry,
    build_protection_dependency_registry,
)
from .project_transition import ProjectTransitionDecision, ProjectTransitionRequired
from .drawing_register import (
    DrawingRevision, DrawingRecord, DrawingRegisterSnapshot,
    CREATE_DRAWING_RECORD, APPEND_DRAWING_REVISION, RESTORE_DRAWING_RECORD,
    create_drawing_record_command, append_drawing_revision_command,
    restore_drawing_record_command,
)
from .recovery import ApplicationRecoveryStatus, ApplicationRecoveryComposition
from .project_presentation import ProjectPresentationCollection
from .instrumentation_wiring_endpoint_resolver import resolve_signal_endpoint_bindings
from .instrumentation_wiring_schedules import build_instrumentation_wiring_schedules
from .read_models import (
    ConfigurationReviewReadModel,
    InstrumentationWiringReadModel,
    InstrumentationWiringSchedulesReadModel,
    ElementReadModel,
    MeasurementChannelReadModel,
    MeasurementChannelConfigurationReadModel,
    SignalEndpointResolutionReadModel,
    NetworkReadModel,
    ProtectionReadModel,
    RelayInputBindingReadModel,
    RelayReadModel,
    SimpleWireReadModel,
    StudyResultReadModel,
    TransientSignalReadModel,
    TransientAlgebraicQualityReadModel,
    TransientEventReadModel,
    TransientResultPresentationReadModel,
)
from .read_service import (
    ArchivedStudyResultReadModel,
    MeasurementChannelReadService,
    NetworkReadService,
    ProtectionReadService,
    ReadService,
    StudyReadService,
    StudyResultComparisonReadModel,
    StudyResultNumericDeltaReadModel,
)
from .revision import ProjectRevision
from .study import StudyCaseDefinition, StudyRequest, StudyResult
from .transient_playback import (
    TransientPlaybackFrame,
    TransientPlaybackSignalSample,
    TransientPlaybackSession,
)
from .protection_study import (
    ProtectionFaultScenario,
    ProtectionCoordinationTimingEnvelopeConfiguration,
    ProtectionCoordinationPairConfiguration,
    ProtectionTransientCurrentTraceConfiguration,
    ProtectionFaultScenarioResult,
    ProtectionStudyConfiguration,
    ProtectionStudyResult,
)
from .revision_service import RevisionService
from .validation import ValidationIssue, ValidationResult, ValidationSeverity, ValidationSummary
from .services.validation_service import ValidationService
from .services.instrumentation_wiring_service import (
    InstrumentationWiringService,
    InstrumentationWiringServiceState,
    InstrumentationWiringCommandHandlers,
)
from .services.temperature_instrument_service import (
    TemperatureInstrumentService,
    TemperatureInstrumentServiceState,
    TemperatureInstrumentCommandHandlers,
)
from .services.voltage_instrument_measurement_association_service import (
    VoltageInstrumentMeasurementAssociationService,
)

__all__ = [
    "Application",
    "InstrumentationWiringReadModel",
    "InstrumentationWiringService",
    "InstrumentationWiringServiceState",
    "InstrumentationWiringCommandHandlers",
    "ConfigurationReviewRecord",
    "create_application",
    "recover_application",
    "ControlDiagnostic",
    "ControlCycleResult",
    "ControlCycleService",
    "DynamicControlCycleResult",
    "DynamicControlCycleService",
    "ControlExecutionResult",
    "ControlExecutionService",
    "ControlCommandDispatcher",
    "ControlCommandTranslator",
    "InvalidApplicationResultError",
    "ControlSignalSource",
    "ControlSignalDestination",
    "ControlSignalBinding",
    "ControlSignalMapping",
    "ControlSignalQuality",
    "ControlSignalResolution",
    "ControlSignalResolutionError",
    "StaleProtectionExecutionError",
    "StaleProtectionDecisionError",
    "ProtectionTargetUnavailableError",
    "PostconditionStatus",
    "ProtectionElementCycleOutcome",
    "ProtectionElementCycleStatus",
    "ProtectionPostconditionVerification",
    "ProtectionActionOutcome",
    "ProtectionExecutionResult",
    "ProtectionExecutionService",
    "ProtectionExecutionAuditRecord",
    "ProtectionExecutionAuditStore",
    "ProtectionDependency",
    "ProtectionElementDependencyDescriptor",
    "ProtectionDependencyRegistry",
    "build_protection_dependency_registry",
    "ApplicationRecoveryStatus",
    "ApplicationRecoveryComposition",
    "ProjectTransitionDecision",
    "ProjectTransitionRequired",
    "DrawingRevision",
    "DrawingRecord",
    "DrawingRegisterSnapshot",
    "CREATE_DRAWING_RECORD",
    "APPEND_DRAWING_REVISION",
    "create_drawing_record_command",
    "append_drawing_revision_command",
    "ProjectPresentationCollection",
    "MeasurementChannelReadModel",
    "MeasurementChannelConfigurationReadModel",
    "SignalEndpointResolutionReadModel",
    "resolve_signal_endpoint_bindings",
    "build_instrumentation_wiring_schedules",
    "InstrumentationWiringSchedulesReadModel",
    "ConfigurationReviewReadModel",
    "ElementReadModel",
    "NetworkReadModel",
    "ProtectionReadModel",
    "RelayInputBindingReadModel",
    "RelayReadModel",
    "SimpleWireReadModel",
    "StudyResultReadModel",
    "TransientSignalReadModel",
    "TransientAlgebraicQualityReadModel",
    "TransientEventReadModel",
    "TransientResultPresentationReadModel",
    "ArchivedStudyResultReadModel",
    "StudyResultComparisonReadModel",
    "StudyResultNumericDeltaReadModel",
    "StudyReadService",
    "StudyCaseDefinition",
    "StudyRequest",
    "StudyResult",
    "TransientPlaybackFrame",
    "TransientPlaybackSignalSample",
    "TransientPlaybackSession",
    "ProtectionFaultScenario",
    "ProtectionCoordinationTimingEnvelopeConfiguration",
    "ProtectionCoordinationPairConfiguration",
    "ProtectionTransientCurrentTraceConfiguration",
    "ProtectionFaultScenarioResult",
    "ProtectionStudyConfiguration",
    "ProtectionStudyResult",
    "MeasurementChannelReadService",
    "NetworkReadService",
    "ProtectionReadService",
    "ReadService",
    "ProjectRevision",
    "RevisionService",
    "ValidationIssue",
    "ValidationResult",
    "ValidationSeverity",
    "ValidationSummary",
    "ValidationService",
    "TemperatureInstrumentService",
    "TemperatureInstrumentServiceState",
    "TemperatureInstrumentCommandHandlers",
    "VoltageInstrumentMeasurementAssociationService",
]
