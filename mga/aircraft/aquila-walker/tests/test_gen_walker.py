#!/usr/bin/env python3
"""Pure-Python regressions for Aquila walker include generation."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "src"))
import gen_walker as gw


STOCK = """<?xml version="1.0"?>
<PropertyList>
  <walker>
    <character>0</character>
    <gender>0</gender>
    <outfit>0</outfit>
    <headgear>0</headgear>
    <theme-name>Waldo</theme-name>
    <default_exit>
    </default_exit>
  </walker>
  <input>
    <key n="119"><binding n="0"><command>old-w</command></binding></key>
    <key n="87"><binding n="0"><command>old-W</command></binding></key>
    <key n="65"><mod-up><binding n="0"><command>modifier-only</command></binding></mod-up></key>
  </input>
</PropertyList>
"""


class AquilaWalkerGeneratorTests(unittest.TestCase):
    def test_keys_bound_at_zero_ignores_modifier_only_bindings(self):
        text = """<input>
          <key n="119"><binding n="0"><command>plane</command></binding></key>
          <key n="87"><binding><command>default-index</command></binding></key>
          <key n="65"><mod-up><binding n="0"><command>modifier</command></binding></mod-up></key>
          <key n="66"><binding n="1"><command>not-zero</command></binding></key>
        </input>"""
        self.assertEqual(gw.keys_bound_at_zero(text), {"119", "87"})

    def test_make_include_sets_aquila_suit_and_exit(self):
        output = gw.make_include(STOCK, set(), (1.25, -0.75), helmet=False)
        self.assertIn("<outfit>5</outfit>", output)
        self.assertIn("Waldo Aquila Flight Suit", output)
        self.assertNotIn("<headgear>4</headgear>", output)
        self.assertIn("<x-offset-m type=\"float\">1.25</x-offset-m>", output)
        self.assertIn("<y-offset-m type=\"float\">-0.75</y-offset-m>", output)
        self.assertIn("Aircraft/Generic/Human/Include/walker-include.xml", output)

    def test_make_include_sets_jet_helmet_and_jet_theme(self):
        output = gw.make_include(STOCK, set(), (0.0, 0.0), helmet=True)
        self.assertIn("<outfit>5</outfit>", output)
        self.assertIn("<headgear>4</headgear>", output)
        self.assertIn("Waldo Aquila Jet Pilot", output)

    def test_plane_key_collision_moves_walker_bindings_to_free_indices(self):
        output = gw.make_include(STOCK, {"119", "65"}, (0.0, 0.0))
        # The plane's own key 119 is not deleted; it gets walker bindings at
        # separate free indexes and only in walk views.
        self.assertIn('<key n="119">', output)
        self.assertIn('<binding n="10">', output)
        self.assertIn('<binding n="11">', output)
        self.assertIn("sim/current-view/name", output)
        # Key 65 is removed because it is a collision and has no special case.
        self.assertNotIn('<key n="65">', output)
        # Modifier-only binding on key 65 is deliberately not considered a
        # base binding by keys_bound_at_zero.
        self.assertNotIn("modifier-only", output)

    def test_missing_required_walker_fields_fail_with_clear_assertion(self):
        bad = "<PropertyList><walker><outfit>0</outfit></walker></PropertyList>"
        with self.assertRaisesRegex(AssertionError, "outfit default not found"):
            gw.make_include(bad, set(), None)

    def test_missing_default_exit_is_allowed_when_aircraft_owns_exit(self):
        stock = STOCK.replace("<default_exit>\n    </default_exit>", "")
        output = gw.make_include(stock, set(), None)
        self.assertIn("<outfit>5</outfit>", output)
        self.assertNotIn("x-offset-m", output)


if __name__ == "__main__":
    unittest.main(verbosity=2)
