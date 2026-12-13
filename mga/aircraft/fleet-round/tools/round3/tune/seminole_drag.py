#!/usr/bin/env python3
"""seminole_drag.py DCD: give the PA44-180 FDM (built in round 1 from the Seneca II datcom file) a parasite-drag
correction, a constant drag coefficient DCD (negative = less drag) added in the DRAG axis. Round 3 flight test at
3,800 lb: 139.5 KTAS at 5,050 ft on 71% power, where MGA's packet gives 162 KTAS at 75%. The Seneca's datcom table
has CD 0.036 at zero alpha, high for a Seminole. A constant leaves the alpha-dependent rise (the climb) almost
alone. Re-running replaces the earlier value."""
import re, shutil, sys, time
p = "/home/radxa/.fgfs/Aircraft/SenecaII/PA44-180-jsbsim.xml"
dcd = float(sys.argv[1])
s = open(p).read()
shutil.copy(p, "/home/radxa/cosmic-fleet/round3/backups/PA44-180-jsbsim.xml.%s" % time.strftime("%H%M%S"))
block = '''            <function name="aero/coefficient/CD-cosmic">
                <description>COSMIC: Seminole parasite-drag correction from the round 3 flight tests (Seneca datcom base)</description>
                <product>
                    <property>aero/function/ground-effect-factor-drag</property>
                    <property>aero/qbar-area</property>
                    <value>%.4f</value>
                </product>
            </function>
''' % dcd
if "aero/coefficient/CD-cosmic" in s:
    s = re.sub(r'            <function name="aero/coefficient/CD-cosmic">.*?</function>\n', block, s, count=1, flags=re.S)
else:
    i = s.index('<function name="aero/coefficient/CDDf">')
    i = s.rindex("\n", 0, i) + 1
    s = s[:i] + block + "\n" + s[i:]
open(p, "w").write(s)
print("PA44-180 CD correction %+.4f" % dcd)
