"""OSM GeoJSON forest-feature adapter.

The caller supplies the coordinate transform, normally a pyproj transformer
from RFC 7946 longitude/latitude into a local metre-based UTM/AEQD CRS. This
module deliberately does not ship an inaccurate home-grown map projection.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from typing import Callable, Mapping, Sequence

from forest_lod import ForestPatch, Point, Ring


def _parse_length_m(value) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        result = float(value)
        return result if math.isfinite(result) and result > 0.0 else None
    match = re.fullmatch(r"\s*([0-9]+(?:\.[0-9]+)?)\s*(?:m|metres?|meters?)?\s*", str(value), re.I)
    if not match:
        return None
    result = float(match.group(1))
    return result if math.isfinite(result) and result > 0.0 else None


def _parse_density(properties: Mapping) -> tuple[float, str]:
    if "canopy_density" in properties:
        try:
            density = float(properties["canopy_density"])
            if math.isfinite(density) and 0.0 <= density <= 1.0:
                return density, "OSM-tag:canopy_density"
        except (TypeError, ValueError):
            pass
    for key in ("canopy_cover", "crown_cover"):
        if key not in properties:
            continue
        try:
            value = float(str(properties[key]).strip().rstrip("%"))
        except (TypeError, ValueError):
            continue
        if math.isfinite(value) and 0.0 <= value <= 100.0:
            return value / 100.0, f"OSM-tag:{key}"
    return 0.82, "visual-default-not-measured"


def _biome(properties: Mapping) -> str:
    leaf_type = str(properties.get("leaf_type", "unclassified")).strip().lower()
    leaf_cycle = str(properties.get("leaf_cycle", "unclassified")).strip().lower()
    allowed_type = {"broadleaved", "needleleaved", "mixed", "unclassified"}
    allowed_cycle = {"deciduous", "evergreen", "mixed", "unclassified"}
    if leaf_type not in allowed_type:
        leaf_type = "unclassified"
    if leaf_cycle not in allowed_cycle:
        leaf_cycle = "unclassified"
    return f"forest-{leaf_type}-{leaf_cycle}"


def _project_ring(
    coordinates: Sequence[Sequence[float]],
    project_xy: Callable[[float, float], Point],
    *,
    name: str,
) -> Ring:
    projected = []
    for index, coordinate in enumerate(coordinates):
        if len(coordinate) < 2:
            raise ValueError(f"{name}[{index}] requires longitude and latitude")
        lon, lat = float(coordinate[0]), float(coordinate[1])
        if not math.isfinite(lon) or not math.isfinite(lat):
            raise ValueError(f"{name}[{index}] has non-finite coordinates")
        if not -180.0 <= lon <= 180.0 or not -90.0 <= lat <= 90.0:
            raise ValueError(f"{name}[{index}] is outside longitude/latitude bounds")
        x, y = project_xy(lon, lat)
        x, y = float(x), float(y)
        if not math.isfinite(x) or not math.isfinite(y):
            raise ValueError(f"{name}[{index}] projection returned non-finite coordinates")
        projected.append((x, y))
    ring = tuple(projected)
    if len(ring) >= 2 and ring[0] == ring[-1]:
        ring = ring[:-1]
    if len(ring) < 3:
        raise ValueError(f"{name} must have at least three vertices")
    return ring


def _stable_id(feature: Mapping, feature_index: int, polygon_index: int) -> str:
    identifier = feature.get("id")
    if identifier is None:
        identifier = feature.get("properties", {}).get("osm_id")
    if identifier is None:
        raw = json.dumps(feature.get("geometry"), sort_keys=True, separators=(",", ":"))
        identifier = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
    return f"osm-forest-{identifier}-{feature_index}-{polygon_index}"


def _feature_to_polygons(geometry: Mapping) -> list[list[Sequence[Sequence[float]]]]:
    kind = geometry.get("type")
    coordinates = geometry.get("coordinates")
    if kind == "Polygon":
        return [coordinates]
    if kind == "MultiPolygon":
        return list(coordinates)
    raise ValueError(f"expected Polygon or MultiPolygon, got {kind!r}")


def load_osm_forest_patches(
    geojson: Mapping,
    *,
    target_crs: str,
    project_xy: Callable[[float, float], Point],
    default_canopy_height_m: float = 18.0,
    default_texture_key: str = "forest-unclassified",
) -> list[ForestPatch]:
    """Convert OSM forest/wood GeoJSON features into area-preserving forest patches.

    Accepted source features are `landuse=forest` or `natural=wood`.
    OSM height and canopy-cover tags are used only when explicitly present and
    parseable. Missing measurements receive labelled visual defaults; those
    defaults are never marked as LiDAR/DSM measurements.
    """
    if not target_crs.strip():
        raise ValueError("target_crs must be a metre-based projected CRS")
    if any(token in target_crs.lower() for token in ("4326", "wgs84", "longlat", "degree")):
        raise ValueError("target_crs must be projected in metres")
    default_height = float(default_canopy_height_m)
    if not math.isfinite(default_height) or default_height <= 0.0 or default_height > 120.0:
        raise ValueError("default_canopy_height_m must be in (0, 120]")
    features = geojson.get("features") if geojson.get("type") == "FeatureCollection" else [geojson]
    if not isinstance(features, list):
        raise ValueError("GeoJSON FeatureCollection requires a features list")

    result: list[ForestPatch] = []
    for feature_index, feature in enumerate(features):
        if feature.get("type") != "Feature":
            raise ValueError(f"features[{feature_index}] is not a GeoJSON Feature")
        properties = feature.get("properties") or {}
        landuse = str(properties.get("landuse", "")).lower()
        natural = str(properties.get("natural", "")).lower()
        if not (landuse == "forest" or natural == "wood"):
            continue
        geometry = feature.get("geometry")
        if not isinstance(geometry, Mapping):
            raise ValueError(f"forest feature {feature_index} has no geometry")

        biome = _biome(properties)
        texture_key = f"forest-{biome.removeprefix('forest-')}"
        height_value = properties.get("canopy_height", properties.get("tree:height"))
        parsed_height = _parse_length_m(height_value)
        if parsed_height is None:
            canopy_height = default_height
            height_source = "visual-default-not-measured"
        else:
            canopy_height = parsed_height
            height_source = (
                "OSM-tag:canopy_height"
                if "canopy_height" in properties else "OSM-tag:tree:height"
            )
        density, density_source = _parse_density(properties)
        landcover_source = "OSM:landuse=forest" if landuse == "forest" else "OSM:natural=wood"

        for polygon_index, rings in enumerate(_feature_to_polygons(geometry)):
            if not rings:
                continue
            exterior = _project_ring(
                rings[0], project_xy,
                name=f"features[{feature_index}].geometry.exterior",
            )
            holes = tuple(
                _project_ring(
                    ring, project_xy,
                    name=f"features[{feature_index}].geometry.holes[{hole_index}]",
                )
                for hole_index, ring in enumerate(rings[1:])
            )
            result.append(ForestPatch(
                patch_id=_stable_id(feature, feature_index, polygon_index),
                crs=target_crs,
                exterior=exterior,
                holes=holes,
                biome=biome,
                canopy_height_m=canopy_height,
                canopy_density=density,
                texture_key=texture_key or default_texture_key,
                landcover_source=landcover_source,
                canopy_height_source=height_source,
                canopy_density_source=density_source,
            ))
    return result
