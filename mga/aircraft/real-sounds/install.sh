#!/bin/bash
# Real-recording engine sounds for the fleet (see CREDITS.md).
#   bash install.sh          copy the sounds into each plane's Sounds/real/, write its sound file,
#                            and point its -set.xml at it
#   bash install.sh --undo   put back every -set.xml this script changed and remove what it added
# FlightGear only finds Aircraft/<dir>/... paths inside an aircraft folder, so each plane gets its
# own copy of the pack. Changed files are backed up first to ~/.fgfs/backups/real-sounds-<time>/.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
AC="${FG_AIRCRAFT_DIR:-$HOME/.fgfs/Aircraft}"
FGROOT="${FG_ROOT:-$HOME/.fgfs/fgdata_2024_1}"
STATE="$AC/.real-sounds-installed"
PLANES="Cosmic-AT502B:at502b-sound.xml:at502b-set.xml Cosmic-AT802:at802-sound.xml:at802-set.xml
Cosmic-Citabria:citabria-sound.xml:citabria-set.xml Cosmic-Decathlon:decathlon-sound.xml:decathlon-set.xml
PA28:PA28R-201-sound.xml:PA28R-201-set.xml SenecaII:PA44-180-sound.xml:PA44-180-set.xml
Cessna337:Cessna337-real-sound.xml:Cessna337-set.xml"

# an install from before the pack moved into each plane kept its state in CosmicSounds/
if [ -f "$AC/CosmicSounds/.installed" ] && [ ! -f "$STATE" ]; then
  grep -v '^added ' "$AC/CosmicSounds/.installed" > "$STATE"; rm -rf "$AC/CosmicSounds"
fi

if [ "${1:-}" = "--undo" ]; then
  [ -f "$STATE" ] || { echo "nothing to undo"; exit 0; }
  BK="$(head -n1 "$STATE")"
  tail -n +2 "$STATE" | while read -r kind f; do
    case "$kind" in
      changed) cp -v "$BK/$f" "$AC/$f" ;;
      added)   rm -rfv "${AC:?}/$f" ;;
    esac
  done
  rm -f "$STATE"; exit 0
fi

BK="$HOME/.fgfs/backups/real-sounds-$(date +%Y%m%d-%H%M%S)"
OLD=""; [ -f "$STATE" ] && { BK="$(head -n1 "$STATE")"; OLD="$(tail -n +2 "$STATE")"; }
mkdir -p "$BK"
{ echo "$BK"; [ -n "$OLD" ] && echo "$OLD"; } > "$STATE.new"
note() { grep -qxF "$1" "$STATE.new" || echo "$1" >> "$STATE.new"; }

for p in $PLANES; do
  IFS=: read -r d sound setf <<< "$p"
  [ -d "$AC/$d" ] || continue
  mkdir -p "$AC/$d/Sounds/real"
  cp "$HERE"/Sounds/*.wav "$HERE/CREDITS.md" "$AC/$d/Sounds/real/"
  note "added $d/Sounds/real"
done
python3 "$HERE/src/gen_sounds.py" "$AC" "$FGROOT"

for p in $PLANES; do
  IFS=: read -r d sound setf <<< "$p"
  [ -f "$AC/$d/$setf" ] && [ -f "$AC/$d/$sound" ] || continue
  if ! grep -qxF "changed $d/$setf" "$STATE.new"; then
    mkdir -p "$BK/$d"; cp "$AC/$d/$setf" "$BK/$d/$setf"; echo "changed $d/$setf" >> "$STATE.new"
  fi
  note "added $d/$sound"
  python3 "$HERE/src/gen_sounds.py" set "$AC/$d/$setf" "Aircraft/$d/$sound"
done
mv "$STATE.new" "$STATE"
echo "done. Undo with: bash $0 --undo"
