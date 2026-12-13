#!/bin/bash
# gear_test.sh NAME...  Retractable gear check for the Arrow and Seminole, one FlightGear at a time under the board
# lock. Starts each plane in the air near KEZM (3000 ft, 110 kt), raises the gear, freezes the sim and takes side
# and underside shots from the outside view, records gear positions, gear lever, lights and the gear-up horn
# property (throttle idle with the gear up), then lowers the gear and does the same again.
L=/tmp/fgfs-board.lock; R=~/cosmic-fleet/round3; G=$R/gear; S=$G/status.txt; port=5511
LOCK_TOKEN="fleet-models pid=$BASHPID started=$(date +%s)"
LOCK_OWNED=0; lp=
cleanup() {
  if [ -n "$lp" ]; then
    kill -TERM -- "-$lp" 2>/dev/null || true
    sleep 5
    kill -KILL -- "-$lp" 2>/dev/null || true
    wait "$lp" 2>/dev/null || true
  fi
  if [ "$LOCK_OWNED" = 1 ] && [ "$(cat "$L" 2>/dev/null)" = "$LOCK_TOKEN" ]; then rm -f "$L"; fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP
mkdir -p $G/shots
echo "queued $* $(date +%T)" > $S
while true; do
  q=0
  while [ $q -lt 3 ]; do
    if [ -e $L ] || pgrep -x fgfs >/dev/null || pgrep -f scenery_test.sh >/dev/null || pgrep -f "install4.sh|shot2.sh|r3_test.sh" >/dev/null; then q=0; else q=$((q+1)); fi
    sleep 1
  done
  if ( set -o noclobber; printf '%s\n' "$LOCK_TOKEN" > "$L" ) 2>/dev/null; then LOCK_OWNED=1; break; fi
done
echo "lock taken $(date +%T)" >> $S
for n in "$@"; do
  log=$G/$n.log; res=$G/$n.result; : > $res
  setsid ~/.local/bin/fgfs-mga "$n" fast --no-ffb --no-terrasync --no-photoscenery --input off -- \
    --telnet=$port --prop:/nasal/cosmic_ft/file=$R/ft/ft.nas --timeofday=noon --disable-real-weather-fetch --altitude=3000 --vc=110 --heading=200 \
    > "$log" 2>&1 &
  lp=$!; t0=$(date +%s); ok=0
  while [ $(( $(date +%s) - t0 )) -lt 360 ]; do
    sleep 5
    pgrep -g $lp -x fgfs >/dev/null || { echo "EXITED early" >> $res; break; }
    ma=$(awk '/MemAvailable/{print $2}' /proc/meminfo); [ "$ma" -lt 250000 ] && { echo "ABORTED low memory ${ma} kB" >> $res; break; }
    s=$(timeout 30 python3 ~/cosmic-fleet/tools/probe1.py $port /sim/sceneryloaded 2>/dev/null)
    if [ "$s" = "true" ] || [ "$s" = "1" ]; then ok=1; echo "scenery loaded at $(( $(date +%s) - t0 ))s" >> $res; break; fi
  done
  if [ $ok = 1 ]; then
    timeout 600 python3 $G/gear_probe.py $port $n $G/shots >> $res 2>&1
  fi
  kill -TERM -- -$lp 2>/dev/null || true; sleep 5; kill -KILL -- -$lp 2>/dev/null || true; wait "$lp" 2>/dev/null || true; lp=
  echo "--- errors:" >> $res
  grep -aiE "nasal.*error|error|failed to load|not found" "$log" | grep -viE "joystick|metar|terrasync|translation|hid|udev|fgcom|swift|Widget.nas|osm-cache|svg layer" | sort | uniq -c | sort -rn | head -12 >> $res
  echo DONE >> $res
  sleep 5
done
if [ "$LOCK_OWNED" = 1 ] && [ "$(cat "$L" 2>/dev/null)" = "$LOCK_TOKEN" ]; then rm -f "$L"; LOCK_OWNED=0; fi
echo "all done $(date +%T)" >> $S
