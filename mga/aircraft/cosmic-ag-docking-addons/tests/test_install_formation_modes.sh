#!/usr/bin/env bash
# Isolated installer test: uses a temporary FG_ROOT, project root, and HOME.
set -Eeuo pipefail

D="$(cd -- "$(dirname -- "$0")/.." && pwd)"
T="$(mktemp -d)"
trap 'rm -rf -- "$T"' EXIT
H="$T/home"
R="$T/fgroot"
P="$T/project"
mkdir -p "$H" "$R/Nasal" "$P/Nasal"

write_xml() {
  local path="$1" body="$2"
  mkdir -p "$(dirname "$path")"
  printf '%s\n' "$body" > "$path"
}

# Required FG_ROOT hook targets.
write_xml "$R/Aircraft/Cosmic-AgParasite/Models/remora-drone-v2-port.xml" '<PropertyList></PropertyList>'
write_xml "$R/Aircraft/Cosmic-AgParasite/Models/remora-drone-v2-starboard.xml" '<PropertyList></PropertyList>'
write_xml "$R/Aircraft/Cosmic-AgMothership/Models/mothership.xml" '<PropertyList></PropertyList>'
write_xml "$R/Aircraft/Cosmic-AgMothership/Cosmic-AgMothership-set.xml" '<PropertyList><keyboard></keyboard></PropertyList>'

# Required project hook targets.
write_xml "$P/Models/v2/remora-drone-v2-port.xml" '<PropertyList></PropertyList>'
write_xml "$P/Models/v2/remora-drone-v2-starboard.xml" '<PropertyList></PropertyList>'
write_xml "$P/Aircraft/Cosmic-AgMothership/Models/mothership.xml" '<PropertyList></PropertyList>'
write_xml "$P/Aircraft/Cosmic-AgMothership/Cosmic-AgMothership-set.xml" '<PropertyList><keyboard></keyboard></PropertyList>'

# FlightGear stock spray texture used as the particle texture source.
mkdir -p "$R/Aircraft/c172p/Models/Effects/pontoon"
printf 'stock spray texture\n' > "$R/Aircraft/c172p/Models/Effects/pontoon/spray.png"

# Simulate a pre-existing asset at a filename the installer will replace.
printf 'user-owned remora model\n' > "$R/Aircraft/Cosmic-AgParasite/Models/remora-modes.ac"

HOME="$H" FG_ROOT="$R" PROJECT_ROOT="$P" SRC="$D" \
  bash "$D/install-formation-modes.sh" > "$T/install.log" 2>&1

B="$(find "$H/backups" -mindepth 1 -maxdepth 1 -type d -name 'cosmic-modes-*' -print -quit)"
[[ -n "$B" ]] || { cat "$T/install.log"; echo "backup directory missing" >&2; exit 1; }
[[ -s "$B/backup-map.tsv" ]] || { echo "backup map missing or empty" >&2; exit 1; }

# The previous model must be recoverable byte-for-byte.
backup_path="$(awk -F '\t' -v target="$R/Aircraft/Cosmic-AgParasite/Models/remora-modes.ac" '$1=="BACKUP" && $2==target {print $3}' "$B/backup-map.tsv")"
[[ -n "$backup_path" && -f "$backup_path" ]] || { echo "pre-existing remora model not backed up" >&2; exit 1; }
[[ "$(cat "$backup_path")" == "user-owned remora model" ]] || { echo "backup content differs" >&2; exit 1; }
grep -q '^CREATED' "$B/backup-map.tsv" || { echo "new-file records missing from backup map" >&2; exit 1; }

# New asset copies and Nasal hooks must exist in both trees.
for path in \
  "$R/Aircraft/Cosmic-AgParasite/Models/remora-modes.ac" \
  "$P/Models/v2/remora-modes.ac" \
  "$R/Aircraft/Cosmic-AgMothership/Models/retardant-bag.ac" \
  "$P/Aircraft/Cosmic-AgMothership/Models/retardant-bag.ac" \
  "$R/Nasal/cosmic_modes.nas" "$P/Nasal/cosmic_modes.nas"; do
  [[ -s "$path" ]] || { echo "expected asset missing: $path" >&2; exit 1; }
done
grep -q 'cosmic-modes' "$R/Aircraft/Cosmic-AgParasite/Models/remora-drone-v2-port.xml"
grep -q 'cosmic-modes' "$P/Aircraft/Cosmic-AgMothership/Cosmic-AgMothership-set.xml"

# Verify the touched XML documents are well formed.
python3 - "$R" "$P" <<'PY'
import pathlib
import sys
import xml.etree.ElementTree as ET
roots = [pathlib.Path(p) for p in sys.argv[1:]]
files = []
for root in roots:
    files.extend(root.rglob("*.xml"))
for path in files:
    ET.parse(path)
print(f"validated {len(files)} installer XML files")
PY

echo "Aquila agricultural installer backup and hook tests passed."
