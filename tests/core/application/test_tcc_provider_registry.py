from __future__ import annotations

import pytest

from core.application.tcc_provider_registry import (
    TCCProviderDescriptor,
    TCCProviderRegistrationError,
    TCCProviderRegistry,
    TCCProviderResolutionError,
)
from core.protection.tcc_provider_contract import (
    TCCCharacteristicPoint,
    TCCCharacteristicRequest,
    TCCCharacteristicResult,
    TCCDeviceFamily,
)


class _Provider:
    def __init__(self, provider_id: str, family: TCCDeviceFamily = TCCDeviceFamily.FUSE):
        self._provider_id = provider_id
        self._family = family

    @property
    def provider_id(self):
        return self._provider_id

    @property
    def provider_version(self):
        return "1.2.0"

    @property
    def supported_families(self):
        return frozenset({self._family})

    def calculate(self, request):
        return TCCCharacteristicResult(
            provider_id=self.provider_id,
            provider_version=self.provider_version,
            standard="manufacturer",
            characteristic_id="fuse-fast",
            points=(
                TCCCharacteristicPoint(10.0, 10.0),
                TCCCharacteristicPoint(100.0, 0.1),
            ),
        )


def _descriptor(provider_id: str, family=TCCDeviceFamily.FUSE):
    return TCCProviderDescriptor(
        provider_id=provider_id,
        provider_version="1.2.0",
        plugin_id="test.fuse",
        supported_families=frozenset({family}),
    )


def _request(family=TCCDeviceFamily.FUSE):
    return TCCCharacteristicRequest(
        device_id="F1",
        project_id="P1",
        configuration_revision="cfg-1",
        device_family=family,
        inputs=(),
    )


def test_register_discover_and_calculate_validated_characteristic():
    registry = TCCProviderRegistry()
    factory = lambda: _Provider("test.fuse.provider")
    registry.register(_descriptor("test.fuse.provider"), factory)

    assert registry.descriptor("test.fuse.provider").plugin_id == "test.fuse"
    assert registry.descriptors("test.fuse") == (_descriptor("test.fuse.provider"),)
    result = registry.calculate(_request(), provider_id="test.fuse.provider")
    assert result.provider_id == "test.fuse.provider"
    assert len(result.points) == 2


def test_resolution_refuses_ambiguous_provider_selection():
    registry = TCCProviderRegistry()
    registry.register(_descriptor("provider.a"), lambda: _Provider("provider.a"))
    registry.register(_descriptor("provider.b"), lambda: _Provider("provider.b"))

    with pytest.raises(TCCProviderResolutionError, match="select an explicit provider"):
        registry.resolve(_request())


def test_resolution_refuses_unsupported_device_family():
    registry = TCCProviderRegistry()
    registry.register(_descriptor("provider.fuse"), lambda: _Provider("provider.fuse"))

    with pytest.raises(TCCProviderResolutionError, match="No available TCC provider"):
        registry.resolve(_request(TCCDeviceFamily.RECLOSER))


def test_registration_rejects_descriptor_instance_mismatch():
    registry = TCCProviderRegistry()
    with pytest.raises(TCCProviderRegistrationError, match="identity does not match"):
        registry.register(
            _descriptor("declared.provider"),
            lambda: _Provider("different.provider"),
        )


def test_unregistration_is_factory_identity_checked():
    registry = TCCProviderRegistry()
    factory = lambda: _Provider("provider.a")
    registry.register(_descriptor("provider.a"), factory)

    with pytest.raises(TCCProviderRegistrationError, match="different factory"):
        registry.unregister("provider.a", expected_factory=lambda: _Provider("provider.a"))

    registry.unregister("provider.a", expected_factory=factory)
    assert registry.descriptors() == ()


def test_result_provider_provenance_must_match_registration():
    class _WrongProvenanceProvider(_Provider):
        def calculate(self, request):
            return TCCCharacteristicResult(
                provider_id="spoofed.provider",
                provider_version=self.provider_version,
                standard="manufacturer",
                characteristic_id="curve",
                points=(
                    TCCCharacteristicPoint(10.0, 10.0),
                    TCCCharacteristicPoint(100.0, 0.1),
                ),
            )

    registry = TCCProviderRegistry()
    registry.register(
        _descriptor("provider.a"),
        lambda: _WrongProvenanceProvider("provider.a"),
    )
    with pytest.raises(TCCProviderResolutionError, match="does not match"):
        registry.calculate(_request(), provider_id="provider.a")
