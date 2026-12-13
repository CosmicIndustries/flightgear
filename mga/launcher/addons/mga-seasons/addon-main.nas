# mga-seasons: one slider through spring, summer, autumn and winter that wraps from winter
# back to spring, plus a looping year. Drives the ALS scenery properties: season colours,
# snow line and depth, ground wetness, dust and lichen. GPL-2.0-or-later.
#
# /mga-seasons/position  0 spring, 1 summer, 2 autumn, 3 winter, 4 = spring again (wraps)
# /mga-seasons/loop      play the year round and round
# /mga-seasons/year-seconds  how long one loop of the year takes

# Each key is one season's look. Between keys the values blend, so the slider moves smoothly.
# season: ALS autumn colour, 0 green .. 2 bare. snow-level-m: the snow line (far above the
# ground outside winter). Photo scenery near KEZM keeps its real colours (the photo season fix),
# so there the slider mostly shows through snow and wet ground.
var KEYS = [
    {name: "spring", season: 0.0, wet: 0.45, dust: 0.0,  lichen: 0.25, snow: 4000, depth: 0.0},
    {name: "summer", season: 0.0, wet: 0.0,  dust: 0.35, lichen: 0.1,  snow: 4000, depth: 0.0},
    {name: "autumn", season: 1.6, wet: 0.15, dust: 0.1,  lichen: 0.2,  snow: 4000, depth: 0.0},
    {name: "winter", season: 2.0, wet: 0.3,  dust: 0.0,  lichen: 0.1,  snow: -300, depth: 0.6},
];
var OUT = {
    season: "/environment/season",
    wet:    "/environment/surface/wetness-set",   # the weather rules keep wetness at least this
    dust:   "/environment/surface/dust-cover-factor",
    lichen: "/environment/surface/lichen-cover-factor",
    snow:   "/environment/snow-level-m",
    depth:  "/environment/surface/snow-thickness-factor",
};

var root = props.globals.getNode("/mga-seasons", 1);
var posN = root.initNode("position", 1.0, "DOUBLE");
var loopN = root.initNode("loop", 0, "BOOL");
var yearN = root.initNode("year-seconds", 120.0, "DOUBLE");
var labelN = root.initNode("label", "", "STRING");
var activeN = root.initNode("active", 0, "BOOL");   # only drive the scenery once the pilot has used it
var dialog = nil;
var loopTimer = nil;
var lastT = nil;
var wroteSeason = nil;     # the season value this add-on last wrote
# FlightGear's climate model rewrites the season, snow, wetness, dust and lichen from the date while
# /environment/climate/environment-update is on. The slider switches it off while it drives the
# scenery, and "Real season" hands the scenery back to the date.
var climateN = props.globals.getNode("/environment/climate/environment-update", 1);

var wrap = func(p) {
    p = math.fmod(p, 4.0);
    return p < 0 ? p + 4.0 : p;
};

var label = func(p) {
    var i = math.floor(p);
    var f = p - i;
    var name = KEYS[i].name;
    var when = f < 0.34 ? "early " : (f < 0.67 ? "mid " : "late ");
    return when ~ name;
};

var apply = func {
    if (contains(globals, "mgaRealSnow")) mgaRealSnow.pause();   # the slider owns the snow while in use
    # climate model off first: switching it off resets these properties, so write them after
    if (!activeN.getBoolValue()) root.setBoolValue("climate-was-on", climateN.getBoolValue());
    if (climateN.getBoolValue()) climateN.setBoolValue(0);
    var p = wrap(posN.getValue() or 0);
    if (p != posN.getValue()) posN.setDoubleValue(p);
    var i = math.floor(p);
    var f = p - i;
    var a = KEYS[i];
    var b = KEYS[math.fmod(i + 1, 4)];
    # note the season before writing it: the listener below fires during the write
    wroteSeason = a.season + (b.season - a.season) * f;
    foreach (var k; keys(OUT))
        setprop(OUT[k], a[k] + (b[k] - a[k]) * f);
    labelN.setValue(label(p));
    activeN.setBoolValue(1);
};

var realSeason = func {
    loopN.setBoolValue(0);
    activeN.setBoolValue(0);
    climateN.setBoolValue(1);   # the climate model sets the season from the date again
    labelN.setValue("real season (date)");
    if (contains(globals, "mgaRealSnow")) mgaRealSnow.resume();
};

var set = func(p) {
    posN.setDoubleValue(wrap(p));
    apply();
};

var step = func(d) {
    # to the start of the next (or previous) season, wrapping round the year
    var p = posN.getValue() or 0;
    set(d > 0 ? math.floor(p + 1e-6) + 1 : math.ceil(p - 1e-6) - 1);
};

var loopTick = func {
    var t = systime();
    if (lastT != nil and loopN.getBoolValue()) {
        var year = math.max(10, yearN.getValue() or 120);
        set((posN.getValue() or 0) + 4.0 * (t - lastT) / year);
    }
    lastT = t;
};

var toggleLoop = func {
    loopN.setBoolValue(!loopN.getBoolValue());
};

var toggleDialog = func {
    if (dialog == nil) return;
    dialog.toggle();
};

var main = func(addon) {
    var dlgFile = addon.basePath ~ "/gui/dialogs/mga-seasons.xml";
    dialog = gui.Dialog.new("/sim/gui/dialogs/mga-seasons/dialog", dlgFile);
    loopTimer = maketimer(0.1, loopTick);
    loopTimer.simulatedTime = 0;
    setlistener(loopN, func(n) {
        lastT = nil;
        if (n.getBoolValue()) loopTimer.start(); else loopTimer.stop();
    }, 1, 0);
    # FlightGear's own Environment Settings has a Season slider on the same property. The add-on
    # never holds the season: the moment anything else changes it (that slider, the climate model),
    # the add-on stops its loop and steps back.
    setlistener("/environment/season", func(n) {
        if (!activeN.getBoolValue() or wroteSeason == nil) return;
        if (math.abs(n.getValue() - wroteSeason) > 0.001) {
            loopN.setBoolValue(0);
            activeN.setBoolValue(0);
            wroteSeason = nil;
            labelN.setValue("set by Environment Settings");
            if (contains(globals, "mgaRealSnow")) mgaRealSnow.resume();
        }
    }, 0, 0);
    labelN.setValue(label(posN.getValue()));
    io.load_nasal(addon.basePath ~ "/real-snow.nas", "mgaRealSnow");
    mgaRealSnow.init(func activeN.getBoolValue());
    globals.mgaSeasons = {apply: apply, set: set, realSeason: realSeason, step: step, toggleLoop: toggleLoop, toggleDialog: toggleDialog};
    print("mga-seasons: ready (Seasons menu)");
};
