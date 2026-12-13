# EnGen: engine sound from real recordings

Tools that read an engine's firing pattern out of a recording and rebuild the sound from it. Nothing here
changes FlightGear or the sounds in `aircraft/real-sounds/`; the tools only read those files.

| File | What it does |
|---|---|
| `engine_analyze.py` | Folds a recording at the engine's 720 degree crank cycle to find the RPM (and a slow drift), the evenness of each firing slot, and a Fourier "genome": amplitude and phase of cycle harmonics 1 to 64. Writes a JSON, a plot and resynthesised wavs (8 and 16 harmonics). |
| `engine_gen.py` | EnGen v0. Rebuilds engine sound from a genome JSON and an RPM (constant or a ramp). |
| `tests/` | Known-answer tests, run with `tests/run_tests.sh`. |
| `DESIGN.md` | The EnGen and SimGine design: SimGine (whole-powerplant physics, turbo and e-turbo) is design only. |

Needs python3 with numpy, scipy and matplotlib. No FlightGear and no board screen.

```
python3 engen/engine_analyze.py aircraft/real-sounds/Sounds/piston-cruise.wav --cyl 4 --out /tmp/engen
python3 engen/engine_gen.py /tmp/engen/piston-cruise.json --ramp 1800 2400 --secs 5 --out /tmp/engen/ramp.wav
sh engen/tests/run_tests.sh          # about 2 minutes on a desktop CPU
```

## Tests

| Test | Known answer | Result (2026-12-12) |
|---|---|---|
| `test_synthetic.py` | Synthetic 4-cylinder at 2250 rpm with cylinders at 1.0 / 0.8 / 1.15 / 0.9 | RPM to 0.0007%, slots within 0.03; also with 0.3% RPM drift |
| `test_cruise_clip.py` | The repo's Cessna 172S cruise clip, labelled 2250 rpm | 2248.5 rpm, 74.95 Hz firing, slots 1.04 / 1.09 / 1.00 / 0.86, 16 harmonics keep 99.95% |
| `test_gen.py` | EnGen renders the cruise genome, the analyzer reads it back | RPM to 0.0001%, harmonics within 1.5%, slots within 0.002; a 1800 to 2400 rpm ramp tracks within 0.16 Hz |

Limits: the analyzer loses lock with about 1.5% RPM drift across a clip (printed, not asserted), so the
start clip needs an RPM tracker. The tests show the pipeline is consistent; whether EnGen sounds like the
real aircraft at other RPMs needs run-up recordings at several RPM settings.

The cruise-clip test caught one analyzer fix: with the default 500 to 3000 rpm search, the coarse fold
picked 3000 rpm (an alias that holds only the firing harmonics). The analyzer now refines every close coarse
candidate at full resolution and keeps the best, which gives 2248.5 rpm.

## Getting EnGen into FlightGear (not done yet)

FlightGear's sound system plays sample files, scaled by properties; it cannot run Python per frame. The
simplest testable route is to pre-render EnGen loops at fixed RPM steps (every 100 to 200 rpm across the
engine's range) and crossfade between them on `engines/engine/rpm` in the aircraft's sound XML, keeping
pitch scaling small. That needs a sound check on the board, where FlightGear audio has to be working first.
Driving the sound live from SimGine's cylinder pulses comes after SimGine level 1.
