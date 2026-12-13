#!/usr/bin/env bash
# Isolated F-22 installer tests. Never touches the user's FlightGear tree.
set -Eeuo pipefail
REPO="$(cd -- "$(dirname -- "$0")/../../../../.." && pwd)"
INSTALLER="$REPO/aircraft/next-gen/f22/board/install-f22.sh"
T="$(mktemp -d)"
trap 'rm -rf -- "$T"' EXIT
SRC="$T/f22-source"
DST="$T/destination"
BACKUPS="$T/backups"
BIN="$T/bin"
mkdir -p "$SRC/Engines" "$SRC/fgaddon/Models" "$SRC/fgaddon/Nasal" "$SRC/fgaddon/Sounds" "$SRC/fgaddon/Hud" \
         "$DST/Engines" "$DST/Models" "$DST/Nasal" "$DST/Sounds" "$DST/Hud" "$BACKUPS" "$BIN"
printf 'new fdm\n' > "$SRC/f22-cosmic.xml"
printf 'new engine\n' > "$SRC/Engines/F119-PW-100-cosmic.xml"
printf 'direct thrust definition\n' > "$SRC/Engines/direct.xml"
printf 'new model\n' > "$SRC/fgaddon/Models/F-22-cosmic-Model.xml"
printf 'new Nasal\n' > "$SRC/fgaddon/Nasal/cosmic-supersonic.nas"
printf 'new sound\n' > "$SRC/fgaddon/Sounds/cosmic-boom.wav"
printf 'new HUD\n' > "$SRC/fgaddon/Hud/F-22-cosmic-hud.xml"

# Successful install must back up all files which existed before replacement.
printf 'old fdm\n' > "$DST/f22-cosmic.xml"
printf 'old model\n' > "$DST/Models/F-22-cosmic-Model.xml"
F22_DEST="$DST" F22_BACKUP_ROOT="$BACKUPS" bash "$INSTALLER" "$SRC" > "$T/success.log"
[[ "$(cat "$DST/f22-cosmic.xml")" == "new fdm" ]]
[[ "$(cat "$DST/Models/F-22-cosmic-Model.xml")" == "new model" ]]
[[ -s "$DST/Engines/F119-PW-100-cosmic.xml" && -s "$DST/Engines/direct.xml" && -s "$DST/Nasal/cosmic-supersonic.nas" ]]
B="$(find "$BACKUPS" -mindepth 1 -maxdepth 1 -type d -name 'backup-*' -print -quit)"
[[ -n "$B" && -s "$B/originals.tgz" ]]
tar -xOf "$B/originals.tgz" f22-cosmic.xml | grep -qx 'old fdm'
tar -xOf "$B/originals.tgz" Models/F-22-cosmic-Model.xml | grep -qx 'old model'

# Mid-install cp failure must restore replaced files and remove newly created ones.
DST2="$T/destination-fail"
BACKUPS2="$T/backups-fail"
mkdir -p "$DST2/Engines" "$DST2/Models" "$BACKUPS2"
printf 'original fdm\n' > "$DST2/f22-cosmic.xml"
cat > "$BIN/cp" <<'EOF'
#!/usr/bin/env bash
set -Eeuo pipefail
COUNT_FILE="$F22_CP_COUNT_FILE"
n=0
[[ ! -f "$COUNT_FILE" ]] || n="$(cat "$COUNT_FILE")"
n=$((n + 1))
printf '%s\n' "$n" > "$COUNT_FILE"
if [[ "$n" -eq 2 ]]; then
  echo "injected copy failure" >&2
  exit 77
fi
exec /bin/cp "$@"
EOF
chmod +x "$BIN/cp"
if PATH="$BIN:$PATH" F22_CP_COUNT_FILE="$T/cp-count" F22_DEST="$DST2" F22_BACKUP_ROOT="$BACKUPS2" \
  bash "$INSTALLER" "$SRC" > "$T/failure.log" 2>&1; then
  echo "FAIL: injected mid-install copy failure unexpectedly succeeded" >&2
  exit 1
fi
[[ "$(cat "$DST2/f22-cosmic.xml")" == "original fdm" ]] || { echo "FAIL: replaced FDM was not restored" >&2; exit 1; }
[[ ! -e "$DST2/Engines/F119-PW-100-cosmic.xml" && ! -e "$DST2/Engines/direct.xml" ]] || { echo "FAIL: newly created engine files survived rollback" >&2; exit 1; }
[[ ! -e "$DST2/Models/F-22-cosmic-Model.xml" ]] || { echo "FAIL: newly created model survived rollback" >&2; exit 1; }

# A symlinked asset destination is refused before any writes.
DST3="$T/destination-link"
mkdir -p "$DST3/Engines" "$T/outside"
ln -s "$T/outside" "$DST3/Models"
if F22_DEST="$DST3" F22_BACKUP_ROOT="$T/backups-link" bash "$INSTALLER" "$SRC" > "$T/link.log" 2>&1; then
  echo "FAIL: symlinked parent destination was accepted" >&2
  exit 1
fi
[[ ! -e "$T/outside/F-22-cosmic-Model.xml" ]] || { echo "FAIL: installer wrote through symlink" >&2; exit 1; }


# A symlinked destination root is rejected before any writes.
DST4="$T/destination-root-link"
REAL4="$T/destination-root-target"
mkdir -p "$REAL4/Engines" "$REAL4/Models"
ln -s "$REAL4" "$DST4"
if F22_DEST="$DST4" F22_BACKUP_ROOT="$T/backups-root-link" bash "$INSTALLER" "$SRC" > "$T/root-link.log" 2>&1; then
  echo "FAIL: symlinked destination root was accepted" >&2
  exit 1
fi
[[ ! -e "$REAL4/f22-cosmic.xml" && ! -e "$REAL4/Engines/F119-PW-100-cosmic.xml" ]] || {
  echo "FAIL: installer wrote through symlinked destination root" >&2
  exit 1
}
echo "F-22 installer backup and rollback tests passed."
