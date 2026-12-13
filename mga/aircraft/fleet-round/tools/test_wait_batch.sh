#!/bin/bash
# test_wait_batch.sh NAME...  Wait until the board is free (no lock, no fgfs for 15 s), take
# /tmp/fgfs-board.lock with noclobber, run test_start2.sh for each NAME one at a time, free the lock.
L=/tmp/fgfs-board.lock; S=~/cosmic-fleet/build/batch.status
LOCK_TOKEN="fleet-models pid=$BASHPID started=$(date +%s)"
LOCK_OWNED=0
cleanup() {
  if [ "$LOCK_OWNED" = 1 ] && [ "$(cat "$L" 2>/dev/null)" = "$LOCK_TOKEN" ]; then rm -f "$L"; fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP
echo "wait-batch $* queued $(date +%T)" > $S
while true; do
  q=0
  while [ $q -lt 15 ]; do
    if [ -e $L ] || pgrep -x fgfs >/dev/null; then q=0; else q=$((q+1)); fi
    sleep 1
  done
  if ( set -o noclobber; printf '%s\n' "$LOCK_TOKEN" > "$L" ) 2>/dev/null; then LOCK_OWNED=1; break; fi
done
echo "lock taken $(date +%T)" >> $S
export FGFS_BOARD_LOCK_TOKEN="$LOCK_TOKEN"
for n in "$@"; do
  echo "start $n $(date +%T)" >> $S
  FGFS_BOARD_LOCK_TOKEN="$LOCK_TOKEN" ~/cosmic-fleet/tools/test_start2.sh "$n"
  grep -q ABORTED ~/cosmic-fleet/build/test-$n.result && { echo "stopped: low memory on $n" >> $S; break; }
  sleep 5
done
if [ "$LOCK_OWNED" = 1 ] && [ "$(cat "$L" 2>/dev/null)" = "$LOCK_TOKEN" ]; then rm -f "$L"; LOCK_OWNED=0; fi
echo "all done $(date +%T)" >> $S
