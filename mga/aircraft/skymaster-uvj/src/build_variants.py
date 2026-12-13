#!/usr/bin/env python3
"""Build the Skymaster variant spread, each with and without the UV joint.

Usage: build_variants.py CESSNA337_DIR OUT_DIR
Run after build_uvj.py into the same OUT_DIR (it reads OUT_DIR's UVJ files). For every
variant below it writes
  Cessna337-<id>-set.xml      Cessna337-<id>-JSBSim.xml        (no joint)
  Cessna337-<id>-UVJ-set.xml  Cessna337-<id>-UVJ-JSBSim.xml    (UV-joint tail booms)
plus the engine/propeller files they use, Models/ files for the single-engine
conversions (the removed engine's propeller is hidden), and variants.json (what each
variant changes, used by tests/run_variants.py).

All variants are parameter changes to the same FlightGear Cessna337 flight model
(ALPHA quality): engine power, turbocharging, gear, weights, a STOL lift/drag
increment and a stores drag increment. They are not separately tuned flight models.
Values marked "assumed" in the table had no source found and are estimates.
"""
import json, os, re, sys

# ---- the spread --------------------------------------------------------------------
# engines: (front, rear); each None (removed) or a key of ENGINES
# empty: empty weight in lb, None = keep the stock model's 2,700 lb
# extra: list of (name, lb, x_m, z_m) point masses added
VARIANTS = [
    dict(id="336", desc="Cessna 336 Skymaster (1964): fixed gear, 2 x 195 hp IO-360-A",
         engines=("io360a_195", "io360a_195"), fixed_gear=True, gross=3900),
    dict(id="337C", desc="Cessna 337B-337E Super Skymaster: 2 x 210 hp, 4,400 lb",
         engines=("stock", "stock"), gross=4400),
    dict(id="337G", desc="Cessna 337F-337H / Reims F337 Skymaster: 2 x 210 hp, 4,630 lb",
         engines=("stock", "stock"), gross=4630),
    dict(id="T337", desc="Cessna T337 turbo Skymaster: 2 x 210 hp TSIO-360, 4,630 lb",
         engines=("tsio360_210", "tsio360_210"), gross=4630),
    dict(id="P337", desc="Cessna P337G/H Pressurized Skymaster: 2 x 225 hp TSIO-360-C",
         engines=("tsio360_225", "tsio360_225"), gross=4700, notes=["gross 4,700 lb assumed"]),
    dict(id="FTB337G", desc="Reims FTB337G Milirole: Robertson STOL wing, 4 hardpoints (2 rocket pods)",
         engines=("stock", "stock"), gross=4630, stol=True, stores_cd0=0.006,
         extra=[("Stores: 2 pods + 4 pylons", 260, 0.40, 0.55)],
         notes=["gross 4,630 lb, pod drag and weight assumed"]),
    dict(id="O-2A", desc="Cessna O-2A (337M) forward air control: 4 pylons with rocket pods",
         engines=("stock", "stock"), empty=2848, gross=5400, stores_cd0=0.010,
         extra=[("Stores: 4 pods + 4 pylons", 420, 0.40, 0.55)],
         notes=["pod drag and weight assumed"]),
    dict(id="O-2B", desc="Cessna O-2B psychological operations: loudspeaker array, no pylons",
         engines=("stock", "stock"), empty=2848, gross=5400, stores_cd0=0.003,
         extra=[("Loudspeakers and amplifiers", 180, 0.0, 0.3)],
         notes=["speaker drag and weight assumed; Summit Sentry O2-337 flies like the O-2A here"]),
    dict(id="SA550", desc="Spectrum SA-550: front engine removed, rear PT6A-27 550 shp turboprop",
         engines=(None, "pt6a27_550"), gross=4800, stol=True,
         extra=[("Front IO-360 and propeller removed", -380, -1.95, -0.07),
                ("Conversion structure and nose ballast to the published 2,600 lb empty (location assumed)", 280, -1.5, 0.0)],
         notes=["turboprop modelled as a flat-rated 550 shp shaft with a 2 s spool-up lag (no fuel burn, no altitude lapse)",
                "STOL wing assumed from its FTB337G base; where the extra 280 lb sits is assumed"]),
    dict(id="Stolifter", desc="Conroy Stolifter: front TPE331 turboprop, rear engine removed, STOL",
         engines=("tpe331_575", None), gross=4630, stol=True,
         extra=[("Rear IO-360 and propeller removed", -380, 2.45, 0.29),
                ("TPE331 heavier than the IO-360 it replaces (assumed)", 30, -1.85, -0.07)],
         notes=["575 shp, gross 4,630 lb and the TPE331 weight all assumed",
                "turboprop modelled as a flat-rated shaft with a 2 s spool-up lag (no fuel burn, no altitude lapse)"]),
    dict(id="EEL", desc="Ampaire Electric EEL: 160 kW electric motor in front, IO-360 in back",
         engines=("electric_160kw", "stock"), gross=4630,
         extra=[("Battery pack", 400, 0.3, 0.2)],
         notes=["160 kW from AOPA; battery weight and gross assumed; battery never runs flat here"]),
]

PISTON_NA = """<?xml version="1.0"?>
<!-- %(name)s for the Skymaster variants: the stock Cessna337 IO-360 with %(hp)d hp -->
<piston_engine name="%(name)s">
	<minmp unit="INHG">		   15.0  </minmp>
	<maxmp unit="INHG">		   25.0  </maxmp>
	<displacement unit="IN3"> 360.0  </displacement>
	<bore unit="IN">			4.438</bore>
	<stroke unit="IN">			3.875</stroke>
	<cylinders>					6.0  </cylinders>
	<compression-ratio>			8.5  </compression-ratio>
	<maxhp> 				  %(hp)d.0  </maxhp>
	<cycles>					4.0  </cycles>
	<idlerpm>				  600.0  </idlerpm>
	<maxrpm>				 2500.0  </maxrpm>
	<sparkfaildrop>				0.1  </sparkfaildrop>
	<volumetric-efficiency>		%(ve).3f </volumetric-efficiency>
	<air-intake-impedance-factor>0.45</air-intake-impedance-factor>
	<bsfc>						0.35</bsfc>
%(boost)s</piston_engine>
"""

TURBO = """	<!-- turbocharger: holds rated boost to the rated altitude (wastegate) -->
	<numboostspeeds>1</numboostspeeds>
	<boostoverride>0</boostoverride>
	<ratedboost1>%(boost_psi).1f</ratedboost1>
	<ratedaltitude1>%(rated_alt)d</ratedaltitude1>
	<ratedpower1>%(hp)d</ratedpower1>
	<ratedrpm1>2500</ratedrpm1>
"""

ELECTRIC = """<?xml version="1.0"?>
<!-- %(name)s: constant shaft power (an electric motor, or a flat-rated turboprop
     approximated as one: no spool-up, no altitude lapse, no fuel burn) -->
<electric_engine name="%(name)s">
  <power unit="WATTS"> %(watts)d </power>
</electric_engine>
"""

# key: (kind, file, params, prop file)
ENGINES = {
    "stock": ("stock", "engine_IO360C", None, "prop_IO360C"),
    "io360a_195": ("piston", "engine_IO360A_195", dict(name="Continental IO-360-A", hp=195, ve=0.80, boost=""), "prop_IO360C"),
    "tsio360_210": ("piston", "engine_TSIO360_210",
                    dict(name="Continental TSIO-360-A/H (turbo)", hp=210, ve=0.62, boost_psi=1.0, rated_alt=16000), "prop_IO360C"),
    "tsio360_225": ("piston", "engine_TSIO360C_225",
                    dict(name="Continental TSIO-360-C (turbo)", hp=225, ve=0.665, boost_psi=1.0, rated_alt=17000), "prop_IO360C"),
    "pt6a27_550": ("electric", "engine_PT6A27_flat550", dict(name="PT6A-27 flat-rated 550 shp", watts=410000), "prop_turboprop_3blade"),
    "tpe331_575": ("electric", "engine_TPE331_flat575", dict(name="TPE331 flat-rated 575 shp (assumed)", watts=429000), "prop_turboprop_3blade"),
    "electric_160kw": ("electric", "engine_electric_160kw", dict(name="Ampaire 160 kW electric motor", watts=160000), "prop_IO360C"),
}

# engines modelled with JSBSim's electric engine respond instantly; a turboprop spools up
# over a few seconds (and an instant 550 shp step also gives the sim a violent start-up
# transient), so their throttle goes through a lag: time constant in s, by engine key
SPOOL_TAU = {"pt6a27_550": 2.0, "tpe331_575": 2.0, "electric_160kw": 0.3}

SPOOL_SYSTEM = """<?xml version="1.0"?>
<!-- Skymaster variants: throttle lag for engine %(i)d (turboprop spool-up / motor ramp),
     time constant %(tau).1f s. Runs after the flight controls, so it replaces the instant
     throttle-cmd -> throttle-pos copy for that engine. -->
<system name="spool-e%(i)d-%(tag)s">
  <channel name="spool">
    <lag_filter name="spool/e%(i)d-%(tag)s-throttle">
      <input>fcs/throttle-cmd-norm[%(i)d]</input>
      <c1>%(c1).3f</c1>
      <output>fcs/throttle-pos-norm[%(i)d]</output>
    </lag_filter>
  </channel>
</system>
"""

MASS = """
	<pointmass name="%s">
		<weight unit="LBS"> %d </weight>
		<location name="POINTMASS" unit="M"> <x>%.2f</x> <y>0</y> <z>%.2f</z> </location>
	</pointmass>
"""

STOL_LIFT = """    <function name="aero/coefficient/dCL-variant-stol">
       <description>Variant: Robertson-type STOL wing (cuffed leading edge, drooped ailerons), lift increment</description>
       <product>
          <property>aero/qbar-psf</property>
          <property>metrics/Sw-sqft</property>
          <table>
            <independentVar lookup="row">aero/alpha-rad</independentVar>
            <tableData>
             -0.20  0.00
              0.00  0.03
              0.23  0.25
              0.30  0.35
              0.60  0.10
            </tableData>
          </table>
       </product>
    </function>
"""

EXTRA_DRAG = """    <function name="aero/coefficient/dCD-variant">
       <description>Variant: added drag (STOL wing and/or external stores)</description>
       <product>
          <property>aero/qbar-psf</property>
          <property>metrics/Sw-sqft</property>
          <value> %.4f </value>
       </product>
    </function>
"""


def engine_files(out):
    os.makedirs(os.path.join(out, "Engines"), exist_ok=True)
    for key, (kind, f, p, prop) in ENGINES.items():
        if kind == "piston":
            q = dict(p)
            q["boost"] = TURBO % q if "boost_psi" in q else ""
            open(os.path.join(out, "Engines", f + ".xml"), "w").write(PISTON_NA % q)
        elif kind == "electric":
            open(os.path.join(out, "Engines", f + ".xml"), "w").write(ELECTRIC % p)


def turboprop_prop(stock_prop, out):
    x = open(stock_prop).read()
    x = re.sub(r"<!-- Generated by Aero-Matic.*?-->", "<!-- 3-blade 90 in constant-speed turboprop propeller for the "
               "Skymaster turbine conversions: the stock prop tables scaled by blade count -->", x, 1, re.S)
    x = x.replace('<propeller name="prop">', '<propeller name="turboprop 3-blade">')
    x = re.sub(r"<diameter unit=\"IN\">[^<]*</diameter>", '<diameter unit="IN"> 90.0 </diameter>', x)
    x = re.sub(r"<numblades>[^<]*</numblades>", "<numblades> 3 </numblades>\n  <ct_factor> 1.5 </ct_factor>\n  <cp_factor> 1.5 </cp_factor>", x)
    x = re.sub(r"<ixx>[^<]*</ixx>", "<ixx> 8.0 </ixx>", x)
    x = re.sub(r"<maxpitch>[^<]*</maxpitch>", "<maxpitch> 55 </maxpitch>", x)
    x = re.sub(r"<minrpm>[^<]*</minrpm>", "<minrpm> 1800 </minrpm>", x)
    x = re.sub(r"<maxrpm>[^<]*</maxrpm>", "<maxrpm> 2200 </maxrpm>", x)
    open(os.path.join(out, "Engines", "prop_turboprop_3blade.xml"), "w").write(x)


def engine_blocks(x):
    starts = [m.start() for m in re.finditer(r'<engine file="engine_IO360C">', x)]
    assert len(starts) == 2, starts
    blocks = []
    for s in starts:
        a = x.rfind("<!--", 0, s)
        a = a if x[a:s].count("\n") <= 2 else s
        b = x.index("</engine>", s) + len("</engine>")
        blocks.append((a, b))
    return blocks


def variant_fdm(src, dst, v, name):
    x = open(src).read()
    x = re.sub(r'<fdm_config name="[^"]*"', '<fdm_config name="%s"' % name, x, 1)
    blocks = engine_blocks(x)
    kept = [e for e in v["engines"] if e]
    new = []
    for (a, b), e in zip(blocks, v["engines"]):
        blk = x[a:b]
        if e is None:
            new.append("<!-- engine removed in this variant -->")
            continue
        kind, f, p, prop = ENGINES[e]
        blk = blk.replace('<engine file="engine_IO360C">', '<engine file="%s">' % f)
        blk = blk.replace('<thruster file="prop_IO360C">', '<thruster file="%s">' % prop)
        if len(kept) == 1:     # one engine left: it feeds from both tanks
            blk = re.sub(r"<feed>\d</feed>", "<feed>0</feed> <feed>1</feed>", blk, 1)
        new.append(blk)
    (a0, b0), (a1, b1) = blocks
    x = x[:a0] + new[0] + x[b0:a1] + new[1] + x[b1:]
    spools = []
    for e in kept:
        if e in SPOOL_TAU:
            i = kept.index(e)
            tau = SPOOL_TAU[e]
            tag = ("%.1f" % tau).replace(".", "p")
            spools.append("spool-e%d-%s" % (i, tag))
            os.makedirs(os.path.join(OUT, "Systems"), exist_ok=True)
            open(os.path.join(OUT, "Systems", spools[-1] + ".xml"), "w").write(
                SPOOL_SYSTEM % dict(i=i, tau=tau, tag=tag, c1=1.0 / tau))
    if spools:
        x = x.replace("</flight_control>", "</flight_control>\n" + "".join('<system file="%s"/>\n' % f for f in spools), 1)
    if v.get("fixed_gear"):
        n = x.count("<retractable>1</retractable>")
        assert n == 3, n
        x = x.replace("<retractable>1</retractable>", "<retractable>0</retractable>")
    if v.get("empty"):
        x, n = re.subn(r'<emptywt unit="LBS" >\s*[\d.]+\s*</emptywt>', '<emptywt unit="LBS" > %d </emptywt>' % v["empty"], x)
        assert n == 1
    masses = "".join(MASS % m for m in v.get("extra", []))
    if masses:
        x = x.replace(" </mass_balance>", masses + " </mass_balance>", 1)
        assert v["extra"][0][0] in x
    if v.get("stol"):
        i = x.index("</axis>", x.index('<axis name="LIFT">'))
        x = x[:i] + STOL_LIFT + "  " + x[i:]
    dcd = v.get("stores_cd0", 0) + (0.002 if v.get("stol") else 0)
    if dcd:
        i = x.index("</axis>", x.index('<axis name="DRAG">'))
        x = x[:i] + EXTRA_DRAG % dcd + "  " + x[i:]
    open(dst, "w").write(x)


def hide_props_model(src, dst, removed):
    x = open(src).read()
    props = []
    for pos in removed:
        tag = "DEL" if pos == 0 else "TRAS"
        props += ["Helice%s_0%d" % (tag, i) for i in (1, 2, 3, 4)] + ["GiroHelice%s_0%d" % (tag, i) for i in (1, 2)]
    add = ("\n  <!-- ===== variant: removed engine's propeller hidden ===== -->\n"
           "  <animation>\n    <type>select</type>\n"
           + "".join("    <object-name>%s</object-name>\n" % p for p in props) +
           "    <condition><equals><value>0</value><value>1</value></equals></condition>\n  </animation>\n")
    i = x.rindex("</PropertyList>")
    open(dst, "w").write(x[:i] + add + "\n" + x[i:])


def set_file(dst, include, desc, aero, model, notes):
    m = ""
    if model:
        m = ("  <model>\n    <path archive=\"y\">Aircraft/Cessna337/Models/%s</path>\n  </model>\n"
             "  <model n=\"1\">\n    <path>Aircraft/Cessna337/Models/%s</path>\n  </model>\n" % (model, model))
    open(dst, "w").write("""<?xml version="1.0"?>
<!-- %s
     A parameter variant of the FlightGear Cessna337 flight model (Cosmic Industries LLC
     Skymaster spread). %s -->
<PropertyList include="%s">
<sim>
  <description>%s</description>
  <variant-of>Cessna337</variant-of>
  <aero>%s</aero>
  <status>development</status>
%s</sim>
</PropertyList>
""" % (desc, "; ".join(notes) or "", include, desc, aero, m))


OUT = None


def main():
    global OUT
    c337, out = sys.argv[1], sys.argv[2]
    OUT = out
    os.makedirs(os.path.join(out, "Models"), exist_ok=True)
    engine_files(out)
    turboprop_prop(os.path.join(c337, "Engines/prop_IO360C.xml"), out)
    meta = {}
    for v in VARIANTS:
        vid = v["id"]
        removed = [i for i, e in enumerate(v["engines"]) if e is None]
        for uvj in (False, True):
            suffix = "-UVJ" if uvj else ""
            base = "Cessna337-%s%s" % (vid, suffix)
            src = os.path.join(out, "Cessna337-UVJ-JSBSim.xml") if uvj else os.path.join(c337, "Cessna337-JSBSim.xml")
            variant_fdm(src, os.path.join(out, base + "-JSBSim.xml"), v,
                        "Cessna 337 %s%s" % (vid, " UVJ" if uvj else ""))
            model = None
            if removed:
                msrc = os.path.join(out, "Models/Cessna337-UVJ.xml") if uvj else os.path.join(c337, "Models/Cessna337.xml")
                model = base + ".xml"
                hide_props_model(msrc, os.path.join(out, "Models", model), removed)
            desc = v["desc"] + (" + UV-joint tail booms" if uvj else "")
            set_file(os.path.join(out, base + "-set.xml"),
                     "Cessna337-UVJ-set.xml" if uvj else "Cessna337-set.xml",
                     desc, base + "-JSBSim", model, v.get("notes", []))
        meta[vid] = dict(desc=v["desc"], engines=len([e for e in v["engines"] if e]),
                         engine_kinds=[ENGINES[e][0] if e else None for e in v["engines"]],
                         empty=v.get("empty") or 2700, gross=v["gross"],
                         extra_lb=sum(m[1] for m in v.get("extra", [])), notes=v.get("notes", []))
    json.dump(meta, open(os.path.join(out, "variants.json"), "w"), indent=1)
    print("built %d variants (x2 with the joint) into %s" % (len(VARIANTS), out))


if __name__ == "__main__":
    main()
