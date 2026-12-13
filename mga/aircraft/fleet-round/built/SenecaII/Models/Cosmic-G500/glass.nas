# Cosmic Industries fleet round 3 (2026-12-05): starts the FG1000 on the glass panel bezels of MGA's Arrow and
# Seminole (G500 stand-in: PFD on device 1) and Archer (G1000: PFD on device 1, MFD on device 2).
# Loaded from the aircraft's -set.xml, because FlightGear only runs <nasal> of the top-level model XML, not
# of sub-models. The set file says whether there is an MFD with /cosmic/glass/mfd. The screens are on
# whenever the sim runs (no avionics-bus model). Reports /cosmic/glass/status = "ok" or the error.
var cosmic_glass_err = [];
call(func {
    var nasal_dir = getprop("/sim/fg-root") ~ "/Aircraft/Instruments-3d/FG1000/Nasal/";
    if (!contains(globals, "fg1000") or !contains(globals.fg1000, "FG1000")) {
        io.load_nasal(nasal_dir ~ "FG1000.nas", "fg1000");
    }
    if (!contains(globals.fg1000, "GenericInterfaceController")) {
        io.load_nasal(nasal_dir ~ "Interfaces/GenericInterfaceController.nas", "fg1000");
    }
    var ic = fg1000.GenericInterfaceController.getOrCreateInstance();
    ic.start();
    var sys = fg1000.FG1000.getOrCreateInstance();
    sys.addPFD(1);
    sys.display(1);
    sys.show(1);
    if (getprop("/cosmic/glass/mfd")) {
        sys.addMFD(2);
        sys.display(2);
        sys.show(2);
    }
}, nil, nil, nil, cosmic_glass_err);
if (size(cosmic_glass_err)) {
    setprop("/cosmic/glass/status", "error: " ~ cosmic_glass_err[0]);
    print("Cosmic glass: FG1000 failed: " ~ cosmic_glass_err[0]);
} else {
    setprop("/cosmic/glass/status", "ok");
    print("Cosmic glass: FG1000 PFD", getprop("/cosmic/glass/mfd") ? " and MFD" : "", " running");
}

# G5 standby (PA28 package only, i.e. when its g5 Nasal is loaded). Two fixes, round 3 (2026-12-05):
# 1. The package's aircraft-config dialog restores a saved /options/attitude-indicator ("standard"), which
#    leaves the G5's canvas frozen on its "G5 sim" splash. MGA's Archers and Arrows have a G5, so keep the
#    option on "Garmin G5".
# 2. A real G5 switches itself on when the avionics bus powers up; the package's G5 waits for its power
#    button. Start it (3 s boot) each time the avionics bus comes up while it is off.
# 3. (2026-12-06) The user's launcher starts the sim paused (--enable-freeze). Paused, the JSBSim electrical
#    system, the G5's own battery loop and its 50 Hz display timer all stand still (sim time), and so did the
#    3 s boot (interpolate runs on sim time), so the G5 stayed dark while the PFD and MFD were already up.
#    Now the boot runs on real time, and while paused the avionics master switch stands in for the frozen bus
#    and this timer runs the G5's battery model and display update itself. "Paused" is read from sim time
#    standing still, because that start leaves /sim/freeze/master false while sim time does not move.
var cosmic_g5_bus = 0;
var cosmic_g5_t0 = -1;
var cosmic_g5_err = [];
var cosmic_g5_nerr = 0;
var cosmic_g5_simt = -1;
var cosmic_g5_tick = func {
    if (!contains(globals, "g5")) return;
    if (getprop("/options/attitude-indicator") != "Garmin G5")
        setprop("/options/attitude-indicator", "Garmin G5");
    var simt = getprop("/sim/time/elapsed-sec") or 0;
    var frozen = (getprop("/sim/freeze/master") or 0) or simt == cosmic_g5_simt;
    cosmic_g5_simt = simt;
    var sw = (getprop("/controls/electrical/switches/battery") or 0)
         and (getprop("/controls/electrical/switches/avionics-master") or 0);
    var on = (getprop("/systems/electrical/outputs/G5") or 0) >= 9 or (frozen and sw);
    if (on and !cosmic_g5_bus and (getprop("/instrumentation/G5/start") or 0) == 0) {
        cosmic_g5_t0 = systime();
        setprop("/cosmic/glass/g5-boot", sprintf("bus %.1f sw %d frozen %d simt %.2f",
            getprop("/systems/electrical/outputs/G5") or 0, sw, frozen, simt));
    }
    cosmic_g5_bus = on;
    if (frozen and g5.last_time != nil)
        call(g5.update_electrical, [], nil, nil, cosmic_g5_err);
    if (cosmic_g5_t0 >= 0) {
        var f = (systime() - cosmic_g5_t0) / 3;
        if (f >= 1) { f = 1; cosmic_g5_t0 = -1; }
        setprop("/instrumentation/G5/start", f);
    }
    if (frozen and g5.G5_only != nil and g5.G5_start != nil)
        call(g5.canvas_G5_base.update, [], nil, nil, cosmic_g5_err);
    if (size(cosmic_g5_err)) {
        if (cosmic_g5_nerr < 3) print("Cosmic glass: G5 paused update failed: " ~ cosmic_g5_err[0]);
        cosmic_g5_nerr += 1;
        setsize(cosmic_g5_err, 0);
    }
};
var cosmic_g5_timer = maketimer(0.1, cosmic_g5_tick);
setlistener("/sim/signals/fdm-initialized", func(n) { if (n.getBoolValue()) cosmic_g5_timer.start(); }, 1, 0);
