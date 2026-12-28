from types import SimpleNamespace

import pytest

from core.application.errors import ValidationError
from core.application.services.electrical_insertion_service import (
    ElectricalInsertionCommandHandlers,
    ElectricalInsertionService,
)
from core.application.services.insertion_contract import INSERTION_CONTRACTS
from core.application.transaction import Transaction
from core.application.commands.insertion_commands import (
    ATTACH_VOLTAGE_INSTRUMENT_SHUNT,
    AttachVoltageInstrumentShuntCommand,
    PrimaryConnectionArrangement,
)
from core.model.endpoint_reference import EndpointReference, EquipmentType
from core.network.electrical_boundary import EndpointCompatibility, EndpointCompatibilityError


@pytest.mark.parametrize("equipment_type", ("potential_transformer", "cvt"))
def test_voltage_transformer_contract_is_shunt_primary(equipment_type):
    contract = INSERTION_CONTRACTS[equipment_type]
    assert contract.insertion_mode == "SHUNT_PRIMARY"


def test_current_transformer_remains_series_primary():
    assert INSERTION_CONTRACTS["current_transformer"].insertion_mode == "SERIES_PRIMARY"


@pytest.mark.parametrize("equipment_type", ("potential_transformer", "cvt"))
def test_series_insertion_service_rejects_voltage_transformer_before_topology_access(equipment_type):
    service = ElectricalInsertionService(command_executor=lambda *_: pytest.fail("No command may execute."))
    command = SimpleNamespace(payload={"equipment_type": equipment_type})
    context = SimpleNamespace(network=object())

    with pytest.raises(ValidationError, match="shunt-connected") as error:
        service.execute(command, context, Transaction())

    assert error.value.code == "SHUNT_INSTRUMENT_REQUIRES_ATTACHMENT"



def _shunt_command(**overrides):
    values = dict(
        equipment_type="potential_transformer",
        primary_endpoint_a=EndpointReference.bus("BUS-1", "attachment-0"),
        primary_endpoint_b=EndpointReference.bus("BUS-2", "attachment-0"),
        insertion_position=(10.0, 20.0),
        creation_parameters={"primary_voltage_kv": 11.0, "secondary_voltage_v": 110.0},
        primary_connection_arrangement=PrimaryConnectionArrangement.PHASE_TO_PHASE,
        primary_conductor_role_a="A",
        primary_conductor_role_b="B",
    )
    values.update(overrides)
    return AttachVoltageInstrumentShuntCommand(**values)


def test_pt_cvt_shunt_command_carries_explicit_primary_arrangement_and_roles():
    command = _shunt_command()
    assert command.payload["primary_connection_arrangement"] == "PHASE_TO_PHASE"
    assert command.payload["primary_conductor_role_a"] == "A"
    assert command.payload["primary_conductor_role_b"] == "B"


def test_pt_cvt_shunt_command_rejects_arrangement_without_both_conductor_roles():
    with pytest.raises(ValueError, match="supplied together"):
        _shunt_command(primary_conductor_role_b=None)


def test_pt_cvt_shunt_command_rejects_duplicate_or_unsupported_conductor_roles():
    with pytest.raises(ValueError, match="distinct"):
        _shunt_command(primary_conductor_role_b="A")
    with pytest.raises(ValueError, match="A, B, C or N"):
        _shunt_command(primary_conductor_role_b="PE")


def test_pt_cvt_shunt_command_rejects_partial_roles_without_arrangement():
    with pytest.raises(ValueError, match="supplied together"):
        _shunt_command(
            primary_connection_arrangement=None,
            primary_conductor_role_a="A",
            primary_conductor_role_b=None,
        )


class _RecordingPhaseGraph:
    def __init__(self, *, reject_role=None):
        self.calls = []
        self.reject_role = reject_role

    def require_unique_topology_node(self, reference, *, conductor_role):
        self.calls.append((reference, conductor_role))
        if conductor_role == self.reject_role:
            raise ValueError(f"no unique {conductor_role} conductor node")


class _PhaseGraphNetwork:
    def __init__(self, graph):
        self.graph = graph

    def build_phase_domain_conductor_snapshot(self):
        return self.graph


@pytest.mark.parametrize(
    "arrangement, role_a, role_b",
    (
        (PrimaryConnectionArrangement.PHASE_TO_PHASE, "A", "B"),
        (PrimaryConnectionArrangement.PHASE_TO_NEUTRAL, "C", "N"),
    ),
)
def test_pt_cvt_primary_phase_mapping_resolves_each_explicit_endpoint_role(
    arrangement, role_a, role_b
):
    graph = _RecordingPhaseGraph()
    resolved_arrangement = ElectricalInsertionService._validate_shunt_primary_phase_mapping(
        network=_PhaseGraphNetwork(graph),
        endpoint_a=EndpointReference.bus("BUS-1", "attachment-0"),
        endpoint_b=EndpointReference.bus("BUS-2", "attachment-1"),
        arrangement=arrangement,
        conductor_role_a=role_a,
        conductor_role_b=role_b,
    )
    assert resolved_arrangement is arrangement
    assert [role for _, role in graph.calls] == [role_a, role_b]


def test_pt_cvt_primary_phase_mapping_rejects_missing_or_ambiguous_core_conductor():
    graph = _RecordingPhaseGraph(reject_role="B")
    with pytest.raises(ValidationError) as error:
        ElectricalInsertionService._validate_shunt_primary_phase_mapping(
            network=_PhaseGraphNetwork(graph),
            endpoint_a=EndpointReference.bus("BUS-1", "attachment-0"),
            endpoint_b=EndpointReference.bus("BUS-2", "attachment-1"),
            arrangement=PrimaryConnectionArrangement.PHASE_TO_PHASE,
            conductor_role_a="A",
            conductor_role_b="B",
        )
    assert error.value.code == "SHUNT_PRIMARY_PHASE_MAPPING_INVALID"


def test_pt_cvt_primary_phase_mapping_rejects_phase_to_earth_until_typed_equipment_endpoint_exists():
    with pytest.raises(ValidationError) as error:
        ElectricalInsertionService._validate_shunt_primary_phase_mapping(
            network=_PhaseGraphNetwork(_RecordingPhaseGraph()),
            endpoint_a=EndpointReference.bus("BUS-1", "attachment-0"),
            endpoint_b=EndpointReference.bus("BUS-2", "attachment-1"),
            arrangement=PrimaryConnectionArrangement.PHASE_TO_EARTH,
            conductor_role_a="A",
            conductor_role_b="EARTH",
        )
    assert error.value.code == "SHUNT_PRIMARY_PHASE_MAPPING_INVALID"


def test_pt_cvt_primary_phase_mapping_requires_explicit_arrangement_and_roles():
    with pytest.raises(ValidationError) as error:
        ElectricalInsertionService._validate_shunt_primary_phase_mapping(
            network=_PhaseGraphNetwork(_RecordingPhaseGraph()),
            endpoint_a=EndpointReference.bus("BUS-1", "attachment-0"),
            endpoint_b=EndpointReference.bus("BUS-2", "attachment-1"),
            arrangement=None,
            conductor_role_a="A",
            conductor_role_b=None,
        )
    assert error.value.code == "SHUNT_PRIMARY_PHASE_MAPPING_REQUIRED"


def test_pt_cvt_primary_mapping_uses_exact_core_bus_attachment_and_phase_role():
    from core.network.phase_domain_conductor_network import (
        PhaseDomainConductorNetwork,
        PhaseDomainConductorNode,
        PhaseDomainNodeKind,
    )
    from core.network.topology_endpoint_reference import TopologyEndpointReference

    endpoint_a = EndpointReference.bus("BUS-1", "attachment-0")
    endpoint_b = EndpointReference.bus("BUS-2", "attachment-1")
    graph = PhaseDomainConductorNetwork(
        project_id="PROJECT-1",
        activation_generation=1,
        topology_revision=7,
        nodes=(
            PhaseDomainConductorNode(
                node_id="bus-1-A",
                kind=PhaseDomainNodeKind.BUS_CONDUCTOR,
                conductor_role="A",
                conductor_id="BUS-1:A",
                bus_id="BUS-1",
                topology_reference=TopologyEndpointReference.from_bus(endpoint_a),
            ),
            PhaseDomainConductorNode(
                node_id="bus-2-B",
                kind=PhaseDomainNodeKind.BUS_CONDUCTOR,
                conductor_role="B",
                conductor_id="BUS-2:B",
                bus_id="BUS-2",
                topology_reference=TopologyEndpointReference.from_bus(endpoint_b),
            ),
        ),
        connections=(),
    )

    ElectricalInsertionService._validate_shunt_primary_phase_mapping(
        network=_PhaseGraphNetwork(graph),
        endpoint_a=endpoint_a,
        endpoint_b=endpoint_b,
        arrangement=PrimaryConnectionArrangement.PHASE_TO_PHASE,
        conductor_role_a="A",
        conductor_role_b="B",
    )


def test_pt_cvt_primary_mapping_rejects_wrong_bus_attachment_even_when_bus_has_phase():
    from core.network.phase_domain_conductor_network import (
        PhaseDomainConductorNetwork,
        PhaseDomainConductorNode,
        PhaseDomainNodeKind,
    )
    from core.network.topology_endpoint_reference import TopologyEndpointReference

    endpoint_a = EndpointReference.bus("BUS-1", "attachment-0")
    endpoint_b = EndpointReference.bus("BUS-2", "attachment-1")
    wrong_endpoint_b = EndpointReference.bus("BUS-2", "attachment-2")
    graph = PhaseDomainConductorNetwork(
        project_id="PROJECT-1",
        activation_generation=1,
        topology_revision=7,
        nodes=(
            PhaseDomainConductorNode(
                node_id="bus-1-A",
                kind=PhaseDomainNodeKind.BUS_CONDUCTOR,
                conductor_role="A",
                conductor_id="BUS-1:A",
                bus_id="BUS-1",
                topology_reference=TopologyEndpointReference.from_bus(endpoint_a),
            ),
            PhaseDomainConductorNode(
                node_id="bus-2-B",
                kind=PhaseDomainNodeKind.BUS_CONDUCTOR,
                conductor_role="B",
                conductor_id="BUS-2:B",
                bus_id="BUS-2",
                topology_reference=TopologyEndpointReference.from_bus(wrong_endpoint_b),
            ),
        ),
        connections=(),
    )

    with pytest.raises(ValidationError) as error:
        ElectricalInsertionService._validate_shunt_primary_phase_mapping(
            network=_PhaseGraphNetwork(graph),
            endpoint_a=endpoint_a,
            endpoint_b=endpoint_b,
            arrangement=PrimaryConnectionArrangement.PHASE_TO_PHASE,
            conductor_role_a="A",
            conductor_role_b="B",
        )
    assert error.value.code == "SHUNT_PRIMARY_PHASE_MAPPING_INVALID"


def test_electrical_insertion_handlers_register_and_delegate_pt_cvt_shunt():
    service = ElectricalInsertionService(
        command_executor=lambda *_: pytest.fail("Series insertion must not be dispatched.")
    )
    handler = ElectricalInsertionCommandHandlers(service)
    calls = []
    expected = object()

    def delegate(command, context, transaction):
        calls.append((command, context, transaction))
        return expected

    service.attach_voltage_instrument_shunt = delegate
    registered = handler.handlers()

    assert all(callable(callback) for callback in registered.values())
    callback = registered[ATTACH_VOLTAGE_INSTRUMENT_SHUNT]
    assert callback.__self__ is handler
    assert callback.__func__ is ElectricalInsertionCommandHandlers.attach_voltage_instrument_shunt

    command, context, transaction = object(), object(), Transaction()
    assert callback(command, context, transaction) is expected
    assert calls == [(command, context, transaction)]


@pytest.mark.parametrize(
    "equipment_type, parameters, field",
    (
        ("breaker", {"closed": "false"}, "closed"),
        ("breaker", {"in_service": 0}, "in_service"),
        ("breaker", {"failed": None}, "failed"),
        ("disconnector", {"closed": "0"}, "closed"),
        ("disconnector", {"in_service": 1}, "in_service"),
    ),
)
def test_switching_insertion_rejects_non_boolean_initial_state_values(
    equipment_type, parameters, field
):
    with pytest.raises(ValidationError) as error:
        ElectricalInsertionService._validate_creation_parameters(
            equipment_type=equipment_type,
            equipment_id="SW-1",
            parameters=parameters,
        )

    assert error.value.code == "INVALID_INSERTION_CREATION_PARAMETERS"
    assert error.value.details["invalid_values"][field] == "must be a boolean"


@pytest.mark.parametrize("equipment_type", ("breaker", "disconnector"))
def test_switching_insertion_accepts_explicit_false_initial_state_values(equipment_type):
    parameters = {"closed": False, "in_service": False}
    if equipment_type == "breaker":
        parameters["failed"] = False
    else:
        parameters.update({"voltage_kv": 11.0, "rated_current_a": 1000.0})

    ElectricalInsertionService._validate_creation_parameters(
        equipment_type=equipment_type,
        equipment_id="SW-2",
        parameters=parameters,
    )



def _phase_endpoint(bus_id):
    from core.network.topology_endpoint_reference import TopologyEndpointReference

    return TopologyEndpointReference.from_bus(
        EndpointReference.bus(bus_id, "attachment-0")
    )


def test_switching_insertion_resolves_matching_physical_conductor_roles():
    endpoint_a = _phase_endpoint("BUS-A")
    endpoint_b = _phase_endpoint("BUS-B")
    nodes = tuple(
        SimpleNamespace(topology_reference=endpoint, conductor_role=role)
        for endpoint in (endpoint_a, endpoint_b)
        for role in ("A", "B", "C")
    )
    network = SimpleNamespace(
        build_phase_domain_conductor_snapshot=lambda: SimpleNamespace(nodes=nodes)
    )

    assert ElectricalInsertionService._resolve_insertion_conductor_roles(
        network=network, endpoint_a=endpoint_a, endpoint_b=endpoint_b
    ) == ("A", "B", "C")


def test_switching_insertion_rejects_mismatched_physical_conductor_roles():
    endpoint_a = _phase_endpoint("BUS-A")
    endpoint_b = _phase_endpoint("BUS-B")
    nodes = tuple(
        SimpleNamespace(topology_reference=endpoint, conductor_role=role)
        for endpoint, roles in (
            (endpoint_a, ("A", "B", "C")),
            (endpoint_b, ("A", "B")),
        )
        for role in roles
    )
    network = SimpleNamespace(
        build_phase_domain_conductor_snapshot=lambda: SimpleNamespace(nodes=nodes)
    )

    with pytest.raises(ValidationError) as error:
        ElectricalInsertionService._resolve_insertion_conductor_roles(
            network=network, endpoint_a=endpoint_a, endpoint_b=endpoint_b
        )

    assert error.value.code == "INSERTION_PHASE_DOMAIN_CONDUCTOR_ROLES_MISMATCH"


def test_switching_insertion_fails_closed_without_phase_domain_snapshot():
    endpoint_a = _phase_endpoint("BUS-A")
    endpoint_b = _phase_endpoint("BUS-B")
    network = SimpleNamespace(
        build_phase_domain_conductor_snapshot=lambda: (_ for _ in ()).throw(
            ValueError("missing physical conductor inventory")
        )
    )

    with pytest.raises(ValidationError) as error:
        ElectricalInsertionService._resolve_insertion_conductor_roles(
            network=network, endpoint_a=endpoint_a, endpoint_b=endpoint_b
        )

    assert error.value.code == "INSERTION_PHASE_DOMAIN_CONSTRUCTION_UNAVAILABLE"


def test_switching_creation_commands_carry_explicit_physical_pole_construction():
    from core.application.commands.breaker_commands import CreateBreakerCommand
    from core.application.commands.model_commands import CreateDisconnectorCommand

    parent = SimpleNamespace(command_id=None, correlation_id=None, causation_id=None)
    breaker = ElectricalInsertionService._creation_command(
        equipment_type="breaker",
        equipment_id="BRK-1",
        parameters={
            "closed": False,
            "phase_domain_pole_states": {"A": False, "B": False, "C": False},
        },
        command=parent,
    )
    disconnector = ElectricalInsertionService._creation_command(
        equipment_type="disconnector",
        equipment_id="DS-1",
        parameters={
            "voltage_kv": 11.0,
            "rated_current_a": 400.0,
            "phase_domain_conductor_roles": ("A", "B", "C"),
        },
        command=parent,
    )

    assert isinstance(breaker, CreateBreakerCommand)
    assert breaker.payload["phase_domain_pole_states"] == {
        "A": False, "B": False, "C": False
    }
    assert isinstance(disconnector, CreateDisconnectorCommand)
    assert disconnector.payload["phase_domain_conductor_roles"] == ("A", "B", "C")



@pytest.mark.parametrize("closed", (True, False))
def test_breaker_insertion_initializes_physical_poles_and_preserves_global_state(closed):
    parameters = ElectricalInsertionService._apply_switching_conductor_construction(
        equipment_type="breaker",
        parameters={"closed": closed},
        conductor_roles=("A", "B", "C"),
    )

    assert parameters["closed"] is closed
    assert parameters["phase_domain_pole_states"] == {
        "A": True, "B": True, "C": True
    }


def test_disconnector_insertion_derives_physical_conductor_roles():
    parameters = ElectricalInsertionService._apply_switching_conductor_construction(
        equipment_type="disconnector",
        parameters={"closed": False},
        conductor_roles=("A", "B", "N"),
    )

    assert parameters["phase_domain_conductor_roles"] == ("A", "B", "N")


def test_switching_insertion_rejects_explicit_pole_map_that_does_not_match_wire():
    with pytest.raises(ValidationError) as error:
        ElectricalInsertionService._apply_switching_conductor_construction(
            equipment_type="breaker",
            parameters={"phase_domain_pole_states": {"A": True, "B": True}},
            conductor_roles=("A", "B", "C"),
        )

    assert error.value.code == "INSERTION_PHASE_DOMAIN_POLE_MAPPING_MISMATCH"



def test_existing_breaker_insertion_preserves_pole_states_and_rejects_missing_construction():
    existing = SimpleNamespace(
        id="BRK-EXISTING",
        phase_domain_pole_states={"A": True, "B": False, "C": True},
    )
    ElectricalInsertionService._validate_existing_switching_conductor_construction(
        equipment=existing,
        equipment_type="breaker",
        conductor_roles=("A", "B", "C"),
    )

    with pytest.raises(ValidationError) as error:
        ElectricalInsertionService._validate_existing_switching_conductor_construction(
            equipment=SimpleNamespace(id="BRK-MISSING", phase_domain_pole_states=None),
            equipment_type="breaker",
            conductor_roles=("A", "B", "C"),
        )

    assert error.value.code == "INSERTION_EXISTING_SWITCHING_CONSTRUCTION_MISMATCH"


def test_switching_creation_validation_rejects_duplicate_normalized_pole_roles():
    with pytest.raises(ValidationError):
        ElectricalInsertionService._validate_creation_parameters(
            equipment_type="breaker",
            equipment_id="BRK-DUPLICATE",
            parameters={"phase_domain_pole_states": {"A": True, "a": False}},
        )


@pytest.mark.parametrize(
    "equipment_type,expected_missing",
    (
        ("breaker", ("voltage_kv", "current_a", "interrupting_ka")),
        ("disconnector", ("voltage_kv", "rated_current_a")),
        ("transformer", ("r", "x", "impedance_base_voltage_kv")),
        (
            "current_transformer",
            ("primary_rated_current_a", "secondary_rated_current_a", "frequency_hz", "polarity"),
        ),
    ),
)
def test_new_series_insertion_requires_canonical_creation_parameters(
    equipment_type, expected_missing
):
    with pytest.raises(ValidationError) as error:
        ElectricalInsertionService._validate_creation_parameters(
            equipment_type=equipment_type,
            equipment_id="INSERT-INCOMPLETE",
            parameters={},
        )

    assert set(expected_missing).issubset(
        set(error.value.details["missing_fields"])
    )


def test_existing_equipment_insertion_does_not_recreate_creation_requirements():
    ElectricalInsertionService._validate_creation_parameters(
        equipment_type="breaker",
        equipment_id="BREAKER-EXISTING",
        parameters={},
        required_fields=(),
    )



@pytest.mark.parametrize(
    "equipment_type,equipment_id,creation_parameters,terminal_roles",
    (
        (
            "potential_transformer",
            "PT-SHUNT-PRESERVE",
            {"primary_voltage_kv": 11.0, "secondary_voltage_v": 110.0},
            ("primary_a", "primary_b"),
        ),
        (
            "cvt",
            "CVT-SHUNT-PRESERVE",
            {
                "rated_primary_voltage_kv": 33.0,
                "rated_secondary_voltage_v": 110.0,
                "frequency_hz": 50.0,
                "polarity": "NORMAL",
            },
            ("H1", "H2"),
        ),
    ),
)
def test_pt_cvt_shunt_service_preserves_original_wire_and_adds_two_primary_leads(
    monkeypatch, equipment_type, equipment_id, creation_parameters, terminal_roles
):
    from core.application.services import electrical_insertion_service as module

    endpoint_a = EndpointReference.bus("BUS-1", "attachment-0")
    endpoint_b = EndpointReference.bus("BUS-2", "attachment-0")
    resolved = {endpoint_a: object(), endpoint_b: object()}

    monkeypatch.setattr(
        module.EndpointResolver,
        "resolve",
        staticmethod(lambda context, reference: resolved[reference]),
    )

    class _PhaseGraph:
        def require_unique_topology_node(self, reference, *, conductor_role):
            return None

    class _Connectivity:
        def __init__(self):
            self.ids = {"original-simple-wire"}

        def contains(self, connection_id):
            return connection_id in self.ids

        def validate(self, network):
            return None

    class _Network:
        def __init__(self):
            self.connectivity = _Connectivity()
            self.equipment = None

        def build_phase_domain_conductor_snapshot(self):
            return _PhaseGraph()

        def get_by_identity(self, equipment_id):
            if self.equipment is None:
                raise KeyError(equipment_id)
            assert self.equipment.id == equipment_id
            return self.equipment

        def validate(self):
            return None

    network = _Network()
    context = SimpleNamespace(network=network)
    from core import network as network_module

    association_calls = []

    class _AssociationResolver:
        def __init__(self, active_network):
            assert active_network is network

        def resolve(self, instrument):
            association_calls.append(instrument)
            return SimpleNamespace(
                primary_connection_arrangement="PHASE_TO_PHASE",
                primary_a_conductor_role="A",
                primary_b_conductor_role="B",
            )

    monkeypatch.setattr(
        network_module,
        "VoltageInstrumentMeasurementAssociationResolver",
        _AssociationResolver,
    )

    def execute_child(child, transaction):
        child_type = type(child).__name__
        if child_type == "CreatePTCommand":
            references = (child.payload["primary_a"], child.payload["primary_b"])
        elif child_type == "CreateCapacitiveVoltageTransformerCommand":
            references = (child.payload["h1_endpoint"], child.payload["h2_endpoint"])
        elif child_type == "CreateSimpleWireConnectionCommand":
            network.connectivity.ids.add(child.payload["connection_id"])
            return SimpleNamespace(success=True, value=object(), message="", metadata={})
        else:
            raise AssertionError(f"Unexpected shunt child command: {child_type}")
        network.equipment = SimpleNamespace(
            id=equipment_id,
            terminals=tuple(
                SimpleNamespace(role=role, endpoint=resolved[reference])
                for role, reference in zip(terminal_roles, references)
            ),
        )
        return SimpleNamespace(
            success=True, value=network.equipment, message="", metadata={}
        )

    service = ElectricalInsertionService(command_executor=execute_child)
    command = _shunt_command(
        equipment_type=equipment_type,
        equipment_id=equipment_id,
        primary_endpoint_a=endpoint_a,
        primary_endpoint_b=endpoint_b,
        creation_parameters=creation_parameters,
    )

    result = service.attach_voltage_instrument_shunt(
        command, context, Transaction()
    )

    assert result.success
    assert network.connectivity.ids.issuperset(
        {"original-simple-wire"}
    )
    added_primary_connections = network.connectivity.ids - {"original-simple-wire"}
    assert len(added_primary_connections) == 2
    assert network.equipment.id == equipment_id
    assert association_calls == [network.equipment]


@pytest.mark.parametrize(
    "equipment_type, insertion_mode, terminal_mapping",
    (
        ("breaker", "SERIES", ("from", "to")),
        ("disconnector", "SERIES", ("from", "to")),
        ("transformer", "SERIES", ("FROM", "TO")),
        ("current_transformer", "SERIES_PRIMARY", ("P1", "P2")),
        ("potential_transformer", "SHUNT_PRIMARY", ("primary_a", "primary_b")),
        ("cvt", "SHUNT_PRIMARY", ("H1", "H2")),
    ),
)
def test_standard_insertion_contract_matrix_is_explicit(
    equipment_type, insertion_mode, terminal_mapping
):
    contract = INSERTION_CONTRACTS[equipment_type]
    assert contract.equipment_type == equipment_type
    assert contract.insertion_mode == insertion_mode
    assert contract.terminal_mapping == terminal_mapping


@pytest.mark.parametrize(
    "equipment_type, parameters, expected_command",
    (
        ("breaker", {"closed": True}, "CreateBreakerCommand"),
        (
            "disconnector",
            {"voltage_kv": 11.0, "rated_current_a": 400.0},
            "CreateDisconnectorCommand",
        ),
        (
            "transformer",
            {
                "r": 0.01,
                "x": 0.08,
                "impedance_basis": "engineering",
                "impedance_base_voltage_kv": 11.0,
                "impedance_base_mva": 10.0,
            },
            "CreateTransformerCommand",
        ),
        ("current_transformer", {}, "CreateCurrentTransformerCommand"),
    ),
)
def test_standard_series_insertion_families_use_canonical_creation_commands(
    equipment_type, parameters, expected_command
):
    parent = SimpleNamespace(command_id=None, correlation_id=None, causation_id=None)
    command = ElectricalInsertionService._creation_command(
        equipment_type=equipment_type,
        equipment_id="INSERT-1",
        parameters=parameters,
        command=parent,
    )
    assert type(command).__name__ == expected_command


def test_current_transformer_series_contract_excludes_measurement_secondary():
    contract = INSERTION_CONTRACTS["current_transformer"]
    assert contract.terminal_mapping == ("P1", "P2")
    assert not {"S1", "S2"}.intersection(contract.terminal_mapping)


@pytest.mark.parametrize("equipment_type", ("potential_transformer", "cvt"))
def test_voltage_transformer_families_are_not_advertised_as_series_insertions(
    equipment_type,
):
    contract = INSERTION_CONTRACTS[equipment_type]
    assert contract.insertion_mode == "SHUNT_PRIMARY"
    assert contract.terminal_mapping not in (("P1", "P2"), ("FROM", "TO"))


def test_cvt_secondary_pair_is_measurement_only_and_never_primary_topology():
    from core.measurement.measurement_channel import (
        MeasurementPhase,
        MeasurementSignalType,
    )
    from core.measurement.measurement_provisioning import MeasurementProvisioning
    from core.model.cvt import CapacitiveVoltageTransformer
    from core.model.endpoint_reference import EndpointReference, EquipmentType

    cvt = CapacitiveVoltageTransformer(
        id="CVT-SECONDARY-ISOLATION",
        rated_primary_voltage_kv=132.0,
        rated_secondary_voltage_v=110.0,
        frequency_hz=50.0,
        polarity="NORMAL",
    )
    h1 = EndpointReference.terminal(
        equipment_type=EquipmentType.CVT, equipment_id=cvt.id, terminal_role="H1",
    )
    x1 = EndpointReference.terminal(
        equipment_type=EquipmentType.CVT, equipment_id=cvt.id, terminal_role="X1",
    )
    x2 = EndpointReference.terminal(
        equipment_type=EquipmentType.CVT, equipment_id=cvt.id, terminal_role="X2",
    )

    assert cvt.h1_terminal.endpoint is None
    assert cvt.h2_terminal.endpoint is None
    assert cvt.x1_terminal.endpoint is None
    assert cvt.x2_terminal.endpoint is None
    assert tuple(terminal.role for terminal in cvt.primary_terminals) == ("H1", "H2")
    assert tuple(terminal.role for terminal in cvt.secondary_terminals) == ("X1", "X2")

    channel = MeasurementProvisioning.provision_channel(
        source=cvt,
        source_terminal=cvt.x1_terminal,
        source_terminal_reference=x1,
        secondary_terminal=cvt.x2_terminal,
        secondary_terminal_reference=x2,
        channel_id="CVT-VOLTAGE-AB",
        signal_type=MeasurementSignalType.VOLTAGE,
        phase=MeasurementPhase.AB,
        unit="V",
        nominal_value=110.0,
    )
    assert channel.source is cvt
    assert channel.source_terminal == x1
    assert channel.secondary_terminal == x2
    assert cvt.x1_terminal.endpoint is None
    assert cvt.x2_terminal.endpoint is None

    with pytest.raises(ValueError, match="secondary terminal"):
        MeasurementProvisioning.provision_channel(
            source=cvt,
            source_terminal=cvt.h1_terminal,
            source_terminal_reference=h1,
            channel_id="INVALID-CVT-PRIMARY-CHANNEL",
            signal_type=MeasurementSignalType.VOLTAGE,
            phase=MeasurementPhase.AB,
            unit="V",
            nominal_value=110.0,
        )


@pytest.mark.parametrize(
    ("equipment_type", "terminal_roles", "expected_domain"),
    (
        ("BREAKER", ("from", "to"), "primary"),
        ("DISCONNECTOR", ("from", "to"), "primary"),
        ("TRANSFORMER", ("FROM", "TO"), "primary"),
        ("CURRENTTRANSFORMER", ("P1", "P2"), "primary"),
        ("CURRENTTRANSFORMER", ("S1", "S2"), "secondary"),
        ("PT", ("primary_a", "primary_b"), "primary"),
        ("PT", ("secondary_a", "secondary_b"), "secondary"),
        ("CVT", ("H1", "H2"), "primary"),
        ("CVT", ("X1", "X2"), "secondary"),
        ("LINE", ("FROM", "TO"), "primary"),
        ("CABLE", ("FROM", "TO"), "primary"),
    ),
)
def test_sld42_primary_and_measurement_secondary_connection_matrix_roles(
    equipment_type, terminal_roles, expected_domain,
):
    for role in terminal_roles:
        reference = EndpointReference.terminal(
            equipment_type=EquipmentType[equipment_type],
            equipment_id=f"EQ-{equipment_type}",
            terminal_role=role,
        )
        assert EndpointCompatibility.domain(reference) == expected_domain


@pytest.mark.parametrize(
    ("equipment_type", "primary_roles", "secondary_roles"),
    (
        ("CURRENTTRANSFORMER", ("P1", "P2"), ("S1", "S2")),
        ("PT", ("primary_a", "primary_b"), ("secondary_a", "secondary_b")),
        ("CVT", ("H1", "H2"), ("X1", "X2")),
    ),
)
def test_sld42_measurement_secondary_never_bypasses_ordinary_simple_wire_boundary(
    equipment_type, primary_roles, secondary_roles,
):
    primary = EndpointReference.terminal(
        equipment_type=EquipmentType[equipment_type],
        equipment_id=f"{equipment_type}-PRIMARY",
        terminal_role=primary_roles[0],
    )
    secondary = EndpointReference.terminal(
        equipment_type=EquipmentType[equipment_type],
        equipment_id=f"{equipment_type}-SECONDARY",
        terminal_role=secondary_roles[0],
    )
    assert EndpointCompatibility.domain(primary) == "primary"
    assert EndpointCompatibility.domain(secondary) == "secondary"
    with pytest.raises(EndpointCompatibilityError, match="Measurement-secondary"):
        EndpointCompatibility.validate_pair(primary, secondary)


def test_sld42_core_connection_matrix_exposes_primary_secondary_and_grounding_policy():
    matrix = EndpointCompatibility.connection_matrix()

    assert matrix["terminal_domains"]["breaker"]["from"] == "primary"
    assert matrix["terminal_domains"]["disconnector"]["to"] == "primary"
    assert matrix["terminal_domains"]["transformer"]["FROM"] == "primary"
    assert matrix["terminal_domains"]["ct"]["P1"] == "primary"
    assert matrix["terminal_domains"]["ct"]["S1"] == "secondary"
    assert matrix["terminal_domains"]["pt"]["primary_a"] == "primary"
    assert matrix["terminal_domains"]["pt"]["secondary_a"] == "secondary"
    assert matrix["terminal_domains"]["cvt"]["H1"] == "primary"
    assert matrix["terminal_domains"]["cvt"]["X1"] == "secondary"
    assert matrix["terminal_domains"]["line"]["FROM"] == "primary"
    assert matrix["terminal_domains"]["cable"]["TO"] == "primary"
    assert matrix["simple_wire"]["measurement_secondary_terminal"] == "REJECT"
    assert matrix["simple_wire"]["same_equipment_terminal_pair"] == "REJECT"
    assert matrix["grounding"]["neutral_to_earth"] == "EXPLICIT_GROUND_ELECTRODE"
    assert matrix["grounding"]["earth_node_to_reference"] == "EXPLICIT_EARTH_RETURN"
    assert matrix["grounding"]["implicit_equipotential_earth"] == "REJECT"
    with pytest.raises(TypeError):
        matrix["simple_wire"]["measurement_secondary_terminal"] = "ALLOW"
