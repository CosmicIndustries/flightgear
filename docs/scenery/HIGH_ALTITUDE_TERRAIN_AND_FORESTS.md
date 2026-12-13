# High-altitude terrain and forest rendering

**Status:** renderer integration merged to `next`; wildlife/world tests and standalone C++ range smoke test pass. Full FlightGear/SimGear C++ build, CppUnit execution and ROCK 5B runtime validation remain pending.

## Terrain range

The FlightGear tile manager now derives its requested scenery range from:

- viewer height above ground, read from `/position/altitude-agl-ft`;
- geometric line-of-sight horizon using a mean Earth radius of 6,371,008.8 m;
- the existing surface meteorological visibility value at `/environment/visibility-m`, adjusted for the thinner atmosphere along an elevated observer-to-ground line of sight;
- the configured high-altitude scenery range cap.

The legacy static-LOD/visibility limit is preserved through 1,000 m AGL. Between 1,000 m and 10,000 m AGL, the effective range blends toward the usable geometric horizon. Above 10,000 m AGL, it is bounded by the horizon, altitude-adjusted atmospheric extinction and configured cap. The visibility model integrates an exponential atmospheric-density profile along a curved-Earth line of sight to a sea-level target. It increases usable visibility with altitude while retaining haze and METAR as inputs; it does not turn weather visibility off.

### Runtime properties

| Property | Default | Meaning |
|---|---:|---|
| `/sim/rendering/high-altitude-scenery-range-m` | `650000` | Maximum terrain paging/outer LOD range in metres. Set to `0` to disable the extension. |
| `/sim/rendering/high-altitude-scenery-cache-tiles` | `768` | Tile-cache budget; clamped to 128–4096 entries. |

The tile manager filters rectangular-grid corner requests by distance and skips invalid geographic buckets. If the candidate bucket grid exceeds the cache budget, the requested radius is reduced until the set fits. At high latitudes, one-degree longitude buckets become narrow, so the cache budget may limit the usable range below the geometric horizon.
For VPB terrain tiles, the outer tile range alone is insufficient: the loaded VPB scene contains its own distance-based `osg::PagedLOD` hierarchy. The VPB tile entry now extends the farthest range of large-radius terrain PagedLODs to the active terrain range. Small-radius PagedLODs used by local objects/vegetation and pixel-size LODs retain their authored ranges. The extension is applied to loaded tiles without forcing a full scenery reload.

The terrain horizon is a geometric upper bound, not a promise that the simulator has all terrain data loaded or that atmospheric extinction permits visibility to that distance.
For scale, at 30,480 m AGL (100,000 ft), the geometric surface horizon is about 622 km. With the model's 8.4 km scale height and a sea-level target, 80 km surface meteorological visibility yields about 268 km of line-of-sight ground visibility; 120 km yields about 370 km. These are model outputs, not measured forecasts, and actual terrain elevation changes the path.

## Full-area forest LOD assets

The pinned MGA source contains `world/scenery/forest_lod_flightgear_export.py`. It converts the existing polygon-interior coverage masks into FlightGear scenery assets:

- AC3D far-field and regional canopy meshes;
- XML model wrappers with range animations (25–200 km and 200–650 km by default);
- a deterministic canopy texture;
- an STG fragment with `OBJECT_STATIC` entries;
- metadata recording canopy sources and vertical reference.

The meshes use the forest polygon's interior coverage masks, preserving holes and clearings. They are not perimeter-only ribbons. `OBJECT_STATIC` places the model in the tile's Objects directory and lets FlightGear unload it with the scenery tile.
The XML range animations control visibility, but `OBJECT_STATIC` assets are loaded with their parent STG tile; they are not independently paged forest subtiles. Per-mesh `PagedLOD` streaming and target-board memory/draw-call profiling remain follow-up work.

A GeoJSON tile can be exported with the pinned MGA writer. The projection and terrain sampler are deliberately caller-supplied:

```python
from pyproj import Transformer
from forest_lod import TileBounds
from forest_lod_flightgear_export import write_osm_forest_geojson_tile

to_projected = Transformer.from_crs(
    "EPSG:4326", "EPSG:32617", always_xy=True
).transform

write_osm_forest_geojson_tile(
    output_dir=objects_tile_directory,
    stg_filename="tile-id.stg",
    geojson=forest_geojson,
    tile=TileBounds(min_x, min_y, max_x, max_y),
    target_crs="EPSG:32617",
    project_xy=to_projected,
    tile_origin_xy=(tile_center_easting, tile_center_northing),
    tile_origin_lon_lat=(tile_center_longitude, tile_center_latitude),
    terrain_vertical_datum=flightgear_terrain_datum,
    terrain_reference_frame=flightgear_terrain_frame,
    ground_height_sampler=terrain_height_in_flightgear_datum,
)
```

Use the same projected CRS for the OSM polygons, tile bounds, tile origin and terrain sampler. Do not substitute a generic DEM datum or GNSS ellipsoidal height without conversion.

### Elevation requirements

The exporter does not guess terrain elevation or convert vertical datums. Supply either:

1. a ground-height sampler that returns elevation in the exact vertical datum/reference frame used by the FlightGear terrain; or
2. an explicitly referenced constant ground elevation for a small, locally flat patch.

LiDAR canopy-height products, bare-earth DEM values, and GNSS ellipsoidal heights are not interchangeable. Normalize measurements first with the datum-aware elevation-fusion functions and provide the resulting terrain-reference values to the exporter. Radar backscatter is not an elevation measurement.

### Asset-generation limits

- Generated sub-tile extent: at most 8 km.
- Mesh budget: at most 100,000 faces per LOD.
- Larger areas must be split into smaller sub-tiles.
- The far-field surface is a simplified canopy representation; it does not replace near-field individual tree models or measured 3D tree geometry.

The writer places the model/texture/XML files in the tile directory and appends non-duplicate STG entries. Back up scenery tile files before applying generated assets to a production scenery tree.

## Validation

The repository workflow runs:

- a standalone C++ test for the horizon-range helper;
- the MGA wildlife and world/scenery Python suites, including forest mesh export;
- a full FlightGear/SimGear C++ build and CppUnit test-target compile.

Hosted tests do not replace an in-simulator visual check. The ROCK 5B target still requires runtime validation of terrain paging, canopy draw distance, memory use, and frame time.
