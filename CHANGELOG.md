# Changelog (CosmicIndustries fork)

This fork of FlightGear/flightgear tracks the `next` branch. Upstream's own history is in the git log; this file covers changes made in this fork.

_Started 2026-12-16 under the Mandatory Change Documentation Protocol. Entries before that date were reconstructed from the git history and pull requests; anything marked **(inferred)** was not stated in a commit or PR and should be checked._

## 2026-12-24
Mandatory Change Documentation Protocol record. Rollback point before this work: `a3b4f8f` (`next`).
- **Why:** the user's rule: "dont make any ip public", and the user's ask: "delete them from public flightgear".
- **Change:** removed `mga/aircraft/skymaster-uvj/` (32 files) and `mga/aircraft/cosmic-ag-docking-addons/` (15 files) from the `mga/` subtree, and the three steps that tested them from `mga/.github/workflows/repo-static-integrity.yml`. The same folders were taken off `CosmicIndustries/fgfs-mga` `main` on the same day (`736887d`); a private copy keeps them. History is not rewritten: older commits, the other branches (including `integration/fgfs-mga-monorepo`) and PR records still hold the files. The `mga/fgfs-mga` submodule pin is unchanged.
- **Tests:** in `mga/`, the static-integrity steps for Python compile, XML parse, shell syntax, installer destination backups, launcher-extras contracts, fleet geometry tests and generation, and Aquila walker tests all pass; `git grep` finds no remaining reference to the two folders.
- **Rollback:** `git revert <this commit>` brings both folders back (and makes them public again).

## 2026-12-16
- Added CHANGELOG.md, SYSTEM_STATE.md, DECISIONS.md and ROLLBACK.md (documentation only).

## 2026-12-14
- PR #5 merged (`da5a490`): CI validates the merged high-altitude scenery changes without cancelling earlier runs.

## 2026-12-13
- PR #1 merged (`ec7ebf7`): FSDP v1 world-state codecs and replication foundation (datagram and state codecs, conformance fixtures).
- PR #2 merged (`0329938`): MGA training workspace imported as a history-preserving subtree under `mga/`.
- PR #3 merged (`50e7fac`): `mga/fgfs-mga` pinned as a submodule at fgfs-mga commit `603ec5f`, linking its wildlife and world work to the FSDP schemas.
- Altitude-adjusted line-of-sight visibility with regression tests (`289906c`, `ee1dfeb`, `0254e57`).
- PR #4 merged (`e0a92d3`): terrain paging extended to the geometric horizon at high altitude.
- `3738ffe`: scenery no longer treats MSL elevation as an AGL fallback.
- `36045c8`: renderer validation status recorded in the scenery docs.
- Three commits removed an unmerged high-altitude scenery draft file from `next`.
