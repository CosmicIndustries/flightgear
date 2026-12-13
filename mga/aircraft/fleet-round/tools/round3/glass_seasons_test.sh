#!/bin/bash
# glass_seasons_test.sh -- Archer TX on the ground at KEZM: screenshots of the pilot view and the G1000 PFD
# close-up (bold G1000 font), and the mga-seasons add-on driven to winter. One FlightGear at a time;
# stops only its own fgfs; puts the pilot's autosave back afterwards.
port=5515; log=~/cosmic-fleet/build/test-glass-seasons.log; res=~/cosmic-fleet/build/test-glass-seasons.result
shots=~/cosmic-fleet/build/glass-seasons; mkdir -p $shots; rm -f $shots/*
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
setsid ~/.local/bin/fgfs-mga archer fast --no-ffb --no-terrasync --no-photoscenery --input off -- \
  --telnet=$port --timeofday=noon --disable-real-weather-fetch --disable-sound \
  --prop:/sim/paths/screenshot-dir=$shots > "$log" 2>&1 &
lp=$!
low=0
for i in $(seq 1 100); do
  sleep 1
  if ! kill -0 $lp 2>/dev/null; then echo "EXITED early after ${i}s" >> "$res"; break; fi
  ma=$(awk '/MemAvailable/{print $2}' /proc/meminfo)
  if [ "$ma" -lt 250000 ]; then low=$((low+1)); else low=0; fi
  if [ $low -ge 5 ]; then echo "ABORTED at ${i}s: memory low 5 s ($ma kB)" >> "$res"; break; fi
  if [ $i -eq 46 ]; then tel "set /controls/electrical/switches/battery 1" "set /controls/electrical/switches/avionics-master 1" \
       "set /mga-seasons/position 3.0" "set /mga-seasons/active 1" >/dev/null; fi
  if [ $i -eq 51 ]; then echo "t=51 $(tel 'get /cosmic/glass/status' 'get /mga-seasons/label' 'get /environment/season' \
       'get /environment/snow-level-m' 'get /environment/surface/snow-thickness-factor' 'get /environment/surface/wetness')" >> "$res"
       tel "run screen-capture" >/dev/null; fi
  if [ $i -eq 54 ]; then tel "set /sim/current-view/view-number-raw 105" >/dev/null; fi
  if [ $i -eq 59 ]; then echo "t=59 $(tel 'get /sim/current-view/name')" >> "$res"; tel "run screen-capture" >/dev/null; fi
  [ $i -eq 63 ] && break
done
kill -TERM -- -$lp 2>/dev/null || true; sleep 4; kill -KILL -- -$lp 2>/dev/null || true; wait "$lp" 2>/dev/null || true; lp=
ls $shots >> "$res"
grep -aiE "mga-seasons|Cosmic glass" "$log" | head -4 >> "$res"
grep -aiE "nasal.*(error|runtime)|mga-seasons.*(error|fail)|PFD.nas|MFD.nas" "$log" | grep -viE "Error loading (MAP|WPT|AUX|NRST|FPL|CHKLIST)" | head -6 >> "$res"
echo DONE >> "$res"
