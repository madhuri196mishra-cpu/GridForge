"""Project-scoped resolution of Control execution diagnostics to engineer targets."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable


@dataclass(frozen=True, slots=True)
class ControlDiagnosticNavigationResolution:
    """Immutable, project-bound result for a diagnostic navigation request."""

    status: str
    project_id: str
    activation_generation: int
    component_ids: tuple[str, ...] = ()
    matched_inputs: tuple[str, ...] = ()
    matched_sources: tuple[tuple[str, str, str, str], ...] = ()
    diagnostics: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.status not in {"resolved", "missing", "partial", "ambiguous", "unavailable"}:
            raise ValueError("Unsupported Control diagnostic navigation status.")
        if (
            not isinstance(self.project_id, str)
            or not self.project_id.strip()
            or self.project_id != self.project_id.strip()
            or isinstance(self.activation_generation, bool)
            or not isinstance(self.activation_generation, int)
            or self.activation_generation < 1
        ):
            raise ValueError("A valid project activation identity is required.")
        for name in ("component_ids", "matched_inputs", "diagnostics"):
            values = tuple(str(value).strip() for value in getattr(self, name))
            if any(not value for value in values):
                raise ValueError(f"{name} cannot contain empty values.")
            if name == "component_ids" and len(values) != len(set(values)):
                raise ValueError("component_ids cannot contain duplicates.")
            object.__setattr__(self, name, values)
        sources = tuple(tuple(str(part).strip() for part in item) for item in self.matched_sources)
        if any(len(item) != 4 or any(not part for part in item) for item in sources):
            raise ValueError("matched_sources must contain four-part source identities.")
        if len(sources) != len(set(sources)):
            raise ValueError("matched_sources cannot contain duplicates.")
        object.__setattr__(self, "matched_sources", sources)


def _optional_identity(value: Any, name: str) -> str | None:
    if value is None:
        return None
    normalized = str(value).strip()
    if not normalized:
        raise ValueError(f"{name} must be non-empty when provided.")
    return normalized


def resolve_control_diagnostic_navigation(
    *,
    read_model: Any,
    signal_mapping: Any,
    project_id: str,
    activation_generation: int,
    control_id: str | None,
    component_id: str | None = None,
    interlock_id: str | None = None,
    input_names: Iterable[str] = (),
    source_identities: Iterable[tuple[str, str, str, str]] = (),
) -> ControlDiagnosticNavigationResolution:
    """Resolve exact Control diagnostic identities within one project snapshot.

    Control IDs identify action decisions; component IDs identify Ladder nodes.
    Interlock IDs are validated against both the interlock read model and the
    action binding that references them. Input names and source identities are
    resolved only through canonical ControlSignalMapping entries. No prose
    parsing, global cache, or cross-project search is permitted.
    """
    project_id = _optional_identity(project_id, "project_id")
    if (
        isinstance(activation_generation, bool)
        or not isinstance(activation_generation, int)
        or activation_generation < 1
    ):
        raise ValueError("A positive project activation generation is required.")

    control_id = _optional_identity(control_id, "control_id")
    component_id = _optional_identity(component_id, "component_id")
    interlock_id = _optional_identity(interlock_id, "interlock_id")
    requested_inputs = tuple(dict.fromkeys(str(value).strip() for value in input_names))
    if any(not value for value in requested_inputs):
        raise ValueError("input_names cannot contain empty values.")

    requested_sources_list = []
    for item in source_identities:
        identity = tuple(str(part).strip() for part in item)
        if len(identity) != 4 or any(not part for part in identity):
            raise ValueError("source_identities must contain four-part non-empty identities.")
        requested_sources_list.append(identity)
    requested_sources = tuple(dict.fromkeys(requested_sources_list))

    def result(status: str, *, components: Iterable[str] = (), inputs: Iterable[str] = (),
               sources: Iterable[tuple[str, str, str, str]] = (), notes: Iterable[str] = ()):
        return ControlDiagnosticNavigationResolution(
            status=status,
            project_id=project_id,
            activation_generation=activation_generation,
            component_ids=tuple(sorted(set(components))),
            matched_inputs=tuple(sorted(set(inputs))),
            matched_sources=tuple(sorted(set(sources))),
            diagnostics=tuple(notes),
        )

    if not any((control_id, component_id, interlock_id, requested_inputs, requested_sources)):
        return result("missing", notes=("No structured diagnostic identity was supplied.",))
    if str(getattr(read_model, "project_id", "") or "").strip() != project_id:
        return result("missing", notes=("The Control read model belongs to a different project.",))

    components = {
        str(item.component_id): item
        for item in getattr(read_model, "components", ())
        if str(getattr(item, "component_id", "")).strip()
    }
    if not components:
        return result("missing", notes=("The active project has no readable Control components.",))
    if component_id and component_id not in components:
        return result("missing", notes=(f"Control component {component_id} is not present in the active project.",))

    interlocks = {
        str(item.interlock_id): item
        for item in getattr(read_model, "interlocks", ())
        if str(getattr(item, "interlock_id", "")).strip()
    }
    if interlock_id and interlock_id not in interlocks:
        return result("missing", notes=(f"Control interlock {interlock_id} is not present in the active project.",))

    actions = tuple(getattr(read_model, "action_bindings", ()) or ())
    action_matches = tuple(
        action for action in actions
        if (control_id is None or str(getattr(action, "control_id", "")) == control_id)
        and (interlock_id is None or str(getattr(action, "interlock_id", "") or "") == interlock_id)
    )
    if (control_id or interlock_id) and not action_matches:
        identity = control_id or interlock_id
        return result("missing", notes=(f"No active Control action binding matches diagnostic identity {identity}.",))
    action_ids = {
        str(getattr(action, "control_id", "")).strip()
        for action in action_matches
        if str(getattr(action, "control_id", "")).strip()
    }

    configured_inputs = ()
    if interlock_id and not requested_inputs:
        configured_inputs = tuple(
            str(value).strip()
            for value in tuple(getattr(interlocks[interlock_id], "required_inputs", ()) or ())
            if str(value).strip()
        )
    effective_inputs = requested_inputs or configured_inputs

    candidates: set[str] = set()
    matched_inputs: set[str] = set()
    matched_sources: set[tuple[str, str, str, str]] = set()
    stale_destinations: set[str] = set()
    mapping_scope_requested = bool(effective_inputs or requested_sources)
    for binding in tuple(getattr(signal_mapping, "bindings", ()) or ()):
        destination = getattr(binding, "destination", None)
        source = getattr(binding, "source", None)
        if destination is None or source is None:
            continue
        destination_control_id = str(getattr(destination, "control_id", "") or "").strip()
        if control_id and destination_control_id != control_id:
            continue
        if interlock_id and destination_control_id not in action_ids:
            continue
        input_name = str(getattr(destination, "input_name", "") or "").strip()
        if effective_inputs and input_name not in effective_inputs:
            continue
        identity = (
            str(getattr(source, "domain", "") or "").strip(),
            str(getattr(source, "element_type", "") or "").strip(),
            str(getattr(source, "object_id", "") or "").strip(),
            str(getattr(source, "signal", "") or "").strip(),
        )
        if requested_sources and identity not in requested_sources:
            continue
        target_component = str(getattr(destination, "component_id", "") or "").strip()
        if component_id and target_component != component_id:
            continue
        if not target_component:
            continue
        matched_inputs.add(input_name)
        matched_sources.add(identity)
        if target_component in components:
            candidates.add(target_component)
        else:
            stale_destinations.add(target_component)

    mapping_incomplete = False
    if not candidates and (control_id or interlock_id):
        for action in action_matches:
            action_component = str(
                getattr(action, "source_component_id", getattr(action, "source_component", "")) or ""
            ).strip()
            if action_component in components and (not component_id or action_component == component_id):
                candidates.add(action_component)
        if mapping_scope_requested and candidates:
            mapping_incomplete = True

    if component_id:
        if candidates and component_id not in candidates:
            return result(
                "missing", inputs=matched_inputs, sources=matched_sources,
                notes=("The explicit component identity conflicts with the resolved Control mapping/action identity.",),
            )
        if not candidates and not (control_id or interlock_id or mapping_scope_requested):
            candidates.add(component_id)
        elif not candidates and mapping_scope_requested:
            return result(
                "missing", inputs=matched_inputs, sources=matched_sources,
                notes=("The explicit component has no matching requested input/source mapping.",),
            )

    if not candidates and component_id and not (control_id or interlock_id or mapping_scope_requested):
        candidates.add(component_id)
    if len(candidates) > 1:
        return result(
            "ambiguous", components=candidates, inputs=matched_inputs, sources=matched_sources,
            notes=("The diagnostic resolves to multiple Control components; no selection was changed.",),
        )
    if not candidates:
        details = ["No Control component matches the supplied structured diagnostic identities."]
        if stale_destinations:
            details.append("A mapped destination component is absent from the active Control program.")
        if effective_inputs and not matched_inputs:
            details.append("None of the requested interlock input names matched an active mapping.")
        if requested_sources and not matched_sources:
            details.append("The supplied engineering source identity did not match an active mapping.")
        return result("missing", inputs=matched_inputs, sources=matched_sources, notes=details)

    input_match = not effective_inputs or set(effective_inputs).issubset(matched_inputs)
    source_match = not requested_sources or set(requested_sources).issubset(matched_sources)
    status = "resolved" if input_match and source_match and not mapping_incomplete else "partial"
    notes = []
    if status == "partial":
        notes.append("A Control component was identified, but one or more requested input/source identities remain unresolved.")
    if interlock_id:
        notes.append(f"Validated interlock identity: {interlock_id}.")
    if stale_destinations:
        notes.append("One or more mapped destination components are stale.")
        status = "partial"
    return result(status, components=candidates, inputs=matched_inputs, sources=matched_sources, notes=notes)


__all__ = [
    "ControlDiagnosticNavigationResolution",
    "resolve_control_diagnostic_navigation",
]
