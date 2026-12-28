"""Regression coverage for transient Protection trace current bases."""

from types import SimpleNamespace

import pytest

from core.application.protection_study import _build_transient_relay_current_trace
from core.protection.transient_coordination import RelayCurrentSample


def _trace():
    return SimpleNamespace(
        function_id="relay-51n",
        samples=(RelayCurrentSample(time_s=0.0, current_a=120.0), RelayCurrentSample(time_s=0.1, current_a=80.0)),
    )


def test_51n_transient_trace_is_not_scaled_again_by_ct_ratio():
    bound = SimpleNamespace(provenance={"residual_source_mode": "CBCT", "instrument_ratio": 100.0})
    result = _build_transient_relay_current_trace(_trace(), function_code="51N", bound_sample=bound)
    assert [sample.current_a for sample in result.samples] == [120.0, 80.0]


def test_51n_transient_trace_still_requires_authoritative_ct_ratio():
    bound = SimpleNamespace(provenance={"residual_source_mode": "NEUTRAL_CT", "instrument_ratio": 0.0})
    with pytest.raises(ValueError, match="authoritative positive CT ratio"):
        _build_transient_relay_current_trace(_trace(), function_code="51N", bound_sample=bound)


def test_51_transient_trace_preserves_declared_pickup_basis():
    bound = SimpleNamespace(provenance={})
    result = _build_transient_relay_current_trace(_trace(), function_code="51", bound_sample=bound)
    assert [sample.current_a for sample in result.samples] == [120.0, 80.0]



def test_51n_transient_trace_rejects_missing_residual_source_mode():
    bound = SimpleNamespace(provenance={"instrument_ratio": 100.0})
    with pytest.raises(ValueError, match="explicit NEUTRAL_CT or CBCT"):
        _build_transient_relay_current_trace(_trace(), function_code="51N", bound_sample=bound)


def test_transient_trace_rejects_unsupported_function_code():
    bound = SimpleNamespace(provenance={})
    with pytest.raises(ValueError, match="only ANSI 51/51N"):
        _build_transient_relay_current_trace(_trace(), function_code="50", bound_sample=bound)
