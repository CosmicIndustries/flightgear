#!/usr/bin/env python3
"""ga_layout_fix.py FILE: respace the Decathlon/Citabria panel (gen_cockpit.py GA_LAYOUT) so no bezels overlap:
six-pack at 70 mm (was 76) on 82 mm centres, small engine gauges at 44 mm on 51 mm centres."""
import sys
p = sys.argv[1]
t = open(p).read()
old = '''GA_LAYOUT = [  # Decathlon / Citabria: small engine gauges left, six-pack centre, radios right
    ("OILT", -0.262, -0.008, 0.046), ("OILP", -0.212, -0.002, 0.046),
    ("FUELL", -0.262, -0.064, 0.046), ("FUELR", -0.212, -0.058, 0.046),
    ("VOLT", -0.262, -0.118, 0.040),
    ("ASI", -0.140, 0.000, 0.076), ("AI", -0.060, 0.004, 0.076), ("ALT", 0.020, 0.000, 0.076),
    ("TACH", -0.140, -0.084, 0.076), ("TC", -0.060, -0.080, 0.076), ("VSI", 0.020, -0.084, 0.076),
]'''
new = '''GA_LAYOUT = [  # Decathlon / Citabria: small engine gauges left, six-pack centre, radios right
    # round 3: respaced so no two bezels overlap (each bezel ring is 1.13 x the face radius); 1 mm or more
    # between every pair, checked by tools/round3/overlap_check.py
    ("OILT", -0.268, -0.008, 0.044), ("OILP", -0.217, -0.002, 0.044),
    ("FUELL", -0.268, -0.064, 0.044), ("FUELR", -0.217, -0.058, 0.044),
    ("VOLT", -0.268, -0.118, 0.040),
    ("ASI", -0.146, 0.000, 0.070), ("AI", -0.064, 0.004, 0.070), ("ALT", 0.018, 0.000, 0.070),
    ("TACH", -0.146, -0.084, 0.070), ("TC", -0.064, -0.080, 0.070), ("VSI", 0.018, -0.084, 0.070),
]'''
if new in t:
    print("already respaced")
else:
    assert t.count(old) == 1
    open(p, "w").write(t.replace(old, new))
    print("respaced", p)
