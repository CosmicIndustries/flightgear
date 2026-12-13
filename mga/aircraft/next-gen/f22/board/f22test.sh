#!/usr/bin/env bash
# Two-minute F-22 board test. Own process group, restore Nasal file on every exit.
set -Eeuo pipefail
OUT="${F22_TEST_OUT:-$HOME/cosmic-fleet/f22/test}"
NAS="${F22_NAS_PATH:-$HOME/.fgfs/Aircraft-eval/Lockheed-Martin-FA-22A-Raptor/Nasal/cosmic-supersonic.nas}"
LOCK="${F22_BOARD_LOCK:-/tmp/fgfs-board.lock}"
CONF="${FGFS_MGA_CONF:-}"
TMP_DIR=""
NAS_BACKUP=""
NAS_MODIFIED=0
TEST_PID=""
TEST_PGID=""
STARTED_AT=$SECONDS

mkdir -p -- "$OUT"
rm -f -- "$OUT"/*.png "$OUT"/*.log
: > "$OUT/status"
for command in flock setsid timeout fgfs-mga pgrep; do
  command -v "$command" >/dev/null 2>&1 || { echo "missing command: $command" >&2; exit 1; }
done
[[ -f "$NAS" && ! -L "$NAS" ]] || { echo "required regular Nasal file missing or symlink: $NAS" >&2; exit 1; }
if pgrep -x fgfs >/dev/null 2>&1; then
  echo "FlightGear is already running; close it before the F-22 test." >&2
  echo "REFUSED_EXISTING_FGFS" > "$OUT/status"
  exit 1
fi

exec 9>"$LOCK"
flock -w 20 9 || { echo "LOCK_HELD" > "$OUT/status"; exit 1; }

TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/f22test.XXXXXX")"
NAS_BACKUP="$TMP_DIR/cosmic-supersonic.nas"
if [[ -z "$CONF" ]]; then CONF="$TMP_DIR/fgfs-mga-cockpit.conf"; fi
export FGFS_MGA_CONF="$CONF"
cp -p -- "$NAS" "$NAS_BACKUP"

cleanup() {
  local rc=$?
  trap - EXIT INT TERM
  # Kill only the dedicated test session, never all fgfs instances.
  if [[ -n "$TEST_PGID" ]] && kill -0 -- "-$TEST_PGID" 2>/dev/null; then
    kill -TERM -- "-$TEST_PGID" 2>/dev/null || true
    for _ in {1..5}; do
      kill -0 -- "-$TEST_PGID" 2>/dev/null || break
      sleep 1
    done
    kill -KILL -- "-$TEST_PGID" 2>/dev/null || true
  fi
  if [[ -n "$TEST_PID" ]]; then wait "$TEST_PID" 2>/dev/null || true; fi
  if (( NAS_MODIFIED )) && [[ -f "$NAS_BACKUP" ]]; then
    local restore_tmp="${NAS}.restore.$$"
    cp -p -- "$NAS_BACKUP" "$restore_tmp"
    mv -f -- "$restore_tmp" "$NAS"
  fi
  [[ -z "$TMP_DIR" || ! -d "$TMP_DIR" ]] || rm -rf -- "$TMP_DIR"
  if (( rc == 0 )); then
    echo "DONE after $((SECONDS - STARTED_AT)) s" >> "$OUT/status"
  else
    echo "FAILED rc=$rc after $((SECONDS - STARTED_AT)) s" >> "$OUT/status"
  fi
  exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

echo RUNNING > "$OUT/status"
NAS_MODIFIED=1
cat >> "$NAS" <<'NASEOF'
# --- temporary board-test block; f22test.sh restores the exact prior file ---
setlistener("/sim/signals/fdm-initialized", func(n) {
  if (!n.getBoolValue()) return;
  var t0 = getprop("/sim/time/elapsed-sec");
  var done = {};
  var at = func(t, k, f) { if (t >= k and !done[k ~ ""]) { done[k ~ ""] = 1; f(); } };
  var seq = maketimer(0.5, func {
    var t = getprop("/sim/time/elapsed-sec") - t0;
    var thr = (t >= 60 and t < 64) ? 0.9 : 1.0;
    for (var i = 0; i < 2; i += 1) setprop("/controls/engines/engine[" ~ i ~ "]/throttle", thr);
    var cam = func(v, h, p) { setprop("/sim/current-view/view-number", v); setprop("/sim/current-view/heading-offset-deg", h); setprop("/sim/current-view/pitch-offset-deg", p); };
    var snap = func(w) { fgcommand("screen-capture"); print("F22SHOT " ~ w); };
    at(t, 1, func { setprop("/sim/hud/visibility[1]", 1); setprop("/controls/gear/gear-down", 0); cam(0, 0, -4); });
    at(t, 6, func snap("cockpit with F-22 HUD"));
    at(t, 7, func { setprop("/sim/hud/visibility[1]", 0); cam(2, 0, 0); });
    at(t, 14, func snap("chase full burner"));
    at(t, 15, func cam(1, 0, 0));
    at(t, 22, func cam(1, 180, -5));
    at(t, 27, func snap("helicopter eye ahead"));
    at(t, 28, func cam(1, 90, -5));
    at(t, 34, func cam(1, 160, -6));
    at(t, 35, func setprop("/sim/current-view/view-number", 6));
    at(t, 58, func cam(2, 0, 0));
    at(t, 61, func snap("throttle back to 90 percent"));
    at(t, 68, func snap("burner relit"));
  });
  seq.start();
}, 0, 0);
NASEOF

echo "launching isolated F-22 FlightGear session"
PGID_FILE="$TMP_DIR/test-pgid"
setsid --wait bash -c 'echo "$" > "$1"; shift; exec "$@"' _ "$PGID_FILE" \
  timeout 125 fgfs-mga f22-cosmic fast --airport KEZM --no-addons --no-photoscenery \
  --no-terrasync --input off --no-ffb --no-memprotect --no-tune --window 1280x720 --disable-sound \
  -- --in-air --altitude=3000 --mach=1.2 --heading=270 ${F22TEST_EXTRA:-} --prop:/sim/paths/screenshot-dir="$OUT" > "$OUT/run.log" 2>&1 &
TEST_PID=$!
for _ in {1..50}; do
  [[ -s "$PGID_FILE" ]] && break
  sleep 0.1
done
[[ -s "$PGID_FILE" ]] || { echo "could not obtain F-22 test session ID" >&2; exit 1; }
TEST_PGID="$(cat "$PGID_FILE")"

deadline=$((SECONDS + 118))
while (( SECONDS < deadline )); do
  if ! kill -0 "$TEST_PID" 2>/dev/null; then
    wait "$TEST_PID"
    TEST_PID=""
    echo "FlightGear ended before the observation window" >&2
    exit 1
  fi
  sleep 1
done
echo "board test observation window completed"
