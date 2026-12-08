"""
Legacy IEC TCC compatibility facade.

All IEC curve normalization, constants, operating-time calculations and
numerical behavior are delegated to core.protection.relay_functions. This
module retains the historical TCCCurve API for callers that have not yet
migrated; it is not an independent calculation engine.
"""

from __future__ import annotations

from types import MappingProxyType
from typing import Iterable

from core.protection.relay_functions import (
    iec_curve_constants,
    iec_time,
    normalize_iec_curve,
)


class TCCCurve:
    """Backward-compatible facade over the canonical IEC calculation layer."""

    _LEGACY_NAMES = {
        "SI": "NORMAL_INVERSE",
        "VI": "VERY_INVERSE",
        "EI": "EXTREMELY_INVERSE",
    }

    # Retain read-only-compatible public shape without owning coefficients.
    IEC_CURVES = MappingProxyType({
        legacy_name: MappingProxyType(iec_curve_constants(canonical))
        for canonical, legacy_name in (
            ("SI", "NORMAL_INVERSE"),
            ("VI", "VERY_INVERSE"),
            ("EI", "EXTREMELY_INVERSE"),
        )
    })

    def __init__(self, curve_type: str = "NORMAL_INVERSE") -> None:
        if not isinstance(curve_type, str):
            raise TypeError("curve_type must be a string.")
        canonical = normalize_iec_curve(curve_type)
        self.curve_type = self._LEGACY_NAMES[canonical]
        constants = iec_curve_constants(canonical)
        self.k = constants["k"]
        self.alpha = constants["alpha"]

    def calculate_time(
        self,
        fault_current: float,
        pickup_current: float,
        TMS: float = 1.0,
    ) -> float:
        """Calculate operating time through the canonical IEC equation."""
        return iec_time(
            current=fault_current,
            pickup=pickup_current,
            curve=self.curve_type,
            TMS=TMS,
        )

    def generate_curve(
        self,
        pickup_current: float,
        TMS: float = 1.0,
        multiplier_range: Iterable[float] | None = None,
    ) -> list[dict]:
        """Generate legacy-shaped points using canonical operating times."""
        if multiplier_range is None:
            multiplier_range = range(1, 21)
        pickup = float(pickup_current)
        points: list[dict] = []
        for multiplier in multiplier_range:
            multiple = float(multiplier)
            current = pickup * multiple
            points.append({
                "current": current,
                "multiple": multiple,
                "time": self.calculate_time(
                    fault_current=current,
                    pickup_current=pickup,
                    TMS=TMS,
                ),
            })
        return points

    def characteristic(self) -> dict:
        """Return canonical IEC curve identity and coefficients."""
        constants = iec_curve_constants(self.curve_type)
        return {
            "curve_type": self.curve_type,
            "k": constants["k"],
            "alpha": constants["alpha"],
        }

    def __repr__(self) -> str:
        return (
            f"<TCCCurve curve={self.curve_type}, "
            f"k={self.k}, alpha={self.alpha}>"
        )


__all__ = ["TCCCurve"]
