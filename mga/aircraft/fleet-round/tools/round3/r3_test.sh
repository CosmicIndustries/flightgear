#!/bin/bash
# r3_test.sh [--apply] NAME...  Round 3. Under /tmp/fgfs-board.lock, one FlightGear at a time.
#  --apply first backs up, then installs the round 3 changes (see apply3.sh).
# Each plane: ground start at KEZM through fgfs-mga with the AeonWave build and the user's sticks (event input),
# then probe.py (attitude, gear, engines) and ctl_probe3.py --scheme, then every sound/AeonWave error line in the log.
# Results in ~/cosmic-fleet/round3/r3-NAME.result. Aborts a start if MemAvailable < 250 MB during load.
L=/tmp/fgfs-board.lock; R=~/cosmic-fleet/round3; S=$R/r3-status.txt; port=5511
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
apply=0; [ "$1" = "--apply" ] && { apply=1; shift; }
echo "queued $* $(date +%T)" > $S
while true; do
  q=0
  while [ $q -lt 3 ]; do
    if [ -e $L ] || pgrep -x fgfs >/dev/null || pgrep -f scenery_test.sh >/dev/null || pgrep -f "install4.sh|shot2.sh" >/dev/null; then q=0; else q=$((q+1)); fi
    sleep 1
  done
  if ( set -o noclobber; printf '%s\n' "$LOCK_TOKEN" > "$L" ) 2>/dev/null; then LOCK_OWNED=1; break; fi
done
echo "lock taken $(date +%T)" >> $S
if [ $apply = 1 ]; then
  FGFS_BOARD_LOCK_TOKEN="$LOCK_TOKEN" bash $R/apply3.sh >> $S 2>&1 || { echo "apply FAILED, not testing" >> $S; if [ "$LOCK_OWNED" = 1 ] && [ "$(cat "$L" 2>/dev/null)" = "$LOCK_TOKEN" ]; then rm -f "$L"; LOCK_OWNED=0; fi; exit 1; }
fi
for n in "$@"; do
  res=$R/r3-$n.result; log=$R/r3-$n.log
  echo "start $n $(date +%T)" >> $S
  setsid ~/.local/bin/fgfs-mga "$n" fast --build aeonwave --no-ffb --no-terrasync --no-photoscenery --input event -- \
    --telnet=$port --timeofday=noon --disable-real-weather-fetch > "$log" 2>&1 &
  lp=$!; t0=$(date +%s); ok=0; : > $res
  while [ $(( $(date +%s) - t0 )) -lt 360 ]; do
    sleep 5
    pgrep -g $lp -x fgfs >/dev/null || { echo "EXITED early" >> $res; break; }
    ma=$(awk '/MemAvailable/{print $2}' /proc/meminfo); [ "$ma" -lt 250000 ] && { echo "ABORTED: low memory before load (${ma} kB)" >> $res; break; }
    s=$(timeout 30 python3 ~/cosmic-fleet/tools/probe1.py $port /sim/sceneryloaded 2>/dev/null)
    if [ "$s" = "true" ] || [ "$s" = "1" ]; then ok=1; echo "scenery loaded at $(( $(date +%s) - t0 ))s" >> $res; break; fi
  done
  if [ $ok = 1 ]; then
    sleep 15
    echo "probe $(timeout 120 python3 ~/cosmic-fleet/tools/probe.py $port 2>&1 | tail -1)" >> $res
    timeout 300 python3 $R/ctl_probe3.py $port --scheme >> $res 2>&1
    ma=$(awk '/MemAvailable/{print $2}' /proc/meminfo); echo "MemAvailable at end ${ma} kB" >> $res
  fi
  kill -TERM -- -$lp 2>/dev/null || true; sleep 5; kill -KILL -- -$lp 2>/dev/null || true; wait "$lp" 2>/dev/null || true; lp=
  echo "--- backend lines:" >> $res
  grep -aiE "aeonwave|aax|sound backend|sound device" "$log" | sort | uniq -c | head -8 >> $res
  echo "--- sound / AeonWave log lines with error or warning:" >> $res
  grep -aiE "aeonwave|aax|sound|audio|sample|\.wav|\.ogg" "$log" | grep -aiE "error|fail|warn|not found|cannot|could not|unable|invalid" | sort | uniq -c | head -20 >> $res
  echo "--- other errors:" >> $res
  grep -aiE "error|fail|not found|cannot|could not" "$log" | grep -viE "joystick|metar|terrasync|translation|hid|udev|fgcom|swift" | sort | uniq -c | sort -rn | head -15 >> $res
  echo DONE >> $res
  sleep 5
done
if [ "$LOCK_OWNED" = 1 ] && [ "$(cat "$L" 2>/dev/null)" = "$LOCK_TOKEN" ]; then rm -f "$L"; LOCK_OWNED=0; fi
echo "all done $(date +%T)" >> $S
