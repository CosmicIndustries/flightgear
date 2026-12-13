
# G5 standby (PA28 package only, i.e. when its g5 Nasal is loaded). Two fixes, round 3 (2026-12-05):
# 1. The package's aircraft-config dialog restores a saved /options/attitude-indicator ("standard"), which
#    leaves the G5's canvas frozen on its "G5 sim" splash. MGA's Archers and Arrows have a G5, so keep the
#    option on "Garmin G5".
# 2. A real G5 switches itself on when the avionics bus powers up; the package's G5 waits for its power
#    button. Start it (3 s boot) each time the avionics bus comes up while it is off.
var cosmic_g5_bus = 0;
var cosmic_g5_tick = func {
    if (!contains(globals, "g5")) return;
    if (getprop("/options/attitude-indicator") != "Garmin G5")
        setprop("/options/attitude-indicator", "Garmin G5");
    var on = (getprop("/systems/electrical/outputs/G5") or 0) >= 9;
    if (on and !cosmic_g5_bus and (getprop("/instrumentation/G5/start") or 0) == 0)
        interpolate("/instrumentation/G5/start", 1, 3);
    cosmic_g5_bus = on;
};
var cosmic_g5_timer = maketimer(1, cosmic_g5_tick);
setlistener("/sim/signals/fdm-initialized", func(n) { if (n.getBoolValue()) cosmic_g5_timer.start(); }, 1, 0);
