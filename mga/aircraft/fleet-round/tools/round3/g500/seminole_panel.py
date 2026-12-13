#!/usr/bin/env python3
"""Round 3: MGA's G500 panel on the Seminole (PA44-180). Edits only the Cosmic model Models/PA44-180.xml in the
SenecaII package and adds Models/Cosmic-G500/g500.xml there. Usage: seminole_panel.py SENECA_DIR SRC_DIR"""
import os, shutil, sys
sd, src = sys.argv[1], sys.argv[2]
m = os.path.join(sd, "Models", "PA44-180.xml")
t = open(m).read()
if "CosmicG500" not in t:
    frag = open(os.path.join(src, "seminole-panel.xmlfrag")).read()
    assert t.count("</PropertyList>") == 1 and '<model n="61">' not in t
    t = t.replace("</PropertyList>", frag + "\n</PropertyList>")
    open(m, "w").write(t)
    print("panel overrides added to", m)
d = os.path.join(sd, "Models", "Cosmic-G500")
os.makedirs(d, exist_ok=True)
shutil.copy(os.path.join(src, "g500.xml"), os.path.join(d, "g500.xml"))
shutil.copy(os.path.join(src, "g500-seminole.xml"), os.path.join(d, "g500-seminole.xml"))
print("installed", d)

# FlightGear runs no <nasal> in sub-models, so the FG1000 is started from the set file (glass.nas)
s = os.path.join(sd, "PA44-180-set.xml")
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
			<file>Aircraft/SenecaII/Models/Cosmic-G500/glass.nas</file>
		</cosmic_glass>
	</nasal>

</PropertyList>""")
    open(s, "w").write(t)
    print("FG1000 start-up (glass.nas) added to", s)
shutil.copy(os.path.join(src, "glass.nas"), os.path.join(d, "glass.nas"))
