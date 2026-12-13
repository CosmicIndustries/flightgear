#!/bin/bash
# ft_test.sh NAME...  Round 3 flight tests (ft_probe.py), one FlightGear at a time under the board lock.
# Each plane: ground start at KEZM (AeonWave build, sticks off so nothing fights the script), then
# ft_probe.py flies takeoff, Vy/Vx climbs, cruise and two stalls. JSON lines in ~/cosmic-fleet/round3/ft-NAME.jsonl.
# Aborts a start if MemAvailable < 250 MB during load.
ulimit -c unlimited   # FlightGear has been dying without a word mid-test: keep a core (in ~/cosmic-fleet/round3/cores) to get a backtrace
mkdir -p ~/cosmic-fleet/round3/cores; cd ~/cosmic-fleet/round3/cores
L=/tmp/fgfs-board.lock; R=~/cosmic-fleet/round3; S=$R/ft-status.txt; port=5511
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
echo "queued $* $(date +%T)" > $S
while true; do
  q=0
  while [ $q -lt 3 ]; do
    if [ -e $L ] || pgrep -x fgfs >/dev/null || pgrep -f scenery_test.sh >/dev/null || pgrep -f "install4.sh|shot2.sh|r3_test.sh|panel_shot.sh" >/dev/null; then q=0; else q=$((q+1)); fi
    sleep 1
  done
  if ( set -o noclobber; printf '%s\n' "$LOCK_TOKEN" > "$L" ) 2>/dev/null; then LOCK_OWNED=1; break; fi
done
echo "lock taken $(date +%T)" >> $S
for n in "$@"; do
  res=$R/ft-$n.jsonl; log=$R/ft-$n.log
  echo "start $n $(date +%T)" >> $S
  setsid ~/.local/bin/fgfs-mga "$n" fast --build aeonwave --no-ffb --no-terrasync --no-photoscenery --input off -- \
    --telnet=$port --prop:/nasal/cosmic_ft/file=$R/ft/ft.nas --timeofday=noon --disable-real-weather-fetch --disable-sound --turbulence=0.0 --wind=0@0 > "$log" 2>&1 &
  lp=$!; t0=$(date +%s); ok=0; : > $res
  while [ $(( $(date +%s) - t0 )) -lt 360 ]; do
    sleep 5
    pgrep -g $lp -x fgfs >/dev/null || { echo "EXITED early" >> $res; break; }
    ma=$(awk '/MemAvailable/{print $2}' /proc/meminfo); [ "$ma" -lt 250000 ] && { echo "ABORTED: low memory before load (${ma} kB)" >> $res; break; }
    s=$(timeout 30 python3 ~/cosmic-fleet/tools/probe1.py $port /sim/sceneryloaded 2>/dev/null)
    if [ "$s" = "true" ] || [ "$s" = "1" ]; then ok=1; echo "{\"test\": \"scenery\", \"seconds\": $(( $(date +%s) - t0 ))}" >> $res; break; fi
  done
  if [ $ok = 1 ]; then
    sleep 15
    timeout 1500 python3 $R/ft/ft_probe4.py $port $n >> $res 2>$R/ft-$n.err
    ma=$(awk '/MemAvailable/{print $2}' /proc/meminfo); echo "{\"test\": \"mem_end_kb\", \"kb\": ${ma}}" >> $res
  fi
  kill -TERM -- -$lp 2>/dev/null || true; sleep 5; kill -KILL -- -$lp 2>/dev/null || true; wait "$lp" 2>/dev/null || true; lp=
  sleep 5
done
if [ "$LOCK_OWNED" = 1 ] && [ "$(cat "$L" 2>/dev/null)" = "$LOCK_TOKEN" ]; then rm -f "$L"; LOCK_OWNED=0; fi
echo "all done $(date +%T)" >> $S
