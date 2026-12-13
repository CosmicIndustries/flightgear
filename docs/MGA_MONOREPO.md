# MGA training workspace in the FlightGear monorepo

## What was combined

The MGA distribution repository, [CosmicIndustries/fgfs-mga](https://github.com/CosmicIndustries/fgfs-mga), is imported under `mga/` as a history-preserving Git subtree.

- FlightGear remains at the repository root and remains the canonical simulator source.
- The imported MGA snapshot is commit `6cbbb5dc905e59cdae6f12fa2ea8c991e12ffae8`, synchronized after the initial import to include the final two F-22 trim-test commits.
- The initial subtree-import commit and subsequent subtree-sync commit each have two parents: the FlightGear integration-branch base and the exact MGA source commit for that snapshot. The latest sync commit records `6cbbb5dc905e59cdae6f12fa2ea8c991e12ffae8` as its second parent. The MGA mainline history is therefore reachable in this repository; it was not squashed or rewritten.
- The original `fgfs-mga` repository was not deleted, force-pushed, or modified by this import. It remains the upstream/reference for the MGA distribution and its original branches.
- `mga/INTEGRATION_BRANCHES.md` records the original branch tips and marks divergent work for separate review.

## Directory map

| Path | Purpose | Integration status |
|---|---|---|
| `mga/launcher/` | Unified `fgfs-mga` launcher, Controls GUI, presets, tools, add-ons, install scripts and tests | Preserved as an independent MGA application layer |
| `mga/aircraft/` | MGA training fleet, custom aircraft, cockpit assets, sounds and wildlife assets | Preserved as aircraft/data content; not automatically installed by the FlightGear source build |
| `mga/world/` | Scenery and world-data tools | Preserved as a separate tool/data layer |
| `mga/flightgear-2024.1.7/` | Build scripts, patch sets and tests for the MGA 2024.1.7 build | Preserved; patches are not auto-applied to core |
| `mga/ffb-driver/` | Out-of-tree Saitek Cyborg Evo Force HID PIDFF build/test/install workflow | Preserved; separate from FlightGear's normal build |
| `mga/aeonwave/`, `mga/audio-fix/`, `mga/simgear/` | AeonWave and SimGear audio fixes | Preserved; external-library and SimGear changes need separate porting/build checks |
| `mga/engen/` | EnGen recording-based engine sound research and SimGine powerplant work | Preserved as a separate research/tooling component |

## Important version boundary

The FlightGear repository currently identifies itself as **2024.2.0** in
`flightgear-version`. The MGA patch directory explicitly targets upstream
FlightGear and SimGear **2024.1.7** (see `mga/flightgear-2024.1.7/UPSTREAM.txt`).

Therefore:

1. Do not run the 2024.1.7 patch bundle blindly against the current root source.
2. Keep the original patch files unchanged as provenance and as a reproducible reference.
3. Port each logical change to the current FlightGear/SimGear source independently.
4. For every port, run patch/apply checks, compile the affected component, run targeted tests, and validate runtime behavior on both the ROCK 5B+ profile and a normal desktop build where possible.
5. Only then move or duplicate the implementation into FlightGear's canonical `src/`, SimGear, or other core directories.

The MGA build scripts also build two sound variants and use an external AeonWave library. Those settings should remain opt-in rather than becoming global FlightGear build requirements.

## Runtime/data boundary

FlightGear source and FlightGear data are separate deliverables. The MGA fleet under
`mga/aircraft/` is intended to be installed into the user's aircraft/data search
path by the MGA tooling. The import does not silently copy those assets into
FlightGear's source `src/` tree, modify a system FGData installation, or change
the default launcher behavior.

The Saitek FFB driver is an out-of-tree kernel module. It must only be built
against matching running-kernel headers and must remain an explicit opt-in
operation. Its installer and low-force tests are not part of FlightGear's
ordinary CMake targets.

## First integration sequence

1. Establish a clean build of the root FlightGear source on the current branch.
2. Add an opt-in MGA developer/build preset that points to `mga/aircraft/` and the intended external FGData directory without changing default search paths.
3. Audit `mga/flightgear-2024.1.7/flightgear-mga-on-2024.1.7.patch` and `simgear-mga-on-2024.1.7.patch` against the current 2024.2.0 sources; port only compatible hunks.
4. Port the Qt launcher changes and MGA training pages as a separate, tested component.
5. Port the AeonWave/SimGear sound changes behind optional feature detection; do not make AeonWave mandatory.
6. Keep the FFB driver and EnGen tools as isolated subprojects with their existing tests and safety requirements.
7. Audit the divergent MGA branches listed in `mga/INTEGRATION_BRANCHES.md`; do not merge them wholesale into `next`.

## Provenance and rollback

The exact imported source commit is recorded in the subtree merge commit message
(`git-subtree-split`) and as the second parent. The imported subtree can be
examined with:

```bash
git show --summary --pretty=raw HEAD
git log --oneline -- mga/
git show 8ef49428ff2deb370c44473aa72757d6ff3e3196:mga/README.md
```

The source repository remains available at
https://github.com/CosmicIndustries/fgfs-mga. No changes to its default branch
or other branches are required to use this monorepo snapshot.
