#!/usr/bin/env bash
# The fixed-build script runs from ~/builds, while its patch programs live beside
# aeonwave-fixed-build.sh in the repository. Assert every patcher is resolved
# from SCRIPT_DIR and the destination tree is explicit.
set -Eeuo pipefail
HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
BUILD="$HERE/aeonwave-fixed-build.sh"
for patch in \
  aeonwave-fmadd-fix.py \
  aeonwave-wavlist-fix.py \
  aeonwave-wavlist-fix2.py \
  aeonwave-wavlist-fix3.py \
  aeonwave-meta-fix.py; do
  grep -Fq "python3 \"\$SCRIPT_DIR/$patch\" \"\$HOME/builds/aeonwave-fixed\"" "$BUILD" || {
    echo "FAIL: $patch is not invoked from SCRIPT_DIR with explicit build destination" >&2
    exit 1
  }
done
if grep -Eq 'python3 aeonwave-(fmadd|wavlist|meta)-fix' "$BUILD"; then
  echo "FAIL: found cwd-relative AeonWave patcher invocation" >&2
  exit 1
fi
echo "AeonWave fixed-build patcher paths are independent of the caller's working directory."
