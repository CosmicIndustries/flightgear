# Retractable refuelling probe (Cosmic Industries). Stowed at start; Cosmic > Refuel probe out/in
# moves it in 3 s. Refuelling (FlightGear's aar.nas) only works with the probe fully out.
setprop("/systems/refuel/probe-pos-norm", 0);
setprop("/systems/refuel/serviceable", 0);
setlistener("/controls/refuel/probe-cmd", func(n) {
    interpolate("/systems/refuel/probe-pos-norm", n.getBoolValue() ? 1 : 0, 3);
}, 0, 0);
setlistener("/systems/refuel/probe-pos-norm", func(n) {
    setprop("/systems/refuel/serviceable", n.getValue() > 0.98);
}, 0, 0);
