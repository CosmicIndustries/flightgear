#!/bin/bash
# Install the Skymaster UVJ, the jet 337 concept and the variant spread beside the
# stock Cessna337 package.
#   bash install.sh            build from the stock package and copy the new files in
#   bash install.sh --undo     remove only the files this script added
# Only new file names are written (Cessna337-UVJ-*, Cessna337J-*, Cessna337-<variant>-*,
# new Engines/ and Models/ files, Systems/uvjoint.xml). An existing file is never
# overwritten: it is moved to a dated backup first. Needs no sudo.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
AC="${FG_CESSNA337_DIR:-$HOME/.fgfs/Aircraft/Cessna337}"
LIST="$AC/.uvj-installed-files"

if [ ! -f "$AC/Cessna337-set.xml" ]; then
  echo "Stock Cessna337 not found at $AC. Install it from the launcher's Aircraft page first," >&2
  echo "or set FG_CESSNA337_DIR." >&2
  exit 1
fi

if [ "${1:-}" = "--undo" ]; then
  [ -f "$LIST" ] || { echo "nothing to undo"; exit 0; }
  while read -r f; do rm -fv "$AC/$f"; done < "$LIST"
  rm -f "$LIST"; exit 0
fi

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
python3 "$HERE/src/build_uvj.py" "$AC" "$TMP"
python3 "$HERE/src/build_jet.py" "$AC" "$TMP"
python3 "$HERE/src/build_variants.py" "$AC" "$TMP"
# AeonWave can't load WAVs under ~4 KB (the starter and button clicks): give the new planes lengthened copies.
python3 "$HERE/src/fix_short_sounds.py" "$AC" "${FG_ROOT:-$HOME/.fgfs/fgdata_2024_1}" "$TMP"
rm -f "$TMP/variants.json"
FILES="$(cd "$TMP" && find . -type f | sed 's#^\./##' | sort)"
BK="$HOME/.fgfs/backups/skymaster-uvj-$(date +%Y%m%d-%H%M%S)"
: > "$LIST.new"
for f in $FILES; do
  if [ -e "$AC/$f" ]; then mkdir -p "$BK/$(dirname "$f")"; mv "$AC/$f" "$BK/$f"; echo "backed up $f -> $BK"; fi
  mkdir -p "$AC/$(dirname "$f")"; cp "$TMP/$f" "$AC/$f"; echo "installed $AC/$f"; echo "$f" >> "$LIST.new"
done
mv "$LIST.new" "$LIST"
echo "Fly it with:  fgfs-mga Cessna337-UVJ   (or Cessna337J-UVJ, Cessna337-T337-UVJ, Cessna337-SA550-UVJ, ...)"
echo "All of them:  ls $AC/*-set.xml"
