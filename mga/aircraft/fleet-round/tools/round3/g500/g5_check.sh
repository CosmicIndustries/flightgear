#!/bin/bash
# g5_check.sh: queue14. Lets the running Arrow flight test finish, then starts the Archer and the Arrow from
# scratch the way the user does (sound off) to check the G5 standby fix in glass.nas: screenshot as started,
# then battery + avionics master on, wait, screenshot again. Then carries on with the gross-weight flight tests
# (Seminole, Decathlon, Citabria) that queue13 had left.
L=/tmp/fgfs-board.lock; R=~/cosmic-fleet/round3; G=$R/g5check; port=5511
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
mkdir -p $G; S=$G/status.txt
echo "waiting for the arrow flight test $(date +%T)" > $S
while pgrep -f "ft_probe4.py 5511 arrow" >/dev/null; do sleep 10; done
# The preceding test should have stopped its own process group. Never kill an arbitrary FlightGear instance.
for i in $(seq 1 30); do
  pgrep -x fgfs >/dev/null || break
  sleep 1
done
if pgrep -x fgfs >/dev/null; then
  echo "ABORT: fgfs is still running; refusing to kill an unrelated FlightGear instance" >> "$S"
  exit 1
fi
# Take our own exclusive lock after the queued flight test releases its lock.
for i in $(seq 1 60); do
  if ( set -o noclobber; printf '%s\\n' "$LOCK_TOKEN" > "$L" ) 2>/dev/null; then
    LOCK_OWNED=1
    break
  fi
  sleep 1
done
if [ "$LOCK_OWNED" != 1 ]; then
  echo "ABORT: board lock is still held; refusing to overwrite it" >> "$S"
  exit 1
fi
echo "lock $(date +%T)" >> $S
for n in archer arrow; do
  log=$G/$n.log; res=$G/$n.result; : > $res
  setsid ~/.local/bin/fgfs-mga "$n" -- --telnet=$port --disable-sound > "$log" 2>&1 &
  lp=$!; t0=$(date +%s); ok=0
  while [ $(( $(date +%s) - t0 )) -lt 420 ]; do
    sleep 5
    pgrep -g $lp -x fgfs >/dev/null || { echo "EXITED early" >> $res; break; }
    s=$(timeout 30 python3 ~/cosmic-fleet/tools/probe1.py $port /sim/sceneryloaded 2>/dev/null)
    if [ "$s" = "true" ] || [ "$s" = "1" ]; then ok=1; echo "scenery loaded at $(( $(date +%s) - t0 ))s" >> $res; break; fi
  done
  if [ $ok = 1 ]; then
    sleep 20
    for p in /options/attitude-indicator /instrumentation/G5/start /systems/electrical/outputs/G5 /cosmic/glass/status; do
      echo "as started: $p = $(timeout 20 python3 ~/cosmic-fleet/tools/probe1.py $port $p)" >> $res; done
    timeout 60 python3 $R/g500/live_shot.py $port $G/$n-as-started.png -16 8 >> $res 2>&1
    python3 - $port <<'EOF'
import socket, sys, time
s = socket.create_connection(("127.0.0.1", int(sys.argv[1])), 10)
s.sendall(b"data\r\n"); time.sleep(0.3)   # data mode: no prompt replies left unread (prompt mode jammed the telnet port)
for c in ("set /controls/electrical/switches/battery true", "set /controls/electrical/switches/alternator true",
          "set /controls/electrical/switches/avionics-master true"):
    s.sendall((c + "\r\n").encode()); time.sleep(0.5)
time.sleep(1); s.close()
EOF
    sleep 10
    for p in /options/attitude-indicator /instrumentation/G5/start /systems/electrical/outputs/G5; do
      echo "avionics on: $p = $(timeout 20 python3 ~/cosmic-fleet/tools/probe1.py $port $p)" >> $res; done
    timeout 60 python3 $R/g500/live_shot.py $port $G/$n-avionics-on.png -16 8 >> $res 2>&1
  fi
  kill -TERM -- -$lp 2>/dev/null || true; sleep 5; kill -KILL -- -$lp 2>/dev/null || true; wait "$lp" 2>/dev/null || true; lp=
  grep -aiE "cosmic glass|nasal.*error|runtime error" "$log" | grep -viE "svg layer|Widget.nas" | sort | uniq -c | head -15 >> $res
  echo DONE >> $res
  echo "$n done $(date +%T)" >> $S
  sleep 5
done
if [ "$LOCK_OWNED" = 1 ] && [ "$(cat "$L" 2>/dev/null)" = "$LOCK_TOKEN" ]; then rm -f "$L"; LOCK_OWNED=0; fi
echo "check done, flight tests next $(date +%T)" >> $S
cd $R/ft && FT_GROSS=1 ./ft_test.sh seminole decathlon citabria
echo "queue14 done $(date +%T)" >> $S
