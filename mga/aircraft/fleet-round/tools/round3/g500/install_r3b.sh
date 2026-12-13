#!/bin/bash
# install_r3b.sh: round 3 panel tidy. Archer TX: G5 and GMA 1347 audio panel on a sub-panel between the screens
# (covers the old VOR holes). New Archer trainer (G1000 at 78% plus a small six-pack). Seminole G500 at 82% and
# 4 mm higher so it clears the gear placard. Control scheme for the trainer. Backs up everything it changes first.
set -e
L=/tmp/fgfs-board.lock
LOCK_TOKEN="fleet-models pid=$BASHPID started=$(date +%s)"
LOCK_OWNED=0
cleanup_lock() {
  if [ "$LOCK_OWNED" = 1 ] && [ "$(cat "$L" 2>/dev/null)" = "$LOCK_TOKEN" ]; then
    rm -f "$L"
    LOCK_OWNED=0
  fi
}
trap cleanup_lock EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP
for i in $(seq 1 20); do
  if ( set -o noclobber; printf '%s\n' "$LOCK_TOKEN" > "$L" ) 2>/dev/null; then
    LOCK_OWNED=1
    break
  fi
  sleep 1
done
if [ "$LOCK_OWNED" != 1 ]; then
  echo "ABORT: another fleet test or install owns the board lock" >&2
  exit 1
fi
if pgrep -x fgfs >/dev/null 2>&1; then
  echo "ABORT: FlightGear is running; close it before changing installed aircraft files" >&2
  exit 1
fi
R=~/cosmic-fleet/round3; A=~/.fgfs/Aircraft
B=$R/backups/r3b-$(date +%Y%m%d-%H%M%S); mkdir -p $B
tar czf $B/aircraft.tgz -C $A PA28/Models/PA28-181-MGA.xml PA28/Models/Cosmic-G500 PA28/PA28-181-MGA-set.xml \
  SenecaII/Models/PA44-180.xml SenecaII/Models/Cosmic-G500
cp ~/.config/fgfs-mga/controls.json $B/controls.json
echo "backed up to $B"
cp $R/g500/PA28-181-MGA.xml $R/g500/PA28-181-MGA-trainer.xml $A/PA28/Models/
cp $R/g500/PA28-181-MGA-trainer-set.xml $A/PA28/
cp $R/g500/tx-plate.ac $R/g500/trainer-plate.ac $R/g500/gma1347.xml $R/g500/sixpack-mini.xml \
   $R/g500/g1000-t.xml $R/g500/gdu2-t.xml $R/g500/g1000.xml $R/g500/gdu2-scaled.xml $R/g500/glass.nas \
   $R/g500/GenericEISPublisher-PA28.nas $A/PA28/Models/Cosmic-G500/
tar xzf $R/backups/seminole-panel-20261205-122540/PA44-180-model.tgz -C $A
python3 $R/g500/seminole_panel.py $A/SenecaII $R/g500
for f in $A/PA28/Models/PA28-181-MGA.xml $A/PA28/Models/PA28-181-MGA-trainer.xml $A/PA28/PA28-181-MGA-trainer-set.xml \
         $A/PA28/Models/Cosmic-G500/*.xml $A/SenecaII/Models/PA44-180.xml $A/SenecaII/Models/Cosmic-G500/*.xml; do
  python3 -c "import xml.dom.minidom,sys; xml.dom.minidom.parse(sys.argv[1])" "$f" && echo "xml ok $f"
done
python3 $R/set_schemes.py > $B/set_schemes.out 2>&1 && echo "schemes written (trainer added)"; tail -3 $B/set_schemes.out
