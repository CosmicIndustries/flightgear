#!/usr/bin/env python3
"""Tests for the scalable synthetic PPI SVG renderer."""
import unittest

from radar import RadarGate, RadarReturn
from render_ppi import render_ppi_svg


def gate(echo):
    return RadarGate(
        gate_index=0,
        range_start_m=1000.0,
        range_end_m=1500.0,
        range_center_m=1250.0,
        echo=echo,
    )


class PpiRenderTests(unittest.TestCase):
    def make_sweep(self):
        echo = RadarReturn(
            gate_index=0,
            range_start_m=1000.0,
            range_end_m=1500.0,
            range_center_m=1250.0,
            received_reflectivity_dbz=42.0,
            hydrometeor="rain",
            source_cell_id='cell-"A"&B',
            two_way_attenuation_db=1.2,
        )
        return [(-5.0, [gate(echo)]), (5.0, [gate(None)])]

    def render(self, sweep=None, **overrides):
        values = dict(
            scenario_id="training & testing",
            scenario_created_at_utc="2026-12-13T00:00:00Z",
            heading_deg_true=90.0,
            own_altitude_m=1200.0,
            max_range_m=20000.0,
            aircraft_snapshot_at_utc="2026-12-13T00:00:01Z",
            size_px=800,
        )
        values.update(overrides)
        return render_ppi_svg(self.make_sweep() if sweep is None else sweep, **values)

    def test_renderer_identifies_synthetic_mode_and_escape_text(self):
        svg = self.render()
        self.assertIn("SYNTHETIC TRAINING ONLY", svg)
        self.assertIn("training &amp; testing", svg)
        self.assertIn("HDG 090.0° TRUE", svg)
        self.assertIn("not calibrated reflectivity display", svg)
        self.assertIn("Aircraft snapshot: 2026-12-13T00:00:01Z", svg)

    def test_echo_cell_ids_are_escaped_in_attributes_and_titles(self):
        svg = self.render()
        self.assertIn('data-cell="cell-&quot;A&quot;&amp;B"', svg)
        self.assertIn("cell-&quot;A&quot;&amp;B", svg)
        self.assertIn("42.0 synthetic dBZ", svg)

    def test_empty_sweep_still_renders_a_clear_training_display(self):
        sweep = [(-5.0, [gate(None)]), (5.0, [gate(None)])]
        svg = self.render(sweep=sweep)
        self.assertNotIn('class="echo"', svg)
        self.assertIn("SYNTHETIC TRAINING ONLY", svg)

    def test_unsorted_or_duplicate_azimuths_are_rejected(self):
        with self.assertRaises(ValueError):
            self.render(sweep=[(5.0, []), (-5.0, [])])
        with self.assertRaises(ValueError):
            self.render(sweep=[(0.0, []), (0.0, [])])

    def test_invalid_plot_ranges_and_sizes_are_rejected(self):
        with self.assertRaises(ValueError):
            self.render(max_range_m=0)
        with self.assertRaises(ValueError):
            self.render(size_px=100)


if __name__ == "__main__":
    unittest.main(verbosity=2)
