#!/usr/bin/env python3
"""Round 3: MGA's G500 NXi panel on the Arrow (PA28R-201). Edits only the Cosmic files in the PA28 package:
Models/PA28R-201.xml (panel overrides), PA28R-201-set.xml (G5 standby and GNS530 radios selected), and adds
Models/Cosmic-G500/g500.xml. Usage: arrow_panel.py PA28_DIR SRC_DIR"""
import os, shutil, sys
pa, src = sys.argv[1], sys.argv[2]
m = os.path.join(pa, "Models", "PA28R-201.xml")
t = open(m).read()
if "CosmicG500" not in t:
    frag = open(os.path.join(src, "arrow-panel.xmlfrag")).read()
    assert t.count("</PropertyList>") == 1
    t = t.replace("</PropertyList>", frag + "\n</PropertyList>")
    open(m, "w").write(t)
    print("panel overrides added to", m)
s = os.path.join(pa, "PA28R-201-set.xml")
t = open(s).read()
if "<options>" not in t:
    opt = """	<options>
		<attitude-indicator type="string">Garmin G5</attitude-indicator>
		<radio-setup type="string">GNS530</radio-setup>
	</options>

"""
    assert t.count("</PropertyList>") == 1
    t = t.replace("</PropertyList>", opt + "</PropertyList>")
    open(s, "w").write(t)
    print("G5 standby and GNS530 selected in", s)
d = os.path.join(pa, "Models", "Cosmic-G500")
os.makedirs(d, exist_ok=True)
shutil.copy(os.path.join(src, "g500.xml"), os.path.join(d, "g500.xml"))
print("installed", d)

# FlightGear runs no <nasal> in sub-models, so the FG1000 is started from the set file (glass.nas)
s = os.path.join(pa, "PA28R-201-set.xml")
t = open(s).read()
if "cosmic_glass" not in t:
    assert t.count("</PropertyList>") == 1
    t = t.replace("</PropertyList>", """	<cosmic>
		<glass>
			<mfd type="bool">false</mfd>
		</glass>
	</cosmic>
	<nasal>
		<cosmic_glass>
			<file>Aircraft/PA28/Models/Cosmic-G500/glass.nas</file>
		</cosmic_glass>
	</nasal>

</PropertyList>""")
    open(s, "w").write(t)
    print("FG1000 start-up (glass.nas) added to", s)
shutil.copy(os.path.join(src, "glass.nas"), os.path.join(d, "glass.nas"))
