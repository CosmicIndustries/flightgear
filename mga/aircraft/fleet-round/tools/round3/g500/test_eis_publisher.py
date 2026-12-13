#!/usr/bin/env python3
"""Static checks for the PA-28 FG1000 EIS publisher wiring.

Run from any directory:
    python3 aircraft/fleet-round/tools/round3/g500/test_eis_publisher.py
"""
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[5]
SRC = ROOT / "aircraft/fleet-round/tools/round3/g500"
BUILT = ROOT / "aircraft/fleet-round/built/PA28/Models/Cosmic-G500"
AIRCRAFT = ROOT / "aircraft/fleet-round/built"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"FAIL: {message}")
    print(f"PASS: {message}")


source_publisher = SRC / "GenericEISPublisher-PA28.nas"
built_publisher = BUILT / "GenericEISPublisher-PA28.nas"
source_glass = SRC / "glass.nas"
built_glass = BUILT / "glass.nas"
archer_set = AIRCRAFT / "PA28/PA28-181-MGA-set.xml"
trainer_set = AIRCRAFT / "PA28/PA28-181-MGA-trainer-set.xml"
seminole_set = AIRCRAFT / "SenecaII/PA44-180-set.xml"

publisher = source_publisher.read_text(encoding="utf-8")
source_glass_text = source_glass.read_text(encoding="utf-8")
built_glass_text = built_glass.read_text(encoding="utf-8")

require(source_publisher.exists(), "PA-28-specific FG1000 EIS publisher exists")
require(built_publisher.exists(), "built PA-28 package contains the EIS publisher")
require(publisher == built_publisher.read_text(encoding="utf-8"),
        "source and built PA-28 EIS publishers are identical")
require('obj.addPropMap("CHTDegF", "/engines/engine[0]/cht-degf", 1);' in publisher,
        "CHT is published from JSBSim's standard engine property")

for label, glass in (("source", source_glass_text), ("built", built_glass_text)):
    require('if (getprop("/cosmic/glass/mfd"))' in glass,
            f"{label} glass loader scopes the custom publisher to MFD aircraft")
    require('interface.id == "GenericEISPublisher"' in glass and
            'interface.path = pa28_eis_publisher' in glass,
            f"{label} glass loader redirects only the GenericEISPublisher interface")
    require(glass.index("interface.path = pa28_eis_publisher") < glass.index("ic.start();"),
            f"{label} glass loader selects the custom publisher before interfaces start")

archer = ET.parse(archer_set).getroot()
trainer = ET.parse(trainer_set).getroot()
seminole = ET.parse(seminole_set).getroot()

require(archer.findtext("./cosmic/glass/mfd") == "true",
        "Archer TX enables the FG1000 MFD and PA-28 EIS")
require(trainer.attrib.get("include") == "PA28-181-MGA-set.xml",
        "Archer trainer inherits the Archer TX MFD and EIS configuration")
require(seminole.findtext("./cosmic/glass/mfd") == "false",
        "Seminole keeps the current single-display G500 stand-in without single-engine EIS")

print("PA-28 FG1000 EIS static checks passed.")
