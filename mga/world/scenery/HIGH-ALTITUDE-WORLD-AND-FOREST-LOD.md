# High-altitude world streaming and full-area forest canopy LOD

**Goal:** keep the world readable at high altitude without requiring a dense individual mesh for every tree. Large forests must remain visible as continuous land-cover masses across their full geographic footprint. They must not collapse into a perimeter ring, a few edge trees, or a bare terrain tile.

## 1. The governing range

For a spherical Earth approximation, the geometric sea-level horizon is

`d = sqrt(h (2R + h))`

where `h` is observer height AGL and `R` is mean Earth radius. At 100,000 ft AGL (30.48 km), the geometric horizon is approximately **624 km**. At 1,000 kt, that distance corresponds to about 20.2 minutes of forward travel.

This is a geometric upper bound, not a promise of clear optical visibility. The usable world range is the intersection of:
1. Earth-curvature / terrain line of sight.
2. Atmospheric extinction and weather visibility.
3. The farthest world tiles actually available to the renderer.

Do not set unlimited METAR visibility or turn off fog to imitate a large world. Haze, cloud, aerosols and precipitation must continue to obscure the world according to the selected weather state. The calculations live in `world/scenery/world_visibility.py`; they are range-planning utilities, not a weather override or renderer hook.

## 2. Forest coverage is an area feature

A forest is not a line of trees around its boundary. Its interior has canopy cover, height, density, texture, gaps, streams, clearings, roads and changes in species composition. At distance, these must remain represented across the polygon interior.

The forest LOD system uses four representations:

| LOD | Representation | Intended use |
|---|---|---|
| Near | Individual tree instances and local understorey | Low-level flight, close terrain, landmarks |
| Mid | Instanced 3D canopy-cluster meshes | Broad forest patches, transition from tree detail |
| Far | Continuous canopy surface atlas, with sub-cell coverage mask and canopy-height/density fields | High-speed flight and regional visibility |
| Regional | Coarse land-cover canopy raster draped over terrain tiles | High-altitude / horizon-scale world representation |

The mesh count falls as the view gets farther away, but the forest footprint does not collapse. The far and regional layers fill cells across the polygon interior. The sub-cell mask preserves lakes, clearings, roads and non-forest holes even when a coarse canopy cell spans them.

The renderer should blend between levels using projected cell size and stable dither/coverage transitions rather than abruptly turning whole forests on or off. The initial pixel thresholds in `ForestLodThresholds` are engineering starting points and must be display-calibrated.

## 3. OSM2City lessons

OSM2City is a procedural FlightGear scenery pipeline: it combines OSM features with existing FlightGear World Scenery and turns semantic tags into plausible scenery objects. Its building pipeline already distinguishes detailed and rough representations, and the scenery documentation explains why dense objects need different LOD ranges. Useful lessons:
- Use semantic features, not just raw polygons: land-use class, roads, buildings, water, power infrastructure and airport facilities have distinct rendering behavior.
- Combine imported source data with existing terrain and elevation instead of creating a parallel, disconnected world.
- Avoid duplicate sources. If OSM/generated buildings or vegetation are authoritative in a tile, do not also fill the same area with unrelated random vegetation.
- Produce geometry in tiles and assign objects to the appropriate LOD rather than generating all detail at every range.

OSM is valuable for forest extent (`landuse=forest`, `natural=wood`) and attributes such as `leaf_type`, `leaf_cycle` and `name` where mapped. OSM tags are incomplete and must not be treated as reliable canopy-height or tree-species measurements. Use remote sensing, LiDAR or a trusted canopy-height model where available; otherwise mark height/species as unknown and use biome-level defaults only as a clearly labelled visual approximation.

## 4. Blackshark.ai / SYNTH3D lessons

Blackshark.ai's public SYNTH3D descriptions and technical material emphasize semantic reconstruction from geospatial inputs, not just draping imagery on a globe. The published pipeline describes combining RGB/NIR or multispectral imagery, digital surface models and vector data, then classifying and reconstructing objects and vegetation into a hierarchical, indexed world.

Adapt that architecture without copying proprietary data or algorithms:
- **Input layers:** orthophoto RGB, near-infrared or multispectral imagery, DEM/DSM, land-cover classification, OSM vectors and available canopy-height rasters.
- **Semantic layer:** forest extent, forest type/biome, canopy cover fraction, canopy height, leaf cycle, confidence and data provenance.
- **Reconstruction layer:** close 3D tree instances, mid canopy clusters, far canopy atlas and regional land-cover texture/height fields.
- **World index:** georeferenced quadtree/tile IDs with source timestamps, resolution, LOD range, cache key and confidence.
- **Streaming layer:** request coarse data for the predicted high-altitude view cone first; load fine tiles around the ownship and along its projected flight path as spare bandwidth and memory allow.

A satellite texture alone is not a forest volume. The combination of semantic coverage, height/roughness fields and terrain-relative canopy surfaces lets the distant forest read as a continuous three-dimensional region.

## 5. FlightGear integration constraints

FlightGear's classic scenery path already separates detailed objects, rough scenery/trees and bare terrain. The documented default ranges are approximately 1.5 km detailed, 9 km rough and 30 km bare; trees fade in around the rough band to reduce sudden forest appearance. Scenery tiles are paged and expired, and the PagedLOD limit is shared with other paged objects, including AI aircraft.

Implications:
- Do not just increase the global PagedLOD cap and assume the world is fixed. More loaded objects cost memory, compile/merge work and draw calls.
- Keep per-tree PagedLOD local. The distant forest should be a small number of canopy/land-cover tiles, not millions of individually paged trunks.
- Read pager file/compile/merge queue sizes, tile load latency, expiry count and memory pressure before tuning cache limits.
- Existing FlightGear scenery LOD ranges are established during scenery loading; changes to them may require a scenery reload.
- Keep terrain and land-cover tile keys geospatially aligned. Reproject source polygons into an appropriate metre-based local CRS before rasterization; never treat longitude/latitude degrees as metres.

## 6. Current implementation

`world/scenery/osm_forest_adapter.py` converts OSM GeoJSON `landuse=forest` and `natural=wood` Polygon/MultiPolygon features into provenance-labelled `ForestPatch` records. The caller injects a projection from longitude/latitude into a local metre-based CRS (normally via pyproj); no inaccurate degrees-as-metres shortcut is used.

`world/scenery/forest_lod.py` currently provides a deterministic, pure-Python tile-data generator:
- Accepts a forest polygon, optional interior holes, projected metre coordinates, biome, canopy height and canopy density.
- Creates four resolution levels (16 m, 64 m, 256 m and 1,024 m cells) for one requested tile.
- Fills all cells intersecting the polygon, including interior cells.
- Emits per-cell coverage masks plus the exact source polygon and hole rings, so a coarse canopy surface can preserve clearings instead of rendering a solid rectangular patch.
- Carries provenance for mapped land-cover, canopy height and canopy density; visual defaults are explicitly labelled as not measured.
- Fails closed when the candidate/output cell budget is exceeded.
- Chooses LOD by projected pixel size, not aircraft type or a fixed distance.

`world/scenery/world_visibility.py` calculates geometric horizon and the conservative minimum of geometry, atmosphere and loaded-world range. Unit tests cover the 100,000-ft case and forest coverage/hole behavior.

**Not yet implemented:** GeoTIFF ingestion, LiDAR/DSM fusion, canopy-height estimation from remote sensing, texture atlas baking, terrain draping, FlightGear model/material hookup, flight-path prefetch, and ROCK 5B+ runtime profiling. The OSM adapter handles vector forest footprints only; it does not infer canopy height or species from missing tags. The current output is a tested data contract/generator, not a finished FlightGear rendering integration.

## 7. Performance and validation gates

Benchmark 1 km, 4 km and 16 km forest tiles with:
- Solid forest, fragmented woodland, mixed deciduous/evergreen, clearings, lakes, road corridors and narrow hedgerows.
- Near/mid/far/regional cells generated independently and as a full LOD transition.
- Vertex/index counts, mask/atlas bytes, draw calls, pager queue sizes, tile latency, CPU/GPU time and resident memory.
- 250, 500 and 1,000 kt low-level passes, plus high-altitude views at 10,000, 30,000, 60,000 and 100,000 ft AGL.
- Cloud, haze, dusk, night and low-visibility weather cases.

Acceptance requires the full forest footprint to remain recognizable at range without false clearings being filled, while terrain/weather visibility remains truthful. No ROCK 5B+ performance result is claimed until measured on the board.
