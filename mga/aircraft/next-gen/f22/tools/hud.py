"""F-22 head-up display for FlightGear's built-in HUD (Cosmic Industries, Dec 10 2026).

The FGAddon F-22 pointed at Hud/F-22-hud.xml, which the package never shipped, and the block was commented out, so
pressing h showed FlightGear's generic HUD. This one follows the usual USAF fighter layout (MIL-STD-1787 style):
flight path marker with a pitch ladder drawn around it, heading tape across the top, boxed airspeed on the left
and boxed altitude on the right, Mach, g and angle of attack under the airspeed, radar altitude under the
altitude when low, and AB when either burner is lit. It is a fighter HUD in the F-22's place, not a copy of the
F-22's own symbology, which is not public in detail."""


def tape_flags():
    return "".join("\t\t<%s>false</%s>\n" % (t, t) for t in (
        "tick-bottom", "tick-top", "tick-right", "tick-left", "cap-bottom", "cap-top", "cap-right", "cap-left"))


def label(name, x, y, fmt, prop=None, factor=None, halign="center", box=False, cond=None, w=40, h=12, blink=None):
    s = "\t<label>\n\t\t<name>%s</name>\n\t\t<x>%g</x>\n\t\t<y>%g</y>\n\t\t<width>%g</width>\n\t\t<height>%g</height>\n" % (name, x, y, w, h)
    s += "\t\t<format>%s</format>\n\t\t<halign>%s</halign>\n\t\t<box>%s</box>\n" % (fmt, halign, "true" if box else "false")
    if prop:
        s += "\t\t<input>\n\t\t\t<property>%s</property>\n" % prop
        if factor is not None: s += "\t\t\t<factor>%s</factor>\n" % factor
        s += "\t\t</input>\n"
    if cond: s += "\t\t<condition>\n%s\t\t</condition>\n" % cond
    if blink: s += "\t\t<blinking>\n\t\t\t<interval>0.25</interval>\n\t\t\t<condition>\n%s\t\t\t</condition>\n\t\t</blinking>\n" % blink
    return s + "\t</label>\n\n"


def xml():
    burner = ("\t\t\t<or>\n" + "".join("\t\t\t\t<greater-than> <property>/fdm/jsbsim/fcs/burner-pos-%d</property> <value>0.05</value> </greater-than>\n" % i
                                      for i in (0, 1)) + "\t\t\t</or>\n")
    low = "\t\t\t<less-than> <property>/position/altitude-agl-ft</property> <value>5000</value> </less-than>\n"
    gear = "\t\t\t<greater-than> <property>/gear/gear[0]/position-norm</property> <value>0.5</value> </greater-than>\n"
    overg = ("\t\t\t\t<less-than> <property>/accelerations/pilot/z-accel-fps_sec</property> <value>-283.1</value> </less-than>\n")
    s = """<?xml version="1.0"?>
<!-- Cosmic Industries F-22 HUD (Dec 10 2026), written by f22/tools/hud.py. See that file for what it shows and why. -->
<PropertyList>
\t<name>F-22 HUD (Cosmic)</name>
\t<enable3d>true</enable3d>

\t<ladder>
\t\t<name>Pitch ladder and flight path marker</name>
\t\t<type>pitch</type>
\t\t<x>-70</x>
\t\t<y>-100</y>
\t\t<width>140</width>
\t\t<height>200</height>
\t\t<roll-input> <property>/orientation/roll-deg</property> </roll-input>
\t\t<pitch-input> <property>/orientation/pitch-deg</property> </pitch-input>
\t\t<compression-factor>11</compression-factor>
\t\t<display-span>25.0</display-span>
\t\t<divisions>5.0</divisions>
\t\t<screen-hole>40</screen-hole>
\t\t<zero-bar-overlength>40</zero-bar-overlength>
\t\t<tick-length>5</tick-length>
\t\t<enable-dive-bar-angle>true</enable-dive-bar-angle>
\t\t<lbl-pos>0</lbl-pos>
\t\t<glide-slope>0.0</glide-slope>
\t\t<enable-dynamic-origin>true</enable-dynamic-origin>
\t\t<enable-zenith>true</enable-zenith>
\t\t<enable-nadir>true</enable-nadir>
\t\t<enable-fuselage-ref-line>false</enable-fuselage-ref-line>
\t\t<enable-target-spot>false</enable-target-spot>
\t\t<enable-target-markers>false</enable-target-markers>
\t\t<enable-velocity-vector>true</enable-velocity-vector>
\t\t<enable-drift-marker>false</enable-drift-marker>
\t\t<enable-alpha-bracket>false</enable-alpha-bracket>
\t\t<enable-energy-marker>false</enable-energy-marker>
\t\t<enable-climb-dive-marker>false</enable-climb-dive-marker>
\t\t<enable-glide-slope-marker>false</enable-glide-slope-marker>
\t\t<enable-energy-worm>false</enable-energy-worm>
\t\t<enable-waypoint-marker>false</enable-waypoint-marker>
\t</ladder>

\t<tape>
\t\t<name>Heading</name>
\t\t<input> <property>/orientation/heading-deg</property> <factor>0.1</factor> </input>
\t\t<x>-80</x>
\t\t<y>150</y>
\t\t<width>160</width>
\t\t<height>24</height>
\t\t<display-span>3.0</display-span>
\t\t<modulo>36</modulo>
\t\t<option>top</option>
\t\t<label-gap-width>20</label-gap-width>
\t\t<major-divisions>1</major-divisions>
\t\t<minor-divisions>0.5</minor-divisions>
""" + tape_flags() + """\t\t<marker-offset>0.0</marker-offset>
\t\t<enable-pointer>true</enable-pointer>
\t\t<pointer-type>fixed</pointer-type>
\t\t<tick-type>line</tick-type>
\t\t<tick-length>variable</tick-length>
\t</tape>

"""
    s += label("Heading readout", -9, 176, "%03.0f", "/orientation/heading-deg", box=True, w=18, h=10)
    s += label("Airspeed (KCAS)", -150, -5, "%4.0f", "/velocities/airspeed-kt", box=True, w=36, h=12)
    s += label("Mach", -150, -25, "M %4.2f", "/velocities/mach", w=36)
    s += label("g", -150, -40, "G %4.1f", "/accelerations/pilot/z-accel-fps_sec", factor="-0.03108095", w=36, blink=overg)
    s += label("Angle of attack", -150, -55, "AOA %4.1f", "/orientation/alpha-deg", w=36)
    s += label("Altitude", 150, -5, "%5.0f", "/position/altitude-ft", box=True, w=40, h=12)
    s += label("Vertical speed", 150, -25, "%+5.0f", "/velocities/vertical-speed-fps", factor="60", w=40)
    s += label("Radar altitude", 150, -40, "R %4.0f", "/position/altitude-agl-ft", w=40, cond=low)
    s += label("Afterburner", -150, 20, "AB", cond=burner, w=36)
    s += label("Gear down", 0, -130, "GEAR", cond=gear, w=30)
    return s + "</PropertyList>\n"


HUD_SET = """\t<hud>
\t\t<!-- Cosmic Dec 10 2026: the F-22's own HUD (Hud/F-22-cosmic-hud.xml, from f22/tools/hud.py). Press h to show it. -->
\t\t<path n="1">%s/Hud/F-22-cosmic-hud.xml</path>
\t\t<visibility n="1">false</visibility>
\t\t<palette>
\t\t\t<color n="0">
\t\t\t\t<alpha type="float">1</alpha>
\t\t\t\t<antialiased type="bool">true</antialiased>
\t\t\t\t<brightness type="float">1</brightness>
\t\t\t\t<transparent type="bool">true</transparent>
\t\t\t\t<red type="float">0.38</red>
\t\t\t\t<green type="float">1.0</green>
\t\t\t\t<blue type="float">0.22</blue>
\t\t\t</color>
\t\t</palette>
\t</hud>
"""
