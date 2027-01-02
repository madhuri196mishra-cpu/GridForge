"""Governed Blender interchange for downstream 3D panel design.

GridForge remains the authority for project, panel and electrical equipment
identity. Blender is an optional downstream geometry/layout consumer.
"""
from .interchange import (
    BlenderExchangePackage,
    GeometryAssetReference,
    PanelComponentPlacement,
    PanelDesignSnapshot,
    write_blender_exchange,
)

__all__ = [
    "BlenderExchangePackage",
    "GeometryAssetReference",
    "PanelComponentPlacement",
    "PanelDesignSnapshot",
    "write_blender_exchange",
]
