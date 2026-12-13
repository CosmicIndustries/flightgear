#!/bin/sh
# Run every EnGen test. Outputs (wavs, plots, JSON) go to $ENGEN_OUT, or /tmp/engen-test-out.
# Needs python3 with numpy, scipy and matplotlib. No FlightGear, no board screen.
set -e
cd "$(dirname "$0")"
python3 test_synthetic.py
python3 test_cruise_clip.py
python3 test_gen.py
echo "all EnGen tests passed"
