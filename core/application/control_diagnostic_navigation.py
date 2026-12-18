"""Project-scoped, fail-closed resolution for Control diagnostic navigation.

This Application contract resolves diagnostic identities only against the
already-active Control read model and its project-owned signal mapping. It
performs no global lookup, cache access, UI selection, or Core mutation.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Mapping


class ControlDiagnosticIdentityKind(str, Enum):
    CONTROL_ID = "control_id"
    COMPONENT_ID = "component_id"
    INTERLOCK_ID = "interlock_id"
    INPUT_NAME = "input_name"
    SOURCE_IDENTITY = "source_identity"


class ControlDiagnosticResolutionStatus(str, Enum):
    RESOLVED = "resolved"
    MISSING = "missing"
    PARTIAL = "partial"
    AMBIGUOUS = "ambiguous"


@dataclass(frozen=True, slots=True)
class ControlDiagnosticTarget:
    """One exact destination in the active Control project."""

    project_id: str
    identity_kind: ControlDiagnosticIdentityKind
    identity: str
    component_id: str | None = None
    control_id: str | None = None
    interlock_id: str | None = None
    input_name: str | None = None
    source_domain: str | None = None
    source_element_type: str | None = None
    source_object_id: str | None = None
    source_signal: str | None = None
    source_output: str | None = None


@dataclass(frozen=True, slots=True)
class ControlDiagnosticResolution:
    """Explicit resolution outcome; only RESOLVED contains one target."""

    status: ControlDiagnosticResolutionStatus
    project_id: str
    identity_kind: ControlDiagnosticIdentityKind
    identity: str
    targets: tuple[ControlDiagnosticTarget, ...] = ()
    diagnostic: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "targets", tuple(self.targets))
        if self.status is ControlDiagnosticResolutionStatus.RESOLVED and len(self.targets) != 1:
            raise ValueError("A resolved Control diagnostic must contain exactly one target.")
        if self.status is not ControlDiagnosticResolutionStatus.RESOLVED and self.targets and self.status is not ControlDiagnosticResolutionStatus.AMBIGUOUS:
            raise ValueError("Only an ambiguous resolution may contain multiple candidate targets.")

    @property
    def target(self) -> ControlDiagnosticTarget | None:
        return self.targets[0] if self.status is ControlDiagnosticResolutionStatus.RESOLVED else None


class ControlDiagnosticNavigationResolver:
    """Resolve Control diagnostic identities within one supplied project snapshot."""

    @staticmethod
    def resolve(
        *,
        expected_project_id: str,
        read_model: Any,
        identity_kind: ControlDiagnosticIdentityKind | str,
        identity: str | None = None,
        component_id: str | None = None,
        source_identity: Any | None = None,
        signal_mapping: Any | None = None,
    ) -> ControlDiagnosticResolution:
        try:
            kind = ControlDiagnosticIdentityKind(identity_kind)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Unsupported Control diagnostic identity kind: {identity_kind!r}.") from exc

        project_id = str(expected_project_id).strip()
        if not project_id:
            raise ValueError("expected_project_id must be non-empty.")
        model_project_id = str(getattr(read_model, "project_id", "")).strip()
        value = str(identity).strip() if identity is not None else ""
        if model_project_id != project_id:
            return ControlDiagnosticResolution(
                ControlDiagnosticResolutionStatus.MISSING, project_id, kind, value,
                diagnostic="The supplied Control snapshot does not belong to the active project.",
            )
        if read_model is None:
            return ControlDiagnosticResolution(
                ControlDiagnosticResolutionStatus.MISSING, project_id, kind, value,
                diagnostic="No active Control read model is available.",
            )

        if kind is ControlDiagnosticIdentityKind.SOURCE_IDENTITY:
            source, missing = ControlDiagnosticNavigationResolver._source_fields(source_identity)
            if missing:
                return ControlDiagnosticResolution(
                    ControlDiagnosticResolutionStatus.PARTIAL, project_id, kind, "",
                    diagnostic=f"Source identity is incomplete; missing {', '.join(missing)}.",
                )
            candidates = ControlDiagnosticNavigationResolver._source_targets(
                project_id, source, signal_mapping
            )
            identity_text = "|".join(source)
        else:
            if not value:
                return ControlDiagnosticResolution(
                    ControlDiagnosticResolutionStatus.PARTIAL, project_id, kind, value,
                    diagnostic="A non-empty diagnostic identity is required.",
                )
            identity_text = value
            candidates = ControlDiagnosticNavigationResolver._identity_targets(
                project_id, read_model, kind, value, component_id
            )

        # Preserve deterministic candidate order and collapse duplicate
        # references to the same engineer-facing destination.
        unique: dict[tuple[Any, ...], ControlDiagnosticTarget] = {}
        for target in candidates:
            key = (
                target.identity_kind, target.identity, target.component_id,
                target.control_id, target.interlock_id, target.input_name,
                target.source_domain, target.source_element_type,
                target.source_object_id, target.source_signal,
            )
            unique.setdefault(key, target)
        targets = tuple(unique.values())
        if len(targets) == 1:
            return ControlDiagnosticResolution(
                ControlDiagnosticResolutionStatus.RESOLVED, project_id, kind,
                identity_text, targets, "Resolved within the active project.",
            )
        if len(targets) > 1:
            return ControlDiagnosticResolution(
                ControlDiagnosticResolutionStatus.AMBIGUOUS, project_id, kind,
                identity_text, targets,
                "The diagnostic identity matches multiple Control destinations; no selection was made.",
            )
        return ControlDiagnosticResolution(
            ControlDiagnosticResolutionStatus.MISSING, project_id, kind,
            identity_text, diagnostic="No matching Control destination exists in the active project.",
        )

    @staticmethod
    def _identity_targets(project_id, read_model, kind, identity, component_id):
        targets = []
        if kind is ControlDiagnosticIdentityKind.COMPONENT_ID:
            for component in read_model.components:
                if str(component.component_id) == identity:
                    targets.append(ControlDiagnosticTarget(
                        project_id, kind, identity, component_id=identity,
                    ))
        elif kind is ControlDiagnosticIdentityKind.CONTROL_ID:
            for binding in read_model.action_bindings:
                control_id = str(getattr(binding, "source_control_id", getattr(binding, "control_id", "")))
                if control_id == identity:
                    targets.append(ControlDiagnosticTarget(
                        project_id, kind, identity,
                        component_id=str(binding.source_component_id),
                        control_id=control_id,
                        source_output=str(binding.source_output),
                    ))
        elif kind is ControlDiagnosticIdentityKind.INTERLOCK_ID:
            for interlock in read_model.interlocks:
                if str(interlock.interlock_id) == identity:
                    targets.append(ControlDiagnosticTarget(
                        project_id, kind, identity, interlock_id=identity,
                    ))
        elif kind is ControlDiagnosticIdentityKind.INPUT_NAME:
            requested_component = str(component_id).strip() if component_id is not None else ""
            for component in read_model.components:
                if requested_component and str(component.component_id) != requested_component:
                    continue
                for input_name in component.inputs:
                    if str(input_name) == identity:
                        targets.append(ControlDiagnosticTarget(
                            project_id, kind, identity,
                            component_id=str(component.component_id),
                            input_name=identity,
                        ))
        return targets

    @staticmethod
    def _source_fields(source_identity):
        names = ("domain", "element_type", "object_id", "signal")
        values = []
        missing = []
        for name in names:
            value = source_identity.get(name) if isinstance(source_identity, Mapping) else getattr(source_identity, name, None)
            normalized = str(value).strip() if value is not None else ""
            values.append(normalized)
            if not normalized:
                missing.append(name)
        return tuple(values), tuple(missing)

    @staticmethod
    def _source_targets(project_id, source, signal_mapping):
        if signal_mapping is None:
            return ()
        targets = []
        for binding in getattr(signal_mapping, "bindings", ()):
            candidate = binding.source
            candidate_fields = (
                str(candidate.domain), str(candidate.element_type),
                str(candidate.object_id), str(candidate.signal),
            )
            if candidate_fields != source:
                continue
            destination = binding.destination
            targets.append(ControlDiagnosticTarget(
                project_id,
                ControlDiagnosticIdentityKind.SOURCE_IDENTITY,
                "|".join(source),
                component_id=str(destination.component_id),
                control_id=str(destination.control_id),
                input_name=str(destination.input_name),
                source_domain=source[0],
                source_element_type=source[1],
                source_object_id=source[2],
                source_signal=source[3],
            ))
        return tuple(targets)


__all__ = [
    "ControlDiagnosticIdentityKind",
    "ControlDiagnosticResolutionStatus",
    "ControlDiagnosticTarget",
    "ControlDiagnosticResolution",
    "ControlDiagnosticNavigationResolver",
]
