# mga-aurora.nas (fgfs-mga sky): drive FlightGear's own ALS aurora from the real planetary Kp index
# (NOAA SWPC, fetched by fgfs-mga at launch). Aurora shows only where it really would: poleward of the
# auroral oval's equatorward edge it can be overhead; a few degrees further toward the equator it sits
# low on the horizon; elsewhere nothing. Live Kp only describes now, so it is used only while the sim
# clock is within 3 hours of real time. No data (offline) means no aurora. GPL-2.0-or-later.
#
# Inputs:  /environment/mga-space-weather/kp       latest observed Kp (0-9), set by fgfs-mga
#          /environment/mga-space-weather/kp-time  its UTC time tag (for the log only)
#          /environment/mga-space-weather/kp-test  test value: used whatever the sim clock says
# The ALS aurora is drawn toward geographic north, so the southern-hemisphere aurora is left out.
var POLE_LAT = 80.8 * D2R;   # IGRF geomagnetic north pole (dipole), 2025
var POLE_LON = -72.8 * D2R;
var last = "";
# The ALS sky dome turns with the sun: its x axis points at the sun's azimuth. Aim the aurora at the
# magnetic pole instead (from here), so it hangs over the poleward horizon whatever the sun does.
var sun_azimuth = func(lat, lon) {   # low-precision solar position (about 0.1 deg), degrees from north
  var y = getprop("/sim/time/utc/year"); var mo = getprop("/sim/time/utc/month"); var d = getprop("/sim/time/utc/day");
  var h = getprop("/sim/time/utc/hour") + getprop("/sim/time/utc/minute") / 60 + getprop("/sim/time/utc/second") / 3600;
  if (mo <= 2) { y -= 1; mo += 12; }
  var a = math.floor(y / 100); var b = 2 - a + math.floor(a / 4);
  var n = math.floor(365.25 * (y + 4716)) + math.floor(30.6001 * (mo + 1)) + d + b - 1524.5 + h / 24 - 2451545.0;
  var g = (357.528 + 0.9856003 * n) * D2R;
  var lam = (280.46 + 0.9856474 * n + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g)) * D2R;
  var eps = (23.439 - 0.0000004 * n) * D2R;
  var ra = math.atan2(math.cos(eps) * math.sin(lam), math.cos(lam));
  var dec = math.asin(math.sin(eps) * math.sin(lam));
  var ha = (280.46061837 + 360.98564736629 * n + lon) * D2R - ra;
  var az = math.atan2(-math.sin(ha), math.tan(dec) * math.cos(lat * D2R) - math.sin(lat * D2R) * math.cos(ha));
  return math.mod(az * R2D + 360, 360);
}
var pole_azimuth = func(lat, lon) {
  var dl = POLE_LON - lon * D2R;
  var az = math.atan2(math.sin(dl) * math.cos(POLE_LAT),
    math.cos(lat * D2R) * math.sin(POLE_LAT) - math.sin(lat * D2R) * math.cos(POLE_LAT) * math.cos(dl));
  return math.mod(az * R2D + 360, 360);
}
var aim = func(lat, lon) {
  var d = (pole_azimuth(lat, lon) - sun_azimuth(lat, lon)) * D2R;
  setprop("/environment/aurora/mga-dir-x", math.cos(d));
  setprop("/environment/aurora/mga-dir-y", -math.sin(d));   # dome y is 90 deg anticlockwise of x
  return [pole_azimuth(lat, lon), sun_azimuth(lat, lon)];
}
var geomag_lat = func(lat, lon) {
  var s = math.sin(lat * D2R) * math.sin(POLE_LAT) + math.cos(lat * D2R) * math.cos(POLE_LAT) * math.cos(lon * D2R - POLE_LON);
  return math.asin(math.max(-1, math.min(1, s))) * R2D;
}
var set = func(strength, vsize, hsize, ray, pen, upper) {
  setprop("/environment/aurora/set-strength", strength);
  setprop("/environment/aurora/strength", strength);
  setprop("/environment/aurora/vsize", vsize);
  setprop("/environment/aurora/hsize", hsize);
  setprop("/environment/aurora/ray-factor", ray);
  setprop("/environment/aurora/penetration-factor", pen);
  setprop("/environment/aurora/upper-alt-factor", upper);
}
var update = func {
  var kp = getprop("/environment/mga-space-weather/kp-test");
  var why = "test";
  if (kp == nil) {
    kp = getprop("/environment/mga-space-weather/kp");
    why = "live";
    var warp = getprop("/sim/time/warp") or 0;
    if (kp != nil and math.abs(warp) > 3 * 3600) { kp = nil; why = "sim clock not near real time"; }
  }
  if (kp == nil) { set(0, 0.4, 0.4, 0, 0, 1); report("off (" ~ why ~ ")"); return; }
  var lat = getprop("/position/latitude-deg") or 0;
  var lon = getprop("/position/longitude-deg") or 0;
  var gm = geomag_lat(lat, lon);
  var az = aim(lat, lon);
  var edge = 66.0 - 2.0 * kp;      # equatorward edge of the night-side oval (Kp 5: 56, Kp 9: 48 deg)
  var view = edge - 6.0;           # seen low on the poleward horizon from up to ~6 deg further out
  var bright = math.min(1.0, 0.35 + 0.07 * kp);
  var ray = math.min(0.8, 0.15 + 0.06 * kp);
  var pen = math.max(0, math.min(1, (kp - 5) / 4));   # red upper fringe only in strong storms
  if (gm >= edge) {
    set(bright, 0.8, 0.8, ray, pen, 1.0);
  } elsif (gm >= view) {
    var f = (gm - view) / 6.0;
    set(bright * (0.25 + 0.75 * f), 0.08 + 0.3 * f, 0.3 + 0.3 * f, ray, pen, f);
  } else {
    set(0, 0.4, 0.4, 0, 0, 1);
  }
  report(sprintf("%s Kp %.1f, geomagnetic lat %.1f, oval edge %.1f, strength %.2f, pole az %.0f, sun az %.0f",
    why, kp, gm, edge, getprop("/environment/aurora/strength"), az[0], az[1]));
}
var report = func(s) { if (s != last) { print("mga-aurora: ", s); last = s; } }
var timer = maketimer(5, update);
setlistener("/sim/signals/fdm-initialized", func(n) { if (n.getBoolValue()) { update(); timer.start(); } }, 1, 0);
