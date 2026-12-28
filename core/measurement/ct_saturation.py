"""Nonlinear current-transformer transient model and engineer data manager.

The model consumes instantaneous primary-current samples. Its excitation curve
is flux linkage (V·s) versus magnetizing current (A); manufacturer data is
never inferred from an accuracy-class label.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from threading import RLock
from typing import Iterable


def _finite(value: float, field: str) -> float:
    if isinstance(value, bool):
        raise TypeError(f"{field} must be a finite number.")
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{field} must be a finite number.") from exc
    if not isfinite(result):
        raise ValueError(f"{field} must be finite.")
    return result


def _positive(value: float, field: str, *, allow_zero: bool = False) -> float:
    result = _finite(value, field)
    if result < 0.0 or (not allow_zero and result == 0.0):
        qualifier = "non-negative" if allow_zero else "positive"
        raise ValueError(f"{field} must be {qualifier}.")
    return result


@dataclass(frozen=True, slots=True)
class CTExcitationPoint:
    """Measured magnetization point: flux linkage and excitation current."""

    flux_linkage_vs: float
    magnetizing_current_a: float

    def __post_init__(self) -> None:
        flux = _finite(self.flux_linkage_vs, "flux_linkage_vs")
        current = _finite(self.magnetizing_current_a, "magnetizing_current_a")
        if flux < 0.0 or current < 0.0:
            raise ValueError("Excitation-curve coordinates must be non-negative.")
        object.__setattr__(self, "flux_linkage_vs", flux)
        object.__setattr__(self, "magnetizing_current_a", current)


@dataclass(frozen=True, slots=True)
class CTTransientModel:
    """Engineer-configured CT equivalent circuit and excitation curve.

    Resistance includes CT secondary winding and connected resistive burden.
    Inductance is the connected secondary-circuit inductance. Initial flux
    linkage represents the remanent-flux state and may be signed.
    """

    ct_id: str
    primary_to_secondary_ratio: float
    total_secondary_resistance_ohm: float
    total_secondary_inductance_h: float
    excitation_curve: tuple[CTExcitationPoint, ...]
    initial_flux_linkage_vs: float = 0.0
    revision: int = 1

    def __post_init__(self) -> None:
        if not isinstance(self.ct_id, str) or not self.ct_id.strip():
            raise ValueError("ct_id must be a non-empty string.")
        object.__setattr__(self, "ct_id", self.ct_id.strip())
        object.__setattr__(self, "primary_to_secondary_ratio",
                           _positive(self.primary_to_secondary_ratio, "primary_to_secondary_ratio"))
        object.__setattr__(self, "total_secondary_resistance_ohm",
                           _positive(self.total_secondary_resistance_ohm, "total_secondary_resistance_ohm"))
        object.__setattr__(self, "total_secondary_inductance_h",
                           _positive(self.total_secondary_inductance_h, "total_secondary_inductance_h", allow_zero=True))
        flux = _finite(self.initial_flux_linkage_vs, "initial_flux_linkage_vs")
        object.__setattr__(self, "initial_flux_linkage_vs", flux)
        if isinstance(self.revision, bool) or not isinstance(self.revision, int) or self.revision < 1:
            raise ValueError("revision must be a positive integer.")
        points = tuple(self.excitation_curve)
        if len(points) < 2 or any(not isinstance(p, CTExcitationPoint) for p in points):
            raise ValueError("At least two typed excitation-curve points are required.")
        if points[0] != CTExcitationPoint(0.0, 0.0):
            raise ValueError("Excitation curve must begin at the origin (0 V·s, 0 A).")
        for left, right in zip(points, points[1:]):
            if right.flux_linkage_vs <= left.flux_linkage_vs:
                raise ValueError("Excitation flux-linkage coordinates must increase strictly.")
            if right.magnetizing_current_a <= left.magnetizing_current_a:
                raise ValueError("Excitation current coordinates must increase strictly.")
        if abs(flux) > points[-1].flux_linkage_vs:
            raise ValueError("Initial remanent flux linkage must lie within the configured excitation curve.")
        object.__setattr__(self, "excitation_curve", points)


@dataclass(frozen=True, slots=True)
class CTPrimarySample:
    timestamp_s: float
    primary_current_a: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "timestamp_s", _finite(self.timestamp_s, "timestamp_s"))
        object.__setattr__(self, "primary_current_a", _finite(self.primary_current_a, "primary_current_a"))


@dataclass(frozen=True, slots=True)
class CTSecondarySample:
    timestamp_s: float
    primary_current_a: float
    ideal_secondary_current_a: float
    secondary_current_a: float
    magnetizing_current_a: float
    flux_linkage_vs: float


@dataclass(frozen=True, slots=True)
class CTTransientResult:
    ct_id: str
    model_revision: int
    samples: tuple[CTSecondarySample, ...]


class CTTransientModelManager:
    """Project-scoped manager for engineer-authored CT model configurations.

    The owning Application/project lifecycle must serialize export_models()
    into the project package and restore it on open. No equipment data or
    manufacturer curve is generated by this manager.
    """

    def __init__(self) -> None:
        self._lock = RLock()
        self._models: dict[str, CTTransientModel] = {}

    def configure(self, model: CTTransientModel) -> CTTransientModel:
        if not isinstance(model, CTTransientModel):
            raise TypeError("model must be a CTTransientModel.")
        with self._lock:
            previous = self._models.get(model.ct_id)
            expected = 1 if previous is None else previous.revision + 1
            if model.revision != expected:
                raise ValueError(f"CT model {model.ct_id!r} revision must be {expected}.")
            self._models[model.ct_id] = model
            return model

    def get(self, ct_id: str) -> CTTransientModel:
        with self._lock:
            try:
                return self._models[ct_id]
            except KeyError as exc:
                raise KeyError(f"No transient CT model is configured for {ct_id!r}.") from exc

    def remove(self, ct_id: str) -> CTTransientModel:
        with self._lock:
            try:
                return self._models.pop(ct_id)
            except KeyError as exc:
                raise KeyError(f"No transient CT model is configured for {ct_id!r}.") from exc

    def list_models(self) -> tuple[CTTransientModel, ...]:
        with self._lock:
            return tuple(self._models[key] for key in sorted(self._models))

    def export_models(self) -> tuple[CTTransientModel, ...]:
        """Return immutable records for project serialization."""
        return self.list_models()

    def restore_models(
        self,
        *,
        expected_current: Iterable[CTTransientModel],
        replacement: Iterable[CTTransientModel],
    ) -> tuple[CTTransientModel, ...]:
        """Atomically compare-and-swap the complete configuration snapshot.

        This is the reversible state boundary for Application transactions,
        project activation compensation, and history replay. It deliberately
        does not apply configure()'s forward-only per-model revision rule:
        callers must supply the exact snapshot they expect to replace, so an
        undo cannot overwrite a later edit or a different project activation.
        """
        expected = tuple(expected_current)
        candidate = tuple(replacement)
        for label, models in (("expected_current", expected), ("replacement", candidate)):
            if any(not isinstance(model, CTTransientModel) for model in models):
                raise TypeError(f"{label} must contain only CTTransientModel values.")
            identities = tuple(model.ct_id for model in models)
            if len(identities) != len(set(identities)):
                raise ValueError(f"{label} contains duplicate CT identities.")
        expected_by_id = {model.ct_id: model for model in expected}
        replacement_by_id = {model.ct_id: model for model in candidate}
        with self._lock:
            current = tuple(self._models[key] for key in sorted(self._models))
            if current != tuple(expected_by_id[key] for key in sorted(expected_by_id)):
                raise RuntimeError(
                    "CT transient configuration changed since the expected snapshot; "
                    "refusing stale restore."
                )
            self._models = replacement_by_id
            return tuple(self._models[key] for key in sorted(self._models))


class CTTransientModelEngine:
    """Backward-Euler nonlinear CT equivalent-circuit integrator.

    Each step solves the implicit flux-linkage equation by bisection. The
    excitation characteristic is single-valued; this engine does not claim
    hysteresis-loop or frequency-dependent core-loss simulation.
    """

    @staticmethod
    def _magnetizing_current(model: CTTransientModel, flux_linkage_vs: float) -> float:
        sign = -1.0 if flux_linkage_vs < 0.0 else 1.0
        flux = abs(flux_linkage_vs)
        curve = model.excitation_curve
        for left, right in zip(curve, curve[1:]):
            if flux <= right.flux_linkage_vs:
                fraction = (flux - left.flux_linkage_vs) / (right.flux_linkage_vs - left.flux_linkage_vs)
                current = left.magnetizing_current_a + fraction * (
                    right.magnetizing_current_a - left.magnetizing_current_a
                )
                return sign * current
        left, right = curve[-2], curve[-1]
        slope = (right.magnetizing_current_a - left.magnetizing_current_a) / (
            right.flux_linkage_vs - left.flux_linkage_vs
        )
        return sign * (right.magnetizing_current_a + slope * (flux - right.flux_linkage_vs))

    @classmethod
    def simulate(
        cls, model: CTTransientModel, primary_samples: Iterable[CTPrimarySample]
    ) -> CTTransientResult:
        if not isinstance(model, CTTransientModel):
            raise TypeError("model must be a CTTransientModel.")
        samples = tuple(primary_samples)
        if not samples or any(not isinstance(s, CTPrimarySample) for s in samples):
            raise ValueError("At least one typed primary-current sample is required.")
        for previous, current in zip(samples, samples[1:]):
            if current.timestamp_s <= previous.timestamp_s:
                raise ValueError("Primary sample timestamps must increase strictly.")

        flux = model.initial_flux_linkage_vs
        previous_secondary = 0.0
        output: list[CTSecondarySample] = []
        ratio = model.primary_to_secondary_ratio
        resistance = model.total_secondary_resistance_ohm
        inductance = model.total_secondary_inductance_h

        for index, sample in enumerate(samples):
            ideal = sample.primary_current_a / ratio
            magnetizing = cls._magnetizing_current(model, flux)
            if index == 0:
                secondary = ideal - magnetizing
            else:
                dt = sample.timestamp_s - samples[index - 1].timestamp_s
                denominator = dt * resistance + inductance
                inductive_memory = inductance * previous_secondary
                previous_flux = flux

                def residual(candidate_flux: float) -> float:
                    candidate_secondary = (
                        candidate_flux - previous_flux + inductive_memory
                    ) / denominator
                    return candidate_secondary - (
                        ideal - cls._magnetizing_current(model, candidate_flux)
                    )

                span = max(model.excitation_curve[-1].flux_linkage_vs, abs(flux), 1.0e-9)
                low, high = -span, span
                for _ in range(80):
                    if residual(low) <= 0.0 <= residual(high):
                        break
                    low *= 2.0
                    high *= 2.0
                else:
                    raise ArithmeticError("CT nonlinear flux solve could not bracket a finite solution.")
                for _ in range(80):
                    middle = (low + high) / 2.0
                    value = residual(middle)
                    if abs(value) <= 1.0e-11:
                        low = high = middle
                        break
                    if value < 0.0:
                        low = middle
                    else:
                        high = middle
                flux = (low + high) / 2.0
                secondary = (flux - previous_flux + inductive_memory) / denominator
                magnetizing = cls._magnetizing_current(model, flux)

            if not all(isfinite(v) for v in (flux, secondary, magnetizing)):
                raise ArithmeticError("CT transient integration produced a non-finite state.")
            output.append(CTSecondarySample(
                timestamp_s=sample.timestamp_s,
                primary_current_a=sample.primary_current_a,
                ideal_secondary_current_a=ideal,
                secondary_current_a=secondary,
                magnetizing_current_a=magnetizing,
                flux_linkage_vs=flux,
            ))
            previous_secondary = secondary

        return CTTransientResult(model.ct_id, model.revision, tuple(output))


__all__ = [
    "CTExcitationPoint", "CTTransientModel", "CTPrimarySample",
    "CTSecondarySample", "CTTransientResult", "CTTransientModelManager",
    "CTTransientModelEngine",
]
