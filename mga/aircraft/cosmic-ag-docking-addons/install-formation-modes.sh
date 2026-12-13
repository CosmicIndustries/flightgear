#!/usr/bin/env bash
# Installs the formation modes (Nasal/cosmic_modes.nas), the Remora spray /
# scout add-on and the retardant bag into the project and into fgdata, with
# one-line hooks in files owned by the docking work:
#   remora-drone-v2-{port,starboard}.xml  <model> remora-modes.xml
#   mothership.xml                         <model> retardant-bag.xml
#   Cosmic-AgMothership-set.xml            Ctrl-F (key 6) -> cosmic_modes.key_formation()
# Idempotent: hooks are only added once (marker "cosmic-modes").
# Backups of every hooked file: ~/backups/cosmic-modes-<time>/
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
P="${PROJECT_ROOT:-$(cd "$HERE/../.." && pwd)}"
R="${FG_ROOT:-$HOME/.fgfs/fgdata_2024_1}"
SRC="${SRC:-$HERE}"
B="$HOME/backups/cosmic-modes-$(date +%Y%m%d-%H%M%S)-$"
HOOKED=(
  "$R/Aircraft/Cosmic-AgParasite/Models/remora-drone-v2-port.xml"
  "$R/Aircraft/Cosmic-AgParasite/Models/remora-drone-v2-starboard.xml"
  "$R/Aircraft/Cosmic-AgMothership/Models/mothership.xml"
  "$R/Aircraft/Cosmic-AgMothership/Cosmic-AgMothership-set.xml"
  "$P/Models/v2/remora-drone-v2-port.xml"
  "$P/Models/v2/remora-drone-v2-starboard.xml"
  "$P/Aircraft/Cosmic-AgMothership/Models/mothership.xml"
  "$P/Aircraft/Cosmic-AgMothership/Cosmic-AgMothership-set.xml"
)
# Resolve and validate every source and existing hook before backing up or
# mutating anything. The demo project itself is external to this repository;
# PROJECT_ROOT can point at an isolated fixture or the installed demo.
TEX="$R/Aircraft/c172p/Models/Effects/pontoon/spray.png"
SOURCES=(
  "$SRC/remora-modes.ac" "$SRC/remora-modes.xml" "$TEX"
  "$SRC/retardant-bag.ac" "$SRC/retardant-bag.xml" "$SRC/cosmic_modes.nas"
)
for f in "${HOOKED[@]}"; do
  [[ -f "$f" ]] || { echo "ERROR: required hook target missing: $f" >&2; exit 1; }
done
for f in "${SOURCES[@]}"; do
  [[ -f "$f" ]] || { echo "ERROR: required source asset missing: $f" >&2; exit 1; }
done

ASSET_TARGETS=(
  "$R/Aircraft/Cosmic-AgParasite/Models/remora-modes.ac"
  "$R/Aircraft/Cosmic-AgParasite/Models/remora-modes.xml"
  "$R/Aircraft/Cosmic-AgParasite/Models/Effects/spray.png"
  "$R/Aircraft/Cosmic-AgMothership/Models/retardant-bag.ac"
  "$R/Aircraft/Cosmic-AgMothership/Models/retardant-bag.xml"
  "$R/Nasal/cosmic_modes.nas"
  "$P/Models/v2/remora-modes.ac"
  "$P/Models/v2/remora-modes.xml"
  "$P/Models/v2/Effects/spray.png"
  "$P/Aircraft/Cosmic-AgMothership/Models/retardant-bag.ac"
  "$P/Aircraft/Cosmic-AgMothership/Models/retardant-bag.xml"
  "$P/Nasal/cosmic_modes.nas"
)
for f in "${ASSET_TARGETS[@]}"; do
  if [[ -L "$f" || ( -e "$f" && ! -f "$f" ) ]]; then
    echo "ERROR: refusing non-regular asset destination: $f" >&2
    exit 1
  fi
done

mkdir -p "$B/originals"
: > "$B/backup-map.tsv"
for f in "${HOOKED[@]}" "${ASSET_TARGETS[@]}"; do
  rel="${f#/}"
  d="$B/originals/$rel"
  if [[ -f "$f" ]]; then
    mkdir -p "$(dirname "$d")"
    cp -p "$f" "$d"
    printf 'BACKUP\t%s\t%s\n' "$f" "$d" >> "$B/backup-map.tsv"
  else
    printf 'CREATED\t%s\n' "$f" >> "$B/backup-map.tsv"
  fi
done
echo "backups: $B (see backup-map.tsv for every original and newly created target)"

# new files
for M in "$R/Aircraft/Cosmic-AgParasite/Models" "$P/Models/v2"; do
  install -d "$M" "$M/Effects"
  install -m 644 "$SRC/remora-modes.ac" "$SRC/remora-modes.xml" "$M/"
  install -m 644 "$TEX" "$M/Effects/spray.png"
done
for M in "$R/Aircraft/Cosmic-AgMothership/Models" "$P/Aircraft/Cosmic-AgMothership/Models"; do
  install -d "$M"
  install -m 644 "$SRC/retardant-bag.ac" "$SRC/retardant-bag.xml" "$M/"
done
install -d "$R/Nasal" "$P/Nasal"
install -m 644 "$SRC/cosmic_modes.nas" "$R/Nasal/"
install -m 644 "$SRC/cosmic_modes.nas" "$P/Nasal/"

# hooks
python3 - "${HOOKED[@]}" <<'PY'
import sys
MODEL = """  <!-- cosmic-modes: {what} (Scripts/formation-addons) -->
  <model>
    <name>{name}</name>
    <path>{path}</path>
  </model>
</PropertyList>"""
KEY = """      <!-- cosmic-modes: formation modes (Nasal/cosmic_modes.nas) -->
      <key n="6">
        <name>Ctrl-F</name>
        <desc>Drone formation: escort / scout ahead / spray behind</desc>
        <binding>
          <command>nasal</command>
          <script>cosmic_modes.key_formation();</script>
        </binding>
      </key>
    </keyboard>"""
for f in sys.argv[1:]:
    s = open(f).read()
    if "cosmic-modes" in s:
        print("already hooked:", f); continue
    if f.endswith("-set.xml"):
        assert s.count("</keyboard>") == 1 and 'key n="6"' not in s, f
        s = s.replace("    </keyboard>", KEY, 1) if "    </keyboard>" in s else s.replace("</keyboard>", KEY.strip(), 1)
    elif "remora-drone-v2" in f:
        assert s.count("</PropertyList>") == 1, f
        s = s.replace("</PropertyList>", MODEL.format(what="spray bar, spray mist and scout gimbal",
                                                     name="remora-modes", path="remora-modes.xml"))
    else:
        assert s.count("</PropertyList>") == 1, f
        s = s.replace("</PropertyList>", MODEL.format(what="fire retardant bag in the belly ring",
                                                     name="retardant-bag", path="retardant-bag.xml"))
    open(f, "w").write(s)
    print("hooked:", f)
PY
for f in "${HOOKED[@]}"; do xmllint --noout "$f" 2>/dev/null || python3 -c "import sys,xml.dom.minidom as m; m.parse(sys.argv[1])" "$f"; done
echo "installed; xml ok"
