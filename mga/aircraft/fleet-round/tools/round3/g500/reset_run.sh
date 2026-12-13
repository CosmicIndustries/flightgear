#!/bin/bash
# reset_run.sh NAME...  Start as the user does, screenshot the G500, then do what a pilot does after a bad landing
# or to restart a lesson: FlightGear's reset (fgcommand "reset"), and screenshot it twice 25 s apart. A canvas whose
# update loop died on reset shows the same clock in both shots.
L=/tmp/fgfs-board.lock; R=~/cosmic-fleet/round3; G=$R/g500diag; port=5511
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
mkdir -p $G
while true; do
  q=0
  while [ $q -lt 3 ]; do
    if [ -e $L ] || pgrep -x fgfs >/dev/null || pgrep -f scenery_test.sh >/dev/null; then q=0; else q=$((q+1)); fi
    sleep 1
  done
  if ( set -o noclobber; printf '%s\n' "$LOCK_TOKEN" > "$L" ) 2>/dev/null; then LOCK_OWNED=1; break; fi
done
tn() { python3 - "$port" "$@" <<'PYEOF'
import socket, sys, time
s = socket.create_connection(("127.0.0.1", int(sys.argv[1])), 10); s.settimeout(10)
s.sendall(b"data\r\n"); time.sleep(0.3)
for c in sys.argv[2:]:
    s.sendall((c + "\r\n").encode()); time.sleep(0.6)
    if c.startswith("get"):
        print(c[4:], "=", s.recv(4096).decode(errors="replace").strip())
PYEOF
}
waitload() {
  local t0=$(date +%s)
  while [ $(( $(date +%s) - t0 )) -lt 300 ]; do
    sleep 5
    s=$(timeout 30 python3 ~/cosmic-fleet/tools/probe1.py $port /sim/sceneryloaded 2>/dev/null)
    [ "$s" = "true" ] || [ "$s" = "1" ] && return 0
  done
  return 1
}
for n in "$@"; do
  log=$G/reset-$n.log; res=$G/reset-$n.result; : > $res
  setsid ~/.local/bin/fgfs-mga "$n" -- --telnet=$port > "$log" 2>&1 &
  lp=$!
  if waitload; then
    sleep 20
    timeout 60 python3 $R/g500/live_shot.py $port $G/reset-$n-0-before.png -16 8 >> $res 2>&1
    echo "--- reset at $(date +%T)" >> $res
    tn "run reset" >> $res 2>&1
    sleep 15
    waitload && echo "reloaded $(date +%T)" >> $res
    sleep 20
    timeout 60 python3 $R/g500/live_shot.py $port $G/reset-$n-1-after.png -16 8 >> $res 2>&1
    sleep 25
    timeout 60 python3 $R/g500/live_shot.py $port $G/reset-$n-2-after-later.png -16 8 >> $res 2>&1
  else
    echo "no load" >> $res
  fi
  kill -TERM -- -$lp 2>/dev/null; sleep 5; kill -KILL -- -$lp 2>/dev/null
  echo "--- FG1000 / glass / nasal lines:" >> $res
  grep -aiE "fg1000|cosmic glass|canvas|runtime error|reset|reinit| at .*line" "$log" | grep -viE "svg layer" | sort | uniq -c | sort -rn | head -40 >> $res
  echo DONE >> $res
  sleep 5
done
if [ "$LOCK_OWNED" = 1 ] && [ "$(cat "$L" 2>/dev/null)" = "$LOCK_TOKEN" ]; then rm -f "$L"; LOCK_OWNED=0; fi
