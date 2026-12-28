from types import SimpleNamespace

from ui.panels.voltage_transformer_secondary_circuit_panel import PTCVTSecondarySchematic


class _Projection:
    _field = staticmethod(PTCVTSecondarySchematic._field)
    _diagnostic_summary = PTCVTSecondarySchematic._diagnostic_summary
    _diagnostic_targets = PTCVTSecondarySchematic._diagnostic_targets


def _projection(*, diagnostics=None):
    panel = _Projection()
    panel._record = {
        "id": "CVT-CIRCUIT-1",
        "fuse_accessory_id": "FUSE-1",
        "earth_accessory_id": "EARTH-1",
    }
    panel._inventory = SimpleNamespace(
        voltage_transformer_secondary_diagnostics=diagnostics
    )
    return panel


def test_ptcvt_inspector_displays_core_owned_healthy_diagnostic():
    diagnostic = SimpleNamespace(
        circuit_id="CVT-CIRCUIT-1",
        status="HEALTHY",
        findings=(),
    )
    panel = _projection(diagnostics=(diagnostic,))

    assert panel._diagnostic_summary() == ("HEALTHY", "No Core structural findings.")


def test_ptcvt_inspector_fails_closed_when_core_diagnostic_projection_is_unavailable():
    panel = _projection(diagnostics=None)

    status, detail = panel._diagnostic_summary()

    assert status == "UNKNOWN"
    assert "Core PT/CVT diagnostic projection is unavailable" in detail
    assert panel._diagnostic_targets() == ()


def test_ptcvt_inspector_uses_exact_core_finding_targets_without_reclassification():
    diagnostic = SimpleNamespace(
        circuit_id="CVT-CIRCUIT-1",
        status="INVALID",
        findings=(
            SimpleNamespace(
                code="PHYSICAL_HOP_MISSING",
                target_kind="carrier",
                target_id="CORE-A",
            ),
            SimpleNamespace(
                code="PTCVT_PE_BOND_OPEN",
                target_kind="accessory",
                target_id="EARTH-1",
            ),
        ),
    )
    panel = _projection(diagnostics=(diagnostic,))

    assert panel._diagnostic_summary() == (
        "INVALID",
        "PHYSICAL_HOP_MISSING, PTCVT_PE_BOND_OPEN",
    )
    assert panel._diagnostic_targets() == (
        ("PHYSICAL_HOP_MISSING", "carrier", "CORE-A"),
        ("PTCVT_PE_BOND_OPEN", "accessory", "EARTH-1"),
    )


def test_ptcvt_inspector_does_not_reuse_diagnostics_for_another_circuit():
    diagnostic = SimpleNamespace(
        circuit_id="OTHER-CIRCUIT",
        status="HEALTHY",
        findings=(),
    )
    panel = _projection(diagnostics=(diagnostic,))

    status, detail = panel._diagnostic_summary()

    assert status == "UNKNOWN"
    assert "missing or ambiguous" in detail
    assert panel._diagnostic_targets() == ()
