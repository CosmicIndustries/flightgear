#!/bin/bash
# install-supersonic.sh BUILT_DIR: copy the four supersonic jets from the repo's built/ into Aircraft-eval,
# backing them up first to ~/cosmic-fleet/supersonic/backup-DATE.tgz.
set -euo pipefail
SRC=${1:?usage}; DST=$HOME/.fgfs/Aircraft-eval
mkdir -p $HOME/cosmic-fleet/supersonic
B=$HOME/cosmic-fleet/supersonic/backup-$(date +%Y%m%d-%H%M%S).tgz
tar -czf "$B" -C "$DST" Cosmic-F47 Cosmic-FAXX Cosmic-X59 Cosmic-SR72; echo "backup: $B"
for J in F47 FAXX X59 SR72; do cp -r "$SRC/Cosmic-$J/." "$DST/Cosmic-$J/"; done
echo installed
