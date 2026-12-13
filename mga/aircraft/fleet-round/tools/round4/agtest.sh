#!/bin/bash
# agtest.sh [at502b|at802]: one 2-minute in-air spray check through fgfs-mga (temporary FG_HOME, board lock).
# A temporary test block (removed after) holds wings level at about 150 ft over KEZM, loads the hopper,
# opens the boom, drifts 10 degrees off the A-B line, then pulls the dump for 3 s. It logs the spray system
# once a second and has FlightGear save its own window at set moments (cockpit, chase view, dump).
P=${1:-at502b}
case "$P" in at502b) A=Cosmic-AT502B; HOP=4170;; at802) A=Cosmic-AT802; HOP=6670;; *) echo "unknown $P"; exit 2;; esac
OUT=$HOME/cosmic-fleet/round4/test-$P
mkdir -p "$OUT"; rm -f "$OUT"/*.png "$OUT"/*.log
NAS=$HOME/.fgfs/Aircraft/$A/Nasal/ag.nas
L=/tmp/fgfs-board.lock
LOCK_TOKEN="fleet-models pid=$BASHPID started=$(date +%s)"
LOCK_OWNED=0; FG_PID=; BACKUP_OK=0; BACKUP=; H=; CONF=
cleanup() {
  if [ -n "$FG_PID" ]; then
    kill -TERM -- "-$FG_PID" 2>/dev/null || true
    sleep 3
    kill -KILL -- "-$FG_PID" 2>/dev/null || true
    wait "$FG_PID" 2>/dev/null || true
  fi
  if [ "$BACKUP_OK" = 1 ] && [ -f "$BACKUP" ]; then cp "$BACKUP" "$NAS"; fi
  [ -n "$H" ] && rm -rf "$H"
  [ -n "$CONF" ] && rm -f "$CONF"
  [ -n "$BACKUP" ] && rm -f "$BACKUP"
  if [ "$LOCK_OWNED" = 1 ] && [ "$(cat "$L" 2>/dev/null)" = "$LOCK_TOKEN" ]; then rm -f "$L"; fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP
for i in $(seq 1 20); do
  if ( set -o noclobber; printf '%s\n' "$LOCK_TOKEN" > "$L" ) 2>/dev/null; then LOCK_OWNED=1; break; fi
  sleep 1
done
if [ "$LOCK_OWNED" != 1 ]; then echo LOCK_HELD > "$OUT/status"; exit 1; fi
if pgrep -x fgfs >/dev/null; then echo "BUSY: another fgfs is running" > "$OUT/status"; exit 1; fi
echo RUNNING > "$OUT/status"
if [ ! -f "$NAS" ]; then echo "missing installed Nasal file: $NAS"; exit 1; fi
BACKUP=$(mktemp /tmp/agtest-nas.XXXXXX)
H=$(mktemp -d /tmp/fgcheck-home.XXXXXX)
CONF=$(mktemp /tmp/fgfs-mga-ag.XXXXXX)
cp "$NAS" "$BACKUP" || exit 1
BACKUP_OK=1
export DISPLAY=:0
cat >> "$NAS" <<'NASEOF'
# --- temporary spray test block, removed after the run
setlistener("/sim/signals/fdm-initialized", func(n) {
  if (!n.getBoolValue()) return;
  var t0 = getprop("/sim/time/elapsed-sec");
  var alt0 = getprop("/position/altitude-ft");
  var ei = 0;
  var shot = {};
  setprop("/controls/engines/engine[0]/mixture", 1);
  setprop("/controls/engines/engine[0]/condition", 1);
  setprop("/controls/engines/engine[0]/throttle", 0.85);
  var fly = maketimer(0.05, func {
    var t = getprop("/sim/time/elapsed-sec") - t0;
    var hdg_tgt = t < 45 ? 270 : 280;
    var he = math.mod(hdg_tgt - getprop("/orientation/heading-deg") + 540, 360) - 180;
    var rt = he * 1.0; rt = rt > 15 ? 15 : (rt < -15 ? -15 : rt);
    var ail = 0.04 * (rt - getprop("/orientation/roll-deg")) - 0.012 * (getprop("/orientation/roll-rate-degps") or 0);
    setprop("/controls/flight/aileron", ail > 0.6 ? 0.6 : (ail < -0.6 ? -0.6 : ail));
    var pt = 2 + 0.04 * (alt0 - getprop("/position/altitude-ft")); pt = pt > 8 ? 8 : (pt < -4 ? -4 : pt);
    var pe = pt - getprop("/orientation/pitch-deg");
    ei = ei - 0.004 * pe * 0.05; ei = ei > 0.4 ? 0.4 : (ei < -0.4 ? -0.4 : ei);
    var el = -0.06 * pe + 0.02 * (getprop("/orientation/pitch-rate-degps") or 0) + ei;
    setprop("/controls/flight/elevator", el > 0.7 ? 0.7 : (el < -0.7 ? -0.7 : el));
  });
  fly.simulatedTime = 1; fly.start();
  var seq = maketimer(1, func {
    var t = getprop("/sim/time/elapsed-sec") - t0;
    if (t >= 4 and !shot["load"]) { shot["load"] = 1; setprop("/sim/weight[1]/weight-lb", getprop("/sim/weight[1]/max-lb")); }
    if (t >= 8 and !shot["spray"]) { shot["spray"] = 1; setprop("/controls/ag/spray", 1); }
    if (t >= 28 and !shot["c1"]) { shot["c1"] = 1; fgcommand("screen-capture"); print("AGSHOT cockpit"); }
    if (t >= 32 and !shot["v1"]) { shot["v1"] = 1; setprop("/sim/current-view/view-number", 1); }
    if (t >= 40 and !shot["c2"]) { shot["c2"] = 1; fgcommand("screen-capture"); print("AGSHOT chase spraying"); }
    if (t >= 60 and !shot["c3"]) { shot["c3"] = 1; fgcommand("screen-capture"); print("AGSHOT chase off line"); }
    if (t >= 64 and !shot["v0"]) { shot["v0"] = 1; setprop("/sim/current-view/view-number", 0); }
    if (t >= 67 and !shot["c4"]) { shot["c4"] = 1; fgcommand("screen-capture"); print("AGSHOT cockpit off line"); }
    if (t >= 69 and !shot["v2"]) { shot["v2"] = 1; setprop("/sim/current-view/view-number", 1); setprop("/controls/ag/spray", 0); }
    if (t >= 71 and !shot["d"]) { shot["d"] = 1; setprop("/controls/ag/dump", 1); }
    if (t >= 72.5 and !shot["c5"]) { shot["c5"] = 1; fgcommand("screen-capture"); print("AGSHOT dump"); }
    if (t >= 74 and !shot["d0"]) { shot["d0"] = 1; setprop("/controls/ag/dump", 0); }
    var I = "/instrumentation/ag/";
    printf("AG t=%.1f ias=%.0f gs=%.0f agl=%.0f roll=%.1f hdg=%.0f rpm=%.0f spray=%d dump=%d open=%d psi=%.1f gpm=%.1f gpa=%.2f set=%.1f gal=%.1f lb=%.0f sw=%d xte=%.1f led=%d ab=%d ac=%.2f | %s | %s | %s | %s",
      t, getprop("/velocities/airspeed-kt") or 0, getprop("/velocities/groundspeed-kt") or 0,
      getprop("/position/altitude-agl-ft") or 0, getprop("/orientation/roll-deg") or 0, getprop("/orientation/heading-deg") or 0,
      getprop("/engines/engine[0]/rpm") or 0, getprop("/controls/ag/spray") or 0, getprop("/controls/ag/dump") or 0,
      getprop(I ~ "boom-open") or 0, getprop(I ~ "psi") or 0, getprop(I ~ "gpm") or 0, getprop(I ~ "gpa") or 0,
      getprop("/controls/ag/rate-gpa") or 0, getprop(I ~ "gal") or 0, getprop("/sim/weight[1]/weight-lb") or 0,
      getprop(I ~ "swath") or 0, getprop(I ~ "xte-ft") or 0, getprop(I ~ "led") or 0, getprop(I ~ "ab-set") or 0,
      getprop(I ~ "acres") or 0, getprop(I ~ "line[0]") or "", getprop(I ~ "line[1]") or "", getprop(I ~ "line[2]") or "", getprop(I ~ "line[3]") or "");
  });
  seq.simulatedTime = 1; seq.start();
}, 0, 0);
NASEOF
printf 'source $HOME/.config/fgfs-mga/config\nFG_HOME_DIR=%s\n' "$H" > "$CONF"
t0=$SECONDS
FGFS_MGA_CONF="$CONF" setsid timeout 125 fgfs-mga $P fast --airport KEZM --no-addons --no-photoscenery \
  --no-terrasync --input off --no-ffb --no-memprotect --no-tune --window 1280x720 --disable-sound \
  -- --in-air --altitude=480 --vc=100 --heading=270 --prop:/sim/rendering/particles=true \
  "--prop:/sim/paths/screenshot-dir=$OUT" "--prop:/sim/weight[1]/weight-lb=$HOP" > "$OUT/run.log" 2>&1 &
FG_PID=$!
for t in ${SHOTS:-110}; do
  while [ $((SECONDS - t0)) -lt $t ]; do sleep 1; done
  W=$(xdotool search --name "^FlightGear" 2>/dev/null | tail -1)
  [ -n "$W" ] && { xdotool windowraise "$W" 2>/dev/null; sleep 0.5; import -window "$W" $OUT/window-$t.png 2>/dev/null; }
done
while [ $((SECONDS - t0)) -lt 120 ]; do sleep 1; done
kill -TERM -- "-$FG_PID" 2>/dev/null || true
sleep 3
kill -KILL -- "-$FG_PID" 2>/dev/null || true
wait "$FG_PID" 2>/dev/null || true
FG_PID=
echo "$P test done after $((SECONDS - t0)) s" >> $OUT/status
echo DONE >> $OUT/status
