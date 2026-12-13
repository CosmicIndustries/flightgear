#!/bin/bash
# seasons_defer_test.sh -- Archer on the ground (KEZM, or AIRPORT=PAHO for a snowy place): mga-seasons
# real snow from weather, the slider pausing it, Environment Settings changes making both step back. One FlightGear at a time;
# stops only its own fgfs; puts the pilot's autosave back afterwards.
port=5515; log=~/cosmic-fleet/build/test-seasons-defer.log; res=~/cosmic-fleet/build/test-seasons-defer.result
shots=~/cosmic-fleet/build/seasons; mkdir -p $shots; rm -f $shots/*
L=/tmp/fgfs-board.lock
LOCK_TOKEN="fleet-models pid=$BASHPID started=$(date +%s)"
AUTOSAVE=$HOME/.fgfs/autosave_2024_1.xml
BACKUP=$(mktemp /tmp/fgfs-autosave.XXXXXX)
BACKUP_OK=0; LOCK_OWNED=0; lp=
cleanup() {
  if [ -n "$lp" ]; then
    kill -TERM -- "-$lp" 2>/dev/null || true
    sleep 4
    kill -KILL -- "-$lp" 2>/dev/null || true
    wait "$lp" 2>/dev/null || true
  fi
  if [ "$BACKUP_OK" = 1 ] && [ -s "$BACKUP" ]; then cp -p "$BACKUP" "$AUTOSAVE"; fi
  rm -f "$BACKUP"
  if [ "$LOCK_OWNED" = 1 ] && [ "$(cat "$L" 2>/dev/null)" = "$LOCK_TOKEN" ]; then rm -f "$L"; fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP
for i in $(seq 1 20); do
  if ( set -o noclobber; printf '%s\n' "$LOCK_TOKEN" > "$L" ) 2>/dev/null; then LOCK_OWNED=1; break; fi
  sleep 1
done
if [ "$LOCK_OWNED" != 1 ]; then echo "BUSY: board lock held" > "$res"; exit 1; fi
if pgrep -x fgfs >/dev/null; then echo "BUSY: another fgfs is running" > "$res"; exit 1; fi
if [ -f "$AUTOSAVE" ] && cp -p "$AUTOSAVE" "$BACKUP"; then BACKUP_OK=1; fi
rm -f "$res"
tel() {
python3 - "$port" "$@" <<'PY'
import socket, sys
s = socket.create_connection(("127.0.0.1", int(sys.argv[1])), timeout=5); f = s.makefile("rw")
f.write("data\r\n"); f.flush()
out = []
for cmd in sys.argv[2:]:
    f.write(cmd + "\r\n"); f.flush()
    if cmd.startswith("get "): out.append(cmd[4:].rsplit("/", 1)[-1] + "=" + f.readline().strip())
print(" | ".join(out))
PY
}
# light c172p through 'raw' (fgfs + the add-ons only): the board is short of memory with the Archer's G1000
setsid ~/.local/bin/fgfs-mga raw -- --aircraft=c172p --airport=${AIRPORT:-KEZM} --disable-terrasync --prop:/sim/rendering/shaders/quality-level=2 --telnet=$port --timeofday=noon --disable-real-weather-fetch --disable-sound \
  --prop:/sim/paths/screenshot-dir=$shots > "$log" 2>&1 &
lp=$!
low=0
R=
for i in $(seq 1 170); do
  sleep 1
  if ! kill -0 $lp 2>/dev/null; then echo "EXITED early after ${i}s" >> "$res"; break; fi
  ma=$(awk '/MemAvailable/{print $2}' /proc/meminfo)
  if [ "$ma" -lt 250000 ]; then low=$((low+1)); else low=0; fi
  if [ $low -ge 5 ]; then echo "ABORTED at ${i}s: memory low 5 s ($ma kB)" >> "$res"; break; fi
  # time everything from when the add-on says it is ready (start-up time varies a lot on this board)
  if [ -z "$R" ] && grep -aq "mga-seasons: ready" "$log"; then R=$i; fi
  [ -z "$R" ] && continue
  k=$((i-R))
  if [ $k -eq 30 ]; then tel "set /mga-seasons/position 3.0" "set /mga-seasons/active 1" "set /mga-seasons/loop 1" >/dev/null; fi
  if [ $k -eq 34 ]; then tel "set /environment/season 0.7" >/dev/null; fi   # what Environment Settings > Season does
  if [ $k -eq 38 ]; then tel "set /environment/snow-level-m 2500" >/dev/null; fi   # Environment Settings > Snow line by hand
  case $k in 28|33|37|41) echo "k=$k $(tel 'get /mga-seasons/label' 'get /mga-seasons/active' 'get /mga-seasons/real-snow/state' 'get /mga-seasons/real-snow/holding' \
       'get /mga-seasons/real-snow/depth-m' 'get /mga-seasons/real-snow/photo-white' 'get /environment/params/metar-updates-snow-level' 'get /environment/season' \
       'get /environment/snow-level-m' 'get /environment/surface/snow-thickness-factor' 'get /position/ground-elev-m' 2>&1 | tail -1)" >> "$res";; esac
  [ $k -eq 28 ] && tel "run screen-capture" >/dev/null
  [ $k -eq 42 ] && break
done
kill -TERM -- -$lp 2>/dev/null || true; sleep 4; kill -KILL -- -$lp 2>/dev/null || true; wait "$lp" 2>/dev/null || true; lp=
ls $shots >> "$res"
grep -aiE "mga-seasons|real-snow|Cosmic glass" "$log" | head -4 >> "$res"
grep -aiE "nasal.*(error|runtime)|(mga-seasons|real-snow).*(error|fail)|PFD.nas|MFD.nas" "$log" | grep -viE "Error loading (MAP|WPT|AUX|NRST|FPL|CHKLIST)" | head -6 >> "$res"
echo DONE >> "$res"
