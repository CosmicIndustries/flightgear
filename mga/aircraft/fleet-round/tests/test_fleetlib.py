#!/usr/bin/env python3
"""Regression tests for fleet-round geometry validation and AC3D output."""
import math
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "src"))
import fleetlib as fl


class FleetGeometryValidationTests(unittest.TestCase):
    def setUp(self):
        fl.MATERIALS.clear()
        self.material = fl.mat("test", (0.4, 0.5, 0.6))

    @staticmethod
    def square_rings():
        a = [(0.0, 0.0, 0.0), (0.0, 1.0, 0.0),
             (0.0, 1.0, 1.0), (0.0, 0.0, 1.0)]
        b = [(1.0, 0.0, 0.0), (1.0, 1.0, 0.0),
             (1.0, 1.0, 1.0), (1.0, 0.0, 1.0)]
        return [a, b]

    def test_valid_loft_builds_sides_and_caps(self):
        obj = fl.Obj("valid-loft")
        fl.loft(obj, self.square_rings(), self.material)
        self.assertEqual(len(obj.v), 8)
        self.assertEqual(len(obj.f), 6)
        self.assertTrue(all(len(face[2]) == 4 for face in obj.f[:4]))
        self.assertTrue(all(len(face[2]) == 4 for face in obj.f[4:]))

    def test_loft_rejects_one_ring_before_mutating_object(self):
        obj = fl.Obj("one-ring")
        with self.assertRaisesRegex(ValueError, "at least two rings"):
            fl.loft(obj, [self.square_rings()[0]], self.material)
        self.assertEqual(obj.v, [])
        self.assertEqual(obj.f, [])

    def test_loft_rejects_mismatched_ring_sizes_before_mutating_object(self):
        rings = self.square_rings()
        rings[1] = rings[1][:-1]
        obj = fl.Obj("mismatched")
        with self.assertRaisesRegex(ValueError, "expected"):
            fl.loft(obj, rings, self.material)
        self.assertEqual(obj.v, [])

    def test_loft_rejects_nonfinite_coordinates(self):
        rings = self.square_rings()
        rings[1][2] = (1.0, math.nan, 1.0)
        with self.assertRaisesRegex(ValueError, "finite 3D"):
            fl.loft(fl.Obj("nan"), rings, self.material)

    def test_cylinder_rejects_zero_length_before_mutating_object(self):
        obj = fl.Obj("zero-cylinder")
        with self.assertRaisesRegex(ValueError, "endpoints must be distinct"):
            fl.cylinder(obj, (1, 2, 3), (1, 2, 3), 0.1, self.material)
        self.assertEqual(obj.v, [])
        self.assertEqual(obj.f, [])

    def test_cylinder_rejects_nonpositive_radius_and_low_resolution(self):
        for radius in (0.0, -0.1):
            with self.subTest(radius=radius):
                with self.assertRaisesRegex(ValueError, "radius must be positive"):
                    fl.cylinder(fl.Obj("bad-radius"), (0, 0, 0), (1, 0, 0),
                                radius, self.material)
        with self.assertRaisesRegex(ValueError, "at least three"):
            fl.cylinder(fl.Obj("bad-resolution"), (0, 0, 0), (1, 0, 0),
                        0.1, self.material, n=2)

    def test_valid_cylinder_generates_finite_mesh(self):
        obj = fl.Obj("valid-cylinder")
        fl.cylinder(obj, (0, 0, 0), (0, 0, 2), 0.25, self.material, n=8)
        self.assertEqual(len(obj.v), 16)
        self.assertEqual(len(obj.f), 10)
        self.assertTrue(all(math.isfinite(value) for point in obj.v for value in point))

    def test_face_rejects_invalid_vertex_index_and_material(self):
        obj = fl.Obj("invalid-face")
        obj.add_v((0, 0, 0))
        obj.add_v((1, 0, 0))
        obj.add_v((0, 1, 0))
        with self.assertRaisesRegex(ValueError, "invalid vertex index"):
            obj.face((0, 1, 3), self.material)
        with self.assertRaisesRegex(ValueError, "material index"):
            obj.face((0, 1, 2), 99)
        self.assertEqual(obj.f, [])

    def test_material_loft_allows_intentional_open_caps(self):
        obj = fl.Obj("open-material-loft")
        fl.loft_mat(obj, self.square_rings(), lambda _centroid: None)
        self.assertEqual(len(obj.v), 8)
        self.assertEqual(obj.f, [])

    def test_material_loft_rejects_malformed_rings(self):
        rings = self.square_rings()
        rings[1] = rings[1][:-1]
        obj = fl.Obj("bad-material-loft")
        with self.assertRaisesRegex(ValueError, "expected"):
            fl.loft_mat(obj, rings, lambda _centroid: self.material)
        self.assertEqual(obj.v, [])

    def test_ac3d_writer_rejects_corrupted_face_indices(self):
        obj = fl.Obj("corrupt")
        obj.v = [(0, 0, 0), (1, 0, 0), (0, 1, 0)]
        # Deliberately bypass Obj.face to simulate data corrupted by a bad generator.
        obj.f = [(fl.FLAT_2SIDED, self.material, [0, 1, 12])]
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "bad.ac")
            with self.assertRaisesRegex(ValueError, "invalid face index"):
                fl.write_ac(path, [obj])
            self.assertFalse(os.path.exists(path))

    def test_ac3d_writer_accepts_valid_mesh(self):
        obj = fl.Obj("valid-box")
        fl.box(obj, 0, 0, 0, 1, 1, 1, self.material)
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "valid.ac")
            fl.write_ac(path, [obj])
            with open(path, encoding="utf-8") as fh:
                self.assertEqual(fh.readline().strip(), "AC3Db")
                payload = fh.read()
            self.assertIn('OBJECT world', payload)
            self.assertIn('name "valid-box"', payload)


if __name__ == "__main__":
    unittest.main(verbosity=2)
