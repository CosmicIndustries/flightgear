#!/bin/bash
# apply3.sh: round 3 install. Back up first, then
#  1. regenerate the four Cosmic Models/*.xml with spec surface travel (gen_fleet.py + gen_fleet-spec.patch)
#     and install only those four XML files
#  2. spec_patch.py on the installed yasim and -set.xml files (trim range, AT flaps/hopper/condition lever)
#  3. set_schemes.py: per-type stick curves in controls.json, spray on the Cyborg 3D trigger (button 288),
#     Input/Event XML rewritten by fgfs-mga-controls' own writer
set -e
L=/tmp/fgfs-board.lock
LOCK_TOKEN="fleet-models pid=$BASHPID started=$(date +%s)"
LOCK_OWNED=0; INHERITED_LOCK=0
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
if [ -n "${FGFS_BOARD_LOCK_TOKEN:-}" ] && [ "$(cat "$L" 2>/dev/null)" = "$FGFS_BOARD_LOCK_TOKEN" ]; then
  LOCK_TOKEN="$FGFS_BOARD_LOCK_TOKEN"
  INHERITED_LOCK=1
else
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
fi
if pgrep -x fgfs >/dev/null 2>&1; then
  echo "ABORT: FlightGear is running; close it before changing installed aircraft files" >&2
  exit 1
fi
R=~/cosmic-fleet/round3; R2=~/cosmic-fleet/round2; A=~/.fgfs/Aircraft
B=$R/backups/$(date +%Y%m%d-%H%M%S); mkdir -p $B
cd $A && tar czf $B/cosmic-aircraft.tgz Cosmic-Decathlon Cosmic-Citabria Cosmic-AT502B Cosmic-AT802
tar czf $B/input.tgz -C ~ .config/fgfs-mga/controls.json .fgfs/Input/Event
echo "backed up to $B"
cd $R2
grep -q "def surface_anims" gen_fleet.py || patch -p0 gen_fleet.py < $R/gen_fleet-spec.patch
rm -rf $R/out && mkdir -p $R/out && python3 gen_fleet.py $R/out decathlon citabria at502b at802
for f in Decathlon Citabria AT502B AT802; do
  cp $R/out/Cosmic-$f/Models/Cosmic-$f.xml $A/Cosmic-$f/Models/Cosmic-$f.xml
done
echo "models installed"
python3 $R/spec_patch.py $A $R/ag.nas
python3 $R/set_schemes.py "06a3:0006 SAITEK CYBORG 3D USB=288"
echo "apply done $(date +%T)"
