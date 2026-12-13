#!/usr/bin/env python3
"""Failure-path tests for the offline JSBSim runner; no JSBSim binary required."""
import csv
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run_tests


class JSBSimRunnerTests(unittest.TestCase):
    def make_work(self, root):
        os.makedirs(os.path.join(root, "scripts"), exist_ok=True)
        with open(os.path.join(root, "log.xml"), "w", encoding="utf-8") as fh:
            fh.write('<output name="OUT.csv" type="CSV"/>')

    def write_csv(self, path):
        with open(path, "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(["Time", "value"])
            writer.writerow([0.0, 1.0])
            writer.writerow([0.1, 2.0])

    def test_nonzero_jsbsim_exit_fails_even_with_old_csv_present(self):
        with tempfile.TemporaryDirectory() as td:
            self.make_work(td)
            old_csv = os.path.join(td, "failed.csv")
            with open(old_csv, "w", encoding="utf-8") as fh:
                fh.write("Time,value\n0,999\n1,999\n")
            fake = SimpleNamespace(returncode=1, stdout="fatal", stderr="scenario failed")
            with patch.object(run_tests.subprocess, "run", return_value=fake):
                with self.assertRaisesRegex(RuntimeError, "exited 1"):
                    run_tests.run(td, "failed", "C337", "cruise150", 1.0, [])
            self.assertFalse(os.path.exists(old_csv))

    def test_successful_run_uses_fresh_csv(self):
        with tempfile.TemporaryDirectory() as td:
            self.make_work(td)
            path = os.path.join(td, "ok.csv")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("stale")
            def execute(*args, **kwargs):
                self.write_csv(path)
                return SimpleNamespace(returncode=0, stdout="", stderr="")
            with patch.object(run_tests.subprocess, "run", side_effect=execute):
                rows, bad = run_tests.run(td, "ok", "C337", "cruise150", 1.0, [])
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[-1]["value"], 2.0)
            self.assertEqual(bad, [])

    def test_zero_row_or_missing_csv_is_failure(self):
        with tempfile.TemporaryDirectory() as td:
            self.make_work(td)
            fake = SimpleNamespace(returncode=0, stdout="", stderr="")
            with patch.object(run_tests.subprocess, "run", return_value=fake):
                with self.assertRaisesRegex(RuntimeError, "no fresh CSV"):
                    run_tests.run(td, "empty", "C337", "cruise150", 1.0, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
