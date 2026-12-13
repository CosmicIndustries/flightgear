#!/bin/bash
# xpdr_test.sh -- Archer TX in the air: does the transponder go to ALT by itself (Red Griffin needs ON/ALT)?
# One FlightGear at a time on this board; stops only its own fgfs.
port=5512; log=~/cosmic-fleet/build/test-xpdr.log; res=~/cosmic-fleet/build/test-xpdr.result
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
probe() {
python3 - "$port" "$@" <<'PY'
import socket, sys
s = socket.create_connection(("127.0.0.1", int(sys.argv[1])), timeout=5); f = s.makefile("rw")
props = ["/instrumentation/transponder/inputs/knob-mode", "/instrumentation/transponder/serviceable",
         "/instrumentation/transponder/operable", "/instrumentation/transponder/id-code",
         "/systems/electrical/outputs/transponder", "/instrumentation/it-gtx327/internal/powerup-test",
         "/cosmic/glass/xpdr-auto", "/cosmic/glass/status", "/gear/gear[1]/wow", "/rgatc/squawking",
         "/position/altitude-agl-ft", "/systems/electrical/bus/avionics", "/controls/electrical/switches/avionics-master"]
f.write("data\r\n"); f.flush()
if len(sys.argv) > 2:
    for sw in ["battery", "alternator", "avionics-master", "avionics-secondary"]:
        f.write("set /controls/electrical/switches/%s 1\r\n" % sw); f.flush()
    print("switched on battery, alternator, avionics"); sys.exit()
out = []
for p in props:
    f.write("get %s\r\n" % p); f.flush(); out.append("%s=%s" % (p.split("/",2)[-1], f.readline().strip()))
print(" | ".join(out))
PY
}
setsid ~/.local/bin/fgfs-mga archer fast --no-ffb --no-terrasync --no-photoscenery --input off -- \
  --telnet=$port --timeofday=noon --disable-real-weather-fetch --in-air --altitude=3000 --vc=100 \
  --heading=270 --disable-sound > "$log" 2>&1 &
lp=$!
for i in $(seq 1 150); do
  sleep 1
  if ! kill -0 $lp 2>/dev/null; then echo "EXITED early after ${i}s" >> "$res"; break; fi
  ma=$(awk '/MemAvailable/{print $2}' /proc/meminfo)
  if [ "$ma" -lt 250000 ]; then low=$((low+1)); else low=0; fi; if [ "${low:-0}" -ge 5 ]; then echo "ABORTED at ${i}s: memory low 5 s ($ma kB)" >> "$res"; break; fi
  if [ $i -eq 70 ]; then echo "t=${i}s $(probe 2>&1)" >> "$res"; echo "t=${i}s $(probe on 2>&1)" >> "$res"; fi
  if [ $i -eq 85 ] || [ $i -eq 95 ]; then echo "t=${i}s $(probe 2>&1)" >> "$res"; fi
  [ $i -eq 96 ] && break
done
kill -TERM -- -$lp 2>/dev/null || true; sleep 4; kill -KILL -- -$lp 2>/dev/null || true; wait "$lp" 2>/dev/null || true; lp=
echo "--- nasal errors:" >> "$res"
grep -aiE "nasal|glass|gtx|rgatc|red griffin" "$log" | grep -aiE "error|fail|runtime" | sort | uniq -c | head -15 >> "$res"
grep -a "Cosmic glass" "$log" | head -3 >> "$res"
echo DONE >> "$res"
