#!/bin/bash
# stage_commit.sh: copy round 3's tested files into the temporary worktree /tmp/fgmga-r3 (detached at origin/main).
# Only fleet-round paths and the launcher's fleet map lines. Set files are taken from the deployed copies with the
# local walker include removed (the repo copies never had it). No sound files.
set -e
W=/tmp/fgmga-r3; F=$W/aircraft/fleet-round; B=$F/built; A=~/.fgfs/Aircraft; R=~/cosmic-fleet/round3
cd $W && git fetch -q origin && git checkout -q --detach origin/main
for d in Cosmic-AT502B:at502b Cosmic-AT802:at802 Cosmic-Decathlon:decathlon Cosmic-Citabria:citabria; do
  dir=${d%%:*}; id=${d##*:}
  cp $A/$dir/Models/$dir.xml $B/$dir/Models/$dir.xml
  cp $A/$dir/$id-yasim.xml $B/$dir/$id-yasim.xml
  sed 's/<PropertyList include="aquila-walker.xml">/<PropertyList>/' $A/$dir/$id-set.xml > $B/$dir/$id-set.xml
  if [ -d $A/$dir/Nasal ]; then mkdir -p $B/$dir/Nasal && cp $A/$dir/Nasal/ag.nas $B/$dir/Nasal/; fi
done
cp $A/PA28/Models/PA28R-201.xml $A/PA28/Models/PA28-181-MGA.xml $A/PA28/Models/PA28-181-MGA-trainer.xml $B/PA28/Models/
cp $A/PA28/PA28R-201-set.xml $A/PA28/PA28-181-MGA-set.xml $A/PA28/PA28-181-MGA-trainer-set.xml $B/PA28/
mkdir -p $B/PA28/Models/Cosmic-G500 $B/SenecaII/Models/Cosmic-G500
cp $A/PA28/Models/Cosmic-G500/* $B/PA28/Models/Cosmic-G500/
cp $A/SenecaII/Models/PA44-180.xml $B/SenecaII/Models/
cp $A/SenecaII/PA44-180-set.xml $A/SenecaII/PA44-180-jsbsim.xml $B/SenecaII/
cp $A/SenecaII/Models/Cosmic-G500/* $B/SenecaII/Models/Cosmic-G500/
cp ~/cosmic-fleet/round2/gen_fleet.py ~/cosmic-fleet/round2/gen_cockpit.py $F/src/
for dir in Cosmic-Decathlon Cosmic-Citabria; do cp $A/$dir/Models/cockpit/* $B/$dir/Models/cockpit/; done
# round 3 tools
T=$F/tools/round3; mkdir -p $T/g500 $T/ft $T/gear $T/tune
cp $R/apply3.sh $R/spec_patch.py $R/set_schemes.py $R/ctl_probe3.py $R/r3_test.sh $R/ag.nas $R/gen_fleet-spec.patch \
   $R/gen_fleet-7eca.patch $R/citabria_7eca.sh $R/stage_commit.sh $R/overlap_check.py $R/ga_layout_fix.py $T/
cp $R/g500/*.py $R/g500/*.sh $R/g500/*.xmlfrag $R/g500/*.nas $T/g500/
cp $R/ft/ft.nas $R/ft/ft_probe4.py $R/ft/ft_test.sh $R/ft/book_table.py $R/ft/GROSS_PLANES $T/ft/
cp $R/tune/seminole_drag.py $T/tune/
cp $R/gear/gear_test.sh $R/gear/gear_probe.py $R/gear/tuck_check.py $T/gear/
# launcher fleet map: archer -> MGA Archer TX, new archer-trainer entry
L=$W/launcher/src/fgfs-mga
python3 - "$L" <<'PY'
import sys
p = sys.argv[1]; t = open(p).read()
t = t.replace('    archer)                  echo "PA28 PA28-161-180" ;;',
              '    archer)                  echo "PA28 PA28-181-MGA"  ;;\n    archer-trainer|archertrainer|trainer) echo "PA28 PA28-181-MGA-trainer" ;;', 1)
t = t.replace('FLEET_NAMES="warrior archer arrow', 'FLEET_NAMES="warrior archer archer-trainer arrow', 1)
t = t.replace('# Aircraft: warrior archer arrow', '# Aircraft: warrior archer archer-trainer arrow', 1)
open(p, "w").write(t)
PY
bash -n $L
cd $W && git status --short | head -80
