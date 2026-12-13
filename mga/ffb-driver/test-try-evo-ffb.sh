#!/usr/bin/env bash
# Static cleanup-contract regression; does not load kernel modules or require root.
set -Eeuo pipefail
HERE="$(cd -- "$(dirname -- "$0")" && pwd)"
SCRIPT="$HERE/try-evo-ffb.sh"
grep -Fq 'off) unload || exit 1; exit 0 ;;' "$SCRIPT" || { echo "FAIL: off reports success after failed unload" >&2; exit 1; }
grep -Fq 'rmmod hid_universal_pidff || {' "$SCRIPT" || { echo "FAIL: rmmod failure is not propagated" >&2; exit 1; }
grep -Fq 'rebind_generic' "$SCRIPT" || { echo "FAIL: stock HID rebind path is missing" >&2; exit 1; }
grep -Fq '"$id" > "$GENERIC_DRIVER/bind"' "$SCRIPT" || { echo "FAIL: generic HID bind is missing" >&2; exit 1; }
grep -Fq '"$id" > "$TEST_DRIVER/bind"' "$SCRIPT" || { echo "FAIL: custom PIDFF bind is missing" >&2; exit 1; }
grep -Fq 'unload || { echo "could not unload the previous test driver' "$SCRIPT" || { echo "FAIL: variant switch ignores unload failure" >&2; exit 1; }
echo "Temporary FFB driver cleanup contract tests passed."
