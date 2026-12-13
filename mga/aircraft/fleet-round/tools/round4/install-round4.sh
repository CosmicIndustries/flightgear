#!/bin/bash
# install-round4.sh SRC: install round 4 (Air Tractor spray system) from a checkout of aircraft/fleet-round.
# Backs up both installed Air Tractors first, to ~/cosmic-fleet/round4/backup-DATE.tgz.
set -euo pipefail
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
SRC=${1:?usage: install-round4.sh FLEET_ROUND_DIR}
AC=$HOME/.fgfs/Aircraft
FGROOT=$HOME/.fgfs/fgdata_2024_1
mkdir -p $HOME/cosmic-fleet/round4
B=$HOME/cosmic-fleet/round4/backup-$(date +%Y%m%d-%H%M%S).tgz
tar -czf "$B" -C "$AC" Cosmic-AT502B Cosmic-AT802
echo "backup: $B"
[ -f "$FGROOT/Fonts/courier-bold.txf" ] || export COSMIC_GUIDANCE_FONT=helvetica_medium.txf
OUT=$(mktemp -d)
python3 "$SRC/tools/round4/make_round4.py" "$OUT"
for P in AT502B AT802; do
  D=$AC/Cosmic-$P
  cp "$OUT/Cosmic-$P/Nasal/ag.nas" "$D/Nasal/ag.nas"
  cp "$OUT/Cosmic-$P/Models/spray-fx.xml" "$OUT/Cosmic-$P/Models/spray-droplet.png" "$D/Models/"
  cp -r "$OUT/Cosmic-$P/Models/cockpit/." "$D/Models/cockpit/"
  python3 "$SRC/tools/round4/patch_installed.py" "$D"
  xmllint --noout "$D"/*-set.xml "$D/Models/Cosmic-$P.xml" "$D/Models/spray-fx.xml" "$D/Models/cockpit/cockpit.xml"
done
rm -rf "$OUT"
echo "round 4 installed"
