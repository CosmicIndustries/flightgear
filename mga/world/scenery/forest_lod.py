"""Area-preserving multi-resolution forest canopy tile generation.

Input geometry must already be in a metre-based projected CRS (for example a
local UTM zone or local azimuthal-equidistant projection). This module does not
pretend longitude/latitude degrees are metres and does not render FlightGear
objects itself. It creates deterministic, area-filled canopy cells for a
renderer/exporter to turn into tree instances, canopy clusters, canopy atlases
or regional land-cover tiles.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import math
from typing import Iterable, Sequence

Point = tuple[float, float]
Ring = tuple[Point, ...]


def _number(name: str, value: float) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be numeric")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite")
    return result


def _positive(name: str, value: float) -> float:
    result = _number(name, value)
    if result <= 0.0:
        raise ValueError(f"{name} must be greater than zero")
    return result


def _normalise_ring(name: str, points: Sequence[Sequence[float]]) -> Ring:
    result = tuple((_number(f"{name}.x", p[0]), _number(f"{name}.y", p[1])) for p in points)
    if len(result) >= 2 and result[0] == result[-1]:
        result = result[:-1]
    if len(result) < 3:
        raise ValueError(f"{name} must have at least three distinct points")
    if len(set(result)) < 3:
        raise ValueError(f"{name} must have at least three distinct points")
    return result


@dataclass(frozen=True)
class ForestPatch:
    patch_id: str
    crs: str
    exterior: Ring
    holes: tuple[Ring, ...] = ()
    biome: str = "temperate-deciduous-mixed"
    canopy_height_m: float = 18.0
    canopy_density: float = 0.82
    texture_key: str = "forest-temperate-mixed"
    landcover_source: str = "unspecified"
    canopy_height_source: str = "visual-biome-default-not-measured"
    canopy_density_source: str = "visual-biome-default-not-measured"
    ground_elevation_m: float | None = None
    vertical_datum: str | None = None
    vertical_reference_frame: str | None = None
    canopy_height_uncertainty_m: float | None = None

    def __post_init__(self) -> None:
        if not self.patch_id.strip():
            raise ValueError("patch_id must not be empty")
        if not self.crs.strip():
            raise ValueError("crs must identify a metre-based projected coordinate system")
        if any(token in self.crs.lower() for token in ("4326", "wgs84", "longlat", "degree")):
            raise ValueError("forest geometry must be projected into metre units, not longitude/latitude")
        object.__setattr__(self, "exterior", _normalise_ring("exterior", self.exterior))
        object.__setattr__(
            self, "holes",
            tuple(_normalise_ring(f"holes[{i}]", ring) for i, ring in enumerate(self.holes)),
        )
        height = _positive("canopy_height_m", self.canopy_height_m)
        if height > 120.0:
            raise ValueError("canopy_height_m exceeds 120 m safety bound; check units")
        density = _number("canopy_density", self.canopy_density)
        if not 0.0 <= density <= 1.0:
            raise ValueError("canopy_density must be in [0, 1]")
        if not self.biome.strip() or not self.texture_key.strip():
            raise ValueError("biome and texture_key must not be empty")
        if not self.landcover_source.strip() or not self.canopy_height_source.strip() or not self.canopy_density_source.strip():
            raise ValueError("forest source/provenance fields must not be empty")
        if self.ground_elevation_m is not None:
            object.__setattr__(self, "ground_elevation_m", _number("ground_elevation_m", self.ground_elevation_m))
            if not self.vertical_datum or not self.vertical_reference_frame:
                raise ValueError("ground elevation requires vertical datum and reference frame")
        elif self.vertical_datum is not None or self.vertical_reference_frame is not None:
            raise ValueError("vertical datum and reference frame require a ground elevation")
        if self.canopy_height_uncertainty_m is not None:
            object.__setattr__(
                self, "canopy_height_uncertainty_m",
                _positive("canopy_height_uncertainty_m", self.canopy_height_uncertainty_m),
            )


@dataclass(frozen=True)
class TileBounds:
    min_x: float
    min_y: float
    max_x: float
    max_y: float

    def __post_init__(self) -> None:
        for name in ("min_x", "min_y", "max_x", "max_y"):
            object.__setattr__(self, name, _number(name, getattr(self, name)))
        if self.max_x <= self.min_x or self.max_y <= self.min_y:
            raise ValueError("tile bounds must have positive width and height")


@dataclass(frozen=True)
class ForestLodLevel:
    name: str
    cell_size_m: float
    representation: str


DEFAULT_FOREST_LOD_LEVELS = (
    ForestLodLevel("near", 16.0, "individual-tree-instances"),
    ForestLodLevel("mid", 64.0, "3d-canopy-cluster-meshes"),
    ForestLodLevel("far", 256.0, "continuous-canopy-surface-atlas"),
    ForestLodLevel("regional", 1024.0, "regional-landcover-canopy-raster"),
)


@dataclass(frozen=True)
class ForestCanopyCell:
    patch_id: str
    lod: str
    representation: str
    cell_i: int
    cell_j: int
    bounds_m: tuple[float, float, float, float]
    coverage_fraction: float
    canopy_height_m: float
    canopy_density: float
    biome: str
    texture_key: str
    landcover_source: str
    canopy_height_source: str
    canopy_density_source: str
    ground_elevation_m: float | None
    vertical_datum: str | None
    vertical_reference_frame: str | None
    canopy_height_uncertainty_m: float | None
    deterministic_seed: int
    coverage_mask: tuple[str, ...]


@dataclass(frozen=True)
class ForestLodThresholds:
    individual_tree_min_px: float = 12.0
    canopy_cluster_min_px: float = 2.0
    canopy_atlas_min_px: float = 0.35
    regional_patch_min_px: float = 0.12

    def __post_init__(self) -> None:
        names = (
            "individual_tree_min_px", "canopy_cluster_min_px",
            "canopy_atlas_min_px", "regional_patch_min_px",
        )
        for name in names:
            object.__setattr__(self, name, _positive(name, getattr(self, name)))
        values = [getattr(self, name) for name in names]
        if not all(a > b for a, b in zip(values, values[1:])):
            raise ValueError("forest LOD pixel thresholds must be strictly descending")


def _point_on_segment(point: Point, a: Point, b: Point, epsilon: float = 1e-8) -> bool:
    cross = (point[1] - a[1]) * (b[0] - a[0]) - (point[0] - a[0]) * (b[1] - a[1])
    if abs(cross) > epsilon:
        return False
    dot = (point[0] - a[0]) * (b[0] - a[0]) + (point[1] - a[1]) * (b[1] - a[1])
    if dot < -epsilon:
        return False
    length_sq = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2
    return dot <= length_sq + epsilon


def _inside_ring(point: Point, ring: Ring) -> bool:
    x, y = point
    inside = False
    for i, a in enumerate(ring):
        b = ring[(i + 1) % len(ring)]
        if _point_on_segment(point, a, b):
            return True
        if (a[1] > y) != (b[1] > y):
            crossing_x = (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) + a[0]
            if x < crossing_x:
                inside = not inside
    return inside


def _inside_patch(point: Point, patch: ForestPatch) -> bool:
    return _inside_ring(point, patch.exterior) and not any(
        _inside_ring(point, hole) for hole in patch.holes
    )


def _inside_rect(point: Point, rect: tuple[float, float, float, float]) -> bool:
    x, y = point
    return rect[0] <= x <= rect[2] and rect[1] <= y <= rect[3]


def _orient(a: Point, b: Point, c: Point) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _segments_intersect(a: Point, b: Point, c: Point, d: Point) -> bool:
    o1, o2, o3, o4 = _orient(a, b, c), _orient(a, b, d), _orient(c, d, a), _orient(c, d, b)
    epsilon = 1e-8
    if ((o1 > epsilon and o2 < -epsilon) or (o1 < -epsilon and o2 > epsilon)) and (
        (o3 > epsilon and o4 < -epsilon) or (o3 < -epsilon and o4 > epsilon)
    ):
        return True
    return (
        (abs(o1) <= epsilon and _point_on_segment(c, a, b))
        or (abs(o2) <= epsilon and _point_on_segment(d, a, b))
        or (abs(o3) <= epsilon and _point_on_segment(a, c, d))
        or (abs(o4) <= epsilon and _point_on_segment(b, c, d))
    )


def _cell_intersects_exterior(rect: tuple[float, float, float, float], ring: Ring) -> bool:
    x0, y0, x1, y1 = rect
    corners = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
    if any(_inside_ring(point, ring) for point in corners):
        return True
    if any(_inside_rect(point, rect) for point in ring):
        return True
    rect_edges = (
        ((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)),
        ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0)),
    )
    for i, a in enumerate(ring):
        b = ring[(i + 1) % len(ring)]
        if any(_segments_intersect(a, b, c, d) for c, d in rect_edges):
            return True
    return False


def _coverage_mask(
    patch: ForestPatch,
    rect: tuple[float, float, float, float],
    samples_per_axis: int,
) -> tuple[tuple[str, ...], float]:
    """Return a compact sub-cell mask so coarse canopy tiles preserve clearings."""
    x0, y0, x1, y1 = rect
    rows = []
    inside = 0
    total = samples_per_axis * samples_per_axis
    for row in range(samples_per_axis):
        y = y0 + (row + 0.5) * (y1 - y0) / samples_per_axis
        bits = []
        for col in range(samples_per_axis):
            x = x0 + (col + 0.5) * (x1 - x0) / samples_per_axis
            covered = _inside_patch((x, y), patch)
            bits.append("1" if covered else "0")
            inside += int(covered)
        rows.append("".join(bits))
    return tuple(rows), inside / total


def _cell_fully_in_hole(
    rect: tuple[float, float, float, float],
    holes: tuple[Ring, ...],
) -> bool:
    """Avoid the false-positive where an exterior ring encloses a cell in a hole."""
    x0, y0, x1, y1 = rect
    probes = (
        (x0, y0), (x1, y0), (x1, y1), (x0, y1),
        ((x0 + x1) * 0.5, (y0 + y1) * 0.5),
    )
    return any(all(_inside_ring(point, hole) for point in probes) for hole in holes)


def _seed(patch_id: str, lod: str, i: int, j: int) -> int:
    payload = f"{patch_id}|{lod}|{i}|{j}".encode("utf-8")
    return int.from_bytes(hashlib.blake2b(payload, digest_size=4).digest(), "big")


def build_forest_tile(
    patch: ForestPatch,
    tile: TileBounds,
    *,
    levels: Sequence[ForestLodLevel] = DEFAULT_FOREST_LOD_LEVELS,
    samples_per_axis: int = 8,
    max_cells_per_level: int = 65_536,
) -> dict:
    """Create full-area canopy cells at multiple scales inside one terrain tile.

    Every intersecting interior cell is represented. The far and regional
    layers are filled over the polygon footprint, not reduced to a boundary
    ring. Holes remain holes (e.g. clearings, lakes and developed parcels).
    """
    if samples_per_axis < 2 or samples_per_axis > 16:
        raise ValueError("samples_per_axis must be from 2 through 16")
    if max_cells_per_level < 1:
        raise ValueError("max_cells_per_level must be positive")
    if not levels:
        raise ValueError("at least one forest LOD level is required")
    if len({level.name for level in levels}) != len(levels):
        raise ValueError("forest LOD level names must be unique")
    for level in levels:
        _positive(f"{level.name}.cell_size_m", level.cell_size_m)
        if not level.name.strip() or not level.representation.strip():
            raise ValueError("forest LOD name and representation must not be empty")

    xs = [point[0] for point in patch.exterior]
    ys = [point[1] for point in patch.exterior]
    min_x, max_x = max(min(xs), tile.min_x), min(max(xs), tile.max_x)
    min_y, max_y = max(min(ys), tile.min_y), min(max(ys), tile.max_y)
    if min_x >= max_x or min_y >= max_y:
        return {
            "schema_version": "1.0.0",
            "patch_id": patch.patch_id,
            "crs": patch.crs,
            "tile_bounds_m": [tile.min_x, tile.min_y, tile.max_x, tile.max_y],
            "coverage_mode": "full-area-interior-cells",
            "boundary_only": False,
            "levels": {level.name: [] for level in levels},
            "empty_intersection": True,
        }

    output = {}
    for level in levels:
        size = float(level.cell_size_m)
        start_i = math.floor(min_x / size)
        end_i = math.ceil(max_x / size) - 1
        start_j = math.floor(min_y / size)
        end_j = math.ceil(max_y / size) - 1
        candidate_count = (end_i - start_i + 1) * (end_j - start_j + 1)
        if candidate_count > max_cells_per_level * 16:
            raise RuntimeError(
                f"{level.name} candidate grid {candidate_count} exceeds safety ceiling "
                f"{max_cells_per_level * 16}; subdivide the tile before processing"
            )
        cells: list[ForestCanopyCell] = []
        for j in range(start_j, end_j + 1):
            for i in range(start_i, end_i + 1):
                raw_rect = (i * size, j * size, (i + 1) * size, (j + 1) * size)
                rect = (
                    max(raw_rect[0], tile.min_x), max(raw_rect[1], tile.min_y),
                    min(raw_rect[2], tile.max_x), min(raw_rect[3], tile.max_y),
                )
                if rect[0] >= rect[2] or rect[1] >= rect[3]:
                    continue
                mask, fraction = _coverage_mask(patch, rect, samples_per_axis)
                if _cell_fully_in_hole(rect, patch.holes):
                    continue
                if fraction <= 0.0 and not _cell_intersects_exterior(rect, patch.exterior):
                    continue
                if fraction <= 0.0:
                    # A narrow polygon edge may cross a cell without hitting
                    # one of the coverage samples. Preserve that boundary sliver
                    # as one deterministic sub-cell instead of dropping it.
                    rows = [list(row) for row in mask]
                    middle = samples_per_axis // 2
                    rows[middle][middle] = "1"
                    mask = tuple("".join(row) for row in rows)
                    fraction = 1.0 / (samples_per_axis * samples_per_axis)
                cells.append(ForestCanopyCell(
                    patch_id=patch.patch_id,
                    lod=level.name,
                    representation=level.representation,
                    cell_i=i,
                    cell_j=j,
                    bounds_m=rect,
                    coverage_fraction=min(1.0, max(fraction, 1.0 / (samples_per_axis ** 2))),
                    canopy_height_m=patch.canopy_height_m,
                    canopy_density=patch.canopy_density,
                    biome=patch.biome,
                    texture_key=patch.texture_key,
                    landcover_source=patch.landcover_source,
                    canopy_height_source=patch.canopy_height_source,
                    canopy_density_source=patch.canopy_density_source,
                    ground_elevation_m=patch.ground_elevation_m,
                    vertical_datum=patch.vertical_datum,
                    vertical_reference_frame=patch.vertical_reference_frame,
                    canopy_height_uncertainty_m=patch.canopy_height_uncertainty_m,
                    deterministic_seed=_seed(patch.patch_id, level.name, i, j),
                    coverage_mask=mask,
                ))
                if len(cells) > max_cells_per_level:
                    raise RuntimeError(
                        f"{level.name} output exceeded {max_cells_per_level} cells; "
                        "subdivide the tile or select a coarser local level"
                    )
        output[level.name] = [
            {
                "patch_id": cell.patch_id,
                "lod": cell.lod,
                "representation": cell.representation,
                "cell": [cell.cell_i, cell.cell_j],
                "bounds_m": list(cell.bounds_m),
                "coverage_fraction": round(cell.coverage_fraction, 6),
                "canopy_height_m": cell.canopy_height_m,
                "canopy_density": cell.canopy_density,
                "biome": cell.biome,
                "texture_key": cell.texture_key,
                "landcover_source": cell.landcover_source,
                "canopy_height_source": cell.canopy_height_source,
                "canopy_density_source": cell.canopy_density_source,
                "ground_elevation_m": cell.ground_elevation_m,
                "vertical_datum": cell.vertical_datum,
                "vertical_reference_frame": cell.vertical_reference_frame,
                "canopy_height_uncertainty_m": cell.canopy_height_uncertainty_m,
                "seed": cell.deterministic_seed,
                "coverage_mask": list(cell.coverage_mask),
            }
            for cell in cells
        ]

    return {
        "schema_version": "1.0.0",
        "patch_id": patch.patch_id,
        "crs": patch.crs,
        "tile_bounds_m": [tile.min_x, tile.min_y, tile.max_x, tile.max_y],
        "coverage_mode": "full-area-interior-cells",
        "boundary_only": False,
        "clearings_and_holes_preserved": True,
        "patch_biome": patch.biome,
        "patch_canopy_height_m": patch.canopy_height_m,
        "patch_canopy_density": patch.canopy_density,
        "patch_geometry_m": {
            "type": "Polygon",
            "coordinates": [
                [[x, y] for x, y in patch.exterior + (patch.exterior[0],)],
                *[
                    [[x, y] for x, y in ring + (ring[0],)]
                    for ring in patch.holes
                ],
            ],
        },
        "landcover_source": patch.landcover_source,
        "canopy_height_source": patch.canopy_height_source,
        "canopy_density_source": patch.canopy_density_source,
        "ground_elevation_m": patch.ground_elevation_m,
        "vertical_datum": patch.vertical_datum,
        "vertical_reference_frame": patch.vertical_reference_frame,
        "canopy_height_uncertainty_m": patch.canopy_height_uncertainty_m,
        "levels": output,
        "empty_intersection": False,
    }


def choose_forest_lod(
    *,
    projected_tree_width_px: float,
    projected_cluster_width_px: float,
    projected_atlas_cell_width_px: float,
    projected_patch_width_px: float,
    thresholds: ForestLodThresholds = ForestLodThresholds(),
) -> str:
    """Select a forest representation without dropping its interior coverage.

    The decision uses object projected size, not an arbitrary aircraft-distance
    cutoff. Once single trees disappear, the renderer transitions to clumps,
    then a continuous canopy atlas, then a regional land-cover raster. The
    patch is culled only when its entire projected footprint is sub-pixel.
    """
    tree = _number("projected_tree_width_px", projected_tree_width_px)
    cluster = _number("projected_cluster_width_px", projected_cluster_width_px)
    atlas = _number("projected_atlas_cell_width_px", projected_atlas_cell_width_px)
    patch = _number("projected_patch_width_px", projected_patch_width_px)
    if min(tree, cluster, atlas, patch) < 0.0:
        raise ValueError("projected pixel sizes must be non-negative")
    if tree >= thresholds.individual_tree_min_px:
        return "individual-trees"
    if cluster >= thresholds.canopy_cluster_min_px:
        return "3d-canopy-clusters"
    if atlas >= thresholds.canopy_atlas_min_px:
        return "continuous-canopy-atlas"
    if patch >= thresholds.regional_patch_min_px:
        return "regional-landcover-canopy"
    return "culled-subpixel-patch"
