"""Fail-closed navigation contracts for Application SLD wire diagnostics."""

from types import SimpleNamespace

import pytest

from ui.projection.validation_projection import _diagnostic_navigation_target


@pytest.mark.parametrize(
    "code",
    (
        "SLD_CONNECTION_ENDPOINT_MISMATCH",
        "SLD_ENDPOINT_NODE_UNRESOLVED",
    ),
)
def test_identified_sld_wire_audit_diagnostics_target_the_sld_connection(code):
    issue = SimpleNamespace(
        code=code,
        element_type="SLD_CONNECTION",
        element_id="sld-connection-17",
    )

    assert _diagnostic_navigation_target(issue) == (
        "phase-domain:connection:sld-connection-17",
        "connection",
    )


@pytest.mark.parametrize(
    "issue",
    (
        # This shared audit code may carry a Core connection identity.
        SimpleNamespace(
            code="SLD_WIRE_WITHOUT_CORE",
            element_type="SLD_CONNECTION",
            element_id="core-connection-17",
        ),
        # A supported code in the wrong identity namespace is still unsafe.
        SimpleNamespace(
            code="SLD_ENDPOINT_NODE_UNRESOLVED",
            element_type="SLD_NODE",
            element_id="node-17",
        ),
        SimpleNamespace(
            code="SLD_CONNECTION_ENDPOINT_MISMATCH",
            element_type="SLD_DOCUMENT",
            element_id="document-17",
        ),
        SimpleNamespace(
            code="SLD_ENDPOINT_NODE_UNRESOLVED",
            element_type="SLD_CONNECTION",
            element_id="   ",
        ),
        SimpleNamespace(
            code="SLD_ENDPOINT_NODE_UNRESOLVED",
            element_type="SLD_CONNECTION",
            element_id=None,
        ),
    ),
)
def test_ambiguous_or_malformed_wire_diagnostics_remain_non_navigable(issue):
    assert _diagnostic_navigation_target(issue) is None
