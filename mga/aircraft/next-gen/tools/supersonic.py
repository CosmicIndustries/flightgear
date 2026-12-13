"""Supersonic and hypersonic fit-out (Dec 10 2026): afterburner plumes with shock diamonds, the sonic boom
heard from outside, silence ahead of the Mach cone, and the SR-72's heat glow.

What is modelled, and why:
- The pilot never hears a boom. Outside the airplane, nothing is heard until the Mach cone reaches you,
  then the N-wave's two cracks. So in an outside view at Mach > 1 the engine sound is cut while the viewer is
  ahead of the cone, and the boom plays when the cone sweeps over the viewer.
- Boom strength falls with distance (overpressure goes roughly as distance^-3/4). The X-59 is NASA's low-boom
  demonstrator, so it gets a softer, rounded thump at about a quarter of the loudness.
- Afterburner: a plume that grows with the burner and warms from faint blue-violet at light burner to
  orange-yellow in full burner, and shock diamonds about one nozzle
  diameter apart in full burner. Dry thrust shows no flame.
- SR-72 heat: edge temperature taken as 0.8 of the stagnation temperature T0 = T(1 + 0.2 M^2) (radiation
  keeps the skin below T0). Visible glow starts near 800 K (the Draper point), so it shows from about Mach 4.5
  at cruise altitude: dull red at Mach 5, orange-red at Mach 6. The SR-71 at Mach 3.2 (about 600 K) shows none.
The booms are synthesized here; no recordings are used."""
import math, os, random, struct, wave

from aclib import Obj, loft, ring_x, cylinder, PLUME, DIAMOND, HOTEDGE

# nozzle exits (x, y, z, radius), model axes X aft, Y right, Z up; engine index matches spec["engines"]
JETS = {
    "f47": dict(nozzles={0: (20.35, -0.62, -0.05, 0.48), 1: (20.35, 0.62, -0.05, 0.48)}, boom="boom", n_wave_s=0.11),
    "faxx": dict(nozzles={0: (19.60, -0.65, -0.05, 0.50), 1: (19.60, 0.65, -0.05, 0.50)}, boom="boom", n_wave_s=0.11),
    "x59": dict(nozzles={0: (29.20, 0.0, 0.80, 0.38)}, boom="thump", n_wave_s=0.18),
    "sr72": dict(nozzles={0: (32.10, -0.70, 0.10, 0.42), 1: (32.10, 0.70, 0.10, 0.42)}, boom="boom", n_wave_s=0.22, heat=True),
    # F-22 on the FGAddon mesh (model origin = flight-model VRP): 2-D nozzles, exit 0.97 m wide and about
    # 0.4 m tall between the flaps, so the plume starts flat (flat = height/width) and rounds out downstream
    "f22": dict(nozzles={0: (7.32, -0.62, -0.74, 0.46), 1: (7.32, 0.62, -0.74, 0.46)}, boom="boom", n_wave_s=0.12, flat=0.45),
}


def plume_objs(name):
    out = []
    for i, (x, y, z, r) in sorted(JETS[name]["nozzles"].items()):
        D = 2 * r; L = 4.5 * D
        fl = JETS[name].get("flat", 1.0)            # height/width at the exit; round nozzles 1.0
        if fl < 1.0: D = r * (1 + fl); L = 4.5 * D  # spacing from the mean of width and height
        fz = lambda f: fl + (1 - fl) * min(1.0, f / 0.7)   # a flat jet rounds out within about 3 diameters
        pl = Obj("ab_plume_%d" % i)
        rings = [ring_x(x + f * L, y, z, r * k, r * k * fz(f), 12) for f, k in ((0.0, 0.92), (0.35, 0.82), (0.7, 0.62), (1.0, 0.42))]
        loft(pl, rings, PLUME, cap_start=False, cap_end=False)
        dm = Obj("ab_diamonds_%d" % i)
        for k in range(4):
            xc = x + D * (0.8 + 1.15 * k); h = 0.2 * D; rr = r * 0.55 * (1 - 0.15 * k); zf = fz((xc - x) / L)
            loft(dm, [ring_x(xc - h, y, z, 0.02, 0.02, 10), ring_x(xc, y, z, rr, rr * zf, 10), ring_x(xc + h, y, z, 0.02, 0.02, 10)],
                 DIAMOND, cap_start=False, cap_end=False)
        out += [pl, dm]
    return out


def heat_objs():
    """SR-72 nose cap, wing and fin leading edges and inlet lip, drawn just proud of the black skin."""
    nose = Obj("hot_nose")
    st = [(0.0, 0.0, 0.0), (0.8, 0.22, 0.095), (1.6, 0.42, 0.18)]
    loft(nose, [ring_x(x, 0.01 + 0.02 * x, 0.0 + 0.017 * x, max(ry * 1.08, 1e-3), max(rz * 1.08, 1e-3), 16, 2.6)
                for x, ry, rz in st], HOTEDGE, cap_start=False, cap_end=False)
    edges = Obj("hot_edges")
    for s in (-1, 1):
        cylinder(edges, (8.98, 0.0, -0.1), (12.98, s * 2.0, -0.1), 0.05, HOTEDGE, n=6)
        cylinder(edges, (12.98, s * 2.0, -0.1), (27.98, s * 9.0, -0.1), 0.045, HOTEDGE, n=6)
        y0 = s * 2.0; y1 = s * (2.0 + 2.9 * math.tan(math.radians(15)))
        cylinder(edges, (24.98, y0, 0.7), (29.18, y1, 3.6), 0.035, HOTEDGE, n=6)
    cylinder(edges, (9.36, -1.12, -1.19), (9.36, 1.12, -1.19), 0.04, HOTEDGE, n=6)   # inlet cowl lip
    return [nose, edges]


def objs(name):
    if name not in JETS:
        return []
    return plume_objs(name) + (heat_objs() if JETS[name].get("heat") else [])


def model_xml(name):
    if name not in JETS:
        return ""
    out = []
    for i, (x, y, z, r) in sorted(JETS[name]["nozzles"].items()):
        b = "/fdm/jsbsim/fcs/burner-pos-%d" % i
        # only while the engine is making thrust: the SR-72's turbines shut down above Mach 3.4
        lit = "<greater-than> <property>/engines/engine[%d]/thrust_lb</property> <value>500</value> </greater-than>" % i
        out.append("""  <animation>
    <type>select</type>
    <object-name>ab_plume_%d</object-name>
    <condition> <and> <greater-than> <property>%s</property> <value>0.03</value> </greater-than> %s </and> </condition>
  </animation>
  <animation>
    <type>select</type>
    <object-name>ab_diamonds_%d</object-name>
    <condition> <and> <greater-than> <property>%s</property> <value>0.6</value> </greater-than> %s </and> </condition>
  </animation>
  <animation>
    <type>scale</type>
    <object-name>ab_plume_%d</object-name>
    <object-name>ab_diamonds_%d</object-name>
    <property>%s</property>
    <x-factor>0.7</x-factor> <x-offset>0.3</x-offset>
    <y-factor>0.3</y-factor> <y-offset>0.7</y-offset>
    <z-factor>0.3</z-factor> <z-offset>0.7</z-offset>
    <center> <x-m>%.3f</x-m> <y-m>%.3f</y-m> <z-m>%.3f</z-m> </center>
  </animation>
""" % (i, b, lit, i, b, lit, i, i, b, x, y, z))
        out.append("""  <animation>
    <type>material</type>
    <object-name>ab_plume_%d</object-name>
    <emission>
      <red-prop>/sim/cosmic/ab/plume-r[%d]</red-prop>
      <green-prop>/sim/cosmic/ab/plume-g[%d]</green-prop>
      <blue-prop>/sim/cosmic/ab/plume-b[%d]</blue-prop>
    </emission>
  </animation>
  <animation>
    <!-- the AC3D writer gives every material a grey (white) emission; the diamonds need their own colour or
         they glow white, which is how they looked in the F-22 check (Dec 10): white tiles from the side and a
         white column from behind -->
    <type>material</type>
    <object-name>ab_diamonds_%d</object-name>
    <emission> <red>1.0</red> <green>0.52</green> <blue>0.18</blue> </emission>
  </animation>
""" % (i, i, i, i, i))
    if JETS[name].get("heat"):
        out.append("""  <animation>
    <type>material</type>
    <object-name>hot_nose</object-name>
    <object-name>hot_edges</object-name>
    <emission>
      <red-prop>/sim/cosmic/heat/glow-r</red-prop>
      <green-prop>/sim/cosmic/heat/glow-g</green-prop>
      <blue-prop>/sim/cosmic/heat/glow-b</blue-prop>
    </emission>
  </animation>
""")
    return "".join(out)


def nasal(name):
    j = JETS[name]
    return """# %s supersonic effects (Cosmic Industries, Dec 10 2026), generated by supersonic.py. See its notes.
var S = "/sim/cosmic/sonic/";
var BOOM_SCALE = %.2f;
var HEAT = %d;
var NOZ = %s;
var was_ahead = 0; var last_view = -1; var t_boom = -100; var t_view = 0; var ahead_s = 0; var last_vw = nil;
setprop(S ~ "silent", 0); setprop(S ~ "boom", 0); setprop(S ~ "boom-vol", 0); setprop(S ~ "booms", 0);
var glow = [[800, 0, 0, 0], [950, 0.18, 0.02, 0], [1100, 0.45, 0.07, 0.01], [1300, 0.80, 0.20, 0.04], [1500, 1.0, 0.38, 0.10], [1800, 1.0, 0.60, 0.30]];
var interp = func(T, k) {
  if (T <= glow[0][0]) return 0;
  for (var i = 1; i < size(glow); i += 1)
    if (T <= glow[i][0]) return glow[i-1][k] + (glow[i][k] - glow[i-1][k]) * (T - glow[i-1][0]) / (glow[i][0] - glow[i-1][0]);
  return glow[-1][k];
};
var tick = func {
  var m = getprop("/velocities/mach") or 0;
  var internal = getprop("/sim/current-view/internal") or 0;
  var view = getprop("/sim/current-view/view-number") or 0;
  var now = getprop("/sim/time/elapsed-sec") or 0;
  var ahead = 0; var dist = 0;
  if (m > 1.0 and !internal) {
    var ac = geo.aircraft_position();
    var vw = geo.viewer_position();
    dist = ac.direct_distance_to(vw);
    var vn = getprop("/velocities/speed-north-fps") or 0;
    var ve = getprop("/velocities/speed-east-fps") or 0;
    var vu = -(getprop("/velocities/speed-down-fps") or 0);
    var vm = math.sqrt(vn * vn + ve * ve + vu * vu);
    var rx = 0; var ry = 0; var rz = 0;
    var vc = "/sim/view[" ~ view ~ "]/config/";
    if (getprop("/sim/view[" ~ view ~ "]/type") == "lookat" and getprop(vc ~ "at-model") and !getprop(vc ~ "eye-fixed")
        and getprop(vc ~ "eye-lat-deg-path") == nil) {
      # an eye that rides along with the jet (chase, helicopter): place it from the view's own offsets. Its
      # world position runs a frame apart from the jet's, and at 450 m/s that alone put a chase eye 20 m behind
      # the jet "ahead" of it and cut the engines (Cosmic Dec 10 2026). Behind the jet and inside the cone, a
      # chase pilot hears the engines; swing the eye out in front and it goes quiet, as it should.
      var fw = getprop("/sim/current-view/z-offset-m") or 0; var rt = getprop("/sim/current-view/x-offset-m") or 0;
      var up = getprop("/sim/current-view/y-offset-m") or 0;
      var h = (getprop("/sim/current-view/heading-offset-deg") or 0) * D2R;
      var p = (getprop("/sim/current-view/pitch-offset-deg") or 0) * D2R;
      var f1 = fw * math.cos(p) - up * math.sin(p); up = fw * math.sin(p) + up * math.cos(p);
      var f2 = f1 * math.cos(h) - rt * math.sin(h); rt = f1 * math.sin(h) + rt * math.cos(h);
      var te = getprop(vc ~ "eye-pitch-deg-path") != nil ? (getprop("/orientation/pitch-deg") or 0) * D2R : 0;
      var pe = getprop(vc ~ "eye-heading-deg-path") != nil ? (getprop("/orientation/true-heading-deg") or 0) * D2R : 0;
      var fh = f2 * math.cos(te) - up * math.sin(te); rz = f2 * math.sin(te) + up * math.cos(te);
      ry = fh * math.cos(pe) - rt * math.sin(pe); rx = fh * math.sin(pe) + rt * math.cos(pe);
      dist = math.sqrt(rx * rx + ry * ry + rz * rz);
    } elsif (dist > 1) {
      var hd = ac.distance_to(vw); var crs = ac.course_to(vw) * D2R;
      rx = hd * math.sin(crs); ry = hd * math.cos(crs); rz = vw.alt() - ac.alt();
    }
    if (dist > 1 and vm > 1) {
      var c = -(rx * ve * 0.3048 + ry * vn * 0.3048 + rz * vu * 0.3048) / (dist * vm * 0.3048);   # cosine of the angle from straight behind
      ahead = c < math.cos(math.asin(1 / m));                  # outside the cone: the shock has not reached you
      setprop(S ~ "eye-c", c);
    }
  }
  if (view != last_view) t_view = now;
  # a moving eye (chase and helicopter views ride along with the jet; fly-by jumps to its next spot) is
  # not a listener on the ground the shock can sweep over, so it never hears a boom; it can still be ahead
  var vw_now = geo.viewer_position();
  if (last_vw != nil) {
    var vms = math.sqrt(math.pow(getprop("/velocities/speed-north-fps") or 0, 2) + math.pow(getprop("/velocities/speed-east-fps") or 0, 2)) * 0.3048;
    if (last_vw.direct_distance_to(vw_now) > 0.3 * vms * 0.05 + 1) t_view = now;
  }
  last_vw = vw_now;
  # a boom needs the viewer to have been ahead of the cone for a moment in a settled view, so a view
  # switch (whose first frames can put the eye anywhere) never fakes one; a chase view never hears one
  if (was_ahead and !ahead and ahead_s >= 0.3 and now - t_view >= 1.0 and m > 1.0 and !internal and now - t_boom > 2) {
    var v = BOOM_SCALE * math.pow(300 / (dist > 300 ? dist : 300), 0.75);
    setprop(S ~ "boom-vol", v < 0.08 ? 0.08 : v);
    setprop(S ~ "boom", 1);
    setprop(S ~ "booms", (getprop(S ~ "booms") or 0) + 1);
    t_boom = now;
  }
  if (now - t_boom > 2.5) setprop(S ~ "boom", 0);
  ahead_s = (ahead and now - t_view >= 1.0) ? ahead_s + 0.05 : 0;
  was_ahead = ahead; last_view = view;
  setprop(S ~ "silent", ahead);
  foreach (var i; NOZ) {
    var b = getprop("/fdm/jsbsim/fcs/burner-pos-" ~ i) or 0;
    setprop("/sim/cosmic/ab/plume-r[" ~ i ~ "]", 0.55 + 0.45 * b);
    setprop("/sim/cosmic/ab/plume-g[" ~ i ~ "]", 0.50 + 0.12 * b);
    setprop("/sim/cosmic/ab/plume-b[" ~ i ~ "]", 1.00 - 0.65 * b);
  }
  if (HEAT) {
    var T = (getprop("/environment/temperature-degc") or 15) + 273.15;
    var Tw = 0.8 * T * (1 + 0.2 * m * m);
    setprop("/sim/cosmic/heat/edge-K", Tw);
    setprop("/sim/cosmic/heat/glow-r", interp(Tw, 1));
    setprop("/sim/cosmic/heat/glow-g", interp(Tw, 2));
    setprop("/sim/cosmic/heat/glow-b", interp(Tw, 3));
  }
};
var t = maketimer(0.05, tick);
t.start();
""" % (name, 0.3 if j["boom"] == "thump" else 1.0, 1 if j.get("heat") else 0, "[" + ", ".join(str(k) for k in sorted(j["nozzles"])) + "]")


def write_wav(path, name):
    """Synthesized boom: an N-wave (sharp rise, linear fall through zero, sharp return) whose two cracks are
    n_wave_s apart, a ground reflection 4 ms later, then a low rumble and rattle that dies away.
    The X-59 thump has rounded shocks (about 20 ms rise) so it reads as a soft double knock."""
    j = JETS[name]; sr = 22050; T = j["n_wave_s"]; dur = 1.8
    rise = 0.020 if j["boom"] == "thump" else 0.0012
    rnd = random.Random(7)
    n = int(sr * dur); out = [0.0] * n
    def nwave(t):
        if t < 0 or t > T + rise: return 0.0
        if t < rise: return 0.5 - 0.5 * math.cos(math.pi * t / rise)
        if t < T: return 1.0 - 2.0 * (t - rise) / (T - rise)
        return -1.0 + (0.5 - 0.5 * math.cos(math.pi * (t - T) / rise))
    t0 = 0.05; lp = 0.0
    for k in range(n):
        t = k / sr
        p = nwave(t - t0) + 0.6 * nwave(t - t0 - 0.004)
        tail = t - t0 - T
        if tail > 0:
            lp += 0.02 * (rnd.uniform(-1, 1) - lp)
            p += 2.5 * lp * math.exp(-tail / 0.45) + 0.04 * rnd.uniform(-1, 1) * math.exp(-tail / 0.08)
        out[k] = p
    pk = max(abs(v) for v in out) or 1
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(b"".join(struct.pack("<h", int(32000 * v / pk)) for v in out))
