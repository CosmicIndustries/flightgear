#!/bin/bash
# test_start2.sh NAME [attach PGID]
# Ground start at KEZM through fgfs-mga: wait until scenery has loaded (up to 6 min), let it sit 30 s,
# read the attitude/gear/engine properties twice, then stop only our own FlightGear process group.
# Aborts if the board's available memory drops under ~450 MB.
name="$1"; port=5511
OWNED=0; lp=
LOCK_OWNED=0
L=/tmp/fgfs-board.lock
LOCK_TOKEN="fleet-models pid=$$ started=$(date +%s)"
log=~/cosmic-fleet/build/test-$name.log; res=~/cosmic-fleet/build/test-$name.result
P=~/cosmic-fleet/tools/probe.py
cleanup() {
  if [ "$OWNED" = 1 ] && [ -n "$lp" ]; then
    kill -TERM -- "-$lp" 2>/dev/null || true
    sleep 5
    kill -KILL -- "-$lp" 2>/dev/null || true
    wait "$lp" 2>/dev/null || true
    lp=
    OWNED=0
  fi
  if [ "$LOCK_OWNED" = 1 ] && [ "$(cat "$L" 2>/dev/null)" = "$LOCK_TOKEN" ]; then
    rm -f "$L"
    LOCK_OWNED=0
  fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP
if [ "$2" = attach ]; then
  lp=$3
elif [ -n "${FGFS_BOARD_LOCK_TOKEN:-}" ] && [ "$(cat "$L" 2>/dev/null)" = "$FGFS_BOARD_LOCK_TOKEN" ]; then
  # Parent runner owns the exact shared board lock; do not replace or release it.
  if pgrep -x fgfs >/dev/null; then echo "BUSY: another fgfs is running" > "$res"; exit 1; fi
  rm -f "$res"
  setsid ~/.local/bin/fgfs-mga "$name" fast --no-ffb --no-terrasync --no-photoscenery --input off -- \
    --telnet=$port --timeofday=noon --disable-real-weather-fetch > "$log" 2>&1 &
  lp=$!; OWNED=1
else
  for i in $(seq 1 20); do
    if ( set -o noclobber; printf '%s\n' "$LOCK_TOKEN" > "$L" ) 2>/dev/null; then LOCK_OWNED=1; break; fi
    sleep 1
  done
  if [ "$LOCK_OWNED" != 1 ]; then echo "BUSY: board lock held" > "$res"; exit 1; fi
  if pgrep -x fgfs >/dev/null; then echo "BUSY: another fgfs is running" > "$res"; exit 1; fi
  rm -f "$res"
  setsid ~/.local/bin/fgfs-mga "$name" fast --no-ffb --no-terrasync --no-photoscenery --input off -- \
    --telnet=$port --timeofday=noon --disable-real-weather-fetch > "$log" 2>&1 &
  lp=$!; OWNED=1
fi
t0=$(date +%s); loaded=0
while true; do
  sleep 5; el=$(( $(date +%s) - t0 ))
  if ! pgrep -g $lp -x fgfs >/dev/null; then echo "EXITED early after ${el}s" >> "$res"; break; fi
  ma=$(awk '/MemAvailable/{print $2}' /proc/meminfo)
  if [ "$ma" -lt 450000 ]; then echo "ABORTED at ${el}s: board memory low (MemAvailable ${ma} kB)" >> "$res"; break; fi
  if [ $loaded -eq 0 ]; then
    s=$(timeout 30 python3 ~/cosmic-fleet/tools/probe1.py $port /sim/sceneryloaded 2>/dev/null)
    if [ "$s" = "true" ] || [ "$s" = "1" ]; then loaded=$(date +%s); echo "scenery loaded at ${el}s" >> "$res"; fi
    [ $el -gt 360 ] && { echo "TIMEOUT: scenery not loaded after ${el}s; last: $s" >> "$res"; break; }
  else
    since=$(( $(date +%s) - loaded ))
    if [ $since -ge 15 ] && ! grep -q "^+15s" "$res"; then echo "+15s $(timeout 120 python3 $P $port 2>&1 | tail -1)" >> "$res"; fi
    if [ $since -ge 35 ]; then echo "+35s $(timeout 120 python3 $P $port 2>&1 | tail -1)" >> "$res"; break; fi
  fi
done
if [ "$OWNED" = 1 ] && [ -n "$lp" ]; then
  kill -TERM -- "-$lp" 2>/dev/null || true
  sleep 5
  kill -KILL -- "-$lp" 2>/dev/null || true
  wait "$lp" 2>/dev/null || true
  lp=
  OWNED=0
fi
echo "--- log errors:" >> "$res"
grep -aiE "error|fail|not found|cannot|could not|unknown" "$log" | grep -viE "sound|openal|joystick|metar|terrasync|dds|osgEarth|texture|shader|fgcom|swift|hid|udev|translation" | sort | uniq -c | sort -rn | head -25 >> "$res"
echo DONE >> "$res"
