#!/usr/bin/env bash
# install-f22.sh REPO_F22_DIR: install the F-22 model and FGAddon files.
# Every replaced file is archived first; a failed copy restores originals and
# removes newly-created files. Backup directory is unique per invocation.
set -Eeuo pipefail

SRC="$(cd -- "${1:?usage: install-f22.sh path/to/aircraft/next-gen/f22}" && pwd)"
DST="${F22_DEST:-$HOME/.fgfs/Aircraft-eval/Lockheed-Martin-FA-22A-Raptor}"
BACKUP_ROOT="${F22_BACKUP_ROOT:-$HOME/cosmic-fleet/f22}"

[[ -d "$DST" && ! -L "$DST" ]] || { echo "destination aircraft directory missing or is a symlink: $DST" >&2; exit 1; }
[[ -d "$DST/Engines" ]] || { echo "destination Engines directory missing: $DST/Engines" >&2; exit 1; }
[[ -d "$SRC/fgaddon" ]] || { echo "F-22 FGAddon source directory missing: $SRC/fgaddon" >&2; exit 1; }
[[ -f "$SRC/f22-cosmic.xml" && ! -L "$SRC/f22-cosmic.xml" ]] || { echo "missing FDM source" >&2; exit 1; }
[[ -f "$SRC/Engines/F119-PW-100-cosmic.xml" && ! -L "$SRC/Engines/F119-PW-100-cosmic.xml" ]] || { echo "missing engine source" >&2; exit 1; }
[[ -f "$SRC/Engines/direct.xml" && ! -L "$SRC/Engines/direct.xml" ]] || { echo "missing direct thruster source" >&2; exit 1; }

SRC_FILES=("$SRC/f22-cosmic.xml" "$SRC/Engines/F119-PW-100-cosmic.xml" "$SRC/Engines/direct.xml")
REL_FILES=("f22-cosmic.xml" "Engines/F119-PW-100-cosmic.xml" "Engines/direct.xml")
while IFS= read -r -d '' src; do
  rel="${src#"$SRC/fgaddon/"}"
  [[ -n "$rel" ]] || continue
  SRC_FILES+=("$src")
  REL_FILES+=("$rel")
done < <(find "$SRC/fgaddon" -type f -print0 | sort -z)

(( ${#SRC_FILES[@]} >= 3 )) || { echo "FGAddon source tree unexpectedly empty" >&2; exit 1; }

EXISTING=()
CREATED=()
for rel in "${REL_FILES[@]}"; do
  dst="$DST/$rel"
  # Do not allow an existing symlinked parent to redirect writes outside DST.
  parent="$(dirname "$rel")"
  cur="$DST"
  if [[ "$parent" != "." ]]; then
    IFS='/' read -r -a parts <<< "$parent"
    for part in "${parts[@]}"; do
      cur="$cur/$part"
      if [[ -L "$cur" || ( -e "$cur" && ! -d "$cur" ) ]]; then
        echo "refusing symlink or non-directory path component: $cur" >&2
        exit 1
      fi
    done
  fi
  if [[ -L "$dst" ]]; then
    echo "refusing symlink destination: $dst" >&2
    exit 1
  elif [[ -e "$dst" && ! -f "$dst" ]]; then
    echo "refusing non-regular destination: $dst" >&2
    exit 1
  elif [[ -f "$dst" ]]; then
    EXISTING+=("$rel")
  else
    CREATED+=("$rel")
  fi
done

mkdir -p -- "$BACKUP_ROOT"
BACKUP_DIR="$(mktemp -d "$BACKUP_ROOT/backup-$(date +%Y%m%d-%H%M%S)-XXXXXX")"
BACKUP_TGZ="$BACKUP_DIR/originals.tgz"
printf '%s\n' "${EXISTING[@]}" > "$BACKUP_DIR/replaced.list"
printf '%s\n' "${CREATED[@]}" > "$BACKUP_DIR/created.list"
if (( ${#EXISTING[@]} )); then
  tar -czf "$BACKUP_TGZ" -C "$DST" -- "${EXISTING[@]}"
else
  tar -czf "$BACKUP_TGZ" --files-from /dev/null
fi
echo "backup: $BACKUP_DIR"

INSTALL_COMPLETE=0
ROLLBACK_NEEDED=0
rollback() {
  local rc=$?
  trap - EXIT ERR INT TERM
  set +e
  if (( ROLLBACK_NEEDED && ! INSTALL_COMPLETE )); then
    echo "F-22 install failed; restoring original destination files." >&2
    for rel in "${REL_FILES[@]}"; do rm -f -- "$DST/$rel.install.$$"; done
    while IFS= read -r rel; do
      [[ -n "$rel" ]] && rm -f -- "$DST/$rel"
    done < "$BACKUP_DIR/created.list"
    if [[ -s "$BACKUP_DIR/replaced.list" ]]; then
      tar -xzf "$BACKUP_TGZ" -C "$DST"
    fi
    echo "rollback attempted; backup retained at $BACKUP_DIR" >&2
  fi
  exit "$rc"
}
trap rollback EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

ROLLBACK_NEEDED=1
for i in "${!SRC_FILES[@]}"; do
  src="${SRC_FILES[$i]}"
  rel="${REL_FILES[$i]}"
  dst="$DST/$rel"
  mkdir -p -- "$(dirname "$dst")"
  tmp="$dst.install.$$"
  rm -f -- "$tmp"
  cp -p -- "$src" "$tmp"
  mv -f -- "$tmp" "$dst"
done

INSTALL_COMPLETE=1
echo "installed ${#SRC_FILES[@]} F-22 files successfully"
echo "backup retained at $BACKUP_DIR"
