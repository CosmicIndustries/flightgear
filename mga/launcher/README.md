# fgfs-mga: one FlightGear launcher (ROCK 5B+, FG 2024.1, MGA at KEZM)

| File | What it is |
|---|---|
| `install-fgfs-mga.sh` | Paste-able installer. Installs `~/.local/bin/fgfs-mga`, turns old launchers and tools into shims, writes `~/.config/fgfs-mga/config` and a menu entry. `--dry-run`, `--keep-old`, `--tidy`, `--undo`. |
| `fgfs-audit.sh` | Paste-able, read-only. Lists every FlightGear launcher, alias, `.desktop` shortcut and fgfs build. Same as `fgfs-mga audit`. |
| `archive-downloads.sh` | Paste-able. Moves stale one-off FG files in `~/Downloads` into `~/Downloads/fg-archive-<date>/`. Deletes nothing. |
| `src/`, `build.sh`, `tests/test.sh` | Sources, build step, mock-board test (132 checks in the current suite; the last recorded main-branch run had one stale USS Nimitz carrier-name assertion, corrected on the audit branch; rerun pending). |

## Use

```
fgfs-mga                          # PA28-161-160 Warrior, balanced, KEZM, six add-ons
fgfs-mga seminole fast            # any fleet name + any preset, any order
fgfs-mga r44 training --aeonwave
fgfs-mga --build system           # /usr/local/bin/fgfs instead of the source build
fgfs-mga --telemetry --weather-in # UDP 5620 out / 5610 in (protocol XMLs must be in fgdata/Protocol)
fgfs-mga gui visual               # FlightGear's own launcher window (your fg-rock5b)
fgfs-mga list                     # aircraft, builds, tools, what's installed
fgfs-mga --dry-run                # print the full command, start nothing
```

Presets: fast, balanced, training (balanced + fixed calm noon VFR weather), high. Old names low, performance, medium, visual, quality also work.
Builds: source (`~/builds/flightgear/build`), aeonwave (`~/builds/flightgear-aeonwave-prefix`, then `build-aeonwave`), system (`/usr/local/bin/fgfs`).

## What each old name runs now

| Old name | Now |
|---|---|
| `fgfs-mga-training` | `fgfs-mga` |
| `fgfs-mga-training-aeonwave` | `fgfs-mga --build aeonwave` |
| `fgfs-mga-fleet` | `fgfs-mga` |
| `fg-rock5b` | `fgfs-mga gui` |
| `flightgear-edited-openal` | `fgfs-mga openal` |
| `fgfs-mga-controller-setup` | `fgfs-mga controller` |
| `fgfs-mga-joystick-test` | `fgfs-mga joystick-test` |
| `fgfs-mga-training-event-input` | `fgfs-mga event-input` |
| `fgfs-mga-update` | `fgfs-mga update` |
| `fgfs-mga-scenery-fleet-audit` | `fgfs-mga scenery-audit` |
| `aeonwave-output-test` | `fgfs-mga aeonwave-test` |

The training and fleet launchers are rebuilt inside fgfs-mga. The other eight are your own scripts: they're kept unchanged in `~/.local/share/fgfs-mga/tools/` and fgfs-mga runs them. Every original is also copied to `~/.local/share/fgfs-mga/backup-<time>/` first.

`--tidy` (optional, after you've used it a bit): points the `.desktop` shortcuts at fgfs-mga, moves the old-name shims and the three `fgfs-mga-training.bak*` files out of `~/.local/bin`. A name is kept if another script still calls it. `--undo` reverses the last step; run it again to go back further.

Left alone: `/usr/local/bin/fgfs` and the three system FlightGear menu entries (from the FlightGear install).

## Downloads

Archived by `archive-downloads.sh`: the old `fgfs-mga-training` copy (KCON + R44), `fg_aeonwave_3124_compat_build.sh`, `fg_aeonwave_3124_zeroxml_fix.sh`, `fg_aeonwave_audio_triage.sh` (all aimed at a `build-aeonwave-3124` folder that's no longer on the board), `fg_aircraft_launcher_cleanup.py`, `fg_aircraft_search_path_dedup.py`, `fg_aircraft_sweeper.py`, and the `cosmicindustries.github.io-*.log`.
Kept: the four `patch_launcher_*.py` (needed again if the FG source is reset), and `FG_INTEGRATION_README.md`, `fg_telemetry_out.xml`, `fg_weather_in.xml`.

## Sky at altitude (Dec 10)
FlightGear's ALS haze treats the air above the boundary layer as one uniform haze, so from a jet at 30,000 to
100,000 ft the ground below is veiled white, and past the scenery FlightGear draws (about 30 km) the ground is
one flat haze colour. fgfs-mga now passes a small sky overlay with `--data` (FlightGear looks there before
FG_ROOT): `launcher/sky/make-sky-overlay.py` copies two of FlightGear's own shaders and changes them.
- `Shaders/hazes.frag`: above 6 km (about 20,000 ft) the haze thins with the mean air density of the column
  below the eye (scale height 8.5 km): 1.0 at 6 km, 0.45 at 80,000 ft, never below 0.3. Lower down nothing changes.
- `Effects/stars.eff`: stars are drawn as 2-pixel points. A real star is a point, but one dim pixel on a 1280x720
  screen (about 3 arcminutes) can't show how bright it is, so most stars were lost. Positions, brightness cutoffs and
  the moon's position and phase are FlightGear's own (Yale Bright Star Catalog; checked against an ephemeris).
- `Shaders/skydome-ALS.frag`: from above the haze layer, the ground past the drawn scenery shows through the
  haze (darker and bluer looking down, hazy and bright toward the horizon) with the same thinning.
- The installer writes it to `~/.local/share/fgfs-mga/sky-overlay` from your FlightGear data. fgfs-mga only uses it
  when it was made from the same FlightGear data version; `--no-sky` (or `SKY=0` in the config) flies without it.
- Moon: FlightGear lit it with the scene's sun light, which it darkens at night, so the full moon was dim grey.
  The overlay lights it by the sun's direction alone (Lommel-Seeliger, so the full moon stays bright to its edge) and
  takes its colours from FlightGear's own measured lunar map (Textures/Sky/moon_color.png).
- Aurora from live space weather: fgfs-mga reads the latest observed planetary Kp index (NOAA SWPC,
  cached 20 min, under 6 h old when offline, else no aurora) and `mga-aurora.nas` turns on FlightGear's own ALS
  aurora only where it would really be seen: under the auroral oval (equatorward edge about 66 - 2 x Kp degrees
  geomagnetic) it fills the sky, up to 6 degrees further out it sits low on the poleward horizon, elsewhere
  nothing. Over Georgia (about 41 deg geomagnetic) that takes a Kp 8-9 storm, as in May 2024. Live Kp is only used
  while the sim clock is within 3 hours of real time. The overlay aims it at the magnetic pole (FlightGear drew it
  toward the sun's azimuth) and draws it 3.5x brighter, like the stars, so it shows on a small screen.
  Southern-hemisphere aurora isn't drawn yet. `--no-live-sky` or LIVE_SKY=0 turns it off.
- Sunspots: today's, from NASA SDO's latest visible-light image (HMI intensitygram, cached 6 h; offline the last
  one stays). space-weather.py turns it into the sun texture (FlightGear's size and colour, a clean round edge,
  lifted toward white because a screen can't show the sun's brightness). It needs the FlightGear patch
  `flightgear-2024.1.7/flightgear-sky-texture-path.patch`, which lets the overlay supply the sky textures (it links
  FlightGear's own). FlightGear's glare quads still draw over the disc, so the spots are easiest to see when the sun
  is low and dim, and at a narrow field of view.
- Sun colour: FlightGear's estimate left the sun nearly white at sunset. The SimGear patch
  `flightgear-2024.1.7/simgear-sky-sun-color.patch` (simgear/scene/sky/oursun.cxx) colours it from the real
  extinction along its path through the air (Rayleigh plus haze from the visibility, Beer-Lambert), so it is warm
  white high up and orange to red near the horizon, and less red from altitude where the path is shorter.
  This is in the SimGear build, so --no-sky doesn't turn it off.
- Sun and moon sizes: FlightGear drew them at their mean sizes (0.533 and 0.518 deg) every day.
  `flightgear-2024.1.7/flightgear-sky-sun-moon-distance.patch` (src/Viewer/renderer.cxx) places them at the real
  distance for the date from FlightGear's own ephemeris, so the moon goes 0.49 to 0.57 deg and the sun 0.524 to
  0.542 deg. Parallax was already right. This is in the FlightGear build, so --no-sky doesn't turn it off.
- Not changed: stars in daylight (FlightGear's C++ shows only the brightest stars until the sun is down, even at
  100,000 ft), and above about 200,000 ft the ground past the scenery is black (FlightGear's own space colour).

## 1.3.0 (Nov 24): FlightGear launcher pages

These live in the FlightGear source patch (`flightgear-2024.1.7/`), so they arrive with the rebuilt `fgfs`.

- **Controls page** (sidebar): opens `fgfs-mga controls gui` on the selected aircraft, shows the stick check and the saved bindings.
- **Settings**: every section opens expanded, plus Graphics detail, Sound, Traffic/cockpit/input, Fuel & payload (with an empty weight and arm for a live weight-and-balance check), Failures, Radios & instruments, View & detail, Assists & start state (engine running, unlimited fuel, reset after a crash, auto mixture), Traffic detail, Takeoff & landing numbers (POH base figures), Instructor panel & recording (web panel on port 8099, continuous flight recording to `~/.fgfs/Recordings`).
- **Environment**: Wind & turbulence, Clouds/visibility/precipitation, Weather layers (temperature, dew point spread, altimeter, two cloud layers above the field, winds aloft), Season & ground. Any override builds one METAR for the flight and turns real-world weather off.
- **Location**: an overlay on the airport view with a street / topo / satellite / VFR sectional map, METAR, density altitude, the best runway for the wind, runways and frequencies, FAA charts (current d-TPP cycle worked out locally) and ArcGIS or USGS photo scenery downloads (`src/fgfs-mga-arcgis`).
- **Summary**: a "Before you fly" panel: board memory and temperature, stick check, weather source and METAR, density altitude and runway wind, weight and balance, takeoff and landing estimates, sunrise, sunset and the night-currency window, scenery for the field, the instructor panel address, the aircraft checklist, and saved setups (`~/.config/fgfs-mga/setups`).
- **Help**: a Donate to FlightGear button.
- `aircraft/pa28-realism.py`: Warrior realism fixes, run once on the board: stall horn 5-10 kt above the stall per the POH (it sounded ~14 kt early), touchdown squeal, and POH fuel (25 gal tanks, 1 unusable). Backs up the two files it changes into the aircraft folder first.
- `aircraft/pa28-gauges.py`: makes the PA28 EGT and oil temperature gauges read the engine model (they climbed to a fixed number before), so leaning to peak EGT works. Run once on the board; it backs up Systems/libraries.xml first.
- `addons/mga-launcher-extras`: the FlightGear add-on that applies the launcher's fuel, payload, failure, seat, altimeter, start-state, crash-reset and auto-mixture choices. Copy it to `~/.fgfs/fgfs-mga-addons/mga-launcher-extras`; `src/fgfs-mga-arcgis` goes to `~/.local/share/fgfs-mga/tools/`.
- Also fixes an upstream launcher bug: `LaunchConfig::getValueForKey` never closed its settings group, so named groups nested on every read.

## 1.2.0 (Nov 21)

- Add-ons: searched in `~/.fgfs/Addons`, `fgdata/Addons`, `~/.fgfs/FlightGear-2024.1-Addons-MGA` (so Logbook = v2.1.0, plus landing_rate and which-runway). One add-on per id. With `--launcher`, add-ons the launcher window already loads (its ini `[addon-modules]`) are skipped: that double load was the launcher crash, not FlightGear auto-loading.
- Photoscenery: `~/.fgfs/Scenery-Addons` goes first in the scenery path when it exists, and the overlay is switched on.
- Controls: `--input event` by default (this kernel has no joydev). `fgfs-mga controls wizard|scan|test|show|defaults` (src/fgfs-mga-controls, python3-evdev) writes `~/.fgfs/Input/Event/Saitek/fgfs-mga-<device>.xml` with the real FlightGear event names.
- Sound: ES8316 codec and fgfs stream unmuted once fgfs starts (from the old aeonwave launcher). AeonWave build gets its lib dir, PIPEWIRE_LATENCY and sound device; other builds reset the saved device name.
- Installer keeps an existing `fgfs-mga.desktop` (new ones open `--launcher`) and comments out the 1.1 `ADDONS=""` workaround.

## Sound fix (Nov 21, after 1.2.0)
- The desktop's default output is the Virtual Surround (KEMAR) sink, which feeds HDMI-1. FlightGear (AeonWave and OpenAL) opened 8 channels into it, at PipeWire's 256-frame buffer, and PipeWire runs without realtime priority here: hundreds of underruns a minute (the "timing errors").
- `AUDIO_SINK="auto"` now sends fgfs straight to the output a virtual-surround default feeds (`PULSE_SINK`). Set a sink name to pick one, or "" for the plain default.
- `AUDIO_QUANTUM=1024` raises the buffer only while fgfs plays (`PULSE_PROP=node.force-quantum`); PIPEWIRE_LATENCY never reached the PulseAudio stream.
- Still open: PipeWire realtime (add the user to the `pipewire` group, needs sudo), AeonWave 4.2.0 (board has a June 2025 4.1.0 snapshot).

## Not checked yet

- Not run on the board. The eight tools and the cleanup .py files weren't read, only seen in the audit list.
- Preset flags are standard FG 2024.1 options; their speed on the Mali GPU is untested. `fgfs-mga legacy` runs the original training launcher.


