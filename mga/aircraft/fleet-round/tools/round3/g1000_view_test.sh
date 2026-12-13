#!/bin/bash
# g1000_view_test.sh -- Archer TX on the ground at KEZM: screenshots of the pilot view and the G1000 close-up
# view, and the FG1000 canvases' mipmapping. One FlightGear at a time; stops only its own fgfs.
port=5513; log=~/cosmic-fleet/build/test-g1000view.log; res=~/cosmic-fleet/build/test-g1000view.result
shots=~/cosmic-fleet/build/g1000view; mkdir -p "$shots"; rm -f "$shots"/*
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
    if cmd.startswith("get "): out.append(cmd[4:] + "=" + f.readline().strip())
print(" | ".join(out))
PY
}
setsid ~/.local/bin/fgfs-mga archer fast --no-ffb --no-terrasync --no-photoscenery --input off -- \
  --telnet=$port --timeofday=noon --disable-real-weather-fetch --disable-sound \
  --prop:/sim/paths/screenshot-dir=$shots > "$log" 2>&1 &
lp=$!
low=0
for i in $(seq 1 120); do
  sleep 1
  if ! kill -0 $lp 2>/dev/null; then echo "EXITED early after ${i}s" >> "$res"; break; fi
  ma=$(awk '/MemAvailable/{print $2}' /proc/meminfo)
  if [ "$ma" -lt 250000 ]; then low=$((low+1)); else low=0; fi
  if [ $low -ge 5 ]; then echo "ABORTED at ${i}s: memory low 5 s ($ma kB)" >> "$res"; break; fi
  if [ $i -eq 55 ]; then tel "set /controls/electrical/switches/battery 1" "set /controls/electrical/switches/avionics-master 1" "set /controls/electrical/switches/avionics-secondary 1" >> "$res"; fi
  if [ $i -eq 50 ]; then echo "t=50 $(tel 'get /cosmic/glass/status' 'get /canvas/by-index/texture[3]/name' 'get /canvas/by-index/texture[3]/mipmapping')" >> "$res"; tel "set /sim/current-view/view-number-raw 105" >/dev/null; fi
  if [ $i -eq 54 ]; then echo "t=54 $(tel 'get /sim/current-view/name')" >> "$res"; tel "run screen-capture" >/dev/null; fi
  if [ $i -eq 56 ]; then tel "set /sim/current-view/view-number-raw 106" >/dev/null; fi
  if [ $i -eq 60 ]; then echo "t=60 $(tel 'get /sim/current-view/name')" >> "$res"; tel "run screen-capture" >/dev/null; fi
  [ $i -eq 63 ] && break
done
kill -TERM -- -$lp 2>/dev/null || true; sleep 4; kill -KILL -- -$lp 2>/dev/null || true; wait "$lp" 2>/dev/null || true; lp=
ls -la $shots >> "$res"
grep -a "Cosmic glass" "$log" | head -3 >> "$res"
grep -aiE "glass.nas|PA28-181-MGA-set" "$log" | grep -aiE "error|fail" | head -5 >> "$res"
echo DONE >> "$res"
