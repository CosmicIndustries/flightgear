#!/usr/bin/env python3
"""Build f22-cosmic.xml from JSBSim's own f22.xml (Brian Mills, GPL) and fit it to the
FGAddon F-22 3D model (model origin = VRP; model x aft, z up, metres).
Every change is a checked string replacement, so a mismatch stops the build.
Usage: make_fdm.py <jsbsim f22.xml> <out.xml> <jsbsim F119-PW-1.xml> <out engine.xml>"""
import sys

src, out, esrc, eout = sys.argv[1:5]
# Burner thrust at Mach 2.2/2.4, 40,000 ft. Was 0.74/0.79, tuned while the test's altitude hold couldn't hold
# level past Mach 2 (the pitch loop shook at high dynamic pressure and the jet zoomed); with that fixed
# (Dec 10 2026) the jet holds 40,000 ft and these give Mach 2.25 level, the reported figure.
AUG22, AUG24 = (sys.argv[5:7] + ["0.6300", "0.6900"])[:2] if len(sys.argv) > 5 else ("0.6300", "0.6900")
s = open(src).read()
IN = 39.3701  # inches per metre

# Model reference (from the FGAddon mesh, Dec 2026): main wheel bottom x 2.287, z -2.582;
# nose wheel bottom x -3.485, z -2.589; main wheel centres lat +-1.68; pilot view -5.25, +0.49.
# JSBSim f22 mains are at x 468.8, z -89.3 in -> VRP that puts them on the drawn main wheels:
VRP_X = 468.8 - 2.287 * IN          # 378.76
VRP_Z = -89.3 - (-2.582 * IN)       # 12.35
mx = lambda x_m: round(x_m * IN + VRP_X, 1)   # model metres -> structural inches
mz = lambda z_m: round(z_m * IN + VRP_Z, 1)


def rep(old, new, count=1):
    global s
    n = s.count(old)
    if n != count:
        sys.exit("expected %d of %r, found %d" % (count, old[:80], n))
    s = s.replace(old, new)


rep('<description>Models an F-22A Raptor</description>',
    '<description>Models an F-22A Raptor. Cosmic Industries fit (Dec 2026) of JSBSim f22.xml to the '
    'FGAddon Lockheed-Martin-FA-22A-Raptor 3D model: VRP, wheel points, eyepoint, tail-strike points, '
    'USAF fact-sheet weights, gear-up throttle override limited to post-stall.</description>')

# VRP and eyepoint
rep('''        <location name="VRP" unit="IN">
            <x> 100 </x>
            <y> 0 </y>
            <z> 0 </z>''', '''        <location name="VRP" unit="IN">
            <x> %.2f </x>
            <y> 0 </y>
            <z> %.2f </z>''' % (VRP_X, VRP_Z))
rep('''        <location name="EYEPOINT" unit="IN">
            <x> 148.8 </x>
            <y> 0 </y>
            <z> 38 </z>''', '''        <location name="EYEPOINT" unit="IN">
            <x> %s </x>
            <y> 0 </y>
            <z> %s </z>''' % (mx(-5.25), mz(0.49)))

# USAF fact sheet: empty 43,340 lb
rep('<emptywt unit="LBS"> 43430 </emptywt>', '<emptywt unit="LBS"> 43340 </emptywt>')
rep('''                <x> 148.8 </x>
                <y> 0 </y>
                <z> 20 </z>''', '''                <x> %s </x>
                <y> 0 </y>
                <z> %s </z>''' % (mx(-5.25), mz(0.0)))

# Nose gear onto the drawn nose wheel (was 3.7 m too far forward); carries ~10% of weight now.
rep('''                <x> 96.7 </x>
                <y> 0 </y>
                <z> -89.3 </z>''', '''                <x> %s </x>
                <y> 0 </y>
                <z> %s </z>''' % (mx(-3.485), mz(-2.589)))
rep('<spring_coeff unit="LBS/FT"> 18603.4 </spring_coeff>', '<spring_coeff unit="LBS/FT"> 30000 </spring_coeff>')
rep('<damping_coeff unit="LBS/FT/SEC"> 6201.1 </damping_coeff>', '<damping_coeff unit="LBS/FT/SEC"> 9000 </damping_coeff>')
rep('<max_steer unit="DEG"> 80 </max_steer>', '<max_steer unit="DEG"> 40 </max_steer>')
# Main track onto the drawn wheels (+-1.68 m)
rep('<y> -48 </y>', '<y> %s </y>' % round(-1.68 * IN, 1))
rep('<y> 48 </y>', '<y> %s </y>' % round(1.68 * IN, 1))

# Tail-strike and belly points (STRUCTURE contacts), from the mesh's lowest points.
pts = [("NOSE_TIP", -9.40, 0, -0.73), ("STAB_TIP_L", 9.40, -3.0, -0.48), ("STAB_TIP_R", 9.40, 3.0, -0.48),
       ("AFT_FUSELAGE", 8.70, 0, -0.48), ("NOZZLE_LOWER", 7.30, 0, -1.19), ("BELLY_MID", 0.0, 0, -1.70),
       ("WINGTIP_L", 3.9, -6.78, -0.62), ("WINGTIP_R", 3.9, 6.78, -0.62)]
xml = ""
for n, x, y, z in pts:
    xml += '''        <contact type="STRUCTURE" name="%s">
            <location unit="IN"> <x> %s </x> <y> %s </y> <z> %s </z> </location>
            <static_friction> 1 </static_friction>
            <dynamic_friction> 1 </dynamic_friction>
            <spring_coeff unit="LBS/FT"> 80000 </spring_coeff>
            <damping_coeff unit="LBS/FT/SEC"> 20000 </damping_coeff>
        </contact>
''' % (n, mx(x), round(y * IN, 1), mz(z))
rep('    </ground_reactions>', xml + '    </ground_reactions>')

# Nozzles at the drawn nozzle exits (x 7.3 m, z -0.72 m, lat +-0.62 m)
rep('''                    <x> 684.131 </x>
                    <y>-20 </y>
                    <z> 0 </z>''', '''                    <x> %s </x>
                    <y> %s </y>
                    <z> %s </z>''' % (mx(7.3), round(-0.62 * IN, 1), mz(-0.72)))
rep('''                    <x> 684.131 </x>
                    <y> 20 </y>
                    <z> 0 </z>''', '''                    <x> %s </x>
                    <y> %s </y>
                    <z> %s </z>''' % (mx(7.3), round(0.62 * IN, 1), mz(-0.72)))

# Own engine file, so the original package's F119-PW-1.xml stays as it was
rep('<engine file="F119-PW-1">', '<engine file="F119-PW-100-cosmic">', 2)

# USAF fact sheet: 18,000 lb internal fuel
rep('<capacity unit="LBS"> 9350 </capacity>', '<capacity unit="LBS"> 9000 </capacity>', 2)
rep('<contents unit="LBS"> 9350 </contents>', '<contents unit="LBS"> 9000 </contents>', 2)

# Gear-up throttle override: keep it only for post-stall (alpha >= 30 deg). The original
# forced 55-85% throttle at low speed and low alpha whenever the gear read "up".
rep('''                               0    0.85   0.9    0.98   1     1
                              50    0.8    0.85   0.95   1     1
                              60    0.75   0.65   0.93   1     1
                              70    0.7    0.55   0.9    0.98  1
                              80    0.65   0.5    0.85   0.98  1
                              90    0.6    0.7    0.8    0.95  1
                             100    0.55   0.65   0.75   0.85  1
                             110    0.4    0.5    0.6    0.65  1
                             120    0.2    0.3    0.35   0.35  1
                             130    0.1    0.2    0.25   0.25  0.5
                            1000    0.1    0.1    0.2    0.25  0.5''',
    '''                               0    0      0      0.98   1     1
                              50    0      0      0.95   1     1
                              60    0      0      0.93   1     1
                              70    0      0      0.9    0.98  1
                              80    0      0      0.85   0.98  1
                              90    0      0      0.8    0.95  1
                             100    0      0      0.75   0.85  1
                             110    0      0      0.6    0.65  1
                             120    0      0      0.35   0.35  1
                             130    0      0      0.25   0.25  0.5
                            1000    0      0      0.2    0.25  0.5''')

# Zero-lag entries freeze JSBSim 1.2+/1.3 actuators at 0 (the stabilators, ailerons, rudders and
# thrust vectoring never moved, so the jet departed hands-off). A missing <lag> means no lag.
import re
n_before = len(re.findall(r"\n\s*<lag>\s*0(\.0+)?\s*</lag>", s))
if n_before != 4: sys.exit("expected 4 zero lags, found %d" % n_before)
s = re.sub(r"\n\s*<lag>\s*0(\.0+)?\s*</lag>", "", s)

# Afterburner light-off (Cosmic, Dec 2026). The last 3% of throttle travel is the burner detent: below it
# the engine runs dry, in it the burner is requested. The burner lights only once the core is at full dry
# power (N2 97%), then builds over about 1.7 s, and goes out within a quarter second when the throttle comes
# back. The engine uses JSBSim's method 2 (throttle above 1.0 = burner). Before this the burner snapped to
# full thrust the instant the throttle reached 99%. The TVC gain cut follows the burner, not full dry power.
rep("""                <test logic="AND" value="0.6">
                    fcs/throttle-pos-norm ge 0.99""", """                <test logic="AND" value="0.6">
                    fcs/throttle-pos-norm ge 1.05""")
for i, (g, summ) in enumerate((("fcs/throttle1", "fcs/t1-summer"), ("fcs/throttle2", "fcs/t2-summer"))):
    idx = "" if i == 0 else "[1]"
    old = re.search(r'            <pure_gain name="%s">.*?</pure_gain>\n' % g, s, re.S).group(0)
    new = f"""            <pure_gain name="{g}">
                <input>{summ}</input>
                <gain>1.001</gain>
                <clipto> <min>0</min> <max>1</max> </clipto>
            </pure_gain>

            <!-- Afterburner light-off (Cosmic, Dec 2026): dry below the last 3% of throttle travel, burner
                 in it once N2 reaches 97%; builds over about 1.7 s, out within a quarter second. -->
            <fcs_function name="fcs/throttle-dry-{i}">
                <function> <min> <value>1</value> <quotient> <property>{g}</property> <value>0.97</value> </quotient> </min> </function>
            </fcs_function>
            <switch name="fcs/burner-request-{i}">
                <default value="0"/>
                <test logic="AND" value="1">
                    {g} GE 0.98
                    propulsion/engine[{i}]/n2 GE 97
                </test>
            </switch>
            <actuator name="fcs/burner-pos-{i}">
                <input>fcs/burner-request-{i}</input>
                <rate_limit sense="incr">0.6</rate_limit>
                <rate_limit sense="decr">4</rate_limit>
            </actuator>
            <summer name="fcs/throttle-out-{i}">
                <input>fcs/throttle-dry-{i}</input>
                <input>fcs/burner-pos-{i}</input>
                <output>fcs/throttle-pos-norm{idx}</output>
            </summer>
"""
    rep(old, new)

open(out, "w").write(s)

# Engine: USAF fact sheet "35,000-pound class"; dry 26,000 lbf is a reported figure (estimate).
e = open(esrc).read()
for a, b in (("<milthrust>   26950.0 </milthrust>", "<milthrust>   26000.0 </milthrust>"),
             ("<maxthrust>   37000.0 </maxthrust>", "<maxthrust>   35000.0 </maxthrust>")):
    if e.count(a) != 1: sys.exit("engine: " + a)
    e = e.replace(a, b)
# Supersonic table tuning (estimates, Dec 2026) so the standalone tests land on the reported
# numbers: dry-power supercruise tops out near Mach 1.8 (reported 1.82) and full burner near
# Mach 2.2 (fact sheet "Mach two class", reported 2.25). The stock tables gave Mach 2.0 dry.
TUNE = [
    ("     1.8   1.6211  1.6290  1.3474  1.0950  0.8774  0.6160  0.3811  0.2096  0.104  0.0",
     "     1.8   1.6211  1.5250  1.2450  0.9890  0.7774  0.5260  0.3211  0.1767  0.087  0.0"),
    ("     2.0   1.6211  1.6000  1.4300  1.1850  0.9500  0.7050  0.4435  0.2420  0.121  0.0",
     "     2.0   1.5000  1.4000  1.1500  0.9200  0.7200  0.4800  0.3000  0.1650  0.080  0.0"),
    ("     2.2   1.6211  1.6000  1.3600  1.1000  0.8600  0.6167  0.4000  0.2050  0.100  0.0",
     "     2.2   1.4000  1.3000  1.0500  0.8400  0.6500  0.4300  0.2700  0.1500  0.070  0.0"),
    ("     2.2    1.9700  1.7745  1.4805  1.3020  0.9555  0.6676  0.4137  0.2275  0.115  0.0",
     "     2.2    1.9700  1.7745  1.4805  1.3020  0.9555  AUG22  0.4137  0.2275  0.115  0.0"),
    ("     2.4    2.0700  1.8900  1.6065  1.4070  1.0500  0.7560  0.4830  0.2657  0.138  0.0",
     "     2.4    2.0700  1.8900  1.6065  1.4070  1.0500  AUG24  0.4830  0.2657  0.138  0.0"),
]
for a, b in TUNE:
    if e.count(a) != 1: sys.exit("engine row: " + a[:30])
    e = e.replace(a, b)
e = e.replace("AUG22", AUG22).replace("AUG24", AUG24)
# Burner method 2 and spool times (Cosmic, Dec 2026): idle to full dry power in about 4 s, back in about
# 4.5 s, the public figure for this class of fighter engine. Slow near idle, quick near the top, slower in
# thin air. JSBSim's default spooled the F119 down from full power in about 0.4 s. 70.15 = 47% of N2 span
# (idle 53 to 100) x the rate shape's integral, so K = 70.15 / seconds.
if e.count("<augmethod>         1 </augmethod>") != 1: sys.exit("engine: augmethod")
e = e.replace("<augmethod>         1 </augmethod>", "<augmethod>         2 </augmethod>")
def spool(name, sec):
    return "\n".join(['  <function name="%s">' % name,
        '   <quotient> <value>%.3f</value> <sum> <value>1</value>' % (70.15 / sec),
        '     <product> <value>3</value> <pow> <difference> <value>1</value> <min> <value>1</value> <sum>',
        '       <quotient> <difference> <property>propulsion/engine[#]/n2</property> <value>53</value> </difference> <value>47</value> </quotient>',
        '       <value>0.1</value> </sum> </min> </difference> <value>3</value> </pow> </product>',
        '     <difference> <value>1</value> <property>atmosphere/sigma</property> </difference> </sum> </quotient>',
        '  </function>'])
e = e.replace("</turbine_engine>", "\n".join(spool(n, t) for n, t in (("N1SpoolUp", 4.0), ("N2SpoolUp", 4.0),
              ("N1SpoolDown", 4.5), ("N2SpoolDown", 4.5))) + "\n</turbine_engine>")
open(eout, "w").write(e)
print("VRP x %.2f z %.2f in; nose %s, mains x 468.8 y +-%s" % (VRP_X, VRP_Z, mx(-3.485), round(1.68 * IN, 1)))
