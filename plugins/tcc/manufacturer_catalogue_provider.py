"""Plugin-side exact-key adapter for verified manufacturer TCC catalogues.

This adapter contains no manufacturer data or curve equations. A plugin must
supply profiles transcribed and reviewed against its source publications.
"""
from __future__ import annotations

from core.protection.tcc_manufacturer_catalog import TCCManufacturerCatalogue
from core.protection.tcc_provider_contract import (
    TCCCharacteristicRequest,
    TCCCharacteristicResult,
    TCCDeviceFamily,
)


class ManufacturerCatalogueTCCProvider:
    """One-family provider backed exclusively by an exact manufacturer catalogue."""

    def __init__(
        self,
        *,
        provider_id: str,
        provider_version: str,
        device_family: TCCDeviceFamily,
        catalogue: TCCManufacturerCatalogue,
    ) -> None:
        for name, value in (("provider_id", provider_id), ("provider_version", provider_version)):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string.")
        if not isinstance(device_family, TCCDeviceFamily):
            raise TypeError("device_family must be a TCCDeviceFamily.")
        if not isinstance(catalogue, TCCManufacturerCatalogue):
            raise TypeError("catalogue must be a TCCManufacturerCatalogue.")
        self._provider_id = provider_id.strip()
        self._provider_version = provider_version.strip()
        self._device_family = device_family
        self._catalogue = catalogue

    @property
    def provider_id(self) -> str:
        return self._provider_id

    @property
    def provider_version(self) -> str:
        return self._provider_version

    @property
    def supported_families(self) -> frozenset[TCCDeviceFamily]:
        return frozenset((self._device_family,))

    def calculate(self, request: TCCCharacteristicRequest) -> TCCCharacteristicResult:
        if not isinstance(request, TCCCharacteristicRequest):
            raise TypeError("request must be a TCCCharacteristicRequest.")
        if request.device_family is not self._device_family:
            raise ValueError("request device family does not match this provider.")
        if request.manufacturer is None:
            raise ValueError("exact manufacturer/model/characteristic/catalogue revision is required.")
        profile = self._catalogue.resolve(
            manufacturer=request.manufacturer,
            equipment_model=request.equipment_model,
            device_family=request.device_family,
            characteristic_id=request.characteristic_id,
            catalogue_revision=request.catalogue_revision,
        )
        return profile.to_characteristic_result(
            provider_id=self.provider_id,
            provider_version=self.provider_version,
        )


__all__ = ["ManufacturerCatalogueTCCProvider"]
