import unittest

from osm_forest_adapter import load_osm_forest_patches
from forest_lod import TileBounds, build_forest_tile


def project(lon, lat):
    # Test-only deterministic metre transform. Production callers should inject
    # a pyproj UTM or local AEQD transformer appropriate to the tile.
    return lon * 1000.0, lat * 1000.0


class OSMForestAdapterTests(unittest.TestCase):
    def test_filters_osm_forest_and_natural_wood_features(self):
        data = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature", "id": 1001,
                    "properties": {
                        "landuse": "forest", "leaf_type": "needleleaved",
                        "leaf_cycle": "evergreen", "canopy_height": "24 m",
                        "canopy_cover": "78%",
                    },
                    "geometry": {"type": "Polygon", "coordinates": [[
                        [0, 0], [1, 0], [1, 1], [0, 1], [0, 0]
                    ]]},
                },
                {
                    "type": "Feature", "id": 1002,
                    "properties": {"natural": "wood", "leaf_type": "broadleaved"},
                    "geometry": {"type": "MultiPolygon", "coordinates": [
                        [[[2, 0], [3, 0], [3, 1], [2, 1], [2, 0]]],
                        [[[4, 0], [5, 0], [5, 1], [4, 1], [4, 0]]],
                    ]},
                },
                {
                    "type": "Feature", "id": 1003,
                    "properties": {"leisure": "park"},
                    "geometry": {"type": "Polygon", "coordinates": [[
                        [10, 0], [11, 0], [11, 1], [10, 1], [10, 0]
                    ]]},
                },
            ],
        }
        patches = load_osm_forest_patches(
            data, target_crs="EPSG:32617", project_xy=project
        )
        self.assertEqual(len(patches), 3)
        self.assertEqual(patches[0].canopy_height_m, 24.0)
        self.assertEqual(patches[0].canopy_height_source, "OSM-tag:canopy_height")
        self.assertEqual(patches[0].canopy_density, 0.78)
        self.assertEqual(patches[0].canopy_density_source, "OSM-tag:canopy_cover")
        self.assertEqual(patches[0].landcover_source, "OSM:landuse=forest")
        self.assertEqual(patches[1].canopy_height_source, "visual-default-not-measured")
        self.assertEqual(patches[1].canopy_density_source, "visual-default-not-measured")
        self.assertEqual(patches[1].canopy_height_m, 18.0)

    def test_osm_forest_polygon_enters_all_area_lod_layers(self):
        feature = {
            "type": "Feature", "id": "F-1",
            "properties": {"natural": "wood", "canopy_height": 20},
            "geometry": {"type": "Polygon", "coordinates": [[
                [0, 0], [1, 0], [1, 1], [0, 1], [0, 0]
            ], [
                [0.4, 0.4], [0.6, 0.4], [0.6, 0.6], [0.4, 0.6], [0.4, 0.4]
            ]]},
        }
        patch = load_osm_forest_patches(
            feature, target_crs="EPSG:32617", project_xy=project
        )[0]
        result = build_forest_tile(patch, TileBounds(0, 0, 1000, 1000))
        for level in ("near", "mid", "far", "regional"):
            with self.subTest(level=level):
                self.assertTrue(result["levels"][level])
                self.assertTrue(any(cell["coverage_mask"] for cell in result["levels"][level]))

    def test_rejects_geographic_target_crs(self):
        with self.assertRaises(ValueError):
            load_osm_forest_patches(
                {"type": "FeatureCollection", "features": []},
                target_crs="EPSG:4326", project_xy=project,
            )

    def test_invalid_forest_geometry_fails_closed(self):
        feature = {
            "type": "Feature",
            "properties": {"landuse": "forest"},
            "geometry": {"type": "Point", "coordinates": [0, 0]},
        }
        with self.assertRaises(ValueError):
            load_osm_forest_patches(feature, target_crs="EPSG:32617", project_xy=project)


if __name__ == "__main__":
    unittest.main(verbosity=2)
