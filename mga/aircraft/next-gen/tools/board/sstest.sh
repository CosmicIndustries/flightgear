#!/bin/bash
# sstest.sh boom|glow|takeoff: one 2-minute supersonic check through fgfs-mga (temporary FG_HOME, board lock, sound off).
#   boom: F/A-XX at Mach 1.25 and 3,000 ft in full burner. Chase shot of the plume and diamonds, then the fly-by
#         view: logs when the outside listener is ahead of the Mach cone (engine sound cut) and each boom.
#   takeoff: F-47 from the runway in full burner; pulls at 145 kt to about 10 deg and logs liftoff speed.
#   glow: SR-72 at Mach 5.8 and 80,000 ft. Logs edge temperature and glow colour; shots outside and in.
MODE=${1:-boom}
case "$MODE" in boom) JET=faxx; A=Cosmic-FAXX; ARGS="--altitude=3000 --mach=1.25 --heading=270";;
                glow) JET=sr72; A=Cosmic-SR72; ARGS="--altitude=80000 --mach=5.8 --heading=270";;
                pit-faxx) JET=faxx; A=Cosmic-FAXX; ARGS="--carrier=Nimitz --carrier-position=FLOLS --offset-distance=6 --altitude=2000 --vc=280";;
                pit-x59) JET=x59; A=Cosmic-X59; ARGS="--altitude=30000 --mach=0.9 --heading=270";;
                takeoff) JET=f47; A=Cosmic-F47; ARGS="";; *) exit 2;; esac
OUT=$HOME/cosmic-fleet/supersonic/test-$MODE
mkdir -p "$OUT"; rm -f "$OUT"/*.png "$OUT"/*.log
NAS=$HOME/.fgfs/Aircraft-eval/$A/Nasal/supersonic.nas
export DISPLAY=:0
exec 9>/tmp/fgfs-board.lock; flock -w 20 9 || { echo LOCK_HELD > $OUT/status; exit 1; }
echo RUNNING > $OUT/status
cp "$NAS" /tmp/sstest-nas.bak
cat >> "$NAS" <<NASEOF
# --- temporary test block, removed after the run
var MODE = "$MODE";
NASEOF
cat >> "$NAS" <<'NASEOF'
setlistener("/sim/signals/fdm-initialized", func(n) {
  if (!n.getBoolValue()) return;
  var t0 = getprop("/sim/time/elapsed-sec");
  var done = {};
  var at = func(t, k, f) { if (t >= k and !done[k ~ ""]) { done[k ~ ""] = 1; f(); } };
  var seq = maketimer(0.5, func {
    var t = getprop("/sim/time/elapsed-sec") - t0;
    if (substr(MODE, 0, 3) != "pit") for (var i = 0; i < 3; i += 1) setprop("/controls/engines/engine[" ~ i ~ "]/throttle", 1.0);
    var cam = func(v, h, p) { setprop("/sim/current-view/view-number", v); setprop("/sim/current-view/heading-offset-deg", h); setprop("/sim/current-view/pitch-offset-deg", p); };
    var snap = func(w) { fgcommand("screen-capture"); print("SSSHOT " ~ w); };
    at(t, 1, func { setprop("/sim/hud/visibility[1]", 0); setprop("/controls/gear/gear-down", 0); });
    if (MODE == "takeoff") {
      at(t, 1, func { setprop("/controls/gear/gear-down", 1); setprop("/controls/gear/brake-parking", 0); cam(2, 0, 0); });
      var kt = getprop("/velocities/airspeed-kt") or 0; var pa = getprop("/orientation/pitch-deg") or 0;
      var mains = (getprop("/gear/gear[1]/wow") or 0) or (getprop("/gear/gear[2]/wow") or 0);
      setprop("/controls/flight/elevator", (kt >= 145 and mains and pa < 10) ? -0.6 : ((kt >= 145 and pa < 10) ? -0.15 : 0));
      if (!mains and kt > 100 and !done["lift"]) { done["lift"] = 1; printf("SSLIFTOFF kt=%.0f pitch=%.1f t=%.1f", kt, pa, t); snap("liftoff"); }
      at(t, 6, func snap("rolling, 6 s"));
      at(t, 40, func snap("at rotation speed"));
      printf("SSTO t=%.1f kt=%.0f pitch=%.1f mains=%d elev=%.2f elpos=%.2f thr=%.2f/%.2f fn=%.0f/%.0f brk=%.1f/%.1f/%.1f park=%d comp=%.2f/%.2f/%.2f wow=%d%d%d hdg=%.0f agl=%.1f",
        t, kt, pa, mains, getprop("/controls/flight/elevator") or 0, getprop("/fdm/jsbsim/fcs/elevator-pos-norm") or 0,
        getprop("/controls/engines/engine[0]/throttle") or 0, getprop("/controls/engines/engine[1]/throttle") or 0,
        getprop("/engines/engine[0]/thrust_lb") or 0, getprop("/engines/engine[1]/thrust_lb") or 0,
        getprop("/controls/gear/brake-left") or 0, getprop("/controls/gear/brake-right") or 0, getprop("/fdm/jsbsim/fcs/left-brake-cmd-norm") or 0,
        getprop("/controls/gear/brake-parking") or 0,
        getprop("/gear/gear[0]/compression-norm") or 0, getprop("/gear/gear[1]/compression-norm") or 0, getprop("/gear/gear[2]/compression-norm") or 0,
        getprop("/gear/gear[0]/wow") or 0, getprop("/gear/gear[1]/wow") or 0, getprop("/gear/gear[2]/wow") or 0,
        getprop("/orientation/heading-deg") or 0, getprop("/position/altitude-agl-ft") or 0);
    } elsif (substr(MODE, 0, 3) == "pit") {
      at(t, 3, func cam(0, 0, -12));
      at(t, 10, func snap("cockpit"));
      at(t, 11, func cam(0, 0, -25));
      at(t, 15, func snap("cockpit look down"));
    } elsif (MODE == "boom") {
      at(t, 2, func setprop("/sim/current-view/view-number", 2));
      at(t, 12, func snap("chase full burner"));
      at(t, 13, func cam(1, 150, -8));
      at(t, 17, func snap("front quarter, inlets"));
      at(t, 18, func setprop("/sim/current-view/view-number", 6));
      at(t, 30, func snap("fly-by"));
    } else {
      at(t, 2, func cam(1, 130, -10));
      at(t, 10, func snap("front quarter"));
      at(t, 11, func cam(1, 90, -20));
      at(t, 16, func snap("side from above"));
      at(t, 17, func cam(1, 0, -35));
      at(t, 22, func snap("head-on from above"));
    }
    printf("SS t=%.1f mach=%.2f alt=%.0f view=%s int=%d b0=%.2f b1=%.2f silent=%d boom=%d booms=%d vol=%.2f edgeK=%.0f glow=%.2f/%.2f/%.2f",
      t, getprop("/velocities/mach") or 0, getprop("/position/altitude-ft") or 0, getprop("/sim/current-view/name") or "",
      getprop("/sim/current-view/internal") or 0, getprop("/fdm/jsbsim/fcs/burner-pos-0") or 0, getprop("/fdm/jsbsim/fcs/burner-pos-1") or 0,
      getprop("/sim/cosmic/sonic/silent") or 0, getprop("/sim/cosmic/sonic/boom") or 0, getprop("/sim/cosmic/sonic/booms") or 0,
      getprop("/sim/cosmic/sonic/boom-vol") or 0, getprop("/sim/cosmic/heat/edge-K") or 0,
      getprop("/sim/cosmic/heat/glow-r") or 0, getprop("/sim/cosmic/heat/glow-g") or 0, getprop("/sim/cosmic/heat/glow-b") or 0);
  });
  seq.start();
}, 0, 0);
NASEOF
H=/tmp/fgcheck-home; rm -rf $H; mkdir -p $H
t0=$SECONDS
FGFS_MGA_CONF=/tmp/fgfs-mga-cockpit.conf timeout 125 fgfs-mga $JET fast --airport KEZM --no-addons --no-photoscenery \
  --no-terrasync --input off --no-ffb --no-memprotect --no-tune --window 1280x720 --disable-sound \
  -- --in-air $ARGS --prop:/sim/paths/screenshot-dir=$OUT > $OUT/run.log 2>&1 &
while [ $((SECONDS - t0)) -lt 118 ]; do sleep 1; done
pkill -x fgfs; sleep 3; pkill -9 -x fgfs; sleep 2
cp /tmp/sstest-nas.bak "$NAS"
rm -rf /tmp/fgcheck-home
echo "$MODE done after $((SECONDS - t0)) s" >> $OUT/status; echo DONE >> $OUT/status
