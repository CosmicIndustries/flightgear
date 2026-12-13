#!/bin/bash
# panel_fix2.sh: start the FG1000 from the set files (glass.nas), since FlightGear ignores <nasal> in sub-models.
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
B=$R/backups/panel-fix2-$(date +%Y%m%d-%H%M%S); mkdir -p $B
tar czf $B/current.tgz -C $A PA28/PA28R-201-set.xml PA28/PA28-181-MGA-set.xml PA28/Models/Cosmic-G500 \
  SenecaII/PA44-180-set.xml SenecaII/Models/Cosmic-G500
echo "backed up to $B"
python3 $R/g500/arrow_panel.py $A/PA28 $R/g500
python3 $R/g500/seminole_panel.py $A/SenecaII $R/g500
cp $R/g500/PA28-181-MGA-set.xml $A/PA28/PA28-181-MGA-set.xml
cp $R/g500/g1000.xml $R/g500/gdu2-scaled.xml $R/g500/glass.nas \
   $R/g500/GenericEISPublisher-PA28.nas $A/PA28/Models/Cosmic-G500/
for f in $A/PA28/PA28R-201-set.xml $A/PA28/PA28-181-MGA-set.xml $A/SenecaII/PA44-180-set.xml $A/PA28/Models/Cosmic-G500/*.xml $A/SenecaII/Models/Cosmic-G500/*.xml; do
  python3 -c "import xml.dom.minidom,sys; xml.dom.minidom.parse(sys.argv[1])" "$f" && echo "xml ok $f"
done
ls $A/PA28/Models/Cosmic-G500 $A/SenecaII/Models/Cosmic-G500
