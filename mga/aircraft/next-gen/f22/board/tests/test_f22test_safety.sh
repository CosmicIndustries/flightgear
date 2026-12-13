#!/usr/bin/env bash
# Static safety guard for the board-only F-22 test harness.
set -Eeuo pipefail
REPO="$(cd -- "$(dirname -- "$0")/../../../../.." && pwd)"
SCRIPT="$REPO/aircraft/next-gen/f22/board/f22test.sh"
bash -n "$SCRIPT"
grep -Fq 'setsid --wait bash -c' "$SCRIPT"
grep -Fq 'TEST_PGID="$(cat "$PGID_FILE")"' "$SCRIPT"
grep -Fq 'trap cleanup EXIT' "$SCRIPT"
grep -Fq 'NAS_MODIFIED=1' "$SCRIPT"
grep -Fq 'export FGFS_MGA_CONF="$CONF"' "$SCRIPT"
grep -Fq 'cp -p -- "$NAS_BACKUP" "$restore_tmp"' "$SCRIPT"
if grep -Eq 'pkill|killall' "$SCRIPT"; then
  echo "FAIL: board test can kill unrelated simulator processes" >&2
  exit 1
fi
echo "F-22 board test cleanup contract passed."
