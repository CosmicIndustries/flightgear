#!/bin/bash
# panel_shot.sh [--apply] NAME...  Round 3 glass panels. Under the board lock: optionally back up and install the
# Arrow G500 panel (arrow_panel.py), then ground-start each plane at KEZM, look down at the panel, take
# FlightGear's own screenshot, record frame rate, memory and every FG1000/G500/G5/Nasal error in the log.
L=/tmp/fgfs-board.lock; R=~/cosmic-fleet/round3; S=$R/panel${TAG:-3}-status.txt; port=5511
LOCK_TOKEN="fleet-models pid=$BASHPID started=$(date +%s)"
LOCK_OWNED=0; lp=
cleanup() {
  if [ -n "$lp" ]; then
    kill -TERM -- "-$lp" 2>/dev/null || true
    sleep 5
    kill -KILL -- "-$lp" 2>/dev/null || true
    wait "$lp" 2>/dev/null || true
    lp=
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
apply=0; [ "$1" = "--apply" ] && { apply=1; shift; }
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
if [ $apply = 1 ]; then
  B=$R/backups/panel-$(date +%Y%m%d-%H%M%S); mkdir -p $B
  tar czf $B/pa28-cosmic-files.tgz -C ~/.fgfs/Aircraft PA28/Models/PA28R-201.xml PA28/PA28R-201-set.xml && echo "backed up to $B" >> $S
  python3 $R/g500/arrow_panel.py ~/.fgfs/Aircraft/PA28 $R/g500 >> $S 2>&1 || { echo "apply FAILED" >> $S; if [ "$LOCK_OWNED" = 1 ] && [ "$(cat "$L" 2>/dev/null)" = "$LOCK_TOKEN" ]; then rm -f "$L"; LOCK_OWNED=0; fi; exit 1; }
fi
tn() { python3 - "$port" "$@" <<'PYEOF'
import socket, sys, time
s = socket.create_connection(("127.0.0.1", int(sys.argv[1])), 10)
s.settimeout(10)
s.sendall(b"data\r\n"); time.sleep(0.3)
for c in sys.argv[2:]:
    s.sendall((c + "\r\n").encode()); time.sleep(0.6)
    if c.startswith("get"):
        print(c[4:], "=", s.recv(4096).decode(errors="replace").strip())
s.close()
PYEOF
}
mkdir -p $R/shots
for n in "$@"; do
  log=$R/panel${TAG:-3}-$n.log; res=$R/panel${TAG:-3}-$n.result; : > $res
  setsid ~/.local/bin/fgfs-mga "$n" fast --no-ffb --no-terrasync --no-photoscenery --input off -- \
    --telnet=$port --timeofday=noon --disable-real-weather-fetch > "$log" 2>&1 &
  lp=$!; t0=$(date +%s); ok=0
  while [ $(( $(date +%s) - t0 )) -lt 360 ]; do
    sleep 5
    pgrep -g $lp -x fgfs >/dev/null || { echo "EXITED early" >> $res; break; }
    ma=$(awk '/MemAvailable/{print $2}' /proc/meminfo); [ "$ma" -lt 250000 ] && { echo "ABORTED low memory ${ma} kB" >> $res; break; }
    s=$(timeout 30 python3 ~/cosmic-fleet/tools/probe1.py $port /sim/sceneryloaded 2>/dev/null)
    if [ "$s" = "true" ] || [ "$s" = "1" ]; then ok=1; echo "scenery loaded at $(( $(date +%s) - t0 ))s" >> $res; break; fi
  done
  if [ $ok = 1 ]; then
    sleep 20
    tn "set /sim/current-view/pitch-offset-deg -16" "set /sim/current-view/heading-offset-deg ${HDG:-8}" "set /sim/current-view/field-of-view 50" \
       "get /sim/frame-rate" "get /cosmic/glass/status" "get /canvas/by-index/texture[0]/name" "get /canvas/by-index/texture[1]/name" "get /canvas/by-index/texture[2]/name" "get /canvas/by-index/texture[3]/name" "get /canvas/by-index/texture[4]/name" "get /canvas/by-index/texture[5]/name" >> $res
    sleep 4
    before=$(date +%s)
    tn "run screen-capture"
    sleep 6
    f=$(find ~ /tmp -maxdepth 4 -name "fgfs-*" -newermt "@$before" \( -name "*.png" -o -name "*.jpg" \) 2>/dev/null | head -1)
    if [ -n "$f" ]; then cp "$f" $R/shots/panel${TAG:-3}-$n.png && rm -f "$f" && echo "shot saved" >> $res; else echo "no screenshot file" >> $res; fi
    tn "get /sim/frame-rate" >> $res
    ma=$(awk '/MemAvailable/{print $2}' /proc/meminfo); echo "MemAvailable ${ma} kB; fgfs RSS $(ps -o rss= -p $(pgrep -g $lp -x fgfs | head -1)) kB" >> $res
  fi
  kill -TERM -- -$lp 2>/dev/null; sleep 5; kill -KILL -- -$lp 2>/dev/null
  echo "--- G500/FG1000/G5 lines:" >> $res
  grep -aiE "fg1000|g500|gdu|G5\b|canvas" "$log" | sort | uniq -c | sort -rn | head -15 >> $res
  echo "--- nasal and model errors:" >> $res
  grep -aiE "nasal.*error|error|failed to load|not found|cannot" "$log" | grep -viE "joystick|metar|terrasync|translation|hid|udev|fgcom|swift|Widget.nas" | sort | uniq -c | sort -rn | head -15 >> $res
  echo DONE >> $res
  sleep 5
done
if [ "$LOCK_OWNED" = 1 ] && [ "$(cat "$L" 2>/dev/null)" = "$LOCK_TOKEN" ]; then rm -f "$L"; LOCK_OWNED=0; fi
echo "all done $(date +%T)" >> $S
