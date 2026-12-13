import unittest

from forest_lod import (
    DEFAULT_FOREST_LOD_LEVELS,
    ForestLodLevel,
    ForestLodThresholds,
    ForestPatch,
    TileBounds,
    build_forest_tile,
    choose_forest_lod,
)


def square(x0, y0, x1, y1):
    return ((x0, y0), (x1, y0), (x1, y1), (x0, y1))


class ForestLodTests(unittest.TestCase):
    def setUp(self):
        self.patch = ForestPatch(
            patch_id="forest-001",
            crs="EPSG:32617",
            exterior=square(0, 0, 1024, 1024),
            biome="temperate-evergreen-mixed",
            canopy_height_m=24.0,
            canopy_density=0.91,
            texture_key="southeast-pine-mixed",
        )
        self.tile = TileBounds(0, 0, 1024, 1024)

    def test_every_lod_covers_interior_not_only_the_perimeter(self):
        result = build_forest_tile(self.patch, self.tile)
        for lod in ("near", "mid", "far", "regional"):
            cells = result["levels"][lod]
            with self.subTest(lod=lod):
                self.assertGreaterEqual(len(cells), 1)
                interior = [
                    cell for cell in cells
                    if cell["bounds_m"][0] <= 512 <= cell["bounds_m"][2]
                    and cell["bounds_m"][1] <= 512 <= cell["bounds_m"][3]
                ]
                self.assertTrue(interior, "forest interior must have canopy coverage")
                self.assertTrue(any("1" in row for cell in interior for row in cell["coverage_mask"]))
        self.assertFalse(result["boundary_only"])
        self.assertEqual(result["coverage_mode"], "full-area-interior-cells")

    def test_clearings_are_not_filled_with_canopy(self):
        patch = ForestPatch(
            patch_id="forest-with-clearing",
            crs="EPSG:32617",
            exterior=square(0, 0, 1024, 1024),
            holes=(square(384, 384, 640, 640),),
        )
        result = build_forest_tile(patch, self.tile, samples_per_axis=8)
        far = result["levels"]["far"]
        clearing = [
            cell for cell in far
            if cell["bounds_m"][0] < 640 and cell["bounds_m"][2] > 384
            and cell["bounds_m"][1] < 640 and cell["bounds_m"][3] > 384
        ]
        # Coarse canopy cells may span a clearing boundary, but their alpha/
        # coverage mask must preserve the empty part instead of filling it.
        self.assertEqual(len(clearing), 4)
        self.assertTrue(all(any("0" in row for row in cell["coverage_mask"]) for cell in clearing))
        self.assertTrue(all(cell["coverage_fraction"] < 1.0 for cell in clearing))

    def test_exact_forest_polygon_and_holes_survive_tile_generation(self):
        clearing = square(384, 384, 640, 640)
        patch = ForestPatch(
            patch_id="exact-holes",
            crs="EPSG:32617",
            exterior=square(0, 0, 1024, 1024),
            holes=(clearing,),
        )
        result = build_forest_tile(patch, self.tile)
        geometry = result["patch_geometry_m"]
        self.assertEqual(geometry["type"], "Polygon")
        self.assertEqual(len(geometry["coordinates"]), 2)
        self.assertEqual(geometry["coordinates"][1][0], [384.0, 384.0])
        self.assertEqual(geometry["coordinates"][1][2], [640.0, 640.0])
        self.assertTrue(all(
            cell["coverage_mask"]
            for cells in result["levels"].values()
            for cell in cells
        ))

    def test_tile_intersection_preserves_partial_forest_extent(self):
        tile = TileBounds(512, 0, 1536, 1024)
        result = build_forest_tile(self.patch, tile)
        self.assertFalse(result["empty_intersection"])
        self.assertTrue(result["levels"]["regional"])
        for cell in result["levels"]["regional"]:
            self.assertGreaterEqual(cell["bounds_m"][0], 512)
            self.assertLessEqual(cell["bounds_m"][2], 1536)

    def test_outside_tile_is_empty_not_a_fake_forest(self):
        result = build_forest_tile(self.patch, TileBounds(2000, 2000, 3000, 3000))
        self.assertTrue(result["empty_intersection"])
        self.assertFalse(result["levels"]["regional"])

    def test_rejects_geographic_degrees_instead_of_projected_metres(self):
        with self.assertRaises(ValueError):
            ForestPatch(
                patch_id="bad-crs",
                crs="EPSG:4326",
                exterior=square(-81, 31, -80.99, 31.01),
            )

    def test_rejects_invalid_canopy_density_and_height(self):
        with self.assertRaises(ValueError):
            ForestPatch("bad-density", "EPSG:32617", square(0, 0, 10, 10), canopy_density=1.1)
        with self.assertRaises(ValueError):
            ForestPatch("bad-height", "EPSG:32617", square(0, 0, 10, 10), canopy_height_m=500)

    def test_budget_fails_closed_for_excessively_fine_large_tile(self):
        fine = (ForestLodLevel("near", 1.0, "tree-instances"),)
        with self.assertRaises(RuntimeError):
            build_forest_tile(self.patch, self.tile, levels=fine, max_cells_per_level=100)

    def test_far_lod_keeps_forest_when_individual_trees_are_subpixel(self):
        result = choose_forest_lod(
            projected_tree_width_px=0.12,
            projected_cluster_width_px=0.22,
            projected_atlas_cell_width_px=0.08,
            projected_patch_width_px=180.0,
        )
        self.assertEqual(result, "regional-landcover-canopy")

    def test_lod_hierarchy_descends_from_tree_to_full_area_landcover(self):
        cases = [
            (20, 10, 5, 100, "individual-trees"),
            (1, 4, 2, 100, "3d-canopy-clusters"),
            (0.1, 0.2, 1, 100, "continuous-canopy-atlas"),
            (0.1, 0.2, 0.1, 2, "regional-landcover-canopy"),
            (0.1, 0.2, 0.1, 0.05, "culled-subpixel-patch"),
        ]
        for values in cases:
            with self.subTest(values=values):
                self.assertEqual(
                    choose_forest_lod(
                        projected_tree_width_px=values[0],
                        projected_cluster_width_px=values[1],
                        projected_atlas_cell_width_px=values[2],
                        projected_patch_width_px=values[3],
                    ),
                    values[4],
                )

    def test_bad_pixel_threshold_order_is_rejected(self):
        with self.assertRaises(ValueError):
            ForestLodThresholds(2, 10, 0.3, 0.1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
