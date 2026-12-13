#!/usr/bin/env bash
# A divergent FlightGear history must be detected before SimGear is advanced.
set -Eeuo pipefail
REPO="$(cd -- "$(dirname -- "$0")/../../.." && pwd)"
SCRIPT="$REPO/launcher/tools/fgfs-mga-update"
T="$(mktemp -d)"
trap 'rm -rf -- "$T"' EXIT

make_repo() {
  local name="$1"
  mkdir -p "$T/$name"
  git init --bare --initial-branch=main "$T/$name/remote.git" >/dev/null
  git clone "$T/$name/remote.git" "$T/$name/local" >/dev/null 2>&1
  git -C "$T/$name/local" config user.name "CI Test"
  git -C "$T/$name/local" config user.email "ci@example.invalid"
  printf 'base\n' > "$T/$name/local/source.txt"
  git -C "$T/$name/local" add source.txt
  git -C "$T/$name/local" commit -m base >/dev/null
  git -C "$T/$name/local" push -u origin main >/dev/null 2>&1
  git clone "$T/$name/remote.git" "$T/$name/writer" >/dev/null 2>&1
  git -C "$T/$name/writer" config user.name "CI Test"
  git -C "$T/$name/writer" config user.email "ci@example.invalid"
  printf 'upstream\n' >> "$T/$name/writer/source.txt"
  git -C "$T/$name/writer" commit -am upstream >/dev/null
  git -C "$T/$name/writer" push origin main >/dev/null 2>&1
}

make_repo simgear
make_repo flightgear

# Give local FlightGear a clean but divergent commit; local SimGear remains a fast-forward.
printf 'local divergence\n' >> "$T/flightgear/local/source.txt"
git -C "$T/flightgear/local" commit -am divergence >/dev/null
SIM_BEFORE="$(git -C "$T/simgear/local" rev-parse HEAD)"
FG_BEFORE="$(git -C "$T/flightgear/local" rev-parse HEAD)"
mkdir -p "$T/flightgear-build" "$T/home"
printf 'CMAKE_HOME_DIRECTORY:INTERNAL=%s\n' "$T/flightgear/local" > "$T/flightgear-build/CMakeCache.txt"

set +e
HOME="$T/home" \
SIM_SOURCE_DIR="$T/simgear/local" SIM_BUILD_DIR="$T/missing-sim-build" \
FG_SOURCE_DIR="$T/flightgear/local" FG_BUILD_DIR="$T/flightgear-build" \
  bash "$SCRIPT" update > "$T/update.log" 2>&1
status=$?
set -e

[[ "$status" -eq 4 ]] || { cat "$T/update.log"; echo "FAIL: divergent update returned $status, expected 4" >&2; exit 1; }
grep -q "has diverged from its upstream" "$T/update.log" || { cat "$T/update.log"; echo "FAIL: divergence was not reported" >&2; exit 1; }
[[ "$(git -C "$T/simgear/local" rev-parse HEAD)" == "$SIM_BEFORE" ]] || {
  echo "FAIL: SimGear moved before FlightGear divergence was checked" >&2
  exit 1
}
[[ "$(git -C "$T/flightgear/local" rev-parse HEAD)" == "$FG_BEFORE" ]] || {
  echo "FAIL: divergent FlightGear history was modified" >&2
  exit 1
}
echo "FlightGear/SimGear update preflight regression passed."
