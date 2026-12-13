# mga-seasons / real snow: put snow on the ground only where real weather says there is snow now.
# Loaded by addon-main.nas into the namespace mgaRealSnow. GPL-2.0-or-later.
#
# Sources, in this order:
#  - Open-Meteo's current snow depth at the aircraft (model analysis, about 1 km, every 15 min or
#    after flying about 30 km). Only the position, rounded to 0.01 degree, is sent.
#  - The live METAR: a snow-cover report puts snow down whatever the depth says.
#  - The photo scenery (fgfs-mga-photo-snow): says whether the photo under you already shows snow.
#    A photo shows the day it was taken, so it never decides today's snow; it only explains what
#    you see (snow drawn over a summer photo, or a winter photo on a snow-free day).
#
# Never fights a person: if the snow line or snow thickness is moved by hand (Environment Settings)
# or "Set maximum snow level from weather" is ticked again, real snow steps back until it is
# switched on again in the Seasons dialog. It also pauses while the Seasons slider drives the
# scenery. It only re-applies its values over FlightGear's automatic climate model.

var root = props.globals.getNode("/mga-seasons/real-snow", 1);
var enabledN = root.initNode("enabled", 1, "BOOL");
enabledN.setAttribute("userarchive", 1);
var stateN = root.initNode("state", "real snow: waiting for weather", "STRING");
var depthN = root.initNode("depth-m", -1.0, "DOUBLE");
var photoN = root.initNode("photo-white", -1.0, "DOUBLE");
var holdingN = root.initNode("holding", 0, "BOOL");

var LEVEL = "/environment/snow-level-m";
var THICK = "/environment/surface/snow-thickness-factor";
var metarFlagN = props.globals.getNode("/environment/params/metar-updates-snow-level", 1);
var climateLevelN = props.globals.getNode("/environment/climate/snow-level-m", 1);

var savedMetarFlag = nil;
var wantLevel = nil;
var wantThick = nil;
var selfWrite = 0;
var climateFrame = -1;
var handBack = 0;          # a person set the snow by hand: stay out until switched on again
var lastFetch = {t: -1e9, lat: 999, lon: 999};
var lastGood = -1e9;
var paused = func 0;       # addon-main sets this: true while the Seasons slider owns the scenery
var photo = {};
var timer = nil;

var frame = func { return getprop("/sim/time/elapsed-sec") or 0; };

var write = func {
    if (wantLevel == nil or !holdingN.getBoolValue()) return;
    selfWrite = 1;
    setprop(LEVEL, wantLevel);
    setprop(THICK, wantThick);
    selfWrite = 0;
};

var hold = func {
    if (!holdingN.getBoolValue()) {
        # stop the METAR snow line filter (it writes every frame); the climate model then writes the
        # snow line now and then, and real snow puts its own back straight after
        savedMetarFlag = metarFlagN.getBoolValue();
        metarFlagN.setAttribute("userarchive", 0);   # never save the borrowed setting
        selfWrite = 1;
        metarFlagN.setBoolValue(0);
        selfWrite = 0;
        holdingN.setBoolValue(1);
    }
    write();
};

var release = func(why) {
    if (holdingN.getBoolValue()) {
        holdingN.setBoolValue(0);
        selfWrite = 1;
        if (savedMetarFlag != nil) metarFlagN.setBoolValue(savedMetarFlag);
        selfWrite = 0;
        metarFlagN.setAttribute("userarchive", 1);
        savedMetarFlag = nil;
    }
    if (why != nil) stateN.setValue(why);
};

var byHand = func {
    handBack = 1;
    release("real snow stepped back for your own snow settings (untick and tick to use it again)");
};

# Open-Meteo answers JSON; pull one number out of its "current" block
var field = func(s, key) {
    var c = find('"current":', s);
    if (c < 0) return nil;
    s = substr(s, c);
    var i = find('"' ~ key ~ '":', s);
    if (i < 0) return nil;
    s = substr(s, i + size(key) + 3);
    var j = 0;
    while (j < size(s) and s[j] != `,` and s[j] != `}`) j += 1;
    return num(string.trim(substr(s, 0, j)));
};

var photoWhite = func {
    var lat = getprop("/position/latitude-deg");
    var lon = getprop("/position/longitude-deg");
    if (lat == nil or lon == nil) return -1;
    var w = photo[geo.tile_index(lat, lon)];
    photoN.setDoubleValue(w == nil ? -1 : w);
    return w == nil ? -1 : w;
};

var decide = func {
    if (!enabledN.getBoolValue()) { release("real snow off"); return; }
    if (handBack) return;
    if (paused()) { release("real snow paused: Seasons slider in use"); return; }
    var metarSnow = getprop("/environment/metar/valid") and getprop("/environment/metar/snow-cover");
    var fresh = systime() - lastGood < 7200;
    var d = fresh ? (depthN.getValue() or 0) : -1;
    if (!fresh and !metarSnow) { release("real snow: no weather data, FlightGear decides"); return; }
    var g = getprop("/position/ground-elev-m") or 0;
    var snow = metarSnow or d >= 0.01;
    var w = photoWhite();
    var msg = "";
    if (snow) {
        var dd = math.max(d, 0.03);
        wantLevel = math.max(-400, g - 400);
        wantThick = 0.15 + math.min(dd, 0.3) / 0.3 * 0.45;   # 0.15 .. 0.6, the Environment slider range
        msg = d >= 0.01 ? sprintf("real snow: %.0f cm on the ground here", d * 100) : "real snow: the METAR reports snow cover";
        if (w >= 0 and w < 0.35) msg ~= " (drawn over the photo)";
    } else {
        var cl = climateLevelN.getValue() or 0;
        wantLevel = math.max(g + 1500, cl);
        wantThick = 0;
        msg = "real snow: none on the ground here";
        if (w >= 0.35) msg ~= " (the photo itself was taken with snow)";
    }
    stateN.setValue(msg);
    hold();
};

var fetch = func {
    var lat = getprop("/position/latitude-deg");
    var lon = getprop("/position/longitude-deg");
    if (lat == nil or lon == nil) return;
    lastFetch = {t: systime(), lat: lat, lon: lon};
    var url = sprintf("https://api.open-meteo.com/v1/forecast?latitude=%.2f&longitude=%.2f&current=snow_depth,snowfall", lat, lon);
    http.load(url).done(func(r) {
        var d = field(r.response, "snow_depth");
        if (d != nil) {
            depthN.setDoubleValue(d);
            lastGood = systime();
        }
        decide();
    }).fail(func(r) {
        decide();
        if (systime() - lastGood >= 7200) stateN.setValue("real snow: weather fetch failed, FlightGear decides");
    });
};

var tick = func {
    if (!enabledN.getBoolValue() or handBack) return;
    var lat = getprop("/position/latitude-deg") or 0;
    var lon = getprop("/position/longitude-deg") or 0;
    var moved = math.abs(lat - lastFetch.lat) + math.abs(lon - lastFetch.lon);
    if (systime() - lastFetch.t > 900 or moved > 0.3) fetch();
    else decide();
};

var loadPhotoIndex = func {
    var path = getprop("/sim/fg-home") ~ "/mga-photo-snow.xml";
    if (io.stat(path) == nil) return;
    var n = io.read_properties(path);
    if (n == nil) return;
    foreach (var t; n.getChildren("tile"))
        photo[t.getValue("index")] = t.getValue("white");
};

# called by addon-main when the Seasons slider takes over or steps back
var pause = func { release(nil); };
var resume = func { if (enabledN.getBoolValue() and !handBack) tick(); };

var init = func(pausedFunc) {
    paused = pausedFunc;
    loadPhotoIndex();
    # FlightGear's climate model writes the snow line and then the thickness in the same update;
    # those writes are put back. Any other write is a person, so real snow steps back.
    setlistener(LEVEL, func(n) {
        if (selfWrite or !holdingN.getBoolValue()) return;
        var v = n.getValue() or 0;
        if (wantLevel != nil and math.abs(v - wantLevel) < 0.5) return;
        if (math.abs(v - (climateLevelN.getValue() or -99999)) < 0.5) {
            climateFrame = frame();
            settimer(write, 0);
            return;
        }
        byHand();
    }, 0, 1);
    setlistener(THICK, func(n) {
        if (selfWrite or !holdingN.getBoolValue()) return;
        var v = n.getValue() or 0;
        if (wantThick != nil and math.abs(v - wantThick) < 0.001) return;
        if (frame() == climateFrame) return;
        byHand();
    }, 0, 1);
    setlistener(metarFlagN, func(n) {
        if (selfWrite or !holdingN.getBoolValue()) return;
        if (n.getBoolValue()) byHand();
    }, 0, 0);
    setlistener(enabledN, func(n) {
        handBack = 0;
        if (n.getBoolValue()) { lastFetch.t = -1e9; tick(); } else release("real snow off");
    }, 0, 0);
    setlistener("/sim/signals/exit", func release(nil), 0, 0);
    timer = maketimer(60, tick);
    timer.simulatedTime = 0;
    timer.start();
    settimer(tick, 15);   # first look once the scenery is in
};
