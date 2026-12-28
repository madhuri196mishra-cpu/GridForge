"""Trusted operator authorization provider contract for Protection commissioning.

Implementations must authenticate the operator and sign the exact immutable
request. UI text fields and caller-supplied signatures are not trusted providers.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Protocol

from core.application.protection_runtime_state import ProtectionRuntimeDispositionAuthorization
from core.application.services.measurement_channel_service import ProducerClockEpochTransitionAuthorization


class ProtectionOperatorAuthorizationProvider(Protocol):
    """External identity/key-management adapter; never implemented by the UI."""

    def authorize_producer_epoch_transition(
        self, request: Mapping[str, Any]
    ) -> ProducerClockEpochTransitionAuthorization:
        """Authenticate an operator and sign one exact producer epoch transition."""
        ...

    def authorize_runtime_snapshot_disposition(
        self, request: Mapping[str, Any]
    ) -> ProtectionRuntimeDispositionAuthorization:
        """Authenticate an operator and sign one exact incompatible snapshot disposition."""
        ...
