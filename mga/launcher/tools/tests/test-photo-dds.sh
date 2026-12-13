#!/usr/bin/env bash
# Exercises photo DDS staging and install/undo against a fake converter.
set -Eeuo pipefail
REPO="$(cd -- "$(dirname -- "$0")/../../.." && pwd)"
SCRIPT="$REPO/launcher/tools/fgfs-mga-photo-dds"
T="$(mktemp -d)"
trap 'rm -rf -- "$T"' EXIT
ORTHO="$T/Orthophotos"
BIN="$T/bin"
mkdir -p "$ORTHO/tiles" "$BIN"

cat > "$BIN/convert" <<'EOF'
#!/usr/bin/env bash
set -Eeuo pipefail
[[ "${FAIL_CONVERT:-0}" != 1 ]] || exit 9
out="${@: -1}"
out="${out#DDS:}"
mkdir -p "$(dirname "$out")"
cp -- "$1" "$out"
EOF
cat > "$BIN/pgrep" <<'EOF'
#!/usr/bin/env bash
exit 1
EOF
chmod +x "$BIN/"*

printf 'png-one\n' > "$ORTHO/tiles/one.png"
printf 'png-two\n' > "$ORTHO/tiles/two tile.png"

# A failed conversion must not mark staging complete.
if PATH="$BIN:$PATH" ORTHO_DIR="$ORTHO" FAIL_CONVERT=1 bash "$SCRIPT" make >/dev/null 2>&1; then
  echo "FAIL: conversion failure unexpectedly succeeded" >&2
  exit 1
fi
[[ ! -e "${ORTHO}-dds-staging/.done" ]] || { echo "FAIL: .done marker survived failed conversion" >&2; exit 1; }

# A successful run completes both files, including a filename with spaces.
PATH="$BIN:$PATH" ORTHO_DIR="$ORTHO" bash "$SCRIPT" make >/dev/null
STAGE="${ORTHO}-dds-staging"
[[ -s "$STAGE/tiles/one.dds" && -s "$STAGE/tiles/two tile.dds" ]] || {
  echo "FAIL: staged DDS files missing" >&2
  exit 1
}
[[ -f "$STAGE/.done" ]] || { echo "FAIL: success marker missing after complete stage" >&2; exit 1; }

# Re-running make must refresh a staged DDS when its source PNG changes.
sleep 1
printf 'png-two-updated\n' > "$ORTHO/tiles/two tile.png"
PATH="$BIN:$PATH" ORTHO_DIR="$ORTHO" bash "$SCRIPT" make >/dev/null
[[ "$(cat "$STAGE/tiles/two tile.dds")" == "png-two-updated" ]] || {
  echo "FAIL: changed source PNG left stale staged DDS output" >&2
  exit 1
}

# A conflicting existing DDS blocks the entire installation before any copy.
printf 'user-owned DDS\n' > "$ORTHO/tiles/one.dds"
if PATH="$BIN:$PATH" ORTHO_DIR="$ORTHO" bash "$SCRIPT" on >/dev/null 2>&1; then
  echo "FAIL: conflicting pre-existing DDS was accepted" >&2
  exit 1
fi
[[ "$(cat "$ORTHO/tiles/one.dds")" == "user-owned DDS" ]] || { echo "FAIL: user DDS changed" >&2; exit 1; }
[[ ! -e "$ORTHO/tiles/two tile.dds" ]] || { echo "FAIL: preflight copied a DDS before finding a conflict" >&2; exit 1; }

# Install after removing the conflict. Undo removes unchanged staged output but
# leaves a DDS that a user changed after installation.
rm -- "$ORTHO/tiles/one.dds"
PATH="$BIN:$PATH" ORTHO_DIR="$ORTHO" bash "$SCRIPT" on >/dev/null
printf 'new user content\n' > "$ORTHO/tiles/one.dds"
PATH="$BIN:$PATH" ORTHO_DIR="$ORTHO" bash "$SCRIPT" off >/dev/null
[[ -f "$ORTHO/tiles/one.dds" && "$(cat "$ORTHO/tiles/one.dds")" == "new user content" ]] || {
  echo "FAIL: changed DDS was removed" >&2
  exit 1
}
[[ ! -e "$ORTHO/tiles/two tile.dds" ]] || { echo "FAIL: unchanged staged DDS was not removed" >&2; exit 1; }
echo "Photo DDS staging/install/undo tests passed."
