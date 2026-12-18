from core.application.bootstrap import create_application
from core.network import Network
from ui.sld.sld_document import SLDDocument


def test_close_project_deactivates_protection_runtime_and_configuration():
    application = create_application(Network())

    assert application.protection_runtime is not None
    assert application.protection_configuration_service.configuration.project_id == application.project_lifecycle.context.project_id

    application.close_project()

    assert application.project_lifecycle.context is None
    assert application.protection_runtime is None
    assert application.protection_configuration_service.configuration is None


def test_new_project_recreates_protection_state_after_close():
    application = create_application(Network())
    application.configure_project_presentation_contract(
        factory=lambda context: SLDDocument(f"{context.project_id}:sld", project_id=context.project_id),
        serializer=lambda value: value.to_dict(),
        deserializer=lambda data: SLDDocument.from_dict(data),
    )
    first = application.project_lifecycle.context

    application.close_project()
    second = application.new_project("Second")

    assert first is not None
    assert second.project_id != first.project_id
    assert application.protection_runtime is not None
    assert application.protection_configuration_service.configuration.project_id == second.project_id
    assert application.protection_runtime.network is application.project_lifecycle.network


def test_failed_candidate_protection_snapshot_restores_previous_runtime_identity():
    application = create_application(Network())
    application.configure_project_presentation_contract(
        factory=lambda context: SLDDocument(f"{context.project_id}:sld", project_id=context.project_id),
        serializer=lambda value: value.to_dict(),
        deserializer=lambda data: SLDDocument.from_dict(data),
    )
    lifecycle = application.project_lifecycle
    previous_context = lifecycle.context
    previous_network = lifecycle.network
    previous_generation = lifecycle.activation_generation
    previous_configuration = application.protection_configuration_service.configuration
    previous_runtime = application.protection_runtime
    assert previous_runtime is not None

    def fail_after_candidate_project_state(project_id, generation):
        if generation > previous_generation:
            raise RuntimeError("candidate protection snapshot failure")
        configuration = application.protection_configuration_service.configuration
        assert configuration.project_id == project_id
        return configuration.create_snapshot(generation)

    # Configuration of the provider validates the current active generation;
    # the failure is injected only after the candidate ProtectionRuntime has
    # been installed by the project-state activation transaction.
    lifecycle.configure_protection_snapshot_provider(fail_after_candidate_project_state)

    import pytest
    with pytest.raises(RuntimeError, match="candidate protection snapshot failure"):
        lifecycle.new_project("Candidate that must roll back")

    assert lifecycle.context is previous_context
    assert lifecycle.network is previous_network
    assert lifecycle.activation_generation == previous_generation
    assert application.protection_configuration_service.configuration is previous_configuration
    assert application.protection_runtime is previous_runtime
