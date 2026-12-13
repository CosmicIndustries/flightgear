#!/bin/bash
# citabria_7eca.sh: MGA's Citabria is a 1997 7ECA (115 hp O-235), not the 150 hp 7GCAA round 1 built.
# Back up, re-read the installed files, then: new YASim file from gen_fleet.py (+ the round 3 trim scaling),
# and only the description lines of the -set.xml (it also carries other threads' sound and walker lines).
set -e
L=/tmp/fgfs-board.lock
LOCK_TOKEN="fleet-models pid=$BASHPID started=$(date +%s)"
LOCK_OWNED=0
cleanup_lock() {
  if [ "$LOCK_OWNED" = 1 ] && [ "$(cat "$L" 2>/dev/null)" = "$LOCK_TOKEN" ]; then
    rm -f "$L"
    LOCK_OWNED=0
  fi
}
trap cleanup_lock EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP
for i in $(seq 1 20); do
  if ( set -o noclobber; printf '%s\n' "$LOCK_TOKEN" > "$L" ) 2>/dev/null; then
    LOCK_OWNED=1
    break
  fi
  sleep 1
done
if [ "$LOCK_OWNED" != 1 ]; then
  echo "ABORT: another fleet test or install owns the board lock" >&2
  exit 1
fi
if pgrep -x fgfs >/dev/null 2>&1; then
  echo "ABORT: FlightGear is running; close it before changing installed aircraft files" >&2
  exit 1
fi
R=~/cosmic-fleet/round3; R2=~/cosmic-fleet/round2; A=~/.fgfs/Aircraft/Cosmic-Citabria
B=$R/backups/citabria-7eca-$(date +%Y%m%d-%H%M%S); mkdir -p $B
cp -a $A/citabria-yasim.xml $A/citabria-set.xml $A/Models/Cosmic-Citabria.xml $B/ && echo "backed up to $B"
cd $R2
rm -rf /tmp/c7old /tmp/c7new && mkdir /tmp/c7old /tmp/c7new
# the installed YASim file must still be ours (generated header) before we replace it
grep -q "Cosmic Industries fleet round" $A/citabria-yasim.xml || { echo "installed yasim is not ours, not replacing"; exit 1; }
grep -q "hp=115" gen_fleet.py || patch -p0 gen_fleet.py < $R/gen_fleet-7eca.patch
python3 gen_fleet.py /tmp/c7new citabria && python3 $R/spec_patch.py /tmp/c7new $R/ag.nas
~/builds/flightgear-2024.1.7/build/src/FDM/YASim/yasim /tmp/c7new/Cosmic-Citabria/citabria-yasim.xml > $R/citabria-7eca-solve.txt 2>&1 || true
grep -q "YASim solution results" $R/citabria-7eca-solve.txt && ! grep -qi "SOLUTION FAILURE" $R/citabria-7eca-solve.txt || { echo "yasim solution failed, not installing"; head -12 $R/citabria-7eca-solve.txt; exit 1; }
cp /tmp/c7new/Cosmic-Citabria/citabria-yasim.xml $A/citabria-yasim.xml
cp /tmp/c7new/Cosmic-Citabria/Models/Cosmic-Citabria.xml $A/Models/Cosmic-Citabria.xml
python3 - $A/citabria-set.xml /tmp/c7new/Cosmic-Citabria/citabria-set.xml <<'PY'
import re, sys
inst, new = sys.argv[1], sys.argv[2]
t, n = open(inst).read(), open(new).read()
for tag in ("description", "long-description"):
    v = re.search(r"<%s>(.*?)</%s>" % (tag, tag), n, re.S).group(1)
    t, k = re.subn(r"<%s>.*?</%s>" % (tag, tag), lambda m: "<%s>%s</%s>" % (tag, v, tag), t, count=1, flags=re.S)
    assert k == 1, tag
t = t.replace("<!-- American Champion 7GCAA", "<!-- American Champion 7ECA")
open(inst, "w").write(t)
print("set.xml description updated")
PY
echo "citabria 7ECA installed $(date +%T)"
