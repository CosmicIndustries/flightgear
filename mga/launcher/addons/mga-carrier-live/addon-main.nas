# mga-carrier-live: the Nimitz in the area USNI News last reported. The work is done before the flight by
# carrier-live.py (fgfs-mga runs it); fgfs-mga passes the area as /sim/cosmic/carrier-live/source, which the
# carrier jets put in their start message.
var main = func(addon) {
    var s = getprop("/sim/cosmic/carrier-live/source");
    print("mga-carrier-live: ", (s == nil or s == "") ? "no live carrier this flight" : "USS Nimitz in the " ~ s);
};
