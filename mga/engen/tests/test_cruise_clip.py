#!/usr/bin/env python3
"""Real-recording check: the analyzer must read the repo's cruise clip at its labelled 2250 rpm."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import cruise_genome  # noqa: E402


def test_cruise_rpm_matches_label():
    r = json.load(open(cruise_genome()))
    err = abs(r["rpm"] - 2250.0) / 2250.0 * 100
    slots = [round(v, 3) for v in r["slots"]["slot_rel_amplitude"]]
    k16 = r["genome"]["captured_by_first_K_cycle_harmonics"]["16"]
    print("cruise clip: rpm %.2f (label 2250, err %.3f%%)  firing %.2f Hz  periodic %.3f  slots %s  16 harmonics keep %.4f"
          % (r["rpm"], err, r["firing_hz"], r["periodic_fraction"], slots, k16))
    assert err < 0.5, "cruise rpm does not match its 2250 rpm label"
    assert r["periodic_fraction"] > 0.5, "cruise clip should be mostly periodic with the engine cycle"
    assert k16 > 0.95, "16 harmonics should hold nearly all of the folded cycle"


if __name__ == "__main__":
    test_cruise_rpm_matches_label()
    print("cruise clip check passed")
