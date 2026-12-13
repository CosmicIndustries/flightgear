#!/usr/bin/env python3
"""Build the Cessna 337 Skymaster UVJ (universal-joint tail booms) beside the stock
Cessna337 package. Reads the stock files, never writes them.

Usage: build_uvj.py CESSNA337_DIR OUT_DIR
Writes into OUT_DIR (same layout as the aircraft folder):
  Cessna337-UVJ-set.xml, Cessna337-UVJ-JSBSim.xml, Systems/uvjoint.xml,
  Models/Cessna337-UVJ.xml, Models/Cessna337_Skymaster-UVJ.ac
"""
import math, os, re, shutil, sys

HERE = os.path.dirname(os.path.abspath(__file__))
JX = float(os.environ.get("UVJ_JOINT_X", "2.20"))   # joint station, model x (aft), m
JY, JZ = 1.525, 0.55                # boom centreline (y right, z up), m
STAB_ARM = 5.12 - JX                # joint to stab/elevator centre, m
BOOMS = ("ColaDER", "ColaIZQ")


# ---------------------------------------------------------------- AC split
def count_surfaces_crossing_joint(surfaces, vertex_x, joint_x=JX):
    """Count faces with vertices on both sides of the UV-joint plane."""
    return sum(
        1 for _surface, refs in surfaces
        if refs and min(vertex_x[index] for index in refs) < joint_x
        < max(vertex_x[index] for index in refs)
    )


def split_ac(src, dst):
    """Split each boom into _fwd (stays on the wing) and _aft (moves) at x = JX.
    A surface goes aft when its mean vertex x is aft of the joint."""
    L = open(src, errors="replace").read().split("\n")
    out, i, added = [], 0, 0
    while i < len(L):
        if L[i].startswith("OBJECT poly"):
            j = i + 1
            name = None
            while not L[j].startswith("numvert"):
                if L[j].startswith("name"):
                    name = L[j].split(None, 1)[1].strip().strip('"')
                j += 1
            if name not in BOOMS:
                out.append(L[i]); i += 1; continue
            head = L[i:j]
            nv = int(L[j].split()[1])
            verts = L[j + 1:j + 1 + nv]
            k = j + 1 + nv
            assert L[k].startswith("numsurf"), L[k]
            ns = int(L[k].split()[1]); k += 1
            surfs = []
            for _ in range(ns):
                s = []
                while not L[k].startswith("refs"):
                    s.append(L[k]); k += 1
                nr = int(L[k].split()[1])
                s.append(L[k]); s.extend(L[k + 1:k + 1 + nr])
                refs = [int(r.split()[0]) for r in L[k + 1:k + 1 + nr]]
                k += 1 + nr
                surfs.append((s, refs))
            assert L[k].startswith("kids"), L[k]
            vx = [float(v.split()[0]) for v in verts]
            fwd = [s for s, r in surfs if sum(vx[t] for t in r) / len(r) <= JX]
            aft = [s for s, r in surfs if sum(vx[t] for t in r) / len(r) > JX]
            straddling = count_surfaces_crossing_joint(surfs, vx)
            print("  %s verts: %d" % (name, nv))
            if straddling:
                print("  WARNING: %d surfaces cross joint x=%.3f m; assigned whole by centroid, not clipped"
                      % (straddling, JX))
            for suffix, part in (("_fwd", fwd), ("_aft", aft)):
                # keep only the vertices this part uses, renumbered
                used = sorted({int(l.split()[0]) for s in part for l in s[s.index(next(x for x in s if x.startswith("refs"))) + 1:]})
                remap = {o: n for n, o in enumerate(used)}
                for h in head:
                    out.append('name "%s%s"' % (name, suffix) if h.startswith("name") else h)
                out.append("numvert %d" % len(used)); out.extend(verts[o] for o in used)
                out.append("numsurf %d" % len(part))
                for s in part:
                    r = next(i for i, x in enumerate(s) if x.startswith("refs"))
                    out.extend(s[:r + 1])
                    for l in s[r + 1:]:
                        t = l.split()
                        out.append(" ".join([str(remap[int(t[0])])] + t[1:]))
                out.append("kids 0")
            print("split %s: %d surfaces fwd, %d aft" % (name, len(fwd), len(aft)))
            added += 1
            i = k + 1
            continue
        out.append(L[i]); i += 1
    for n, line in enumerate(out):          # world kids count
        if line.startswith("kids"):
            out[n] = "kids %d" % (int(line.split()[1]) + added)
            break
    open(dst, "w").write("\n".join(out))


# ---------------------------------------------------------------- model XML
def rot(objs, prop, factor, cx, cy, cz, ax, ay, az, comment):
    o = "".join("    <object-name>%s</object-name>\n" % n for n in objs)
    return ("  <!-- %s -->\n  <animation>\n    <type>rotate</type>\n%s"
            "    <property>%s</property>\n    <factor>%g</factor>\n"
            "    <center><x-m>%g</x-m><y-m>%g</y-m><z-m>%g</z-m></center>\n"
            "    <axis><x>%g</x><y>%g</y><z>%g</z></axis>\n  </animation>\n"
            % (comment, o, prop, factor, cx, cy, cz, ax, ay, az))


def trans(objs, prop, table, ax, ay, az, comment):
    o = "".join("    <object-name>%s</object-name>\n" % n for n in objs)
    ent = "".join("      <entry><ind>%d</ind><dep>%.4f</dep></entry>\n" % (d, table(math.radians(d)))
                  for d in range(-20, 21, 5))
    return ("  <!-- %s -->\n  <animation>\n    <type>translate</type>\n%s"
            "    <property>%s</property>\n    <interpolation>\n%s    </interpolation>\n"
            "    <axis><x>%g</x><y>%g</y><z>%g</z></axis>\n  </animation>\n"
            % (comment, o, prop, ent, ax, ay, az))


RIGHT = ["ColaDER_aft", "TimonDER", "AntiestaticaTimonDER", "LuzNAV_Timon", "UVJNavBack"]
LEFT = ["ColaIZQ_aft", "TimonIZQ", "AntiestaticaTimonIZQ"]
STAB = ["EstabH", "Elevador_01", "Elevador_02"]


def build_model(src, dst):
    x = open(src).read()
    x = x.replace("<path>Cessna337_Skymaster.ac</path>", "<path>Cessna337_Skymaster-UVJ.ac</path>", 1)
    for b in BOOMS:
        x = x.replace("<object-name>%s</object-name>" % b,
                      "<object-name>%s_fwd</object-name>\n\t\t<object-name>%s_aft</object-name>" % (b, b))
    x = x.replace("<path>Aircraft/Cessna337/Models/Lights/NavBack.xml</path>",
                  "<name>UVJNavBack</name>\n    <path>Aircraft/Cessna337/Models/Lights/NavBack.xml</path>", 1)
    Y = "fdm/jsbsim/uvjoint/yaw-deg"
    P = "fdm/jsbsim/uvjoint/pitch-deg"
    a = "\n  <!-- ===== Cosmic Industries UV joint in the tail booms ===== -->\n"
    a += rot(RIGHT, Y, 1, JX, JY, JZ, 0, 0, 1, "right boom + fin yaw about its own joint")
    a += rot(LEFT, Y, 1, JX, -JY, JZ, 0, 0, 1, "left boom + fin yaw about its own joint")
    a += trans(STAB, Y, lambda r: STAB_ARM * math.sin(r), 0, 1, 0,
               "parallelogram: stab slides sideways, stays square")
    a += trans(STAB, Y, lambda r: -STAB_ARM * (1 - math.cos(r)), 1, 0, 0,
               "parallelogram: stab comes forward a little")
    a += rot(RIGHT + LEFT + STAB, P, -1, JX, 0, JZ, 0, 1, 0,
             "whole tail pitches about the joint axis (+ = tail up)")
    i = x.rindex("</PropertyList>")
    open(dst, "w").write(x[:i] + a + "\n" + x[i:])


# ---------------------------------------------------------------- FDM
AERO = {
 "LIFT": """
    <function name="aero/force/uvj-dLift">
      <description>UV joint: change in tail lift</description>
      <property>uvjoint/htail-dL-lbs</property>
    </function>
""",
 "DRAG": """
    <function name="aero/force/uvj-dDrag">
      <description>UV joint: change in tail drag</description>
      <product>
        <property>aero/qbar-psf</property>
        <sum>
          <product><value>28.99</value><property>uvjoint/htail-dCD</property></product>
          <product><value>19.12</value><property>uvjoint/vtail-dCD</property></product>
        </sum>
      </product>
    </function>
""",
 "SIDE": """
    <function name="aero/force/uvj-dSide">
      <description>UV joint: fin side force (+ right)</description>
      <product><value>-1</value><property>uvjoint/vtail-dF-lbs</property></product>
    </function>
""",
 "ROLL": """
    <function name="aero/moment/uvj-dRoll">
      <description>UV joint: fin side force acting above the CG</description>
      <product>
        <value>-1</value>
        <property>uvjoint/vtail-dF-lbs</property>
        <property>uvjoint/fin-height-ft</property>
      </product>
    </function>
""",
 "PITCH": """
    <function name="aero/moment/uvj-dPitch">
      <description>UV joint: tail load times tail arm</description>
      <product>
        <value>-15.47</value>
        <property>uvjoint/htail-dL-lbs</property>
        <cos><property>uvjoint/pitch-rad</property></cos>
      </product>
    </function>
    <function name="aero/moment/uvj-pitch-reaction">
      <description>UV joint: reaction of the tail mass being swung about the joint</description>
      <product><value>-1</value><property>uvjoint/inertia-slugft2</property><property>uvjoint/pitch-accel-rps2</property></product>
    </function>
""",
 "YAW": """
    <function name="aero/moment/uvj-dYaw">
      <description>UV joint: fin load times fin arm</description>
      <product>
        <value>14.88</value>
        <property>uvjoint/vtail-dF-lbs</property>
        <cos><property>uvjoint/yaw-rad</property></cos>
      </product>
    </function>
    <function name="aero/moment/uvj-yaw-reaction">
      <description>UV joint: reaction of the tail mass being swung about the joint</description>
      <product><value>-1</value><property>uvjoint/inertia-slugft2</property><property>uvjoint/yaw-accel-rps2</property></product>
    </function>
""",
}


def build_fdm(src, dst):
    x = open(src).read()
    x = x.replace('<fdm_config name="Cessna _337"', '<fdm_config name="Cessna 337 UVJ"', 1)
    x = x.replace("</flight_control>", "</flight_control>\n\n<system file=\"uvjoint\"/>\n", 1)
    for ax, body in AERO.items():
        m = re.search(r'<axis name="%s">(.*?)</axis>' % ax, x, re.S)
        assert m, ax
        x = x[:m.end() - len("</axis>")] + body + "  " + x[m.end() - len("</axis>"):]
    open(dst, "w").write(x)


def main():
    c337, out = sys.argv[1], sys.argv[2]
    os.makedirs(os.path.join(out, "Models"), exist_ok=True)
    os.makedirs(os.path.join(out, "Systems"), exist_ok=True)
    split_ac(os.path.join(c337, "Models/Cessna337_Skymaster.ac"),
             os.path.join(out, "Models/Cessna337_Skymaster-UVJ.ac"))
    build_model(os.path.join(c337, "Models/Cessna337.xml"), os.path.join(out, "Models/Cessna337-UVJ.xml"))
    build_fdm(os.path.join(c337, "Cessna337-JSBSim.xml"), os.path.join(out, "Cessna337-UVJ-JSBSim.xml"))
    shutil.copy(os.path.join(HERE, "Cessna337-UVJ-set.xml"), out)
    shutil.copy(os.path.join(HERE, "Systems/uvjoint.xml"), os.path.join(out, "Systems"))
    print("built into", out)


if __name__ == "__main__":
    main()
