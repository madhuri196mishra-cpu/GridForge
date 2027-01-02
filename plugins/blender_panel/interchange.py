"""Revision-bound, fail-closed interchange from GridForge to Blender.

This module deliberately does not infer 3D geometry from SLD/DWG symbols.
Every imported solid must be an explicitly referenced, reviewed GLB asset.
GridForge identities and source revision are retained as Blender custom props.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
import os
import re
from pathlib import Path, PurePosixPath
import shutil
from typing import Any


_SCHEMA_VERSION = 1
_ASSET_FORMAT = "glb"
_SOURCE_KINDS = frozenset({"panel", "equipment", "accessory"})


def _required_text(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    return value.strip()


def _vector3(value: object, name: str, *, positive: bool = False) -> tuple[float, float, float]:
    try:
        items = tuple(value)  # type: ignore[arg-type]
    except TypeError as exc:
        raise TypeError(f"{name} must contain three finite numbers") from exc
    if len(items) != 3:
        raise ValueError(f"{name} must contain three finite numbers")
    result: list[float] = []
    for item in items:
        if isinstance(item, bool) or not isinstance(item, (int, float)) or not math.isfinite(float(item)):
            raise ValueError(f"{name} must contain three finite numbers")
        number = float(item)
        if positive and number <= 0:
            raise ValueError(f"{name} values must be positive")
        result.append(number)
    return tuple(result)  # type: ignore[return-value]


def _safe_asset_path(value: str) -> str:
    path = PurePosixPath(_required_text(value, "relative_path"))
    if "\\\\" in value or ":" in value or "\\x00" in value or path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise ValueError("asset relative_path must be a safe package-relative path")
    if path.suffix.casefold() != ".glb":
        raise ValueError("only reviewed binary glTF (.glb) assets are supported in schema v1")
    return path.as_posix()


@dataclass(frozen=True, slots=True)
class GeometryAssetReference:
    """One reviewed GLB solid with immutable source provenance and content hash."""

    asset_id: str
    relative_path: str
    sha256: str
    source_kind: str
    source_id: str
    source_revision: str
    review_reference: str
    origin_reference: str
    format: str = _ASSET_FORMAT
    geometry_units: str = "m"

    def __post_init__(self) -> None:
        for field in ("asset_id", "source_kind", "source_id", "source_revision", "review_reference", "origin_reference"):
            object.__setattr__(self, field, _required_text(getattr(self, field), field))
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", self.asset_id) or self.asset_id in {".", ".."}:
            raise ValueError("asset_id must be a safe filename token")
        if self.source_kind not in {"manufacturer_model", "engineer_authored", "approved_library"}:
            raise ValueError("source_kind must identify manufacturer_model, engineer_authored or approved_library")
        path = _safe_asset_path(self.relative_path)
        object.__setattr__(self, "relative_path", path)
        digest = _required_text(self.sha256, "sha256").casefold()
        if len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest):
            raise ValueError("sha256 must be a 64-character hexadecimal digest")
        object.__setattr__(self, "sha256", digest)
        if self.format != _ASSET_FORMAT or self.geometry_units != "m":
            raise ValueError("schema v1 accepts GLB geometry expressed in metres only")


@dataclass(frozen=True, slots=True)
class PanelComponentPlacement:
    """Explicit placement of one canonical GridForge object in panel-local coordinates."""

    placement_id: str
    source_kind: str
    source_id: str
    asset_id: str
    location_mm: tuple[float, float, float]
    rotation_degrees: tuple[float, float, float]
    dimensions_mm: tuple[float, float, float]
    mounting_interface_id: str | None = None

    def __post_init__(self) -> None:
        for field in ("placement_id", "source_kind", "source_id", "asset_id"):
            object.__setattr__(self, field, _required_text(getattr(self, field), field))
        if self.source_kind not in _SOURCE_KINDS:
            raise ValueError(f"source_kind must be one of {sorted(_SOURCE_KINDS)}")
        object.__setattr__(self, "location_mm", _vector3(self.location_mm, "location_mm"))
        object.__setattr__(self, "rotation_degrees", _vector3(self.rotation_degrees, "rotation_degrees"))
        object.__setattr__(self, "dimensions_mm", _vector3(self.dimensions_mm, "dimensions_mm", positive=True))
        if self.mounting_interface_id is not None:
            object.__setattr__(
                self, "mounting_interface_id",
                _required_text(self.mounting_interface_id, "mounting_interface_id"),
            )


@dataclass(frozen=True, slots=True)
class PanelDesignSnapshot:
    """Detached, revision-bound physical layout supplied by an Application read model."""

    project_id: str
    panel_id: str
    source_revision: str
    coordinate_frame_id: str
    enclosure_dimensions_mm: tuple[float, float, float]
    placements: tuple[PanelComponentPlacement, ...]
    geometry_assets: tuple[GeometryAssetReference, ...]

    def __post_init__(self) -> None:
        for field in ("project_id", "panel_id", "source_revision", "coordinate_frame_id"):
            object.__setattr__(self, field, _required_text(getattr(self, field), field))
        object.__setattr__(
            self, "enclosure_dimensions_mm",
            _vector3(self.enclosure_dimensions_mm, "enclosure_dimensions_mm", positive=True),
        )
        placements = tuple(self.placements)
        assets = tuple(self.geometry_assets)
        if not placements:
            raise ValueError("PanelDesignSnapshot requires explicit panel and equipment placements")
        if not assets or any(not isinstance(item, GeometryAssetReference) for item in assets):
            raise ValueError("geometry_assets must contain reviewed GeometryAssetReference records")
        if any(not isinstance(item, PanelComponentPlacement) for item in placements):
            raise TypeError("placements must contain PanelComponentPlacement records")
        panel_placements = [
            item for item in placements
            if item.source_kind == "panel" and item.source_id == self.panel_id
        ]
        if len(panel_placements) != 1:
            raise ValueError("exactly one placement must identify the canonical panel enclosure")
        if panel_placements[0].dimensions_mm != self.enclosure_dimensions_mm:
            raise ValueError("panel enclosure placement dimensions must match enclosure_dimensions_mm")
        if len({item.placement_id for item in placements}) != len(placements):
            raise ValueError("placement_id values must be unique")
        if len({item.asset_id for item in assets}) != len(assets):
            raise ValueError("geometry asset IDs must be unique")
        equipment_ids = [item.source_id for item in placements if item.source_kind == "equipment"]
        if len(set(equipment_ids)) != len(equipment_ids):
            raise ValueError("a canonical equipment identity may be placed only once in a panel snapshot")
        asset_ids = {item.asset_id for item in assets}
        referenced_asset_ids = {item.asset_id for item in placements}
        if referenced_asset_ids != asset_ids:
            raise ValueError("geometry assets must be referenced by placements exactly; unused assets are not allowed")
        object.__setattr__(self, "placements", placements)
        object.__setattr__(self, "geometry_assets", assets)

    def to_mapping(self) -> dict[str, Any]:
        """Return deterministic JSON-compatible interchange data."""
        return {
            "schema_version": _SCHEMA_VERSION,
            "authority": "gridforge",
            "consumer": "blender",
            "project_id": self.project_id,
            "panel_id": self.panel_id,
            "source_revision": self.source_revision,
            "coordinate_frame_id": self.coordinate_frame_id,
            "units": {"layout": "mm", "geometry": "m", "rotation": "degrees"},
            "enclosure_dimensions_mm": list(self.enclosure_dimensions_mm),
            "geometry_assets": [
                {
                    "asset_id": item.asset_id,
                    "relative_path": item.relative_path,
                    "sha256": item.sha256,
                    "source_kind": item.source_kind,
                    "source_id": item.source_id,
                    "source_revision": item.source_revision,
                    "review_reference": item.review_reference,
                    "origin_reference": item.origin_reference,
                    "format": item.format,
                    "geometry_units": item.geometry_units,
                }
                for item in sorted(self.geometry_assets, key=lambda value: value.asset_id)
            ],
            "placements": [
                {
                    "placement_id": item.placement_id,
                    "source_kind": item.source_kind,
                    "source_id": item.source_id,
                    "asset_id": item.asset_id,
                    "location_mm": list(item.location_mm),
                    "rotation_degrees": list(item.rotation_degrees),
                    "dimensions_mm": list(item.dimensions_mm),
                    "mounting_interface_id": item.mounting_interface_id,
                }
                for item in sorted(self.placements, key=lambda value: value.placement_id)
            ],
        }


_BLENDER_IMPORT_SCRIPT = r'''"""Run inside Blender: blender --background --python import_gridforge_panel.py -- <manifest.json>."""
import hashlib
import json
import math
from pathlib import Path
import sys
import bpy
from mathutils import Euler

def fail(message):
    raise RuntimeError("GridForge panel import refused: " + message)

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
if len(args) != 1:
    fail("supply exactly one exchange manifest path")
manifest_path = Path(args[0]).resolve()
manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
if manifest.get("schema_version") != 1 or manifest.get("authority") != "gridforge":
    fail("unsupported schema or missing GridForge authority")
if manifest.get("units") != {"layout": "mm", "geometry": "m", "rotation": "degrees"}:
    fail("unsupported coordinate units")

asset_root = manifest_path.parent
assets = {}
for asset in manifest["geometry_assets"]:
    path = (asset_root / asset["relative_path"]).resolve()
    if asset_root not in path.parents or not path.is_file():
        fail("asset path escapes package or is missing: " + asset["asset_id"])
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != asset["sha256"]:
        fail("asset hash mismatch: " + asset["asset_id"])
    if asset["format"] != "glb" or asset["geometry_units"] != "m":
        fail("unsupported geometry format or units: " + asset["asset_id"])
    assets[asset["asset_id"]] = path

scene = bpy.context.scene
scene.unit_settings.system = "METRIC"
scene.unit_settings.length_unit = "MILLIMETERS"
collection_name = "GridForge_" + manifest["panel_id"]
collection = bpy.data.collections.get(collection_name)
if collection is None:
    collection = bpy.data.collections.new(collection_name)
    scene.collection.children.link(collection)

for placement in manifest["placements"]:
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(assets[placement["asset_id"]]))
    imported = [obj for obj in bpy.data.objects if obj not in before]
    if len(imported) != 1:
        fail("schema v1 requires exactly one Blender object per GLB asset: " + placement["asset_id"])
    for obj in imported:
        for old_collection in tuple(obj.users_collection):
            old_collection.objects.unlink(obj)
        collection.objects.link(obj)
        obj.rotation_euler = Euler((0.0, 0.0, 0.0), "XYZ")
        obj.dimensions = tuple(float(v) / 1000.0 for v in placement["dimensions_mm"])
        obj.location = tuple(float(v) / 1000.0 for v in placement["location_mm"])
        obj.rotation_euler = Euler(tuple(math.radians(float(v)) for v in placement["rotation_degrees"]), "XYZ")
        obj["gridforge_project_id"] = manifest["project_id"]
        obj["gridforge_panel_id"] = manifest["panel_id"]
        obj["gridforge_source_revision"] = manifest["source_revision"]
        obj["gridforge_coordinate_frame_id"] = manifest["coordinate_frame_id"]
        obj["gridforge_placement_id"] = placement["placement_id"]
        obj["gridforge_source_kind"] = placement["source_kind"]
        obj["gridforge_source_id"] = placement["source_id"]
        obj["gridforge_geometry_asset_id"] = placement["asset_id"]
        obj["gridforge_geometry_origin_reference"] = next(
            asset["origin_reference"] for asset in manifest["geometry_assets"]
            if asset["asset_id"] == placement["asset_id"]
        )
        obj["gridforge_declared_dimensions_mm"] = tuple(placement["dimensions_mm"])
        obj["gridforge_mounting_interface_id"] = placement.get("mounting_interface_id") or ""
print("GridForge panel assets imported. Blender edits are downstream visualization/design and do not update GridForge engineering data.")
'''


@dataclass(frozen=True, slots=True)
class BlenderExchangePackage:
    """Paths written for one immutable GridForge-to-Blender exchange."""

    manifest_path: Path
    importer_path: Path
    copied_assets: tuple[Path, ...]


def write_blender_exchange(
    snapshot: PanelDesignSnapshot,
    *,
    asset_root: str | Path,
    output_directory: str | Path,
) -> BlenderExchangePackage:
    """Write a hash-verified GLB package and Blender importer; never mutate GridForge."""
    if not isinstance(snapshot, PanelDesignSnapshot):
        raise TypeError("snapshot must be PanelDesignSnapshot")
    source_root = Path(asset_root).resolve()
    destination = Path(output_directory).resolve()
    if not source_root.is_dir():
        raise ValueError("asset_root must be an existing directory")
    if not destination.is_dir():
        raise ValueError("output_directory must be an existing directory")

    package_assets = destination / "assets"
    package_assets.mkdir(exist_ok=True)
    copied: list[Path] = []
    for asset in sorted(snapshot.geometry_assets, key=lambda value: value.asset_id):
        source = (source_root / asset.relative_path).resolve()
        if source_root not in source.parents or not source.is_file():
            raise ValueError(f"Geometry asset is missing or escapes asset_root: {asset.asset_id}")
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        if digest != asset.sha256:
            raise ValueError(f"Geometry asset SHA-256 mismatch: {asset.asset_id}")
        target = package_assets / f"{asset.asset_id}.glb"
        shutil.copyfile(source, target)
        copied.append(target)

    mapping = snapshot.to_mapping()
    for asset, target in zip(sorted(snapshot.geometry_assets, key=lambda value: value.asset_id), copied):
        next(item for item in mapping["geometry_assets"] if item["asset_id"] == asset.asset_id)["relative_path"] = target.relative_to(destination).as_posix()

    manifest_path = destination / "gridforge_panel_exchange.json"
    temporary_manifest = manifest_path.with_suffix(".json.tmp")
    temporary_manifest.write_text(
        json.dumps(mapping, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary_manifest, manifest_path)

    importer_path = destination / "import_gridforge_panel.py"
    temporary_importer = importer_path.with_suffix(".py.tmp")
    temporary_importer.write_text(_BLENDER_IMPORT_SCRIPT, encoding="utf-8")
    os.replace(temporary_importer, importer_path)
    return BlenderExchangePackage(manifest_path, importer_path, tuple(copied))


__all__ = [
    "BlenderExchangePackage",
    "GeometryAssetReference",
    "PanelComponentPlacement",
    "PanelDesignSnapshot",
    "write_blender_exchange",
]
