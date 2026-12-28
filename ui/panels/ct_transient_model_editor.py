# ============================================================
# GridForge V2 — CT transient model Inspector editor
# ============================================================

from __future__ import annotations

from typing import Any
from weakref import ref

from core.application.events import CTTransientModelChanged, ProjectClosed, ProjectLoaded
from core.measurement.ct_saturation import CTExcitationPoint, CTTransientModel
from ui.projection.projection_state import active_project_document_scope, projection_target_scope
from ui.core.qt import (
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
    Qt,
)


class CTTransientModelEditor(QGroupBox):
    """Author project-scoped CT transient equivalent data through Application."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("CT Transient / Excitation Model", parent)
        self.setObjectName("CTTransientModelEditor")
        self._application: Any | None = None
        self._ct_id: str | None = None
        self._target_scope: tuple[str, int, str] | None = None
        self._model: Any | None = None
        self._event_callback: Any | None = None
        self._lifecycle_callback: Any | None = None
        self._event_subscribed = False
        self._lifecycle_event_types: list[type] = []
        self._refreshing = False

        self._ratio = QLineEdit(self)
        self._ratio.setObjectName("CTTransientRatio")
        self._ratio.setPlaceholderText("Engineer-entered primary / secondary ratio")
        self._resistance = QLineEdit(self)
        self._resistance.setObjectName("CTTransientSecondaryResistance")
        self._resistance.setPlaceholderText("Total secondary circuit resistance (ohm)")
        self._inductance = QLineEdit(self)
        self._inductance.setObjectName("CTTransientSecondaryInductance")
        self._inductance.setPlaceholderText("Total secondary circuit inductance (H)")
        self._initial_flux = QLineEdit(self)
        self._initial_flux.setObjectName("CTTransientInitialFlux")
        self._initial_flux.setText("0")
        self._curve = QLineEdit(self)
        self._curve.setObjectName("CTTransientExcitationCurve")
        self._curve.setPlaceholderText("Measured points: 0,0; flux_linkage_vs,magnetizing_current_a; ...")
        # Construct every control before registering accessibility metadata.
        # The metadata tuple below references all controls immediately.
        self._revision = QLabel("No model configured", self)
        self._revision.setObjectName("CTTransientRevision")
        self._status = QLabel("Select a Current Transformer to configure its transient model.", self)
        self._status.setObjectName("CTTransientStatus")
        self._save = QPushButton("Save CT Model", self)
        self._save.setObjectName("CTTransientSave")
        self._remove = QPushButton("Remove Model", self)
        self._remove.setObjectName("CTTransientRemove")

        self.setAccessibleName("CT transient and excitation model editor")
        self.setAccessibleDescription("Author the selected Current Transformer's engineer-supplied transient equivalent and measured excitation curve.")
        for control, name, description in (
            (self._ratio, "CT primary to secondary ratio", "Engineer-entered primary-to-secondary current ratio."),
            (self._resistance, "CT total secondary circuit resistance", "Total measured secondary circuit resistance in ohms."),
            (self._inductance, "CT total secondary circuit inductance", "Total measured secondary circuit inductance in henries."),
            (self._initial_flux, "CT initial remanent flux linkage", "Initial remanent flux linkage in volt-seconds."),
            (self._curve, "CT measured excitation curve", "Semicolon-separated measured flux-linkage and magnetizing-current pairs; each pair is flux_linkage_vs,magnetizing_current_a."),
            (self._revision, "CT transient model revision", "Displays the persisted model revision."),
            (self._status, "CT transient model status", "Reports model validation, project-scope and Application service outcomes."),
            (self._save, "Save CT transient model", "Persists the engineer-authored CT transient model through the Application service."),
            (self._remove, "Remove CT transient model", "Removes the selected CT transient model through the Application service."),
        ):
            control.setAccessibleName(name)
            control.setAccessibleDescription(description)
            if control in (self._ratio, self._resistance, self._inductance, self._initial_flux, self._curve, self._save, self._remove):
                control.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        form = QFormLayout()
        form.addRow("Primary / secondary ratio", self._ratio)
        form.addRow("Secondary resistance / ohm", self._resistance)
        form.addRow("Secondary inductance / H", self._inductance)
        form.addRow("Initial remanent flux / V·s", self._initial_flux)
        form.addRow("Excitation curve (flux V·s, current A)", self._curve)
        form.addRow("Model revision", self._revision)

        actions = QHBoxLayout()
        actions.addWidget(self._save)
        actions.addWidget(self._remove)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addLayout(actions)
        layout.addWidget(self._status)
        self._save.clicked.connect(self._save_model)
        self._remove.clicked.connect(self._remove_model)
        self._set_enabled(False)
        self.hide()

    def bind_application(self, application: Any) -> None:
        service = getattr(application, "ct_transient_model_service", None)
        if application is None or not callable(getattr(service, "configure", None)):
            raise TypeError("CT transient editor requires the Application CT transient model service.")
        self.dispose()
        self._application = application
        owner_ref = ref(self)

        def refresh_owner(event: CTTransientModelChanged) -> None:
            owner = owner_ref()
            if owner is not None:
                owner._on_model_changed(event)

        self._event_callback = refresh_owner
        application.event_bus.subscribe(CTTransientModelChanged, refresh_owner)
        self._event_subscribed = True

        def refresh_lifecycle(event: Any) -> None:
            owner = owner_ref()
            if owner is not None:
                owner._on_project_lifecycle(event)

        self._lifecycle_callback = refresh_lifecycle
        application.event_bus.subscribe(ProjectLoaded, refresh_lifecycle)
        self._lifecycle_event_types.append(ProjectLoaded)
        application.event_bus.subscribe(ProjectClosed, refresh_lifecycle)
        self._lifecycle_event_types.append(ProjectClosed)
        self._refresh_model()

    def set_target(self, projection: Any | None) -> None:
        target_id = None
        if projection is not None and getattr(projection, "identity_kind", None) == "element":
            display_type = str(getattr(projection, "display_type", "")).strip().lower()
            attributes = getattr(projection, "attributes", {}) or {}
            equipment_type = str(attributes.get("equipment_type", "")).strip().lower()
            normalized = display_type.replace(" ", "_").replace("-", "_")
            if normalized in {"ct", "current_transformer", "currenttransformer"} or equipment_type in {"ct", "current_transformer"}:
                candidate = str(getattr(projection, "object_id", "")).strip()
                target_id = candidate or None
        self._ct_id = target_id
        self._target_scope = projection_target_scope(projection) if target_id is not None else None
        self.setVisible(target_id is not None)
        self._refresh_model()

    def _on_model_changed(self, event: CTTransientModelChanged) -> None:
        payload = getattr(event, "payload", {})
        if self._ct_id is None or payload.get("ct_id") != self._ct_id:
            return
        if self._target_scope is None or active_project_document_scope(self._application) != self._target_scope:
            return
        lifecycle = getattr(self._application, "project_lifecycle", None)
        context = getattr(lifecycle, "context", None)
        if context is None or payload.get("project_id") != context.project_id:
            return
        if payload.get("activation_generation") != lifecycle.activation_generation:
            return
        self._refresh_model()

    def _on_project_lifecycle(self, event: Any) -> None:
        if isinstance(event, (ProjectLoaded, ProjectClosed)):
            self._refresh_model()

    def _refresh_model(self) -> None:
        lifecycle = getattr(self._application, "project_lifecycle", None)
        context = getattr(lifecycle, "context", None)
        if (
            self._application is None
            or self._ct_id is None
            or context is None
            or self._target_scope is None
            or active_project_document_scope(self._application) != self._target_scope
        ):
            self._model = None
            self._set_enabled(False)
            self._revision.setText("No current project/document target")
            return
        models = self._application.ct_transient_model_service.models
        self._model = next((item for item in models if item.ct_id == self._ct_id), None)
        self._refreshing = True
        try:
            if self._model is None:
                self._ratio.clear()
                self._resistance.clear()
                self._inductance.clear()
                self._initial_flux.setText("0")
                self._curve.clear()
                self._revision.setText("New model — revision 1")
                self._status.setText("Enter engineer-approved CT data and measured excitation points.")
            else:
                self._ratio.setText(str(self._model.primary_to_secondary_ratio))
                self._resistance.setText(str(self._model.total_secondary_resistance_ohm))
                self._inductance.setText(str(self._model.total_secondary_inductance_h))
                self._initial_flux.setText(str(self._model.initial_flux_linkage_vs))
                self._curve.setText("; ".join(
                    f"{point.flux_linkage_vs},{point.magnetizing_current_a}"
                    for point in self._model.excitation_curve
                ))
                self._revision.setText(f"Revision {self._model.revision}")
                self._status.setText("Loaded saved engineer-authored CT transient configuration.")
        finally:
            self._refreshing = False
        self._set_enabled(True)
        self._remove.setEnabled(self._model is not None)

    def _save_model(self) -> None:
        if self._application is None or self._ct_id is None or self._refreshing:
            return
        target_id, target_scope = self._ct_id, self._target_scope
        if target_scope is None or active_project_document_scope(self._application) != target_scope:
            self._status.setText("CT model edit blocked: selected CT belongs to a stale project activation or SLD document.")
            return
        try:
            points = []
            for entry in self._curve.text().split(";"):
                pair = tuple(part.strip() for part in entry.split(","))
                if len(pair) != 2:
                    raise ValueError("Each excitation point must be flux_linkage_vs,magnetizing_current_a.")
                points.append(CTExcitationPoint(float(pair[0]), float(pair[1])))
            revision = 1 if self._model is None else self._model.revision + 1
            model = CTTransientModel(
                ct_id=self._ct_id,
                primary_to_secondary_ratio=float(self._ratio.text()),
                total_secondary_resistance_ohm=float(self._resistance.text()),
                total_secondary_inductance_h=float(self._inductance.text()),
                initial_flux_linkage_vs=float(self._initial_flux.text()),
                excitation_curve=tuple(points),
                revision=revision,
            )
            if self._ct_id != target_id or self._target_scope != target_scope or active_project_document_scope(self._application) != target_scope:
                raise RuntimeError("CT target changed before the model could be submitted.")
            result = self._application.ct_transient_model_service.configure(model)
            if not getattr(result, "success", False):
                self._status.setText(getattr(result, "message", None) or "CT model update was rejected.")
                return
            self._refresh_model()
            self._status.setText("CT transient model saved through Application command history.")
        except (TypeError, ValueError, OverflowError) as exc:
            self._status.setText(f"CT model validation: {exc}")
        except Exception as exc:
            self._status.setText(f"CT model update failed: {exc}")

    def _remove_model(self) -> None:
        if self._application is None or self._ct_id is None or self._model is None:
            return
        target_id, target_scope = self._ct_id, self._target_scope
        if target_scope is None or active_project_document_scope(self._application) != target_scope:
            self._status.setText("CT model removal blocked: selected CT belongs to a stale project activation or SLD document.")
            return
        try:
            if self._ct_id != target_id or self._target_scope != target_scope or active_project_document_scope(self._application) != target_scope:
                raise RuntimeError("CT target changed before model removal.")
            result = self._application.ct_transient_model_service.remove(target_id)
            if not getattr(result, "success", False):
                self._status.setText(getattr(result, "message", None) or "CT model removal was rejected.")
                return
            self._refresh_model()
            self._status.setText("CT transient model removed through Application command history.")
        except Exception as exc:
            self._status.setText(f"CT model removal failed: {exc}")

    def _set_enabled(self, enabled: bool) -> None:
        for widget in (self._ratio, self._resistance, self._inductance, self._initial_flux, self._curve, self._save):
            widget.setEnabled(enabled)
        self._remove.setEnabled(enabled and self._model is not None)

    def dispose(self) -> None:
        """Release exact Application observers, retaining failed cleanup for retry."""
        bus = getattr(self._application, "event_bus", None)
        failures: list[BaseException] = []
        if bus is not None and self._event_subscribed and self._event_callback is not None:
            try:
                bus.unsubscribe(CTTransientModelChanged, self._event_callback)
            except BaseException as exc:
                failures.append(exc)
            else:
                self._event_subscribed = False
                self._event_callback = None
        if bus is not None and self._lifecycle_event_types and self._lifecycle_callback is not None:
            remaining: list[type] = []
            for event_type in reversed(self._lifecycle_event_types):
                try:
                    bus.unsubscribe(event_type, self._lifecycle_callback)
                except BaseException as exc:
                    failures.append(exc)
                    remaining.append(event_type)
            self._lifecycle_event_types = list(reversed(remaining))
            if not self._lifecycle_event_types:
                self._lifecycle_callback = None
        if failures:
            raise BaseExceptionGroup("CT transient editor observer teardown failed.", failures)
        self._event_callback = None
        self._lifecycle_callback = None
        self._application = None
        self._ct_id = None
        self._target_scope = None
        self._model = None


__all__ = ["CTTransientModelEditor"]
