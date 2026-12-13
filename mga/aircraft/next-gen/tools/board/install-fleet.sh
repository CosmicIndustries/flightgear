#!/bin/bash
# install-fleet.sh BUILT_DIR: copy every Cosmic next-gen jet from the repo's built/ into Aircraft-eval,
# backing up the installed ones first to ~/cosmic-fleet/fleet/backup-DATE.tgz.
set -euo pipefail
SRC=${1:?usage: install-fleet.sh path/to/aircraft/next-gen/built}; DST=$HOME/.fgfs/Aircraft-eval
mkdir -p $HOME/cosmic-fleet/fleet
B=$HOME/cosmic-fleet/fleet/backup-$(date +%Y%m%d-%H%M%S).tgz
cd "$DST"; tar -czf "$B" $(ls -d Cosmic-* 2>/dev/null); cd - >/dev/null; echo "backup: $B"
for D in "$SRC"/Cosmic-*; do J=$(basename "$D"); mkdir -p "$DST/$J"; cp -r "$D/." "$DST/$J/"; done
echo installed $(ls -d "$SRC"/Cosmic-* | wc -l) jets
