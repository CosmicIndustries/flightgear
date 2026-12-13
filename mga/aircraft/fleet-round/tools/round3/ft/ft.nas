# ft.nas: in-sim flight-test autopilot for the Cosmic fleet POH tests (round 3, 2026-12-05).
# Loaded with --prop:/nasal/cosmic_ft/file=.../ft.nas. Runs every frame, so steering and pitch loops see the
# FDM at frame rate (the telnet link answers once a frame, far too slow for a takeoff roll). ft_probe.py sets
# /cosmic/ft/mode and targets and reads the results back. Modes:
#   off      hands off
#   takeoff  rudder holds /cosmic/ft/hdg, elevator neutral below vr, then holds rotate-pitch; records the
#            ground roll (great-circle distance from the brake release point) and liftoff speed
#   speed    pitch for /cosmic/ft/kias (limits pitch-lo/pitch-hi), wings to hold hdg
#   alt      pitch for /cosmic/ft/alt-ft, wings to hold hdg
#   stall    idle; holds the entry altitude nose-up until it can't; records the lowest IAS before 100 ft lost or 800 fpm
#            sink, and the IAS when /sim/alarms/stall-warning came on
# Power: /cosmic/ft/power-mode none|rpm|mp|thr with power-target (and rpm-target for mp).
var F = "/cosmic/ft/";
var n = props.globals.getNode("/cosmic/ft", 1);
var g = func(p, d = 0) {
    var v = getprop(p);
    if (v == nil) return d;
    if (num(v) != nil) return num(v);
    return v == "true" ? 1 : 0;
};
# NaN-safe: a NaN from the FDM must not be fed back into the controls
var clamp = func(x, a, b) { if (x != x) return 0.5 * (a + b); if (x < a) return a; if (x > b) return b; return x; };
var wrap = func(a) { return math.mod(a + 540, 360) - 180; };
# looked up on first use: the FDM's properties may not exist yet when this file loads
var asi = "/velocities/airspeed-kt";
var eng = [0];
var probed = 0;
var probe = func {
    if (getprop("/instrumentation/airspeed-indicator/indicated-speed-kt") != nil)
        asi = "/instrumentation/airspeed-indicator/indicated-speed-kt";
    eng = getprop("/engines/engine[1]/running") != nil ? [0, 1] : [0];
    probed = 1;
    setprop(F ~ "engines", size(eng));
    setprop(F ~ "asi-prop", asi);
};
var st = { trim: 0, si: 0, ai: 0, pi: 0, thr: 0.8, t0: 0, lat0: 0, lon0: 0, v0: 0, a0: 0, logt: 0, pp: 0.6, rwy: nil };

var setall = func(p, v) { foreach (var e; eng) setprop("/controls/engines/engine[" ~ e ~ "]/" ~ p, v); };

# v14 (2026-12-06): an angle-of-attack guard. The Archer's stall recovery started in "speed" mode with the
# trim still at the stall's full-aft stick, saw the nose 35 deg low and pulled harder: it sat in a steady
# 19 deg alpha, 4,000 fpm mush to the ground. Above alpha-max the stick now goes forward first (unload), as a
# pilot would; the stall entry itself (guard 0) is the only place allowed past it.
var pitch_to = func(dt, cmd, guard = 1) {
    var th = g("/orientation/pitch-deg");
    var q = g("/orientation/pitch-rate-degps");
    var e = cmd - th;
    st.trim = clamp(st.trim - 0.03 * e * dt, -0.9, 0.9);
    var el = clamp(st.trim - 0.07 * e + 0.025 * q, -1, 1);
    var a = g("/orientation/alpha-deg");
    var amax = g(F ~ "alpha-max", 13);
    if (guard and a > amax) {
        st.trim = math.max(st.trim, -0.15);
        el = math.max(el, clamp(0.08 * (a - amax), 0, 0.6));
        setprop(F ~ "alpha-guard", 1);
    } else setprop(F ~ "alpha-guard", 0);
    setprop("/controls/flight/elevator", el);
};
var wings = func(dt) {
    var bank = clamp(1.5 * wrap(g(F ~ "hdg") - g("/orientation/heading-deg")), -15, 15);
    var phi = g("/orientation/roll-deg");
    var p = g("/orientation/roll-rate-degps");
    setprop("/controls/flight/aileron", clamp(0.05 * (bank - phi) - 0.012 * p, -1, 1));
    setprop("/controls/flight/rudder", 0);
};
var hold_speed = func(dt, v) {
    var e = g(asi) - v;                          # fast -> nose up
    st.si = clamp(st.si + 0.04 * e * dt, -10, 10);
    pitch_to(dt, clamp(g(F ~ "pitch-base", 5) + 0.7 * e + st.si, g(F ~ "pitch-lo", -5), g(F ~ "pitch-hi", 15)));
    wings(dt);
};
var hold_alt = func(dt, alt) {
    var e = alt - g("/position/altitude-ft");
    var vs = g("/velocities/vertical-speed-fps") * 60;
    st.ai = clamp(st.ai + 0.0006 * e * dt, -6, 6);
    pitch_to(dt, clamp(1.0 + 0.01 * e - 0.004 * vs + st.ai, -8, 12));
    wings(dt);
};
var power = func(dt) {
    var m = getprop(F ~ "power-mode") or "none";
    if (m == "none") return;
    var tgt = g(F ~ "power-target");
    if (m == "thr") st.thr = tgt;
    elsif (m == "rpm") st.thr += 0.00012 * (tgt - g("/engines/engine/rpm")) * dt;
    elsif (m == "mp") {
        var mp = getprop("/engines/engine/mp-osi"); if (mp == nil) mp = g("/engines/engine/mp-inhg");
        st.thr += 0.02 * (tgt - mp) * dt;
        # hold the rpm with the prop lever in closed loop: the lever-to-rpm mapping differs per governor
        # (the PA28R's 0.57 gives 2400 rpm, the Seneca's gives 1843)
        st.pp = clamp(st.pp + 0.0004 * (g(F ~ "rpm-target", 2400) - g("/engines/engine/rpm")) * dt, 0, 1);
        setall("propeller-pitch", st.pp);
    }
    st.thr = clamp(st.thr, m == "thr" ? 0 : 0.15, 1.0);
    setall("throttle", st.thr);
};
var dist = func {
    var a = geo.Coord.new().set_latlon(st.lat0, st.lon0);
    var b = geo.Coord.new().set_latlon(g("/position/latitude-deg"), g("/position/longitude-deg"));
    return a.distance_to(b) * 3.28084;
};
# which ground contacts touch (gear[0..]), e.g. "1110000": a structure point on the ground shows up here
var wowstr = func {
    var w = "";
    for (var i = 0; i < 8; i += 1) {
        var v = getprop("/gear/gear[" ~ i ~ "]/wow");
        if (v == nil) break;
        w ~= (v ? "1" : "0");
    }
    return w;
};
var last_mode = "";
var step = func {
    var dt = g("/sim/time/delta-sec");
    if (dt <= 0) return;
    if (!probed and getprop("/sim/signals/fdm-initialized")) probe();
    if (!probed) return;
    var mode = getprop(F ~ "mode") or "off";
    if (mode != last_mode) {                     # entry actions
        last_mode = mode;
        st.si = 0; st.ai = 0;
        if (mode == "takeoff") {
            st.t0 = g("/sim/time/elapsed-sec");
            st.lat0 = g("/position/latitude-deg"); st.lon0 = g("/position/longitude-deg");
            setprop(F ~ "liftoff", 0);
            # track the runway centreline, not the heading the plane happened to sit at: the PA28s start a few
            # degrees off the runway line, and holding that heading ran them off the paved surface on long rolls
            st.rwy = nil;
            call(func {
                var h0 = g("/orientation/heading-deg");
                var apt = airportinfo();
                var bd = 30;
                foreach (var id; keys(apt.runways)) {
                    var rw = apt.runways[id];
                    var d = abs(wrap(rw.heading - h0));
                    if (d < bd) { bd = d; st.rwy = rw; }
                }
            }, nil, nil, nil, []);
            if (st.rwy != nil) {
                setprop(F ~ "rwy-id", st.rwy.id);
                setprop(F ~ "rwy-hdg", st.rwy.heading);
            }
        }
        if (mode == "stall") {
            st.t0 = g("/sim/time/elapsed-sec");
            st.v0 = g(asi);
            st.a0 = g("/position/altitude-ft");
            setprop(F ~ "stall-min", 999); setprop(F ~ "stall-warn", -1); setprop(F ~ "stall-done", 0);
            setprop(F ~ "power-mode", "none"); setall("throttle", 0);
        }
        if (mode == "takeoff" or mode == "speed" or mode == "alt") st.trim = g("/controls/flight/elevator");
    }
    if (mode == "takeoff") {
        if (st.rwy != nil) {
            var thr = geo.Coord.new().set_latlon(st.rwy.lat, st.rwy.lon);
            var pos = geo.Coord.new().set_latlon(g("/position/latitude-deg"), g("/position/longitude-deg"));
            var xtk = thr.distance_to(pos) * math.sin((thr.course_to(pos) - st.rwy.heading) * D2R) * 3.28084;
            setprop(F ~ "xtk-ft", xtk);                       # + = right of the centreline
            setprop(F ~ "hdg", st.rwy.heading - clamp(0.15 * xtk, -6, 6));
        }
        var e = wrap(g(F ~ "hdg") - g("/orientation/heading-deg"));
        var r = g("/orientation/yaw-rate-degps");
        var kr = g(F ~ "to-rudder-gain", 0.10);
        setprop("/controls/flight/rudder", clamp(kr * e - kr * r, -1, 1));
        var v = g(asi);
        setprop(F ~ "roll-ft", dist());
        setprop(F ~ "roll-s", g("/sim/time/elapsed-sec") - st.t0);
        if (v < g(F ~ "vr") and v > g(F ~ "tail-up-kias", 999)) {
            # taildragger: raise the tail and roll on the mains, as the book has it, so the rudder can steer
            pitch_to(dt, g(F ~ "tail-up-pitch", 2));
            # progressively, not a shove: limit forward stick so the nose can't dig in
            setprop("/controls/flight/elevator", clamp(g("/controls/flight/elevator"), -0.5, g(F ~ "tail-up-max-elev", 0.35)));
            st.trim = clamp(st.trim, -0.5, g(F ~ "tail-up-max-elev", 0.35));
            setprop("/controls/flight/aileron", clamp(-0.03 * g("/orientation/roll-deg"), -1, 1));
        } elsif (v < g(F ~ "vr")) {
            setprop("/controls/flight/elevator", 0);
            setprop("/controls/flight/aileron", clamp(-0.03 * g("/orientation/roll-deg"), -1, 1));
        } else {
            pitch_to(dt, g(F ~ "rotate-pitch", 8));
            setprop("/controls/flight/aileron", clamp(-0.04 * g("/orientation/roll-deg"), -1, 1));
        }
        var wow = 0;
        for (var i = 0; i < 3; i += 1) wow += g("/gear/gear[" ~ i ~ "]/wow");
        if (!g(F ~ "liftoff") and wow == 0 and g("/position/altitude-agl-ft") > 3) {
            setprop(F ~ "liftoff", 1);
            setprop(F ~ "liftoff-ft", dist());
            setprop(F ~ "liftoff-s", g("/sim/time/elapsed-sec") - st.t0);
            setprop(F ~ "liftoff-kias", v);
        }
    } elsif (mode == "speed") {
        hold_speed(dt, g(F ~ "kias"));
    } elsif (mode == "alt") {
        hold_alt(dt, g(F ~ "alt-ft"));
    } elsif (mode == "stall") {
        var v = g(asi);
        if (!g(F ~ "stall-done")) {
            if (v < g(F ~ "stall-min")) setprop(F ~ "stall-min", v);
            if (g(F ~ "stall-warn") < 0 and g("/sim/alarms/stall-warning")) setprop(F ~ "stall-warn", v);
            # power off, hold the entry altitude with ever more nose-up until the wing can't: the speed bleeds
            # off on its own and the 100 ft loss marks the break (round 3: chasing a falling target speed
            # gave up height long before the stall)
            var ea = st.a0 - g("/position/altitude-ft");
            var vs = g("/velocities/vertical-speed-fps") * 60;
            st.si = clamp(st.si + 0.004 * ea * dt, -5, 25);
            pitch_to(dt, clamp(2 + 0.05 * ea - 0.01 * vs + st.si, -5, 30), 0);
            wings(dt);
            if (st.a0 - g("/position/altitude-ft") > 100 or g("/velocities/vertical-speed-fps") * 60 < -800) {
                setprop(F ~ "stall-done", 1);
                setprop(F ~ "stall-alt-lost", st.a0 - g("/position/altitude-ft"));
            }
        } else {
            pitch_to(dt, -3);
            wings(dt);
        }
    }
    if (mode != "stall") power(dt);
    var now = g("/sim/time/elapsed-sec");
    if (now - st.logt >= 1.0) {
        st.logt = now;
        printf("FTLOG t=%.1f mode=%s guard=%d ias=%.1f alpha=%.1f pitch=%.1f roll=%.1f vs=%.0f elev=%.2f ail=%.2f rud=%.2f thr=%.2f rpm=%.0f wow=%s fx_gear=%.0f fx_aero=%.0f fx_prop=%.0f xtk=%.0f",
            now, mode, g(F ~ "alpha-guard"), g(asi), g("/orientation/alpha-deg"), g("/orientation/pitch-deg"), g("/orientation/roll-deg"),
            g("/velocities/vertical-speed-fps") * 60, g("/controls/flight/elevator"), g("/controls/flight/aileron"),
            g("/controls/flight/rudder"), g("/controls/engines/engine/throttle"), g("/engines/engine/rpm"), wowstr(),
            g("/fdm/jsbsim/forces/fbx-gear-lbs"), g("/fdm/jsbsim/forces/fbx-aero-lbs"), g("/fdm/jsbsim/forces/fbx-prop-lbs"), g(F ~ "xtk-ft"));
    }
    setprop(F ~ "alive", now);
};
var t = maketimer(0, step);
t.simulatedTime = 1;
t.start();

# On-screen banner for test runs on the board's monitor, so a paused or scripted sim isn't mistaken for a bug.
# A script sets /cosmic/test/banner; empty clears it.
var banner_set = func(n) {
    var m = n.getValue() or "";
    if (m != "") gui.popupTip(m, 600);
    else gui.popdown();
};
setlistener("/cosmic/test/banner", banner_set, 0, 0);
setprop(F ~ "loaded", 1);
print("Cosmic flight-test autopilot loaded");
