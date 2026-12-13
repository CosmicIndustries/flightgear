#!/bin/bash
# g5_freeze.sh TAG PLANE...: start each plane the way the user's launcher does (--enable-freeze, so the sim
# starts paused), sound off. While still paused: battery, alternator and avionics master on, wait, probe the
# G5 and screenshot. Then unpause, wait, probe and screenshot again. One FlightGear at a time, board lock held.
TAG=$1; shift
L=/tmp/fgfs-board.lock; R=~/cosmic-fleet/round3; G=$R/g5check; port=5511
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
mkdir -p $G; S=$G/view-$TAG.status
while pgrep -f scenery_test.sh >/dev/null || [ -e $L ]; do echo "waiting for board $(date +%T) $(cat $L 2>/dev/null)" > $S; sleep 15; done
( set -o noclobber; printf '%s\n' "$LOCK_TOKEN" > "$L" ) 2>/dev/null || { echo "lock race, stop" > $S; exit 1; }
LOCK_OWNED=1
echo "lock $(date +%T)" > $S
setp() { python3 - $port "$@" <<'EOF'
import socket, sys, time
s = socket.create_connection(("127.0.0.1", int(sys.argv[1])), 10)
s.sendall(b"data\r\n"); time.sleep(0.3)
for c in sys.argv[2:]:
    s.sendall((c + "\r\n").encode()); time.sleep(0.4)
time.sleep(0.5); s.close()
EOF
}
probe() { for p in /cosmic/glass/g5-boot /controls/electrical/switches/battery /sim/freeze/master /options/attitude-indicator /controls/electrical/switches/avionics-master \
    /systems/electrical/outputs/G5 /instrumentation/G5/electrical/instrument-volts /instrumentation/G5/start; do
    echo "$1: $p = $(timeout 20 python3 ~/cosmic-fleet/tools/probe1.py $port $p)"; done; }
for n in "$@"; do
  log=$G/view-$TAG-$n.log; res=$G/view-$TAG-$n.result; : > $res
  setsid ~/.local/bin/fgfs-mga "$n" -- --telnet=$port --disable-sound --enable-freeze > "$log" 2>&1 &
  lp=$!; t0=$(date +%s); ok=0
  while [ $(( $(date +%s) - t0 )) -lt 420 ]; do
    sleep 5
    pgrep -g $lp -x fgfs >/dev/null || { echo "EXITED early" >> $res; break; }
    s=$(timeout 30 python3 ~/cosmic-fleet/tools/probe1.py $port /sim/sceneryloaded 2>/dev/null)
    if [ "$s" = "true" ] || [ "$s" = "1" ]; then ok=1; echo "scenery loaded at $(( $(date +%s) - t0 ))s" >> $res; break; fi
  done
  if [ $ok = 1 ]; then
    sleep 15
    probe "paused, as started" >> $res
    setp "set /controls/electrical/switches/battery true" "set /controls/electrical/switches/alternator true" \
         "set /controls/electrical/switches/avionics-master true"
    sleep 10
    probe "paused, avionics on" >> $res
    timeout 60 python3 $R/g500/live_shot.py $port $G/view-$TAG-$n-paused.png -14 8; timeout 60 python3 $R/g500/live_shot.py $port $G/view-$TAG-$n-paused-right.png -14 -28 >> $res 2>&1
    setp "set /sim/freeze/master false" "set /sim/freeze/clock false"
    sleep 12
    probe "running, avionics on" >> $res
    timeout 60 python3 $R/g500/live_shot.py $port $G/view-$TAG-$n-running-right.png -14 -28 >> $res 2>&1
  fi
  kill -TERM -- -$lp 2>/dev/null; sleep 5; kill -KILL -- -$lp 2>/dev/null
  grep -aiE "cosmic glass|nasal.*error|runtime error|  at " "$log" | grep -viE "svg layer|Widget.nas" | sort | uniq -c | head -15 >> $res
  echo DONE >> $res
  echo "$n done $(date +%T)" >> $S
  sleep 5
done
if [ "$LOCK_OWNED" = 1 ] && [ "$(cat "$L" 2>/dev/null)" = "$LOCK_TOKEN" ]; then rm -f "$L"; LOCK_OWNED=0; fi
echo "all done $(date +%T)" >> $S
