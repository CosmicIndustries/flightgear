#!/usr/bin/env python3
"""Round 3 spec patch for the four Cosmic YASim planes, applied to the installed files in place.
- trim authority: elevator trim +-0.55 of full elevator (YASim solves the approach trim with this axis, and
  needs 0.41-0.48 here, so +-0.30 broke the solution), aileron/rudder trim +-0.15 (were full authority)
- Air Tractors: flap detents 0/10/20/30 deg, hopper spray and dump (ag.nas), J key toggles dump,
  mixture lever drives the condition lever
Usage: spec_patch.py AIRCRAFT_ROOT NASAL_SRC"""
import os, re, sys, shutil
root, nas = sys.argv[1], sys.argv[2]
PLANES = {"Cosmic-Decathlon": ("decathlon", 0.55, False), "Cosmic-Citabria": ("citabria", 0.55, False),
          "Cosmic-AT502B": ("at502b", 0.55, True), "Cosmic-AT802": ("at802", 0.55, True)}

def trim_line(axis, lim, extra):
    return '<control-input axis="/controls/flight/%s" control="FLAP%s"%s src0="-1" src1="1" dst0="%g" dst1="%g"/>' % (
        axis, extra[0], extra[1], -lim, lim)

for folder, (ac, et, ag) in PLANES.items():
    d = os.path.join(root, folder)
    y = os.path.join(d, ac + "-yasim.xml")
    if not os.path.exists(y):
        continue
    t = open(y).read()
    n0 = t
    t = re.sub(r'<control-input axis="/controls/flight/elevator-trim" control="FLAP0"[^/]*/>',
               trim_line("elevator-trim", et, ("0", "")), t)
    t = re.sub(r'<control-input axis="/controls/flight/aileron-trim" control="FLAP1" split="true"[^/]*/>',
               trim_line("aileron-trim", 0.15, ("1", ' split="true"')), t)
    t = re.sub(r'<control-input axis="/controls/flight/rudder-trim" control="FLAP0" invert="true"[^/]*/>',
               trim_line("rudder-trim", 0.15, ("0", ' invert="true"')), t)
    assert t.count("dst0=") >= 4, folder
    if t != n0:
        open(y, "w").write(t)
        print("trim scaled", y)
    if not ag:
        continue
    s = os.path.join(d, ac + "-set.xml")
    t = open(s).read()
    if "<flaps>" not in t:
        flaps = ("\t\t<flaps>\n" + "".join("\t\t\t<setting>%s</setting>\n" % v for v in ("0", "0.333", "0.667", "1")) +
                 "\t\t</flaps>\n")
        assert t.count("\t</sim>") == 1
        t = t.replace("\t</sim>", flaps + "\t</sim>")
    if "cosmic_ag" not in t:
        block = """	<nasal>
		<cosmic_ag>
			<file>Aircraft/%s/Nasal/ag.nas</file>
		</cosmic_ag>
	</nasal>
	<input>
		<keyboard>
			<key n="74">
				<name>J</name>
				<desc>Hopper dump on/off</desc>
				<binding>
					<command>property-toggle</command>
					<property>/controls/ag/dump</property>
				</binding>
			</key>
		</keyboard>
	</input>
""" % folder
        assert "<nasal>" not in t and "<input>" not in t and t.count("</PropertyList>") == 1
        t = t.replace("</PropertyList>", block + "</PropertyList>")
    open(s, "w").write(t)
    os.makedirs(os.path.join(d, "Nasal"), exist_ok=True)
    shutil.copy(nas, os.path.join(d, "Nasal", "ag.nas"))
    print("ag systems", s)
