"""Application-owned transformer profile revision aggregate."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Mapping
from core.network import Network
from plugins.transformer.profile import TransformerProfile, validate_transformer_profile_windings

TRANSFORMER_PROFILE_COLLECTION_SCHEMA = 1

@dataclass(frozen=True, slots=True)
class TransformerProfileRecord:
    project_id: str
    profile: TransformerProfile
    revision: int
    activation_generation: int

    def __post_init__(self):
        if not isinstance(self.project_id, str) or not self.project_id or self.project_id != self.project_id.strip():
            raise ValueError("project_id must be canonical non-empty text.")
        if not isinstance(self.profile, TransformerProfile):
            raise TypeError("profile must be a TransformerProfile.")
        for name in ("revision", "activation_generation"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{name} must be a positive integer.")

from uuid import uuid4
from .command import Command

PUT_TRANSFORMER_PROFILE = "transformer_profile.put"
REMOVE_TRANSFORMER_PROFILE = "transformer_profile.remove"

class PutTransformerProfileCommand(Command):
    def __init__(self, *, profile: TransformerProfile, expected_revision: int | None,
                 project_id: str, activation_generation: int):
        if not isinstance(profile, TransformerProfile):
            raise TypeError("profile must be a TransformerProfile.")
        super().__init__(command_type=PUT_TRANSFORMER_PROFILE, payload={
            "profile": profile, "expected_revision": expected_revision,
            "project_id": project_id, "activation_generation": activation_generation,
        }, command_id=uuid4())

class RemoveTransformerProfileCommand(Command):
    def __init__(self, *, transformer_id: str, expected_revision: int,
                 project_id: str, activation_generation: int):
        if not isinstance(transformer_id, str) or not transformer_id:
            raise ValueError("transformer_id must be canonical non-empty text.")
        super().__init__(command_type=REMOVE_TRANSFORMER_PROFILE, payload={
            "transformer_id": transformer_id, "expected_revision": expected_revision,
            "project_id": project_id, "activation_generation": activation_generation,
        }, command_id=uuid4())

class TransformerProfileCommandHandlers:
    def __init__(self, application):
        self._application = application

    def handlers(self):
        return {
            PUT_TRANSFORMER_PROFILE: self.put,
            REMOVE_TRANSFORMER_PROFILE: self.remove,
        }

    def _replace(self, replacement, transaction):
        app = self._application
        lifecycle = app.project_lifecycle
        current = app._transformer_profile_collection
        project_id, generation, network = lifecycle.context.project_id, lifecycle.activation_generation, lifecycle.network
        if current.project_id != project_id or current.activation_generation != generation:
            raise RuntimeError("Transformer profile aggregate is outside the active project scope.")
        app._transformer_profile_collection = replacement
        def undo():
            if (app.project_lifecycle.context is None
                or app.project_lifecycle.context.project_id != project_id
                or app.project_lifecycle.activation_generation != generation
                or app.project_lifecycle.network is not network
                or app._transformer_profile_collection is not replacement):
                raise RuntimeError("Stale transformer profile undo rejected.")
            app._transformer_profile_collection = current
        try:
            transaction.record_undo(undo)
        except BaseException:
            app._transformer_profile_collection = current
            raise
        return replacement

    def put(self, command, _context, transaction):
        app = self._application
        payload = command.payload
        lifecycle = app.project_lifecycle
        if lifecycle.context is None or payload["project_id"] != lifecycle.context.project_id or payload["activation_generation"] != lifecycle.activation_generation:
            raise RuntimeError("Transformer profile command belongs to a stale project activation.")
        replacement = app._transformer_profile_collection.put(
            payload["profile"], expected_revision=payload["expected_revision"],
            activation_generation=lifecycle.activation_generation, network=lifecycle.network)
        self._replace(replacement, transaction)
        from .results import ApplicationResult
        return ApplicationResult.success_result(message="Transformer profile revision committed.",
            metadata={"transformer_id": payload["profile"].transformer_id,
                      "profile_revision": replacement.get(payload["profile"].transformer_id).revision})

    def remove(self, command, _context, transaction):
        app = self._application
        payload = command.payload
        lifecycle = app.project_lifecycle
        if lifecycle.context is None or payload["project_id"] != lifecycle.context.project_id or payload["activation_generation"] != lifecycle.activation_generation:
            raise RuntimeError("Transformer profile command belongs to a stale project activation.")
        replacement = app._transformer_profile_collection.remove(
            payload["transformer_id"], expected_revision=payload["expected_revision"],
            activation_generation=lifecycle.activation_generation)
        self._replace(replacement, transaction)
        from .results import ApplicationResult
        return ApplicationResult.success_result(message="Transformer profile removed.",
            metadata={"transformer_id": payload["transformer_id"]})

class TransformerProfileApplicationService:
    def __init__(self, application):
        self._application = application

    @property
    def collection(self):
        return self._application._transformer_profile_collection

    def put(self, profile: TransformerProfile, *, expected_revision: int | None):
        lifecycle = self._application.project_lifecycle
        if lifecycle.context is None:
            raise RuntimeError("Transformer profile authoring requires an active project.")
        return self._application.execute(PutTransformerProfileCommand(
            profile=profile, expected_revision=expected_revision,
            project_id=lifecycle.context.project_id,
            activation_generation=lifecycle.activation_generation))

    def remove(self, transformer_id: str, *, expected_revision: int):
        lifecycle = self._application.project_lifecycle
        if lifecycle.context is None:
            raise RuntimeError("Transformer profile authoring requires an active project.")
        return self._application.execute(RemoveTransformerProfileCommand(
            transformer_id=transformer_id, expected_revision=expected_revision,
            project_id=lifecycle.context.project_id,
            activation_generation=lifecycle.activation_generation))

    def to_mapping(self):
        return {"project_id": self.project_id, "profile_revision": self.revision,
                "profile": self.profile.to_mapping()}

    @classmethod
    def from_mapping(cls, data: Mapping[str, object], *, project_id: str, activation_generation: int):
        if not isinstance(data, Mapping) or set(data) != {"project_id", "profile_revision", "profile"}:
            raise ValueError("Transformer profile record fields are not canonical.")
        if data["project_id"] != project_id:
            raise ValueError("Transformer profile record belongs to a different project.")
        return cls(project_id, TransformerProfile.from_mapping(data["profile"]),
                   data["profile_revision"], activation_generation)

@dataclass(frozen=True, slots=True)
class TransformerProfileCollection:
    project_id: str
    activation_generation: int
    records: tuple[TransformerProfileRecord, ...] = ()
    revision_history: tuple[tuple[str, int], ...] = ()

    def __post_init__(self):
        if not isinstance(self.project_id, str) or not self.project_id or self.project_id != self.project_id.strip():
            raise ValueError("project_id must be canonical non-empty text.")
        if isinstance(self.activation_generation, bool) or not isinstance(self.activation_generation, int) or self.activation_generation < 1:
            raise ValueError("activation_generation must be a positive integer.")
        records = tuple(self.records)
        if any(not isinstance(item, TransformerProfileRecord) for item in records):
            raise TypeError("records must contain TransformerProfileRecord values.")
        ids = [item.profile.transformer_id for item in records]
        if len(ids) != len(set(ids)):
            raise ValueError("Transformer profile collection contains duplicate transformer identities.")
        if any(item.project_id != self.project_id or item.activation_generation != self.activation_generation for item in records):
            raise ValueError("Transformer profile record project or activation identity is stale.")
        history = tuple(self.revision_history)
        seen = set()
        for item in history:
            if not isinstance(item, tuple) or len(item) != 2:
                raise TypeError("revision_history must contain (transformer_id, revision) pairs.")
            key, value = item
            if not isinstance(key, str) or not key or key != key.strip() or key in seen:
                raise ValueError("revision_history transformer identities must be unique canonical strings.")
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError("revision_history values must be positive integers.")
            seen.add(key)
        highwater = dict(history)
        for item in records:
            if highwater.get(item.profile.transformer_id) != item.revision:
                raise ValueError("Active transformer profile revision must equal its persisted high-water mark.")
        object.__setattr__(self, "records", tuple(sorted(records, key=lambda item: item.profile.transformer_id)))
        object.__setattr__(self, "revision_history", tuple(sorted(history)))

    @classmethod
    def empty(cls, project_id: str, activation_generation: int):
        return cls(project_id, activation_generation, (), ())

    def get(self, transformer_id: str):
        return next((item for item in self.records if item.profile.transformer_id == transformer_id), None)

    def put(self, profile: TransformerProfile, *, expected_revision: int | None,
            activation_generation: int, network: Network):
        if activation_generation != self.activation_generation:
            raise RuntimeError("Stale transformer profile command activation rejected.")
        if not isinstance(network, Network):
            raise TypeError("network must be the active Core Network.")
        transformer = network.get_by_identity(profile.transformer_id)
        validate_transformer_profile_windings(profile, transformer)
        current = self.get(profile.transformer_id)
        if (current.revision if current is not None else None) != expected_revision:
            raise RuntimeError("Transformer profile changed since command preparation.")
        highwater = dict(self.revision_history)
        revision = highwater.get(profile.transformer_id, 0) + 1
        record = TransformerProfileRecord(self.project_id, profile, revision, self.activation_generation)
        records = tuple(item for item in self.records if item.profile.transformer_id != profile.transformer_id) + (record,)
        highwater[profile.transformer_id] = revision
        return TransformerProfileCollection(self.project_id, self.activation_generation, records, tuple(highwater.items()))

    def remove(self, transformer_id: str, *, expected_revision: int, activation_generation: int):
        if activation_generation != self.activation_generation:
            raise RuntimeError("Stale transformer profile command activation rejected.")
        current = self.get(transformer_id)
        if current is None or current.revision != expected_revision:
            raise RuntimeError("Transformer profile changed since command preparation.")
        return TransformerProfileCollection(self.project_id, self.activation_generation,
            tuple(item for item in self.records if item.profile.transformer_id != transformer_id), self.revision_history)

    def validate_network(self, network: Network):
        if not isinstance(network, Network):
            raise TypeError("network must be the active Core Network.")
        for item in self.records:
            transformer = network.get_by_identity(item.profile.transformer_id)
            validate_transformer_profile_windings(item.profile, transformer)

    def rebind(self, activation_generation: int):
        if isinstance(activation_generation, bool) or not isinstance(activation_generation, int) or activation_generation < 1:
            raise ValueError("activation_generation must be a positive integer.")
        records = tuple(TransformerProfileRecord(self.project_id, item.profile, item.revision, activation_generation)
                        for item in self.records)
        return TransformerProfileCollection(self.project_id, activation_generation, records, self.revision_history)


    def to_mapping(self):
        return {"schema": TRANSFORMER_PROFILE_COLLECTION_SCHEMA, "project_id": self.project_id,
                "records": [item.to_mapping() for item in self.records],
                "revision_history": [{"transformer_id": key, "revision": revision} for key, revision in self.revision_history]}

    @classmethod
    def from_mapping(cls, data: Mapping[str, object], *, project_id: str, activation_generation: int):
        if not isinstance(data, Mapping) or set(data) != {"schema", "project_id", "records", "revision_history"}:
            raise ValueError("Transformer profile collection fields are not canonical.")
        if isinstance(data["schema"], bool) or data["schema"] != TRANSFORMER_PROFILE_COLLECTION_SCHEMA:
            raise ValueError("Unsupported transformer profile collection schema.")
        if data["project_id"] != project_id:
            raise ValueError("Transformer profile collection belongs to a different project.")
        raw, raw_history = data["records"], data["revision_history"]
        if not isinstance(raw, list) or not isinstance(raw_history, list):
            raise TypeError("Transformer profile records and revision_history must be arrays.")
        records = tuple(TransformerProfileRecord.from_mapping(item, project_id=project_id,
            activation_generation=activation_generation) for item in raw)
        history = []
        for item in raw_history:
            if not isinstance(item, Mapping) or set(item) != {"transformer_id", "revision"}:
                raise ValueError("Transformer profile revision history entry is not canonical.")
            history.append((item["transformer_id"], item["revision"]))
        return cls(project_id, activation_generation, records, tuple(history))
