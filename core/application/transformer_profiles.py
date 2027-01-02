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

    def to_mapping(self):
        return {"project_id": self.project_id, "profile_revision": self.revision,
                "activation_generation": self.activation_generation, "profile": self.profile.to_mapping()}

    @classmethod
    def from_mapping(cls, data: Mapping[str, object], *, project_id: str, activation_generation: int):
        if not isinstance(data, Mapping) or set(data) != {"project_id", "profile_revision", "activation_generation", "profile"}:
            raise ValueError("Transformer profile record fields are not canonical.")
        if data["project_id"] != project_id:
            raise ValueError("Transformer profile record belongs to a different project.")
        if data["activation_generation"] != activation_generation:
            raise ValueError("Persisted transformer profile activation generation is not canonical.")
        return cls(project_id, TransformerProfile.from_mapping(data["profile"]),
                   data["profile_revision"], activation_generation)

@dataclass(frozen=True, slots=True)
class TransformerProfileCollection:
    project_id: str
    activation_generation: int
    records: tuple[TransformerProfileRecord, ...] = ()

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
        object.__setattr__(self, "records", tuple(sorted(records, key=lambda item: item.profile.transformer_id)))

    @classmethod
    def empty(cls, project_id: str, activation_generation: int):
        return cls(project_id, activation_generation, ())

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
        revision = 1 if current is None else current.revision + 1
        record = TransformerProfileRecord(self.project_id, profile, revision, self.activation_generation)
        return TransformerProfileCollection(self.project_id, self.activation_generation,
            tuple(item for item in self.records if item.profile.transformer_id != profile.transformer_id) + (record,))

    def remove(self, transformer_id: str, *, expected_revision: int, activation_generation: int):
        if activation_generation != self.activation_generation:
            raise RuntimeError("Stale transformer profile command activation rejected.")
        current = self.get(transformer_id)
        if current is None or current.revision != expected_revision:
            raise RuntimeError("Transformer profile changed since command preparation.")
        return TransformerProfileCollection(self.project_id, self.activation_generation,
            tuple(item for item in self.records if item.profile.transformer_id != transformer_id))

    def validate_network(self, network: Network):
        if not isinstance(network, Network):
            raise TypeError("network must be the active Core Network.")
        for item in self.records:
            transformer = network.get_by_identity(item.profile.transformer_id)
            validate_transformer_profile_windings(item.profile, transformer)

    def to_mapping(self):
        return {"schema": TRANSFORMER_PROFILE_COLLECTION_SCHEMA, "project_id": self.project_id,
                "records": [item.to_mapping() for item in self.records]}

    @classmethod
    def from_mapping(cls, data: Mapping[str, object], *, project_id: str, activation_generation: int):
        if not isinstance(data, Mapping) or set(data) != {"schema", "project_id", "records"}:
            raise ValueError("Transformer profile collection fields are not canonical.")
        if isinstance(data["schema"], bool) or data["schema"] != TRANSFORMER_PROFILE_COLLECTION_SCHEMA:
            raise ValueError("Unsupported transformer profile collection schema.")
        if data["project_id"] != project_id:
            raise ValueError("Transformer profile collection belongs to a different project.")
        raw = data["records"]
        if not isinstance(raw, list):
            raise TypeError("Transformer profile records must be an array.")
        records = tuple(TransformerProfileRecord.from_mapping(item, project_id=project_id,
            activation_generation=activation_generation) for item in raw)
        return cls(project_id, activation_generation, records)
