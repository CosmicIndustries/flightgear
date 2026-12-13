#!/usr/bin/env python3
"""Source-level lifecycle contract for the checklist add-on."""
import pathlib
import unittest

REPO = pathlib.Path(__file__).resolve().parents[3]
SOURCE = (REPO / "launcher/addons/mga-checklist/addon-main.nas").read_text()


class ChecklistLifecycleTests(unittest.TestCase):
    def test_window_close_stops_periodic_refresh_timer(self):
        start = SOURCE.find("win.del = func")
        self.assertNotEqual(start, -1, "window delete handler is missing")
        end = SOURCE.find("};", start)
        self.assertNotEqual(end, -1, "window delete handler terminator is missing")
        handler = SOURCE[start:end]
        self.assertIn("if (timer != nil) timer.stop()", handler)
        self.assertIn("call(canvas.Window.del, [], me)", handler)
        self.assertIn("win = nil", handler)
        self.assertIn('stateN.setBoolValue("visible", 0)', handler)


if __name__ == "__main__":
    unittest.main(verbosity=2)
