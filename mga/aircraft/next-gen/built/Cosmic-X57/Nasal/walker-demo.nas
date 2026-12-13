# Walker demo (Cosmic Industries): --prop:/sim/cosmic/demo=walker (fgfs-mga demo walker). Five seconds after
# start the pilot climbs out in the Aquila jet helmet (when the Aquila walker is installed) and the view orbits.
setlistener("/sim/signals/fdm-initialized", func(n) {
    if (!n.getBoolValue() or (getprop("/sim/cosmic/demo") or "") != "walker") return;
    settimer(func {
        if (getprop("/sim/walker/outside") == nil) { setprop("/sim/messages/copilot", "Walker demo: the Aquila walker is not installed."); return; }
        if (!getprop("/sim/walker/outside")) setprop("/sim/walker/key-triggers/outside-toggle", !getprop("/sim/walker/key-triggers/outside-toggle"));
        settimer(func {
            var v = view.indexof("Walker Orbit View");
            if (v != nil and v >= 0) setprop("/sim/current-view/view-number", v);
            # stand back 6 m, eye at head height, aimed at the chest, so the whole pilot is in frame
            setprop("/sim/current-view/z-offset-m", 6.0); setprop("/sim/current-view/y-offset-m", 1.7);
            setprop("/sim/current-view/target-y-offset-m", 1.1);
            setprop("/sim/current-view/heading-offset-deg", 160); setprop("/sim/current-view/pitch-offset-deg", 0);
        }, 3);
    }, 5);
}, 0, 0);
