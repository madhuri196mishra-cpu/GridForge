# ============================================================
# File: tests/core/protection/test_function_catalog.py
# GridForge V2 — Protection Function Catalog Tests
# ============================================================

"""Headless tests for canonical Protection function capability declarations."""

from core.protection.distance import DistanceRelay
from core.protection.directional import DirectionalRelay
from core.protection.function_catalog import (
    ProtectionFunctionStatus,
    get_protection_function,
    list_protection_functions,
)
from core.protection.generator_protection import ReversePowerRelay, VoltsPerHertzRelay
from core.protection.overcurrent import (
    EarthIECOvercurrentRelay,
    EarthInstantaneousOvercurrentRelay,
    IECOvercurrentRelay,
    InstantaneousOvercurrentRelay,
    NegativeSequenceOvercurrentRelay,
)
from core.protection.thermal import ThermalOverloadRelay
from core.protection.voltage import OverVoltageRelay, UnderVoltageRelay


def test_catalog_exposes_the_canonical_ansi_function_inventory() -> None:
    assert set(list_protection_functions()) == {
        "50", "51", "50N", "51N", "27", "59", "60", "32", "40", "24",
        "46", "47", "64", "49", "67", "67N", "67G", "68", "78", "81", "87",
        "50BF", "74", "86", "94", "79", "21",
    }


def test_catalog_marks_existing_implemented_functions_canonically() -> None:
    expected = {
        "50": InstantaneousOvercurrentRelay,
        "51": IECOvercurrentRelay,
        "50N": EarthInstantaneousOvercurrentRelay,
        "51N": EarthIECOvercurrentRelay,
        "27": UnderVoltageRelay,
        "59": OverVoltageRelay,
    }
    for code, implementation in expected.items():
        specification = get_protection_function(code)
        assert specification.status is ProtectionFunctionStatus.IMPLEMENTED
        if implementation is not None:
            assert specification.implementation is implementation


def test_catalog_marks_generator_functions_partial_until_lifecycle_closure() -> None:
    expected = {"24": VoltsPerHertzRelay, "32": ReversePowerRelay}
    for code, implementation in expected.items():
        specification = get_protection_function(code)
        assert specification.status is ProtectionFunctionStatus.PARTIAL
        assert specification.implementation is implementation
        assert specification.input_contract is not None
        assert specification.input_contract.function_code == code
        assert specification.settings_contract is None


def test_catalog_marks_partial_existing_functions_without_enabling_them() -> None:
    expected = {
        "21": DistanceRelay,
        "46": NegativeSequenceOvercurrentRelay,
        "49": ThermalOverloadRelay,
        "67": DirectionalRelay,
    }
    for code, implementation in expected.items():
        specification = get_protection_function(code)
        assert specification.status is ProtectionFunctionStatus.PARTIAL
        assert specification.implementation is implementation


def test_catalog_keeps_unimplemented_functions_fail_closed() -> None:
    for code in ("40", "60", "64", "68", "78", "87", "50BF", "74", "86", "94", "79"):
        specification = get_protection_function(code)
        assert specification.status is ProtectionFunctionStatus.NOT_IMPLEMENTED
        assert specification.implementation is None
        assert specification.input_contract is None


def test_catalog_normalizes_function_code() -> None:
    assert get_protection_function(" 51 ").code == "51"


def test_unknown_function_code_is_rejected() -> None:
    try:
        get_protection_function("999")
    except KeyError as exc:
        assert "999" in str(exc)
    else:
        raise AssertionError("Unknown ANSI function code must be rejected.")
